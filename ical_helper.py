"""
ICS/iCal 파일 생성 헬퍼
핸드폰 캘린더 앱에 추가할 수 있는 형식으로 이벤트를 생성
"""
from datetime import datetime
from typing import List, Dict


def create_ics_file(events: List[Dict[str, str]], filename: str = "kuba_calendar.ics") -> str:
    """
    이벤트 목록을 받아서 ICS 파일 내용을 생성합니다.
    
    Args:
        events: [{'title': '제목', 'date': 'YYYY-MM-DD', 'description': '설명'}, ...]
        filename: 파일명
    
    Returns:
        ICS 파일 내용 (문자열)
    """
    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//KUBA 46기//KR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:KUBA 46기 캘린더",
        "X-WR-TIMEZONE:Asia/Seoul",
    ]
    
    for event in events:
        title = event.get('title', '제목 없음')
        date_str = event.get('date', '')
        description = event.get('description', '')
        
        if not date_str:
            continue
        
        try:
            # 날짜 파싱
            event_date = datetime.strptime(date_str, '%Y-%m-%d')
            
            # DTSTART/DTEND 포맷 (전일 이벤트는 VALUE=DATE 사용)
            dtstart = event_date.strftime('%Y%m%d')
            
            # UID 생성 (고유 식별자)
            uid = f"{dtstart}-{title.replace(' ', '-')}@kuba46.art"
            
            # DTSTAMP (생성 시간)
            dtstamp = datetime.now().strftime('%Y%m%dT%H%M%SZ')
            
            ics_lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART;VALUE=DATE:{dtstart}",
                f"SUMMARY:{title}",
                f"DESCRIPTION:{description}",
                "STATUS:CONFIRMED",
                "TRANSP:TRANSPARENT",
                "END:VEVENT"
            ])
        except Exception:
            continue
    
    ics_lines.append("END:VCALENDAR")
    
    return "\r\n".join(ics_lines)


def get_user_activities_ics(activities_df, user_name: str) -> str:
    """
    특정 사용자의 활동을 ICS 포맷으로 변환
    
    Args:
        activities_df: 활동 데이터프레임
        user_name: 사용자 이름
    
    Returns:
        ICS 파일 내용
    """
    user_acts = activities_df[
        (activities_df['이름'] == user_name) & 
        (activities_df.get('승인상태', '대기') == '승인')
    ]
    
    events = []
    for _, row in user_acts.iterrows():
        events.append({
            'title': f"{row.get('유형', '활동')} - {row.get('이름', '')}",
            'date': str(row.get('날짜', '')),
            'description': row.get('내용', '')
        })
    
    return create_ics_file(events, f"kuba_{user_name}_activities.ics")


def get_schedule_ics(schedule_df) -> str:
    """
    일정 데이터프레임을 ICS 포맷으로 변환
    
    Args:
        schedule_df: 일정 데이터프레임
    
    Returns:
        ICS 파일 내용
    """
    events = []
    for _, row in schedule_df.iterrows():
        start_date = row.get('시작일', row.get('날짜', ''))
        if start_date:
            events.append({
                'title': row.get('일정명', '일정'),
                'date': str(start_date),
                'description': f"필참: {row.get('필참여부', 'N/A')}"
            })
    
    return create_ics_file(events, "kuba_schedule.ics")
