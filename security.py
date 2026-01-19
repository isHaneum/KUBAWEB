"""
KUBA 보안 모듈
비밀번호 해싱 및 검증 기능
"""
import hashlib
import os


def hash_password(password: str, salt: str = None) -> tuple[str, str]:
    """
    비밀번호를 해싱합니다.
    
    Args:
        password: 평문 비밀번호
        salt: 솔트 (없으면 자동 생성)
    
    Returns:
        (해시된 비밀번호, 솔트) 튜플
    """
    if salt is None:
        salt = os.urandom(32).hex()
    
    # SHA-256으로 해싱
    hash_obj = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100000  # 반복 횟수
    )
    
    return hash_obj.hex(), salt


def verify_password(password: str, hashed: str, salt: str) -> bool:
    """
    비밀번호를 검증합니다.
    
    Args:
        password: 입력된 평문 비밀번호
        hashed: 저장된 해시값
        salt: 저장된 솔트
    
    Returns:
        비밀번호 일치 여부
    """
    new_hash, _ = hash_password(password, salt)
    return new_hash == hashed


def generate_session_token() -> str:
    """세션 토큰을 생성합니다."""
    return os.urandom(32).hex()


# 사용 예시:
# 회원가입 시:
#   hashed_pw, salt = hash_password("사용자비밀번호")
#   # hashed_pw와 salt를 DB에 저장
#
# 로그인 시:
#   if verify_password(입력비밀번호, 저장된해시, 저장된솔트):
#       로그인 성공
#   else:
#       로그인 실패


# ==========================================
# 관리자 비밀번호 설정 (환경변수 또는 기본값)
# ==========================================
ADMIN_PASSWORD_HASH = None
ADMIN_SALT = None

def set_admin_password(password: str):
    """관리자 비밀번호를 설정합니다."""
    global ADMIN_PASSWORD_HASH, ADMIN_SALT
    ADMIN_PASSWORD_HASH, ADMIN_SALT = hash_password(password)
    
    # 파일에 저장 (보안을 위해 별도 파일)
    with open("/home/gksdm/kubaweb/data/.admin_auth", "w") as f:
        f.write(f"{ADMIN_PASSWORD_HASH}\n{ADMIN_SALT}")


def load_admin_password():
    """저장된 관리자 비밀번호를 로드합니다."""
    global ADMIN_PASSWORD_HASH, ADMIN_SALT
    try:
        with open("/home/gksdm/kubaweb/data/.admin_auth", "r") as f:
            lines = f.readlines()
            ADMIN_PASSWORD_HASH = lines[0].strip()
            ADMIN_SALT = lines[1].strip()
            return True
    except:
        return False


def verify_admin(password: str) -> bool:
    """관리자 비밀번호를 검증합니다."""
    if not load_admin_password():
        # 비밀번호가 설정되지 않은 경우, 기본 비밀번호 허용
        return password == "admin123"
    
    return verify_password(password, ADMIN_PASSWORD_HASH, ADMIN_SALT)
