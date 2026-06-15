"""
미니게임 API v3
- 농구 점수 저장 + 공 스킨 선택
- 무한의 계단 점수 저장
- 관리자(유한음) 전체 데이터 조회
- In-memory 캐싱 (1000명 대비 성능 최적화)
- 관리자(유한음) 점수 제외
- 랭킹 비공개
- CSV 기반 저장 + 원자적 쓰기
"""
import os
import tempfile
import threading
import pandas as pd
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from app.auth.dependencies import get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/games", tags=["games"])

# ── 설정 ──
GAME_SCORES_FILE = DATA_DIR / "game_scores.csv"
GAME_SCORES_COLUMNS = ["user", "group", "score", "total_goals", "games_played", "selected_ball", "created_at"]

TOWER_SCORES_FILE = DATA_DIR / "tower_scores.csv"
TOWER_SCORES_COLUMNS = ["user", "group", "best", "best_floor", "games_played", "cleared", "map_id", "created_at"]

SUPER_USERS = ["유한음", "박효빈"]
ADMIN_EXCLUDED = []  # 데이터 수집에서 제외할 관리자 (유한음 포함하도록 변경)


# ══════════════════════════════════════════════════════════════
# In-memory Cache — CSV를 매 요청마다 읽지 않고 캐시
# ══════════════════════════════════════════════════════════════
class _CSVCache:
    """Thread-safe CSV cache with mtime-based invalidation."""

    def __init__(self, filepath, columns):
        self.filepath = filepath
        self.columns = columns
        self._df = None
        self._mtime = 0
        self._lock = threading.Lock()

    def _init_file(self):
        """CSV 파일 초기화 — 없으면 생성, 누락 컬럼 추가."""
        os.makedirs(DATA_DIR, exist_ok=True)
        if not os.path.exists(self.filepath):
            pd.DataFrame(columns=self.columns).to_csv(self.filepath, index=False)
            return
        try:
            df = pd.read_csv(self.filepath)
            changed = False
            for col in self.columns:
                if col not in df.columns:
                    if col in ("total_goals", "games_played", "best"):
                        df[col] = 0
                    elif col == "selected_ball":
                        df[col] = "basketball"
                    elif col == "cleared":
                        df[col] = False
                    else:
                        df[col] = ""
                    changed = True
            if changed:
                df.to_csv(self.filepath, index=False)
        except Exception:
            pass

    def load(self) -> pd.DataFrame:
        """캐시된 DataFrame 반환. 파일이 변경됐으면 다시 읽기."""
        with self._lock:
            self._init_file()
            try:
                mtime = os.path.getmtime(self.filepath)
            except OSError:
                mtime = 0

            if self._df is not None and mtime == self._mtime:
                return self._df.copy()

            try:
                df = pd.read_csv(self.filepath)
                for col in self.columns:
                    if col not in df.columns:
                        if col in ("total_goals", "games_played", "best"):
                            df[col] = 0
                        elif col == "selected_ball":
                            df[col] = "basketball"
                        elif col == "cleared":
                            df[col] = False
                        else:
                            df[col] = ""
                self._df = df
                self._mtime = mtime
                return df.copy()
            except Exception:
                return pd.DataFrame(columns=self.columns)

    def save(self, df: pd.DataFrame):
        """원자적 쓰기 (temp → rename) + 캐시 갱신."""
        with self._lock:
            try:
                fd, tmp = tempfile.mkstemp(
                    dir=str(DATA_DIR), suffix=".tmp"
                )
                os.close(fd)
                df.to_csv(tmp, index=False)
                os.replace(tmp, str(self.filepath))
                self._df = df.copy()
                self._mtime = os.path.getmtime(self.filepath)
            except Exception as e:
                # Fallback: direct write
                try:
                    os.unlink(tmp)
                except Exception:
                    pass
                df.to_csv(self.filepath, index=False)
                self._df = df.copy()
                try:
                    self._mtime = os.path.getmtime(self.filepath)
                except OSError:
                    self._mtime = 0


# 캐시 인스턴스
_scores_cache = _CSVCache(GAME_SCORES_FILE, GAME_SCORES_COLUMNS)
_tower_cache = _CSVCache(TOWER_SCORES_FILE, TOWER_SCORES_COLUMNS)


# ══════════════════════════════════════════════════════════════
# 농구 챌린지 API
# ══════════════════════════════════════════════════════════════

class ScoreSubmit(BaseModel):
    score: int
    total_goals_this_game: int = 0


class BallSelect(BaseModel):
    ball: str


@router.post("/score")
async def submit_score(request: Request, data: ScoreSubmit):
    """농구 게임 점수 제출 — 관리자(유한음) 제외, 나머지 저장."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    name = user.name

    # 관리자는 데이터에 포함하지 않음 (게임은 하되 저장 안 함)
    if name in ADMIN_EXCLUDED:
        return {
            "updated": False, "score": data.score, "previous_best": 0,
            "total_goals": 0, "games_played": 0
        }

    df = _scores_cache.load()
    group = user.group
    goals_earned = data.total_goals_this_game if data.total_goals_this_game > 0 else data.score

    existing = df[df["user"] == name]

    if len(existing) > 0:
        idx = existing.index[0]
        best = int(pd.to_numeric(existing["score"], errors="coerce").fillna(0).max())
        prev_total = int(pd.to_numeric(df.loc[idx, "total_goals"], errors="coerce") if pd.notna(df.loc[idx, "total_goals"]) else 0)
        prev_games = int(pd.to_numeric(df.loc[idx, "games_played"], errors="coerce") if pd.notna(df.loc[idx, "games_played"]) else 0)

        df.loc[idx, "total_goals"] = prev_total + goals_earned
        df.loc[idx, "games_played"] = prev_games + 1
        df.loc[idx, "group"] = group

        # KUpid 하트 보상: 누적 10회 플레이마다
        new_total = prev_games + 1
        if new_total % 10 == 0:
            try:
                from app.api.kupid import award_heart
                award_heart(name, 1, "games_10", f"미니게임 {new_total}회 / {new_total} games played")
            except Exception:
                pass

        if data.score > best:
            df.loc[idx, "score"] = data.score
            df.loc[idx, "created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            _scores_cache.save(df)
            return {
                "updated": True, "score": data.score, "previous_best": best,
                "total_goals": prev_total + goals_earned,
                "games_played": prev_games + 1
            }
        else:
            _scores_cache.save(df)
            return {
                "updated": False, "score": data.score, "previous_best": best,
                "total_goals": prev_total + goals_earned,
                "games_played": prev_games + 1
            }
    else:
        new_row = pd.DataFrame([{
            "user": name, "group": group,
            "score": data.score, "total_goals": goals_earned,
            "games_played": 1, "selected_ball": "basketball",
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        _scores_cache.save(df)
        return {
            "updated": True, "score": data.score, "previous_best": 0,
            "total_goals": goals_earned, "games_played": 1
        }


@router.post("/select-ball")
async def select_ball(request: Request, data: BallSelect):
    """공 스킨 선택 저장."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _scores_cache.load()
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

    _scores_cache.save(df)
    return {"ok": True, "ball": data.ball}


@router.get("/ranking")
async def get_ranking(request: Request):
    """농구 게임 랭킹 — 연속 골 Top10 + 총 골 Top10 + 내 정보."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _scores_cache.load()
    if df.empty:
        return {
            "ranking": [], "total_ranking": [],
            "my_rank": None, "my_score": 0,
            "my_total_goals": 0, "my_total_rank": None,
            "my_games_played": 0, "my_selected_ball": "basketball",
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
    """관리자 전용 — 전체 유저 게임 데이터."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if user.name not in SUPER_USERS and not user.is_admin:
        raise HTTPException(status_code=403, detail="관리자 전용")

    df = _scores_cache.load()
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


# ══════════════════════════════════════════════════════════════
# 무한의 계단 (Tower Climbing) API
# ══════════════════════════════════════════════════════════════

class TowerScoreSubmit(BaseModel):
    steps: int
    floor: str = "B2"
    cleared: bool = False
    map_id: str = "jwo"


@router.post("/tower/score")
async def submit_tower_score(request: Request, data: TowerScoreSubmit):
    """무한의 계단 점수 제출 — 관리자(유한음) 제외."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    name = user.name

    # 관리자는 데이터에 포함하지 않음
    if name in ADMIN_EXCLUDED:
        return {"updated": False, "best": data.steps, "games_played": 0}

    map_id = data.map_id if data.map_id in ("jwo", "sk") else "jwo"

    df = _tower_cache.load()
    # map_id 컬럼 없는 기존 데이터 호환
    if "map_id" not in df.columns:
        df["map_id"] = "jwo"
    df["map_id"] = df["map_id"].fillna("jwo")

    group = user.group
    existing = df[(df["user"] == name) & (df["map_id"] == map_id)]

    if len(existing) > 0:
        idx = existing.index[0]
        prev_best = int(pd.to_numeric(df.loc[idx, "best"], errors="coerce") if pd.notna(df.loc[idx, "best"]) else 0)
        prev_best_floor = int(pd.to_numeric(df.loc[idx, "best_floor"], errors="coerce") if pd.notna(df.loc[idx, "best_floor"]) else 0)
        prev_games = int(pd.to_numeric(df.loc[idx, "games_played"], errors="coerce") if pd.notna(df.loc[idx, "games_played"]) else 0)

        df.loc[idx, "games_played"] = prev_games + 1
        df.loc[idx, "group"] = group

        if data.steps > prev_best:
            df.loc[idx, "best"] = data.steps
            df.loc[idx, "best_floor"] = data.floor
            df.loc[idx, "cleared"] = data.cleared
            df.loc[idx, "created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # KUpid 하트 보상: 600층 달성 (일회성)
            if data.floor >= 600 and prev_best_floor < 600:
                try:
                    from app.api.kupid import award_heart
                    award_heart(name, 2, "tower_600", "무한의 계단 600층 / Tower 600F")
                except Exception:
                    pass

        _tower_cache.save(df)
        return {"updated": data.steps > prev_best, "best": max(data.steps, prev_best), "games_played": prev_games + 1}
    else:
        new_row = pd.DataFrame([{
            "user": name, "group": group,
            "best": data.steps, "best_floor": data.floor,
            "games_played": 1, "cleared": data.cleared,
            "map_id": map_id,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        _tower_cache.save(df)
        return {"updated": True, "best": data.steps, "games_played": 1}


@router.get("/tower/my-record")
async def tower_my_record(request: Request, map_id: str = ""):
    """무한의 계단 내 기록. map_id 지정 시 해당 맵 기록만 반환."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _tower_cache.load()
    if "map_id" not in df.columns:
        df["map_id"] = "jwo"
    df["map_id"] = df["map_id"].fillna("jwo")

    my = df[df["user"] == user.name]
    if map_id:
        my = my[my["map_id"] == map_id]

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
async def tower_ranking(request: Request, map_id: str = ""):
    """무한의 계단 랭킹 Top10 + 내 순위. map_id로 맵별 필터."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    df = _tower_cache.load()
    if "map_id" not in df.columns:
        df["map_id"] = "jwo"
    df["map_id"] = df["map_id"].fillna("jwo")

    if map_id:
        df = df[df["map_id"] == map_id]

    if df.empty:
        return {"ranking": [], "my_rank": None, "my_best": 0}

    df["best"] = pd.to_numeric(df["best"], errors="coerce").fillna(0).astype(int)
    all_sorted = df.sort_values("best", ascending=False).drop_duplicates("user").reset_index(drop=True)
    top = all_sorted.head(10)

    ranking = []
    for i, row in top.iterrows():
        cleared_val = row.get("cleared", False)
        if isinstance(cleared_val, str):
            cleared_val = cleared_val.strip().lower() == "true"
        ranking.append({
            "rank": i + 1,
            "user": row["user"],
            "group": row.get("group", ""),
            "best": int(row["best"]),
            "best_floor": str(row.get("best_floor", "B2")),
            "cleared": bool(cleared_val)
        })

    my_rank = None
    my_best = 0
    for i, row in all_sorted.iterrows():
        if row["user"] == user.name:
            my_rank = i + 1
            my_best = int(row["best"])
            break

    return {"ranking": ranking, "my_rank": my_rank, "my_best": my_best}


@router.get("/tower/admin-data")
async def get_tower_admin_data(request: Request):
    """관리자 전용 — 무한의 계단 전체 유저 데이터."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if user.name not in SUPER_USERS and not user.is_admin:
        raise HTTPException(status_code=403, detail="관리자 전용")

    df = _tower_cache.load()
    if "map_id" not in df.columns:
        df["map_id"] = "jwo"
    df["map_id"] = df["map_id"].fillna("jwo")

    if df.empty:
        return {"users": [], "total_users": 0, "total_games": 0, "total_cleared": 0}

    df["best"] = pd.to_numeric(df["best"], errors="coerce").fillna(0).astype(int)
    df["games_played"] = pd.to_numeric(df["games_played"], errors="coerce").fillna(0).astype(int)

    users = []
    for _, row in df.iterrows():
        cleared_val = row.get("cleared", False)
        if isinstance(cleared_val, str):
            cleared_val = cleared_val.strip().lower() == "true"
        users.append({
            "name": row["user"],
            "group": row.get("group", ""),
            "best": int(row["best"]),
            "best_floor": str(row.get("best_floor", "B2")),
            "games_played": int(row["games_played"]),
            "cleared": bool(cleared_val),
            "map_id": str(row.get("map_id", "jwo")),
            "last_played": row.get("created_at", "")
        })

    users.sort(key=lambda x: x["best"], reverse=True)

    return {
        "users": users,
        "total_users": len(users),
        "total_games": sum(u["games_played"] for u in users),
        "total_cleared": sum(1 for u in users if u["cleared"])
    }
