"""
Analytics API - 탭 체류 시간 추적 및 데이터 관리
유한음 전용 데이터 관리 기능
- 횟수보다 체류 시간(초)을 중심으로 데이터 수집
- 비동기 배치 쓰기로 1000명 동시 접속 대비
"""
import json
import os
import threading
import time
import tempfile
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.auth.dependencies import get_current_user, require_login

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

DATA_DIR = "/home/gksdm/kubaweb_fastapi/data"
ANALYTICS_FILE = os.path.join(DATA_DIR, "tab_analytics.json")

ADMIN_NAME = "유한음"

# 분석에서 제외할 테스트/관리자 계정
ANALYTICS_EXCLUDED = {"유한음", "john", "테스트"}

# ── 인메모리 캐시 + 배치 쓰기 ──
_analytics_cache = {"data": None, "mtime": 0, "dirty": False}
_analytics_lock = threading.Lock()
_flush_timer = None
FLUSH_INTERVAL = 5  # 5초마다 디스크에 쓰기


def _load_analytics_cached() -> dict:
    """mtime 기반 캐시된 analytics 로드."""
    try:
        current_mtime = os.path.getmtime(ANALYTICS_FILE) if os.path.exists(ANALYTICS_FILE) else 0
    except OSError:
        current_mtime = 0
    
    if _analytics_cache["data"] is not None and _analytics_cache["mtime"] == current_mtime:
        return _analytics_cache["data"]
    
    if os.path.exists(ANALYTICS_FILE):
        try:
            with open(ANALYTICS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            _analytics_cache["data"] = data
            _analytics_cache["mtime"] = current_mtime
            return data
        except Exception:
            pass
    
    default = {
        "tab_time": {}, "tab_visits": {},
        "user_time": {}, "user_visits": {},
        "daily": {}
    }
    _analytics_cache["data"] = default
    return default


def _flush_to_disk():
    """더티 데이터를 디스크에 원자적으로 쓰기."""
    global _flush_timer
    with _analytics_lock:
        if not _analytics_cache["dirty"] or _analytics_cache["data"] is None:
            return
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
            os.close(fd)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_analytics_cache["data"], f, ensure_ascii=False, indent=2)
            os.replace(tmp, ANALYTICS_FILE)
            try:
                _analytics_cache["mtime"] = os.path.getmtime(ANALYTICS_FILE)
            except OSError:
                pass
            _analytics_cache["dirty"] = False
        except Exception:
            try:
                os.unlink(tmp)
            except Exception:
                pass


def _schedule_flush():
    """디스크 쓰기를 타이머로 예약 (중복 방지)."""
    global _flush_timer
    if _flush_timer is not None:
        return  # 이미 예약됨
    _flush_timer = threading.Timer(FLUSH_INTERVAL, _do_flush)
    _flush_timer.daemon = True
    _flush_timer.start()


def _do_flush():
    """타이머 콜백."""
    global _flush_timer
    _flush_timer = None
    _flush_to_disk()


def load_analytics() -> dict:
    with _analytics_lock:
        return _load_analytics_cached()


def save_analytics(data: dict):
    """즉시 메모리에 저장 + 배치 디스크 쓰기."""
    with _analytics_lock:
        _analytics_cache["data"] = data
        _analytics_cache["dirty"] = True
    _schedule_flush()


class TabVisitData(BaseModel):
    tab: str
    inner_tab: str = ""
    duration: int = 0


@router.post("/track")
async def track_tab_visit(request: Request, data: TabVisitData):
    """탭 방문 + 체류 시간 기록"""
    user = get_current_user(request)
    if not user:
        return {"ok": True}
    
    # 테스트/관리자 계정은 추적하지 않음
    if user.name in ANALYTICS_EXCLUDED:
        return {"ok": True}
    
    analytics = load_analytics()
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    hour = now.strftime("%H")
    
    tab_key = data.tab
    if data.inner_tab:
        tab_key = f"{data.tab}/{data.inner_tab}"
    
    duration = max(0, min(data.duration, 7200))
    
    # 탭별 총 체류 시간
    tab_time = analytics.get("tab_time", {})
    tab_time[tab_key] = tab_time.get(tab_key, 0) + duration
    analytics["tab_time"] = tab_time
    
    # 탭별 총 방문 횟수
    tab_visits = analytics.get("tab_visits", {})
    tab_visits[tab_key] = tab_visits.get(tab_key, 0) + 1
    analytics["tab_visits"] = tab_visits
    
    # 유저별 체류 시간
    user_time = analytics.get("user_time", {})
    if user.name not in user_time:
        user_time[user.name] = {}
    user_time[user.name][tab_key] = user_time[user.name].get(tab_key, 0) + duration
    analytics["user_time"] = user_time
    
    # 유저별 방문 횟수
    user_visits = analytics.get("user_visits", {})
    if user.name not in user_visits:
        user_visits[user.name] = {}
    user_visits[user.name][tab_key] = user_visits[user.name].get(tab_key, 0) + 1
    analytics["user_visits"] = user_visits
    
    # 일별 기록
    daily = analytics.get("daily", {})
    if today not in daily:
        daily[today] = {
            "total_time": 0, "total_visits": 0,
            "tab_time": {}, "tab_visits": {},
            "user_time": {}, "user_visits": {},
            "hourly_time": {}, "hourly_visits": {},
            "hourly_users": {}
        }
    d = daily[today]
    d["total_time"] = d.get("total_time", 0) + duration
    d["total_visits"] = d.get("total_visits", 0) + 1
    
    tt = d.get("tab_time", {})
    tt[tab_key] = tt.get(tab_key, 0) + duration
    d["tab_time"] = tt
    
    tv = d.get("tab_visits", {})
    tv[tab_key] = tv.get(tab_key, 0) + 1
    d["tab_visits"] = tv
    
    ut = d.get("user_time", {})
    ut[user.name] = ut.get(user.name, 0) + duration
    d["user_time"] = ut
    
    uv = d.get("user_visits", {})
    uv[user.name] = uv.get(user.name, 0) + 1
    d["user_visits"] = uv
    
    ht = d.get("hourly_time", {})
    ht[hour] = ht.get(hour, 0) + duration
    d["hourly_time"] = ht
    
    hv = d.get("hourly_visits", {})
    hv[hour] = hv.get(hour, 0) + 1
    d["hourly_visits"] = hv
    
    # 시간대별 고유 접속 인원
    hu = d.get("hourly_users", {})
    if hour not in hu:
        hu[hour] = []
    if user.name not in hu[hour]:
        hu[hour].append(user.name)
    d["hourly_users"] = hu
    
    daily[today] = d
    analytics["daily"] = daily
    
    save_analytics(analytics)
    return {"ok": True}


def format_time(seconds: int) -> str:
    """초를 사람이 읽기 쉬운 문자열로 변환"""
    if seconds < 60:
        return f"{seconds}초"
    elif seconds < 3600:
        m = seconds // 60
        s = seconds % 60
        return f"{m}분 {s}초"
    else:
        h = seconds // 3600
        m = (seconds % 3600) // 60
        return f"{h}시간 {m}분"


@router.get("/summary")
async def get_analytics_summary(request: Request, days: int = 7):
    """분석 데이터 요약 (유한음 전용) - 체류 시간 중심"""
    user = require_login(request)
    if user.name != ADMIN_NAME and not user.is_admin:
        raise HTTPException(status_code=403, detail="접근 권한이 없습니다.")
    
    analytics = load_analytics()
    
    # 제외 유저의 체류시간/방문수를 탭별로 합산
    user_time_all = analytics.get("user_time", {})
    user_visits_all = analytics.get("user_visits", {})
    excluded_tab_time = {}
    excluded_tab_visits = {}
    for ex_name in ANALYTICS_EXCLUDED:
        for tab, sec in user_time_all.get(ex_name, {}).items():
            excluded_tab_time[tab] = excluded_tab_time.get(tab, 0) + sec
        for tab, cnt in user_visits_all.get(ex_name, {}).items():
            excluded_tab_visits[tab] = excluded_tab_visits.get(tab, 0) + cnt

    # 탭별 체류 시간에서 제외 유저분 차감
    raw_tab_time = analytics.get("tab_time", {})
    tab_time = {t: max(0, s - excluded_tab_time.get(t, 0)) for t, s in raw_tab_time.items()}
    tab_time_ranking = sorted(tab_time.items(), key=lambda x: x[1], reverse=True)
    raw_tab_visits = analytics.get("tab_visits", {})
    tab_visits = {t: max(0, v - excluded_tab_visits.get(t, 0)) for t, v in raw_tab_visits.items()}
    
    tab_avg_time = []
    for tab, total_sec in tab_time_ranking:
        visits = tab_visits.get(tab, 1)
        avg_sec = round(total_sec / visits) if visits > 0 else 0
        tab_avg_time.append({
            "tab": tab,
            "total_time": total_sec,
            "total_time_str": format_time(total_sec),
            "visits": visits,
            "avg_time": avg_sec,
            "avg_time_str": format_time(avg_sec)
        })
    
    user_time = analytics.get("user_time", {})
    user_totals = {}
    for uname, tabs in user_time.items():
        if uname in ANALYTICS_EXCLUDED:
            continue
        user_totals[uname] = {
            "total_time": sum(tabs.values()),
            "total_visits": sum(analytics.get("user_visits", {}).get(uname, {}).values())
        }
    user_ranking = sorted(user_totals.items(), key=lambda x: x[1]["total_time"], reverse=True)
    
    daily = analytics.get("daily", {})
    sorted_days = sorted(daily.keys(), reverse=True)[:days]
    recent_daily = []
    for day in sorted_days:
        d = daily[day]
        tab_t = d.get("tab_time", {})
        top_tabs = sorted(tab_t.items(), key=lambda x: x[1], reverse=True)[:5]
        # 일별 total에서도 제외 유저분 차감
        day_user_time = d.get("user_time", {})
        excluded_day_time = sum(day_user_time.get(ex, 0) for ex in ANALYTICS_EXCLUDED)
        day_user_visits = d.get("user_visits", {})
        excluded_day_visits = sum(day_user_visits.get(ex, 0) for ex in ANALYTICS_EXCLUDED)
        user_t = day_user_time
        top_users = sorted(
            [(u, t) for u, t in user_t.items() if u not in ANALYTICS_EXCLUDED],
            key=lambda x: x[1], reverse=True
        )[:10]
        adj_total_time = max(0, d.get("total_time", 0) - excluded_day_time)
        adj_total_visits = max(0, d.get("total_visits", 0) - excluded_day_visits)
        recent_daily.append({
            "date": day,
            "total_time": adj_total_time,
            "total_time_str": format_time(adj_total_time),
            "total_visits": adj_total_visits,
            "unique_users": len([u for u in d.get("user_visits", {}) if u not in ANALYTICS_EXCLUDED]),
            "top_tabs": top_tabs,
            "top_users": top_users,
            "hourly_time": d.get("hourly_time", {}),
            "hourly_visits": d.get("hourly_visits", {}),
            "hourly_users": {h: len([u for u in users if u not in ANALYTICS_EXCLUDED]) for h, users in d.get("hourly_users", {}).items()}
        })
    
    total_time = sum(tab_time.values())
    total_visits = sum(tab_visits.values())
    total_users = len([u for u in user_time if u not in ANALYTICS_EXCLUDED])
    
    return {
        "total_time": total_time,
        "total_time_str": format_time(total_time),
        "total_visits": total_visits,
        "total_users": total_users,
        "tab_ranking": tab_avg_time[:20],
        "user_ranking": [
            {
                "name": name,
                "total_time": info["total_time"],
                "total_time_str": format_time(info["total_time"]),
                "visits": info["total_visits"]
            }
            for name, info in user_ranking[:30]
        ],
        "recent_daily": recent_daily
    }


@router.get("/user-detail")
async def get_user_detail(request: Request, name: str = ""):
    """특정 유저의 상세 방문 기록 (체류 시간 포함)"""
    user = require_login(request)
    if user.name != ADMIN_NAME and not user.is_admin:
        raise HTTPException(status_code=403, detail="접근 권한이 없습니다.")
    
    analytics = load_analytics()
    user_time = analytics.get("user_time", {})
    user_visits = analytics.get("user_visits", {})
    
    if name and name in user_time:
        tabs_time = user_time[name]
        tabs_visits = user_visits.get(name, {})
        tab_list = sorted(tabs_time.items(), key=lambda x: x[1], reverse=True)
        
        result_tabs = []
        for tab, sec in tab_list:
            visits = tabs_visits.get(tab, 0)
            avg = round(sec / visits) if visits > 0 else 0
            result_tabs.append({
                "tab": tab,
                "time": sec,
                "time_str": format_time(sec),
                "visits": visits,
                "avg_time_str": format_time(avg)
            })
        
        total_time = sum(tabs_time.values())
        total_visits = sum(tabs_visits.values())
        return {
            "name": name,
            "tabs": result_tabs,
            "total_time": total_time,
            "total_time_str": format_time(total_time),
            "total_visits": total_visits
        }
    
    return {"name": name, "tabs": [], "total_time": 0, "total_time_str": "0초", "total_visits": 0}


@router.post("/reset")
async def reset_analytics(request: Request):
    """분석 데이터 초기화 (유한음 전용)"""
    user = require_login(request)
    if user.name != ADMIN_NAME:
        raise HTTPException(status_code=403, detail="접근 권한이 없습니다.")
    
    save_analytics({
        "tab_time": {}, "tab_visits": {},
        "user_time": {}, "user_visits": {},
        "daily": {}
    })
    return {"success": True}


@router.post("/purge-excluded")
async def purge_excluded_users(request: Request):
    """제외 대상 유저(유한음, john, 테스트)의 데이터를 영구 삭제"""
    user = require_login(request)
    if user.name != ADMIN_NAME:
        raise HTTPException(status_code=403, detail="접근 권한이 없습니다.")

    analytics = load_analytics()
    removed = []

    for ex_name in ANALYTICS_EXCLUDED:
        # tab_time, tab_visits에서 해당 유저분 차감
        ex_tabs_time = analytics.get("user_time", {}).get(ex_name, {})
        ex_tabs_visits = analytics.get("user_visits", {}).get(ex_name, {})

        tab_time = analytics.get("tab_time", {})
        tab_visits = analytics.get("tab_visits", {})
        for tab, sec in ex_tabs_time.items():
            if tab in tab_time:
                tab_time[tab] = max(0, tab_time[tab] - sec)
        for tab, cnt in ex_tabs_visits.items():
            if tab in tab_visits:
                tab_visits[tab] = max(0, tab_visits[tab] - cnt)

        # user_time, user_visits에서 삭제
        analytics.get("user_time", {}).pop(ex_name, None)
        analytics.get("user_visits", {}).pop(ex_name, None)

        # daily에서도 삭제
        for day, d in analytics.get("daily", {}).items():
            ut = d.get("user_time", {})
            uv = d.get("user_visits", {})
            ex_day_time = ut.pop(ex_name, 0)
            ex_day_visits = uv.pop(ex_name, 0)
            d["total_time"] = max(0, d.get("total_time", 0) - ex_day_time)
            d["total_visits"] = max(0, d.get("total_visits", 0) - ex_day_visits)

        if ex_tabs_time:
            removed.append(ex_name)

    save_analytics(analytics)
    return {"success": True, "purged": removed}
