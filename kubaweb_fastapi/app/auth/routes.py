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
from app.config import ADMIN_ACCOUNTS, LEADER_JOIN_CODE, MEMBER_JOIN_CODE

router = APIRouter(prefix="/auth", tags=["auth"])

# 로그인 시도 제한 (IP별 마지막 시도 시각)
_login_attempts: dict[str, float] = defaultdict(float)
LOGIN_COOLDOWN = 5  # 초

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


def init_admin():
    """관리자 계정 초기화"""
    df = load_csv("users")
    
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
    
    save_csv("users", df)


@router.post("/login")
async def login(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...)
):
    """로그인 처리"""
    # 1. 로그인 시도 제한 (IP별 5초)
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    last_attempt = _login_attempts.get(client_ip, 0)
    if now - last_attempt < LOGIN_COOLDOWN:
        remaining = int(LOGIN_COOLDOWN - (now - last_attempt)) + 1
        return RedirectResponse(
            url=f"/login?error=rate_limit",
            status_code=303
        )
    _login_attempts[client_ip] = now
    
    # 2. 입력값 새니타이징
    name = sanitize_input(name)
    group = sanitize_input(group)
    
    # 3. SQL injection / XSS 방지
    if is_dangerous_input(name) or is_dangerous_input(group):
        return RedirectResponse(
            url="/login?error=auth",
            status_code=303
        )
    
    # 4. 입력값 길이 제한
    if len(name) > 50 or len(group) > 20 or len(password) > 200:
        return RedirectResponse(
            url="/login?error=auth",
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
            url=f"/login?error=auth&name={quote(name)}&group={quote(group)}", 
            status_code=303
        )
    
    user = user.iloc[0]
    
    # 비밀번호 검증
    if not verify_password(password, user["비밀번호해시"], user["솔트"]):
        return RedirectResponse(
            url=f"/login?error=password&name={quote(name)}&group={quote(group)}", 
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
    
    # 쿠키에 토큰 저장하고 리다이렉트
    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        max_age=60*60*24*7,  # 7일
        samesite="lax"
    )
    
    return response


@router.post("/register")
async def register(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...),
    student_id: str = Form(...),  # 학번 필수
    join_code: str = Form(default=""),
    position: str = Form(default="")  # 부장 역할 선택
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
    
    # 중복 확인
    if len(df[(df["이름"] == name) & (df["조"] == group)]) > 0:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "이미 등록된 사용자입니다."}
        )
    
    # 역할 결정 및 코드 검증
    role = "member"
    
    # 부장인 경우 - 코드 필수
    if position and "부장" in position:
        if join_code != LEADER_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "부장 가입에는 올바른 코드가 필요합니다."}
            )
        role = "leader"
    
    # 조장 가입 - 코드 필수
    elif join_code == LEADER_JOIN_CODE:
        role = "leader"
    elif join_code == MEMBER_JOIN_CODE:
        role = "member"
    elif join_code:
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
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        max_age=60*60*24*7,
        samesite="lax"
    )
    
    return response


@router.get("/logout")
async def logout():
    """로그아웃"""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("access_token")
    return response


@router.post("/register-buddy")
async def register_buddy(
    request: Request,
    name: str = Form(...),
    group: str = Form(...),
    password: str = Form(...),
    buddy_id: str = Form(...),
    university: str = Form(default=""),
    nationality: str = Form(default="")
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
    
    # buddy_id 중복 확인
    if "buddy_id" in df.columns and len(df[df["buddy_id"] == buddy_id]) > 0:
        return RedirectResponse(
            url=f"/login?error=duplicate_id&tab=buddy-register",
            status_code=303
        )
    
    # 이름+조 중복 확인
    if len(df[(df["이름"] == name) & (df["조"] == group)]) > 0:
        return RedirectResponse(
            url=f"/login?error=duplicate_name&tab=buddy-register",
            status_code=303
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
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,
        max_age=60*60*24*7,
        samesite="lax"
    )
    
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
    response.delete_cookie("access_token")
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
    
    # 비밀번호 길이 검증
    if len(new_password) < 4:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "비밀번호는 최소 4자리 이상이어야 합니다."}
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
        if join_code != MEMBER_JOIN_CODE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "조원 가입 코드가 올바르지 않습니다."}
            )
    elif role_type in ["leader", "deputy"]:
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
    
    # 비밀번호 길이 검증
    if len(new_password) < 4:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "비밀번호는 최소 4자리 이상이어야 합니다."}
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
    
    # 학번 확인 (학번 컬럼이 있는 경우)
    if "학번" in df.columns:
        mask = mask & (df["학번"] == student_id)
    
    user_row = df[mask]
    
    if len(user_row) == 0:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": "입력하신 정보와 일치하는 사용자를 찾을 수 없습니다."}
        )
    
    # 생일 검증 (community_members.json 프로필 확인)
    import json, os
    profile_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "community_members.json")
    birthday_verified = False
    try:
        if os.path.exists(profile_path):
            with open(profile_path, "r", encoding="utf-8") as f:
                profiles = json.load(f)
            # 프로필에서 이름+조 매칭하여 생일 확인
            for uid, profile in profiles.items():
                if profile.get("name") == name and profile.get("group") == group:
                    if profile.get("birthday") == birthday:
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
