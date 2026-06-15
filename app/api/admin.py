"""
관리자 API
통계 및 관리 기능
"""
import re
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
import pandas as pd
import os
import io
import threading

from app.database import load_csv, save_csv
from app.config import DATA_DIR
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
    # "n", "nan", "NaN" 등도 빈 문자열로 처리
    if s.strip().lower() in ("n", "nan", "none", "null"):
        return ""
    # 문자열에서도 .0 제거 (예: "2025131303.0")
    if s.endswith('.0') and s[:-2].isdigit():
        return s[:-2]
    return s


def _validate_password_strength(password: str) -> str | None:
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"비밀번호는 최소 {PASSWORD_MIN_LENGTH}자리 이상이어야 합니다."
    if password.lower() in {"admin", "password", "1234", "kuba46"}:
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
        schedule = data.get("schedule", "")
        attendance_type = data.get("type", "")
        attendance_list = data.get("attendance", [])
        
        df = load_csv("attendance")
        
        for att in attendance_list:
            name = att.get("name", "")
            status = att.get("status", "출석")
            
            # 기존 기록 확인
            existing = df[(df["이름"] == name) & (df["일정명"] == schedule)]
            
            if len(existing) > 0:
                # 업데이트
                df.loc[(df["이름"] == name) & (df["일정명"] == schedule), "상태"] = status
            else:
                # 새로 추가
                new_row = pd.DataFrame([{
                    "이름": name,
                    "일정명": schedule,
                    "조": "",
                    "상태": status,
                    "날짜": datetime.now().strftime("%Y-%m-%d"),
                    "체크시간": ""
                }])
                df = pd.concat([df, new_row], ignore_index=True)
        
        save_csv("attendance", df)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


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
    """조별 조원 목록 조회 (조장/관리자/유한음/박효빈)"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인 필요"})
        
        users_df = load_csv("users")
        
        if users_df.empty:
            return {"members": []}
        
        # 운영진 조는 조원 목록이 없음 (단, 슈퍼유저 제외)
        if user.group == "운영진" and not is_super_user(user):
            return {"members": []}
        
        # 슈퍼유저는 전체 조회, 일반 조장은 본인 조만
        if is_super_user(user):
            pass
        else:
            users_df = users_df[users_df["조"] == user.group]
        
        # 버디 제외 (버디는 별도 탭에서 관리)
        if "역할" in users_df.columns:
            users_df = users_df[users_df["역할"] != "buddy"]
        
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
    user: User = Depends(get_current_user)
):
    """조원 비밀번호 초기화 (유한음 전용)"""
    try:
        if not user or user.name != "유한음":
            return JSONResponse(status_code=403, content={"error": "유한음만 사용할 수 있습니다."})

        data = await request.json()
        name = data.get("name", "").strip()
        new_password = data.get("new_password", "")

        if not name:
            return JSONResponse(status_code=400, content={"error": "이름을 지정해야 합니다."})
        password_error = _validate_password_strength(new_password)
        if password_error:
            return JSONResponse(status_code=400, content={"error": password_error})

        df = load_csv("users")
        mask = df["이름"] == name
        if not mask.any():
            return JSONResponse(status_code=404, content={"error": "해당 조원을 찾을 수 없습니다."})

        from app.auth.utils import hash_password
        new_hash, new_salt = hash_password(new_password)
        df.loc[mask, "비밀번호해시"] = new_hash
        df.loc[mask, "솔트"] = new_salt
        save_csv("users", df)

        return {"success": True, "message": f"'{name}'의 비밀번호가 초기화되었습니다."}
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
        
        if not user.is_leader and not user.is_admin:
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
        form = await request.form()
        name = form.get("name")
        student_id = form.get("student_id", "")
        
        users_df = load_csv("users")
        
        # 중복 확인
        if not users_df.empty and len(users_df[users_df["이름"] == name]) > 0:
            return JSONResponse(status_code=400, content={"error": "이미 존재하는 이름"})
        
        new_user = pd.DataFrame([{
            "이름": name,
            "조": user.group,
            "학번": student_id,
            "역할": "조원",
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

        # 조별 부원 목록 (운영진/버디 제외)
        groups = {}
        for _, row in users_df.iterrows():
            name = str(row.get("이름", ""))
            group = str(row.get("조", ""))
            role = str(row.get("역할", ""))
            if not name or group == "운영진" or role == "buddy":
                continue
            groups.setdefault(group, []).append(name)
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
                        record = att_df[(att_df["이름"] == member_name) & (att_df["일정명"] == ev_name)]
                        if not record.empty:
                            s = record.iloc[0].get("상태", "")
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
                        record = att_df[(att_df["이름"] == member_name) & (att_df["일정명"] == ev_name)]
                        if not record.empty:
                            s = record.iloc[0].get("상태", "")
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
        event_name = data.get("event", "")
        member_name = data.get("name", "")
        new_status = data.get("status", "")

        if not event_name or not member_name or not new_status:
            return JSONResponse(status_code=400, content={"error": "행사, 이름, 상태를 모두 입력해주세요"})

        df = load_csv("attendance")
        existing = df[(df["이름"] == member_name) & (df["일정명"] == event_name)]

        if len(existing) > 0:
            df.loc[(df["이름"] == member_name) & (df["일정명"] == event_name), "상태"] = new_status
        else:
            from datetime import datetime as dt
            new_row = pd.DataFrame([{
                "일정명": event_name,
                "날짜": dt.now().strftime("%Y-%m-%d"),
                "이름": member_name,
                "조": "",
                "체크시간": "",
                "상태": new_status
            }])
            df = pd.concat([df, new_row], ignore_index=True)

        save_csv("attendance", df)

        # 변경된 점수 즉시 계산해서 반환
        from app.scoring import calculate_user_score
        users_df = load_csv("users")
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
        event_name = data.get("event", "")
        members = data.get("members", [])  # list of {name, group}

        if not event_name or not members:
            return JSONResponse(status_code=400, content={"error": "행사와 대상 인원을 지정해주세요"})

        df = load_csv("attendance")
        from datetime import datetime as dt
        updated_count = 0

        for m in members:
            name = m.get("name", "")
            if not name:
                continue
            existing = df[(df["이름"] == name) & (df["일정명"] == event_name)]
            if len(existing) > 0:
                df.loc[(df["이름"] == name) & (df["일정명"] == event_name), "상태"] = "결석"
            else:
                new_row = pd.DataFrame([{
                    "일정명": event_name,
                    "날짜": dt.now().strftime("%Y-%m-%d"),
                    "이름": name,
                    "조": m.get("group", ""),
                    "체크시간": "",
                    "상태": "결석"
                }])
                df = pd.concat([df, new_row], ignore_index=True)
            updated_count += 1

        save_csv("attendance", df)
        return {"success": True, "updated": updated_count}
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
        
        if not user.is_leader and not user.is_admin:
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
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
        
        if not user.is_leader and not user.is_admin:
            return JSONResponse(status_code=403, content={"error": "조장 또는 관리자만 가능"})
        
        data = await request.json()
        schedule = data.get("schedule", "")
        status = data.get("status", "")
        
        if not schedule:
            return JSONResponse(status_code=400, content={"error": "일정을 입력해주세요"})
        
        df = load_csv("attendance")
        
        if not status:
            # 미정(빈값) 선택 시 → 출석 기록 삭제 (scoring에서 미참석 처리되지 않도록)
            existing = df[(df["이름"] == name) & (df["일정명"] == schedule)]
            old_status = str(existing.iloc[0]["상태"]) if not existing.empty else "없음"
            df = df[~((df["이름"] == name) & (df["일정명"] == schedule))]
            save_csv("attendance", df)
            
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
        
        existing = df[(df["이름"] == name) & (df["일정명"] == schedule)]
        
        old_status = str(existing.iloc[0]["상태"]) if not existing.empty else "없음"
        
        if len(existing) > 0:
            df.loc[(df["이름"] == name) & (df["일정명"] == schedule), "상태"] = status
        else:
            new_row = pd.DataFrame([{
                "이름": name,
                "일정명": schedule,
                "조": "",
                "상태": status,
                "날짜": datetime.now().strftime("%Y-%m-%d"),
                "체크시간": ""
            }])
            df = pd.concat([df, new_row], ignore_index=True)
        
        save_csv("attendance", df)
        
        # 변경 로그 기록
        _write_admin_log(
            admin_name=user.name,
            action="출석_상태_변경",
            target_user=name,
            details=f"행사: {schedule}, {old_status} → {status}"
        )
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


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
KUMAP_OVERRIDES_FILE = Path("/home/gksdm/kubaweb/data/kumap_overrides.json")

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


# ===== 운영진 소개 인트로 관리 =====
import json as _json
STAFF_INTROS_FILE = Path("/home/gksdm/kubaweb/data/staff_intros.json")

def _load_staff_intros():
    if STAFF_INTROS_FILE.exists():
        with open(STAFF_INTROS_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_staff_intros(data):
    with open(STAFF_INTROS_FILE, 'w', encoding='utf-8') as f:
        _json.dump(data, f, ensure_ascii=False, indent=2)


@router.get("/staff-intros")
async def get_staff_intros(request: Request):
    """운영진 자기소개 데이터 조회 (자기소개탭 데이터 연동)"""
    data = _load_staff_intros()
    
    # self-intro 데이터에서 보강
    try:
        from app.api.kubammunity import load_self_intros
        self_intros = load_self_intros()
        for si in self_intros:
            name = si.get("author", "")
            if not name:
                continue
            if name not in data:
                data[name] = {}
            entry = data[name]
            # self-intro 데이터로 보강 (기존 staff-intro가 비어있는 경우에만)
            if not entry.get("intro") and si.get("intro"):
                entry["intro"] = si["intro"]
            if not entry.get("phone") and si.get("phone"):
                entry["phone"] = si["phone"]
            if not entry.get("instagram") and si.get("instagram"):
                entry["instagram"] = si["instagram"]
            # self-intro에만 있는 필드 추가
            if si.get("english_name"):
                entry["english_name"] = si["english_name"]
            if si.get("preferred_languages"):
                entry["preferred_languages"] = si["preferred_languages"]
            if si.get("kakao_id"):
                entry["kakao_id"] = si["kakao_id"]
            if si.get("nationality"):
                entry["nationality"] = si["nationality"]
    except Exception as e:
        print(f"staff-intros self-intro merge error: {e}")
    
    return data


@router.post("/staff-intro")
async def update_staff_intro(request: Request, user: User = Depends(get_current_user)):
    """운영진 자기소개 수정 (운영진 또는 본인)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    
    try:
        body = await request.json()
        name = body.get("name", "")
        intro = body.get("intro", "")
        intro_en = body.get("intro_en", "")
        phone = body.get("phone", "")
        instagram = body.get("instagram", "")
        
        if not name:
            return JSONResponse(status_code=400, content={"error": "이름이 필요합니다"})
        
        # Allow staff to edit anyone, or the person themselves
        if not user.is_leader and not user.is_deputy and user.name != name:
            return JSONResponse(status_code=403, content={"error": "수정 권한이 없습니다"})
        
        data = _load_staff_intros()
        data[name] = {
            "intro": intro,
            "intro_en": intro_en,
            "phone": phone,
            "instagram": instagram
        }
        _save_staff_intros(data)
        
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
MISSION_FILE = Path("/home/gksdm/kubaweb/data/mission_data.json")

def _load_mission_data():
    if MISSION_FILE.exists():
        with open(MISSION_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_mission_data(data):
    MISSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(MISSION_FILE, 'w', encoding='utf-8') as f:
        _json.dump(data, f, ensure_ascii=False, indent=2)


@router.get("/mission")
async def get_mission(request: Request, month: int = 0, user: User = Depends(get_current_user)):
    """미션 데이터 조회"""
    try:
        require_admin(user)
        data = _load_mission_data()
        month_key = str(month)
        return {"missions": data.get(month_key, {})}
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
        month = str(body.get("month", 0))
        missions = body.get("missions", {})
        
        data = _load_mission_data()
        data[month] = missions
        _save_mission_data(data)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


# ===== 랭익(LangEx) 관리 =====
LANGEX_FILE = Path("/home/gksdm/kubaweb/data/langex_data.json")

def _load_langex_data():
    if LANGEX_FILE.exists():
        with open(LANGEX_FILE, 'r', encoding='utf-8') as f:
            return _json.load(f)
    return {}

def _save_langex_data(data):
    LANGEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LANGEX_FILE, 'w', encoding='utf-8') as f:
        _json.dump(data, f, ensure_ascii=False, indent=2)


@router.get("/langex")
async def get_langex(request: Request, user: User = Depends(get_current_user)):
    """랭익 데이터 조회"""
    try:
        require_admin(user)
        data = _load_langex_data()
        return {"langex": data}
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
        
        _save_langex_data(langex)
        
        return {"success": True}
    except Exception as e:
        return JSONResponse(
            status_code=403 if "권한" in str(e) else 500,
            content={"error": str(e)}
        )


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
                    record = att_df[(att_df["이름"] == name) & (att_df["일정명"] == ev_name)]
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
        buddy_path = Path("/home/gksdm/kubaweb_fastapi/data/buddy_matching.json")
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


# ===== QR 코드 표시 설정 =====
import json

SITE_SETTINGS_PATH = Path(__file__).parent.parent.parent / "data" / "site_settings.json"

def _load_site_settings():
    try:
        with open(SITE_SETTINGS_PATH, "r") as f:
            return json.load(f)
    except:
        return {"qr_visible": True}

def _save_site_settings(settings):
    with open(SITE_SETTINGS_PATH, "w") as f:
        json.dump(settings, f, ensure_ascii=False)

@router.get("/qr-setting")
async def get_qr_setting(request: Request):
    """QR 표시 설정 조회 (공개)"""
    settings = _load_site_settings()
    return {"qr_visible": settings.get("qr_visible", True)}

@router.post("/qr-setting")
async def toggle_qr_setting(request: Request):
    """QR 표시 On/Off 토글 (유한음만)"""
    user = get_current_user(request)
    if not user or user.name != "유한음":
        return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
    
    settings = _load_site_settings()
    settings["qr_visible"] = not settings.get("qr_visible", True)
    _save_site_settings(settings)
    return {"qr_visible": settings["qr_visible"]}


@router.get("/survey-setting")
async def get_survey_setting(request: Request):
    """서베이 탭 표시 설정 조회"""
    settings = _load_site_settings()
    return {"survey_visible": settings.get("survey_visible", True)}

@router.post("/survey-setting")
async def toggle_survey_setting(request: Request):
    """서베이 탭 On/Off 토글 (유한음만)"""
    user = get_current_user(request)
    if not user or user.name != "유한음":
        return JSONResponse(status_code=403, content={"error": "권한이 없습니다."})
    
    settings = _load_site_settings()
    settings["survey_visible"] = not settings.get("survey_visible", True)
    _save_site_settings(settings)
    return {"survey_visible": settings["survey_visible"]}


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