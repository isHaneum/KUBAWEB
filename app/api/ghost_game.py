"""
KUBA Ghosts — 1v1 실시간 턴제 보드게임 서버
파일 기반 상태 공유로 다중 워커(--workers N) 환경 지원
"""

import json
import asyncio
import fcntl
import logging
import os
import random
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional, List, Tuple, Set

import httpx
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import JSONResponse
from starlette.websockets import WebSocketState

from app.config import DATA_DIR, load_primary_gemini_api_key

logger = logging.getLogger(__name__)

# ── Gemini API ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GEMINI_API_KEY = load_primary_gemini_api_key()
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent"

router = APIRouter(prefix="/api/ghost", tags=["ghost-game"])

# ── 파일 기반 공유 상태 디렉토리 ──────────────────────────────
GHOST_DIR = "/tmp/kuba_ghost"
os.makedirs(GHOST_DIR, exist_ok=True)

# ── 랭킹 파일 ──
GHOST_RANKINGS_FILE = os.path.join(str(DATA_DIR), "ghost_rankings.json")
TURN_TIMEOUT = 30  # 초

# ── Per-room async locks (protect read-modify-write cycles) ──
_room_locks: Dict[str, asyncio.Lock] = {}

def _get_room_lock(code: str) -> asyncio.Lock:
    if code not in _room_locks:
        _room_locks[code] = asyncio.Lock()
    return _room_locks[code]


# ══════════════════════════════════════════════════════════════
# 파일 헬퍼
# ══════════════════════════════════════════════════════════════
def _sf(code: str) -> str:
    return os.path.join(GHOST_DIR, f"{code}.json")

def _cf(code: str, pid: str) -> str:
    return os.path.join(GHOST_DIR, f"{code}_{pid}.jsonl")


def _read_state(code: str) -> Optional[dict]:
    p = _sf(code)
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            fcntl.lockf(f, fcntl.LOCK_SH)
            data = json.load(f)
            fcntl.lockf(f, fcntl.LOCK_UN)
        return data
    except Exception:
        return None


def _write_state(code: str, data: dict):
    p = _sf(code)
    fd, tmp = tempfile.mkstemp(dir=GHOST_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, p)
    except Exception:
        os.unlink(tmp)
        raise


def _push(code: str, pid: str, msg: dict):
    """Append a message to a player's queue file."""
    line = json.dumps(msg, ensure_ascii=False) + "\n"
    with open(_cf(code, pid), "a", encoding="utf-8") as f:
        fcntl.lockf(f, fcntl.LOCK_EX)
        f.write(line)
        fcntl.lockf(f, fcntl.LOCK_UN)


def _cleanup(code: str):
    for suffix in [".json", "_p1.jsonl", "_p2.jsonl"]:
        try:
            os.unlink(os.path.join(GHOST_DIR, code + suffix))
        except FileNotFoundError:
            pass


# ══════════════════════════════════════════════════════════════
# 랭킹 (승수 기반)
# ══════════════════════════════════════════════════════════════
def _load_rankings() -> dict:
    if os.path.exists(GHOST_RANKINGS_FILE):
        try:
            with open(GHOST_RANKINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_rankings(data: dict):
    os.makedirs(str(DATA_DIR), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, GHOST_RANKINGS_FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _record_result(winner_name: str, loser_name: str, reason: str = "normal"):
    rankings = _load_rankings()
    for name in (winner_name, loser_name):
        if name not in rankings:
            rankings[name] = {"wins": 0, "losses": 0, "forfeits": 0}
    rankings[winner_name]["wins"] += 1
    if reason in ("forfeit", "timeout", "disconnect_timeout"):
        rankings[loser_name]["forfeits"] += 1
    else:
        rankings[loser_name]["losses"] += 1
    _save_rankings(rankings)


# ══════════════════════════════════════════════════════════════
# 게임 로직 (파일 상태 기반)
# ══════════════════════════════════════════════════════════════
def _gen_code() -> str:
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(300):
        code = "".join(random.choices(chars, k=4))
        if not os.path.exists(_sf(code)):
            return code
    raise RuntimeError("코드 생성 실패")


def _initial_state(code: str, creator_name: str = "", public: bool = False) -> dict:
    return {
        "code": code,
        "phase": "waiting",
        "turn": None,
        "turn_start": None,
        "winner": None,
        "win_reason": None,
        "captured_by": {"p1": [], "p2": []},
        "players": {},
        "public": public,
        "creator_name": creator_name,
        "disconnected": {},
    }


def _opponent(pid: str) -> str:
    return "p2" if pid == "p1" else "p1"


def _escape_corners(pid: str) -> Set[Tuple[int, int]]:
    return {(0, 0), (0, 5)} if pid == "p1" else {(5, 0), (5, 5)}


def _valid_moves(state: dict, pid: str, ghost_id: int) -> List[dict]:
    if state["phase"] != "playing" or state["turn"] != pid:
        return []
    ghosts = state["players"].get(pid, {}).get("ghosts", [])
    ghost = next((g for g in ghosts if g["id"] == ghost_id and not g["captured"]), None)
    if not ghost:
        return []
    opp = _opponent(pid)
    esc = _escape_corners(pid)
    my_pos = {(g["row"], g["col"]) for g in ghosts if not g["captured"]}
    opp_pos = {(g["row"], g["col"]) for g in state["players"].get(opp, {}).get("ghosts", []) if not g["captured"]}
    moves = []
    for dname, dr, dc in [("up",-1,0),("down",1,0),("left",0,-1),("right",0,1)]:
        nr, nc = ghost["row"] + dr, ghost["col"] + dc
        if not (0 <= nr <= 5 and 0 <= nc <= 5):
            continue  # 보드 밖으로는 이동 불가
        if (nr, nc) in my_pos:
            continue
        if ghost["color"] == "blue" and (nr, nc) in esc:
            moves.append({"dir": dname, "row": nr, "col": nc, "type": "escape"})
        else:
            moves.append({"dir": dname, "row": nr, "col": nc,
                          "type": "capture" if (nr, nc) in opp_pos else "move"})
    return moves


def _execute_move(state: dict, pid: str, ghost_id: int, direction: str) -> Optional[dict]:
    if state["phase"] != "playing" or state["turn"] != pid:
        return None
    ghosts = state["players"].get(pid, {}).get("ghosts", [])
    ghost = next((g for g in ghosts if g["id"] == ghost_id and not g["captured"]), None)
    if not ghost:
        return None
    deltas = {"up":(-1,0),"down":(1,0),"left":(0,-1),"right":(0,1)}
    if direction not in deltas:
        return None
    dr, dc = deltas[direction]
    nr, nc = ghost["row"] + dr, ghost["col"] + dc
    result = {
        "player": pid, "ghost_id": ghost_id, "ghost_color": ghost["color"],
        "from_row": ghost["row"], "from_col": ghost["col"],
        "to_row": nr, "to_col": nc, "captured": None, "escaped": False,
    }
    esc = _escape_corners(pid)
    if not (0 <= nr <= 5 and 0 <= nc <= 5):
        return None  # 보드 밖으로는 이동 불가
    # 내 유령과 충돌 확인
    my_pos = {(g["row"], g["col"]) for g in ghosts if not g["captured"] and g["id"] != ghost_id}
    if (nr, nc) in my_pos:
        return None
    opp = _opponent(pid)
    for g in state["players"].get(opp, {}).get("ghosts", []):
        if not g["captured"] and g["row"] == nr and g["col"] == nc:
            g["captured"] = True
            result["captured"] = {"id": g["id"], "color": g["color"]}
            state["captured_by"][pid].append(g["color"])
            break
    ghost["row"] = nr; ghost["col"] = nc
    # 파란 유령이 상대 모서리에 진입 → 즉시 승리
    if ghost["color"] == "blue" and (nr, nc) in esc:
        result["escaped"] = True
        state["winner"] = pid; state["win_reason"] = "escaped_blue"
        state["phase"] = "game_over"; state["turn"] = None
        return result
    _check_win(state, pid)
    if state["phase"] != "game_over":
        state["turn"] = opp
    return result


def _check_win(state: dict, acting: str):
    opp = _opponent(acting)
    opp_ghosts = state["players"].get(opp, {}).get("ghosts", [])
    act_ghosts = state["players"].get(acting, {}).get("ghosts", [])
    if sum(1 for g in opp_ghosts if g["color"] == "blue" and g["captured"]) >= 4:
        state["winner"] = acting; state["win_reason"] = "captured_all_blue"
        state["phase"] = "game_over"; state["turn"] = None; return
    if sum(1 for g in opp_ghosts if g["color"] == "red" and g["captured"]) >= 4:
        state["winner"] = opp; state["win_reason"] = "lost_all_red"
        state["phase"] = "game_over"; state["turn"] = None; return
    if sum(1 for g in act_ghosts if g["color"] == "red" and g["captured"]) >= 4:
        state["winner"] = acting; state["win_reason"] = "lost_all_red"
        state["phase"] = "game_over"; state["turn"] = None


def _ghost_counts(state: dict, pid: str) -> dict:
    my = state["players"].get(pid, {}).get("ghosts", [])
    opp = state["players"].get(_opponent(pid), {}).get("ghosts", [])
    return {
        "my_red_rem":  sum(1 for g in my if g["color"] == "red"  and not g["captured"]),
        "my_blue_rem": sum(1 for g in my if g["color"] == "blue" and not g["captured"]),
        "my_red_cap":  sum(1 for g in my if g["color"] == "red"  and g["captured"]),
        "my_blue_cap": sum(1 for g in my if g["color"] == "blue" and g["captured"]),
        "opp_rem":       sum(1 for g in opp if not g["captured"]),
        "opp_blue_cap":  sum(1 for g in opp if g["color"] == "blue" and g["captured"]),
        "opp_red_cap":   sum(1 for g in opp if g["color"] == "red"  and g["captured"]),
    }


def _state_for(state: dict, pid: str) -> dict:
    opp = _opponent(pid)
    reveal = (state["phase"] == "game_over")
    def view(g, mine):
        d = dict(g)
        if not mine and not reveal and not g["captured"]:
            d["color"] = "hidden"
        return d
    my_g  = [view(g, True)  for g in state["players"].get(pid, {}).get("ghosts", [])]
    opp_g = [view(g, False) for g in state["players"].get(opp, {}).get("ghosts", [])]
    counts = _ghost_counts(state, pid) if state["phase"] in ("playing", "game_over") else {}
    turn_remaining = None
    if state["phase"] == "playing" and state.get("turn_start"):
        turn_remaining = max(0, TURN_TIMEOUT - (time.time() - state["turn_start"]))
    return {
        "phase": state["phase"],
        "my_ghosts": my_g, "opp_ghosts": opp_g,
        "current_turn": state["turn"],
        "is_my_turn": state["turn"] == pid,
        "my_captured": state["captured_by"].get(pid, []),
        "opp_captured": state["captured_by"].get(opp, []),
        "winner": state["winner"], "win_reason": state["win_reason"],
        "my_id": pid, "opp_id": opp,
        "my_name": state["players"].get(pid, {}).get("name", ""),
        "opp_name": state["players"].get(opp, {}).get("name", ""),
        "turn_remaining": turn_remaining,
        **counts,
    }


def _all_ghosts(state: dict) -> list:
    result = []
    for pid in ("p1", "p2"):
        for g in state["players"].get(pid, {}).get("ghosts", []):
            result.append({"owner": pid, **g})
    return result


# ══════════════════════════════════════════════════════════════
# AI Bot (Gemini)
# ══════════════════════════════════════════════════════════════
BOT_NAME = "Ghost AI"
BOT_PID = "p2"

# Active bot tasks — keyed by room code
_bot_tasks: Dict[str, asyncio.Task] = {}


def _build_bot_prompt(state: dict, bot_pid: str) -> str:
    """Build a visual board prompt for Gemini to choose a move."""
    opp_pid = _opponent(bot_pid)
    bot_ghosts = state["players"][bot_pid]["ghosts"]
    opp_ghosts = state["players"][opp_pid]["ghosts"]

    alive_mine = [g for g in bot_ghosts if not g["captured"]]
    alive_opp = [g for g in opp_ghosts if not g["captured"]]

    all_moves = []
    for g in alive_mine:
        moves = _valid_moves(state, bot_pid, g["id"])
        for m in moves:
            all_moves.append({
                "ghost_id": g["id"], "color": g["color"],
                "from": [g["row"], g["col"]], "to": [m["row"], m["col"]],
                "dir": m["dir"], "action": m["type"],
            })
    if not all_moves:
        return ""

    esc_corners = _escape_corners(bot_pid)
    my_captured = state["captured_by"].get(bot_pid, [])
    opp_captured = state["captured_by"].get(opp_pid, [])

    # ASCII board
    board = [["  .  " for _ in range(6)] for _ in range(6)]
    for (er, ec) in esc_corners:
        board[er][ec] = " [E] "
    for g in alive_opp:
        board[g["row"]][g["col"]] = "  ?  "
    for g in alive_mine:
        c = "B" if g["color"] == "blue" else "R"
        board[g["row"]][g["col"]] = f" {c}{g['id']}  "[:5].ljust(5)

    board_str = "     c0   c1   c2   c3   c4   c5\n"
    for r in range(6):
        board_str += f" r{r} " + "".join(board[r]) + "\n"

    # Moves grouped by type
    escape_m = [m for m in all_moves if m["action"] == "escape"]
    capture_m = [m for m in all_moves if m["action"] == "capture"]
    normal_m = [m for m in all_moves if m["action"] == "move"]

    moves_text = ""
    if escape_m:
        moves_text += ">>> ESCAPE (=instant win): " + ", ".join(
            f"g{m['ghost_id']}({m['color'][0]}) {m['dir']}" for m in escape_m) + "\n"
    if capture_m:
        moves_text += "CAPTURE: " + ", ".join(
            f"g{m['ghost_id']}({m['color'][0]}) {m['dir']}→r{m['to'][0]}c{m['to'][1]}" for m in capture_m) + "\n"
    if normal_m:
        moves_text += "MOVE: " + ", ".join(
            f"g{m['ghost_id']}({m['color'][0]}) {m['dir']}→r{m['to'][0]}c{m['to'][1]}" for m in normal_m) + "\n"

    recent = state.get("bot_recent_moves", [])
    recent_text = ""
    if recent:
        recent_text = f"Your last moves: {', '.join(recent)}. DO NOT repeat!\n"

    if bot_pid == "p2":
        dir_hint = "Your escape corners [E] are at row5. BLUE must go DOWN. RED should also go DOWN toward opponent."
    else:
        dir_hint = "Your escape corners [E] are at row0. BLUE must go UP. RED should also go UP toward opponent."

    opp_blues_cap = sum(1 for c in my_captured if c == "blue")

    prompt = f"""Ghost game. You="{bot_pid}". Board:
{board_str}
Your ghosts: B=blue, R=red. Opponent: ?=unknown color. [E]=escape corner.
Blues alive: {sum(1 for g in alive_mine if g['color']=='blue')} | Reds alive: {sum(1 for g in alive_mine if g['color']=='red')} | Opponent alive: {len(alive_opp)}
Captured from opponent: {len(my_captured)} (blue={opp_blues_cap}) | Lost: {opp_captured}

{dir_hint}

WIN: 1) BLUE reaches [E] (instant!) 2) Capture all 4 opponent blues 3) Get all your reds captured

{moves_text}
{recent_text}RULES:
- If ESCAPE move exists, ALWAYS pick it
- Move BLUE toward [E] every turn. Shortest path!
- Move RED toward opponent side as bait
- Capture ? ghosts near your side (likely blue = advancing)
- NEVER move backward (away from [E])

JSON only: {{"ghost_id": N, "direction": "..."}}"""
    return prompt


async def _ask_gemini_for_move(state: dict, bot_pid: str) -> Optional[dict]:
    """Ask Gemini to pick a move. Returns {ghost_id, direction} or None."""
    prompt = _build_bot_prompt(state, bot_pid)
    if not prompt:
        return None
    if not GEMINI_API_KEY:
        logger.warning("No Gemini API key for bot")
        return None

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                GEMINI_URL,
                params={"key": GEMINI_API_KEY},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.3},
                },
            )
            if resp.status_code != 200:
                logger.warning("Gemini bot API error: %s %s", resp.status_code, resp.text[:200])
                return None

            result = resp.json()
            text = (result.get("candidates", [{}])[0]
                    .get("content", {}).get("parts", [{}])[0]
                    .get("text", ""))

            # Extract JSON from response (handle markdown code blocks)
            import re
            json_match = re.search(r'\{[^}]+\}', text)
            if json_match:
                move = json.loads(json_match.group())
                if "ghost_id" in move and "direction" in move:
                    return {"ghost_id": int(move["ghost_id"]),
                            "direction": str(move["direction"])}
    except Exception as e:
        logger.warning("Gemini bot error: %s: %s", type(e).__name__, e)

    return None


def _bot_random_move(state: dict, bot_pid: str) -> Optional[dict]:
    """Fallback: pick a random valid move with some basic heuristics."""
    alive = [g for g in state["players"][bot_pid]["ghosts"] if not g["captured"]]
    random.shuffle(alive)

    # Prioritize escape moves
    for g in alive:
        moves = _valid_moves(state, bot_pid, g["id"])
        for m in moves:
            if m["type"] == "escape":
                return {"ghost_id": g["id"], "direction": m["dir"]}

    # Then captures, then regular moves
    capture_moves = []
    regular_moves = []
    for g in alive:
        moves = _valid_moves(state, bot_pid, g["id"])
        for m in moves:
            entry = {"ghost_id": g["id"], "direction": m["dir"]}
            if m["type"] == "capture":
                capture_moves.append(entry)
            elif m["type"] == "move":
                regular_moves.append(entry)

    if capture_moves:
        return random.choice(capture_moves)
    if regular_moves:
        return random.choice(regular_moves)
    return None


def _bot_place_ghosts() -> list:
    """Generate random ghost placement for bot (p2, rows 0-1, cols 1-4)."""
    positions = []
    for r in (0, 1):
        for c in (1, 2, 3, 4):
            positions.append((r, c))
    random.shuffle(positions)
    colors = ["red"] * 4 + ["blue"] * 4
    random.shuffle(colors)
    return [{"row": positions[i][0], "col": positions[i][1],
             "color": colors[i]} for i in range(8)]


async def _run_bot(code: str):
    """Background task that acts as p2 bot player."""
    loop = asyncio.get_event_loop()
    bot_pid = BOT_PID
    opp_pid = _opponent(bot_pid)
    logger.info("[BOT %s] Bot task started", code)

    try:
        # Wait a moment for human to connect
        await asyncio.sleep(0.5)

        while True:
            st = await loop.run_in_executor(None, _read_state, code)
            if st is None:
                logger.info("[BOT %s] Room deleted, exiting", code)
                break  # room deleted

            phase = st.get("phase", "")
            turn = st.get("turn", "")

            if phase == "placement":
                # Bot auto-places ghosts
                if not st["players"].get(bot_pid, {}).get("ready", False):
                    logger.info("[BOT %s] Placing ghosts", code)
                    room_lock = _get_room_lock(code)
                    async with room_lock:
                        st = await loop.run_in_executor(None, _read_state, code)
                        if st is None:
                            break
                        placements = _bot_place_ghosts()
                        st["players"][bot_pid]["ghosts"] = [
                            {"id": i, "color": g["color"], "row": g["row"],
                             "col": g["col"], "captured": False}
                            for i, g in enumerate(placements)
                        ]
                        st["players"][bot_pid]["ready"] = True

                        # Check if human already placed
                        both_ready = all(p.get("ready") for p in st["players"].values())
                        if both_ready:
                            st["phase"] = "playing"
                            st["turn"] = random.choice(["p1", "p2"])
                            st["turn_start"] = time.time()

                        await loop.run_in_executor(None, _write_state, code, st)

                    # Notify outside the lock
                    await loop.run_in_executor(None, _push, code, opp_pid,
                                               {"type": "opponent_ready"})
                    if both_ready:
                        logger.info("[BOT %s] Both ready, starting game", code)
                        for pk in ("p1", "p2"):
                            await loop.run_in_executor(None, _push, code, pk,
                                {"type": "game_start", "first_turn": st["turn"],
                                 "is_my_turn": st["turn"] == pk})
                            await loop.run_in_executor(None, _push, code, pk,
                                {"type": "state", **_state_for(st, pk)})

                await asyncio.sleep(0.5)
                continue

            elif phase == "playing":
                if st["turn"] != bot_pid:
                    await asyncio.sleep(0.5)
                    continue

                # Ensure turn is settled (wait for turn_start to be at least 0.5s old)
                ts = st.get("turn_start")
                if not ts or (time.time() - ts) < 0.5:
                    await asyncio.sleep(0.3)
                    continue

                # Bot's turn — short thinking delay
                logger.info("[BOT %s] My turn! Thinking...", code)
                await asyncio.sleep(random.uniform(0.5, 1.0))

                # Re-read state (human might have won, etc.)
                st = await loop.run_in_executor(None, _read_state, code)
                if st is None or st.get("phase") != "playing" or st.get("turn") != bot_pid:
                    continue

                # Ask Gemini for a move
                move = await _ask_gemini_for_move(st, bot_pid)
                logger.info("[BOT %s] Gemini returned: %s", code, move)

                # Validate the Gemini move
                if move:
                    valid = _valid_moves(st, bot_pid, move["ghost_id"])
                    valid_dirs = [m["dir"] for m in valid]
                    if move["direction"] not in valid_dirs:
                        move = None  # Invalid Gemini response, fallback

                # Fallback to random if Gemini fails
                if not move:
                    move = _bot_random_move(st, bot_pid)

                if not move:
                    await asyncio.sleep(1)
                    continue

                # Execute the move (under room lock)
                room_lock = _get_room_lock(code)
                async with room_lock:
                    # Re-read state inside lock to ensure freshness
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None or st.get("phase") != "playing" or st.get("turn") != bot_pid:
                        continue

                    result = _execute_move(st, bot_pid, move["ghost_id"], move["direction"])
                    if result is None:
                        # Move became invalid — try random on fresh state
                        move2 = _bot_random_move(st, bot_pid)
                        if move2:
                            result = _execute_move(st, bot_pid, move2["ghost_id"], move2["direction"])
                    if result is None:
                        continue

                    if st["phase"] != "game_over":
                        st["turn_start"] = time.time()
                    # Track recent bot moves to avoid repetition
                    recent = st.get("bot_recent_moves", [])
                    recent.append(f"g{move['ghost_id']} {move['direction']}")
                    st["bot_recent_moves"] = recent[-4:]
                    await loop.run_in_executor(None, _write_state, code, st)

                # Push move result + state to both players
                move_msg = {
                    "type": "move_result",
                    "player": result["player"], "ghost_id": result["ghost_id"],
                    "ghost_color": result["ghost_color"],
                    "from_row": result["from_row"], "from_col": result["from_col"],
                    "to_row": result["to_row"], "to_col": result["to_col"],
                    "captured": result["captured"], "escaped": result["escaped"],
                }
                for pk in ("p1", "p2"):
                    if pk in st["players"]:
                        await loop.run_in_executor(None, _push, code, pk, move_msg)
                        await loop.run_in_executor(None, _push, code, pk,
                            {"type": "state", **_state_for(st, pk)})

                if st["phase"] == "game_over":
                    all_g = _all_ghosts(st)
                    w_name = st["players"].get(st["winner"], {}).get("name", "")
                    l_name = st["players"].get(_opponent(st["winner"]), {}).get("name", "")
                    if w_name and l_name and not st.get("is_bot_game"):
                        await loop.run_in_executor(None, _record_result, w_name, l_name, "normal")
                    for pk in ("p1", "p2"):
                        if pk in st["players"]:
                            await loop.run_in_executor(None, _push, code, pk, {
                                "type": "game_over", "you_win": pk == st["winner"],
                                "winner_id": st["winner"], "reason": st["win_reason"],
                                "all_ghosts": all_g,
                            })
                    break

                await asyncio.sleep(0.3)
                continue

            elif phase == "game_over":
                break

            elif phase == "waiting":
                # Shouldn't happen normally, but wait
                await asyncio.sleep(1)
                continue

            else:
                await asyncio.sleep(0.5)

    except asyncio.CancelledError:
        logger.info("[BOT %s] Task cancelled", code)
    except Exception:
        import traceback
        logger.warning("[BOT %s] Unhandled error:\n%s", code, traceback.format_exc())
    finally:
        _bot_tasks.pop(code, None)


# ══════════════════════════════════════════════════════════════
# REST
# ══════════════════════════════════════════════════════════════
@router.post("/create-room")
async def create_room(request: Request):
    try:
        body = await request.json()
        creator_name = str(body.get("name", ""))[:20] or "방장"
        is_public = bool(body.get("public", False))
    except Exception:
        creator_name = "방장"
        is_public = False
    code = _gen_code()
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _write_state, code, _initial_state(code, creator_name, is_public))
    return JSONResponse({"code": code})


@router.post("/create-bot-room")
async def create_bot_room(request: Request):
    """Create a room with an AI bot as p2."""
    try:
        body = await request.json()
        creator_name = str(body.get("name", ""))[:20] or "플레이어"
    except Exception:
        creator_name = "플레이어"
    code = _gen_code()
    loop = asyncio.get_event_loop()
    state = _initial_state(code, creator_name, public=False)
    # Pre-register bot as p2
    state["players"]["p2"] = {"name": BOT_NAME, "ready": False, "ghosts": []}
    state["is_bot_game"] = True
    await loop.run_in_executor(None, _write_state, code, state)
    # Start bot background task
    task = asyncio.ensure_future(_run_bot(code))
    _bot_tasks[code] = task
    return JSONResponse({"code": code, "bot": True})


@router.get("/rooms")
async def list_rooms():
    rooms = []
    try:
        for fname in sorted(os.listdir(GHOST_DIR)):
            if not fname.endswith(".json"):
                continue
            code = fname[:-5]
            if len(code) != 4:
                continue
            state = _read_state(code)
            if state and state.get("phase") == "waiting" and state.get("public", False):
                rooms.append({
                    "code": code,
                    "creator_name": state.get("creator_name", "?"),
                })
    except Exception:
        pass
    return JSONResponse({"rooms": rooms})


@router.delete("/delete-room/{code}")
async def delete_room(code: str):
    code = code.upper()
    state = _read_state(code)
    if not state:
        return JSONResponse({"ok": False, "msg": "방이 없습니다"})
    if state.get("phase") not in ("waiting",):
        return JSONResponse({"ok": False, "msg": "게임이 이미 시작된 방은 삭제할 수 없습니다"})
    _cleanup(code)
    return JSONResponse({"ok": True})


@router.get("/room-status/{code}")
async def room_status(code: str):
    loop = asyncio.get_event_loop()
    state = await loop.run_in_executor(None, _read_state, code.upper())
    if not state:
        return JSONResponse({"exists": False})
    return JSONResponse({"exists": True, "phase": state["phase"],
                         "player_count": len(state["players"])})


@router.get("/rankings")
async def get_rankings():
    loop = asyncio.get_event_loop()
    rankings = await loop.run_in_executor(None, _load_rankings)
    sorted_r = sorted(rankings.items(), key=lambda x: x[1].get("wins", 0), reverse=True)
    return JSONResponse({"rankings": [{"name": k, **v} for k, v in sorted_r[:50]]})


# ══════════════════════════════════════════════════════════════
# WebSocket
# ══════════════════════════════════════════════════════════════
async def _ws_send(ws: WebSocket, msg: dict):
    try:
        await ws.send_text(json.dumps(msg, ensure_ascii=False))
    except Exception:
        pass


@router.websocket("/ws/{room_code}")
async def ghost_ws(websocket: WebSocket, room_code: str):
    code = room_code.upper()
    await websocket.accept()
    loop = asyncio.get_event_loop()

    state = await loop.run_in_executor(None, _read_state, code)
    if state is None:
        await _ws_send(websocket, {"type": "error", "msg": "존재하지 않는 방입니다"})
        await websocket.close(code=4004)
        return

    pid: Optional[str] = None
    poll_pos = [0]               # mutable position for polling
    intentional_leave = False    # set True on explicit leave

    async def poll_loop():
        """150ms 간격으로 내 채널 파일을 폴링해 WS로 전달 + 턴 타이머 체크"""
        cf = None
        timer_tick = 0
        while websocket.client_state == WebSocketState.CONNECTED:
            await asyncio.sleep(0.15)
            if pid is None:
                continue
            # ── 턴 타이머 체크 (~1초 간격) ──
            timer_tick += 1
            if timer_tick >= 7:
                timer_tick = 0
                try:
                    st_t = await loop.run_in_executor(None, _read_state, code)
                    if st_t and st_t.get("phase") == "playing" and st_t.get("turn_start"):
                        elapsed = time.time() - st_t["turn_start"]
                        if elapsed > TURN_TIMEOUT:
                            async with _get_room_lock(code):
                                st2 = await loop.run_in_executor(None, _read_state, code)
                                if st2 and st2.get("phase") == "playing" and st2.get("turn_start"):
                                    if time.time() - st2["turn_start"] > TURN_TIMEOUT:
                                        turn_pid = st2["turn"]
                                        opp_pid = _opponent(turn_pid)
                                        st2["winner"] = opp_pid
                                        st2["win_reason"] = "timeout"
                                        st2["phase"] = "game_over"
                                        st2["turn"] = None
                                        await loop.run_in_executor(None, _write_state, code, st2)
                                        w_name = st2["players"].get(opp_pid, {}).get("name", "")
                                        l_name = st2["players"].get(turn_pid, {}).get("name", "")
                                        if w_name and l_name and not st2.get("is_bot_game"):
                                            await loop.run_in_executor(None, _record_result, w_name, l_name, "timeout")
                                        all_g = _all_ghosts(st2)
                                        for pk in ("p1", "p2"):
                                            if pk in st2.get("players", {}):
                                                await loop.run_in_executor(None, _push, code, pk, {
                                                    "type": "game_over", "you_win": pk == st2["winner"],
                                                    "winner_id": st2["winner"], "reason": "timeout",
                                                    "all_ghosts": all_g,
                                                })
                except Exception:
                    pass
            # ── 채널 파일 폴링 ──
            if cf is None:
                cf = _cf(code, pid)
            if not os.path.exists(cf):
                continue
            try:
                def _read():
                    with open(cf, "r", encoding="utf-8") as f:
                        f.seek(poll_pos[0])
                        data = f.read()
                        poll_pos[0] = f.tell()
                    return data
                data = await loop.run_in_executor(None, _read)
                for line in data.splitlines():
                    line = line.strip()
                    if line:
                        await _ws_send(websocket, json.loads(line))
            except Exception:
                pass

    poll_task = asyncio.ensure_future(poll_loop())

    # 전역 뮤텍스 (코드별)
    _locks: dict = {}  # module-level dict for per-room async locks

    async def with_lock(fn):
        """파일 기반 원자적 read-modify-write"""
        async with _get_room_lock(code):
            st = await loop.run_in_executor(None, _read_state, code)
            if st is None:
                return None, None
            result = fn(st)
            await loop.run_in_executor(None, _write_state, code, st)
            return st, result

    try:
        async for raw in websocket.iter_text():
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            mtype = msg.get("type", "")

            # ── 입장 ─────────────────────────────────────────
            if mtype == "join":
                if pid is not None:
                    continue
                name = str(msg.get("name", "익명"))[:20]

                def _do_join(st):
                    players = st["players"]
                    for pk in ("p1", "p2"):
                        if pk not in players:
                            players[pk] = {"name": name, "ready": False, "ghosts": []}
                            return pk
                    return None

                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None:
                        await _ws_send(websocket, {"type": "error", "msg": "방을 찾을 수 없습니다"})
                        break
                    joined_pid = _do_join(st)
                    if joined_pid is None:
                        await _ws_send(websocket, {"type": "error", "msg": "방이 가득 찼습니다"})
                        await websocket.close(code=4003)
                        return
                    pid = joined_pid
                    two_players = len(st["players"]) == 2
                    if two_players:
                        st["phase"] = "placement"
                    await loop.run_in_executor(None, _write_state, code, st)

                await _ws_send(websocket, {"type": "joined", "player_id": pid,
                                           "room_code": code, "name": name})
                if two_players:
                    for pk in ("p1", "p2"):
                        opp_n = st["players"].get(_opponent(pk), {}).get("name", "")
                        camp = [4, 5] if pk == "p1" else [0, 1]
                        m = {"type": "placement_phase", "opponent_name": opp_n, "my_camp_rows": camp}
                        await loop.run_in_executor(None, _push, code, pk, m)
                else:
                    await _ws_send(websocket, {"type": "waiting_for_opponent"})

            # ── 재접속 ──────────────────────────────────────
            elif mtype == "rejoin":
                if pid is not None:
                    continue
                name = str(msg.get("name", ""))[:20]
                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None:
                        await _ws_send(websocket, {"type": "error", "msg": "방을 찾을 수 없습니다"})
                        break
                    disconnected = st.get("disconnected", {})
                    matched_pid = None
                    for pk in ("p1", "p2"):
                        if pk in disconnected and st.get("players", {}).get(pk, {}).get("name") == name:
                            matched_pid = pk
                            break
                    if matched_pid is None:
                        await _ws_send(websocket, {"type": "rejoin_failed"})
                        break
                    pid = matched_pid
                    del st["disconnected"][pid]
                    await loop.run_in_executor(None, _write_state, code, st)

                opp = _opponent(pid)
                await _ws_send(websocket, {"type": "rejoined", "player_id": pid,
                                           "room_code": code, "name": name})
                await _ws_send(websocket, {"type": "state", **_state_for(st, pid)})
                if opp in st.get("players", {}):
                    await loop.run_in_executor(None, _push, code, opp,
                        {"type": "opponent_reconnected"})

            # ── 배치 ─────────────────────────────────────────
            elif mtype == "place_ghosts" and pid:
                placements = msg.get("ghosts", [])
                if len(placements) != 8:
                    await _ws_send(websocket, {"type": "error", "msg": "유령 8개를 배치하세요"}); continue
                reds = [g for g in placements if g.get("color") == "red"]
                blues = [g for g in placements if g.get("color") == "blue"]
                if len(reds) != 4 or len(blues) != 4:
                    await _ws_send(websocket, {"type": "error", "msg": "빨강 4, 파랑 4"}); continue
                camp_rows = (4, 5) if pid == "p1" else (0, 1)
                mid_cols = {1, 2, 3, 4}  # 가운데 4열만 허용
                positions = set()
                err = None
                for g in placements:
                    r, c = int(g.get("row", -1)), int(g.get("col", -1))
                    if r not in camp_rows or c not in mid_cols:
                        err = f"잘못된 위치 ({r},{c})"; break
                    if (r, c) in positions:
                        err = f"중복 위치 ({r},{c})"; break
                    positions.add((r, c))
                if err:
                    await _ws_send(websocket, {"type": "error", "msg": err}); continue

                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None or st["phase"] != "placement":
                        await _ws_send(websocket, {"type": "error", "msg": "배치 단계가 아닙니다"}); continue
                    st["players"][pid]["ghosts"] = [
                        {"id": i, "color": g["color"], "row": int(g["row"]),
                         "col": int(g["col"]), "captured": False}
                        for i, g in enumerate(placements)
                    ]
                    st["players"][pid]["ready"] = True
                    both_ready = all(p.get("ready") for p in st["players"].values())
                    if both_ready:
                        st["phase"] = "playing"
                        st["turn"] = random.choice(["p1", "p2"])
                        st["turn_start"] = time.time()
                    await loop.run_in_executor(None, _write_state, code, st)

                opp = _opponent(pid)
                await loop.run_in_executor(None, _push, code, opp, {"type": "opponent_ready"})
                if both_ready:
                    for pk in ("p1", "p2"):
                        await loop.run_in_executor(None, _push, code, pk,
                            {"type": "game_start", "first_turn": st["turn"],
                             "is_my_turn": st["turn"] == pk})
                        await loop.run_in_executor(None, _push, code, pk,
                            {"type": "state", **_state_for(st, pk)})

            # ── 이동 가능 칸 ──────────────────────────────────
            elif mtype == "get_moves" and pid:
                gid = msg.get("ghost_id")
                if gid is None: continue
                st = await loop.run_in_executor(None, _read_state, code)
                if st is None: continue
                moves = _valid_moves(st, pid, int(gid))
                await _ws_send(websocket, {"type": "valid_moves",
                                           "ghost_id": int(gid), "moves": moves})

            # ── 이동 실행 ─────────────────────────────────────
            elif mtype == "move" and pid:
                gid = msg.get("ghost_id")
                direction = msg.get("direction", "")
                if gid is None or not direction: continue

                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None: continue
                    if st["phase"] != "playing" or st["turn"] != pid:
                        await _ws_send(websocket, {"type": "error", "msg": "지금은 이동할 수 없습니다"}); continue
                    result = _execute_move(st, pid, int(gid), direction)
                    if result is None:
                        await _ws_send(websocket, {"type": "error", "msg": "이동 불가"}); continue
                    if st["phase"] != "game_over":
                        st["turn_start"] = time.time()
                    await loop.run_in_executor(None, _write_state, code, st)

                move_msg = {
                    "type": "move_result",
                    "player": result["player"], "ghost_id": result["ghost_id"],
                    "ghost_color": result["ghost_color"],
                    "from_row": result["from_row"], "from_col": result["from_col"],
                    "to_row": result["to_row"], "to_col": result["to_col"],
                    "captured": result["captured"], "escaped": result["escaped"],
                }
                for pk in ("p1", "p2"):
                    if pk in st["players"]:
                        await loop.run_in_executor(None, _push, code, pk, move_msg)
                        await loop.run_in_executor(None, _push, code, pk,
                            {"type": "state", **_state_for(st, pk)})
                if st["phase"] == "game_over":
                    all_g = _all_ghosts(st)
                    w_name = st["players"].get(st["winner"], {}).get("name", "")
                    l_name = st["players"].get(_opponent(st["winner"]), {}).get("name", "")
                    if w_name and l_name and not st.get("is_bot_game"):
                        await loop.run_in_executor(None, _record_result, w_name, l_name, "normal")
                    for pk in ("p1", "p2"):
                        if pk in st["players"]:
                            await loop.run_in_executor(None, _push, code, pk, {
                                "type": "game_over", "you_win": pk == st["winner"],
                                "winner_id": st["winner"], "reason": st["win_reason"],
                                "all_ghosts": all_g,
                            })

            # ── 재경기 ──────────────────────────────────────
            elif mtype == "rematch" and pid:
                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st is None: continue
                    st["phase"] = "placement"; st["turn"] = None
                    st["turn_start"] = None
                    st["winner"] = None; st["win_reason"] = None
                    st["captured_by"] = {"p1": [], "p2": []}
                    st["disconnected"] = {}
                    for pk in list(st["players"].keys()):
                        st["players"][pk]["ghosts"] = []
                        st["players"][pk]["ready"] = False
                    await loop.run_in_executor(None, _write_state, code, st)
                for pk in list(st["players"].keys()):
                    opp_n = st["players"].get(_opponent(pk), {}).get("name", "")
                    camp = [4, 5] if pk == "p1" else [0, 1]
                    await loop.run_in_executor(None, _push, code, pk,
                        {"type": "placement_phase", "opponent_name": opp_n,
                         "my_camp_rows": camp, "rematch": True})
                    await loop.run_in_executor(None, _push, code, pk,
                        {"type": "state", **_state_for(st, pk)})
                # Restart bot if this is a bot game
                if st.get("is_bot_game") and code not in _bot_tasks:
                    task = asyncio.ensure_future(_run_bot(code))
                    _bot_tasks[code] = task

            # ── 의도적 퇴장 ──────────────────────────────────
            elif mtype == "leave" and pid:
                intentional_leave = True
                async with _get_room_lock(code):
                    st = await loop.run_in_executor(None, _read_state, code)
                    if st and st.get("phase") == "playing":
                        opp = _opponent(pid)
                        st["winner"] = opp
                        st["win_reason"] = "opponent_left"
                        st["phase"] = "game_over"
                        st["turn"] = None
                        await loop.run_in_executor(None, _write_state, code, st)
                        w_name = st["players"].get(opp, {}).get("name", "")
                        l_name = st["players"].get(pid, {}).get("name", "")
                        if w_name and l_name and not st.get("is_bot_game"):
                            await loop.run_in_executor(None, _record_result, w_name, l_name, "forfeit")
                        all_g = _all_ghosts(st)
                        for pk in ("p1", "p2"):
                            if pk in st.get("players", {}):
                                await loop.run_in_executor(None, _push, code, pk, {
                                    "type": "game_over", "you_win": pk == st["winner"],
                                    "winner_id": st["winner"], "reason": "opponent_left",
                                    "all_ghosts": all_g,
                                })
                break

            # ── Ping ─────────────────────────────────────────
            elif mtype == "ping":
                await _ws_send(websocket, {"type": "pong"})

    except WebSocketDisconnect:
        pass
    except Exception:
        import traceback; traceback.print_exc()
    finally:
        poll_task.cancel()
        if pid:
            try:
                st = await loop.run_in_executor(None, _read_state, code)
                if st and pid in st.get("players", {}):
                    if not intentional_leave and st.get("phase") in ("playing", "placement"):
                        # 30초 재접속 유예
                        if "disconnected" not in st:
                            st["disconnected"] = {}
                        st["disconnected"][pid] = time.time()
                        await loop.run_in_executor(None, _write_state, code, st)
                        opp = _opponent(pid)
                        if opp in st.get("players", {}):
                            await loop.run_in_executor(None, _push, code, opp,
                                {"type": "opponent_disconnected", "timeout": 30})

                        async def _disconnect_timeout():
                            await asyncio.sleep(30)
                            try:
                                st3 = await loop.run_in_executor(None, _read_state, code)
                                if st3 is None:
                                    return
                                if pid not in st3.get("disconnected", {}):
                                    return  # already reconnected
                                if st3.get("phase") == "playing":
                                    opp3 = _opponent(pid)
                                    st3["winner"] = opp3
                                    st3["win_reason"] = "disconnect_timeout"
                                    st3["phase"] = "game_over"
                                    st3["turn"] = None
                                    await loop.run_in_executor(None, _write_state, code, st3)
                                    w_n = st3["players"].get(opp3, {}).get("name", "")
                                    l_n = st3["players"].get(pid, {}).get("name", "")
                                    if w_n and l_n and not st3.get("is_bot_game"):
                                        await loop.run_in_executor(None, _record_result, w_n, l_n, "disconnect_timeout")
                                    all_g = _all_ghosts(st3)
                                    for pk in ("p1", "p2"):
                                        if pk in st3.get("players", {}):
                                            await loop.run_in_executor(None, _push, code, pk, {
                                                "type": "game_over", "you_win": pk == st3["winner"],
                                                "winner_id": st3["winner"], "reason": "disconnect_timeout",
                                                "all_ghosts": all_g,
                                            })
                                # Clean up disconnected player
                                st3 = await loop.run_in_executor(None, _read_state, code)
                                if st3 and pid in st3.get("disconnected", {}):
                                    del st3["disconnected"][pid]
                                    if pid in st3.get("players", {}):
                                        del st3["players"][pid]
                                    if not st3.get("players"):
                                        await loop.run_in_executor(None, _cleanup, code)
                                    else:
                                        await loop.run_in_executor(None, _write_state, code, st3)
                            except Exception:
                                pass

                        asyncio.ensure_future(_disconnect_timeout())
                    else:
                        # 의도적 퇴장 or waiting/game_over → 즉시 정리
                        del st["players"][pid]
                        opp = _opponent(pid)
                        if not st["players"]:
                            await loop.run_in_executor(None, _cleanup, code)
                        else:
                            await loop.run_in_executor(None, _write_state, code, st)
                            await loop.run_in_executor(None, _push, code, opp,
                                {"type": "opponent_left"})
            except Exception:
                pass
