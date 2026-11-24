"""
스태프 모집 API
- 운영진이 스태프 모집 공고 생성
- 조원들이 참여/취소
- 운영진/조장이 참여자 목록 확인
"""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import pandas as pd
import uuid

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/staff", tags=["staff"])


class StaffRecruitmentCreate(BaseModel):
    event_name: str
    event_date: str
    description: str
    tasks: str  # 해야 할 일들 (줄바꿈으로 구분)
    bonus_points: float  # 가점
    max_participants: Optional[int] = None
    deadline: str  # 신청 마감일


@router.get("/recruitments")
async def get_recruitments(request: Request):
    """스태프 모집 공고 목록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("staff_recruitments")
    df_part = load_csv("staff_participants")
    
    if df.empty:
        return {"recruitments": []}
    
    result = []
    for _, row in df.iterrows():
        rec_id = row["id"]
        
        # 참여자 수
        participants = df_part[df_part["recruitment_id"] == rec_id] if not df_part.empty else pd.DataFrame()
        participant_count = len(participants)
        
        # 내 참여 여부
        my_participation = False
        if not participants.empty:
            my_participation = len(participants[participants["user_name"] == user.name]) > 0
        
        # 마감 여부
        is_closed = datetime.now().strftime("%Y-%m-%d") > row.get("deadline", "9999-12-31")
        
        result.append({
            "id": rec_id,
            "event_name": row["event_name"],
            "event_date": row["event_date"],
            "description": row.get("description", ""),
            "tasks": row.get("tasks", "").split("\n") if row.get("tasks") else [],
            "bonus_points": float(row.get("bonus_points", 0)),
            "max_participants": int(row["max_participants"]) if row.get("max_participants") else 999,
            "deadline": row.get("deadline", ""),
            "current_participants": participant_count,
            "my_participation": my_participation,
            "is_closed": is_closed,
            "creator": row.get("creator", ""),
            "created_at": row.get("created_at", "")
        })
    
    # 행사 날짜순 정렬
    result.sort(key=lambda x: x["event_date"])
    
    return {"recruitments": result}


@router.post("/create")
async def create_recruitment(data: StaffRecruitmentCreate, request: Request):
    """스태프 모집 공고 생성 (운영진만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if user.role != "운영진" and user.group != "운영진":
        raise HTTPException(status_code=403, detail="운영진만 생성할 수 있습니다")
    
    df = load_csv("staff_recruitments")
    
    new_recruitment = {
        "id": str(uuid.uuid4())[:8],
        "event_name": data.event_name,
        "event_date": data.event_date,
        "description": data.description,
        "tasks": data.tasks,
        "bonus_points": data.bonus_points,
        "max_participants": data.max_participants or "",
        "deadline": data.deadline,
        "creator": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    df = pd.concat([df, pd.DataFrame([new_recruitment])], ignore_index=True)
    save_csv("staff_recruitments", df)
    
    return {"success": True, "recruitment_id": new_recruitment["id"]}


@router.post("/{recruitment_id}/join")
async def join_recruitment(recruitment_id: str, request: Request):
    """스태프 참여 신청"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    # 모집 공고 확인
    df_rec = load_csv("staff_recruitments")
    recruitment = df_rec[df_rec["id"] == recruitment_id]
    if recruitment.empty:
        raise HTTPException(status_code=404, detail="모집 공고를 찾을 수 없습니다")
    
    rec = recruitment.iloc[0]
    
    # 마감 확인
    if datetime.now().strftime("%Y-%m-%d") > rec.get("deadline", "9999-12-31"):
        raise HTTPException(status_code=400, detail="신청 마감되었습니다")
    
    df_part = load_csv("staff_participants")
    
    # 이미 참여 확인
    if not df_part.empty:
        existing = df_part[(df_part["recruitment_id"] == recruitment_id) & (df_part["user_name"] == user.name)]
        if not existing.empty:
            raise HTTPException(status_code=400, detail="이미 참여 신청하셨습니다")
    
    # 정원 확인
    if rec.get("max_participants"):
        current_count = len(df_part[df_part["recruitment_id"] == recruitment_id]) if not df_part.empty else 0
        if current_count >= int(rec["max_participants"]):
            raise HTTPException(status_code=400, detail="정원이 마감되었습니다")
    
    # 참여 등록
    new_participant = {
        "id": str(uuid.uuid4())[:8],
        "recruitment_id": recruitment_id,
        "user_name": user.name,
        "user_group": user.group,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    
    df_part = pd.concat([df_part, pd.DataFrame([new_participant])], ignore_index=True)
    save_csv("staff_participants", df_part)
    
    return {"success": True, "message": "스태프 참여 신청이 완료되었습니다"}


@router.post("/{recruitment_id}/cancel")
async def cancel_participation(recruitment_id: str, request: Request):
    """스태프 참여 취소"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df_part = load_csv("staff_participants")
    
    if df_part.empty:
        raise HTTPException(status_code=404, detail="참여 내역이 없습니다")
    
    existing = df_part[(df_part["recruitment_id"] == recruitment_id) & (df_part["user_name"] == user.name)]
    if existing.empty:
        raise HTTPException(status_code=404, detail="참여 내역이 없습니다")
    
    df_part = df_part.drop(existing.index)
    save_csv("staff_participants", df_part)
    
    return {"success": True, "message": "참여가 취소되었습니다"}


@router.get("/{recruitment_id}/participants")
async def get_participants(recruitment_id: str, request: Request):
    """참여자 목록 (운영진/조장만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if user.role not in ["조장", "부조장", "운영진"] and user.group != "운영진":
        raise HTTPException(status_code=403, detail="조장/운영진만 확인할 수 있습니다")
    
    df_part = load_csv("staff_participants")
    
    if df_part.empty:
        return {"participants": []}
    
    participants = df_part[df_part["recruitment_id"] == recruitment_id]
    
    result = []
    for _, row in participants.iterrows():
        result.append({
            "user_name": row["user_name"],
            "user_group": row.get("user_group", ""),
            "created_at": row.get("created_at", "")
        })
    
    return {"participants": result}


@router.delete("/{recruitment_id}")
async def delete_recruitment(recruitment_id: str, request: Request):
    """모집 공고 삭제 (운영진만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if user.role != "운영진" and user.group != "운영진":
        raise HTTPException(status_code=403, detail="운영진만 삭제할 수 있습니다")
    
    df = load_csv("staff_recruitments")
    df = df[df["id"] != recruitment_id]
    save_csv("staff_recruitments", df)
    
    # 참여자도 삭제
    df_part = load_csv("staff_participants")
    if not df_part.empty:
        df_part = df_part[df_part["recruitment_id"] != recruitment_id]
        save_csv("staff_participants", df_part)
    
    return {"success": True}
