"""
공식행사 관리 API
- 행사별 관리 (조원OT, 전체OT, 응원OT, Field Day, ISF, 고연전)
- 스태프 관리 (체크리스트, 배치, QR 출퇴근)
- 물품/자산 관리 (비품, 예산)
- 사후 피드백 (설문, 갤러리)
"""
import json
import imghdr
import os
import re
import uuid
import base64
import hashlib
import hmac
import html as html_mod
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, Request, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.auth.dependencies import get_current_user
from app.config import COHORT, DATA_DIR as ROOT_DATA_DIR, SECRET_KEY, UPLOADS_DIR

router = APIRouter(prefix="/api/official-events", tags=["official-events"])

DATA_DIR = ROOT_DATA_DIR / "official_events"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UPLOAD_DIR = UPLOADS_DIR / "official_events"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ========== 행사 목록 ==========
EVENT_TYPES = [
    {"id": "crew-ot", "name": "조원OT", "icon": ""},
    {"id": "total-ot", "name": "전체OT", "icon": ""},
    {"id": "cheer-ot", "name": "응원OT", "icon": ""},
    {"id": "field-day", "name": "Field Day", "icon": ""},
    {"id": "isf", "name": "ISF", "icon": ""},
    {"id": "ko-yon-games", "name": "고연전", "icon": ""},
]

# ========== 보안 유틸 ==========

# 허용된 event_id 목록 (white-list, path traversal 방지)
VALID_EVENT_IDS = {et["id"] for et in EVENT_TYPES}

_SAFE_ID_RE = re.compile(r'^[a-zA-Z0-9_-]{1,40}$')
_MAX_STR_LEN = 500
_MAX_TEXT_LEN = 5000
_MAX_JSON_SIZE = 1_000_000  # 1MB
_MAX_UPLOAD_SIZE = 10_000_000
_ALLOWED_IMAGE_TYPES = {"jpeg": "jpg", "png": "png", "gif": "gif", "webp": "webp"}

def _validate_event_id(event_id: str):
    """event_id path traversal / injection 방지"""
    if not _SAFE_ID_RE.match(event_id):
        raise HTTPException(status_code=400, detail="잘못된 행사 ID 형식")
    if event_id not in VALID_EVENT_IDS:
        raise HTTPException(status_code=404, detail="존재하지 않는 행사")

def _sanitize(val, max_len: int = _MAX_STR_LEN) -> str:
    """문자열 sanitize: XSS 및 injection 방지"""
    if val is None:
        return ""
    s = str(val).strip()
    # HTML 태그 제거 (XSS)
    s = html_mod.escape(s)
    # 제어문자 제거
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', s)
    return s[:max_len]

def _sanitize_dict(d: dict, text_fields: set = None) -> dict:
    """딕셔너리 값 재귀적 sanitize"""
    if not isinstance(d, dict):
        return d
    result = {}
    text_fields = text_fields or set()
    for k, v in d.items():
        if isinstance(v, str):
            ml = _MAX_TEXT_LEN if k in text_fields else _MAX_STR_LEN
            result[k] = _sanitize(v, ml)
        elif isinstance(v, dict):
            result[k] = _sanitize_dict(v, text_fields)
        elif isinstance(v, list):
            result[k] = [_sanitize_dict(x, text_fields) if isinstance(x, dict) else (_sanitize(x) if isinstance(x, str) else x) for x in v]
        else:
            result[k] = v
    return result

def _validate_coord(val) -> float:
    """좌표 값 검증 (lat/lng)"""
    try:
        f = float(val)
    except (TypeError, ValueError):
        return 0.0
    if not (-90 <= f <= 180):
        return 0.0
    return round(f, 8)

def _validate_zone_path(path) -> list:
    """폴리곤 path 검증 [{lat, lng}, ...]"""
    if not isinstance(path, list):
        return []
    result = []
    for pt in path[:100]:  # 최대 100 points
        if isinstance(pt, dict):
            result.append({
                "lat": _validate_coord(pt.get("lat", 0)),
                "lng": _validate_coord(pt.get("lng", 0))
            })
    return result

async def _parse_body(request: Request) -> dict:
    """요청 바디 파싱 + 크기 제한"""
    body = await request.body()
    if len(body) > _MAX_JSON_SIZE:
        raise HTTPException(status_code=413, detail="요청 크기 초과 (최대 1MB)")
    try:
        return json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="잘못된 JSON 형식")


def _validate_image_upload(content: bytes) -> str:
    if not content:
        raise HTTPException(status_code=400, detail="빈 파일은 업로드할 수 없습니다")
    if len(content) > _MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="파일 크기 초과 (최대 10MB)")

    detected = imghdr.what(None, h=content)
    ext = _ALLOWED_IMAGE_TYPES.get(detected)
    if not ext:
        raise HTTPException(status_code=400, detail="유효한 이미지 파일만 업로드 가능합니다")
    return ext


def _validate_image_or_pdf_upload(content: bytes) -> str:
    if not content:
        raise HTTPException(status_code=400, detail="빈 파일은 업로드할 수 없습니다")
    if len(content) > _MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="파일 크기 초과 (최대 10MB)")
    if content.startswith(b"%PDF-"):
        return "pdf"
    return _validate_image_upload(content)

# ========== 데이터 유틸 ==========
def _event_file(event_id: str) -> Path:
    # event_id는 _validate_event_id에서 검증됨
    return DATA_DIR / f"{event_id}.json"

def _load_event(event_id: str) -> dict:
    _validate_event_id(event_id)
    fp = _event_file(event_id)
    if fp.exists():
        try:
            with open(fp, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            # 파일 손상 시 빈 데이터 반환
            import logging
            logging.error(f"[OE] 파일 로드 오류 {event_id}: {e}")
            return _default_event(event_id)
    return _default_event(event_id)

def _default_event(event_id: str) -> dict:
    return {
        "id": event_id,
        "info": {"date": "", "time": "", "location": "", "description": "", "notes": ""},
        "timeline": [],
        "staff": [],
        "staff_checklist": [],
        "zones": [],
        "inventory": [],
        "budget": [],
        "budget_allocation": [],
        "surveys": [],
        "gallery": [],
        "qr_records": [],
        "attendance_records": [],
        "countries": [],
    }

def _save_event(event_id: str, data: dict):
    _validate_event_id(event_id)
    fp = _event_file(event_id)
    # 원자적 쓰기 (쓰기 도중 서버 크래시 대비)
    tmp = fp.with_name(f"{fp.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(fp)
    except IOError as e:
        if tmp.exists():
            tmp.unlink()
        raise HTTPException(status_code=500, detail="데이터 저장 실패")


_event_locks: dict[str, threading.RLock] = {}
_event_locks_guard = threading.Lock()


def _get_event_lock(event_id: str) -> threading.RLock:
    with _event_locks_guard:
        return _event_locks.setdefault(event_id, threading.RLock())


@contextmanager
def _event_transaction(event_id: str):
    """같은 행사의 읽기-수정-저장을 프로세스 간 직렬화합니다."""
    _validate_event_id(event_id)
    lock_path = _event_file(event_id).with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _get_event_lock(event_id):
        with open(lock_path, "a+b") as lock_file:
            if os.name == "nt":
                import msvcrt
                lock_file.seek(0)
                if lock_file.read(1) == b"":
                    lock_file.write(b"0")
                    lock_file.flush()
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                data = _load_event(event_id)
                yield data
            except Exception:
                raise
            else:
                _save_event(event_id, data)
            finally:
                if os.name == "nt":
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

def _require_admin(user):
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if user.role not in ("admin", "leader", "deputy") and "부장" not in (user.position or ""):
        raise HTTPException(status_code=403, detail="운영진 권한 필요")


# ========== 행사 목록 / 기본정보 ==========

@router.get("/types")
async def get_event_types(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    return {"events": EVENT_TYPES}


@router.get("/my-events")
async def get_my_events(request: Request):
    """현재 사용자가 스태프로 배정된 행사 목록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    my_events = []
    for et in EVENT_TYPES:
        data = _load_event(et["id"])
        staff_list = data.get("staff", [])
        my_staff = [s for s in staff_list if s.get("name") == user.name]
        if my_staff:
            my_events.append({
                "event": et,
                "info": data.get("info", {}),
                "my_role": my_staff[0].get("role", ""),
                "my_zone": my_staff[0].get("zone", ""),
                "my_tasks": [
                    c for c in data.get("staff_checklist", [])
                    if c.get("assigned_to") == user.name or c.get("assigned_to") == "전체"
                ],
                "timeline": data.get("timeline", []),
            })
    
    return {"events": my_events}


@router.get("/{event_id}")
async def get_event(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return data


@router.post("/{event_id}/info")
async def update_event_info(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["info"] = {
        "date": body.get("date", ""),
        "time": body.get("time", ""),
        "location": body.get("location", ""),
        "description": body.get("description", ""),
        "notes": body.get("notes", ""),
    }
    _save_event(event_id, data)
    return {"success": True}


# ========== 타임라인 ==========

@router.get("/{event_id}/timeline")
async def get_timeline(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"timeline": data.get("timeline", [])}


@router.post("/{event_id}/timeline")
async def update_timeline(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["timeline"] = body.get("timeline", [])
    _save_event(event_id, data)
    return {"success": True}


# ========== 스태프 관리 ==========

@router.get("/{event_id}/staff")
async def get_staff(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"staff": data.get("staff", [])}


@router.post("/{event_id}/staff")
async def update_staff(event_id: str, request: Request):
    """스태프 목록 전체 업데이트 (추가/삭제/수정)"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["staff"] = body.get("staff", [])
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/staff/add")
async def add_staff(event_id: str, request: Request):
    """개별 스태프 추가"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    try:
        bp = float(body.get("bonus_points", 0.5))
        bp = max(0, min(bp, 10))
    except (ValueError, TypeError):
        bp = 0.5
    staff_entry = {
        "id": str(uuid.uuid4())[:8],
        "name": _sanitize(body.get("name", ""), 50),
        "group": _sanitize(body.get("group", ""), 20),
        "role": _sanitize(body.get("role", ""), 100),
        "zone": _sanitize(body.get("zone", ""), 50),
        "phone": _sanitize(body.get("phone", ""), 20),
        "checked_in": False,
        "check_in_time": "",
        "checked_out": False,
        "check_out_time": "",
        "tasks_completed": [],
        "bonus_points": bp,
    }
    data.setdefault("staff", []).append(staff_entry)
    _save_event(event_id, data)
    return {"success": True, "staff": staff_entry}


@router.delete("/{event_id}/staff/{staff_id}")
async def remove_staff(event_id: str, staff_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["staff"] = [s for s in data.get("staff", []) if s.get("id") != staff_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 스태프 체크리스트 ==========

@router.get("/{event_id}/checklist")
async def get_checklist(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"checklist": data.get("staff_checklist", [])}


@router.post("/{event_id}/checklist")
async def update_checklist(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["staff_checklist"] = body.get("checklist", [])
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/checklist/toggle")
async def toggle_checklist_item(event_id: str, request: Request):
    """체크리스트 항목 완료/미완료 토글 (스태프용)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    body = await _parse_body(request)
    item_id = body.get("item_id")
    data = _load_event(event_id)
    for item in data.get("staff_checklist", []):
        if item.get("id") == item_id:
            item["completed"] = not item.get("completed", False)
            item["completed_by"] = user.name if item["completed"] else ""
            item["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M") if item["completed"] else ""
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== QR 출퇴근 ==========

_QR_TYPES = {"check_in", "check_out"}


def _validate_qr_type(qr_type: str) -> str:
    if qr_type not in _QR_TYPES:
        raise HTTPException(status_code=400, detail="잘못된 QR 유형입니다")
    return qr_type


def _qr_code(event_id: str, qr_type: str, moment: datetime) -> str:
    block = moment.strftime("%Y%m%d%H") + str(moment.minute // 5)
    payload = f"{event_id}:{qr_type}:{block}:kuba{COHORT}".encode()
    return hmac.new(SECRET_KEY.encode(), payload, hashlib.sha256).hexdigest()[:12]

@router.get("/{event_id}/qr/generate")
async def generate_qr(event_id: str, request: Request, qr_type: str = "check_in"):
    """QR 인증 코드 생성 (운영진 전용)"""
    user = get_current_user(request)
    _require_admin(user)
    _validate_event_id(event_id)
    qr_type = _validate_qr_type(qr_type)
    now = datetime.now()
    return {"code": _qr_code(event_id, qr_type, now), "type": qr_type, "event_id": event_id, "expires_in": "5분"}


@router.post("/{event_id}/qr/verify")
async def verify_qr(event_id: str, request: Request):
    """QR 인증 확인 (스태프용)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    body = await _parse_body(request)
    code = body.get("code", "")
    qr_type = _validate_qr_type(body.get("type", "check_in"))

    now = datetime.now()
    valid = any(
        hmac.compare_digest(code, _qr_code(event_id, qr_type, now + timedelta(minutes=offset)))
        for offset in (0, -5)
    )

    if not valid:
        raise HTTPException(status_code=400, detail="유효하지 않거나 만료된 QR 코드입니다")

    with _event_transaction(event_id) as data:
        staff = next((s for s in data.get("staff", []) if s.get("name") == user.name), None)
        if not staff:
            raise HTTPException(status_code=403, detail="이 행사의 등록 스태프만 인증할 수 있습니다")
        if qr_type == "check_out" and not staff.get("checked_in"):
            raise HTTPException(status_code=409, detail="출근 인증 후 퇴근 인증을 진행해주세요")
        if qr_type == "check_in":
            staff["checked_in"] = True
            staff["check_in_time"] = now.strftime("%H:%M")
        else:
            staff["checked_out"] = True
            staff["check_out_time"] = now.strftime("%H:%M")
        data.setdefault("qr_records", []).append({
            "name": user.name,
            "type": qr_type,
            "time": now.strftime("%Y-%m-%d %H:%M"),
        })
    return {"success": True, "message": f"{'출근' if qr_type == 'check_in' else '퇴근'} 인증 완료"}


# ========== 구역/배치 관리 ==========

@router.get("/{event_id}/zones")
async def get_zones(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"zones": data.get("zones", [])}


@router.post("/{event_id}/zones")
async def update_zones(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    raw_zones = body.get("zones", [])
    if not isinstance(raw_zones, list) or len(raw_zones) > 50:
        raise HTTPException(status_code=400, detail="구역은 최대 50개")
    sanitized = []
    for z in raw_zones:
        if not isinstance(z, dict):
            continue
        sanitized.append({
            "id": _sanitize(z.get("id", str(uuid.uuid4())[:8]), 20),
            "name": _sanitize(z.get("name", ""), 100),
            "description": _sanitize(z.get("description", ""), _MAX_TEXT_LEN),
            "equipment": _sanitize(z.get("equipment", ""), _MAX_STR_LEN),
            "lat": _validate_coord(z.get("lat", 0)),
            "lng": _validate_coord(z.get("lng", 0)),
            "path": _validate_zone_path(z.get("path", [])),
            "color": _sanitize(z.get("color", "#4A90E2"), 20),
            "type": _sanitize(z.get("type", "marker"), 10),  # marker | polygon
        })
    data["zones"] = sanitized
    _save_event(event_id, data)
    return {"success": True}


# ========== 물품 관리 ==========

@router.get("/{event_id}/inventory")
async def get_inventory(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"inventory": data.get("inventory", [])}


@router.post("/{event_id}/inventory")
async def update_inventory(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["inventory"] = body.get("inventory", [])
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/inventory/add")
async def add_inventory_item(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    try:
        tq = max(0, int(body.get("total_qty", 0)))
    except (ValueError, TypeError):
        tq = 0
    try:
        aq = max(0, int(body.get("available_qty", 0)))
    except (ValueError, TypeError):
        aq = 0
    _VALID_STATUS = {"보유", "불출", "반납완료", "분실"}
    raw_status = body.get("status", "보유")
    item = {
        "id": str(uuid.uuid4())[:8],
        "name": _sanitize(body.get("name", ""), 100),
        "category": _sanitize(body.get("category", "기타"), 50),
        "total_qty": tq,
        "available_qty": aq,
        "location": _sanitize(body.get("location", ""), 100),
        "status": raw_status if raw_status in _VALID_STATUS else "보유",
        "notes": _sanitize(body.get("notes", ""), 500),
    }
    data.setdefault("inventory", []).append(item)
    _save_event(event_id, data)
    return {"success": True, "item": item}


@router.delete("/{event_id}/inventory/{item_id}")
async def delete_inventory_item(event_id: str, item_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["inventory"] = [i for i in data.get("inventory", []) if i.get("id") != item_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 예산/지출 관리 ==========

@router.get("/{event_id}/budget")
async def get_budget(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"budget": data.get("budget", [])}


@router.post("/{event_id}/budget/add")
async def add_budget_item(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    try:
        amt = int(body.get("amount", 0))
    except (ValueError, TypeError):
        amt = 0
    raw_date = _sanitize(body.get("date", datetime.now().strftime("%Y-%m-%d")), 10)
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', raw_date):
        raw_date = datetime.now().strftime("%Y-%m-%d")
    raw_url = body.get("receipt_url", "")
    if raw_url and not raw_url.startswith(("/uploads/", "https://", "http://")):
        raw_url = ""
    item = {
        "id": str(uuid.uuid4())[:8],
        "description": _sanitize(body.get("description", ""), 300),
        "amount": amt,
        "category": _sanitize(body.get("category", "기타"), 50),
        "paid_by": _sanitize(body.get("paid_by", user.name), 50),
        "receipt_url": _sanitize(raw_url, 500),
        "approved": False,
        "approved_by": "",
        "date": raw_date,
        "notes": _sanitize(body.get("notes", ""), 500),
    }
    data.setdefault("budget", []).append(item)
    _save_event(event_id, data)
    return {"success": True, "item": item}


@router.post("/{event_id}/budget/{item_id}/approve")
async def approve_budget(event_id: str, item_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    for b in data.get("budget", []):
        if b.get("id") == item_id:
            b["approved"] = True
            b["approved_by"] = user.name
            b["approved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            break
    _save_event(event_id, data)
    return {"success": True}


@router.delete("/{event_id}/budget/{item_id}")
async def delete_budget_item(event_id: str, item_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["budget"] = [b for b in data.get("budget", []) if b.get("id") != item_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 영수증 업로드 ==========

@router.post("/{event_id}/budget/upload-receipt")
async def upload_receipt(event_id: str, request: Request, file: UploadFile = File(...)):
    user = get_current_user(request)
    _require_admin(user)
    event_dir = UPLOAD_DIR / event_id
    event_dir.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    ext = _validate_image_or_pdf_upload(content)
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    filepath = event_dir / filename
    with open(filepath, "wb") as f:
        f.write(content)
    return {"success": True, "url": f"/uploads/official_events/{event_id}/{filename}"}


# ========== 설문/피드백 ==========

@router.get("/{event_id}/surveys")
async def get_surveys(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"surveys": data.get("surveys", [])}


@router.post("/{event_id}/surveys/create")
async def create_survey(event_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    survey = {
        "id": str(uuid.uuid4())[:8],
        "title": body.get("title", ""),
        "questions": body.get("questions", []),
        "active": True,
        "created_by": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "responses": [],
    }
    data.setdefault("surveys", []).append(survey)
    _save_event(event_id, data)
    return {"success": True, "survey": survey}


@router.post("/{event_id}/surveys/{survey_id}/respond")
async def respond_survey(event_id: str, survey_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    body = await _parse_body(request)
    data = _load_event(event_id)
    for survey in data.get("surveys", []):
        if survey.get("id") == survey_id:
            # 중복 응답 방지
            existing = [r for r in survey.get("responses", []) if r.get("user") == user.name]
            if existing:
                raise HTTPException(status_code=400, detail="이미 응답하셨습니다")
            survey.setdefault("responses", []).append({
                "user": user.name,
                "group": user.group,
                "answers": body.get("answers", []),
                "submitted_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
            break
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/surveys/{survey_id}/toggle")
async def toggle_survey(event_id: str, survey_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    for survey in data.get("surveys", []):
        if survey.get("id") == survey_id:
            survey["active"] = not survey.get("active", True)
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== 갤러리 ==========

@router.get("/{event_id}/gallery")
async def get_gallery(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"gallery": data.get("gallery", [])}


@router.post("/{event_id}/gallery/upload")
async def upload_gallery(event_id: str, request: Request, file: UploadFile = File(...)):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    gallery_dir = UPLOAD_DIR / event_id / "gallery"
    gallery_dir.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    ext = _validate_image_upload(content)
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    filepath = gallery_dir / filename
    with open(filepath, "wb") as f:
        f.write(content)

    data = _load_event(event_id)
    photo = {
        "id": str(uuid.uuid4())[:8],
        "url": f"/uploads/official_events/{event_id}/gallery/{filename}",
        "uploaded_by": user.name,
        "group": user.group,
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "caption": "",
    }
    data.setdefault("gallery", []).append(photo)
    _save_event(event_id, data)
    return {"success": True, "photo": photo}


@router.delete("/{event_id}/gallery/{photo_id}")
async def delete_gallery_photo(event_id: str, photo_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["gallery"] = [p for p in data.get("gallery", []) if p.get("id") != photo_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 수동 출퇴근 관리 (운영진 직접 입력) ==========

_ATTENDANCE_STATUSES = {"present", "late", "absent"}


def _manual_attendance_input(data: dict, body: dict) -> tuple[dict, str, str]:
    staff_id = str(body.get("staff_id", "")).strip()
    name = str(body.get("name", "")).strip()
    if staff_id and not _SAFE_ID_RE.match(staff_id):
        raise HTTPException(status_code=400, detail="잘못된 staff_id입니다")
    staff = next(
        (
            item for item in data.get("staff", [])
            if (staff_id and item.get("id") == staff_id) or (not staff_id and name and item.get("name") == name)
        ),
        None,
    )
    if not staff:
        raise HTTPException(status_code=404, detail="등록된 스태프를 찾을 수 없습니다")

    time_str = str(body.get("time", "")).strip() or datetime.now().strftime("%H:%M")
    try:
        datetime.strptime(time_str, "%H:%M")
    except ValueError:
        raise HTTPException(status_code=400, detail="시간은 HH:MM 형식이어야 합니다")

    status = str(body.get("status", "present")).strip()
    if status not in _ATTENDANCE_STATUSES:
        raise HTTPException(status_code=400, detail="잘못된 출석 상태입니다")
    return staff, time_str, status


def _append_manual_attendance_record(data: dict, staff: dict, record_type: str, time_str: str, status: str, recorded_by: str):
    data.setdefault("attendance_records", []).append({
        "id": str(uuid.uuid4())[:8],
        "staff_id": staff.get("id", ""),
        "name": staff.get("name", ""),
        "type": record_type,
        "time": time_str,
        "status": status,
        "recorded_by": recorded_by,
        "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })

@router.post("/{event_id}/attendance/checkin")
async def manual_checkin(event_id: str, request: Request):
    """운영진이 직접 스태프 출근 처리"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    with _event_transaction(event_id) as data:
        staff, time_str, status = _manual_attendance_input(data, body)
        staff["checked_in"] = True
        staff["check_in_time"] = time_str
        staff["attendance_status"] = status
        _append_manual_attendance_record(data, staff, "check_in", time_str, status, user.name)
        name = staff.get("name", "")
    return {"success": True, "name": name, "time": time_str, "status": status, "message": f"{name} 출근 처리 완료 ({time_str})"}


@router.post("/{event_id}/attendance/checkout")
async def manual_checkout(event_id: str, request: Request):
    """운영진이 직접 스태프 퇴근 처리"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    with _event_transaction(event_id) as data:
        staff, time_str, status = _manual_attendance_input(data, body)
        staff["checked_out"] = True
        staff["check_out_time"] = time_str
        staff["attendance_status"] = status
        _append_manual_attendance_record(data, staff, "check_out", time_str, status, user.name)
        name = staff.get("name", "")
    return {"success": True, "name": name, "time": time_str, "status": status, "message": f"{name} 퇴근 처리 완료 ({time_str})"}


@router.get("/{event_id}/attendance")
async def get_attendance(event_id: str, request: Request):
    """출석 현황 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {
        "staff": data.get("staff", []),
        "attendance_records": data.get("attendance_records", []),
    }


# ========== 스태프 정보 수정 ==========

@router.post("/{event_id}/staff/{staff_id}/update")
async def update_staff_member(event_id: str, staff_id: str, request: Request):
    """개별 스태프 정보 수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    if not _SAFE_ID_RE.match(staff_id):
        raise HTTPException(status_code=400, detail="잘못된 staff_id")
    data = _load_event(event_id)
    _STR_LIMITS = {"name": 50, "group": 20, "role": 100, "zone": 50, "phone": 20}
    for s in data.get("staff", []):
        if s.get("id") == staff_id:
            for key in ["name", "group", "role", "zone", "phone"]:
                if key in body:
                    s[key] = _sanitize(str(body[key]), _STR_LIMITS.get(key, _MAX_STR_LEN))
            if "bonus_points" in body:
                try:
                    bp = float(body["bonus_points"])
                    s["bonus_points"] = max(0, min(bp, 10))
                except (ValueError, TypeError):
                    pass
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== 타임라인 수정 ==========

@router.post("/{event_id}/timeline/{index}/update")
async def update_timeline_item(event_id: str, index: int, request: Request):
    """타임라인 개별 항목 수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    tl = data.get("timeline", [])
    if 0 <= index < len(tl):
        if "time" in body:
            tl[index]["time"] = _sanitize(str(body["time"]), 20)
        if "task" in body:
            tl[index]["task"] = _sanitize(str(body["task"]), 200)
        if "person" in body:
            tl[index]["person"] = _sanitize(str(body["person"]), 50)
        tl.sort(key=lambda x: x.get("time", ""))
        data["timeline"] = tl
        _save_event(event_id, data)
    return {"success": True}


# ========== 물품 수정 ==========

@router.post("/{event_id}/inventory/{item_id}/update")
async def update_inventory_item(event_id: str, item_id: str, request: Request):
    """물품 정보 수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    if not _SAFE_ID_RE.match(item_id):
        raise HTTPException(status_code=400, detail="잘못된 item_id")
    _INV_LIMITS = {"name": 100, "category": 50, "location": 100, "status": 30, "notes": 500}
    for item in data.get("inventory", []):
        if item.get("id") == item_id:
            for key in ["name", "category", "location", "status", "notes"]:
                if key in body:
                    item[key] = _sanitize(str(body[key]), _INV_LIMITS.get(key, _MAX_STR_LEN))
            for key in ["total_qty", "available_qty"]:
                if key in body:
                    try:
                        item[key] = max(0, int(body[key]))
                    except (ValueError, TypeError):
                        pass
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== 구역 수정 ==========

@router.post("/{event_id}/zones/{zone_id}/update")
async def update_zone(event_id: str, zone_id: str, request: Request):
    """구역 정보 수정 (지도 좌표/폴리곤 포함)"""
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(zone_id):
        raise HTTPException(status_code=400, detail="잘못된 구역 ID")
    body = await _parse_body(request)
    data = _load_event(event_id)
    for z in data.get("zones", []):
        if z.get("id") == zone_id:
            for key in ["name", "description", "equipment"]:
                if key in body:
                    z[key] = _sanitize(body[key])
            if "lat" in body:
                z["lat"] = _validate_coord(body["lat"])
            if "lng" in body:
                z["lng"] = _validate_coord(body["lng"])
            if "path" in body:
                z["path"] = _validate_zone_path(body["path"])
            if "color" in body:
                z["color"] = _sanitize(body.get("color", "#4A90E2"), 20)
            if "type" in body:
                z["type"] = _sanitize(body.get("type", "marker"), 10)
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== 예산 배정 ==========

@router.post("/{event_id}/budget/allocation")
async def update_budget_allocation(event_id: str, request: Request):
    """예산 배정 업데이트"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["budget_allocation"] = body.get("allocations", [])
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/budget/{item_id}/update")
async def update_budget_item(event_id: str, item_id: str, request: Request):
    """예산 항목 수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    for b in data.get("budget", []):
        if b.get("id") == item_id:
            for key in ["description", "amount", "category", "paid_by", "date", "notes"]:
                if key in body:
                    b[key] = body[key]
            break
    _save_event(event_id, data)
    return {"success": True}


# ========== ISF 나라별 부스 관리 ==========

@router.get("/{event_id}/countries")
async def get_countries(event_id: str, request: Request):
    """나라별 부스 목록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"countries": data.get("countries", [])}


@router.post("/{event_id}/countries")
async def update_countries(event_id: str, request: Request):
    """나라별 부스 전체 업데이트"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    data["countries"] = body.get("countries", [])
    _save_event(event_id, data)
    return {"success": True}


@router.post("/{event_id}/countries/add")
async def add_country(event_id: str, request: Request):
    """나라 추가"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    country = {
        "id": str(uuid.uuid4())[:8],
        "name": body.get("name", ""),
        "booth_location": body.get("booth_location", ""),
        "staff": body.get("staff", []),
        "tasks": body.get("tasks", []),
        "items": body.get("items", []),
        "notes": body.get("notes", ""),
    }
    data.setdefault("countries", []).append(country)
    _save_event(event_id, data)
    return {"success": True, "country": country}


@router.post("/{event_id}/countries/{country_id}/update")
async def update_country(event_id: str, country_id: str, request: Request):
    """나라 정보 수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    for c in data.get("countries", []):
        if c.get("id") == country_id:
            for key in ["name", "booth_location", "staff", "tasks", "items", "notes"]:
                if key in body:
                    c[key] = body[key]
            break
    _save_event(event_id, data)
    return {"success": True}


@router.delete("/{event_id}/countries/{country_id}")
async def delete_country(event_id: str, country_id: str, request: Request):
    """나라 삭제"""
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["countries"] = [c for c in data.get("countries", []) if c.get("id") != country_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 스태프 모집 (행사별) ==========

@router.post("/{event_id}/recruit/create")
async def create_event_recruitment(event_id: str, request: Request):
    """행사별 스태프 모집 (행사 정보 자동 반영)"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_event(event_id)
    
    recruitment = {
        "id": str(uuid.uuid4())[:8],
        "max_participants": body.get("max_participants", 10),
        "bonus_points": body.get("bonus_points", 0.5),
        "deadline": body.get("deadline", ""),
        "tasks": body.get("tasks", ""),
        "active": True,
        "created_by": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "participants": [],
    }
    data.setdefault("recruitments", []).append(recruitment)
    _save_event(event_id, data)
    return {"success": True, "recruitment": recruitment}


@router.post("/{event_id}/recruit/{recruit_id}/join")
async def join_event_recruitment(event_id: str, recruit_id: str, request: Request):
    """스태프 모집 참여"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = _load_event(event_id)
    for rec in data.get("recruitments", []):
        if rec.get("id") == recruit_id:
            if not rec.get("active"):
                raise HTTPException(status_code=400, detail="마감된 모집입니다")
            for p in rec.get("participants", []):
                if p.get("name") == user.name:
                    raise HTTPException(status_code=400, detail="이미 참여했습니다")
            if len(rec.get("participants", [])) >= rec.get("max_participants", 999):
                raise HTTPException(status_code=400, detail="정원 마감")
            rec.setdefault("participants", []).append({
                "name": user.name,
                "group": user.group,
                "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
            _save_event(event_id, data)
            return {"success": True}
    raise HTTPException(status_code=404, detail="모집을 찾을 수 없습니다")


@router.post("/{event_id}/recruit/{recruit_id}/toggle")
async def toggle_event_recruitment(event_id: str, recruit_id: str, request: Request):
    """모집 열기/마감"""
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    for rec in data.get("recruitments", []):
        if rec.get("id") == recruit_id:
            rec["active"] = not rec.get("active", True)
            break
    _save_event(event_id, data)
    return {"success": True}


@router.delete("/{event_id}/recruit/{recruit_id}")
async def delete_event_recruitment(event_id: str, recruit_id: str, request: Request):
    """모집 삭제"""
    user = get_current_user(request)
    _require_admin(user)
    data = _load_event(event_id)
    data["recruitments"] = [r for r in data.get("recruitments", []) if r.get("id") != recruit_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 구역 지도 이미지 업로드 ==========

@router.get("/{event_id}/zone-maps")
async def get_zone_maps(event_id: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_event(event_id)
    return {"zone_maps": data.get("zone_maps", [])}


@router.post("/{event_id}/zone-maps/add")
async def add_zone_map(event_id: str, request: Request, file: UploadFile = File(...), name: str = Form("지도")):
    """구역 지도 이미지 업로드 (탭 추가)"""
    user = get_current_user(request)
    _require_admin(user)
    _validate_event_id(event_id)
    safe_name = _sanitize(name, 50)

    event_dir = UPLOAD_DIR / event_id / "zone_maps"
    event_dir.mkdir(parents=True, exist_ok=True)

    content = await file.read()
    ext = _validate_image_upload(content)

    fname = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.{ext}"
    fpath = event_dir / fname
    with open(fpath, "wb") as f:
        f.write(content)

    data = _load_event(event_id)
    zm = data.setdefault("zone_maps", [])
    entry = {
        "id": str(uuid.uuid4())[:8],
        "name": safe_name,
        "url": f"/uploads/official_events/{event_id}/zone_maps/{fname}",
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    zm.append(entry)
    _save_event(event_id, data)
    return {"success": True, "zone_map": entry}


@router.post("/{event_id}/zone-maps/{map_id}/rename")
async def rename_zone_map(event_id: str, map_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(map_id):
        raise HTTPException(status_code=400, detail="잘못된 map_id")
    body = await _parse_body(request)
    new_name = _sanitize(body.get("name", ""), 50)
    data = _load_event(event_id)
    for m in data.get("zone_maps", []):
        if m.get("id") == map_id:
            m["name"] = new_name
            break
    _save_event(event_id, data)
    return {"success": True}


@router.delete("/{event_id}/zone-maps/{map_id}")
async def delete_zone_map(event_id: str, map_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(map_id):
        raise HTTPException(status_code=400, detail="잘못된 map_id")
    data = _load_event(event_id)
    data["zone_maps"] = [m for m in data.get("zone_maps", []) if m.get("id") != map_id]
    _save_event(event_id, data)
    return {"success": True}


# ========== 전체 예산 관리 ==========

@router.post("/{event_id}/budget/total")
async def set_budget_total(event_id: str, request: Request):
    """전체 예산 설정/수정"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    try:
        total = int(body.get("total_budget", 0))
        total = max(0, total)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="올바른 금액을 입력하세요")
    data = _load_event(event_id)
    data["total_budget"] = total
    _save_event(event_id, data)
    return {"success": True, "total_budget": total}


@router.post("/{event_id}/budget/{item_id}/receipt")
async def upload_budget_receipt(event_id: str, item_id: str, request: Request, file: UploadFile = File(...)):
    """개별 지출 항목에 영수증 업로드"""
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(item_id):
        raise HTTPException(status_code=400, detail="잘못된 item_id")

    event_dir = UPLOAD_DIR / event_id / "receipts"
    event_dir.mkdir(parents=True, exist_ok=True)

    content = await file.read()
    ext = _validate_image_or_pdf_upload(content)

    fname = f"receipt_{item_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"
    fpath = event_dir / fname
    with open(fpath, "wb") as f:
        f.write(content)

    receipt_url = f"/uploads/official_events/{event_id}/receipts/{fname}"
    data = _load_event(event_id)
    for b in data.get("budget", []):
        if b.get("id") == item_id:
            b["receipt_url"] = receipt_url
            break
    _save_event(event_id, data)
    return {"success": True, "receipt_url": receipt_url}


# ========== ISF 관리 (별도 탭) ==========

ISF_DATA_DIR = ROOT_DATA_DIR / "isf"
ISF_DATA_DIR.mkdir(parents=True, exist_ok=True)

ISF_COUNTRIES = [
    "미국", "일본", "호주", "영국", "스페인", "멕시코", "튀르키예",
    "캐나다", "중국", "인도", "프랑스", "네덜란드", "독일", "이탈리아",
    "브라질", "러시아", "태국", "베트남", "인도네시아", "말레이시아",
    "필리핀", "싱가포르", "대만", "홍콩", "스위스", "스웨덴",
    "노르웨이", "덴마크", "핀란드", "폴란드",
]

_SAFE_COUNTRY_RE = re.compile(r'^[\w가-힣\s]{1,30}$')


def _isf_file(country: str) -> Path:
    safe = country.replace(" ", "_")
    return ISF_DATA_DIR / f"{safe}.json"


def _load_isf(country: str) -> dict:
    if not _SAFE_COUNTRY_RE.match(country):
        raise HTTPException(status_code=400, detail="잘못된 나라 이름")
    fp = _isf_file(country)
    if fp.exists():
        try:
            return json.loads(fp.read_text("utf-8"))
        except (json.JSONDecodeError, IOError):
            pass
    return {
        "country": country,
        "staff": [],
        "roles": ["부스장", "부스원"],
        "timeline": [],
        "checklist": [],
        "inventory": [],
        "budget": [],
        "total_budget": 0,
        "notes": "",
        "zone_maps": [],
    }


def _save_isf(country: str, data: dict):
    if not _SAFE_COUNTRY_RE.match(country):
        raise HTTPException(status_code=400, detail="잘못된 나라 이름")
    fp = _isf_file(country)
    tmp = fp.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(fp))
    except IOError as e:
        raise HTTPException(status_code=500, detail="저장 실패")


@router.get("/isf/countries")
async def get_isf_countries(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    return {"countries": ISF_COUNTRIES}


@router.get("/isf/{country}")
async def get_isf_data(country: str, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    data = _load_isf(country)
    return data


@router.post("/isf/{country}/update")
async def update_isf_data(country: str, request: Request):
    """ISF 나라별 데이터 전체 업데이트"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_isf(country)
    allowed = ["staff", "roles", "timeline", "checklist", "inventory",
               "budget", "total_budget", "notes", "zone_maps"]
    for key in allowed:
        if key in body:
            if key == "total_budget":
                try:
                    data[key] = max(0, int(body[key]))
                except (ValueError, TypeError):
                    pass
            elif key == "notes":
                data[key] = _sanitize(str(body[key]), _MAX_TEXT_LEN)
            elif key == "roles":
                if isinstance(body[key], list):
                    data[key] = [_sanitize(str(r), 30) for r in body[key][:20]]
            else:
                data[key] = body[key]
    data["country"] = country
    _save_isf(country, data)
    return {"success": True}


@router.post("/isf/{country}/staff/add")
async def add_isf_staff(country: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_isf(country)
    entry = {
        "id": str(uuid.uuid4())[:8],
        "name": _sanitize(body.get("name", ""), 50),
        "role": _sanitize(body.get("role", "부스원"), 30),
        "phone": _sanitize(body.get("phone", ""), 20),
        "group": _sanitize(body.get("group", ""), 20),
        "note": _sanitize(body.get("note", body.get("notes", "")), 200),
    }
    data.setdefault("staff", []).append(entry)
    _save_isf(country, data)
    return {"success": True, "staff": entry}


@router.delete("/isf/{country}/staff/{staff_id}")
async def remove_isf_staff(country: str, staff_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(staff_id):
        raise HTTPException(status_code=400, detail="잘못된 staff_id")
    data = _load_isf(country)
    data["staff"] = [s for s in data.get("staff", []) if s.get("id") != staff_id]
    _save_isf(country, data)
    return {"success": True}


@router.post("/isf/{country}/staff/{staff_id}/update")
async def update_isf_staff(country: str, staff_id: str, request: Request):
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_ID_RE.match(staff_id):
        raise HTTPException(status_code=400, detail="잘못된 staff_id")
    body = await _parse_body(request)
    data = _load_isf(country)
    for s in data.get("staff", []):
        if s.get("id") == staff_id:
            for key in ["name", "role", "phone", "group", "note"]:
                if key in body:
                    s[key] = _sanitize(str(body[key]), 200 if key == "note" else (50 if key == "name" else 30))
            break
    _save_isf(country, data)
    for s in data.get("staff", []):
        if s.get("id") == staff_id:
            return {"success": True, "staff": s}
    return {"success": True}


@router.post("/isf/{country}/roles")
async def update_isf_roles(country: str, request: Request):
    """역할 목록 업데이트"""
    user = get_current_user(request)
    _require_admin(user)
    body = await _parse_body(request)
    data = _load_isf(country)
    roles = body.get("roles", [])
    if isinstance(roles, list):
        data["roles"] = [_sanitize(str(r), 30) for r in roles[:20]]
    _save_isf(country, data)
    return {"success": True, "roles": data["roles"]}


@router.post("/isf/{country}/zone-maps/add")
async def add_isf_zone_map(country: str, request: Request, file: UploadFile = File(...), name: str = Form("지도")):
    user = get_current_user(request)
    _require_admin(user)
    if not _SAFE_COUNTRY_RE.match(country):
        raise HTTPException(status_code=400, detail="잘못된 나라 이름")

    isf_upload = UPLOAD_DIR / "isf" / country.replace(" ", "_")
    isf_upload.mkdir(parents=True, exist_ok=True)

    content = await file.read()
    ext = _validate_image_upload(content)

    fname = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.{ext}"
    fpath = isf_upload / fname
    with open(fpath, "wb") as f:
        f.write(content)

    data = _load_isf(country)
    entry = {
        "id": str(uuid.uuid4())[:8],
        "name": _sanitize(name, 50),
        "url": f"/uploads/official_events/isf/{country.replace(' ', '_')}/{fname}",
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    data.setdefault("zone_maps", []).append(entry)
    _save_isf(country, data)
    return {"success": True, "zone_map": entry}


# 조원(스태프)용: /my-events는 위에 정의됨 (/{event_id} 라우트 충돌 방지)
