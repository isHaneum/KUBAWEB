"""
KUBA 캘린더 데이터베이스 관리
CSV 파일 초기화, 로드, 저장 기능
FastAPI 버전 - Streamlit 의존성 제거
- mtime 기반 인메모리 캐시 (1000명 대비 성능 최적화)
- 원자적 쓰기 (tmp → rename)
"""
import pandas as pd
import os
import threading
import time
from pathlib import Path
from app.config import FILES, DATA_DIR

# 파일별 잠금: 동시 쓰기 충돌 방지
_file_locks: dict = {}
_lock_lock = threading.Lock()

# ── mtime 기반 인메모리 캐시 ──
# { key: {"df": DataFrame, "mtime": float} }
_csv_cache: dict = {}
_cache_lock = threading.Lock()
_files_initialized = False


def _get_lock(key: str) -> threading.Lock:
    """파일 키별 Lock 객체 반환 (lazy 생성)"""
    if key not in _file_locks:
        with _lock_lock:
            if key not in _file_locks:
                _file_locks[key] = threading.Lock()
    return _file_locks[key]


def init_files():
    """CSV 파일들을 초기화합니다. (한 번만 실행)"""
    global _files_initialized
    if _files_initialized:
        return
    
    # data 폴더 생성
    os.makedirs(DATA_DIR, exist_ok=True)
    
    # 각 파일 초기화
    file_schemas = {
        "activity": ["이름", "조", "날짜", "유형", "내용", "사진", "승인상태"],
        "schedule": ["일정명", "시작일", "종료일", "필참여부", "시작시간", "지각마감"],
        "votes": ["vote_id", "조", "제목", "설명", "날짜옵션", "마감일", "생성자", "생성일", "복수선택", "상태", "확정일"],
        "vote_responses": ["vote_id", "이름", "선택날짜", "투표일"],
        "vote_attendance": ["vote_id", "이름", "참여여부", "응답일"],
        "attendance": ["일정명", "날짜", "이름", "조", "체크시간", "상태"],
        "notices": ["id", "제목", "내용", "중요", "작성자", "작성일"],
        "notice_reactions": ["notice_id", "user", "like", "heart", "check"],
        "notice_rsvp": ["notice_id", "user", "status", "date"],
        "draft_applicants": [
            "이름", "순위", "성별", "학년", "학과", "연락처", "상태", "총점",
            "외향성", "친화력", "리더십", "적극성",
            "술자리_선호도", "외국인_선호도", "운동_선호도",
            "면접_태도", "답변_논리성", "의사소통능력", "동아리_열정",
            "영어능력", "기획력", "실행력", "첫인상", "조화도",
            "주량", "평가조", "저장시간"
        ],
        "draft_selections": ["라운드", "조", "이름", "선택시간", "타이머남은시간"],
        "users": ["이름", "조", "역할", "직책", "비밀번호해시", "솔트", "생성일"],
    }
    
    for key, columns in file_schemas.items():
        file_path = FILES.get(key)
        if file_path and not os.path.exists(file_path):
            pd.DataFrame(columns=columns).to_csv(file_path, index=False)
    
    _files_initialized = True


def load_csv(key: str) -> pd.DataFrame:
    """
    지정된 키의 CSV 파일을 로드합니다. (스레드 안전 + mtime 캐시)
    파일이 변경되지 않았으면 캐시된 DataFrame을 반환합니다.
    """
    init_files()
    file_path = FILES.get(key)
    if not file_path or not os.path.exists(str(file_path)):
        return pd.DataFrame()
    
    fp_str = str(file_path)
    
    # 빠른 경로: 캐시 히트 체크 (읽기만이므로 lock 없이 시도)
    try:
        current_mtime = os.path.getmtime(fp_str)
    except OSError:
        current_mtime = 0
    
    cached = _csv_cache.get(key)
    if cached and cached["mtime"] == current_mtime and cached["df"] is not None:
        return cached["df"].copy()
    
    # 캐시 미스: 파일에서 읽기
    lock = _get_lock(key)
    with lock:
        # Double-check after acquiring lock
        try:
            current_mtime = os.path.getmtime(fp_str)
        except OSError:
            current_mtime = 0
        
        cached = _csv_cache.get(key)
        if cached and cached["mtime"] == current_mtime and cached["df"] is not None:
            return cached["df"].copy()
        
        try:
            df = pd.read_csv(fp_str)
        except Exception:
            return pd.DataFrame()
        
        with _cache_lock:
            _csv_cache[key] = {"df": df.copy(), "mtime": current_mtime}
        
        return df


def save_csv(key: str, df: pd.DataFrame):
    """지정된 키로 DataFrame을 CSV 파일에 저장합니다. (원자적 쓰기 + 캐시 갱신)"""
    file_path = FILES.get(key)
    if file_path:
        lock = _get_lock(key)
        with lock:
            # 원자적 쓰기: 임시파일에 쓰고 rename (데이터 손실 방지)
            fp_str = str(file_path)
            tmp_path = fp_str + ".tmp"
            try:
                df.to_csv(tmp_path, index=False)
                os.replace(tmp_path, fp_str)
                # 캐시 즉시 갱신
                try:
                    new_mtime = os.path.getmtime(fp_str)
                except OSError:
                    new_mtime = 0
                with _cache_lock:
                    _csv_cache[key] = {"df": df.copy(), "mtime": new_mtime}
            except Exception:
                # 임시파일 정리
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
                raise


def invalidate_cache(key: str = None):
    """캐시 무효화. key 지정 시 해당 파일만, 미지정 시 전체."""
    with _cache_lock:
        if key:
            _csv_cache.pop(key, None)
        else:
            _csv_cache.clear()


def load_users() -> pd.DataFrame:
    """사용자 목록을 로드합니다."""
    return load_csv("users")


def save_users(df: pd.DataFrame):
    """사용자 목록을 저장합니다."""
    save_csv("users", df)
