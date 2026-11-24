"""
KUBA 공식 일정 관리 API
- JSON 파일 기반 CRUD
- 운영진(admin/leader)만 수정 가능
- 캘린더와 자동 연동
"""
import json
from pathlib import Path
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse

from app.auth.dependencies import get_current_user, User
from app.config import DATA_DIR

router = APIRouter(prefix="/api/kuba-schedules", tags=["kuba-schedules"])

SCHEDULE_FILE = DATA_DIR / "kuba_schedules.json"


def _load_schedules() -> list:
    """JSON 파일에서 일정 로드"""
    if not SCHEDULE_FILE.exists():
        return []
    try:
        with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, Exception):
        return []


def _save_schedules(schedules: list):
    """일정을 JSON 파일에 저장"""
    SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)


def _next_id(schedules: list) -> int:
    """다음 ID 생성"""
    if not schedules:
        return 1
    return max(s.get("id", 0) for s in schedules) + 1


@router.get("/")
async def get_schedules(request: Request):
    """전체 일정 목록 조회 (로그인 사용자)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})

    schedules = _load_schedules()
    return {"schedules": schedules}


@router.post("/")
async def add_schedule(request: Request):
    """일정 추가 (운영진/조장만)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
    if not (user.is_admin or user.is_leader or user.is_deputy):
        return JSONResponse(status_code=403, content={"error": "운영진만 일정을 추가할 수 있습니다"})

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "잘못된 요청"})

    schedules = _load_schedules()
    new_id = _next_id(schedules)

    new_schedule = {
        "id": new_id,
        "name": body.get("name", ""),
        "name_en": body.get("name_en", ""),
        "date": body.get("date", ""),
        "start_date": body.get("start_date", ""),
        "end_date": body.get("end_date") or None,
        "detail": body.get("detail", ""),
        "detail_en": body.get("detail_en", ""),
        "penalty_late": body.get("penalty_late"),
        "penalty_absent": body.get("penalty_absent"),
        "badge": body.get("badge", "kuba"),
        "event_type": body.get("event_type", "kuba"),
    }

    # penalty 값 변환
    for key in ("penalty_late", "penalty_absent"):
        val = new_schedule[key]
        if val is not None and val != "":
            try:
                new_schedule[key] = float(val)
            except (ValueError, TypeError):
                new_schedule[key] = None
        else:
            new_schedule[key] = None

    schedules.append(new_schedule)
    _save_schedules(schedules)

    return {"success": True, "schedule": new_schedule}


@router.put("/{schedule_id}")
async def update_schedule(schedule_id: int, request: Request):
    """일정 수정 (운영진/조장만)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
    if not (user.is_admin or user.is_leader or user.is_deputy):
        return JSONResponse(status_code=403, content={"error": "운영진만 일정을 수정할 수 있습니다"})

    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "잘못된 요청"})

    schedules = _load_schedules()
    target = None
    for s in schedules:
        if s.get("id") == schedule_id:
            target = s
            break

    if not target:
        return JSONResponse(status_code=404, content={"error": "일정을 찾을 수 없습니다"})

    # 업데이트 가능한 필드
    updatable = ["name", "name_en", "date", "start_date", "end_date",
                 "detail", "detail_en", "penalty_late", "penalty_absent",
                 "badge", "event_type"]
    for key in updatable:
        if key in body:
            target[key] = body[key]

    # penalty 값 변환
    for key in ("penalty_late", "penalty_absent"):
        val = target.get(key)
        if val is not None and val != "":
            try:
                target[key] = float(val)
            except (ValueError, TypeError):
                target[key] = None
        else:
            target[key] = None

    # end_date 빈 값 처리
    if target.get("end_date") == "":
        target["end_date"] = None

    _save_schedules(schedules)

    return {"success": True, "schedule": target}


@router.delete("/{schedule_id}")
async def delete_schedule(schedule_id: int, request: Request):
    """일정 삭제 (운영진/조장만)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
    if not (user.is_admin or user.is_leader or user.is_deputy):
        return JSONResponse(status_code=403, content={"error": "운영진만 일정을 삭제할 수 있습니다"})

    schedules = _load_schedules()
    new_schedules = [s for s in schedules if s.get("id") != schedule_id]

    if len(new_schedules) == len(schedules):
        return JSONResponse(status_code=404, content={"error": "일정을 찾을 수 없습니다"})

    _save_schedules(new_schedules)

    return {"success": True, "message": "일정이 삭제되었습니다"}
