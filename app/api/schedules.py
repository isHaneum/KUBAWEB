"""
조일정 API
투표 생성, 응답, 확정
"""
from datetime import datetime
from fastapi import APIRouter, Request, Form, HTTPException
import pandas as pd
import uuid

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user, require_leader

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.get("/")
async def get_schedules(request: Request):
    """조일정 투표 목록"""
    user = get_current_user(request)
    if not user:
        return {"schedules": []}
    
    df_votes = load_csv("votes")
    df_responses = load_csv("vote_responses")
    
    # 컬럼 보정
    for col, default in {"설명": "", "복수선택": "N", "상태": "진행중", "확정일": ""}.items():
        if col not in df_votes.columns:
            df_votes[col] = default
    
    # 필터링: 관리자는 전체, 조원은 자기 조만
    if user.is_admin:
        votes = df_votes
    else:
        votes = df_votes[df_votes["조"] == user.group]
    
    schedules = []
    for _, row in votes.iterrows():
        vote_id = row.get("vote_id", "")
        responses = df_responses[df_responses["vote_id"] == vote_id]
        
        schedules.append({
            "id": vote_id,
            "group": row.get("조", ""),
            "title": row.get("제목", ""),
            "description": row.get("설명", ""),
            "options": row.get("날짜옵션", "").split(",") if row.get("날짜옵션") else [],
            "deadline": row.get("마감일", ""),
            "creator": row.get("생성자", ""),
            "created_at": row.get("생성일", ""),
            "multiple": row.get("복수선택", "N") == "Y",
            "status": row.get("상태", "진행중"),
            "confirmed_date": row.get("확정일", ""),
            "response_count": len(responses["이름"].unique())
        })
    
    return {"schedules": schedules}


@router.post("/")
async def create_schedule(
    request: Request,
    title: str = Form(...),
    description: str = Form(default=""),
    options: str = Form(...),  # 쉼표 구분
    deadline: str = Form(...),
    multiple: bool = Form(default=False)
):
    """조일정 투표 생성"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        raise HTTPException(status_code=403, detail="조장만 생성 가능합니다.")
    
    df = load_csv("votes")
    
    vote_id = str(uuid.uuid4())[:8]
    
    new_vote = pd.DataFrame([{
        "vote_id": vote_id,
        "조": user.group,
        "제목": title,
        "설명": description,
        "날짜옵션": options,
        "마감일": deadline,
        "생성자": user.name,
        "생성일": datetime.now().strftime("%Y-%m-%d"),
        "복수선택": "Y" if multiple else "N",
        "상태": "진행중",
        "확정일": ""
    }])
    
    df = pd.concat([df, new_vote], ignore_index=True)
    save_csv("votes", df)
    
    return {"success": True, "vote_id": vote_id}


@router.post("/{vote_id}/respond")
async def respond_to_schedule(
    vote_id: str,
    request: Request,
    selected_dates: str = Form(...)  # 쉼표 구분
):
    """투표 응답"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("vote_responses")
    
    # 기존 응답 삭제
    df = df[~((df["vote_id"] == vote_id) & (df["이름"] == user.name))]
    
    # 새 응답 추가
    for date in selected_dates.split(","):
        date = date.strip()
        if date:
            new_response = pd.DataFrame([{
                "vote_id": vote_id,
                "이름": user.name,
                "선택날짜": date,
                "투표일": datetime.now().strftime("%Y-%m-%d %H:%M")
            }])
            df = pd.concat([df, new_response], ignore_index=True)
    
    save_csv("vote_responses", df)
    
    return {"success": True}


@router.post("/{vote_id}/confirm")
async def confirm_schedule(
    vote_id: str,
    request: Request,
    confirmed_date: str = Form(...)
):
    """일정 확정 (조장만)"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        raise HTTPException(status_code=403, detail="조장만 확정 가능합니다.")
    
    df = load_csv("votes")
    
    mask = df["vote_id"] == vote_id
    if not mask.any():
        raise HTTPException(status_code=404, detail="투표를 찾을 수 없습니다.")
    
    df.loc[mask, "상태"] = "확정"
    df.loc[mask, "확정일"] = confirmed_date
    
    save_csv("votes", df)
    
    return {"success": True}
