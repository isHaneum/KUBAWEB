"""
KUBA 캘린더 설정 파일
파일 경로, 공휴일 데이터 등 상수 관리
"""

# CSV 파일 경로
FILES = {
    "activity": "kuba_activity_db.csv",
    "schedule": "kuba_schedule_db.csv",
    "votes": "kuba_votes_db.csv",
    "vote_responses": "kuba_vote_responses_db.csv",
    "vote_attendance": "kuba_vote_attendance_db.csv",
    "attendance": "kuba_attendance_db.csv",
    "notices": "kuba_notices_db.csv",
    "notice_reactions": "kuba_notice_reactions_db.csv",
}

# 2026년 공휴일 데이터
HOLIDAYS = {
    "01-01": {"name": "새해", "is_holiday": True},
    "02-16": {"name": "설 연휴", "is_holiday": True},
    "02-17": {"name": "설날", "is_holiday": True},
    "02-18": {"name": "설 연휴", "is_holiday": True},
    "03-01": {"name": "삼일절", "is_holiday": True},
    "03-02": {"name": "대체 공휴일", "is_holiday": True},
    "05-05": {"name": "어린이날", "is_holiday": True},
    "05-24": {"name": "부처님오신날", "is_holiday": True},
    "05-25": {"name": "대체 공휴일", "is_holiday": True},
    "06-06": {"name": "현충일", "is_holiday": True},
    "08-15": {"name": "광복절", "is_holiday": True},
    "10-03": {"name": "개천절", "is_holiday": True},
    "10-09": {"name": "한글날", "is_holiday": True},
    "12-25": {"name": "크리스마스", "is_holiday": True},
}
