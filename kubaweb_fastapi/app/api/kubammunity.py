"""
KUBAmmunity API - Q&A 게시판 + 활동 제안
모든 부원, 운영진, 교환학생 공유 커뮤니티
"""
import json
import os
import uuid
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List

from app.auth.dependencies import get_current_user, require_login

router = APIRouter(prefix="/api/kubammunity", tags=["kubammunity"])

DATA_DIR = "/home/gksdm/kubaweb_fastapi/data"
QNA_FILE = os.path.join(DATA_DIR, "kubammunity_qna.json")
SUGGEST_FILE = os.path.join(DATA_DIR, "kubammunity_suggestions.json")
GROUP_QNA_FILE = os.path.join(DATA_DIR, "kubammunity_group_qna.json")
GROUP_SUGGEST_FILE = os.path.join(DATA_DIR, "kubammunity_group_suggestions.json")
MEMBER_INTROS_FILE = os.path.join(DATA_DIR, "kubammunity_member_intros.json")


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


# ===== Q&A =====

class QnAPost(BaseModel):
    title: str
    content: str
    anonymous: bool = False


class QnAAnswer(BaseModel):
    content: str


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
    
    # Add editability flag for each post
    if user:
        for p in page_posts:
            real_author = p.get("_real_author", p.get("author", ""))
            p["can_edit"] = (real_author == user.name) or user.is_admin or user.is_leader
    
    return {
        "posts": page_posts,
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit
    }


@router.post("/qna")
async def create_qna(request: Request, post: QnAPost):
    """Q&A 질문 등록"""
    user = require_login(request)
    posts = load_json(QNA_FILE)
    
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
        "liked_by": []
    }
    
    posts.append(new_post)
    save_json(QNA_FILE, posts)
    
    return {"success": True, "post": new_post}


@router.get("/qna/{post_id}")
async def get_qna(request: Request, post_id: str):
    """Q&A 상세"""
    posts = load_json(QNA_FILE)
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return {"post": post}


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
        "author": user.name,
        "author_group": user.group,
        "role_badge": role_badge,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "likes": 0,
        "liked_by": []
    }
    
    post["answers"].append(new_answer)
    save_json(QNA_FILE, posts)
    
    return {"success": True, "answer": new_answer}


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


class SuggestionComment(BaseModel):
    content: str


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
    
    # Add editability flag
    if user:
        for s in page_suggestions:
            real_author = s.get("_real_author", s.get("author", ""))
            s["can_edit"] = (real_author == user.name) or user.is_admin or user.is_leader
    
    return {
        "suggestions": page_suggestions,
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
        "liked_by": []
    }
    
    suggestions.append(new_post)
    save_json(SUGGEST_FILE, suggestions)
    
    return {"success": True, "suggestion": new_post}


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
        "author": user.name,
        "author_group": user.group,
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

class SelfIntroData(BaseModel):
    intro: str = ""
    preferred_languages: List[str] = []
    instagram: str = ""
    kakao_id: str = ""
    phone: str = ""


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


@router.get("/self-intros")
async def get_self_intros(request: Request):
    """전체 자기소개 목록"""
    user = get_current_user(request)
    intros = load_self_intros()
    
    # 최신순 정렬
    intros.sort(key=lambda x: x.get("updated_at", x.get("created_at", "")), reverse=True)
    
    # 본인 수정/삭제 가능 여부 표시
    for item in intros:
        item["can_edit"] = (user and item.get("author") == user.name)
    
    return {"intros": intros}


@router.get("/self-intros/mine")
async def get_my_self_intro(request: Request):
    """내 자기소개 조회"""
    user = require_login(request)
    intros = load_self_intros()
    
    my_intro = next((i for i in intros if i.get("author") == user.name), None)
    
    return {"intro": my_intro}


@router.post("/self-intros")
async def save_self_intro(request: Request, data: SelfIntroData):
    """자기소개 등록/수정"""
    user = require_login(request)
    intros = load_self_intros()
    
    existing = next((i for i in intros if i.get("author") == user.name), None)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    if existing:
        existing["intro"] = data.intro
        existing["preferred_languages"] = data.preferred_languages
        existing["instagram"] = data.instagram
        existing["kakao_id"] = data.kakao_id
        existing["phone"] = data.phone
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
            "created_at": now,
            "updated_at": now
        })
    
    save_self_intros(intros)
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
    """본인 자기소개 저장"""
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
