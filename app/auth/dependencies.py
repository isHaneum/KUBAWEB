"""
FastAPI 의존성 - 현재 사용자 확인
"""
from typing import Optional
from fastapi import Request, HTTPException, status
from pydantic import BaseModel
from app.auth.utils import decode_token
from app.config import SESSION_COOKIE_NAME


class User(BaseModel):
    """현재 로그인한 사용자"""
    name: str
    group: str
    role: str  # "member", "leader", "admin", "buddy"
    position: str = ""  # 부장 역할: "조직부장", "기획부장", "홍보부장", "미디어부장", "총무부장"
    university: str = ""  # 교환학생 대학교
    nationality: str = ""  # 교환학생 국적
    
    @property
    def is_admin(self) -> bool:
        return self.role == "admin"
    
    @property
    def is_leader(self) -> bool:
        return self.role in ["leader", "admin", "조장"]
    
    @property
    def is_deputy(self) -> bool:
        """부장 여부"""
        return self.position in ["조직부장", "기획부장", "홍보부장", "미디어부장", "총무부장", "커뮤니케이션부장"] or (isinstance(self.position, str) and "부장" in self.position)
    
    @property
    def is_buddy(self) -> bool:
        """BUDDY 여부"""
        return self.role == "buddy"
    
    @property
    def is_member(self) -> bool:
        return self.role in ["member", "leader", "admin", "buddy"]


def get_current_user(request: Request) -> Optional[User]:
    """쿠키에서 현재 사용자를 가져옵니다."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    
    if not token:
        return None
    
    # Bearer 토큰 형식이면 제거
    if token.startswith("Bearer "):
        token = token[7:]
    
    payload = decode_token(token)
    if not payload:
        return None
    
    # position이 nan이거나 None이면 빈 문자열로 처리
    position = payload.get("position", "")
    if position is None or (isinstance(position, float) and str(position) == 'nan'):
        position = ""
    
    return User(
        name=payload.get("name", ""),
        group=payload.get("group", ""),
        role=payload.get("role", "member"),
        position=str(position) if position else "",
        university=payload.get("university", ""),
        nationality=payload.get("nationality", "")
    )


def require_login(request: Request) -> User:
    """로그인 필수 의존성"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다."
        )
    return user


def require_leader(request: Request) -> User:
    """조장 이상 권한 필수"""
    user = require_login(request)
    if not user.is_leader:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="조장 이상 권한이 필요합니다."
        )
    return user


def require_admin(request: Request) -> User:
    """관리자 권한 필수"""
    user = require_login(request)
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="관리자 권한이 필요합니다."
        )
    return user
