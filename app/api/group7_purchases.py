"""7조 버디 의류 주문 확인·사이즈·결제 관리 API."""
from __future__ import annotations

import asyncio
import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth.dependencies import User, get_current_user
from app.config import BASE_DIR, DATA_DIR, SECRET_KEY

router = APIRouter(prefix="/api/group7-purchases", tags=["group7-purchases"])

TARGET_GROUP = "7조"
ADMIN_NAME = "유한음"
SEED_PATH = BASE_DIR / "app" / "data" / "group7_purchase_seed.json"
DATA_PATH = DATA_DIR / "group7_purchases.json"
LOCK_PATH = DATA_DIR / "group7_purchases.lock"
SIZE_OPTIONS = ("NONE", "XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL")
CLAIM_TTL_SECONDS = 30 * 60
SHEET_CSV_URL = "https://docs.google.com/spreadsheets/d/1ERRcp9ikJwbEhww-Pbbk2mH8heQyirN8qcNyAVfqyK0/export?format=csv&gid=390561795"

_cache = {"data": None, "mtime_ns": -1}
_cache_lock = threading.RLock()


def _default_data() -> dict:
    return {"orders": {}, "revision": 0, "audit": [], "source": {}}


def _order_id(order: dict) -> str:
    raw = f"{order.get('sheet_row')}|{order.get('timestamp')}|{order.get('name')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _normalize_buddy_name(value: str) -> str:
    """이채영25 / 이채영(25)처럼 표시용 숫자가 붙은 이름을 동일하게 비교."""
    return "".join(re.findall(r"[가-힣]", str(value or "")))


def _normalize_size(value: object, *, allow_blank: bool = False) -> str:
    size = str(value or "").strip().upper()
    aliases = {"NO": "NONE", "N": "NONE", "X": "NONE", "3XL(XXXL)": "3XL", "XXXL": "3XL"}
    size = aliases.get(size, size)
    if allow_blank and not size:
        return ""
    if size not in SIZE_OPTIONS:
        raise ValueError("올바른 사이즈를 선택해 주세요.")
    return size


def _read_disk() -> dict:
    if not DATA_PATH.exists():
        return _default_data()
    with open(DATA_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    for key, value in _default_data().items():
        data.setdefault(key, value)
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
                raise TimeoutError("group7 purchase lock timeout")
            time.sleep(0.03)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        LOCK_PATH.unlink(missing_ok=True)


def _write_disk(data: dict) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{DATA_PATH}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, DATA_PATH)
    finally:
        temp_path.unlink(missing_ok=True)
    with _cache_lock:
        _cache.update({"data": data, "mtime_ns": DATA_PATH.stat().st_mtime_ns})


def _mutate(mutator: Callable[[dict], object]) -> object:
    with _file_lock():
        data = _read_disk()
        result = mutator(data)
        data["revision"] = int(data.get("revision", 0)) + 1
        _write_disk(data)
        return result


def _sync_source_orders(source_orders: list[dict], source_meta: dict) -> dict:
    def apply(data: dict) -> dict:
        created = source_updated = 0
        data["source"] = source_meta
        for source in source_orders:
            order_id = _order_id(source)
            existing = data["orders"].get(order_id)
            tshirt = _normalize_size(source.get("tshirt_size"), allow_blank=True)
            jacket = _normalize_size(source.get("jacket_size"), allow_blank=True)
            if not existing:
                data["orders"][order_id] = {
                    "id": order_id,
                    "sheet_row": source.get("sheet_row"),
                    "timestamp": source.get("timestamp", ""),
                    "name": source.get("name", "").strip(),
                    "group": TARGET_GROUP,
                    "korean_buddy": source.get("korean_buddy", "").strip(),
                    "tshirt_size": tshirt,
                    "jacket_size": jacket,
                    "paid": False,
                    "source_tshirt_size": tshirt,
                    "source_jacket_size": jacket,
                    "updated_at": None,
                    "updated_by": None,
                }
                created += 1
                continue
            if not existing.get("updated_by"):
                existing["tshirt_size"] = tshirt
                existing["jacket_size"] = jacket
            existing.update({
                "sheet_row": source.get("sheet_row"),
                "timestamp": source.get("timestamp", ""),
                "name": source.get("name", "").strip(),
                "group": TARGET_GROUP,
                "korean_buddy": source.get("korean_buddy", "").strip(),
                "source_tshirt_size": tshirt,
                "source_jacket_size": jacket,
            })
            source_updated += 1
        return {"source_count": len(source_orders), "created": created, "source_updated": source_updated}

    result = _mutate(apply)
    result["total"] = len(load_data(force=True)["orders"])
    return result


def sync_seed_orders() -> dict:
    """번들 seed를 신규 주문에 적용하고, 앱에서 바뀐 값은 보존."""
    with open(SEED_PATH, "r", encoding="utf-8") as handle:
        seed = json.load(handle)
    source_orders = [order for order in seed.get("orders", []) if order.get("group") == TARGET_GROUP]
    source_meta = {key: seed.get(key) for key in ("spreadsheet_id", "sheet_id", "sheet_name", "synced_at")}
    source_meta["mode"] = "bundled_seed"
    return _sync_source_orders(source_orders, source_meta)


def _sheet_size(value: str) -> str:
    text = str(value or "").strip()
    if "do not wish to buy" in text.casefold():
        return "NONE"
    if text == "XXXL(3XL)":
        return "3XL"
    return _normalize_size(text, allow_blank=True)


def sync_live_sheet_orders() -> dict:
    """공개 CSV 원본에서 최신 7조 응답을 가져와 신규·미편집 주문에 반영."""
    response = httpx.get(SHEET_CSV_URL, follow_redirects=True, timeout=20)
    response.raise_for_status()
    rows = list(csv.reader(io.StringIO(response.text)))
    source_orders = []
    for sheet_row, row in enumerate(rows[1:], start=2):
        if len(row) < 8:
            continue
        primary_group = str(row[3] if len(row) > 3 else "").strip()
        fallback_group = str(row[10] if len(row) > 10 else "").strip()
        group_text = primary_group or fallback_group
        if group_text not in {"7", "7조", "Group 7", "group 7"}:
            continue
        name = str(row[2] if len(row) > 2 else "").strip()
        if not name:
            continue
        buddy_text = str(row[4] if len(row) > 4 else "").strip()
        buddy_name = _normalize_buddy_name(buddy_text)
        if not buddy_name and len(row) > 11:
            buddy_name = _normalize_buddy_name(str(row[11]).strip())
        source_orders.append({
            "sheet_row": sheet_row,
            "timestamp": str(row[0]).strip(),
            "name": name,
            "group": TARGET_GROUP,
            "korean_buddy": buddy_name,
            "tshirt_size": _sheet_size(row[6] if len(row) > 6 else ""),
            "jacket_size": _sheet_size(row[7] if len(row) > 7 else ""),
        })
    source_meta = {
        "spreadsheet_id": "1ERRcp9ikJwbEhww-Pbbk2mH8heQyirN8qcNyAVfqyK0",
        "sheet_id": 390561795,
        "sheet_name": "Form Responses 1",
        "synced_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "live_csv",
    }
    return _sync_source_orders(source_orders, source_meta)


def is_group7_member(user: User | None) -> bool:
    return bool(user and user.group == TARGET_GROUP and not user.is_buddy)


def is_group7_admin(user: User | None) -> bool:
    return bool(user and user.name == ADMIN_NAME and user.group == TARGET_GROUP and user.is_admin)


def _claim_secret() -> bytes:
    return hashlib.sha256(f"group7-purchase|{SECRET_KEY}".encode()).digest()


def _encode_claim(order_id: str) -> str:
    payload = json.dumps(
        {"order_id": order_id, "exp": int(time.time()) + CLAIM_TTL_SECONDS, "purpose": "group7-size-edit"},
        separators=(",", ":"),
    ).encode()
    encoded = base64.urlsafe_b64encode(payload).rstrip(b"=")
    signature = hmac.new(_claim_secret(), encoded, hashlib.sha256).digest()
    return f"{encoded.decode()}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


def _decode_claim(token: str) -> str | None:
    try:
        encoded_text, signature_text = token.split(".", 1)
        encoded = encoded_text.encode()
        signature = base64.urlsafe_b64decode(signature_text + "=" * (-len(signature_text) % 4))
        expected = hmac.new(_claim_secret(), encoded, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(encoded_text + "=" * (-len(encoded_text) % 4)))
        if payload.get("purpose") != "group7-size-edit" or int(payload.get("exp", 0)) < int(time.time()):
            return None
        return str(payload.get("order_id", "")) or None
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def _public_order(order: dict) -> dict:
    return {key: order.get(key) for key in ("id", "name", "group", "tshirt_size", "jacket_size", "updated_at")}


def _manager_order(order: dict) -> dict:
    return {key: order.get(key) for key in (
        "id", "sheet_row", "timestamp", "name", "group", "korean_buddy", "tshirt_size", "jacket_size",
        "paid", "updated_at", "updated_by",
    )}


def _orders_for_user(data: dict, user: User) -> list[dict]:
    orders = list(data["orders"].values())
    if not is_group7_admin(user):
        member_key = _normalize_buddy_name(user.name)
        orders = [order for order in orders if _normalize_buddy_name(order.get("korean_buddy", "")) == member_key]
    orders.sort(key=lambda order: order.get("name", "").casefold())
    return orders


def _stats(orders: list[dict]) -> dict:
    return {
        "total": len(orders),
        "paid": sum(bool(order.get("paid")) for order in orders),
        "unpaid": sum(not bool(order.get("paid")) for order in orders),
        "tshirt": sum(order.get("tshirt_size") not in {"", "NONE"} for order in orders),
        "jacket": sum(order.get("jacket_size") not in {"", "NONE"} for order in orders),
        "incomplete": sum(not order.get("tshirt_size") or not order.get("jacket_size") for order in orders),
    }


@router.get("/suggest")
async def suggest_names(q: str = Query(default="", max_length=100)):
    query = q.strip().casefold()
    if not query:
        return {"suggestions": []}
    names = [
        {"name": order.get("name", "")}
        for order in load_data()["orders"].values()
        if query in order.get("name", "").casefold()
    ]
    names.sort(key=lambda item: (not item["name"].casefold().startswith(query), item["name"].casefold()))
    return {"suggestions": names[:12]}


@router.post("/claim")
async def claim_order(request: Request):
    body = await request.json()
    name = str(body.get("name", "")).strip().casefold()
    if not name:
        return JSONResponse(status_code=400, content={"error": "본인 이름을 입력해 주세요."})
    matches = [
        order for order in load_data()["orders"].values()
        if order.get("name", "").strip().casefold() == name
    ]
    if not matches:
        return JSONResponse(status_code=404, content={"error": "7조 주문 명단에서 이름을 찾을 수 없습니다."})
    if len(matches) > 1:
        return JSONResponse(status_code=409, content={"error": "같은 이름의 주문이 여러 개입니다. 한국인 조원에게 문의해 주세요."})
    order = matches[0]
    return {"edit_token": _encode_claim(order["id"]), "expires_in": CLAIM_TTL_SECONDS, "order": _public_order(order)}


def _claim_from_request(request: Request) -> tuple[str | None, JSONResponse | None]:
    token = request.headers.get("X-Purchase-Token", "").strip()
    order_id = _decode_claim(token)
    if not order_id:
        return None, JSONResponse(status_code=401, content={"error": "편집 인증이 만료되었습니다. 다시 확인해 주세요."})
    return order_id, None


@router.get("/me")
async def my_order(request: Request):
    order_id, denied = _claim_from_request(request)
    if denied:
        return denied
    order = load_data()["orders"].get(order_id)
    if not order:
        return JSONResponse(status_code=404, content={"error": "주문을 찾을 수 없습니다."})
    return {"order": _public_order(order), "size_options": SIZE_OPTIONS}


@router.post("/me")
async def update_my_order(request: Request):
    order_id, denied = _claim_from_request(request)
    if denied:
        return denied
    body = await request.json()
    try:
        tshirt = _normalize_size(body.get("tshirt_size"))
        jacket = _normalize_size(body.get("jacket_size"))
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    def apply(data: dict) -> dict:
        order = data["orders"].get(order_id)
        if not order:
            return {"error": "주문을 찾을 수 없습니다.", "status": 404}
        now = datetime.now().isoformat(timespec="seconds")
        order.update({"tshirt_size": tshirt, "jacket_size": jacket, "updated_at": now, "updated_by": "buddy:self"})
        data["audit"].append({"action": "size_update", "order_id": order_id, "at": now, "by": "buddy:self", "tshirt_size": tshirt, "jacket_size": jacket})
        data["audit"] = data["audit"][-2000:]
        return {"order": _public_order(order)}

    result = _mutate(apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


def _member_guard(user: User | None) -> JSONResponse | None:
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다."})
    if not is_group7_member(user):
        return JSONResponse(status_code=403, content={"error": "7조 한국인 조원만 이용할 수 있습니다."})
    return None


@router.get("/manager/orders")
async def manager_orders(user: User = Depends(get_current_user)):
    denied = _member_guard(user)
    if denied:
        return denied
    orders = _orders_for_user(load_data(), user)
    return {"orders": [_manager_order(order) for order in orders], "stats": _stats(orders), "size_options": SIZE_OPTIONS}


@router.post("/manager/orders/{order_id}")
async def update_manager_order(order_id: str, request: Request, user: User = Depends(get_current_user)):
    denied = _member_guard(user)
    if denied:
        return denied
    body = await request.json()
    try:
        tshirt = _normalize_size(body.get("tshirt_size"))
        jacket = _normalize_size(body.get("jacket_size"))
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    paid = bool(body.get("paid", False))

    def apply(data: dict) -> dict:
        order = data["orders"].get(order_id)
        if not order:
            return {"error": "주문을 찾을 수 없습니다.", "status": 404}
        if not is_group7_admin(user) and _normalize_buddy_name(order.get("korean_buddy", "")) != _normalize_buddy_name(user.name):
            return {"error": "본인 버디의 주문만 수정할 수 있습니다.", "status": 403}
        now = datetime.now().isoformat(timespec="seconds")
        order.update({"tshirt_size": tshirt, "jacket_size": jacket, "paid": paid, "updated_at": now, "updated_by": user.name})
        data["audit"].append({"action": "manager_update", "order_id": order_id, "at": now, "by": user.name, "paid": paid, "tshirt_size": tshirt, "jacket_size": jacket})
        data["audit"] = data["audit"][-2000:]
        return {"order": _manager_order(order)}

    result = _mutate(apply)
    if result.get("error"):
        return JSONResponse(status_code=result.pop("status"), content=result)
    return result


@router.post("/admin/sync-seed")
async def admin_sync_seed(user: User = Depends(get_current_user)):
    if not is_group7_admin(user):
        return JSONResponse(status_code=403, content={"error": "유한음 관리자만 이용할 수 있습니다."})
    try:
        return await asyncio.to_thread(sync_live_sheet_orders)
    except (httpx.HTTPError, ValueError) as exc:
        return JSONResponse(status_code=502, content={"error": f"Google Sheet 동기화 실패: {exc}"})


@router.get("/stream")
async def live_stream(request: Request, user: User = Depends(get_current_user)):
    denied = _member_guard(user)
    if denied:
        return denied

    async def events():
        last_revision = None
        heartbeat = 0
        started_at = time.monotonic()
        while time.monotonic() - started_at < 25 and not await request.is_disconnected():
            data = load_data()
            revision = data.get("revision", 0)
            if revision != last_revision:
                orders = _orders_for_user(data, user)
                payload = {"revision": revision, "stats": _stats(orders)}
                yield f"event: orders\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last_revision = revision
                heartbeat = 0
            else:
                heartbeat += 1
                if heartbeat >= 15:
                    yield ": keepalive\n\n"
                    heartbeat = 0
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})
