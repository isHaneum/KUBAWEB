"""
버디 매칭 관리 API
한국인 조원 ↔ 교환학생 버디 매칭 데이터 관리
- 메모리 캐시로 파일 I/O 최소화
- stats를 group-buddies에 포함하여 API 호출 1회로 축소
- 입실렌티(ISFL) 참여/뒤풀이/지불, 본인참여, 추가인원 데이터, 특이사항 지원
"""
import json
import csv
import io
import os
import uuid
from pathlib import Path
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse

from app.auth.dependencies import get_current_user, User
from app.database import load_csv

router = APIRouter(prefix="/api/buddy-matching", tags=["buddy-matching"])

BUDDY_DATA_PATH = Path("/home/gksdm/kubaweb_fastapi/data/buddy_matching.json")
ISFL_DATA_PATH = Path("/home/gksdm/kubaweb_fastapi/data/isfl_data.json")

SUPER_USERS = ["유한음", "박효빈", "오여름", "박민주"]

# ── 메모리 캐시 ──
_cache = {"data": None, "mtime": 0}
_isfl_cache = {"data": None, "mtime": 0}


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


def load_isfl_data() -> dict:
    """입실렌티 데이터 로드 (캐시 지원)"""
    default = {"self_participation": {}, "extra_members": {}, "member_notes": {}}
    if not ISFL_DATA_PATH.exists():
        return default
    mtime = os.path.getmtime(ISFL_DATA_PATH)
    if _isfl_cache["data"] is not None and _isfl_cache["mtime"] == mtime:
        return _isfl_cache["data"]
    with open(ISFL_DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k in default:
        if k not in data:
            data[k] = default[k]
    # Migrate old string member_notes → list format
    for mname, val in list(data.get("member_notes", {}).items()):
        if isinstance(val, str):
            data["member_notes"][mname] = [{"author": "이전", "text": val, "timestamp": ""}] if val.strip() else []
    _isfl_cache["data"] = data
    _isfl_cache["mtime"] = mtime
    return data


def save_isfl_data(data: dict):
    """입실렌티 데이터 저장 후 캐시 갱신"""
    ISFL_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(ISFL_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    _isfl_cache["data"] = data
    _isfl_cache["mtime"] = os.path.getmtime(ISFL_DATA_PATH)


def _load_user_group_map() -> dict:
    """users 데이터에서 이름별 조 정보를 수집한다."""
    try:
        users_df = load_csv("users")
        group_map = {}
        for _, row in users_df.iterrows():
            name = str(row.get("이름", "") or "").strip()
            group = str(row.get("조", "") or "").strip()
            if not name or not group or not group.endswith("조"):
                continue
            group_map[name] = group
        return group_map
    except Exception:
        return {}


def _compute_stats(data: dict, filter_group: str = "") -> dict:
    """통계 계산 (내부 헬퍼) - 입실렌티 참여/뒤풀이/지불 포함"""
    isfl_data = load_isfl_data()
    user_group_map = _load_user_group_map()
    stats = {
        "total": 0, "contacted": 0, "not_contacted": 0, "unreachable": 0,
        "isfl_attend": 0, "isfl_afterparty": 0, "isfl_payment": 0,
        "by_group": {}
    }
    member_groups: dict = {}
    for member_name, buddies in data.items():
        for buddy in buddies:
            mg = buddy.get("matched_group", "")
            if member_name not in member_groups:
                member_groups[member_name] = mg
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
            # 입실렌티 통계
            if buddy.get("isfl_attend"):
                stats["isfl_attend"] += 1
            if buddy.get("isfl_afterparty"):
                stats["isfl_afterparty"] += 1
            if buddy.get("isfl_payment"):
                stats["isfl_payment"] += 1
            if mg not in stats["by_group"]:
                stats["by_group"][mg] = {
                    "total": 0, "contacted": 0, "not_contacted": 0, "unreachable": 0,
                    "isfl_attend": 0, "isfl_afterparty": 0, "isfl_payment": 0
                }
            gs = stats["by_group"][mg]
            gs["total"] += 1
            if st == "연락완료":
                gs["contacted"] += 1
            elif st == "연락불가":
                gs["unreachable"] += 1
            else:
                gs["not_contacted"] += 1
            if buddy.get("isfl_attend"):
                gs["isfl_attend"] += 1
            if buddy.get("isfl_afterparty"):
                gs["isfl_afterparty"] += 1
            if buddy.get("isfl_payment"):
                gs["isfl_payment"] += 1

    # 본인 참여 통계 합산
    self_part = isfl_data.get("self_participation", {})
    for mname, sp in self_part.items():
        mg = member_groups.get(mname, "") or str(sp.get("group", "") or "") or user_group_map.get(mname, "")
        if filter_group and mg != filter_group:
            continue
        if sp.get("attend"):
            stats["isfl_attend"] += 1
        if sp.get("afterparty"):
            stats["isfl_afterparty"] += 1
        if sp.get("payment"):
            stats["isfl_payment"] += 1
        if mg and mg in stats["by_group"]:
            gs = stats["by_group"][mg]
            if sp.get("attend"):
                gs["isfl_attend"] += 1
            if sp.get("afterparty"):
                gs["isfl_afterparty"] += 1
            if sp.get("payment"):
                gs["isfl_payment"] += 1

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
    # stats + isfl 데이터도 같이 반환
    stats = _compute_stats(data, filter_group)
    isfl_data = load_isfl_data()

    # 그룹 내 자기 참여 데이터 수집
    self_participation = {}
    member_notes = {}
    for member_name, buddies in data.items():
        if not buddies:
            continue
        mg = buddies[0].get("matched_group", "")
        if filter_group and mg != filter_group:
            continue
        sp = isfl_data.get("self_participation", {}).get(member_name, {})
        self_participation[member_name] = sp
        member_notes[member_name] = isfl_data.get("member_notes", {}).get(member_name, [])

    if user.name not in self_participation:
        user_self = isfl_data.get("self_participation", {}).get(user.name)
        user_notes = isfl_data.get("member_notes", {}).get(user.name, [])
        if user_self and (not filter_group or filter_group == (user.group or "") or user_self.get("group") == filter_group):
            self_participation[user.name] = user_self
            member_notes[user.name] = user_notes

    # 추가인원
    if filter_group:
        extra_members = isfl_data.get("extra_members", {}).get(filter_group, [])
    else:
        extra_members = []
        for grp, extras in isfl_data.get("extra_members", {}).items():
            extra_members.extend(extras)

    return {
        "buddies": result,
        "filter_group": filter_group,
        "stats": stats,
        "self_participation": self_participation,
        "extra_members": extra_members,
        "member_notes": member_notes
    }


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


@router.post("/toggle-isfl")
async def toggle_isfl(request: Request, user: User = Depends(get_current_user)):
    """입실렌티 참여/뒤풀이/지불 토글 (버디용, 자동저장)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        member_name = body.get("member_name", "")
        buddy_name = body.get("buddy_name", "")
        field = body.get("field", "")  # isfl_attend / isfl_afterparty / isfl_payment
        value = body.get("value", False)

        valid_fields = ("isfl_attend", "isfl_afterparty", "isfl_payment")
        if not member_name or not buddy_name or field not in valid_fields:
            return JSONResponse(status_code=400, content={"error": "필수 정보 누락"})

        data = load_buddy_data()
        buddies = data.get(member_name, [])

        target_buddy = None
        for buddy in buddies:
            if buddy.get("name") == buddy_name:
                target_buddy = buddy
                break

        if target_buddy is None:
            return JSONResponse(status_code=404, content={"error": "버디를 찾을 수 없습니다"})

        target_buddy[field] = bool(value)

        data[member_name] = buddies
        save_buddy_data(data)

        filter_group = body.get("group", "")
        if not filter_group and not (is_super_user(user) or user.is_deputy):
            filter_group = user.group
        stats = _compute_stats(data, filter_group)

        return {
            "success": True,
            "stats": stats,
            "isfl_attend": target_buddy.get("isfl_attend", False),
            "isfl_afterparty": target_buddy.get("isfl_afterparty", False),
            "isfl_payment": target_buddy.get("isfl_payment", False),
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/toggle-isfl-self")
async def toggle_isfl_self(request: Request, user: User = Depends(get_current_user)):
    """본인 입실렌티 참여 토글"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        field = body.get("field", "")  # attend / afterparty / payment
        value = body.get("value", False)

        valid_fields = ("attend", "afterparty", "payment")
        if field not in valid_fields:
            return JSONResponse(status_code=400, content={"error": "잘못된 필드"})

        isfl_data = load_isfl_data()
        self_part = isfl_data.setdefault("self_participation", {})
        member_data = self_part.setdefault(user.name, {
            "attend": False, "afterparty": False, "payment": False
        })

        member_data["group"] = body.get("group", user.group or "") or user.group or member_data.get("group", "")
        member_data[field] = bool(value)

        save_isfl_data(isfl_data)

        buddy_data = load_buddy_data()
        filter_group = body.get("group", user.group or "")
        if not filter_group and not (is_super_user(user) or user.is_deputy):
            filter_group = user.group or ""
        stats = _compute_stats(buddy_data, filter_group)

        return {"success": True, "self": member_data, "stats": stats}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/member-notes")
async def add_member_note(request: Request, user: User = Depends(get_current_user)):
    """조원 특이사항 댓글 추가"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        from datetime import datetime
        body = await request.json()
        target_member = body.get("target_member", user.name)
        text = str(body.get("text", "")).strip()
        if not text:
            return JSONResponse(status_code=400, content={"error": "내용을 입력해주세요"})

        isfl_data = load_isfl_data()
        notes = isfl_data.setdefault("member_notes", {})
        if target_member not in notes or isinstance(notes.get(target_member), str):
            old_val = notes.get(target_member, "")
            notes[target_member] = [{"author": "이전 메모", "text": old_val, "timestamp": ""}] if (isinstance(old_val, str) and old_val.strip()) else []
        notes[target_member].append({
            "author": user.name,
            "text": text,
            "timestamp": datetime.now().isoformat(timespec='seconds')
        })
        save_isfl_data(isfl_data)
        return {"success": True, "notes": notes[target_member]}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/member-notes/delete")
async def delete_member_note(request: Request, user: User = Depends(get_current_user)):
    """조원 특이사항 댓글 삭제 (본인 또는 관리자)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        target_member = body.get("target_member", "")
        index = int(body.get("index", -1))
        if not target_member or index < 0:
            return JSONResponse(status_code=400, content={"error": "필수 정보 누락"})

        isfl_data = load_isfl_data()
        notes_list = isfl_data.get("member_notes", {}).get(target_member, [])
        if not isinstance(notes_list, list) or index >= len(notes_list):
            return JSONResponse(status_code=404, content={"error": "댓글을 찾을 수 없습니다"})

        note = notes_list[index]
        if note.get("author") != user.name and not is_manager(user) and not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "삭제 권한 없음"})

        notes_list.pop(index)
        isfl_data["member_notes"][target_member] = notes_list
        save_isfl_data(isfl_data)
        return {"success": True, "notes": notes_list}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/extra-members")
async def get_extra_members(
    request: Request,
    group: str = Query(default="", description="조 필터"),
    user: User = Depends(get_current_user)
):
    """조의 추가인원 목록"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    grp = group or user.group or ""
    isfl_data = load_isfl_data()
    extras = isfl_data.get("extra_members", {}).get(grp, []) if grp else []
    return {"extra_members": extras, "group": grp}


@router.post("/extra-members/add")
async def add_extra_member(request: Request, user: User = Depends(get_current_user)):
    """추가인원 추가 (조 내 모든 사람 가능)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        name = body.get("name", "").strip()
        role = body.get("role", "").strip()
        group = body.get("group", user.group or "").strip()

        if not name or not group:
            return JSONResponse(status_code=400, content={"error": "이름과 조는 필수입니다"})

        isfl_data = load_isfl_data()
        extras = isfl_data.setdefault("extra_members", {}).setdefault(group, [])
        new_entry = {
            "id": str(uuid.uuid4())[:8],
            "name": name,
            "role": role,
            "attend": False,
            "afterparty": False,
            "payment": False,
            "added_by": user.name,
            "notes": ""
        }
        extras.append(new_entry)
        save_isfl_data(isfl_data)

        buddy_data = load_buddy_data()
        stats = _compute_stats(buddy_data, group)
        return {"success": True, "entry": new_entry, "stats": stats}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/extra-members/update")
async def update_extra_member(request: Request, user: User = Depends(get_current_user)):
    """추가인원 입실렌티 상태 업데이트"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        em_id = body.get("id", "")
        group = body.get("group", user.group or "").strip()
        field = body.get("field", "")
        value = body.get("value", False)
        notes = body.get("notes")

        valid_fields = ("attend", "afterparty", "payment")

        isfl_data = load_isfl_data()
        extras = isfl_data.get("extra_members", {}).get(group, [])

        target = None
        for em in extras:
            if em.get("id") == em_id:
                target = em
                break

        if target is None:
            return JSONResponse(status_code=404, content={"error": "추가인원을 찾을 수 없습니다"})

        if field in valid_fields:
            target[field] = bool(value)
        if notes is not None:
            target["notes"] = str(notes).strip()

        save_isfl_data(isfl_data)

        buddy_data = load_buddy_data()
        stats = _compute_stats(buddy_data, group)
        return {"success": True, "entry": target, "stats": stats}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/extra-members/remove")
async def remove_extra_member(request: Request, user: User = Depends(get_current_user)):
    """추가인원 삭제"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    try:
        body = await request.json()
        em_id = body.get("id", "")
        group = body.get("group", user.group or "").strip()

        isfl_data = load_isfl_data()
        extras = isfl_data.get("extra_members", {}).get(group, [])
        before = len(extras)
        isfl_data["extra_members"][group] = [em for em in extras if em.get("id") != em_id]

        if len(isfl_data["extra_members"][group]) == before:
            return JSONResponse(status_code=404, content={"error": "추가인원을 찾을 수 없습니다"})

        save_isfl_data(isfl_data)

        buddy_data = load_buddy_data()
        stats = _compute_stats(buddy_data, group)
        return {"success": True, "stats": stats}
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
    fields: str = Query(default="", description="포함할 필드 (쉼표 구분)"),
    format: str = Query(default="xlsx", description="다운로드 형식: xlsx 또는 csv"),
    user: User = Depends(get_current_user)
):
    """버디 매칭 데이터 다운로드"""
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

    isfl_data = load_isfl_data()
    user_group_map = _load_user_group_map()

    export_rows = []
    member_notes = isfl_data.get("member_notes", {})

    for member_name, buddies in sorted(data.items(), key=lambda x: x[1][0].get("matched_group", "") if x[1] else ""):
        if not buddies:
            continue
        matched_group = buddies[0].get("matched_group", "")
        if filter_group and matched_group != filter_group:
            continue
        for buddy in buddies:
            export_rows.append({
                "구분": "버디",
                "조": buddy.get("matched_group", ""),
                "한국인 조원": member_name,
                "버디 이름": buddy.get("name", ""),
                "학번": buddy.get("student_id", ""),
                "프로그램": buddy.get("program", ""),
                "지역": buddy.get("region", ""),
                "나라": buddy.get("country", ""),
                "출신교": buddy.get("university", ""),
                "이메일1": buddy.get("email1", ""),
                "이메일2": buddy.get("email2", ""),
                "국적": buddy.get("nationality", ""),
                "성별": buddy.get("gender", ""),
                "연락 상태": buddy.get("contact_status", "미연락"),
                "메모": buddy.get("notes", ""),
                "입실렌티": "Y" if buddy.get("isfl_attend") else "",
                "뒤풀이": "Y" if buddy.get("isfl_afterparty") else "",
                "지불": "Y" if buddy.get("isfl_payment") else "",
                "특이사항": ""
            })

    for member_name, sp in sorted(isfl_data.get("self_participation", {}).items()):
        member_group = str(sp.get("group", "") or user_group_map.get(member_name, "") or "")
        if filter_group and member_group != filter_group:
            continue
        notes_list = member_notes.get(member_name, [])
        if isinstance(notes_list, str):
            notes_list = [notes_list] if notes_list.strip() else []
        notes_text = "\n".join(
            f"{note.get('author', '')}: {note.get('text', '')}" if isinstance(note, dict) else str(note)
            for note in notes_list
            if (note.get('text', '').strip() if isinstance(note, dict) else str(note).strip())
        )
        export_rows.append({
            "구분": "본인",
            "조": member_group,
            "한국인 조원": member_name,
            "버디 이름": "",
            "학번": "",
            "프로그램": "",
            "지역": "",
            "나라": "KUBA",
            "출신교": "",
            "이메일1": "",
            "이메일2": "",
            "국적": "",
            "성별": "",
            "연락 상태": "",
            "메모": "",
            "입실렌티": "Y" if sp.get("attend") else "",
            "뒤풀이": "Y" if sp.get("afterparty") else "",
            "지불": "Y" if sp.get("payment") else "",
            "특이사항": notes_text
        })

    # 전체 필드 정의
    all_fields = [
        ("구분", lambda row: row.get("구분", "")),
        ("조", lambda row: row.get("조", "")),
        ("한국인 조원", lambda row: row.get("한국인 조원", "")),
        ("버디 이름", lambda row: row.get("버디 이름", "")),
        ("학번", lambda row: row.get("학번", "")),
        ("프로그램", lambda row: row.get("프로그램", "")),
        ("지역", lambda row: row.get("지역", "")),
        ("나라", lambda row: row.get("나라", "")),
        ("출신교", lambda row: row.get("출신교", "")),
        ("이메일1", lambda row: row.get("이메일1", "")),
        ("이메일2", lambda row: row.get("이메일2", "")),
        ("국적", lambda row: row.get("국적", "")),
        ("성별", lambda row: row.get("성별", "")),
        ("연락 상태", lambda row: row.get("연락 상태", "")),
        ("메모", lambda row: row.get("메모", "")),
        ("입실렌티", lambda row: row.get("입실렌티", "")),
        ("뒤풀이", lambda row: row.get("뒤풀이", "")),
        ("지불", lambda row: row.get("지불", "")),
        ("특이사항", lambda row: row.get("특이사항", "")),
    ]

    # 필드 필터링
    if fields:
        selected = [f.strip() for f in fields.split(",") if f.strip()]
        filtered_fields = [(name, fn) for name, fn in all_fields if name in selected]
        if not filtered_fields:
            filtered_fields = all_fields
    else:
        filtered_fields = all_fields

    scope = filter_group if filter_group else "all"
    from urllib.parse import quote

    if format.lower() == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([name for name, _ in filtered_fields])
        for row in export_rows:
            writer.writerow([fn(row) for _, fn in filtered_fields])
        output.seek(0)
        content = "\ufeff" + output.getvalue()
        filename = f"buddy_matching_{scope}.csv"
        encoded_filename = quote(filename)
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8-sig")),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"}
        )

    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Buddy Matching"
    ws.append([name for name, _ in filtered_fields])
    for row in export_rows:
        ws.append([fn(row) for _, fn in filtered_fields])
    for column_cells in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = min(max(max_len + 2, 10), 40)
    xlsx_buffer = io.BytesIO()
    wb.save(xlsx_buffer)
    xlsx_buffer.seek(0)
    filename = f"buddy_matching_{scope}.xlsx"
    encoded_filename = quote(filename)
    return StreamingResponse(
        xlsx_buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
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
    all_buddies = []
    for _, row in buddy_users.iterrows():
        grp = str(row.get("조", "미정") or "미정")
        name = str(row.get("이름", ""))
        university = str(row.get("대학교", "") or "")
        nationality = str(row.get("국적", "") or "")
        buddy_id = str(row.get("buddy_id", "") or "")
        created = str(row.get("생성일", "") or "")
        gender = str(row.get("성별", "") or "")

        buddy_info = {
            "name": name,
            "group": grp,
            "university": university,
            "nationality": nationality,
            "gender": gender,
            "buddy_id": buddy_id,
            "created": created
        }

        if grp not in by_group:
            by_group[grp] = []
        by_group[grp].append(buddy_info)
        all_buddies.append(buddy_info)

    # 조별 정렬
    sorted_groups = dict(sorted(by_group.items()))
    total = sum(len(v) for v in sorted_groups.values())

    return {
        "by_group": sorted_groups,
        "all_buddies": all_buddies,
        "total": total,
        "group_count": len(sorted_groups)
    }
