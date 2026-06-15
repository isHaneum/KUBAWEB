"""
인증 API 라우트
로그인, 회원가입, 로그아웃
"""
import re
import time
from collections import defaultdict
from datetime import datetime
from urllib.parse import quote
from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
import pandas as pd

from app.database import load_csv, save_csv
from app.auth.utils import hash_password, verify_password, create_access_token
from app.config import (
    ADMIN_ACCOUNTS,
    ADMIN_JOIN_CODE,
    ALLOW_ROLE_SWITCH,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    LEADER_JOIN_CODE,
    MEMBER_JOIN_CODE,
    SESSION_COOKIE_NAME,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# 로그인 시도 제한 (IP별 마지막 시도 시각)
_login_attempts: dict[str, float] = defaultdict(float)
LOGIN_COOLDOWN = 5  # 초
PASSWORD_MIN_LENGTH = 8

# SQL injection / XSS 방지 패턴
DANGEROUS_PATTERN = re.compile(
    r"['\";\\]|--|/\*|\*/|"
    r"\b(union|select|insert|update|delete|drop|alter|create|exec|execute|xp_|sp_|"
    r"script|javascript|onerror|onload|eval)\b",
    re.IGNORECASE
)


def sanitize_input(value: str) -> str:
    """입력값 새니타이징: 위험한 문자/패턴 제거"""
    if not value:
        return value
    # HTML 태그 제거
    value = re.sub(r'<[^>]*>', '', value)
    # 앞뒤 공백 제거
    value = value.strip()
    return value


def is_dangerous_input(value: str) -> bool:
    """SQL injection / XSS 공격 패턴 감지"""
    if not value:
        return False
    return bool(DANGEROUS_PATTERN.search(value))


def validate_password_strength(password: str) -> str | None:
    """신규/변경 비밀번호 최소 강도 검증"""
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"비밀번호는 최소 {PASSWORD_MIN_LENGTH}자리 이상이어야 합니다."
    if password.lower() in {"admin", "password", "1234", "kuba46"}:
        return "너무 쉬운 비밀번호는 사용할 수 없습니다."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "비밀번호에는 영문자와 숫자를 모두 포함해주세요."
    return None


def set_auth_cookie(response, token: str):
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=f"Bearer {token}",
        httponly=True,
        secure=COOKIE_SECURE,
        max_age=60 * 60 * 24 * 7,
        samesite=COOKIE_SAMESITE,
        path="/",
    )


def clear_auth_cookie(response):
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
    )


def init_admin():
    """관리자 계정 초기화 (변경 있을 때만 저장 — 멀티워커 안전)"""
    if not ADMIN_ACCOUNTS:
        return
    df = load_csv("users")
    changed = False
    
    for admin in ADMIN_ACCOUNTS:
        admin_name = admin["name"]
        admin_group = admin["group"]
        admin_pw = admin["password"]
        
        admin_exists = len(df[(df["이름"] == admin_name) & (df["조"] == admin_group)]) > 0
        if not admin_exists:
            admin_hash, admin_salt = hash_password(admin_pw)
            admin_df = pd.DataFrame([{
                "이름": admin_name,
                "조": admin_group,
                "역할": "admin",
                "비밀번호해시": admin_hash,
                "솔트": admin_salt,
                "생성일": datetime.now().strftime("%Y-%m-%d")
            }])
            df = pd.concat([df, admin_df], ignore_index=True)
            changed = True
    
    if changed:
        save_csv("users", df)


@router.post("/login")
async def login(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...),
    goto: str = Form("")
):
    """로그인 처리"""
    # Deep link 파라미터 보존
    import re as _re
    goto = _re.sub(r'[^a-zA-Z0-9/\-_]', '', goto)  # sanitize
    goto_param = f"&goto={quote(goto)}" if goto else ""
    
    # 1. 로그인 시도 제한 (IP별 5초)
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    last_attempt = _login_attempts.get(client_ip, 0)
    if now - last_attempt < LOGIN_COOLDOWN:
        remaining = int(LOGIN_COOLDOWN - (now - last_attempt)) + 1
        return RedirectResponse(
            url=f"/login?error=rate_limit{goto_param}",
            status_code=303
        )
    _login_attempts[client_ip] = now
    
    # 2. 입력값 새니타이징
    name = sanitize_input(name)
    group = sanitize_input(group)
    
    # 3. SQL injection / XSS 방지
    if is_dangerous_input(name) or is_dangerous_input(group):
        return RedirectResponse(
            url=f"/login?error=auth{goto_param}",
            status_code=303
        )
    
    # 4. 입력값 길이 제한
    if len(name) > 50 or len(group) > 20 or len(password) > 200:
        return RedirectResponse(
            url=f"/login?error=auth{goto_param}",
            status_code=303
        )
    
    df = load_csv("users")
    
    # 사용자 찾기: 일반 회원은 이름+조, 버디는 아이디(buddy_id)로 검색
    user = df[(df["이름"] == name) & (df["조"] == group)]
    
    # 이름으로 못 찾으면 buddy_id로 시도
    if len(user) == 0 and "buddy_id" in df.columns:
        user = df[(df["buddy_id"] == name) & (df["조"] == group)]
    
    if len(user) == 0:
        return RedirectResponse(
            url=f"/login?error=auth&name={quote(name)}&group={quote(group)}{goto_param}", 
            status_code=303
        )
    
    user = user.iloc[0]
    
    # 비밀번호 검증
    if not verify_password(password, user["비밀번호해시"], user["솔트"]):
        return RedirectResponse(
            url=f"/login?error=password&name={quote(name)}&group={quote(group)}{goto_param}", 
            status_code=303
        )
    
    # 직책 처리 (nan 방지)
    position_val = user.get("직책", "") if "직책" in user else ""
    if pd.isna(position_val):
        position_val = ""
    
    # JWT 토큰 생성
    token = create_access_token({
        "name": user["이름"],
        "group": group,
        "role": user["역할"],
        "position": str(position_val) if position_val else ""
    })
    
    # 쿠키에 토큰 저장하고 리다이렉트 (goto 파라미터 보존)
    redirect_url = f"/?goto={quote(goto)}" if goto else "/"
    response = RedirectResponse(url=redirect_url, status_code=303)
    set_auth_cookie(response, token)
    
    return response


@router.post("/register")
async def register(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...),
    student_id: str = Form(...),  # 학번 필수
    join_code: str = Form(default=""),
    position: str = Form(default=""),  # 부장 역할 선택
    force_replace: str = Form(default="")  # 기존 사용자 대체 여부
):
    """회원가입 처리"""
    # 입력값 새니타이징 및 위험 패턴 차단
    name = sanitize_input(name)
    group = sanitize_input(group)
    student_id = sanitize_input(student_id)
    if is_dangerous_input(name) or is_dangerous_input(group) or is_dangerous_input(student_id):
        return RedirectResponse(
            url="/login?error=auth&tab=register",
            status_code=303
        )
    
    df = load_csv("users")
    
    # 학번 검증 (10자리 숫자)
    if not student_id or len(student_id) != 10 or not student_id.isdigit():
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "학번은 10자리 숫자여야 합니다."}
        )

    password_error = validate_password_strength(password)
    if password_error:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": password_error}
        )
    
    # 중복 확인
    dup_mask = (df["이름"] == name) & (df["조"] == group)
    if len(df[dup_mask]) > 0:
        if force_replace == "yes":
            # 기존 사용자의 비밀번호만 교체, 나머지 데이터 유지
            pw_hash_r, salt_r = hash_password(password)
            df.loc[dup_mask, "비밀번호해시"] = pw_hash_r
            df.loc[dup_mask, "솔트"] = salt_r
            if student_id:
                df.loc[dup_mask, "학번"] = student_id
            save_csv("users", df)
            
            # 기존 사용자 정보로 로그인
            existing = df[dup_mask].iloc[0]
            token = create_access_token({
                "name": name,
                "group": str(existing.get("조", group)),
                "role": str(existing.get("역할", "member")),
                "position": str(existing.get("직책", ""))
            })
            response = RedirectResponse(url="/", status_code=303)
            set_auth_cookie(response, token)
            return response
        else:
            # 기존 출석/활동 기록 확인
            attendance_df = load_csv("attendance")
            activity_df = load_csv("activity")
            att_count = 0
            act_count = 0
            if not attendance_df.empty and "이름" in attendance_df.columns:
                att_count = len(attendance_df[attendance_df["이름"] == name])
            if not activity_df.empty and "이름" in activity_df.columns:
                act_count = len(activity_df[activity_df["이름"] == name])
            records_note = ""
            if att_count > 0 or act_count > 0:
                records_note = f"\n기존 출석 {att_count}건 / 활동 {act_count}건이 자동으로 유지됩니다.\nYour {att_count} attendance and {act_count} activity records will be preserved."
            return JSONResponse(
                status_code=409,
                content={
                    "success": False, 
                    "duplicate": True,
                    "message": f"기존 이용자가 있습니다. 비밀번호만 재설정됩니다.{records_note}\nExisting user found. Only your password will be reset, scores are preserved."
                }
            )
    
    # 역할 결정 및 코드 검증
    role = "member"
    
    # 회장/부회장인 경우 - 운영진 코드 필수
    if position and (position in ["회장", "부회장"]):
        if not ADMIN_JOIN_CODE:
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "관리자 가입은 서버 설정 후 가능합니다."}
            )
        if join_code != ADMIN_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "회장/부회장 가입에는 운영진 코드가 필요합니다."}
            )
        role = "admin"
        group = "운영진"  # 자동으로 운영진 조 배정
    
    # 부장인 경우 - 코드 필수
    elif position and "부장" in position:
        if not LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "조장/부장 가입은 서버 설정 후 가능합니다."}
            )
        if join_code != LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "부장 가입에는 올바른 코드가 필요합니다."}
            )
        role = "leader"
    
    # 조장 가입 - 코드 필수
    elif LEADER_JOIN_CODE and join_code == LEADER_JOIN_CODE:
        role = "leader"
    elif MEMBER_JOIN_CODE and join_code == MEMBER_JOIN_CODE:
        role = "member"
    elif join_code:
        if not MEMBER_JOIN_CODE and not LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "회원가입은 서버 설정 후 가능합니다."}
            )
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "올바른 가입코드가 아닙니다."}
        )
    else:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "가입 코드를 입력해주세요."}
        )
    
    # 비밀번호 해싱
    pw_hash, salt = hash_password(password)
    
    # 새 사용자 추가
    new_user = pd.DataFrame([{
        "이름": name,
        "조": group,
        "역할": role,
        "직책": position if position else "",  # 부장 역할 저장
        "학번": student_id,  # 학번 추가
        "비밀번호해시": pw_hash,
        "솔트": salt,
        "생성일": datetime.now().strftime("%Y-%m-%d")
    }])
    
    df = pd.concat([df, new_user], ignore_index=True)
    save_csv("users", df)
    
    # 자동 로그인
    token = create_access_token({
        "name": name,
        "group": group,
        "role": role,
        "position": position
    })
    
    response = RedirectResponse(url="/", status_code=303)
    set_auth_cookie(response, token)
    
    return response


@router.get("/logout")
async def logout():
    """로그아웃"""
    response = RedirectResponse(url="/login", status_code=303)
    clear_auth_cookie(response)
    return response


# ── 역할 전환 (유한음 전용) ──────────────────────────────
SWITCH_ROLE_PERSONAS = {
    "admin": {"name": "유한음", "group": "운영진", "role": "admin", "position": ""},
    "leader": {"name": "유한음", "group": "7조", "role": "leader", "position": ""},
    "member": {"name": "테스트", "group": "7조", "role": "member", "position": ""},
    "buddy": {"name": "john", "group": "7조", "role": "buddy", "position": ""},
}

@router.post("/switch-role")
async def switch_role(request: Request, persona: str = Form(...)):
    """유한음 전용: 테스트를 위한 역할 전환"""
    if not ALLOW_ROLE_SWITCH:
        raise HTTPException(status_code=404, detail="Not found")

    from app.auth.dependencies import get_current_user
    user = get_current_user(request)
    
    # 유한음만 사용 가능 (어떤 페르소나로 로그인해있든)
    real_name = user.name if user else ""
    if real_name not in ["유한음", "테스트", "john"]:
        raise HTTPException(status_code=403, detail="권한 없음")
    
    p = SWITCH_ROLE_PERSONAS.get(persona)
    if not p:
        raise HTTPException(status_code=400, detail="잘못된 역할")
    
    token = create_access_token({
        "name": p["name"],
        "group": p["group"],
        "role": p["role"],
        "position": p["position"],
    })
    
    response = RedirectResponse(url="/", status_code=303)
    set_auth_cookie(response, token)
    return response


@router.post("/register-buddy")
async def register_buddy(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...),
    buddy_id: str = Form(...),
    university: str = Form(default=""),
    nationality: str = Form(default=""),
    force_replace: str = Form(default="")
):
    """BUDDY 회원가입"""
    # 입력값 새니타이징 및 위험 패턴 차단
    name = sanitize_input(name)
    group = sanitize_input(group)
    buddy_id = sanitize_input(buddy_id)
    university = sanitize_input(university)
    nationality = sanitize_input(nationality)
    if is_dangerous_input(name) or is_dangerous_input(group) or is_dangerous_input(buddy_id):
        return RedirectResponse(
            url="/login?error=auth&tab=buddy-register",
            status_code=303
        )
    
    df = load_csv("users")

    password_error = validate_password_strength(password)
    if password_error:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": password_error}
        )
    
    # buddy_id 중복 확인
    buddy_id_dup = "buddy_id" in df.columns and len(df[df["buddy_id"] == buddy_id]) > 0
    name_group_dup = len(df[(df["이름"] == name) & (df["조"] == group)]) > 0
    
    if buddy_id_dup or name_group_dup:
        if force_replace == "yes":
            # 기존 사용자의 비밀번호만 교체, 나머지 데이터 유지
            pw_hash_r, salt_r = hash_password(password)
            if buddy_id_dup:
                dup_mask = df["buddy_id"] == buddy_id
            else:
                dup_mask = (df["이름"] == name) & (df["조"] == group)
            df.loc[dup_mask, "비밀번호해시"] = pw_hash_r
            df.loc[dup_mask, "솔트"] = salt_r
            if university:
                df.loc[dup_mask, "대학교"] = university
            if nationality:
                df.loc[dup_mask, "국적"] = nationality
            save_csv("users", df)
            
            existing = df[dup_mask].iloc[0]
            token = create_access_token({
                "name": str(existing.get("이름", name)),
                "group": str(existing.get("조", group)),
                "role": "buddy",
                "position": "",
                "university": str(existing.get("대학교", university)),
                "nationality": str(existing.get("국적", nationality))
            })
            response = RedirectResponse(url="/", status_code=303)
            set_auth_cookie(response, token)
            return response
        else:
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "duplicate": True,
                    "message": "Existing user found. Do you want to replace your password?\n기존 이용자가 있습니다. 대체하시겠습니까?"
                }
            )
    
    # 비밀번호 해싱
    pw_hash, salt = hash_password(password)
    
    # 새 BUDDY 추가
    new_user = pd.DataFrame([{
        "이름": name,
        "buddy_id": buddy_id,
        "조": group,
        "역할": "buddy",
        "직책": "",
        "대학교": university,
        "국적": nationality,
        "비밀번호해시": pw_hash,
        "솔트": salt,
        "생성일": datetime.now().strftime("%Y-%m-%d")
    }])
    
    df = pd.concat([df, new_user], ignore_index=True)
    save_csv("users", df)
    
    # 자동 로그인
    token = create_access_token({
        "name": name,
        "group": group,
        "role": "buddy",
        "position": "",
        "university": university,
        "nationality": nationality
    })
    
    response = RedirectResponse(url="/", status_code=303)
    set_auth_cookie(response, token)
    
    return response


@router.post("/withdraw")
async def withdraw(request: Request):
    """회원 탈퇴"""
    from app.auth.dependencies import get_current_user
    
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "message": "로그인 필요"})
    
    # 관리자 계정은 탈퇴 불가
    if user.is_admin:
        return JSONResponse(status_code=403, content={"success": False, "message": "관리자 계정은 탈퇴할 수 없습니다."})
    
    df = load_csv("users")
    
    # 해당 사용자 삭제
    mask = (df["이름"] == user.name) & (df["조"] == user.group)
    if not mask.any():
        return JSONResponse(status_code=404, content={"success": False, "message": "사용자를 찾을 수 없습니다."})
    
    df = df[~mask]
    save_csv("users", df)
    
    # 쿠키 삭제 및 로그인 페이지로 리다이렉트
    response = JSONResponse(content={"success": True, "message": "탈퇴가 완료되었습니다."})
    clear_auth_cookie(response)
    return response


@router.post("/change-password")
async def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    """비밀번호 변경"""
    from app.auth.dependencies import get_current_user
    
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"success": False, "message": "로그인 필요"})
    
    # 새 비밀번호 확인
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "새 비밀번호가 일치하지 않습니다."}
        )
    
    password_error = validate_password_strength(new_password)
    if password_error:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": password_error}
        )
    
    df = load_csv("users")
    
    # 사용자 찾기
    mask = (df["이름"] == user.name) & (df["조"] == user.group)
    user_row = df[mask]
    
    if len(user_row) == 0:
        return JSONResponse(status_code=404, content={"success": False, "message": "사용자를 찾을 수 없습니다."})
    
    user_data = user_row.iloc[0]
    
    # 현재 비밀번호 검증
    if not verify_password(current_password, user_data["비밀번호해시"], user_data["솔트"]):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "현재 비밀번호가 일치하지 않습니다."}
        )
    
    # 새 비밀번호 해싱
    new_hash, new_salt = hash_password(new_password)
    
    # 비밀번호 업데이트
    df.loc[mask, "비밀번호해시"] = new_hash
    df.loc[mask, "솔트"] = new_salt
    save_csv("users", df)
    
    return JSONResponse(content={"success": True, "message": "비밀번호가 변경되었습니다."})


@router.post("/reset-password")
async def reset_password(
    role_type: str = Form(...),
    join_code: str = Form(...),
    name: str = Form(...),
    group: str = Form(...),
    student_id: str = Form(...),
    birthday: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    """비밀번호 찾기/재설정 (생일 및 가입코드 검증 포함)"""
    
    # 가입 코드 검증
    if role_type == "member":
        if not MEMBER_JOIN_CODE:
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "조원 비밀번호 재설정은 서버 설정 후 가능합니다."}
            )
        if join_code != MEMBER_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "조원 가입 코드가 올바르지 않습니다."}
            )
    elif role_type in ["leader", "deputy"]:
        if not LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=403,
                content={"success": False, "message": "조장/운영진 비밀번호 재설정은 서버 설정 후 가능합니다."}
            )
        if join_code != LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "운영진/조장 가입 코드가 올바르지 않습니다."}
            )
    else:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "잘못된 역할입니다."}
        )
    
    # 새 비밀번호 확인
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "새 비밀번호가 일치하지 않습니다."}
        )
    
    password_error = validate_password_strength(new_password)
    if password_error:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": password_error}
        )
    
    # 생일 형식 검증 (YYYY.MM.DD)
    import re as _re
    if not _re.match(r'^\d{4}\.\d{2}\.\d{2}$', birthday):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "생일 형식이 올바르지 않습니다. (예: 2000.01.01)"}
        )
    
    df = load_csv("users")
    
    # 사용자 찾기 (이름 + 조 + 학번)
    mask = (df["이름"] == name) & (df["조"] == group)
    
    # 학번 확인 (학번 컬럼이 있는 경우) - float/int 형식 대응
    if "학번" in df.columns:
        df["학번"] = df["학번"].fillna("").astype(str).str.replace(r'\.0$', '', regex=True)
        mask = mask & (df["학번"] == student_id)
    
    user_row = df[mask]
    
    if len(user_row) == 0:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": "입력하신 정보와 일치하는 사용자를 찾을 수 없습니다."}
        )
    
    # 생일 검증 (member_profiles.json 프로필 확인)
    import json, os
    profile_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "member_profiles.json")
    birthday_verified = False
    try:
        if os.path.exists(profile_path):
            with open(profile_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            profiles = raw.get("profiles", raw)
            # 프로필에서 이름 매칭하여 생일 확인
            for uid, profile in profiles.items():
                if profile.get("name") == name:
                    stored_birthday = profile.get("birthday", "")
                    # 형식 통일: YYYY.MM.DD, YYYY-MM-DD 모두 비교
                    norm_input = birthday.replace("-", ".").replace("/", ".")
                    norm_stored = stored_birthday.replace("-", ".").replace("/", ".")
                    if norm_input == norm_stored:
                        birthday_verified = True
                    break
    except Exception:
        pass
    
    if not birthday_verified:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "생일 정보가 일치하지 않습니다. 프로필에 등록된 생일을 입력해주세요."}
        )
    
    # 새 비밀번호 해싱
    new_hash, new_salt = hash_password(new_password)
    
    # 비밀번호 업데이트
    df.loc[mask, "비밀번호해시"] = new_hash
    df.loc[mask, "솔트"] = new_salt
    save_csv("users", df)
    
    return JSONResponse(content={"success": True, "message": "비밀번호가 재설정되었습니다. 새 비밀번호로 로그인하세요."})


@router.post("/reset-password-buddy")
async def reset_password_buddy(
    buddy_id: str = Form(...),
    name: str = Form(...),
    group: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    """BUDDY 비밀번호 찾기/재설정 (buddy_id + 이름 + 조 검증)"""
    
    # 입력값 새니타이징
    buddy_id = sanitize_input(buddy_id)
    name = sanitize_input(name)
    group = sanitize_input(group)
    
    if is_dangerous_input(buddy_id) or is_dangerous_input(name):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Invalid input."}
        )
    
    if not buddy_id or not name:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Please enter your ID and name."}
        )
    
    # 새 비밀번호 확인
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Passwords do not match."}
        )
    
    password_error = validate_password_strength(new_password)
    if password_error:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": password_error}
        )
    
    df = load_csv("users")
    
    # BUDDY 사용자 찾기 (buddy_id + 이름 + 조)
    if "buddy_id" not in df.columns:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": "No buddy accounts found."}
        )
    
    mask = (df["buddy_id"] == buddy_id) & (df["이름"] == name) & (df["조"] == group) & (df["역할"] == "buddy")
    user_row = df[mask]
    
    if len(user_row) == 0:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": "No matching buddy account found. Please check your ID, name, and group."}
        )
    
    # 새 비밀번호 해싱
    new_hash, new_salt = hash_password(new_password)
    
    # 비밀번호 업데이트
    df.loc[mask, "비밀번호해시"] = new_hash
    df.loc[mask, "솔트"] = new_salt
    save_csv("users", df)
    
    return JSONResponse(content={"success": True, "message": "Password has been reset! Please login with your new password."})


# ===== 카카오톡 인앱브라우저 → 외부 브라우저 자동 로그인 =====
import secrets

# 일회용 토큰 저장소 (메모리 기반, 5분 TTL)
_ott_store: dict[str, dict] = {}

@router.get("/ott")
async def generate_ott(request: Request):
    """현재 로그인된 사용자의 일회용 자동 로그인 토큰 생성"""
    from app.auth.dependencies import get_current_user
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    
    # 만료된 토큰 정리
    now = time.time()
    expired = [k for k, v in _ott_store.items() if now - v["created"] > 300]
    for k in expired:
        del _ott_store[k]
    
    ott = secrets.token_urlsafe(32)
    _ott_store[ott] = {
        "name": user.name,
        "group": user.group,
        "role": user.role,
        "position": user.position if hasattr(user, 'position') else "",
        "created": now
    }
    return {"ott": ott}


@router.get("/auto-login")
async def auto_login(request: Request, token: str = "", goto: str = ""):
    """일회용 토큰으로 자동 로그인 (외부 브라우저 리다이렉트용)"""
    if not token or token not in _ott_store:
        # 토큰 없거나 만료 → 일반 로그인 페이지로
        redirect_url = "/login"
        if goto:
            redirect_url += f"?goto={quote(goto)}"
        return RedirectResponse(url=redirect_url, status_code=303)
    
    info = _ott_store.pop(token)
    
    # 5분 TTL 체크
    if time.time() - info["created"] > 300:
        return RedirectResponse(url="/login", status_code=303)
    
    # JWT 발급
    jwt_token = create_access_token({
        "name": info["name"],
        "group": info["group"],
        "role": info["role"],
        "position": info.get("position", "")
    })
    
    redirect_url = f"/?goto={quote(goto)}" if goto else "/"
    response = RedirectResponse(url=redirect_url, status_code=303)
    set_auth_cookie(response, jwt_token)
    return response
