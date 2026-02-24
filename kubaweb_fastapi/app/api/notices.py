"""
공지사항 API
"""
from datetime import datetime
from fastapi import APIRouter, Request, Form, Depends, HTTPException
from fastapi.responses import JSONResponse
import pandas as pd

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user, require_admin, User
from app.api.push import send_push_to_all

router = APIRouter(prefix="/api/notices", tags=["notices"])


def _get_rsvp_data(df_rsvp, notice_id, user_name):
    """공지 참석/불참 데이터"""
    if df_rsvp.empty:
        return {"attend": 0, "absent": 0, "attend_names": [], "absent_names": [], "my_rsvp": None}
    nr = df_rsvp[df_rsvp["notice_id"] == notice_id] if "notice_id" in df_rsvp.columns else pd.DataFrame()
    if nr.empty:
        return {"attend": 0, "absent": 0, "attend_names": [], "absent_names": [], "my_rsvp": None}
    attend_rows = nr[nr["status"] == "attend"]
    absent_rows = nr[nr["status"] == "absent"]
    my_row = nr[nr["user"] == user_name]
    my_rsvp = my_row.iloc[0]["status"] if not my_row.empty else None
    return {
        "attend": len(attend_rows),
        "absent": len(absent_rows),
        "attend_names": attend_rows["user"].tolist(),
        "absent_names": absent_rows["user"].tolist(),
        "my_rsvp": my_rsvp
    }


@router.get("/")
async def get_notices(request: Request):
    """공지사항 목록"""
    user = get_current_user(request)
    user_name = user.name if user else ""
    
    df = load_csv("notices")
    df_reactions = load_csv("notice_reactions")
    df_rsvp = load_csv("notice_rsvp")
    
    if df.empty:
        return {"notices": []}
    
    # ID 보정
    if "id" not in df.columns:
        df["id"] = range(1, len(df) + 1)
        save_csv("notices", df)
    
    # 대상별 필터링
    if "대상" in df.columns:
        if user and user.is_buddy:
            # Buddy users: hide notices targeted to korean only
            df = df[df["대상"].fillna("all") != "korean"]
        elif user and not user.is_buddy:
            # Korean members: hide notices targeted to buddy only
            df = df[df["대상"].fillna("all") != "buddy"]
    
    # 중요 공지 먼저, 최신순
    df = df.sort_values(by=['중요', '작성일'], ascending=[False, False])
    
    notices = []
    for _, row in df.iterrows():
        notice_id = row.get("id", "")
        author = row.get("작성자", "")
        can_edit = user and (user.is_admin or user.is_leader or user.name == author)
        
        # 반응 데이터 가져오기
        notice_reacts = df_reactions[df_reactions["notice_id"] == notice_id] if not df_reactions.empty else pd.DataFrame()
        
        like_count = int(notice_reacts["like"].fillna(0).sum()) if not notice_reacts.empty and "like" in notice_reacts.columns else 0
        heart_count = int(notice_reacts["heart"].fillna(0).sum()) if not notice_reacts.empty and "heart" in notice_reacts.columns else 0
        check_count = int(notice_reacts["check"].fillna(0).sum()) if not notice_reacts.empty and "check" in notice_reacts.columns else 0
        
        # 현재 사용자가 반응했는지 확인
        user_reaction = notice_reacts[notice_reacts["user"] == user_name] if not notice_reacts.empty and "user" in notice_reacts.columns else pd.DataFrame()
        my_like = False
        my_heart = False
        my_check = False
        if not user_reaction.empty:
            try:
                my_like = int(float(user_reaction["like"].fillna(0).iloc[0])) == 1 if "like" in user_reaction.columns else False
            except (ValueError, TypeError):
                my_like = False
            try:
                my_heart = int(float(user_reaction["heart"].fillna(0).iloc[0])) == 1 if "heart" in user_reaction.columns else False
            except (ValueError, TypeError):
                my_heart = False
            try:
                my_check = int(float(user_reaction["check"].fillna(0).iloc[0])) == 1 if "check" in user_reaction.columns else False
            except (ValueError, TypeError):
                my_check = False
        
        notices.append({
            "id": notice_id,
            "title": row.get("제목", ""),
            "content": row.get("내용", ""),
            "important": row.get("중요", "N") == "Y",
            "completed": row.get("완료", "N") == "Y",
            "author": row.get("작성자", ""),
            "date": row.get("작성일", ""),
            "event_date": str(row.get("일정일", "")) if pd.notna(row.get("일정일")) else "",
            "event_time": str(row.get("일정시간", "")) if pd.notna(row.get("일정시간")) else "",
            "event_end_date": str(row.get("종료일", "")) if pd.notna(row.get("종료일")) else "",
            "event_end_time": str(row.get("종료시간", "")) if pd.notna(row.get("종료시간")) else "",
            "event_place": str(row.get("장소", "")) if pd.notna(row.get("장소")) else "",
            "audience": str(row.get("대상", "all")) if pd.notna(row.get("대상")) else "all",
            "can_edit": can_edit,
            "rsvp": _get_rsvp_data(df_rsvp, notice_id, user_name),
            "reactions": {
                "like": like_count,
                "heart": heart_count,
                "check": check_count,
                "my_like": my_like,
                "my_heart": my_heart,
                "my_check": my_check
            }
        })
    
    return {"notices": notices}


@router.post("/")
async def create_notice(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    important: bool = Form(default=False),
    event_date: str = Form(default=""),
    event_time: str = Form(default=""),
    event_end_date: str = Form(default=""),
    event_end_time: str = Form(default=""),
    event_place: str = Form(default=""),
    audience: str = Form(default="all")
):
    """공지사항 작성 (관리자/조장만)"""
    user = get_current_user(request)
    if not user or (not user.is_admin and not user.is_leader):
        raise HTTPException(status_code=403, detail="관리자 또는 조장만 작성 가능합니다.")
    
    df = load_csv("notices")
    
    # 새 ID 생성
    new_id = 1
    if not df.empty and "id" in df.columns:
        new_id = int(df["id"].max()) + 1
    
    new_notice = pd.DataFrame([{
        "id": new_id,
        "제목": title,
        "내용": content,
        "중요": "Y" if important else "N",
        "작성자": user.name,
        "작성일": datetime.now().strftime("%Y-%m-%d"),
        "일정일": event_date,
        "일정시간": event_time,
        "종료일": event_end_date,
        "종료시간": event_end_time,
        "장소": event_place,
        "대상": audience
    }])
    
    df = pd.concat([df, new_notice], ignore_index=True)
    save_csv("notices", df)
    
    # 푸시 알림 전송 (비동기로 처리)
    try:
        import threading
        push_title = f"📢 {'[중요] ' if important else ''}새 공지: {title}"
        push_body = content[:100] + ("..." if len(content) > 100 else "")
        threading.Thread(
            target=send_push_to_all,
            args=(push_title, push_body, "/"),
            kwargs={"exclude_user": user.name}
        ).start()
    except Exception as e:
        print(f"[PUSH] Notice push failed: {e}")
    
    return {"success": True, "id": new_id}


@router.put("/{notice_id}")
async def update_notice(
    notice_id: int,
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    important: bool = Form(default=False),
    event_date: str = Form(default=""),
    event_time: str = Form(default=""),
    event_end_date: str = Form(default=""),
    event_end_time: str = Form(default=""),
    event_place: str = Form(default="")
):
    """공지사항 수정 (작성자 또는 관리자)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("notices")
    notice = df[df["id"] == notice_id]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    author = notice.iloc[0].get("작성자", "")
    if not user.is_admin and not user.is_leader and user.name != author:
        raise HTTPException(status_code=403, detail="작성자 또는 관리자만 수정 가능합니다.")
    
    idx = notice.index[0]
    df.at[idx, "제목"] = title
    df.at[idx, "내용"] = content
    df.at[idx, "중요"] = "Y" if important else "N"
    df.at[idx, "일정일"] = event_date
    df.at[idx, "일정시간"] = event_time
    df.at[idx, "종료일"] = event_end_date
    df.at[idx, "종료시간"] = event_end_time
    df.at[idx, "장소"] = event_place
    save_csv("notices", df)
    
    return {"success": True}


@router.delete("/{notice_id}")
async def delete_notice(notice_id: int, request: Request):
    """공지사항 삭제 (작성자 또는 관리자)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("notices")
    
    # 해당 공지 찾기
    notice = df[df["id"] == notice_id]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    # 작성자, 관리자, 조장 삭제 가능
    author = notice.iloc[0].get("작성자", "")
    if not user.is_admin and not user.is_leader and user.name != author:
        raise HTTPException(status_code=403, detail="작성자 또는 관리자만 삭제 가능합니다.")
    
    df = df[df["id"] != notice_id]
    save_csv("notices", df)
    
    return {"success": True}


@router.post("/{notice_id}/react")
async def toggle_reaction(
    notice_id: int,
    request: Request,
    reaction_type: str = Form(...)  # "like", "heart", "check"
):
    """반응 토글"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("notice_reactions")
    
    # 기존 반응 찾기
    mask = (df["notice_id"] == notice_id) & (df["user"] == user.name)
    existing = df[mask]
    
    if existing.empty:
        # 새 반응 추가
        new_reaction = pd.DataFrame([{
            "notice_id": notice_id,
            "user": user.name,
            "like": 1 if reaction_type == "like" else 0,
            "heart": 1 if reaction_type == "heart" else 0,
            "check": 1 if reaction_type == "check" else 0
        }])
        df = pd.concat([df, new_reaction], ignore_index=True)
    else:
        # 토글
        idx = existing.index[0]
        current = int(df.at[idx, reaction_type]) if pd.notna(df.at[idx, reaction_type]) else 0
        df.at[idx, reaction_type] = 0 if current == 1 else 1
    
    save_csv("notice_reactions", df)
    
    # 현재 카운트 반환
    notice_reacts = df[df["notice_id"] == notice_id]
    return {
        "like": int(notice_reacts["like"].fillna(0).sum()),
        "heart": int(notice_reacts["heart"].fillna(0).sum()),
        "check": int(notice_reacts["check"].fillna(0).sum())
    }


@router.post("/{notice_id}/rsvp")
async def rsvp_notice(
    notice_id: int,
    request: Request,
    status: str = Form(...)  # "attend" or "absent"
):
    """공지 참석/불참 투표"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if status not in ("attend", "absent"):
        raise HTTPException(status_code=400, detail="attend 또는 absent만 가능합니다.")
    
    df = load_csv("notice_rsvp")
    
    mask = (df["notice_id"] == notice_id) & (df["user"] == user.name)
    existing = df[mask]
    
    if existing.empty:
        new_row = pd.DataFrame([{
            "notice_id": notice_id,
            "user": user.name,
            "status": status,
            "date": datetime.now().strftime("%Y-%m-%d %H:%M")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
    else:
        idx = existing.index[0]
        current_status = df.at[idx, "status"]
        if current_status == status:
            # 같은 버튼 → 취소
            df = df.drop(idx).reset_index(drop=True)
        else:
            # 다른 버튼 → 변경
            df.at[idx, "status"] = status
            df.at[idx, "date"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    save_csv("notice_rsvp", df)
    
    return _get_rsvp_data(df, notice_id, user.name)


@router.post("/{notice_id}/complete")
async def toggle_notice_complete(notice_id: int, request: Request):
    """공지 완료 상태 토글 (관리자/조장만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="관리자 또는 조장만 완료 처리 가능합니다.")
    
    df = load_csv("notices")
    notice = df[df["id"] == notice_id]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    idx = notice.index[0]
    
    # 완료 컬럼이 없으면 추가
    if "완료" not in df.columns:
        df["완료"] = "N"
    
    current = df.at[idx, "완료"] if pd.notna(df.at[idx, "완료"]) else "N"
    df.at[idx, "완료"] = "N" if current == "Y" else "Y"
    save_csv("notices", df)
    
    return {"success": True, "completed": df.at[idx, "완료"] == "Y"}


# ============================================
# 조별 공지사항 API
# ============================================

@router.get("/group/")
async def get_group_notices(request: Request):
    """조별 공지사항 목록 (해당 조만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("group_notices")
    
    if df.empty:
        return {"notices": []}
    
    # 해당 조의 공지만 필터링
    df = df[df["조"] == user.group]
    
    # 최신순 정렬
    df = df.sort_values(by=['작성일'], ascending=[False])
    
    notices = []
    for _, row in df.iterrows():
        author = row.get("작성자", "")
        can_edit = user.is_admin or user.is_leader or user.name == author
        notices.append({
            "id": row.get("id", ""),
            "title": row.get("제목", ""),
            "content": row.get("내용", ""),
            "completed": row.get("완료", "N") == "Y",
            "author": row.get("작성자", ""),
            "date": row.get("작성일", ""),
            "group": row.get("조", ""),
            "can_edit": can_edit,
            "checked_by": [x.strip() for x in str(row.get("확인자", "")).split(",") if x.strip()] if pd.notna(row.get("확인자")) and str(row.get("확인자", "")).strip() else [],
            "event_date": str(row.get("일정일", "")) if pd.notna(row.get("일정일")) else "",
            "event_time": str(row.get("일정시간", "")) if pd.notna(row.get("일정시간")) else "",
            "event_end_date": str(row.get("종료일", "")) if pd.notna(row.get("종료일")) else "",
            "event_end_time": str(row.get("종료시간", "")) if pd.notna(row.get("종료시간")) else "",
            "event_place": str(row.get("장소", "")) if pd.notna(row.get("장소")) else ""
        })
    
    return {"notices": notices}


@router.post("/group/")
async def create_group_notice(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    event_date: str = Form(default=""),
    event_time: str = Form(default=""),
    event_end_date: str = Form(default=""),
    event_end_time: str = Form(default=""),
    event_place: str = Form(default="")
):
    """조별 공지사항 작성 (조장만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if not user.is_leader and not user.is_admin:
        raise HTTPException(status_code=403, detail="조장만 작성 가능합니다.")
    
    df = load_csv("group_notices")
    
    # 새 ID 생성
    new_id = 1
    if not df.empty and "id" in df.columns:
        new_id = int(df["id"].max()) + 1
    
    new_notice = pd.DataFrame([{
        "id": new_id,
        "조": user.group,
        "제목": title,
        "내용": content,
        "작성자": user.name,
        "작성일": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "확인자": "",
        "일정일": event_date,
        "일정시간": event_time,
        "종료일": event_end_date,
        "종료시간": event_end_time,
        "장소": event_place
    }])
    
    df = pd.concat([df, new_notice], ignore_index=True)
    save_csv("group_notices", df)
    
    return {"success": True, "id": new_id}


@router.put("/group/{notice_id}")
async def update_group_notice(
    notice_id: int,
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    event_date: str = Form(default=""),
    event_time: str = Form(default=""),
    event_end_date: str = Form(default=""),
    event_end_time: str = Form(default=""),
    event_place: str = Form(default="")
):
    """조별 공지사항 수정 (조장/관리자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if not user.is_leader and not user.is_admin:
        raise HTTPException(status_code=403, detail="조장만 수정 가능합니다.")
    
    df = load_csv("group_notices")
    mask = (df["id"] == notice_id) & (df["조"] == user.group)
    notice = df[mask]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    idx = notice.index[0]
    df.at[idx, "제목"] = title
    df.at[idx, "내용"] = content
    df.at[idx, "일정일"] = event_date
    df.at[idx, "일정시간"] = event_time
    df.at[idx, "종료일"] = event_end_date
    df.at[idx, "종료시간"] = event_end_time
    df.at[idx, "장소"] = event_place
    save_csv("group_notices", df)
    
    return {"success": True}


@router.post("/group/{notice_id}/check")
async def check_group_notice(notice_id: int, request: Request):
    """조별 공지 확인 체크"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("group_notices")
    
    # 해당 공지 찾기
    mask = (df["id"] == notice_id) & (df["조"] == user.group)
    notice = df[mask]
    
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    idx = notice.index[0]
    checked_str = df.at[idx, "확인자"] if pd.notna(df.at[idx, "확인자"]) else ""
    checked_list = [x.strip() for x in checked_str.split(",") if x.strip()]
    
    if user.name in checked_list:
        # 이미 체크했으면 제거 (토글)
        checked_list.remove(user.name)
    else:
        # 체크 추가
        checked_list.append(user.name)
    
    df.at[idx, "확인자"] = ",".join(checked_list)
    save_csv("group_notices", df)
    
    return {"success": True, "checked_by": checked_list}


@router.delete("/group/{notice_id}")
async def delete_group_notice(notice_id: int, request: Request):
    """조별 공지사항 삭제 (조장만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if not user.is_leader and not user.is_admin:
        raise HTTPException(status_code=403, detail="조장만 삭제 가능합니다.")
    
    df = load_csv("group_notices")
    
    # 해당 공지 찾기 (본인 조 공지만)
    notice = df[(df["id"] == notice_id) & (df["조"] == user.group)]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    df = df[~((df["id"] == notice_id) & (df["조"] == user.group))]
    save_csv("group_notices", df)
    
    return {"success": True}


@router.post("/group/{notice_id}/complete")
async def toggle_group_notice_complete(notice_id: int, request: Request):
    """조별 공지 완료 상태 토글 (조장/관리자만)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="조장 또는 관리자만 완료 처리 가능합니다.")
    
    df = load_csv("group_notices")
    mask = (df["id"] == notice_id) & (df["조"] == user.group)
    notice = df[mask]
    if notice.empty:
        raise HTTPException(status_code=404, detail="공지를 찾을 수 없습니다.")
    
    idx = notice.index[0]
    
    # 완료 컬럼이 없으면 추가
    if "완료" not in df.columns:
        df["완료"] = "N"
    
    current = df.at[idx, "완료"] if pd.notna(df.at[idx, "완료"]) else "N"
    df.at[idx, "완료"] = "N" if current == "Y" else "Y"
    save_csv("group_notices", df)
    
    return {"success": True, "completed": df.at[idx, "완료"] == "Y"}
