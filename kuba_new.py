"""
KUBA 캘린더 메인 애플리케이션
고려대학교 버디 어시스턴트 - 캘린더 및 활동 관리 시스템
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta

# 모듈 임포트
from styles import apply_styles
from database import load_csv, save_csv
from calendar_utils import render_calendar
from auth import init_session, is_logged_in, render_login_page, logout

# 색상 테마 정의
COLOR_THEMES = {
    "기본": {"class": "", "color": "#881c1c"},
    "핑크": {"class": "theme-pink", "color": "#e64980"},
    "블랙": {"class": "theme-black", "color": "#212529"},
    "하늘": {"class": "theme-sky", "color": "#1c7ed6"},
    "민트": {"class": "theme-mint", "color": "#0ca678"},
    "라벤더": {"class": "theme-lavender", "color": "#7048e8"},
    "피치": {"class": "theme-peach", "color": "#f76707"},
    "그레이": {"class": "theme-gray", "color": "#495057"},
}

# 스타일 적용
apply_styles()

# 세션 초기화
init_session()

# 색상 테마 세션 초기화
if 'color_theme' not in st.session_state:
    st.session_state['color_theme'] = "기본"

# 선택된 날짜 세션
if 'selected_date' not in st.session_state:
    st.session_state['selected_date'] = None

# ==========================================
# 로그인 화면
# ==========================================
if not is_logged_in():
    render_login_page()

# ==========================================
# 메인 애플리케이션
# ==========================================
else:
    user = st.session_state['user_name']
    group = st.session_state['user_group']
    role = st.session_state['user_role']

    # 탭 구성 (전체일정 탭 추가)
    if role == "admin":
        tab_names = ["📅 캘린더", "📋 전체일정", "📢 공식일정", "💾 데이터관리"]
    elif role == "leader":
        tab_names = ["📅 캘린더", "📋 전체일정", "✍️ 활동인증", "📊 조일정", "👥 조관리"]
    else:
        tab_names = ["📅 캘린더", "📋 전체일정", "✍️ 활동인증", "📊 조일정"]
        
    tabs = st.tabs(tab_names)

    # 데이터 로딩
    current_year = datetime.now().year
    view_month = st.session_state['view_month']
    
    df_act = load_csv("activity")
    cal_acts = df_act[df_act["이름"] == user] 
    
    user_data_map = {}
    for _, row in cal_acts.iterrows():
        d = row['날짜']
        if d not in user_data_map:
            user_data_map[d] = []
        user_data_map[d].append(row)
    
    df_sch = load_csv("schedule")
    
    # schedule_map: 기간을 지원하여 각 날짜에 일정명 매핑
    schedule_map = {}
    schedule_details = {}  # 상세 정보 저장
    for _, row in df_sch.iterrows():
        if '시작일' in df_sch.columns and pd.notna(row.get('시작일')):
            start = row['시작일']
            end = row.get('종료일', start) if pd.notna(row.get('종료일')) else start
            name = row['일정명']
            
            try:
                s_date = datetime.strptime(str(start), '%Y-%m-%d')
                e_date = datetime.strptime(str(end), '%Y-%m-%d')
                current = s_date
                while current <= e_date:
                    date_str = current.strftime('%Y-%m-%d')
                    schedule_map[date_str] = name
                    schedule_details[date_str] = row.to_dict()
                    current += timedelta(days=1)
            except:
                schedule_map[str(start)] = name
        elif '날짜' in df_sch.columns:
            schedule_map[str(row['날짜'])] = row['일정명']
    
    df_votes = load_csv("votes")
    df_responses = load_csv("vote_responses")
    
    # 출석 데이터 로딩
    df_attendance = load_csv("attendance") if "attendance" in load_csv.__code__.co_varnames else pd.DataFrame()

    # ==========================================
    # [Tab 1] 캘린더
    # ==========================================
    with tabs[0]:
        # 색상 테마 적용
        theme_class = COLOR_THEMES[st.session_state['color_theme']]['class']
        if theme_class:
            st.markdown(f"<div class='{theme_class}'>", unsafe_allow_html=True)
        
        st.markdown("<div class='main-title'>KUBA CALENDAR</div>", unsafe_allow_html=True)
        role_label = "총괄 관리자" if role == "admin" else ("조장/부장" if role == "leader" else "조원")
        st.markdown(f"<div class='sub-title'>{user} | {group} | {role_label}</div>", unsafe_allow_html=True)
        
        # 색상 선택
        st.markdown("**테마 색상**")
        color_cols = st.columns(8)
        for i, (name, info) in enumerate(COLOR_THEMES.items()):
            with color_cols[i]:
                if st.button("●", key=f"color_{name}", help=name, 
                           use_container_width=True):
                    st.session_state['color_theme'] = name
                    st.rerun()
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # 월 네비게이션 (← 2026년 1월 → 형식)
        col_left, col_month, col_right = st.columns([1, 4, 1])
        
        with col_left:
            if st.button("←", key="prev_m", use_container_width=True):
                if st.session_state['view_month'] > 1:
                    st.session_state['view_month'] -= 1
                    st.rerun()
        
        with col_month:
            st.markdown(f"<div class='month-title'>{current_year}년 {view_month}월</div>", unsafe_allow_html=True)
        
        with col_right:
            if st.button("→", key="next_m", use_container_width=True):
                if st.session_state['view_month'] < 12:
                    st.session_state['view_month'] += 1
                    st.rerun()
        
        render_calendar(current_year, view_month, user_data_map, schedule_map)
        
        # 날짜 선택하여 상세보기
        st.markdown("---")
        st.markdown("**📍 날짜별 상세보기**")
        selected_date = st.date_input("날짜 선택", value=datetime.now(), key="detail_date")
        selected_date_str = str(selected_date)
        
        # 해당 날짜 활동 표시
        if selected_date_str in user_data_map:
            st.markdown(f"**{selected_date_str} 활동 내역:**")
            for act in user_data_map[selected_date_str]:
                with st.container():
                    col1, col2 = st.columns([5, 1])
                    with col1:
                        st.markdown(f"""
                        <div class='activity-detail-modal'>
                            <strong>[{act['유형']}]</strong><br>
                            {act['내용']}
                        </div>
                        """, unsafe_allow_html=True)
                    with col2:
                        # 삭제 버튼
                        act_idx = df_act[(df_act['이름'] == user) & 
                                        (df_act['날짜'] == selected_date_str) & 
                                        (df_act['유형'] == act['유형'])].index
                        if len(act_idx) > 0:
                            if st.button("🗑️", key=f"del_cal_{act_idx[0]}"):
                                df_act = df_act.drop(act_idx[0])
                                save_csv("activity", df_act)
                                st.success("삭제됨")
                                st.rerun()
        else:
            st.info(f"{selected_date_str}에 기록된 활동이 없습니다.")
        
        # 공식 일정 표시
        if selected_date_str in schedule_map:
            st.markdown(f"**📢 공식 일정:** {schedule_map[selected_date_str]}")
            if selected_date_str in schedule_details:
                detail = schedule_details[selected_date_str]
                if detail.get('시작시간'):
                    st.caption(f"시간: {detail['시작시간'][:5]} ~ {detail.get('종료시간', '')[:5] if detail.get('종료시간') else ''}")
                if detail.get('지각마감'):
                    st.caption(f"지각 마감: {detail['지각마감'][:5]}")
        
        # 범례
        st.markdown("""
        <div class='legend-box'>
            <div class='legend-item'><span class='activity-dot dot-bobjo'></span> 밥조</div>
            <div class='legend-item'><span class='activity-dot dot-mission'></span> 미션</div>
            <div class='legend-item'><span class='activity-dot dot-langex'></span> 랭익</div>
            <div class='legend-item'><span class='activity-dot dot-weekend'></span> 주말 조모임</div>
            <div class='legend-item'><span style='border:2px solid #881c1c; padding:2px 6px; font-size:10px; color:#881c1c;'>공식일정</span></div>
        </div>
        """, unsafe_allow_html=True)
        
        # 통계
        month_str = f"{current_year}-{view_month:02d}"
        monthly_acts = cal_acts[cal_acts['날짜'].astype(str).str.startswith(month_str)]
        
        bobjo_count = len(monthly_acts[monthly_acts['유형'] == '밥조'])
        weekend_count = len(cal_acts[cal_acts['유형'] == '주말 조모임'])
        official_count = len([d for d in schedule_map.keys() if d in user_data_map])
        
        st.markdown(f"""
        <div class='stats-container'>
            <div class='stat-box'>
                <div class='stat-label'>이번 달 밥조</div>
                <div class='stat-value'>{bobjo_count}</div>
            </div>
            <div class='stat-box'>
                <div class='stat-label'>전체 주말모임</div>
                <div class='stat-value'>{weekend_count}</div>
            </div>
            <div class='stat-box'>
                <div class='stat-label'>공식행사 참여</div>
                <div class='stat-value'>{official_count}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        # 이번 달 활동 목록 (삭제 기능 포함)
        if not monthly_acts.empty:
            st.markdown("<div class='section-title'>📋 이번 달 활동 기록</div>", unsafe_allow_html=True)
            for idx, row in monthly_acts.sort_values("날짜", ascending=False).iterrows():
                col1, col2 = st.columns([6, 1])
                with col1:
                    st.markdown(f"**[{row['유형']}]** {row['날짜']} · {row['내용']}")
                with col2:
                    if st.button("🗑️", key=f"del_month_{idx}"):
                        df_act = df_act.drop(idx)
                        save_csv("activity", df_act)
                        st.rerun()
        
        if theme_class:
            st.markdown("</div>", unsafe_allow_html=True)

    # ==========================================
    # [Tab 2] 전체 일정 - 월별 스크롤
    # ==========================================
    with tabs[1]:
        st.markdown("#### 📋 전체 활동 기록")
        st.markdown("월별로 모든 활동을 확인하세요.")
        
        # 월별로 그룹화
        all_my_acts = df_act[df_act["이름"] == user].copy()
        
        if not all_my_acts.empty:
            all_my_acts['월'] = pd.to_datetime(all_my_acts['날짜']).dt.month
            all_my_acts = all_my_acts.sort_values('날짜', ascending=False)
            
            for month in range(1, 13):
                month_data = all_my_acts[all_my_acts['월'] == month]
                if not month_data.empty:
                    st.markdown(f"<div class='month-header'>{month}월</div>", unsafe_allow_html=True)
                    for idx, row in month_data.iterrows():
                        col1, col2 = st.columns([6, 1])
                        with col1:
                            st.markdown(f"""
                            <div class='activity-list-item'>
                                <strong>[{row['유형']}]</strong> {row['날짜']}<br>
                                <span style='color:#666;'>{row['내용']}</span>
                            </div>
                            """, unsafe_allow_html=True)
                        with col2:
                            if st.button("🗑️", key=f"del_all_{idx}"):
                                df_act = df_act.drop(idx)
                                save_csv("activity", df_act)
                                st.rerun()
            
            # 통계 요약
            st.markdown("---")
            st.markdown("<div class='section-title'>📊 전체 통계</div>", unsafe_allow_html=True)
            
            total_bobjo = len(all_my_acts[all_my_acts['유형'] == '밥조'])
            total_langex = len(all_my_acts[all_my_acts['유형'] == '랭익'])
            total_weekend = len(all_my_acts[all_my_acts['유형'] == '주말 조모임'])
            total_mission = len(all_my_acts[all_my_acts['유형'] == '미션'])
            total_official = len([d for d in schedule_map.keys() if d in user_data_map])
            
            stat_cols = st.columns(5)
            with stat_cols[0]:
                st.metric("밥조", total_bobjo)
            with stat_cols[1]:
                st.metric("랭익", total_langex)
            with stat_cols[2]:
                st.metric("조모임", total_weekend)
            with stat_cols[3]:
                st.metric("미션", total_mission)
            with stat_cols[4]:
                st.metric("공식행사", total_official)
        else:
            st.info("아직 활동 기록이 없습니다.")

    # ==========================================
    # [Tab: 활동인증] - 조원/조장용
    # ==========================================
    if role in ["member", "leader"]:
        with tabs[2]:
            st.markdown("#### ✍️ 활동 기록하기")
            
            with st.form("activity_form"):
                act_type = st.selectbox("활동 유형", ["밥조", "미션", "랭익", "주말 조모임", "기타"])
                act_date = st.date_input("날짜", datetime.now())
                act_members = st.text_input("멤버", placeholder="예: 1조 샘, 6조 다나카, 애슐리")
                act_place = st.text_input("장소", placeholder="예: 안암, 학생식당")
                
                st.markdown("**📷 사진 업로드**")
                act_file = st.file_uploader("인증 사진을 선택하세요", type=['png', 'jpg', 'jpeg'], 
                                           help="PNG, JPG 파일만 가능합니다")
                
                if act_file:
                    st.image(act_file, caption="업로드된 사진", use_container_width=True)
                
                if st.form_submit_button("인증 제출", type="primary", use_container_width=True):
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
            
            # 공식행사 출석체크
            st.markdown("---")
            st.markdown("#### 📍 공식행사 출석체크")
            
            # 오늘 또는 예정된 공식행사
            today_str = datetime.now().strftime('%Y-%m-%d')
            if today_str in schedule_map:
                event_name = schedule_map[today_str]
                st.success(f"오늘의 공식행사: **{event_name}**")
                
                if st.button("✅ 출석체크", type="primary", use_container_width=True):
                    check_time = datetime.now().strftime('%H:%M:%S')
                    st.success(f"출석 완료! 체크 시간: {check_time}")
                    # 출석 기록 저장 로직 추가 가능
            else:
                st.info("오늘 예정된 공식행사가 없습니다.")
            
            # 내 활동 기록 (삭제 기능)
            st.markdown("<div class='section-title'>📝 내 활동 기록</div>", unsafe_allow_html=True)
            
            my_acts = df_act[df_act["이름"] == user].sort_values("날짜", ascending=False)
            
            if my_acts.empty:
                st.info("아직 활동 기록이 없습니다.")
            else:
                for idx, row in my_acts.iterrows():
                    col1, col2 = st.columns([5, 1])
                    with col1:
                        st.markdown(f"""
                        <div class='activity-item'>
                            <div class='activity-item-title'>[{row['유형']}] {row['날짜']}</div>
                            <div class='activity-item-content'>{row['내용']}</div>
                        </div>
                        """, unsafe_allow_html=True)
                    with col2:
                        if st.button("🗑️", key=f"del_act_{idx}", help="삭제"):
                            df_act = df_act.drop(idx)
                            save_csv("activity", df_act)
                            st.success("삭제되었습니다.")
                            st.rerun()

    # ==========================================
    # [Tab: 조일정] - 조원/조장용 (투표 시스템)
    # ==========================================
    if role in ["member", "leader"]:
        vote_tab_idx = 3
        with tabs[vote_tab_idx]:
            st.markdown("#### 📊 조 일정 관리")
            
            # 조장인 경우 투표 생성 기능
            if role == "leader":
                with st.expander("➕ 새 투표 만들기", expanded=False):
                    st.markdown("""
                    **투표 유형 선택**
                    - 달력형: 여러 날짜 중 선택
                    - 시간대형: 같은 날 여러 시간 중 선택
                    """)
                    
                    vote_type = st.radio("투표 유형", ["달력형", "시간대형"], horizontal=True)
                    
                    with st.form("create_vote"):
                        vote_title = st.text_input("투표 제목", placeholder="예: 3월 조모임 날짜")
                        
                        date_options = []
                        
                        if vote_type == "달력형":
                            st.markdown("**날짜 옵션**")
                            num_dates = st.slider("날짜 수", 2, 7, 3)
                            
                            date_cols = st.columns(min(num_dates, 4))
                            for i in range(num_dates):
                                with date_cols[i % 4]:
                                    d = st.date_input(
                                        f"옵션 {i+1}", 
                                        value=datetime.now() + timedelta(days=i*7),
                                        key=f"vote_date_{i}"
                                    )
                                    if d:
                                        date_options.append(str(d))
                        else:
                            base_date = st.date_input("날짜", datetime.now())
                            st.markdown("**시간대 옵션**")
                            time_opts = st.text_input("시간대 입력 (쉼표로 구분)", 
                                                     placeholder="예: 10:00, 14:00, 18:00")
                            if time_opts:
                                for t in time_opts.split(","):
                                    date_options.append(f"{base_date} {t.strip()}")
                        
                        vote_deadline = st.date_input("투표 마감일", value=datetime.now() + timedelta(days=7))
                        allow_multiple = st.checkbox("복수 선택 허용")
                        
                        if st.form_submit_button("투표 생성", type="primary", use_container_width=True):
                            if vote_title and len(date_options) >= 2:
                                vote_id = f"{group}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                                new_vote = pd.DataFrame([{
                                    "vote_id": vote_id,
                                    "조": group,
                                    "제목": vote_title,
                                    "날짜옵션": ",".join(date_options),
                                    "마감일": str(vote_deadline),
                                    "생성자": user,
                                    "생성일": str(datetime.now().date()),
                                    "복수선택": allow_multiple
                                }])
                                df_votes = pd.concat([df_votes, new_vote], ignore_index=True)
                                save_csv("votes", df_votes)
                                st.success("투표가 생성되었습니다!")
                                st.rerun()
                            else:
                                st.error("제목과 최소 2개의 옵션이 필요합니다.")
            
            # 우리 조 투표 목록
            st.markdown("<div class='section-title'>진행 중인 투표</div>", unsafe_allow_html=True)
            my_votes = df_votes[df_votes["조"] == group]
            
            if my_votes.empty:
                st.info("현재 진행 중인 투표가 없습니다.")
            else:
                for v_idx, vote in my_votes.iterrows():
                    vote_id = vote['vote_id']
                    deadline = datetime.strptime(vote['마감일'], '%Y-%m-%d').date()
                    is_expired = datetime.now().date() > deadline
                    
                    with st.container():
                        st.markdown(f"<div class='vote-container'>", unsafe_allow_html=True)
                        
                        # 투표 제목과 삭제 버튼
                        col_title, col_del = st.columns([5, 1])
                        with col_title:
                            st.markdown(f"### {vote['제목']}")
                        with col_del:
                            if role == "leader":
                                if st.button("🗑️", key=f"del_vote_{v_idx}", help="투표 삭제"):
                                    df_votes = df_votes.drop(v_idx)
                                    df_responses = df_responses[df_responses["vote_id"] != vote_id]
                                    save_csv("votes", df_votes)
                                    save_csv("vote_responses", df_responses)
                                    st.success("투표가 삭제되었습니다.")
                                    st.rerun()
                        
                        status_text = "마감됨" if is_expired else "진행중"
                        status_color = "#e03131" if is_expired else "#2f9e44"
                        st.markdown(f"마감일: **{vote['마감일']}** <span style='color:{status_color}; font-weight:600;'>{status_text}</span>", unsafe_allow_html=True)
                        
                        date_options = vote['날짜옵션'].split(",")
                        vote_resp = df_responses[df_responses["vote_id"] == vote_id]
                        
                        # 투표 현황 시각화
                        st.markdown("**투표 현황:**")
                        max_votes = max([len(vote_resp[vote_resp["선택날짜"] == opt]) for opt in date_options]) if not vote_resp.empty else 1
                        
                        for opt in date_options:
                            count = len(vote_resp[vote_resp["선택날짜"] == opt])
                            voters = vote_resp[vote_resp["선택날짜"] == opt]["이름"].tolist()
                            pct = int((count / max_votes) * 100) if max_votes > 0 else 0
                            
                            st.markdown(f"**{opt}** ({count}표)")
                            st.progress(pct / 100)
                            if voters:
                                st.caption(f"👥 {', '.join(voters)}")
                        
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
                                if st.button("투표하기", key=f"vote_btn_{vote_id}", type="primary", use_container_width=True):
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
                                st.success(f"✅ 내 선택: {my_vote.iloc[0]['선택날짜']}")
                        
                        st.markdown("</div>", unsafe_allow_html=True)

    # ==========================================
    # [Tab: 조 관리] - 조장 전용
    # ==========================================
    if role == "leader":
        with tabs[4]:
            st.markdown(f"#### 👥 {group} 관리")
            
            # 조원 출석 관리
            st.markdown("##### 📍 출석 관리")
            
            # 공식행사 목록
            if not df_sch.empty:
                for sch_idx, sch in df_sch.iterrows():
                    sch_name = sch.get('일정명', sch.get('일정명', ''))
                    sch_date = sch.get('시작일', sch.get('날짜', ''))
                    
                    with st.expander(f"📌 {sch_name} ({sch_date})", expanded=False):
                        # 출석 현황 요약
                        st.markdown(f"**{sch_name}** {sch_date}")
                        
                        # 조원 출석 체크 (예시 데이터)
                        my_group_members = df_act[df_act["조"] == group]["이름"].unique()
                        
                        present_count = 0
                        late_count = 0
                        absent_count = len(my_group_members)
                        
                        st.markdown(f"참석 {present_count}명 | 지각 {late_count}명 | 불참 {absent_count}명")
                        
                        # 개별 출석 체크
                        for member in my_group_members:
                            col1, col2, col3 = st.columns([2, 2, 1])
                            with col1:
                                st.write(member)
                            with col2:
                                status = st.selectbox(
                                    "상태",
                                    ["미확인", "참석", "지각", "불참"],
                                    key=f"att_{sch_idx}_{member}"
                                )
                            with col3:
                                st.write("--:--")
            
            st.markdown("---")
            
            # 조원 활동 현황
            my_group_df = df_act[df_act["조"] == group]
            
            st.markdown("##### 📊 조원 활동 현황")
            if not my_group_df.empty:
                st.write(f"총 **{len(my_group_df)}**건의 활동 기록")
                st.dataframe(my_group_df[["이름", "날짜", "유형", "내용"]], use_container_width=True)
                
                csv = my_group_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"📥 {group} 활동내역 다운로드",
                    csv,
                    f"kuba_{group}_activity.csv",
                    type="primary",
                    use_container_width=True
                )
            else:
                st.info("아직 활동 기록이 없습니다.")

    # ==========================================
    # [Role: ADMIN] 관리자 기능
    # ==========================================
    if role == "admin":
        with tabs[2]:
            st.markdown("#### 📢 공식 일정 등록")
            st.info("등록된 일정은 모든 조원의 달력에 빨간 테두리로 표시됩니다.")
            
            with st.form("admin_schedule"):
                s_title = st.text_input("일정명", placeholder="예: OT, 고연전, 입실렌티")
                
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    s_start = st.date_input("시작일", datetime.now())
                with col_d2:
                    s_end = st.date_input("종료일", datetime.now())
                
                st.markdown("**⏰ 시간 설정**")
                col_t1, col_t2 = st.columns(2)
                with col_t1:
                    s_start_time = st.time_input("행사 시작", value=None)
                with col_t2:
                    s_end_time = st.time_input("행사 종료", value=None)
                
                st.markdown("**📍 출결 기준**")
                col_l1, col_l2 = st.columns(2)
                with col_l1:
                    s_late_time = st.time_input("지각 기준 시간", value=None, 
                                               help="이 시간 이후 체크하면 지각")
                with col_l2:
                    s_absent_time = st.time_input("불참 기준 시간", value=None,
                                                 help="이 시간까지 체크 없으면 불참")
                
                if st.form_submit_button("일정 등록", type="primary", use_container_width=True):
                    if s_title and s_start and s_end:
                        new_sch = pd.DataFrame([{
                            "일정명": s_title,
                            "시작일": str(s_start),
                            "종료일": str(s_end),
                            "시작시간": str(s_start_time) if s_start_time else "",
                            "종료시간": str(s_end_time) if s_end_time else "",
                            "지각마감": str(s_late_time) if s_late_time else "",
                            "불참기준": str(s_absent_time) if s_absent_time else ""
                        }])
                        df_sch = pd.concat([df_sch, new_sch], ignore_index=True)
                        save_csv("schedule", df_sch)
                        st.success("등록 완료!")
                        st.rerun()
                    else:
                        st.error("일정명과 날짜를 입력해주세요.")
            
            if not df_sch.empty:
                st.markdown("##### 📋 등록된 일정")
                for idx, row in df_sch.iterrows():
                    with st.container():
                        col1, col2 = st.columns([5, 1])
                        with col1:
                            start_d = row.get('시작일', row.get('날짜', ''))
                            end_d = row.get('종료일', '')
                            date_str = f"{start_d}" if start_d == end_d or not end_d else f"{start_d} ~ {end_d}"
                            
                            time_info = ""
                            if row.get('시작시간') and str(row.get('시작시간')) != 'nan':
                                time_info += f" ({str(row['시작시간'])[:5]}"
                                if row.get('종료시간') and str(row.get('종료시간')) != 'nan':
                                    time_info += f"~{str(row['종료시간'])[:5]}"
                                time_info += ")"
                            
                            st.markdown(f"**{row['일정명']}**")
                            st.caption(f"📅 {date_str}{time_info}")
                            
                            if row.get('지각마감') and str(row.get('지각마감')) != 'nan':
                                st.caption(f"⚠️ 지각: {str(row['지각마감'])[:5]} 이후")
                            if row.get('불참기준') and str(row.get('불참기준')) != 'nan':
                                st.caption(f"❌ 불참: {str(row['불참기준'])[:5]} 까지 미체크")
                        with col2:
                            if st.button("🗑️", key=f"del_sch_{idx}"):
                                df_sch = df_sch.drop(idx)
                                save_csv("schedule", df_sch)
                                st.rerun()
                        st.markdown("---")

        with tabs[3]:
            st.markdown("#### 💾 전체 데이터 관리")
            st.write(f"총 활동 기록: **{len(df_act)}**건")
            
            sel_grp = st.selectbox("조별 필터", ["전체"] + [f"{i}조" for i in range(1, 8)])
            
            down_df = df_act if sel_grp == "전체" else df_act[df_act["조"] == sel_grp]
            
            if not down_df.empty:
                st.dataframe(down_df, use_container_width=True)
                csv = down_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"📥 {sel_grp} 데이터 다운로드",
                    csv,
                    f"kuba_{sel_grp}_data.csv",
                    type="primary",
                    use_container_width=True
                )

    # ==========================================
    # 로그아웃 버튼 (맨 아래 중앙)
    # ==========================================
    st.markdown("<br><br>", unsafe_allow_html=True)
    col_l, col_c, col_r = st.columns([1, 2, 1])
    with col_c:
        if st.button("🚪 로그아웃", key="logout_btn", use_container_width=True):
            logout()
