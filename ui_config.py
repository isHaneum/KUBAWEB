"""
============================================================
KUBA 46기 캘린더 - UI 설정 파일
============================================================
이 파일에서 모든 UI 요소의 크기, 위치, 색상을 관리합니다.
변경사항은 앱 새로고침 시 즉시 적용됩니다.

사용법:
    from ui_config import UI_CONFIG, get_mobile_css
    
수정 시 주의:
    - 숫자 값은 px 단위입니다 (별도 표기 없으면)
    - 비율 값은 % 단위입니다
    - 색상은 HEX 또는 rgba() 형식입니다
============================================================
"""

# ============================================================
# 📱 반응형 브레이크포인트 (화면 너비 기준)
# ============================================================
BREAKPOINTS = {
    "mobile_small": 360,    # 작은 모바일 (iPhone SE 등)
    "mobile": 480,          # 일반 모바일
    "tablet": 768,          # 태블릿
    "desktop": 1024,        # 데스크톱
}

# ============================================================
# 📐 레이아웃 설정
# ============================================================
LAYOUT = {
    # ----- 컨테이너 패딩 (상, 우, 하, 좌) -----
    "container_padding": {
        "desktop": (16, 16, 100, 16),   # 데스크톱
        "tablet": (12, 8, 90, 8),       # 태블릿
        "mobile": (8, 4, 80, 4),        # 모바일
        "mobile_small": (4, 2, 70, 2),  # 작은 모바일
    },
    
    # ----- 컬럼 간격 (gap) -----
    "column_gap": {
        "desktop": 8,       # px
        "tablet": 6,
        "mobile": 4,
        "mobile_small": 2,
    },
    
    # ----- 컬럼 패딩 (좌우) -----
    "column_padding": {
        "desktop": 4,       # px
        "tablet": 3,
        "mobile": 2,
        "mobile_small": 1,
    },
}

# ============================================================
# 🔘 버튼 설정
# ============================================================
BUTTON = {
    # ----- 기본 버튼 크기 -----
    "height": {
        "desktop": 42,      # px
        "tablet": 38,
        "mobile": 34,
        "mobile_small": 30,
    },
    
    # ----- 폰트 크기 -----
    "font_size": {
        "desktop": 14,      # px
        "tablet": 12,
        "mobile": 10,
        "mobile_small": 9,
    },
    
    # ----- 패딩 (상하, 좌우) -----
    "padding": {
        "desktop": (10, 16),    # px
        "tablet": (8, 12),
        "mobile": (6, 4),
        "mobile_small": (4, 2),
    },
    
    # ----- 둥근 모서리 -----
    "border_radius": {
        "desktop": 10,      # px
        "tablet": 8,
        "mobile": 6,
        "mobile_small": 4,
    },
}

# ============================================================
# 📅 달력 설정
# ============================================================
CALENDAR = {
    # ----- 셀 높이 -----
    "cell_height": {
        "desktop": 80,      # px
        "tablet": 70,
        "mobile": 60,
        "mobile_small": 50,
    },
    
    # ----- 날짜 숫자 크기 -----
    "date_font_size": {
        "desktop": 14,      # px
        "tablet": 12,
        "mobile": 11,
        "mobile_small": 10,
    },
    
    # ----- 일정 라벨 크기 -----
    "label_font_size": {
        "desktop": 9,       # px
        "tablet": 8,
        "mobile": 7,
        "mobile_small": 6,
    },
    
    # ----- 테이블 패딩 -----
    "table_padding": {
        "desktop": 12,      # px
        "tablet": 10,
        "mobile": 6,
        "mobile_small": 4,
    },
}

# ============================================================
# 📑 탭 설정
# ============================================================
TAB = {
    # ----- 탭 높이 -----
    "height": {
        "desktop": 38,      # px
        "tablet": 34,
        "mobile": 32,
        "mobile_small": 28,
    },
    
    # ----- 폰트 크기 -----
    "font_size": {
        "desktop": 13,      # px
        "tablet": 11,
        "mobile": 10,
        "mobile_small": 9,
    },
    
    # ----- 최소 너비 -----
    "min_width": {
        "desktop": 80,      # px
        "tablet": 60,
        "mobile": 45,
        "mobile_small": 35,
    },
    
    # ----- 패딩 (좌우) -----
    "padding": {
        "desktop": 12,      # px
        "tablet": 8,
        "mobile": 6,
        "mobile_small": 4,
    },
}

# ============================================================
# 📝 입력 필드 설정
# ============================================================
INPUT = {
    # ----- 높이 -----
    "height": {
        "desktop": 42,      # px
        "tablet": 38,
        "mobile": 36,
        "mobile_small": 32,
    },
    
    # ----- 폰트 크기 -----
    "font_size": {
        "desktop": 14,      # px
        "tablet": 13,
        "mobile": 12,
        "mobile_small": 11,
    },
    
    # ----- 둥근 모서리 -----
    "border_radius": {
        "desktop": 10,      # px
        "tablet": 8,
        "mobile": 6,
        "mobile_small": 4,
    },
}

# ============================================================
# 🎨 타이틀/헤더 설정
# ============================================================
TYPOGRAPHY = {
    # ----- 메인 타이틀 -----
    "main_title": {
        "desktop": 24,      # px
        "tablet": 20,
        "mobile": 18,
        "mobile_small": 16,
    },
    
    # ----- 월 타이틀 -----
    "month_title": {
        "desktop": 18,      # px
        "tablet": 16,
        "mobile": 14,
        "mobile_small": 12,
    },
    
    # ----- 섹션 타이틀 -----
    "section_title": {
        "desktop": 14,      # px
        "tablet": 13,
        "mobile": 12,
        "mobile_small": 11,
    },
}


def get_value(config_dict: dict, screen_width: int) -> any:
    """
    화면 너비에 따라 적절한 설정값을 반환합니다.
    
    Args:
        config_dict: 디바이스별 값이 담긴 딕셔너리
        screen_width: 현재 화면 너비 (px)
    
    Returns:
        해당 화면 크기에 맞는 값
    """
    if screen_width <= BREAKPOINTS["mobile_small"]:
        return config_dict.get("mobile_small", config_dict.get("mobile"))
    elif screen_width <= BREAKPOINTS["mobile"]:
        return config_dict.get("mobile")
    elif screen_width <= BREAKPOINTS["tablet"]:
        return config_dict.get("tablet")
    else:
        return config_dict.get("desktop")


def generate_responsive_css() -> str:
    """
    UI 설정을 기반으로 반응형 CSS를 생성합니다.
    
    Returns:
        완성된 CSS 문자열
    """
    css = """
/* ============================================================
   AUTO-GENERATED RESPONSIVE CSS FROM ui_config.py
   이 CSS는 ui_config.py 설정을 기반으로 자동 생성됩니다.
============================================================ */

/* === 전역 오버플로 방지 === */
*, *::before, *::after {
    box-sizing: border-box !important;
}

html, body {
    overflow-x: hidden !important;
    max-width: 100vw !important;
    margin: 0 !important;
    padding: 0 !important;
}

.stApp {
    overflow-x: hidden !important;
    max-width: 100vw !important;
}

/* === 데스크톱 (기본) === */
.block-container {
    padding: %(dp_t)dpx %(dp_r)dpx %(dp_b)dpx %(dp_l)dpx !important;
    max-width: 100vw !important;
    width: 100%% !important;
    overflow-x: hidden !important;
}

div.stButton > button {
    min-height: %(btn_h_d)dpx !important;
    font-size: %(btn_f_d)dpx !important;
    padding: %(btn_p_d_t)dpx %(btn_p_d_l)dpx !important;
    border-radius: %(btn_r_d)dpx !important;
    width: 100%% !important;
    max-width: 100%% !important;
    text-align: center !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
}

.cal-table td {
    height: %(cal_h_d)dpx !important;
}

.stTabs [data-baseweb="tab"] {
    height: %(tab_h_d)dpx !important;
    font-size: %(tab_f_d)dpx !important;
    min-width: %(tab_w_d)dpx !important;
    padding: 0 %(tab_p_d)dpx !important;
}

/* === 태블릿 (768px 이하) === */
@media screen and (max-width: %(bp_tablet)dpx) {
    .block-container {
        padding: %(tp_t)dpx %(tp_r)dpx %(tp_b)dpx %(tp_l)dpx !important;
    }
    
    div.stButton > button {
        min-height: %(btn_h_t)dpx !important;
        font-size: %(btn_f_t)dpx !important;
        padding: %(btn_p_t_t)dpx %(btn_p_t_l)dpx !important;
        border-radius: %(btn_r_t)dpx !important;
    }
    
    .cal-table td {
        height: %(cal_h_t)dpx !important;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: %(tab_h_t)dpx !important;
        font-size: %(tab_f_t)dpx !important;
        min-width: %(tab_w_t)dpx !important;
    }
}

/* === 모바일 (480px 이하) === */
@media screen and (max-width: %(bp_mobile)dpx) {
    .block-container {
        padding: %(mp_t)dpx %(mp_r)dpx %(mp_b)dpx %(mp_l)dpx !important;
        width: 100vw !important;
    }
    
    /* 컬럼 설정 */
    [data-testid="column"] {
        flex: 1 1 0 !important;
        min-width: 0 !important;
        padding: 0 %(col_p_m)dpx !important;
    }
    
    div[data-testid="stHorizontalBlock"] {
        flex-wrap: nowrap !important;
        gap: %(col_g_m)dpx !important;
        width: 100%% !important;
        max-width: 100%% !important;
        overflow-x: hidden !important;
        padding: 0 !important;
        margin: 0 !important;
    }
    
    /* 2개 컬럼 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2) ~ [data-testid="column"] {
        max-width: calc(50%% - %(col_g_m)dpx) !important;
        width: calc(50%% - %(col_g_m)dpx) !important;
    }
    
    /* 3개 컬럼 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(3),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(3) ~ [data-testid="column"] {
        max-width: calc(33.33%% - %(col_g_m)dpx) !important;
        width: calc(33.33%% - %(col_g_m)dpx) !important;
    }
    
    div.stButton > button {
        min-height: %(btn_h_m)dpx !important;
        font-size: %(btn_f_m)dpx !important;
        padding: %(btn_p_m_t)dpx %(btn_p_m_l)dpx !important;
        border-radius: %(btn_r_m)dpx !important;
    }
    
    div.stButton {
        width: 100%% !important;
        max-width: 100%% !important;
    }
    
    .cal-table td {
        height: %(cal_h_m)dpx !important;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: %(tab_h_m)dpx !important;
        font-size: %(tab_f_m)dpx !important;
        min-width: %(tab_w_m)dpx !important;
        padding: 0 %(tab_p_m)dpx !important;
    }
    
    /* 입력 필드 100%% 너비 */
    input, textarea, select,
    div[data-baseweb="input"],
    div[data-baseweb="select"],
    div[data-testid="stDateInput"],
    div[data-testid="stTimeInput"],
    div[data-testid="stTextInput"] {
        width: 100%% !important;
        max-width: 100%% !important;
    }
}

/* === 작은 모바일 (360px 이하) === */
@media screen and (max-width: %(bp_mobile_small)dpx) {
    .block-container {
        padding: %(sp_t)dpx %(sp_r)dpx %(sp_b)dpx %(sp_l)dpx !important;
    }
    
    [data-testid="column"] {
        padding: 0 %(col_p_s)dpx !important;
    }
    
    div[data-testid="stHorizontalBlock"] {
        gap: %(col_g_s)dpx !important;
    }
    
    div.stButton > button {
        min-height: %(btn_h_s)dpx !important;
        font-size: %(btn_f_s)dpx !important;
        padding: %(btn_p_s_t)dpx %(btn_p_s_l)dpx !important;
        border-radius: %(btn_r_s)dpx !important;
    }
    
    .cal-table td {
        height: %(cal_h_s)dpx !important;
    }
    
    .stTabs [data-baseweb="tab"] {
        height: %(tab_h_s)dpx !important;
        font-size: %(tab_f_s)dpx !important;
        min-width: %(tab_w_s)dpx !important;
    }
    
    .main-title {
        font-size: %(title_s)dpx !important;
    }
    
    .month-title {
        font-size: %(month_s)dpx !important;
    }
}
""" % {
        # 브레이크포인트
        "bp_tablet": BREAKPOINTS["tablet"],
        "bp_mobile": BREAKPOINTS["mobile"],
        "bp_mobile_small": BREAKPOINTS["mobile_small"],
        
        # 데스크톱 패딩
        "dp_t": LAYOUT["container_padding"]["desktop"][0],
        "dp_r": LAYOUT["container_padding"]["desktop"][1],
        "dp_b": LAYOUT["container_padding"]["desktop"][2],
        "dp_l": LAYOUT["container_padding"]["desktop"][3],
        
        # 태블릿 패딩
        "tp_t": LAYOUT["container_padding"]["tablet"][0],
        "tp_r": LAYOUT["container_padding"]["tablet"][1],
        "tp_b": LAYOUT["container_padding"]["tablet"][2],
        "tp_l": LAYOUT["container_padding"]["tablet"][3],
        
        # 모바일 패딩
        "mp_t": LAYOUT["container_padding"]["mobile"][0],
        "mp_r": LAYOUT["container_padding"]["mobile"][1],
        "mp_b": LAYOUT["container_padding"]["mobile"][2],
        "mp_l": LAYOUT["container_padding"]["mobile"][3],
        
        # 작은 모바일 패딩
        "sp_t": LAYOUT["container_padding"]["mobile_small"][0],
        "sp_r": LAYOUT["container_padding"]["mobile_small"][1],
        "sp_b": LAYOUT["container_padding"]["mobile_small"][2],
        "sp_l": LAYOUT["container_padding"]["mobile_small"][3],
        
        # 컬럼 설정
        "col_g_m": LAYOUT["column_gap"]["mobile"],
        "col_g_s": LAYOUT["column_gap"]["mobile_small"],
        "col_p_m": LAYOUT["column_padding"]["mobile"],
        "col_p_s": LAYOUT["column_padding"]["mobile_small"],
        
        # 버튼 - 데스크톱
        "btn_h_d": BUTTON["height"]["desktop"],
        "btn_f_d": BUTTON["font_size"]["desktop"],
        "btn_p_d_t": BUTTON["padding"]["desktop"][0],
        "btn_p_d_l": BUTTON["padding"]["desktop"][1],
        "btn_r_d": BUTTON["border_radius"]["desktop"],
        
        # 버튼 - 태블릿
        "btn_h_t": BUTTON["height"]["tablet"],
        "btn_f_t": BUTTON["font_size"]["tablet"],
        "btn_p_t_t": BUTTON["padding"]["tablet"][0],
        "btn_p_t_l": BUTTON["padding"]["tablet"][1],
        "btn_r_t": BUTTON["border_radius"]["tablet"],
        
        # 버튼 - 모바일
        "btn_h_m": BUTTON["height"]["mobile"],
        "btn_f_m": BUTTON["font_size"]["mobile"],
        "btn_p_m_t": BUTTON["padding"]["mobile"][0],
        "btn_p_m_l": BUTTON["padding"]["mobile"][1],
        "btn_r_m": BUTTON["border_radius"]["mobile"],
        
        # 버튼 - 작은 모바일
        "btn_h_s": BUTTON["height"]["mobile_small"],
        "btn_f_s": BUTTON["font_size"]["mobile_small"],
        "btn_p_s_t": BUTTON["padding"]["mobile_small"][0],
        "btn_p_s_l": BUTTON["padding"]["mobile_small"][1],
        "btn_r_s": BUTTON["border_radius"]["mobile_small"],
        
        # 달력
        "cal_h_d": CALENDAR["cell_height"]["desktop"],
        "cal_h_t": CALENDAR["cell_height"]["tablet"],
        "cal_h_m": CALENDAR["cell_height"]["mobile"],
        "cal_h_s": CALENDAR["cell_height"]["mobile_small"],
        
        # 탭 - 데스크톱
        "tab_h_d": TAB["height"]["desktop"],
        "tab_f_d": TAB["font_size"]["desktop"],
        "tab_w_d": TAB["min_width"]["desktop"],
        "tab_p_d": TAB["padding"]["desktop"],
        
        # 탭 - 태블릿
        "tab_h_t": TAB["height"]["tablet"],
        "tab_f_t": TAB["font_size"]["tablet"],
        "tab_w_t": TAB["min_width"]["tablet"],
        
        # 탭 - 모바일
        "tab_h_m": TAB["height"]["mobile"],
        "tab_f_m": TAB["font_size"]["mobile"],
        "tab_w_m": TAB["min_width"]["mobile"],
        "tab_p_m": TAB["padding"]["mobile"],
        
        # 탭 - 작은 모바일
        "tab_h_s": TAB["height"]["mobile_small"],
        "tab_f_s": TAB["font_size"]["mobile_small"],
        "tab_w_s": TAB["min_width"]["mobile_small"],
        
        # 타이틀
        "title_s": TYPOGRAPHY["main_title"]["mobile_small"],
        "month_s": TYPOGRAPHY["month_title"]["mobile_small"],
    }
    
    return css


# ============================================================
# 📋 출석관리 설정 (조장 기능용)
# ============================================================
ATTENDANCE_CATEGORIES = {
    # ----- 공식 행사 출석 -----
    "official_events": [
        {"id": "jo_ot", "name": "조원 OT 출석", "required": True},
        {"id": "all_ot", "name": "전체 OT 출석", "required": True},
        {"id": "isf", "name": "ISF 출석", "required": True},
        {"id": "field_day", "name": "필드데이 출석", "required": True},
        {"id": "lenti", "name": "입실렌티 출석", "required": True},
    ],
    
    # ----- 정기 활동 출석 -----
    "regular_activities": [
        {"id": "bobjo", "name": "평일 조모임(밥조)", "required": False},
        {"id": "weekend", "name": "주말 조모임", "required": False},
    ],
    
    # ----- 기타 관리 -----
    "management": [
        {"id": "info", "name": "조원 신상정보", "required": True},
        {"id": "pledge", "name": "조원 서약서", "required": True},
        {"id": "goods", "name": "쿠잠 쿠티 사이즈 및 주문", "required": False},
        {"id": "meeting", "name": "버디쉽 회의", "required": False},
        {"id": "ppt", "name": "첫 조모임 피피티", "required": False},
    ],
}

# ----- Google Drive 폴더 구조 권장안 -----
DRIVE_FOLDER_STRUCTURE = """
📁 KUBA 46기 (루트)
├── 📁 0. 출석 폴더(중요)
│   ├── 📁 전체 OT 출석
│   ├── 📁 조원 OT 출석  
│   ├── 📁 ISF 출석
│   ├── 📁 필드데이 출석
│   └── 📁 입실렌티 출석
├── 📁 1. 첫 조모임 피피티
├── 📁 2. 조원 신상정보
├── 📁 3. 조원 서약서
├── 📁 4. 쿠잠 쿠티 사이즈 및 주문
├── 📁 5. 버디쉽 회의
├── 📁 6. 정기 모임
│   ├── 📁 1. 평일 조모임(밥조)
│   │   ├── 📁 2월
│   │   ├── 📁 3월
│   │   └── ...
│   └── 📁 2. 주말 조모임
│       ├── 📁 2월
│       └── ...
└── 📁 7. 사진 아카이브
    ├── 📁 공식행사
    └── 📁 조모임
"""

if __name__ == "__main__":
    # 테스트용: CSS 출력
    print(generate_responsive_css())
