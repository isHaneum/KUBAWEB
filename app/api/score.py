"""
출석점수 API
사용자의 출석 점수 및 순위 조회
- 조원: 자기 점수만 확인 가능
- 조장: 자기 조 점수 확인 가능
- 회장/유한음: 전체 점수 확인 가능
"""
from datetime import datetime
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse
import pandas as pd

from app.auth.dependencies import get_current_user, User
from app.scoring import (
    calculate_user_score, 
    get_all_rankings,
    get_official_events_status,
    get_event_type,
    PASS_THRESHOLD
)
from app.config import OFFICIAL_EVENTS, SCORE_CONFIG, FILES
from app.database import load_csv, save_csv

router = APIRouter(prefix="/api/score", tags=["score"])


def _is_super_admin(user: User) -> bool:
    """회장/유한음만 전체 점수 열람 가능"""
    if not user:
        return False
    return user.name in ["유한음", "박효빈"] or user.is_admin


def _build_score_explanation():
    """점수제도 설명 데이터 생성"""
    return {
        "base_score": SCORE_CONFIG["BASE_SCORE"],
        "pass_threshold": SCORE_CONFIG["PASS_THRESHOLD"],
        "deduction": {
            "ot": {
                "title": "조원 OT / 전체 OT",
                "title_en": "Group OT / General OT",
                "items": [
                    {"status": "출석", "point": 0, "desc": "감점 없음"},
                    {"status": "지각", "point": SCORE_CONFIG["OT_LATE"], "desc": "1시간 이상 지각 시 결석 처리"},
                    {"status": "결석", "point": SCORE_CONFIG["OT_ABSENT"], "desc": "미참여 시"}
                ]
            },
            "event": {
                "title": "공식행사 (응원OT, Field Day, ISF, 입실렌티)",
                "title_en": "Official Events",
                "items": [
                    {"status": "출석", "point": 0, "desc": "감점 없음"},
                    {"status": "지각", "point": SCORE_CONFIG["EVENT_LATE"], "desc": ""},
                    {"status": "결석", "point": SCORE_CONFIG["EVENT_ABSENT"], "desc": "미참여 시"}
                ]
            },
            "meeting": {
                "title": "주말 조모임 + 버디쉽 회의 (총 5회)",
                "title_en": "Weekend Meetup + Buddyship (5 total)",
                "base": 1.0,
                "per_absence": -0.5,
                "range_str": "-1.5 ~ +1.0",
                "desc": "기본점수 1점, 한 행사 결석 당 -0.5점"
            },
            "mission": {
                "title": "월별 미션 (3, 4, 5월)",
                "title_en": "Monthly Mission",
                "items": [
                    {"status": "제출", "point": 0, "desc": "감점 없음"},
                    {"status": "미제출", "point": SCORE_CONFIG["MISSION_FAIL"], "desc": "미수행 또는 양식 부적합"}
                ]
            }
        },
        "bonus": {
            "weekday_meeting": {
                "title": "밥조 (평일 조모임)",
                "title_en": "Weekday Meals",
                "tiers": [
                    {"count": "16회 (100%)", "point": 3.0},
                    {"count": "15회 (90%~)", "point": 2.5},
                    {"count": "13~14회 (80%~)", "point": 2.0},
                    {"count": "12회 (70%~)", "point": 1.5},
                    {"count": "10~11회 (60%~)", "point": 1.0},
                    {"count": "8~9회 (50%~)", "point": 0.5},
                    {"count": "7회 이하", "point": 0}
                ]
            },
            "staff": {
                "title": "공식 행사 스태프",
                "title_en": "Event Staff",
                "items": [
                    {"type": "일반 스태프", "point": 0.5},
                    {"type": "필드데이/전체OT 스태프", "point": 1.0},
                    {"type": "ISF 부스장", "point": 2.0}
                ]
            },
            "awards": {
                "title": "포상",
                "title_en": "Awards",
                "items": [
                    {"type": "랑쿠인", "point": 1.0, "desc": "조에서 한 명 선정 (월별)"},
                    {"type": "미션 우수자", "point": 0.5, "desc": "달마다 선정"},
                    {"type": "랭익", "point_str": "0.5 ~ 2.0", "desc": "참여 개월수에 따라"}
                ]
            }
        },
        "completion": {
            "pass": {"threshold": 0.5, "benefits": "수료자 인정, 활동 증명서, 교환학생 가산점, 봉사시간 ~80시간"},
            "staff_pass": {"threshold": 0.0, "benefits": "활동 증명서 + 가산점, 봉사시간 ~160시간"}
        }
    }


@router.get("/my")
async def get_my_score(request: Request, user: User = Depends(get_current_user)):
    """내 출석 점수 조회"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
        
        score_data = calculate_user_score(user.name, user.group)
        
        # 내 순위 (전체 조원 중)
        rankings = get_all_rankings()
        my_rank = 0
        for idx, r in enumerate(rankings):
            if r["name"] == user.name:
                my_rank = idx + 1
                break
        
        # 배지 생성
        badges = []
        total = score_data["total_score"]
        if total >= 2.0:
            badges.append({"name": "모범 부원", "icon": "", "class": "gold"})
        if score_data["details"]["weekday_meetings"]["count"] >= 12:
            badges.append({"name": "랭쿠인", "icon": "", "class": "langcuine"})
        if score_data["award_bonus"] > 0:
            badges.append({"name": "미션 우수자", "icon": "", "class": "mission"})
        
        # 공식 일정 출석 현황
        events_details = []
        for event in score_data["details"]["events"]:
            evt_type = get_event_type(event["name"])
            status_class = "attended" if event["status"] in ["참석", "출석"] else (
                "absent" if event["status"] in ["결석", "미참석"] else (
                    "late" if event["status"] == "지각" else "pending"
                )
            )
            events_details.append({
                "name": event["name"],
                "date": event["date"],
                "status": event["status"],
                "status_class": status_class,
                "point": event["point"],
                "required": event["required"],
                "event_type": evt_type
            })
        
        meeting = score_data["details"]["weekday_meetings"]
        missions = score_data["details"]["missions"]
        
        # 권한 정보
        can_view_all = _is_super_admin(user)
        can_view_group = user.is_leader or can_view_all
        
        return {
            "total_score": round(score_data["total_score"], 2),
            "base_score": score_data["base_score"],
            "rank": my_rank,
            "total_users": len(rankings),
            "status": score_data["status"],
            "pass_threshold": PASS_THRESHOLD,
            "badges": badges,
            "events": events_details,
            "attendance_penalty": round(score_data["attendance_penalty"], 2),
            "weekend_meeting_score": round(score_data.get("weekend_meeting_score", 0), 2),
            "weekend_meetings": score_data["details"].get("weekend_meetings", {}),
            "mission_penalty": round(score_data["mission_penalty"], 2),
            "meeting": {
                "count": meeting["count"],
                "max": 16,
                "score": meeting["score"],
                "percentage": meeting["percentage"]
            },
            "missions": missions,
            "staff_bonus": score_data["staff_bonus"],
            "award_bonus": score_data["award_bonus"],
            "user_group": user.group,
            "user_name": user.name,
            "can_view_all": can_view_all,
            "can_view_group": can_view_group,
            "explanation": _build_score_explanation()
        }
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/rankings")
async def get_rankings(request: Request, user: User = Depends(get_current_user)):
    """전체 순위 조회 - 회장/유한음만"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
        
        if not _is_super_admin(user):
            return JSONResponse(status_code=403, content={"error": "전체 순위는 회장과 유한음만 확인할 수 있습니다."})
        
        rankings = get_all_rankings()
        by_group = {}
        for idx, r in enumerate(rankings):
            r["rank"] = idx + 1
            grp = r["group"] or "미정"
            if grp not in by_group:
                by_group[grp] = []
            by_group[grp].append(r)
        
        return {"rankings": rankings, "by_group": by_group, "total_users": len(rankings)}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/group/{group_name}")
async def get_group_scores(group_name: str, request: Request, user: User = Depends(get_current_user)):
    """조별 점수 조회 - 같은 조 조장 또는 회장/유한음"""
    try:
        if not user:
            return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
        
        if not _is_super_admin(user):
            if not user.is_leader:
                return JSONResponse(status_code=403, content={"error": "조장만 조원 점수를 확인할 수 있습니다."})
            if user.group != group_name:
                return JSONResponse(status_code=403, content={"error": "자신의 조만 확인할 수 있습니다."})
        
        df_users = load_csv("users")
        if df_users.empty:
            return {"members": [], "group": group_name}
        
        group_users = df_users[df_users["조"] == group_name]
        members = []
        
        for _, u in group_users.iterrows():
            name = u["이름"]
            group = u["조"]
            score_data = calculate_user_score(name, group)
            
            events_summary = []
            for e in score_data["details"]["events"]:
                events_summary.append({
                    "name": e["name"],
                    "status": e["status"],
                    "point": e["point"]
                })
            
            members.append({
                "name": name,
                "group": group,
                "role": u.get("역할", ""),
                "total_score": round(score_data["total_score"], 2),
                "status": score_data["status"],
                "attendance_penalty": round(score_data["attendance_penalty"], 2),
                "mission_penalty": round(score_data["mission_penalty"], 2),
                "meeting_count": score_data["details"]["weekday_meetings"]["count"],
                "meeting_bonus": score_data["weekday_meeting_bonus"],
                "events": events_summary
            })
        
        members.sort(key=lambda x: (-x["total_score"], x["name"]))
        return {"group": group_name, "members": members}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})


# ===== 가점 관리 (조장용) =====

BONUS_REASONS = {
    "랑쿠인": 1.0,
    "미션우수자": 0.5,
    "STAFF": 0.5,
    "참석": 0.5,
}


@router.get("/bonus")
async def get_bonus_points(request: Request, user: User = Depends(get_current_user)):
    """가점 목록 조회 (조장용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
    
    if not user.is_leader and not _is_super_admin(user):
        return JSONResponse(status_code=403, content={"error": "조장만 확인 가능합니다."})
    
    df = load_csv("bonus_points")
    if df.empty:
        return {"bonuses": [], "reasons": BONUS_REASONS}
    
    df = df.fillna('')
    
    if not _is_super_admin(user):
        df = df[df["조"] == user.group]
    
    bonuses = []
    for _, row in df.iterrows():
        bonuses.append({
            "name": str(row.get("이름", "")),
            "group": str(row.get("조", "")),
            "reason": str(row.get("사유", "")),
            "points": float(row.get("점수", 0)),
            "given_by": str(row.get("부여자", "")),
            "date": str(row.get("날짜", ""))
        })
    
    return {"bonuses": bonuses, "reasons": BONUS_REASONS}


@router.post("/bonus")
async def add_bonus_point(request: Request, user: User = Depends(get_current_user)):
    """가점 부여 (조장용)"""
    if not user:
        return JSONResponse(status_code=401, content={"error": "로그인이 필요합니다"})
    
    if not user.is_leader and not _is_super_admin(user):
        return JSONResponse(status_code=403, content={"error": "조장만 가점을 부여할 수 있습니다."})
    
    try:
        body = await request.json()
        name = body.get("name", "")
        group = body.get("group", "")
        reason = body.get("reason", "")
        points = float(body.get("points", 0))
        
        if not name or not reason:
            return JSONResponse(status_code=400, content={"error": "이름과 사유를 입력해주세요."})
        
        if points <= 0 or points > 10:
            return JSONResponse(status_code=400, content={"error": "점수는 0.1 ~ 10.0 사이여야 합니다."})
        
        # 권한 확인: 조장은 자기 조만
        if not _is_super_admin(user):
            if group and group != user.group:
                return JSONResponse(status_code=403, content={"error": "자기 조 조원에게만 부여 가능합니다."})
        
        df = load_csv("bonus_points")
        new_row = pd.DataFrame([{
            "이름": name,
            "조": group or user.group,
            "사유": reason,
            "점수": points,
            "부여자": user.name,
            "날짜": datetime.now().strftime("%Y-%m-%d")
        }])
        df = pd.concat([df, new_row], ignore_index=True)
        save_csv("bonus_points", df)
        
        return {"success": True, "message": f"{name}님에게 {reason} +{points}점 부여 완료!"}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
