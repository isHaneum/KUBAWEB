"""
오늘의 운세 API - ohaasa.thekipa.com 데이터 활용
하루 한 번만 외부 API를 호출하고 캐싱
Gemini API를 통한 영어 번역 지원
"""
import asyncio
import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
import httpx
from pydantic import BaseModel

from app.auth.dependencies import User, get_current_user

try:
    from app.config import DATA_DIR, load_primary_gemini_api_key
except ImportError:
    DATA_DIR = Path("data")
    def load_primary_gemini_api_key() -> str:
        return os.environ.get("KUBA_GEMINI_API_KEY", "").strip()

router = APIRouter(prefix="/api/fortune", tags=["fortune"])
logger = logging.getLogger(__name__)

CACHE_FILE = DATA_DIR / "fortune_cache.json"
TRANSLATE_CACHE_FILE = DATA_DIR / "fortune_translate_cache.json"
PREFERENCE_FILE = DATA_DIR / "fortune_preferences.json"
PREFERENCE_LOCK_FILE = DATA_DIR / "fortune_preferences.lock"
FREE_HOROSCOPE_DAILY_URL = "https://freehoroscopeapi.com/api/v1/get-horoscope/daily"
FORTUNE_CACHE_KEEP_DATES = 5
_fortune_fetch_lock = asyncio.Lock()
_fortune_translate_lock = asyncio.Lock()
_preference_cache_lock = threading.RLock()

# Gemini API key
GEMINI_API_KEY = load_primary_gemini_api_key()
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"

# 별자리 ID 매핑 (ohaasa 순서 → ID)
ZODIAC_MAP = {
    "양자리": "aries", "황소자리": "taurus", "쌍둥이자리": "gemini",
    "게자리": "cancer", "사자자리": "leo", "처녀자리": "virgo",
    "천칭자리": "libra", "전갈자리": "scorpio", "궁수자리": "sagittarius",
    "사수자리": "sagittarius",
    "염소자리": "capricorn", "물병자리": "aquarius", "물고기자리": "pisces",
}

ZODIAC_EN = {
    "aries": "Aries", "taurus": "Taurus", "gemini": "Gemini",
    "cancer": "Cancer", "leo": "Leo", "virgo": "Virgo",
    "libra": "Libra", "scorpio": "Scorpio", "sagittarius": "Sagittarius",
    "capricorn": "Capricorn", "aquarius": "Aquarius", "pisces": "Pisces",
}

ZODIAC_KO = {
    "aries": "양자리", "taurus": "황소자리", "gemini": "쌍둥이자리",
    "cancer": "게자리", "leo": "사자자리", "virgo": "처녀자리",
    "libra": "천칭자리", "scorpio": "전갈자리", "sagittarius": "사수자리",
    "capricorn": "염소자리", "aquarius": "물병자리", "pisces": "물고기자리",
}

ZODIAC_SYM = {
    "aries": "\u2648", "taurus": "\u2649", "gemini": "\u264A",
    "cancer": "\u264B", "leo": "\u264C", "virgo": "\u264D",
    "libra": "\u264E", "scorpio": "\u264F", "sagittarius": "\u2650",
    "capricorn": "\u2651", "aquarius": "\u2652", "pisces": "\u2653",
}

ZODIAC_RANGE = {
    "aries": "3/21-4/19", "taurus": "4/20-5/20", "gemini": "5/21-6/20",
    "cancer": "6/21-7/22", "leo": "7/23-8/22", "virgo": "8/23-9/22",
    "libra": "9/23-10/22", "scorpio": "10/23-11/21", "sagittarius": "11/22-12/21",
    "capricorn": "12/22-1/19", "aquarius": "1/20-2/18", "pisces": "2/19-3/20",
}
ZODIAC_ORDER = list(ZODIAC_EN.keys())


class FortunePreferenceUpdate(BaseModel):
    sign_id: str


def _preference_key(user: User) -> str:
    return f"{user.group.strip()}|{user.name.strip().casefold()}|{user.role}"


def _read_preferences() -> dict:
    if not PREFERENCE_FILE.exists():
        return {"preferences": {}}
    try:
        with open(PREFERENCE_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return {"preferences": {}}
    if not isinstance(data, dict) or not isinstance(data.get("preferences"), dict):
        return {"preferences": {}}
    return data


@contextmanager
def _preference_file_lock(timeout: float = 8.0):
    """여러 워커가 동시에 별자리를 저장해도 JSON이 유실되지 않게 한다."""
    PREFERENCE_LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    fd = None
    while fd is None:
        try:
            fd = os.open(PREFERENCE_LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()}\n".encode())
        except FileExistsError:
            try:
                if time.time() - PREFERENCE_LOCK_FILE.stat().st_mtime > 30:
                    PREFERENCE_LOCK_FILE.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError("fortune preference lock timeout")
            time.sleep(0.03)
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
        PREFERENCE_LOCK_FILE.unlink(missing_ok=True)


def _write_preferences(data: dict) -> None:
    PREFERENCE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{PREFERENCE_FILE}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, PREFERENCE_FILE)
    finally:
        temp_path.unlink(missing_ok=True)


def get_saved_sign(user: User) -> str | None:
    with _preference_cache_lock:
        value = _read_preferences().get("preferences", {}).get(_preference_key(user), {})
    sign_id = value.get("sign_id") if isinstance(value, dict) else None
    return sign_id if sign_id in ZODIAC_EN else None


def save_sign(user: User, sign_id: str) -> None:
    if sign_id not in ZODIAC_EN:
        raise ValueError("invalid zodiac sign")
    with _preference_cache_lock, _preference_file_lock():
        data = _read_preferences()
        data.setdefault("preferences", {})[_preference_key(user)] = {
            "sign_id": sign_id,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        _write_preferences(data)


@router.get("/preference")
async def get_fortune_preference(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    return {"sign_id": get_saved_sign(user)}


@router.put("/preference")
async def update_fortune_preference(payload: FortunePreferenceUpdate, request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    if payload.sign_id not in ZODIAC_EN:
        raise HTTPException(status_code=400, detail="올바르지 않은 별자리입니다.")
    await asyncio.to_thread(save_sign, user, payload.sign_id)
    return {"success": True, "sign_id": payload.sign_id}


def parse_fortune_text(ko_text: str):
    """ohaasa의 ko 텍스트에서 운세 메시지와 행운 아이템 분리"""
    stack = [[]]
    luckies = []
    for ch in ko_text:
        if ch == '<':
            stack.append([])
        elif ch == '>' and len(stack) >= 2:
            luckies.append(''.join(stack.pop()))
        else:
            stack[-1].append(ch)
    description = ''.join(stack[-1]).strip()
    # 쉼표/마침표로 끊어진 문장 분리
    description = re.sub(r'\s+', ' ', description).strip()
    return description, luckies


def load_cache() -> dict:
    """날짜별 운세 캐시 로드. 기존 단일 날짜 형식도 자동으로 읽는다."""
    if CACHE_FILE.exists():
        try:
            raw = json.loads(CACHE_FILE.read_text(encoding='utf-8'))
            if isinstance(raw.get("entries"), dict):
                return raw
            if raw.get("date") and raw.get("data"):
                cache_date = str(raw["date"])
                return {
                    "version": 2,
                    "entries": {
                        cache_date: {
                            "actual_date": cache_date,
                            "data": raw["data"],
                            "provider": raw.get("provider", "ohaasa"),
                        }
                    },
                }
        except (json.JSONDecodeError, IOError):
            pass
    return {"version": 2, "entries": {}}


def save_cache(data: dict):
    """요청 날짜별 캐시를 저장하고 최근 날짜만 유지한다."""
    requested_date = str(data.get("date", "")).strip()
    if not requested_date or not data.get("data"):
        return
    cache = load_cache()
    entries = cache.setdefault("entries", {})
    entries[requested_date] = {
        "actual_date": str(data.get("actual_date") or requested_date),
        "data": data["data"],
        "provider": data.get("provider", "ohaasa"),
    }
    for old_key in sorted(entries)[:-FORTUNE_CACHE_KEEP_DATES]:
        del entries[old_key]
    cache["version"] = 2
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding='utf-8')


def get_cached_fortune(cache: dict, requested_date: str) -> tuple | None:
    entry = cache.get("entries", {}).get(requested_date)
    if not entry or not entry.get("data"):
        return None
    provider = entry.get("provider", "ohaasa")
    source = {
        "freehoroscopeapi": "free-cache",
        "translate-cache": "translate-cache",
    }.get(provider, "cache")
    return entry["data"], entry.get("actual_date", requested_date), source


def get_latest_cached_fortune(cache: dict) -> tuple | None:
    entries = cache.get("entries", {})
    available = sorted(key for key, value in entries.items() if value.get("data"))
    if not available:
        return None
    key = available[-1]
    entry = entries[key]
    return entry["data"], entry.get("actual_date", key), "stale-cache"


def load_translate_cache() -> dict:
    """Returns {date_str: {sign_id: {"d": desc_en, "l": [lucky_en]}}} — multi-date cache"""
    if TRANSLATE_CACHE_FILE.exists():
        try:
            raw = json.loads(TRANSLATE_CACHE_FILE.read_text(encoding='utf-8'))
            # Migrate old format: {"date": "YYYYMMDD", "translations": {sign_id: str}}
            if "date" in raw and "translations" in raw:
                return {raw["date"]: {k: {"d": v, "l": []} for k, v in raw["translations"].items()}}
            return raw
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_translate_cache(date_str: str, translations: dict):
    cache = load_translate_cache()
    cache[date_str] = translations
    # Keep only last 3 dates
    keys = sorted(cache.keys())
    for old_key in keys[:-3]:
        del cache[old_key]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    TRANSLATE_CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding='utf-8')


def format_display_date(date_str: str | None) -> tuple[str, str]:
    months_en = ["January", "February", "March", "April", "May", "June",
                 "July", "August", "September", "October", "November", "December"]
    if not date_str:
        return "", ""

    try:
        d = date(int(date_str[:4]), int(date_str[4:6]), int(date_str[6:8]))
        display_ko = f"{d.year}년 {d.month}월 {d.day}일"
        display_en = f"{months_en[d.month-1]} {d.day}, {d.year}"
        return display_ko, display_en
    except Exception:
        return date_str, date_str


def build_translate_cache_fallback(requested_date_str: str) -> tuple[list | None, str | None]:
    """영문 번역 캐시만 남아 있을 때 최소한의 복구용 운세 데이터를 생성."""
    cache = load_translate_cache()
    available_dates = sorted(key for key, value in cache.items() if value)
    if not available_dates:
        return None, None

    chosen_date = None
    if requested_date_str in cache and cache[requested_date_str]:
        chosen_date = requested_date_str
    else:
        older_or_equal = [key for key in available_dates if key <= requested_date_str]
        chosen_date = older_or_equal[-1] if older_or_equal else available_dates[-1]

    translations = cache.get(chosen_date) or {}
    result = []
    for idx, (sign_id, translated) in enumerate(translations.items()):
        if isinstance(translated, str):
            desc_en = translated.strip()
            lucky_en = []
        else:
            desc_en = str(translated.get("d", "")).strip()
            lucky_en = [str(item).strip() for item in translated.get("l", []) if str(item).strip()]

        if sign_id not in ZODIAC_EN:
            continue

        # 한국어 원문이 없을 때는 영문 설명을 그대로 보여줘도 UI가 깨지지 않게 둔다.
        result.append({
            "rank": idx + 1,
            "sign_id": sign_id,
            "sign_name": ZODIAC_KO.get(sign_id, ""),
            "sign_en": ZODIAC_EN.get(sign_id, ""),
            "sign_sym": ZODIAC_SYM.get(sign_id, ""),
            "sign_range": ZODIAC_RANGE.get(sign_id, ""),
            "description": desc_en,
            "description_en": desc_en,
            "lucky_items": lucky_en,
            "lucky_items_en": lucky_en,
            "jp": "",
        })

    return (result or None), chosen_date


def build_provider_name(source: str) -> str:
    if source in {"free-api", "free-cache"}:
        return "freehoroscopeapi.com"
    return "ohaasa.thekipa.com"


def source_has_ranking(source: str) -> bool:
    return source not in {"free-api", "free-cache"}


def build_source_warning(source: str, requested_date: str, actual_date: str | None) -> str | None:
    if source == "free-api" and actual_date:
        return f"기존 운세 제공처가 응답하지 않아 무료 공개 별자리 API({actual_date}) 데이터를 표시합니다. 순위 정보는 제공되지 않습니다."
    if source == "free-cache" and actual_date:
        return f"무료 공개 별자리 API 캐시({actual_date}) 데이터를 표시합니다. 순위 정보는 제공되지 않습니다."
    if source == "upstream-fallback" and actual_date and actual_date != requested_date:
        return f"외부 운세 제공처에 {requested_date} 데이터가 아직 없어 {actual_date} 기준 데이터를 표시합니다."
    if source == "stale-cache" and actual_date:
        return f"외부 운세 제공처가 응답하지 않아 마지막 성공 캐시({actual_date})를 표시합니다."
    if source == "translate-cache" and actual_date:
        return f"외부 운세 제공처와 원본 캐시를 사용할 수 없어 번역 캐시({actual_date}) 기반 복구 데이터를 표시합니다."
    return None


async def translate_fortunes_with_gemini(fortunes: list, date_str: str) -> dict:
    """동시 요청도 날짜당 한 번만 번역 API를 호출한다."""
    if not GEMINI_API_KEY:
        return {}
    cache = load_translate_cache()
    if date_str in cache and cache[date_str]:
        return cache[date_str]
    async with _fortune_translate_lock:
        cache = load_translate_cache()
        if date_str in cache and cache[date_str]:
            return cache[date_str]
        return await _translate_fortunes_with_gemini_uncached(fortunes, date_str)


async def _translate_fortunes_with_gemini_uncached(fortunes: list, date_str: str) -> dict:
    """Gemini API로 12개 별자리 운세를 영어 번역 (description + lucky_items)"""
    if not GEMINI_API_KEY:
        return {}

    # 캐시 확인
    cache = load_translate_cache()
    if date_str in cache and cache[date_str]:
        return cache[date_str]

    # 번역할 텍스트 준비: sign_id|||description|||lucky1,lucky2
    lines = []
    for f in fortunes:
        luckies = ",".join(f.get("lucky_items", []))
        lines.append(f"{f['sign_id']}|||{f['description']}|||{luckies}")
    joined = "\n".join(lines)

    prompt = (
        "Translate each Korean horoscope fortune into natural, fluent English. "
        "Format: sign_id|||translated_description|||translated_lucky_items (comma-separated). "
        "If there are no lucky items, leave the last field empty. "
        "Do NOT add extra text, numbering, or explanation. One line per sign.\n\n" + joined
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                GEMINI_URL,
                params={"key": GEMINI_API_KEY},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.3},
                },
            )
            if resp.status_code != 200:
                logger.warning("Gemini API error: %s %s", resp.status_code, resp.text[:200])
                return {}

            result = resp.json()
            text = result.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")

            translations = {}
            for line in text.strip().split("\n"):
                line = line.strip()
                if "|||" in line:
                    parts = line.split("|||", 2)
                    sign_id = parts[0].strip()
                    if sign_id in ZODIAC_EN:
                        desc_en = parts[1].strip() if len(parts) > 1 else ""
                        lucky_raw = parts[2].strip() if len(parts) > 2 else ""
                        lucky_en = [x.strip() for x in lucky_raw.split(",") if x.strip()] if lucky_raw else []
                        translations[sign_id] = {"d": desc_en, "l": lucky_en}

            if translations:
                save_translate_cache(date_str, translations)
            return translations
    except Exception as e:
        logger.warning("Gemini translation failed: %s", e)
        return {}


async def translate_english_fortunes_to_korean_with_gemini(fortunes: list) -> dict[str, str]:
    """무료 영문 운세를 한국어로 번역한다."""
    if not GEMINI_API_KEY or not fortunes:
        return {}

    lines = []
    for item in fortunes:
        sign_id = item.get("sign_id", "")
        desc_en = str(item.get("description_en", "")).strip()
        if sign_id and desc_en:
            lines.append(f"{sign_id}|||{desc_en}")

    if not lines:
        return {}

    prompt = (
        "Translate each English horoscope into natural Korean. "
        "Format: sign_id|||translated_description. "
        "Do NOT add extra text, numbering, or explanation. One line per sign.\n\n" + "\n".join(lines)
    )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                GEMINI_URL,
                params={"key": GEMINI_API_KEY},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.3},
                },
            )
            if resp.status_code != 200:
                logger.warning("Gemini ko translation error: %s %s", resp.status_code, resp.text[:200])
                return {}

            result = resp.json()
            text = result.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            translations: dict[str, str] = {}
            for line in text.strip().split("\n"):
                line = line.strip()
                if "|||" not in line:
                    continue
                sign_id, desc_ko = line.split("|||", 1)
                sign_id = sign_id.strip()
                if sign_id in ZODIAC_EN and desc_ko.strip():
                    translations[sign_id] = desc_ko.strip()
            return translations
    except Exception as e:
        logger.warning("Gemini ko translation failed: %s", e)
        return {}


async def _fetch_single_date(date_str: str) -> list | None:
    """ohaasa에서 특정 날짜 데이터 fetch. 성공 시 변환된 리스트, 실패 시 None"""
    url = f"https://ohaasa.thekipa.com/json-data/{date_str}.json"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                raw = resp.json()
                result = []
                for idx, item in enumerate(raw):
                    sign_name = item.get("name", "")
                    sign_id = ZODIAC_MAP.get(sign_name, "")
                    ko_text = item.get("ko", "")
                    jp_text = item.get("jp", "")
                    description, luckies = parse_fortune_text(ko_text)
                    result.append({
                        "rank": idx + 1,
                        "sign_id": sign_id,
                        "sign_name": sign_name,
                        "sign_en": ZODIAC_EN.get(sign_id, ""),
                        "sign_sym": ZODIAC_SYM.get(sign_id, ""),
                        "sign_range": ZODIAC_RANGE.get(sign_id, ""),
                        "description": description,
                        "lucky_items": luckies,
                        "jp": jp_text,
                    })
                return result if result else None
    except Exception:
        pass
    return None


async def _fetch_free_daily_fortunes() -> tuple[list | None, str | None]:
    """무료 공개 API로 오늘의 12개 별자리 운세를 가져온다."""

    async def fetch_one(client: httpx.AsyncClient, sign_id: str):
        try:
            resp = await client.get(FREE_HOROSCOPE_DAILY_URL, params={"sign": sign_id})
            if resp.status_code != 200:
                return None
            payload = resp.json().get("data") or {}
            description_en = str(payload.get("horoscope", "")).strip()
            actual_date = str(payload.get("date", "")).strip().replace("-", "")
            if not description_en:
                return None
            return {
                "sign_id": sign_id,
                "actual_date": actual_date,
                "description_en": description_en,
            }
        except Exception:
            return None

    async with httpx.AsyncClient(timeout=10.0) as client:
        fetched = await asyncio.gather(*(fetch_one(client, sign_id) for sign_id in ZODIAC_ORDER))

    if any(item is None for item in fetched):
        return None, None

    translations = await translate_english_fortunes_to_korean_with_gemini(fetched)
    actual_date = next((item["actual_date"] for item in fetched if item.get("actual_date")), None)

    result = []
    for idx, item in enumerate(fetched):
        sign_id = item["sign_id"]
        description_en = item["description_en"]
        description_ko = translations.get(sign_id, description_en)
        result.append({
            "rank": idx + 1,
            "sign_id": sign_id,
            "sign_name": ZODIAC_KO.get(sign_id, ""),
            "sign_en": ZODIAC_EN.get(sign_id, ""),
            "sign_sym": ZODIAC_SYM.get(sign_id, ""),
            "sign_range": ZODIAC_RANGE.get(sign_id, ""),
            "description": description_ko,
            "description_en": description_en,
            "lucky_items": [],
            "lucky_items_en": [],
            "jp": "",
        })

    return result, actual_date


async def fetch_fortune_data(date_str: str) -> tuple:
    """
    날짜별 캐시를 먼저 확인하고, 캐시가 없을 때만 외부 API를 호출한다.
    동시에 여러 사용자가 처음 열어도 외부 호출은 한 번만 수행한다.
    Returns: (data_list, actual_date_str, source)
    """
    cache = load_cache()
    cached = get_cached_fortune(cache, date_str)
    if cached:
        return cached

    async with _fortune_fetch_lock:
        # 첫 요청이 데이터를 저장하는 동안 기다린 요청은 여기서 캐시를 재확인한다.
        cache = load_cache()
        cached = get_cached_fortune(cache, date_str)
        if cached:
            return cached
        return await _fetch_and_cache_fortune(date_str, cache)


async def _fetch_and_cache_fortune(date_str: str, cache: dict) -> tuple:
    """캐시 미스일 때만 실행되는 실제 외부 조회 경로."""

    # 요청한 날짜의 ohaasa 데이터 우선 시도
    result = await _fetch_single_date(date_str)
    if result:
        save_cache({"date": date_str, "actual_date": date_str, "data": result, "provider": "ohaasa"})
        logger.info("fortune: fetched %s from primary upstream", date_str)
        return result, date_str, "upstream"

    # 오늘은 무료 공개 API로 신선한 데이터를 우선 확보
    today_str = date.today().strftime("%Y%m%d")
    if date_str == today_str:
        free_result, free_date = await _fetch_free_daily_fortunes()
        if free_result:
            actual_date = free_date or today_str
            save_cache({"date": date_str, "actual_date": actual_date, "data": free_result, "provider": "freehoroscopeapi"})
            logger.info("fortune: fetched %s from free daily api", actual_date)
            return free_result, actual_date, "free-api"

    # 오늘 실패 후에는 ohaasa의 최근 3일까지 순서대로 시도
    target = date(int(date_str[:4]), int(date_str[4:6]), int(date_str[6:8]))
    for days_back in range(1, 4):
        try_date = target - timedelta(days=days_back)
        try_str = try_date.strftime("%Y%m%d")
        result = await _fetch_single_date(try_str)
        if result:
            save_cache({"date": date_str, "actual_date": try_str, "data": result, "provider": "ohaasa"})
            logger.info("fortune: fetched %s (requested %s, offset -%d)", try_str, date_str, days_back)
            return result, try_str, "upstream-fallback"

    # 모두 실패 시 기존 캐시 반환
    stale = get_latest_cached_fortune(cache)
    if stale:
        logger.warning("fortune: all fetch attempts failed, using stale cache date=%s", stale[1])
        return stale

    fallback_data, fallback_date = build_translate_cache_fallback(date_str)
    if fallback_data and fallback_date:
        logger.warning("fortune: upstream unavailable, rebuilding emergency cache from translate cache date=%s", fallback_date)
        save_cache({"date": date_str, "actual_date": fallback_date, "data": fallback_data, "provider": "translate-cache"})
        return fallback_data, fallback_date, "translate-cache"

    return None, None, "unavailable"


@router.get("")
async def get_fortune(request: Request):
    """오늘의 운세 데이터 반환 (영어 번역 포함)"""
    today = date.today()
    date_str = today.strftime("%Y%m%d")
    data, actual_date, source = await fetch_fortune_data(date_str)
    if data is None:
        return {"error": "운세 데이터를 불러올 수 없습니다.", "data": [], "date": date_str, "source": source}

    # 날짜 표시 (Korean + English)
    display_ko, display_en = format_display_date(actual_date or date_str)

    # Gemini 영어 번역
    if source_has_ranking(source):
        translations = await translate_fortunes_with_gemini(data, actual_date)
        if translations:
            for item in data:
                trans = translations.get(item["sign_id"], {})
                if isinstance(trans, str):  # old cache format
                    item["description_en"] = trans
                    item["lucky_items_en"] = []
                elif isinstance(trans, dict):
                    item["description_en"] = trans.get("d", "")
                    item["lucky_items_en"] = trans.get("l", [])

    return {
        "date": actual_date,
        "date_display": display_ko,
        "date_display_en": display_en,
        "source": source,
        "provider_name": build_provider_name(source),
        "has_ranking": source_has_ranking(source),
        "warning": build_source_warning(source, date_str, actual_date),
        "is_fallback": source not in {"upstream", "cache"},
        "data": data,
    }


@router.get("/yesterday")
async def get_fortune_yesterday(request: Request):
    """어제의 운세 (타 날짜 지원, 영어 번역 포함)"""
    from datetime import timedelta
    yesterday = date.today() - timedelta(days=1)
    date_str = yesterday.strftime("%Y%m%d")

    # 어제 데이터 로드 (fetch_fortune_data는 캐시더5 맞지 않으면 fetch함)
    data, actual_date, source = await fetch_fortune_data(date_str)
    if data is None:
        return {"error": "어제 운세 데이터를 불러올 수 없습니다.", "data": [], "date": date_str, "source": source}

    display_ko, display_en = format_display_date(actual_date or date_str)

    # Gemini 영어 번역 (어제덄7 고유 캐시키 사용)
    if source_has_ranking(source):
        translations = await translate_fortunes_with_gemini(data, actual_date)
        if translations:
            for item in data:
                trans = translations.get(item["sign_id"], {})
                if isinstance(trans, str):
                    item["description_en"] = trans
                    item["lucky_items_en"] = []
                elif isinstance(trans, dict):
                    item["description_en"] = trans.get("d", "")
                    item["lucky_items_en"] = trans.get("l", [])

    return {
        "date": actual_date,
        "date_display": display_ko,
        "date_display_en": display_en,
        "source": source,
        "provider_name": build_provider_name(source),
        "has_ranking": source_has_ranking(source),
        "warning": build_source_warning(source, date_str, actual_date),
        "is_fallback": source not in {"upstream", "cache"},
        "data": data,
    }
