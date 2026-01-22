"""
KUBA 46기 캘린더 메인 애플리케이션
세련된 UI와 보안 강화 버전
"""
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import os

# 모듈 임포트
from styles import apply_styles
from database import load_csv, save_csv
from calendar_utils import render_calendar
from auth import (
    init_session, is_logged_in, render_login_page, logout,
    get_group_members, load_users, save_users
)
import storage
from ical_helper import get_user_activities_ics, get_schedule_ics

# 세션 초기화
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
    
    # 다크모드 상태
    is_dark = st.session_state.get('dark_mode', False)

    # ==========================================
    # 상단 헤더 (타이틀 클릭으로 다크/라이트 모드 전환)
    # ==========================================
    if st.button("KUBA 46 CALENDAR", key="dark_toggle_title", use_container_width=True):
        st.session_state['dark_mode'] = not is_dark
        st.rerun()
    
    is_admin = role == "admin"
    is_leader = role in ["leader", "admin"]
    is_member = role in ["member", "leader", "admin"]

    role_label = "관리자/조장" if is_admin else ("조장" if role == "leader" else "조원")
    st.markdown(f"<div class='user-info-box'>{user} · {group} · {role_label}</div>", unsafe_allow_html=True)

    # 탭 구성 - 역할별 기능
    if is_admin:
        tab_names = ["캘린더", "공지사항", "활동인증", "조일정", "조관리", "공식일정", "사용자", "데이터", "랭킹"]
    elif role == "leader":
        tab_names = ["캘린더", "공지사항", "활동인증", "조일정", "조관리", "랭킹"]
    else:
        tab_names = ["캘린더", "공지사항", "활동인증", "조일정"]
    
    # 조원용 탭 CSS (4개 탭을 화면에 딱 맞게)
    if role == "member":
        st.markdown("""
        <style>
        .stTabs [data-baseweb="tab"] {
            flex: 1 1 25% !important;
            min-width: 25% !important;
            max-width: 25% !important;
        }
        </style>
        """, unsafe_allow_html=True)

    tabs = st.tabs(tab_names)
    tab_map = {name: idx for idx, name in enumerate(tab_names)}

    # 데이터 로딩
    current_year = datetime.now().year
    view_month = st.session_state['view_month']
    
    df_act = load_csv("activity")
    
    # 승인 상태 컬럼 추가 (없으면)
    if '승인상태' not in df_act.columns:
        df_act['승인상태'] = '대기'
    
    cal_acts = df_act[(df_act["이름"] == user) & (df_act["승인상태"] == "승인")]
    
    user_data_map = {}
    for _, row in cal_acts.iterrows():
        d = row['날짜']
        if d not in user_data_map:
            user_data_map[d] = []
        user_data_map[d].append(row)
    
    df_sch = load_csv("schedule")
    if df_sch.empty:
        df_sch = pd.DataFrame(columns=["일정명", "시작일", "종료일", "필참여부", "시작시간", "지각마감"])

    # 공식 일정 기본값 추가 (중복 방지)
    official_events = [
        {"일정명": "조원 OT(2.20)", "날짜": f"{current_year}-02-20"},
        {"일정명": "전체 OT(2.26)", "날짜": f"{current_year}-02-26"},
        {"일정명": "City Tour (2.27)", "날짜": f"{current_year}-02-27"},
        {"일정명": "응원 OT(KUBA 단독, 3.7 확정)", "날짜": f"{current_year}-03-07"},
        {"일정명": "Field Day (4.5)", "날짜": f"{current_year}-04-05"}
    ]
    existing_pairs = set(zip(df_sch.get("일정명", pd.Series(dtype=str)).astype(str),
                             df_sch.get("시작일", pd.Series(dtype=str)).astype(str)))
    new_rows = []
    for ev in official_events:
        key = (ev["일정명"], ev["날짜"])
        if key not in existing_pairs:
            new_rows.append({
                "일정명": ev["일정명"],
                "시작일": ev["날짜"],
                "종료일": ev["날짜"],
                "필참여부": "선택",
                "시작시간": "",
                "지각마감": ""
            })
    if new_rows:
        df_sch = pd.concat([df_sch, pd.DataFrame(new_rows)], ignore_index=True)
        save_csv("schedule", df_sch)
    
    # schedule_map 생성
    schedule_map = {}
    for _, row in df_sch.iterrows():
        if '시작일' in row and pd.notna(row.get('시작일')):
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
                    current += timedelta(days=1)
            except:
                schedule_map[str(start)] = name
        elif '날짜' in row:
            schedule_map[str(row['날짜'])] = row['일정명']
    
    df_votes = load_csv("votes")
    df_responses = load_csv("vote_responses")
    df_attend = load_csv("vote_attendance")

    # votes 컬럼 보정
    for col, default in {
        "설명": "",
        "복수선택": "N",
        "상태": "진행중",
        "확정일": ""
    }.items():
        if col not in df_votes.columns:
            df_votes[col] = default

    # responses 컬럼 보정
    for col in ["vote_id", "이름", "선택날짜", "투표일"]:
        if col not in df_responses.columns:
            df_responses[col] = ""

    # attendance 컬럼 보정
    for col in ["vote_id", "이름", "참여여부", "응답일"]:
        if col not in df_attend.columns:
            df_attend[col] = ""

    # 확정된 조 일정 캘린더 반영
    try:
        confirmed_votes = df_votes[df_votes["확정일"].astype(str).str.len() > 0]
    except Exception:
        confirmed_votes = pd.DataFrame(columns=df_votes.columns)

    if is_admin:
        scoped_votes = confirmed_votes
    else:
        scoped_votes = confirmed_votes[confirmed_votes["조"] == group]

    for _, vote_row in scoped_votes.iterrows():
        date_key = str(vote_row.get("확정일", ""))
        if date_key:
            prefix = f"{vote_row.get('조', '')} " if is_admin else ""
            schedule_map[date_key] = f"{prefix}{vote_row.get('제목', '조일정')}"
    
    # 공지사항 데이터 로드
    df_notices = load_csv("notices")

    # ==========================================
    # [Tab 1] 캘린더
    # ==========================================
    with tabs[tab_map["캘린더"]]:
        # 월 네비게이션 - < 2026년 1월 > 한 줄 (심플 버튼)
        nav_cols = st.columns([1, 5, 1])
        with nav_cols[0]:
            if st.button("‹", key="prev_month"):
                if st.session_state['view_month'] > 1:
                    st.session_state['view_month'] -= 1
                    st.rerun()
        with nav_cols[1]:
            st.markdown(f"<div class='month-title'>{current_year}년 {view_month}월</div>", unsafe_allow_html=True)
        with nav_cols[2]:
            if st.button("›", key="next_month"):
                if st.session_state['view_month'] < 12:
                    st.session_state['view_month'] += 1
                    st.rerun()
        
        # 달력 렌더링
        render_calendar(current_year, view_month, user_data_map, schedule_map)
        
        # 내 캘린더로 내보내기 (달력 바로 밑)
        ics_content = get_user_activities_ics(df_act, user)
        st.download_button(
            label="내 캘린더로 내보내기",
            data=ics_content,
            file_name=f"KUBA46_{user}_calendar.ics",
            mime="text/calendar",
            use_container_width=True,
            type="primary"
        )
        
        # 범례
        st.markdown("""
        <div class='legend-box'>
            <div class='legend-item'><span class='activity-dot dot-bobjo'></span> 밥조</div>
            <div class='legend-item'><span class='activity-dot dot-mission'></span> 미션</div>
            <div class='legend-item'><span class='activity-dot dot-langex'></span> 랭익</div>
            <div class='legend-item'><span class='activity-dot dot-weekend'></span> 주말모임</div>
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
                <div class='stat-label'>주말 모임</div>
                <div class='stat-value'>{weekend_count}</div>
            </div>
            <div class='stat-box'>
                <div class='stat-label'>공식행사</div>
                <div class='stat-value'>{official_count}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        # 함께 활동한 사람 통계
        with st.expander("함께 활동한 멤버"):
            all_partners = []
            for _, row in cal_acts.iterrows():
                content = row.get('내용', '')
                if '멤버:' in str(content):
                    members_part = str(content).split('멤버:')[1].split('/')[0].strip()
                    partners = [p.strip() for p in members_part.split(',') if p.strip()]
                    all_partners.extend(partners)
            
            if all_partners:
                from collections import Counter
                partner_counts = Counter(all_partners)
                sorted_partners = partner_counts.most_common(5)
                
                for i, (partner, count) in enumerate(sorted_partners, 1):
                    st.markdown(f"{i}. **{partner}** - {count}회")
            else:
                st.caption("활동 기록이 없습니다.")
        
        # 캘린더 내보내기 (중복 버튼 제거)
        
        # 이번 달 활동 목록
        if not monthly_acts.empty:
            st.markdown("<div class='section-title'>이번 달 활동</div>", unsafe_allow_html=True)
            for _, row in monthly_acts.sort_values("날짜", ascending=False).iterrows():
                st.markdown(f"""
                <div class='activity-item'>
                    <div class='activity-item-title'>{row['유형']} · {row['날짜']}</div>
                    <div class='activity-item-content'>{row['내용']}</div>
                </div>
                """, unsafe_allow_html=True)

    # ==========================================
    # [Tab 2] 공지사항
    # ==========================================
    with tabs[tab_map["공지사항"]]:
        st.markdown("<div class='section-title'>공지사항</div>", unsafe_allow_html=True)

        # 공지 ID 보정 (반응/카운트용)
        if "id" not in df_notices.columns:
            df_notices["id"] = df_notices.apply(
                lambda r: f"{r.get('작성일', '')}_{str(r.get('제목', '')).strip()}".replace(" ", "_"),
                axis=1
            )
            save_csv("notices", df_notices)

        # 반응 데이터 로드
        df_reactions = load_csv("notice_reactions")
        for col in ["notice_id", "user", "like", "heart", "check"]:
            if col not in df_reactions.columns:
                df_reactions[col] = []
        
        # 관리자만 공지 작성 가능
        if is_admin:
            with st.expander("새 공지 작성"):
                with st.form("notice_form"):
                    notice_title = st.text_input("제목", placeholder="공지 제목을 입력하세요")
                    notice_content = st.text_area("내용", placeholder="공지 내용을 입력하세요", height=100)
                    notice_important = st.checkbox("중요 공지")
                    
                    if st.form_submit_button("등록", type="primary", use_container_width=True):
                        if notice_title and notice_content:
                            new_notice = pd.DataFrame([{
                                "제목": notice_title,
                                "내용": notice_content,
                                "중요": "Y" if notice_important else "N",
                                "작성자": user,
                                "작성일": str(datetime.now().date())
                            }])
                            df_notices = pd.concat([df_notices, new_notice], ignore_index=True)
                            save_csv("notices", df_notices)
                            st.success("공지가 등록되었습니다.")
                            st.rerun()
                        else:
                            st.error("제목과 내용을 모두 입력해주세요.")
        
        # 공지사항 목록
        if df_notices.empty:
            st.info("등록된 공지사항이 없습니다.")
        else:
            # 중요 공지 먼저, 그 다음 최신순
            df_notices_sorted = df_notices.sort_values(
                by=['중요', '작성일'], 
                ascending=[False, False]
            )
            
            for idx, notice in df_notices_sorted.iterrows():
                is_important = notice.get('중요', 'N') == 'Y'
                card_class = "notice-card notice-card--important" if is_important else "notice-card"
                notice_id = notice.get("id", f"{notice.get('작성일', '')}_{idx}")
                
                st.markdown(f"""
                <div class='{card_class}'>
                    <div class='notice-title'>{'[중요] ' if is_important else ''}{notice['제목']}</div>
                    <div class='notice-content'>{notice['내용']}</div>
                    <div class='notice-date'>{notice['작성일']} · {notice.get('작성자', '')}</div>
                </div>
                """, unsafe_allow_html=True)

                # 반응 버튼 + 카운트
                notice_reacts = df_reactions[df_reactions["notice_id"] == notice_id]
                like_count = int(notice_reacts.get("like", pd.Series(dtype=int)).fillna(0).sum())
                heart_count = int(notice_reacts.get("heart", pd.Series(dtype=int)).fillna(0).sum())
                check_count = int(notice_reacts.get("check", pd.Series(dtype=int)).fillna(0).sum())

                col_like, col_heart, col_check = st.columns(3)
                with col_like:
                    if st.button(f"👍 {like_count}", key=f"notice_like_{notice_id}"):
                        row = df_reactions[(df_reactions["notice_id"] == notice_id) & (df_reactions["user"] == user)]
                        if row.empty:
                            df_reactions = pd.concat([
                                df_reactions,
                                pd.DataFrame([{
                                    "notice_id": notice_id,
                                    "user": user,
                                    "like": 1,
                                    "heart": 0,
                                    "check": 0
                                }])
                            ], ignore_index=True)
                        else:
                            ridx = row.index[0]
                            current = int(df_reactions.at[ridx, "like"]) if pd.notna(df_reactions.at[ridx, "like"]) else 0
                            df_reactions.at[ridx, "like"] = 0 if current == 1 else 1
                        save_csv("notice_reactions", df_reactions)
                        st.rerun()
                with col_heart:
                    if st.button(f"❤️ {heart_count}", key=f"notice_heart_{notice_id}"):
                        row = df_reactions[(df_reactions["notice_id"] == notice_id) & (df_reactions["user"] == user)]
                        if row.empty:
                            df_reactions = pd.concat([
                                df_reactions,
                                pd.DataFrame([{
                                    "notice_id": notice_id,
                                    "user": user,
                                    "like": 0,
                                    "heart": 1,
                                    "check": 0
                                }])
                            ], ignore_index=True)
                        else:
                            ridx = row.index[0]
                            current = int(df_reactions.at[ridx, "heart"]) if pd.notna(df_reactions.at[ridx, "heart"]) else 0
                            df_reactions.at[ridx, "heart"] = 0 if current == 1 else 1
                        save_csv("notice_reactions", df_reactions)
                        st.rerun()
                with col_check:
                    if st.button(f"✅ {check_count}", key=f"notice_check_{notice_id}"):
                        row = df_reactions[(df_reactions["notice_id"] == notice_id) & (df_reactions["user"] == user)]
                        if row.empty:
                            df_reactions = pd.concat([
                                df_reactions,
                                pd.DataFrame([{
                                    "notice_id": notice_id,
                                    "user": user,
                                    "like": 0,
                                    "heart": 0,
                                    "check": 1
                                }])
                            ], ignore_index=True)
                        else:
                            ridx = row.index[0]
                            current = int(df_reactions.at[ridx, "check"]) if pd.notna(df_reactions.at[ridx, "check"]) else 0
                            df_reactions.at[ridx, "check"] = 0 if current == 1 else 1
                        save_csv("notice_reactions", df_reactions)
                        st.rerun()
                
                # 관리자만 삭제 가능
                if is_admin:
                    if st.button("삭제", key=f"del_notice_{idx}"):
                        df_notices = df_notices.drop(idx)
                        save_csv("notices", df_notices)
                        st.rerun()

    # ==========================================
    # [Tab: 활동인증] - 조원/조장용
    # ==========================================
    if is_member:
        with tabs[tab_map["활동인증"]]:
            st.markdown("<div class='section-title'>활동 기록하기</div>", unsafe_allow_html=True)
            
            # 수정 모드 확인
            edit_mode = st.session_state.get('edit_act_idx')
            
            if edit_mode is not None:
                edit_row = df_act.loc[edit_mode]
                st.markdown(f"**수정 중: {edit_row['날짜']} - {edit_row['유형']}**")
                
                with st.form("edit_activity_form"):
                    # 기본 활동 유형
                    base_types = ["밥조", "미션", "랭익", "주말 조모임"]
                    official_types = ["입실렌티 출석", "ISF 출석", "필드데이 출석", "응원 OT 출석", "전체 OT 출석"]
                    current_type = edit_row['유형']
                    
                    is_official = current_type in official_types
                    
                    st.markdown("**기본 활동**")
                    st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                    base_idx = base_types.index(current_type) if current_type in base_types else 0
                    edit_type_base = st.radio(
                        "활동 유형",
                        base_types,
                        index=base_idx,
                        horizontal=True,
                        label_visibility="collapsed",
                        key="edit_activity_type"
                    )
                    st.markdown("</div>", unsafe_allow_html=True)
                    
                    st.markdown("**공식행사 출석**")
                    use_official = st.checkbox("공식행사 출석으로 인증하기", value=is_official, key="edit_use_official")
                    
                    edit_type = edit_type_base
                    if use_official:
                        st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                        off_idx = official_types.index(current_type) if current_type in official_types else 0
                        edit_type = st.radio(
                            "공식행사 선택",
                            official_types,
                            index=off_idx,
                            horizontal=True,
                            key="edit_official_activity_type",
                            label_visibility="collapsed"
                        )
                        st.markdown("</div>", unsafe_allow_html=True)
                    
                    edit_date = st.date_input("날짜", datetime.strptime(str(edit_row['날짜']), '%Y-%m-%d'), format="YYYY-MM-DD")
                    
                    old_content = str(edit_row['내용'])
                    old_members = ""
                    old_place = ""
                    if "멤버:" in old_content and "/ 장소:" in old_content:
                        parts = old_content.split(" / 장소:")
                        old_members = parts[0].replace("멤버: ", "")
                        old_place = parts[1] if len(parts) > 1 else ""
                    
                    edit_members = st.text_input("멤버", value=old_members)
                    edit_place = st.text_input("장소", value=old_place)
                    edit_file = st.file_uploader("새 사진 (선택)", type=['png', 'jpg', 'jpeg'])
                    
                    col_save, col_cancel = st.columns(2)
                    with col_save:
                        if st.form_submit_button("저장", type="primary", use_container_width=True):
                            new_content = f"멤버: {edit_members} / 장소: {edit_place}"
                            df_act.at[edit_mode, '유형'] = edit_type
                            df_act.at[edit_mode, '날짜'] = str(edit_date)
                            df_act.at[edit_mode, '내용'] = new_content
                            df_act.at[edit_mode, '승인상태'] = '대기'  # 수정 시 재승인 필요
                            
                            if edit_file:
                                photo_filename = f"{user}_{edit_date}_{datetime.now().strftime('%H%M%S')}.{edit_file.name.split('.')[-1]}"
                                # upload to configured object storage (or fall back to local)
                                photo_path = storage.upload_bytes(edit_file.getbuffer().tobytes(), photo_filename)
                                df_act.at[edit_mode, '사진'] = photo_path
                            
                            save_csv("activity", df_act)
                            st.session_state['edit_act_idx'] = None
                            st.success("수정되었습니다.")
                            st.rerun()
                    with col_cancel:
                        if st.form_submit_button("취소", use_container_width=True):
                            st.session_state['edit_act_idx'] = None
                            st.rerun()
            else:
                with st.form("activity_form"):
                    # 활동 유형 선택 (탭 스타일)
                    st.markdown("**기본 활동**")
                    st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                    selected_type = st.session_state.get('selected_activity_type', '밥조')
                    base_types = ["밥조", "미션", "랭익", "주말 조모임"]
                    if selected_type in base_types:
                        default_idx = base_types.index(selected_type)
                    else:
                        default_idx = 0
                    act_type_base = st.radio(
                        "유형 선택",
                        base_types,
                        index=default_idx,
                        horizontal=True,
                        key="activity_type_radio",
                        label_visibility="collapsed"
                    )
                    st.markdown("</div>", unsafe_allow_html=True)
                    
                    # 기타 활동 (공식행사 출석)
                    st.markdown("**공식행사 출석**")
                    official_types = ["입실렌티 출석", "ISF 출석", "필드데이 출석", "응원 OT 출석", "전체 OT 출석"]
                    use_official = st.checkbox("공식행사 출석으로 인증하기", key="use_official_activity")
                    
                    act_type = act_type_base
                    if use_official:
                        st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                        act_type = st.radio(
                            "공식행사 선택",
                            official_types,
                            horizontal=True,
                            key="official_activity_type_radio",
                            label_visibility="collapsed"
                        )
                        st.markdown("</div>", unsafe_allow_html=True)
                    
                    act_date = st.date_input("날짜", datetime.now(), format="YYYY-MM-DD")
                    act_members = st.text_input("멤버", placeholder="예: 1조 샘, 6조 다나카")
                    act_place = st.text_input("장소", placeholder="예: 안암, 학생식당")
                    act_file = st.file_uploader("사진 (선택)", type=['png', 'jpg', 'jpeg'])
                    
                    if st.form_submit_button("인증 제출", type="primary", use_container_width=True):
                        if act_members and act_place:
                            content = f"멤버: {act_members} / 장소: {act_place}"
                            
                            photo_path = ""
                            if act_file:
                                photo_filename = f"{user}_{act_date}_{datetime.now().strftime('%H%M%S')}.{act_file.name.split('.')[-1]}"
                                photo_path = storage.upload_bytes(act_file.getbuffer().tobytes(), photo_filename)
                            
                            new_row = pd.DataFrame([{
                                "이름": user, "조": group, "날짜": str(act_date),
                                "유형": act_type, "내용": content,
                                "사진": photo_path,
                                "승인상태": "대기"
                            }])
                            df_act = pd.concat([df_act, new_row], ignore_index=True)
                            save_csv("activity", df_act)
                            st.success("제출되었습니다. 조장 승인을 기다려주세요.")
                            st.rerun()
                        else:
                            st.error("멤버와 장소를 모두 입력해주세요.")
            
            # 내 활동 기록
            st.markdown("<div class='section-title'>내 활동 기록</div>", unsafe_allow_html=True)
            
            my_acts = df_act[df_act["이름"] == user].sort_values("날짜", ascending=False)
            
            if my_acts.empty:
                st.info("아직 활동 기록이 없습니다.")
            else:
                for idx, row in my_acts.iterrows():
                    status = row.get('승인상태', '대기')
                    status_class = {
                        '대기': 'approval-pending',
                        '승인': 'approval-approved',
                        '반려': 'approval-rejected'
                    }.get(status, 'approval-pending')
                    status_text = {'대기': '대기중', '승인': '승인됨', '반려': '반려됨'}.get(status, '대기중')
                    
                    col1, col2, col3 = st.columns([5, 1, 1])
                    with col1:
                        st.markdown(f"""
                        <div class='activity-item'>
                            <div class='activity-item-title'>
                                {row['유형']} · {row['날짜']}
                                <span class='{status_class}'> ({status_text})</span>
                            </div>
                            <div class='activity-item-content'>{row['내용']}</div>
                        </div>
                        """, unsafe_allow_html=True)
                    with col2:
                        if st.button("수정", key=f"edit_{idx}"):
                            st.session_state['edit_act_idx'] = idx
                            st.rerun()
                    with col3:
                        if st.button("삭제", key=f"del_{idx}"):
                            df_act = df_act.drop(idx)
                            save_csv("activity", df_act)
                            st.rerun()
                    
                    # 사진 보기
                    if row.get('사진') and str(row['사진']).strip():
                        with st.expander("사진 보기"):
                            photo = str(row['사진'])
                            if photo.startswith('http://') or photo.startswith('https://'):
                                st.image(photo, use_container_width=True)
                            else:
                                photo_path = f"/home/gksdm/kubaweb/{photo}"
                                if os.path.exists(photo_path):
                                    st.image(photo_path, use_container_width=True)

            # 조장/관리자용 출석관리 (활동인증 탭에도 포함)
            if is_leader:
                st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
                st.markdown("<div class='section-title'>출석 관리</div>", unsafe_allow_html=True)
                from attendance import render_attendance_manager
                render_attendance_manager(group)

    # ==========================================
    # [Tab: 조관리] - 조장 전용 (활동 승인 + 출석관리)
    # ==========================================
    if is_leader:
        with tabs[tab_map["조관리"]]:
            # 서브 탭으로 구성
            sub_tabs = st.tabs(["조원 관리", "활동 승인", "출석 관리"])
            
            # === 서브탭 1: 조원 관리 ===
            with sub_tabs[0]:
                st.markdown("<div class='section-title'>조원 목록</div>", unsafe_allow_html=True)
                
                # 조원 목록
                members_df = get_group_members(group)
                if not members_df.empty:
                    for _, member in members_df.iterrows():
                        role_badge = "조장" if member['역할'] == 'leader' else "조원"
                        st.markdown(f"- **{member['이름']}** ({role_badge})")
                
                st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
                
                # 조원별 활동 현황
                st.markdown("<div class='section-title'>조원별 활동 현황</div>", unsafe_allow_html=True)
                
                my_group_df = df_act[(df_act["조"] == group) & (df_act["승인상태"] == "승인")]
                
                if not my_group_df.empty:
                    members = my_group_df["이름"].unique().tolist()
                    
                    for member in members:
                        member_acts = my_group_df[my_group_df["이름"] == member]
                        bobjo = len(member_acts[member_acts["유형"] == "밥조"])
                        mission = len(member_acts[member_acts["유형"] == "미션"])
                        langex = len(member_acts[member_acts["유형"] == "랭익"])
                        weekend = len(member_acts[member_acts["유형"] == "주말 조모임"])
                        total = bobjo + mission + langex + weekend
                        
                        with st.expander(f"{member} (총 {total}건)"):
                            stat_cols = st.columns(4)
                            with stat_cols[0]:
                                st.metric("밥조", bobjo)
                            with stat_cols[1]:
                                st.metric("미션", mission)
                            with stat_cols[2]:
                                st.metric("랭익", langex)
                            with stat_cols[3]:
                                st.metric("조모임", weekend)
            
            # === 서브탭 2: 활동 승인 ===
            with sub_tabs[1]:
                st.markdown("<div class='section-title'>승인 대기 활동</div>", unsafe_allow_html=True)
                
                pending_acts = df_act[(df_act["조"] == group) & (df_act["승인상태"] == "대기")]
                
                if pending_acts.empty:
                    st.info("승인 대기 중인 활동이 없습니다.")
                else:
                    for idx, row in pending_acts.iterrows():
                        st.markdown(f"""
                        <div class='activity-item'>
                            <div class='activity-item-title'>{row['이름']} · {row['유형']} · {row['날짜']}</div>
                            <div class='activity-item-content'>{row['내용']}</div>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        # 사진 보기
                        if row.get('사진') and str(row['사진']).strip():
                            photo = str(row['사진'])
                            if photo.startswith('http://') or photo.startswith('https://'):
                                st.image(photo, width=200)
                            else:
                                photo_path = f"/home/gksdm/kubaweb/{photo}"
                                if os.path.exists(photo_path):
                                    st.image(photo_path, width=200)
                        
                        col_a, col_r = st.columns(2)
                        with col_a:
                            if st.button("승인", key=f"approve_{idx}", type="primary", use_container_width=True):
                                df_act.at[idx, '승인상태'] = '승인'
                                save_csv("activity", df_act)
                                st.success("승인되었습니다.")
                                st.rerun()
                        with col_r:
                            if st.button("반려", key=f"reject_{idx}", use_container_width=True):
                                df_act.at[idx, '승인상태'] = '반려'
                                save_csv("activity", df_act)
                                st.rerun()
                        
                        st.markdown("---")
            
            # === 서브탭 3: 출석 관리 ===
            with sub_tabs[2]:
                from attendance import render_attendance_manager
                render_attendance_manager(group)

    # ==========================================
    # [Tab: 조일정] - 조장용 (투표 생성/관리)
    # ==========================================
    if is_leader:
        with tabs[tab_map["조일정"]]:
            st.markdown("<div class='section-title'>조 일정 투표</div>", unsafe_allow_html=True)

            with st.expander("새 투표 만들기", expanded=False):
                with st.form("create_vote"):
                    vote_title = st.text_input("투표 제목", placeholder="예: 3월 조모임 날짜")
                    vote_desc = st.text_area("설명", placeholder="시간/장소/목적을 간단히 적어주세요", height=80)

                    st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                    date_input_type = st.radio(
                        "날짜 입력 방식",
                        ["개별 날짜", "기간"],
                        horizontal=True,
                        label_visibility="collapsed",
                        key="vote_date_type"
                    )
                    st.markdown("</div>", unsafe_allow_html=True)
                    date_options = []

                    if date_input_type == "개별 날짜":
                        st.markdown("**날짜를 여러 개 선택하세요**")
                        # 다중 날짜 선택 - 수동으로 여러 날짜 추가
                        from datetime import timedelta
                        date_option_count = 5  # 최대 옵션 수
                        date_cols_row1 = st.columns(3)
                        date_cols_row2 = st.columns(2)
                        all_date_cols = date_cols_row1 + date_cols_row2
                        
                        for i in range(date_option_count):
                            with all_date_cols[i]:
                                d = st.date_input(
                                    f"날짜{i+1}",
                                    value=None,
                                    key=f"vote_date_{i}"
                                )
                                if d:
                                    date_options.append(str(d))
                    else:
                        date_tabs = st.tabs(["시작일", "종료일"])
                        with date_tabs[0]:
                            start_date = st.date_input("시작일", value=datetime.now(), format="YYYY-MM-DD")
                        with date_tabs[1]:
                            end_date = st.date_input("종료일", value=datetime.now() + timedelta(days=6), format="YYYY-MM-DD")

                        if start_date and end_date and start_date <= end_date:
                            current_date = start_date
                            while current_date <= end_date:
                                date_options.append(str(current_date))
                                current_date += timedelta(days=1)

                    st.markdown("**마감 설정**")
                    deadline_cols = st.columns([2, 1])
                    with deadline_cols[0]:
                        deadline_date = st.date_input("마감일", value=datetime.now() + timedelta(days=7), format="YYYY-MM-DD")
                    with deadline_cols[1]:
                        deadline_hour = st.selectbox("마감 시간", 
                            options=[f"{h:02d}:00" for h in range(24)],
                            index=23,  # 기본 23:00
                            key="deadline_hour"
                        )
                    deadline = f"{deadline_date} {deadline_hour}"
                    
                    allow_multi = st.checkbox("복수 선택 허용", value=False)

                    if st.form_submit_button("투표 생성", type="primary", use_container_width=True):
                        date_options = sorted(list(set(date_options)))
                        if vote_title and len(date_options) >= 2:
                            vote_id = f"{group}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                            new_vote = pd.DataFrame([{
                                "vote_id": vote_id,
                                "조": group,
                                "제목": vote_title,
                                "설명": vote_desc,
                                "날짜옵션": ",".join(date_options),
                                "마감일": str(deadline),
                                "생성자": user,
                                "생성일": str(datetime.now().date()),
                                "복수선택": "Y" if allow_multi else "N",
                                "상태": "진행중",
                                "확정일": ""
                            }])
                            df_votes = pd.concat([df_votes, new_vote], ignore_index=True)
                            save_csv("votes", df_votes)
                            st.success("투표가 생성되었습니다.")
                            st.rerun()
                        else:
                            st.error("제목과 최소 2개의 날짜 옵션이 필요합니다.")

            st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
            st.markdown("<div class='section-title'>진행 중인 투표</div>", unsafe_allow_html=True)

            my_votes = df_votes[df_votes["조"] == group]
            if my_votes.empty:
                st.info("생성된 투표가 없습니다.")
            else:
                for v_idx, vote in my_votes.iterrows():
                    vote_id = vote.get('vote_id')
                    deadline_str = str(vote.get('마감일', ''))
                    # 마감일에서 날짜만 추출 (시간이 포함된 경우)
                    deadline_date_str = deadline_str.split(' ')[0] if ' ' in deadline_str else deadline_str
                    try:
                        deadline = datetime.strptime(deadline_date_str, '%Y-%m-%d').date()
                    except:
                        deadline = datetime.now().date()
                    is_expired = datetime.now().date() > deadline
                    status = vote.get("상태", "진행중")

                    if is_expired and status == "진행중":
                        df_votes.at[v_idx, "상태"] = "마감"
                        save_csv("votes", df_votes)
                        status = "마감"

                    st.markdown(f"""
                    <div class='vote-container'>
                        <div class='card-title'>{vote.get('제목', '')}</div>
                        <div class='card-meta'>마감: {vote.get('마감일', '')} · 상태: {status}</div>
                        <div class='card-content'>{vote.get('설명', '')}</div>
                    </div>
                    """, unsafe_allow_html=True)

                    date_options = [d for d in str(vote.get('날짜옵션', '')).split(",") if d]
                    vote_resp = df_responses[df_responses["vote_id"] == vote_id]

                    total_voters = len(vote_resp["이름"].unique())
                    st.caption(f"투표 참여: {total_voters}명")

                    for opt in date_options:
                        voters = vote_resp[vote_resp["선택날짜"] == opt]["이름"].tolist()
                        count = len(voters)
                        st.markdown(f"- {opt}: {count}표 ({', '.join(voters) if voters else '-'})")

                    col_end, col_confirm, col_delete = st.columns([1, 1, 1])
                    with col_end:
                        if status == "진행중" and st.button("마감", key=f"close_{vote_id}"):
                            df_votes.at[v_idx, "상태"] = "마감"
                            save_csv("votes", df_votes)
                            st.rerun()
                    with col_confirm:
                        if date_options:
                            selected_final = st.selectbox(
                                "확정일", date_options,
                                key=f"final_{vote_id}"
                            )
                            if st.button("확정", key=f"confirm_{vote_id}", type="primary"):
                                df_votes.at[v_idx, "확정일"] = selected_final
                                df_votes.at[v_idx, "상태"] = "확정"
                                save_csv("votes", df_votes)
                                st.success("확정되었습니다.")
                                st.rerun()
                    with col_delete:
                        if st.button("삭제", key=f"delete_{vote_id}"):
                            df_votes = df_votes.drop(v_idx)
                            df_responses = df_responses[df_responses["vote_id"] != vote_id]
                            df_attend = df_attend[df_attend["vote_id"] != vote_id]
                            save_csv("votes", df_votes)
                            save_csv("vote_responses", df_responses)
                            save_csv("vote_attendance", df_attend)
                            st.rerun()

                    if vote.get("확정일"):
                        st.markdown("**참여 현황**")
                        attend = df_attend[df_attend["vote_id"] == vote_id]
                        yes_count = len(attend[attend["참여여부"] == "참여"])
                        no_count = len(attend[attend["참여여부"] == "불참"])
                        st.caption(f"참여 {yes_count} · 불참 {no_count}")
                        if not attend.empty:
                            st.markdown(", ".join(
                                attend.apply(lambda r: f"{r['이름']}({r['참여여부']})", axis=1).tolist()
                            ))

                    st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)

    # ==========================================
    # [Tab: 조일정] - 조원용 (투표/참여)
    # ==========================================
    if role == "member":
        with tabs[tab_map["조일정"]]:
            st.markdown("<div class='section-title'>조 일정</div>", unsafe_allow_html=True)

            my_votes = df_votes[df_votes["조"] == group]
            if my_votes.empty:
                st.info("현재 진행 중인 투표가 없습니다.")
            else:
                for v_idx, vote in my_votes.iterrows():
                    vote_id = vote.get('vote_id')
                    deadline_str = str(vote.get('마감일', ''))
                    deadline_date_str = deadline_str.split(' ')[0] if ' ' in deadline_str else deadline_str
                    try:
                        deadline = datetime.strptime(deadline_date_str, '%Y-%m-%d').date()
                    except:
                        deadline = datetime.now().date()
                    is_expired = datetime.now().date() > deadline
                    status = vote.get("상태", "진행중")

                    st.markdown(f"""
                    <div class='vote-container'>
                        <div class='card-title'>{vote.get('제목', '')}</div>
                        <div class='card-meta'>마감: {vote.get('마감일', '')} · 상태: {status}</div>
                        <div class='card-content'>{vote.get('설명', '')}</div>
                    </div>
                    """, unsafe_allow_html=True)

                    date_options = [d for d in str(vote.get('날짜옵션', '')).split(",") if d]
                    vote_resp = df_responses[df_responses["vote_id"] == vote_id]
                    my_vote = vote_resp[vote_resp["이름"] == user]

                    allow_multi = str(vote.get("복수선택", "N")) == "Y"

                    if status == "진행중" and not is_expired:
                        if allow_multi:
                            default_vals = my_vote["선택날짜"].tolist() if not my_vote.empty else []
                            selected = st.multiselect("선택", date_options, default=default_vals, key=f"vote_{vote_id}")
                        else:
                            default_val = my_vote["선택날짜"].tolist()[0] if not my_vote.empty else date_options[0]
                            st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
                            selected = st.radio(
                                "선택",
                                date_options,
                                index=date_options.index(default_val),
                                key=f"vote_{vote_id}",
                                horizontal=True,
                                label_visibility="collapsed"
                            )
                            st.markdown("</div>", unsafe_allow_html=True)

                        if st.button("투표 저장", key=f"vote_btn_{vote_id}", type="primary"):
                            df_responses = df_responses[~((df_responses["vote_id"] == vote_id) & (df_responses["이름"] == user))]
                            if allow_multi:
                                if not selected:
                                    st.error("하나 이상 선택해주세요.")
                                else:
                                    new_rows = pd.DataFrame([
                                        {"vote_id": vote_id, "이름": user, "선택날짜": s, "투표일": str(datetime.now().date())}
                                        for s in selected
                                    ])
                                    df_responses = pd.concat([df_responses, new_rows], ignore_index=True)
                                    save_csv("vote_responses", df_responses)
                                    st.success("투표가 저장되었습니다.")
                                    st.rerun()
                            else:
                                new_resp = pd.DataFrame([{
                                    "vote_id": vote_id,
                                    "이름": user,
                                    "선택날짜": selected,
                                    "투표일": str(datetime.now().date())
                                }])
                                df_responses = pd.concat([df_responses, new_resp], ignore_index=True)
                                save_csv("vote_responses", df_responses)
                                st.success("투표가 저장되었습니다.")
                                st.rerun()
                    else:
                        if not my_vote.empty:
                            st.caption("투표 결과가 확정 대기 중입니다.")

                    # 결과 요약
                    for opt in date_options:
                        count = len(vote_resp[vote_resp["선택날짜"] == opt])
                        st.markdown(f"- {opt}: {count}표")

                    # 확정 일정 참여 여부
                    if vote.get("확정일"):
                        st.markdown("**참여 여부**")
                        my_attend = df_attend[(df_attend["vote_id"] == vote_id) & (df_attend["이름"] == user)]
                        current = my_attend["참여여부"].tolist()[0] if not my_attend.empty else "참여"
                        attend_choice = st.radio(
                            "선택",
                            ["참여", "불참"],
                            index=0 if current == "참여" else 1,
                            key=f"attend_{vote_id}",
                            horizontal=True
                        )
                        if st.button("참여 상태 저장", key=f"attend_btn_{vote_id}"):
                            df_attend = df_attend[~((df_attend["vote_id"] == vote_id) & (df_attend["이름"] == user))]
                            new_att = pd.DataFrame([{
                                "vote_id": vote_id,
                                "이름": user,
                                "참여여부": attend_choice,
                                "응답일": str(datetime.now().date())
                            }])
                            df_attend = pd.concat([df_attend, new_att], ignore_index=True)
                            save_csv("vote_attendance", df_attend)
                            st.success("저장되었습니다.")
                            st.rerun()

                    st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)

    # ==========================================
    # [Tab: 랭킹] - 조별 랭킹 시스템
    # ==========================================
    if is_leader:
        with tabs[tab_map["랭킹"]]:
            st.markdown("<div class='section-title'>조별 활동 랭킹</div>", unsafe_allow_html=True)
            
            # 승인된 활동만 집계
            approved_acts = df_act[df_act["승인상태"] == "승인"]
            
            if approved_acts.empty:
                st.info("아직 승인된 활동이 없습니다.")
            else:
                # 조별 집계
                group_stats = approved_acts.groupby("조").size().reset_index(name="총활동")
                group_stats = group_stats.sort_values("총활동", ascending=False)
                
                st.markdown("**조별 총 활동 수**")
                for i, (_, row) in enumerate(group_stats.iterrows(), 1):
                    position_class = f"top-{i}" if i <= 3 else ""
                    st.markdown(f"""
                    <div class='ranking-item'>
                        <div class='ranking-position {position_class}'>{i}</div>
                        <div class='ranking-name'>{row['조']}</div>
                        <div class='ranking-score'>{row['총활동']}건</div>
                    </div>
                    """, unsafe_allow_html=True)
                
                st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
                
                # 개인별 집계
                st.markdown("**개인 활동 TOP 10**")
                person_stats = approved_acts.groupby(["이름", "조"]).size().reset_index(name="총활동")
                person_stats = person_stats.sort_values("총활동", ascending=False).head(10)
                
                for i, (_, row) in enumerate(person_stats.iterrows(), 1):
                    position_class = f"top-{i}" if i <= 3 else ""
                    st.markdown(f"""
                    <div class='ranking-item'>
                        <div class='ranking-position {position_class}'>{i}</div>
                        <div class='ranking-name'>{row['이름']} ({row['조']})</div>
                        <div class='ranking-score'>{row['총활동']}건</div>
                    </div>
                    """, unsafe_allow_html=True)
                
                st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
                
                # 유형별 통계
                st.markdown("**유형별 통계**")
                type_stats = approved_acts.groupby("유형").size().reset_index(name="건수")
                type_stats = type_stats.sort_values("건수", ascending=False)
                
                for _, row in type_stats.iterrows():
                    badge_class = {
                        '밥조': 'badge-bobjo',
                        '미션': 'badge-mission',
                        '랭익': 'badge-langex',
                        '주말 조모임': 'badge-weekend',
                        '입실렌티': 'badge-ipsil',
                        '응티': 'badge-eungti',
                        '기타': 'badge-other'
                    }.get(row['유형'], 'badge-primary')
                    
                    st.markdown(f"""
                    <div class='activity-item'>
                        <span class='badge {badge_class}'>{row['유형']}</span>
                        <span style='margin-left: 8px; font-weight: 600;'>{row['건수']}건</span>
                    </div>
                    """, unsafe_allow_html=True)

    # ==========================================
    # [Role: ADMIN] 관리자 기능
    # ==========================================
    if is_admin:
        # 공식 일정 등록 (Tab 2 -> Tab 3에서 처리)
        with tabs[tab_map["공식일정"]]:
            st.markdown("<div class='section-title'>공식 일정 등록</div>", unsafe_allow_html=True)
            
            with st.form("admin_schedule"):
                s_title = st.text_input("일정명", placeholder="예: OT, 고연전")
                
                date_tabs = st.tabs(["시작일", "종료일"])
                with date_tabs[0]:
                    s_start = st.date_input("시작일", datetime.now(), format="YYYY-MM-DD", label_visibility="visible")
                with date_tabs[1]:
                    s_end = st.date_input("종료일", datetime.now(), format="YYYY-MM-DD", label_visibility="visible")
                
                is_required = st.checkbox("필참 일정")
                
                if st.form_submit_button("일정 등록", type="primary", use_container_width=True):
                    if s_title and s_start and s_end:
                        new_sch = pd.DataFrame([{
                            "일정명": s_title,
                            "시작일": str(s_start),
                            "종료일": str(s_end),
                            "필참여부": "필참" if is_required else "선택",
                            "시작시간": "",
                            "지각마감": ""
                        }])
                        df_sch = pd.concat([df_sch, new_sch], ignore_index=True)
                        save_csv("schedule", df_sch)
                        st.success("등록되었습니다.")
                        st.rerun()
                    else:
                        st.error("일정명과 날짜를 입력해주세요.")
            
            # 등록된 일정을 월별 탭으로 분리
            st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
            st.markdown("<div class='section-title'>등록된 일정</div>", unsafe_allow_html=True)
            
            if not df_sch.empty:
                # 월별 그룹화
                df_sch['월'] = pd.to_datetime(df_sch.get('시작일', df_sch.get('날짜', '')), errors='coerce').dt.month
                months_with_data = sorted([m for m in df_sch['월'].dropna().unique() if pd.notna(m)])
                
                if months_with_data:
                    month_tabs = st.tabs([f"{int(m)}월" for m in months_with_data])
                    
                    for i, month in enumerate(months_with_data):
                        with month_tabs[i]:
                            month_schedules = df_sch[df_sch['월'] == month]
                            
                            for idx, row in month_schedules.iterrows():
                                col1, col2 = st.columns([5, 1])
                                with col1:
                                    start_d = row.get('시작일', row.get('날짜', ''))
                                    end_d = row.get('종료일', '')
                                    date_str = f"{start_d}" if start_d == end_d or not end_d else f"{start_d} ~ {end_d}"
                                    required = " [필참]" if row.get('필참여부') == "필참" else ""
                                    
                                    st.markdown(f"""
                                    <div class='activity-item'>
                                        <div class='activity-item-title'>{row['일정명']}{required}</div>
                                        <div class='activity-item-content'>{date_str}</div>
                                    </div>
                                    """, unsafe_allow_html=True)
                                with col2:
                                    if st.button("삭제", key=f"del_sch_{idx}"):
                                        df_sch = df_sch.drop(idx)
                                        save_csv("schedule", df_sch)
                                        st.rerun()
                else:
                    st.info("등록된 일정이 없습니다.")
            else:
                st.info("등록된 일정이 없습니다.")

        # 사용자 관리 (Tab 4)
        with tabs[tab_map["사용자"]]:
            st.markdown("<div class='section-title'>사용자 관리</div>", unsafe_allow_html=True)

            users_df = load_users()
            if users_df.empty:
                st.info("등록된 사용자가 없습니다.")
            else:
                # 조별 탭 생성
                all_groups = sorted([g for g in users_df["조"].unique() if g != "Admin"])
                group_tabs = st.tabs(["전체"] + all_groups + ["운영진"])
                
                # 전체 탭
                with group_tabs[0]:
                    st.markdown("**전체 사용자**")
                    for idx, row in users_df.iterrows():
                        is_admin = row.get("역할") == "admin"
                        
                        with st.expander(f"{row.get('이름')} ({row.get('조')}) - {row.get('역할')}"):
                            col_a, col_b = st.columns([3, 1])
                            with col_a:
                                new_role = st.selectbox(
                                    "역할 변경",
                                    ["member", "leader", "admin"],
                                    index=["member", "leader", "admin"].index(row.get("역할", "member")),
                                    key=f"role_all_{idx}"
                                )
                                if new_role != row.get("역할"):
                                    users_df.at[idx, "역할"] = new_role
                                    save_users(users_df)
                                    st.success("역할이 변경되었습니다.")
                                    st.rerun()
                            with col_b:
                                if not is_admin:
                                    if st.button("삭제", key=f"del_user_all_{idx}"):
                                        users_df = users_df.drop(idx)
                                        save_users(users_df)
                                        st.success("삭제되었습니다.")
                                        st.rerun()
                
                # 각 조별 탭
                for i, group_name in enumerate(all_groups, 1):
                    with group_tabs[i]:
                        st.markdown(f"**{group_name} 멤버**")
                        group_users = users_df[users_df["조"] == group_name]
                        
                        if group_users.empty:
                            st.info(f"{group_name}에 등록된 사용자가 없습니다.")
                        else:
                            for idx, row in group_users.iterrows():
                                with st.expander(f"{row.get('이름')} - {row.get('역할')}"):
                                    col_a, col_b = st.columns([3, 1])
                                    with col_a:
                                        new_role = st.selectbox(
                                            "역할 변경",
                                            ["member", "leader", "admin"],
                                            index=["member", "leader", "admin"].index(row.get("역할", "member")),
                                            key=f"role_{group_name}_{idx}"
                                        )
                                        if new_role != row.get("역할"):
                                            users_df.at[idx, "역할"] = new_role
                                            save_users(users_df)
                                            st.success("역할이 변경되었습니다.")
                                            st.rerun()
                                    with col_b:
                                        if st.button("삭제", key=f"del_user_{group_name}_{idx}"):
                                            users_df = users_df.drop(idx)
                                            save_users(users_df)
                                            st.success("삭제되었습니다.")
                                            st.rerun()
                
                # 운영진 탭
                with group_tabs[-1]:
                    st.markdown("**운영진**")
                    admin_users = users_df[users_df["조"] == "Admin"]
                    
                    if admin_users.empty:
                        st.info("운영진이 없습니다.")
                    else:
                        for idx, row in admin_users.iterrows():
                            st.markdown(f"**{row.get('이름')}** - {row.get('역할')}")
                            st.caption(f"생성일: {row.get('생성일', 'N/A')}")

        # 데이터 관리 (Tab 5)
        with tabs[tab_map["데이터"]]:
            st.markdown("<div class='section-title'>전체 데이터 관리</div>", unsafe_allow_html=True)
            
            st.write(f"총 활동 기록: **{len(df_act)}**건")
            st.write(f"승인된 기록: **{len(df_act[df_act['승인상태'] == '승인'])}**건")
            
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
    # 하단 액션 버튼 (다크모드/로그아웃)
    # ==========================================
    st.markdown("<div class='section-divider'></div>", unsafe_allow_html=True)
    
    # 로그아웃 버튼만 하단에
    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
    if st.button("로그아웃", key="logout_btn", use_container_width=True):
        logout()
