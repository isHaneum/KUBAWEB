"""
KUpid - KUBA 소개팅/매칭 서비스 API
- 닉네임 기반 (이름 비공개)
- 1~7조 선택, 생일/나이, 그룹 필터링 (조 정보 비공개)
- 하트 자동 연동 (커뮤니티/게임/빙고/출석)
"""
import json
import os
import random
import hashlib
import re
from datetime import datetime, date
from io import BytesIO
from typing import Optional, List
from fastapi import APIRouter, Request, HTTPException, UploadFile, File
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.auth.dependencies import get_current_user

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

router = APIRouter(prefix="/api/kupid", tags=["kupid"])

# 데이터 파일
DATA_DIR = "data"
PROFILES_FILE = f"{DATA_DIR}/kupid_profiles.json"
HEARTS_FILE = f"{DATA_DIR}/kupid_hearts.json"
MATCHES_FILE = f"{DATA_DIR}/kupid_matches.json"
REPORTS_FILE = f"{DATA_DIR}/kupid_reports.json"
CARDS_FILE = f"{DATA_DIR}/kupid_daily_cards.json"
UPLOAD_DIR = "/home/gksdm/kubaweb/uploads/kupid"

INITIAL_HEARTS = 3
HEART_COST_MESSAGE = 1
HEART_COST_EXTRA_CARD = 2

# KUpid 관리자 (하트 지급, 신고 관리 등)
KUPID_ADMINS = ["유한음", "박효빈"]


def _is_kupid_admin(user) -> bool:
    """KUpid 관리자 여부 확인"""
    if not user:
        return False
    return user.name in KUPID_ADMINS or getattr(user, "is_admin", False)

HOBBIES_LIST = [
    "운동/Gym", "음악/Music", "영화/Movies", "독서/Reading", "요리/Cooking",
    "여행/Travel", "카페/Cafe", "게임/Gaming", "사진/Photo", "등산/Hiking",
    "댄스/Dance", "노래/Singing", "반려동물/Pets", "패션/Fashion", "그림/Art",
    "맛집/Food",
]

BODY_TYPES = ["마름/Slim", "보통/Average", "근육질/Athletic", "통통/Curvy"]
GROUPS = ["1조", "2조", "3조", "4조", "5조", "6조", "7조"]


# ─── 데이터 유틸 ───

def _ensure_files():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    for fpath, default in [
        (PROFILES_FILE, {}),
        (HEARTS_FILE, {}),
        (MATCHES_FILE, {"likes": [], "matches": []}),
        (REPORTS_FILE, {"reports": []}),
        (CARDS_FILE, {}),
    ]:
        if not os.path.exists(fpath):
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(default, f, ensure_ascii=False)


def _load(fpath, default=None):
    _ensure_files()
    try:
        with open(fpath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _save(fpath, data):
    _ensure_files()
    with open(fpath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _legacy_photo_stem(name: str) -> str:
    safe = re.sub(r'[^a-zA-Z0-9가-힣ㄱ-ㅎㅏ-ㅣ._-]', '_', name.strip())
    return safe or "kupid"


def _photo_stem(user) -> str:
    raw = f"{getattr(user, 'group', '')}:{user.name}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def _photo_candidates(user) -> list[str]:
    return [_photo_stem(user), _legacy_photo_stem(user.name)]


def _normalize_kupid_photo(image_bytes: bytes) -> tuple[bytes, str]:
    if not image_bytes:
        raise HTTPException(status_code=400, detail="파일이 비어 있습니다")
    if len(image_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="파일 5MB 초과 / File too large")
    if not PIL_AVAILABLE:
        raise HTTPException(status_code=500, detail="이미지 처리 라이브러리가 필요합니다")

    try:
        img = Image.open(BytesIO(image_bytes))
        img.load()

        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        img.thumbnail((800, 800), Image.Resampling.LANCZOS)

        output = BytesIO()
        img.save(output, format="JPEG", quality=85, optimize=True)
        return output.getvalue(), "jpg"
    except Exception:
        raise HTTPException(status_code=400, detail="유효한 이미지 파일만 업로드 가능합니다")


def _today():
    return date.today().isoformat()


def _get_member_profile(name: str) -> dict:
    """기존 KUBA 멤버 프로필에서 정보를 가져옴"""
    members_file = "data/member_profiles.json"
    try:
        with open(members_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("profiles", {}).get(name, {})
    except Exception:
        return {}


def _normalize_birthday(bday: str) -> str:
    """생일 문자열을 YYYY-MM-DD 형식으로 정규화"""
    if not bday:
        return ""
    return bday.strip().replace(".", "-").replace("/", "-")


def _calc_age(birthday_str: str) -> Optional[int]:
    """생일에서 나이(만) 계산"""
    bday = _normalize_birthday(birthday_str)
    if not bday:
        return None
    for fmt in ("%Y-%m-%d",):
        try:
            bd = datetime.strptime(bday, fmt).date()
            today = date.today()
            age = today.year - bd.year - ((today.month, today.day) < (bd.month, bd.day))
            return age
        except ValueError:
            continue
    return None


# ─── 프로필 모델 ───

PERSONALITY_TRAITS = [
    "유머러스/Funny", "다정한/Sweet", "활발한/Outgoing", "차분한/Calm",
    "지적인/Smart", "감성적/Emotional", "듬직한/Reliable", "자유분방/Free-spirited",
    "4차원/Quirky", "리더십/Leader", "다감한/Sensitive", "낙천적/Optimistic",
]


class ProfileCreate(BaseModel):
    nickname: str
    gender: str
    group: str = ""  # 1조~7조
    birthday: Optional[str] = None  # YYYY-MM-DD
    height: Optional[int] = None
    body_type: Optional[str] = None
    mbti: Optional[str] = None
    personality_desc: Optional[str] = None
    hobbies: List[str] = []
    ideal_keywords: Optional[str] = None
    excluded_groups: List[str] = []  # 매칭 제외 조
    preferred_gender: List[str] = []  # 원하는 성별
    preferred_traits: List[str] = []  # 원하는 성격 특성
    contact_kakao: Optional[str] = None
    contact_instagram: Optional[str] = None


# ─── 사전 입력 데이터 ───

@router.get("/prefill")
async def prefill_data(request: Request):
    """기존 KUBA 프로필에서 자동 채우기 데이터"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    member = _get_member_profile(user.name)
    group = user.group or ""
    # 조 형식 정규화 (예: "6조" → "6조", "운영진" → "")
    if group and "조" not in group:
        group = ""
    birthday = _normalize_birthday(member.get("birthday", ""))
    return {
        "group": group,
        "birthday": birthday,
        "instagram": member.get("instagram", ""),
        "mbti": member.get("mbti", ""),
    }


@router.get("/status")
async def kupid_status(request: Request):
    """KUpid 가입 여부 확인"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    registered = user.name in profiles
    hearts_data = _load(HEARTS_FILE)
    hearts = hearts_data.get(user.name, {}).get("balance", 0) if registered else 0
    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    unread = sum(1 for like in matches.get("likes", [])
                 if like["to"] == user.name and not like.get("seen"))
    is_active = profiles[user.name].get("active", True) if registered else True
    has_photo = bool(profiles[user.name].get("photo_main")) if registered else False
    photo_warned = profiles[user.name].get("photo_warned", False) if registered else False
    return {
        "registered": registered,
        "hearts": hearts,
        "unread_likes": unread,
        "active": is_active,
        "has_photo": has_photo,
        "photo_warned": photo_warned,
        "is_kupid_admin": _is_kupid_admin(user),
    }


@router.post("/register")
async def register_profile(profile: ProfileCreate, request: Request):
    """KUpid 프로필 등록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    if user.name in profiles:
        raise HTTPException(status_code=400, detail="이미 등록됨 / Already registered")

    # 닉네임 검증
    nickname = profile.nickname.strip()
    if not nickname or len(nickname) < 1 or len(nickname) > 20:
        raise HTTPException(status_code=400, detail="닉네임은 1~20자 / Nickname 1-20 chars")

    # 닉네임 중복 체크
    for existing in profiles.values():
        if existing.get("nickname", "").strip().lower() == nickname.lower():
            raise HTTPException(status_code=400,
                                detail="이미 사용 중인 닉네임입니다 / Nickname already taken")

    member = _get_member_profile(user.name)
    birthday = _normalize_birthday(profile.birthday or member.get("birthday", ""))

    profiles[user.name] = {
        "name": user.name,
        "nickname": nickname,
        "group": profile.group or user.group,
        "gender": profile.gender,
        "birthday": birthday,
        "height": profile.height,
        "body_type": profile.body_type,
        "mbti": profile.mbti or member.get("mbti", ""),
        "personality_desc": profile.personality_desc,
        "hobbies": profile.hobbies[:3],
        "ideal_keywords": profile.ideal_keywords,
        "excluded_groups": profile.excluded_groups,
        "preferred_gender": profile.preferred_gender,
        "preferred_traits": profile.preferred_traits,
        "contact_kakao": profile.contact_kakao,
        "contact_instagram": profile.contact_instagram or member.get("instagram", ""),
        "is_buddy": user.is_buddy,
        "photo_main": member.get("photo_path", ""),
        "photo_sub": "",
        "registered_at": datetime.now().isoformat(),
        "active": True,
        "banned": False,
    }
    _save(PROFILES_FILE, profiles)

    # 초기 하트 지급
    hearts = _load(HEARTS_FILE)
    hearts[user.name] = {
        "balance": INITIAL_HEARTS,
        "history": [{"type": "signup", "amount": INITIAL_HEARTS,
                      "desc": "가입 보너스 / Signup bonus", "date": _today()}],
    }
    _save(HEARTS_FILE, hearts)

    return {"success": True, "hearts": INITIAL_HEARTS}


@router.get("/profile")
async def get_profile(request: Request):
    """내 KUpid 프로필 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    prof = profiles.get(user.name)
    if not prof:
        raise HTTPException(status_code=404, detail="프로필 없음 / Not registered")
    return prof


@router.put("/profile")
async def update_profile(profile: ProfileCreate, request: Request):
    """프로필 수정"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="프로필 없음")

    # 닉네임 중복 체크 (본인 제외)
    nickname = profile.nickname.strip()
    for name, existing in profiles.items():
        if name != user.name and existing.get("nickname", "").strip().lower() == nickname.lower():
            raise HTTPException(status_code=400,
                                detail="이미 사용 중인 닉네임입니다 / Nickname already taken")

    p = profiles[user.name]
    p.update({
        "nickname": nickname,
        "gender": profile.gender,
        "group": profile.group,
        "birthday": _normalize_birthday(profile.birthday or ""),
        "height": profile.height,
        "body_type": profile.body_type,
        "mbti": profile.mbti,
        "personality_desc": profile.personality_desc,
        "hobbies": profile.hobbies[:3],
        "ideal_keywords": profile.ideal_keywords,
        "excluded_groups": profile.excluded_groups,
        "preferred_gender": profile.preferred_gender,
        "preferred_traits": profile.preferred_traits,
        "contact_kakao": profile.contact_kakao,
        "contact_instagram": profile.contact_instagram,
        "updated_at": datetime.now().isoformat(),
    })
    _save(PROFILES_FILE, profiles)
    return {"success": True}


@router.patch("/toggle-active")
async def toggle_active(request: Request):
    """카드 보내기 일시정지/재개 토글"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="프로필 없음")
    current = profiles[user.name].get("active", True)
    profiles[user.name]["active"] = not current
    _save(PROFILES_FILE, profiles)
    return {"active": not current}


@router.post("/photo")
async def upload_kupid_photo(request: Request, photo: UploadFile = File(...),
                              slot: str = "main"):
    """KUpid 사진 업로드 (main 또는 sub)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="프로필 없음")

    if slot not in ("main", "sub"):
        raise HTTPException(status_code=400, detail="slot: main or sub")

    content = await photo.read()

    ext = (photo.filename or "photo.jpg").rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "webp"):
        raise HTTPException(status_code=400, detail="jpg/png/webp만 가능")

    content, ext = _normalize_kupid_photo(content)

    for stem in _photo_candidates(user):
        for old_ext in ["jpg", "jpeg", "png", "webp"]:
            old_path = os.path.join(UPLOAD_DIR, f"{stem}_{slot}.{old_ext}")
            if os.path.exists(old_path):
                os.remove(old_path)

    filename = f"{_photo_stem(user)}_{slot}.{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        f.write(content)

    photo_url = f"uploads/kupid/{filename}"
    profiles[user.name][f"photo_{slot}"] = photo_url
    # 사진 경고 해제 (사진 재등록 시 자동 복귀)
    if slot == "main" and profiles[user.name].get("photo_warned"):
        profiles[user.name]["photo_warned"] = False
        profiles[user.name]["active"] = True
    _save(PROFILES_FILE, profiles)

    return {"success": True, "photo_url": photo_url}


@router.delete("/profile")
async def delete_profile(request: Request):
    """KUpid 탈퇴 (Hard Delete)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    if user.name in profiles:
        del profiles[user.name]
        _save(PROFILES_FILE, profiles)

    hearts = _load(HEARTS_FILE)
    if user.name in hearts:
        del hearts[user.name]
        _save(HEARTS_FILE, hearts)

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    matches["likes"] = [l for l in matches.get("likes", [])
                        if l["from"] != user.name and l["to"] != user.name]
    matches["matches"] = [m for m in matches.get("matches", [])
                          if user.name not in m.get("users", [])]
    _save(MATCHES_FILE, matches)

    cards = _load(CARDS_FILE)
    if user.name in cards:
        del cards[user.name]
        _save(CARDS_FILE, cards)

    safe_name = user.name.replace("/", "_").replace("\\", "_")
    for slot in ("main", "sub"):
        for ext in ("jpg", "jpeg", "png", "webp"):
            p = os.path.join(UPLOAD_DIR, f"{safe_name}_{slot}.{ext}")
            if os.path.exists(p):
                os.remove(p)

    return {"success": True, "message": "탈퇴 완료 / Account deleted"}


# ─── 매칭 카드 ───

def _generate_card(user_name: str) -> Optional[dict]:
    """매칭 알고리즘: 사용자에게 맞는 상대 1명 선택"""
    profiles = _load(PROFILES_FILE)
    my_profile = profiles.get(user_name)
    if not my_profile or not my_profile.get("active") or my_profile.get("banned"):
        return None

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    cards = _load(CARDS_FILE)

    my_history = cards.get(user_name, {}).get("history", [])
    already_seen = set(my_history)
    already_liked = {l["to"] for l in matches.get("likes", []) if l["from"] == user_name}
    already_matched = set()
    for m in matches.get("matches", []):
        for u in m.get("users", []):
            if u != user_name:
                already_matched.add(u)

    exclude = already_seen | already_liked | already_matched | {user_name}

    my_gender = my_profile.get("gender", "")
    my_group = my_profile.get("group", "")
    my_excluded_groups = set(my_profile.get("excluded_groups", []))
    my_preferred_gender = set(my_profile.get("preferred_gender", []))
    my_preferred_traits = set(my_profile.get("preferred_traits", []))

    candidates = []
    for name, p in profiles.items():
        if name in exclude:
            continue
        if not p.get("active") or p.get("banned"):
            continue
        # 선호 성별 필터링 (설정 시 해당 성별만, 미설정 시 이성 매칭)
        their_gender = p.get("gender", "")
        if my_preferred_gender:
            if their_gender not in my_preferred_gender:
                continue
        else:
            if their_gender == my_gender:
                continue
        # 그룹 필터 (내가 제외한 조)
        their_group = p.get("group", "")
        if my_excluded_groups and their_group in my_excluded_groups:
            continue
        # 상대편이 나를 제외했는지 확인
        their_excluded = set(p.get("excluded_groups", []))
        if their_excluded and my_group in their_excluded:
            continue

        # 점수 계산
        score = 0
        if my_profile.get("mbti") and p.get("mbti"):
            compatible_pairs = [("E", "I"), ("S", "N"), ("T", "F"), ("J", "P")]
            for a, b in compatible_pairs:
                if (a in my_profile["mbti"] and b in p["mbti"]) or \
                   (b in my_profile["mbti"] and a in p["mbti"]):
                    score += 1
        my_hobbies = set(my_profile.get("hobbies", []))
        their_hobbies = set(p.get("hobbies", []))
        score += len(my_hobbies & their_hobbies) * 2

        # 선호 성격 매칭 보너스
        if my_preferred_traits:
            their_traits = set(p.get("preferred_traits", []))
            score += len(my_preferred_traits & their_traits) * 2

        candidates.append((name, score))

    if not candidates:
        return None

    candidates.sort(key=lambda x: -x[1])
    top_n = min(5, len(candidates))
    chosen_name = random.choice(candidates[:top_n])[0]
    chosen = profiles[chosen_name]

    if user_name not in cards:
        cards[user_name] = {"history": [], "today": None, "today_date": ""}
    cards[user_name]["history"].append(chosen_name)
    cards[user_name]["today"] = chosen_name
    cards[user_name]["today_date"] = _today()
    _save(CARDS_FILE, cards)

    return _format_card(chosen)


def _format_card(p: dict) -> dict:
    """프로필을 카드 형태로 포맷 (그룹/이름 숨김, 닉네임+나이 표시)"""
    age = _calc_age(p.get("birthday", ""))
    return {
        "id": p["name"],  # 내부용 (API 호출 시 사용, 화면에 표시 안 함)
        "nickname": p.get("nickname", "???"),
        "age": age,
        "gender": p.get("gender", ""),
        "height": p.get("height"),
        "body_type": p.get("body_type", ""),
        "mbti": p.get("mbti", ""),
        "personality_desc": p.get("personality_desc", ""),
        "hobbies": p.get("hobbies", []),
        "photo_main": p.get("photo_main", ""),
        "photo_sub": p.get("photo_sub", ""),
        "is_buddy": p.get("is_buddy", False),
    }


@router.get("/card")
async def get_daily_card(request: Request):
    """오늘의 매칭 카드 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="KUpid 미등록")

    # 사진 미등록 시 이용 제한
    if not profiles[user.name].get("photo_main"):
        return {"card": None, "has_card": False,
                "message": "사진을 먼저 등록해주세요 / Please upload your photo first",
                "photo_required": True}

    cards = _load(CARDS_FILE)
    my_cards = cards.get(user.name, {})

    if my_cards.get("today_date") == _today() and my_cards.get("today"):
        today_name = my_cards["today"]
        prof = profiles.get(today_name)
        if prof and prof.get("active"):
            return {"card": _format_card(prof), "has_card": True}
        else:
            return {"card": None, "has_card": False,
                    "message": "오늘의 카드가 없습니다 / No card today"}

    card = _generate_card(user.name)
    if card:
        return {"card": card, "has_card": True}
    return {"card": None, "has_card": False,
            "message": "매칭 가능한 상대가 없습니다 / No matches available"}


@router.post("/extra-card")
async def get_extra_card(request: Request):
    """추가 카드 열람 (하트 소모)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    hearts = _load(HEARTS_FILE)
    bal = hearts.get(user.name, {}).get("balance", 0)
    if bal < HEART_COST_EXTRA_CARD:
        raise HTTPException(status_code=400,
                            detail=f"하트 부족 (필요: {HEART_COST_EXTRA_CARD}) / Not enough hearts")

    card = _generate_card(user.name)
    if not card:
        raise HTTPException(status_code=404, detail="매칭 가능한 상대가 없습니다")

    hearts[user.name]["balance"] -= HEART_COST_EXTRA_CARD
    hearts[user.name]["history"].append({
        "type": "extra_card", "amount": -HEART_COST_EXTRA_CARD,
        "desc": "추가 카드 열람 / Extra card", "date": _today(),
    })
    _save(HEARTS_FILE, hearts)

    return {"card": card, "hearts": hearts[user.name]["balance"]}


# ─── 호감 보내기 / 수락 ───

class LikeRequest(BaseModel):
    to_name: str
    message: Optional[str] = ""


@router.post("/like")
async def send_like(req: LikeRequest, request: Request):
    """호감(메시지) 보내기 (하트 1개 소모)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="KUpid 미등록")
    if not profiles[user.name].get("photo_main"):
        raise HTTPException(status_code=400, detail="사진을 먼저 등록해주세요 / Upload photo first")
    if req.to_name not in profiles:
        raise HTTPException(status_code=404, detail="상대방 프로필 없음")
    if req.to_name == user.name:
        raise HTTPException(status_code=400, detail="본인에게 호감 불가")

    hearts = _load(HEARTS_FILE)
    bal = hearts.get(user.name, {}).get("balance", 0)
    if bal < HEART_COST_MESSAGE:
        raise HTTPException(status_code=400,
                            detail=f"하트 부족 (필요: {HEART_COST_MESSAGE}) / Not enough hearts")

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})

    for l in matches.get("likes", []):
        if l["from"] == user.name and l["to"] == req.to_name and l.get("status") == "pending":
            raise HTTPException(status_code=400, detail="이미 호감을 보냈습니다 / Already sent")

    matches["likes"].append({
        "from": user.name,
        "to": req.to_name,
        "message": (req.message or "")[:200],
        "status": "pending",
        "seen": False,
        "created_at": datetime.now().isoformat(),
    })
    _save(MATCHES_FILE, matches)

    hearts[user.name]["balance"] -= HEART_COST_MESSAGE
    hearts[user.name]["history"].append({
        "type": "like_sent", "amount": -HEART_COST_MESSAGE,
        "desc": "호감 발송 / Like sent", "date": _today(),
    })
    _save(HEARTS_FILE, hearts)

    cards = _load(CARDS_FILE)
    if user.name in cards:
        cards[user.name]["today"] = None
        _save(CARDS_FILE, cards)

    return {"success": True, "hearts": hearts[user.name]["balance"]}


@router.post("/pass")
async def pass_card(request: Request):
    """카드 거절 (Pass)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    cards = _load(CARDS_FILE)
    if user.name in cards:
        cards[user.name]["today"] = None
        _save(CARDS_FILE, cards)

    return {"success": True}


@router.get("/received")
async def get_received_likes(request: Request):
    """받은 호감 목록 (프로필 사진 + 닉네임 포함)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    if user.name not in profiles:
        raise HTTPException(status_code=404, detail="KUpid 미등록")

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    received = []
    for like in matches.get("likes", []):
        if like["to"] == user.name and like.get("status") == "pending":
            sender_profile = profiles.get(like["from"])
            if sender_profile:
                received.append({
                    "from": like["from"],  # 내부 ID (화면에 표시 안 함)
                    "message": like.get("message", ""),
                    "card": _format_card(sender_profile),  # nickname, photo 포함
                    "created_at": like.get("created_at", ""),
                })
                like["seen"] = True

    _save(MATCHES_FILE, matches)
    return {"received": received}


class AcceptRejectRequest(BaseModel):
    from_name: str


@router.post("/accept")
async def accept_like(req: AcceptRejectRequest, request: Request):
    """호감 수락 → 상호 연락처 공개"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})

    found = False
    for like in matches.get("likes", []):
        if like["from"] == req.from_name and like["to"] == user.name \
                and like.get("status") == "pending":
            like["status"] = "accepted"
            like["accepted_at"] = datetime.now().isoformat()
            found = True
            break

    if not found:
        raise HTTPException(status_code=404, detail="해당 호감 없음")

    from_profile = profiles.get(req.from_name, {})
    my_profile = profiles.get(user.name, {})
    matches["matches"].append({
        "users": [req.from_name, user.name],
        "matched_at": datetime.now().isoformat(),
        "contacts": {
            req.from_name: {
                "kakao": from_profile.get("contact_kakao", ""),
                "instagram": from_profile.get("contact_instagram", ""),
            },
            user.name: {
                "kakao": my_profile.get("contact_kakao", ""),
                "instagram": my_profile.get("contact_instagram", ""),
            },
        },
    })
    _save(MATCHES_FILE, matches)

    return {
        "success": True,
        "match": {
            "partner_name": from_profile.get("nickname", req.from_name),
            "partner_kakao": from_profile.get("contact_kakao", ""),
            "partner_instagram": from_profile.get("contact_instagram", ""),
        },
    }


@router.post("/reject")
async def reject_like(req: AcceptRejectRequest, request: Request):
    """호감 거절"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    for like in matches.get("likes", []):
        if like["from"] == req.from_name and like["to"] == user.name \
                and like.get("status") == "pending":
            like["status"] = "rejected"
            break
    _save(MATCHES_FILE, matches)
    return {"success": True}


# ─── 매칭 목록 ───

@router.get("/matches")
async def get_matches(request: Request):
    """내 성사된 매칭 목록 (닉네임으로 표시)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    profiles = _load(PROFILES_FILE)
    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    my_matches = []
    for m in matches.get("matches", []):
        if user.name in m.get("users", []):
            partner = [u for u in m["users"] if u != user.name][0]
            partner_contacts = m.get("contacts", {}).get(partner, {})
            partner_profile = profiles.get(partner, {})
            my_matches.append({
                "partner_name": partner_profile.get("nickname", partner),
                "partner_kakao": partner_contacts.get("kakao", ""),
                "partner_instagram": partner_contacts.get("instagram", ""),
                "partner_photo": partner_profile.get("photo_main", ""),
                "matched_at": m.get("matched_at", ""),
            })
    return {"matches": my_matches}


# ─── 하트 시스템 ───

@router.get("/hearts")
async def get_hearts(request: Request):
    """하트 잔액 및 기록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    hearts = _load(HEARTS_FILE)
    data = hearts.get(user.name, {"balance": 0, "history": []})
    return {"balance": data["balance"], "history": data.get("history", [])[-20:]}


@router.post("/hearts/admin")
async def admin_give_hearts(request: Request):
    """관리자: 하트 지급"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    body = await request.json()
    target = body.get("target")
    amount = int(body.get("amount", 0))
    reason = body.get("reason", "관리자 지급 / Admin grant")

    if not target or amount <= 0:
        raise HTTPException(status_code=400, detail="target과 amount 필요")

    hearts = _load(HEARTS_FILE)
    if target not in hearts:
        hearts[target] = {"balance": 0, "history": []}
    hearts[target]["balance"] += amount
    hearts[target]["history"].append({
        "type": "admin", "amount": amount,
        "desc": reason, "date": _today(),
    })
    _save(HEARTS_FILE, hearts)
    return {"success": True, "balance": hearts[target]["balance"]}


def award_heart(user_name: str, amount: int, reason_type: str, desc: str):
    """외부에서 호출: 하트 자동 지급 (Phase 3 연동용)"""
    hearts = _load(HEARTS_FILE)
    if user_name not in hearts:
        return
    hearts[user_name]["balance"] += amount
    hearts[user_name]["history"].append({
        "type": reason_type, "amount": amount,
        "desc": desc, "date": _today(),
    })
    _save(HEARTS_FILE, hearts)


# ─── 신고 ───

class ReportRequest(BaseModel):
    target_name: str
    reason: str


@router.post("/report")
async def report_user(req: ReportRequest, request: Request):
    """사용자 신고"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")

    reports = _load(REPORTS_FILE, {"reports": []})
    reports["reports"].append({
        "reporter": user.name,
        "target": req.target_name,
        "reason": req.reason[:500],
        "created_at": datetime.now().isoformat(),
        "resolved": False,
    })
    _save(REPORTS_FILE, reports)
    return {"success": True, "message": "신고가 접수되었습니다 / Report submitted"}


@router.get("/reports")
async def get_reports(request: Request):
    """관리자: 신고 목록"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")
    reports = _load(REPORTS_FILE, {"reports": []})
    return {"reports": reports.get("reports", [])}


@router.post("/ban")
async def ban_user(request: Request):
    """관리자: 사용자 밴"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")
    body = await request.json()
    target = body.get("target")
    profiles = _load(PROFILES_FILE)
    if target in profiles:
        profiles[target]["banned"] = True
        profiles[target]["active"] = False
        _save(PROFILES_FILE, profiles)
    return {"success": True}


# ─── 하트 획득 가이드 ───

@router.get("/heart-guide")
async def heart_guide(request: Request):
    """하트 획득 방법 목록"""
    return {
        "guide": [
            {"method": "최초 가입 / Signup", "hearts": 3, "limit": "1회 / Once"},
            {"method": "관리자 지급 (MT, 모임 참석 등) / Admin grant", "hearts": "1~3", "limit": "이벤트별 / Per event"},
            {"method": "KUmmunity 게시글 작성 / Community post", "hearts": 1, "limit": "일 1회 / Daily"},
            {"method": "미니게임 10회 플레이 / 10 games played", "hearts": 1, "limit": "누적 / Cumulative"},
            {"method": "무한의 계단 600층 / Tower 600F", "hearts": 2, "limit": "1회 / Once"},
            {"method": "빙고 1줄 완성 / Bingo 1 line", "hearts": 1, "limit": "줄당 / Per line"},
            {"method": "주간 연속 출석 / Weekly streak", "hearts": 2, "limit": "주 1회 / Weekly"},
        ],
    }


# ─── 통계 (관리자) ───

@router.get("/stats")
async def kupid_stats(request: Request):
    """관리자: KUpid 통계"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    profiles = _load(PROFILES_FILE)
    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    hearts = _load(HEARTS_FILE)

    active = sum(1 for p in profiles.values() if p.get("active"))

    return {
        "total_profiles": len(profiles),
        "active": active,
        "total_likes": len(matches.get("likes", [])),
        "total_matches": len(matches.get("matches", [])),
        "pending_likes": sum(1 for l in matches.get("likes", []) if l.get("status") == "pending"),
        "total_hearts_given": sum(h.get("balance", 0) for h in hearts.values()),
    }


# ─── 관리자 전용: 사용자 목록 / 매칭 목록 ───

@router.get("/admin/users")
async def admin_list_users(request: Request):
    """관리자: 등록된 사용자 전체 목록"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    profiles = _load(PROFILES_FILE)
    users = []
    for name, p in profiles.items():
        users.append({
            "name": name,
            "nickname": p.get("nickname", ""),
            "gender": p.get("gender", ""),
            "group": p.get("group", ""),
            "active": p.get("active", True),
            "banned": p.get("banned", False),
            "photo_main": p.get("photo_main", ""),
            "registered_at": p.get("registered_at", ""),
        })
    users.sort(key=lambda x: x.get("registered_at", ""), reverse=True)
    return {"users": users, "total": len(users)}


@router.get("/admin/all-matches")
async def admin_all_matches(request: Request):
    """관리자: 전체 매칭 목록 (실명 포함)"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    profiles = _load(PROFILES_FILE)
    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    result = []
    for m in matches.get("matches", []):
        users_in_match = m.get("users", [])
        if len(users_in_match) == 2:
            p1 = profiles.get(users_in_match[0], {})
            p2 = profiles.get(users_in_match[1], {})
            result.append({
                "user1_name": users_in_match[0],
                "user1_nickname": p1.get("nickname", ""),
                "user2_name": users_in_match[1],
                "user2_nickname": p2.get("nickname", ""),
                "matched_at": m.get("matched_at", ""),
            })
    result.sort(key=lambda x: x.get("matched_at", ""), reverse=True)
    return {"matches": result, "total": len(result)}


@router.delete("/admin/user/{target_name}")
async def admin_delete_user(target_name: str, request: Request):
    """관리자: 특정 사용자 삭제 (강제 탈퇴)"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    profiles = _load(PROFILES_FILE)
    if target_name not in profiles:
        raise HTTPException(status_code=404, detail="해당 사용자 없음")

    del profiles[target_name]
    _save(PROFILES_FILE, profiles)

    hearts = _load(HEARTS_FILE)
    if target_name in hearts:
        del hearts[target_name]
        _save(HEARTS_FILE, hearts)

    matches = _load(MATCHES_FILE, {"likes": [], "matches": []})
    matches["likes"] = [l for l in matches.get("likes", [])
                        if l["from"] != target_name and l["to"] != target_name]
    matches["matches"] = [m for m in matches.get("matches", [])
                          if target_name not in m.get("users", [])]
    _save(MATCHES_FILE, matches)

    cards = _load(CARDS_FILE)
    if target_name in cards:
        del cards[target_name]
        _save(CARDS_FILE, cards)

    safe_name = target_name.replace("/", "_").replace("\\", "_")
    for slot in ("main", "sub"):
        for ext in ("jpg", "jpeg", "png", "webp"):
            p = os.path.join(UPLOAD_DIR, f"{safe_name}_{slot}.{ext}")
            if os.path.exists(p):
                os.remove(p)

    return {"success": True, "message": f"{target_name} 삭제 완료"}


@router.post("/admin/photo-warn/{target_name}")
async def admin_photo_warn(target_name: str, request: Request):
    """관리자: 사진 등록 경고 보내기"""
    user = get_current_user(request)
    if not _is_kupid_admin(user):
        raise HTTPException(status_code=403, detail="관리자 권한 필요")

    profiles = _load(PROFILES_FILE)
    if target_name not in profiles:
        raise HTTPException(status_code=404, detail="해당 사용자 없음")

    profiles[target_name]["photo_warned"] = True
    profiles[target_name]["active"] = False
    _save(PROFILES_FILE, profiles)
    return {"success": True, "message": f"{target_name}에게 사진 경고 및 이용 정지"}
