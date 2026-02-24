"""
미니게임 API v2
- 농구 점수 저장/랭킹 (연속 골 + 총 골)
- 공 스킨 선택 저장
- 관리자(유한음) 전체 데이터 조회
- CSV 기반 저장 (기존 데이터베이스 패턴 유지)
"""
import os
import json
import pandas as pd
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from app.auth.dependencies import get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/games", tags=["games"])

# ── CSV 파일 경로 ──
GAME_SCORES_FILE = DATA_DIR / "game_scores.csv"
GAME_SCORES_COLUMNS = ["user", "group", "score", "total_goals", "games_played", "selected_ball", "created_at"]

SUPER_USERS = ["유한음", "박효빈"]


def _init_game_scores():
    """게임 점수 CSV 초기화 — 누락 컬럼 자동 추가"""
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(GAME_SCORES_FILE):
        pd.DataFrame(columns=GAME_SCORES_COLUMNS).to_csv(GAME_SCORES_FILE, index=False)
    else:
        # 기존 파일에 새 컬럼이 없으면 추가
        try:
            df = pd.read_csv(GAME_SCORES_FILE)
            changed = False
            for col in GAME_SCORES_COLUMNS:
                if col not in df.columns:
                    if col in ("total_goals", "games_played"):
                        df[col] = 0
                    elif col == "selected_ball":
                        df[col] = "basketball"
                    else:
                        df[col] = ""
                    changed = True
            if changed:
                df.to_csv(GAME_SCORES_FILE, index=False)
        except Exception:
            pass


def _load_scores() -> pd.DataFrame:
    _init_game_scores()
    try:
        df = pd.read_csv(GAME_SCORES_FILE)
        for col in GAME_SCORES_COLUMNS:
            if col not in df.columns:
                if col in ("total_goals", "games_played"):
                    df[col] = 0
                elif col == "selected_ball":
                    df[col] = "basketball"
                else:
                    df[col] = ""
        return df
    except Exception:
        return pd.DataFrame(columns=GAME_SCORES_COLUMNS)


def _save_scores(df: pd.DataFrame):
    df.to_csv(GAME_SCORES_FILE, index=False)


class ScoreSubmit(BaseModel):
    score: int
    total_goals_this_game: int = 0  # 이번 게임에서 넣은 총 골 수


class BallSelect(BaseModel):
    ball: str


@router.post("/score")
async def submit_score(request: Request, data: ScoreSubmit):
    """농구 게임 점수 제출 — 최고 연속 기록 갱신 + 총 골 누적"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_scores()
    name = user.name
    group = user.group

    # total_goals_this_game: 피버 보너스 포함된 총 점수가 아닌 실제 골 수
    goals_earned = data.total_goals_this_game if data.total_goals_this_game > 0 else data.score

    existing = df[df["user"] == name]

    if len(existing) > 0:
        idx = existing.index[0]
        best = int(pd.to_numeric(existing["score"], errors="coerce").fillna(0).max())
        prev_total = int(pd.to_numeric(df.loc[idx, "total_goals"], errors="coerce") if pd.notna(df.loc[idx, "total_goals"]) else 0)
        prev_games = int(pd.to_numeric(df.loc[idx, "games_played"], errors="coerce") if pd.notna(df.loc[idx, "games_played"]) else 0)

        # 총 골 + 게임 수 누적
        df.loc[idx, "total_goals"] = prev_total + goals_earned
        df.loc[idx, "games_played"] = prev_games + 1
        df.loc[idx, "group"] = group

        if data.score > best:
            df.loc[idx, "score"] = data.score
            df.loc[idx, "created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _save_scores(df)
            return {
                "updated": True, "score": data.score, "previous_best": best,
                "total_goals": prev_total + goals_earned,
                "games_played": prev_games + 1
            }
        else:
            _save_scores(df)
            return {
                "updated": False, "score": data.score, "previous_best": best,
                "total_goals": prev_total + goals_earned,
                "games_played": prev_games + 1
            }
    else:
        new_row = pd.DataFrame([{
            "user": name,
            "group": group,
            "score": data.score,
            "total_goals": goals_earned,
            "games_played": 1,
            "selected_ball": "basketball",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        _save_scores(df)
        return {
            "updated": True, "score": data.score, "previous_best": 0,
            "total_goals": goals_earned,
            "games_played": 1
        }


@router.post("/select-ball")
async def select_ball(request: Request, data: BallSelect):
    """공 스킨 선택 저장"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_scores()
    existing = df[df["user"] == user.name]

    if len(existing) > 0:
        idx = existing.index[0]
        df.loc[idx, "selected_ball"] = data.ball
    else:
        new_row = pd.DataFrame([{
            "user": user.name, "group": user.group,
            "score": 0, "total_goals": 0, "games_played": 0,
            "selected_ball": data.ball,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }])
        df = pd.concat([df, new_row], ignore_index=True)

    _save_scores(df)
    return {"ok": True, "ball": data.ball}


@router.get("/ranking")
async def get_ranking(request: Request):
    """농구 게임 랭킹 — 연속 골 Top10 + 총 골 Top10 + 내 정보"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_scores()
    if df.empty:
        return {
            "ranking": [], "total_ranking": [],
            "my_rank": None, "my_score": 0,
            "my_total_goals": 0, "my_total_rank": None,
            "my_games_played": 0,
            "my_selected_ball": "basketball",
            "above_me": None
        }

    df["score"] = pd.to_numeric(df["score"], errors="coerce").fillna(0).astype(int)
    df["total_goals"] = pd.to_numeric(df["total_goals"], errors="coerce").fillna(0).astype(int)
    df["games_played"] = pd.to_numeric(df["games_played"], errors="coerce").fillna(0).astype(int)

    # ── 연속 골 랭킹 ──
    all_best = df.sort_values("score", ascending=False).drop_duplicates("user").reset_index(drop=True)
    streak_top10 = all_best.head(10)
    ranking = []
    for i, row in streak_top10.iterrows():
        ranking.append({
            "rank": i + 1, "name": row["user"],
            "group": row.get("group", ""), "score": int(row["score"])
        })

    # ── 총 골 랭킹 ──
    all_total = df.sort_values("total_goals", ascending=False).drop_duplicates("user").reset_index(drop=True)
    total_top10 = all_total.head(10)
    total_ranking = []
    for i, row in total_top10.iterrows():
        total_ranking.append({
            "rank": i + 1, "name": row["user"],
            "group": row.get("group", ""),
            "total_goals": int(row["total_goals"]),
            "games_played": int(row["games_played"])
        })

    # ── 내 정보 ──
    my_records = df[df["user"] == user.name]
    my_score = int(my_records["score"].max()) if len(my_records) > 0 else 0
    my_total_goals = int(my_records["total_goals"].max()) if len(my_records) > 0 else 0
    my_games = int(my_records["games_played"].max()) if len(my_records) > 0 else 0
    my_ball = str(my_records.iloc[0]["selected_ball"]) if len(my_records) > 0 and pd.notna(my_records.iloc[0]["selected_ball"]) else "basketball"

    my_rank = None
    above_me = None
    for i, row in all_best.iterrows():
        if row["user"] == user.name:
            my_rank = i + 1
            if i > 0:
                above_row = all_best.iloc[i - 1]
                above_me = {
                    "name": above_row["user"],
                    "score": int(above_row["score"]),
                    "gap": int(above_row["score"]) - my_score
                }
            break

    my_total_rank = None
    for i, row in all_total.iterrows():
        if row["user"] == user.name:
            my_total_rank = i + 1
            break

    return {
        "ranking": ranking,
        "total_ranking": total_ranking,
        "my_rank": my_rank,
        "my_score": my_score,
        "my_total_goals": my_total_goals,
        "my_total_rank": my_total_rank,
        "my_games_played": my_games,
        "my_selected_ball": my_ball,
        "above_me": above_me
    }


@router.get("/admin-data")
async def get_admin_data(request: Request):
    """관리자 전용 — 전체 유저 게임 데이터 (유한음/박효빈만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if user.name not in SUPER_USERS and not user.is_admin:
        raise HTTPException(status_code=403, detail="관리자 전용")

    df = _load_scores()
    if df.empty:
        return {"users": [], "total_users": 0, "total_games": 0, "total_all_goals": 0}

    df["score"] = pd.to_numeric(df["score"], errors="coerce").fillna(0).astype(int)
    df["total_goals"] = pd.to_numeric(df["total_goals"], errors="coerce").fillna(0).astype(int)
    df["games_played"] = pd.to_numeric(df["games_played"], errors="coerce").fillna(0).astype(int)

    users = []
    for _, row in df.iterrows():
        users.append({
            "name": row["user"],
            "group": row.get("group", ""),
            "best_streak": int(row["score"]),
            "total_goals": int(row["total_goals"]),
            "games_played": int(row["games_played"]),
            "selected_ball": str(row.get("selected_ball", "basketball")),
            "last_played": row.get("created_at", "")
        })

    users.sort(key=lambda x: x["total_goals"], reverse=True)

    return {
        "users": users,
        "total_users": len(users),
        "total_games": sum(u["games_played"] for u in users),
        "total_all_goals": sum(u["total_goals"] for u in users)
    }


# ═══════════════════════════════════════════════════════
# 무한의 계단 (Tower Climbing) API
# ═══════════════════════════════════════════════════════

TOWER_SCORES_FILE = DATA_DIR / "tower_scores.csv"
TOWER_SCORES_COLUMNS = ["user", "group", "best", "best_floor", "games_played", "cleared", "created_at"]


def _init_tower_scores():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(TOWER_SCORES_FILE):
        pd.DataFrame(columns=TOWER_SCORES_COLUMNS).to_csv(TOWER_SCORES_FILE, index=False)
    else:
        try:
            df = pd.read_csv(TOWER_SCORES_FILE)
            changed = False
            for col in TOWER_SCORES_COLUMNS:
                if col not in df.columns:
                    if col in ("best", "games_played"):
                        df[col] = 0
                    elif col == "cleared":
                        df[col] = False
                    else:
                        df[col] = ""
                    changed = True
            if changed:
                df.to_csv(TOWER_SCORES_FILE, index=False)
        except Exception:
            pass


def _load_tower() -> pd.DataFrame:
    _init_tower_scores()
    try:
        df = pd.read_csv(TOWER_SCORES_FILE)
        for col in TOWER_SCORES_COLUMNS:
            if col not in df.columns:
                if col in ("best", "games_played"):
                    df[col] = 0
                elif col == "cleared":
                    df[col] = False
                else:
                    df[col] = ""
        return df
    except Exception:
        return pd.DataFrame(columns=TOWER_SCORES_COLUMNS)


def _save_tower(df: pd.DataFrame):
    df.to_csv(TOWER_SCORES_FILE, index=False)


class TowerScoreSubmit(BaseModel):
    steps: int
    floor: str = "B2"
    cleared: bool = False


@router.post("/tower/score")
async def submit_tower_score(request: Request, data: TowerScoreSubmit):
    """무한의 계단 점수 제출"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_tower()
    name = user.name
    group = user.group

    existing = df[df["user"] == name]

    if len(existing) > 0:
        idx = existing.index[0]
        prev_best = int(pd.to_numeric(df.loc[idx, "best"], errors="coerce") if pd.notna(df.loc[idx, "best"]) else 0)
        prev_games = int(pd.to_numeric(df.loc[idx, "games_played"], errors="coerce") if pd.notna(df.loc[idx, "games_played"]) else 0)

        df.loc[idx, "games_played"] = prev_games + 1
        df.loc[idx, "group"] = group

        if data.steps > prev_best:
            df.loc[idx, "best"] = data.steps
            df.loc[idx, "best_floor"] = data.floor
            df.loc[idx, "cleared"] = data.cleared
            df.loc[idx, "created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        _save_tower(df)
        return {"updated": data.steps > prev_best, "best": max(data.steps, prev_best), "games_played": prev_games + 1}
    else:
        new_row = pd.DataFrame([{
            "user": name, "group": group,
            "best": data.steps, "best_floor": data.floor,
            "games_played": 1, "cleared": data.cleared,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        _save_tower(df)
        return {"updated": True, "best": data.steps, "games_played": 1}


@router.get("/tower/my-record")
async def tower_my_record(request: Request):
    """무한의 계단 내 기록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_tower()
    my = df[df["user"] == user.name]
    if len(my) == 0:
        return {"best": 0, "best_floor": "B2", "games_played": 0, "cleared": False}

    row = my.iloc[0]
    return {
        "best": int(pd.to_numeric(row["best"], errors="coerce") if pd.notna(row["best"]) else 0),
        "best_floor": str(row.get("best_floor", "B2")),
        "games_played": int(pd.to_numeric(row["games_played"], errors="coerce") if pd.notna(row["games_played"]) else 0),
        "cleared": bool(row.get("cleared", False))
    }


@router.get("/tower/ranking")
async def tower_ranking(request: Request):
    """무한의 계단 랭킹 Top10"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _load_tower()
    if df.empty:
        return {"ranking": []}

    df["best"] = pd.to_numeric(df["best"], errors="coerce").fillna(0).astype(int)
    top = df.sort_values("best", ascending=False).drop_duplicates("user").head(10).reset_index(drop=True)

    ranking = []
    for i, row in top.iterrows():
        ranking.append({
            "rank": i + 1,
            "user": row["user"],
            "group": row.get("group", ""),
            "best": int(row["best"]),
            "best_floor": str(row.get("best_floor", "B2")),
            "cleared": bool(row.get("cleared", False))
        })

    return {"ranking": ranking}

