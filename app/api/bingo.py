"""
K-Culture 빙고 미션 API
- 운영진이 월별 빙고판 생성/관리
- 모든 유저(한국인+외국인) 참여 가능 (운영진 제외)
- 셀프 인증 + 위치 기반 인증
- 빙고 랭킹 (개인 + 조별)
- 계절별 미션 지원
"""
import json
import os
import uuid
from datetime import datetime, date
from io import BytesIO
from typing import Optional, List
from fastapi import APIRouter, Request, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from pathlib import Path

from app.auth.dependencies import get_current_user, require_login, User
from app.config import DATA_DIR, UPLOADS_DIR

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

router = APIRouter(prefix="/api/bingo", tags=["bingo"])

# ── 파일 경로 ──
BINGO_BOARDS_FILE = DATA_DIR / "bingo_boards.json"
BINGO_PROGRESS_FILE = DATA_DIR / "bingo_progress.json"
BINGO_SOCIAL_FILE = DATA_DIR / "bingo_social.json"
BINGO_PRIZES_FILE = DATA_DIR / "bingo_prizes.json"
BINGO_UPLOAD_DIR = UPLOADS_DIR / "bingo"
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10MB

# ── 운영진 제외 목록 ──
ADMIN_EXCLUDED = ["유한음", "박효빈"]


def _load_json(filepath) -> dict:
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_json(filepath, data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _normalize_bingo_image(image_bytes: bytes) -> tuple[bytes, str]:
    if not image_bytes:
        raise HTTPException(status_code=400, detail="파일이 비어 있습니다")
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=400, detail="파일 크기가 10MB를 초과합니다")
    if not PIL_AVAILABLE:
        raise HTTPException(status_code=500, detail="이미지 처리 라이브러리가 필요합니다")

    try:
        img = Image.open(BytesIO(image_bytes))
        img.load()

        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)

        output = BytesIO()
        img.save(output, format="JPEG", quality=88, optimize=True)
        return output.getvalue(), "jpg"
    except Exception:
        raise HTTPException(status_code=400, detail="유효한 이미지 파일만 업로드 가능합니다")


def _is_staff(user: User) -> bool:
    """운영진 여부"""
    return user.is_admin or user.is_leader or user.is_deputy


def _is_bingo_admin(user: User) -> bool:
    """빙고 관리 권한 (운영진 + ADMIN_EXCLUDED)"""
    return _is_staff(user) or user.name in ADMIN_EXCLUDED


def _get_active_board() -> Optional[dict]:
    """현재 활성화된 빙고판 반환"""
    boards = _load_json(BINGO_BOARDS_FILE)
    board_list = boards.get("boards", [])
    today = date.today().isoformat()
    
    for b in board_list:
        if b.get("active") and b.get("start_date", "") <= today <= b.get("end_date", "9999-12-31"):
            return b
    
    # 활성화된 것 중 가장 최신
    active_boards = [b for b in board_list if b.get("active")]
    if active_boards:
        return active_boards[-1]
    return None


def _is_board_expired(board: dict) -> bool:
    """빙고판의 월이 지났는지 확인 (해당 월이 끝나면 잠금)"""
    month_str = board.get("month", "")  # e.g. "2026-03"
    if not month_str:
        return False
    try:
        year, month = map(int, month_str.split("-"))
        today = date.today()
        # 해당 월의 마지막 날이 지났으면 만료
        if today.year > year or (today.year == year and today.month > month):
            return True
    except (ValueError, AttributeError):
        pass
    return False


# ══════════════════════════════════════════════
# 빙고판 관리 (운영진 전용)
# ══════════════════════════════════════════════

class BingoMission(BaseModel):
    title_ko: str
    title_en: str
    description_ko: str = ""
    description_en: str = ""
    category: str = "culture"  # culture, food, place, activity, social
    verify_type: str = "self"  # self(셀프인증), location(위치인증)
    icon: str = ""  # 이모지 아이콘


class CreateBoardRequest(BaseModel):
    title_ko: str
    title_en: str
    month: str  # e.g. "2026-03"
    season: str = "spring"  # spring, summer, fall, winter
    size: int = 5  # 5x5 기본
    missions: List[BingoMission]


class UpdateBoardRequest(BaseModel):
    title_ko: Optional[str] = None
    title_en: Optional[str] = None
    active: Optional[bool] = None
    missions: Optional[List[BingoMission]] = None


@router.post("/board")
async def create_board(request: Request, data: CreateBoardRequest):
    """빙고판 생성 (운영진 전용)"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진만 빙고판을 만들 수 있습니다")
    
    if len(data.missions) < data.size * data.size:
        raise HTTPException(
            status_code=400, 
            detail=f"{data.size}x{data.size} 빙고판에는 최소 {data.size * data.size}개의 미션이 필요합니다"
        )
    
    boards = _load_json(BINGO_BOARDS_FILE)
    if "boards" not in boards:
        boards["boards"] = []
    
    # 기존 활성 보드 비활성화
    for b in boards["boards"]:
        b["active"] = False
    
    board_id = str(uuid.uuid4())[:8]
    missions_data = []
    for i, m in enumerate(data.missions[:data.size * data.size]):
        missions_data.append({
            "id": f"m{i}",
            "title_ko": m.title_ko,
            "title_en": m.title_en,
            "description_ko": m.description_ko,
            "description_en": m.description_en,
            "category": m.category,
            "verify_type": m.verify_type,
            "icon": m.icon or _get_default_icon(m.category),
            "position": i
        })
    
    new_board = {
        "id": board_id,
        "title_ko": data.title_ko,
        "title_en": data.title_en,
        "month": data.month,
        "season": data.season,
        "size": data.size,
        "missions": missions_data,
        "active": True,
        "created_by": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "start_date": f"{data.month}-01",
        "end_date": f"{data.month}-31"
    }
    
    boards["boards"].append(new_board)
    _save_json(BINGO_BOARDS_FILE, boards)
    
    return {"success": True, "board_id": board_id}


@router.put("/board/{board_id}")
async def update_board(request: Request, board_id: str, data: UpdateBoardRequest):
    """빙고판 수정 (운영진 전용)"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진 전용")
    
    boards = _load_json(BINGO_BOARDS_FILE)
    board = next((b for b in boards.get("boards", []) if b["id"] == board_id), None)
    if not board:
        raise HTTPException(status_code=404, detail="빙고판을 찾을 수 없습니다")
    
    if data.title_ko is not None:
        board["title_ko"] = data.title_ko
    if data.title_en is not None:
        board["title_en"] = data.title_en
    if data.active is not None:
        if data.active:
            for b in boards["boards"]:
                b["active"] = False
        board["active"] = data.active
    if data.missions is not None:
        size = board["size"]
        missions_data = []
        for i, m in enumerate(data.missions[:size * size]):
            missions_data.append({
                "id": f"m{i}",
                "title_ko": m.title_ko,
                "title_en": m.title_en,
                "description_ko": m.description_ko,
                "description_en": m.description_en,
                "category": m.category,
                "verify_type": m.verify_type,
                "icon": m.icon or _get_default_icon(m.category),
                "position": i
            })
        board["missions"] = missions_data
    
    _save_json(BINGO_BOARDS_FILE, boards)
    return {"success": True}


@router.delete("/board/{board_id}")
async def delete_board(request: Request, board_id: str):
    """빙고판 삭제 (운영진 전용)"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진 전용")
    
    boards = _load_json(BINGO_BOARDS_FILE)
    boards["boards"] = [b for b in boards.get("boards", []) if b["id"] != board_id]
    _save_json(BINGO_BOARDS_FILE, boards)
    return {"success": True}


@router.get("/boards")
async def list_boards(request: Request):
    """모든 빙고판 목록 (운영진용)"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진 전용")
    
    boards = _load_json(BINGO_BOARDS_FILE)
    return {"boards": boards.get("boards", [])}


# ══════════════════════════════════════════════
# 빙고 플레이 (모든 유저)
# ══════════════════════════════════════════════

@router.get("/current")
async def get_current_bingo(request: Request):
    """현재 활성 빙고판 + 유저 진행 상황"""
    user = require_login(request)
    
    board = _get_active_board()
    if not board:
        return {"board": None, "progress": None, "message": "현재 활성화된 빙고판이 없습니다"}
    
    # 유저 진행 상황
    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{user.name}"
    user_progress = progress.get(user_key, {
        "completed": [],
        "bingo_lines": 0,
        "total_completed": 0,
        "photos": {}
    })
    
    # 빙고 라인 계산
    bingo_lines = _calculate_bingo_lines(
        user_progress.get("completed", []), 
        board["size"]
    )
    user_progress["bingo_lines"] = bingo_lines
    
    # 운영진 여부
    is_admin = _is_staff(user) or user.name in ADMIN_EXCLUDED
    
    # 월 만료 여부
    is_expired = _is_board_expired(board)
    
    return {
        "board": board,
        "progress": user_progress,
        "is_admin": is_admin,
        "is_staff": _is_staff(user),
        "is_expired": is_expired
    }


@router.post("/upload-photo")
async def upload_bingo_photo(request: Request, file: UploadFile = File(...)):
    """빙고 인증 사진 업로드 (압축된 이미지)"""
    user = require_login(request)
    
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="이미지 파일만 업로드 가능합니다 (jpg, png, gif, webp)")
    
    content = await file.read()
    content, ext = _normalize_bingo_image(content)
    
    date_str = datetime.now().strftime("%Y%m%d")
    upload_dir = BINGO_UPLOAD_DIR / date_str
    upload_dir.mkdir(parents=True, exist_ok=True)
    
    filename = f"{uuid.uuid4().hex[:12]}{ext}"
    filepath = upload_dir / filename
    
    with open(filepath, "wb") as f:
        f.write(content)
    
    url = f"/uploads/bingo/{date_str}/{filename}"
    return {"success": True, "url": url}


class VerifyMissionRequest(BaseModel):
    mission_id: str
    photo_url: str = ""  # 인증 사진 URL (필수)
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@router.post("/verify")
async def verify_mission(request: Request, data: VerifyMissionRequest):
    """미션 인증 (사진 필수)"""
    user = require_login(request)
    
    # 운영진은 경쟁에서 제외
    if user.name in ADMIN_EXCLUDED:
        return {"success": False, "message": "운영진은 빙고 경쟁에 참여할 수 없습니다"}
    
    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")
    
    # 월 만료 체크
    if _is_board_expired(board):
        return {"success": False, "message": "이 달의 빙고 기간이 종료되었습니다. 더 이상 인증할 수 없습니다."}
    
    # 사진 필수 체크
    if not data.photo_url:
        return {"success": False, "message": "인증 사진을 업로드해주세요."}
    
    # 미션 존재 확인
    mission = next((m for m in board["missions"] if m["id"] == data.mission_id), None)
    if not mission:
        raise HTTPException(status_code=404, detail="미션을 찾을 수 없습니다")
    
    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{user.name}"
    
    if user_key not in progress:
        progress[user_key] = {
            "user": user.name,
            "group": user.group,
            "completed": [],
            "bingo_lines": 0,
            "total_completed": 0,
            "verified_at": {},
            "photos": {}
        }
    
    user_progress = progress[user_key]
    
    # 이미 인증된 미션인지 확인
    if data.mission_id in user_progress.get("completed", []):
        return {"success": False, "message": "이미 인증된 미션입니다", "already": True}
    
    # 인증 처리
    user_progress["completed"].append(data.mission_id)
    user_progress["total_completed"] = len(user_progress["completed"])
    user_progress["group"] = user.group
    user_progress["user"] = user.name
    
    if "verified_at" not in user_progress:
        user_progress["verified_at"] = {}
    user_progress["verified_at"][data.mission_id] = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    # 사진 URL 저장
    if "photos" not in user_progress:
        user_progress["photos"] = {}
    user_progress["photos"][data.mission_id] = data.photo_url
    
    # 빙고 라인 계산
    bingo_lines = _calculate_bingo_lines(user_progress["completed"], board["size"])
    prev_lines = user_progress.get("bingo_lines", 0)
    user_progress["bingo_lines"] = bingo_lines
    
    # KUpid 하트 보상: 새 빙고 라인 완성 시 줄당 1하트
    if bingo_lines > prev_lines:
        try:
            from app.api.kupid import award_heart
            new_lines = bingo_lines - prev_lines
            award_heart(user.name, new_lines, "bingo_line", f"빙고 {bingo_lines}줄 완성 / Bingo {bingo_lines} lines")
        except Exception:
            pass
    
    # 올빙고 (모든 라인 완성) 시간 기록
    max_lines = board["size"] * 2 + 2  # rows + cols + 2 diags
    if bingo_lines >= max_lines and not user_progress.get("all_bingo_at"):
        user_progress["all_bingo_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    elif bingo_lines < max_lines:
        user_progress.pop("all_bingo_at", None)
    
    progress[user_key] = user_progress
    _save_json(BINGO_PROGRESS_FILE, progress)
    
    return {
        "success": True,
        "total_completed": user_progress["total_completed"],
        "bingo_lines": bingo_lines,
        "all_bingo": bingo_lines >= max_lines,
        "mission_title": mission.get("title_ko", "")
    }


@router.post("/unverify")
async def unverify_mission(request: Request, data: VerifyMissionRequest):
    """미션 인증 취소"""
    user = require_login(request)
    
    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")
    
    # 월 만료 시 취소도 불가
    if _is_board_expired(board):
        return {"success": False, "message": "이 달의 빙고 기간이 종료되어 변경할 수 없습니다."}
    
    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{user.name}"
    
    if user_key not in progress:
        return {"success": False}
    
    user_progress = progress[user_key]
    if data.mission_id in user_progress.get("completed", []):
        user_progress["completed"].remove(data.mission_id)
        user_progress["total_completed"] = len(user_progress["completed"])
        
        if "verified_at" in user_progress and data.mission_id in user_progress["verified_at"]:
            del user_progress["verified_at"][data.mission_id]
        
        # 사진도 제거
        if "photos" in user_progress and data.mission_id in user_progress["photos"]:
            del user_progress["photos"][data.mission_id]
        
        bingo_lines = _calculate_bingo_lines(user_progress["completed"], board["size"])
        user_progress["bingo_lines"] = bingo_lines
        
        progress[user_key] = user_progress
        _save_json(BINGO_PROGRESS_FILE, progress)
    
    return {"success": True, "bingo_lines": user_progress.get("bingo_lines", 0)}


# ══════════════════════════════════════════════
# 빙고 랭킹
# ══════════════════════════════════════════════

@router.get("/ranking")
async def get_bingo_ranking(request: Request):
    """빙고 랭킹 (개인 + 조별)"""
    user = require_login(request)
    
    board = _get_active_board()
    if not board:
        return {"individual": [], "group": [], "my_rank": None}
    
    progress = _load_json(BINGO_PROGRESS_FILE)
    board_id = board["id"]
    
    # 개인 랭킹
    individual = []
    max_lines = board["size"] * 2 + 2
    for key, val in progress.items():
        if not key.startswith(board_id + "_"):
            continue
        name = val.get("user", key.split("_", 1)[1] if "_" in key else key)
        # 운영진 제외
        if name in ADMIN_EXCLUDED:
            continue
        bingo_lines = val.get("bingo_lines", 0)
        is_all_bingo = bingo_lines >= max_lines
        individual.append({
            "name": name,
            "group": val.get("group", ""),
            "bingo_lines": bingo_lines,
            "completed": val.get("total_completed", 0),
            "all_bingo": is_all_bingo,
            "all_bingo_at": val.get("all_bingo_at", "9999-12-31 23:59:59") if is_all_bingo else "9999-12-31 23:59:59",
        })
    
    # 정렬: 빙고 라인 내림차순 > 올빙고라면 먼저 달성한 사람 우선 > 완료 미션 수 내림차순
    individual.sort(key=lambda x: (-x["bingo_lines"], x["all_bingo_at"], -x["completed"]))
    
    # 순위 부여
    for i, entry in enumerate(individual):
        entry["rank"] = i + 1
    
    # 내 순위
    my_rank = None
    for entry in individual:
        if entry["name"] == user.name:
            my_rank = entry
            break
    
    # 조별 랭킹
    group_stats = {}
    for entry in individual:
        g = entry.get("group", "")
        if not g:
            continue
        if g not in group_stats:
            group_stats[g] = {"group": g, "total_bingo": 0, "total_completed": 0, "members": 0}
        group_stats[g]["total_bingo"] += entry["bingo_lines"]
        group_stats[g]["total_completed"] += entry["completed"]
        group_stats[g]["members"] += 1
    
    group_ranking = sorted(group_stats.values(), key=lambda x: (-x["total_bingo"], -x["total_completed"]))
    for i, g in enumerate(group_ranking):
        g["rank"] = i + 1
    
    return {
        "individual": individual[:50],
        "group": group_ranking,
        "my_rank": my_rank,
        "board_title": board.get("title_ko", ""),
        "board_title_en": board.get("title_en", ""),
        "total_missions": len(board.get("missions", []))
    }


# ══════════════════════════════════════════════
# 개인 빙고 내역 조회
# ══════════════════════════════════════════════

@router.get("/my-history")
async def get_my_bingo_history(request: Request):
    """내 빙고 인증 내역 (사진 포함)"""
    user = require_login(request)
    
    board = _get_active_board()
    if not board:
        return {"history": [], "board": None}
    
    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{user.name}"
    user_progress = progress.get(user_key, {})
    
    completed = user_progress.get("completed", [])
    verified_at = user_progress.get("verified_at", {})
    photos = user_progress.get("photos", {})
    
    history = []
    for mid in completed:
        mission = next((m for m in board["missions"] if m["id"] == mid), None)
        if not mission:
            continue
        history.append({
            "mission_id": mid,
            "title_ko": mission.get("title_ko", ""),
            "title_en": mission.get("title_en", ""),
            "category": mission.get("category", ""),
            "verified_at": verified_at.get(mid, ""),
            "photo_url": photos.get(mid, "")
        })
    
    # 최신순 정렬
    history.sort(key=lambda x: x["verified_at"], reverse=True)
    
    return {
        "history": history,
        "board": {
            "title_ko": board.get("title_ko", ""),
            "title_en": board.get("title_en", ""),
            "month": board.get("month", "")
        },
        "total_completed": len(completed),
        "total_missions": len(board.get("missions", []))
    }


# ══════════════════════════════════════════════
# 운영진 빙고 데이터 조회
# ══════════════════════════════════════════════

@router.get("/admin-data")
async def get_admin_bingo_data(request: Request, group: str = "", date_from: str = "", date_to: str = ""):
    """빙고 관리자용 인증 데이터 조회 (날짜별, 조별 필터)"""
    user = require_login(request)
    if not _is_bingo_admin(user):
        raise HTTPException(status_code=403, detail="권한이 없습니다")
    
    board = _get_active_board()
    if not board:
        return {"records": [], "groups": [], "board": None}
    
    progress = _load_json(BINGO_PROGRESS_FILE)
    board_id = board["id"]
    
    records = []
    groups_set = set()
    
    for key, val in progress.items():
        if not key.startswith(board_id + "_"):
            continue
        
        user_name = val.get("user", "")
        user_group = val.get("group", "")
        groups_set.add(user_group)
        
        # 조 필터
        if group and user_group != group:
            continue
        
        completed = val.get("completed", [])
        verified_at = val.get("verified_at", {})
        photos = val.get("photos", {})
        
        for mid in completed:
            mission = next((m for m in board["missions"] if m["id"] == mid), None)
            if not mission:
                continue
            
            v_time = verified_at.get(mid, "")
            
            # 날짜 필터
            if date_from and v_time and v_time[:10] < date_from:
                continue
            if date_to and v_time and v_time[:10] > date_to:
                continue
            
            records.append({
                "user": user_name,
                "group": user_group,
                "mission_id": mid,
                "title_ko": mission.get("title_ko", ""),
                "title_en": mission.get("title_en", ""),
                "category": mission.get("category", ""),
                "verified_at": v_time,
                "photo_url": photos.get(mid, ""),
                "bingo_lines": val.get("bingo_lines", 0),
                "total_completed": val.get("total_completed", 0)
            })
    
    # 최신순 정렬
    records.sort(key=lambda x: x["verified_at"], reverse=True)
    
    return {
        "records": records,
        "groups": sorted(groups_set),
        "board": {
            "title_ko": board.get("title_ko", ""),
            "title_en": board.get("title_en", ""),
            "month": board.get("month", "")
        }
    }


# ══════════════════════════════════════════════
# 유틸
# ══════════════════════════════════════════════

def _calculate_bingo_lines(completed: list, size: int) -> int:
    """완료된 미션으로 빙고 라인 수 계산"""
    if not completed:
        return 0
    
    # 미션 ID를 위치로 변환 (m0, m1, ... → 0, 1, ...)
    positions = set()
    for mid in completed:
        try:
            pos = int(mid.replace("m", ""))
            positions.add(pos)
        except (ValueError, AttributeError):
            continue
    
    lines = 0
    
    # 가로 체크
    for row in range(size):
        if all((row * size + col) in positions for col in range(size)):
            lines += 1
    
    # 세로 체크
    for col in range(size):
        if all((row * size + col) in positions for row in range(size)):
            lines += 1
    
    # 대각선 체크
    if all((i * size + i) in positions for i in range(size)):
        lines += 1
    if all((i * size + (size - 1 - i)) in positions for i in range(size)):
        lines += 1
    
    return lines


def _get_default_icon(category: str) -> str:
    """카테고리별 기본 아이콘"""
    icons = {
        "culture": "🎎",
        "food": "🍜",
        "place": "📍",
        "activity": "🎯",
        "social": "🤝",
        "seasonal": "🌸",
        "nightlife": "🌙",
        "shopping": "🛍️",
        "transport": "🚇",
        "photo": "📸"
    }
    return icons.get(category, "⭐")


# ══════════════════════════════════════════════
# 조별 멤버 랭킹 + 다른 사람 빙고판 보기
# ══════════════════════════════════════════════

@router.get("/group-members/{group_name}")
async def get_group_members_ranking(request: Request, group_name: str):
    """조 내 개인 랭킹"""
    user = require_login(request)

    board = _get_active_board()
    if not board:
        return {"members": [], "group": group_name}

    progress = _load_json(BINGO_PROGRESS_FILE)
    board_id = board["id"]
    max_lines = board["size"] * 2 + 2

    members = []
    for key, val in progress.items():
        if not key.startswith(board_id + "_"):
            continue
        name = val.get("user", key.split("_", 1)[1] if "_" in key else key)
        if name in ADMIN_EXCLUDED:
            continue
        if val.get("group", "") != group_name:
            continue
        bingo_lines = val.get("bingo_lines", 0)
        is_all = bingo_lines >= max_lines
        members.append({
            "name": name,
            "group": group_name,
            "bingo_lines": bingo_lines,
            "completed": val.get("total_completed", 0),
            "all_bingo": is_all,
            "all_bingo_at": val.get("all_bingo_at", "9999-12-31 23:59:59") if is_all else "9999-12-31 23:59:59",
        })

    members.sort(key=lambda x: (-x["bingo_lines"], x["all_bingo_at"], -x["completed"]))
    for i, m in enumerate(members):
        m["rank"] = i + 1

    return {
        "members": members,
        "group": group_name,
        "total_missions": len(board.get("missions", []))
    }


@router.get("/user-board/{username}")
async def get_user_board(request: Request, username: str):
    """다른 사람의 빙고판 보기 (관리자는 사진/인증시간 포함)"""
    user = require_login(request)

    board = _get_active_board()
    if not board:
        return {"board": None, "completed": [], "bingo_lines": 0}

    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{username}"
    user_progress = progress.get(user_key, {})

    completed = user_progress.get("completed", [])
    bingo_lines = _calculate_bingo_lines(completed, board["size"])
    total_completed = user_progress.get("total_completed", 0)
    max_lines = board["size"] * 2 + 2

    # 소셜 데이터 (좋아요/댓글)
    social = _load_json(BINGO_SOCIAL_FILE)
    board_social_key = f"{board['id']}_{username}"
    user_social = social.get(board_social_key, {"likes": [], "comments": []})

    # 관리자는 사진/인증시간도 확인 가능
    viewer_is_admin = _is_bingo_admin(user)
    photos = user_progress.get("photos", {}) if viewer_is_admin else {}
    verified_at = user_progress.get("verified_at", {}) if viewer_is_admin else {}

    return {
        "board": {
            "id": board["id"],
            "title_ko": board.get("title_ko", ""),
            "title_en": board.get("title_en", ""),
            "month": board.get("month", ""),
            "size": board["size"],
            "missions": board["missions"]
        },
        "username": username,
        "group": user_progress.get("group", ""),
        "completed": completed,
        "bingo_lines": bingo_lines,
        "total_completed": total_completed,
        "all_bingo": bingo_lines >= max_lines,
        "likes": user_social.get("likes", []),
        "like_count": len(user_social.get("likes", [])),
        "comments": user_social.get("comments", []),
        "my_name": user.name,
        "viewer_is_admin": viewer_is_admin,
        "photos": photos,
        "verified_at": verified_at
    }


# ══════════════════════════════════════════════
# 소셜: 좋아요 & 댓글
# ══════════════════════════════════════════════

class LikeRequest(BaseModel):
    target_user: str


class CommentRequest(BaseModel):
    target_user: str
    text: str


@router.post("/like")
async def toggle_like(request: Request, data: LikeRequest):
    """좋아요 토글"""
    user = require_login(request)

    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")

    social = _load_json(BINGO_SOCIAL_FILE)
    social_key = f"{board['id']}_{data.target_user}"

    if social_key not in social:
        social[social_key] = {"likes": [], "comments": []}

    likes = social[social_key]["likes"]
    if user.name in likes:
        likes.remove(user.name)
        liked = False
    else:
        likes.append(user.name)
        liked = True

    social[social_key]["likes"] = likes
    _save_json(BINGO_SOCIAL_FILE, social)

    return {"success": True, "liked": liked, "like_count": len(likes)}


@router.post("/comment")
async def add_comment(request: Request, data: CommentRequest):
    """댓글 작성"""
    user = require_login(request)

    if not data.text or not data.text.strip():
        return {"success": False, "message": "댓글 내용을 입력하세요."}

    if len(data.text) > 200:
        return {"success": False, "message": "댓글은 200자 이내로 작성해주세요."}

    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")

    social = _load_json(BINGO_SOCIAL_FILE)
    social_key = f"{board['id']}_{data.target_user}"

    if social_key not in social:
        social[social_key] = {"likes": [], "comments": []}

    comment = {
        "id": uuid.uuid4().hex[:8],
        "author": user.name,
        "text": data.text.strip(),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    social[social_key]["comments"].append(comment)
    _save_json(BINGO_SOCIAL_FILE, social)

    return {"success": True, "comment": comment}


class DeleteCommentRequest(BaseModel):
    target_user: str
    comment_id: str


@router.post("/delete-comment")
async def delete_comment(request: Request, data: DeleteCommentRequest):
    """댓글 삭제 (작성자 또는 운영진)"""
    user = require_login(request)

    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")

    social = _load_json(BINGO_SOCIAL_FILE)
    social_key = f"{board['id']}_{data.target_user}"

    if social_key not in social:
        return {"success": False}

    comments = social[social_key].get("comments", [])
    new_comments = []
    deleted = False
    for c in comments:
        if c["id"] == data.comment_id and (c["author"] == user.name or _is_staff(user)):
            deleted = True
        else:
            new_comments.append(c)

    social[social_key]["comments"] = new_comments
    _save_json(BINGO_SOCIAL_FILE, social)

    return {"success": deleted}


# ══════════════════════════════════════════════
# 상품 관리 (7조 빙고 1~5등 상품)
# ══════════════════════════════════════════════

@router.get("/prizes")
async def get_prizes(request: Request):
    """빙고 상품 정보 조회"""
    require_login(request)
    prizes_data = _load_json(BINGO_PRIZES_FILE)
    prizes = prizes_data.get("prizes", [
        {"rank": 1, "prize": ""},
        {"rank": 2, "prize": ""},
        {"rank": 3, "prize": ""},
        {"rank": 4, "prize": ""},
        {"rank": 5, "prize": ""},
    ])
    return {"prizes": prizes}


class PrizeUpdate(BaseModel):
    prizes: List[dict]  # [{"rank": 1, "prize": "..."}, ...]


@router.put("/prizes")
async def update_prizes(request: Request, body: PrizeUpdate):
    """빙고 상품 수정 (운영진 전용)"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진만 수정 가능합니다.")
    validated = []
    for p in body.prizes[:5]:
        rank = int(p.get("rank", 0))
        prize = str(p.get("prize", "")).strip()[:200]
        if 1 <= rank <= 5:
            validated.append({"rank": rank, "prize": prize})
    _save_json(BINGO_PRIZES_FILE, {"prizes": validated})
    return {"message": "상품 정보가 저장되었습니다."}


# ══════════════════════════════════════════════
# 관리자: 다른 유저 미션 인증/취소
# ══════════════════════════════════════════════

class AdminVerifyRequest(BaseModel):
    target_user: str
    mission_id: str
    photo_url: str = ""


@router.post("/admin-verify")
async def admin_verify_mission(request: Request, data: AdminVerifyRequest):
    """관리자가 다른 유저의 미션을 인증 처리"""
    user = require_login(request)
    if not _is_bingo_admin(user):
        raise HTTPException(status_code=403, detail="권한이 없습니다")

    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")

    mission = next((m for m in board["missions"] if m["id"] == data.mission_id), None)
    if not mission:
        raise HTTPException(status_code=404, detail="미션을 찾을 수 없습니다")

    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{data.target_user}"

    if user_key not in progress:
        progress[user_key] = {
            "user": data.target_user,
            "group": "",
            "completed": [],
            "bingo_lines": 0,
            "total_completed": 0,
            "verified_at": {},
            "photos": {}
        }

    user_progress = progress[user_key]

    if data.mission_id in user_progress.get("completed", []):
        return {"success": False, "message": "이미 인증된 미션입니다"}

    user_progress["completed"].append(data.mission_id)
    user_progress["total_completed"] = len(user_progress["completed"])

    if "verified_at" not in user_progress:
        user_progress["verified_at"] = {}
    user_progress["verified_at"][data.mission_id] = datetime.now().strftime("%Y-%m-%d %H:%M")

    if data.photo_url:
        if "photos" not in user_progress:
            user_progress["photos"] = {}
        user_progress["photos"][data.mission_id] = data.photo_url

    bingo_lines = _calculate_bingo_lines(user_progress["completed"], board["size"])
    user_progress["bingo_lines"] = bingo_lines

    max_lines = board["size"] * 2 + 2
    if bingo_lines >= max_lines and not user_progress.get("all_bingo_at"):
        user_progress["all_bingo_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    progress[user_key] = user_progress
    _save_json(BINGO_PROGRESS_FILE, progress)

    return {"success": True, "bingo_lines": bingo_lines}


@router.post("/admin-unverify")
async def admin_unverify_mission(request: Request, data: AdminVerifyRequest):
    """관리자가 다른 유저의 미션 인증을 취소"""
    user = require_login(request)
    if not _is_bingo_admin(user):
        raise HTTPException(status_code=403, detail="권한이 없습니다")

    board = _get_active_board()
    if not board:
        raise HTTPException(status_code=404, detail="활성 빙고판 없음")

    progress = _load_json(BINGO_PROGRESS_FILE)
    user_key = f"{board['id']}_{data.target_user}"

    if user_key not in progress:
        return {"success": False, "message": "해당 유저의 데이터가 없습니다"}

    user_progress = progress[user_key]
    if data.mission_id not in user_progress.get("completed", []):
        return {"success": False, "message": "인증되지 않은 미션입니다"}

    user_progress["completed"].remove(data.mission_id)
    user_progress["total_completed"] = len(user_progress["completed"])

    if "verified_at" in user_progress and data.mission_id in user_progress["verified_at"]:
        del user_progress["verified_at"][data.mission_id]
    if "photos" in user_progress and data.mission_id in user_progress["photos"]:
        del user_progress["photos"][data.mission_id]

    bingo_lines = _calculate_bingo_lines(user_progress["completed"], board["size"])
    user_progress["bingo_lines"] = bingo_lines

    max_lines = board["size"] * 2 + 2
    if bingo_lines < max_lines:
        user_progress.pop("all_bingo_at", None)

    progress[user_key] = user_progress
    _save_json(BINGO_PROGRESS_FILE, progress)

    return {"success": True, "bingo_lines": bingo_lines}


# ══════════════════════════════════════════════
# 미션 템플릿 (운영진 빙고판 생성 도우미)
# ══════════════════════════════════════════════

@router.get("/mission-templates")
async def get_mission_templates(request: Request):
    """계절별 미션 템플릿 제공"""
    user = require_login(request)
    if not _is_staff(user):
        raise HTTPException(status_code=403, detail="운영진 전용")
    
    templates = {
        "spring": [
            {"title_ko": "벚꽃 구경하기", "title_en": "See cherry blossoms", "category": "place", "icon": "🌸"},
            {"title_ko": "한강 피크닉", "title_en": "Han River picnic", "category": "activity", "icon": "🧺"},
            {"title_ko": "김밥 만들기", "title_en": "Make gimbap", "category": "food", "icon": "🍙"},
            {"title_ko": "봄 축제 참여", "title_en": "Attend spring festival", "category": "culture", "icon": "🎉"},
            {"title_ko": "경복궁 한복 사진", "title_en": "Hanbok photo at Gyeongbokgung", "category": "culture", "icon": "👘"},
            {"title_ko": "한국 친구와 셀카", "title_en": "Take a selfie with Korean friend", "category": "social", "icon": "🤳"},
            {"title_ko": "떡볶이 먹기", "title_en": "Eat tteokbokki", "category": "food", "icon": "🌶️"},
            {"title_ko": "PC방 가기", "title_en": "Visit PC Room (Gaming Cafe)", "category": "activity", "icon": "🎮"},
            {"title_ko": "노래방 가기", "title_en": "Go to Noraebang (Karaoke)", "category": "activity", "icon": "🎤"},
            {"title_ko": "한국어로 주문하기", "title_en": "Order food in Korean", "category": "culture", "icon": "🗣️"},
            {"title_ko": "불닭볶음면 먹기", "title_en": "Eat Buldak fire noodles", "category": "food", "icon": "🔥"},
            {"title_ko": "편의점 간식 추천하기", "title_en": "Share convenience store snack tips", "category": "food", "icon": "🏪"},
            {"title_ko": "한강에서 치맥", "title_en": "Chimaek at Han River", "category": "food", "icon": "🍗"},
            {"title_ko": "대학교 카페 다 가보기", "title_en": "Visit all campus cafes", "category": "place", "icon": "☕"},
            {"title_ko": "K-POP 노래 부르기", "title_en": "Sing a K-POP song", "category": "culture", "icon": "🎵"},
            {"title_ko": "한국 전통 차 마시기", "title_en": "Drink Korean traditional tea", "category": "food", "icon": "🍵"},
            {"title_ko": "포토부스 찍기", "title_en": "Take photo booth pics", "category": "activity", "icon": "📸"},
            {"title_ko": "지하철 타기", "title_en": "Take the subway", "category": "transport", "icon": "🚇"},
            {"title_ko": "한국 드라마 1편 보기", "title_en": "Watch 1 episode of K-Drama", "category": "culture", "icon": "📺"},
            {"title_ko": "버디에게 한국어 배우기", "title_en": "Learn Korean from your buddy", "category": "social", "icon": "📚"},
            {"title_ko": "K-Beauty 제품 써보기", "title_en": "Try K-Beauty product", "category": "shopping", "icon": "💄"},
            {"title_ko": "전통시장 가기", "title_en": "Visit traditional market", "category": "place", "icon": "🏮"},
            {"title_ko": "남산타워 가기", "title_en": "Visit Namsan Tower", "category": "place", "icon": "🗼"},
            {"title_ko": "한국 영화 보기", "title_en": "Watch Korean movie", "category": "culture", "icon": "🎬"},
            {"title_ko": "삼겹살 구워먹기", "title_en": "Grill samgyeopsal", "category": "food", "icon": "🥩"},
        ],
        "summer": [
            {"title_ko": "한강 수영장 가기", "title_en": "Go to Han River pool", "category": "activity", "icon": "🏊"},
            {"title_ko": "빙수 먹기", "title_en": "Eat bingsu (shaved ice)", "category": "food", "icon": "🍧"},
            {"title_ko": "바다 여행", "title_en": "Beach trip", "category": "place", "icon": "🏖️"},
            {"title_ko": "제주도 여행", "title_en": "Visit Jeju Island", "category": "place", "icon": "🏝️"},
            {"title_ko": "야시장 가기", "title_en": "Visit night market", "category": "place", "icon": "🌙"},
            {"title_ko": "수박 먹기", "title_en": "Eat watermelon", "category": "food", "icon": "🍉"},
            {"title_ko": "워터파크 가기", "title_en": "Visit waterpark", "category": "activity", "icon": "💦"},
            {"title_ko": "한강 치맥", "title_en": "Chimaek at Han River", "category": "food", "icon": "🍗"},
            {"title_ko": "여름 페스티벌 참여", "title_en": "Attend summer festival", "category": "culture", "icon": "🎪"},
            {"title_ko": "아이스 아메리카노 마시기", "title_en": "Drink iced Americano", "category": "food", "icon": "☕"},
            {"title_ko": "K-POP 노래 부르기", "title_en": "Sing a K-POP song", "category": "culture", "icon": "🎵"},
            {"title_ko": "노래방 가기", "title_en": "Go to Noraebang", "category": "activity", "icon": "🎤"},
            {"title_ko": "PC방 가기", "title_en": "Visit PC Room", "category": "activity", "icon": "🎮"},
            {"title_ko": "포토부스 찍기", "title_en": "Take photo booth pics", "category": "activity", "icon": "📸"},
            {"title_ko": "한강 자전거 타기", "title_en": "Bike ride at Han River", "category": "activity", "icon": "🚲"},
            {"title_ko": "삼겹살 구워먹기", "title_en": "Grill samgyeopsal", "category": "food", "icon": "🥩"},
            {"title_ko": "한국 친구와 셀카", "title_en": "Selfie with Korean friend", "category": "social", "icon": "🤳"},
            {"title_ko": "편의점 간식 탐방", "title_en": "Convenience store snack tour", "category": "food", "icon": "🏪"},
            {"title_ko": "한복 체험하기", "title_en": "Try wearing Hanbok", "category": "culture", "icon": "👘"},
            {"title_ko": "떡볶이 먹기", "title_en": "Eat tteokbokki", "category": "food", "icon": "🌶️"},
            {"title_ko": "버디와 요리하기", "title_en": "Cook with your buddy", "category": "social", "icon": "🍳"},
            {"title_ko": "한국어로 주문하기", "title_en": "Order food in Korean", "category": "culture", "icon": "🗣️"},
            {"title_ko": "남산타워 가기", "title_en": "Visit Namsan Tower", "category": "place", "icon": "🗼"},
            {"title_ko": "전통시장 가기", "title_en": "Visit traditional market", "category": "place", "icon": "🏮"},
            {"title_ko": "한국 드라마 1편 보기", "title_en": "Watch 1 K-Drama episode", "category": "culture", "icon": "📺"},
        ],
        "fall": [
            {"title_ko": "단풍 구경하기", "title_en": "See autumn leaves", "category": "place", "icon": "🍂"},
            {"title_ko": "고궁 방문", "title_en": "Visit a palace", "category": "place", "icon": "🏯"},
            {"title_ko": "붕어빵 먹기", "title_en": "Eat bungeoppang (fish bread)", "category": "food", "icon": "🐟"},
            {"title_ko": "한복 입고 사진 찍기", "title_en": "Photo in Hanbok", "category": "culture", "icon": "👘"},
            {"title_ko": "가을 축제 참여", "title_en": "Attend fall festival", "category": "culture", "icon": "🎃"},
            {"title_ko": "떡볶이 먹기", "title_en": "Eat tteokbokki", "category": "food", "icon": "🌶️"},
            {"title_ko": "PC방 가기", "title_en": "Visit PC Room", "category": "activity", "icon": "🎮"},
            {"title_ko": "노래방 가기", "title_en": "Go to Noraebang", "category": "activity", "icon": "🎤"},
            {"title_ko": "삼겹살 구워먹기", "title_en": "Grill samgyeopsal", "category": "food", "icon": "🥩"},
            {"title_ko": "포토부스 찍기", "title_en": "Take photo booth pics", "category": "activity", "icon": "📸"},
            {"title_ko": "한국어로 주문하기", "title_en": "Order food in Korean", "category": "culture", "icon": "🗣️"},
            {"title_ko": "한강에서 치맥", "title_en": "Chimaek at Han River", "category": "food", "icon": "🍗"},
            {"title_ko": "K-POP 노래 부르기", "title_en": "Sing a K-POP song", "category": "culture", "icon": "🎵"},
            {"title_ko": "한국 친구와 셀카", "title_en": "Selfie with Korean friend", "category": "social", "icon": "🤳"},
            {"title_ko": "전통시장 가기", "title_en": "Visit traditional market", "category": "place", "icon": "🏮"},
            {"title_ko": "남산타워 가기", "title_en": "Visit Namsan Tower", "category": "place", "icon": "🗼"},
            {"title_ko": "한국 드라마 1편 보기", "title_en": "Watch 1 K-Drama episode", "category": "culture", "icon": "📺"},
            {"title_ko": "불닭볶음면 먹기", "title_en": "Eat Buldak fire noodles", "category": "food", "icon": "🔥"},
            {"title_ko": "편의점 간식 탐방", "title_en": "Convenience store snack tour", "category": "food", "icon": "🏪"},
            {"title_ko": "한복 체험하기", "title_en": "Try wearing Hanbok", "category": "culture", "icon": "👘"},
            {"title_ko": "버디에게 한국어 배우기", "title_en": "Learn Korean from buddy", "category": "social", "icon": "📚"},
            {"title_ko": "K-Beauty 제품 써보기", "title_en": "Try K-Beauty product", "category": "shopping", "icon": "💄"},
            {"title_ko": "한국 영화 보기", "title_en": "Watch Korean movie", "category": "culture", "icon": "🎬"},
            {"title_ko": "경복궁 방문", "title_en": "Visit Gyeongbokgung", "category": "place", "icon": "🏛️"},
            {"title_ko": "호떡 먹기", "title_en": "Eat hotteok (sweet pancake)", "category": "food", "icon": "🥞"},
        ],
        "winter": [
            {"title_ko": "스키/보드 타기", "title_en": "Go skiing/snowboarding", "category": "activity", "icon": "⛷️"},
            {"title_ko": "호떡 먹기", "title_en": "Eat hotteok", "category": "food", "icon": "🥞"},
            {"title_ko": "크리스마스 마켓 가기", "title_en": "Visit Christmas market", "category": "place", "icon": "🎄"},
            {"title_ko": "붕어빵 먹기", "title_en": "Eat bungeoppang", "category": "food", "icon": "🐟"},
            {"title_ko": "찜질방 가기", "title_en": "Visit jjimjilbang (sauna)", "category": "activity", "icon": "♨️"},
            {"title_ko": "떡국 먹기", "title_en": "Eat tteokguk (rice cake soup)", "category": "food", "icon": "🍲"},
            {"title_ko": "눈사람 만들기", "title_en": "Build a snowman", "category": "activity", "icon": "⛄"},
            {"title_ko": "인스타 감성 카페 가기", "title_en": "Visit aesthetic cafe", "category": "place", "icon": "📸"},
            {"title_ko": "한복 입고 사진 찍기", "title_en": "Photo in Hanbok", "category": "culture", "icon": "👘"},
            {"title_ko": "PC방 가기", "title_en": "Visit PC Room", "category": "activity", "icon": "🎮"},
            {"title_ko": "노래방 가기", "title_en": "Go to Noraebang", "category": "activity", "icon": "🎤"},
            {"title_ko": "삼겹살 구워먹기", "title_en": "Grill samgyeopsal", "category": "food", "icon": "🥩"},
            {"title_ko": "포토부스 찍기", "title_en": "Take photo booth pics", "category": "activity", "icon": "📸"},
            {"title_ko": "한국어로 주문하기", "title_en": "Order food in Korean", "category": "culture", "icon": "🗣️"},
            {"title_ko": "K-POP 노래 부르기", "title_en": "Sing a K-POP song", "category": "culture", "icon": "🎵"},
            {"title_ko": "한국 친구와 셀카", "title_en": "Selfie with Korean friend", "category": "social", "icon": "🤳"},
            {"title_ko": "전통시장 가기", "title_en": "Visit traditional market", "category": "place", "icon": "🏮"},
            {"title_ko": "남산타워 가기", "title_en": "Visit Namsan Tower", "category": "place", "icon": "🗼"},
            {"title_ko": "한국 드라마 1편 보기", "title_en": "Watch 1 K-Drama episode", "category": "culture", "icon": "📺"},
            {"title_ko": "불닭볶음면 먹기", "title_en": "Eat Buldak fire noodles", "category": "food", "icon": "🔥"},
            {"title_ko": "편의점 간식 탐방", "title_en": "Convenience store snack tour", "category": "food", "icon": "🏪"},
            {"title_ko": "핫초코 마시기", "title_en": "Drink hot chocolate", "category": "food", "icon": "☕"},
            {"title_ko": "한국 영화 보기", "title_en": "Watch Korean movie", "category": "culture", "icon": "🎬"},
            {"title_ko": "경복궁 방문", "title_en": "Visit Gyeongbokgung", "category": "place", "icon": "🏛️"},
            {"title_ko": "K-Beauty 제품 써보기", "title_en": "Try K-Beauty product", "category": "shopping", "icon": "💄"},
        ]
    }
    
    return {"templates": templates}
