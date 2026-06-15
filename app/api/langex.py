"""
랭익(Language Exchange) API
외국인 버디와 한국인 조원 간 언어 교환 모임 관리
"""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import pandas as pd
import os
import uuid

from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/langex", tags=["langex"])

# 데이터 파일 경로
DATA_DIR = "/home/gksdm/kubaweb_fastapi/data"

# 지원 언어
LANGUAGES = {
    "영어": {"emoji": "", "name_en": "English"},
    "중국어": {"emoji": "", "name_en": "Chinese"},
    "일본어": {"emoji": "", "name_en": "Japanese"},
    "스페인어": {"emoji": "", "name_en": "Spanish"},
    "프랑스어": {"emoji": "", "name_en": "French"},
}

# 주제 목록
TOPICS = [
    "일상회화",
    "공인어학성적",
    "유행어/슬랭",
    "속담/관용어",
    "방언/사투리",
    "문화 교류",
    "기타"
]

# 표현 카테고리
EXPRESSION_CATEGORIES = [
    "인사",
    "일상",
    "유행어",
    "속담/관용어",
    "방언",
    "문화"
]


def load_csv(filename):
    """CSV 파일 로드"""
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        try:
            df = pd.read_csv(path, encoding='utf-8')
            # NaN 값을 빈 문자열로 변환
            df = df.fillna('')
            return df
        except:
            return pd.DataFrame()
    return pd.DataFrame()


def save_csv(df, filename):
    """CSV 파일 저장"""
    path = os.path.join(DATA_DIR, filename)
    df.to_csv(path, index=False, encoding='utf-8')


def _get_english_name_map():
    """self_intros + users.csv 에서 이름 -> english_name 매핑"""
    name_map = {}
    try:
        from app.api.kubammunity import load_self_intros
        intros = load_self_intros()
        for item in intros:
            author = item.get("author", "")
            en = item.get("english_name", "")
            if author and en:
                name_map[author] = en
    except:
        pass
    return name_map


# ===== 번개 모임 API =====

class MeetingCreate(BaseModel):
    language: str
    title: str
    description: Optional[str] = ""
    topic: str
    date: str
    time: str
    location: Optional[str] = ""
    location_detail: Optional[str] = ""
    max_korean: Optional[int] = 5
    max_buddy: Optional[int] = 3
    kakao_link: Optional[str] = ""
    participants_list: Optional[str] = ""
    level: Optional[str] = "중급"


class MeetingUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    date: Optional[str] = None
    time: Optional[str] = None
    location: Optional[str] = None
    location_detail: Optional[str] = None
    kakao_link: Optional[str] = None


@router.get("/meetings")
async def get_meetings(
    request: Request,
    language: Optional[str] = None,
    status: Optional[str] = "open",
    limit: int = 20,
    offset: int = 0
):
    """번개 목록 조회 (페이지네이션 지원)"""
    df = load_csv("langex_meetings.csv")
    
    if df.empty:
        return {"meetings": [], "total": 0, "languages": list(LANGUAGES.keys())}
    
    # 필터링
    if language and language != "전체":
        df = df[df["language"].str.contains(language, na=False)]
    
    if status:
        if status == "active":
            # open + closed (not completed)
            df = df[df["status"].isin(["open", "closed"])]
        else:
            df = df[df["status"] == status]
    else:
        # 기본: open + closed
        df = df[df["status"].isin(["open", "closed"])]
    
    # 날짜순 정렬 (가까운 날짜 먼저)
    df = df.sort_values(by=["date", "time"])
    
    total = len(df)
    df = df.iloc[offset:offset+limit]
    
    # 참가자 수 계산
    df_participants = load_csv("langex_participants.csv")
    
    # english_name 매핑
    en_name_map = _get_english_name_map()
    
    # 현재 로그인 유저
    current_user = get_current_user(request)
    current_user_name = current_user.name if current_user else ""
    # 조장/부장/운영진 여부
    is_staff_user = False
    if current_user:
        is_staff_user = current_user.group == "운영진" or current_user.role in ["leader", "admin"] or (hasattr(current_user, 'position') and current_user.position and "부장" in current_user.position)
    
    meetings = []
    for _, row in df.iterrows():
        meeting_id = str(row["id"])
        creator_id = str(row.get("creator_id", ""))
        
        # 참가자 수 계산
        participant_names = []
        participant_details = []
        if not df_participants.empty:
            participants = df_participants[df_participants["meeting_id"].astype(str) == meeting_id]
            korean_count = len(participants[participants["user_type"] == "korean"])
            buddy_count = len(participants[participants["user_type"] == "buddy"])
            for _, pp in participants.iterrows():
                pname = str(pp["user_name"])
                participant_names.append(pname)
                participant_details.append({
                    "name": pname,
                    "english_name": en_name_map.get(pname, ""),
                    "type": str(pp["user_type"])
                })
        else:
            korean_count = 0
            buddy_count = 0
        
        # 안전한 숫자 변환
        try:
            max_korean = int(row.get("max_korean", 5)) if row.get("max_korean", "") != "" else 5
        except:
            max_korean = 5
        try:
            max_buddy = int(row.get("max_buddy", 3)) if row.get("max_buddy", "") != "" else 3
        except:
            max_buddy = 3
        
        meetings.append({
            "id": meeting_id,
            "language": str(row.get("language", "")),
            "language_emoji": LANGUAGES.get(str(row.get("language", "")), {}).get("emoji", ""),
            "title": str(row.get("title", "")),
            "description": str(row.get("description", "")),
            "topic": str(row.get("topic", "")),
            "level": str(row.get("level", "중급")),
            "date": str(row.get("date", "")),
            "time": str(row.get("time", "")),
            "location": str(row.get("location", "")),
            "location_detail": str(row.get("location_detail", "")),
            "creator_id": creator_id,
            "creator_name": creator_id,
            "creator_english_name": en_name_map.get(creator_id, ""),
            "creator_type": str(row.get("creator_type", "")),
            "is_creator": creator_id == current_user_name,
            "is_staff": is_staff_user,
            "max_korean": max_korean,
            "max_buddy": max_buddy,
            "korean_count": korean_count,
            "buddy_count": buddy_count,
            "participants": participant_names,
            "participants_detail": participant_details,
            "kakao_link": str(row.get("kakao_link", "")),
            "participants_list": str(row.get("participants_list", "")),
            "status": str(row.get("status", "")),
            "created_at": str(row.get("created_at", ""))
        })
    
    return {
        "meetings": meetings,
        "total": total,
        "languages": list(LANGUAGES.keys()),
        "topics": TOPICS,
        "en_name_map": en_name_map
    }


@router.post("/meetings")
async def create_meeting(meeting: MeetingCreate, request: Request):
    """번개 생성"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    # 다중 언어 허용 (쉼표 구분)
    if not meeting.language.strip():
        raise HTTPException(status_code=400, detail="언어를 선택해주세요")
    
    df = load_csv("langex_meetings.csv")
    
    new_id = str(uuid.uuid4())[:8]
    
    user_type = "buddy" if user.is_buddy else "korean"
    
    new_meeting = {
        "id": new_id,
        "creator_id": user.name,
        "creator_type": user_type,
        "language": meeting.language,
        "title": meeting.title,
        "description": meeting.description,
        "topic": meeting.topic,
        "date": meeting.date,
        "time": meeting.time,
        "location": meeting.location,
        "location_detail": meeting.location_detail,
        "max_korean": meeting.max_korean,
        "max_buddy": meeting.max_buddy,
        "level": meeting.level or "중급",
        "kakao_link": meeting.kakao_link or "",
        "participants_list": meeting.participants_list or "",
        "status": "open",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    df = pd.concat([df, pd.DataFrame([new_meeting])], ignore_index=True)
    save_csv(df, "langex_meetings.csv")
    
    # 생성자를 자동으로 참가자로 추가
    df_participants = load_csv("langex_participants.csv")
    creator_participant = {
        "meeting_id": new_id,
        "user_id": user.name,
        "user_type": user_type,
        "user_name": user.name,
        "status": "joined",
        "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    df_participants = pd.concat([df_participants, pd.DataFrame([creator_participant])], ignore_index=True)
    save_csv(df_participants, "langex_participants.csv")
    
    return {"success": True, "meeting_id": new_id}


@router.put("/meetings/{meeting_id}")
async def update_meeting(meeting_id: str, meeting: MeetingUpdate, request: Request):
    """번개 수정 (생성자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df = load_csv("langex_meetings.csv")
    m = df[df["id"].astype(str) == meeting_id]
    if m.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    is_staff = user.group == "운영진" or user.role in ["leader", "admin"] or (hasattr(user, 'position') and user.position and "부장" in user.position)
    if m.iloc[0]["creator_id"] != user.name and not is_staff:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다")
    
    idx = m.index[0]
    # Only update fields that are provided
    if meeting.title is not None:
        df.at[idx, "title"] = meeting.title
    if meeting.description is not None:
        df.at[idx, "description"] = meeting.description
    if meeting.date is not None:
        df.at[idx, "date"] = meeting.date
    if meeting.time is not None:
        df.at[idx, "time"] = meeting.time
    if meeting.location is not None:
        df.at[idx, "location"] = meeting.location
    if meeting.location_detail is not None:
        df.at[idx, "location_detail"] = meeting.location_detail
    if meeting.kakao_link is not None:
        df.at[idx, "kakao_link"] = meeting.kakao_link
    save_csv(df, "langex_meetings.csv")
    
    return {"success": True}


@router.get("/meetings/{meeting_id}")
async def get_meeting_detail(meeting_id: str, request: Request):
    """번개 상세 조회"""
    df = load_csv("langex_meetings.csv")
    
    if df.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    meeting = df[df["id"].astype(str) == meeting_id]
    if meeting.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    row = meeting.iloc[0]
    
    # 참가자 목록
    df_participants = load_csv("langex_participants.csv")
    participants = []
    
    if not df_participants.empty:
        p_list = df_participants[df_participants["meeting_id"].astype(str) == meeting_id]
        for _, p in p_list.iterrows():
            participants.append({
                "user_id": p["user_id"],
                "user_type": p["user_type"],
                "user_name": p["user_name"],
                "status": p["status"],
                "joined_at": p.get("joined_at", "")
            })
    
    return {
        "id": meeting_id,
        "language": row["language"],
        "language_emoji": LANGUAGES.get(row["language"], {}).get("emoji", ""),
        "title": row["title"],
        "description": row.get("description", ""),
        "topic": row["topic"],
        "date": row["date"],
        "time": row["time"],
        "location": row["location"],
        "location_detail": row.get("location_detail", ""),
        "creator_id": row["creator_id"],
        "creator_type": row["creator_type"],
        "max_korean": int(row.get("max_korean", 5)),
        "max_buddy": int(row.get("max_buddy", 3)),
        "kakao_link": str(row.get("kakao_link", "")),
        "participants_list": str(row.get("participants_list", "")),
        "status": row["status"],
        "participants": participants,
        "created_at": row.get("created_at", "")
    }


@router.post("/meetings/{meeting_id}/join")
async def join_meeting(meeting_id: str, request: Request):
    """번개 참여"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df_meetings = load_csv("langex_meetings.csv")
    df_participants = load_csv("langex_participants.csv")
    
    # 번개 확인
    meeting = df_meetings[df_meetings["id"].astype(str) == meeting_id]
    if meeting.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    row = meeting.iloc[0]
    
    # 이미 참여 중인지 확인
    if not df_participants.empty:
        existing = df_participants[
            (df_participants["meeting_id"].astype(str) == meeting_id) &
            (df_participants["user_id"] == user.name)
        ]
        if not existing.empty:
            raise HTTPException(status_code=400, detail="이미 참여 중입니다")
        
        # 인원 제한 확인
        user_type = "buddy" if user.is_buddy else "korean"
        
        korean_count = len(df_participants[
            (df_participants["meeting_id"].astype(str) == meeting_id) &
            (df_participants["user_type"] == "korean")
        ])
        buddy_count = len(df_participants[
            (df_participants["meeting_id"].astype(str) == meeting_id) &
            (df_participants["user_type"] == "buddy")
        ])
        
        if user_type == "korean" and korean_count >= int(row.get("max_korean", 5)):
            raise HTTPException(status_code=400, detail="한국인 인원이 마감되었습니다")
        if user_type == "buddy" and buddy_count >= int(row.get("max_buddy", 3)):
            raise HTTPException(status_code=400, detail="버디 인원이 마감되었습니다")
    else:
        user_type = "buddy" if user.is_buddy else "korean"
    
    # 참가자 추가
    new_participant = {
        "meeting_id": meeting_id,
        "user_id": user.name,
        "user_type": user_type,
        "user_name": user.name,
        "status": "joined",
        "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    df_participants = pd.concat([df_participants, pd.DataFrame([new_participant])], ignore_index=True)
    save_csv(df_participants, "langex_participants.csv")
    
    return {"success": True}


@router.post("/meetings/{meeting_id}/leave")
async def leave_meeting(meeting_id: str, request: Request):
    """번개 참여 취소"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df_participants = load_csv("langex_participants.csv")
    
    if df_participants.empty:
        raise HTTPException(status_code=400, detail="참여 기록이 없습니다")
    
    # 참여 기록 삭제
    mask = (df_participants["meeting_id"].astype(str) == meeting_id) & (df_participants["user_id"] == user.name)
    
    if not mask.any():
        raise HTTPException(status_code=400, detail="참여 기록이 없습니다")
    
    df_participants = df_participants[~mask]
    save_csv(df_participants, "langex_participants.csv")
    
    return {"success": True}


@router.post("/meetings/{meeting_id}/close")
async def close_meeting_recruitment(meeting_id: str, request: Request):
    """번개 모집 마감 (생성자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df = load_csv("langex_meetings.csv")
    meeting = df[df["id"].astype(str) == meeting_id]
    if meeting.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    is_staff = user.group == "운영진" or user.role in ["leader", "admin"] or (hasattr(user, 'position') and user.position and "부장" in user.position)
    if meeting.iloc[0]["creator_id"] != user.name and not is_staff:
        raise HTTPException(status_code=403, detail="마감 권한이 없습니다")
    
    idx = meeting.index[0]
    df.at[idx, "status"] = "closed"
    save_csv(df, "langex_meetings.csv")
    
    return {"success": True}


@router.delete("/meetings/{meeting_id}")
async def delete_meeting(meeting_id: str, request: Request):
    """번개 삭제 (생성자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df = load_csv("langex_meetings.csv")
    
    meeting = df[df["id"].astype(str) == meeting_id]
    if meeting.empty:
        raise HTTPException(status_code=404, detail="번개를 찾을 수 없습니다")
    
    # 권한 확인: 생성자, 조장, 부장, 운영진만 삭제 가능
    is_staff = user.group == "운영진" or user.role in ["leader", "admin"] or (hasattr(user, 'position') and user.position and "부장" in user.position)
    if meeting.iloc[0]["creator_id"] != user.name and not is_staff:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다")
    
    df = df[df["id"].astype(str) != meeting_id]
    save_csv(df, "langex_meetings.csv")
    
    # 참가자도 삭제
    df_participants = load_csv("langex_participants.csv")
    if not df_participants.empty:
        df_participants = df_participants[df_participants["meeting_id"].astype(str) != meeting_id]
        save_csv(df_participants, "langex_participants.csv")
    
    return {"success": True}


# ===== 카페 API =====

@router.get("/cafes")
async def get_cafes():
    """추천 카페 목록"""
    df = load_csv("langex_cafes.csv")
    
    if df.empty:
        return {"cafes": []}
    
    cafes = []
    for _, row in df.iterrows():
        cafes.append({
            "id": str(row["id"]),
            "name": row["name"],
            "address": row["address"],
            "capacity": int(row["capacity"]),
            "features": row.get("features", "").split("/"),
            "map_link": row.get("map_link", "")
        })
    
    return {"cafes": cafes}


class CafeCreate(BaseModel):
    name: str
    address: str
    capacity: int
    features: str
    map_link: Optional[str] = ""


@router.post("/cafes")
async def add_cafe(cafe: CafeCreate, request: Request):
    """카페 등록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df = load_csv("langex_cafes.csv")
    
    new_id = len(df) + 1 if not df.empty else 1
    
    new_cafe = {
        "id": new_id,
        "name": cafe.name,
        "address": cafe.address,
        "capacity": cafe.capacity,
        "features": cafe.features,
        "map_link": cafe.map_link,
        "added_by": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d")
    }
    
    df = pd.concat([df, pd.DataFrame([new_cafe])], ignore_index=True)
    save_csv(df, "langex_cafes.csv")
    
    return {"success": True, "cafe_id": new_id}


# ===== 표현 라이브러리 API =====

@router.get("/expressions")
async def get_expressions(
    language: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    """표현 목록 조회"""
    df = load_csv("langex_expressions.csv")
    
    if df.empty:
        return {"expressions": [], "total": 0, "categories": EXPRESSION_CATEGORIES}
    
    if language and language != "전체":
        df = df[df["language"] == language]
    
    if category and category != "전체":
        df = df[df["category"] == category]
    
    total = len(df)
    df = df.iloc[offset:offset+limit]
    
    expressions = []
    for _, row in df.iterrows():
        expressions.append({
            "id": str(row["id"]),
            "language": row["language"],
            "category": row["category"],
            "korean": row["korean"],
            "translation": row["translation"],
            "pronunciation": row.get("pronunciation", ""),
            "usage_context": row.get("usage_context", ""),
            "likes": int(row.get("likes", 0))
        })
    
    return {
        "expressions": expressions,
        "total": total,
        "categories": EXPRESSION_CATEGORIES,
        "languages": list(LANGUAGES.keys())
    }


class ExpressionCreate(BaseModel):
    language: str
    category: str
    korean: str
    translation: str
    pronunciation: Optional[str] = ""
    usage_context: Optional[str] = ""


@router.post("/expressions")
async def add_expression(expr: ExpressionCreate, request: Request):
    """표현 등록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df = load_csv("langex_expressions.csv")
    
    new_id = len(df) + 1 if not df.empty else 1
    
    new_expr = {
        "id": new_id,
        "language": expr.language,
        "category": expr.category,
        "korean": expr.korean,
        "translation": expr.translation,
        "pronunciation": expr.pronunciation,
        "usage_context": expr.usage_context,
        "added_by": user.name,
        "likes": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d")
    }
    
    df = pd.concat([df, pd.DataFrame([new_expr])], ignore_index=True)
    save_csv(df, "langex_expressions.csv")
    
    return {"success": True, "expression_id": new_id}


@router.post("/expressions/{expr_id}/like")
async def like_expression(expr_id: str, request: Request):
    """표현 좋아요"""
    df = load_csv("langex_expressions.csv")
    
    if df.empty:
        raise HTTPException(status_code=404, detail="표현을 찾을 수 없습니다")
    
    mask = df["id"].astype(str) == expr_id
    if not mask.any():
        raise HTTPException(status_code=404, detail="표현을 찾을 수 없습니다")
    
    df.loc[mask, "likes"] = df.loc[mask, "likes"].astype(int) + 1
    save_csv(df, "langex_expressions.csv")
    
    return {"success": True}


# ===== 내 활동 API =====

@router.get("/my-activity")
async def get_my_activity(request: Request):
    """내 랭익 활동 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    df_meetings = load_csv("langex_meetings.csv")
    df_participants = load_csv("langex_participants.csv")
    
    # 내가 만든 번개
    my_created = []
    if not df_meetings.empty:
        created = df_meetings[df_meetings["creator_id"] == user.name]
        for _, row in created.iterrows():
            my_created.append({
                "id": str(row["id"]),
                "language": row["language"],
                "title": row["title"],
                "date": row["date"],
                "time": row["time"],
                "location": row["location"],
                "status": row["status"]
            })
    
    # 내가 참여한 번개
    my_joined = []
    if not df_participants.empty:
        joined = df_participants[df_participants["user_id"] == user.name]
        for _, p in joined.iterrows():
            meeting_id = str(p["meeting_id"])
            meeting = df_meetings[df_meetings["id"].astype(str) == meeting_id]
            if not meeting.empty:
                m = meeting.iloc[0]
                my_joined.append({
                    "id": meeting_id,
                    "language": m["language"],
                    "title": m["title"],
                    "date": m["date"],
                    "time": m["time"],
                    "location": m["location"],
                    "status": m["status"],
                    "joined_at": p.get("joined_at", "")
                })
    
    # 통계
    stats = {
        "created_count": len(my_created),
        "joined_count": len(my_joined),
        "total_count": len(my_created) + len(my_joined)
    }
    
    return {
        "created": my_created,
        "joined": my_joined,
        "stats": stats
    }


# ===== 유틸리티 =====

@router.get("/languages")
async def get_languages():
    """지원 언어 목록"""
    return {"languages": LANGUAGES, "topics": TOPICS}


# ===== 그룹 채팅 API =====

CHAT_DIR = os.path.join(DATA_DIR, "langex_chats")
os.makedirs(CHAT_DIR, exist_ok=True)

import json

def _chat_file(meeting_id: str) -> str:
    return os.path.join(CHAT_DIR, f"{meeting_id}.json")

def _load_chat(meeting_id: str) -> list:
    path = _chat_file(meeting_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []
    return []

def _save_chat(meeting_id: str, messages: list):
    with open(_chat_file(meeting_id), "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)


@router.get("/chat/{meeting_id}")
async def get_chat_messages(meeting_id: str, request: Request, after: int = 0):
    """Get chat messages for a meeting"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    # Verify user is participant
    df_participants = load_csv("langex_participants.csv")
    if not df_participants.empty:
        is_participant = not df_participants[
            (df_participants["meeting_id"].astype(str) == meeting_id) &
            (df_participants["user_id"] == user.name)
        ].empty
    else:
        is_participant = False
    
    is_staff = user.group == "운영진" or user.role in ["leader", "admin"]
    if not is_participant and not is_staff:
        raise HTTPException(status_code=403, detail="Only participants can access chat")
    
    en_name_map = _get_english_name_map()
    messages = _load_chat(meeting_id)
    # Enrich messages with english_name if not present
    for m in messages:
        if "sender_english_name" not in m:
            m["sender_english_name"] = en_name_map.get(m.get("sender", ""), "")
    # Return only messages after given index
    if after > 0 and after < len(messages):
        messages = messages[after:]
    
    return {"messages": messages, "total": len(_load_chat(meeting_id))}


class ChatMessage(BaseModel):
    text: str


@router.post("/chat/{meeting_id}")
async def send_chat_message(meeting_id: str, msg: ChatMessage, request: Request):
    """Send a chat message"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    # Verify user is participant
    df_participants = load_csv("langex_participants.csv")
    if not df_participants.empty:
        is_participant = not df_participants[
            (df_participants["meeting_id"].astype(str) == meeting_id) &
            (df_participants["user_id"] == user.name)
        ].empty
    else:
        is_participant = False
    
    is_staff = user.group == "운영진" or user.role in ["leader", "admin"]
    if not is_participant and not is_staff:
        raise HTTPException(status_code=403, detail="Only participants can send messages")
    
    if not msg.text.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    
    en_name_map = _get_english_name_map()
    messages = _load_chat(meeting_id)
    new_msg = {
        "id": len(messages) + 1,
        "sender": user.name,
        "sender_english_name": en_name_map.get(user.name, ""),
        "sender_type": "buddy" if user.is_buddy else "korean",
        "text": msg.text.strip(),
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    messages.append(new_msg)
    _save_chat(meeting_id, messages)
    
    return {"success": True, "message": new_msg}


@router.get("/my-joined")
async def get_my_joined_meetings(request: Request):
    """Get meetings user has joined (for chat room list)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    df_meetings = load_csv("langex_meetings.csv")
    df_participants = load_csv("langex_participants.csv")
    
    if df_participants.empty or df_meetings.empty:
        return {"meetings": []}
    
    en_name_map = _get_english_name_map()
    
    my_participations = df_participants[df_participants["user_id"] == user.name]
    meetings = []
    for _, p in my_participations.iterrows():
        mid = str(p["meeting_id"])
        m = df_meetings[df_meetings["id"].astype(str) == mid]
        if not m.empty:
            row = m.iloc[0]
            # Get all participants for this meeting
            all_parts = df_participants[df_participants["meeting_id"].astype(str) == mid]
            part_list = []
            for _, pp in all_parts.iterrows():
                pname = str(pp["user_name"])
                part_list.append({
                    "name": pname,
                    "english_name": en_name_map.get(pname, ""),
                    "type": pp["user_type"]
                })
            meetings.append({
                "id": mid,
                "language": str(row.get("language", "")),
                "title": str(row.get("title", "")),
                "date": str(row.get("date", "")),
                "time": str(row.get("time", "")),
                "status": str(row.get("status", "")),
                "participants": part_list
            })
    
    return {"meetings": meetings}


@router.get("/user-intro/{user_name}")
async def get_user_intro(user_name: str, request: Request):
    """Get user self-introduction for popup"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    # Load self-intros
    try:
        from app.api.kubammunity import load_self_intros
        intros = load_self_intros()
        for item in intros:
            if item.get("author") == user_name:
                return {
                    "found": True,
                    "name": item.get("author", user_name),
                    "group": item.get("group", ""),
                    "intro": item.get("intro", ""),
                    "english_name": item.get("english_name", ""),
                    "nationality": item.get("nationality", ""),
                    "instagram": item.get("instagram", ""),
                    "kakao_id": item.get("kakao_id", ""),
                    "preferred_languages": item.get("preferred_languages", []),
                    "hobbies": item.get("hobbies", [])
                }
    except:
        pass
    
    # Check users.csv for basic info
    import pandas as pd
    users_df = pd.read_csv("/home/gksdm/kubaweb/data/users.csv", encoding="utf-8").fillna("")
    u = users_df[users_df["이름"] == user_name]
    if not u.empty:
        row = u.iloc[0]
        return {
            "found": True,
            "name": user_name,
            "group": str(row.get("조", "")),
            "intro": "",
            "english_name": "",
            "nationality": str(row.get("국적", "")),
            "instagram": "",
            "kakao_id": "",
            "preferred_languages": [],
            "hobbies": []
        }
    
    return {"found": False, "name": user_name}


# ===== 언어별 채팅방 (Language Chat Rooms) =====

LANG_ROOM_DIR = os.path.join(DATA_DIR, "lang_rooms")
os.makedirs(LANG_ROOM_DIR, exist_ok=True)

AVAILABLE_LANGS = ["영어", "일본어", "중국어", "스페인어", "프랑스어", "독일어", "러시아어",
                   "포르투갈어", "이탈리아어", "아랍어", "베트남어", "태국어", "힌디어", "한국어", "터키어", "인도네시아어"]

LANG_EMOJI = {
    "영어": "EN", "일본어": "JP", "중국어": "CN", "스페인어": "ES", "프랑스어": "FR",
    "독일어": "DE", "러시아어": "RU", "포르투갈어": "PT", "이탈리아어": "IT", "아랍어": "AR",
    "베트남어": "VN", "태국어": "TH", "힌디어": "HI", "한국어": "KR", "터키어": "TR", "인도네시아어": "ID",
}


def _lang_room_members_file(lang: str) -> str:
    return os.path.join(LANG_ROOM_DIR, f"members_{lang}.json")


def _lang_room_chat_file(lang: str) -> str:
    return os.path.join(LANG_ROOM_DIR, f"chat_{lang}.json")


def _load_lang_room_members(lang: str) -> list:
    import json
    fpath = _lang_room_members_file(lang)
    if os.path.exists(fpath):
        with open(fpath, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _save_lang_room_members(lang: str, members: list):
    import json
    with open(_lang_room_members_file(lang), "w", encoding="utf-8") as f:
        json.dump(members, f, ensure_ascii=False, indent=2)


def _load_lang_room_chat(lang: str) -> list:
    import json
    fpath = _lang_room_chat_file(lang)
    if os.path.exists(fpath):
        with open(fpath, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _save_lang_room_chat(lang: str, msgs: list):
    import json
    with open(_lang_room_chat_file(lang), "w", encoding="utf-8") as f:
        json.dump(msgs, f, ensure_ascii=False, indent=2)


@router.get("/lang-rooms")
async def get_lang_rooms(request: Request):
    """List all language rooms with membership status"""
    user = get_current_user(request)
    
    en_name_map = _get_english_name_map()
    
    rooms = []
    for lang in AVAILABLE_LANGS:
        members = _load_lang_room_members(lang)
        member_names = [m["name"] for m in members]
        is_joined = user and user.name in member_names
        chat = _load_lang_room_chat(lang)
        last_msg = chat[-1] if chat else None
        rooms.append({
            "language": lang,
            "emoji": LANG_EMOJI.get(lang, ""),
            "member_count": len(members),
            "is_joined": is_joined,
            "message_count": len(chat),
            "last_message": last_msg.get("text", "")[:40] if last_msg else "",
            "last_time": last_msg.get("timestamp", "") if last_msg else "",
        })
    
    return {"rooms": rooms}


@router.post("/lang-rooms/{lang}/join")
async def join_lang_room(lang: str, request: Request):
    """Join a language chat room"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    if lang not in AVAILABLE_LANGS:
        raise HTTPException(status_code=400, detail="존재하지 않는 언어입니다")
    
    members = _load_lang_room_members(lang)
    member_names = [m["name"] for m in members]
    
    if user.name in member_names:
        raise HTTPException(status_code=400, detail="이미 가입된 채팅방입니다")
    
    user_type = "buddy" if user.is_buddy else "korean"
    en_name_map = _get_english_name_map()
    
    members.append({
        "name": user.name,
        "type": user_type,
        "english_name": en_name_map.get(user.name, ""),
        "joined_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    })
    _save_lang_room_members(lang, members)
    
    # Add system message
    chat = _load_lang_room_chat(lang)
    chat.append({
        "sender": "__system__",
        "text": f"{user.name} joined the room",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "type": "system"
    })
    _save_lang_room_chat(lang, chat)
    
    return {"success": True, "member_count": len(members)}


@router.post("/lang-rooms/{lang}/leave")
async def leave_lang_room(lang: str, request: Request):
    """Leave a language chat room"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    members = _load_lang_room_members(lang)
    members = [m for m in members if m["name"] != user.name]
    _save_lang_room_members(lang, members)
    
    return {"success": True}


@router.get("/lang-rooms/{lang}/chat")
async def get_lang_room_chat(lang: str, request: Request, after: int = 0):
    """Get chat messages for a language room"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    # Anyone can read (even non-members see history)
    en_name_map = _get_english_name_map()
    messages = _load_lang_room_chat(lang)
    
    # Enrich with english names
    for m in messages:
        if m.get("sender") != "__system__" and "sender_english_name" not in m:
            m["sender_english_name"] = en_name_map.get(m.get("sender", ""), "")
    
    total = len(messages)
    if after > 0 and after < len(messages):
        messages = messages[after:]
    
    # Also return members
    members_data = _load_lang_room_members(lang)
    for md in members_data:
        if "english_name" not in md:
            md["english_name"] = en_name_map.get(md["name"], "")
    
    return {"messages": messages, "total": total, "members": members_data}


@router.post("/lang-rooms/{lang}/chat")
async def send_lang_room_chat(lang: str, msg: ChatMessage, request: Request):
    """Send a message to a language chat room"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Login required")
    
    # Check membership
    members = _load_lang_room_members(lang)
    member_names = [m["name"] for m in members]
    if user.name not in member_names:
        raise HTTPException(status_code=403, detail="먼저 채팅방에 가입하세요")
    
    en_name_map = _get_english_name_map()
    
    chat = _load_lang_room_chat(lang)
    chat.append({
        "sender": user.name,
        "sender_english_name": en_name_map.get(user.name, ""),
        "text": msg.text,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "type": "user"
    })
    _save_lang_room_chat(lang, chat)
    
    return {"success": True, "total": len(chat)}
