"""
Korean Quiz API - 한국어 퀴즈 점수 저장 & 랭킹 (개인 + 조별)
CSV 기반 저장 (기존 데이터베이스 패턴 유지)
난이도별 점수: Lv1 x1, Lv2 x2, Lv3 x3, Lv4 x4, Lv5 x5
"""
import os
import json
import re
import pandas as pd
from datetime import datetime, date
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.auth.dependencies import get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/korean-quiz", tags=["korean-quiz"])

# CSV 파일 경로
QUIZ_SCORES_FILE = DATA_DIR / "korean_quiz_scores.csv"
QUIZ_SCORES_COLUMNS = ["user", "group", "level", "score", "total", "xp", "created_at"]

# Slang JSON 파일 경로
SLANG_FILE = DATA_DIR / "korean_slang.json"

# Daily attempt limit per difficulty
DAILY_ATTEMPT_LIMIT = 3

# 데이터 조회 권한 — 유한음만 전체 랭킹 조회 가능
RANKING_ADMIN_USERS = ["유한음"]


def _init_quiz_scores():
    """퀴즈 점수 CSV 초기화"""
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(QUIZ_SCORES_FILE):
        pd.DataFrame(columns=QUIZ_SCORES_COLUMNS).to_csv(QUIZ_SCORES_FILE, index=False)


def _load_scores() -> pd.DataFrame:
    """점수 CSV 로드"""
    _init_quiz_scores()
    try:
        df = pd.read_csv(QUIZ_SCORES_FILE)
        for col in QUIZ_SCORES_COLUMNS:
            if col not in df.columns:
                df[col] = ""
        return df
    except Exception:
        return pd.DataFrame(columns=QUIZ_SCORES_COLUMNS)


def _save_scores(df: pd.DataFrame):
    """점수 CSV 저장"""
    df.to_csv(QUIZ_SCORES_FILE, index=False)


class QuizScoreRequest(BaseModel):
    level: str
    score: int
    total: int
    xp: int


def _has_emoji(text: str) -> bool:
    """Check if text contains emoji characters"""
    emoji_pattern = re.compile(
        "[\U0001F600-\U0001F64F"  # emoticons
        "\U0001F300-\U0001F5FF"  # symbols & pictographs
        "\U0001F680-\U0001F6FF"  # transport & map
        "\U0001F1E0-\U0001F1FF"  # flags
        "\U00002702-\U000027B0"
        "\U000024C2-\U0001F251"
        "\U0001f926-\U0001f937"
        "\U00010000-\U0010ffff"
        "\u2640-\u2642"
        "\u2600-\u26FF"
        "\u2700-\u27BF"
        "\u200d"
        "\ufe0f"
        "]+", flags=re.UNICODE)
    return bool(emoji_pattern.search(text))


def _load_slang() -> list:
    """Load custom slang from JSON file"""
    if not os.path.exists(SLANG_FILE):
        return []
    try:
        with open(SLANG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_slang(data: list):
    """Save slang to JSON file"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SLANG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


class SlangRequest(BaseModel):
    word: str
    meaning: str
    category: str
    pronunciation: str
    detail: str
    example_ko: str
    example_en: str


@router.get("/slang")
async def get_slang(request: Request):
    """Get all custom slang entries"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    return {"slang": _load_slang()}


@router.post("/slang")
async def add_slang(req: SlangRequest, request: Request):
    """Add a new slang entry (anyone can add, no emojis allowed)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    # Check for emoji in all fields
    all_text = f"{req.word} {req.meaning} {req.detail} {req.example_ko} {req.example_en} {req.pronunciation}"
    if _has_emoji(all_text):
        raise HTTPException(status_code=400, detail="Emojis are not allowed")

    slang_list = _load_slang()
    new_entry = {
        "id": str(int(datetime.now().timestamp() * 1000)),
        "word": req.word.strip(),
        "meaning": req.meaning.strip(),
        "category": req.category.strip(),
        "pronunciation": req.pronunciation.strip(),
        "detail": req.detail.strip(),
        "example_ko": req.example_ko.strip(),
        "example_en": req.example_en.strip(),
        "added_by": user.name,
        "added_at": datetime.now().isoformat()
    }
    slang_list.append(new_entry)
    _save_slang(slang_list)
    return {"ok": True, "slang": new_entry}


@router.put("/slang/{slang_id}")
async def update_slang(slang_id: str, req: SlangRequest, request: Request):
    """Update a slang entry (anyone can edit)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    all_text = f"{req.word} {req.meaning} {req.detail} {req.example_ko} {req.example_en} {req.pronunciation}"
    if _has_emoji(all_text):
        raise HTTPException(status_code=400, detail="Emojis are not allowed")

    slang_list = _load_slang()
    found = False
    for s in slang_list:
        if s.get("id") == slang_id:
            s["word"] = req.word.strip()
            s["meaning"] = req.meaning.strip()
            s["category"] = req.category.strip()
            s["pronunciation"] = req.pronunciation.strip()
            s["detail"] = req.detail.strip()
            s["example_ko"] = req.example_ko.strip()
            s["example_en"] = req.example_en.strip()
            s["edited_by"] = user.name
            s["edited_at"] = datetime.now().isoformat()
            found = True
            break

    if not found:
        raise HTTPException(status_code=404, detail="Slang not found")

    _save_slang(slang_list)
    return {"ok": True}


@router.delete("/slang/{slang_id}")
async def delete_slang(slang_id: str, request: Request):
    """Delete a slang entry (anyone can delete)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    slang_list = _load_slang()
    new_list = [s for s in slang_list if s.get("id") != slang_id]

    if len(new_list) == len(slang_list):
        raise HTTPException(status_code=404, detail="Slang not found")

    _save_slang(new_list)
    return {"ok": True}


@router.get("/attempts")
async def get_daily_attempts(request: Request):
    """Get remaining attempts for each level today"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    if not user.is_buddy:
        # Non-buddy can play unlimited in practice mode
        return {"attempts": {}, "practice": True}

    df = _load_scores()
    today_str = date.today().isoformat()

    attempts = {}
    for level in ["hangul", "greetings", "slang", "proverbs", "advanced"]:
        if df.empty:
            attempts[level] = {"used": 0, "remaining": DAILY_ATTEMPT_LIMIT}
        else:
            today_level = df[
                (df["user"] == user.name) &
                (df["level"] == level) &
                (df["created_at"].astype(str).str.startswith(today_str))
            ]
            used = len(today_level)
            attempts[level] = {"used": used, "remaining": max(0, DAILY_ATTEMPT_LIMIT - used)}

    return {"attempts": attempts, "limit": DAILY_ATTEMPT_LIMIT}


@router.post("/score")
async def save_quiz_score(req: QuizScoreRequest, request: Request):
    """퀴즈 점수 저장 (버디만 랭킹에 반영)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    # Non-buddy users can play quiz but scores are not saved
    if not user.is_buddy:
        return {"ok": True, "total_xp": 0, "practice": True}

    df = _load_scores()

    # Check daily attempt limit
    today_str = date.today().isoformat()
    today_level = df[
        (df["user"] == user.name) &
        (df["level"] == req.level) &
        (df["created_at"].astype(str).str.startswith(today_str))
    ]
    if len(today_level) >= DAILY_ATTEMPT_LIMIT:
        return {"ok": False, "error": f"Daily limit reached ({DAILY_ATTEMPT_LIMIT} attempts per difficulty per day)", "limit_reached": True}

    new_row = pd.DataFrame([{
        "user": user.name,
        "group": user.group,
        "level": req.level,
        "score": req.score,
        "total": req.total,
        "xp": req.xp,
        "created_at": datetime.now().isoformat()
    }])
    df = pd.concat([df, new_row], ignore_index=True)
    _save_scores(df)

    # 총 XP 계산
    user_scores = df[df["user"] == user.name]
    total_xp = int(user_scores["xp"].sum()) if not user_scores.empty else 0

    return {"ok": True, "total_xp": total_xp}


@router.get("/ranking")
async def get_ranking(request: Request):
    """전체 개인 랭킹 조회 — 전체 공개"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    df = _load_scores()

    if df.empty:
        return {"rankings": [], "my_xp": 0, "my_rank": 0}

    # 사용자별 총 XP 집계
    grouped = df.groupby(["user", "group"]).agg({"xp": "sum"}).reset_index()
    grouped = grouped.sort_values("xp", ascending=False).reset_index(drop=True)

    rankings = []
    my_xp = 0
    my_rank = 0

    for i, row in grouped.iterrows():
        entry = {
            "name": row["user"],
            "group": row["group"],
            "xp": int(row["xp"])
        }
        rankings.append(entry)
        if row["user"] == user.name:
            my_xp = int(row["xp"])
            my_rank = i + 1

    if my_rank == 0 and user.name:
        my_rank = len(rankings) + 1

    return {
        "rankings": rankings[:50],
        "my_xp": my_xp,
        "my_rank": my_rank
    }


@router.get("/group-ranking")
async def get_group_ranking(request: Request):
    """조별 종합 랭킹 조회 — 전체 공개"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")

    df = _load_scores()

    if df.empty:
        return {"groups": [], "group_members": []}

    # 조별 종합 포인트
    group_stats = df.groupby("group").agg(
        total_pts=("xp", "sum"),
        member_count=("user", "nunique"),
        quiz_count=("xp", "count"),
    ).reset_index()
    group_stats = group_stats.sort_values("total_pts", ascending=False).reset_index(drop=True)
    group_stats["total_pts"] = group_stats["total_pts"].astype(int)
    group_stats["member_count"] = group_stats["member_count"].astype(int)
    group_stats["quiz_count"] = group_stats["quiz_count"].astype(int)

    groups = []
    for _, row in group_stats.iterrows():
        groups.append({
            "group": row["group"],
            "total_pts": row["total_pts"],
            "member_count": row["member_count"],
            "quiz_count": row["quiz_count"],
        })

    # 내 그룹의 멤버 개별 점수
    group_members = []
    if user.group:
        my_group_df = df[df["group"] == user.group]
        if not my_group_df.empty:
            member_stats = my_group_df.groupby("user").agg(pts=("xp", "sum")).reset_index()
            member_stats = member_stats.sort_values("pts", ascending=False).reset_index(drop=True)
            for _, row in member_stats.iterrows():
                group_members.append({
                    "name": row["user"],
                    "pts": int(row["pts"]),
                })

    return {
        "groups": groups,
        "group_members": group_members,
    }
