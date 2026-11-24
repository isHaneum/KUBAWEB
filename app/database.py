"""
KUBA 캘린더 데이터베이스 관리
CSV 파일 초기화, 로드, 저장 기능
FastAPI 버전 - Streamlit 의존성 제거
"""
import pandas as pd
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Callable
from app.config import FILES, DATA_DIR

# 파일별 잠금: 동시 쓰기 충돌 방지
_file_locks: dict = {}
_lock_lock = threading.Lock()
_csv_cache: dict[str, tuple[int, int, pd.DataFrame]] = {}
_cache_lock = threading.Lock()


def _get_lock(key: str) -> threading.Lock:
    """파일 키별 Lock 객체 반환 (lazy 생성)"""
    if key not in _file_locks:
        with _lock_lock:
            if key not in _file_locks:
                _file_locks[key] = threading.Lock()
    return _file_locks[key]


@contextmanager
def _process_file_lock(file_path: Path):
    """여러 Uvicorn worker가 같은 CSV를 동시에 갱신하지 못하게 합니다."""
    lock_path = Path(f"{file_path}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+b") as lock_file:
        if os.name == "nt":
            import msvcrt
            lock_file.seek(0)
            if lock_file.read(1) == b"":
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _read_csv_unlocked(file_path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(file_path)
    except Exception:
        return pd.DataFrame()


def _write_csv_unlocked(file_path: Path, df: pd.DataFrame):
    tmp_path = Path(f"{file_path}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        df.to_csv(tmp_path, index=False)
        os.replace(tmp_path, file_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def init_files():
    """CSV 파일들을 초기화합니다."""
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
        "users": ["이름", "조", "역할", "직책", "비밀번호해시", "솔트", "생성일"],
        "hoi_usage": ["날짜", "이름", "조", "횟수", "최근사용"],
    }
    
    for key, columns in file_schemas.items():
        file_path = FILES.get(key)
        if file_path and not os.path.exists(file_path):
            pd.DataFrame(columns=columns).to_csv(file_path, index=False)


def load_csv(key: str) -> pd.DataFrame:
    """지정된 CSV를 로드합니다. 변경되지 않은 파일은 프로세스 메모리에서 반환합니다."""
    init_files()
    file_path = FILES.get(key)
    if file_path and os.path.exists(file_path):
        path = Path(file_path)
        stat = path.stat()
        with _cache_lock:
            cached = _csv_cache.get(key)
            if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
                return cached[2].copy()
        lock = _get_lock(key)
        with lock:
            with _process_file_lock(path):
                df = _read_csv_unlocked(path)
                stat = path.stat()
        with _cache_lock:
            _csv_cache[key] = (stat.st_mtime_ns, stat.st_size, df.copy())
        return df
    return pd.DataFrame()


def save_csv(key: str, df: pd.DataFrame):
    """지정된 키로 DataFrame을 CSV 파일에 저장합니다. (원자적 쓰기)"""
    file_path = FILES.get(key)
    if file_path:
        lock = _get_lock(key)
        with lock:
            with _process_file_lock(Path(file_path)):
                _write_csv_unlocked(Path(file_path), df)
                stat = Path(file_path).stat()
                with _cache_lock:
                    _csv_cache[key] = (stat.st_mtime_ns, stat.st_size, df.copy())


def update_csv(key: str, updater: Callable[[pd.DataFrame], pd.DataFrame | None]) -> pd.DataFrame:
    """CSV 읽기-수정-저장을 하나의 프로세스 간 잠금 안에서 수행합니다."""
    init_files()
    file_path = FILES.get(key)
    if not file_path:
        raise KeyError(f"Unknown CSV key: {key}")
    file_path = Path(file_path)
    with _get_lock(key):
        with _process_file_lock(file_path):
            current = _read_csv_unlocked(file_path)
            updated = updater(current)
            if updated is None:
                updated = current
            _write_csv_unlocked(file_path, updated)
            stat = file_path.stat()
            with _cache_lock:
                _csv_cache[key] = (stat.st_mtime_ns, stat.st_size, updated.copy())
            return updated.copy()


def load_users() -> pd.DataFrame:
    """사용자 목록을 로드합니다."""
    return load_csv("users")


def save_users(df: pd.DataFrame):
    """사용자 목록을 저장합니다."""
    save_csv("users", df)
