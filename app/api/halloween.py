"""Halloween party QR tickets with a per-group first-78 capacity."""
from __future__ import annotations

import asyncio
import csv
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

import httpx
import qrcode
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.auth.dependencies import User, get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/halloween", tags=["halloween"])

DATA_PATH = DATA_DIR / "halloween_tickets.json"
LOCK_PATH = DATA_DIR / "halloween_tickets.lock"
EVENT_TITLE = "KUBA 47 Villains' Night"
GROUP_CAPACITY = 78
ALLOWED_GROUPS = ("Group 1", "Group 4", "Group 6", "Group 7")
CAPACITY_EXEMPT_LEADERS = frozenset({
    "오승윤",
    "조윤현",
    "박민주",
    "송치언",
    "유한음",
    "최지우",
    "가석진",
})
_CAPACITY_EXEMPT_KEYS = frozenset(name.casefold() for name in CAPACITY_EXEMPT_LEADERS)
SHEET_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1xGNAZiGmtUUbOR654X1ybDodOHLNZTnsf1iVflRgDsQ/export?format=csv&gid=1418111281"
)
SYNC_MAX_AGE_SECONDS = 300

_cache = {"data": None, "mtime_ns": -1}
_cache_lock = threading.RLock()
_sync_lock = asyncio.Lock()


class CancellationRequestPayload(BaseModel):
    last_name: str = Field(min_length=1, max_length=80)
    consent: bool = False


def is_scanner(user: User | None) -> bool:
    return bool(
        user
        and not user.is_buddy
        and (user.is_admin or user.is_member or user.is_leader or user.is_deputy)
    )


def is_admin(user: User | None) -> bool:
    return bool(user and not user.is_buddy and (user.is_admin or user.is_leader or user.is_deputy))


def _default_data() -> dict:
    return {
        "event": {"title": EVENT_TITLE, "group_capacity": GROUP_CAPACITY},
        "tokens": {},
        "cancelled_tickets": {},
        "cancellations": [],
        "manual_rosters": {},
        "entry_index": {},
        "source_entries": [],
        "audit": [],
        "revision": 0,
        "last_source_sync": None,
    }


def _entry_key(name: str, group: str) -> str:
    return f"{str(group).strip().casefold()}|{str(name).strip().casefold()}"


def is_capacity_exempt(name: str) -> bool:
    """Return whether a KUBA group leader is outside the 78-person quota."""
    return str(name).strip().casefold() in _CAPACITY_EXEMPT_KEYS


def _approved_cancellation_keys(data: dict) -> set[str]:
    return {
        _entry_key(item.get("name", ""), item.get("group", ""))
        for item in data.get("cancellations", [])
        if item.get("status") in {"approved", "cancelled"}
    }


def _verification_key(value: str) -> str:
    return re.sub(r"[\W_]+", "", str(value or ""), flags=re.UNICODE).casefold()


def _last_name_candidates(name: str) -> set[str]:
    """Return acceptable family-name forms for Korean, Latin, and mixed names."""
    value = str(name or "").strip()
    candidates: set[str] = set()
    korean = re.match(r"[\uac00-\ud7a3]+", value)
    if korean:
        korean_name = korean.group(0)
        compound = next(
            (surname for surname in ("남궁", "황보", "제갈", "선우", "독고", "사공", "서문") if korean_name.startswith(surname)),
            None,
        )
        candidates.add(_verification_key(compound or korean_name[:1]))
    words = [word for word in re.split(r"\s+", value) if _verification_key(word)]
    if words:
        candidates.add(_verification_key(words[-1].strip("()[]{}.,")))
        if not korean and len(words) > 1:
            # Some registrations use East Asian family-name-first romanization.
            candidates.add(_verification_key(words[0].strip("()[]{}.,")))
    return {candidate for candidate in candidates if candidate}


def _read_disk() -> dict:
    if not DATA_PATH.exists():
        return _default_data()
    with open(DATA_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    default = _default_data()
    for key, value in default.items():
        data.setdefault(key, value)
    data["event"] = {**default["event"], **data.get("event", {})}
    return data


def load_data(force: bool = False) -> dict:
    try:
        mtime_ns = DATA_PATH.stat().st_mtime_ns
    except OSError:
        mtime_ns = -1
    with _cache_lock:
        if not force and _cache["data"] is not None and _cache["mtime_ns"] == mtime_ns:
            return _cache["data"]
        data = _read_disk()
        _cache.update({"data": data, "mtime_ns": mtime_ns})
        return data


@contextmanager
def _file_lock(timeout: float = 8.0):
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
                raise TimeoutError("halloween data lock timeout")
            time.sleep(0.03)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        LOCK_PATH.unlink(missing_ok=True)


def _write_disk(data: dict) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(f"{DATA_PATH}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, DATA_PATH)
    finally:
        temporary.unlink(missing_ok=True)
    with _cache_lock:
        _cache.update({"data": data, "mtime_ns": DATA_PATH.stat().st_mtime_ns})


def _mutate(mutator: Callable[[dict], object]) -> object:
    with _file_lock():
        data = _read_disk()
        result = mutator(data)
        data["revision"] = int(data.get("revision", 0)) + 1
        _write_disk(data)
        return result


def parse_timestamp(value: str) -> datetime:
    text = re.sub(r"\s+", " ", str(value or "").strip())
    match = re.fullmatch(
        r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\s*(오전|오후)\s*(\d{1,2}):(\d{2}):(\d{2})",
        text,
    )
    if not match:
        raise ValueError(f"unsupported timestamp: {text}")
    year, month, day, marker, hour, minute, second = match.groups()
    hour_number = int(hour) % 12 + (12 if marker == "오후" else 0)
    return datetime(int(year), int(month), int(day), hour_number, int(minute), int(second))


def parse_sheet_csv(text: str) -> list[dict]:
    rows = []
    for order, row in enumerate(csv.DictReader(io.StringIO(text))):
        name = str(row.get("What's your name?") or "").strip()
        group = str(row.get("Which group are you in?") or "").strip()
        timestamp = str(row.get("타임스탬프") or "").strip()
        if not name or group not in ALLOWED_GROUPS or not timestamp:
            continue
        try:
            parsed = parse_timestamp(timestamp)
        except ValueError:
            continue
        rows.append({
            "name": name,
            "group": group,
            "submitted_at": parsed.isoformat(timespec="seconds"),
            "_sort": (parsed, order),
        })
    rows.sort(key=lambda item: item["_sort"])
    unique = []
    seen = set()
    group_ranks = {group: 0 for group in ALLOWED_GROUPS}
    for row in rows:
        key = _entry_key(row["name"], row["group"])
        if key in seen:
            continue
        seen.add(key)
        is_leader = is_capacity_exempt(row["name"])
        if not is_leader:
            group_ranks[row["group"]] += 1
        row.pop("_sort", None)
        row["is_leader"] = is_leader
        row["rank"] = None if is_leader else group_ranks[row["group"]]
        row["eligible"] = is_leader or row["rank"] <= GROUP_CAPACITY
        unique.append(row)
    return unique


def _new_ticket(record: dict) -> tuple[str, dict]:
    token = str(uuid.uuid4())
    return token, {
        **record,
        "eligible": True,
        "checked_in": False,
        "checked_in_at": None,
        "checked_in_by": None,
        "first_viewed_at": None,
        "last_viewed_at": None,
        "view_count": 0,
        "confirmed_at": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }


def sync_from_rows(rows: list[dict]) -> dict:
    """Apply per-group ranks and preserve tokens for people who remain eligible."""
    normalized = []
    seen = set()
    group_ranks = {group: 0 for group in ALLOWED_GROUPS}
    for row in sorted(rows, key=lambda item: str(item.get("submitted_at") or "")):
        name = str(row.get("name") or "").strip()
        group = str(row.get("group") or "").strip()
        submitted_at = str(row.get("submitted_at") or "").strip()
        key = _entry_key(name, group)
        if not name or group not in ALLOWED_GROUPS or not submitted_at or key in seen:
            continue
        seen.add(key)
        is_leader = is_capacity_exempt(name)
        if not is_leader:
            group_ranks[group] += 1
        normalized.append({
            "name": name,
            "group": group,
            "submitted_at": submitted_at,
            "is_leader": is_leader,
            "rank": None if is_leader else group_ranks[group],
            "eligible": is_leader or group_ranks[group] <= GROUP_CAPACITY,
        })

    def apply(data: dict) -> dict:
        working = [dict(record) for record in normalized]
        for group, override in data.get("manual_rosters", {}).items():
            if group not in ALLOWED_GROUPS or not isinstance(override, dict):
                continue
            manual_entries = []
            participant_rank = 0
            for position, item in enumerate(override.get("entries", []), start=1):
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                is_leader = is_capacity_exempt(name)
                if not is_leader:
                    participant_rank += 1
                manual_entries.append({
                    "name": name,
                    "group": group,
                    "submitted_at": str(item.get("submitted_at") or override.get("updated_at") or "").strip(),
                    "is_leader": is_leader,
                    "rank": None if is_leader else participant_rank,
                    "eligible": is_leader or participant_rank <= GROUP_CAPACITY,
                    "manual_roster": True,
                    "roster_order": int(item.get("roster_order") or position),
                    **({"promoted_from_waitlist": True} if item.get("promoted_from_waitlist") else {}),
                })
            working = [record for record in working if record.get("group") != group] + manual_entries

        approved_keys = _approved_cancellation_keys(data)
        for group in ALLOWED_GROUPS:
            active_group_rank = 0
            group_records = sorted(
                (record for record in working if record.get("group") == group),
                key=lambda record: (record.get("roster_order") or record.get("rank") or 10**9),
            )
            for record in group_records:
                key = _entry_key(record["name"], record["group"])
                if key in approved_keys:
                    record["eligible"] = False
                    record["cancellation_status"] = "cancelled"
                    continue
                if record["is_leader"]:
                    record["eligible"] = True
                    continue
                active_group_rank += 1
                record["eligible"] = active_group_rank <= GROUP_CAPACITY
                if record["eligible"] and record["rank"] > GROUP_CAPACITY:
                    record["promoted_from_waitlist"] = True

        previous = {
            _entry_key(entry.get("name", ""), entry.get("group", "")): (token, entry)
            for token, entry in data.get("tokens", {}).items()
        }
        next_tokens = {}
        next_index = {}
        created = 0
        for record in (item for item in working if item["eligible"]):
            key = _entry_key(record["name"], record["group"])
            old = previous.get(key)
            if old:
                token, entry = old
                entry.update(record)
            else:
                token, entry = _new_ticket(record)
                created += 1
            next_tokens[token] = entry
            next_index[key] = token
        revoked_tokens = set(data.get("tokens", {})) - set(next_tokens)
        revoked = len(revoked_tokens)
        now = datetime.now().isoformat(timespec="seconds")
        for token in revoked_tokens:
            old_entry = data["tokens"].get(token)
            if old_entry and token not in data.get("cancelled_tickets", {}):
                data["cancelled_tickets"][token] = {
                    **old_entry,
                    "eligible": False,
                    "cancellation_status": "roster_removed",
                    "cancelled_at": now,
                    "cancelled_by": "Roster sync",
                }
        data["tokens"] = next_tokens
        data["entry_index"] = next_index
        data["source_entries"] = working
        data["last_source_sync"] = datetime.now().isoformat(timespec="seconds")
        data["event"] = {"title": EVENT_TITLE, "group_capacity": GROUP_CAPACITY}
        group_counts = {
            group: {
                "registered": sum(item["group"] == group for item in working),
                "eligible": sum(item["group"] == group and item["eligible"] for item in working),
            }
            for group in ALLOWED_GROUPS
        }
        data["audit"].append({
            "action": "sync_roster",
            "at": data["last_source_sync"],
            "created": created,
            "revoked": revoked,
            "groups": group_counts,
        })
        data["audit"] = data["audit"][-1000:]
        return {
            "source_count": len(working),
            "eligible_count": len(next_tokens),
            "waitlist_count": len(working) - len(next_tokens),
            "created": created,
            "revoked": revoked,
            "groups": group_counts,
        }

    return _mutate(apply)


async def sync_sheet() -> dict:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        response = await client.get(SHEET_CSV_URL)
        response.raise_for_status()
    rows = parse_sheet_csv(response.text)
    if not rows:
        raise RuntimeError("신청 시트에서 유효한 명단을 읽지 못했습니다.")
    return await asyncio.to_thread(sync_from_rows, rows)


def _sync_is_fresh(data: dict) -> bool:
    try:
        synced = datetime.fromisoformat(str(data.get("last_source_sync") or ""))
    except ValueError:
        return False
    return (datetime.now() - synced).total_seconds() < SYNC_MAX_AGE_SECONDS


async def ensure_roster() -> None:
    data = load_data()
    if data.get("source_entries") and _sync_is_fresh(data):
        return
    async with _sync_lock:
        data = load_data(force=True)
        if data.get("source_entries") and _sync_is_fresh(data):
            return
        try:
            await sync_sheet()
        except Exception:
            if not data.get("source_entries"):
                raise


def _valid_token(token: str) -> bool:
    try:
        uuid.UUID(token, version=4)
        return True
    except (ValueError, AttributeError):
        return False


def _ticket(token: str, entry: dict) -> dict:
    return {"token": token, **entry}


def record_ticket_views(tokens: list[str], channel: str) -> dict[str, dict]:
    """Record that issued tickets were rendered by an exact lookup or ticket link."""
    unique_tokens = list(dict.fromkeys(token for token in tokens if _valid_token(token)))

    def apply(data: dict) -> dict[str, dict]:
        now = datetime.now().isoformat(timespec="seconds")
        updated = {}
        for token in unique_tokens:
            entry = data["tokens"].get(token)
            if not entry:
                continue
            first_view = not entry.get("first_viewed_at")
            if first_view:
                entry["first_viewed_at"] = now
            entry["last_viewed_at"] = now
            entry["view_count"] = int(entry.get("view_count") or 0) + 1
            if first_view:
                data["audit"].append({
                    "action": "ticket_viewed",
                    "token": token,
                    "name": entry["name"],
                    "at": now,
                    "channel": channel,
                })
            updated[token] = _ticket(token, entry)
        data["audit"] = data["audit"][-1000:]
        return updated

    return _mutate(apply) if unique_tokens else {}


def snapshot(data: dict, include_tickets: bool = False) -> dict:
    entries = [_ticket(token, entry) for token, entry in data["tokens"].items()]
    entries.sort(key=lambda item: (item.get("group", ""), item.get("submitted_at", "")))
    checked = sorted(
        (item for item in entries if item.get("checked_in")),
        key=lambda item: item.get("checked_in_at") or "",
        reverse=True,
    )
    cancellations = sorted(
        (dict(item) for item in data.get("cancellations", [])),
        key=lambda item: item.get("requested_at") or "",
        reverse=True,
    )
    groups = {}
    for group in ALLOWED_GROUPS:
        group_entries = [item for item in entries if item.get("group") == group]
        groups[group] = {
            "total": len(group_entries),
            "leaders": sum(bool(item.get("is_leader")) for item in group_entries),
            "participants": sum(not item.get("is_leader") for item in group_entries),
            "viewed": sum(bool(item.get("first_viewed_at")) for item in group_entries),
            "confirmed": sum(bool(item.get("confirmed_at")) for item in group_entries),
            "checked_in": sum(bool(item.get("checked_in")) for item in group_entries),
            "waiting": sum(not item.get("checked_in") for item in group_entries),
        }
    payload = {
        "revision": data.get("revision", 0),
        "last_source_sync": data.get("last_source_sync"),
        "stats": {
            "total": len(entries),
            "viewed": sum(bool(item.get("first_viewed_at")) for item in entries),
            "confirmed": sum(bool(item.get("confirmed_at")) for item in entries),
            "checked_in": len(checked),
            "waiting": len(entries) - len(checked),
            "cancellation_pending": sum(item.get("status") == "pending" for item in cancellations),
            "cancellation_approved": sum(item.get("status") in {"approved", "cancelled"} for item in cancellations),
            "cancellation_restored": sum(item.get("status") == "restored" for item in cancellations),
            "group_capacity": GROUP_CAPACITY,
            "source_total": len(data.get("source_entries", [])),
            "groups": groups,
        },
        "recent": checked[:12],
        "cancellations": cancellations,
    }
    if include_tickets:
        payload["tickets"] = entries
    return payload


@router.get("/suggest")
async def suggest(q: str = Query(default="", max_length=100)):
    await ensure_roster()
    query = q.strip().casefold()
    if not query:
        return {"suggestions": []}
    rows = [item for item in load_data()["source_entries"] if query in item["name"].casefold()]
    rows.sort(key=lambda item: (
        not item["name"].casefold().startswith(query),
        item["group"],
        item.get("submitted_at", ""),
    ))
    return {"suggestions": rows[:12]}


@router.get("/lookup")
async def lookup(name: str = Query(..., min_length=1, max_length=150)):
    await ensure_roster()
    target = name.strip().casefold()
    data = load_data()
    matches = []
    for source in data["source_entries"]:
        if source["name"].casefold() != target:
            continue
        token = data["entry_index"].get(_entry_key(source["name"], source["group"]))
        matches.append((source, token))
    if not matches:
        return JSONResponse(status_code=404, content={"error": "신청 명단에서 이름을 찾을 수 없습니다."})
    viewed = await asyncio.to_thread(
        record_ticket_views,
        [token for _, token in matches if token],
        "name_lookup",
    )
    results = [viewed.get(token, dict(source)) if token else dict(source) for source, token in matches]
    return {"count": len(results), "group_capacity": GROUP_CAPACITY, "results": results}


@router.get("/ticket/{token}")
async def ticket_detail(token: str):
    if not _valid_token(token):
        return JSONResponse(status_code=400, content={"error": "잘못된 QR입니다."})
    if token not in load_data()["tokens"]:
        return JSONResponse(status_code=404, content={"error": "유효하지 않거나 선착순 대상에서 제외된 QR입니다."})
    viewed = await asyncio.to_thread(record_ticket_views, [token], "ticket_link")
    return viewed[token]


@router.post("/confirm/{token}")
async def confirm_ticket(token: str):
    """Record the participant's explicit acknowledgement of their issued ticket."""
    if not _valid_token(token):
        return JSONResponse(status_code=400, content={"error": "잘못된 QR입니다."})

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "유효하지 않은 QR입니다.", "status": 404}
        if entry.get("confirmed_at"):
            return {"already_confirmed": True, **_ticket(token, entry)}
        now = datetime.now().isoformat(timespec="seconds")
        if not entry.get("first_viewed_at"):
            entry["first_viewed_at"] = now
        entry["last_viewed_at"] = now
        entry["confirmed_at"] = now
        data["audit"].append({"action": "ticket_confirmed", "token": token, "name": entry["name"], "at": now})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, "already_confirmed": False, **_ticket(token, entry)}

    result = await asyncio.to_thread(_mutate, apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/cancel-request/{token}")
async def request_cancellation(token: str, payload: CancellationRequestPayload):
    """Immediately cancel a ticket after family-name verification and explicit consent."""
    if not _valid_token(token):
        return JSONResponse(status_code=400, content={"error": "Invalid ticket."})

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "This ticket is not active.", "status": 404}
        if entry.get("checked_in"):
            return {"error": "A checked-in ticket cannot be cancelled.", "status": 409}
        if not payload.consent:
            return {"error": "You must agree that your ticket will be cancelled immediately.", "status": 400}
        if _verification_key(payload.last_name) not in _last_name_candidates(entry.get("name", "")):
            return {"error": "The last name does not match the selected registration.", "status": 400}

        existing = next(
            (
                item for item in reversed(data.get("cancellations", []))
                if item.get("token") == token and item.get("status") in {"pending", "approved", "cancelled"}
            ),
            None,
        )
        if existing:
            return {"already_requested": True, "request": existing, **_ticket(token, entry)}

        now = datetime.now().isoformat(timespec="seconds")
        item = {
            "id": str(uuid.uuid4()),
            "token": token,
            "name": entry["name"],
            "group": entry["group"],
            "rank": entry.get("rank"),
            "requested_at": now,
            "status": "pending",
            "reviewed_at": None,
            "reviewed_by": None,
            "replacement_name": None,
            "replacement_token": None,
        }
        data["cancellations"].append(item)
        entry.update({"cancellation_status": "pending", "cancellation_request_id": item["id"], "cancellation_requested_at": now})
        data["audit"].append({
            "action": "cancellation_requested",
            "token": token,
            "name": entry["name"],
            "group": entry["group"],
            "at": now,
        })
        data["audit"] = data["audit"][-1000:]
        cancelled = _review_cancellation(data, item["id"], True, "Self-service")
        if cancelled.get("error"):
            return cancelled
        item["status"] = "cancelled"
        archived = data["cancelled_tickets"][token]
        archived["cancellation_status"] = "cancelled"
        original_key = _entry_key(archived["name"], archived["group"])
        for source in data.get("source_entries", []):
            if _entry_key(source.get("name", ""), source.get("group", "")) == original_key:
                source["cancellation_status"] = "cancelled"
                break
        return {
            "success": True,
            "request": item,
            "replacement": cancelled.get("replacement"),
            **_ticket(token, archived),
        }

    result = await asyncio.to_thread(_mutate, apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


def _promote_next_waitlisted(data: dict, group: str) -> tuple[str | None, dict | None]:
    approved_keys = _approved_cancellation_keys(data)
    ordered = sorted(
        (item for item in data.get("source_entries", []) if item.get("group") == group),
        key=lambda item: (
            item.get("roster_order") if item.get("roster_order") is not None else 10**9,
            item.get("submitted_at", ""),
            item.get("rank") or 0,
        ),
    )
    for source in ordered:
        if source.get("is_leader"):
            continue
        key = _entry_key(source.get("name", ""), group)
        if key in approved_keys or key in data.get("entry_index", {}):
            continue
        record = {
            **source,
            "eligible": True,
            "promoted_from_waitlist": True,
            "promoted_at": datetime.now().isoformat(timespec="seconds"),
        }
        record.pop("cancellation_status", None)
        token, entry = _new_ticket(record)
        data["tokens"][token] = entry
        data["entry_index"][key] = token
        source.update({
            "eligible": True,
            "promoted_from_waitlist": True,
            "promoted_at": record["promoted_at"],
        })
        source.pop("cancellation_status", None)
        return token, entry
    return None, None


def _review_cancellation(data: dict, request_id: str, approve: bool, reviewer: str) -> dict:
    item = next((row for row in data.get("cancellations", []) if row.get("id") == request_id), None)
    if not item:
        return {"error": "Cancellation request not found.", "status": 404}
    if item.get("status") != "pending":
        return {"error": "This cancellation request has already been reviewed.", "status": 409}

    token = item["token"]
    entry = data["tokens"].get(token)
    if not entry:
        return {"error": "The original ticket is no longer active.", "status": 409}
    now = datetime.now().isoformat(timespec="seconds")
    item.update({
        "status": "approved" if approve else "rejected",
        "reviewed_at": now,
        "reviewed_by": reviewer,
    })

    if not approve:
        entry.update({
            "cancellation_status": None,
            "cancellation_request_id": None,
            "cancellation_requested_at": None,
        })
        data["audit"].append({
            "action": "cancellation_rejected",
            "token": token,
            "name": entry["name"],
            "at": now,
            "by": reviewer,
        })
        data["audit"] = data["audit"][-1000:]
        return {"success": True, "request": item, "replacement": None}

    if entry.get("checked_in"):
        item.update({"status": "pending", "reviewed_at": None, "reviewed_by": None})
        return {"error": "A checked-in ticket cannot be cancelled.", "status": 409}

    key = _entry_key(entry["name"], entry["group"])
    data["tokens"].pop(token, None)
    data["entry_index"].pop(key, None)
    archived = {
        **entry,
        "eligible": False,
        "cancellation_status": "approved",
        "cancelled_at": now,
        "cancelled_by": reviewer,
    }
    data["cancelled_tickets"][token] = archived
    for source in data.get("source_entries", []):
        if _entry_key(source.get("name", ""), source.get("group", "")) == key:
            source.update({
                "eligible": False,
                "cancellation_status": "approved",
                "cancelled_at": now,
            })
            break

    replacement_token = None
    replacement = None
    if not entry.get("is_leader"):
        replacement_token, replacement = _promote_next_waitlisted(data, entry["group"])
    item.update({
        "replacement_name": replacement.get("name") if replacement else None,
        "replacement_token": replacement_token,
    })
    data["audit"].append({
        "action": "cancellation_approved",
        "token": token,
        "name": entry["name"],
        "group": entry["group"],
        "at": now,
        "by": reviewer,
        "replacement_name": item["replacement_name"],
    })
    data["audit"] = data["audit"][-1000:]
    return {
        "success": True,
        "request": item,
        "replacement": _ticket(replacement_token, replacement) if replacement_token and replacement else None,
    }


def _restore_cancellation(data: dict, request_id: str, reviewer: str) -> dict:
    item = next((row for row in data.get("cancellations", []) if row.get("id") == request_id), None)
    if not item:
        return {"error": "Cancellation record not found.", "status": 404}
    if item.get("status") not in {"approved", "cancelled"}:
        return {"error": "Only a completed cancellation can be restored.", "status": 409}

    token = item.get("token")
    archived = data.get("cancelled_tickets", {}).get(token)
    if not archived:
        return {"error": "The cancelled ticket archive is missing.", "status": 409}

    replacement_token = item.get("replacement_token")
    replacement = data.get("tokens", {}).get(replacement_token) if replacement_token else None
    if replacement and replacement.get("checked_in"):
        return {
            "error": "The promoted replacement has already checked in, so automatic restoration is blocked.",
            "status": 409,
        }

    now = datetime.now().isoformat(timespec="seconds")
    if replacement:
        replacement_key = _entry_key(replacement.get("name", ""), replacement.get("group", ""))
        data["tokens"].pop(replacement_token, None)
        data["entry_index"].pop(replacement_key, None)
        data["cancelled_tickets"][replacement_token] = {
            **replacement,
            "eligible": False,
            "cancellation_status": "promotion_reversed",
            "cancelled_at": now,
            "cancelled_by": reviewer,
        }
        for source in data.get("source_entries", []):
            if _entry_key(source.get("name", ""), source.get("group", "")) == replacement_key:
                source["eligible"] = False
                source.pop("promoted_from_waitlist", None)
                source.pop("promoted_at", None)
                source.pop("cancellation_status", None)
                break

    restored = {**archived, "eligible": True}
    for field in (
        "cancellation_status", "cancellation_request_id", "cancellation_requested_at",
        "cancelled_at", "cancelled_by",
    ):
        restored.pop(field, None)
    data["cancelled_tickets"].pop(token, None)
    data["tokens"][token] = restored
    original_key = _entry_key(restored["name"], restored["group"])
    data["entry_index"][original_key] = token
    for source in data.get("source_entries", []):
        if _entry_key(source.get("name", ""), source.get("group", "")) == original_key:
            source["eligible"] = True
            source.pop("cancellation_status", None)
            source.pop("cancelled_at", None)
            break

    item.update({"status": "restored", "restored_at": now, "restored_by": reviewer})
    data["audit"].append({
        "action": "cancellation_restored",
        "token": token,
        "name": restored["name"],
        "group": restored["group"],
        "at": now,
        "by": reviewer,
        "replacement_name": item.get("replacement_name"),
    })
    data["audit"] = data["audit"][-1000:]
    return {
        "success": True,
        "request": item,
        "restored": _ticket(token, restored),
        "replacement_revoked": bool(replacement),
    }


@router.post("/cancellations/{request_id}/approve")
async def approve_cancellation(request_id: str, user: User = Depends(get_current_user)):
    if not is_admin(user):
        return JSONResponse(status_code=403, content={"error": "Operator access is required."})
    result = await asyncio.to_thread(
        _mutate,
        lambda data: _review_cancellation(data, request_id, True, user.name),
    )
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/cancellations/{request_id}/reject")
async def reject_cancellation(request_id: str, user: User = Depends(get_current_user)):
    if not is_admin(user):
        return JSONResponse(status_code=403, content={"error": "Operator access is required."})
    result = await asyncio.to_thread(
        _mutate,
        lambda data: _review_cancellation(data, request_id, False, user.name),
    )
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/cancellations/{request_id}/restore")
async def restore_cancellation(request_id: str, user: User = Depends(get_current_user)):
    if not is_admin(user):
        return JSONResponse(status_code=403, content={"error": "Operator access is required."})
    result = await asyncio.to_thread(
        _mutate,
        lambda data: _restore_cancellation(data, request_id, user.name),
    )
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.get("/qr/{token}")
async def qr_image(token: str, request: Request):
    if not _valid_token(token) or token not in load_data()["tokens"]:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 QR입니다."})
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=9, border=4)
    qr.add_data(f"{str(request.base_url).rstrip('/')}/halloween/ticket/{token}")
    qr.make(fit=True)
    image = qr.make_image(fill_color="#09070d", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png", headers={"Cache-Control": "private, no-store"})


def _guard(user: User | None):
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다."})
    if not is_scanner(user):
        return JSONResponse(status_code=403, content={"error": "한국인 조원 계정만 입장 처리할 수 있습니다."})
    return None


@router.get("/roster")
async def roster():
    """Public read-only roster used by the no-login monitoring dashboard."""
    await ensure_roster()
    return snapshot(load_data(), include_tickets=True)


@router.get("/scanner-status")
async def scanner_status():
    """Public aggregate counts for the no-login entrance scanner."""
    await ensure_roster()
    return {"stats": snapshot(load_data())["stats"]}


@router.post("/checkin/{token}")
async def checkin(token: str, request: Request):
    """Confirm a valid ticket from the public entrance scanner."""
    if not _valid_token(token):
        return JSONResponse(status_code=400, content={"error": "잘못된 QR입니다."})
    current_user = get_current_user(request)
    actor = current_user.name if current_user else "public-scanner"

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "유효하지 않은 QR입니다.", "status": 404}
        if entry.get("checked_in"):
            return {"already_checked_in": True, **_ticket(token, entry)}
        now = datetime.now().isoformat(timespec="seconds")
        entry.update({"checked_in": True, "checked_in_at": now, "checked_in_by": actor})
        data["audit"].append({"action": "checkin", "token": token, "name": entry["name"], "at": now, "by": actor})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, "already_checked_in": False, **_ticket(token, entry)}

    result = await asyncio.to_thread(_mutate, apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/undo/{token}")
async def undo(token: str, user: User = Depends(get_current_user)):
    denied = _guard(user)
    if denied:
        return denied

    def apply(data: dict) -> dict:
        entry = data["tokens"].get(token)
        if not entry:
            return {"error": "유효하지 않은 QR입니다.", "status": 404}
        now = datetime.now().isoformat(timespec="seconds")
        entry.update({"checked_in": False, "checked_in_at": None, "checked_in_by": None})
        data["audit"].append({"action": "undo", "token": token, "name": entry["name"], "at": now, "by": user.name})
        data["audit"] = data["audit"][-1000:]
        return {"success": True, **_ticket(token, entry)}

    result = await asyncio.to_thread(_mutate, apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/sync")
async def sync(user: User = Depends(get_current_user)):
    if not is_admin(user):
        return JSONResponse(status_code=403, content={"error": "조장·부장 또는 관리자 권한이 필요합니다."})
    try:
        return await sync_sheet()
    except Exception as exc:
        return JSONResponse(status_code=502, content={"error": f"신청 시트 동기화 실패: {exc}"})


@router.get("/stream")
async def stream(request: Request, user: User = Depends(get_current_user)):
    denied = _guard(user)
    if denied:
        return denied

    async def events():
        last_revision = None
        started_at = time.monotonic()
        while time.monotonic() - started_at < 25 and not await request.is_disconnected():
            data = load_data()
            if data.get("revision") != last_revision:
                yield f"event: roster\ndata: {json.dumps(snapshot(data), ensure_ascii=False)}\n\n"
                last_revision = data.get("revision")
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})
