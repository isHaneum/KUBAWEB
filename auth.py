"""
KUBA 46기 캘린더 인증 관리
비밀번호 해싱 기반 보안 로그인 시스템
"""
import streamlit as st
import hashlib
import os
import pandas as pd


# 사용자 데이터 파일 경로
USERS_FILE = "/home/gksdm/kubaweb/data/users.csv"
ADMIN_NAME = "유한음"
ADMIN_GROUP = "Admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
LEADER_JOIN_CODE = "46kuba!"


def hash_password(password: str, salt: str = None) -> tuple:
    """비밀번호를 해싱합니다."""
    if salt is None:
        salt = os.urandom(16).hex()
    
    hash_obj = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        100000
    )
    return hash_obj.hex(), salt


def verify_password(password: str, hashed: str, salt: str) -> bool:
    """비밀번호를 검증합니다."""
    new_hash, _ = hash_password(password, salt)
    return new_hash == hashed


def init_users_file():
    """사용자 파일을 초기화합니다."""
    os.makedirs("/home/gksdm/kubaweb/data", exist_ok=True)
    
    if not os.path.exists(USERS_FILE):
        df = pd.DataFrame(columns=["이름", "조", "역할", "비밀번호해시", "솔트", "생성일"])
        df.to_csv(USERS_FILE, index=False)
    
    # 관리자 계정 보장
    try:
        df = pd.read_csv(USERS_FILE)
    except Exception:
        df = pd.DataFrame(columns=["이름", "조", "역할", "비밀번호해시", "솔트", "생성일"])
    
    admin_exists = len(df[(df["이름"] == ADMIN_NAME) & (df["조"] == ADMIN_GROUP)]) > 0
    if not admin_exists:
        admin_hash, admin_salt = hash_password(DEFAULT_ADMIN_PASSWORD)
        admin_df = pd.DataFrame([{
            "이름": ADMIN_NAME,
            "조": ADMIN_GROUP,
            "역할": "admin",
            "비밀번호해시": admin_hash,
            "솔트": admin_salt,
            "생성일": pd.Timestamp.now().strftime("%Y-%m-%d")
        }])
        df = pd.concat([df, admin_df], ignore_index=True)
        df.to_csv(USERS_FILE, index=False)


def load_users() -> pd.DataFrame:
    """사용자 목록을 로드합니다."""
    init_users_file()
    try:
        return pd.read_csv(USERS_FILE)
    except:
        return pd.DataFrame(columns=["이름", "조", "역할", "비밀번호해시", "솔트", "생성일"])


def save_users(df: pd.DataFrame):
    """사용자 목록을 저장합니다."""
    df.to_csv(USERS_FILE, index=False)


def register_user(name: str, group: str, role: str, password: str) -> tuple:
    """새 사용자를 등록합니다."""
    df = load_users()
    
    # 중복 확인
    if len(df[(df["이름"] == name) & (df["조"] == group)]) > 0:
        return False, "이미 등록된 사용자입니다."
    
    # 비밀번호 해싱
    pw_hash, salt = hash_password(password)
    
    # 새 사용자 추가
    new_user = pd.DataFrame([{
        "이름": name,
        "조": group,
        "역할": role,
        "비밀번호해시": pw_hash,
        "솔트": salt,
        "생성일": pd.Timestamp.now().strftime("%Y-%m-%d")
    }])
    
    df = pd.concat([df, new_user], ignore_index=True)
    save_users(df)
    
    return True, "등록이 완료되었습니다."


def authenticate_user(name: str, group: str, password: str) -> tuple:
    """사용자를 인증합니다."""
    df = load_users()
    
    # 사용자 찾기
    user = df[(df["이름"] == name) & (df["조"] == group)]
    
    if len(user) == 0:
        return False, None, "등록되지 않은 사용자입니다."
    
    user = user.iloc[0]
    
    # 비밀번호 검증
    if verify_password(password, user["비밀번호해시"], user["솔트"]):
        return True, user["역할"], "로그인 성공"
    else:
        return False, None, "비밀번호가 일치하지 않습니다."


def get_group_members(group: str) -> pd.DataFrame:
    """특정 조의 조원 목록을 반환합니다 (조장용)."""
    df = load_users()
    return df[df["조"] == group][["이름", "역할", "생성일"]]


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
    
    if 'login_mode' not in st.session_state:
        st.session_state['login_mode'] = 'login'  # 'login' or 'register'


def logout():
    """로그아웃하고 세션을 초기화합니다."""
    st.session_state['user_name'] = None
    st.session_state['user_group'] = None
    st.session_state['user_role'] = None
    st.session_state['selected_group'] = None
    st.session_state['login_mode'] = 'login'
    st.query_params.clear()
    st.rerun()


def render_login_page():
    """로그인/회원가입 화면을 렌더링합니다."""
    st.markdown("<div class='login-title'>KUBA CALENDAR</div>", unsafe_allow_html=True)
    st.markdown("<div class='login-subtitle'>KOREA UNIVERSITY BUDDY ASSISTANT</div>", unsafe_allow_html=True)
    
    # 로그인/회원가입 모드 전환 - 세로 배치로 오버플로 방지
    mode = st.session_state.get('login_mode', 'login')
    
    if st.button("로그인", use_container_width=True, 
                type="primary" if mode == 'login' else "secondary", key="btn_login_mode"):
        st.session_state['login_mode'] = 'login'
        st.rerun()
    
    if st.button("회원가입", use_container_width=True,
                type="primary" if mode == 'register' else "secondary", key="btn_register_mode"):
        st.session_state['login_mode'] = 'register'
        st.rerun()
    
    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)
    
    if mode == 'login':
        render_login_form()
    else:
        render_register_form()


def render_login_form():
    """로그인 폼을 렌더링합니다."""
    name_input = st.text_input("이름", placeholder="이름을 입력하세요", key="login_name")
    
    # 조 선택 - 7개 버튼 (탭 스타일)
    group_options = ["1조", "2조", "3조", "4조", "5조", "6조", "7조"]
    sel_group = st.session_state.get('selected_group')
    default_idx = group_options.index(sel_group) if sel_group in group_options else 0
    
    st.markdown("<div class='segmented-tabs segmented-tabs--seven'>", unsafe_allow_html=True)
    selected = st.radio(
        "소속 조 선택",
        group_options,
        index=default_idx,
        horizontal=True,
        key="login_group_select",
        label_visibility="collapsed"
    )
    st.markdown("</div>", unsafe_allow_html=True)
    
    if selected != sel_group:
        st.session_state['selected_group'] = selected
    sel_group = selected
    
    # 관리자 로그인
    if name_input.strip() == ADMIN_NAME:
        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
        if st.button("관리자 로그인", type="primary", use_container_width=True):
            st.session_state['user_name'] = ADMIN_NAME
            st.session_state['user_group'] = ADMIN_GROUP
            st.session_state['user_role'] = "admin"
            st.query_params["user"] = ADMIN_NAME
            st.query_params["group"] = ADMIN_GROUP
            st.query_params["role"] = "admin"
            st.rerun()
    
    # 일반 로그인
    elif sel_group and name_input.strip():
        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
        password = st.text_input("비밀번호", type="password", key="login_pw")
        
        if st.button("로그인", type="primary", use_container_width=True, key="login_submit"):
            success, role, msg = authenticate_user(name_input, sel_group, password)
            if success:
                st.session_state['user_name'] = name_input
                st.session_state['user_group'] = sel_group
                st.session_state['user_role'] = role
                st.query_params["user"] = name_input
                st.query_params["group"] = sel_group
                st.query_params["role"] = role
                st.rerun()
            else:
                if "등록되지 않은" in msg:
                    st.error("가입 완료되지 않은 사용자입니다. 회원가입을 진행해주세요.")
                else:
                    st.error(msg)
    
    elif sel_group and not name_input.strip():
        st.info("이름을 입력해주세요")
    elif name_input.strip() and not sel_group:
        st.info("소속 조를 선택해주세요")


def render_register_form():
    """회원가입 폼을 렌더링합니다."""
    st.markdown("<div class='section-title'>회원가입</div>", unsafe_allow_html=True)
    name_input = st.text_input("이름", placeholder="이름을 입력하세요", key="reg_name")
    
    # 조 선택 - 7개 버튼 (탭 스타일)
    group_options = ["1조", "2조", "3조", "4조", "5조", "6조", "7조"]
    sel_group = st.session_state.get('selected_group')
    default_idx = group_options.index(sel_group) if sel_group in group_options else 0
    
    st.markdown("<div class='segmented-tabs segmented-tabs--seven'>", unsafe_allow_html=True)
    selected = st.radio(
        "소속 조 선택",
        group_options,
        index=default_idx,
        horizontal=True,
        key="register_group_select",
        label_visibility="collapsed"
    )
    st.markdown("</div>", unsafe_allow_html=True)
    
    if selected != sel_group:
        st.session_state['selected_group'] = selected
    sel_group = selected
    
    if sel_group and name_input.strip():
        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
        
        st.markdown("<div class='segmented-tabs'>", unsafe_allow_html=True)
        role_option = st.radio("역할", ["조원", "조장/부장"], horizontal=True, key="reg_role", label_visibility="collapsed")
        st.markdown("</div>", unsafe_allow_html=True)
        role = "leader" if role_option == "조장/부장" else "member"

        join_code = ""
        if role == "leader":
            join_code = st.text_input("조장/부장 가입 코드", type="password", key="reg_leader_code")
        
        password = st.text_input("비밀번호", type="password", key="reg_pw", 
                                 help="4자리 이상 입력하세요")
        password_confirm = st.text_input("비밀번호 확인", type="password", key="reg_pw_confirm")
        
        if st.button("회원가입", type="primary", use_container_width=True, key="reg_submit"):
            if len(password) < 4:
                st.error("비밀번호는 4자리 이상이어야 합니다.")
            elif password != password_confirm:
                st.error("비밀번호가 일치하지 않습니다.")
            elif role == "leader" and join_code != LEADER_JOIN_CODE:
                st.error("조장/부장 가입 코드가 올바르지 않습니다.")
            else:
                success, msg = register_user(name_input, sel_group, role, password)
                if success:
                    st.success(msg + " 로그인해주세요.")
                    st.session_state['login_mode'] = 'login'
                    st.rerun()
                else:
                    st.error(msg)
    
    elif sel_group and not name_input.strip():
        st.info("이름을 입력해주세요")
    elif name_input.strip() and not sel_group:
        st.info("소속 조를 선택해주세요")


def is_logged_in():
    """로그인 상태를 확인합니다."""
    return st.session_state.get('user_name') is not None
