"""
활동인증 API
"""
import os
import io
import zipfile
from datetime import datetime
from fastapi import APIRouter, Request, Form, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
import pandas as pd

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user, require_login, User
from app.config import FILES

router = APIRouter(prefix="/api/activities", tags=["activities"])

UPLOAD_DIR = "/home/gksdm/kubaweb/uploads/activity"

SUPER_USERS = ["유한음", "박효빈", "오여름"]

def _is_manager(user):
    """Super user, admin, leader, or deputy"""
    return user.is_admin or user.is_leader or user.is_deputy or user.name in SUPER_USERS


def _sync_required_event_attendance(user_name: str, event_name: str, status: str):
    """필수행사 승인/지각 시 출석 CSV에 자동 반영"""
    if not event_name or event_name == "nan":
        return
    
    df_att = load_csv("attendance")
    
    if df_att.empty:
        df_att = pd.DataFrame(columns=["이름", "일정명", "상태"])
    
    # 기존 레코드 찾기
    mask = (df_att["이름"] == user_name) & (df_att["일정명"].str.contains(event_name, na=False))
    
    if mask.any():
        # 기존 레코드 업데이트
        df_att.loc[mask, "상태"] = status
    else:
        # 새 레코드 추가
        new_row = pd.DataFrame([{
            "이름": user_name,
            "일정명": event_name,
            "상태": status
        }])
        df_att = pd.concat([df_att, new_row], ignore_index=True)
    
    save_csv("attendance", df_att)


@router.get("/")
async def get_activities(request: Request):
    """내 활동 목록"""
    user = get_current_user(request)
    if not user:
        return {"activities": []}
    
    df = load_csv("activity")
    
    # NaN 값 처리
    df = df.fillna('')
    
    my_acts = df[df["이름"] == user.name].sort_values("날짜", ascending=False)
    
    activities = []
    for idx, row in my_acts.iterrows():
        act_type = str(row.get("유형", ""))
        req_event = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
        display_type = f"{act_type} ({req_event})" if act_type == "필수행사" and req_event and req_event != "nan" else act_type
        activities.append({
            "id": int(idx),
            "type": display_type,
            "raw_type": act_type,
            "required_event": req_event if req_event != "nan" else "",
            "date": str(row.get("날짜", "")),
            "content": str(row.get("내용", "")),
            "photo": str(row.get("사진", "")),
            "status": str(row.get("승인상태", "대기")),
            "submitted_at": str(row.get("제출시간", ""))
        })
    
    return {"activities": activities}


@router.get("/pending")
async def get_pending_activities(request: Request):
    """승인 대기 활동 (조장용)"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        return {"activities": []}
    
    df = load_csv("activity")
    
    # NaN 값 처리
    df = df.fillna('')
    
    # 관리자는 전체, 조장은 자기 조만
    if user.is_admin:
        pending = df[df["승인상태"] == "대기"]
    else:
        pending = df[(df["조"] == user.group) & (df["승인상태"] == "대기")]
    
    activities = []
    for idx, row in pending.iterrows():
        act_type = str(row.get("유형", ""))
        req_event = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
        display_type = f"{act_type} ({req_event})" if act_type == "필수행사" and req_event and req_event != "nan" else act_type
        activities.append({
            "id": int(idx),
            "name": str(row.get("이름", "")),
            "group": str(row.get("조", "")),
            "type": display_type,
            "raw_type": act_type,
            "required_event": req_event if req_event != "nan" else "",
            "date": str(row.get("날짜", "")),
            "content": str(row.get("내용", "")),
            "photo": str(row.get("사진", "")),
            "status": str(row.get("승인상태", "대기")),
            "submitted_at": str(row.get("제출시간", ""))
        })
    
    return {"activities": activities}


@router.get("/approved")
async def get_approved_activities(request: Request, activity_type: str = "", month: int = 0, week: int = 0):
    """승인된 활동 목록 (조장/관리자용 – 조원 활동 내역)"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return {"activities": []}

    df = load_csv("activity")
    df = df.fillna('')

    approved = df[df["승인상태"] == "승인"]
    if not user.is_admin and user.name not in SUPER_USERS:
        approved = approved[approved["조"] == user.group]

    if activity_type:
        approved = approved[approved["유형"] == activity_type]

    if month > 0:
        month_str = f"2026-{month:02d}"
        approved = approved[approved["날짜"].astype(str).str.startswith(month_str)]

    if week > 0 and month > 0:
        import math
        def get_week(date_str):
            try:
                d = datetime.strptime(str(date_str), "%Y-%m-%d")
                return math.ceil(d.day / 7)
            except:
                return 0
        approved = approved[approved["날짜"].apply(get_week) == week]

    approved = approved.sort_values("날짜", ascending=True)

    activities = []
    for idx, row in approved.iterrows():
        act_type = str(row.get("유형", ""))
        req_event = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
        display_type = f"{act_type} ({req_event})" if act_type == "필수행사" and req_event and req_event != "nan" else act_type
        activities.append({
            "id": int(idx),
            "name": str(row.get("이름", "")),
            "group": str(row.get("조", "")),
            "type": display_type,
            "raw_type": act_type,
            "required_event": req_event if req_event != "nan" else "",
            "date": str(row.get("날짜", "")),
            "content": str(row.get("내용", "")),
            "photo": str(row.get("사진", "")),
            "status": str(row.get("승인상태", "")),
            "submitted_at": str(row.get("제출시간", ""))
        })

    return {"activities": activities}


@router.post("/")
async def create_activity(
    request: Request,
    activity_type: str = Form(...),
    date: str = Form(...),
    members: str = Form(default=""),
    place: str = Form(default=""),
    photo: UploadFile = File(default=None),
    required_event: str = Form(default="")
):
    """활동 인증 제출"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("activity")
    
    # 내용 생성 (빈 값 처리)
    content_parts = []
    if members.strip():
        content_parts.append(f"멤버: {members.strip()}")
    if place.strip():
        content_parts.append(f"장소: {place.strip()}")
    content = " / ".join(content_parts) if content_parts else "활동 인증"
    
    # 사진 업로드
    ALLOWED_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.heic', '.heif', '.tiff', '.tif', '.svg'}
    photo_path = ""
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        if not ext:
            ext = '.jpg'
        if ext not in ALLOWED_IMAGE_EXTS:
            return JSONResponse(status_code=400, content={"error": f"지원하지 않는 파일 형식입니다: {ext}"})
        
        os.makedirs(f"{UPLOAD_DIR}/pending", exist_ok=True)
        safe_name = user.name.replace(" ", "_").replace("/", "_")
        filename = f"{safe_name}_{date}_{datetime.now().strftime('%H%M%S')}{ext}"
        file_path = f"{UPLOAD_DIR}/pending/{filename}"
        
        try:
            content_bytes = await photo.read()
            with open(file_path, "wb") as f:
                f.write(content_bytes)
        except Exception as e:
            return JSONResponse(status_code=500, content={"error": "사진 업로드에 실패했습니다. 다시 시도해주세요."})
        
        photo_path = f"uploads/activity/pending/{filename}"
    
    # 새 활동 추가
    new_data = {
        "이름": user.name,
        "조": user.group,
        "날짜": date,
        "유형": activity_type,
        "내용": content,
        "사진": photo_path,
        "승인상태": "대기",
        "제출시간": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # 필수행사인 경우 행사명 저장
    if activity_type == "필수행사" and required_event:
        new_data["필수행사명"] = required_event
    
    new_row = pd.DataFrame([new_data])
    
    df = pd.concat([df, new_row], ignore_index=True)
    save_csv("activity", df)
    
    return {"success": True, "message": "제출 완료! 조장 승인을 기다려주세요."}


@router.post("/{activity_id}/approve")
async def approve_activity(activity_id: int, request: Request):
    """활동 승인"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        raise HTTPException(status_code=403, detail="조장만 승인 가능합니다.")
    
    df = load_csv("activity")
    
    if activity_id not in df.index:
        raise HTTPException(status_code=404, detail="활동을 찾을 수 없습니다.")
    
    # 권한 확인
    if not user.is_admin and df.at[activity_id, "조"] != user.group:
        raise HTTPException(status_code=403, detail="자기 조 활동만 승인 가능합니다.")
    
    df.at[activity_id, "승인상태"] = "승인"
    save_csv("activity", df)
    
    # 필수행사의 경우 출석 CSV에 자동 반영
    if str(df.at[activity_id, "유형"]) == "필수행사":
        _sync_required_event_attendance(
            user_name=str(df.at[activity_id, "이름"]),
            event_name=str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else "",
            status="출석"
        )
    
    return {"success": True}


@router.post("/{activity_id}/late")
async def late_activity(activity_id: int, request: Request):
    """활동 지각 처리"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        raise HTTPException(status_code=403, detail="조장만 지각 처리 가능합니다.")
    
    df = load_csv("activity")
    
    if activity_id not in df.index:
        raise HTTPException(status_code=404, detail="활동을 찾을 수 없습니다.")
    
    # 권한 확인
    if not user.is_admin and df.at[activity_id, "조"] != user.group:
        raise HTTPException(status_code=403, detail="자기 조 활동만 처리 가능합니다.")
    
    df.at[activity_id, "승인상태"] = "지각"
    save_csv("activity", df)
    
    # 필수행사의 경우 출석 CSV에 자동 반영
    if str(df.at[activity_id, "유형"]) == "필수행사":
        _sync_required_event_attendance(
            user_name=str(df.at[activity_id, "이름"]),
            event_name=str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else "",
            status="지각"
        )
    
    return {"success": True}


@router.post("/{activity_id}/reject")
async def reject_activity(activity_id: int, request: Request):
    """활동 반려"""
    user = get_current_user(request)
    if not user or not user.is_leader:
        raise HTTPException(status_code=403, detail="조장만 반려 가능합니다.")
    
    df = load_csv("activity")
    
    if activity_id not in df.index:
        raise HTTPException(status_code=404, detail="활동을 찾을 수 없습니다.")
    
    # 반려 사유 처리
    try:
        body = await request.form()
        reason = body.get("reason", "")
    except:
        try:
            body = await request.json()
            reason = body.get("reason", "")
        except:
            reason = ""
    
    df.at[activity_id, "승인상태"] = "반려"
    if "반려사유" not in df.columns:
        df["반려사유"] = ""
    df.at[activity_id, "반려사유"] = reason
    save_csv("activity", df)
    
    return {"success": True}


@router.delete("/{activity_id}")
async def delete_activity(activity_id: int, request: Request):
    """활동 삭제"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    df = load_csv("activity")
    
    if activity_id not in df.index:
        raise HTTPException(status_code=404, detail="활동을 찾을 수 없습니다.")
    
    # 본인 것만 삭제 가능 (운영진 제외)
    if not _is_manager(user) and df.at[activity_id, "이름"] != user.name:
        raise HTTPException(status_code=403, detail="본인 활동만 삭제 가능합니다.")
    
    df = df.drop(activity_id)
    save_csv("activity", df)
    
    return {"success": True}


@router.get("/my")
async def get_my_monthly_activities(request: Request, month: int = 2):
    """캘린더용 월별 나의 활동 기록"""
    user = get_current_user(request)
    if not user:
        return {"activities": []}
    
    df = load_csv("activity")
    if df.empty or "승인상태" not in df.columns:
        return {"activities": []}
    
    year = 2026  # 46기 활동 연도
    month_str = f"{year}-{month:02d}"
    
    my_acts = df[
        (df["이름"] == user.name) & 
        (df["승인상태"] == "승인") &
        (df["날짜"].astype(str).str.startswith(month_str))
    ].sort_values("날짜", ascending=True)
    
    activities = []
    for _, row in my_acts.iterrows():
        # 내용에서 멤버와 장소 추출
        content = str(row.get("내용", ""))
        participants = []
        location = ""
        
        parts = content.split(" / ")
        for p in parts:
            if p.strip().startswith("멤버:"):
                members_str = p.replace("멤버:", "").strip()
                participants = [m.strip() for m in members_str.split(",") if m.strip()]
            elif p.strip().startswith("장소:"):
                location = p.replace("장소:", "").strip()
        
        # 시간 추출 (날짜에서)
        date_str = str(row.get("날짜", ""))
        time_str = ""
        if " " in date_str:
            parts = date_str.split(" ")
            date_str = parts[0]
            time_str = parts[1] if len(parts) > 1 else ""
        
        activities.append({
            "type": str(row.get("유형", "")),
            "date": date_str,
            "time": time_str,
            "participants": participants,
            "location": location,
            "photo": str(row.get("사진", ""))
        })
    
    return {"activities": activities, "month": month}


@router.get("/records/{year}/{month}")
async def get_records(year: int, month: int, request: Request):
    """월별 활동 기록"""
    user = get_current_user(request)
    if not user:
        return {"records": [], "stats": {}}
    
    df = load_csv("activity")
    if df.empty or "승인상태" not in df.columns:
        return {"records": [], "stats": {}}
    
    month_str = f"{year}-{month:02d}"
    my_acts = df[
        (df["이름"] == user.name) & 
        (df["승인상태"] == "승인") &
        (df["날짜"].astype(str).str.startswith(month_str))
    ].sort_values("날짜", ascending=False)
    
    records = []
    for idx, row in my_acts.iterrows():
        # 내용에서 멤버와 장소 추출
        content = str(row.get("내용", ""))
        members = ""
        place = ""
        parts = content.split(" / ")
        for p in parts:
            if p.strip().startswith("멤버:"):
                members = p.replace("멤버:", "").strip()
            elif p.strip().startswith("장소:"):
                place = p.replace("장소:", "").strip()
        
        records.append({
            "id": int(idx),
            "type": row.get("유형", ""),
            "date": row.get("날짜", ""),
            "members": members,
            "place": place,
            "photo": row.get("사진", ""),
            "author": row.get("이름", "")
        })
    
    # 통계
    stats = {
        "bobjo": len(my_acts[my_acts["유형"] == "밥조"]),
        "mission": len(my_acts[my_acts["유형"] == "미션"]),
        "langex": len(my_acts[my_acts["유형"] == "랭익"]),
        "weekend": len(my_acts[my_acts["유형"] == "주말 조모임"])
    }
    
    return {"records": records, "stats": stats}


@router.get("/download/excel")
async def download_activities_excel(request: Request, activity_type: str = "", month: int = 0, week: int = 0):
    """활동 엑셀 다운로드 (조장/운영진용)"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        raise HTTPException(status_code=403, detail="운영진만 다운로드 가능합니다.")
    
    df = load_csv("activity")
    if df.empty:
        raise HTTPException(status_code=404, detail="데이터가 없습니다.")
    
    df = df.fillna('')
    
    # 관리자/super user는 전체, 조장은 자기 조
    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    
    # 승인된 것만
    df = df[df["승인상태"] == "승인"]
    
    if activity_type:
        df = df[df["유형"] == activity_type]
    
    if month > 0:
        month_str = f"2026-{month:02d}"
        df = df[df["날짜"].astype(str).str.startswith(month_str)]
    
    if week > 0 and month > 0:
        import math
        def get_week(date_str):
            try:
                d = datetime.strptime(str(date_str), "%Y-%m-%d")
                return math.ceil(d.day / 7)
            except:
                return 0
        df = df[df["날짜"].apply(get_week) == week]
    
    if df.empty:
        raise HTTPException(status_code=404, detail="해당 조건의 데이터가 없습니다.")
    
    # 내용에서 멤버와 장소를 분리하여 컬럼 추가
    def extract_members(content):
        for p in str(content).split(" / "):
            if p.strip().startswith("멤버:"):
                return p.replace("멤버:", "").strip()
        return ""
    
    def extract_place(content):
        for p in str(content).split(" / "):
            if p.strip().startswith("장소:"):
                return p.replace("장소:", "").strip()
        return ""
    
    # Excel 생성 - 상세 정보 포함
    export_df = pd.DataFrame()
    export_df["이름"] = df["이름"]
    export_df["조"] = df["조"]
    export_df["날짜"] = df["날짜"]
    export_df["유형"] = df["유형"]
    export_df["함께한 사람"] = df["내용"].apply(extract_members)
    export_df["장소"] = df["내용"].apply(extract_place)
    export_df["내용"] = df["내용"]
    if "사진" in df.columns:
        export_df["사진 파일"] = df["사진"]
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        export_df.to_excel(writer, index=False, sheet_name="활동기록")
    output.seek(0)
    
    from urllib.parse import quote
    scope = "전체" if (user.is_admin or user.name in SUPER_USERS) else user.group
    period = f"{month}월" if month > 0 else "전체월"
    if week > 0:
        period += f"_{week}주차"
    raw_filename = f"KUBA_활동기록_{scope}_{activity_type or '전체'}_{period}.xlsx"
    filename = quote(raw_filename)
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
    )


@router.get("/download/photos")
async def download_activities_photos(request: Request, activity_type: str = "", month: int = 0, week: int = 0):
    """활동 사진 ZIP 다운로드 (운영진용)"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        raise HTTPException(status_code=403, detail="운영진만 다운로드 가능합니다.")
    
    df = load_csv("activity")
    if df.empty:
        raise HTTPException(status_code=404, detail="데이터가 없습니다.")
    
    df = df.fillna('')
    
    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    
    df = df[df["승인상태"] == "승인"]
    
    if activity_type:
        df = df[df["유형"] == activity_type]
    
    if month > 0:
        month_str = f"2026-{month:02d}"
        df = df[df["날짜"].astype(str).str.startswith(month_str)]
    
    if week > 0 and month > 0:
        import math
        def get_week_photo(date_str):
            try:
                d = datetime.strptime(str(date_str), "%Y-%m-%d")
                return math.ceil(d.day / 7)
            except:
                return 0
        df = df[df["날짜"].apply(get_week_photo) == week]
    
    # Collect photos
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        count = 0
        for _, row in df.iterrows():
            photo_path = str(row.get("사진", ""))
            if not photo_path:
                continue
            full_path = os.path.join("/home/gksdm/kubaweb", photo_path)
            if os.path.exists(full_path):
                name = row.get("이름", "unknown")
                date = str(row.get("날짜", "")).replace("-", "")
                atype = str(row.get("유형", ""))
                ext = os.path.splitext(full_path)[1]
                zf.write(full_path, f"{atype}/{name}_{date}{ext}")
                count += 1
    
    if count == 0:
        raise HTTPException(status_code=404, detail="다운로드할 사진이 없습니다.")
    
    output.seek(0)
    from urllib.parse import quote
    raw_filename = f"KUBA_사진_{user.group}_{activity_type or '전체'}_{month or '전체월'}.zip"
    filename = quote(raw_filename)
    
    return StreamingResponse(
        output,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"}
    )
