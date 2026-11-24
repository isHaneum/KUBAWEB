"""
관리자 API
통계 및 관리 기능
"""
import json as _json
import re
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
import pandas as pd
import os
import io
import threading

from app.database import _process_file_lock, load_csv, save_csv, update_csv
from app.config import DATA_DIR, MISSION_MONTHS, OFFICIAL_EVENTS, WEEKEND_EVENTS
from app.auth.dependencies import get_current_user, User

router = APIRouter(prefix="/api/admin", tags=["admin"])

# 관리 권한이 있는 사용자 (관리자 + 유한음 + 박효빈)
SUPER_USERS = ["유한음", "박효빈", "오여름"]
PASSWORD_MIN_LENGTH = 8

# 관리 변경 로그
_log_lock = threading.Lock()
ADMIN_LOG_FILE = os.path.join(str(DATA_DIR), "admin_change_log.csv")


def _write_admin_log(admin_name: str, action: str, target_user: str, details: str = ""):
    """관리 변경사항을 CSV 로그 파일에 기록"""
    with _log_lock:
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_entry = {
                "시간": timestamp,
                "관리자": admin_name,
                "행동": action,
                "대상": target_user,
                "상세": details
            }
            
            if os.path.exists(ADMIN_LOG_FILE):
                try:
                    df = pd.read_csv(ADMIN_LOG_FILE)
                except Exception:
                    df = pd.DataFrame(columns=["시간", "관리자", "행동", "대상", "상세"])
            else:
                df = pd.DataFrame(columns=["시간", "관리자", "행동", "대상", "상세"])
            
            new_row = pd.DataFrame([log_entry])
            df = pd.concat([df, new_row], ignore_index=True)
            df.to_csv(ADMIN_LOG_FILE, index=False)
        except Exception:
            pass  # 로그 기록 실패해도 메인 로직에 영향 없음


def clean_val(v):
    """NaN/None을 빈 문자열로 변환 (JSON 직렬화 오류 방지)"""
    import math
    if v is None:
        return ""
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return ""
    if isinstance(v, float) and v == int(v):
        # 정수 값이 float로 저장된 경우 (예: 2025131303.0 → "2025131303")
        return str(int(v))
    s = str(v) if not isinstance(v, str) else v
    if s.strip().lower() in ("n", "nan", "none", "null"):
        return ""
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s


def _validate_password_strength(password: str) -> str | None:
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"비밀번호는 최소 {PASSWORD_MIN_LENGTH}자리 이상이어야 합니다."
    if password.lower() in {"admin", "password", "1234", "kuba47"}:
        return "너무 쉬운 비밀번호는 사용할 수 없습니다."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "비밀번호에는 영문자와 숫자를 모두 포함해주세요."
    return None


def is_super_user(user: User) -> bool:
    """유한음/박효빈 등 관리 권한 사용자인지"""
    return user.is_admin or user.name in SUPER_USERS


def require_admin(user: User):
    """관리자/조장/부장 권한 확인"""
    if not user or not (user.is_admin or user.is_leader or user.is_deputy):
        raise Exception("운영진 권한이 필요합니다")


ATTENDANCE_STATUSES = {"출석", "참석", "지각", "결석", "공결"}


def _attendance_event_mask(df: pd.DataFrame, event_name: str):
    """공백 표기가 다른 행사명(예: 조원OT/조원 OT)도 같은 행사로 취급한다."""
    normalized = str(event_name).replace(" ", "").lower()
    return df["일정명"].astype(str).str.replace(" ", "", regex=False).str.lower() == normalized


def _attendance_events() -> dict[str, str]:
    events = {event["name"]: event.get("date", "") for event in OFFICIAL_EVENTS}
    events.update({event["name"]: "" for event in WEEKEND_EVENTS})
    return events


def _attendance_member(users_df: pd.DataFrame, name: str):
    if users_df.empty or "이름" not in users_df.columns:
        return None
    rows = users_df[users_df["이름"].astype(str) == str(name).strip()]
    return None if rows.empty else rows.iloc[0]


def _can_manage_attendance(user: User, member_row) -> bool:
    if not user or member_row is None:
        return False
    if user.is_admin or user.is_deputy:
        return True
    return user.is_leader and str(member_row.get("조", "")).strip() == str(user.group).strip()


def _attendance_row(event_name: str, member_row, status: str) -> dict:
    event_date = _attendance_events().get(event_name, "")
    return {
        "일정명": event_name,
        "날짜": event_date or datetime.now().strftime("%Y-%m-%d"),
        "이름": str(member_row.get("이름", "")).strip(),
        "조": str(member_row.get("조", "")).strip(),
        "체크시간": datetime.now().strftime("%H:%M"),
        "상태": "출석" if status == "참석" else status,
    }


@router.get("/stats")
async def get_admin_stats(request: Request, user: User = Depends(get_current_user)):
    """관리자 통계 조회"""
    try:
        require_admin(user)
        
        users_df = load_csv("users")
        activity_df = load_csv("activity")
        attendance_df = load_csv("attendance")
        
        # 총 부원 수
        total_members = len(users_df) if not users_df.empty else 0
        
        # 이번달 활동 수
        month_activities = 0
        if not activity_df.empty and "날짜" in activity_df.columns:
            current_month = datetime.now().strftime("%Y-%m")
            month_activities = len(activity_df[activity_df["날짜"].str.startswith(current_month)])
        
        # 평균 출석률 (예시)
        avg_attendance = 85  # 기본값
        
        return {
            "total_members": total_members,
            "month_activities": month_activities,
            "avg_attendance": avg_attendance
        }
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


@router.get("/members")
async def get_members(request: Request, group: str = None, include_buddy: bool = False, user: User = Depends(get_current_user)):
    """부원 목록 조회 (기본적으로 버디 제외)"""
    try:
        require_admin(user)
        
        users_df = load_csv("users")
        
        if users_df.empty:
            return {"members": []}
        
        if group:
            users_df = users_df[users_df["조"] == group]
        
        # 버디 제외 (include_buddy=True 인 경우만 포함)
        if not include_buddy and "역할" in users_df.columns:
            users_df = users_df[users_df["역할"] != "buddy"]
        
        members = []
        for _, row in users_df.iterrows():
            members.append({
                "name": row["이름"],
                "group": row["조"],
                "role": row["역할"],
                "created": row.get("생성일", "")
            })
        
        return {"members": members}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


@router.post("/attendance")
async def save_attendance(request: Request, user: User = Depends(get_current_user)):
    """출석 저장"""
    try:
        require_admin(user)
        data = await request.json()
        schedule = str(data.get("schedule", "")).strip()
        attendance_list = data.get("attendance", [])

        if schedule not in _attendance_events():
            return JSONResponse(status_code=400, content={"error": "등록된 출석 행사만 선택할 수 있습니다"})
        if not isinstance(attendance_list, list) or not attendance_list:
            return JSONResponse(status_code=400, content={"error": "출석 명단이 필요합니다"})

        users_df = load_csv("users")
        prepared = []
        for att in attendance_list:
            name = str(att.get("name", "")).strip()
            status = str(att.get("status", "출석")).strip()
            if status not in ATTENDANCE_STATUSES:
                return JSONResponse(status_code=400, content={"error": f"잘못된 출석 상태: {status}"})
            member_row = _attendance_member(users_df, name)
            if member_row is None:
                return JSONResponse(status_code=404, content={"error": f"등록되지 않은 회원: {name}"})
            if not _can_manage_attendance(user, member_row):
                return JSONResponse(status_code=403, content={"error": f"{name}의 출석을 수정할 권한이 없습니다"})
            prepared.append(_attendance_row(schedule, member_row, status))

        def apply_updates(df):
            for row in prepared:
                mask = (df["이름"].astype(str) == row["이름"]) & (df["일정명"].astype(str) == schedule)
                if mask.any():
                    for key, value in row.items():
                        df.loc[mask, key] = value
                else:
                    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
            return df

        update_csv("attendance", apply_updates)
        return {"success": True, "updated": len(prepared)}
    except Exception as e:
        return JSONResponse(status_code=403 if "권한" in str(e) else 500, content={"error": str(e)})


@router.post("/score/adjust")
async def adjust_score(request: Request, user: User = Depends(get_current_user)):
    """점수 조정"""
    try:
        require_admin(user)
        
        data = await request.json()
        member = data.get("member", "")
        score = data.get("score", 0)
        reason = data.get("reason", "")
        
        # 점수 조정 기록
        df = load_csv("attendance")
        
        new_row = pd.DataFrame([{
            "이름": member,
            "일정": f"점수조정: {reason}",
            "유형": "SCORE_ADJUST",
            "상태": f"{'+' if score > 0 else ''}{score}",
            "날짜": datetime.now().strftime("%Y-%m-%d")
        }])
        
        df = pd.concat([df, new_row], ignore_index=True)
        save_csv("attendance", df)
        
        return {"success": True, "message": f"{member}님 점수 {'+' if score > 0 else ''}{score} 조정"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/group-members")
async def get_group_members(request: Request, user: User = Depends(get_current_user)):
    """운영진은 전체 조, 조장·부장은 본인 조의 가입 조원을 조회한다."""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not (user.is_admin or user.is_leader or user.is_deputy):
            return JSONResponse(status_code=403, content={"error": "조장·부장·운영진 권한이 필요합니다"})
        
        users_df = load_csv("users")
        
        if users_df.empty:
            return {"members": []}
        
        # 운영진(admin)은 전체 조회, 조장·부장은 본인 조만 조회
        if not user.is_admin:
            users_df = users_df[users_df["조"] == user.group]
        
        # 버디 제외 (버디는 별도 탭에서 관리)
        if "역할" in users_df.columns:
            users_df = users_df[users_df["역할"] != "buddy"]

        # 같은 이름·조로 중복 가입된 레코드는 권한이 높은 계정 하나만 표시한다.
        if not users_df.empty and {"이름", "조", "역할"}.issubset(users_df.columns):
            role_rank = {"admin": 0, "leader": 1, "조장": 1, "member": 2, "조원": 2}
            users_df = users_df.copy()
            users_df["_role_rank"] = users_df["역할"].map(role_rank).fillna(9)
            users_df = users_df.sort_values("_role_rank").drop_duplicates(["이름", "조"], keep="first")
        
        members = []
        for _, row in users_df.iterrows():
            members.append({
                "name": clean_val(row["이름"]),
                "group": clean_val(row["조"]),
                "student_id": clean_val(row.get("학번", "")),
                "department": clean_val(row.get("학과", "")),
                "gender": clean_val(row.get("성별", "")),
                "phone": clean_val(row.get("전화번호", "")),
                "kakao_id": clean_val(row.get("카카오ID", "")),
                "instagram_id": clean_val(row.get("인스타그램ID", "")),
                "role": clean_val(row.get("역할", "")),
                "position": clean_val(row.get("직책", "")),
                "is_leader": row.get("역할") in ["조장", "leader", "admin"]
            })
        
        return {"members": members}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/buddy-members")
async def get_buddy_members(request: Request, user: User = Depends(get_current_user)):
    """조별 버디(외국인) 조원 목록 조회"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})

        users_df = load_csv("users")
        if users_df.empty:
            return {"members": []}

        # 역할이 buddy인 사용자만
        buddy_df = users_df[users_df["역할"] == "buddy"]
        if buddy_df.empty:
            return {"members": []}

        # 슈퍼유저가 아니면 본인 조만
        if not is_super_user(user):
            buddy_df = buddy_df[buddy_df["조"] == user.group]

        members = []
        for _, row in buddy_df.iterrows():
            members.append({
                "name": clean_val(row["이름"]),
                "group": clean_val(row["조"]),
                "university": clean_val(row.get("대학교", "")),
                "nationality": clean_val(row.get("국적", "")),
            })

        return {"members": members}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ===== 버디 관리 (유한음 전용) =====

@router.get("/buddy-manage/search")
async def buddy_manage_search(
    request: Request,
    q: str = Query(default="", description="검색어 (이름, buddy_id, 대학교, 국적)"),
    group: str = Query(default="", description="조 필터"),
    user: User = Depends(get_current_user)
):
    """버디 검색 (유한음 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
        
        users_df = load_csv("users")
        if users_df.empty:
            return {"buddies": []}
        
        # buddy만 필터
        buddy_df = users_df[users_df["역할"] == "buddy"].copy()
        if buddy_df.empty:
            return {"buddies": []}
        
        # 조 필터
        if group:
            buddy_df = buddy_df[buddy_df["조"] == group]
        
        # 검색어 필터
        if q:
            q_lower = q.lower()
            mask = pd.Series(False, index=buddy_df.index)
            for col in ["이름", "buddy_id", "대학교", "국적"]:
                if col in buddy_df.columns:
                    mask = mask | buddy_df[col].fillna("").str.lower().str.contains(q_lower, na=False)
            buddy_df = buddy_df[mask]
        
        buddies = []
        for _, row in buddy_df.iterrows():
            buddies.append({
                "name": clean_val(row["이름"]),
                "buddy_id": clean_val(row.get("buddy_id", "")),
                "group": clean_val(row["조"]),
                "university": clean_val(row.get("대학교", "")),
                "nationality": clean_val(row.get("국적", "")),
                "created": clean_val(row.get("생성일", "")),
            })
        
        return {"buddies": buddies}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/buddy-manage/update")
async def buddy_manage_update(
    request: Request,
    user: User = Depends(get_current_user)
):
    """버디 정보 수정 (유한음 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
        
        data = await request.json()
        original_name = data.get("original_name", "")
        original_group = data.get("original_group", "")
        new_name = data.get("name", "")
        new_buddy_id = data.get("buddy_id", "")
        new_group = data.get("group", "")
        new_university = data.get("university", "")
        new_nationality = data.get("nationality", "")
        
        if not original_name or not original_group:
            return JSONResponse(status_code=400, content={"error": "원래 이름과 조를 지정해야 합니다."})
        
        df = load_csv("users")
        
        mask = (df["이름"] == original_name) & (df["조"] == original_group) & (df["역할"] == "buddy")
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "해당 버디를 찾을 수 없습니다."})
        
        # buddy_id 중복 체크 (다른 사용자와 겹치지 않는지)
        if new_buddy_id and "buddy_id" in df.columns:
            existing = df[(df["buddy_id"] == new_buddy_id) & ~mask]
            if len(existing) > 0:
                return JSONResponse(status_code=400, content={"error": f"buddy_id '{new_buddy_id}'가 이미 사용 중입니다."})
        
        # 정보 업데이트
        if new_name:
            df.loc[mask, "이름"] = new_name
        if new_buddy_id and "buddy_id" in df.columns:
            df.loc[mask, "buddy_id"] = new_buddy_id
        if new_group:
            df.loc[mask, "조"] = new_group
        if "대학교" in df.columns:
            df.loc[mask, "대학교"] = new_university
        if "국적" in df.columns:
            df.loc[mask, "국적"] = new_nationality
        
        save_csv("users", df)
        
        return {"success": True, "message": f"버디 '{original_name}' 정보가 수정되었습니다."}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/buddy-manage/delete")
async def buddy_manage_delete(
    request: Request,
    user: User = Depends(get_current_user)
):
    """버디 삭제 (유한음 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
        
        data = await request.json()
        name = data.get("name", "")
        group = data.get("group", "")
        
        if not name or not group:
            return JSONResponse(status_code=400, content={"error": "이름과 조를 지정해야 합니다."})
        
        df = load_csv("users")
        
        mask = (df["이름"] == name) & (df["조"] == group) & (df["역할"] == "buddy")
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "해당 버디를 찾을 수 없습니다."})
        
        df = df[~mask]
        save_csv("users", df)
        
        return {"success": True, "message": f"버디 '{name}' ({group})이 삭제되었습니다."}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/buddy-manage/reset-password")
async def buddy_manage_reset_pw(
    request: Request,
    user: User = Depends(get_current_user)
):
    """관리자가 버디 비밀번호 초기화 (유한음 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
        
        data = await request.json()
        name = data.get("name", "")
        group = data.get("group", "")
        new_password = data.get("new_password", "")
        
        if not name or not group:
            return JSONResponse(status_code=400, content={"error": "이름과 조를 지정해야 합니다."})
        password_error = _validate_password_strength(new_password)
        if password_error:
            return JSONResponse(status_code=400, content={"error": password_error})
        
        df = load_csv("users")
        
        mask = (df["이름"] == name) & (df["조"] == group) & (df["역할"] == "buddy")
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "해당 버디를 찾을 수 없습니다."})
        
        from app.auth.utils import hash_password
        new_hash, new_salt = hash_password(new_password)
        
        df.loc[mask, "비밀번호해시"] = new_hash
        df.loc[mask, "솔트"] = new_salt
        save_csv("users", df)
        
        return {"success": True, "message": f"버디 '{name}'의 비밀번호가 초기화되었습니다."}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/member-reset-password")
async def member_reset_password(
    request: Request,
    user: User = Depends(get_current_user),
):
    """유한음이 조관리에서 가입 계정(조원·조장·운영진·버디)의 비밀번호를 재설정한다."""
    try:
        if not user or not user.is_admin or user.name != "유한음":
            return JSONResponse(status_code=403, content={"error": "유한음 계정만 사용할 수 있습니다."})

        data = await request.json()
        name = str(data.get("name", "")).strip()
        group = str(data.get("group", "")).strip()
        new_password = str(data.get("new_password", ""))
        if not name or not group:
            return JSONResponse(status_code=400, content={"error": "이름과 조를 지정해야 합니다."})
        password_error = _validate_password_strength(new_password)
        if password_error:
            return JSONResponse(status_code=400, content={"error": password_error})

        df = load_csv("users")
        mask = (df["이름"].fillna("").astype(str) == name) & (df["조"].fillna("").astype(str) == group)
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "해당 가입 계정을 찾을 수 없습니다."})

        from app.auth.utils import hash_password
        new_hash, new_salt = hash_password(new_password)
        df.loc[mask, "비밀번호해시"] = new_hash
        df.loc[mask, "솔트"] = new_salt
        save_csv("users", df)
        role = clean_val(df.loc[mask, "역할"].iloc[0])
        _write_admin_log(user.name, "비밀번호 재설정", f"{name} ({group})", f"역할: {role}")
        return {"success": True, "message": f"{name} ({group}) 계정의 비밀번호가 재설정되었습니다."}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/all-members")
async def get_all_members(request: Request, user: User = Depends(get_current_user)):
    """전체 인원 조회 (운영진/유한음/박효빈)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "운영진만 접근 가능"})
        
        users_df = load_csv("users")
        
        if users_df.empty:
            return {"members": []}
        
        members = []
        for _, row in users_df.iterrows():
            members.append({
                "name": clean_val(row["이름"]),
                "group": clean_val(row["조"]),
                "student_id": clean_val(row.get("학번", "")),
                "role": clean_val(row.get("역할", "")),
                "buddy_id": clean_val(row.get("buddy_id", "")),
                "is_leader": row.get("역할") in ["조장", "leader", "admin"]
            })
        
        return {"members": members}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/add-member")
async def add_member(
    request: Request,
    user: User = Depends(get_current_user)
):
    """조원 추가 (조장/관리자)"""
    from fastapi import Form
    
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})
        form = await request.form()
        name = str(form.get("name", "")).strip()
        student_id = str(form.get("student_id", "")).strip()
        if not name:
            return JSONResponse(status_code=400, content={"error": "이름을 입력해주세요"})
        
        users_df = load_csv("users")
        
        # 중복 확인
        if not users_df.empty and len(users_df[users_df["이름"] == name]) > 0:
            return JSONResponse(status_code=400, content={"error": "이미 존재하는 이름"})
        
        new_user = pd.DataFrame([{
            "이름": name,
            "조": user.group,
            "학번": student_id,
            "역할": "member",
            "생성일": datetime.now().strftime("%Y-%m-%d")
        }])
        
        users_df = pd.concat([users_df, new_user], ignore_index=True)
        save_csv("users", users_df)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/upload-members")
async def upload_members(request: Request, user: User = Depends(get_current_user)):
    """엑셀 파일로 인원 일괄 추가 (운영진 전용)"""
    try:
        if not user or not user.is_admin:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})
        
        form = await request.form()
        file = form.get("file")
        
        if not file:
            return JSONResponse(status_code=400, content={"error": "파일이 없습니다"})
        
        # 파일 읽기
        contents = await file.read()
        
        # 파일 형식에 따라 처리
        from io import BytesIO
        
        if file.filename.endswith('.csv'):
            import_df = pd.read_csv(BytesIO(contents))
        else:
            import_df = pd.read_excel(BytesIO(contents))
        
        # 컬럼 정규화
        col_map = {}
        for col in import_df.columns:
            if '이름' in col or 'name' in col.lower():
                col_map[col] = '이름'
            elif '조' in col or 'group' in col.lower():
                col_map[col] = '조'
            elif '학번' in col or 'student' in col.lower():
                col_map[col] = '학번'
        
        import_df = import_df.rename(columns=col_map)
        
        # 필수 컬럼 확인
        if '이름' not in import_df.columns:
            return JSONResponse(status_code=400, content={"error": "이름 컬럼이 필요합니다"})
        
        users_df = load_csv("users")
        
        count = 0
        for _, row in import_df.iterrows():
            name = str(row.get('이름', '')).strip()
            if not name:
                continue
            
            # 중복 확인
            if not users_df.empty and len(users_df[users_df["이름"] == name]) > 0:
                continue
            
            new_user = pd.DataFrame([{
                "이름": name,
                "조": row.get('조', '미배정'),
                "학번": row.get('학번', ''),
                "역할": "조원",
                "생성일": datetime.now().strftime("%Y-%m-%d")
            }])
            
            users_df = pd.concat([users_df, new_user], ignore_index=True)
            count += 1
        
        save_csv("users", users_df)
        
        return {"success": True, "count": count}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/update-member")
async def update_member(request: Request, user: User = Depends(get_current_user)):
    """조원 정보 수정 (조장/관리자)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
        form = await request.form()
        original_name = form.get("original_name")
        
        users_df = load_csv("users")
        
        # 해당 조원 찾기
        mask = users_df["이름"] == original_name
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "조원을 찾을 수 없습니다"})
        
        # 권한 확인: 슈퍼유저는 전체, 일반 조장은 본인 조만
        if not is_super_user(user):
            member_group = users_df.loc[mask, "조"].iloc[0]
            if member_group != user.group:
                return JSONResponse(status_code=403, content={"error": "본인 조 조원만 수정 가능"})
        
        # 정보 업데이트
        if form.get("name"):
            users_df.loc[mask, "이름"] = form.get("name")
        if form.get("student_id") is not None:
            users_df.loc[mask, "학번"] = form.get("student_id")
        if form.get("department") is not None:
            users_df.loc[mask, "학과"] = form.get("department")
        if form.get("gender") is not None:
            users_df.loc[mask, "성별"] = form.get("gender")
        if form.get("phone") is not None:
            users_df.loc[mask, "전화번호"] = form.get("phone")
        if form.get("kakao_id") is not None:
            users_df.loc[mask, "카카오ID"] = form.get("kakao_id")
        if form.get("instagram_id") is not None:
            users_df.loc[mask, "인스타그램ID"] = form.get("instagram_id")
        if form.get("role") is not None and is_super_user(user):
            users_df.loc[mask, "역할"] = form.get("role")
        if form.get("position") is not None and is_super_user(user):
            users_df.loc[mask, "직책"] = form.get("position")
        
        save_csv("users", users_df)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.delete("/delete-member/{name}")
async def delete_member(name: str, request: Request, user: User = Depends(get_current_user)):
    """조원 삭제 (조장/관리자)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
        users_df = load_csv("users")
        
        # 해당 조원 찾기
        mask = users_df["이름"] == name
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "조원을 찾을 수 없습니다"})
        
        # 권한 확인: 슈퍼유저는 전체, 일반 조장은 본인 조만
        if not is_super_user(user):
            member_group = users_df.loc[mask, "조"].iloc[0]
            if member_group != user.group:
                return JSONResponse(status_code=403, content={"error": "본인 조 조원만 삭제 가능"})
        
        users_df = users_df[~mask]
        save_csv("users", users_df)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/member-score/{name}")
async def get_member_score(name: str, request: Request, user: User = Depends(get_current_user)):
    """조원 점수 상세 조회 (조장/관리자)"""
    from app.scoring import calculate_user_score
    
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
        users_df = load_csv("users")
        member = users_df[users_df["이름"] == name]
        
        if member.empty:
            return JSONResponse(status_code=404, content={"error": "조원을 찾을 수 없습니다"})
        
        member_group = member.iloc[0]["조"]
        
        # 권한 확인: 슈퍼유저는 전체, 일반 조장은 본인 조만
        if not is_super_user(user):
            if member_group != user.group:
                return JSONResponse(status_code=403, content={"error": "본인 조 조원만 조회 가능"})
        
        score_data = calculate_user_score(name, member_group)
        
        return {
            "name": name,
            "group": member_group,
            "score": score_data
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/transfer-member")
async def transfer_member(request: Request, user: User = Depends(get_current_user)):
    """조원 조 이동 (관리자 전용) - 모든 관련 데이터 이동"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "관리자만 가능"})
        
        data = await request.json()
        member_name = data.get("name", "")
        new_group = data.get("new_group", "")
        
        if not member_name or not new_group:
            return JSONResponse(status_code=400, content={"error": "이름과 새 조를 입력해주세요"})
        
        users_df = load_csv("users")
        mask = users_df["이름"] == member_name
        
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "조원을 찾을 수 없습니다"})
        
        old_group = users_df.loc[mask, "조"].iloc[0]
        if old_group == new_group:
            return JSONResponse(status_code=400, content={"error": "같은 조로는 이동할 수 없습니다"})
        
        # 1. users CSV에서 조 변경
        users_df.loc[mask, "조"] = new_group
        # 이동 시 역할 초기화 (조장→조원)
        users_df.loc[mask, "역할"] = "조원"
        save_csv("users", users_df)
        
        return {
            "success": True,
            "message": f"{member_name}님이 {old_group}에서 {new_group}(으)로 이동되었습니다.",
            "old_group": old_group,
            "new_group": new_group
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/member-bobjo/{name}")
async def get_member_bobjo(name: str, request: Request, user: User = Depends(get_current_user)):
    """조원 밥조 기록 조회 (조장/관리자)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})

        df = load_csv("activity")
        if df.empty:
            return {"records": [], "count": 0}

        df = df.fillna("")
        bobjo = df[(df["이름"] == name) & (df["유형"] == "밥조")]
        bobjo = bobjo.sort_values("날짜", ascending=False)

        records = []
        for _, row in bobjo.iterrows():
            records.append({
                "date": str(row.get("날짜", "")),
                "content": str(row.get("내용", "")),
                "status": str(row.get("승인상태", "대기")),
                "submitted_at": str(row.get("제출시간", "")),
            })

        approved = sum(1 for r in records if r["status"] == "승인")
        return {"records": records, "count": approved, "total": len(records)}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/event-attendance")
async def get_event_attendance(request: Request, user: User = Depends(get_current_user)):
    """공식행사별 출석 현황 조회 (운영진 전용) - 행사별 > 조별 > 조원"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        from app.config import OFFICIAL_EVENTS, WEEKEND_EVENTS
        users_df = load_csv("users")
        att_df = load_csv("attendance")

        # 조별 일반 조원 목록 (조장·관리자·버디 제외, 중복 계정 제거)
        groups = {}
        for _, row in users_df.iterrows():
            name = str(row.get("이름", ""))
            group = str(row.get("조", ""))
            role = str(row.get("역할", ""))
            if not name or group == "운영진" or role not in {"member", "조원"}:
                continue
            if user.is_leader and not user.is_admin and not user.is_deputy and group != user.group:
                continue
            if name not in groups.setdefault(group, []):
                groups[group].append(name)
        for g in groups:
            groups[g].sort()

        # 행사별 출석 현황
        events = []
        
        # 공식행사
        for ev in OFFICIAL_EVENTS:
            ev_name = ev["name"]
            ev_data = {"name": ev_name, "date": ev["date"], "required": ev["required"], "type": "official", "groups": {}}

            for group_name in sorted(groups.keys()):
                members_status = []
                for member_name in groups[group_name]:
                    status = ""
                    if not att_df.empty and "이름" in att_df.columns:
                        record = att_df[(att_df["이름"] == member_name) & _attendance_event_mask(att_df, ev_name)]
                        if not record.empty:
                            s = record.iloc[-1].get("상태", "")
                            status = str(s) if not pd.isna(s) else ""
                    members_status.append({"name": member_name, "status": status})
                ev_data["groups"][group_name] = members_status

            events.append(ev_data)
        
        # 주말 조모임 + 버디쉽 회의
        for ev in WEEKEND_EVENTS:
            ev_name = ev["name"]
            ev_data = {"name": ev_name, "date": "", "required": True, "type": "weekend", "groups": {}}

            for group_name in sorted(groups.keys()):
                members_status = []
                for member_name in groups[group_name]:
                    status = ""
                    if not att_df.empty and "이름" in att_df.columns:
                        record = att_df[(att_df["이름"] == member_name) & _attendance_event_mask(att_df, ev_name)]
                        if not record.empty:
                            s = record.iloc[-1].get("상태", "")
                            status = str(s) if not pd.isna(s) else ""
                    members_status.append({"name": member_name, "status": status})
                ev_data["groups"][group_name] = members_status

            events.append(ev_data)

        return {"events": events}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/event-attendance/update")
async def update_event_attendance(request: Request, user: User = Depends(get_current_user)):
    """공식행사 출석 상태 변경 (즉시 반영)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        data = await request.json()
        event_name = str(data.get("event", "")).strip()
        member_name = str(data.get("name", "")).strip()
        new_status = str(data.get("status", "")).strip()

        if not event_name or not member_name or not new_status:
            return JSONResponse(status_code=400, content={"error": "행사, 이름, 상태를 모두 입력해주세요"})
        if event_name not in _attendance_events():
            return JSONResponse(status_code=400, content={"error": "등록된 출석 행사가 아닙니다"})
        if new_status not in ATTENDANCE_STATUSES:
            return JSONResponse(status_code=400, content={"error": "잘못된 출석 상태입니다"})

        users_df = load_csv("users")
        member_row = _attendance_member(users_df, member_name)
        if member_row is None:
            return JSONResponse(status_code=404, content={"error": "등록되지 않은 회원입니다"})
        if not _can_manage_attendance(user, member_row):
            return JSONResponse(status_code=403, content={"error": "해당 회원의 출석을 조회할 권한이 없습니다"})

        row = _attendance_row(event_name, member_row, new_status)
        def apply_update(df):
            mask = (df["이름"].astype(str) == member_name) & (df["일정명"].astype(str) == event_name)
            if mask.any():
                for key, value in row.items():
                    df.loc[mask, key] = value
                return df
            return pd.concat([df, pd.DataFrame([row])], ignore_index=True)

        update_csv("attendance", apply_update)

        # 변경된 점수 즉시 계산해서 반환
        from app.scoring import calculate_user_score
        user_row = users_df[users_df["이름"] == member_name]
        group = str(user_row.iloc[0].get("조", "")) if not user_row.empty else ""
        score_data = calculate_user_score(member_name, group)

        return {
            "success": True,
            "score": {
                "total": round(score_data.get("total_score", 0), 2),
                "attendance_penalty": round(score_data.get("attendance_penalty", 0), 2),
                "status": score_data.get("status", "")
            }
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/event-attendance/bulk-absent")
async def bulk_mark_absent(request: Request, user: User = Depends(get_current_user)):
    """미체크 인원 일괄 결석 처리"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        data = await request.json()
        event_name = str(data.get("event", "")).strip()
        members = data.get("members", [])  # list of {name, group}

        if not event_name or not members:
            return JSONResponse(status_code=400, content={"error": "행사와 대상 인원을 지정해주세요"})
        if event_name not in _attendance_events():
            return JSONResponse(status_code=400, content={"error": "등록된 출석 행사가 아닙니다"})
        if not isinstance(members, list):
            return JSONResponse(status_code=400, content={"error": "대상 인원 형식이 잘못되었습니다"})

        users_df = load_csv("users")
        prepared = []
        for m in members:
            name = str(m.get("name", "")).strip()
            if not name:
                continue
            member_row = _attendance_member(users_df, name)
            if member_row is None:
                return JSONResponse(status_code=404, content={"error": f"등록되지 않은 회원: {name}"})
            if not _can_manage_attendance(user, member_row):
                return JSONResponse(status_code=403, content={"error": f"{name}의 출석을 수정할 권한이 없습니다"})
            prepared.append(_attendance_row(event_name, member_row, "결석"))

        def apply_bulk(df):
            for row in prepared:
                mask = (df["이름"].astype(str) == row["이름"]) & (df["일정명"].astype(str) == event_name)
                if mask.any():
                    for key, value in row.items():
                        df.loc[mask, key] = value
                else:
                    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
            return df

        update_csv("attendance", apply_bulk)
        return {"success": True, "updated": len(prepared)}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/member-attendance/{name}")
async def get_member_attendance(name: str, request: Request, user: User = Depends(get_current_user)):
    """조원 출석 내역 조회 (조장/관리자)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        users_df = load_csv("users")
        member_row = _attendance_member(users_df, name)
        if member_row is None:
            return JSONResponse(status_code=404, content={"error": "등록되지 않은 회원입니다"})
        if not _can_manage_attendance(user, member_row):
            return JSONResponse(status_code=403, content={"error": "해당 회원의 출석을 수정할 권한이 없습니다"})
        
        df = load_csv("attendance")
        
        if df.empty:
            return {"attendance": []}
        
        member_att = df[df["이름"] == name]
        
        records = []
        for _, row in member_att.iterrows():
            date_val = row.get("날짜", "")
            if pd.isna(date_val):
                date_val = ""
            records.append({
                "schedule": row.get("일정명", "") if not pd.isna(row.get("일정명", "")) else "",
                "type": row.get("유형", "") if not pd.isna(row.get("유형", "")) else "",
                "status": row.get("상태", "") if not pd.isna(row.get("상태", "")) else "",
                "date": str(date_val)
            })
        
        return {"attendance": records}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


def _revert_activity_for_attendance(user_name: str, schedule_name: str, admin_name: str):
    """출석을 미정으로 변경 시 연관된 필수행사 활동 기록을 대기로 되돌리고, 스태프 보너스도 회수
    
    모든 변경사항을 admin_change_log.csv에 기록합니다.
    """
    df = load_csv("activity")
    if df.empty or "유형" not in df.columns:
        return
    
    # 필수행사 활동 중 해당 사용자 + 해당 행사 + 승인/지각 상태인 것 찾기
    mask = (
        (df["이름"] == user_name) &
        (df["유형"] == "필수행사") &
        (df["승인상태"].isin(["승인", "지각"]))
    )
    if "필수행사명" in df.columns:
        # 행사명 유연 매칭 (공백 무시)
        schedule_norm = schedule_name.replace(" ", "").lower()
        def _match_event(val):
            return schedule_norm in str(val).replace(" ", "").lower()
        mask = mask & (df["필수행사명"].apply(_match_event))
    
    matched = df[mask]
    if matched.empty:
        return
    
    # 승인상태를 대기로 변경
    old_statuses = df.loc[mask, "승인상태"].tolist()
    df.loc[mask, "승인상태"] = "대기"
    save_csv("activity", df)
    
    # 변경 로그 기록
    for i, (idx, act_row) in enumerate(matched.iterrows()):
        _write_admin_log(
            admin_name=admin_name,
            action="활동_미정_되돌림",
            target_user=user_name,
            details=f"행사: {schedule_name}, 활동ID: {idx}, 이전상태: {old_statuses[i] if i < len(old_statuses) else '?'} → 대기"
        )
    
    # 스태프 보너스 회수 (해당 활동이 스태프였다면)
    if "스태프" in df.columns:
        staff_activities = matched[matched["스태프"].astype(str) == "Y"]
        if not staff_activities.empty:
            bonus_df = load_csv("bonus_points")
            if not bonus_df.empty:
                for _, act_row in staff_activities.iterrows():
                    act_date = str(act_row.get("날짜", ""))
                    removed = bonus_df[
                        (bonus_df["이름"] == user_name) &
                        (bonus_df["사유"] == "STAFF") &
                        (bonus_df["날짜"].astype(str) == act_date)
                    ]
                    if not removed.empty:
                        _write_admin_log(
                            admin_name=admin_name,
                            action="스태프_보너스_회수",
                            target_user=user_name,
                            details=f"행사: {schedule_name}, 날짜: {act_date}, 회수점수: {removed['점수'].sum()}"
                        )
                    bonus_df = bonus_df[~(
                        (bonus_df["이름"] == user_name) &
                        (bonus_df["사유"] == "STAFF") &
                        (bonus_df["날짜"].astype(str) == act_date)
                    )]
                save_csv("bonus_points", bonus_df)


@router.post("/member-attendance/{name}")
async def update_member_attendance(name: str, request: Request, user: User = Depends(get_current_user)):
    """조원 출석 수정 (조장/관리자)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        users_df = load_csv("users")
        member_row = _attendance_member(users_df, name)
        if member_row is None:
            return JSONResponse(status_code=404, content={"error": "등록되지 않은 회원입니다"})
        if not _can_manage_attendance(user, member_row):
            return JSONResponse(status_code=403, content={"error": "해당 회원의 출석을 수정할 권한이 없습니다"})
        
        data = await request.json()
        schedule = str(data.get("schedule", "")).strip()
        status = str(data.get("status", "")).strip()
        
        if not schedule:
            return JSONResponse(status_code=400, content={"error": "일정을 입력해주세요"})
        if schedule not in _attendance_events():
            return JSONResponse(status_code=400, content={"error": "등록된 출석 행사가 아닙니다"})
        if status and status not in ATTENDANCE_STATUSES:
            return JSONResponse(status_code=400, content={"error": "잘못된 출석 상태입니다"})

        return _save_member_attendance(name, schedule, status, user, member_row)
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


def _save_member_attendance(name: str, schedule: str, status: str, user: User, member_row):
    df = load_csv("attendance")

    if not status:
        # 미정(빈값) 선택 시 → 출석 기록 삭제 (scoring에서 미참석 처리되지 않도록)
        existing = df[(df["이름"] == name) & _attendance_event_mask(df, schedule)]
        old_status = str(existing.iloc[0]["상태"]) if not existing.empty else "없음"
        def remove_record(current):
            return current[~((current["이름"].astype(str) == name) & _attendance_event_mask(current, schedule))]
        update_csv("attendance", remove_record)

        # 변경 로그 기록
        _write_admin_log(
            admin_name=user.name,
            action="출석_미정_변경",
            target_user=name,
            details=f"행사: {schedule}, 이전상태: {old_status} → 미정(삭제)"
        )

        # 연관된 필수행사 활동 기록도 대기 상태로 되돌리기
        _revert_activity_for_attendance(name, schedule, user.name)

        return {"success": True, "message": f"{name}의 {schedule} 출석 기록이 미정으로 변경되었습니다."}

    existing = df[(df["이름"] == name) & _attendance_event_mask(df, schedule)]
    old_status = str(existing.iloc[0]["상태"]) if not existing.empty else "없음"
    row = _attendance_row(schedule, member_row, status)
    def apply_member_update(current):
        mask = (current["이름"].astype(str) == name) & _attendance_event_mask(current, schedule)
        if mask.any():
            for key, value in row.items():
                current.loc[mask, key] = value
            return current
        return pd.concat([current, pd.DataFrame([row])], ignore_index=True)
    update_csv("attendance", apply_member_update)

    # 변경 로그 기록
    _write_admin_log(
        admin_name=user.name,
        action="출석_상태_변경",
        target_user=name,
        details=f"행사: {schedule}, {old_status} → {status}"
    )

    return {"success": True}


@router.get("/staff-list")
async def get_staff_list(request: Request):
    """운영진 소개 - 조장/부장 목록 (로그인 사용자면 누구나 조회 가능)"""
    try:
        users_df = load_csv("users")
        if users_df.empty:
            return {"leaders": [], "dept_heads": []}
        
        leaders = []
        dept_heads = []
        
        for _, row in users_df.iterrows():
            name = clean_val(row.get("이름", ""))
            group = clean_val(row.get("조", ""))
            role = clean_val(row.get("역할", ""))
            position = clean_val(row.get("직책", ""))
            
            # 조장 (역할이 조장/leader/admin이고 조가 1-7조)
            if role in ["조장", "leader", "admin"] and group in ["1조", "2조", "3조", "4조", "5조", "6조", "7조"]:
                leaders.append({"name": name, "group": group})
            
            # 부장 (직책에 부장 포함)
            if "부장" in position:
                dept_heads.append({"name": name, "position": position, "group": group})
        
        # 조 번호로 정렬
        leaders.sort(key=lambda x: x["group"])
        
        return {"leaders": leaders, "dept_heads": dept_heads}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ===== KUMAP 건물 정보 수정 =====
KUMAP_OVERRIDES_FILE = DATA_DIR / "kumap_overrides.json"

def _load_kumap_overrides():
    if KUMAP_OVERRIDES_FILE.exists():
        with open(KUMAP_OVERRIDES_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_kumap_overrides(data):
    with open(KUMAP_OVERRIDES_FILE, 'w', encoding='utf-8') as f:
        _json.dump(data, f, ensure_ascii=False, indent=2)

@router.post("/kumap-building")
async def update_kumap_building(request: Request, user: User = Depends(get_current_user)):
    """KUMAP 건물 정보 수정 (운영진만)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    
    if not user.is_leader and not user.is_deputy:
        return JSONResponse(status_code=403, content={"error": "운영진만 수정 가능합니다"})
    
    try:
        body = await request.json()
        idx = body.get("idx", -1)
        building = body.get("building", {})
        
        if idx < 0 or not building:
            return JSONResponse(status_code=400, content={"error": "잘못된 데이터"})
        
        data = _load_kumap_overrides()
        data[str(idx)] = building
        _save_kumap_overrides(data)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ===== 점수관리 (운영진 전용) =====

@router.get("/scores/all")
async def get_all_scores(request: Request, user: User = Depends(get_current_user)):
    """전체 부원 점수 + 가점 내역 조회 (운영진 전용)"""
    from app.scoring import calculate_user_score
    
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "관리자만 가능"})
        
        users_df = load_csv("users")
        bonus_df = load_csv("bonus_points")
        attendance_df = load_csv("attendance")
        
        if users_df.empty:
            return {"members": [], "bonuses": []}
        
        # 전체 부원 점수 계산 (버디 제외, 관리자 유한음 제외)
        SCORE_EXCLUDED = ["유한음"]
        members = []
        for _, row in users_df.iterrows():
            name = str(row.get("이름", ""))
            group = str(row.get("조", ""))
            role = str(row.get("역할", ""))
            if not name or group == "운영진" or role == "buddy":
                continue
            if name in SCORE_EXCLUDED:
                continue
            try:
                score_data = calculate_user_score(name, group)
                members.append({
                    "name": name,
                    "group": group,
                    "total": score_data.get("total_score", 0),
                    "base": score_data.get("base_score", 1.0),
                    "attendance_penalty": score_data.get("attendance_penalty", 0),
                    "weekend_meeting_score": score_data.get("weekend_meeting_score", 0),
                    "mission_penalty": score_data.get("mission_penalty", 0),
                    "staff_bonus": score_data.get("staff_bonus", 0),
                    "award_bonus": score_data.get("award_bonus", 0),
                    "media_bonus": score_data.get("media_bonus", 0),
                    "weekday_meeting_bonus": score_data.get("weekday_meeting_bonus", 0),
                    "langex_bonus": score_data.get("langex_bonus", 0),
                    "status": score_data.get("status", ""),
                    "attendance_details": score_data.get("details", {}).get("events", []),
                    "weekend_meetings": score_data.get("details", {}).get("weekend_meetings", {}),
                })
            except Exception as e:
                import traceback
                traceback.print_exc()
                members.append({"name": name, "group": group, "total": 0, "status": "계산오류"})
        
        # 전체 가점 내역
        bonuses = []
        if not bonus_df.empty:
            bonus_df = bonus_df.fillna("")
            for idx, row in bonus_df.iterrows():
                bonuses.append({
                    "index": int(idx),
                    "name": str(row.get("이름", "")),
                    "group": str(row.get("조", "")),
                    "reason": str(row.get("사유", "")),
                    "points": float(row.get("점수", 0)) if row.get("점수") else 0,
                    "given_by": str(row.get("부여자", "")),
                    "date": str(row.get("날짜", ""))
                })
        
        # 조별로 정렬 (이름 가나다순), 점수 내림차순
        members.sort(key=lambda x: (x["group"], x["name"]))
        
        return {"members": members, "bonuses": bonuses}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.delete("/bonus/{index}")
async def delete_bonus(index: int, request: Request, user: User = Depends(get_current_user)):
    """가점 삭제 (운영진 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "관리자만 가능"})
        
        df = load_csv("bonus_points")
        if df.empty or index < 0 or index >= len(df):
            return JSONResponse(status_code=404, content={"error": "해당 가점을 찾을 수 없습니다"})
        
        deleted = df.iloc[index]
        name = str(deleted.get("이름", ""))
        reason = str(deleted.get("사유", ""))
        
        df = df.drop(index).reset_index(drop=True)
        save_csv("bonus_points", df)
        
        return {"success": True, "message": f"{name}님의 '{reason}' 가점 삭제 완료"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.put("/bonus/{index}")
async def update_bonus(index: int, request: Request, user: User = Depends(get_current_user)):
    """가점 수정 (운영진 전용)"""
    try:
        if not user or not is_super_user(user):
            return JSONResponse(status_code=403, content={"error": "관리자만 가능"})
        
        df = load_csv("bonus_points")
        if df.empty or index < 0 or index >= len(df):
            return JSONResponse(status_code=404, content={"error": "해당 가점을 찾을 수 없습니다"})
        
        body = await request.json()
        new_points = body.get("points")
        new_reason = body.get("reason")
        
        if new_points is not None:
            df.at[index, "점수"] = float(new_points)
        if new_reason is not None:
            df.at[index, "사유"] = new_reason
        
        save_csv("bonus_points", df)
        
        return {"success": True, "message": "가점 수정 완료"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ===== 미션 관리 =====
MISSION_FILE = DATA_DIR / "mission_data.json"

def _load_mission_data():
    if MISSION_FILE.exists():
        with open(MISSION_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_mission_data(data):
    _write_progress_json(MISSION_FILE, data)


@router.get("/mission")
async def get_mission(request: Request, month: int = 0, user: User = Depends(get_current_user)):
    """미션 데이터 조회"""
    try:
        require_admin(user)
        if month not in MISSION_MONTHS:
            return JSONResponse(status_code=400, content={"error": "미션 월은 9월, 10월, 11월만 가능합니다."})
        data = _load_mission_data()
        month_key = str(month)
        allowed = set(_progress_members(user, editable_only=True)["이름"])
        return {"missions": {name: status for name, status in data.get(month_key, {}).items() if name in allowed}}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


@router.post("/mission")
async def save_mission(request: Request, user: User = Depends(get_current_user)):
    """미션 데이터 저장"""
    try:
        require_admin(user)
        body = await request.json()
        month_value = int(body.get("month", 0))
        if month_value not in MISSION_MONTHS:
            return JSONResponse(status_code=400, content={"error": "미션 월은 9월, 10월, 11월만 가능합니다."})
        month = str(month_value)
        missions = body.get("missions", {})
        
        allowed = set(_progress_members(user, editable_only=True)["이름"])
        with _process_file_lock(MISSION_FILE):
            data = _load_mission_data()
            data.setdefault(month, {}).update({
                name: value for name, value in missions.items()
                if name in allowed and value in ("미정", "참여", "불참")
            })
            _save_mission_data(data)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


# ===== 랭익(LangEx) 관리 =====
LANGEX_FILE = DATA_DIR / "langex_data.json"

def _load_langex_data():
    if LANGEX_FILE.exists():
        with open(LANGEX_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_langex_data(data):
    _write_progress_json(LANGEX_FILE, data)


@router.get("/langex")
async def get_langex(request: Request, user: User = Depends(get_current_user)):
    """랭익 데이터 조회"""
    try:
        require_admin(user)
        data = _load_langex_data()
        allowed = set(_progress_members(user, editable_only=True)["이름"])
        return {"langex": {name: value for name, value in data.items() if name in allowed}}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


@router.post("/langex")
async def save_langex(request: Request, user: User = Depends(get_current_user)):
    """랭익 데이터 저장"""
    try:
        require_admin(user)
        body = await request.json()
        langex = body.get("langex", {})
        
        allowed = set(_progress_members(user, editable_only=True)["이름"])
        with _process_file_lock(LANGEX_FILE):
            data = _load_langex_data()
            data.update({
                name: value for name, value in langex.items()
                if name in allowed and type(value) is int and 0 <= value <= 3
            })
            _save_langex_data(data)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


def _write_progress_json(path: Path, data):
    """Replace atomically so readers never observe a partially saved file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _progress_members(user: User, *, editable_only: bool = False) -> pd.DataFrame:
    users = load_csv("users")
    if users.empty:
        return pd.DataFrame(columns=["이름", "조", "editable"])
    members = users.loc[users["역할"].isin(["member", "조원"]), ["이름", "조"]].dropna()
    members = members.drop_duplicates()
    # Historical mission and LangEx files are keyed by name, not account ID.
    # Mark ambiguous identities before applying the viewer's group filter.
    ambiguous = users[["이름", "조"]].dropna().drop_duplicates()["이름"].value_counts()
    members["editable"] = ~members["이름"].isin(ambiguous[ambiguous > 1].index)
    if editable_only:
        members = members[members["editable"]]
    return members if user.is_admin else members[members["조"] == user.group]


@router.get("/group-progress")
async def get_group_progress(user: User = Depends(get_current_user)):
    if not user or not (user.is_admin or user.is_leader or user.is_deputy):
        return JSONResponse(status_code=403, content={"error": "조관리 권한이 필요합니다."})
    members = _progress_members(user)
    missions = _load_mission_data()
    langex = _load_langex_data()
    attendance = load_csv("attendance")
    weekends = {}
    for event in WEEKEND_EVENTS:
        name = event["name"]
        records = attendance[_attendance_event_mask(attendance, name)] if not attendance.empty else attendance
        weekends[name] = dict(zip(records["이름"], records["상태"].fillna(""))) if not records.empty else {}
    return {
        "months": MISSION_MONTHS,
        "events": WEEKEND_EVENTS,
        "members": [
            {
                "name": name,
                "group": group,
                "editable": editable,
                "missions": {str(month): missions.get(str(month), {}).get(name, "미정") for month in MISSION_MONTHS} if editable else {},
                "weekends": {event: statuses.get(name, "") for event, statuses in weekends.items()} if editable else {},
                "langex": langex.get(name, 0) if editable else None,
            }
            for name, group, editable in members.itertuples(index=False, name=None)
        ],
    }


@router.patch("/group-progress")
async def update_group_progress(request: Request, user: User = Depends(get_current_user)):
    if not user or not (user.is_admin or user.is_leader or user.is_deputy):
        return JSONResponse(status_code=403, content={"error": "조관리 권한이 필요합니다."})
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "잘못된 저장 요청입니다."})
    name, group, value = body.get("name"), body.get("group"), body.get("value")
    if not isinstance(name, str) or not isinstance(group, str):
        return JSONResponse(status_code=400, content={"error": "조원과 조를 확인해주세요."})
    members = _progress_members(user, editable_only=True)
    if members[(members["이름"] == name) & (members["조"] == group)].empty:
        return JSONResponse(status_code=403, content={"error": "수정할 수 있는 조원이 아닙니다."})
    kind = body.get("kind")
    month = body.get("month")
    if kind == "mission" and type(month) is int and month in MISSION_MONTHS and value in ("미정", "참여", "불참"):
        with _process_file_lock(MISSION_FILE):
            data = _load_mission_data()
            data.setdefault(str(month), {})[name] = value
            _save_mission_data(data)
    elif kind == "langex" and type(value) is int and 0 <= value <= 3:
        with _process_file_lock(LANGEX_FILE):
            data = _load_langex_data()
            data[name] = value
            _save_langex_data(data)
    elif kind == "weekend" and body.get("event") in [event["name"] for event in WEEKEND_EVENTS]:
        if value not in ("", "출석", "결석", "공결"):
            return JSONResponse(status_code=400, content={"error": "조모임 출석 상태를 확인해주세요."})
        return _save_member_attendance(name, body["event"], value, user, {"이름": name, "조": group})
    else:
        return JSONResponse(status_code=400, content={"error": "현황 항목과 입력값을 확인해주세요."})
    return {"success": True, "value": value}


# ===== Excel 다운로드 (출석, 점수, 버디) =====

@router.get("/download/attendance")
async def download_attendance_excel(
    request: Request,
    columns: str = Query(default="", description="쉼표로 구분된 열 선택"),
    groups: str = Query(default="", description="쉼표로 구분된 조 필터"),
    sort_by: str = Query(default="group", description="정렬 기준: group, name, score"),
    user: User = Depends(get_current_user)
):
    """출석 데이터 Excel 다운로드"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        selected_groups = [g.strip() for g in groups.split(",") if g.strip()] if groups else []

        from app.config import OFFICIAL_EVENTS
        users_df = load_csv("users")
        att_df = load_csv("attendance")

        all_columns = ["이름", "조", "행사명", "날짜", "상태", "체크시간"]
        if columns:
            sel_cols = [c.strip() for c in columns.split(",") if c.strip() in all_columns]
        else:
            sel_cols = all_columns

        rows = []
        for _, urow in users_df.iterrows():
            name = str(urow.get("이름", ""))
            group = str(urow.get("조", ""))
            role = str(urow.get("역할", ""))
            if not name or group == "운영진" or role == "buddy":
                continue
            if selected_groups and group not in selected_groups:
                continue
            if not selected_groups and not user.is_admin and not is_super_user(user) and group != user.group:
                continue
            for ev in OFFICIAL_EVENTS:
                ev_name = ev["name"]
                status = ""
                check_time = ""
                ev_date = ev.get("date", "")
                if not att_df.empty and "이름" in att_df.columns:
                    record = att_df[(att_df["이름"] == name) & _attendance_event_mask(att_df, ev_name)]
                    if not record.empty:
                        s = record.iloc[0].get("상태", "")
                        status = str(s) if not pd.isna(s) else ""
                        ct = record.iloc[0].get("체크시간", "")
                        check_time = str(ct) if not pd.isna(ct) else ""

                row_data = {"이름": name, "조": group, "행사명": ev_name, "날짜": ev_date, "상태": status, "체크시간": check_time}
                rows.append({k: row_data[k] for k in sel_cols if k in row_data})

        df_out = pd.DataFrame(rows)
        # 정렬 기준에 따라 정렬
        if not df_out.empty:
            import locale
            try:
                locale.setlocale(locale.LC_COLLATE, 'ko_KR.UTF-8')
            except locale.Error:
                pass
            if sort_by == 'name':
                if "이름" in df_out.columns:
                    df_out = df_out.sort_values(by=["이름"], key=lambda col: col.str.normalize('NFC') if col.dtype == 'object' else col)
            else:  # group (default)
                sort_cols = []
                if "조" in df_out.columns:
                    sort_cols.append("조")
                if "이름" in df_out.columns:
                    sort_cols.append("이름")
                if sort_cols:
                    df_out = df_out.sort_values(by=sort_cols, key=lambda col: col.str.normalize('NFC') if col.dtype == 'object' else col)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_out.to_excel(writer, index=False, sheet_name="출석현황")
        output.seek(0)

        from urllib.parse import quote
        scope = user.group if not user.is_admin else "전체"
        filename = quote(f"KUBA_출석현황_{scope}.xlsx")
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
        )
    except Exception as e:
        import traceback; traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/download/scores")
async def download_scores_excel(
    request: Request,
    columns: str = Query(default="", description="쉼표로 구분된 열 선택"),
    groups: str = Query(default="", description="쉼표로 구분된 조 필터"),
    sort_by: str = Query(default="group", description="정렬 기준: group, name, score"),
    user: User = Depends(get_current_user)
):
    """점수 데이터 Excel 다운로드"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        from app.scoring import calculate_user_score
        users_df = load_csv("users")
        selected_groups = [g.strip() for g in groups.split(",") if g.strip()] if groups else []

        all_columns = ["이름", "조", "기본점수", "출석감점", "주말조모임", "미션감점", "스태프가점", "수상가점", "매체가점", "주중모임가점", "랭익가점", "총점", "상태"]
        if columns:
            sel_cols = [c.strip() for c in columns.split(",") if c.strip() in all_columns]
        else:
            sel_cols = all_columns

        EXCEL_EXCLUDED = ["유한음"]
        rows = []
        for _, urow in users_df.iterrows():
            name = str(urow.get("이름", ""))
            group = str(urow.get("조", ""))
            role = str(urow.get("역할", ""))
            if not name or group == "운영진" or role == "buddy":
                continue
            if name in EXCEL_EXCLUDED:
                continue
            if selected_groups and group not in selected_groups:
                continue
            if not selected_groups and not user.is_admin and not is_super_user(user) and group != user.group:
                continue
            try:
                score = calculate_user_score(name, group)
                row_data = {
                    "이름": name, "조": group,
                    "기본점수": score.get("base_score", 1.0),
                    "출석감점": score.get("attendance_penalty", 0),
                    "주말조모임": score.get("weekend_meeting_score", 0),
                    "미션감점": score.get("mission_penalty", 0),
                    "스태프가점": score.get("staff_bonus", 0),
                    "수상가점": score.get("award_bonus", 0),
                    "매체가점": score.get("media_bonus", 0),
                    "주중모임가점": score.get("weekday_meeting_bonus", 0),
                    "랭익가점": score.get("langex_bonus", 0),
                    "총점": round(score.get("total_score", 0), 2),
                    "상태": score.get("status", "")
                }
            except Exception:
                row_data = {"이름": name, "조": group, "총점": 0, "상태": "계산오류"}
            rows.append({k: row_data.get(k, "") for k in sel_cols})

        df_out = pd.DataFrame(rows)
        # 정렬 기준에 따라 정렬
        if not df_out.empty:
            if sort_by == 'score':
                sort_cols = []
                sort_ascending = []
                if "총점" in df_out.columns:
                    sort_cols.append("총점")
                    sort_ascending.append(False)  # 점수 내림차순
                if "이름" in df_out.columns:
                    sort_cols.append("이름")
                    sort_ascending.append(True)  # 이름 오름차순
                if sort_cols:
                    df_out = df_out.sort_values(by=sort_cols, ascending=sort_ascending, key=lambda col: col.str.normalize('NFC') if col.dtype == 'object' else col)
            elif sort_by == 'name':
                if "이름" in df_out.columns:
                    df_out = df_out.sort_values(by=["이름"], key=lambda col: col.str.normalize('NFC') if col.dtype == 'object' else col)
            else:  # group (default)
                sort_cols = []
                sort_ascending = []
                if "조" in df_out.columns:
                    sort_cols.append("조")
                    sort_ascending.append(True)
                if "이름" in df_out.columns:
                    sort_cols.append("이름")
                    sort_ascending.append(True)
                if sort_cols:
                    df_out = df_out.sort_values(by=sort_cols, ascending=sort_ascending, key=lambda col: col.str.normalize('NFC') if col.dtype == 'object' else col)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_out.to_excel(writer, index=False, sheet_name="점수현황")
        output.seek(0)

        from urllib.parse import quote
        scope = user.group if not user.is_admin else "전체"
        filename = quote(f"KUBA_점수현황_{scope}.xlsx")
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
        )
    except Exception as e:
        import traceback; traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/download/buddy")
async def download_buddy_excel(
    request: Request,
    columns: str = Query(default="", description="쉼표로 구분된 열 선택"),
    user: User = Depends(get_current_user)
):
    """버디 매칭 Excel 다운로드 (조원별 버디 이름, 연락여부, 메모)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        if not user.is_leader and not user.is_admin and not user.is_deputy:
            return JSONResponse(status_code=403, content={"error": "운영진만 가능"})

        import json
        buddy_path = DATA_DIR / "buddy_matching.json"
        if not buddy_path.exists():
            return JSONResponse(status_code=404, content={"error": "버디 데이터 없음"})

        with open(buddy_path, "r", encoding="utf-8") as f:
            bdata = json.load(f)

        all_columns = ["조", "매칭조원", "버디이름", "연락상태", "메모"]
        if columns:
            sel_cols = [c.strip() for c in columns.split(",") if c.strip() in all_columns]
        else:
            sel_cols = all_columns

        rows = []
        for member_name, buddies in sorted(bdata.items(), key=lambda x: x[0]):
            if not buddies:
                continue
            matched_group = buddies[0].get("matched_group", "")
            if not user.is_admin and not is_super_user(user) and matched_group != user.group:
                continue
            for buddy in buddies:
                row_data = {
                    "조": buddy.get("matched_group", ""),
                    "매칭조원": member_name,
                    "버디이름": buddy.get("name", ""),
                    "연락상태": buddy.get("contact_status", "미연락"),
                    "메모": buddy.get("notes", "")
                }
                rows.append({k: row_data.get(k, "") for k in sel_cols})

        df_out = pd.DataFrame(rows)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df_out.to_excel(writer, index=False, sheet_name="버디매칭")
        output.seek(0)

        from urllib.parse import quote
        scope = user.group if not user.is_admin else "전체"
        filename = quote(f"KUBA_버디매칭_{scope}.xlsx")
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
        )
    except Exception as e:
        import traceback; traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/download/columns")
async def get_download_columns(request: Request, type: str = Query(...), user: User = Depends(get_current_user)):
    """다운로드 가능한 열 목록 반환"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})

    col_map = {
        "attendance": ["이름", "조", "행사명", "날짜", "상태", "체크시간"],
        "scores": ["이름", "조", "기본점수", "출석감점", "주말조모임", "미션감점", "스태프가점", "수상가점", "매체가점", "주중모임가점", "랭익가점", "총점", "상태"],
        "buddy": ["조", "매칭조원", "버디이름", "연락상태", "메모"],
    }
    if type not in col_map:
        return JSONResponse(status_code=400, content={"error": "잘못된 유형"})
    return {"columns": col_map[type]}
