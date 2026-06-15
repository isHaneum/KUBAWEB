"""
KUBA 46기 점수 산정 시스템
- 출석, 활동, 미션 수행에 따른 점수 계산
- 수료 여부 자동 판단
- TTL 캐시로 1000명 동시 접속 대비
"""
import pandas as pd
import time
import threading
from datetime import datetime
from typing import Optional

from app.database import load_csv, save_csv
from app.config import SCORE_CONFIG, OFFICIAL_EVENTS, WEEKEND_EVENTS


# ==========================================
#  점수 상수
# ==========================================
BASE_SCORE = SCORE_CONFIG["BASE_SCORE"]
PASS_THRESHOLD = SCORE_CONFIG["PASS_THRESHOLD"]
CERT_ONLY_THRESHOLD = SCORE_CONFIG["CERT_ONLY_THRESHOLD"]

# ==========================================
#  Rankings 캐시 (TTL 30초)
# ==========================================
_rankings_cache = {"data": None, "ts": 0}
_rankings_lock = threading.Lock()
RANKINGS_TTL = 30  # seconds


def get_event_type(event_name: str) -> str:
    """
    행사 유형을 판별합니다.
    
    Returns:
        'OT': 조원 OT, 전체 OT
        'EVENT': 공식 행사 (응원 OT, 필드데이, ISF, 고연전 등)
        'MEETING': 주말 조모임, 버디쉽 회의
    """
    name_norm = event_name.replace(" ", "").lower()
    
    if "조원ot" in name_norm or "전체ot" in name_norm:
        return "OT"
    elif any(x in name_norm for x in ["응원", "필드", "field", "isf", "고연전", "입실렌티"]):
        return "EVENT"
    elif "조모임" in name_norm or "버디쉽" in name_norm:
        return "WEEKEND_MEETING"
    else:
        return "EVENT"


def calculate_attendance_penalty(status: str, event_type: str) -> float:
    """출석 상태와 행사 유형에 따른 감점 계산"""
    if status in ["참석", "출석", "공결"]:
        return 0.0
    
    if event_type == "OT":
        if status == "지각":
            return SCORE_CONFIG["OT_LATE"]
        elif status == "결석":
            return SCORE_CONFIG["OT_ABSENT"]
    elif event_type == "EVENT":
        if status == "지각":
            return SCORE_CONFIG["EVENT_LATE"]
        elif status == "결석":
            return SCORE_CONFIG["EVENT_ABSENT"]
    elif event_type == "WEEKEND_MEETING":
        # 주말 조모임은 지각 없음, 결석만 -0.5
        if status == "결석":
            return SCORE_CONFIG.get("WEEKEND_MEETING_PER_ABSENCE", -0.5)
    
    return 0.0


def auto_convert_late_to_absent(check_time: str, event_start: str, threshold_hours: int = 1) -> str:
    """1시간 이상 지각 시 자동으로 결석으로 변환"""
    try:
        check_dt = datetime.strptime(check_time, "%H:%M")
        start_dt = datetime.strptime(event_start, "%H:%M")
        
        diff = (check_dt - start_dt).total_seconds() / 3600
        
        if diff <= 0:
            return "참석"
        elif diff < threshold_hours:
            return "지각"
        else:
            return "결석"
    except:
        return "참석"


def calculate_weekday_meeting_score(meeting_count: int) -> float:
    """평일 조모임 참여 횟수에 따른 가점 계산"""
    meeting_scores = SCORE_CONFIG["WEEKDAY_MEETING"]
    
    for threshold, score in sorted(meeting_scores.items(), reverse=True):
        if meeting_count >= threshold:
            return score
    
    return 0.0


def get_official_events_status(user_name: str) -> list:
    """
    공식 행사별 참여 현황 반환
    각 행사의 날짜, 참여 상태, 점수 영향 표시
    """
    events_status = []
    df_attendance = load_csv("attendance")
    
    for event in OFFICIAL_EVENTS:
        event_date = event["date"]
        event_name = event["name"]
        event_type = event["type"]
        is_required = event["required"]
        
        # 해당 행사 출석 기록 찾기
        if not df_attendance.empty and "이름" in df_attendance.columns:
            user_record = df_attendance[
                (df_attendance["이름"] == user_name) & 
                (df_attendance["일정명"].str.contains(event_name, na=False))
            ]
            
            if not user_record.empty:
                status = user_record.iloc[0].get("상태", "미정")
            else:
                # 아직 진행되지 않은 행사
                event_dt = datetime.strptime(event_date, "%Y-%m-%d")
                if event_dt > datetime.now():
                    status = "예정"
                else:
                    status = "미참석" if is_required else "미진행"
        else:
            event_dt = datetime.strptime(event_date, "%Y-%m-%d")
            if event_dt > datetime.now():
                status = "예정"
            else:
                status = "미참석" if is_required else "미진행"
        
        # 점수 계산
        point = 0.0
        if status not in ["예정", "미진행"]:
            # event_type from config is "kuba", convert to penalty type
            penalty_type = get_event_type(event_name)
            point = calculate_attendance_penalty(status, penalty_type)
        
        events_status.append({
            "name": event_name,
            "date": event_date,
            "status": status,
            "point": point,
            "required": is_required
        })
    
    return events_status


def get_weekend_meeting_status(user_name: str) -> dict:
    """주말 조모임 + 버디쉽 회의 (총 5회) 참여 현황 반환
    
    기본 점수 1.0, 결석 1회당 -0.5, 지각 없음
    범위: -1.5 ~ +1.0
    """
    df_attendance = load_csv("attendance")
    
    events_status = []
    absent_count = 0
    
    for event in WEEKEND_EVENTS:
        event_name = event["name"]
        status = ""
        
        if not df_attendance.empty and "이름" in df_attendance.columns:
            record = df_attendance[
                (df_attendance["이름"] == user_name) &
                (df_attendance["일정명"] == event_name)
            ]
            if not record.empty:
                s = record.iloc[0].get("상태", "")
                status = str(s) if not pd.isna(s) else ""
        
        if status == "결석":
            absent_count += 1
        
        events_status.append({
            "name": event_name,
            "status": status if status else "미정"
        })
    
    base = SCORE_CONFIG.get("WEEKEND_MEETING_BASE", 1.0)
    per_absence = SCORE_CONFIG.get("WEEKEND_MEETING_PER_ABSENCE", -0.5)
    score = base + (absent_count * per_absence)
    
    return {
        "events": events_status,
        "absent_count": absent_count,
        "attended_count": len(WEEKEND_EVENTS) - absent_count,
        "total_events": len(WEEKEND_EVENTS),
        "score": score
    }


def get_weekday_meeting_status(user_name: str) -> dict:
    """밥조(평일 조모임) 현황 반환"""
    df_activity = load_csv("activity")
    
    # 승인된 밥조 활동 수
    if df_activity.empty or "이름" not in df_activity.columns:
        count = 0
    else:
        if "승인상태" not in df_activity.columns:
            df_activity["승인상태"] = "대기"
        
        user_meetings = df_activity[
            (df_activity["이름"] == user_name) &
            (df_activity["승인상태"] == "승인") &
            (df_activity["유형"] == "밥조")
        ]
        count = len(user_meetings)
    
    score = calculate_weekday_meeting_score(count)
    
    return {
        "count": count,
        "max_count": 16,
        "score": score,
        "percentage": round(count / 16 * 100, 1) if count > 0 else 0
    }


def get_mission_status(user_name: str) -> dict:
    """월별 미션 현황 반환 (3, 4, 5월) - admin의 mission_data.json에서 읽음"""
    import json as _json
    import os
    
    MISSION_FILE = "/home/gksdm/kubaweb/data/mission_data.json"
    
    missions = {3: "미정", 4: "미정", 5: "미정"}
    
    if os.path.exists(MISSION_FILE):
        try:
            with open(MISSION_FILE, 'r', encoding='utf-8') as f:
                data = _json.load(f)
            for month in [3, 4, 5]:
                month_data = data.get(str(month), {})
                if user_name in month_data:
                    missions[month] = month_data[user_name]
        except:
            pass
    
    # 불참 미션만 감점 (미정은 감점 없음)
    current_month = datetime.now().month
    penalty = 0.0
    
    for month, status in missions.items():
        if month <= current_month:  # 지난 달만 체크
            if status == "불참":
                penalty += SCORE_CONFIG["MISSION_FAIL"]
            # "미정"인 경우 점수에 반영하지 않음
    
    return {
        "months": missions,
        "penalty": penalty
    }


def get_langex_bonus(user_name: str) -> dict:
    """랭익(LangEx) 가점 - admin의 langex_data.json에서 읽음"""
    import json as _json
    import os
    
    LANGEX_FILE = "/home/gksdm/kubaweb/data/langex_data.json"
    
    count = 0
    if os.path.exists(LANGEX_FILE):
        try:
            with open(LANGEX_FILE, 'r', encoding='utf-8') as f:
                data = _json.load(f)
            count = data.get(user_name, 0)
            if isinstance(count, str):
                count = int(count) if count.isdigit() else 0
        except:
            pass
    
    # 점수 계산: 1회=0.5, 2회=1.0, 3회=2.0
    if count >= 3:
        bonus = 2.0
    elif count == 2:
        bonus = 1.0
    elif count == 1:
        bonus = 0.5
    else:
        bonus = 0.0
    
    return {
        "count": count,
        "bonus": bonus
    }


def get_staff_bonus(user_name: str) -> dict:
    """스태프 활동 가점 - bonus_points CSV에서 STAFF 사유 합산"""
    from app.database import load_csv
    df = load_csv("bonus_points")
    total = 0.0
    activities = []
    if not df.empty:
        df = df.fillna('')
        my = df[(df["이름"] == user_name) & (df["사유"] == "STAFF")]
        for _, row in my.iterrows():
            pts = float(row.get("점수", 0))
            total += pts
            activities.append({"reason": "STAFF", "point": pts, "date": str(row.get("날짜", ""))})
    return {
        "activities": activities,
        "total_bonus": total
    }


def get_award_bonus(user_name: str) -> dict:
    """포상 가점 (랑쿠인, 미션우수자, 참석 등) - bonus_points CSV에서 합산"""
    from app.database import load_csv
    df = load_csv("bonus_points")
    total = 0.0
    awards = []
    if not df.empty:
        df = df.fillna('')
        my = df[(df["이름"] == user_name) & (df["사유"] != "STAFF")]
        for _, row in my.iterrows():
            pts = float(row.get("점수", 0))
            total += pts
            awards.append({"reason": str(row.get("사유", "")), "point": pts, "date": str(row.get("날짜", ""))})
    return {
        "awards": awards,
        "total_bonus": total
    }


def calculate_user_score(user_name: str, user_group: str) -> dict:
    """
    사용자의 최종 점수를 계산합니다.
    """
    result = {
        "user_name": user_name,
        "user_group": user_group,
        "base_score": BASE_SCORE,
        "attendance_penalty": 0.0,
        "weekend_meeting_score": 0.0,
        "mission_penalty": 0.0,
        "weekday_meeting_bonus": 0.0,
        "langex_bonus": 0.0,
        "staff_bonus": 0.0,
        "award_bonus": 0.0,
        "media_bonus": 0.0,
        "total_score": 0.0,
        "status": "",
        "details": {}
    }
    
    # 1. 공식 행사 출석 현황 및 감점
    events_status = get_official_events_status(user_name)
    result["details"]["events"] = events_status
    result["attendance_penalty"] = sum(e["point"] for e in events_status)
    
    # 2. 주말 조모임 + 버디쉽 회의 (총 5회)
    weekend_status = get_weekend_meeting_status(user_name)
    result["details"]["weekend_meetings"] = weekend_status
    result["weekend_meeting_score"] = weekend_status["score"]
    
    # 3. 밥조(평일 조모임) 현황
    meeting_status = get_weekday_meeting_status(user_name)
    result["details"]["weekday_meetings"] = meeting_status
    result["weekday_meeting_bonus"] = meeting_status["score"]
    
    # 4. 미션 현황
    mission_status = get_mission_status(user_name)
    result["details"]["missions"] = mission_status
    result["mission_penalty"] = mission_status["penalty"]
    
    # 5. 랭익 가점
    langex_status = get_langex_bonus(user_name)
    result["details"]["langex"] = langex_status
    result["langex_bonus"] = langex_status["bonus"]
    
    # 6. 스태프 가점
    staff_status = get_staff_bonus(user_name)
    result["details"]["staff"] = staff_status
    result["staff_bonus"] = staff_status["total_bonus"]
    
    # 7. 포상 가점
    award_status = get_award_bonus(user_name)
    result["details"]["awards"] = award_status
    result["award_bonus"] = award_status["total_bonus"]
    
    # 최종 점수 계산
    result["total_score"] = (
        result["base_score"] +
        result["attendance_penalty"] +       # 음수
        result["weekend_meeting_score"] +    # -1.5 ~ +1.0
        result["mission_penalty"] +          # 음수
        result["weekday_meeting_bonus"] +
        result["langex_bonus"] +
        result["staff_bonus"] +
        result["award_bonus"] +
        result["media_bonus"]
    )
    
    # 수료 상태 결정
    if result["total_score"] >= PASS_THRESHOLD:
        result["status"] = "수료"
    elif result["total_score"] >= CERT_ONLY_THRESHOLD:
        result["status"] = "인증서만"
    else:
        result["status"] = "미수료"
    
    return result


def get_all_rankings() -> list:
    """전체 순위 조회 (관리자 유한음 제외) — TTL 캐시 적용"""
    global _rankings_cache
    
    now = time.time()
    # 캐시 히트
    if _rankings_cache["data"] is not None and (now - _rankings_cache["ts"]) < RANKINGS_TTL:
        return [r.copy() for r in _rankings_cache["data"]]
    
    with _rankings_lock:
        # Double-check after lock
        if _rankings_cache["data"] is not None and (time.time() - _rankings_cache["ts"]) < RANKINGS_TTL:
            return [r.copy() for r in _rankings_cache["data"]]
        
        df_users = load_csv("users")
        rankings = []
        
        # 데이터/랭킹에서 제외할 관리자
        RANKING_EXCLUDED = ["유한음"]
        
        if df_users.empty:
            _rankings_cache = {"data": [], "ts": time.time()}
            return rankings
        
        for _, user in df_users.iterrows():
            name = user["이름"]
            group = user["조"]
            
            # 관리자 제외
            if name in RANKING_EXCLUDED:
                continue
            
            score_data = calculate_user_score(name, group)
            
            rankings.append({
                "name": name,
                "group": group,
                "total_score": round(score_data["total_score"], 2),
                "status": score_data["status"],
                "meeting_count": score_data["details"]["weekday_meetings"]["count"]
            })
        
        # 점수 기준 내림차순, 같은 점수일 때 이름 가나다순 정렬
        rankings.sort(key=lambda x: (-x["total_score"], x["name"]))
        
        _rankings_cache = {"data": rankings, "ts": time.time()}
        return [r.copy() for r in rankings]
