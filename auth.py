"""
KUBA 캘린더 인증 관리
로그인/로그아웃 및 세션 관리 기능
"""
import streamlit as st


def init_session():
    """세션 상태를 초기화합니다."""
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
        from datetime import datetime
        st.session_state['view_month'] = datetime.now().month
    
    if 'selected_group' not in st.session_state:
        st.session_state['selected_group'] = None


def logout():
    """로그아웃하고 세션을 초기화합니다."""
    st.session_state['user_name'] = None
    st.session_state['user_group'] = None
    st.session_state['user_role'] = None
    st.session_state['selected_group'] = None
    st.query_params.clear()
    st.rerun()


def render_login_page():
    """로그인 화면을 렌더링합니다."""
    st.markdown("<div class='login-title'>KUBA</div>", unsafe_allow_html=True)
    st.markdown("<div class='login-subtitle'>KOREA UNIVERSITY BUDDY ASSISTANT</div>", unsafe_allow_html=True)
    
    # 이름 입력
    name_input = st.text_input("이름", placeholder="예: 홍길동", label_visibility="visible")
    
    st.markdown("<p style='font-weight:600; margin:15px 0 10px 0;'>소속 조</p>", unsafe_allow_html=True)
    
    sel_group = st.session_state.get('selected_group')
    
    # 조 선택 버튼 - HTML 버튼 사용 (모바일에서도 레이아웃 유지)
    group_btns_html = """
    <style>
    .group-btn-container {
        display: flex !important;
        flex-direction: row !important;
        gap: 8px;
        margin-bottom: 8px;
    }
    .group-btn-container-center {
        display: flex !important;
        flex-direction: row !important;
        gap: 8px;
        justify-content: center;
    }
    .group-btn {
        flex: 1;
        max-width: 25%;
        padding: 12px 8px;
        text-align: center;
        border-radius: 8px;
        font-weight: 600;
        cursor: pointer;
        border: 1px solid #dee2e6;
        background: #ffffff;
        color: #333333;
    }
    .group-btn-selected {
        background: #881c1c !important;
        color: #ffffff !important;
        border: none !important;
    }
    </style>
    """
    st.markdown(group_btns_html, unsafe_allow_html=True)
    
    # 1행: 1~4조 버튼
    cols1 = st.columns(4)
    for i, col in enumerate(cols1, 1):
        with col:
            grp = f"{i}조"
            btn_type = "primary" if sel_group == grp else "secondary"
            if st.button(grp, key=f"grp_btn_{i}", use_container_width=True, type=btn_type):
                st.session_state['selected_group'] = grp
                st.rerun()
    
    # 2행: 5~7조 버튼 (중앙 정렬)
    cols2 = st.columns([0.5, 1, 1, 1, 0.5])
    for i, col in enumerate([cols2[1], cols2[2], cols2[3]], 5):
        with col:
            grp = f"{i}조"
            btn_type = "primary" if sel_group == grp else "secondary"
            if st.button(grp, key=f"grp_btn_{i}", use_container_width=True, type=btn_type):
                st.session_state['selected_group'] = grp
                st.rerun()
    
    st.markdown("<div style='margin-top:20px;'></div>", unsafe_allow_html=True)
    
    # 관리자 로그인
    if name_input.lower() == "admin":
        if st.button("관리자 로그인", type="primary", use_container_width=True):
            st.session_state['user_name'] = "admin"
            st.session_state['user_group'] = "Admin"
            st.session_state['user_role'] = "admin"
            st.query_params["user"] = "admin"
            st.query_params["group"] = "Admin"
            st.query_params["role"] = "admin"
            st.rerun()
    
    # 일반/조장 로그인
    elif sel_group and name_input.strip():
        role = "leader" if ("조장" in name_input or "부장" in name_input) else "member"
        role_text = "조장" if role == "leader" else "조원"
        
        st.markdown(f"<p style='text-align:center; color:#881c1c; font-weight:500;'>{name_input}님 - {sel_group} - {role_text}</p>", unsafe_allow_html=True)
        
        if st.button("로그인", type="primary", use_container_width=True):
            st.session_state['user_name'] = name_input
            st.session_state['user_group'] = sel_group
            st.session_state['user_role'] = role
            st.query_params["user"] = name_input
            st.query_params["group"] = sel_group
            st.query_params["role"] = role
            st.rerun()
    
    elif sel_group and not name_input.strip():
        st.markdown("<p style='text-align:center; color:#e67700;'>이름을 입력해주세요</p>", unsafe_allow_html=True)
    
    elif name_input.strip() and not sel_group:
        st.markdown("<p style='text-align:center; color:#e67700;'>소속 조를 선택해주세요</p>", unsafe_allow_html=True)


def is_logged_in():
    """로그인 상태를 확인합니다."""
    return st.session_state.get('user_name') is not None
