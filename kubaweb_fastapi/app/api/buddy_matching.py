"""
버디 매칭 관리 API
한국인 조원 ↔ 교환학생 버디 매칭 데이터 관리
- 메모리 캐시로 파일 I/O 최소화
- stats를 group-buddies에 포함하여 API 호출 1회로 축소
"""
import json
import csv
import io
import os
from pathlib import Path
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth.dependencies import get_current_user, User
from app.database import load_csv

router = APIRouter(prefix="/api/buddy-matching", tags=["buddy-matching"])

BUDDY_DATA_PATH = Path("/home/gksdm/kubaweb_fastapi/data/buddy_matching.json")

SUPER_USERS = ["유한음", "박효빈", "오여름"]

# ── 메모리 캐시 ──
_cache = {"data": None, "mtime": 0}


def is_super_user(user: User) -> bool:
    return user.name in SUPER_USERS or user.is_admin


def is_manager(user: User) -> bool:
    """조장, 부장, 운영진 여부"""
    return user.is_leader or user.is_deputy or is_super_user(user)


def load_buddy_data() -> dict:
    """메모리 캐시 + mtime 체크로 파일 읽기 최소화"""
    if not BUDDY_DATA_PATH.exists():
        return {}
    mtime = os.path.getmtime(BUDDY_DATA_PATH)
    if _cache["data"] is not None and _cache["mtime"] == mtime:
        return _cache["data"]
    with open(BUDDY_DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    _cache["data"] = data
    _cache["mtime"] = mtime
    return data


def save_buddy_data(data: dict):
    """저장 후 캐시도 갱신"""
    with open(BUDDY_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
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
    buddies = data.get(user.name, [])
    return {"buddies": buddies, "member_name": user.name}


@router.get("/group-buddies")
async def get_group_buddies(
    request: Request,
    group: str = Query(default="", description="조 필터 (비어있으면 본인 조 또는 전체)"),
    user: User = Depends(get_current_user)
):
    """조별 버디 매칭 현황 (모든 사용자 접근 가능)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    data = load_buddy_data()

    # 필터링 그룹 결정
    if is_super_user(user) or user.is_deputy:
        # 슈퍼유저/부장: group 파라미터로 필터링, 비어있으면 전체
        filter_group = group if group else ""
    elif is_manager(user):
        # 조장: group 파라미터 또는 본인 조
        filter_group = group if group else user.group
    else:
        # 일반 조원: group 파라미터 또는 본인 조
        filter_group = group if group else user.group

    result = []
    for member_name, buddies in data.items():
        if not buddies:
            continue
        matched_group = buddies[0].get("matched_group", "")
        if filter_group and matched_group != filter_group:
            continue
        for buddy in buddies:
            result.append({
                "member_name": member_name,
                **buddy
            })

    result.sort(key=lambda x: (x.get("matched_group", ""), x.get("member_name", "")))
    # stats도 같이 반환 → 클라이언트가 2번 호출할 필요 없음
    stats = _compute_stats(data, filter_group)
    return {"buddies": result, "filter_group": filter_group, "stats": stats}


@router.post("/update-status")
async def update_buddy_status(request: Request, user: User = Depends(get_current_user)):
    """버디 상태/메모/상세 내역/매칭 조원 업데이트 (모든 사용자 가능)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        member_name = body.get("member_name", "")
        buddy_name = body.get("buddy_name", "")
        contact_status = body.get("contact_status")
        notes = body.get("notes")
        new_matched_member = body.get("new_matched_member")  # 매칭 조원 변경
        # 상세 내역 수정 필드들
        update_fields = body.get("update_fields")  # dict of field: value

        if not member_name or not buddy_name:
            return JSONResponse(status_code=400, content={"error": "필수 정보 누락"})

        data = load_buddy_data()

        buddies = data.get(member_name, [])
        target_buddy = None
        target_idx = -1
        for idx, buddy in enumerate(buddies):
            if buddy.get("name") == buddy_name:
                target_buddy = buddy
                target_idx = idx
                break

        if target_buddy is None:
            return JSONResponse(status_code=404, content={"error": "버디를 찾을 수 없습니다"})

        # 연락 상태/메모 업데이트
        if contact_status is not None:
            target_buddy["contact_status"] = contact_status
        if notes is not None:
            target_buddy["notes"] = notes

        # 상세 내역 업데이트
        editable_fields = ["name", "student_id", "program", "region", "country",
                           "university", "email1", "email2", "nationality", "gender"]
        if update_fields and isinstance(update_fields, dict):
            for field, value in update_fields.items():
                if field in editable_fields:
                    target_buddy[field] = str(value).strip()

        # 매칭 조원 변경 (다른 멤버로 이동)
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


@router.get("/members")
async def get_member_list(request: Request, user: User = Depends(get_current_user)):
    """매칭된 한국인 조원 목록 (매칭 조원 변경 드롭다운용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    data = load_buddy_data()
    members = {}
    for name, buddies in data.items():
        grp = buddies[0].get("matched_group", "") if buddies else ""
        members[name] = grp
    return {"members": members}


@router.get("/download")
async def download_buddy_data(
    request: Request,
    group: str = Query(default="", description="조 필터"),
    user: User = Depends(get_current_user)
):
    """버디 매칭 데이터 CSV 다운로드"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    if not is_manager(user):
        return JSONResponse(status_code=403, content={"error": "권한 없음"})

    data = load_buddy_data()

    # 필터링
    if is_super_user(user) or user.is_deputy:
        filter_group = group if group else ""
    else:
        filter_group = user.group

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "조", "한국인 조원", "버디 이름", "학번", "프로그램", "지역", "나라",
        "출신교", "이메일1", "이메일2", "국적", "성별", "연락 상태", "메모"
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
                member_name,
                buddy.get("name", ""),
                buddy.get("student_id", ""),
                buddy.get("program", ""),
                buddy.get("region", ""),
                buddy.get("country", ""),
                buddy.get("university", ""),
                buddy.get("email1", ""),
                buddy.get("email2", ""),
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

    if is_super_user(user) or user.is_deputy:
        filter_group = group if group else ""
    else:
        filter_group = user.group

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

    return {"groups": sorted(groups)}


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
