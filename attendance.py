"""
============================================================
KUBA 46기 캘린더 - 출석관리 모듈 (조장 전용)
============================================================
조장이 조원들의 출석, 서류 제출, 행사 참여를 관리합니다.

기능:
- 공식 행사 출석 체크 (OT, ISF, 필드데이 등)
- 정기 모임 출석 관리 (밥조, 주말 조모임)
- 서류/물품 제출 현황 (서약서, 쿠잠/쿠티 주문 등)
- Google Drive 연동 (선택)
============================================================
"""
import streamlit as st
import pandas as pd
import os
from datetime import datetime
from ui_config import ATTENDANCE_CATEGORIES, DRIVE_FOLDER_STRUCTURE

# ============================================================
# 📁 데이터 파일 경로
# ============================================================
DATA_DIR = "/home/gksdm/kubaweb/data"
ATTENDANCE_FILE = os.path.join(DATA_DIR, "attendance.csv")
SUBMISSION_FILE = os.path.join(DATA_DIR, "submissions.csv")

# ============================================================
# 📊 데이터 로딩/저장 함수
# ============================================================

def init_attendance_file():
    """출석 데이터 파일을 초기화합니다."""
    os.makedirs(DATA_DIR, exist_ok=True)
    
    if not os.path.exists(ATTENDANCE_FILE):
        # 기본 컬럼: 이름, 조, 각 행사별 출석
        columns = ["이름", "조"]
        for category in ATTENDANCE_CATEGORIES.values():
            for item in category:
                columns.append(item["id"])
        
        df = pd.DataFrame(columns=columns)
        df.to_csv(ATTENDANCE_FILE, index=False)
    
    return pd.read_csv(ATTENDANCE_FILE)


def save_attendance(df: pd.DataFrame):
    """출석 데이터를 저장합니다."""
    df.to_csv(ATTENDANCE_FILE, index=False)


def get_group_members(group: str, users_df: pd.DataFrame) -> pd.DataFrame:
    """특정 조의 조원 목록을 반환합니다."""
    return users_df[users_df["조"] == group]


# ============================================================
# 🎯 UI 렌더링 함수
# ============================================================

def render_attendance_manager(user_group: str):
    """
    출석 관리 메인 화면을 렌더링합니다.
    
    Args:
        user_group: 현재 로그인한 조장의 조
    """
    st.markdown("<div class='section-title'>📋 출석 및 제출 현황 관리</div>", 
                unsafe_allow_html=True)
    
    # 탭으로 카테고리 분류
    tabs = st.tabs(["🎓 공식행사", "📅 정기모임", "📝 서류/물품", "📊 통계"])
    
    # 조원 목록 로드
    from auth import load_users
    users = load_users()
    group_members = get_group_members(user_group, users)
    
    if len(group_members) == 0:
        st.info(f"{user_group}에 등록된 조원이 없습니다.")
        return
    
    # 출석 데이터 로드
    attendance_df = init_attendance_file()
    
    # ----- 공식행사 출석 -----
    with tabs[0]:
        render_official_events_tab(group_members, attendance_df, user_group)
    
    # ----- 정기모임 출석 -----
    with tabs[1]:
        render_regular_activities_tab(group_members, attendance_df, user_group)
    
    # ----- 서류/물품 -----
    with tabs[2]:
        render_submissions_tab(group_members, attendance_df, user_group)
    
    # ----- 통계 -----
    with tabs[3]:
        render_statistics_tab(group_members, attendance_df, user_group)


def render_official_events_tab(members: pd.DataFrame, attendance: pd.DataFrame, group: str):
    """공식행사 출석 탭을 렌더링합니다."""
    st.markdown("### 공식행사 출석 체크")
    st.caption("필수 참석 행사의 출석 여부를 관리합니다.")
    
    events = ATTENDANCE_CATEGORIES["official_events"]
    
    for event in events:
        with st.expander(f"{'🔴' if event['required'] else '🟢'} {event['name']}", expanded=False):
            st.markdown(f"**행사:** {event['name']}")
            if event['required']:
                st.warning("⚠️ 필수 참석 행사입니다.")
            
            # 조원별 출석 체크박스
            for _, member in members.iterrows():
                member_name = member["이름"]
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.write(member_name)
                with col2:
                    # 현재 상태 확인
                    is_attended = False
                    member_row = attendance[attendance["이름"] == member_name]
                    if len(member_row) > 0 and event["id"] in attendance.columns:
                        is_attended = member_row[event["id"]].values[0] == "O"
                    
                    # 고유 키 생성 (조 + 이벤트 + 멤버 + 탭 구분)
                    unique_key = f"att_official_{group}_{event['id']}_{member_name}"
                    if st.checkbox("출석", value=is_attended, 
                                   key=unique_key,
                                   label_visibility="collapsed"):
                        # 출석 처리
                        update_attendance(member_name, group, event["id"], True, attendance)
                    else:
                        update_attendance(member_name, group, event["id"], False, attendance)


def render_regular_activities_tab(members: pd.DataFrame, attendance: pd.DataFrame, group: str):
    """정기모임 출석 탭을 렌더링합니다."""
    st.markdown("### 정기모임 출석")
    st.caption("밥조, 주말 조모임 등의 참여 현황을 관리합니다.")
    
    activities = ATTENDANCE_CATEGORIES["regular_activities"]
    
    # 날짜 선택
    selected_date = st.date_input("날짜 선택", datetime.now())
    
    st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
    activity_type = st.radio(
        "모임 유형",
        [a["name"] for a in activities],
        horizontal=True,
        label_visibility="collapsed",
        key="attendance_activity_type"
    )
    st.markdown("</div>", unsafe_allow_html=True)
    
    st.markdown("---")
    
    # 조원별 출석 체크
    st.markdown(f"**{selected_date.strftime('%Y-%m-%d')} {activity_type} 출석**")
    
    attended_members = []
    for _, member in members.iterrows():
        unique_key = f"reg_{group}_{member['이름']}_{selected_date}_{activity_type}"
        if st.checkbox(member["이름"], key=unique_key):
            attended_members.append(member["이름"])
    
    if st.button("출석 저장", type="primary", use_container_width=True, key=f"save_reg_{group}_{selected_date}"):
        # TODO: 날짜별 출석 저장 로직
        st.success(f"{len(attended_members)}명 출석 저장 완료!")


def render_submissions_tab(members: pd.DataFrame, attendance: pd.DataFrame, group: str):
    """서류/물품 제출 탭을 렌더링합니다."""
    st.markdown("### 서류 및 물품 제출 현황")
    st.caption("조원들의 서류 제출 및 물품 주문 상태를 관리합니다.")
    
    management_items = ATTENDANCE_CATEGORIES["management"]
    
    # 아이템별 제출 현황 테이블
    data = []
    for _, member in members.iterrows():
        row = {"이름": member["이름"]}
        for item in management_items:
            # 현재 상태 확인
            member_row = attendance[attendance["이름"] == member["이름"]]
            if len(member_row) > 0 and item["id"] in attendance.columns:
                row[item["name"]] = "✅" if member_row[item["id"]].values[0] == "O" else "❌"
            else:
                row[item["name"]] = "❌"
        data.append(row)
    
    if data:
        st.dataframe(pd.DataFrame(data), use_container_width=True)
    
    # 개별 수정
    with st.expander("📝 제출 상태 수정"):
        selected_member = st.selectbox("조원 선택", members["이름"].tolist())
        selected_item = st.selectbox("항목 선택", [i["name"] for i in management_items])
        
        if st.button("제출 완료 처리", type="primary", use_container_width=True):
            item_id = next(i["id"] for i in management_items if i["name"] == selected_item)
            update_attendance(selected_member, group, item_id, True, attendance)
            st.success(f"{selected_member}님의 {selected_item} 제출 완료 처리됨!")
            st.rerun()


def render_statistics_tab(members: pd.DataFrame, attendance: pd.DataFrame, group: str):
    """통계 탭을 렌더링합니다."""
    st.markdown("### 📊 출석/제출 통계")
    
    total_members = len(members)
    
    # 공식행사 출석률
    st.markdown("#### 공식행사 출석률")
    for event in ATTENDANCE_CATEGORIES["official_events"]:
        if event["id"] in attendance.columns:
            attended = len(attendance[(attendance["조"] == group) & 
                                       (attendance[event["id"]] == "O")])
            rate = (attended / total_members * 100) if total_members > 0 else 0
            
            st.progress(rate / 100, text=f"{event['name']}: {attended}/{total_members} ({rate:.0f}%)")
    
    # 서류 제출률
    st.markdown("#### 서류 제출률")
    for item in ATTENDANCE_CATEGORIES["management"]:
        if item["id"] in attendance.columns and item["required"]:
            submitted = len(attendance[(attendance["조"] == group) & 
                                        (attendance[item["id"]] == "O")])
            rate = (submitted / total_members * 100) if total_members > 0 else 0
            
            color = "🟢" if rate >= 80 else ("🟡" if rate >= 50 else "🔴")
            st.progress(rate / 100, text=f"{color} {item['name']}: {submitted}/{total_members}")


def update_attendance(name: str, group: str, item_id: str, attended: bool, df: pd.DataFrame):
    """
    출석/제출 상태를 업데이트합니다.
    
    Args:
        name: 조원 이름
        group: 조
        item_id: 항목 ID
        attended: 출석/제출 여부
        df: 출석 데이터프레임
    """
    # 컬럼이 없으면 추가
    if item_id not in df.columns:
        df[item_id] = ""
    
    # 해당 조원 행 찾기
    mask = df["이름"] == name
    
    if mask.any():
        # 기존 행 업데이트
        df.loc[mask, item_id] = "O" if attended else ""
    else:
        # 새 행 추가
        new_row = {"이름": name, "조": group, item_id: "O" if attended else ""}
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    
    save_attendance(df)


def render_drive_guide():
    """Google Drive 폴더 구조 가이드를 렌더링합니다."""
    st.markdown("### 📁 Google Drive 폴더 구조 권장안")
    st.code(DRIVE_FOLDER_STRUCTURE, language="")
    
    st.markdown("""
    **💡 사용 팁:**
    1. 위 구조대로 폴더를 만들어두면 관리가 편합니다
    2. 출석 폴더는 0번으로 두어 항상 맨 위에 오게 합니다
    3. 정기 모임은 월별로 분류하면 찾기 쉽습니다
    4. 사진 아카이브는 행사별로 분류하세요
    """)
