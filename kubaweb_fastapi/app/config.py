"""
KUBA 46기 캘린더 설정
FastAPI 버전
"""
import os
from pathlib import Path

# 기본 경로
BASE_DIR = Path(__file__).resolve().parent.parent
OLD_KUBAWEB = Path("/home/gksdm/kubaweb")

# 데이터 디렉토리 (기존 데이터 사용)
DATA_DIR = OLD_KUBAWEB / "data"
UPLOADS_DIR = OLD_KUBAWEB / "uploads"

# CSV 파일 경로 (기존 파일 그대로 사용)
FILES = {
    "activity": OLD_KUBAWEB / "kuba_activity_db.csv",
    "schedule": OLD_KUBAWEB / "kuba_schedule_db.csv",
    "votes": OLD_KUBAWEB / "kuba_votes_db.csv",
    "vote_responses": OLD_KUBAWEB / "kuba_vote_responses_db.csv",
    "vote_attendance": OLD_KUBAWEB / "kuba_vote_attendance_db.csv",
    "attendance": OLD_KUBAWEB / "kuba_attendance_db.csv",
    "notices": OLD_KUBAWEB / "kuba_notices_db.csv",
    "notice_reactions": OLD_KUBAWEB / "kuba_notice_reactions_db.csv",
    "notice_rsvp": DATA_DIR / "notice_rsvp.csv",
    "group_notices": DATA_DIR / "group_notices.csv",
    "draft_applicants": DATA_DIR / "draft_applicants.csv",
    "draft_selections": DATA_DIR / "draft_selections.csv",
    "users": DATA_DIR / "users.csv",
    # 조별 일정
    "group_schedules": DATA_DIR / "group_schedules.csv",
    "group_schedule_responses": DATA_DIR / "group_schedule_responses.csv",
    # 스태프 모집
    "staff_recruitments": DATA_DIR / "staff_recruitments.csv",
    "staff_participants": DATA_DIR / "staff_participants.csv",
    # 운영진 작업
    "admin_tasks": DATA_DIR / "admin_tasks.csv",
    "admin_task_assignees": DATA_DIR / "admin_task_assignees.csv",
    # 가점 관리
    "bonus_points": DATA_DIR / "bonus_points.csv",
}

# JWT 설정
SECRET_KEY = os.environ.get("KUBA_SECRET_KEY", "kuba46-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7일

# 관리자 설정
ADMIN_ACCOUNTS = [
    {"name": "유한음", "group": "운영진", "password": "admin"},
    {"name": "박효빈", "group": "운영진", "password": "admin"}
]
LEADER_JOIN_CODE = "46kuba!"
MEMBER_JOIN_CODE = "Kuba46"

# 2026년 공휴일
HOLIDAYS = {
    "01-01": {"name": "새해", "name_en": "New Year's Day", "desc_en": "Sinjeong (신정) — Korean New Year on the solar calendar", "is_holiday": True},
    "03-01": {"name": "삼일절", "name_en": "Independence Movement Day", "desc_en": "Samiljeol (삼일절) — Commemorates the March 1st Movement of 1919 against Japanese colonial rule", "is_holiday": True},
    "03-02": {"name": "대체 공휴일", "name_en": "Substitute Holiday", "desc_en": "Daechae Gonghyuil (대체 공휴일) — Compensatory day off when a holiday falls on a weekend", "is_holiday": True},
    "05-05": {"name": "어린이날", "name_en": "Children's Day", "desc_en": "Eorininal (어린이날) — A national holiday celebrating children", "is_holiday": True},
    "05-24": {"name": "부처님오신날", "name_en": "Buddha's Birthday", "desc_en": "Bucheonim Osinnal (부처님오신날) — Celebrates the birth of Gautama Buddha (Lunar 4/8)", "is_holiday": True},
    "05-25": {"name": "대체 공휴일", "name_en": "Substitute Holiday", "desc_en": "Daechae Gonghyuil (대체 공휴일) — Compensatory day off for Buddha's Birthday", "is_holiday": True},
    "06-06": {"name": "현충일", "name_en": "Memorial Day", "desc_en": "Hyeonchungil (현충일) — Honors soldiers and citizens who died in service to the nation", "is_holiday": True},
    "08-15": {"name": "광복절", "name_en": "Liberation Day", "desc_en": "Gwangbokjeol (광복절) — Celebrates Korea's liberation from Japanese rule in 1945", "is_holiday": True},
    "10-03": {"name": "개천절", "name_en": "National Foundation Day", "desc_en": "Gaecheonjeol (개천절) — Marks the legendary founding of the first Korean kingdom in 2333 BC", "is_holiday": True},
    "10-09": {"name": "한글날", "name_en": "Hangul Day", "desc_en": "Hangullal (한글날) — Celebrates the creation of the Korean alphabet by King Sejong", "is_holiday": True},
    "12-25": {"name": "크리스마스", "name_en": "Christmas", "desc_en": "Christmas Day — A public holiday in South Korea", "is_holiday": True},
}

# 기간 일정 (시작일-종료일)
# 색상: 공휴일(빨강#DC3545) KUBA(크림슨#8B2635) 학교(#333333) 조별(주황#FF9800) 개인(초록#198754)
PERIOD_EVENTS = [
    {"name": "설날 연휴", "name_en": "Lunar New Year", "desc_en": "Seollal (설날) — Korean Lunar New Year Holiday, one of the most important traditional holidays", "start": "2026-02-16", "end": "2026-02-18", "type": "holiday", "color": "#DC3545"},

    {"name": "수강희망등록", "name_en": "Course Wishlist", "start": "2026-02-03", "end": "2026-02-05", "type": "school", "color": "#333333"},

    {"name": "수강신청 담아두기", "name_en": "Course Cart", "start": "2026-02-09", "end": "2026-02-10", "type": "school", "color": "#333333", "start_time": "08:30", "end_time": "08:30"},
    {"name": "4학년 수강신청", "name_en": "4th Year Registration", "start": "2026-02-10", "end": "2026-02-11", "type": "school", "color": "#333333", "start_time": "10:00", "end_time": "09:00"},
    {"name": "3학년 수강신청", "name_en": "3rd Year Registration", "start": "2026-02-11", "end": "2026-02-12", "type": "school", "color": "#333333", "start_time": "10:00", "end_time": "09:00"},
    {"name": "2학년 수강신청", "name_en": "2nd Year Registration", "start": "2026-02-12", "end": "2026-02-13", "type": "school", "color": "#333333", "start_time": "10:00", "end_time": "09:00"},
    {"name": "1학년 수강신청", "name_en": "1st Year Registration", "start": "2026-02-13", "end": "2026-02-14", "type": "school", "color": "#333333", "start_time": "10:00", "end_time": "09:00"},
    {"name": "중간고사", "name_en": "Midterm Exams", "start": "2026-04-21", "end": "2026-04-27", "type": "exam", "color": "#333333"},
    {"name": "기말고사", "name_en": "Final Exams", "start": "2026-06-16", "end": "2026-06-22", "type": "exam", "color": "#333333"},
    {"name": "2학기 중간고사", "name_en": "2nd Sem Midterms", "start": "2026-10-19", "end": "2026-10-23", "type": "exam", "color": "#333333"},
    {"name": "2학기 기말고사", "name_en": "2nd Sem Finals", "start": "2026-12-14", "end": "2026-12-18", "type": "exam", "color": "#333333"},
    {"name": "겨울방학", "name_en": "Winter Break", "start": "2026-12-21", "end": "2027-02-28", "type": "vacation", "color": "#198754"},
]

# 학교 공식 일정 (단일 날짜)
SCHOOL_EVENTS = [
    {"name": "수강정정", "name_en": "Course Adjustment", "date": "2026-03-09", "type": "school", "color": "#333333"},
    # 학기 일정
    {"name": "개강", "name_en": "Semester Start", "date": "2026-03-03", "type": "school", "color": "#333333"},
    {"name": "1학기 종강", "name_en": "1st Sem Ends", "date": "2026-06-22", "type": "school", "color": "#333333"},
    {"name": "2학기 개강", "name_en": "2nd Sem Start", "date": "2026-09-01", "type": "school", "color": "#333333"},
    {"name": "2학기 종강", "name_en": "2nd Sem Ends", "date": "2026-12-18", "type": "school", "color": "#333333"},
]

# KUBA 46기 공식 일정 (고연전 제외)
OFFICIAL_EVENTS = [
    {"name": "조원OT", "name_en": "Group Member OT", "date": "2026-02-20", "type": "kuba", "color": "#8B2635", "required": True},
    {"name": "전체 OT", "name_en": "General OT", "date": "2026-02-26", "type": "kuba", "color": "#8B2635", "required": True},
    {"name": "City Tour", "name_en": "City Tour", "date": "2026-02-27", "type": "kuba", "color": "#8B2635", "required": False},
    {"name": "응원 OT", "name_en": "Cheer OT", "date": "2026-03-07", "type": "kuba", "color": "#8B2635", "required": True},
    {"name": "Field Day", "name_en": "Field Day", "date": "2026-04-05", "type": "kuba", "color": "#8B2635", "required": True},
    {"name": "ISF", "name_en": "ISF", "date": "2026-05-16", "type": "kuba", "color": "#8B2635", "required": True},
    {"name": "입실렌티", "name_en": "IPSILENTI", "date": "2026-05-29", "type": "kuba", "color": "#8B2635", "required": True},
]

# 점수 산정 기준
SCORE_CONFIG = {
    "BASE_SCORE": 1.0,
    "PASS_THRESHOLD": 0.5,
    "CERT_ONLY_THRESHOLD": 0.0,
    
    # 감점 - OT
    "OT_LATE": -1.0,
    "OT_ABSENT": -1.5,
    
    # 감점 - 공식행사
    "EVENT_LATE": -0.5,
    "EVENT_ABSENT": -1.0,
    
    # 감점 - 주말조모임/버디쉽회의
    "MEETING_LATE": -1.0,
    "MEETING_ABSENT": -1.5,
    
    # 감점 - 미션
    "MISSION_FAIL": -1.0,
    
    # 가점 - 평일 조모임 (16회 기준)
    "WEEKDAY_MEETING": {
        16: 3.0, 15: 2.5, 14: 2.0, 13: 2.0,
        12: 1.5, 11: 1.0, 10: 1.0, 9: 0.5, 8: 0.5
    },
    
    # 가점 - 스태프
    "STAFF": {
        "일반스태프": 0.5,
        "필드데이스태프": 1.0,
        "전체OT스태프": 1.0,
        "ISF부스장": 2.0,
    },
    
    # 가점 - 포상
    "AWARD": {
        "랑쿠인": 1.0,
        "미션우수자": 0.5,
        "랭익": (0.5, 2.0),
    }
}
