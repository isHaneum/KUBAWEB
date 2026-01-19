"""
KUBA 캘린더 렌더링 유틸리티
달력 HTML 생성 및 렌더링 기능
"""
import streamlit as st
import calendar
from datetime import datetime
from config import HOLIDAYS


def render_calendar(year, month, user_data_map, schedule_map):
    """
    달력을 HTML 테이블로 렌더링합니다.
    
    Args:
        year: 연도
        month: 월
        user_data_map: 사용자 활동 데이터 (날짜별)
        schedule_map: 공식 일정 데이터 (날짜별)
    """
    calendar.setfirstweekday(calendar.SUNDAY)
    cal = calendar.monthcalendar(year, month)
    today = datetime.now()
    
    html = "<table class='cal-table'>"
    
    # 헤더 행
    html += "<tr>"
    days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    day_classes = ["sun", "", "", "", "", "", "sat"]
    for i, d in enumerate(days):
        html += f"<th class='{day_classes[i]}'>{d}</th>"
    html += "</tr>"
    
    # 날짜 행들
    for week in cal:
        html += "<tr>"
        for idx, day in enumerate(week):
            if day == 0:
                html += "<td class='empty'></td>"
            else:
                date_str = f"{year}-{month:02d}-{day:02d}"
                md_str = f"{month:02d}-{day:02d}"
                
                td_classes = []
                
                is_today = (today.year == year and today.month == month and today.day == day)
                if is_today:
                    td_classes.append("today")
                
                if date_str in schedule_map:
                    td_classes.append("official")
                
                bg_class = ""
                if date_str in user_data_map:
                    acts = user_data_map[date_str]
                    types = [a['유형'] for a in acts]
                    if '주말 조모임' in types:
                        bg_class = "bg-weekend"
                    elif '미션' in types:
                        bg_class = "bg-mission"
                    elif '랭익' in types:
                        bg_class = "bg-langex"
                    elif '밥조' in types:
                        bg_class = "bg-bobjo"
                    if bg_class:
                        td_classes.append(bg_class)
                
                td_class_str = " ".join(td_classes)
                html += f"<td class='{td_class_str}'>"
                
                weekday = datetime(year, month, day).weekday()
                num_class = "sun" if weekday == 6 else ("sat" if weekday == 5 else "")
                
                is_red_day = False
                holiday_name = ""
                if md_str in HOLIDAYS:
                    h_info = HOLIDAYS[md_str]
                    if h_info['is_holiday']:
                        is_red_day = True
                        num_class = "sun"
                    holiday_name = h_info['name']
                
                today_mark = " today-mark" if is_today else ""
                html += f"<span class='date-num {num_class}{today_mark}'>{day}</span>"
                
                if holiday_name:
                    html += f"<span class='holiday-label'>{holiday_name}</span>"
                
                # 공식 일정명 표시
                if date_str in schedule_map:
                    sch_name = schedule_map[date_str]
                    html += f"<span class='schedule-label'>{sch_name}</span>"
                
                if date_str in user_data_map:
                    html += "<div style='margin-top:3px;'>"
                    acts = user_data_map[date_str]
                    types_shown = set()
                    for a in acts:
                        t = a['유형']
                        if t not in types_shown:
                            dot_class = ""
                            if t == "밥조":
                                dot_class = "dot-bobjo"
                            elif t == "미션":
                                dot_class = "dot-mission"
                            elif t == "랭익":
                                dot_class = "dot-langex"
                            elif t == "주말 조모임":
                                dot_class = "dot-weekend"
                            if dot_class:
                                html += f"<span class='activity-dot {dot_class}'></span>"
                            types_shown.add(t)
                    html += "</div>"
                
                html += "</td>"
        html += "</tr>"
    
    html += "</table>"
    st.markdown(html, unsafe_allow_html=True)
