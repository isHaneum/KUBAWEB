"""
Exchange Student Community API
교환학생 커뮤니티 — Introductions, Questions, Meetups
"""
import json
import os
from datetime import datetime
from uuid import uuid4
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List

from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/exchange", tags=["exchange"])

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")

def _load_json(filename):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def _save_json(filename, data):
    path = os.path.join(DATA_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ==================== Models ====================

class IntroPost(BaseModel):
    content: str
    university: str = ""
    nationality: str = ""
    interests: str = ""

class QuestionPost(BaseModel):
    title: str
    content: str

class AnswerPost(BaseModel):
    content: str

class MeetupPost(BaseModel):
    title: str
    description: str
    date: str
    location: str
    max_people: int = 0

# ==================== Introductions ====================

@router.get("/intros")
async def get_intros(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    intros = _load_json("exchange_intros.json")
    return {"intros": sorted(intros, key=lambda x: x.get("created_at", ""), reverse=True)}

@router.post("/intros")
async def create_intro(request: Request, post: IntroPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    intros = _load_json("exchange_intros.json")
    
    # Check if user already has an intro — update it
    existing = next((i for i, p in enumerate(intros) if p["author"] == user.name and p["group"] == user.group), None)
    
    intro = {
        "id": str(uuid4())[:8],
        "author": user.name,
        "group": user.group,
        "content": post.content,
        "university": post.university or getattr(user, 'university', ''),
        "nationality": post.nationality or getattr(user, 'nationality', ''),
        "interests": post.interests,
        "created_at": datetime.now().isoformat(),
        "likes": [],
        "comments": []
    }
    
    if existing is not None:
        intro["id"] = intros[existing]["id"]
        intro["likes"] = intros[existing].get("likes", [])
        intro["comments"] = intros[existing].get("comments", [])
        intros[existing] = intro
    else:
        intros.append(intro)
    
    _save_json("exchange_intros.json", intros)
    return {"success": True}

@router.post("/intros/{intro_id}/like")
async def like_intro(request: Request, intro_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    intros = _load_json("exchange_intros.json")
    intro = next((p for p in intros if p["id"] == intro_id), None)
    if not intro:
        raise HTTPException(status_code=404)
    
    user_key = f"{user.name}_{user.group}"
    if user_key in intro.get("likes", []):
        intro["likes"].remove(user_key)
    else:
        intro.setdefault("likes", []).append(user_key)
    
    _save_json("exchange_intros.json", intros)
    return {"success": True, "count": len(intro["likes"])}

@router.post("/intros/{intro_id}/comment")
async def comment_intro(request: Request, intro_id: str, post: AnswerPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    intros = _load_json("exchange_intros.json")
    intro = next((p for p in intros if p["id"] == intro_id), None)
    if not intro:
        raise HTTPException(status_code=404)
    
    intro.setdefault("comments", []).append({
        "id": str(uuid4())[:8],
        "author": user.name,
        "group": user.group,
        "content": post.content,
        "created_at": datetime.now().isoformat()
    })
    
    _save_json("exchange_intros.json", intros)
    return {"success": True}

# ==================== Questions ====================

@router.get("/questions")
async def get_questions(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    questions = _load_json("exchange_questions.json")
    return {"questions": sorted(questions, key=lambda x: x.get("created_at", ""), reverse=True)}

@router.post("/questions")
async def create_question(request: Request, post: QuestionPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    questions = _load_json("exchange_questions.json")
    questions.append({
        "id": str(uuid4())[:8],
        "title": post.title,
        "content": post.content,
        "author": user.name,
        "group": user.group,
        "role": user.role,
        "created_at": datetime.now().isoformat(),
        "answers": [],
        "likes": []
    })
    
    _save_json("exchange_questions.json", questions)
    return {"success": True}

@router.post("/questions/{q_id}/answer")
async def answer_question(request: Request, q_id: str, post: AnswerPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    questions = _load_json("exchange_questions.json")
    q = next((q for q in questions if q["id"] == q_id), None)
    if not q:
        raise HTTPException(status_code=404)
    
    # Badge for Korean members helping exchange students
    badge = ""
    if user.role == "admin":
        badge = "Admin"
    elif user.role == "leader":
        badge = "Group Leader"
    elif user.role == "member":
        badge = "KUBA Member"
    elif user.role == "exchange":
        badge = "Exchange"
    
    q.setdefault("answers", []).append({
        "id": str(uuid4())[:8],
        "author": user.name,
        "group": user.group,
        "badge": badge,
        "content": post.content,
        "created_at": datetime.now().isoformat()
    })
    
    _save_json("exchange_questions.json", questions)
    return {"success": True}

@router.post("/questions/{q_id}/like")
async def like_question(request: Request, q_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    questions = _load_json("exchange_questions.json")
    q = next((q for q in questions if q["id"] == q_id), None)
    if not q:
        raise HTTPException(status_code=404)
    
    user_key = f"{user.name}_{user.group}"
    if user_key in q.get("likes", []):
        q["likes"].remove(user_key)
    else:
        q.setdefault("likes", []).append(user_key)
    
    _save_json("exchange_questions.json", questions)
    return {"success": True, "count": len(q["likes"])}

# ==================== Meetups ====================

@router.get("/meetups")
async def get_meetups(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    meetups = _load_json("exchange_meetups.json")
    return {"meetups": sorted(meetups, key=lambda x: x.get("date", ""), reverse=False)}

@router.post("/meetups")
async def create_meetup(request: Request, post: MeetupPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    meetups = _load_json("exchange_meetups.json")
    meetups.append({
        "id": str(uuid4())[:8],
        "title": post.title,
        "description": post.description,
        "date": post.date,
        "location": post.location,
        "max_people": post.max_people,
        "author": user.name,
        "group": user.group,
        "created_at": datetime.now().isoformat(),
        "participants": [f"{user.name}_{user.group}"],
        "comments": []
    })
    
    _save_json("exchange_meetups.json", meetups)
    return {"success": True}

@router.post("/meetups/{m_id}/join")
async def join_meetup(request: Request, m_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    meetups = _load_json("exchange_meetups.json")
    m = next((m for m in meetups if m["id"] == m_id), None)
    if not m:
        raise HTTPException(status_code=404)
    
    user_key = f"{user.name}_{user.group}"
    if user_key in m.get("participants", []):
        m["participants"].remove(user_key)
        joined = False
    else:
        if m.get("max_people", 0) > 0 and len(m.get("participants", [])) >= m["max_people"]:
            return {"success": False, "message": "This meetup is full!"}
        m.setdefault("participants", []).append(user_key)
        joined = True
    
    _save_json("exchange_meetups.json", meetups)
    return {"success": True, "joined": joined, "count": len(m["participants"])}

@router.post("/meetups/{m_id}/comment")
async def comment_meetup(request: Request, m_id: str, post: AnswerPost):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    
    meetups = _load_json("exchange_meetups.json")
    m = next((m for m in meetups if m["id"] == m_id), None)
    if not m:
        raise HTTPException(status_code=404)
    
    m.setdefault("comments", []).append({
        "id": str(uuid4())[:8],
        "author": user.name,
        "group": user.group,
        "content": post.content,
        "created_at": datetime.now().isoformat()
    })
    
    _save_json("exchange_meetups.json", meetups)
    return {"success": True}
