"""
버디 매칭 관리 API
한국인 조원 ↔ 교환학생 버디 매칭 데이터 관리
- 메모리 캐시로 파일 I/O 최소화
- stats를 group-buddies에 포함하여 API 호출 1회로 축소
"""
import json
import asyncio
import csv
import io
import os
import re
import threading
from pathlib import Path
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth.dependencies import get_current_user, User
from app.database import load_csv
from app.config import DATA_DIR

router = APIRouter(prefix="/api/buddy-matching", tags=["buddy-matching"])

BUDDY_DATA_PATH = DATA_DIR / "buddy_matching.json"

# ── 메모리 캐시 ──
_cache = {"data": None, "mtime": 0}
_buddy_lock = threading.RLock()
_buddy_update_lock = asyncio.Lock()


def is_operations(user: User) -> bool:
    """운영진 계정만 전체 매칭 데이터에 접근할 수 있다."""
    return user.is_admin


def is_manager(user: User) -> bool:
    """조장, 부장, 운영진 여부"""
    return user.is_leader or user.is_deputy or is_operations(user)


def _member_group(buddies: list[dict]) -> str:
    return buddies[0].get("matched_group", "") if buddies else ""


def _display_member_name(member_name: str) -> str:
    """동명이인 구분용 입학연도 접미사는 내부 키에만 남기고 화면에서는 숨긴다."""
    return re.sub(r"\d{2}$", "", str(member_name or ""))


def _resolve_member_key(data: dict, user: User) -> str:
    """로그인 이름과 엑셀의 동명이인 구분 이름(예: 김시현21)을 연결한다."""
    if user.name in data:
        return user.name
    candidates = [
        key for key, buddies in data.items()
        if re.sub(r"\d{2}$", "", key) == user.name
        and _member_group(buddies) == user.group
    ]
    return candidates[0] if len(candidates) == 1 else user.name


def _validate_group(group: str) -> str:
    group = (group or "").strip()
    if group and not re.fullmatch(r"[1-7]조", group):
        raise ValueError("올바른 조를 선택해 주세요")
    return group


def _read_scope(user: User, requested_group: str = "") -> str:
    """조장·운영진은 전체 조, 일반 조원은 자기 조만 조회한다."""
    requested_group = _validate_group(requested_group)
    if is_manager(user):
        return requested_group
    if user.is_buddy:
        raise PermissionError("한국인 조원만 버디 연락 현황을 조회할 수 있습니다")
    if requested_group and requested_group != user.group:
        raise PermissionError("자기 조의 버디 연락 현황만 조회할 수 있습니다")
    return user.group


def load_buddy_data() -> dict:
    """메모리 캐시 + mtime 체크로 파일 읽기 최소화"""
    if not BUDDY_DATA_PATH.exists():
        return {}
    mtime = os.path.getmtime(BUDDY_DATA_PATH)
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]
    with _buddy_lock:
        with open(BUDDY_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    _cache["data"] = data
    _cache["mtime"] = mtime
    return data


def save_buddy_data(data: dict):
    """저장 후 캐시도 갱신"""
    BUDDY_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = Path(f"{BUDDY_DATA_PATH}.{os.getpid()}.{threading.get_ident()}.tmp")
    with _buddy_lock:
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, BUDDY_DATA_PATH)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        _cache["data"] = data
        _cache["mtime"] = os.path.getmtime(BUDDY_DATA_PATH)


def _compute_stats(data: dict, filter_group: str = "") -> dict:
    """통계 계산 (내부 헬퍼)"""
    stats = {"total": 0, "contacted": 0, "not_contacted": 0, "unreachable": 0, "by_group": {}}
    for member_name, buddies in data.items():
        for buddy in buddies:
            mg = buddy.get("matched_group", "")
            if filter_group and mg != filter_group:
                continue
            stats["total"] += 1
            st = buddy.get("contact_status", "미연락")
            if st == "연락완료":
                stats["contacted"] += 1
            elif st == "연락불가":
                stats["unreachable"] += 1
            else:
                stats["not_contacted"] += 1
            if mg not in stats["by_group"]:
                stats["by_group"][mg] = {"total": 0, "contacted": 0, "not_contacted": 0, "unreachable": 0}
            gs = stats["by_group"][mg]
            gs["total"] += 1
            if st == "연락완료":
                gs["contacted"] += 1
            elif st == "연락불가":
                gs["unreachable"] += 1
            else:
                gs["not_contacted"] += 1
    return stats


@router.get("/my-buddies")
async def get_my_buddies(request: Request, user: User = Depends(get_current_user)):
    """현재 로그인한 사용자의 매칭된 버디 목록"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    data = load_buddy_data()
    member_key = _resolve_member_key(data, user)
    buddies = data.get(member_key, [])
    return {
        "buddies": buddies,
        "member_name": member_key,
        "member_display_name": _display_member_name(member_key),
    }


@router.get("/group-buddies")
async def get_group_buddies(
    request: Request,
    group: str = Query(default="", description="조 필터 (비어있으면 본인 조 또는 전체)"),
    user: User = Depends(get_current_user)
):
    """조장·운영진은 전체 조, 일반 조원은 자기 조의 전체 매칭을 조회한다."""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        filter_group = _read_scope(user, group)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    data = load_buddy_data()
    editable_member_key = "" if is_operations(user) else _resolve_member_key(data, user)

    result = []
    for member_name, buddies in data.items():
        if not buddies:
            continue
        matched_group = buddies[0].get("matched_group", "")
        if filter_group and matched_group != filter_group:
            continue
        for buddy in buddies:
            result.append({
                **buddy,
                "member_name": member_name,
                "member_display_name": _display_member_name(member_name),
                "can_edit": is_operations(user) or member_name == editable_member_key,
            })

    result.sort(key=lambda x: (x.get("matched_group", ""), x.get("member_name", "")))
    # stats도 같이 반환 → 클라이언트가 2번 호출할 필요 없음
    stats = _compute_stats(data, filter_group)
    return {"buddies": result, "filter_group": filter_group, "stats": stats}


@router.post("/update-status")
async def update_buddy_status(request: Request, user: User = Depends(get_current_user)):
    """본인 버디의 연락 상태·메모는 수정할 수 있고, 전체 관리는 운영 관리자만 한다."""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    await _buddy_update_lock.acquire()
    try:
        body = await request.json()
        requested_member = str(body.get("member_name", "")).strip()
        buddy_name = body.get("buddy_name", "")
        buddy_id = str(body.get("buddy_id", "")).strip()
        contact_status = body.get("contact_status")
        notes = body.get("notes")
        new_matched_member = body.get("new_matched_member")  # 매칭 조원 변경
        # 상세 내역 수정 필드들
        update_fields = body.get("update_fields")  # dict of field: value

        if not buddy_name:
            return JSONResponse(status_code=400, content={"error": "필수 정보 누락"})

        data = load_buddy_data()
        member_name = requested_member
        if not member_name:
            return JSONResponse(status_code=400, content={"error": "매칭 조원 정보 누락"})

        if not is_operations(user):
            if user.is_buddy or member_name != _resolve_member_key(data, user):
                return JSONResponse(
                    status_code=403,
                    content={"error": "본인에게 배정된 버디만 수정할 수 있습니다"},
                )
            if update_fields:
                return JSONResponse(status_code=403, content={"error": "상세 정보 수정은 운영진만 가능합니다"})
            if new_matched_member:
                return JSONResponse(status_code=403, content={"error": "매칭 변경은 운영진만 가능합니다"})

        buddies = data.get(member_name, [])
        target_buddy = None
        target_idx = -1
        for idx, buddy in enumerate(buddies):
            if (buddy_id and str(buddy.get("student_id", "")) == buddy_id) or (
                not buddy_id and buddy.get("name") == buddy_name
            ):
                target_buddy = buddy
                target_idx = idx
                break

        if target_buddy is None:
            return JSONResponse(status_code=404, content={"error": "버디를 찾을 수 없습니다"})

        # 연락 상태/메모 업데이트
        if contact_status is not None:
            if contact_status not in {"미연락", "연락완료", "연락불가"}:
                return JSONResponse(status_code=400, content={"error": "올바른 연락 상태를 선택해 주세요"})
            target_buddy["contact_status"] = contact_status
        if notes is not None:
            target_buddy["notes"] = str(notes).strip()[:500]

        # 상세 내역 업데이트
        editable_fields = ["name", "student_id", "program", "region", "country",
                           "university", "email1", "email2", "phone", "nationality", "gender"]
        if update_fields and not is_operations(user):
            return JSONResponse(status_code=403, content={"error": "상세 정보 수정은 운영진만 가능합니다"})
        if update_fields and isinstance(update_fields, dict):
            for field, value in update_fields.items():
                if field in editable_fields:
                    target_buddy[field] = str(value).strip()[:300]

        # 매칭 조원 변경 (다른 멤버로 이동)
        if new_matched_member and not is_operations(user):
            return JSONResponse(status_code=403, content={"error": "매칭 변경은 운영진만 가능합니다"})
        if new_matched_member and new_matched_member != member_name:
            if new_matched_member not in data:
                data[new_matched_member] = []
            target_buddy["matched_member"] = new_matched_member
            # 기존 멤버에서 제거
            buddies.pop(target_idx)
            data[member_name] = buddies
            # 새 멤버에 추가
            data[new_matched_member].append(target_buddy)
        else:
            data[member_name] = buddies

        save_buddy_data(data)
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
    finally:
        _buddy_update_lock.release()


@router.get("/members")
async def get_member_list(request: Request, user: User = Depends(get_current_user)):
    """매칭된 한국인 조원 목록 (매칭 조원 변경 드롭다운용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    if not is_manager(user):
        return JSONResponse(status_code=403, content={"error": "조장·부장·운영진 권한이 필요합니다"})
    data = load_buddy_data()
    members = {}
    for name, buddies in data.items():
        grp = buddies[0].get("matched_group", "") if buddies else ""
        if not is_operations(user) and grp != user.group:
            continue
        members[name] = grp
    return {
        "members": members,
        "member_labels": {name: _display_member_name(name) for name in members},
    }


@router.get("/download")
async def download_buddy_data(
    request: Request,
    group: str = Query(default="", description="조 필터"),
    user: User = Depends(get_current_user)
):
    """버디 매칭 데이터 CSV 다운로드"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    data = load_buddy_data()

    try:
        filter_group = _read_scope(user, group)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "조", "한국인 조원", "버디 이름", "학번", "프로그램", "지역", "나라",
        "출신교", "이메일1", "이메일2", "전화번호", "국적", "성별", "연락 상태", "메모"
    ])

    for member_name, buddies in sorted(data.items(), key=lambda x: x[1][0].get("matched_group", "") if x[1] else ""):
        if not buddies:
            continue
        matched_group = buddies[0].get("matched_group", "")
        if filter_group and matched_group != filter_group:
            continue
        for buddy in buddies:
            writer.writerow([
                buddy.get("matched_group", ""),
                _display_member_name(member_name),
                buddy.get("name", ""),
                buddy.get("student_id", ""),
                buddy.get("program", ""),
                buddy.get("region", ""),
                buddy.get("country", ""),
                buddy.get("university", ""),
                buddy.get("email1", ""),
                buddy.get("email2", ""),
                buddy.get("phone", ""),
                buddy.get("nationality", ""),
                buddy.get("gender", ""),
                buddy.get("contact_status", "미연락"),
                buddy.get("notes", ""),
            ])

    output.seek(0)
    bom = "\ufeff"
    content = bom + output.getvalue()

    scope = filter_group if filter_group else "all"
    filename = f"buddy_matching_{scope}.csv"

    from urllib.parse import quote
    encoded_filename = quote(filename)

    return StreamingResponse(
        io.BytesIO(content.encode("utf-8-sig")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
    )


@router.get("/stats")
async def get_buddy_stats(
    request: Request,
    group: str = Query(default="", description="조 필터"),
    user: User = Depends(get_current_user)
):
    """버디 매칭 통계"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    data = load_buddy_data()

    try:
        filter_group = _read_scope(user, group)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    return _compute_stats(data, filter_group)


@router.get("/groups")
async def get_buddy_groups(request: Request, user: User = Depends(get_current_user)):
    """버디 매칭 데이터에 있는 조 목록"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    data = load_buddy_data()
    groups = set()
    for member_name, buddies in data.items():
        for buddy in buddies:
            g = buddy.get("matched_group", "")
            if g:
                groups.add(g)

    if not is_manager(user):
        groups = {g for g in groups if g == user.group}
    return {"groups": sorted(groups)}


@router.get("/search")
async def search_buddies(
    request: Request,
    q: str = Query(default="", max_length=100),
    group: str = Query(default=""),
    country: str = Query(default="", max_length=100),
    gender: str = Query(default="", max_length=50),
    university: str = Query(default="", max_length=200),
    user: User = Depends(get_current_user),
):
    """텍스트 및 국가·성별·학교 필터를 결합해 범위 내 버디를 검색한다."""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    try:
        filter_group = _read_scope(user, group)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    query = (q or "").strip().casefold()
    country_filter = (country or "").strip().casefold()
    gender_filter = (gender or "").strip().casefold()
    university_filter = (university or "").strip().casefold()
    if not any((query, country_filter, gender_filter, university_filter)):
        return {"results": [], "count": 0, "filter_group": filter_group}

    results = []
    for member_name, buddies in load_buddy_data().items():
        for buddy in buddies:
            buddy_group = buddy.get("matched_group", "")
            if filter_group and buddy_group != filter_group:
                continue
            buddy_countries = {
                str(buddy.get("country", "")).strip().casefold(),
                str(buddy.get("nationality", "")).strip().casefold(),
            }
            if country_filter and country_filter not in buddy_countries:
                continue
            if gender_filter and gender_filter != str(buddy.get("gender", "")).strip().casefold():
                continue
            if university_filter and university_filter != str(buddy.get("university", "")).strip().casefold():
                continue
            haystack = " ".join(str(buddy.get(field, "")) for field in (
                "name", "student_id", "university", "email1", "email2",
                "phone", "nationality", "country", "major",
            ))
            haystack = f"{member_name} {buddy_group} {haystack}".casefold()
            if query and query not in haystack:
                continue
            results.append({
                "member_name": member_name,
                "member_display_name": _display_member_name(member_name),
                "matched_group": buddy_group,
                "name": buddy.get("name", ""),
                "university": buddy.get("university", ""),
                "nationality": buddy.get("nationality", ""),
                "country": buddy.get("country", ""),
            })

    results.sort(key=lambda item: (
        0 if str(item.get("name", "")).casefold().startswith(query) else 1,
        item.get("matched_group", ""), item.get("member_name", ""), item.get("name", ""),
    ))
    total = len(results)
    return {"results": results, "count": total, "truncated": False, "filter_group": filter_group}


@router.get("/filters")
async def get_buddy_filters(
    request: Request,
    group: str = Query(default=""),
    user: User = Depends(get_current_user),
):
    """현재 권한 범위의 국가·성별·학교 필터 선택지를 반환한다."""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    try:
        filter_group = _read_scope(user, group)
    except PermissionError as exc:
        return JSONResponse(status_code=403, content={"error": str(exc)})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    countries, genders, universities = set(), set(), set()
    for buddies in load_buddy_data().values():
        for buddy in buddies:
            if filter_group and buddy.get("matched_group", "") != filter_group:
                continue
            for field in ("country", "nationality"):
                value = str(buddy.get(field, "") or "").strip()
                if value:
                    countries.add(value)
            gender_value = str(buddy.get("gender", "") or "").strip()
            university_value = str(buddy.get("university", "") or "").strip()
            if gender_value:
                genders.add(gender_value)
            if university_value:
                universities.add(university_value)
    return {
        "countries": sorted(countries, key=str.casefold),
        "genders": sorted(genders, key=str.casefold),
        "universities": sorted(universities, key=str.casefold),
        "filter_group": filter_group,
    }


@router.get("/registered-buddies")
async def get_registered_buddies(
    request: Request,
    user: User = Depends(get_current_user)
):
    """웹에 가입한 버디 목록 (조별 그룹화)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    if not is_manager(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    users_df = load_csv("users")
    buddy_users = users_df[users_df["역할"] == "buddy"]

    by_group = {}
    for _, row in buddy_users.iterrows():
        grp = str(row.get("조", "미정") or "미정")
        name = str(row.get("이름", ""))
        university = str(row.get("대학교", "") or "")
        nationality = str(row.get("국적", "") or "")
        buddy_id = str(row.get("buddy_id", "") or "")
        created = str(row.get("생성일", "") or "")

        if not is_operations(user) and grp != user.group:
            continue
        if grp not in by_group:
            by_group[grp] = []
        by_group[grp].append({
            "name": name,
            "group": grp,
            "university": university,
            "nationality": nationality,
            "buddy_id": buddy_id,
            "created": created
        })

    # 조별 정렬
    sorted_groups = dict(sorted(by_group.items()))
    total = sum(len(v) for v in sorted_groups.values())

    return {
        "by_group": sorted_groups,
        "total": total,
        "group_count": len(sorted_groups)
    }
