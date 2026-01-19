"""
KUBA 캘린더 메인 애플리케이션
고려대학교 버디 어시스턴트 - 캘린더 및 활동 관리 시스템
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta

# 모듈 임포트
from styles import apply_styles, render_dark_mode_toggle
from database import load_csv, save_csv
from calendar_utils import render_calendar
from auth import init_session, is_logged_in, render_login_page, logout

# 세션 초기화 (스타일 전에 해야 다크모드 상태 확인 가능)
init_session()

# 스타일 적용
apply_styles()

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

    # 탭 구성
    if role == "admin":
        tab_names = ["📅 캘린더", "� 전체일정", "📢 공식일정", "💾 데이터관리"]
    elif role == "leader":
        tab_names = ["📅 캘린더", "📋 전체일정", "✍️ 활동인증", "🗓️ 조일정", "👥 조원관리"]
    else:
        tab_names = ["📅 캘린더", "📋 전체일정", "✍️ 활동인증", "🗓️ 조일정"]
        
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
    for _, row in df_sch.iterrows():
        # 새 형식 (시작일, 종료일) 또는 기존 형식 (날짜)
        if '시작일' in row and pd.notna(row.get('시작일')):
            start = row['시작일']
            end = row.get('종료일', start) if pd.notna(row.get('종료일')) else start
            name = row['일정명']
            
            # 기간 내 모든 날짜에 일정명 추가
            try:
                s_date = datetime.strptime(str(start), '%Y-%m-%d')
                e_date = datetime.strptime(str(end), '%Y-%m-%d')
                current = s_date
                while current <= e_date:
                    date_str = current.strftime('%Y-%m-%d')
                    schedule_map[date_str] = name
                    current += timedelta(days=1)
            except:
                schedule_map[str(start)] = name
        elif '날짜' in row:
            schedule_map[str(row['날짜'])] = row['일정명']
    
    df_votes = load_csv("votes")
    df_responses = load_csv("vote_responses")

    # ==========================================
    # [Tab 1] 캘린더
    # ==========================================
    with tabs[0]:
        # 다크모드 토글
        render_dark_mode_toggle()
        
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
            <div class='legend-item'><span style='border:2px solid #881c1c; padding:2px 6px; font-size:10px; color:#881c1c;'>공식일정</span></div>
        </div>
        """, unsafe_allow_html=True)
        
        # 통계
        month_str = f"{current_year}-{view_month:02d}"
        monthly_acts = cal_acts[cal_acts['날짜'].astype(str).str.startswith(month_str)]
        
        # 이번 달 밥조 횟수
        bobjo_count = len(monthly_acts[monthly_acts['유형'] == '밥조'])
        
        # 전체 주말 조모임 참여 횟수
        weekend_count = len(cal_acts[cal_acts['유형'] == '주말 조모임'])
        
        # 공식행사 참여 횟수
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
        
        # 함께 활동한 사람 통계
        with st.expander("함께 활동한 사람 통계"):
            all_partners = []
            for _, row in cal_acts.iterrows():
                content = row.get('내용', '')
                if '멤버:' in content:
                    members_part = content.split('멤버:')[1].split('/')[0].strip()
                    partners = [p.strip() for p in members_part.split(',') if p.strip()]
                    all_partners.extend(partners)
            
            if all_partners:
                from collections import Counter
                partner_counts = Counter(all_partners)
                sorted_partners = partner_counts.most_common(5)
                
                st.markdown("**가장 많이 함께한 멤버 Top 5**")
                for i, (partner, count) in enumerate(sorted_partners, 1):
                    st.markdown(f"{i}. **{partner}** - {count}회")
            else:
                st.caption("활동 기록이 없습니다.")
        
        # 이번 달 활동 목록
        if not monthly_acts.empty:
            st.markdown("<div class='section-title'>이번 달 활동 기록</div>", unsafe_allow_html=True)
            for _, row in monthly_acts.sort_values("날짜", ascending=False).iterrows():
                st.markdown(f"- **[{row['유형']}]** {row['날짜']} · {row['내용']}")

    # ==========================================
    # [Tab 2] 전체 일정 (모든 사용자)
    # ==========================================
    with tabs[1]:
        st.markdown("#### 전체 활동 일정")
        st.markdown("월별로 활동 기록을 확인하세요. 대표 사진과 함께한 멤버를 볼 수 있습니다.")
        
        # 본인 또는 조장이면 조 전체, 아니면 본인만
        if role == "leader":
            view_df = df_act[df_act["조"] == group]
            st.info(f"{group} 전체 활동을 확인합니다.")
        else:
            view_df = df_act[df_act["이름"] == user]
        
        # 2월 ~ 6월 탭
        for month in range(2, 7):
            month_str = f"{current_year}-{month:02d}"
            month_acts = view_df[view_df["날짜"].astype(str).str.startswith(month_str)]
            
            with st.expander(f"📆 {month}월 ({len(month_acts)}건)", expanded=(month == datetime.now().month)):
                if month_acts.empty:
                    st.caption("이 달의 활동 기록이 없습니다.")
                else:
                    for idx, row in month_acts.sort_values("날짜", ascending=False).iterrows():
                        with st.container():
                            st.markdown(f"""
                            <div class='activity-item'>
                                <div class='activity-item-title'>[{row['유형']}] {row['날짜']} - {row['이름']}</div>
                                <div class='activity-item-content'>{row['내용']}</div>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            # 사진이 있으면 표시
                            if row.get('사진') and str(row['사진']).strip():
                                import os
                                photo_path = f"/home/gksdm/kubaweb/{row['사진']}"
                                if os.path.exists(photo_path):
                                    st.image(photo_path, width=200, caption=f"{row['날짜']} 활동 사진")
                        st.markdown("---")

    # ==========================================
    # [Tab: 활동인증] - 조원/조장용
    # ==========================================
    if role in ["member", "leader"]:
        with tabs[2]:
            st.markdown("#### 활동 기록하기")
            
            # 수정 모드 확인
            edit_mode = st.session_state.get('edit_act_idx')
            
            if edit_mode is not None:
                # 수정 폼
                edit_row = df_act.loc[edit_mode]
                st.markdown(f"**[수정 중] {edit_row['날짜']} - {edit_row['유형']}**")
                
                with st.form("edit_activity_form"):
                    edit_type = st.selectbox("활동 유형", ["밥조", "미션", "랭익", "주말 조모임", "기타"], 
                                            index=["밥조", "미션", "랭익", "주말 조모임", "기타"].index(edit_row['유형']))
                    edit_date = st.date_input("날짜", datetime.strptime(str(edit_row['날짜']), '%Y-%m-%d'))
                    
                    # 기존 내용 파싱
                    old_content = edit_row['내용']
                    old_members = ""
                    old_place = ""
                    if "멤버:" in old_content and "/ 장소:" in old_content:
                        parts = old_content.split(" / 장소:")
                        old_members = parts[0].replace("멤버: ", "")
                        old_place = parts[1] if len(parts) > 1 else ""
                    
                    edit_members = st.text_input("멤버", value=old_members, placeholder="예: 1조 샘, 6조 다나카")
                    edit_place = st.text_input("장소", value=old_place, placeholder="예: 안암, 학생식당")
                    edit_file = st.file_uploader("새 사진 (선택)", type=['png', 'jpg', 'jpeg'])
                    
                    col_save, col_cancel = st.columns(2)
                    with col_save:
                        if st.form_submit_button("저장", type="primary", use_container_width=True):
                            new_content = f"멤버: {edit_members} / 장소: {edit_place}"
                            df_act.at[edit_mode, '유형'] = edit_type
                            df_act.at[edit_mode, '날짜'] = str(edit_date)
                            df_act.at[edit_mode, '내용'] = new_content
                            
                            # 새 사진 저장
                            if edit_file:
                                import os
                                photo_filename = f"{user}_{edit_date}_{datetime.now().strftime('%H%M%S')}.{edit_file.name.split('.')[-1]}"
                                photo_path = f"uploads/{photo_filename}"
                                with open(f"/home/gksdm/kubaweb/{photo_path}", "wb") as f:
                                    f.write(edit_file.getbuffer())
                                df_act.at[edit_mode, '사진'] = photo_path
                            
                            save_csv("activity", df_act)
                            st.session_state['edit_act_idx'] = None
                            st.success("수정되었습니다!")
                            st.rerun()
                    with col_cancel:
                        if st.form_submit_button("취소", use_container_width=True):
                            st.session_state['edit_act_idx'] = None
                            st.rerun()
            else:
                # 새 활동 등록 폼
                with st.form("activity_form"):
                    act_type = st.selectbox("활동 유형", ["밥조", "미션", "랭익", "주말 조모임", "기타"])
                    act_date = st.date_input("날짜", datetime.now())
                    act_members = st.text_input("멤버", placeholder="예: 1조 샘, 6조 다나카, 애슐리")
                    act_place = st.text_input("장소", placeholder="예: 안암, 학생식당")
                    act_file = st.file_uploader("사진 (선택)", type=['png', 'jpg', 'jpeg'])
                    
                    if st.form_submit_button("인증 제출", type="primary", use_container_width=True):
                        if act_members and act_place:
                            content = f"멤버: {act_members} / 장소: {act_place}"
                            
                            # 사진 저장
                            photo_path = ""
                            if act_file:
                                import os
                                photo_filename = f"{user}_{act_date}_{datetime.now().strftime('%H%M%S')}.{act_file.name.split('.')[-1]}"
                                photo_path = f"uploads/{photo_filename}"
                                with open(f"/home/gksdm/kubaweb/{photo_path}", "wb") as f:
                                    f.write(act_file.getbuffer())
                            
                            new_row = pd.DataFrame([{
                                "이름": user, "조": group, "날짜": str(act_date),
                                "유형": act_type, "내용": content,
                                "사진": photo_path
                            }])
                            df_act = pd.concat([df_act, new_row], ignore_index=True)
                            save_csv("activity", df_act)
                            st.success("제출되었습니다!")
                            st.rerun()
                        else:
                            st.error("멤버와 장소를 모두 입력해주세요.")
            
            # 내 활동 기록 (수정/삭제/사진보기 기능)
            st.markdown("<div class='section-title'>내 활동 기록</div>", unsafe_allow_html=True)
            
            my_acts = df_act[df_act["이름"] == user].sort_values("날짜", ascending=False)
            
            if my_acts.empty:
                st.info("아직 활동 기록이 없습니다.")
            else:
                for idx, row in my_acts.iterrows():
                    with st.container():
                        col1, col2, col3 = st.columns([5, 1, 1])
                        with col1:
                            has_photo = row.get('사진') and str(row['사진']).strip()
                            photo_icon = " 📷" if has_photo else ""
                            st.markdown(f"""
                            <div class='activity-item'>
                                <div class='activity-item-title'>[{row['유형']}] {row['날짜']}{photo_icon}</div>
                                <div class='activity-item-content'>{row['내용']}</div>
                            </div>
                            """, unsafe_allow_html=True)
                        with col2:
                            if st.button("✎", key=f"edit_act_{idx}", help="수정"):
                                st.session_state['edit_act_idx'] = idx
                                st.rerun()
                        with col3:
                            if st.button("X", key=f"del_act_{idx}", help="삭제"):
                                df_act = df_act.drop(idx)
                                save_csv("activity", df_act)
                                st.success("삭제되었습니다.")
                                st.rerun()
                        
                        # 사진 보기
                        if row.get('사진') and str(row['사진']).strip():
                            with st.expander("사진 보기"):
                                import os
                                photo_full_path = f"/home/gksdm/kubaweb/{row['사진']}"
                                if os.path.exists(photo_full_path):
                                    st.image(photo_full_path, use_container_width=True)

    # ==========================================
    # [Tab: 조일정 관리] - 조원/조장용
    # ==========================================
    if role in ["member", "leader"]:
        vote_tab_idx = 3
        with tabs[vote_tab_idx]:
            st.markdown("#### 조 일정 관리")
            
            # 조장인 경우 투표 생성 기능
            if role == "leader":
                with st.expander("새 투표 만들기", expanded=False):
                    with st.form("create_vote"):
                        vote_title = st.text_input("투표 제목", placeholder="예: 3월 조모임 날짜")
                        
                        st.markdown("**날짜 옵션 선택**")
                        
                        # 날짜 입력 방식 선택
                        date_input_type = st.radio("입력 방식", ["개별 날짜", "기간"], horizontal=True)
                        
                        date_options = []
                        
                        if date_input_type == "개별 날짜":
                            st.info("원하는 날짜들을 개별적으로 선택하세요.")
                            
                            # 2개 날짜 입력으로 시작 (최대 5개)
                            num_dates = st.number_input("날짜 옵션 수", min_value=2, max_value=5, value=2)
                            date_cols = st.columns(int(num_dates))
                            for i in range(int(num_dates)):
                                with date_cols[i]:
                                    d = st.date_input(
                                        f"옵션{i+1}", 
                                        value=datetime.now() + timedelta(days=i),
                                        key=f"vote_date_{i}"
                                    )
                                    if d:
                                        date_options.append(str(d))
                        else:
                            st.info("시작일과 종료일 사이의 모든 날짜가 옵션으로 추가됩니다.")
                            col1, col2 = st.columns(2)
                            with col1:
                                start_date = st.date_input("시작일", value=datetime.now())
                            with col2:
                                end_date = st.date_input("종료일", value=datetime.now() + timedelta(days=6))
                            
                            if start_date and end_date and start_date <= end_date:
                                current_date = start_date
                                while current_date <= end_date:
                                    date_options.append(str(current_date))
                                    current_date += timedelta(days=1)
                                st.success(f"{len(date_options)}개 날짜 옵션이 생성됩니다.")
                        
                        vote_deadline = st.date_input("투표 마감일", value=datetime.now() + timedelta(days=7))
                        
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
                                    "생성일": str(datetime.now().date())
                                }])
                                df_votes = pd.concat([df_votes, new_vote], ignore_index=True)
                                save_csv("votes", df_votes)
                                st.success("투표가 생성되었습니다!")
                                st.rerun()
                            else:
                                st.error("제목과 최소 2개의 날짜 옵션이 필요합니다.")
            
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
                    
                    st.markdown(f"<div class='vote-container'>", unsafe_allow_html=True)
                    
                    # 투표 제목과 수정/삭제 버튼 (조장만)
                    col_title, col_edit, col_del = st.columns([5, 1, 1])
                    with col_title:
                        st.markdown(f"### {vote['제목']}")
                    with col_edit:
                        if role == "leader" and vote['생성자'] == user:
                            if st.button("✎", key=f"edit_vote_{v_idx}", help="수정"):
                                st.session_state['edit_vote_idx'] = v_idx
                                st.rerun()
                    with col_del:
                        if role == "leader" and vote['생성자'] == user:
                            if st.button("X", key=f"del_vote_{v_idx}", help="투표 삭제"):
                                df_votes = df_votes.drop(v_idx)
                                # 관련 응답도 삭제
                                df_responses = df_responses[df_responses["vote_id"] != vote_id]
                                save_csv("votes", df_votes)
                                save_csv("vote_responses", df_responses)
                                st.success("투표가 삭제되었습니다.")
                                st.rerun()
                    
                    # 수정 모드인 경우
                    if st.session_state.get('edit_vote_idx') == v_idx:
                        with st.form(f"edit_vote_form_{v_idx}"):
                            st.markdown("**투표 수정**")
                            new_title = st.text_input("제목", value=vote['제목'])
                            new_deadline = st.date_input("마감일", datetime.strptime(vote['마감일'], '%Y-%m-%d'))
                            
                            st.markdown("**날짜 옵션 (쉼표로 구분)**")
                            new_options = st.text_input("날짜 옵션", value=vote['날짜옵션'], 
                                                       help="예: 2026-01-15,2026-01-16,2026-01-17")
                            
                            col_sv, col_cn = st.columns(2)
                            with col_sv:
                                if st.form_submit_button("저장", type="primary", use_container_width=True):
                                    df_votes.at[v_idx, '제목'] = new_title
                                    df_votes.at[v_idx, '마감일'] = str(new_deadline)
                                    df_votes.at[v_idx, '날짜옵션'] = new_options
                                    save_csv("votes", df_votes)
                                    st.session_state['edit_vote_idx'] = None
                                    st.success("수정되었습니다!")
                                    st.rerun()
                            with col_cn:
                                if st.form_submit_button("취소", use_container_width=True):
                                    st.session_state['edit_vote_idx'] = None
                                    st.rerun()
                    
                    status_text = "마감됨" if is_expired else "진행중"
                    status_color = "#e03131" if is_expired else "#2f9e44"
                    st.markdown(f"마감일: **{vote['마감일']}** <span style='color:{status_color}; font-weight:600;'>{status_text}</span>", unsafe_allow_html=True)
                    
                    date_options = vote['날짜옵션'].split(",")
                    
                    vote_resp = df_responses[df_responses["vote_id"] == vote_id]
                    
                    st.markdown("**투표 현황:**")
                    for opt in date_options:
                        count = len(vote_resp[vote_resp["선택날짜"] == opt])
                        voters = vote_resp[vote_resp["선택날짜"] == opt]["이름"].tolist()
                        voter_str = ", ".join(voters) if voters else "없음"
                        
                        # 프로그레스 바 형태로 표시
                        total_votes = len(vote_resp)
                        pct = (count / total_votes * 100) if total_votes > 0 else 0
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
                            st.success(f"이미 투표함: {my_vote.iloc[0]['선택날짜']}")
                    
                    st.markdown("</div>", unsafe_allow_html=True)
                    st.markdown("<br>", unsafe_allow_html=True)

    # ==========================================
    # [Tab: 조원관리] - 조장 전용
    # ==========================================
    if role == "leader":
        with tabs[4]:
            st.markdown(f"#### {group} 조원 관리")
            
            my_group_df = df_act[df_act["조"] == group]
            
            # 조회 방식 선택
            view_type = st.radio("조회 방식", ["조원별", "월별"], horizontal=True)
            
            if view_type == "조원별":
                # 조원 목록
                members = my_group_df["이름"].unique().tolist()
                
                if members:
                    selected_member = st.selectbox("조원 선택", members)
                    member_acts = my_group_df[my_group_df["이름"] == selected_member]
                    
                    if not member_acts.empty:
                        # 조원별 통계
                        bobjo = len(member_acts[member_acts["유형"] == "밥조"])
                        mission = len(member_acts[member_acts["유형"] == "미션"])
                        langex = len(member_acts[member_acts["유형"] == "랭익"])
                        weekend = len(member_acts[member_acts["유형"] == "주말 조모임"])
                        
                        st.markdown(f"**{selected_member}님 활동 현황**")
                        stat_cols = st.columns(4)
                        with stat_cols[0]:
                            st.metric("밥조", bobjo)
                        with stat_cols[1]:
                            st.metric("미션", mission)
                        with stat_cols[2]:
                            st.metric("랭익", langex)
                        with stat_cols[3]:
                            st.metric("조모임", weekend)
                        
                        st.markdown("---")
                        st.markdown("**활동 내역**")
                        for idx, row in member_acts.sort_values("날짜", ascending=False).iterrows():
                            has_photo = row.get('사진') and str(row['사진']).strip()
                            photo_mark = " 📷" if has_photo else ""
                            st.markdown(f"- [{row['유형']}] {row['날짜']} - {row['내용']}{photo_mark}")
                            
                            # 사진 보기
                            if has_photo:
                                with st.expander(f"사진 보기 ({row['날짜']})"):
                                    import os
                                    photo_path = f"/home/gksdm/kubaweb/{row['사진']}"
                                    if os.path.exists(photo_path):
                                        st.image(photo_path, use_container_width=True)
                    else:
                        st.info(f"{selected_member}님의 활동 기록이 없습니다.")
                else:
                    st.info("아직 조원 활동 기록이 없습니다.")
            
            else:  # 월별
                month_filter = st.selectbox("월 선택", list(range(1, 13)), index=datetime.now().month - 1)
                month_str = f"{current_year}-{month_filter:02d}"
                
                monthly_group = my_group_df[my_group_df["날짜"].astype(str).str.startswith(month_str)]
                
                if not monthly_group.empty:
                    st.markdown(f"**{month_filter}월 활동 현황**")
                    st.write(f"총 {len(monthly_group)}건")
                    
                    # 유형별 집계
                    type_counts = monthly_group.groupby("유형").size().reset_index(name="횟수")
                    st.dataframe(type_counts, use_container_width=True)
                    
                    # 조원별 집계
                    member_counts = monthly_group.groupby("이름").size().reset_index(name="활동수")
                    st.markdown("**조원별 활동 수**")
                    st.dataframe(member_counts, use_container_width=True)
                    
                    # 상세 내역
                    with st.expander("상세 내역 보기"):
                        for idx, row in monthly_group.sort_values("날짜", ascending=False).iterrows():
                            st.markdown(f"- [{row['유형']}] {row['날짜']} {row['이름']} - {row['내용']}")
                else:
                    st.info(f"{month_filter}월 활동 기록이 없습니다.")
            
            st.markdown("---")
            
            # 전체 데이터 다운로드
            if not my_group_df.empty:
                csv = my_group_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"{group} 활동내역 다운로드",
                    csv,
                    f"kuba_{group}_activity.csv",
                    type="primary",
                    use_container_width=True
                )

    # ==========================================
    # [Role: ADMIN] 관리자 기능
    # ==========================================
    if role == "admin":
        with tabs[1]:
            st.markdown("#### 공식 일정 등록")
            st.info("등록된 일정은 모든 조원의 달력에 빨간 테두리로 표시됩니다.")
            
            with st.form("admin_schedule"):
                s_title = st.text_input("일정명", placeholder="예: OT, 고연전")
                
                col_d1, col_d2 = st.columns(2)
                with col_d1:
                    s_start = st.date_input("시작일", datetime.now())
                with col_d2:
                    s_end = st.date_input("종료일", datetime.now())
                
                # 필참 여부 선택
                is_required = st.checkbox("필참 일정", value=False, help="필참 일정인 경우 시작 시간과 지각 마감을 설정할 수 있습니다")
                
                s_start_time = None
                s_late_time = None
                
                if is_required:
                    col_t1, col_t2 = st.columns(2)
                    with col_t1:
                        s_start_time = st.time_input("시작 시간", value=None)
                    with col_t2:
                        s_late_time = st.time_input("지각 마감", value=None)
                
                if st.form_submit_button("일정 등록", type="primary", use_container_width=True):
                    if s_title and s_start and s_end:
                        new_sch = pd.DataFrame([{
                            "일정명": s_title,
                            "시작일": str(s_start),
                            "종료일": str(s_end),
                            "필참여부": "필참" if is_required else "선택",
                            "시작시간": str(s_start_time) if s_start_time else "",
                            "지각마감": str(s_late_time) if s_late_time else ""
                        }])
                        df_sch = pd.concat([df_sch, new_sch], ignore_index=True)
                        save_csv("schedule", df_sch)
                        st.success("등록 완료!")
                        st.rerun()
                    else:
                        st.error("일정명과 날짜를 입력해주세요.")
            
            if not df_sch.empty:
                st.markdown("##### 등록된 일정")
                for idx, row in df_sch.iterrows():
                    with st.container():
                        col1, col2 = st.columns([5, 1])
                        with col1:
                            start_d = row.get('시작일', row.get('날짜', ''))
                            end_d = row.get('종료일', '')
                            date_str = f"{start_d}" if start_d == end_d or not end_d else f"{start_d} ~ {end_d}"
                            
                            # 필참 여부
                            required_tag = ""
                            if row.get('필참여부') == "필참":
                                required_tag = "<span style='background:#881c1c; color:#fff; padding:2px 6px; border-radius:4px; font-size:10px; margin-left:8px;'>필참</span>"
                            
                            time_info = ""
                            if row.get('시작시간'):
                                time_info += f" {row['시작시간'][:5]}"
                            
                            st.markdown(f"**{row['일정명']}**{required_tag}", unsafe_allow_html=True)
                            st.caption(f"{date_str}{time_info}")
                            
                            if row.get('지각마감'):
                                st.caption(f"지각마감: {row['지각마감'][:5]}")
                        with col2:
                            if st.button("X", key=f"del_sch_{idx}"):
                                df_sch = df_sch.drop(idx)
                                save_csv("schedule", df_sch)
                                st.rerun()
                        st.markdown("---")

        with tabs[3]:
            st.markdown("#### 전체 데이터 관리")
            st.write(f"총 활동 기록: **{len(df_act)}**건")
            
            sel_grp = st.selectbox("조별 필터", ["전체"] + [f"{i}조" for i in range(1, 8)])
            
            down_df = df_act if sel_grp == "전체" else df_act[df_act["조"] == sel_grp]
            
            if not down_df.empty:
                st.dataframe(down_df, use_container_width=True)
                csv = down_df.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    f"{sel_grp} 데이터 다운로드",
                    csv,
                    f"kuba_{sel_grp}_data.csv",
                    type="primary",
                    use_container_width=True
                )

    # ==========================================
    # 로그아웃 버튼 (맨 아래 중앙)
    # ==========================================
    st.markdown("<br><br><br>", unsafe_allow_html=True)
    col_l, col_c, col_r = st.columns([1, 2, 1])
    with col_c:
        if st.button("로그아웃", key="logout_btn", use_container_width=True):
            logout()
