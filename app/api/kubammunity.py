from app.config import DATA_DIR as CONFIG_DATA_DIR, UPLOADS_DIR
DATA_DIR = str(CONFIG_DATA_DIR)
"""
KUBAmmunity API - Q&A 게시판 + 활동 제안
모든 부원, 운영진, 교환학생 공유 커뮤니티
"""
import copy
import imghdr
import json
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List

from app.auth.dependencies import get_current_user, require_login

router = APIRouter(prefix="/api/kubammunity", tags=["kubammunity"])

QNA_FILE = os.path.join(DATA_DIR, "kubammunity_qna.json")
SUGGEST_FILE = os.path.join(DATA_DIR, "kubammunity_suggestions.json")
GROUP_QNA_FILE = os.path.join(DATA_DIR, "kubammunity_group_qna.json")
GROUP_SUGGEST_FILE = os.path.join(DATA_DIR, "kubammunity_group_suggestions.json")
MEMBER_INTROS_FILE = os.path.join(DATA_DIR, "kubammunity_member_intros.json")

# 커뮤니티 이미지 업로드 경로
COMMUNITY_UPLOAD_DIR = UPLOADS_DIR / "kubammunity"
COMMUNITY_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
VALID_COMMUNITY_IMAGE_TYPES = {"jpeg": "jpg", "png": "png", "gif": "gif", "webp": "webp"}


def load_json(filepath: str) -> list:
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_json(filepath: str, data: list):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _public_post_view(post: dict, user=None) -> dict:
    item = copy.deepcopy(post)
    real_author = item.get("_real_author", item.get("author", ""))
    item["can_edit"] = bool(user and ((real_author == user.name) or user.is_admin or user.is_leader))
    item.pop("_real_author", None)
    item.pop("_real_group", None)
    for answer in item.get("answers", []):
        answer.pop("_real_author", None)
    for comment in item.get("comments", []):
        comment.pop("_real_author", None)
    return item


def _detect_community_image_extension(content: bytes) -> str | None:
    detected = imghdr.what(None, h=content)
    return VALID_COMMUNITY_IMAGE_TYPES.get(detected)


# ===== Q&A =====

class QnAPost(BaseModel):
    title: str
    content: str
    anonymous: bool = False
    images: List[str] = []


class QnAAnswer(BaseModel):
    content: str
    anonymous: bool = False


@router.get("/qna")
async def list_qna(request: Request, page: int = 1, limit: int = 20):
    """Q&A 목록"""
    user = get_current_user(request)
    posts = load_json(QNA_FILE)
    # 최신순 정렬
    posts.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    
    total = len(posts)
    start = (page - 1) * limit
    end = start + limit
    page_posts = posts[start:end]
    
    return {
        "posts": [_public_post_view(p, user) for p in page_posts],
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit
    }


@router.post("/qna")
async def create_qna(request: Request, post: QnAPost):
    """Q&A 질문 등록"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
    # Duplicate prevention: reject if same author posted same title within 30 seconds
    now = datetime.now()
    for p in reversed(posts[-10:]):
        if p.get("_real_author") == user.name and p.get("title") == post.title:
            try:
                created = datetime.strptime(p["created_at"], "%Y-%m-%d %H:%M")
                if (now - created).total_seconds() < 60:
                    return {"success": True, "post": _public_post_view(p, user), "duplicate": True}
            except Exception:
                pass
    
    new_post = {
        "id": str(uuid.uuid4())[:8],
        "title": post.title,
        "content": post.content,
        "author": "익명" if post.anonymous else user.name,
        "author_group": "" if post.anonymous else user.group,
        "_real_author": user.name,
        "_real_group": user.group,
        "anonymous": post.anonymous,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "answers": [],
        "likes": 0,
        "liked_by": [],
        "images": (post.images or [])[:3]
    }
    
    posts.append(new_post)
    save_json(QNA_FILE, posts)

    return {"success": True, "post": _public_post_view(new_post, user)}


@router.get("/qna/{post_id}")
async def get_qna(request: Request, post_id: str):
    """Q&A 상세"""
    user = get_current_user(request)
    posts = load_json(QNA_FILE)
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return {"post": _public_post_view(post, user)}


@router.put("/qna/{post_id}")
async def update_qna(request: Request, post_id: str, post_data: QnAPost):
    """Q&A 수정 (작성자 or 관리자/조장)"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    real_author = post.get("_real_author", post.get("author", ""))
    if real_author != user.name and not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다.")
    
    post["title"] = post_data.title
    post["content"] = post_data.content
    post["edited_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    save_json(QNA_FILE, posts)
    
    return {"success": True}


@router.post("/qna/{post_id}/answer")
async def answer_qna(request: Request, post_id: str, answer: QnAAnswer):
    """Q&A 답변 등록"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    # 역할 배지
    role_badge = ""
    if user.is_admin:
        role_badge = "운영진"
    elif user.is_leader:
        role_badge = "조장"
    elif user.position and "부장" in user.position:
        role_badge = user.position
    
    new_answer = {
        "id": str(uuid.uuid4())[:8],
        "content": answer.content,
        "author": "익명" if answer.anonymous else user.name,
        "author_group": "" if answer.anonymous else user.group,
        "_real_author": user.name,
        "anonymous": answer.anonymous,
        "role_badge": "" if answer.anonymous else role_badge,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "likes": 0,
        "liked_by": []
    }
    
    post["answers"].append(new_answer)
    save_json(QNA_FILE, posts)

    public_answer = copy.deepcopy(new_answer)
    public_answer.pop("_real_author", None)
    return {"success": True, "answer": public_answer}


@router.post("/qna/{post_id}/like")
async def like_qna(request: Request, post_id: str):
    """Q&A 좋아요"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    if user.name in post.get("liked_by", []):
        # 좋아요 취소
        post["liked_by"].remove(user.name)
        post["likes"] = max(0, post.get("likes", 0) - 1)
    else:
        # 좋아요
        if "liked_by" not in post:
            post["liked_by"] = []
        post["liked_by"].append(user.name)
        post["likes"] = post.get("likes", 0) + 1
    
    save_json(QNA_FILE, posts)
    return {"success": True, "likes": post["likes"], "liked": user.name in post["liked_by"]}


@router.delete("/qna/{post_id}")
async def delete_qna(request: Request, post_id: str):
    """Q&A 삭제 (작성자 or 관리자)"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    real_author = post.get("_real_author", post.get("author", ""))
    if real_author != user.name and not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다.")
    
    posts = [p for p in posts if p["id"] != post_id]
    save_json(QNA_FILE, posts)
    
    return {"success": True}


# ===== 활동 제안 (Suggestions) =====

class SuggestionPost(BaseModel):
    title: str
    content: str
    category: str = "general"  # place, activity, food, event, general
    anonymous: bool = False
    images: List[str] = []


class SuggestionComment(BaseModel):
    content: str
    anonymous: bool = False


@router.get("/suggestions")
async def list_suggestions(request: Request, category: str = "all", page: int = 1, limit: int = 20):
    """활동 제안 목록"""
    user = get_current_user(request)
    suggestions = load_json(SUGGEST_FILE)
    
    if category != "all":
        suggestions = [s for s in suggestions if s.get("category") == category]
    
    # 좋아요 많은 순 → 최신순
    suggestions.sort(key=lambda x: (-x.get("likes", 0), x.get("created_at", "")))
    
    total = len(suggestions)
    start = (page - 1) * limit
    end = start + limit
    page_suggestions = suggestions[start:end]
    
    return {
        "suggestions": [_public_post_view(s, user) for s in page_suggestions],
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit
    }


@router.post("/suggestions")
async def create_suggestion(request: Request, post: SuggestionPost):
    """활동 제안 등록"""
    user = require_login(request)
    suggestions = load_json(SUGGEST_FILE)
    
    new_post = {
        "id": str(uuid.uuid4())[:8],
        "title": post.title,
        "content": post.content,
        "category": post.category,
        "author": "익명" if post.anonymous else user.name,
        "author_group": "" if post.anonymous else user.group,
        "_real_author": user.name,
        "_real_group": user.group,
        "anonymous": post.anonymous,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "comments": [],
        "likes": 0,
        "liked_by": [],
        "images": (post.images or [])[:3]
    }
    
    suggestions.append(new_post)
    save_json(SUGGEST_FILE, suggestions)

    return {"success": True, "suggestion": _public_post_view(new_post, user)}


@router.post("/suggestions/{post_id}/like")
async def like_suggestion(request: Request, post_id: str):
    """활동 제안 좋아요"""
    user = require_login(request)
    suggestions = load_json(SUGGEST_FILE)
    
    post = next((s for s in suggestions if s["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    if user.name in post.get("liked_by", []):
        post["liked_by"].remove(user.name)
        post["likes"] = max(0, post.get("likes", 0) - 1)
    else:
        if "liked_by" not in post:
            post["liked_by"] = []
        post["liked_by"].append(user.name)
        post["likes"] = post.get("likes", 0) + 1
    
    save_json(SUGGEST_FILE, suggestions)
    return {"success": True, "likes": post["likes"], "liked": user.name in post["liked_by"]}


@router.put("/suggestions/{post_id}")
async def update_suggestion(request: Request, post_id: str, post_data: SuggestionPost):
    """활동 제안 수정 (작성자 or 관리자/조장)"""
    user = require_login(request)
    suggestions = load_json(SUGGEST_FILE)
    
    post = next((s for s in suggestions if s["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    real_author = post.get("_real_author", post.get("author", ""))
    if real_author != user.name and not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다.")
    
    post["title"] = post_data.title
    post["content"] = post_data.content
    post["category"] = post_data.category
    post["edited_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    save_json(SUGGEST_FILE, suggestions)
    
    return {"success": True}


@router.post("/suggestions/{post_id}/comment")
async def comment_suggestion(request: Request, post_id: str, comment: SuggestionComment):
    """활동 제안 댓글"""
    user = require_login(request)
    suggestions = load_json(SUGGEST_FILE)
    
    post = next((s for s in suggestions if s["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    new_comment = {
        "id": str(uuid.uuid4())[:8],
        "content": comment.content,
        "author": "익명" if comment.anonymous else user.name,
        "author_group": "" if comment.anonymous else user.group,
        "_real_author": user.name,
        "anonymous": comment.anonymous,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    post["comments"].append(new_comment)
    save_json(SUGGEST_FILE, suggestions)
    
    return {"success": True, "comment": new_comment}


@router.delete("/suggestions/{post_id}")
async def delete_suggestion(request: Request, post_id: str):
    """활동 제안 삭제"""
    user = require_login(request)
    suggestions = load_json(SUGGEST_FILE)
    
    post = next((s for s in suggestions if s["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    
    real_author = post.get("_real_author", post.get("author", ""))
    if real_author != user.name and not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다.")
    
    suggestions = [s for s in suggestions if s["id"] != post_id]
    save_json(SUGGEST_FILE, suggestions)
    
    return {"success": True}


# ===== 자기소개 (Self Introduction) =====

SELF_INTRO_FILE = os.path.join(DATA_DIR, "kubammunity_self_intros.json")
MEMBERS_PROFILE_FILE = os.path.join(DATA_DIR, "member_profiles.json")

class SelfIntroData(BaseModel):
    intro: str = ""
    preferred_languages: List[str] = []
    instagram: str = ""
    kakao_id: str = ""
    phone: str = ""
    english_name: str = ""
    nationality: str = ""


def sync_intro_to_profile(user_name: str, data: dict):
    """자기소개 데이터를 프로필에 동기화"""
    try:
        if os.path.exists(MEMBERS_PROFILE_FILE):
            with open(MEMBERS_PROFILE_FILE, "r", encoding="utf-8") as f:
                members = json.load(f)
        else:
            members = {"profiles": {}}
        
        profiles = members.get("profiles", {})
        # Find user profile by name
        user_id = None
        for uid, prof in profiles.items():
            if prof.get("name") == user_name:
                user_id = uid
                break
        if not user_id:
            user_id = user_name
        
        if user_id not in profiles:
            profiles[user_id] = {"name": user_name}
        
        # Sync fields
        if data.get("instagram"):
            profiles[user_id]["instagram"] = data["instagram"]
        if data.get("phone"):
            profiles[user_id]["phone"] = data["phone"]
        if data.get("intro"):
            profiles[user_id]["bio"] = data["intro"][:50] if len(data.get("intro", "")) > 50 else data["intro"]
        if data.get("english_name"):
            profiles[user_id]["english_name"] = data["english_name"]
        
        members["profiles"] = profiles
        with open(MEMBERS_PROFILE_FILE, "w", encoding="utf-8") as f:
            json.dump(members, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"sync_intro_to_profile error: {e}")


def sync_intro_to_member_intros(user_name: str, user_group: str, intro_text: str):
    """자기소개 데이터를 조원 소개에 동기화"""
    try:
        if os.path.exists(MEMBER_INTROS_FILE):
            with open(MEMBER_INTROS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {}
        
        if isinstance(data, list):
            data = {}
        
        if user_group not in data:
            data[user_group] = {}
        
        data[user_group][user_name] = intro_text
        
        with open(MEMBER_INTROS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"sync_intro_to_member_intros error: {e}")


def get_english_name_from_profile(user_name: str) -> str:
    """프로필에서 영어 닉네임 가져오기"""
    try:
        if os.path.exists(MEMBERS_PROFILE_FILE):
            with open(MEMBERS_PROFILE_FILE, "r", encoding="utf-8") as f:
                members = json.load(f)
            for uid, prof in members.get("profiles", {}).items():
                if prof.get("name") == user_name:
                    return prof.get("english_name", "")
    except Exception:
        pass
    return ""


def load_self_intros() -> list:
    if os.path.exists(SELF_INTRO_FILE):
        try:
            with open(SELF_INTRO_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []
    return []


def save_self_intros(data: list):
    with open(SELF_INTRO_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _public_self_intro_view(item: dict, user, is_super_admin: bool) -> dict:
    public = dict(item)
    if not public.get("english_name"):
        public["english_name"] = get_english_name_from_profile(public.get("author", ""))

    can_edit = (user and public.get("author") == user.name) or is_super_admin
    public["can_edit"] = can_edit
    if not can_edit:
        public.pop("phone", None)
    return public


@router.get("/self-intros")
async def get_self_intros(request: Request, group: str = "", name: str = "", country: str = "", lang: str = ""):
    """전체 자기소개 목록 (검색/필터 지원)"""
    user = get_current_user(request)
    intros = load_self_intros()
    
    # 검색 필터
    if group:
        intros = [i for i in intros if i.get("group", "") == group]
    if name:
        name_lower = name.lower()
        intros = [i for i in intros if name_lower in i.get("author", "").lower() or name_lower in (i.get("english_name") or "").lower()]
    if country:
        country_lower = country.lower()
        intros = [i for i in intros if country_lower in (i.get("nationality") or "").lower()]
    if lang:
        lang_lower = lang.lower()
        intros = [i for i in intros if any(lang_lower in l.lower() for l in i.get("preferred_languages", []))]
    
    # 최신순 정렬
    intros.sort(key=lambda x: x.get("updated_at", x.get("created_at", "")), reverse=True)
    
    # 본인 수정/삭제 가능 여부 표시 (유한음은 모든 소개 수정 가능)
    is_super_admin = user and user.name == "유한음"
    intros = [_public_self_intro_view(item, user, is_super_admin) for item in intros]
    
    # 고유 그룹/국가 목록 (필터 UI용)
    all_intros = load_self_intros()
    # 항상 1조~7조 + 운영진 포함
    fixed_groups = [f"{i}조" for i in range(1, 8)] + ["운영진"]
    data_groups = set(i.get("group", "") for i in all_intros if i.get("group"))
    groups = sorted(set(fixed_groups) | data_groups, key=lambda g: (0, int(g.replace('조','')) if g.endswith('조') and g[:-1].isdigit() else 99) if g != '운영진' else (1, 0))
    countries = sorted(set(i.get("nationality", "") for i in all_intros if i.get("nationality")))
    languages = sorted(set(l for i in all_intros for l in i.get("preferred_languages", []) if l))
    
    return {"intros": intros, "groups": groups, "countries": countries, "languages": languages}


@router.get("/self-intros/mine")
async def get_my_self_intro(request: Request):
    """내 자기소개 조회"""
    user = require_login(request)
    intros = load_self_intros()
    
    my_intro = next((i for i in intros if i.get("author") == user.name), None)
    
    # 프로필에서 english_name 보강
    if my_intro and not my_intro.get("english_name"):
        my_intro["english_name"] = get_english_name_from_profile(user.name)
    
    return {"intro": my_intro}


@router.post("/self-intros")
async def save_self_intro(request: Request, data: SelfIntroData):
    """자기소개 등록/수정 + 프로필/조원소개 동기화"""
    user = require_login(request)
    intros = load_self_intros()
    
    existing = next((i for i in intros if i.get("author") == user.name), None)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    # english_name fallback from profile if not provided
    english_name = data.english_name
    if not english_name:
        english_name = get_english_name_from_profile(user.name)
    
    nationality = data.nationality
    if not nationality and user.nationality:
        nationality = user.nationality
    
    if existing:
        existing["intro"] = data.intro
        existing["preferred_languages"] = data.preferred_languages
        existing["instagram"] = data.instagram
        existing["kakao_id"] = data.kakao_id
        existing["phone"] = data.phone
        existing["english_name"] = english_name
        existing["nationality"] = nationality
        existing["updated_at"] = now
        existing["group"] = user.group
        existing["role"] = user.role
    else:
        intros.append({
            "id": str(uuid.uuid4())[:8],
            "author": user.name,
            "group": user.group,
            "role": user.role,
            "intro": data.intro,
            "preferred_languages": data.preferred_languages,
            "instagram": data.instagram,
            "kakao_id": data.kakao_id,
            "phone": data.phone,
            "english_name": english_name,
            "nationality": nationality,
            "created_at": now,
            "updated_at": now
        })
    
    save_self_intros(intros)
    
    # === 동기화: 프로필에 반영 ===
    sync_data = {
        "instagram": data.instagram,
        "phone": data.phone,
        "intro": data.intro,
        "english_name": english_name
    }
    sync_intro_to_profile(user.name, sync_data)
    
    # === 동기화: 조원 소개에 반영 ===
    sync_intro_to_member_intros(user.name, user.group, data.intro)
    
    return {"success": True}


@router.put("/self-intros/{intro_id}")
async def admin_edit_self_intro(intro_id: str, request: Request, data: SelfIntroData):
    """관리자(유한음)가 특정 자기소개 수정"""
    user = require_login(request)
    if user.name != "유한음":
        raise HTTPException(status_code=403, detail="권한이 없습니다")
    
    intros = load_self_intros()
    target = next((i for i in intros if i.get("id") == intro_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="자기소개를 찾을 수 없습니다")
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    target["intro"] = data.intro
    target["preferred_languages"] = data.preferred_languages
    target["instagram"] = data.instagram
    target["kakao_id"] = data.kakao_id
    target["phone"] = data.phone
    if data.english_name:
        target["english_name"] = data.english_name
    if data.nationality:
        target["nationality"] = data.nationality
    target["updated_at"] = now
    
    save_self_intros(intros)
    
    # 원저자의 프로필/조원 소개에도 동기화
    author_name = target.get("author", "")
    author_group = target.get("group", "")
    if author_name:
        sync_data = {
            "instagram": data.instagram,
            "phone": data.phone,
            "intro": data.intro,
            "english_name": data.english_name or target.get("english_name", "")
        }
        sync_intro_to_profile(author_name, sync_data)
        if author_group:
            sync_intro_to_member_intros(author_name, author_group, data.intro)
    
    return {"success": True}


@router.delete("/self-intros")
async def delete_self_intro(request: Request):
    """본인 자기소개 삭제"""
    user = require_login(request)
    intros = load_self_intros()
    
    intros = [i for i in intros if i.get("author") != user.name]
    save_self_intros(intros)
    
    return {"success": True}


# ===== 조원 소개 (Member Intros - legacy) =====

class MemberIntro(BaseModel):
    intro: str


@router.get("/member-intros")
async def get_member_intros(request: Request, group: str = ""):
    """조원 자기소개 조회"""
    user = get_current_user(request)
    data = load_json(MEMBER_INTROS_FILE) if os.path.exists(MEMBER_INTROS_FILE) else {}
    if isinstance(data, list):
        data = {}
    
    # 조별 필터
    target_group = group or (user.group if user else "")
    group_intros = data.get(target_group, {})
    
    return {"intros": group_intros, "group": target_group}


@router.post("/member-intros")
async def save_member_intro(request: Request, intro_data: MemberIntro):
    """본인 자기소개 저장 + 자기소개탭에 동기화"""
    user = require_login(request)
    
    if os.path.exists(MEMBER_INTROS_FILE):
        with open(MEMBER_INTROS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    
    if isinstance(data, list):
        data = {}
    
    if user.group not in data:
        data[user.group] = {}
    
    data[user.group][user.name] = intro_data.intro
    
    with open(MEMBER_INTROS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    # === 동기화: 자기소개 탭에도 반영 ===
    intros = load_self_intros()
    existing = next((i for i in intros if i.get("author") == user.name), None)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if existing:
        existing["intro"] = intro_data.intro
        existing["updated_at"] = now
    else:
        intros.append({
            "id": str(uuid.uuid4())[:8],
            "author": user.name,
            "group": user.group,
            "role": user.role,
            "intro": intro_data.intro,
            "preferred_languages": [],
            "instagram": "",
            "kakao_id": "",
            "phone": "",
            "english_name": get_english_name_from_profile(user.name),
            "nationality": user.nationality or "",
            "created_at": now,
            "updated_at": now
        })
    save_self_intros(intros)
    
    return {"success": True}


# ===== 조별 Q&A =====

@router.get("/group-qna")
async def list_group_qna(request: Request):
    """조별 Q&A 목록 (본인 조만)"""
    user = require_login(request)
    posts = load_json(GROUP_QNA_FILE)
    
    # 본인 조 게시물만 필터
    group_posts = [p for p in posts if p.get("_real_group") == user.group or p.get("group") == user.group]
    group_posts.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    
    for p in group_posts:
        real_author = p.get("_real_author", p.get("author", ""))
        p["can_edit"] = (real_author == user.name) or user.is_admin or user.is_leader
    
    return {"posts": group_posts}


@router.post("/group-qna")
async def create_group_qna(request: Request, post: QnAPost):
    """조별 Q&A 등록"""
    user = require_login(request)
    posts = load_json(GROUP_QNA_FILE)
    
    new_post = {
        "id": str(uuid.uuid4())[:8],
        "title": post.title,
        "content": post.content,
        "author": "익명" if post.anonymous else user.name,
        "author_group": user.group,
        "_real_author": user.name,
        "_real_group": user.group,
        "group": user.group,
        "anonymous": post.anonymous,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "answers": [],
        "likes": 0,
        "liked_by": []
    }
    
    posts.append(new_post)
    save_json(GROUP_QNA_FILE, posts)
    return {"success": True}


# ===== 조별 제안 =====

@router.get("/group-suggestions")
async def list_group_suggestions(request: Request):
    """조별 제안 목록 (본인 조만)"""
    user = require_login(request)
    suggestions = load_json(GROUP_SUGGEST_FILE)
    
    group_posts = [s for s in suggestions if s.get("_real_group") == user.group or s.get("group") == user.group]
    group_posts.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    
    for s in group_posts:
        real_author = s.get("_real_author", s.get("author", ""))
        s["can_edit"] = (real_author == user.name) or user.is_admin or user.is_leader
    
    return {"suggestions": group_posts}


@router.post("/group-suggestions")
async def create_group_suggestion(request: Request):
    """조별 제안 등록"""
    user = require_login(request)
    body = await request.json()
    suggestions = load_json(GROUP_SUGGEST_FILE)
    
    new_post = {
        "id": str(uuid.uuid4())[:8],
        "title": body.get("title", ""),
        "content": body.get("content", ""),
        "category": "group",
        "author": "익명" if body.get("anonymous") else user.name,
        "author_group": user.group,
        "_real_author": user.name,
        "_real_group": user.group,
        "group": user.group,
        "anonymous": body.get("anonymous", False),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "comments": [],
        "likes": 0,
        "liked_by": []
    }
    
    suggestions.append(new_post)
    save_json(GROUP_SUGGEST_FILE, suggestions)
    return {"success": True}


# ===== 이미지 업로드 =====

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic"}
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10MB


@router.post("/upload-image")
async def upload_community_image(request: Request, file: UploadFile = File(...)):
    """커뮤니티 이미지 업로드 (최대 10MB, 이미지만)"""
    user = require_login(request)

    # 확장자 체크
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(status_code=400, detail="이미지 파일만 업로드 가능합니다 (jpg, png, gif, webp)")

    content = await file.read()
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=400, detail="파일 크기가 10MB를 초과합니다")

    detected_ext = _detect_community_image_extension(content)
    if not detected_ext:
        raise HTTPException(status_code=400, detail="유효한 이미지 파일만 업로드 가능합니다")

    # 날짜별 폴더로 정리
    date_str = datetime.now().strftime("%Y%m%d")
    upload_dir = COMMUNITY_UPLOAD_DIR / date_str
    upload_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex[:12]}.{detected_ext}"
    filepath = upload_dir / filename

    with open(filepath, "wb") as f:
        f.write(content)

    url = f"/uploads/kubammunity/{date_str}/{filename}"
    return {"success": True, "url": url}


# ===== 오래된 이미지 자동 정리 =====

def cleanup_old_community_images(days: int = 7):
    """1주일 이상 된 커뮤니티 글의 이미지를 자동 삭제"""
    now = datetime.now()
    cutoff = now - timedelta(days=days)
    cutoff_str = cutoff.strftime("%Y-%m-%d %H:%M")

    cleaned_files = 0

    for json_file in [QNA_FILE, SUGGEST_FILE, GROUP_QNA_FILE, GROUP_SUGGEST_FILE]:
        posts = load_json(json_file)
        modified = False

        for post in posts:
            created = post.get("created_at", "")
            if not created or created > cutoff_str:
                continue

            # 이미지 URL 목록 정리
            images = post.get("images", [])
            if not images:
                continue

            for img_url in images:
                # /uploads/kubammunity/20250101/xxx.jpg -> 실제 경로로 변환
                if img_url.startswith("/uploads/kubammunity/"):
                    rel_path = img_url.replace("/uploads/kubammunity/", "")
                    full_path = COMMUNITY_UPLOAD_DIR / rel_path
                    if full_path.exists():
                        try:
                            full_path.unlink()
                            cleaned_files += 1
                        except Exception:
                            pass

            post["images"] = []
            modified = True

        if modified:
            save_json(json_file, posts)

    return cleaned_files
