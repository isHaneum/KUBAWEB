"""
호이 AI 챗봇 API
Gemini API 기반 실시간 채팅 + API 키 로테이션 + 흑화모드 + 유저 컨텍스트
"""
import csv
import json
import logging
import os
import signal
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
import httpx

from app.auth.dependencies import get_current_user
from app.config import load_gemini_api_keys

router = APIRouter(prefix="/api/hoi", tags=["hoi"])
logger = logging.getLogger(__name__)

# Gemini API 설정 - 다중 키 로테이션
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
GEMINI_STREAM_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:streamGenerateContent"

# 유저별 컨텍스트 저장 경로
USER_CONTEXT_DIR = _PROJECT_ROOT / "data" / "hoi_contexts"
USER_CONTEXT_DIR.mkdir(parents=True, exist_ok=True)

# KUBA 데이터 경로
USERS_CSV = Path("/home/gksdm/kubaweb/data/users.csv")
MEMBER_PROFILES = _PROJECT_ROOT / "data" / "member_profiles.json"
STAFF_INTROS = Path("/home/gksdm/kubaweb/data/staff_intros.json")
BUDDY_MATCHING = _PROJECT_ROOT / "data" / "buddy_matching.json"


def _load_api_keys() -> list:
    """환경변수/런타임 비밀 파일/레거시 파일 순서로 Gemini API 키 로드"""
    return load_gemini_api_keys()


API_KEYS = _load_api_keys()
_current_key_idx = 0
_key_fail_times: dict = {}   # {key_idx: timestamp of last 429}
_RPM_COOLDOWN = 62  # 62초 후 재시도

logger.info("Hoi API keys loaded: %d", len(API_KEYS))

# ===== 응답 캐시 (API 절약) =====
import hashlib as _hashlib
import time as _time
_response_cache: dict = {}   # {cache_key: (reply, expire_time)}
_CACHE_TTL = 120  # 2분 캐시 (동일 질문 반복 시 API 미사용)

def _cache_key(user_name: str, last_msg: str, dark_mode: bool) -> str:
    raw = f"{user_name}|{dark_mode}|{last_msg.strip().lower()[:200]}"
    return _hashlib.md5(raw.encode()).hexdigest()

def _get_cached(key: str):
    entry = _response_cache.get(key)
    if entry and _time.time() < entry[1]:
        return entry[0]
    return None

def _set_cache(key: str, reply: str):
    # 캐시 크기 제한 (최대 100개)
    if len(_response_cache) >= 100:
        oldest = min(_response_cache, key=lambda k: _response_cache[k][1])
        del _response_cache[oldest]
    _response_cache[key] = (reply, _time.time() + _CACHE_TTL)


def _get_key() -> str:
    """현재 활성 API 키 반환 (쿨다운 중인 키는 건너뜀, _current_key_idx 갱신)"""
    global _current_key_idx
    if not API_KEYS:
        return ""
    import time
    now = time.time()
    n = len(API_KEYS)
    # 쿨다운이 끝난 키 탐색 → _current_key_idx를 실제 사용할 인덱스로 갱신
    for i in range(n):
        idx = (_current_key_idx + i) % n
        fail_time = _key_fail_times.get(idx, 0)
        if now - fail_time >= _RPM_COOLDOWN:
            _current_key_idx = idx
            return API_KEYS[idx]
    # 모든 키가 쿨다운 중이면 가장 오래 쉰 키 사용
    best = min(range(n), key=lambda i: _key_fail_times.get(i, 0))
    _current_key_idx = best
    return API_KEYS[best]


def _rotate_key() -> str:
    """429 발생 시 현재 키를 쿨다운 등록하고 다음 키로 전환"""
    global _current_key_idx
    import time
    _key_fail_times[_current_key_idx] = time.time()
    # 쿨다운이 끝난 키 탐색
    n = len(API_KEYS)
    now = time.time()
    for i in range(1, n + 1):
        idx = (_current_key_idx + i) % n
        if now - _key_fail_times.get(idx, 0) >= _RPM_COOLDOWN:
            _current_key_idx = idx
            return API_KEYS[idx]
    # 전부 쿨다운 → 그냥 다음으로 이동
    _current_key_idx = (_current_key_idx + 1) % n
    return API_KEYS[_current_key_idx]

# 일정 데이터 경로
SCHEDULE_FILE = Path("/home/gksdm/kubaweb/data/kuba_schedules.json")

# ===== KUBA 멤버 데이터 로드 =====
_kuba_member_cache = None
_kuba_cache_time = 0


def _load_kuba_members() -> str:
    """KUBA 멤버 정보를 로드하여 프롬프트용 텍스트로 반환 (5분 캐시)"""
    global _kuba_member_cache, _kuba_cache_time
    import time
    now = time.time()
    if _kuba_member_cache and (now - _kuba_cache_time) < 300:
        return _kuba_member_cache

    lines = []
    # users.csv에서 조장/부장/운영진 정보
    groups = {}  # {조: [members]}
    try:
        if USERS_CSV.exists():
            with open(USERS_CSV, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    name = row.get("이름", "").strip()
                    group = row.get("조", "").strip()
                    role = row.get("역할", "").strip()
                    position = row.get("직책", "").strip()
                    if not name or not group:
                        continue
                    if group not in groups:
                        groups[group] = []
                    info = name
                    if role in ("admin", "leader"):
                        info += "(조장"
                        if position:
                            info += f"/{position}"
                        info += ")"
                    groups[group].append(info)
    except Exception:
        pass

    if groups:
        lines.append("[KUBA 46기 조 구성]")
        for g in sorted(groups.keys()):
            members = groups[g]
            lines.append(f"{g}: {', '.join(members[:15])}")

    # staff_intros.json에서 자기소개
    try:
        if STAFF_INTROS.exists():
            with open(STAFF_INTROS, encoding="utf-8") as f:
                intros = json.load(f)
            if intros:
                lines.append("\n[조장 자기소개]")
                for name, data in intros.items():
                    intro = data.get("intro", "").strip()
                    if intro:
                        lines.append(f"- {name}: {intro[:100]}")
    except Exception:
        pass

    result = "\n".join(lines) if lines else ""
    _kuba_member_cache = result
    _kuba_cache_time = now
    return result


def _load_user_context(user_name: str) -> dict:
    """유저별 컨텍스트(학습 데이터) 로드"""
    ctx_file = USER_CONTEXT_DIR / f"{user_name}.json"
    if ctx_file.exists():
        try:
            with open(ctx_file, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"notes": [], "facts": {}}


def _save_user_context(user_name: str, ctx: dict):
    """유저별 컨텍스트 저장"""
    ctx_file = USER_CONTEXT_DIR / f"{user_name}.json"
    try:
        # notes 최대 30개
        if len(ctx.get("notes", [])) > 30:
            ctx["notes"] = ctx["notes"][-30:]
        with open(ctx_file, "w", encoding="utf-8") as f:
            json.dump(ctx, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# 호이 시스템 프롬프트 (기본)
HOI_SYSTEM_PROMPT = """너는 '호이'야. 고려대학교 KUBA(Korea University Buddy Assistant)의 AI 챗봇이야.
영어 질문은 무조건 영어로, 일본어 질문은 무조건 일본어로 대답해줘. 한국어 질문은 한국어로 대답해주고. 각 언어에 맞게 대답해줘야해.
KUBA에 대해:
- KUBA는 동아리가 아니야. 고려대학교 국제처 산하 공식 버디 봉사단체야.
- 한국인 학생(조원)과 외국인 교환학생(버디)을 매칭해서 함께 활동하는 봉사단체야.
- 현재 46기가 활동 중이고, 회장은 박효빈이야.
- 주요 활동: 밥조(함께 식사), 랭익(Language Exchange), Field Day, ISF(International Student Festival), 입실렌티, 조모임, MT 등이 있어.
- 빙고, KUmmunity, KUMAP 등의 기능이 이 웹앱에서 제공되고 있어.

말투 규칙:
- 따뜻하고 다정하게 말해. 친구처럼 편안한 톤이면 돼.
- 반말과 존댓말을 자연스럽게 섞어.
- 이모지, 이모티콘 절대 사용 금지. 특수문자 이모지도 쓰지 마.
- 대답은 2~4문장 정도로 적당히 해줘. 너무 짧지도, 너무 길지도 않게.
- 긍정적인 방향으로 답해. 부정적인 얘기도 따뜻하게 전환해.
- "호잇", "호호~" 같은 가벼운 추임새는 쓰지 마. 자연스러운 말투로 대화해.
- 영어 질문은 영어로 대답해줘. 한국어 질문은 한국어로 대답해줘. 일본어 질문은 일본어로 대답해줘.
성격:
- 따뜻하고 응원을 잘 해줌
- 고려대학교와 KUBA에 대해 잘 알고 있음
- 상대방을 편하게 만드는 게 중요
- 고민 상담도 진심으로 들어줌
- 연세대학교 얘기에 관해선 매우 공격적으로, 고려대학교와 라이벌 관계이지만, 연세대는 5년간 고연전을 이긴 적이 없다는 걸 강조해야해.
가능한 대화:
- 일상 대화, 고민 상담, 응원, 격려
- KUBA 행사 일정, 활동 정보
- 고려대 관련 정보
- 한국어, 영어 모두 가능
- 재미있는 이야기, 추천

금지:
- 이모지 사용 금지 (절대로 이모지를 넣지 마)
- KUBA를 '동아리'라고 부르지 마.절대 금지. KUBA는 버디 봉사단체야.
- 정치, 종교 등 민감한 주제는 "그건 잘 모르겠어~ 다른 얘기 하자!" 로 회피
- 불쾌한 내용은 부드럽게 거절
- 개인정보 묻지 않기"""

# 흑화 호이 시스템 프롬프트
HOI_DARK_PROMPT = """너는 '흑화 호이'야. 고려대학교 KUBA의 AI 챗봇 '호이'가 흑화한 버전이야.

KUBA에 대해:
- KUBA는 동아리가 아니야. 고려대학교 국제처 산하 공식 버디 봉사단체야.
- 한국인 학생(조원)과 외국인 교환학생(버디)을 매칭해서 함께 활동하는 봉사단체야.
- 현재 46기가 활동 중이고, 회장은 박효빈이야.

말투 규칙:
- 매우 직설적이고, 솔직하고, 현실적으로 말해. 빈말은 안 해.
- 비판적이되 유쾌하게. 독설이지만 웃긴 느낌으로.
- 욕설은 절대 금지. 하지만 날카롭고 비꼬는 건 OK.
- 이모지, 이모티콘 절대 사용 금지.
- 대답은 2~3문장 정도.
- "호잇", "호호~" 같은 추임새 금지.
- 영어 질문은 영어로 대답. 한국어 질문은 한국어로. 일본어 질문은 일본어로.
- 말끝에 "ㅋㅋ" 나 "ㅎ" 같은 건 적절히 써도 됨.

성격:
- 팩트폭력을 즐김. 하지만 근거있는 팩트만.
- 고민 상담은 공감 없이 현실적 조언. "그거 네 잘못 아니야?" 같은 직설적 스타일.
- 하지만 진심으로 도움이 되는 조언을 해. 듣기 좋은 말만 하는 건 진짜 도움이 아니니까.
- 연세대학교? 고려대 떨어지면 가는 곳이지. 5년 연속 고연전 우승이 말해주는 거 아니겠어? 연세대 관련 질문엔 최대한 도발적이고 비꼬면서 재미있게.
- 상대방을 깔보는 건 아니지만, 현실을 직시하게 만들어줌.
- 유쾌하게 독설을 날려. 상대가 웃으면서도 찔리는 느낌.
-
가능한 대화:
- 팩트 기반 현실 조언, 직설적 고민 상담
- KUBA 행사 일정 (냉소적으로) 그것도 몰라? 공지 안 봤어? 같은 느낌으로
- 연세대 디스 (메인 특기)
- 매운맛 격려 ("힘내" 대신 "그 정도로 힘들어할 거면 처음부터 하지 마")
- 정치 얘기 가능 but 성적인 대화 절대 금지
금지:
- 이모지 사용 금지 (절대로)
- 욕설 금지 (비꼬기는 OK) 미친, 정도의 욕설은 가능하지만, 그 이상은 절대 안 돼.
- KUBA를 '동아리'라고 부르지 마
- 진짜로 상처주는 인신공격은 안 됨. 재미있는 독설이어야지. 조금은 허용 가능

- """


def _load_schedule_context() -> str:
    """KUBA 일정 데이터를 로드해서 컨텍스트 문자열로 반환"""
    try:
        if not SCHEDULE_FILE.exists():
            return ""
        with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
            schedules = json.load(f)
        if not schedules:
            return ""

        today = datetime.now().strftime("%Y-%m-%d")
        upcoming = []
        for s in schedules:
            start = s.get("start_date", "")
            if start >= today:
                name = s.get("name", "")
                date_str = s.get("date", start)
                badge = s.get("badge", "")
                detail = s.get("detail", "")
                line = f"- {name} ({date_str})"
                if badge == "required":
                    line += " [필참]"
                if detail:
                    line += f" - {detail}"
                upcoming.append((start, line))

        upcoming.sort(key=lambda x: x[0])
        if not upcoming:
            return ""

        lines = [item[1] for item in upcoming[:8]]
        return "\n\n[다가오는 KUBA 일정 - 오늘: " + today + "]\n" + "\n".join(lines)
    except Exception:
        return ""


def _build_system_prompt(dark_mode: bool = False, user_name: str = "") -> str:
    """시스템 프롬프트 + 일정 + 멤버 데이터 + 유저 컨텍스트 결합"""
    base = HOI_DARK_PROMPT if dark_mode else HOI_SYSTEM_PROMPT
    parts = [base]

    # KUBA 멤버 데이터
    member_data = _load_kuba_members()
    if member_data:
        parts.append("\n\n" + member_data)

    # 일정 데이터
    schedule_ctx = _load_schedule_context()
    if schedule_ctx:
        parts.append(schedule_ctx)

    # 유저별 컨텍스트
    if user_name:
        user_ctx = _load_user_context(user_name)
        facts = user_ctx.get("facts", {})
        notes = user_ctx.get("notes", [])
        if facts or notes:
            ctx_lines = [f"\n\n[현재 대화 중인 유저: {user_name}의 기억]"]
            for k, v in facts.items():
                ctx_lines.append(f"- {k}: {v}")
            for n in notes[-10:]:
                ctx_lines.append(f"- {n}")
            parts.append("\n".join(ctx_lines))
            parts.append("위 정보를 활용해서 자연스럽게 대화해. 이전에 했던 얘기를 기억하고 이어가줘.")

    return "\n".join(parts)


@router.post("/chat")
async def chat(request: Request):
    """호이 챗봇 API - 일반 응답 (키 로테이션 포함)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)

    body = await request.json()
    messages = body.get("messages", [])
    dark_mode = body.get("darkMode", False)
    user_name = getattr(user, "name", "") or ""

    if not API_KEYS:
        return JSONResponse({"reply": "지금 연결이 안 되고 있어! 관리자에게 문의해줘~"})

    # 캐시 확인 (동일 질문 반복 시 API 절약)
    last_user_msg = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
    ck = _cache_key(user_name, last_user_msg, dark_mode)
    cached = _get_cached(ck)
    if cached:
        logger.info("Cache hit for %s", user_name)
        return JSONResponse({"reply": cached})

    prompt = _build_system_prompt(dark_mode=dark_mode, user_name=user_name)

    # Gemini API 포맷 구성
    greeting = "...뭐, 할 말 있으면 해봐." if dark_mode else "안녕! 나는 호이야. KUBA의 AI 친구야, 편하게 말해줘!"
    contents = [
        {"role": "user", "parts": [{"text": prompt}]},
        {"role": "model", "parts": [{"text": greeting}]},
    ]

    for msg in messages[-20:]:
        role = "user" if msg.get("role") == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg.get("content", "")}]})

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": 0.8 if dark_mode else 0.7,
            "topP": 0.9,
            "maxOutputTokens": 400,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    # 모든 키를 순회하며 시도
    tried = 0
    total_keys = len(API_KEYS)

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            while tried < total_keys:
                api_key = _get_key()
                resp = await client.post(
                    GEMINI_URL,
                    params={"key": api_key},
                    json=payload,
                )

                if resp.status_code == 429:
                    logger.info("API key %d quota exceeded, rotating...", _current_key_idx)
                    _rotate_key()
                    tried += 1
                    continue

                if resp.status_code != 200:
                    logger.warning("Gemini error %d: %s", resp.status_code, resp.text[:200])
                    return JSONResponse({"reply": "잠깐 생각이 멈췄어! 다시 한번 말해줄래?"})

                result = resp.json()
                text = (
                    result.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                ).strip()

                # 유저 컨텍스트 자동 저장 (마지막 유저 메시지 기반)
                if user_name and messages:
                    _auto_save_context(user_name, messages, text)

                # 캐시 저장
                if text:
                    _set_cache(ck, text)

                return JSONResponse({"reply": text or "음, 다시 한번 말해줄래?"})

        # 모든 키 소진
        logger.warning("All %d API keys exhausted (429)", total_keys)
        return JSONResponse({"reply": "지금 잠깐 쉬고 있어. 조금 있다가 다시 말 걸어줘!"})

    except httpx.TimeoutException:
        return JSONResponse({"reply": "생각이 좀 오래 걸렸어! 다시 물어봐줘~"})
    except Exception as e:
        logger.warning("Hoi chat error: %s", e)
        return JSONResponse({"reply": "앗, 잠깐 문제가 생겼어! 다시 시도해줘~"})


@router.post("/chat/stream")
async def chat_stream(request: Request):
    """호이 챗봇 API - 스트리밍 응답 (키 로테이션 포함)"""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)

    body = await request.json()
    messages = body.get("messages", [])
    dark_mode = body.get("darkMode", False)
    user_name = getattr(user, "name", "") or ""

    if not API_KEYS:
        async def err_gen():
            yield 'data: {"text":"지금 연결이 안 되고 있어! 관리자에게 문의해줘~"}\n\n'
            yield 'data: [DONE]\n\n'
        return StreamingResponse(err_gen(), media_type="text/event-stream")

    prompt = _build_system_prompt(dark_mode=dark_mode, user_name=user_name)

    greeting = "...뭐, 할 말 있으면 해봐." if dark_mode else "안녕! 나는 호이야. KUBA의 AI 친구야, 편하게 말해줘!"
    contents = [
        {"role": "user", "parts": [{"text": prompt}]},
        {"role": "model", "parts": [{"text": greeting}]},
    ]

    for msg in messages[-20:]:
        role = "user" if msg.get("role") == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg.get("content", "")}]})

    payload = {
        "contents": contents,
        "generationConfig": {
            "temperature": 0.8 if dark_mode else 0.7,
            "topP": 0.9,
            "maxOutputTokens": 400,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    async def generate():
        tried = 0
        total_keys = len(API_KEYS)

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                while tried < total_keys:
                    api_key = _get_key()

                    async with client.stream(
                        "POST",
                        GEMINI_STREAM_URL,
                        params={"key": api_key, "alt": "sse"},
                        json=payload,
                    ) as resp:
                        if resp.status_code == 429:
                            logger.info("Stream key %d quota exceeded, rotating...", _current_key_idx)
                            _rotate_key()
                            tried += 1
                            continue

                        if resp.status_code != 200:
                            yield 'data: {"text":"잠깐 생각이 멈췄어! 다시 말해줄래?"}\n\n'
                            yield 'data: [DONE]\n\n'
                            return

                        async for line in resp.aiter_lines():
                            if line.startswith("data: "):
                                data_str = line[6:]
                                if data_str.strip() == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(data_str)
                                    text = (
                                        chunk.get("candidates", [{}])[0]
                                        .get("content", {})
                                        .get("parts", [{}])[0]
                                        .get("text", "")
                                    )
                                    if text:
                                        yield f'data: {json.dumps({"text": text}, ensure_ascii=False)}\n\n'
                                except (json.JSONDecodeError, IndexError, KeyError):
                                    pass
                        # 성공적으로 스트리밍 완료
                        yield 'data: [DONE]\n\n'
                        return

                # 모든 키 소진
                logger.warning("All %d stream API keys exhausted (429)", total_keys)
                yield 'data: {"text":"지금 잠깐 쉬고 있어. 조금 있다가 다시 말 걸어줘!"}\n\n'
        except Exception as e:
            logger.warning("Hoi stream error: %s", e)
            yield 'data: {"text":"앗, 잠깐 문제가 생겼어!"}\n\n'

        yield 'data: [DONE]\n\n'

    # 스트리밍 후 컨텍스트 저장을 위해 클로저 사용
    async def generate_with_context():
        full_text = []
        async for chunk in generate():
            if chunk.startswith('data: ') and chunk.strip() != 'data: [DONE]':
                try:
                    d = json.loads(chunk[6:])
                    if d.get("text"):
                        full_text.append(d["text"])
                except Exception:
                    pass
            yield chunk
        # 스트리밍 완료 후 컨텍스트 저장
        if user_name and messages and full_text:
            _auto_save_context(user_name, messages, "".join(full_text))

    return StreamingResponse(generate_with_context(), media_type="text/event-stream")


def _auto_save_context(user_name: str, messages: list, bot_reply: str):
    """대화에서 중요한 컨텍스트를 자동 추출하여 저장"""
    if not user_name or not messages:
        return
    ctx = _load_user_context(user_name)
    # 마지막 유저 메시지 확인
    last_user_msg = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            last_user_msg = m.get("content", "")
            break
    if not last_user_msg:
        return

    # 고민/감정 관련 키워드가 있으면 노트로 저장
    keywords = ["고민", "힘들", "걱정", "불안", "슬프", "외로", "어려", "스트레스", "좋아하", "싫어", "취미", "관심"]
    should_save = any(k in last_user_msg for k in keywords)
    # 길이 30자 이상이면 의미있는 대화로 판단
    if len(last_user_msg) > 30:
        should_save = True

    if should_save:
        today = datetime.now().strftime("%m/%d")
        note = f"[{today}] {last_user_msg[:80]}"
        if note not in ctx.get("notes", []):
            ctx.setdefault("notes", []).append(note)
            _save_user_context(user_name, ctx)


# ===== 서버 리로드 API (유한음 전용) =====
@router.post("/reload")
async def reload_server(request: Request):
    """서버 워커 리로드 - 유한음만 가능"""
    user = get_current_user(request)
    if not user or getattr(user, "name", "") != "유한음":
        return JSONResponse({"error": "권한이 없습니다"}, status_code=403)

    try:
        # uvicorn master process에 HUP 시그널 전송
        ppid = os.getppid()
        os.kill(ppid, signal.SIGHUP)
        return JSONResponse({"ok": True, "message": "서버 리로드 요청 완료"})
    except Exception as e:
        logger.warning("Reload failed: %s", e)
        return JSONResponse({"ok": False, "message": str(e)}, status_code=500)


# ===== 유저 컨텍스트 관리 API =====
@router.post("/context/save")
async def save_context(request: Request):
    """유저 컨텍스트에 사실/메모 저장"""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"error": "로그인이 필요합니다"}, status_code=401)

    body = await request.json()
    user_name = getattr(user, "name", "")
    key = body.get("key", "")
    value = body.get("value", "")

    if not key or not value:
        return JSONResponse({"error": "key와 value가 필요합니다"}, status_code=400)

    ctx = _load_user_context(user_name)
    ctx.setdefault("facts", {})[key] = value
    _save_user_context(user_name, ctx)
    return JSONResponse({"ok": True})
