"""
프로필 API
프로필 사진 관리
"""
import os
from datetime import datetime
from io import BytesIO
from fastapi import APIRouter, Request, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from app.auth.dependencies import get_current_user

router = APIRouter(prefix="/api/profile", tags=["profile"])

UPLOAD_DIR = "/home/gksdm/kubaweb/uploads/profile"
MAX_SIZE = (400, 400)  # 최대 400x400px
MAX_FILE_SIZE = 500 * 1024  # 500KB


def compress_image(image_bytes, ext):
    """이미지 압축 및 리사이즈"""
    if not PIL_AVAILABLE:
        return image_bytes
    
    try:
        img = Image.open(BytesIO(image_bytes))
        
        # RGBA -> RGB 변환 (JPEG용)
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        
        # 리사이즈 (비율 유지)
        img.thumbnail(MAX_SIZE, Image.Resampling.LANCZOS)
        
        # 압축
        output = BytesIO()
        img.save(output, format='JPEG', quality=85, optimize=True)
        return output.getvalue()
    except Exception as e:
        print(f"Image compression error: {e}")
        return image_bytes


@router.get("/photo")
async def get_profile_photo(request: Request):
    """프로필 사진 조회"""
    user = get_current_user(request)
    if not user:
        return {"photo": None}
    
    # 사용자별 프로필 사진 찾기
    photo_path = None
    if os.path.exists(UPLOAD_DIR):
        for ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
            file_path = os.path.join(UPLOAD_DIR, f"{user.name}.{ext}")
            if os.path.exists(file_path):
                photo_path = f"uploads/profile/{user.name}.{ext}"
                break
    
    return {"photo": photo_path}


@router.post("/photo")
async def upload_profile_photo(
    request: Request,
    photo: UploadFile = File(...)
):
    """프로필 사진 업로드"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    
    # 확장자 확인
    if not photo.filename:
        raise HTTPException(status_code=400, detail="파일이 없습니다")
    
    ext = photo.filename.split('.')[-1].lower()
    if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
        raise HTTPException(status_code=400, detail="지원하지 않는 파일 형식입니다")
    
    # 기존 사진 삭제
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    for old_ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
        old_path = os.path.join(UPLOAD_DIR, f"{user.name}.{old_ext}")
        if os.path.exists(old_path):
            os.remove(old_path)
    
    # 새 사진 저장 (압축)
    content_bytes = await photo.read()
    
    # 이미지 압축
    if PIL_AVAILABLE:
        content_bytes = compress_image(content_bytes, ext)
        ext = 'jpg'  # 항상 jpg로 저장
    
    file_path = os.path.join(UPLOAD_DIR, f"{user.name}.{ext}")
    
    with open(file_path, "wb") as f:
        f.write(content_bytes)
    
    return {"success": True, "photo": f"uploads/profile/{user.name}.{ext}"}


@router.get("/attendance")
async def get_attendance_history(request: Request):
    """출석 현황 조회"""
    user = get_current_user(request)
    if not user:
        return {"attended_count": 0, "absent_count": 0, "attended": [], "absent": []}
    
    # 출석 데이터 로드
    from app.database import load_csv
    import math
    df = load_csv("attendance")
    
    if df.empty:
        return {"attended_count": 0, "absent_count": 0, "attended": [], "absent": []}
    
    # 사용자 출석 기록 필터링
    user_attendance = df[df["이름"] == user.name]
    
    attended = []
    absent = []
    for _, row in user_attendance.iterrows():
        raw_date = row.get("날짜", "")
        date = str(raw_date) if raw_date is not None and not (isinstance(raw_date, float) and math.isnan(raw_date)) else ""
        if date == "nan":
            date = ""
        event_name = str(row.get("일정명", ""))
        status = str(row.get("상태", ""))
        
        # 날짜 형식 변환 (YYYY-MM-DD -> MM.DD)
        if len(date) >= 10:
            date_display = date[5:7] + "." + date[8:10]
        elif date:
            date_display = date
        else:
            date_display = "-"
        
        item = {
            "date": date_display,
            "name": event_name,
            "status": status
        }
        
        if status in ["출석", "참석", "O", "정상", "제출"]:
            attended.append(item)
        else:
            absent.append(item)
    
    return {
        "attended_count": len(attended),
        "absent_count": len(absent),
        "attended": attended,
        "absent": absent
    }
