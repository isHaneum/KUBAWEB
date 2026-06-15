"""
활동인증 API
"""
import os
import io
import zipfile
import shutil
from datetime import datetime
from pathlib import Path
from typing import List
from fastapi import APIRouter, Request, Form, File, UploadFile, HTTPException, Depends
from fastapi.responses import JSONResponse, StreamingResponse
import pandas as pd

from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user, require_login, User
from app.config import FILES
from app.api.admin import _write_admin_log
from PIL import Image

router = APIRouter(prefix="/api/activities", tags=["activities"])

UPLOAD_DIR = "/home/gksdm/kubaweb/uploads/activity"
ARCHIVE_DIR = "/home/gksdm/kubaweb/uploads/archive"

MAX_IMAGE_DIMENSION = 1920
JPEG_QUALITY = 80


def _compress_image(file_path: str) -> str:
    """이미지를 압축하고 리사이즈. HEIC/TIFF 등은 JPEG로 변환. 압축된 파일 경로 반환."""
    try:
        img = Image.open(file_path)
        # EXIF 회전 정보 적용
        from PIL import ImageOps
        img = ImageOps.exif_transpose(img)

        # 리사이즈 (긴 변이 MAX_IMAGE_DIMENSION 초과시)
        w, h = img.size
        if max(w, h) > MAX_IMAGE_DIMENSION:
            ratio = MAX_IMAGE_DIMENSION / max(w, h)
            new_w, new_h = int(w * ratio), int(h * ratio)
            img = img.resize((new_w, new_h), Image.LANCZOS)

        # RGBA → RGB 변환 (JPEG 저장용)
        if img.mode in ('RGBA', 'P', 'LA'):
            background = Image.new('RGB', img.size, (255, 255, 255))
            if img.mode == 'P':
                img = img.convert('RGBA')
            background.paste(img, mask=img.split()[-1] if 'A' in img.mode else None)
            img = background
        elif img.mode != 'RGB':
            img = img.convert('RGB')

        # JPEG로 저장 (확장자를 .jpg로 변경)
        base, _ = os.path.splitext(file_path)
        compressed_path = base + '.jpg'
        img.save(compressed_path, 'JPEG', quality=JPEG_QUALITY, optimize=True)

        # 원본이 다른 확장자였으면 삭제
        if compressed_path != file_path and os.path.exists(file_path):
            os.remove(file_path)

        return compressed_path
    except Exception:
        # 압축 실패시 원본 유지
        return file_path

SUPER_USERS = ["유한음", "박효빈", "오여름"]

import re as _re

def _safe_filename(s: str) -> str:
    """파일명에서 특수문자 제거. 알파벳/한글/숫자/._-만 허용."""
    s = s.replace(" ", "_")
    s = _re.sub(r'[^a-zA-Z0-9가-힣ㄱ-ㅎㅏ-ㅣ._\-]', '', s)
    return s or "file"


def _apply_staff_bonus(user_name: str, user_group: str, activity_date: str, approver_name: str):
    """스태프 출석 승인 시 0.5점 가점 자동 부여"""
    df = load_csv("bonus_points")
    
    # 중복 체크: 같은 날짜에 같은 사람에게 이미 STAFF 가점이 있는지
    if not df.empty:
        existing = df[
            (df["이름"] == user_name) &
            (df["사유"] == "STAFF") &
            (df["날짜"] == activity_date)
        ]
        if not existing.empty:
            return  # 이미 부여됨
    
    new_row = pd.DataFrame([{
        "이름": user_name,
        "조": user_group,
        "사유": "STAFF",
        "점수": 0.5,
        "부여자": approver_name,
        "날짜": activity_date
    }])
    df = pd.concat([df, new_row], ignore_index=True)
    save_csv("bonus_points", df)


def _archive_photo(user_name: str, user_group: str, activity_type: str,
                   activity_date: str, submitted_at: str, local_photo_path: str,
                   required_event: str = "") -> str:
    """승인된 활동 사진을 정리된 폴더 구조로 아카이브
    
    구조: archive/행사명/조/이름_제출시간.ext
    """
    if not local_photo_path or not os.path.exists(
        os.path.join("/home/gksdm/kubaweb", local_photo_path)
    ):
        return ""
    
    try:
        source = os.path.join("/home/gksdm/kubaweb", local_photo_path)
        
        # 행사명 결정
        event_name = required_event if required_event and required_event != "nan" else activity_type
        safe_event = event_name.replace("/", "_").replace(" ", "_")
        safe_group = (user_group or "미정").replace("/", "_")
        
        dest_dir = os.path.join(ARCHIVE_DIR, safe_event, safe_group)
        os.makedirs(dest_dir, exist_ok=True)
        
        ext = os.path.splitext(source)[1] or ".jpg"
        safe_name = user_name.replace(" ", "_").replace("/", "_")
        # 제출시간에서 안전한 파일명 생성
        safe_time = submitted_at.replace(":", "").replace(" ", "_").replace("-", "")
        filename = f"{safe_name}_{safe_time}{ext}"
        dest_path = os.path.join(dest_dir, filename)
        
        shutil.copy2(source, dest_path)
        return dest_path
    except Exception:
        return ""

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
        staff_val = str(row.get("스태프", "")) if "스태프" in df.columns else ""
        activities.append({
            "id": int(idx),
            "type": display_type,
            "raw_type": act_type,
            "required_event": req_event if req_event != "nan" else "",
            "date": str(row.get("날짜", "")),
            "content": str(row.get("내용", "")),
            "photo": str(row.get("사진", "")),
            "status": str(row.get("승인상태", "대기")),
            "submitted_at": str(row.get("제출시간", "")),
            "is_staff": staff_val == "Y"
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
        staff_val = str(row.get("스태프", "")) if "스태프" in df.columns else ""
        is_staff = staff_val == "Y"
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
            "submitted_at": str(row.get("제출시간", "")),
            "is_staff": is_staff
        })
    
    return {"activities": activities}


@router.get("/approved")
async def get_approved_activities(request: Request, activity_type: str = "", month: int = 0, week: int = 0, group: str = ""):
    """승인된 활동 목록 (조장/관리자용 – 조원 활동 내역)"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return {"activities": []}

    df = load_csv("activity")
    df = df.fillna('')

    approved = df[df["승인상태"].isin(["승인", "지각"])]
    if user.name in SUPER_USERS or user.is_admin:
        # super user / admin: group 파라미터로 필터링 가능
        if group:
            approved = approved[approved["조"] == group]
    else:
        # 일반 조장: 자기 조만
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
        staff_val = str(row.get("스태프", "")) if "스태프" in df.columns else ""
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
            "submitted_at": str(row.get("제출시간", "")),
            "is_staff": staff_val == "Y"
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
    extra_photos: List[UploadFile] = File(default=[]),
    required_event: str = Form(default=""),
    is_staff: str = Form(default=""),
    is_group: str = Form(default=""),
    selected_members: str = Form(default="")
):
    """활동 인증 제출 (개인/단체/스태프 출석 지원)"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    staff_flag = is_staff.lower() in ("true", "1", "yes") if is_staff else False
    group_flag = is_group.lower() in ("true", "1", "yes") if is_group else False
    
    # 내용 생성 (빈 값 처리)
    content_parts = []
    if members.strip():
        content_parts.append(f"멤버: {members.strip()}")
    if place.strip():
        content_parts.append(f"장소: {place.strip()}")
    if staff_flag:
        content_parts.append("스태프 출석")
    content = " / ".join(content_parts) if content_parts else ("스태프 출석" if staff_flag else "활동 인증")
    
    # 사진 업로드
    ALLOWED_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.heic', '.heif', '.tiff', '.tif'}
    photo_path = ""
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        if not ext:
            ext = '.jpg'
        if ext not in ALLOWED_IMAGE_EXTS:
            return JSONResponse(status_code=400, content={"error": f"지원하지 않는 파일 형식입니다: {ext}"})
        
        sub_dir = "batch" if group_flag else "pending"
        os.makedirs(f"{UPLOAD_DIR}/{sub_dir}", exist_ok=True)
        safe_name = _safe_filename(user.name)
        filename = f"{safe_name}_{date}_{datetime.now().strftime('%H%M%S')}{ext}"
        file_path = f"{UPLOAD_DIR}/{sub_dir}/{filename}"
        
        try:
            content_bytes = await photo.read()
            with open(file_path, "wb") as f:
                f.write(content_bytes)
            # 이미지 압축 (리사이즈 + JPEG 변환)
            compressed_path = _compress_image(file_path)
            if compressed_path != file_path:
                # 파일명이 변경된 경우 (확장자 변환)
                filename = os.path.basename(compressed_path)
                file_path = compressed_path
        except Exception as e:
            return JSONResponse(status_code=500, content={"error": "사진 업로드에 실패했습니다. 다시 시도해주세요."})
        
        photo_path = f"uploads/activity/{sub_dir}/{filename}"
    
    # 추가 사진 업로드 처리 (단체 인증용)
    extra_photo_paths = []
    if extra_photos:
        for idx, ep in enumerate(extra_photos):
            if ep and ep.filename:
                ext = os.path.splitext(ep.filename)[1].lower()
                if not ext:
                    ext = '.jpg'
                if ext not in ALLOWED_IMAGE_EXTS:
                    continue
                sub_dir = "batch" if group_flag else "pending"
                os.makedirs(f"{UPLOAD_DIR}/{sub_dir}", exist_ok=True)
                safe_name = user.name.replace(" ", "_").replace("/", "_")
                filename = f"{safe_name}_{date}_{datetime.now().strftime('%H%M%S')}_extra{idx+1}{ext}"
                file_path = f"{UPLOAD_DIR}/{sub_dir}/{filename}"
                try:
                    content_bytes = await ep.read()
                    with open(file_path, "wb") as f:
                        f.write(content_bytes)
                    compressed_path = _compress_image(file_path)
                    if compressed_path != file_path:
                        filename = os.path.basename(compressed_path)
                    extra_photo_paths.append(f"uploads/activity/{sub_dir}/{filename}")
                except Exception:
                    pass
    
    # 모든 사진 경로 합치기
    all_photo_paths = photo_path
    if extra_photo_paths:
        all_photo_paths = ",".join([photo_path] + extra_photo_paths) if photo_path else ",".join(extra_photo_paths)
    
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df = load_csv("activity")
    
    # === 단체 인증 처리 ===
    if group_flag and selected_members:
        member_names = [m.strip() for m in selected_members.split(",") if m.strip()]
        # 본인도 포함
        if user.name not in member_names:
            member_names.insert(0, user.name)
        
        if not member_names:
            return JSONResponse(status_code=400, content={"error": "인증할 조원을 선택하세요."})
        
        users_df = load_csv("users")
        members_str = ", ".join(member_names)
        group_content_parts = [f"멤버: {members_str}"]
        if place.strip():
            group_content_parts.append(f"장소: {place.strip()}")
        if staff_flag:
            group_content_parts.append("스태프 출석")
        group_content = " / ".join(group_content_parts)
        
        new_rows = []
        skipped = []
        for member_name in member_names:
            # 멤버의 조 정보 조회
            member_group = user.group
            if not users_df.empty:
                member_row = users_df[users_df["이름"] == member_name]
                if not member_row.empty:
                    member_group = str(member_row.iloc[0].get("조", user.group))
            
            # 중복 체크
            if not df.empty and "이름" in df.columns:
                existing = df[
                    (df["이름"] == member_name) &
                    (df["날짜"] == date) &
                    (df["유형"] == activity_type) &
                    (df["승인상태"].isin(["대기", "승인"]))
                ]
                if activity_type == "필수행사" and required_event and "필수행사명" in df.columns:
                    existing = existing[existing["필수행사명"] == required_event]
                if not existing.empty:
                    skipped.append(member_name)
                    continue
            
            new_data = {
                "이름": member_name,
                "조": member_group,
                "날짜": date,
                "유형": activity_type,
                "내용": group_content,
                "사진": all_photo_paths,
                "승인상태": "대기",
                "제출시간": now_str,
                "스태프": "Y" if staff_flag else ""
            }
            if activity_type == "필수행사" and required_event:
                new_data["필수행사명"] = required_event
            new_rows.append(new_data)
        
        if not new_rows:
            skip_msg = f"이미 인증된 조원: {', '.join(skipped)}" if skipped else "인증할 대상이 없습니다."
            return {"success": False, "message": skip_msg}
        
        new_df = pd.DataFrame(new_rows)
        df = pd.concat([df, new_df], ignore_index=True)
        save_csv("activity", df)
        
        registered = [r["이름"] for r in new_rows]
        msg = f"{len(registered)}명 단체 인증 제출 완료! 조장 승인을 기다려주세요."
        if skipped:
            msg += f" (이미 인증됨: {', '.join(skipped)})"
        return {"success": True, "message": msg}
    
    # === 개인 인증 처리 ===
    # 중복 제출 방지: CSV를 다시 로드하여 최신 상태로 체크
    if not df.empty and "이름" in df.columns and "날짜" in df.columns and "유형" in df.columns:
        recent = df[(df["이름"] == user.name) & (df["날짜"] == date) & (df["유형"] == activity_type)]
        
        # 필수행사인 경우 행사명도 체크
        if activity_type == "필수행사" and required_event and "필수행사명" in df.columns:
            event_match = recent[recent["필수행사명"] == required_event]
        else:
            event_match = recent
        
        # 같은 활동에 대기 중인 제출이 이미 있으면 중복으로 처리
        if not event_match.empty and "승인상태" in df.columns:
            pending_entries = event_match[event_match["승인상태"] == "대기"]
            if not pending_entries.empty:
                return {"success": False, "message": "이미 같은 활동에 대해 승인 대기 중인 제출이 있습니다.", "duplicate": True}
        
        # 시간 기반 중복 체크 (5분 이내 동일 유형+날짜 재제출 방지)
        if not event_match.empty and "제출시간" in df.columns:
            for _, row in event_match.iterrows():
                try:
                    submitted = datetime.strptime(str(row["제출시간"]), "%Y-%m-%d %H:%M:%S")
                    if (datetime.now() - submitted).total_seconds() < 300:
                        return {"success": False, "message": "같은 활동을 최근에 제출하셨습니다. 잠시 후 다시 시도해주세요.", "duplicate": True}
                except Exception:
                    pass
    
    # 새 활동 추가
    new_data = {
        "이름": user.name,
        "조": user.group,
        "날짜": date,
        "유형": activity_type,
        "내용": content,
        "사진": all_photo_paths,
        "승인상태": "대기",
        "제출시간": now_str,
        "스태프": "Y" if staff_flag else ""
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
    
    target_name = str(df.at[activity_id, "이름"])
    target_type = str(df.at[activity_id, "유형"])
    target_date = str(df.at[activity_id, "날짜"])
    
    # 로그 기록
    _write_admin_log(
        admin_name=user.name,
        action="활동_승인",
        target_user=target_name,
        details=f"유형: {target_type}, 날짜: {target_date}, ID: {activity_id}"
    )
    
    # 필수행사의 경우 출석 CSV에 자동 반영
    if str(df.at[activity_id, "유형"]) == "필수행사":
        _sync_required_event_attendance(
            user_name=str(df.at[activity_id, "이름"]),
            event_name=str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else "",
            status="출석"
        )
    
    # 스태프 가점 자동 부여 (0.5점)
    staff_val = str(df.at[activity_id, "스태프"]) if "스태프" in df.columns else ""
    if staff_val == "Y":
        _apply_staff_bonus(
            user_name=str(df.at[activity_id, "이름"]),
            user_group=str(df.at[activity_id, "조"]),
            activity_date=str(df.at[activity_id, "날짜"]),
            approver_name=user.name
        )
    
    # 승인된 사진을 아카이브 폴더에 자동 정리
    _archive_photo(
        user_name=str(df.at[activity_id, "이름"]),
        user_group=str(df.at[activity_id, "조"]),
        activity_type=str(df.at[activity_id, "유형"]),
        activity_date=str(df.at[activity_id, "날짜"]),
        submitted_at=str(df.at[activity_id, "제출시간"]) if "제출시간" in df.columns else datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        local_photo_path=str(df.at[activity_id, "사진"]),
        required_event=str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else ""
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
    
    # 로그 기록
    _write_admin_log(
        admin_name=user.name,
        action="활동_지각",
        target_user=str(df.at[activity_id, "이름"]),
        details=f"유형: {str(df.at[activity_id, '유형'])}, 날짜: {str(df.at[activity_id, '날짜'])}, ID: {activity_id}"
    )
    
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
    
    # 로그 기록
    _write_admin_log(
        admin_name=user.name,
        action="활동_반려",
        target_user=str(df.at[activity_id, "이름"]),
        details=f"유형: {str(df.at[activity_id, '유형'])}, 날짜: {str(df.at[activity_id, '날짜'])}, ID: {activity_id}, 사유: {reason}"
    )
    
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
    
    # 삭제 전 로그 기록
    _write_admin_log(
        admin_name=user.name,
        action="활동_삭제",
        target_user=str(df.at[activity_id, "이름"]),
        details=f"유형: {str(df.at[activity_id, '유형'])}, 날짜: {str(df.at[activity_id, '날짜'])}, 상태: {str(df.at[activity_id, '승인상태'])}, ID: {activity_id}"
    )
    
    # 승인된 스태프 활동이면 보너스도 회수
    if str(df.at[activity_id, "승인상태"]) == "승인" and "스태프" in df.columns and str(df.at[activity_id, "스태프"]) == "Y":
        bonus_df = load_csv("bonus_points")
        if not bonus_df.empty:
            act_name = str(df.at[activity_id, "이름"])
            act_date = str(df.at[activity_id, "날짜"])
            bonus_df = bonus_df[~(
                (bonus_df["이름"] == act_name) &
                (bonus_df["사유"] == "STAFF") &
                (bonus_df["날짜"].astype(str) == act_date)
            )]
            save_csv("bonus_points", bonus_df)
    
    df = df.drop(activity_id)
    save_csv("activity", df)
    
    return {"success": True}


@router.put("/{activity_id}/edit")
async def edit_activity(activity_id: int, request: Request):
    """활동 기록 수정 (유한음 전용) — 점수/출석과 완전 연동"""
    user = get_current_user(request)
    if not user or user.name != "유한음":
        raise HTTPException(status_code=403, detail="수정 권한이 없습니다.")
    
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="잘못된 요청입니다.")
    
    df = load_csv("activity")
    if activity_id not in df.index:
        raise HTTPException(status_code=404, detail="활동을 찾을 수 없습니다.")
    
    old_type = str(df.at[activity_id, "유형"]) if "유형" in df.columns else ""
    old_event = str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else ""
    old_name = str(df.at[activity_id, "이름"])
    old_status = str(df.at[activity_id, "승인상태"]) if "승인상태" in df.columns else ""
    
    # 수정 가능한 필드만 업데이트
    changed_fields = []
    if "date" in body and body["date"]:
        df.at[activity_id, "날짜"] = body["date"]
        changed_fields.append("날짜")
    if "activity_type" in body and body["activity_type"]:
        df.at[activity_id, "유형"] = body["activity_type"]
        changed_fields.append("유형")
    if "required_event" in body:
        if "필수행사명" not in df.columns:
            df["필수행사명"] = ""
        df.at[activity_id, "필수행사명"] = body["required_event"]
        changed_fields.append("필수행사명")
    if "submitted_at" in body and body["submitted_at"]:
        if "제출시간" not in df.columns:
            df["제출시간"] = ""
        df.at[activity_id, "제출시간"] = body["submitted_at"]
        changed_fields.append("제출시간")
    if "status" in body and body["status"]:
        df.at[activity_id, "승인상태"] = body["status"]
        changed_fields.append("승인상태")
    if "name" in body and body["name"]:
        df.at[activity_id, "이름"] = body["name"]
        changed_fields.append("이름")
    if "group" in body and body["group"]:
        df.at[activity_id, "조"] = body["group"]
        changed_fields.append("조")
    if "content" in body:
        df.at[activity_id, "내용"] = body["content"]
        changed_fields.append("내용")
    
    if not changed_fields:
        return {"success": False, "message": "변경된 항목이 없습니다."}
    
    save_csv("activity", df)
    
    # 출석(attendance) 연동: 필수행사 변경 시
    new_type = str(df.at[activity_id, "유형"])
    new_event = str(df.at[activity_id, "필수행사명"]) if "필수행사명" in df.columns else ""
    new_name = str(df.at[activity_id, "이름"])
    new_status = str(df.at[activity_id, "승인상태"])
    
    # 기존 필수행사 출석 제거 (유형/행사명이 바뀐 경우)
    if old_type == "필수행사" and old_event and old_event != "nan":
        if new_type != "필수행사" or new_event != old_event or new_name != old_name:
            df_att = load_csv("attendance")
            if not df_att.empty:
                mask = (df_att["이름"] == old_name) & (df_att["일정명"].str.contains(old_event, na=False))
                if mask.any():
                    df_att = df_att[~mask]
                    save_csv("attendance", df_att)
    
    # 새 필수행사 출석 반영
    if new_type == "필수행사" and new_event and new_event != "nan" and new_status in ["승인", "지각"]:
        att_status = "출석" if new_status == "승인" else "지각"
        _sync_required_event_attendance(new_name, new_event, att_status)
    
    return {"success": True, "message": f"수정 완료 ({', '.join(changed_fields)})", "changed": changed_fields}


@router.get("/my-group-members")
async def get_my_group_members(request: Request):
    """운영진/조장의 조원 목록 반환 (버튼형 선택 UI용)"""
    user = get_current_user(request)
    if not user:
        return {"members": [], "group": ""}
    
    if not _is_manager(user):
        return {"members": [], "group": ""}
    
    users_df = load_csv("users")
    if users_df.empty:
        return {"members": [], "group": user.group}
    
    # 조 결정: 토큰의 group 사용, 운영진이면 실제 리더 조를 찾음
    target_group = user.group
    if target_group == "운영진" or target_group == "":
        # 이 사용자가 리더로 등록된 다른 조를 찾기
        leader_rows = users_df[
            (users_df["이름"] == user.name) &
            (users_df["조"] != "운영진")
        ]
        if not leader_rows.empty:
            target_group = str(leader_rows.iloc[0]["조"])
    
    group_df = users_df[users_df["조"] == target_group]
    
    # 버디, 본인 제외
    if "역할" in group_df.columns:
        group_df = group_df[group_df["역할"] != "buddy"]
    group_df = group_df[group_df["이름"] != user.name]
    
    members = []
    for _, row in group_df.iterrows():
        name = str(row.get("이름", "")).strip()
        if name and name not in ["john", "aaaa", "테스트"]:
            members.append(name)
    
    return {"members": sorted(members), "group": target_group}


@router.get("/group-members")
async def get_group_members_for_member(request: Request):
    """조원 목록 반환 (일반 조원용 - 단체 인증시 멤버 선택)"""
    user = get_current_user(request)
    if not user:
        return {"members": [], "group": ""}
    
    users_df = load_csv("users")
    if users_df.empty:
        return {"members": [], "group": user.group}
    
    target_group = user.group
    group_df = users_df[users_df["조"] == target_group]
    
    # 버디, 본인 제외
    if "역할" in group_df.columns:
        group_df = group_df[group_df["역할"] != "buddy"]
    group_df = group_df[group_df["이름"] != user.name]
    
    members = []
    for _, row in group_df.iterrows():
        name = str(row.get("이름", "")).strip()
        if name and name not in ["john", "aaaa", "테스트"]:
            members.append(name)
    
    return {"members": sorted(members), "group": target_group}


@router.post("/batch")
async def create_batch_activity(
    request: Request,
    activity_type: str = Form(...),
    date: str = Form(...),
    selected_members: str = Form(...),  # comma-separated member names
    place: str = Form(default=""),
    photo: UploadFile = File(default=None),
    required_event: str = Form(default=""),
    is_staff: str = Form(default="")
):
    """운영진 일괄 활동 인증 - 한 장의 사진으로 여러 조원 동시 인증
    
    사진 한 장으로 선택된 모든 조원의 활동을 자동 승인으로 등록합니다.
    """
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    if not _is_manager(user):
        raise HTTPException(status_code=403, detail="운영진만 일괄 인증 가능합니다.")
    
    # 스태프 플래그 파싱
    staff_flag = is_staff.lower() in ("true", "1", "yes") if is_staff else False

    # 선택된 멤버 파싱
    member_names = [m.strip() for m in selected_members.split(",") if m.strip()]
    if not member_names:
        return JSONResponse(status_code=400, content={"error": "인증할 조원을 선택하세요."})
    
    # 사진 업로드 (하나만 - 모든 멤버가 공유)
    ALLOWED_IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.heic', '.heif', '.tiff', '.tif'}
    photo_path = ""
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        if not ext:
            ext = '.jpg'
        if ext not in ALLOWED_IMAGE_EXTS:
            return JSONResponse(status_code=400, content={"error": f"지원하지 않는 파일 형식입니다: {ext}"})
        
        os.makedirs(f"{UPLOAD_DIR}/batch", exist_ok=True)
        safe_submitter = _safe_filename(user.name)
        timestamp = datetime.now().strftime('%H%M%S')
        filename = f"batch_{safe_submitter}_{date}_{timestamp}{ext}"
        file_path = f"{UPLOAD_DIR}/batch/{filename}"
        
        try:
            content_bytes = await photo.read()
            with open(file_path, "wb") as f:
                f.write(content_bytes)
            compressed_path = _compress_image(file_path)
            if compressed_path != file_path:
                filename = os.path.basename(compressed_path)
                file_path = compressed_path
        except Exception:
            return JSONResponse(status_code=500, content={"error": "사진 업로드에 실패했습니다."})
        
        photo_path = f"uploads/activity/batch/{filename}"
    
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df = load_csv("activity")
    
    # 각 멤버에 대해 개별 활동 레코드 생성
    members_str = ", ".join(member_names)
    content_parts = []
    content_parts.append(f"멤버: {members_str}")
    if place.strip():
        content_parts.append(f"장소: {place.strip()}")
    if staff_flag:
        content_parts.append("스태프 출석")
    content = " / ".join(content_parts) if content_parts else ("스태프 출석" if staff_flag else "일괄 활동 인증")
    
    new_rows = []
    skipped = []
    
    # 조원 정보 조회 (조 정보 확인용)
    users_df = load_csv("users")
    
    for member_name in member_names:
        # 멤버의 조 정보 조회
        member_group = user.group  # 기본값은 인증자의 조
        if not users_df.empty:
            member_row = users_df[users_df["이름"] == member_name]
            if not member_row.empty:
                member_group = str(member_row.iloc[0].get("조", user.group))
        
        # 중복 체크 (같은 날짜 + 유형 + 이름 + 대기/승인)
        if not df.empty and "이름" in df.columns:
            existing = df[
                (df["이름"] == member_name) & 
                (df["날짜"] == date) & 
                (df["유형"] == activity_type) &
                (df["승인상태"].isin(["대기", "승인"]))
            ]
            if activity_type == "필수행사" and required_event and "필수행사명" in df.columns:
                existing = existing[existing["필수행사명"] == required_event]
            if not existing.empty:
                skipped.append(member_name)
                continue
        
        new_data = {
            "이름": member_name,
            "조": member_group,
            "날짜": date,
            "유형": activity_type,
            "내용": content,
            "사진": photo_path,
            "승인상태": "승인",  # 운영진 제출이므로 자동 승인
            "제출시간": now_str,
            "스태프": "Y" if staff_flag else ""
        }
        
        if activity_type == "필수행사" and required_event:
            new_data["필수행사명"] = required_event
        
        new_rows.append(new_data)
    
    if not new_rows:
        skip_msg = f"이미 인증된 조원: {', '.join(skipped)}" if skipped else "인증할 대상이 없습니다."
        return {"success": False, "message": skip_msg}
    
    # DataFrame에 추가
    new_df = pd.DataFrame(new_rows)
    df = pd.concat([df, new_df], ignore_index=True)
    save_csv("activity", df)
    
    # 필수행사 출석 자동 반영
    if activity_type == "필수행사" and required_event:
        for row_data in new_rows:
            _sync_required_event_attendance(
                user_name=row_data["이름"],
                event_name=required_event,
                status="출석"
            )
    
    # 스태프 가점 자동 적용 (일괄 인증은 자동 승인이므로 즉시 적용)
    if staff_flag:
        for row_data in new_rows:
            _apply_staff_bonus(
                user_name=row_data["이름"],
                user_group=row_data["조"],
                activity_date=date,
                approver_name=user.name
            )

    # 아카이브
    for row_data in new_rows:
        _archive_photo(
            user_name=row_data["이름"],
            user_group=row_data["조"],
            activity_type=activity_type,
            activity_date=date,
            submitted_at=now_str,
            local_photo_path=photo_path,
            required_event=required_event
        )
    
    registered = [r["이름"] for r in new_rows]
    msg = f"{len(registered)}명 인증 완료: {', '.join(registered)}"
    if skipped:
        msg += f" (이미 인증됨: {', '.join(skipped)})"
    
    return {"success": True, "message": msg, "registered": registered, "skipped": skipped}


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
        
        staff_val = str(row.get("스태프", "")) if "스태프" in df.columns else ""
        records.append({
            "id": int(idx),
            "type": row.get("유형", ""),
            "date": row.get("날짜", ""),
            "members": members,
            "place": place,
            "photo": row.get("사진", ""),
            "author": row.get("이름", ""),
            "is_staff": staff_val == "Y"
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
async def download_activities_excel(request: Request, activity_type: str = "", month: int = 0, week: int = 0, required_event: str = "", group: str = "", member: str = ""):
    """활동 엑셀 다운로드 (조장/운영진용)"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 다운로드 가능합니다."})
    
    df = load_csv("activity")
    if df.empty:
        return JSONResponse(status_code=404, content={"error": "데이터가 없습니다."})
    
    df = df.fillna('')
    
    # 관리자/super user는 전체, 조장은 자기 조
    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    elif group:
        df = df[df["조"] == group]
    
    # 승인된 것만
    df = df[df["승인상태"] == "승인"]
    
    if activity_type:
        df = df[df["유형"] == activity_type]
    
    if required_event and "필수행사명" in df.columns:
        df = df[df["필수행사명"].astype(str).str.contains(required_event, na=False)]
    
    if member:
        df = df[df["이름"] == member]
    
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
        return JSONResponse(status_code=404, content={"error": "해당 조건의 데이터가 없습니다."})
    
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
    if "필수행사명" in df.columns:
        export_df["행사명"] = df["필수행사명"]
    export_df["제출시간"] = df.get("제출시간", "")
    export_df["함께한 사람"] = df["내용"].apply(extract_members)
    export_df["장소"] = df["내용"].apply(extract_place)
    if "사진" in df.columns:
        # 파일명을 이름_제출시간 형식으로 표시
        def format_photo_name(row):
            photo = str(row.get("사진", ""))
            if not photo:
                return ""
            name = str(row.get("이름", "unknown")).replace(" ", "_")
            time_str = str(row.get("제출시간", "")).replace(":", "").replace(" ", "_").replace("-", "")
            ext = os.path.splitext(photo)[1] or ".jpg"
            return f"{name}_{time_str}{ext}"
        export_df["사진 파일명"] = df.apply(format_photo_name, axis=1)
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        export_df.to_excel(writer, index=False, sheet_name="활동기록")
    output.seek(0)
    
    from urllib.parse import quote
    scope = "전체" if (user.is_admin or user.name in SUPER_USERS) else user.group
    if group:
        scope = group
    period = f"{month}월" if month > 0 else "전체월"
    if week > 0:
        period += f"_{week}주차"
    type_label = required_event or activity_type or "전체"
    raw_filename = f"KUBA_활동기록_{scope}_{type_label}_{period}.xlsx"
    filename = quote(raw_filename)
    ascii_filename = f"KUBA_activity_{period}.xlsx"
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{filename}",
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        }
    )


# --- Font cache for screenshot rendering ---
_SCREENSHOT_FONTS = None

# HEIC support
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

def _get_screenshot_fonts():
    global _SCREENSHOT_FONTS
    if _SCREENSHOT_FONTS is not None:
        return _SCREENSHOT_FONTS
    from PIL import ImageFont
    try:
        _SCREENSHOT_FONTS = {
            "regular": ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 16, index=2),
            "bold": ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 16, index=2),
            "name": ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 18, index=2),
            "small": ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 13, index=2),
            "date": ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 12, index=2),
        }
    except:
        default = ImageFont.load_default()
        _SCREENSHOT_FONTS = {"regular": default, "bold": default, "name": default, "small": default, "date": default}
    return _SCREENSHOT_FONTS


def _render_activity_screenshot(row, df_columns) -> tuple:
    """활동 기록을 스크린샷 스타일 이미지로 렌더링.
    Returns (image_bytes, filename_stem) or (None, None) if no photo.
    """
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    import math
    
    photo_raw = str(row.get("사진", "")).strip()
    if not photo_raw:
        return None, None
    # 여러 장인 경우 첫 번째 사진만 사용
    photo_path = photo_raw.split(",")[0].strip()
    if not photo_path:
        return None, None
    full_path = os.path.join("/home/gksdm/kubaweb", photo_path)
    if not os.path.exists(full_path):
        return None, None
    
    name = str(row.get("이름", "unknown"))
    atype = str(row.get("유형", ""))
    req_event = str(row.get("필수행사명", "")) if "필수행사명" in df_columns else ""
    if req_event == "nan":
        req_event = ""
    grp = str(row.get("조", ""))
    date_str = str(row.get("날짜", ""))
    submitted_str = str(row.get("제출시간", ""))
    if submitted_str == "nan":
        submitted_str = ""
    content = str(row.get("내용", ""))
    if content == "nan":
        content = ""
    
    # Type badge label
    type_label = f"{atype} ({req_event})" if req_event else atype
    
    # Load cached fonts
    fonts = _get_screenshot_fonts()
    font_regular = fonts["regular"]
    font_bold = fonts["bold"]
    font_name = fonts["name"]
    font_small = fonts["small"]
    font_date = fonts["date"]
    
    # Load and resize activity photo
    try:
        photo_img = Image.open(full_path)
        photo_img = ImageOps.exif_transpose(photo_img)
        if photo_img.mode != 'RGB':
            photo_img = photo_img.convert('RGB')
    except:
        return None, None
    
    # Target width for the card
    card_width = 500
    padding = 20
    content_width = card_width - padding * 2
    
    # Resize photo to fit width
    pw, ph = photo_img.size
    photo_display_w = content_width
    photo_display_h = int(ph * photo_display_w / pw)
    if photo_display_h > 400:
        photo_display_h = 400
        photo_display_w = int(pw * photo_display_h / ph)
    photo_img = photo_img.resize((photo_display_w, photo_display_h), Image.LANCZOS)
    
    # Calculate card height
    header_h = 50  # type badge + name + date
    info_h = 25    # 활동일 / 제출시간 line
    label_h = 25   # "활동 인증" label
    photo_section_h = photo_display_h + 10
    bottom_pad = 20
    
    total_h = padding + header_h + info_h + label_h + photo_section_h + bottom_pad
    
    # Create card image
    card = Image.new('RGB', (card_width, total_h), '#FFFFFF')
    draw = ImageDraw.Draw(card)
    
    y = padding
    
    # --- Header line: [type badge]  name       date ---
    # Type badge background
    badge_text = type_label
    badge_bbox = draw.textbbox((0, 0), badge_text, font=font_small)
    badge_w = badge_bbox[2] - badge_bbox[0] + 16
    badge_h = badge_bbox[3] - badge_bbox[1] + 8
    
    # Badge colors by type
    if "밥조" in atype:
        badge_color = "#38A169"
    elif "주말" in atype:
        badge_color = "#3182CE"
    elif "필수" in atype:
        badge_color = "#E53E3E"
    elif "랭익" in atype:
        badge_color = "#DD6B20"
    elif "미션" in atype:
        badge_color = "#805AD5"
    else:
        badge_color = "#4A90D9"
    
    # Draw badge
    badge_x = padding
    badge_y = y + 2
    draw.rounded_rectangle(
        [(badge_x, badge_y), (badge_x + badge_w, badge_y + badge_h)],
        radius=10, fill=badge_color
    )
    draw.text((badge_x + 8, badge_y + 3), badge_text, fill="#FFFFFF", font=font_small)
    
    # Name (bold, next to badge)
    name_x = badge_x + badge_w + 12
    draw.text((name_x, y + 2), name, fill="#1A1A1A", font=font_name)
    
    # Submission date (right-aligned)
    if submitted_str:
        date_display = submitted_str
    else:
        date_display = date_str
    date_bbox = draw.textbbox((0, 0), date_display, font=font_date)
    date_w = date_bbox[2] - date_bbox[0]
    draw.text((card_width - padding - date_w, y + 5), date_display, fill="#888888", font=font_date)
    
    y += header_h
    
    # --- Separator line ---
    draw.line([(padding, y - 10), (card_width - padding, y - 10)], fill="#E0E0E0", width=1)
    
    # --- Activity date / submission time info ---
    if submitted_str and date_str:
        info_text = f"활동일: {date_str}  |  제출: {submitted_str}"
    elif date_str:
        info_text = f"활동일: {date_str}"
    else:
        info_text = ""
    
    if info_text:
        draw.text((padding, y), info_text, fill="#888888", font=font_date)
    y += info_h
    
    # --- "활동 인증" label ---
    draw.text((padding, y), "활동 인증", fill="#333333", font=font_regular)
    y += label_h
    
    # --- Photo ---
    photo_x = padding + (content_width - photo_display_w) // 2
    # Round corners on photo
    mask = Image.new('L', (photo_display_w, photo_display_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle(
        [(0, 0), (photo_display_w, photo_display_h)],
        radius=8, fill=255
    )
    card.paste(photo_img, (photo_x, y), mask)
    
    # --- Generate filename: 항상 활동날짜 기준 이름_YYMMDD ---
    if date_str:
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            file_stem = _safe_filename(f"{name}_{dt.strftime('%y%m%d')}")
        except:
            file_stem = _safe_filename(f"{name}_{date_str}")
    else:
        file_stem = _safe_filename(name)
    
    # Save to bytes (JPEG for smaller size and faster generation)
    buf = io.BytesIO()
    card.save(buf, format='JPEG', quality=85)
    buf.seek(0)
    
    return buf.getvalue(), file_stem


@router.get("/download/photos")
async def download_activities_photos(request: Request, activity_type: str = "", month: int = 0, week: int = 0, required_event: str = "", group: str = "", member: str = ""):
    """활동 스크린샷 스타일 ZIP 다운로드 (운영진용) - 인증 정보 + 사진 포함 이미지"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 다운로드 가능합니다."})
    
    df = load_csv("activity")
    if df.empty:
        return JSONResponse(status_code=404, content={"error": "데이터가 없습니다."})
    
    df = df.fillna('')
    
    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    elif group:
        df = df[df["조"] == group]
    
    df = df[df["승인상태"] == "승인"]
    
    if activity_type:
        df = df[df["유형"] == activity_type]
    
    if required_event and "필수행사명" in df.columns:
        df = df[df["필수행사명"].astype(str).str.contains(required_event, na=False)]
    
    if member:
        df = df[df["이름"] == member]
    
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
    
    # 스크린샷 스타일 이미지 생성
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        count = 0
        used_names = {}  # 중복 파일명 방지
        for _, row in df.iterrows():
            img_bytes, file_stem = _render_activity_screenshot(row, list(df.columns))
            if img_bytes is None:
                continue
            
            atype = str(row.get("유형", ""))
            req_event = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
            if req_event == "nan" or req_event == "":
                req_event = ""
            grp = _safe_filename(str(row.get("조", "")))
            
            # 폴더: 행사명/조/
            folder = _safe_filename(req_event) if req_event else _safe_filename(atype)
            
            # 밥조: 주차별 폴더 구분
            if atype == "밥조":
                import math
                try:
                    d = datetime.strptime(str(row.get("날짜", "")), "%Y-%m-%d")
                    week_num = math.ceil(d.day / 7)
                    folder = _safe_filename(f"밥조_{d.month}월_{week_num}주차")
                except:
                    folder = _safe_filename("밥조_기타")
            
            # 중복 방지
            base_path = f"{folder}/{grp}/{file_stem}"
            if base_path in used_names:
                used_names[base_path] += 1
                zip_path = f"{base_path}_{used_names[base_path]}.jpg"
            else:
                used_names[base_path] = 0
                zip_path = f"{base_path}.jpg"
            
            zf.writestr(zip_path, img_bytes)
            count += 1
    
    if count == 0:
        return JSONResponse(status_code=404, content={"error": "다운로드할 사진이 없습니다."})
    
    output.seek(0)
    from urllib.parse import quote
    scope = "전체" if (user.is_admin or user.name in SUPER_USERS) else user.group
    if group:
        scope = group
    type_label = required_event or activity_type or "전체"
    raw_filename = _safe_filename(f"KUBA_사진_{scope}_{type_label}_{month or '전체월'}") + ".zip"
    filename = quote(raw_filename)
    ascii_filename = f"KUBA_photos_{month or 'all'}.zip"
    
    return StreamingResponse(
        output,
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{filename}",
            "Content-Type": "application/zip"
        }
    )


@router.get("/download/photos-raw")
async def download_activities_photos_raw(request: Request, activity_type: str = "", month: int = 0, week: int = 0, required_event: str = "", group: str = "", member: str = ""):
    """원본 사진 ZIP 다운로드 (운영진용) - 조원이 올린 원본 이미지 파일"""
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 다운로드 가능합니다."})

    df = load_csv("activity")
    if df.empty:
        return JSONResponse(status_code=404, content={"error": "데이터가 없습니다."})

    df = df.fillna('')

    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    elif group:
        df = df[df["조"] == group]

    df = df[df["승인상태"] == "승인"]

    if activity_type:
        df = df[df["유형"] == activity_type]

    if required_event and "필수행사명" in df.columns:
        df = df[df["필수행사명"].astype(str).str.contains(required_event, na=False)]

    if member:
        df = df[df["이름"] == member]

    if month > 0:
        month_str = f"2026-{month:02d}"
        df = df[df["날짜"].astype(str).str.startswith(month_str)]

    if week > 0 and month > 0:
        import math
        def get_week_raw(date_str):
            try:
                d = datetime.strptime(str(date_str), "%Y-%m-%d")
                return math.ceil(d.day / 7)
            except:
                return 0
        df = df[df["날짜"].apply(get_week_raw) == week]

    UPLOAD_BASE = Path("/home/gksdm/kubaweb")

    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        count = 0
        used_names = {}
        for _, row in df.iterrows():
            photo_raw = str(row.get("사진", "")).strip()
            if not photo_raw:
                continue
            # 여러 장인 경우 첫 번째 사진만 사용
            photo_path = photo_raw.split(",")[0].strip()
            if not photo_path:
                continue

            full_path = UPLOAD_BASE / photo_path
            if not full_path.is_file():
                continue

            name = _safe_filename(str(row.get("이름", "unknown")))
            atype = str(row.get("유형", ""))
            grp = _safe_filename(str(row.get("조", "")))
            date_str = str(row.get("날짜", ""))
            req_event = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
            if req_event == "nan" or req_event == "":
                req_event = ""

            folder = _safe_filename(req_event) if req_event else _safe_filename(atype)

            if atype == "밥조":
                import math
                try:
                    d = datetime.strptime(date_str, "%Y-%m-%d")
                    week_num = math.ceil(d.day / 7)
                    folder = _safe_filename(f"밥조_{d.month}월_{week_num}주차")
                except:
                    folder = _safe_filename("밥조_기타")

            # 파일명: 항상 활동날짜 기준 이름_YYMMDD.확장자
            ext = full_path.suffix or ".jpg"
            if date_str:
                try:
                    dt = datetime.strptime(date_str, "%Y-%m-%d")
                    stem = _safe_filename(f"{name}_{dt.strftime('%y%m%d')}")
                except:
                    stem = _safe_filename(f"{name}_{date_str}")
            else:
                stem = _safe_filename(name)

            base_path = f"{folder}/{grp}/{stem}"
            if base_path in used_names:
                used_names[base_path] += 1
                zip_path = f"{base_path}_{used_names[base_path]}{ext}"
            else:
                used_names[base_path] = 0
                zip_path = f"{base_path}{ext}"

            zf.write(full_path, zip_path)
            count += 1

    if count == 0:
        return JSONResponse(status_code=404, content={"error": "다운로드할 원본 사진이 없습니다."})

    output.seek(0)
    from urllib.parse import quote
    scope = "전체" if (user.is_admin or user.name in SUPER_USERS) else user.group
    if group:
        scope = group
    type_label = required_event or activity_type or "전체"
    raw_filename = _safe_filename(f"KUBA_원본사진_{scope}_{type_label}_{month or '전체월'}") + ".zip"
    filename = quote(raw_filename)
    ascii_filename = f"KUBA_raw_photos_{month or 'all'}.zip"

    return StreamingResponse(
        output,
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{filename}",
            "Content-Type": "application/zip"
        }
    )


@router.get("/download/report")
async def download_activity_report(request: Request, month: int = 0):
    """활동 종합 보고서 Excel - 행사별 시트 자동 생성
    
    각 시트: 행사명 (밥조, 조원OT, 전체 OT, ...)
    열: 이름, 조, 날짜, 제출시간, 사진파일명
    """
    user = get_current_user(request)
    if not user or not _is_manager(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 다운로드 가능합니다."})
    
    df = load_csv("activity")
    if df.empty:
        return JSONResponse(status_code=404, content={"error": "데이터가 없습니다."})
    
    df = df.fillna('')
    
    if not user.is_admin and user.name not in SUPER_USERS:
        df = df[df["조"] == user.group]
    
    df = df[df["승인상태"] == "승인"]
    
    if month > 0:
        month_str = f"2026-{month:02d}"
        df = df[df["날짜"].astype(str).str.startswith(month_str)]
    
    if df.empty:
        return JSONResponse(status_code=404, content={"error": "해당 조건의 데이터가 없습니다."})
    
    # 행사별로 그룹핑
    def get_event_name(row):
        req = str(row.get("필수행사명", "")) if "필수행사명" in df.columns else ""
        if req and req != "nan":
            return req
        return str(row.get("유형", "기타"))
    
    df["_event"] = df.apply(get_event_name, axis=1)
    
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
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        # 전체 요약 시트
        summary_rows = []
        for event_name in sorted(df["_event"].unique()):
            edf = df[df["_event"] == event_name]
            for grp in sorted(edf["조"].unique()):
                gdf = edf[edf["조"] == grp]
                summary_rows.append({
                    "행사명": event_name,
                    "조": grp,
                    "인원": len(gdf),
                    "제출자": ", ".join(sorted(gdf["이름"].unique()))
                })
        pd.DataFrame(summary_rows).to_excel(writer, index=False, sheet_name="요약")
        
        # 행사별 시트
        for event_name in sorted(df["_event"].unique()):
            edf = df[df["_event"] == event_name].sort_values(["조", "이름"])
            sheet_df = pd.DataFrame()
            sheet_df["이름"] = edf["이름"]
            sheet_df["조"] = edf["조"]
            sheet_df["날짜"] = edf["날짜"]
            sheet_df["제출시간"] = edf.get("제출시간", "")
            sheet_df["함께한 사람"] = edf["내용"].apply(extract_members)
            sheet_df["장소"] = edf["내용"].apply(extract_place)
            if "사진" in edf.columns:
                def fmt_photo(row):
                    photo = str(row.get("사진", ""))
                    if not photo: return ""
                    nm = str(row.get("이름", "")).replace(" ", "_")
                    ts = str(row.get("제출시간", "")).replace(":", "").replace(" ", "_").replace("-", "")
                    return f"{nm}_{ts}{os.path.splitext(photo)[1] or '.jpg'}"
                sheet_df["사진파일명"] = edf.apply(fmt_photo, axis=1)
            
            # 시트 이름 최대 31자, 특수문자 제거
            safe_sheet = event_name[:31].replace("/", "_").replace("\\", "_").replace("*", "_").replace("?", "_").replace("[", "(").replace("]", ")")
            sheet_df.to_excel(writer, index=False, sheet_name=safe_sheet)
    
    output.seek(0)
    
    from urllib.parse import quote
    scope = "전체" if (user.is_admin or user.name in SUPER_USERS) else user.group
    period = f"{month}월" if month > 0 else "전체"
    raw_filename = f"KUBA_활동보고서_{scope}_{period}.xlsx"
    filename = quote(raw_filename)
    ascii_filename = f"KUBA_report_{period}.xlsx"
    
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{filename}",
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        }
    )
