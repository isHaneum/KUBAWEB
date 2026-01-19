import streamlit as st
import pandas as pd
import os
from datetime import datetime, timedelta
import calendar

# ---------------------------------------------------------
# 1. 데이터 파일 관리 (CSV 영구 저장)
# ---------------------------------------------------------
FILES = {
    "activity": "kuba_activity_db.csv",
    "schedule": "kuba_schedule_db.csv",
    "votes": "kuba_votes_db.csv",
    "vote_responses": "kuba_vote_responses_db.csv",
}

# 2026년 공휴일 데이터
HOLIDAYS = {
    "01-01": {"name": "새해", "is_holiday": True},
    "02-16": {"name": "설 연휴", "is_holiday": True},
    "02-17": {"name": "설날", "is_holiday": True},
    "02-18": {"name": "설 연휴", "is_holiday": True},
    "03-01": {"name": "삼일절", "is_holiday": True},
    "03-02": {"name": "대체공휴일", "is_holiday": True},
    "05-05": {"name": "어린이날", "is_holiday": True},
    "05-24": {"name": "부처님오신날", "is_holiday": True},
    "05-25": {"name": "대체공휴일", "is_holiday": True},
    "06-06": {"name": "현충일", "is_holiday": True},
    "08-15": {"name": "광복절", "is_holiday": True},
    "10-03": {"name": "개천절", "is_holiday": True},
    "10-09": {"name": "한글날", "is_holiday": True},
    "12-25": {"name": "크리스마스", "is_holiday": True},
}

def init_files():
    if not os.path.exists(FILES["activity"]):
        pd.DataFrame(columns=["이름", "조", "날짜", "유형", "내용", "사진"]).to_csv(FILES["activity"], index=False)
    if not os.path.exists(FILES["schedule"]):
        pd.DataFrame(columns=["날짜", "일정명"]).to_csv(FILES["schedule"], index=False)
    if not os.path.exists(FILES["votes"]):
        pd.DataFrame(columns=["vote_id", "조", "제목", "날짜옵션", "마감일", "생성자", "생성일"]).to_csv(FILES["votes"], index=False)
    if not os.path.exists(FILES["vote_responses"]):
        pd.DataFrame(columns=["vote_id", "이름", "선택날짜", "투표일"]).to_csv(FILES["vote_responses"], index=False)

def load_csv(key):
    init_files()
    try:
        return pd.read_csv(FILES[key])
    except:
        return pd.DataFrame()

def save_csv(key, df):
    df.to_csv(FILES[key], index=False)

# ---------------------------------------------------------
# 2. UI/UX 스타일링
# ---------------------------------------------------------
st.set_page_config(page_title="KUBA CALENDAR", layout="centered")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Noto Sans KR', sans-serif;
    color: #333;
    background-color: #ffffff !important;
}

.stApp {
    background-color: #ffffff !important;
}

header {visibility: hidden;}

.block-container {
    padding: 25px 20px 120px 20px;
    background-color: #ffffff !important;
    max-width: 1000px;
    margin: 0 auto;
}

/* 제목 스타일 */
.main-title {
    text-align: center;
    color: #881c1c;
    font-size: 28px;
    font-weight: 700;
    margin: 20px 0 10px 0;
}

.sub-title {
    text-align: center;
    color: #666;
    font-size: 14px;
    margin-bottom: 25px;
}

/* 월 네비게이션 */
.month-nav-container {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 20px;
    margin: 25px 0;
}

.month-title {
    font-size: 26px;
    font-weight: 700;
    color: #333;
    min-width: 200px;
    text-align: center;
}

/* 탭 스타일 */
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background-color: #f8f9fa;
    padding: 5px;
    border-radius: 10px;
}

.stTabs [data-baseweb="tab"] {
    height: 48px;
    font-size: 14px;
    font-weight: 600;
    background-color: transparent;
    border-radius: 8px;
    color: #666;
    transition: all 0.2s;
}

.stTabs [aria-selected="true"] {
    background-color: #881c1c !important;
    color: #ffffff !important;
}

/* 달력 테이블 */
.cal-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0;
    table-layout: fixed;
    margin: 20px 0;
    background-color: #ffffff;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    border-radius: 12px;
    overflow: hidden;
}

.cal-table th {
    padding: 14px 8px;
    text-align: center;
    font-size: 14px;
    font-weight: 600;
    background: linear-gradient(to bottom, #f8f9fa, #f1f3f5);
    border-bottom: 2px solid #dee2e6;
    color: #495057;
}

.cal-table th.sun { color: #e03131; }
.cal-table th.sat { color: #1c7ed6; }

.cal-table td {
    padding: 10px 6px;
    text-align: center;
    vertical-align: top;
    height: 75px;
    border: 1px solid #e9ecef;
    background-color: #ffffff;
    position: relative;
    transition: background-color 0.2s;
}

.cal-table td:hover {
    background-color: #f8f9fa;
}

.cal-table td.empty {
    background-color: #fafbfc;
}

.cal-table td.today {
    background-color: #fff9db !important;
    box-shadow: inset 0 0 0 2px #ffd43b;
}

.cal-table td.official {
    box-shadow: inset 0 0 0 3px #881c1c !important;
}

.date-num {
    font-size: 16px;
    font-weight: 700;
    display: block;
    margin-bottom: 4px;
    color: #333;
}

.date-num.sun { color: #e03131; }
.date-num.sat { color: #1c7ed6; }
.date-num.today-mark { 
    border-bottom: 3px solid #333;
    display: inline-block;
    padding-bottom: 2px;
}

.holiday-label {
    font-size: 10px;
    color: #e03131;
    display: block;
    line-height: 1.3;
    margin-top: 2px;
    font-weight: 500;
}

.activity-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    display: inline-block;
    margin: 2px 1px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}

.dot-bobjo { background-color: #ff6b6b; }
.dot-mission { background-color: #51cf66; }
.dot-langex { background-color: #339af0; }
.dot-weekend { background-color: #fcc419; }

/* 활동 배경색 */
.bg-bobjo { background-color: rgba(255, 107, 107, 0.15) !important; }
.bg-mission { background-color: rgba(81, 207, 102, 0.15) !important; }
.bg-langex { background-color: rgba(51, 154, 240, 0.15) !important; }
.bg-weekend { background-color: rgba(252, 196, 25, 0.15) !important; }

/* 버튼 스타일 */
div.stButton > button {
    border-radius: 10px;
    font-weight: 600;
    font-size: 14px;
    padding: 10px 20px;
    transition: all 0.2s;
    border: 1px solid #dee2e6;
}

div.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 8px rgba(0,0,0,0.1);
}

/* 범례 스타일 */
.legend-box {
    display: flex;
    justify-content: center;
    flex-wrap: wrap;
    gap: 15px;
    margin: 20px 0;
    padding: 15px;
    background-color: #f8f9fa;
    border-radius: 10px;
}

.legend-item {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    color: #495057;
    font-weight: 500;
}

/* 섹션 제목 */
.section-title {
    font-size: 18px;
    font-weight: 700;
    color: #333;
    margin: 25px 0 15px 0;
    padding-bottom: 10px;
    border-bottom: 2px solid #881c1c;
}

/* 투표 컨테이너 */
.vote-container {
    background-color: #f8f9fa;
    padding: 20px;
    border-radius: 12px;
    margin-bottom: 20px;
    border-left: 4px solid #881c1c;
}

/* 모바일 최적화 */
@media (max-width: 768px) {
    .block-container {
        padding: 15px 10px 100px 10px;
    }
    
    .main-title {
        font-size: 24px;
    }
    
    .month-title {
        font-size: 22px;
        min-width: 150px;
    }
    
    .month-nav-container {
        gap: 10px;
    }
    
    .cal-table th {
        padding: 10px 4px;
        font-size: 12px;
    }
    
    .cal-table td {
        padding: 6px 3px;
        height: 65px;
    }
    
    .date-num {
        font-size: 14px;
    }
    
    .holiday-label {
        font-size: 9px;
    }
    
    .activity-dot {
        width: 7px;
        height: 7px;
    }
}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# 3. 달력 렌더링 함수 (HTML Table 기반)
# ---------------------------------------------------------
def render_calendar(year, month, user_data_map, schedule_map):
    calendar.setfirstweekday(calendar.SUNDAY)
    cal = calendar.monthcalendar(year, month)
    today = datetime.now()
    
    html = "<table class='cal-table'>"
    
    # 헤더 행
    html += "<tr>"
    days = ["일", "월", "화", "수", "목", "금", "토"]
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
                    if '주말 조모임' in types: bg_class = "bg-weekend"
                    elif '미션' in types: bg_class = "bg-mission"
                    elif '랭익' in types: bg_class = "bg-langex"
                    elif '밥조' in types: bg_class = "bg-bobjo"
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
                
                if date_str in user_data_map:
                    html += "<div style='margin-top:3px;'>"
                    acts = user_data_map[date_str]
                    types_shown = set()
                    for a in acts:
                        t = a['유형']
                        if t not in types_shown:
                            dot_class = ""
                            if t == "밥조": dot_class = "dot-bobjo"
                            elif t == "미션": dot_class = "dot-mission"
                            elif t == "랭익": dot_class = "dot-langex"
                            elif t == "주말 조모임": dot_class = "dot-weekend"
                            if dot_class:
                                html += f"<span class='activity-dot {dot_class}'></span>"
                            types_shown.add(t)
                    html += "</div>"
                
                html += "</td>"
        html += "</tr>"
    
    html += "</table>"
    st.markdown(html, unsafe_allow_html=True)

# ---------------------------------------------------------
# 4. 메인 로직
# ---------------------------------------------------------
if 'user_name' not in st.session_state:
    params = st.query_params
    if "user" in params and "group" in params and "role" in params:
        st.session_state['user_name'] = params["user"]
        st.session_state['user_group'] = params["group"]
        st.session_state['user_role'] = params["role"]
    else:
        st.session_state['user_name'] = None
        st.session_state['user_group'] = None
        st.session_state['user_role'] = None

if 'view_month' not in st.session_state:
    st.session_state['view_month'] = datetime.now().month

def logout():
    st.session_state['user_name'] = None
    st.session_state['user_group'] = None
    st.session_state['user_role'] = None
    st.query_params.clear()
    st.rerun()

# === [화면 1] 로그인 ===
if st.session_state['user_name'] is None:
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<h1 style='text-align:center; color:#881c1c;'>KUBA</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align:center; color:#666;'>고려대학교 버디 어시스턴트</p>", unsafe_allow_html=True)
    
    name_input = st.text_input("이름", placeholder="예: 홍길동")
    
    st.markdown("##### 소속 조 선택")
    
    # 1~7조 버튼을 한 행에 7개 배치
    cols = st.columns(7)
    sel_group = None
    
    for i in range(7):
        with cols[i]:
            if st.button(f"{i+1}조", key=f"grp_{i+1}", use_container_width=True):
                sel_group = f"{i+1}조"
    
    # 관리자 로그인
    if name_input == "admin":
        st.markdown("---")
        if st.button("🔐 관리자 로그인", type="primary", use_container_width=True):
            st.session_state['user_name'] = "admin"
            st.session_state['user_group'] = "Admin"
            st.session_state['user_role'] = "admin"
            st.query_params["user"] = "admin"
            st.query_params["group"] = "Admin"
            st.query_params["role"] = "admin"
            st.rerun()

    # 일반/조장 로그인
    if sel_group:
        if name_input.strip():
            role = "leader" if ("조장" in name_input or "부장" in name_input) else "member"
            st.session_state['user_name'] = name_input
            st.session_state['user_group'] = sel_group
            st.session_state['user_role'] = role
            st.query_params["user"] = name_input
            st.query_params["group"] = sel_group
            st.query_params["role"] = role
            st.rerun()
        else:
            st.error("이름을 입력해주세요.")

# === [화면 2] 메인 어플리케이션 ===
else:
    user = st.session_state['user_name']
    group = st.session_state['user_group']
    role = st.session_state['user_role']

    # 탭 구성
    if role == "admin":
        tab_names = ["📅 캘린더", "📢 공식일정", "💾 데이터관리"]
    elif role == "leader":
        tab_names = ["📅 캘린더", "✍️ 활동인증", "🗳️ 일정투표", "👥 조 관리"]
    else:
        tab_names = ["📅 캘린더", "✍️ 활동인증", "🗳️ 일정투표"]
        
    tabs = st.tabs(tab_names)

    # 데이터 로딩
    current_year = datetime.now().year
    view_month = st.session_state['view_month']
    
    df_act = load_csv("activity")
    cal_acts = df_act[df_act["이름"] == user] 
    
    user_data_map = {}
    for _, row in cal_acts.iterrows():
        d = row['날짜']
        if d not in user_data_map: user_data_map[d] = []
        user_data_map[d].append(row)
    
    df_sch = load_csv("schedule")
    schedule_map = {row['날짜']: row['일정명'] for _, row in df_sch.iterrows()}
    
    df_votes = load_csv("votes")
    df_responses = load_csv("vote_responses")

    # ==========================================
    # [Tab 1] 캘린더
    # ==========================================
    with tabs[0]:
        st.markdown("<div class='main-title'>KUBA CALENDAR</div>", unsafe_allow_html=True)
        role_label = "총괄 관리자" if role == "admin" else ("조장/부장" if role == "leader" else "조원")
        st.markdown(f"<div class='sub-title'>{user} | {group} | {role_label}</div>", unsafe_allow_html=True)
        
        # 월 네비게이션 (좌우 배치)
        col_left, col_month, col_right = st.columns([1, 3, 1])
        
        with col_left:
            if st.button("◀", key="prev_m", use_container_width=True):
                if st.session_state['view_month'] > 1:
                    st.session_state['view_month'] -= 1
                    st.rerun()
        
        with col_month:
            st.markdown(f"<div class='month-title'>{current_year}년 {view_month}월</div>", unsafe_allow_html=True)
        
        with col_right:
            if st.button("▶", key="next_m", use_container_width=True):
                if st.session_state['view_month'] < 12:
                    st.session_state['view_month'] += 1
                    st.rerun()
        
        render_calendar(current_year, view_month, user_data_map, schedule_map)
        
        # 범례
        st.markdown("""
        <div class='legend-box'>
            <div class='legend-item'><span class='activity-dot dot-bobjo'></span> 밥조</div>
            <div class='legend-item'><span class='activity-dot dot-mission'></span> 미션</div>
            <div class='legend-item'><span class='activity-dot dot-langex'></span> 랭익</div>
            <div class='legend-item'><span class='activity-dot dot-weekend'></span> 주말 조모임</div>
            <div class='legend-item'><span style='border:2px solid #881c1c; padding:2px 6px; font-size:10px;'>공식일정</span></div>
        </div>
        """, unsafe_allow_html=True)
        
        # 이번 달 활동 목록
        month_str = f"{current_year}-{view_month:02d}"
        monthly_acts = cal_acts[cal_acts['날짜'].astype(str).str.startswith(month_str)]
        
        if not monthly_acts.empty:
            st.markdown("<div class='section-title'>📋 이번 달 활동 기록</div>", unsafe_allow_html=True)
            for _, row in monthly_acts.sort_values("날짜", ascending=False).iterrows():
                st.markdown(f"- **[{row['유형']}]** {row['날짜']} · {row['내용']}")

    # ==========================================
    # [Tab: 활동인증] - 조원/조장용
    # ==========================================
    if role in ["member", "leader"]:
        with tabs[1]:
            st.markdown("#### ✍️ 활동 기록하기")
            with st.form("activity_form"):
                act_type = st.selectbox("활동 유형", ["밥조", "미션", "랭익", "주말 조모임", "기타"])
                act_date = st.date_input("날짜", datetime.now())
                act_members = st.text_input("멤버", placeholder="예: 1조 샘, 6조 다나카, 애슐리")
                act_place = st.text_input("장소", placeholder="예: 안암, 학생식당")
                act_file = st.file_uploader("사진 (선택)", type=['png','jpg'])
                
                if st.form_submit_button("✅ 인증 제출", use_container_width=True):
                    if act_members and act_place:
                        content = f"멤버: {act_members} / 장소: {act_place}"
                        new_row = pd.DataFrame([{
                            "이름": user, "조": group, "날짜": str(act_date),
                            "유형": act_type, "내용": content,
                            "사진": act_file.name if act_file else ""
                        }])
                        df_act = pd.concat([df_act, new_row], ignore_index=True)
                        save_csv("activity", df_act)
                        st.success("제출되었습니다!")
                        st.rerun()
                    else:
                        st.error("멤버와 장소를 모두 입력해주세요.")

    # ==========================================
    # [Tab: 일정투표] - 조원/조장용
    # ==========================================
    if role in ["member", "leader"]:
        vote_tab_idx = 2
        with tabs[vote_tab_idx]:
            st.markdown("#### 🗳️ 조 일정 투표")
            
            # 조장인 경우 투표 생성 기능
            if role == "leader":
                with st.expander("📝 새 투표 만들기", expanded=False):
                    with st.form("create_vote"):
                        vote_title = st.text_input("투표 제목", placeholder="예: 3월 조모임 날짜")
                        
                        st.markdown("**날짜 옵션 선택** (최대 5개)")
                        date_options = []
                        date_cols = st.columns(5)
                        for i in range(5):
                            with date_cols[i]:
                                d = st.date_input(f"옵션{i+1}", value=None, key=f"vote_date_{i}")
                                if d:
                                    date_options.append(str(d))
                        
                        vote_deadline = st.date_input("투표 마감일", value=datetime.now() + timedelta(days=7))
                        
                        if st.form_submit_button("투표 생성", use_container_width=True):
                            if vote_title and len(date_options) >= 2:
                                vote_id = f"{group}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                                new_vote = pd.DataFrame([{
                                    "vote_id": vote_id,
                                    "조": group,
                                    "제목": vote_title,
                                    "날짜옵션": ",".join(date_options),
                                    "마감일": str(vote_deadline),
                                    "생성자": user,
                                    "생성일": str(datetime.now().date())
                                }])
                                df_votes = pd.concat([df_votes, new_vote], ignore_index=True)
                                save_csv("votes", df_votes)
                                st.success("투표가 생성되었습니다!")
                                st.rerun()
                            else:
                                st.error("제목과 최소 2개의 날짜 옵션이 필요합니다.")
            
            # 우리 조 투표 목록
            st.markdown("<div class='section-title'>📊 진행 중인 투표</div>", unsafe_allow_html=True)
            my_votes = df_votes[df_votes["조"] == group]
            
            if my_votes.empty:
                st.info("현재 진행 중인 투표가 없습니다.")
            else:
                for _, vote in my_votes.iterrows():
                    vote_id = vote['vote_id']
                    deadline = datetime.strptime(vote['마감일'], '%Y-%m-%d').date()
                    is_expired = datetime.now().date() > deadline
                    
                    st.markdown(f"<div class='vote-container'>", unsafe_allow_html=True)
                    st.markdown(f"### 📌 {vote['제목']}")
                    st.markdown(f"마감일: **{vote['마감일']}** {'🔴 마감됨' if is_expired else '🟢 진행중'}")
                        
                        date_options = vote['날짜옵션'].split(",")
                        
                        vote_resp = df_responses[df_responses["vote_id"] == vote_id]
                        
                        st.markdown("**투표 현황:**")
                        for opt in date_options:
                            count = len(vote_resp[vote_resp["선택날짜"] == opt])
                            voters = vote_resp[vote_resp["선택날짜"] == opt]["이름"].tolist()
                            voter_str = ", ".join(voters) if voters else "없음"
                            st.markdown(f"- **{opt}**: {count}표 ({voter_str})")
                        
                        my_vote = vote_resp[vote_resp["이름"] == user]
                        
                        if not is_expired:
                            if my_vote.empty:
                                st.markdown("---")
                                selected = st.radio(
                                    "선택하세요:",
                                    date_options,
                                    key=f"vote_sel_{vote_id}",
                                    horizontal=True
                                )
                                if st.button("투표하기", key=f"vote_btn_{vote_id}", use_container_width=True):
                                    new_resp = pd.DataFrame([{
                                        "vote_id": vote_id,
                                        "이름": user,
                                        "선택날짜": selected,
                                        "투표일": str(datetime.now().date())
                                    }])
                                    df_responses = pd.concat([df_responses, new_resp], ignore_index=True)
                                    save_csv("vote_responses", df_responses)
                                    st.success("투표 완료!")
                                    st.rerun()
                            else:
                                st.success(f"✅ 이미 투표함: {my_vote.iloc[0]['선택날짜']}")
                        
                        st.markdown("</div>", unsafe_allow_html=True)
                        st.markdown("<br>", unsafe_allow_html=True)

    # ==========================================
    # [Tab: 조 관리] - 조장 전용
    # ==========================================
    if role == "leader":
        with tabs[3]:
            st.markdown(f"#### 👥 {group} 관리")
            
            my_group_df = df_act[df_act["조"] == group]
            
            st.markdown("##### 📊 조원 활동 현황")
            if not my_group_df.empty:
                st.write(f"총 {len(my_group_df)}건의 활동 기록")
                st.dataframe(my_group_df[["이름", "날짜", "유형", "내용"]], use_container_width=True)
                
                csv = my_group_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"📥 {group} 활동내역 다운로드",
                    csv,
                    f"kuba_{group}_activity.csv",
                    use_container_width=True
                )
            else:
                st.info("아직 활동 기록이 없습니다.")

    # ==========================================
    # [Role: ADMIN] 관리자 기능
    # ==========================================
    if role == "admin":
        with tabs[1]:
            st.markdown("#### 📢 공식 일정 등록")
            st.info("여기서 등록하면 모든 조원의 달력에 빨간 테두리로 표시됩니다.")
            
            with st.form("admin_schedule"):
                s_date = st.date_input("날짜")
                s_title = st.text_input("일정명", placeholder="예: OT, 고연전")
                if st.form_submit_button("등록", use_container_width=True):
                    new_sch = pd.DataFrame([{"날짜": str(s_date), "일정명": s_title}])
                    df_sch = pd.concat([df_sch, new_sch], ignore_index=True)
                    save_csv("schedule", df_sch)
                    st.success("등록 완료!")
                    st.rerun()
            
            if not df_sch.empty:
                st.markdown("##### 등록된 일정")
                st.dataframe(df_sch, use_container_width=True)

        with tabs[2]:
            st.markdown("#### 💾 전체 데이터 관리")
            st.write(f"총 활동 기록: {len(df_act)}건")
            
            sel_grp = st.selectbox("조별 필터", ["전체"] + [f"{i}조" for i in range(1, 8)])
            
            down_df = df_act if sel_grp == "전체" else df_act[df_act["조"] == sel_grp]
            
            if not down_df.empty:
                st.dataframe(down_df, use_container_width=True)
                csv = down_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"📥 {sel_grp} 데이터 다운로드",
                    csv,
                    f"kuba_{sel_grp}_data.csv",
                    use_container_width=True
                )

    # ==========================================
    # 로그아웃 버튼 (맨 아래 중앙)
    # ==========================================
    st.markdown("<br><br><br>", unsafe_allow_html=True)
    col_l, col_c, col_r = st.columns([1, 2, 1])
    with col_c:
        if st.button("🚪 로그아웃", key="logout_btn", use_container_width=True):
            logout()
