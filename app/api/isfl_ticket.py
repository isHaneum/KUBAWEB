"""
입실렌티 뒷풀이 QR 티켓 시스템
- 뒷풀이 참가자(한국인 조원 + 버디)에게 고유 UUID 토큰 발급
- QR 코드로 결제/입장 확인
- 스태프 스캐너로 체크인 처리
- Excel import로 2조 등 외부 데이터 추가 지원
"""
import json
import uuid
import io
import os
from pathlib import Path
from datetime import datetime, timezone

import qrcode
from qrcode.image.pil import PilImage

from fastapi import APIRouter, Request, Depends, UploadFile, File, Query
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth.dependencies import get_current_user, User

router = APIRouter(prefix="/api/isfl-ticket", tags=["isfl-ticket"])

TICKET_DATA_PATH = Path("/home/gksdm/kubaweb_fastapi/data/isfl_tickets.json")

# 관리자 + 행사 스태프
TICKET_STAFF_NAMES = ["유한음", "박효빈", "오여름", "박민주", "하성원", "임세연", "최희원"]

_cache = {"data": None, "mtime": 0}


# ──────────────────────────────────────────────────────────────────
# 헬퍼
# ──────────────────────────────────────────────────────────────────

def is_staff(user: User) -> bool:
    return user.name in TICKET_STAFF_NAMES or user.is_admin or user.is_leader


def load_tickets() -> dict:
    default: dict = {"tokens": {}, "name_index": {}}
    if not TICKET_DATA_PATH.exists():
        return default
    mtime = os.path.getmtime(TICKET_DATA_PATH)
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]
    with open(TICKET_DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    for k in default:
        if k not in data:
            data[k] = default[k]
    _cache["data"] = data
    _cache["mtime"] = mtime
    return data


def save_tickets(data: dict):
    TICKET_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(TICKET_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    _cache["data"] = data
    _cache["mtime"] = os.path.getmtime(TICKET_DATA_PATH)


def _index_key(name: str, group: str, ptype: str) -> str:
    """이름+조+타입 복합 키 (중복 방지)"""
    return f"{name}|{group}|{ptype}"


def _create_ticket_entry(name: str, ptype: str, group: str, payment: bool) -> tuple[str, dict]:
    """새 티켓 엔트리 생성 → (token, entry)"""
    token = str(uuid.uuid4())
    entry = {
        "name": name,
        "type": ptype,          # "member" | "buddy" | "extra"
        "group": group,
        "payment": bool(payment),
        "checked_in": False,
        "checked_in_at": None,
        "checked_in_by": None,
        "created_at": datetime.now().isoformat(),
    }
    return token, entry


# ──────────────────────────────────────────────────────────────────
# 전체 참가자 토큰 일괄 생성 (관리자 전용)
# ──────────────────────────────────────────────────────────────────

@router.post("/generate-all")
async def generate_all_tickets(request: Request, user: User = Depends(get_current_user)):
    """buddy_matching.json + isfl_data.json 에서 뒷풀이 체크된 모든 인원에게 토큰 발급"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    from app.api.buddy_matching import load_buddy_data, load_isfl_data

    buddy_data = load_buddy_data()
    isfl_data = load_isfl_data()
    tickets = load_tickets()

    created = 0
    skipped = 0

    # 1) 버디 데이터에서 isfl_afterparty=True 추출
    for member_name, buddies in buddy_data.items():
        for buddy in buddies:
            if not buddy.get("isfl_afterparty"):
                continue
            name = buddy.get("name", "").strip()
            group = buddy.get("matched_group", "").strip()
            payment = bool(buddy.get("isfl_payment", False))
            if not name or not group:
                continue
            key = _index_key(name, group, "buddy")
            if key in tickets["name_index"]:
                # 이미 존재 → 결제 상태만 업데이트
                existing_token = tickets["name_index"][key]
                tickets["tokens"][existing_token]["payment"] = payment
                skipped += 1
                continue
            token, entry = _create_ticket_entry(name, "buddy", group, payment)
            tickets["tokens"][token] = entry
            tickets["name_index"][key] = token
            created += 1

    # 2) 한국인 조원 self_participation 에서 afterparty=True 추출
    for mname, sp in isfl_data.get("self_participation", {}).items():
        if not sp.get("afterparty"):
            continue
        group = sp.get("group", "").strip()
        payment = bool(sp.get("payment", False))
        if not group:
            continue
        key = _index_key(mname, group, "member")
        if key in tickets["name_index"]:
            existing_token = tickets["name_index"][key]
            tickets["tokens"][existing_token]["payment"] = payment
            skipped += 1
            continue
        token, entry = _create_ticket_entry(mname, "member", group, payment)
        tickets["tokens"][token] = entry
        tickets["name_index"][key] = token
        created += 1

    # 3) extra_members 추가
    for group, extras in isfl_data.get("extra_members", {}).items():
        for extra in extras:
            name = (extra.get("name") or "").strip()
            if not name:
                continue
            payment = bool(extra.get("payment", False))
            key = _index_key(name, group, "extra")
            if key in tickets["name_index"]:
                existing_token = tickets["name_index"][key]
                tickets["tokens"][existing_token]["payment"] = payment
                skipped += 1
                continue
            token, entry = _create_ticket_entry(name, "extra", group, payment)
            tickets["tokens"][token] = entry
            tickets["name_index"][key] = token
            created += 1

    save_tickets(tickets)
    total = len(tickets["tokens"])
    return {"success": True, "created": created, "updated": skipped, "total": total}


# ──────────────────────────────────────────────────────────────────
# Excel import (2조 등 외부 데이터)
# ──────────────────────────────────────────────────────────────────

@router.post("/import-excel")
async def import_excel(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user)
):
    """Excel 파일(xlsx)에서 참가자 목록 import
    컬럼 형식: 이름, 타입(member/buddy/extra), 조, 결제(O/X 또는 true/false)
    헤더 자동 감지 – 빈 줄/헤더 줄 건너뜀
    """
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})
    if not file.filename.endswith((".xlsx", ".xls")):
        return JSONResponse(status_code=400, content={"error": "xlsx 파일만 지원합니다"})

    try:
        import openpyxl
        content = await file.read()
        wb = openpyxl.load_workbook(io.BytesIO(content))
        ws = wb.active

        tickets = load_tickets()
        created = 0
        skipped = 0
        errors = []

        header_found = False
        col_name = col_type = col_group = col_payment = -1

        for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = [str(c).strip() if c is not None else "" for c in row]
            if all(c == "" for c in cells):
                continue

            # 헤더 감지
            if not header_found:
                lower = [c.lower() for c in cells]
                for i, h in enumerate(lower):
                    if "이름" in h or "name" in h:
                        col_name = i
                    if "타입" in h or "type" in h or "구분" in h:
                        col_type = i
                    if "조" in h or "group" in h:
                        col_group = i
                    if "결제" in h or "payment" in h or "납부" in h:
                        col_payment = i
                if col_name >= 0:
                    header_found = True
                    continue
                else:
                    # 헤더가 없으면 컬럼 순서: 이름, 타입, 조, 결제
                    col_name, col_type, col_group, col_payment = 0, 1, 2, 3
                    header_found = True

            # 데이터 행 처리
            try:
                name = cells[col_name] if col_name < len(cells) else ""
                ptype = cells[col_type].lower() if col_type >= 0 and col_type < len(cells) else "buddy"
                group = cells[col_group] if col_group >= 0 and col_group < len(cells) else ""
                pay_raw = cells[col_payment] if col_payment >= 0 and col_payment < len(cells) else ""
            except IndexError:
                continue

            if not name or name.lower() in ("이름", "name", "none", ""):
                continue

            # 타입 정규화
            if ptype in ("조원", "한국인", "member", "korean"):
                ptype = "member"
            elif ptype in ("버디", "buddy", "exchange", "외국인"):
                ptype = "buddy"
            else:
                ptype = "buddy"  # 기본값

            # 조 정규화
            if group and not group.endswith("조") and group.isdigit():
                group = f"{group}조"

            # 결제 여부
            payment = pay_raw.lower() in ("o", "true", "1", "yes", "완료", "납부", "✓", "v")

            if not name or not group:
                errors.append(f"행 {row_idx}: 이름/조 누락 ({cells})")
                continue

            key = _index_key(name, group, ptype)
            if key in tickets["name_index"]:
                existing_token = tickets["name_index"][key]
                tickets["tokens"][existing_token]["payment"] = payment
                skipped += 1
                continue

            token, entry = _create_ticket_entry(name, ptype, group, payment)
            tickets["tokens"][token] = entry
            tickets["name_index"][key] = token
            created += 1

        save_tickets(tickets)
        return {
            "success": True,
            "created": created,
            "updated": skipped,
            "total": len(tickets["tokens"]),
            "errors": errors[:10]
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": f"파일 처리 오류: {str(e)}"})


# ──────────────────────────────────────────────────────────────────
# 개별 참가자 수동 추가 / 삭제
# ──────────────────────────────────────────────────────────────────

@router.post("/add")
async def add_ticket(request: Request, user: User = Depends(get_current_user)):
    """단일 참가자 수동 추가 / 결제 상태 업데이트"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    body = await request.json()
    name = (body.get("name") or "").strip()
    ptype = body.get("type", "buddy")
    group = (body.get("group") or "").strip()
    payment = bool(body.get("payment", False))

    if not name or not group:
        return JSONResponse(status_code=400, content={"error": "이름과 조는 필수입니다"})

    tickets = load_tickets()
    key = _index_key(name, group, ptype)

    if key in tickets["name_index"]:
        # 기존 항목 결제 상태 업데이트
        token = tickets["name_index"][key]
        tickets["tokens"][token]["payment"] = payment
        save_tickets(tickets)
        return {"success": True, "action": "updated", "token": token}

    token, entry = _create_ticket_entry(name, ptype, group, payment)
    tickets["tokens"][token] = entry
    tickets["name_index"][key] = token
    save_tickets(tickets)
    return {"success": True, "action": "created", "token": token}


@router.delete("/revoke/{token}")
async def revoke_ticket(token: str, request: Request, user: User = Depends(get_current_user)):
    """티켓 취소 (관리자 전용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not (user.is_admin or user.name in ["유한음", "박효빈", "오여름", "박민주"]):
        return JSONResponse(status_code=403, content={"error": "관리자만 취소 가능"})

    tickets = load_tickets()
    if token not in tickets["tokens"]:
        return JSONResponse(status_code=404, content={"error": "티켓을 찾을 수 없습니다"})

    entry = tickets["tokens"].pop(token)
    key = _index_key(entry["name"], entry["group"], entry["type"])
    tickets["name_index"].pop(key, None)
    save_tickets(tickets)
    return {"success": True, "revoked": entry["name"]}


# ──────────────────────────────────────────────────────────────────
# 내 티켓 조회 (로그인 사용자 본인)
# ──────────────────────────────────────────────────────────────────

@router.get("/my-ticket")
async def my_ticket(request: Request, user: User = Depends(get_current_user)):
    """로그인한 사용자 본인의 티켓 토큰 반환"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    tickets = load_tickets()
    # 본인 이름 + 조 + member 타입으로 검색
    for ptype in ("member", "buddy", "extra"):
        key = _index_key(user.name, user.group, ptype)
        if key in tickets["name_index"]:
            token = tickets["name_index"][key]
            entry = tickets["tokens"].get(token, {})
            return {"token": token, **entry}

    return JSONResponse(status_code=404, content={"error": "티켓이 없습니다. 뒷풀이 명단에 등록되지 않았거나 아직 티켓이 발급되지 않았습니다."})


# ──────────────────────────────────────────────────────────────────
# QR 코드 이미지 생성
# ──────────────────────────────────────────────────────────────────

@router.get("/qr/{token}")
async def get_qr_image(token: str, request: Request):
    """티켓 QR 코드 PNG 이미지 반환 (로그인 불필요 – URL 자체가 비밀)"""
    # token 형식 검증 (UUID4)
    try:
        uuid.UUID(token, version=4)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "잘못된 토큰 형식"})

    tickets = load_tickets()
    if token not in tickets["tokens"]:
        return JSONResponse(status_code=404, content={"error": "티켓을 찾을 수 없습니다"})

    base_url = str(request.base_url).rstrip("/")
    ticket_url = f"{base_url}/ticket/{token}"

    qr = qrcode.QRCode(
        version=3,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(ticket_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="image/png",
        headers={"Cache-Control": "no-store"}
    )


# ──────────────────────────────────────────────────────────────────
# 티켓 검증 (QR 스캔 → 체크인)
# ──────────────────────────────────────────────────────────────────

@router.get("/verify/{token}")
async def verify_ticket(token: str):
    """티켓 정보 반환 (스캐너용 – 로그인 불필요, 토큰이 비밀 역할)"""
    try:
        uuid.UUID(token, version=4)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "잘못된 토큰 형식"})

    tickets = load_tickets()
    entry = tickets["tokens"].get(token)
    if not entry:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 티켓"})

    return {
        "valid": True,
        "token": token,
        "name": entry["name"],
        "type": entry["type"],
        "group": entry["group"],
        "payment": entry["payment"],
        "checked_in": entry["checked_in"],
        "checked_in_at": entry.get("checked_in_at"),
        "checked_in_by": entry.get("checked_in_by"),
    }


@router.post("/checkin/{token}")
async def checkin_ticket(token: str, request: Request, user: User = Depends(get_current_user)):
    """체크인 처리 (누구나 가능)"""
    try:
        uuid.UUID(token, version=4)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "잘못된 토큰 형식"})

    tickets = load_tickets()
    entry = tickets["tokens"].get(token)
    if not entry:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 티켓"})

    if entry["checked_in"]:
        return {
            "success": False,
            "already_checked_in": True,
            "name": entry["name"],
            "group": entry["group"],
            "checked_in_at": entry["checked_in_at"],
            "checked_in_by": entry["checked_in_by"],
        }

    entry["checked_in"] = True
    entry["checked_in_at"] = datetime.now().isoformat()
    entry["checked_in_by"] = user.name if user else "스태프"
    save_tickets(tickets)

    return {
        "success": True,
        "already_checked_in": False,
        "name": entry["name"],
        "group": entry["group"],
        "payment": entry["payment"],
    }


@router.post("/undo-checkin/{token}")
async def undo_checkin(token: str, request: Request, user: User = Depends(get_current_user)):
    """체크인 취소 (누구나 가능)"""
    try:
        uuid.UUID(token, version=4)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "잘못된 토큰 형식"})

    tickets = load_tickets()
    entry = tickets["tokens"].get(token)
    if not entry:
        return JSONResponse(status_code=404, content={"error": "유효하지 않은 티켓"})

    entry["checked_in"] = False
    entry["checked_in_at"] = None
    entry["checked_in_by"] = None
    save_tickets(tickets)
    return {"success": True, "name": entry["name"]}


# ──────────────────────────────────────────────────────────────────
# 결제 상태 업데이트
# ──────────────────────────────────────────────────────────────────

@router.post("/update-payment/{token}")
async def update_payment(token: str, request: Request, user: User = Depends(get_current_user)):
    """결제 여부 수정 (스태프)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    try:
        uuid.UUID(token, version=4)
    except ValueError:
        return JSONResponse(status_code=400, content={"error": "잘못된 토큰 형식"})

    body = await request.json()
    payment = bool(body.get("payment", False))

    tickets = load_tickets()
    entry = tickets["tokens"].get(token)
    if not entry:
        return JSONResponse(status_code=404, content={"error": "티켓을 찾을 수 없습니다"})

    entry["payment"] = payment
    save_tickets(tickets)
    return {"success": True, "payment": payment}


# ──────────────────────────────────────────────────────────────────
# 전체 명단 조회 (스태프)
# ──────────────────────────────────────────────────────────────────

@router.get("/list")
async def ticket_list(request: Request, user: User = Depends(get_current_user)):
    """전체 티켓 명단 (스태프 전용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    tickets = load_tickets()
    entries = []
    for token, entry in tickets["tokens"].items():
        entries.append({"token": token, **entry})

    # 조 → 이름 정렬
    entries.sort(key=lambda x: (x.get("group", ""), x.get("name", "")))

    total = len(entries)
    paid = sum(1 for e in entries if e.get("payment"))
    checked_in = sum(1 for e in entries if e.get("checked_in"))

    return {
        "tickets": entries,
        "stats": {
            "total": total,
            "paid": paid,
            "unpaid": total - paid,
            "checked_in": checked_in,
            "not_checked_in": total - checked_in,
        }
    }


# ──────────────────────────────────────────────────────────────────
# 공개 API – 로그인 불필요
# ──────────────────────────────────────────────────────────────────

@router.get("/suggest")
async def suggest_names(q: str = Query(..., description="검색어 (부분 일치)")):
    """자동완성용 이름 제안 (부분 일치, 최대 8개, 이름만 반환)"""
    q_stripped = q.strip()
    if len(q_stripped) < 1:
        return {"suggestions": []}

    tickets = load_tickets()
    q_lower = q_stripped.lower()
    seen = set()
    suggestions = []
    for entry in tickets["tokens"].values():
        n = entry["name"]
        if q_lower in n.lower() and n not in seen:
            seen.add(n)
            suggestions.append({"name": n, "group": entry["group"], "type": entry["type"]})
        if len(suggestions) >= 8:
            break
    suggestions.sort(key=lambda x: (not x["name"].lower().startswith(q_lower), x["name"]))
    return {"suggestions": suggestions[:8]}


@router.get("/lookup")
async def lookup_by_name(name: str = Query(..., description="참가자 이름")):
    """이름으로 티켓 검색 (로그인 불필요)
    동명이인이 있을 경우 여러 결과 반환.
    """
    name_stripped = name.strip()
    if not name_stripped or len(name_stripped) < 1:
        return JSONResponse(status_code=400, content={"error": "Name is required"})

    tickets = load_tickets()
    name_lower = name_stripped.lower()
    results = []
    for token, entry in tickets["tokens"].items():
        if entry["name"].lower() == name_lower:
            results.append({
                "token": token,
                "name": entry["name"],
                "type": entry["type"],
                "group": entry["group"],
                "payment": entry["payment"],
                "checked_in": entry["checked_in"],
                "checked_in_at": entry.get("checked_in_at"),
            })

    if not results:
        return JSONResponse(
            status_code=404,
            content={"error": "Name not found in the registration list", "name": name_stripped}
        )

    return {"results": results, "count": len(results)}


@router.get("/participants")
async def get_participants():
    """전체 참가자 명단 탭용 (로그인 불필요)
    이름·조·타입만 반환 (결제/체크인 상태 제외 – 개인정보 보호)
    """
    tickets = load_tickets()
    members = []
    buddies = []

    for token, entry in tickets["tokens"].items():
        item = {
            "name": entry["name"],
            "group": entry["group"],
        }
        if entry["type"] == "member":
            members.append(item)
        else:  # buddy / extra
            buddies.append(item)

    members.sort(key=lambda x: (x["group"], x["name"]))
    buddies.sort(key=lambda x: (x["group"], x["name"]))

    return {
        "members": members,
        "buddies": buddies,
        "total": len(tickets["tokens"]),
    }


# ──────────────────────────────────────────────────────────────────
# 2조 등 buddy_matching에서 특정 그룹 일괄 티켓 생성 (스태프)
# ──────────────────────────────────────────────────────────────────

@router.post("/generate-from-buddy-matching")
async def generate_from_buddy_matching(
    request: Request,
    user: User = Depends(get_current_user)
):
    """buddy_matching.json에서 특정 조의 모든 인원(한국인+버디)에 티켓 발급
    afterparty 여부와 무관하게 해당 조 전원 발급 (뒷풀이 명단 수동 확인용).
    """
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    body = await request.json()
    target_group = (body.get("group") or "").strip()  # e.g. "2조"
    payment_default = bool(body.get("payment_default", False))

    if not target_group:
        return JSONResponse(status_code=400, content={"error": "조를 지정해 주세요 (예: 2조)"})

    from app.api.buddy_matching import load_buddy_data, load_isfl_data

    buddy_data = load_buddy_data()
    isfl_data = load_isfl_data()
    tickets = load_tickets()

    created = 0
    skipped = 0

    # 버디 추가
    seen_buddies: set = set()
    for member_name, buddies in buddy_data.items():
        for buddy in buddies:
            if buddy.get("matched_group") != target_group:
                continue
            name = buddy.get("name", "").strip()
            if not name or name in seen_buddies:
                continue
            seen_buddies.add(name)
            payment = payment_default
            key = _index_key(name, target_group, "buddy")
            if key in tickets["name_index"]:
                skipped += 1
                continue
            token, entry = _create_ticket_entry(name, "buddy", target_group, payment)
            tickets["tokens"][token] = entry
            tickets["name_index"][key] = token
            created += 1

    # 한국인 조원 추가
    for member_name, buddies in buddy_data.items():
        if not any(b.get("matched_group") == target_group for b in buddies):
            continue
        sp = isfl_data.get("self_participation", {}).get(member_name, {})
        payment = sp.get("payment", payment_default)
        key = _index_key(member_name, target_group, "member")
        if key in tickets["name_index"]:
            skipped += 1
            continue
        token, entry = _create_ticket_entry(member_name, "member", target_group, bool(payment))
        tickets["tokens"][token] = entry
        tickets["name_index"][key] = token
        created += 1

    save_tickets(tickets)
    return {
        "success": True,
        "group": target_group,
        "created": created,
        "skipped": skipped,
        "total": len(tickets["tokens"]),
    }

