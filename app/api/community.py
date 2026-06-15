"""
조 커뮤니티 API
"""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import json
import os

from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/community", tags=["community"])

# 데이터 파일 경로
DATA_FILE = "data/community_posts.json"
MEMBERS_FILE = "data/member_profiles.json"

def ensure_data_file():
    """데이터 파일이 없으면 생성"""
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(DATA_FILE):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"posts": [], "next_id": 1}, f, ensure_ascii=False)

def load_data():
    """데이터 로드"""
    ensure_data_file()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"posts": [], "next_id": 1}

def save_data(data):
    """데이터 저장"""
    ensure_data_file()
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def ensure_members_file():
    """멤버 프로필 파일이 없으면 생성"""
    os.makedirs("data", exist_ok=True)
    if not os.path.exists(MEMBERS_FILE):
        with open(MEMBERS_FILE, "w", encoding="utf-8") as f:
            json.dump({"profiles": {}}, f, ensure_ascii=False)

def load_members():
    """멤버 프로필 로드"""
    ensure_members_file()
    try:
        with open(MEMBERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"profiles": {}}

def save_members(data):
    """멤버 프로필 저장"""
    ensure_members_file()
    with open(MEMBERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

class PostCreate(BaseModel):
    content: str
    post_type: Optional[str] = "general"  # general, recruit, suggest
    image_url: Optional[str] = None
    event_date: Optional[str] = None
    event_time: Optional[str] = None
    event_place: Optional[str] = None
    kakao_link: Optional[str] = None
    participants: Optional[List[str]] = None

class CommentCreate(BaseModel):
    content: str

class ProfileUpdate(BaseModel):
    student_id: Optional[str] = None
    department: Optional[str] = None
    phone: Optional[str] = None
    instagram: Optional[str] = None
    birthday: Optional[str] = None
    gender: Optional[str] = None  # 남/여
    mbti: Optional[str] = None
    bio: Optional[str] = None
    photo_url: Optional[str] = None
    role: Optional[str] = None  # 조장, 부조장, 조원
    english_name: Optional[str] = None  # English nickname

@router.get("/posts")
async def get_posts(request: Request):
    """게시글 목록 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    posts = data.get("posts", [])
    
    # 사용자의 조에 해당하는 게시글만 필터링
    user_group = user.group
    filtered_posts = [p for p in posts if p.get("group") == user_group]
    
    # 최신순 정렬
    filtered_posts.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    
    # 사용자 정보 추가
    for post in filtered_posts:
        post["is_mine"] = post.get("author") == user.name
        post["is_liked"] = user.name in post.get("likes_by", [])
        post["is_joined"] = user.name in post.get("joins_by", [])
        post["likes"] = len(post.get("likes_by", []))
        post["joins"] = len(post.get("joins_by", []))
        post["comments_count"] = len(post.get("comments", []))
    
    return {"posts": filtered_posts}

@router.post("/posts")
async def create_post(post: PostCreate, request: Request):
    """게시글 작성"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    
    new_post = {
        "id": data.get("next_id", 1),
        "content": post.content,
        "post_type": post.post_type or "general",
        "image_url": post.image_url,
        "author": user.name,
        "group": user.group,
        "created_at": datetime.now().isoformat(),
        "event_date": post.event_date or "",
        "event_time": post.event_time or "",
        "event_place": post.event_place or "",
        "kakao_link": post.kakao_link or "",
        "participants": post.participants or [],
        "likes_by": [],
        "joins_by": [],
        "comments": []
    }
    
    data["posts"].append(new_post)
    data["next_id"] = data.get("next_id", 1) + 1
    save_data(data)
    
    # KUpid 하트 보상: 일 1회 커뮤니티 게시글 작성
    try:
        from app.api.kupid import award_heart, _load, HEARTS_FILE, _today
        hearts = _load(HEARTS_FILE)
        if user.name in hearts:
            today = _today()
            already_today = any(h.get("type") == "community_post" and h.get("date") == today
                                for h in hearts[user.name].get("history", []))
            if not already_today:
                award_heart(user.name, 1, "community_post", "KUmmunity 게시글 작성 / Community post")
    except Exception:
        pass
    
    return {"success": True, "post": new_post}

@router.put("/posts/{post_id}")
async def update_post(post_id: int, post: PostCreate, request: Request):
    """게시글 수정 (작성자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    posts = data.get("posts", [])
    
    for p in posts:
        if p.get("id") == post_id:
            if p.get("author") != user.name and not user.is_admin:
                raise HTTPException(status_code=403, detail="본인 게시글만 수정 가능")
            p["content"] = post.content
            p["post_type"] = post.post_type or p.get("post_type", "general")
            p["image_url"] = post.image_url or p.get("image_url")
            p["event_date"] = post.event_date or ""
            p["event_time"] = post.event_time or ""
            p["event_place"] = post.event_place or ""
            p["kakao_link"] = post.kakao_link or ""
            p["participants"] = post.participants or []
            p["updated_at"] = datetime.now().isoformat()
            save_data(data)
            return {"success": True, "post": p}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

@router.delete("/posts/{post_id}")
async def delete_post(post_id: int, request: Request):
    """게시글 삭제"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    posts = data.get("posts", [])
    
    for i, post in enumerate(posts):
        if post.get("id") == post_id:
            if post.get("author") != user.name:
                raise HTTPException(status_code=403, detail="본인 게시글만 삭제 가능")
            posts.pop(i)
            save_data(data)
            return {"success": True}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

@router.post("/posts/{post_id}/like")
async def toggle_like(post_id: int, request: Request):
    """좋아요 토글"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    
    for post in data.get("posts", []):
        if post.get("id") == post_id:
            likes_by = post.get("likes_by", [])
            if user.name in likes_by:
                likes_by.remove(user.name)
            else:
                likes_by.append(user.name)
            post["likes_by"] = likes_by
            save_data(data)
            return {"success": True, "likes": len(likes_by)}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

@router.get("/posts/{post_id}/comments")
async def get_comments(post_id: int, request: Request):
    """댓글 목록 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    
    for post in data.get("posts", []):
        if post.get("id") == post_id:
            return {"comments": post.get("comments", [])}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

@router.post("/posts/{post_id}/comments")
async def add_comment(post_id: int, comment: CommentCreate, request: Request):
    """댓글 작성"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    
    for post in data.get("posts", []):
        if post.get("id") == post_id:
            new_comment = {
                "id": len(post.get("comments", [])) + 1,
                "content": comment.content,
                "author": user.name,
                "created_at": datetime.now().isoformat()
            }
            if "comments" not in post:
                post["comments"] = []
            post["comments"].append(new_comment)
            save_data(data)
            return {"success": True, "comment": new_comment}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

@router.post("/posts/{post_id}/join")
async def toggle_join(post_id: int, request: Request):
    """참가 토글 (모집글)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    data = load_data()
    
    for post in data.get("posts", []):
        if post.get("id") == post_id:
            joins_by = post.get("joins_by", [])
            if user.name in joins_by:
                joins_by.remove(user.name)
            else:
                joins_by.append(user.name)
            post["joins_by"] = joins_by
            save_data(data)
            return {"success": True, "joins": len(joins_by)}
    
    raise HTTPException(status_code=404, detail="게시글을 찾을 수 없음")

# ===== 조원 정보 API =====

@router.get("/members")
async def get_members(request: Request):
    """같은 조의 조원 목록 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    members_data = load_members()
    profiles = members_data.get("profiles", {})
    
    # 같은 조의 멤버만 필터링
    user_group = user.group
    members = []
    
    for user_id, profile in profiles.items():
        if profile.get("group") == user_group:
            members.append({
                "user_id": user_id,
                "name": profile.get("name", ""),
                "student_id": profile.get("student_id", ""),
                "department": profile.get("department", ""),
                "phone": profile.get("phone", ""),
                "instagram": profile.get("instagram", ""),
                "birthday": profile.get("birthday", ""),
                "mbti": profile.get("mbti", ""),
                "bio": profile.get("bio", ""),
                "photo_url": profile.get("photo_url", ""),
                "role": profile.get("role", "조원")
            })
    
    return {"members": members}

@router.get("/profile")
async def get_my_profile(request: Request, name: Optional[str] = None):
    """내 프로필 조회 (또는 name 파라미터로 다른 사용자 조회)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    members_data = load_members()
    profiles = members_data.get("profiles", {})
    
    # name 파라미터가 있으면 해당 사용자 조회
    if name:
        # 이름으로 프로필 찾기
        for user_id, profile in profiles.items():
            if profile.get("name") == name:
                return {"profile": profile}
        # 없으면 빈 프로필 반환
        return {"profile": {"name": name}}
    
    # name이 없으면 본인 프로필
    user_id = str(user.id) if hasattr(user, 'id') else user.name
    profile = profiles.get(user_id, {})
    
    # 기본 정보 포함
    profile["name"] = user.name
    profile["group"] = user.group
    
    return {"profile": profile}

@router.put("/profile")
async def update_profile(profile_data: ProfileUpdate, request: Request):
    """프로필 업데이트 + 자기소개 동기화"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    members_data = load_members()
    profiles = members_data.get("profiles", {})
    
    user_id = str(user.id) if hasattr(user, 'id') else user.name
    
    if user_id not in profiles:
        profiles[user_id] = {
            "name": user.name,
            "group": user.group
        }
    
    # 프로필 필드 업데이트
    update_dict = profile_data.model_dump(exclude_unset=True)
    for key, value in update_dict.items():
        if value is not None:
            profiles[user_id][key] = value
    
    profiles[user_id]["updated_at"] = datetime.now().isoformat()
    
    members_data["profiles"] = profiles
    save_members(members_data)
    
    # === 동기화: 자기소개 탭에 반영 ===
    try:
        from app.api.kubammunity import load_self_intros, save_self_intros, MEMBER_INTROS_FILE
        intros = load_self_intros()
        existing = next((i for i in intros if i.get("author") == user.name), None)
        if existing:
            # 프로필에서 변경된 필드만 동기화
            if profile_data.instagram is not None:
                existing["instagram"] = profile_data.instagram
            if profile_data.phone is not None:
                existing["phone"] = profile_data.phone
            if profile_data.bio is not None:
                # bio가 변경되면 intro가 비어있을 때만 기본값 업데이트
                if not existing.get("intro"):
                    existing["intro"] = profile_data.bio
            if profile_data.english_name is not None:
                existing["english_name"] = profile_data.english_name
            existing["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            save_self_intros(intros)
    except Exception as e:
        print(f"Profile->SelfIntro sync error: {e}")
    
    return {"success": True, "profile": profiles[user_id]}

@router.get("/profile/check")
async def check_profile_complete(request: Request):
    """프로필 완성 여부 확인"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    members_data = load_members()
    profiles = members_data.get("profiles", {})
    
    user_id = str(user.id) if hasattr(user, 'id') else user.name
    profile = profiles.get(user_id, {})
    
    # 필수 필드 확인
    required_fields = ["student_id", "department", "phone", "birthday", "gender"]
    missing_fields = []
    
    for field in required_fields:
        if not profile.get(field):
            missing_fields.append(field)
    
    is_complete = len(missing_fields) == 0
    
    return {
        "is_complete": is_complete,
        "missing_fields": missing_fields,
        "profile": profile
    }
