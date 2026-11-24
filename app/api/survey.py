"""
조별 앙케이트 API
- 조장/운영진: 앙케이트 생성, 참여, 결과 보기, 결과 발표
- 조원(버디 제외): 앙케이트 참여, 결과 보기
"""
import json
import os
import threading
import uuid
from contextlib import contextmanager
from functools import wraps
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_login, User
from app.config import DATA_DIR
from app.database import load_csv

router = APIRouter(prefix="/api/survey", tags=["survey"])

SURVEY_FILE = DATA_DIR / "surveys.json"
SURVEY_LOCK_FILE = DATA_DIR / "surveys.lock"
SURVEY_GROUPS = {"6조", "7조"}
SURVEY_OWNER = "유한음"
EXCLUDED_TARGETS = {"유한음", "박상훈"}
_survey_thread_lock = threading.RLock()


# ===== Pydantic Models =====

class QuestionCreate(BaseModel):
    text: str = Field(..., min_length=1, max_length=200)
    max_rank: int = Field(default=3, ge=1, le=3)


class SurveyCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    questions: list[QuestionCreate] = Field(..., min_length=1, max_length=30)


class SurveyUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    questions: list[QuestionCreate] = Field(..., min_length=1, max_length=30)


class AnswerSubmit(BaseModel):
    question_index: int
    ranked_names: list[str]  # 1순위부터 순서대로


# ===== JSON helpers =====

def _load_surveys() -> dict:
    if SURVEY_FILE.exists():
        with open(SURVEY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"surveys": []}


def _save_surveys(data: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = str(SURVEY_FILE) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, str(SURVEY_FILE))


@contextmanager
def _survey_transaction():
    """Serialize survey mutations across threads and worker processes."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _survey_thread_lock:
        with open(SURVEY_LOCK_FILE, "a+b") as lock_file:
            if os.name == "nt":
                import msvcrt
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                if os.name == "nt":
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _serialized_mutation(func):
    @wraps(func)
    async def wrapped(*args, **kwargs):
        with _survey_transaction():
            return await func(*args, **kwargs)
    return wrapped


def _get_group_members(group: str) -> list[str]:
    """조의 멤버 목록 (버디 제외, 테스트 계정 제외)"""
    users_df = load_csv("users")
    group_df = users_df[users_df["조"] == group]
    if "역할" in group_df.columns:
        group_df = group_df[group_df["역할"] != "buddy"]
    members = []
    for _, row in group_df.iterrows():
        name = str(row.get("이름", "")).strip()
        if name and name not in ["john", "aaaa", "테스트"]:
            members.append(name)
    return sorted(set(members))


def _get_vote_targets(group: str) -> list[str]:
    """Selectable people; excluded operators may still participate as voters."""
    return [name for name in _get_group_members(group) if name not in EXCLUDED_TARGETS]


def _user_actual_group(user: User) -> str:
    """운영진인 경우 실제 소속 조를 찾아줌"""
    if user.group == "운영진":
        users_df = load_csv("users")
        same_name = users_df[users_df["이름"] == user.name]
        for _, row in same_name.iterrows():
            g = str(row.get("조", "")).strip()
            if g and g != "운영진":
                return g
    return user.group


def _require_survey_group(user: User, requested_group: Optional[str] = None) -> str:
    """Resolve a permitted survey group; only 유한음 may cross group boundaries."""
    if user.is_buddy:
        raise HTTPException(status_code=403, detail="버디는 이용할 수 없습니다.")
    actual_group = _user_actual_group(user)
    target_group = (requested_group or actual_group).strip()
    if target_group not in SURVEY_GROUPS:
        raise HTTPException(status_code=403, detail="6조 또는 7조 조원만 이용할 수 있습니다.")
    if user.name != SURVEY_OWNER and target_group != actual_group:
        raise HTTPException(status_code=403, detail="본인 조의 앙케이트만 확인할 수 있습니다.")
    if user.name != SURVEY_OWNER and actual_group not in SURVEY_GROUPS:
        raise HTTPException(status_code=403, detail="6조 또는 7조 조원만 이용할 수 있습니다.")
    return target_group


def _can_manage(user: User, group: Optional[str] = None) -> bool:
    """조장/운영진 여부"""
    target_group = group or _user_actual_group(user)
    if user.name == SURVEY_OWNER and target_group in SURVEY_GROUPS:
        return True
    return _user_actual_group(user) == target_group and target_group in SURVEY_GROUPS and (user.is_leader or user.is_deputy or user.is_admin)


def _is_survey_owner(user: User) -> bool:
    return user.name == SURVEY_OWNER


def _backup_before_edit(survey: dict):
    """수정 전 자동 백업 (data/survey_backups/ 디렉토리에 저장)"""
    backup_dir = DATA_DIR / "survey_backups"
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = backup_dir / f"{survey['id']}_{timestamp}.json"
    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(survey, f, ensure_ascii=False, indent=2)


# ===== API Endpoints =====

@router.get("/members")
async def get_group_members(request: Request, group: Optional[str] = None):
    """해당 조의 멤버 목록 (선택지용)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    members = _get_vote_targets(scope_group)
    return {"group": scope_group, "members": members}


@router.get("/list")
async def list_surveys(request: Request, group: Optional[str] = None):
    """내 조의 앙케이트 목록"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    data = _load_surveys()
    is_manager = _can_manage(user, scope_group)
    my_surveys = []
    for s in data["surveys"]:
        if s["group"] == scope_group and (s.get("is_open", False) or is_manager):
            # 내 응답 여부 확인
            my_answered = set()
            for qi, q in enumerate(s["questions"]):
                for resp in q.get("responses", []):
                    if resp["name"] == user.name:
                        my_answered.add(qi)
            
            total_q = len(s["questions"])
            answered_q = len(my_answered)
            
            my_surveys.append({
                "id": s["id"],
                "group": s["group"],
                "title": s["title"],
                "created_by": s["created_by"],
                "created_at": s["created_at"],
                "question_count": total_q,
                "answered_count": answered_q,
                "is_complete": answered_q == total_q,
                "is_open": s.get("is_open", False),
                "results_released": s.get("results_released", False),
                "is_closed": s.get("is_closed", False),
            })
    return {
        "surveys": my_surveys,
        "is_manager": is_manager,
        "can_open": _is_survey_owner(user),
        "can_view_votes": _is_survey_owner(user),
        "group": scope_group,
    }


@router.get("/status/{survey_id}")
async def get_completion_status(request: Request, survey_id: str, group: Optional[str] = None):
    """조원별 완료 현황 (조장/운영진만)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 확인할 수 있습니다.")

    data = _load_surveys()
    
    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    if not survey.get("is_open", False) and not _can_manage(user, scope_group):
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    
    members = _get_group_members(scope_group)
    total_q = len(survey["questions"])
    
    # 각 멤버별 응답 수 계산
    member_status = []
    for name in members:
        answered = 0
        for q in survey["questions"]:
            for resp in q.get("responses", []):
                if resp["name"] == name:
                    answered += 1
                    break
        member_status.append({
            "name": name,
            "answered": answered,
            "total": total_q,
            "complete": answered == total_q,
        })
    
    completed_count = sum(1 for m in member_status if m["complete"])
    return {
        "title": survey["title"],
        "members": member_status,
        "total_members": len(members),
        "completed_count": completed_count,
    }


@router.get("/detail/{survey_id}")
async def get_survey_detail(request: Request, survey_id: str, group: Optional[str] = None):
    """앙케이트 상세 (질문 목록 + 내 응답)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    data = _load_surveys()
    
    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    if not survey.get("is_open", False) and not _can_manage(user, scope_group):
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")

    members = _get_vote_targets(scope_group)
    undo_history = data.get("undo_history", {})
    
    questions = []
    for qi, q in enumerate(survey["questions"]):
        my_response = None
        for resp in q.get("responses", []):
            if resp["name"] == user.name:
                my_response = resp["ranked"]
                break
        response_count = len(q.get("responses", []))
        undo_key = f"{user.name}_{survey_id}_{qi}"
        questions.append({
            "index": qi,
            "text": q["text"],
            "max_rank": q["max_rank"],
            "my_response": my_response,
            "response_count": response_count,
            "has_undo": undo_key in undo_history,
        })
    
    return {
        "id": survey["id"],
        "title": survey["title"],
        "created_by": survey["created_by"],
        "created_at": survey["created_at"],
        "is_closed": survey.get("is_closed", False),
        "is_open": survey.get("is_open", False),
        "results_released": survey.get("results_released", False),
        "questions": questions,
        "members": members,
        "is_manager": _can_manage(user, scope_group),
    }


@router.post("/create")
@_serialized_mutation
async def create_survey(request: Request, body: SurveyCreate, group: Optional[str] = None):
    """앙케이트 생성 (조장/운영진만)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 생성할 수 있습니다.")

    data = _load_surveys()
    
    survey = {
        "id": str(uuid.uuid4())[:8],
        "group": scope_group,
        "title": body.title.strip(),
        "created_by": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "is_open": False,
        "is_closed": False,
        "results_released": False,
        "questions": [
            {
                "text": q.text.strip(),
                "max_rank": q.max_rank,
                "responses": [],
            }
            for q in body.questions
        ],
    }
    
    data["surveys"].append(survey)
    _save_surveys(data)
    return {"message": "앙케이트가 생성되었습니다.", "id": survey["id"]}


@router.post("/answer/{survey_id}")
@_serialized_mutation
async def submit_answer(request: Request, survey_id: str, body: AnswerSubmit, group: Optional[str] = None):
    """앙케이트 응답 제출"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    data = _load_surveys()
    
    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    if not survey.get("is_open", False):
        raise HTTPException(status_code=403, detail="아직 공개되지 않은 앙케이트입니다.")
    if survey.get("is_closed"):
        raise HTTPException(status_code=400, detail="이미 마감된 앙케이트입니다.")
    
    qi = body.question_index
    if qi < 0 or qi >= len(survey["questions"]):
        raise HTTPException(status_code=400, detail="잘못된 질문 번호입니다.")
    
    question = survey["questions"][qi]
    max_rank = question["max_rank"]
    
    # 검증: 선택 인원 수
    if len(body.ranked_names) > max_rank:
        raise HTTPException(status_code=400, detail=f"최대 {max_rank}명까지 선택 가능합니다.")
    
    # 검증: 중복 선택
    if len(set(body.ranked_names)) != len(body.ranked_names):
        raise HTTPException(status_code=400, detail="같은 사람을 중복 선택할 수 없습니다.")
    
    # 검증: 존재하는 멤버인지
    members = _get_vote_targets(scope_group)
    for name in body.ranked_names:
        if name not in members:
            raise HTTPException(status_code=400, detail=f"'{name}'은(는) 조원이 아닙니다.")
    
    # 검증: 자기 자신 투표 불가
    if user.name in body.ranked_names:
        raise HTTPException(status_code=400, detail="자기 자신에게는 투표할 수 없습니다.")
    
    # 기존 응답 제거 후 새 응답 추가 (되돌리기용 이전 응답 저장)
    prev_response = None
    new_responses = []
    for r in question.get("responses", []):
        if r["name"] == user.name:
            prev_response = r
        else:
            new_responses.append(r)
    question["responses"] = new_responses

    if body.ranked_names:  # 빈 리스트면 응답 삭제(취소)
        question["responses"].append({
            "name": user.name,
            "ranked": body.ranked_names,
            "submitted_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })

    # 되돌리기 히스토리 저장 (유저별, 질문별)
    undo_key = f"{user.name}_{survey_id}_{qi}"
    if "undo_history" not in data:
        data["undo_history"] = {}
    if prev_response:
        data["undo_history"][undo_key] = prev_response
    elif undo_key in data["undo_history"]:
        del data["undo_history"][undo_key]

    _save_surveys(data)
    return {"message": "응답이 저장되었습니다."}


class UndoRequest(BaseModel):
    question_index: int


@router.post("/undo/{survey_id}")
@_serialized_mutation
async def undo_answer(request: Request, survey_id: str, body: UndoRequest, group: Optional[str] = None):
    """마지막 응답을 되돌리기"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    data = _load_surveys()

    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    if not survey.get("is_open", False):
        raise HTTPException(status_code=403, detail="아직 공개되지 않은 앙케이트입니다.")
    if survey.get("is_closed"):
        raise HTTPException(status_code=400, detail="마감된 앙케이트는 되돌릴 수 없습니다.")

    qi = body.question_index
    if qi < 0 or qi >= len(survey["questions"]):
        raise HTTPException(status_code=400, detail="잘못된 질문 번호입니다.")

    undo_key = f"{user.name}_{survey_id}_{qi}"
    undo_history = data.get("undo_history", {})

    if undo_key not in undo_history:
        raise HTTPException(status_code=400, detail="되돌릴 응답이 없습니다.")

    prev_response = undo_history[undo_key]
    question = survey["questions"][qi]

    # 현재 응답 제거
    question["responses"] = [
        r for r in question.get("responses", []) if r["name"] != user.name
    ]
    # 이전 응답 복원
    question["responses"].append(prev_response)
    # 되돌리기 히스토리에서 제거 (1회용)
    del data["undo_history"][undo_key]

    _save_surveys(data)
    return {
        "message": "이전 응답으로 되돌렸습니다.",
        "restored_ranked": prev_response["ranked"]
    }


@router.post("/close/{survey_id}")
@_serialized_mutation
async def close_survey(request: Request, survey_id: str, group: Optional[str] = None):
    """앙케이트 마감 (조장/운영진만)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 마감할 수 있습니다.")

    data = _load_surveys()
    
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            s["is_closed"] = True
            _save_surveys(data)
            return {"message": "앙케이트가 마감되었습니다."}
    
    raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")


@router.post("/open/{survey_id}")
@_serialized_mutation
async def open_survey(request: Request, survey_id: str, group: Optional[str] = None):
    """Publish a draft to Group 7; only the designated survey owner can do this."""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _is_survey_owner(user):
        raise HTTPException(status_code=403, detail="유한음만 앙케이트를 공개할 수 있습니다.")

    data = _load_surveys()
    for survey in data["surveys"]:
        if survey["id"] == survey_id and survey["group"] == scope_group:
            survey["is_open"] = True
            survey["is_closed"] = False
            _save_surveys(data)
            return {"message": "앙케이트가 공개되었습니다."}
    raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")


@router.post("/release/{survey_id}")
@_serialized_mutation
async def release_results(request: Request, survey_id: str, group: Optional[str] = None):
    """결과 공개 (조장/운영진만)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 결과를 공개할 수 있습니다.")

    data = _load_surveys()
    
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            s["results_released"] = not s.get("results_released", False)
            _save_surveys(data)
            released = s["results_released"]
            msg = "결과가 공개되었습니다." if released else "결과 공개가 취소되었습니다."
            return {"message": msg, "released": released}
    
    raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")


@router.get("/results/{survey_id}")
async def get_results(request: Request, survey_id: str, group: Optional[str] = None):
    """앙케이트 결과 조회"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    data = _load_surveys()
    
    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    if not survey.get("is_open", False) and not _can_manage(user, scope_group):
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    
    is_manager = _can_manage(user, scope_group)
    
    # 결과 공개 안 됐고, 관리자가 아니면 거부
    if not survey.get("results_released") and not is_manager:
        raise HTTPException(status_code=403, detail="아직 결과가 공개되지 않았습니다.")
    
    # 점수 계산: 1순위 = max_rank, 2순위 = max_rank-1, ...
    results = []
    for qi, q in enumerate(survey["questions"]):
        max_rank = q["max_rank"]
        scores = {}
        total_responses = len(q.get("responses", []))
        for resp in q.get("responses", []):
            for rank_idx, name in enumerate(resp["ranked"]):
                points = max_rank - rank_idx
                scores[name] = scores.get(name, 0) + points
        
        # 정렬
        ranking = sorted(scores.items(), key=lambda x: -x[1])
        results.append({
            "index": qi,
            "text": q["text"],
            "max_rank": max_rank,
            "total_responses": total_responses,
            "ranking": [{"name": n, "score": s} for n, s in ranking],
        })
    
    members = _get_group_members(scope_group)
    
    return {
        "id": survey["id"],
        "title": survey["title"],
        "results_released": survey.get("results_released", False),
        "results": results,
        "total_members": len(members),
        "is_manager": is_manager,
    }


@router.put("/edit/{survey_id}")
@_serialized_mutation
async def edit_survey(request: Request, survey_id: str, body: SurveyUpdate, group: Optional[str] = None):
    """앙케이트 수정 (조장/운영진만) - 제목/질문 변경, 동일 질문의 응답은 보존"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 수정할 수 있습니다.")

    data = _load_surveys()
    
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            # 수정 전 백업 저장
            _backup_before_edit(s)
            
            # 기존 질문의 응답을 (text, max_rank) 키로 보존
            old_responses = {}
            for q in s["questions"]:
                key = (q["text"].strip(), q["max_rank"])
                if q.get("responses"):
                    old_responses[key] = q["responses"]
            
            s["title"] = body.title.strip()
            s["questions"] = [
                {
                    "text": q.text.strip(),
                    "max_rank": q.max_rank,
                    "responses": old_responses.get((q.text.strip(), q.max_rank), []),
                }
                for q in body.questions
            ]
            s["is_open"] = False
            s["is_closed"] = False
            s["results_released"] = False
            _save_surveys(data)
            
            preserved = sum(1 for q in s["questions"] if q["responses"])
            changed = len(s["questions"]) - preserved
            msg = f"앙케이트가 수정되었습니다. 기존 질문 {preserved}개의 응답이 보존되었습니다."
            if changed:
                msg += f" 새로운/변경된 질문 {changed}개는 응답이 초기화됩니다."
            return {"message": msg}
    
    raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")


@router.get("/votes/{survey_id}")
async def get_vote_details(request: Request, survey_id: str, group: Optional[str] = None):
    """투표 상세 내역 (유한음만 - 누가 누구를 투표했는지)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _is_survey_owner(user):
        raise HTTPException(status_code=403, detail="유한음만 투표 내역을 확인할 수 있습니다.")

    data = _load_surveys()
    
    survey = None
    for s in data["surveys"]:
        if s["id"] == survey_id and s["group"] == scope_group:
            survey = s
            break
    if not survey:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    
    questions = []
    for qi, q in enumerate(survey["questions"]):
        responses = []
        for resp in q.get("responses", []):
            responses.append({
                "name": resp["name"],
                "ranked": resp["ranked"],
                "submitted_at": resp.get("submitted_at", ""),
            })
        responses.sort(key=lambda x: x["name"])
        questions.append({
            "index": qi,
            "text": q["text"],
            "max_rank": q["max_rank"],
            "total_responses": len(responses),
            "responses": responses,
        })
    
    members = _get_group_members(scope_group)
    return {
        "title": survey["title"],
        "questions": questions,
        "total_members": len(members),
    }


@router.delete("/delete/{survey_id}")
@_serialized_mutation
async def delete_survey(request: Request, survey_id: str, group: Optional[str] = None):
    """앙케이트 삭제 (조장/운영진만)"""
    user = require_login(request)
    scope_group = _require_survey_group(user, group)
    if not _can_manage(user, scope_group):
        raise HTTPException(status_code=403, detail="조장/운영진만 삭제할 수 있습니다.")

    data = _load_surveys()
    
    original_len = len(data["surveys"])
    data["surveys"] = [
        s for s in data["surveys"]
        if not (s["id"] == survey_id and s["group"] == scope_group)
    ]
    
    if len(data["surveys"]) == original_len:
        raise HTTPException(status_code=404, detail="앙케이트를 찾을 수 없습니다.")
    
    _save_surveys(data)
    return {"message": "앙케이트가 삭제되었습니다."}
