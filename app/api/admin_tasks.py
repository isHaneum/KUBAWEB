"""
운영진 작업 관리 API
- 해야할 일 / 완료한 일 관리
- 마감 시간순 정렬
- 담당자 지정 (전체, 조장 전체, 부장 전체, 특정 조/부장)
"""
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import pandas as pd
import uuid
import math

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/admin-tasks", tags=["admin-tasks"])


def _clean(val, default=""):
    """NaN/None 값을 기본값으로 변환"""
    if val is None:
        return default
    if isinstance(val, float) and math.isnan(val):
        return default
    return str(val)


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    deadline: str  # YYYY-MM-DD HH:MM
    assignee_type: str  # all, leaders, vice_leaders, specific
    specific_groups: Optional[List[str]] = None  # 특정 조 지정 시
    specific_names: Optional[List[str]] = None  # 특정 인물 지정 시


class TaskComplete(BaseModel):
    task_id: str


@router.get("/list")
async def get_tasks(request: Request):
    """내가 담당인 작업 목록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    # 조장/부장/운영진만 접근 가능
    if not (user.is_admin or user.is_leader or user.is_deputy):
        raise HTTPException(status_code=403, detail="접근 권한이 없습니다")
    
    df_tasks = load_csv("admin_tasks")
    df_assignees = load_csv("admin_task_assignees")
    
    if df_tasks.empty:
        return {"pending": [], "completed": [], "expired": []}
    
    # 내가 담당인 작업 필터링
    my_tasks = []
    for _, task in df_tasks.iterrows():
        task_id = task["id"]
        
        # 담당자 확인
        is_my_task = False
        assignee_type = _clean(task.get("assignee_type", "all"), "all")
        
        if assignee_type == "all":
            if user.is_admin or user.is_leader or user.is_deputy:
                is_my_task = True
        elif assignee_type == "leaders":
            if user.is_leader:
                is_my_task = True
        elif assignee_type == "vice_leaders" or assignee_type == "deputies":
            if user.is_deputy:
                is_my_task = True
        elif assignee_type == "specific":
            if not df_assignees.empty:
                specific = df_assignees[df_assignees["task_id"] == task_id]
                if not specific.empty:
                    assignee_values = specific["assignee"].values
                    # 조 단위로 지정된 경우
                    if user.group in assignee_values:
                        is_my_task = True
                    # 이름으로 지정된 경우
                    if user.name in assignee_values:
                        is_my_task = True
                    # 역할 키워드 매칭 (회장, 홍보, 조직, 기획, 미디어, 총무, 커뮤)
                    position = getattr(user, 'position', '') or ''
                    role_keywords = {
                        '회장': ['회장'],
                        '홍보': ['홍보부장'],
                        '조직': ['조직부장'],
                        '기획': ['기획부장'],
                        '미디어': ['미디어부장'],
                        '총무': ['총무부장'],
                        '커뮤': ['커뮤니케이션부장'],
                    }
                    for kw, positions in role_keywords.items():
                        if kw in assignee_values and position in positions:
                            is_my_task = True
                    # 조장 키워드
                    if '조장' in assignee_values and user.is_leader:
                        is_my_task = True
        
        # 운영진(admin)은 모든 작업 확인 가능
        if user.is_admin:
            is_my_task = True
        
        if is_my_task:
            # 완료 여부 확인
            completed_by = _clean(task.get("completed_by", ""))
            is_completed = user.name in completed_by.split(",") if completed_by else False
            
            # 마감 여부
            deadline = _clean(task.get("deadline", ""))
            is_expired = datetime.now().strftime("%Y-%m-%d %H:%M") > deadline if deadline else False
            
            my_tasks.append({
                "id": task_id,
                "title": _clean(task["title"]),
                "description": _clean(task.get("description", "")),
                "deadline": deadline,
                "creator": _clean(task.get("creator", "")),
                "created_at": _clean(task.get("created_at", "")),
                "assignee_type": _clean(assignee_type),
                "is_completed": is_completed,
                "is_expired": is_expired and not is_completed,
                "completed_by": completed_by
            })
    
    # 분류
    pending = [t for t in my_tasks if not t["is_completed"] and not t["is_expired"]]
    completed = [t for t in my_tasks if t["is_completed"]]
    expired = [t for t in my_tasks if t["is_expired"] and not t["is_completed"]]
    
    # 마감순 정렬
    pending.sort(key=lambda x: x["deadline"])
    completed.sort(key=lambda x: x["deadline"], reverse=True)
    expired.sort(key=lambda x: x["deadline"], reverse=True)
    
    return {"pending": pending, "completed": completed, "expired": expired}


@router.post("/create")
async def create_task(data: TaskCreate, request: Request):
    """작업 생성"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    # 운영진/조장/부장만 생성 가능
    if not (user.is_admin or user.is_leader or user.is_deputy):
        raise HTTPException(status_code=403, detail="작업을 생성할 권한이 없습니다")
    
    df = load_csv("admin_tasks")
    
    task_id = str(uuid.uuid4())[:8]
    
    new_task = {
        "id": task_id,
        "title": data.title,
        "description": data.description or "",
        "deadline": data.deadline,
        "assignee_type": data.assignee_type,
        "creator": user.name,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "completed_by": ""
    }
    
    df = pd.concat([df, pd.DataFrame([new_task])], ignore_index=True)
    save_csv("admin_tasks", df)
    
    # 특정 담당자 저장
    if data.assignee_type == "specific":
        df_assignees = load_csv("admin_task_assignees")
        new_assignees = []
        
        if data.specific_groups:
            for group in data.specific_groups:
                new_assignees.append({
                    "id": str(uuid.uuid4())[:8],
                    "task_id": task_id,
                    "assignee": group,
                    "type": "group"
                })
        
        if data.specific_names:
            for name in data.specific_names:
                new_assignees.append({
                    "id": str(uuid.uuid4())[:8],
                    "task_id": task_id,
                    "assignee": name,
                    "type": "name"
                })
        
        if new_assignees:
            df_assignees = pd.concat([df_assignees, pd.DataFrame(new_assignees)], ignore_index=True)
            save_csv("admin_task_assignees", df_assignees)
    
    return {"success": True, "task_id": task_id}


@router.post("/complete")
async def complete_task(data: TaskComplete, request: Request):
    """작업 완료 처리"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("admin_tasks")
    
    task = df[df["id"] == data.task_id]
    if task.empty:
        raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다")
    
    idx = task.index[0]
    completed_by = df.loc[idx, "completed_by"] or ""
    completed_list = [x.strip() for x in completed_by.split(",") if x.strip()]
    
    if user.name not in completed_list:
        completed_list.append(user.name)
        df.loc[idx, "completed_by"] = ",".join(completed_list)
        save_csv("admin_tasks", df)
    
    return {"success": True, "message": "작업이 완료 처리되었습니다"}


@router.post("/uncomplete")
async def uncomplete_task(data: TaskComplete, request: Request):
    """작업 완료 취소"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("admin_tasks")
    
    task = df[df["id"] == data.task_id]
    if task.empty:
        raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다")
    
    idx = task.index[0]
    completed_by = df.loc[idx, "completed_by"] or ""
    completed_list = [x.strip() for x in completed_by.split(",") if x.strip()]
    
    if user.name in completed_list:
        completed_list.remove(user.name)
        df.loc[idx, "completed_by"] = ",".join(completed_list)
        save_csv("admin_tasks", df)
    
    return {"success": True, "message": "완료가 취소되었습니다"}


@router.delete("/{task_id}")
async def delete_task(task_id: str, request: Request):
    """작업 삭제"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("admin_tasks")
    task = df[df["id"] == task_id]
    
    if task.empty:
        raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다")
    
    # 작성자 또는 관리자만 삭제 가능
    if task.iloc[0]["creator"] != user.name and not user.is_admin:
        raise HTTPException(status_code=403, detail="삭제 권한이 없습니다")
    
    df = df[df["id"] != task_id]
    save_csv("admin_tasks", df)
    
    # 담당자도 삭제
    df_assignees = load_csv("admin_task_assignees")
    if not df_assignees.empty:
        df_assignees = df_assignees[df_assignees["task_id"] != task_id]
        save_csv("admin_task_assignees", df_assignees)
    
    return {"success": True}


@router.put("/{task_id}")
async def update_task(task_id: str, data: TaskCreate, request: Request):
    """작업 수정"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("admin_tasks")
    task = df[df["id"] == task_id]
    
    if task.empty:
        raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다")
    
    # 작성자 또는 관리자만 수정 가능
    creator = _clean(task.iloc[0].get("creator", ""))
    if creator != user.name and not user.is_admin:
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다")
    
    idx = task.index[0]
    df.loc[idx, "title"] = data.title
    df.loc[idx, "description"] = data.description or ""
    df.loc[idx, "deadline"] = data.deadline
    df.loc[idx, "assignee_type"] = data.assignee_type
    save_csv("admin_tasks", df)
    
    # 담당자 업데이트
    if data.assignee_type == "specific":
        df_assignees = load_csv("admin_task_assignees")
        # 기존 담당자 삭제
        if not df_assignees.empty:
            df_assignees = df_assignees[df_assignees["task_id"] != task_id]
        
        new_assignees = []
        if data.specific_groups:
            for group in data.specific_groups:
                new_assignees.append({
                    "id": str(uuid.uuid4())[:8],
                    "task_id": task_id,
                    "assignee": group,
                    "type": "group"
                })
        if data.specific_names:
            for name in data.specific_names:
                new_assignees.append({
                    "id": str(uuid.uuid4())[:8],
                    "task_id": task_id,
                    "assignee": name,
                    "type": "name"
                })
        if new_assignees:
            df_assignees = pd.concat([df_assignees, pd.DataFrame(new_assignees)], ignore_index=True)
        save_csv("admin_task_assignees", df_assignees)
    
    return {"success": True, "task_id": task_id}
