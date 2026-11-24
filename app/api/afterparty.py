"""7조 버디 Afterparty QR 입장 관리 API."""
from __future__ import annotations

import asyncio
import io
import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable

import qrcode
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.buddy_matching import load_buddy_data
from app.auth.dependencies import User, get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/afterparty", tags=["afterparty"])

TICKET_DATA_PATH = DATA_DIR / "afterparty_tickets.json"
LOCK_PATH = DATA_DIR / "afterparty_tickets.lock"
TARGET_GROUP = "7조"
EVENT_TITLE = "KUBA 47 Afterparty"

_cache = {"data": None, "mtime_ns": -1}
_cache_lock = threading.RLock()


def is_korean_scanner(user: User | None) -> bool:
    """7조의 한국인 조원·조장·관리자만 입장 현황을 사용할 수 있다."""
    return bool(user and user.group == TARGET_GROUP and not user.is_buddy and user.role in {"member", "leader", "admin", "조장"})


def is_afterparty_admin(user: User | None) -> bool:
    return bool(user and (user.is_admin or user.is_leader))


def _default_data() -> dict:
    return {
        "event": {"title": EVENT_TITLE, "group": TARGET_GROUP},
        "tokens": {},
        "name_index": {},
        "audit": [],
        "revision": 0,
    }


def _index_key(name: str, group: str = TARGET_GROUP, participant_type: str = "buddy") -> str:
    return f"{name.strip().casefold()}|{group}|{participant_type}"


def _read_disk() -> dict:
    if not TICKET_DATA_PATH.exists():
        return _default_data()
    with open(TICKET_DATA_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    default = _default_data()
    for key, value in default.items():
        data.setdefault(key, value)
    return data


def load_tickets(force: bool = False) -> dict:
    try:
        mtime_ns = TICKET_DATA_PATH.stat().st_mtime_ns
    except OSError:
        mtime_ns = -1
    with _cache_lock:
        if not force and _cache["data"] is not None and _cache["mtime_ns"] == mtime_ns:
            return _cache["data"]
        data = _read_disk()
        _cache["data"] = data
        _cache["mtime_ns"] = mtime_ns
        return data


@contextmanager
def _file_lock(timeout: float = 8.0):
    """4-worker 환경에서도 JSON 갱신이 겹치지 않도록 원자적 잠금 파일을 사용."""
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    fd = None
    while fd is None:
        try:
            fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()}\n".encode())
        except FileExistsError:
            try:
                if time.time() - LOCK_PATH.stat().st_mtime > 30:
                    LOCK_PATH.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError("afterparty ticket lock timeout")
            time.sleep(0.03)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        LOCK_PATH.unlink(missing_ok=True)


def _write_disk(data: dict) -> None:
    TICKET_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{TICKET_DATA_PATH}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, TICKET_DATA_PATH)
    finally:
        temp_path.unlink(missing_ok=True)
    with _cache_lock:
        _cache["data"] = data
        _cache["mtime_ns"] = TICKET_DATA_PATH.stat().st_mtime_ns


def _mutate(mutator: Callable[[dict], object]) -> object:
    with _file_lock():
        data = _read_disk()
        result = mutator(data)
        data["revision"] = int(data.get("revision", 0)) + 1
        _write_disk(data)
        return result


def _new_entry(name: str, korean_buddy: str) -> tuple[str, dict]:
    token = str(uuid.uuid4())
    return token, {
        "name": name,
        "type": "buddy",
        "group": TARGET_GROUP,
        "korean_buddy": korean_buddy,
        "checked_in": False,
        "checked_in_at": None,
        "checked_in_by": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }


def sync_group7_roster() -> dict:
    """현재 버디 매칭 데이터에 이름이 있는 7조 버디 전원을 티켓 명단에 추가."""
    buddy_data = load_buddy_data()
    roster: dict[str, tuple[str, str]] = {}
    for member_name, buddies in buddy_data.items():
        for buddy in buddies:
            if buddy.get("matched_group") != TARGET_GROUP:
                continue
            name = str(buddy.get("name", "")).strip()
            if name:
                roster.setdefault(name.casefold(), (name, member_name))

    def apply(data: dict) -> dict:
        created = updated = 0
        for name, member_name in roster.values():
            key = _index_key(name)
            token = data["name_index"].get(key)
            if token and token in data["tokens"]:
                entry = data["tokens"][token]
                if entry.get("name") != name or entry.get("korean_buddy") != member_name:
                    entry["name"] = name
                    entry["korean_buddy"] = member_name
                    updated += 1
                continue
            token, entry = _new_entry(name, member_name)
            data["tokens"][token] = entry
            data["name_index"][key] = token
            created += 1
        return {"source_count": len(roster), "created": created, "updated": updated}

    result = _mutate(apply)
    result["total"] = len(load_tickets(force=True)["tokens"])
    return result


def _validate_token(token: str) -> bool:
    try:
        uuid.UUID(token, version=4)
        return True
    except (ValueError, AttributeError):
        return False


def _entry_payload(token: str, entry: dict) -> dict:
    return {"token": token, **entry}


def _normalize_member_name(value: str) -> str:
    return re.sub(r"(?:\(\d{2}\)|\d{2})$", "", str(value or "").strip()).replace(" ", "")


def _can_manage_entry(user: User, entry: dict) -> bool:
    # 입구에서는 담당자를 찾느라 지연되지 않도록 7조 한국인 조원 모두가
    # 7조 전체 버디를 조회하고 입장/취소 처리할 수 있다.
    return is_korean_scanner(user)


def _snapshot(data: dict, include_tickets: bool = False, user: User | None = None) -> dict:
    entries = [_entry_payload(token, entry) for token, entry in data["tokens"].items()]
    if user:
        entries = [entry for entry in entries if _can_manage_entry(user, entry)]
    entries.sort(key=lambda item: item.get("name", "").casefold())
    checked = [item for item in entries if item.get("checked_in")]
    checked.sort(key=lambda item: item.get("checked_in_at") or "", reverse=True)
    payload = {
        "revision": data.get("revision", 0),
        "stats": {
            "total": len(entries),
            "checked_in": len(checked),
            "waiting": len(entries) - len(checked),
        },
        "recent": checked[:10],
    }
    if include_tickets:
        payload["tickets"] = entries
    return payload


@router.get("/suggest")
async def suggest_names(q: str = Query(default="", max_length=100)):
    query = q.strip().casefold()
    if not query:
        return {"suggestions": []}
    suggestions = []
    for entry in load_tickets()["tokens"].values():
        if query in entry.get("name", "").casefold():
            suggestions.append({
                "name": entry["name"],
                "group": entry.get("group", TARGET_GROUP),
                "korean_buddy": entry.get("korean_buddy", ""),
            })
    suggestions.sort(key=lambda item: (not item["name"].casefold().startswith(query), item["name"].casefold()))
    return {"suggestions": suggestions[:12]}


@router.get("/lookup")
async def lookup_by_name(name: str = Query(..., min_length=1, max_length=150)):
    target = name.strip().casefold()
    results = [
        _entry_payload(token, entry)
        for token, entry in load_tickets()["tokens"].items()
        if entry.get("name", "").casefold() == target
    ]
    if not results:
        return JSONResponse(status_code=404, content={"error": "명단에서 이름을 찾을 수 없습니다."})
    return {"count": len(results), "results": results}


@router.get("/ticket/{token}")
async def ticket_detail(token: str):
    if not _validate_token(token):
        return JSONResponse(status_code=400, content={"error": "잘못된 QR입니다."})
    entry = load_tickets()["tokens"].get(token)
    if not entry:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 QR입니다."})
    return _entry_payload(token, entry)


@router.get("/qr/{token}")
async def qr_image(token: str, request: Request):
    if not _validate_token(token) or token not in load_tickets()["tokens"]:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 QR입니다."})
    base_url = str(request.base_url).rstrip("/")
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=9, border=4)
    qr.add_data(f"{base_url}/afterparty/ticket/{token}")
    qr.make(fit=True)
    image = qr.make_image(fill_color="#111111", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png", headers={"Cache-Control": "private, no-store"})


def _scanner_guard(user: User | None):
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다."})
    if not is_korean_scanner(user):
        return JSONResponse(status_code=403, content={"error": "한국인 조원 계정만 입장 처리할 수 있습니다."})
    return None


@router.get("/roster")
async def roster(user: User = Depends(get_current_user)):
    denied = _scanner_guard(user)
    if denied:
        return denied
    return _snapshot(load_tickets(), include_tickets=True, user=user)


@router.post("/checkin/{token}")
async def checkin(token: str, user: User = Depends(get_current_user)):
    denied = _scanner_guard(user)
    if denied:
        return denied
    if not _validate_token(token):
        return JSONResponse(status_code=400, content={"error": "잘못된 QR입니다."})

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "유효하지 않은 QR입니다.", "status": 404}
        if not _can_manage_entry(user, entry):
            return {"error": "7조 한국인 조원만 입장 처리할 수 있습니다.", "status": 403}
        if entry.get("checked_in"):
            return {"already_checked_in": True, **_entry_payload(token, entry)}
        now = datetime.now().isoformat(timespec="seconds")
        entry["checked_in"] = True
        entry["checked_in_at"] = now
        entry["checked_in_by"] = user.name
        data["audit"].append({"action": "checkin", "token": token, "name": entry["name"], "at": now, "by": user.name})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, **_entry_payload(token, entry)}

    result = _mutate(apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/undo/{token}")
async def undo_checkin(token: str, user: User = Depends(get_current_user)):
    denied = _scanner_guard(user)
    if denied:
        return denied

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "유효하지 않은 QR입니다.", "status": 404}
        if not _can_manage_entry(user, entry):
            return {"error": "7조 한국인 조원만 입장 취소할 수 있습니다.", "status": 403}
        now = datetime.now().isoformat(timespec="seconds")
        entry["checked_in"] = False
        entry["checked_in_at"] = None
        entry["checked_in_by"] = None
        data["audit"].append({"action": "undo", "token": token, "name": entry["name"], "at": now, "by": user.name})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, **_entry_payload(token, entry)}

    result = _mutate(apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/reset-checkins")
async def reset_checkins(request: Request, user: User = Depends(get_current_user)):
    denied = _scanner_guard(user)
    if denied:
        return denied
    if not is_afterparty_admin(user):
        return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 전체 초기화할 수 있습니다."})
    body = await request.json()
    if body.get("confirmation") != "RESET_CHECKINS":
        return JSONResponse(status_code=400, content={"error": "전체 초기화 확인이 필요합니다."})

    def apply(data: dict) -> dict:
        previous = []
        for token, entry in data["tokens"].items():
            if entry.get("checked_in"):
                previous.append({"token": token, "checked_in_at": entry.get("checked_in_at"), "checked_in_by": entry.get("checked_in_by")})
            entry.update({"checked_in": False, "checked_in_at": None, "checked_in_by": None})
        data["audit"].append({"action": "reset_checkins", "at": datetime.now().isoformat(timespec="seconds"), "by": user.name, "previous": previous})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, "reset_count": len(previous), "total": len(data["tokens"])}

    return _mutate(apply)


@router.post("/sync-roster")
async def sync_roster(user: User = Depends(get_current_user)):
    if not is_afterparty_admin(user):
        return JSONResponse(status_code=403, content={"error": "관리자 또는 조장 권한이 필요합니다."})
    return sync_group7_roster()


@router.get("/stream")
async def live_stream(request: Request, user: User = Depends(get_current_user)):
    denied = _scanner_guard(user)
    if denied:
        return denied

    async def events():
        last_revision = None
        heartbeat = 0
        started_at = time.monotonic()
        while time.monotonic() - started_at < 25 and not await request.is_disconnected():
            data = load_tickets()
            revision = data.get("revision", 0)
            if revision != last_revision:
                payload = _snapshot(data, user=user)
                yield f"event: roster\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last_revision = revision
                heartbeat = 0
            else:
                heartbeat += 1
                if heartbeat >= 15:
                    yield ": keepalive\n\n"
                    heartbeat = 0
            await asyncio.sleep(1)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"},
    )
