"""
조별 일정 API
- 조장이 일정 생성
- 참여/불참/늦참 응답
- 투표 결과에서 일정 자동 생성
"""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import pandas as pd
import uuid

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/group-schedule", tags=["group-schedule"])


class GroupScheduleCreate(BaseModel):
    title: str
    date: str
    time: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None
    deadline: Optional[str] = None  # 참여 마감 기한
    from_vote_id: Optional[str] = None  # 투표에서 생성된 경우


class ScheduleResponse(BaseModel):
    status: str  # attend, absent, late
    late_time: Optional[str] = None  # 늦참 시 도착 예정 시간
    comment: Optional[str] = None


@router.get("/list")
async def get_group_schedules(request: Request):
    """내 조의 일정 목록 조회"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("group_schedules")
    
    if df.empty:
        return {"schedules": []}
    
    # 내 조의 일정만 필터
    group_schedules = df[df["group"] == user.group]
    
    # 응답 데이터 로드
    df_resp = load_csv("group_schedule_responses")
    
    result = []
    for _, row in group_schedules.iterrows():
        schedule_id = row["id"]
        
        # 해당 일정의 응답 통계
        responses = df_resp[df_resp["schedule_id"] == schedule_id] if not df_resp.empty else pd.DataFrame()
        attend_count = len(responses[responses["status"] == "attend"]) if not responses.empty else 0
        absent_count = len(responses[responses["status"] == "absent"]) if not responses.empty else 0
        late_count = len(responses[responses["status"] == "late"]) if not responses.empty else 0
        
        # 내 응답 확인
        my_response = None
        if not responses.empty:
            my_resp = responses[responses["user_name"] == user.name]
            if not my_resp.empty:
                my_response = {
                    "status": my_resp.iloc[0]["status"],
                    "late_time": my_resp.iloc[0].get("late_time", ""),
                    "comment": my_resp.iloc[0].get("comment", "")
                }
        
        result.append({
            "id": schedule_id,
            "title": row["title"],
            "date": row["date"],
            "time": row.get("time", ""),
            "location": row.get("location", ""),
            "description": row.get("description", ""),
            "deadline": row.get("deadline", ""),
            "creator": row["creator"],
            "created_at": row.get("created_at", ""),
            "attend_count": attend_count,
            "absent_count": absent_count,
            "late_count": late_count,
            "my_response": my_response
        })
    
    # 날짜순 정렬
    result.sort(key=lambda x: x["date"], reverse=True)
    
    return {"schedules": result}


@router.post("/create")
async def create_group_schedule(data: GroupScheduleCreate, request: Request):
    """조별 일정 생성 (조장만 가능)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if user.role not in ["조장", "부조장", "운영진"]:
        raise HTTPException(status_code=403, detail="조장만 일정을 생성할 수 있습니다")
    
    df = load_csv("group_schedules")
    
    new_schedule = {
        "id": str(uuid.uuid4())[:8],
        "group": user.group,
        "title": data.title,
        "date": data.date,
        "time": data.time or "",
        "location": data.location or "",
        "description": data.description or "",
        "deadline": data.deadline or "",
        "creator": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "from_vote_id": data.from_vote_id or ""
    }
    
    df = pd.concat([df, pd.DataFrame([new_schedule])], ignore_index=True)
    save_csv("group_schedules", df)
    
    return {"success": True, "schedule_id": new_schedule["id"]}


@router.post("/{schedule_id}/respond")
async def respond_to_schedule(schedule_id: str, data: ScheduleResponse, request: Request):
    """일정 참여 응답"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    # 일정 존재 확인
    df_sch = load_csv("group_schedules")
    schedule = df_sch[df_sch["id"] == schedule_id]
    if schedule.empty:
        raise HTTPException(status_code=404, detail="일정을 찾을 수 없습니다")
    
    # 같은 조인지 확인
    if schedule.iloc[0]["group"] != user.group:
        raise HTTPException(status_code=403, detail="해당 조의 일정이 아닙니다")
    
    df_resp = load_csv("group_schedule_responses")
    
    # 기존 응답 확인
    if not df_resp.empty:
        existing = df_resp[(df_resp["schedule_id"] == schedule_id) & (df_resp["user_name"] == user.name)]
        if not existing.empty:
            # 기존 응답 업데이트
            df_resp.loc[existing.index, "status"] = data.status
            df_resp.loc[existing.index, "late_time"] = data.late_time or ""
            df_resp.loc[existing.index, "comment"] = data.comment or ""
            df_resp.loc[existing.index, "updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            save_csv("group_schedule_responses", df_resp)
            return {"success": True, "message": "응답이 업데이트되었습니다"}
    
    # 새 응답 추가
    new_response = {
        "id": str(uuid.uuid4())[:8],
        "schedule_id": schedule_id,
        "user_name": user.name,
        "status": data.status,
        "late_time": data.late_time or "",
        "comment": data.comment or "",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "updated_at": ""
    }
    
    df_resp = pd.concat([df_resp, pd.DataFrame([new_response])], ignore_index=True)
    save_csv("group_schedule_responses", df_resp)
    
    return {"success": True, "message": "응답이 등록되었습니다"}


@router.get("/{schedule_id}/responses")
async def get_schedule_responses(schedule_id: str, request: Request):
    """일정 응답 목록 조회 (조장용)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df_resp = load_csv("group_schedule_responses")
    
    if df_resp.empty:
        return {"responses": [], "summary": {"attend": 0, "absent": 0, "late": 0}}
    
    responses = df_resp[df_resp["schedule_id"] == schedule_id]
    
    result = []
    for _, row in responses.iterrows():
        result.append({
            "user_name": row["user_name"],
            "status": row["status"],
            "late_time": row.get("late_time", ""),
            "comment": row.get("comment", ""),
            "created_at": row.get("created_at", "")
        })
    
    summary = {
        "attend": len(responses[responses["status"] == "attend"]),
        "absent": len(responses[responses["status"] == "absent"]),
        "late": len(responses[responses["status"] == "late"])
    }
    
    return {"responses": result, "summary": summary}


@router.delete("/{schedule_id}")
async def delete_schedule(schedule_id: str, request: Request):
    """일정 삭제 (조장만 가능)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if user.role not in ["조장", "부조장", "운영진"]:
        raise HTTPException(status_code=403, detail="조장만 삭제할 수 있습니다")
    
    df = load_csv("group_schedules")
    schedule = df[df["id"] == schedule_id]
    
    if schedule.empty:
        raise HTTPException(status_code=404, detail="일정을 찾을 수 없습니다")
    
    if schedule.iloc[0]["group"] != user.group and user.role != "운영진":
        raise HTTPException(status_code=403, detail="본인 조의 일정만 삭제할 수 있습니다")
    
    df = df[df["id"] != schedule_id]
    save_csv("group_schedules", df)
    
    # 관련 응답도 삭제
    df_resp = load_csv("group_schedule_responses")
    if not df_resp.empty:
        df_resp = df_resp[df_resp["schedule_id"] != schedule_id]
        save_csv("group_schedule_responses", df_resp)
    
    return {"success": True}
