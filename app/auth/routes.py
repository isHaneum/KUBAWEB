"""
인증 API 라우트
로그인, 회원가입, 로그아웃
"""
import re
import time
import json
import hmac
import asyncio
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
import pandas as pd

from app.database import load_csv, save_csv, update_csv
from app.auth.utils import hash_password, verify_password, create_access_token
from app.config import ADMIN_ACCOUNTS, BASE_DIR, DATA_DIR, LEADER_JOIN_CODE, MEMBER_JOIN_CODE

router = APIRouter(prefix="/auth", tags=["auth"])

# 로그인 시도 제한 (IP+계정별 마지막 시도 시각)
_login_attempts: dict[str, float] = defaultdict(float)
LOGIN_COOLDOWN = 1  # 동일 IP에서 같은 계정에 대한 중복 제출만 제한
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


def _password_error(password: str) -> str | None:
    if len(password) < PASSWORD_MIN_LENGTH:
        return f"비밀번호는 최소 {PASSWORD_MIN_LENGTH}자리 이상이어야 합니다."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "비밀번호에는 영문자와 숫자를 모두 포함해주세요."
    return None


def _join_code_matches(provided: str, configured: str) -> bool:
    """설정되지 않은 가입 코드는 절대 유효한 값으로 취급하지 않는다."""
    provided = str(provided or "")
    configured = str(configured or "")
    return bool(provided and configured) and hmac.compare_digest(provided, configured)


def _identity_text(value) -> str:
    """CSV가 숫자로 읽은 학번의 `.0`을 제거해 폼 문자열과 비교한다."""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return text[:-2] if text.endswith(".0") and text[:-2].isdigit() else text


def _normalize_birthday(value: str) -> str:
    """HTML date(YYYY-MM-DD)와 기존 달력(YYYY.MM.DD)을 같은 값으로 비교한다."""
    return re.sub(r"\D", "", str(value or ""))


def _profile_files() -> list[Path]:
    """운영 저장소와 예전 소스 내부 저장소를 모두 지원한다."""
    candidates = [
        DATA_DIR / "member_profiles.json",
        DATA_DIR / "community_members.json",
        BASE_DIR / "data" / "member_profiles.json",
        BASE_DIR / "data" / "community_members.json",
        Path.cwd() / "data" / "member_profiles.json",
        Path.cwd() / "data" / "community_members.json",
    ]
    unique = []
    for path in candidates:
        if path not in unique:
            unique.append(path)
    return unique


def _birthday_matches_profile(name: str, group: str, birthday: str) -> bool:
    expected = _normalize_birthday(birthday)
    for profile_path in _profile_files():
        try:
            if not profile_path.exists():
                continue
            payload = json.loads(profile_path.read_text(encoding="utf-8"))
            profiles = payload.get("profiles", payload) if isinstance(payload, dict) else {}
            if not isinstance(profiles, dict):
                continue
            for profile in profiles.values():
                if not isinstance(profile, dict):
                    continue
                if (
                    _identity_text(profile.get("name")) == name
                    and _identity_text(profile.get("group")) == group
                    and _normalize_birthday(profile.get("birthday", "")) == expected
                ):
                    return True
        except (OSError, ValueError, TypeError):
            continue
    return False


class RegistrationConflict(Exception):
    """원자적 CSV 갱신 중 발견한 가입/본인확인 오류."""

    def __init__(self, message: str, message_en: str = ""):
        super().__init__(message)
        self.message_en = message_en


def init_admin():
    """관리자 계정 초기화"""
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
    password: str = Form(...)
):
    """로그인 처리"""
    # 1. 동일 계정의 실수로 인한 중복 제출만 짧게 제한한다.
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    if len(_login_attempts) > 20000:
        stale = [key for key, attempted_at in _login_attempts.items() if now - attempted_at > 600]
        for key in stale:
            _login_attempts.pop(key, None)
    attempt_key = f"{client_ip}|{name.strip().casefold()}|{group.strip()}"
    last_attempt = _login_attempts.get(attempt_key, 0)
    if now - last_attempt < LOGIN_COOLDOWN:
        remaining = int(LOGIN_COOLDOWN - (now - last_attempt)) + 1
        return RedirectResponse(
            url=f"/login?error=rate_limit",
            status_code=303
        )
    _login_attempts[attempt_key] = now
    
    # 2. 입력값 새니타이징
    name = sanitize_input(name)
    group = sanitize_input(group)

    if not re.fullmatch(r"[1-7]조", group):
        return RedirectResponse(
            url=f"/login?error=group&name={quote(name)}",
            status_code=303,
        )
    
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
    if not await asyncio.to_thread(verify_password, password, user["비밀번호해시"], user["솔트"]):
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

    password_error = _password_error(password)
    if password_error:
        return JSONResponse(status_code=400, content={"success": False, "message": password_error})
    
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
        if not _join_code_matches(join_code, LEADER_JOIN_CODE):
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "부장 가입에는 올바른 코드가 필요합니다."}
            )
        role = "leader"
    
    # 조장 가입 - 코드 필수
    elif _join_code_matches(join_code, LEADER_JOIN_CODE):
        role = "leader"
    elif _join_code_matches(join_code, MEMBER_JOIN_CODE):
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

    password_error = _password_error(password)
    if password_error:
        return JSONResponse(status_code=400, content={"success": False, "message": password_error})
    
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


@router.post("/register-unified")
async def register_unified(
    account_type: str = Form("buddy"),
    name: str = Form(...),
    login_id: str = Form(...),
    password: str = Form(...),
    group: str = Form(default=""),
    join_code: str = Form(default=""),
):
    """버디·조원·조장 공용 가입. 학번 등 불필요한 개인정보는 받지 않는다."""
    account_type = sanitize_input(account_type).lower()
    name = re.sub(r"\s+", " ", sanitize_input(name))
    login_id = sanitize_input(login_id)
    group = sanitize_input(group)
    if account_type not in {"buddy", "member", "leader"}:
        return JSONResponse(status_code=400, content={"success": False, "message": "가입 유형을 확인해주세요.", "message_en": "Please select a valid account type."})
    if any(is_dangerous_input(value) for value in (name, login_id, group)):
        return JSONResponse(status_code=400, content={"success": False, "message": "입력값을 확인해주세요.", "message_en": "Please check the information you entered."})
    if not name or len(name) > 80:
        return JSONResponse(status_code=400, content={"success": False, "message": "이름을 확인해주세요.", "message_en": "Please enter a valid name."})
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,40}", login_id):
        return JSONResponse(status_code=400, content={"success": False, "message": "아이디는 영문·숫자·._- 조합 3~40자로 입력해주세요.", "message_en": "ID must be 3–40 characters using letters, numbers, . _ -."})
    password_error = _password_error(password)
    if password_error:
        return JSONResponse(status_code=400, content={"success": False, "message": password_error, "message_en": "Password must be at least 8 characters and include letters and numbers."})
    if not re.fullmatch(r"[1-7]조", group):
        return JSONResponse(status_code=400, content={"success": False, "message": "1조부터 7조 중 본인의 조를 선택해주세요.", "message_en": "Please select your group (1–7)."})

    university = ""
    nationality = ""
    if account_type == "buddy":
        role = "buddy"
    else:
        if not re.fullmatch(r"[1-7]조", group):
            return JSONResponse(status_code=400, content={"success": False, "message": "조를 선택해주세요."})
        configured_code = MEMBER_JOIN_CODE if account_type == "member" else LEADER_JOIN_CODE
        if not _join_code_matches(join_code, configured_code):
            return JSONResponse(status_code=400, content={"success": False, "message": "가입 코드가 올바르지 않습니다.", "message_en": "The join code is incorrect."})
        role = account_type

    pw_hash, salt = await asyncio.to_thread(hash_password, password)

    def add_user(df: pd.DataFrame) -> pd.DataFrame:
        for column in ("이름", "buddy_id", "조", "역할", "직책", "대학교", "국적", "비밀번호해시", "솔트", "생성일"):
            if column not in df.columns:
                df[column] = ""
        ids = df["buddy_id"].map(_identity_text).str.casefold()
        if (ids == login_id.casefold()).any():
            raise RegistrationConflict("이미 사용 중인 아이디입니다.", "This login ID is already in use.")
        same_person = (
            (df["이름"].map(_identity_text).str.casefold() == name.casefold())
            & (df["조"].map(_identity_text) == group)
        )
        if same_person.any():
            raise RegistrationConflict("같은 조에 이미 가입된 이름입니다. 비밀번호 재설정을 이용해주세요.", "This name is already registered in the selected group. Please reset your password instead.")
        row = pd.DataFrame([{
            "이름": name,
            "buddy_id": login_id,
            "조": group,
            "역할": role,
            "직책": "",
            "대학교": university,
            "국적": nationality,
            "비밀번호해시": pw_hash,
            "솔트": salt,
            "생성일": datetime.now().strftime("%Y-%m-%d"),
        }])
        return pd.concat([df, row], ignore_index=True)

    try:
        await asyncio.to_thread(update_csv, "users", add_user)
    except RegistrationConflict as exc:
        return JSONResponse(status_code=409, content={"success": False, "message": str(exc), "message_en": exc.message_en})

    token = create_access_token({"name": name, "group": group, "role": role, "position": ""})
    response = JSONResponse(content={"success": True, "redirect": "/", "group": group})
    response.set_cookie(
        key="access_token", value=f"Bearer {token}", httponly=True,
        max_age=60 * 60 * 24 * 7, samesite="lax"
    )
    return response


@router.post("/reset-password-unified")
async def reset_password_unified(
    account_type: str = Form("buddy"),
    name: str = Form(...),
    login_id: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    group: str = Form(default=""),
    join_code: str = Form(default=""),
):
    """공용 가입 화면에서 사용하는 최소 정보 기반 비밀번호 재설정."""
    account_type = sanitize_input(account_type).lower()
    name = re.sub(r"\s+", " ", sanitize_input(name))
    login_id = sanitize_input(login_id)
    group = sanitize_input(group)
    if account_type not in {"buddy", "member", "leader"}:
        return JSONResponse(status_code=400, content={"success": False, "message": "가입 유형을 확인해주세요."})
    if new_password != confirm_password:
        return JSONResponse(status_code=400, content={"success": False, "message": "비밀번호가 일치하지 않습니다."})
    password_error = _password_error(new_password)
    if password_error:
        return JSONResponse(status_code=400, content={"success": False, "message": password_error})
    if not re.fullmatch(r"[1-7]조", group):
        return JSONResponse(status_code=400, content={"success": False, "message": "1조부터 7조 중 본인의 조를 선택해주세요."})
    if account_type != "buddy":
        configured_code = MEMBER_JOIN_CODE if account_type == "member" else LEADER_JOIN_CODE
        if not _join_code_matches(join_code, configured_code):
            return JSONResponse(status_code=400, content={"success": False, "message": "가입 코드가 올바르지 않습니다."})
        if not re.fullmatch(r"[1-7]조", group):
            return JSONResponse(status_code=400, content={"success": False, "message": "조를 선택해주세요."})

    new_hash, new_salt = await asyncio.to_thread(hash_password, new_password)

    def reset_user(df: pd.DataFrame) -> pd.DataFrame:
        if "buddy_id" not in df.columns:
            df["buddy_id"] = ""
        ids = df["buddy_id"].map(_identity_text).str.casefold()
        legacy_ids = df["이름"].map(_identity_text).str.casefold()
        names = df["이름"].map(_identity_text).str.casefold()
        roles = df["역할"].map(_identity_text).str.lower()
        mask = (names == name.casefold()) & ((ids == login_id.casefold()) | ((ids == "") & (legacy_ids == login_id.casefold())))
        if account_type == "buddy":
            mask &= roles.eq("buddy") & df["조"].map(_identity_text).eq(group)
        else:
            mask &= df["조"].map(_identity_text).eq(group)
            mask &= roles.eq(account_type)
        if not mask.any():
            raise RegistrationConflict("이름과 아이디가 일치하는 계정을 찾을 수 없습니다.")
        df.loc[mask, "비밀번호해시"] = new_hash
        df.loc[mask, "솔트"] = new_salt
        return df

    try:
        await asyncio.to_thread(update_csv, "users", reset_user)
    except RegistrationConflict as exc:
        return JSONResponse(status_code=404, content={"success": False, "message": str(exc)})
    return JSONResponse(content={"success": True, "message": "비밀번호가 재설정되었습니다."})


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
    
    password_error = _password_error(new_password)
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
        if not _join_code_matches(join_code, MEMBER_JOIN_CODE):
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "조원 가입 코드가 올바르지 않습니다."}
            )
    elif role_type in ["leader", "deputy"]:
        if not _join_code_matches(join_code, LEADER_JOIN_CODE):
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
    
    password_error = _password_error(new_password)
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
    
    name = sanitize_input(name)
    group = sanitize_input(group)
    student_id = sanitize_input(student_id)
    if is_dangerous_input(name) or is_dangerous_input(group) or not student_id.isdigit():
        return JSONResponse(status_code=400, content={"success": False, "message": "입력값을 확인해주세요."})

    # 사용자 찾기 (CSV 숫자형 학번도 문자열로 정규화)
    mask = (df["이름"].map(_identity_text) == name) & (df["조"].map(_identity_text) == group)
    if "학번" not in df.columns:
        return JSONResponse(status_code=400, content={"success": False, "message": "등록된 학번 정보가 없어 운영진에게 문의해주세요."})
    mask = mask & (df["학번"].map(_identity_text) == student_id)

    user_row = df[mask]
    if len(user_row) == 0:
        return JSONResponse(
            status_code=404,
            content={"success": False, "message": "입력하신 정보와 일치하는 사용자를 찾을 수 없습니다."}
        )

    roles = df["역할"].map(_identity_text).str.lower()
    positions = df["직책"].map(_identity_text) if "직책" in df.columns else pd.Series("", index=df.index)
    if role_type == "member":
        role_mask = roles.isin({"member", "조원"})
    elif role_type == "leader":
        role_mask = roles.isin({"leader", "조장"})
    else:
        role_mask = (roles == "admin") | positions.str.contains("부장", regex=False)
    mask = mask & role_mask
    if not mask.any():
        return JSONResponse(status_code=400, content={"success": False, "message": "선택한 역할과 가입 정보가 일치하지 않습니다."})

    if not _birthday_matches_profile(name, group, birthday):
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
    confirm_password: str = Form(...),
):
    """가입 시 등록한 BUDDY ID·이름·조를 확인해 비밀번호를 재설정한다."""
    buddy_id = sanitize_input(buddy_id)
    name = sanitize_input(name)
    group = sanitize_input(group)
    if any(is_dangerous_input(value) for value in (buddy_id, name, group)):
        return JSONResponse(status_code=400, content={"success": False, "message": "입력값을 확인해주세요."})
    if new_password != confirm_password:
        return JSONResponse(status_code=400, content={"success": False, "message": "Passwords do not match."})
    password_error = _password_error(new_password)
    if password_error:
        return JSONResponse(status_code=400, content={"success": False, "message": password_error})

    df = load_csv("users")
    if "buddy_id" not in df.columns:
        return JSONResponse(status_code=404, content={"success": False, "message": "BUDDY account not found."})
    mask = (
        (df["buddy_id"].map(_identity_text) == buddy_id)
        & (df["이름"].map(_identity_text) == name)
        & (df["조"].map(_identity_text) == group)
        & (df["역할"].map(_identity_text) == "buddy")
    )
    if not mask.any():
        return JSONResponse(status_code=404, content={"success": False, "message": "The ID, name, and group do not match."})

    new_hash, new_salt = hash_password(new_password)
    df.loc[mask, "비밀번호해시"] = new_hash
    df.loc[mask, "솔트"] = new_salt
    save_csv("users", df)
    return JSONResponse(content={"success": True, "message": "Password has been reset."})
