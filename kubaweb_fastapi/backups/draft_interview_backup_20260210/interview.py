"""
면접 평가 API v2
- 1~7조 지원
- PDF 지원서 연동
- 조별 데이터 분리 관리
"""
import os
import io
import json
import base64
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

import fitz  # PyMuPDF

from app.auth.dependencies import get_current_user
from app.utils.pdf_parser import get_candidate_pdf_pages, find_candidate_pages, get_candidate_portrait

router = APIRouter(prefix="/api/interview", tags=["interview"])

# 데이터 경로
DATA_DIR = "/home/gksdm/kubaweb_fastapi/data"
INTERVIEW_DIR = os.path.join(DATA_DIR, "interview_teams")
PDF_PATH = "/home/gksdm/kubaweb_fastapi/interview/2.3 지원서 .pdf"
PDF_CACHE = os.path.join(DATA_DIR, "pdf_cache.json")

# 조별 멤버 정의
# 1~6조: 역할 기반 (조장/부장으로 접근)
# 7조: 이름 기반 예외 (유한음, 박민주)
TEAM_MEMBERS = {
    1: {"use_role": True, "members": []},  # 동적으로 조 기반 조회
    2: {"use_role": True, "members": []},
    3: {"use_role": True, "members": []},
    4: {"use_role": True, "members": []},
    5: {"use_role": True, "members": []},
    6: {"use_role": True, "members": []},
    7: {
        "use_role": False,  # 이름 기반 예외
        "조장": "유한음",
        "부장": "박민주",  # 미디어부장
        "members": ["유한음", "박민주"]
    }
}

# 면접 일정 (2월 2일 ~ 2월 6일)
INTERVIEW_SCHEDULE = {
    "2026-02-02": {
        "title": "2월 2일 (월) - 비대면",
        "type": "비대면",
        "slots": [
            {"time": "10:00-10:20", "slot": 1, "candidates": ["권성주", "김여원", "이가인"]},
            {"time": "10:30-10:50", "slot": 2, "candidates": ["박수연(25)", "김승준", "백지우"]},
            {"time": "11:00-11:20", "slot": 3, "candidates": ["이예현", "이지민", "우가연"]},
            {"time": "11:30-11:50", "slot": 4, "candidates": ["가석진", "김채우", "노은아"]},
            {"time": "12:00-12:20", "slot": 5, "candidates": ["박진성", "이지은", "김준영"]},
            {"time": "14:00-14:20", "slot": 6, "candidates": ["한아름", "박규민", "양혜주"]},
            {"time": "14:30-14:50", "slot": 7, "candidates": ["안예나", "황민성", "Lena Yang"]},
            {"time": "15:00-15:20", "slot": 8, "candidates": ["이주오", "이은해", "신동민"]},
            {"time": "15:30-15:50", "slot": 9, "candidates": ["김건호", "유민", "이언소"]},
            {"time": "16:00-16:20", "slot": 10, "candidates": ["이민지", "정현서", "라소예"]},
            {"time": "16:30-16:50", "slot": 11, "candidates": ["이성곤", "조현빈", "김영규"]},
            {"time": "17:00-17:20", "slot": 12, "candidates": ["주현태", "류영선", "이유리"]},
            {"time": "17:30-17:50", "slot": 13, "candidates": ["김정현", "조채윤", "오정인"]},
            {"time": "18:00-18:20", "slot": 14, "candidates": ["백지원", "양예현", "성주희"]},
            {"time": "18:30-18:50", "slot": 15, "candidates": ["김민재", "이예은", "조윤현"]},
            {"time": "19:00-19:20", "slot": 16, "candidates": ["이민재", "최발레리아", "윤태희"]},
        ]
    },
    "2026-02-03": {
        "title": "2월 3일 (화) - 비대면",
        "type": "비대면",
        "slots": [
            {"time": "10:00-10:20", "slot": 1, "candidates": ["남유진", "김진서", "이서정"]},
            {"time": "10:30-10:50", "slot": 2, "candidates": ["이경서", "장여진", "은지민"]},
            {"time": "11:00-11:20", "slot": 3, "candidates": ["진민영", "정환희", "김나현"]},
            {"time": "13:00-13:20", "slot": 4, "candidates": ["최연재", "김민석", "이강민주"]},
            {"time": "13:30-13:50", "slot": 5, "candidates": ["김혜심", "하승민", "최희원"]},
            {"time": "14:00-14:20", "slot": 6, "candidates": ["자리나", "이보리", "윤세연"]},
            {"time": "14:30-14:50", "slot": 7, "candidates": ["양가은", "허지승", "이채영"]},
            {"time": "15:00-15:20", "slot": 8, "candidates": ["김시현", "김이경", "이우재"]},
            {"time": "15:30-15:50", "slot": 9, "candidates": ["박승아", "신지원", "김벼리"]},
            {"time": "16:00-16:20", "slot": 10, "candidates": ["양지혜", "선혜연", "정하린"]},
            {"time": "16:30-16:50", "slot": 11, "candidates": ["홍승현", "이은경", "김나영"]},
            {"time": "17:00-17:20", "slot": 12, "candidates": ["김도윤", "정우석", "송준의"]},
            {"time": "17:30-17:50", "slot": 13, "candidates": ["김나연", "박선후", "양지현"]},
            {"time": "18:00-18:20", "slot": 14, "candidates": ["김지유", "강주원", "임세연"]},
        ]
    },
    "2026-02-04": {
        "title": "2월 4일 (수) - 대면",
        "type": "대면",
        "slots": [
            {"time": "10:00-10:45", "slot": 1, "candidates": ["송치언", "조여정", "김유경", "박수연(23)", "정민철"]},
            {"time": "11:00-11:45", "slot": 2, "candidates": ["지성민", "주승빈", "조나영", "임도현", "김성지"]},
            {"time": "13:00-13:45", "slot": 3, "candidates": ["정성윤", "윤자빈", "백승민", "김수환", "하인경"]},
            {"time": "14:00-14:45", "slot": 4, "candidates": ["하성원", "이정민", "이동근", "안영서"]},
            {"time": "15:00-15:45", "slot": 5, "candidates": ["이선종", "조민경", "안효신", "이아진", "장준호"]},
            {"time": "16:00-16:45", "slot": 6, "candidates": ["김태은", "한성재", "한상혁", "정지연", "최솔지"]},
        ]
    },
    "2026-02-05": {
        "title": "2월 5일 (목) - 대면",
        "type": "대면",
        "slots": [
            {"time": "10:00-10:45", "slot": 1, "candidates": ["한규서", "박효준", "김진하", "박은아", "차성경"]},
            {"time": "11:00-11:45", "slot": 2, "candidates": ["이건준", "박성민", "한정현", "주나연", "변정수"]},
            {"time": "13:00-13:45", "slot": 3, "candidates": ["이용준", "강건", "노지호", "곽민지", "박소윤"]},
            {"time": "14:00-14:45", "slot": 4, "candidates": ["이다현", "곽승연", "정수안", "이원희", "정현영"]},
            {"time": "15:00-15:45", "slot": 5, "candidates": ["정지민(22)", "임지후", "전윤호", "이승헌", "염채윤"]},
            {"time": "16:00-16:45", "slot": 6, "candidates": ["배정현", "김하랑", "최서원", "송예나", "김시은"]},
        ]
    },
    "2026-02-06": {
        "title": "2월 6일 (금) - 대면",
        "type": "대면",
        "slots": [
            {"time": "10:00-10:45", "slot": 1, "candidates": ["김상우", "김선규", "박시현", "정서연", "류예은"]},
            {"time": "11:00-11:45", "slot": 2, "candidates": ["정윤지", "윤혜성", "천재인", "강한나", "양현진"]},
            {"time": "13:00-13:45", "slot": 3, "candidates": ["이승훈", "황서윤", "박윤원", "임수현", "신지성"]},
            {"time": "14:00-14:45", "slot": 4, "candidates": ["도현록", "김태오", "김규리", "응우엔 팜 화이안", "김수린"]},
            {"time": "15:00-15:45", "slot": 5, "candidates": ["나지연", "백동민", "문병석", "이소민", "김예린"]},
            {"time": "16:00-16:45", "slot": 6, "candidates": ["전상민", "김윤재", "임예원", "하지원", "김도연"]},
        ]
    }
}

# 평가 항목
EVALUATION_CRITERIA = [
    {"key": "language", "name": "언어능력", "desc": "외국어 소통 능력", "type": "score"},
    {"key": "time_availability", "name": "시간여유", "desc": "활동 참여 가능 시간", "type": "score"},
    {"key": "team_fit", "name": "조적합성", "desc": "팀원으로서의 적합도", "type": "score"},
    {"key": "kuba_passion", "name": "쿠바열정", "desc": "KUBA 활동 열정", "type": "score"},
    {"key": "personality", "name": "성격", "desc": "내향적/외향적", "type": "select", "options": ["매우내향", "내향", "중립", "외향", "매우외향"]},
    {"key": "drinking", "name": "주량", "desc": "술자리 참여도", "type": "select", "options": ["안마심", "가볍게", "보통", "잘마심", "술고래"]},
    {"key": "sociability", "name": "사교성", "desc": "사람들과 어울리는 능력", "type": "score"},
]


def get_pdf_candidate_info():
    """PDF에서 지원자 정보 캐시 로드"""
    if os.path.exists(PDF_CACHE):
        try:
            with open(PDF_CACHE, "r", encoding="utf-8") as f:
                return json.load(f).get("candidates", [])
        except:
            pass
    return []


# ========== 조별 데이터 관리 함수 ==========

def get_team_file(team_id: int) -> str:
    """조별 데이터 파일 경로 반환"""
    os.makedirs(INTERVIEW_DIR, exist_ok=True)
    return os.path.join(INTERVIEW_DIR, f"team_{team_id}.json")


def load_team_evaluations(team_id: int) -> dict:
    """조별 평가 데이터 로드"""
    filepath = get_team_file(team_id)
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {"team_id": team_id, "evaluations": {}}


def save_team_evaluations(team_id: int, data: dict):
    """조별 평가 데이터 저장"""
    filepath = get_team_file(team_id)
    os.makedirs(INTERVIEW_DIR, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_user_team_from_group(group: str) -> Optional[int]:
    """조 이름에서 조 번호 추출 (예: '1조' -> 1)"""
    if not group:
        return None
    for i in range(1, 8):
        if f"{i}조" in group:
            return i
    return None


def get_user_team(user) -> Optional[int]:
    """사용자가 속한 조 번호 반환 (역할/이름 기반)"""
    # 회장 박효빈: admin이며 특정 조가 없으므로 7조로 할당 (전체 접근)
    if user.name == "박효빈" and getattr(user, 'role', '') == 'admin':
        return 7
    
    # 7조 예외: 이름 기반 처리 (정확한 이름만)
    if user.name in ["유한음", "박민주"]:
        return 7
    
    # 1~6조: 사용자의 group(조) 정보에서 추출
    group = getattr(user, 'group', '')
    team_id = get_user_team_from_group(group)
    if team_id:
        return team_id
    
    return None


def get_user_role(user, team_id: int) -> str:
    """사용자의 조 내 역할 반환"""
    # 회장 박효빈: admin 권한
    if user.name == "박효빈" and getattr(user, 'role', '') == 'admin':
        return "조장"
    
    # 7조 예외: 이름 기반
    if team_id == 7:
        if user.name == "유한음":
            return "조장"
        elif user.name == "박민주":
            return "부장"
        else:
            return "조원"
    
    # 1~6조: 역할 기반
    role = getattr(user, 'role', '')
    position = getattr(user, 'position', '')
    
    if role == 'leader':
        return "조장"
    elif position and '부장' in position:
        return "부장"
    else:
        return "조원"


def check_interview_access(user) -> tuple:
    """면접관 접근 권한 확인 - (허용여부, 조번호, 역할) 반환"""
    if not user:
        return (False, None, None)
    
    team_id = get_user_team(user)
    if team_id is None:
        return (False, None, None)
    
    role = get_user_role(user, team_id)
    
    # 조장 또는 부장만 접근 가능
    if role not in ["조장", "부장"]:
        return (False, None, None)
    
    return (True, team_id, role)


# find_candidate_in_pdf 제거 - pdf_parser.find_candidate_pages 사용


class EvaluationCreate(BaseModel):
    candidate_name: str
    date: str
    evaluator: str
    # 점수 항목 (1-5)
    language: int = 3
    time_availability: int = 3
    team_fit: int = 3
    kuba_passion: int = 3
    sociability: int = 3
    # 선택 항목
    personality: str = "중립"
    drinking: str = "보통"
    gender: str = ""  # 남/여
    # 추가 정보
    opinion: str = ""
    recommendation_score: int = 5  # 1-10 추천점수
    must_hire: bool = False
    never_hire: bool = False
    skip_eval: bool = False


@router.get("/teams")
async def get_teams(request: Request):
    """사용 가능한 조 목록 조회"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    return {
        "my_team": team_id,
        "my_role": role,
        "team_info": TEAM_MEMBERS.get(team_id, {})
    }


@router.get("/schedule")
async def get_schedule(request: Request):
    """면접 일정 조회"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    return {
        "schedule": INTERVIEW_SCHEDULE,
        "criteria": EVALUATION_CRITERIA,
        "team_id": team_id,
        "role": role,
        "evaluator": user.name if user.name != "유" else "유한음"
    }


@router.get("/evaluations")
async def get_evaluations(request: Request, evaluator: Optional[str] = None):
    """평가 데이터 조회 (본인 조 데이터만)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    data = load_team_evaluations(team_id)
    evaluations = data.get("evaluations", {})
    
    if evaluator:
        filtered = {k: v for k, v in evaluations.items() if v.get("evaluator") == evaluator}
        return {"evaluations": filtered, "team_id": team_id}
    
    return {"evaluations": evaluations, "team_id": team_id}


@router.get("/candidate/{name}")
async def get_candidate_info(name: str, request: Request):
    """지원자 정보 및 평가 조회 (본인 조 데이터만)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    pdf_info = find_candidate_pages(name)
    
    data = load_team_evaluations(team_id)
    evaluations = data.get("evaluations", {})
    
    candidate_evals = {}
    for key, val in evaluations.items():
        if val.get("candidate_name") == name:
            evaluator = val.get("evaluator", "unknown")
            candidate_evals[evaluator] = val
    
    return {
        "name": name,
        "team_id": team_id,
        "pdf_info": pdf_info.get("info") if pdf_info else None,
        "pdf_pages": {"start": pdf_info["start_page"], "end": pdf_info["end_page"]} if pdf_info else None,
        "evaluations": candidate_evals
    }


@router.get("/pdf/{name}")
async def get_candidate_pdf(name: str, page: Optional[int] = None, request: Request = None):
    """지원자 PDF 페이지 이미지 반환"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        # pdf_parser의 get_candidate_pdf_pages 사용 (권성주, 김여원 자동 처리)
        images = get_candidate_pdf_pages(name, start_page=page, max_pages=3)
        
        if not images:
            return {"name": name, "images": [], "error": "지원서를 찾을 수 없습니다"}
        
        return {"name": name, "images": images}
    
    except Exception as e:
        print(f"PDF 로드 오류 ({name}): {e}")
        return {"name": name, "images": [], "error": str(e)}


@router.post("/evaluate")
async def submit_evaluation(eval_data: EvaluationCreate, request: Request):
    """평가 제출 (본인 조 데이터로 저장)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    for score in [eval_data.language, eval_data.time_availability, eval_data.team_fit, 
                  eval_data.kuba_passion, eval_data.sociability]:
        if score < 1 or score > 5:
            raise HTTPException(status_code=400, detail="점수는 1-5점 사이여야 합니다")
    
    if eval_data.recommendation_score < 1 or eval_data.recommendation_score > 10:
        raise HTTPException(status_code=400, detail="추천점수는 1-10점 사이여야 합니다")
    
    # 총점 계산: team_fit는 2배로 계산 (2, 4, 6, 8, 10)
    total = (eval_data.language + eval_data.time_availability + (eval_data.team_fit * 2) + 
             eval_data.kuba_passion + eval_data.sociability)
    avg = total / 6  # 6개 항목 (조적합성 2배)
    
    data = load_team_evaluations(team_id)
    
    key = f"{eval_data.candidate_name}_{eval_data.evaluator}"
    
    data["evaluations"][key] = {
        "candidate_name": eval_data.candidate_name,
        "date": eval_data.date,
        "evaluator": eval_data.evaluator,
        "language": eval_data.language,
        "time_availability": eval_data.time_availability,
        "team_fit": eval_data.team_fit,
        "kuba_passion": eval_data.kuba_passion,
        "sociability": eval_data.sociability,
        "personality": eval_data.personality,
        "drinking": eval_data.drinking,
        "total": total,
        "average": round(avg, 2),
        "recommendation_score": eval_data.recommendation_score,
        "opinion": eval_data.opinion,
        "must_hire": eval_data.must_hire,
        "never_hire": eval_data.never_hire,
        "skip_eval": eval_data.skip_eval,
        "updated_at": datetime.now().isoformat()
    }
    
    save_team_evaluations(team_id, data)
    
    return {"success": True, "total": total, "average": avg, "team_id": team_id}


def get_all_candidate_names() -> list:
    """면접 스케줄에서 모든 지원자 이름 추출"""
    all_names = []
    for date_key, date_data in INTERVIEW_SCHEDULE.items():
        for slot in date_data.get("slots", []):
            for name in slot.get("candidates", []):
                if name not in all_names:
                    all_names.append(name)
    return all_names


@router.get("/summary")
async def get_summary(request: Request):
    """전체 평가 요약 (본인 조 데이터만, 미평가 지원자도 포함)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    data = load_team_evaluations(team_id)
    evaluations = data.get("evaluations", {})
    
    # 모든 지원자 이름 가져오기
    all_names = get_all_candidate_names()
    
    candidates = {}
    
    # 먼저 모든 지원자를 빈 상태로 초기화
    for name in all_names:
        candidates[name] = {
            "evaluations": [],
            "total_avg": 0,
            "recommendation_avg": 0,
            "must_hire_count": 0,
            "never_hire_count": 0,
            "gender": "",
            "reapply": "",
            "personality": "",
            "drinking": "",
            "eval_count": 0
        }
    
    # 평가 데이터 병합
    for key, val in evaluations.items():
        # skip_eval이면 해당 평가자의 평가 제외
        if val.get("skip_eval"):
            continue
            
        name = val.get("candidate_name")
        if name not in candidates:
            candidates[name] = {
                "evaluations": [],
                "total_avg": 0,
                "recommendation_avg": 0,
                "must_hire_count": 0,
                "never_hire_count": 0,
                "gender": "",
                "reapply": "",
                "personality": "",
                "drinking": "",
                "eval_count": 0
            }
        
        candidates[name]["evaluations"].append(val)
        if val.get("must_hire"):
            candidates[name]["must_hire_count"] += 1
        if val.get("never_hire"):
            candidates[name]["never_hire_count"] += 1
        
        # 성별, 성격, 주량 정보 (최신 값 사용)
        if val.get("gender"):
            candidates[name]["gender"] = val.get("gender")
        if val.get("personality"):
            candidates[name]["personality"] = val.get("personality")
        if val.get("drinking"):
            candidates[name]["drinking"] = val.get("drinking")
    
    for name, info in candidates.items():
        evals = info["evaluations"]
        info["eval_count"] = len(evals)
        
        if evals:
            # 1명만 평가했으면 평균 내지 않음
            if len(evals) == 1:
                info["total_avg"] = evals[0].get("average", 0)
                info["recommendation_avg"] = evals[0].get("recommendation_score", 5)
            else:
                # 2명 이상이면 평균
                total_avg = sum(e.get("average", 0) for e in evals) / len(evals)
                rec_scores = [e.get("recommendation_score", 5) for e in evals]
                rec_avg = sum(rec_scores) / len(rec_scores) if rec_scores else 5
                info["total_avg"] = round(total_avg, 2)
                info["recommendation_avg"] = round(rec_avg, 2)
            
            # 점수 상세 (조장/부장 각각)
            info["score_details"] = []
            for e in evals:
                info["score_details"].append({
                    "evaluator": e.get("evaluator"),
                    "average": e.get("average", 0),
                    "recommendation_score": e.get("recommendation_score", 5),
                    "language": e.get("language", 3),
                    "time_availability": e.get("time_availability", 3),
                    "team_fit": e.get("team_fit", 3),
                    "kuba_passion": e.get("kuba_passion", 3),
                    "sociability": e.get("sociability", 3),
                    "opinion": e.get("opinion", ""),
                    "must_hire": e.get("must_hire", False),
                    "never_hire": e.get("never_hire", False),
                    "skip_eval": e.get("skip_eval", False),
                    "gender": e.get("gender", ""),
                    "personality": e.get("personality", ""),
                    "drinking": e.get("drinking", "")
                })
        else:
            info["score_details"] = []
    
    # 7조 summary_data 로드하여 성별/재지원 정보 병합
    team7_summary = load_summary_data(7)
    if team7_summary and "candidates" in team7_summary:
        for name, info in candidates.items():
            if name in team7_summary["candidates"]:
                team7_data = team7_summary["candidates"][name]
                # 성별, 재지원 정보가 없으면 7조 데이터 사용
                if not info.get("gender") and team7_data.get("gender"):
                    info["gender"] = team7_data["gender"]
                if not info.get("reapply") and team7_data.get("reapply"):
                    info["reapply"] = team7_data["reapply"]
    
    # 정렬: 절대안뽑음 없고, 추천점수 높은 순
    sorted_candidates = sorted(
        candidates.items(),
        key=lambda x: (
            -x[1]["never_hire_count"],  # 절대안뽑음 적은 순
            x[1]["must_hire_count"],     # 필수채용 많은 순
            x[1]["recommendation_avg"],   # 추천점수 높은 순
            x[1]["total_avg"]             # 평균점수 높은 순
        ),
        reverse=True
    )
    
    # 순위 추가
    result = []
    for rank, (name, info) in enumerate(sorted_candidates, 1):
        result.append({
            "rank": rank,
            "name": name,
            **info
        })
    
    return {"summary": result, "team_id": team_id}


# ========== 종합탭 성별/순위 데이터 관리 ==========

def get_summary_data_file(team_id: int) -> str:
    """조별 종합 데이터 파일 경로"""
    os.makedirs(INTERVIEW_DIR, exist_ok=True)
    return os.path.join(INTERVIEW_DIR, f"summary_data_{team_id}.json")


def load_summary_data(team_id: int) -> dict:
    """조별 종합 데이터 로드 (성별, 순위, PDF정보)"""
    filepath = get_summary_data_file(team_id)
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return {"candidates": {}}


def save_summary_data(team_id: int, data: dict):
    """조별 종합 데이터 저장"""
    filepath = get_summary_data_file(team_id)
    os.makedirs(INTERVIEW_DIR, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@router.post("/summary/update")
async def update_summary_item(request: Request):
    """성별, 순위 등 종합탭 데이터 업데이트"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        body = await request.json()
        name = body.get("name")
        if not name:
            return {"success": False, "error": "이름 필요"}
        
        data = load_summary_data(team_id)
        if name not in data["candidates"]:
            data["candidates"][name] = {}
        
        # 업데이트할 필드만 적용
        if "gender" in body:
            data["candidates"][name]["gender"] = body["gender"]
        if "rank" in body:
            data["candidates"][name]["rank"] = body["rank"]
        if "student_id" in body:
            data["candidates"][name]["student_id"] = body["student_id"]
        if "major" in body:
            data["candidates"][name]["major"] = body["major"]
        if "birth_date" in body:
            data["candidates"][name]["birth_date"] = body["birth_date"]
        if "reapply" in body:
            data["candidates"][name]["reapply"] = body["reapply"]
        if "media" in body:
            data["candidates"][name]["media"] = body["media"]
        if "grade" in body:
            data["candidates"][name]["grade"] = body["grade"]
        if "memo" in body:
            data["candidates"][name]["memo"] = body["memo"]
        
        save_summary_data(team_id, data)
        return {"success": True, "data": data["candidates"][name]}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.post("/summary/update-ranks")
async def update_all_ranks(request: Request):
    """순위 일괄 업데이트"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        body = await request.json()
        rankings = body.get("rankings", [])  # [{name, rank}, ...]
        
        data = load_summary_data(team_id)
        for item in rankings:
            name = item.get("name")
            rank = item.get("rank")
            if name:
                if name not in data["candidates"]:
                    data["candidates"][name] = {}
                data["candidates"][name]["rank"] = rank
        
        save_summary_data(team_id, data)
        return {"success": True, "count": len(rankings)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/wishlist")
async def get_wishlist(request: Request):
    """희망 조원 리스트 조회"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    data = load_summary_data(team_id)
    return {"success": True, "wishlist": data.get("wishlist", [])}


@router.post("/wishlist/update")
async def update_wishlist(request: Request):
    """희망 조원 리스트 업데이트"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        body = await request.json()
        wishlist = body.get("wishlist", [])
        
        data = load_summary_data(team_id)
        data["wishlist"] = wishlist
        save_summary_data(team_id, data)
        return {"success": True, "count": len(wishlist)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.get("/summary/extra-data")
async def get_summary_extra_data(request: Request):
    """종합탭 추가 데이터 (성별, 순위, PDF정보)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    data = load_summary_data(team_id)
    return {"success": True, "candidates": data.get("candidates", {})}


@router.get("/pdf-info/{name}")
async def get_pdf_info(name: str, request: Request):
    """PDF에서 지원자 정보 추출 (학과, 학번, 생년월일)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        from app.utils.pdf_parser import extract_candidate_info_from_pdf
        info = extract_candidate_info_from_pdf(name)
        return {"success": True, "info": info}
    except Exception as e:
        return {"success": False, "error": str(e)}


@router.delete("/evaluation/{candidate_name}/{evaluator}")
async def delete_evaluation(candidate_name: str, evaluator: str, request: Request):
    """평가 삭제 (본인 조 데이터만)"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    data = load_team_evaluations(team_id)
    key = f"{candidate_name}_{evaluator}"
    
    if key in data["evaluations"]:
        del data["evaluations"][key]
        save_team_evaluations(team_id, data)
        return {"success": True}
    
    raise HTTPException(status_code=404, detail="평가를 찾을 수 없습니다")


@router.post("/rebuild-cache")
async def rebuild_pdf_cache(request: Request):
    """PDF 캐시 재생성"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        from app.utils.pdf_parser import build_candidate_index
        candidates = build_candidate_index()
        return {"success": True, "count": len(candidates)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/save-to-draft")
async def save_to_draft(request: Request):
    """종합 순위를 드래프트 데이터로 저장"""
    user = get_current_user(request)
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="면접관만 접근 가능합니다")
    
    try:
        body = await request.json()
        ranking = body.get("ranking", [])
        
        if not ranking:
            return {"success": False, "message": "저장할 순위가 없습니다."}
        
        # 평가 데이터 로드
        data = load_team_evaluations(team_id)
        evaluations = data.get("evaluations", {})
        
        # 드래프트용 CSV 파일에 저장
        from app.database import load_csv, save_csv
        import pandas as pd
        
        df = load_csv("draft_applicants")
        
        # 현재 날짜/시간
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 순위 데이터 생성
        new_rows = []
        for item in ranking:
            name = item.get("name", "")
            rank = item.get("rank", 0)
            
            # 평가 데이터에서 추가 정보 가져오기
            eval_data = None
            for key, val in evaluations.items():
                if val.get("candidate_name") == name and not val.get("skip_eval"):
                    eval_data = val
                    break
            
            row = {
                "이름": name,
                "순위": rank,
                "성별": eval_data.get("gender", "") if eval_data else "",
                "학년": "",
                "학과": "",
                "상태": "대기",
                "주량": eval_data.get("drinking", "") if eval_data else "",
                "면접_태도": eval_data.get("average", 0) if eval_data else 0,
                "적극성": eval_data.get("kuba_passion", 3) if eval_data else 3,
                "첫인상": eval_data.get("sociability", 3) if eval_data else 3,
                "총점": eval_data.get("recommendation_score", 5) if eval_data else 5,
                "평가조": team_id,
                "저장시간": now
            }
            new_rows.append(row)
        
        # 기존 데이터에 추가 (같은 조의 기존 데이터는 교체)
        if not df.empty and "평가조" in df.columns:
            df = df[df["평가조"] != team_id]  # 해당 조 데이터 삭제
        
        new_df = pd.DataFrame(new_rows)
        df = pd.concat([df, new_df], ignore_index=True)
        
        save_csv("draft_applicants", df)
        
        return {"success": True, "message": f"{len(ranking)}명 저장 완료", "count": len(ranking)}
    
    except Exception as e:
        print(f"Draft save error: {e}")
        return {"success": False, "message": str(e)}


@router.get("/portrait/{name}")
async def get_portrait(name: str, request: Request):
    """지원자 증명사진 반환"""
    try:
        portrait = get_candidate_portrait(name)
        if portrait:
            return {"success": True, "portrait": portrait}
        else:
            return {"success": False, "portrait": None}
    except Exception as e:
        return {"success": False, "error": str(e)}


# 피드백 평가 데이터 (조원면접 피드백 PDF에서 추출)
FEEDBACK_FILE = os.path.join(DATA_DIR, "feedback_evaluations.json")

@router.get("/feedback")
async def get_feedback_data(request: Request):
    """조원면접 피드백 데이터 반환 (운영진 평가 성적)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="접근 권한 없음")
    
    try:
        if os.path.exists(FEEDBACK_FILE):
            with open(FEEDBACK_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            # Convert to dict keyed by name for easy lookup
            feedback_dict = {}
            for item in data:
                feedback_dict[item['name']] = {
                    'name': item['name'],
                    'dept': item.get('dept', ''),
                    'slot': item.get('slot', ''),
                    'reapply': item.get('reapply', ''),
                    'media': item.get('media', ''),
                    'feedback': item.get('feedback', ''),
                    'english': item.get('english', ''),
                    'grades': item.get('grades', {}),
                    'total_score': item.get('total_score', 0),
                    'grade_count': item.get('grade_count', 0),
                    'avg_score': item.get('avg_score', 0)
                }
            return {"success": True, "feedback": feedback_dict}
        else:
            return {"success": False, "message": "피드백 데이터 없음"}
    except Exception as e:
        return {"success": False, "error": str(e)}

