"""
활동추천 API
- 활동 설명 및 장소 추천 데이터 제공
- 카테고리별 필터링
- 운영진 수정 기능
"""
import json
import os
import shutil
import threading
import copy
from pathlib import Path
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse, Response
from app.auth.dependencies import get_current_user, User
from app.config import BASE_DIR, DATA_DIR

router = APIRouter(prefix="/api/activity-recommend", tags=["activity-recommend"])

PLACES_FILE = DATA_DIR / "activity_places.json"
BUNDLED_PLACES_FILE = BASE_DIR / "app" / "data" / "activity_places.json"
_DATA_CACHE = {"mtime_ns": -1, "data": None, "json_bytes": None}
_DATA_CACHE_LOCK = threading.RLock()


def ensure_data_file():
    """운영 데이터가 유실된 경우 번들 원본을 자동 복구한다."""
    if not PLACES_FILE.exists() and BUNDLED_PLACES_FILE.exists():
        PLACES_FILE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BUNDLED_PLACES_FILE, PLACES_FILE)


def load_data():
    """활동추천 JSON 데이터를 mtime 기준으로 프로세스 메모리에 캐시한다."""
    ensure_data_file()
    if not PLACES_FILE.exists():
        return {"activities": {}, "places": [], "filters": {}}

    mtime_ns = PLACES_FILE.stat().st_mtime_ns
    if _DATA_CACHE["data"] is not None and _DATA_CACHE["mtime_ns"] == mtime_ns:
        return _DATA_CACHE["data"]

    with _DATA_CACHE_LOCK:
        mtime_ns = PLACES_FILE.stat().st_mtime_ns
        if _DATA_CACHE["data"] is not None and _DATA_CACHE["mtime_ns"] == mtime_ns:
            return _DATA_CACHE["data"]
        with open(PLACES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        _DATA_CACHE.update({
            "mtime_ns": mtime_ns,
            "data": data,
            "json_bytes": json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8'),
        })
        return data


def serialized_data() -> bytes:
    load_data()
    return _DATA_CACHE["json_bytes"] or b'{"activities":{},"places":[],"filters":{}}'


def save_data(data):
    """활동추천 JSON 데이터를 백업 후 원자적으로 저장한다."""
    PLACES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _DATA_CACHE_LOCK:
        if PLACES_FILE.exists():
            bak = PLACES_FILE.with_suffix('.json.bak')
            shutil.copy2(PLACES_FILE, bak)
        tmp = PLACES_FILE.with_suffix(f'.json.{os.getpid()}.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, PLACES_FILE)
        json_bytes = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        _DATA_CACHE.update({
            "mtime_ns": PLACES_FILE.stat().st_mtime_ns,
            "data": data,
            "json_bytes": json_bytes,
        })


def is_staff(user: User) -> bool:
    """운영진 여부 (회장/조장/부장)"""
    if not user:
        return False
    return user.is_leader or user.is_deputy


@router.get("/data")
async def get_activity_data(request: Request):
    """전체 활동추천 데이터 반환"""
    get_current_user(request)  # 인증 확인
    return Response(
        content=serialized_data(),
        media_type="application/json",
        headers={"Cache-Control": "public, max-age=300, stale-while-revalidate=3600"},
    )


@router.post("/update-activity")
async def update_activity(request: Request, user: User = Depends(get_current_user)):
    """활동 소개 수정 (운영진만)"""
    if not user or not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 수정 가능합니다"})
    
    try:
        body = await request.json()
        activity_name = body.get("name", "")
        updates = body.get("updates", {})
        
        if not activity_name:
            return JSONResponse(status_code=400, content={"error": "활동명이 필요합니다"})
        
        data = copy.deepcopy(load_data())
        
        if activity_name not in data.get("activities", {}):
            return JSONResponse(status_code=404, content={"error": "해당 활동을 찾을 수 없습니다"})
        
        activity = data["activities"][activity_name]
        
        # 허용된 필드만 업데이트
        allowed_fields = [
            "description", "description_en",
            "frequency", "frequency_en",
            "tips", "tips_en",
            "title_en", "visible"
        ]
        
        for key, value in updates.items():
            if key in allowed_fields:
                activity[key] = value
        
        save_data(data)
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/update-place")
async def update_place(request: Request, user: User = Depends(get_current_user)):
    """장소 정보 수정 (운영진만)"""
    if not user or not is_staff(user):
        return JSONResponse(status_code=403, content={"error": "운영진만 수정 가능합니다"})
    
    try:
        body = await request.json()
        place_name = body.get("name", "")
        updates = body.get("updates", {})
        
        if not place_name:
            return JSONResponse(status_code=400, content={"error": "장소명이 필요합니다"})
        
        data = copy.deepcopy(load_data())
        places = data.get("places", [])
        
        target = None
        for p in places:
            if p.get("name") == place_name:
                target = p
                break
        
        if not target:
            return JSONResponse(status_code=404, content={"error": "해당 장소를 찾을 수 없습니다"})
        
        # 허용된 필드만 업데이트
        allowed_fields = [
            "name", "name_en", "description", "description_en",
            "menu_recommendations", "menu_recommendations_en",
            "price_range", "budget_category",
            "capacity", "address",
            "opening_hours", "phone", "rating"
        ]
        
        for key, value in updates.items():
            if key in allowed_fields:
                target[key] = value
        
        save_data(data)
        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/add-place")
async def add_place(request: Request, user: User = Depends(get_current_user)):
    """장소 추가 (모든 사용자 가능)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})

    try:
        body = await request.json()
        name = (body.get("name") or "").strip()
        category = body.get("category", "")
        address = (body.get("address") or "").strip()
        food_type = (body.get("food_type") or "").strip()
        description = (body.get("description") or "").strip()
        budget = body.get("budget", 0)
        phone = (body.get("phone") or "").strip()
        menu_recommendations = body.get("menu_recommendations", [])

        if not name:
            return JSONResponse(status_code=400, content={"error": "장소명을 입력해주세요"})
        if not category:
            return JSONResponse(status_code=400, content={"error": "카테고리를 선택해주세요"})

        data = copy.deepcopy(load_data())
        places = data.get("places", [])

        # 중복 체크
        for p in places:
            if p.get("name") == name:
                return JSONResponse(status_code=400, content={"error": "이미 등록된 장소입니다"})

        # 새 ID 생성
        max_id = 0
        for p in places:
            pid = p.get("id", 0)
            if isinstance(pid, int) and pid > max_id:
                max_id = pid
            elif isinstance(pid, str) and pid.isdigit() and int(pid) > max_id:
                max_id = int(pid)
        new_id = max_id + 1

        # 예산 표시 문자열
        budget_val = int(budget) if budget else 0
        if budget_val > 0:
            budget_display = f"{budget_val // 10000}만원대" if budget_val >= 10000 else f"{budget_val:,}원"
            budget_display_en = f"~{budget_val // 1000}K KRW" if budget_val >= 1000 else f"{budget_val} KRW"
        else:
            budget_display = "정보없음"
            budget_display_en = "N/A"

        new_place = {
            "id": new_id,
            "name": name,
            "category": [category] if isinstance(category, str) else category,
            "food_type": food_type or "기타",
            "sub_type": food_type or "기타",
            "address": address or "주소 미입력",
            "description": description,
            "budget": budget_val,
            "budget_display": budget_display,
            "budget_display_en": budget_display_en,
            "phone": phone,
            "menu_recommendations": menu_recommendations if isinstance(menu_recommendations, list) else [],
            "tags": [food_type] if food_type else [],
            "tags_en": [],
            "photos": [],
            "added_by": user.name,
            "capacity": "",
            "lat": None,
            "lng": None
        }

        places.append(new_place)
        data["places"] = places
        save_data(data)

        return {"success": True, "place": new_place}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/delete-place")
async def delete_place(request: Request, user: User = Depends(get_current_user)):
    """장소 삭제 (운영진 또는 등록자만)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})

    try:
        body = await request.json()
        place_id = body.get("id")
        if place_id is None:
            return JSONResponse(status_code=400, content={"error": "장소 ID가 필요합니다"})

        data = copy.deepcopy(load_data())
        places = data.get("places", [])

        target = None
        for p in places:
            if str(p.get("id")) == str(place_id):
                target = p
                break

        if not target:
            return JSONResponse(status_code=404, content={"error": "해당 장소를 찾을 수 없습니다"})

        # 운영진이거나 본인이 추가한 장소만 삭제 가능
        if not is_staff(user) and target.get("added_by") != user.name:
            return JSONResponse(status_code=403, content={"error": "삭제 권한이 없습니다"})

        places.remove(target)
        data["places"] = places
        save_data(data)

        return {"success": True}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
