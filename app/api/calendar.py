"""
캘린더 API
"""
import json
import time
import pandas as pd
from datetime import datetime, timedelta
from calendar import monthcalendar, setfirstweekday, SUNDAY
from pathlib import Path
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse

from app.database import load_csv
from app.auth.dependencies import get_current_user, User
from app.config import HOLIDAYS, OFFICIAL_EVENTS, PERIOD_EVENTS, SCHOOL_EVENTS

router = APIRouter(prefix="/api/calendar", tags=["calendar"])

# 일요일을 주의 첫 날로 설정
setfirstweekday(SUNDAY)

# ===== 트래픽 최적화: 인메모리 캐시 =====
# 1000명이 동시에 같은 달 캘린더를 요청하면 CSV 파싱이 반복됨
# 캐시로 동일 요청을 30초간 재사용하여 서버 부하 대폭 감소
_calendar_cache = {}  # key: "year-month-username" -> {"data": ..., "time": ...}
_stats_cache = {}     # key: "year-month-username" -> {"data": ..., "time": ...}
_day_cache = {}       # key: "date-username" -> {"data": ..., "time": ...}
CACHE_TTL = 30        # 캐시 유효시간 (초) - 너무 길면 실시간 반영 안됨

def _get_cached(cache_dict, key):
    """캐시에서 유효한 데이터 반환, 만료 시 None"""
    entry = cache_dict.get(key)
    if entry and (time.time() - entry["time"]) < CACHE_TTL:
        return entry["data"]
    return None

def _set_cache(cache_dict, key, data):
    """캐시에 데이터 저장"""
    cache_dict[key] = {"data": data, "time": time.time()}
    # 캐시 크기 제한 (메모리 보호: 최대 500개 엔트리)
    if len(cache_dict) > 500:
        oldest_key = min(cache_dict, key=lambda k: cache_dict[k]["time"])
        del cache_dict[oldest_key]

# KUBA 일정 JSON 파일 경로
KUBA_SCHEDULE_FILE = Path("/home/gksdm/kubaweb/data/kuba_schedules.json")


def load_kuba_schedules() -> list:
    """JSON에서 KUBA 공식 일정 로드 (캘린더용 변환)"""
    if not KUBA_SCHEDULE_FILE.exists():
        return OFFICIAL_EVENTS  # fallback
    try:
        with open(KUBA_SCHEDULE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        events = []
        for s in raw:
            event = {
                "name": s.get("name", ""),
                "name_en": s.get("name_en", s.get("name", "")),
                "date": s.get("start_date", ""),
                "type": s.get("event_type", "kuba"),
                "color": "#8B2635" if s.get("event_type") == "kuba" else "#333333",
                "required": s.get("badge") == "required",
            }
            if event["date"]:
                events.append(event)
        return events
    except Exception:
        return OFFICIAL_EVENTS  # fallback


def get_period_info(date_str):
    """해당 날짜가 기간 일정에 포함되는지 확인 - 여러 기간 반환"""
    periods = []
    for period in PERIOD_EVENTS:
        if period["start"] <= date_str <= period["end"]:
            # 시작일, 중간, 종료일 여부 확인
            position = "middle"
            if date_str == period["start"]:
                position = "start"
            elif date_str == period["end"]:
                position = "end"
            
            period_info = {
                "name": period["name"],
                "name_en": period.get("name_en", period["name"]),
                "type": period["type"],
                "color": period["color"],
                "position": position,
                "start": period["start"],
                "end": period["end"],
                "desc_en": period.get("desc_en", ""),
            }
            
            # 시간 정보 추가
            if "start_time" in period:
                period_info["start_time"] = period["start_time"]
            if "end_time" in period:
                period_info["end_time"] = period["end_time"]
            
            periods.append(period_info)
    
    return periods if periods else None


def get_school_event(date_str):
    """학교 공식 일정 확인"""
    for event in SCHOOL_EVENTS:
        if event["date"] == date_str:
            return {
                "name": event["name"],
                "name_en": event.get("name_en", event["name"]),
                "type": event["type"],
                "color": event["color"]
            }
    return None


def get_calendar_data(year: int, month: int, user_name: str, user_group: str = ""):
    """캘린더 데이터를 생성합니다."""
    df_act = load_csv("activity")
    df_sch = load_csv("schedule")
    
    # 승인된 활동만
    if '승인상태' not in df_act.columns:
        df_act['승인상태'] = '대기'
    
    user_acts = df_act[(df_act["이름"] == user_name) & (df_act["승인상태"] == "승인")]
    
    # 조별 공지 일정 맵 생성
    notice_map = {}
    if user_group:
        df_notices = load_csv("group_notices")
        if not df_notices.empty and "조" in df_notices.columns:
            group_notices = df_notices[df_notices["조"] == user_group]
            for _, row in group_notices.iterrows():
                event_date = str(row.get("일정일", ""))
                if not event_date or event_date == "nan" or not event_date.strip():
                    continue
                if event_date not in notice_map:
                    notice_map[event_date] = []
                notice_map[event_date].append({
                    "id": str(row.get("id", "")),
                    "title": str(row.get("제목", "")),
                    "content": str(row.get("내용", "")),
                    "notice_type": "group",
                    "group": str(row.get("조", "")),
                    "event_time": str(row.get("일정시간", "")) if str(row.get("일정시간", "")) != "nan" else "",
                    "event_end_time": str(row.get("종료시간", "")) if str(row.get("종료시간", "")) != "nan" else "",
                    "event_place": str(row.get("장소", "")) if str(row.get("장소", "")) != "nan" else "",
                })
    
    # 활동 맵 생성
    activity_map = {}
    for _, row in user_acts.iterrows():
        d = str(row['날짜'])
        if d not in activity_map:
            activity_map[d] = []
        activity_map[d].append({
            "type": row['유형'],
            "content": row.get('내용', ''),
            "members": row.get('멤버', ''),
            "place": row.get('장소', '')
        })
    
    # 일정 맵 생성 (CSV 데이터) - 공식 일정과 중복 제거
    schedule_map = {}
    kuba_events = load_kuba_schedules()
    official_dates = {e["date"] for e in kuba_events}
    official_names_norm = set()
    for e in kuba_events:
        official_names_norm.add(e["name"].replace(" ", "").lower())
    
    for _, row in df_sch.iterrows():
        start = str(row.get('시작일', ''))
        name = str(row.get('일정명', ''))
        # 유효한 일정만 추가 (이름이 있는 경우만)
        if start and name and name.strip() and name != 'nan':
            # 공식 일정과 중복 체크
            name_norm = name.replace(" ", "").replace("(", "").replace(")", "").split("(")[0].strip().lower()
            if start in official_dates and any(name_norm.startswith(on) or on.startswith(name_norm) for on in official_names_norm):
                continue  # 공식 일정과 중복이므로 건너뛰기
            schedule_map[start] = {
                "name": name,
                "type": "custom"
            }
    
    # 공식 KUBA 일정 추가
    for event in kuba_events:
        schedule_map[event["date"]] = {
            "name": event["name"],
            "name_en": event.get("name_en", event["name"]),
            "type": event["type"],
            "color": "#8B2635"  # KUBA 레드
        }
    
    # 캘린더 그리드 생성
    cal = monthcalendar(year, month)
    weeks = []
    
    for week in cal:
        week_data = []
        for day in week:
            if day == 0:
                week_data.append(None)
            else:
                date_str = f"{year}-{month:02d}-{day:02d}"
                mm_dd = f"{month:02d}-{day:02d}"
                
                # 공휴일 정보
                holiday_info = HOLIDAYS.get(mm_dd)
                
                # 기간 일정 정보
                period_info = get_period_info(date_str)
                
                # 학교 일정 정보
                school_event = get_school_event(date_str)
                
                # 일정 목록 (여러 일정 가능)
                schedules = []
                if schedule_map.get(date_str):
                    schedules.append(schedule_map[date_str])
                if school_event:
                    schedules.append(school_event)
                
                day_data = {
                    "day": day,
                    "date": date_str,
                    "is_today": date_str == datetime.now().strftime("%Y-%m-%d"),
                    "holiday": holiday_info,
                    "period": period_info,
                    "activities": activity_map.get(date_str, []),
                    "schedules": schedules,
                    "schedule": schedules[0]["name"] if schedules else None,  # 하위 호환
                    "notices": notice_map.get(date_str, []),
                }
                week_data.append(day_data)
        weeks.append(week_data)
    
    return weeks


@router.get("/day/{date}")
async def get_day_detail(date: str, request: Request):
    """특정 날짜의 상세 정보"""
    user = get_current_user(request)
    user_name = user.name if user else ""
    
    df_act = load_csv("activity")
    df_sch = load_csv("schedule")
    
    # 승인된 활동
    if '승인상태' not in df_act.columns:
        df_act['승인상태'] = '대기'
    
    user_acts = df_act[(df_act["이름"] == user_name) & (df_act["승인상태"] == "승인") & (df_act["날짜"].astype(str) == date)]
    
    activities = []
    for _, row in user_acts.iterrows():
        activities.append({
            "type": row['유형'],
            "content": row.get('내용', ''),
            "members": row.get('멤버', ''),
            "place": row.get('장소', ''),
            "photo": row.get('사진', '')
        })
    
    # 일정 정보
    schedules = []
    
    # CSV 일정 - 유효한 이름만 (OFFICIAL_EVENTS와 중복 제거)
    kuba_events = load_kuba_schedules()
    official_dates = {e["date"] for e in kuba_events}
    official_names_norm = set()
    for e in kuba_events:
        official_names_norm.add(e["name"].replace(" ", "").lower())
    
    for _, row in df_sch.iterrows():
        start = str(row.get('시작일', ''))
        name = str(row.get('일정명', ''))
        if start == date and name and name.strip() and name != 'nan':
            # 공식 일정과 중복 체크 (이름 유사성 + 날짜 일치)
            name_norm = name.replace(" ", "").replace("(", "").replace(")", "").split("(")[0].strip().lower()
            if start in official_dates and any(name_norm.startswith(on) or on.startswith(name_norm) for on in official_names_norm):
                continue  # 공식 일정과 중복이므로 건너뛰기
            schedules.append({
                "name": name,
                "type": "custom",
                "color": "#0D6EFD"
            })
    
    # KUBA 공식 일정
    for event in kuba_events:
        if event["date"] == date:
            schedules.append({
                "name": event["name"],
                "name_en": event.get("name_en", event["name"]),
                "type": event["type"],
                "color": "#8B2635",
                "required": event.get("required", False)
            })
    
    # 학교 공식 일정
    school_event = get_school_event(date)
    if school_event:
        schedules.append(school_event)
    
    # 기간 일정
    period = get_period_info(date)
    
    # 공휴일
    mm_dd = date[5:]  # "MM-DD"
    holiday = HOLIDAYS.get(mm_dd)
    
    # 조별 공지 일정
    notices = []
    if user and user.group:
        df_notices = load_csv("group_notices")
        if not df_notices.empty and "조" in df_notices.columns:
            group_notices = df_notices[
                (df_notices["조"] == user.group) &
                (df_notices["일정일"].astype(str) == date)
            ]
            for _, row in group_notices.iterrows():
                notices.append({
                    "id": str(row.get("id", "")),
                    "title": str(row.get("제목", "")),
                    "content": str(row.get("내용", "")),
                    "notice_type": "group",
                    "group": str(row.get("조", "")),
                    "author": str(row.get("작성자", "")),
                    "event_time": str(row.get("일정시간", "")) if pd.notna(row.get("일정시간")) else "",
                    "event_end_time": str(row.get("종료시간", "")) if pd.notna(row.get("종료시간")) else "",
                    "event_place": str(row.get("장소", "")) if pd.notna(row.get("장소")) else "",
                })
    
    return {
        "date": date,
        "activities": activities,
        "schedules": schedules,
        "period": period,
        "holiday": holiday,
        "notices": notices,
    }


@router.get("/{year}/{month}")
async def get_month(year: int, month: int, request: Request):
    """특정 월의 캘린더 데이터 (인메모리 캐시 적용)"""
    user = get_current_user(request)
    user_name = user.name if user else ""
    user_group = user.group if user else ""
    
    cache_key = f"{year}-{month}-{user_name}-{user_group}"
    cached = _get_cached(_calendar_cache, cache_key)
    if cached:
        return cached
    
    weeks = get_calendar_data(year, month, user_name, user_group)
    result = {
        "year": year,
        "month": month,
        "weeks": weeks
    }
    _set_cache(_calendar_cache, cache_key, result)
    return result


@router.get("/stats/{year}/{month}")
async def get_stats(year: int, month: int, request: Request):
    """월별 통계 (인메모리 캐시 적용)"""
    user = get_current_user(request)
    if not user:
        return {"error": "로그인 필요"}
    
    cache_key = f"stats-{year}-{month}-{user.name}"
    cached = _get_cached(_stats_cache, cache_key)
    if cached:
        return cached
    
    df_act = load_csv("activity")
    if '승인상태' not in df_act.columns:
        df_act['승인상태'] = '대기'
    
    month_str = f"{year}-{month:02d}"
    user_acts = df_act[
        (df_act["이름"] == user.name) & 
        (df_act["승인상태"] == "승인") &
        (df_act["날짜"].astype(str).str.startswith(month_str))
    ]
    
    result = {
        "bobjo": len(user_acts[user_acts["유형"] == "밥조"]),
        "mission": len(user_acts[user_acts["유형"] == "미션"]),
        "langex": len(user_acts[user_acts["유형"] == "랭익"]),
        "weekend": len(user_acts[user_acts["유형"] == "주말 조모임"])
    }
    _set_cache(_stats_cache, cache_key, result)
    return result
