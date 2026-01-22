"""
KUBA 46기 캘린더 스타일 관리
세련된 미니멀 디자인 - Figma 수준 UI

📌 UI 설정은 ui_config.py에서 관리됩니다.
   버튼 크기, 달력 높이, 컬럼 간격 등 모든 수치는
   ui_config.py를 수정하면 자동으로 반영됩니다.
"""
import streamlit as st
from ui_config import generate_responsive_css


def apply_styles():
    """Streamlit 앱에 CSS 스타일을 적용합니다."""
    st.set_page_config(page_title="KUBA 46기 캘린더", layout="centered")
    
    # ui_config.py에서 반응형 CSS 가져오기
    responsive_css = generate_responsive_css()
    
    # 다크모드 상태 확인
    is_dark = st.session_state.get('dark_mode', False)
    
    # ============================================
    # 🎨 Design Tokens (Refined Crimson Palette)
    # ============================================
    if is_dark:
        # Dark Mode Colors - 강렬하고 세련된 다크 테마
        primary = "#C73642"  # 더 밝은 크림슨 (가독성 향상)
        primary_hover = "#E04856"  # 호버 시 더 밝게
        primary_light = "rgba(199, 54, 66, 0.15)"  # 배경 강조
        primary_rgb = "199, 54, 66"
        bg_main = "#0A0A0A"  # 더 깊은 검정
        bg_secondary = "#141414"  # 약간 밝은 검정
        bg_card = "#1A1A1A"  # 카드 배경
        bg_input = "#202020"  # 입력 필드 배경
        text_primary = "#FFFFFF"  # 순백색 (최고 대비)
        text_secondary = "#B0B0B0"  # 중간 회색
        text_muted = "#707070"  # 어두운 회색
        border_color = "rgba(255, 255, 255, 0.1)"  # 밝은 경계선
        border_light = "rgba(255, 255, 255, 0.05)"
        shadow_color = "rgba(0, 0, 0, 0.6)"  # 깊은 그림자
        hover_bg = "rgba(255, 255, 255, 0.05)"
        tab_inactive_bg = "#181818"
        tab_inactive_text = "#808080"
        calendar_cell_bg = "#161616"
        calendar_today_bg = "rgba(199, 54, 66, 0.15)"
        calendar_today_border = "#C73642"
        divider_color = "rgba(255, 255, 255, 0.08)"
    else:
        # Light Mode Colors - 선명한 크림슨 대비
        primary = "#8B2635"  # 깊은 크림슨
        primary_hover = "#A02D3C"
        primary_light = "rgba(139, 38, 53, 0.10)"
        primary_rgb = "139, 38, 53"
        bg_main = "#F8F6F7"
        bg_secondary = "#F1EFF1"
        bg_card = "#FFFFFF"
        bg_input = "#FFFFFF"
        text_primary = "#1A1A1A"
        text_secondary = "#3E3E3E"
        text_muted = "#7A7A7A"
        border_color = "rgba(0, 0, 0, 0.10)"
        border_light = "rgba(0, 0, 0, 0.05)"
        shadow_color = "rgba(0, 0, 0, 0.06)"
        hover_bg = "rgba(139, 38, 53, 0.06)"
        tab_inactive_bg = "#F4F4F6"
        tab_inactive_text = "#6B6B6B"
        calendar_cell_bg = "#FFFFFF"
        calendar_today_bg = "rgba(139, 38, 53, 0.12)"
        calendar_today_border = "#8B2635"
        divider_color = "rgba(0, 0, 0, 0.08)"
    
    st.markdown(f"""
<style>
/* ============================================
   🎯 CRITICAL: 모든 요소에 box-sizing 적용
   ============================================ */
/* ============================================
   🚨 CRITICAL: 절대 오버플로우 방지
   ============================================ */
*, *::before, *::after {{
    box-sizing: border-box !important;
    margin: 0;
    padding: 0;
}}

/* ============================================
   Font Import
   ============================================ */
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css');
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

/* ============================================
   🔒 Global Resets - 뷰포트 락
   ============================================ */
*, *::before, *::after {{
    box-sizing: border-box !important;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}}

html {{
    overflow-x: hidden !important;
    max-width: 100vw !important;
    width: 100vw !important;
    margin: 0 !important;
    padding: 0 !important;
    -webkit-text-size-adjust: 100%;
    text-size-adjust: 100%;
}}

body {{
    overflow-x: hidden !important;
    max-width: 100vw !important;
    width: 100vw !important;
    margin: 0 !important;
    padding: 0 !important;
}}

html, body, [class*="css"] {{
    font-family: 'Pretendard Variable', 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background-color: {bg_main} !important;
    color: {text_primary} !important;
    font-size: 14px;
    line-height: 1.5;
}}

.stApp {{
    background-color: {bg_main} !important;
    overflow-x: hidden !important;
    max-width: 100vw !important;
    width: 100vw !important;
}}

/* Hide Streamlit Elements */
header[data-testid="stHeader"],
#MainMenu, footer,
div[data-testid="stDecoration"] {{
    display: none !important;
}}

/* 🎯 Main Container - 제로 패딩 시작 */
.block-container {{
    padding: 12px 4px 80px 4px !important;
    max-width: 100vw !important;
    width: 100vw !important;
    margin: 0 !important;
    overflow-x: hidden !important;
    box-sizing: border-box !important;
}}

/* 모든 Streamlit 내부 요소 뷰포트 제약 */
.stApp > div,
.stApp > div > div,
.block-container > div {{
    max-width: 100vw !important;
    overflow-x: hidden !important;
    box-sizing: border-box !important;
}}

/* ============================================
   Typography
   ============================================ */
h1, h2, h3, h4, h5, h6 {{
    font-family: 'Pretendard Variable', 'Inter', sans-serif !important;
    color: {text_primary} !important;
    font-weight: 600 !important;
    letter-spacing: -0.02em;
}}

/* 모든 텍스트 요소에 강제 색상 */
p, span, div, label, li, td, th, strong, em, small, a {{
    color: {text_primary} !important;
}}

/* Streamlit 마크다운 텍스트 */
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] span,
[data-testid="stMarkdownContainer"] div,
[data-testid="stMarkdownContainer"] li {{
    color: {text_primary} !important;
}}

/* 라벨과 캡션 */
label, .stTextInput label, .stTextArea label,
.stSelectbox label, .stMultiSelect label {{
    color: {text_primary} !important;
}}

/* Radio/Checkbox labels */
.stRadio label, .stCheckbox label {{
    color: {text_primary} !important;
}}

/* Main Title */
.main-title {{
    text-align: center;
    color: {primary} !important;
    font-size: 24px;
    font-weight: 700;
    margin: 20px 0 4px 0;
    letter-spacing: -0.03em;
}}

.sub-title {{
    text-align: center;
    color: {text_secondary} !important;
    font-size: 12px;
    font-weight: 500;
    margin-bottom: 20px;
    letter-spacing: 0.02em;
}}

/* 👤 사용자 정보 박스 - 크림슨 강조 */
.user-info-box {{
    text-align: center;
    color: {text_primary} !important;
    font-size: 13px;
    font-weight: 600;
    margin: 12px auto 20px auto;
    padding: 12px 20px;
    border: 2px solid {primary};
    border-radius: 12px;
    background: linear-gradient(135deg, {bg_card} 0%, {primary_light} 100%);
    max-width: 300px;
    box-shadow: 0 2px 8px rgba({primary_rgb}, 0.15);
}}

/* 타이틀 버튼 스타일 - 다크모드 토글 */
div.stButton:first-child > button {{
    background: {primary} !important;
    color: #FFFFFF !important;
    font-size: 18px !important;
    font-weight: 700 !important;
    border: none !important;
    padding: 12px 16px !important;
    letter-spacing: -0.02em !important;
}}

.login-title {{
    text-align: center;
    color: {primary} !important;
    font-size: 32px;
    font-weight: 700;
    margin: 40px 0 6px 0;
    letter-spacing: -0.03em;
}}

.login-subtitle {{
    text-align: center;
    color: {text_muted} !important;
    font-size: 11px;
    font-weight: 500;
    margin-bottom: 36px;
    letter-spacing: 0.15em;
    text-transform: uppercase;
}}

.month-title {{
    font-size: 18px;
    font-weight: 600;
    color: {text_primary} !important;
    text-align: center;
    line-height: 44px;
}}

/* 캘린더 네비게이션 - 심플 화살표 */
.calendar-nav {{
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 16px;
    margin: 8px 0 16px 0;
}}

.nav-arrow {{
    background: transparent !important;
    border: none !important;
    font-size: 28px !important;
    font-weight: 300 !important;
    color: {text_secondary} !important;
    cursor: pointer !important;
    padding: 4px 12px !important;
    transition: color 0.2s ease !important;
    line-height: 1 !important;
}}

.nav-arrow:hover {{
    color: {primary} !important;
}}

.nav-arrow:active {{
    color: {primary_hover} !important;
    transform: scale(0.95);
}}

/* 캘린더 월 네비게이션 버튼 스타일 오버라이드 */
button[key="prev_month"],
button[key="next_month"] {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    font-size: 24px !important;
    font-weight: 300 !important;
    color: {text_secondary} !important;
    padding: 2px 8px !important;
    min-height: unset !important;
    height: auto !important;
    width: auto !important;
}}

button[key="prev_month"]:hover,
button[key="next_month"]:hover {{
    background: transparent !important;
    color: {primary} !important;
    border: none !important;
    box-shadow: none !important;
    transform: none !important;
}}

button[key="prev_month"]:active,
button[key="next_month"]:active,
button[key="prev_month"]:focus,
button[key="next_month"]:focus {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    outline: none !important;
    color: {primary} !important;
}}

.section-title {{
    font-size: 13px;
    font-weight: 600;
    color: {text_secondary} !important;
    margin: 24px 0 12px 0;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}}

.section-divider {{
    height: 1px;
    background: {divider_color};
    margin: 20px 0;
}}

/* ============================================
   Navigation Tabs
   ============================================ */
.stTabs {{
    background: transparent !important;
}}

.stTabs [data-baseweb="tab-list"] {{
    gap: 2px !important;
    background-color: {bg_secondary} !important;
    padding: 3px !important;
    border-radius: 10px !important;
    border: none !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch !important;
    scrollbar-width: none !important;
    -ms-overflow-style: none !important;
    /* 오른쪽 그라데이션 그림자 제거 */
    mask-image: none !important;
    -webkit-mask-image: none !important;
    box-shadow: none !important;
}}

/* 탭 컨테이너 그림자 제거 */
.stTabs {{{{
    box-shadow: none !important;
}}}}

.stTabs > div {{{{
    box-shadow: none !important;
    mask-image: none !important;
    -webkit-mask-image: none !important;
}}}}

.stTabs [data-baseweb="tab-list"]::-webkit-scrollbar {{
    display: none !important;
}}

/* 오른쪽 그림자 및 모든 그라데이션 제거 */
.stTabs [data-baseweb="tab-list"]::before,
.stTabs [data-baseweb="tab-list"]::after {{
    display: none !important;
    content: none !important;
    background: none !important;
    width: 0 !important;
}}

/* 탭 컨테이너의 그라데이션 오버레이 제거 */
.stTabs > div:first-child {{
    mask-image: none !important;
    -webkit-mask-image: none !important;
}}

.stTabs [data-baseweb="tab"] {{
    flex: 0 0 auto !important;
    min-width: 65px !important;
    height: 32px !important;
    font-size: 12px !important;
    font-weight: 500 !important;
    background-color: transparent !important;
    border-radius: 7px !important;
    color: {tab_inactive_text} !important;
    border: none !important;
    transition: all 0.2s ease !important;
    padding: 0 10px !important;
    white-space: nowrap !important;
}}

.stTabs [data-baseweb="tab"]:hover {{
    background-color: {hover_bg} !important;
    color: {text_primary} !important;
}}

.stTabs [aria-selected="true"] {{
    background-color: {primary} !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
    box-shadow: 0 1px 2px {shadow_color} !important;
}}

.stTabs [data-baseweb="tab-panel"] {{
    padding-top: 12px !important;
}}

.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"] {{
    display: none !important;
}}

/* ============================================
   Calendar
   ============================================ */
.cal-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 3px;
    table-layout: fixed;
    margin: 12px 0;
    background: {bg_card};
    border-radius: 16px;
    padding: 12px;
    border: 1px solid {border_color};
}}

.cal-table th {{
    padding: 8px 2px;
    text-align: center;
    font-size: 11px;
    font-weight: 500;
    color: {text_muted} !important;
}}

.cal-table th.sun {{ color: #EF4444 !important; }}
.cal-table th.sat {{ color: #3B82F6 !important; }}

.cal-table td {{
    padding: 5px;
    text-align: right;
    vertical-align: top;
    height: 78px;  /* 52px → 78px (50% 증가) */
    border-radius: 8px;
    background-color: {calendar_cell_bg};
    border: 1px solid {border_light};
    transition: all 0.15s ease;
    position: relative;
}}

.cal-table td:hover {{
    background-color: {hover_bg};
}}

.cal-table td.empty {{
    background-color: transparent;
    border: none;
}}

.cal-table td.today {{
    background-color: {calendar_today_bg} !important;
    border: 1.5px solid {calendar_today_border} !important;
}}

.cal-table td.official {{
    border: 1.5px solid {primary} !important;
}}

.date-num {{
    font-size: 11px;
    font-weight: 500;
    display: block;
    text-align: right;
    padding-right: 3px;
    color: {text_primary} !important;
}}

.date-num.sun {{ color: #EF4444 !important; }}
.date-num.sat {{ color: #3B82F6 !important; }}

/* Activity Dots */
.activity-dot {{
    width: 5px;
    height: 5px;
    border-radius: 50%;
    display: inline-block;
    margin: 0 1px;
}}

.dot-bobjo {{ background: #EF4444; }}
.dot-mission {{ background: #22C55E; }}
.dot-langex {{ background: #3B82F6; }}
.dot-weekend {{ background: #F59E0B; }}

/* Schedule Label - 길이에 따라 폰트 크기 자동 조절 */
.schedule-label {{
    font-size: clamp(6px, 1.5vw, 9px);
    color: {text_primary} !important;
    font-weight: 600;
    background: {primary_light};
    border-radius: 4px;
    padding: 2px 3px;
    margin-top: 2px;
    display: block;
    text-align: center;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    line-height: 1.2;
}}

/* 긴 텍스트는 더 작게 */
.schedule-label.long {{
    font-size: 6px;
    padding: 1px 2px;
}}

/* 공식 일정 강조 */
.schedule-label.official {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: {primary} !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

/* 공휴일 스타일 - 공식행사와 유사하지만 색상 다르게 */
.schedule-label.holiday {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: #FF6B6B !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

/* 활동 라벨 - 공식행사 스타일 */
.schedule-label.activity-bobjo {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: #EF4444 !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

.schedule-label.activity-mission {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: #22C55E !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

.schedule-label.activity-langex {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: #3B82F6 !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

.schedule-label.activity-weekend {{
    font-size: clamp(6px, 1.5vw, 8px);
    padding: 2px 3px;
    border-radius: 4px;
    background: #F59E0B !important;
    color: #FFFFFF !important;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}}

/* ============================================
   Cards & Containers
   ============================================ */
.card {{
    background: {bg_card};
    padding: 16px;
    border-radius: 12px;
    margin-bottom: 10px;
    border: 1px solid {border_color};
    transition: all 0.2s ease;
}}

.card:hover {{
    border-color: {primary};
}}

.card-title {{
    font-weight: 600;
    color: {text_primary} !important;
    font-size: 14px;
    margin-bottom: 4px;
}}

.card-content {{
    font-size: 13px;
    color: {text_secondary} !important;
    line-height: 1.5;
}}

.card-meta {{
    font-size: 11px;
    color: {text_muted} !important;
    margin-top: 8px;
}}

/* 🎴 Activity Item - 세련된 카드 */
.activity-item {{
    background: {bg_card};
    padding: 14px 16px;
    border-radius: 12px;
    margin-bottom: 10px;
    border: 2px solid {border_color};
    box-shadow: 0 1px 4px {shadow_color};
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}}

.activity-item:hover {{
    border-color: {primary};
    transform: translateY(-1px);
    box-shadow: 0 4px 12px {shadow_color};
}}

.activity-item-title {{
    font-weight: 600;
    color: {text_primary} !important;
    font-size: 13px;
    margin-bottom: 4px;
}}

.activity-item-content {{
    font-size: 12px;
    color: {text_secondary} !important;
    line-height: 1.5;
}}

/* Vote Container */
.vote-container {{
    background: {bg_card};
    padding: 16px;
    border-radius: 12px;
    margin-bottom: 12px;
    border: 1px solid {border_color};
}}

/* ============================================
   🎯 Buttons - 세련된 크림슨 디자인
   ============================================ */
div.stButton > button {{
    border-radius: 12px !important;
    font-weight: 500 !important;
    font-size: 13px !important;
    padding: 12px 18px !important;
    border: 1.5px solid {border_color} !important;
    min-height: 44px !important;
    background-color: {bg_card} !important;
    color: {text_primary} !important;
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1) !important;
    width: 100% !important;
    box-shadow: 0 1px 3px {shadow_color} !important;
}}

div.stButton > button:hover {{
    background-color: {hover_bg} !important;
    border-color: {primary} !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px {shadow_color} !important;
}}

/* Primary Button - 강렬한 크림슨 그라데이션 */
div.stButton > button[kind="primary"],
div.stButton > button[data-testid="baseButton-primary"] {{
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    font-weight: 600 !important;
    box-shadow: 0 4px 12px rgba({primary_rgb}, 0.3) !important;
}}

div.stButton > button[kind="primary"]:hover,
div.stButton > button[data-testid="baseButton-primary"]:hover {{
    background: linear-gradient(135deg, {primary_hover} 0%, {primary} 100%) !important;
    box-shadow: 0 6px 20px rgba({primary_rgb}, 0.4) !important;
    transform: translateY(-2px) !important;
}}

div.stButton > button:active {{
    transform: scale(0.98) !important;
    box-shadow: 0 2px 6px {shadow_color} !important;
    background-color: {bg_card} !important;
    color: {text_primary} !important;
}}

div.stButton > button:focus {{
    outline: none !important;
    box-shadow: 0 0 0 2px rgba({primary_rgb}, 0.3) !important;
    background-color: {bg_card} !important;
    color: {text_primary} !important;
}}

div.stButton > button:focus:not(:focus-visible) {{
    box-shadow: 0 1px 3px {shadow_color} !important;
}}

div.stButton > button[kind="primary"]:active,
div.stButton > button[data-testid="baseButton-primary"]:active {{
    transform: scale(0.98) !important;
    box-shadow: 0 2px 8px rgba({primary_rgb}, 0.5) !important;
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%) !important;
    color: #FFFFFF !important;
}}

div.stButton > button[kind="primary"]:focus,
div.stButton > button[data-testid="baseButton-primary"]:focus {{
    outline: none !important;
    box-shadow: 0 0 0 3px rgba({primary_rgb}, 0.4) !important;
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%) !important;
    color: #FFFFFF !important;
}}

/* Calendar month nav buttons */
button[key="prev_month"],
button[key="next_month"] {{
    padding: 6px 8px !important;
    min-height: 36px !important;
    font-size: 14px !important;
}}

/* Title Button - 볼드체 강조 */
button[key="dark_toggle_title"] {{
    font-weight: 700 !important;
    letter-spacing: 0.5px !important;
}}

/* Secondary Button - 크림슨 테두리 */
div.stButton > button[kind="secondary"],
div.stButton > button[data-testid="baseButton-secondary"] {{
    background: {bg_card} !important;
    color: {primary} !important;
    border: 2px solid {primary} !important;
    font-weight: 600 !important;
}}

div.stButton > button[kind="secondary"]:hover,
div.stButton > button[data-testid="baseButton-secondary"]:hover {{
    background: {primary_light} !important;
    border-color: {primary_hover} !important;
    color: {primary_hover} !important;
}}

/* Small Action Button */
.btn-small {{
    padding: 8px 12px !important;
    font-size: 11px !important;
    min-height: 34px !important;
}}

/* Form Submit Button (폼 내 버튼) */
button[kind="secondaryFormSubmit"],
button[data-testid="baseButton-secondaryFormSubmit"] {{
    background: {bg_card} !important;
    color: {text_primary} !important;
    border: 1.5px solid {border_color} !important;
    border-radius: 10px !important;
    min-height: 42px !important;
}}

button[kind="secondaryFormSubmit"]:hover,
button[data-testid="baseButton-secondaryFormSubmit"]:hover {{
    background: {hover_bg} !important;
    border-color: {primary} !important;
}}

/* Icon Button - for dark mode toggle, etc */
.btn-icon {{
    width: 36px !important;
    height: 36px !important;
    padding: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    border-radius: 8px !important;
}}

/* Segmented Button (4등분 활동 유형 선택) */
.segment-group {{
    display: flex;
    border: 1px solid {border_color};
    border-radius: 10px;
    overflow: hidden;
    margin: 8px 0;
}}

.segment-btn {{
    flex: 1;
    padding: 10px 4px;
    background: {bg_card};
    border: none;
    border-right: 1px solid {border_color};
    font-size: 12px;
    font-weight: 500;
    color: {text_primary} !important;
    cursor: pointer;
    transition: all 0.2s;
    text-align: center;
}}

.segment-btn:last-child {{
    border-right: none;
}}

.segment-btn:hover {{
    background: {hover_bg};
}}

.segment-btn.active {{
    background: {primary} !important;
    color: #FFFFFF !important;
}}

.segment-btn.bobjo.active {{ background: #EF4444 !important; }}
.segment-btn.mission.active {{ background: #22C55E !important; }}
.segment-btn.langex.active {{ background: #3B82F6 !important; }}
.segment-btn.weekend.active {{ background: #F59E0B !important; }}

/* 월 네비게이션 버튼 (HTML 버튼) */
.month-nav-row {{
    display: flex;
    gap: 8px;
    margin-top: 8px;
}}

.month-nav-btn {{
    flex: 1;
    padding: 10px 16px;
    background: {bg_card};
    border: 1px solid {border_color};
    border-radius: 10px;
    font-size: 13px;
    font-weight: 500;
    color: {text_primary} !important;
    cursor: pointer;
    transition: all 0.15s;
    text-align: center;
}}

.month-nav-btn:hover {{
    background: {hover_bg};
    border-color: {text_muted};
}}

.month-nav-btn:active {{
    background: {primary_light};
}}

/* ============================================
   Statistics
   ============================================ */
.stats-container {{
    display: flex;
    justify-content: center;
    gap: 10px;
    margin: 20px 0;
}}

.stat-box {{
    flex: 1;
    max-width: 110px;
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%);
    padding: 16px 12px;
    border-radius: 14px;
    text-align: center;
    box-shadow: 0 4px 12px rgba({primary_rgb}, 0.3);
    transition: all 0.25s ease;
}}

.stat-box:hover {{
    transform: translateY(-2px);
    box-shadow: 0 6px 20px rgba({primary_rgb}, 0.4);
}}

.stat-label {{
    font-size: 11px;
    color: rgba(255,255,255,0.9) !important;
    font-weight: 600;
    margin-bottom: 4px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}}

.stat-value {{
    font-size: 24px;
    font-weight: 700;
    color: #FFFFFF !important;
}}

/* ============================================
   Legend
   ============================================ */
.legend-box {{
    display: flex;
    justify-content: center;
    flex-wrap: wrap;
    gap: 12px;
    margin: 16px 0;
    padding: 12px;
    background: {bg_secondary};
    border-radius: 10px;
}}

.legend-item {{
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    color: {text_secondary} !important;
}}

/* ============================================
   ✏️ Form Elements - 세련된 입력 필드
   ============================================ */
div[data-baseweb="input"] > div {{
    background-color: {bg_input} !important;
    border: 2px solid {primary} !important;
    border-radius: 12px !important;
    padding: 3px 6px !important;
    box-shadow: 0 1px 3px {shadow_color} !important;
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1) !important;
}}

div[data-baseweb="input"] > div:hover {{
    border-color: {primary_hover} !important;
}}

div[data-baseweb="input"] > div:focus-within {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 4px {primary_light}, 0 2px 8px {shadow_color} !important;
}}

div[data-baseweb="input"] input {{
    color: {text_primary} !important;
    font-size: 14px !important;
    padding: 10px 12px !important;
    font-weight: 500 !important;
}}

/* Textarea - 세련된 디자인 */
div[data-baseweb="base-input"] textarea {{
    background-color: {bg_input} !important;
    border: 2px solid {primary} !important;
    border-radius: 12px !important;
    color: {text_primary} !important;
    font-size: 14px !important;
    padding: 14px 16px !important;
    box-shadow: 0 1px 3px {shadow_color} !important;
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1) !important;
    font-weight: 500 !important;
}}

div[data-baseweb="base-input"] textarea:hover {{
    border-color: {primary_hover} !important;
}}

div[data-baseweb="base-input"] textarea:focus {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 4px {primary_light}, 0 2px 8px {shadow_color} !important;
    outline: none !important;
}}

input::placeholder, textarea::placeholder {{
    color: {text_muted} !important;
    opacity: 0.7 !important;
}}

/* ============================================
   🚨 CRITICAL: 모든 입력 필드 오버플로우 방지
   ============================================ */
/* 모든 input, textarea, select 요소 */
input, textarea, select {{
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}}

/* Streamlit Input 컨테이너 */
div[data-testid="stTextInput"],
div[data-testid="stTextArea"],
div[data-testid="stDateInput"],
div[data-testid="stTimeInput"],
div[data-testid="stNumberInput"] {{
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}}

div[data-testid="stTextInput"] > div,
div[data-testid="stTextArea"] > div,
div[data-testid="stDateInput"] > div,
div[data-testid="stTimeInput"] > div,
div[data-testid="stNumberInput"] > div {{
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}}

/* BaseWeb Input 컴포넌트 */
div[data-baseweb="input"],
div[data-baseweb="base-input"],
div[data-baseweb="textarea"],
div[data-baseweb="select"] {{
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
}}

div[data-baseweb="input"] > div,
div[data-baseweb="base-input"] > div {{
    width: 100% !important;
    max-width: 100% !important;
}}

/* 날짜 입력 특수 처리 - 매우 강력한 제약 */
div[data-testid="stDateInput"] input {{
    width: 100% !important;
    max-width: 100% !important;
    min-width: 0 !important;
    box-sizing: border-box !important;
}}

/* File Uploader - 사진 업로드 영역 */
section[data-testid="stFileUploader"] {{
    background-color: #FFFFFF !important;
    border: 2px dashed {primary} !important;
    border-radius: 12px !important;
    padding: 20px !important;
}}

section[data-testid="stFileUploader"]:hover {{
    border-color: {primary_hover} !important;
    background-color: #FFF5F5 !important;
}}

section[data-testid="stFileUploader"] label {{
    color: #1A1A1A !important;
    font-weight: 500 !important;
}}

/* 파일 업로더 내 모든 텍스트 - 흰색 배경에 검은 글씨 */
section[data-testid="stFileUploader"] span,
section[data-testid="stFileUploader"] div,
section[data-testid="stFileUploader"] p {{
    color: #1A1A1A !important;
}}

section[data-testid="stFileUploader"] button {{
    background-color: {primary} !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 8px !important;
    padding: 8px 16px !important;
    font-weight: 500 !important;
}}

section[data-testid="stFileUploader"] small {{
    color: #555555 !important;
}}

/* Select */
div[data-baseweb="select"] > div {{
    background-color: {bg_input} !important;
    border: 2px solid {primary} !important;
    border-radius: 10px !important;
}}

div[data-baseweb="select"] > div:focus-within {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 3px {primary_light} !important;
}}

div[data-baseweb="select"] input {{
    color: {text_primary} !important;
}}

div[data-baseweb="popover"] {{
    border-radius: 10px !important;
    box-shadow: 0 4px 20px {shadow_color} !important;
    border: 1px solid {border_color} !important;
}}

div[data-baseweb="popover"] > div {{
    background-color: {bg_card} !important;
}}

div[data-baseweb="popover"] li {{
    background-color: {bg_card} !important;
    color: {text_primary} !important;
    padding: 10px 14px !important;
}}

div[data-baseweb="popover"] li:hover {{
    background-color: {hover_bg} !important;
}}

/* Radio Button 스타일 */
div[data-testid="stRadio"] label {{
    color: {text_primary} !important;
}}

div[data-testid="stRadio"] label span,
div[data-testid="stRadio"] label div {{
    color: {text_primary} !important;
}}

/* Checkbox 스타일 */
div[data-testid="stCheckbox"] label {{
    color: {text_primary} !important;
}}

/* Date Picker - 메인 캘린더 스타일 적용 */
div[data-baseweb="calendar"] {{
    background-color: {bg_card} !important;
    border: 1px solid {border_color} !important;
    border-radius: 12px !important;
    padding: 8px !important;
}}

/* 연도 선택 숨기기 */
div[data-baseweb="calendar"] button[aria-label*="year"],
div[data-baseweb="calendar"] button[aria-label*="Year"] {{
    display: none !important;
}}

/* 월 헤더와 내비게이션 */
div[data-baseweb="calendar"] [role="button"],
div[data-baseweb="calendar"] button {{
    color: {text_primary} !important;
    background-color: transparent !important;
}}

div[data-baseweb="calendar"] [role="button"]:hover,
div[data-baseweb="calendar"] button:hover {{
    background-color: {hover_bg} !important;
}}

div[data-baseweb="calendar"] [role="button"]:focus,
div[data-baseweb="calendar"] button:focus {{
    outline: none !important;
    box-shadow: none !important;
    background-color: transparent !important;
    color: {text_primary} !important;
}}

div[data-baseweb="calendar"] [role="button"]:active,
div[data-baseweb="calendar"] button:active {{
    background-color: {hover_bg} !important;
    color: {text_primary} !important;
}}

/* 요일 헤더 */
div[data-baseweb="calendar"] [role="columnheader"] {{
    color: {text_secondary} !important;
}}

/* 날짜 셀 */
div[data-baseweb="calendar"] [aria-label*="day"],
div[data-baseweb="calendar"] [aria-label*="Day"] {{
    color: {text_primary} !important;
    background-color: {calendar_cell_bg} !important;
    border: 1px solid {border_light} !important;
    border-radius: 6px !important;
}}

/* 비활성화된 날짜 (다른 달) - Light/Dark 구분 */
div[data-baseweb="calendar"] [aria-disabled="true"] {{
    color: {text_muted} !important;
    background-color: {bg_secondary} !important;
    opacity: 0.3 !important;
}}

div[data-baseweb="calendar"] [aria-label*="day"]:hover,
div[data-baseweb="calendar"] [aria-label*="Day"]:hover {{
    background-color: {primary_light} !important;
    border-color: {primary} !important;
}}

div[data-baseweb="calendar"] [aria-label*="day"]:focus,
div[data-baseweb="calendar"] [aria-label*="Day"]:focus {{
    outline: none !important;
    box-shadow: none !important;
    background-color: {calendar_cell_bg} !important;
    color: {text_primary} !important;
}}

div[data-baseweb="calendar"] [aria-label*="day"]:active,
div[data-baseweb="calendar"] [aria-label*="Day"]:active {{
    background-color: {primary_light} !important;
    color: {text_primary} !important;
}}

div[data-baseweb="calendar"] [aria-selected="true"] {{
    background-color: {primary} !important;
    color: #FFFFFF !important;
    border-color: {primary} !important;
}}

/* ============================================
   Expander
   ============================================ */
.streamlit-expanderHeader {{
    background-color: {bg_secondary} !important;
    border-radius: 10px !important;
    border: 1px solid {border_color} !important;
    color: {text_primary} !important;
    font-weight: 500 !important;
    font-size: 13px !important;
    padding: 10px 14px !important;
}}

.streamlit-expanderHeader:hover {{
    background-color: {hover_bg} !important;
}}

.streamlit-expanderContent {{
    background-color: {bg_card} !important;
    border: 1px solid {border_color} !important;
    border-top: none !important;
    border-radius: 0 0 10px 10px !important;
    padding: 14px !important;
}}

.streamlit-expanderContent p,
.streamlit-expanderContent div,
.streamlit-expanderContent span,
.streamlit-expanderContent label {{
    color: {text_primary} !important;
}}

.streamlit-expanderContent small,
.streamlit-expanderContent [data-testid="stMarkdownContainer"] {{
    color: {text_primary} !important;
}}

/* 사용자 관리 화면 강제 검은색 텍스트 */
.streamlit-expanderContent * {{
    color: {text_primary} !important;
}}

details[open] > summary {{
    border-radius: 10px 10px 0 0 !important;
}}

/* ============================================
   🔔 Alerts - 세련된 메시지 디자인
   ============================================ */
div[data-testid="stAlert"] {{
    border-radius: 12px !important;
    border: none !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    padding: 14px 16px !important;
    box-shadow: 0 2px 8px {shadow_color} !important;
}}

/* Success - 크림슨 계열 */
div[data-testid="stAlert"][data-baseweb="notification"][kind="success"],
div[data-testid="stAlert"][class*="success"] {{
    background: linear-gradient(135deg, {primary_light} 0%, rgba({primary_rgb}, 0.05) 100%) !important;
    border-left: 4px solid {primary} !important;
    color: {text_primary} !important;
}}

/* Error */
div[data-testid="stAlert"][data-baseweb="notification"][kind="error"],
div[data-testid="stAlert"][class*="error"] {{
    background: linear-gradient(135deg, rgba(220, 38, 38, 0.1) 0%, rgba(220, 38, 38, 0.05) 100%) !important;
    border-left: 4px solid #DC2626 !important;
    color: {text_primary} !important;
}}

/* Info */
div[data-testid="stAlert"][data-baseweb="notification"][kind="info"],
div[data-testid="stAlert"][class*="info"] {{
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(59, 130, 246, 0.05) 100%) !important;
    border-left: 4px solid #3B82F6 !important;
    color: {text_primary} !important;
}}

/* Warning */
div[data-testid="stAlert"][data-baseweb="notification"][kind="warning"],
div[data-testid="stAlert"][class*="warning"] {{
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.1) 0%, rgba(245, 158, 11, 0.05) 100%) !important;
    border-left: 4px solid #F59E0B !important;
    color: {text_primary} !important;
}}

/* ============================================
   File Uploader
   ============================================ */
div[data-testid="stFileUploader"] {{
    border: 1.5px dashed {border_color} !important;
    border-radius: 12px !important;
    padding: 16px !important;
    background: {bg_secondary} !important;
}}

div[data-testid="stFileUploader"]:hover {{
    border-color: {primary} !important;
}}

/* ============================================
   Header Bar (Top Nav)
   ============================================ */
.header-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 8px 0;
    margin-bottom: 8px;
}}

.header-left {{
    display: flex;
    align-items: center;
    gap: 8px;
}}

.header-right {{
    display: flex;
    align-items: center;
    gap: 6px;
}}

/* ============================================
   Footer Actions
   ============================================ */
.footer-actions {{
    display: flex;
    justify-content: center;
    gap: 8px;
    margin-top: 24px;
    padding-top: 16px;
    border-top: 1px solid {divider_color};
}}

/* ============================================
   Badge
   ============================================ */
.badge {{
    display: inline-block;
    padding: 3px 8px;
    border-radius: 6px;
    font-size: 10px;
    font-weight: 600;
}}

.badge-primary {{
    background: {primary};
    color: #FFFFFF;
}}

.badge-success {{
    background: #22C55E;
    color: #FFFFFF;
}}

.badge-warning {{
    background: #F59E0B;
    color: #FFFFFF;
}}

.badge-info {{
    background: #3B82F6;
    color: #FFFFFF;
}}

/* Activity Type Badges */
.badge-bobjo {{ background: #EF4444; color: #FFFFFF; }}
.badge-mission {{ background: #22C55E; color: #FFFFFF; }}
.badge-langex {{ background: #3B82F6; color: #FFFFFF; }}
.badge-weekend {{ background: #F59E0B; color: #FFFFFF; }}
.badge-ipsil {{ background: #C73642; color: #FFFFFF; }}
.badge-eungti {{ background: #8B2635; color: #FFFFFF; }}
.badge-other {{ background: #64748B; color: #FFFFFF; }}

/* ============================================
   📋 Notice Board - 세련된 카드 디자인
   ============================================ */
.notice-card {{
    background: {primary_light};
    border: 2px solid {primary};
    border-radius: 14px;
    padding: 16px 18px;
    margin-bottom: 12px;
    box-shadow: 0 2px 8px {shadow_color};
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
    border-left: 4px solid {primary};
}}

.notice-card--important {{
    background: linear-gradient(135deg, {primary_light} 0%, rgba({primary_rgb}, 0.15) 100%);
    border-color: {primary_hover};
}}

.notice-card:hover {{
    transform: translateY(-2px);
    box-shadow: 0 6px 20px {shadow_color};
    border-color: {primary};
}}

.notice-title {{
    font-weight: 700;
    font-size: 14px;
    color: {primary} !important;
    margin-bottom: 6px;
    letter-spacing: -0.01em;
}}

.notice-content {{
    font-size: 12px;
    color: {text_secondary} !important;
    line-height: 1.6;
}}

.notice-date {{
    font-size: 10px;
    color: {text_muted} !important;
    margin-top: 8px;
    font-weight: 500;
}}

/* 선택된 조 표시 */
.selected-group-display {{
    background: {primary_light};
    border: 1px solid {primary};
    border-radius: 10px;
    padding: 12px 16px;
    text-align: center;
    margin: 8px 0;
}}

.selected-group-display strong {{
    color: {primary} !important;
    font-size: 15px;
    font-weight: 600;
}}

/* ============================================
   Ranking
   ============================================ */
.ranking-item {{
    display: flex;
    align-items: center;
    padding: 10px 12px;
    background: {bg_card};
    border: 1px solid {border_color};
    border-radius: 8px;
    margin-bottom: 6px;
}}

.ranking-position {{
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: {bg_secondary};
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 600;
    font-size: 12px;
    color: {text_primary} !important;
    margin-right: 10px;
}}

.ranking-position.top-1 {{ background: #FFD700; color: #000 !important; }}
.ranking-position.top-2 {{ background: #C0C0C0; color: #000 !important; }}
.ranking-position.top-3 {{ background: #CD7F32; color: #FFF !important; }}

.ranking-name {{
    flex: 1;
    font-weight: 500;
    font-size: 13px;
    color: {text_primary} !important;
}}

.ranking-score {{
    font-weight: 600;
    font-size: 14px;
    color: {primary} !important;
}}

/* ============================================
   Approval Status
   ============================================ */
.approval-pending {{
    color: #F59E0B !important;
    font-size: 11px;
    font-weight: 500;
}}

.approval-approved {{
    color: #22C55E !important;
    font-size: 11px;
    font-weight: 500;
}}

.approval-rejected {{
    color: #EF4444 !important;
    font-size: 11px;
    font-weight: 500;
}}

/* ============================================
   Responsive
   ============================================ */
/* 글로벌 오버플로 방지 */
html, body {{
    overflow-x: hidden !important;
    max-width: 100vw !important;
}}

.stApp {{
    overflow-x: hidden !important;
    max-width: 100vw !important;
}}

/* 모든 버튼 텍스트 가운데 정렬 */
div.stButton > button {{
    text-align: center !important;
}}

@media screen and (max-width: 768px) {{
    /* 🔒 전체 레이아웃 뷰포트 절대 락 */
    html, body {{
        overflow-x: hidden !important;
        width: 100vw !important;
        max-width: 100vw !important;
    }}
    
    .block-container {{
        padding: 4px 2px 90px 2px !important;
        max-width: 100vw !important;
        width: 100vw !important;
        overflow-x: hidden !important;
        box-sizing: border-box !important;
    }}
    
    .main .block-container {{
        width: 100vw !important;
        padding-left: 2px !important;
        padding-right: 2px !important;
    }}
    
    section[data-testid="stMain"],
    section[data-testid="stMain"] > div {{
        overflow-x: hidden !important;
        max-width: 100vw !important;
        width: 100vw !important;
    }}

    /* 모든 입력 필드 뷰포트 기반 */
    input[type="text"],
    input[type="date"],
    input[type="time"],
    textarea,
    select {{
        width: calc(100vw - 8px) !important;
        max-width: calc(100vw - 8px) !important;
        box-sizing: border-box !important;
    }}
    
    /* Streamlit 입력 위젯 */
    div[data-baseweb="input"],
    div[data-baseweb="select"],
    div[data-baseweb="textarea"],
    div[data-testid="stDateInput"],
    div[data-testid="stTimeInput"],
    div[data-testid="stTextInput"] {{
        width: 100% !important;
        max-width: calc(100vw - 8px) !important;
        box-sizing: border-box !important;
    }}
    
    div[data-testid="stDateInput"] > div,
    div[data-testid="stTimeInput"] > div,
    div[data-testid="stTextInput"] > div {{
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}

    /* 컬럼 수평 배열 - 간격 최소화 */
    [data-testid="column"] {{
        flex: 1 1 0 !important;
        min-width: 0 !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
        padding: 0 !important;
    }}
    
    div[data-testid="stHorizontalBlock"] {{
        flex-wrap: nowrap !important;
        gap: 1px !important;
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
        overflow-x: hidden !important;
        padding: 0 !important;
        margin: 0 !important;
    }}
    
    /* 2개 컬럼 - 간격 포함 계산 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2) ~ [data-testid="column"] {{
        max-width: 50% !important;
        width: 50% !important;
        flex: 0 0 50% !important;
    }}
    
    /* 3개 컬럼 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(3),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(3) ~ [data-testid="column"] {{
        max-width: calc(33.333% - 1px) !important;
        width: calc(33.333% - 1px) !important;
        flex: 0 0 calc(33.333% - 1px) !important;
    }}
    
    /* 4개 컬럼 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(4),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(4) ~ [data-testid="column"] {{
        max-width: calc(25% - 1px) !important;
        width: calc(25% - 1px) !important;
        flex: 0 0 calc(25% - 1px) !important;
    }}

    /* On small screens, allow tab list to scroll */
    .stTabs [data-baseweb="tab-list"] {{
        overflow-x: auto !important;
        flex-wrap: nowrap !important;
        -webkit-overflow-scrolling: touch;
        gap: 2px !important;
    }}
    .stTabs [data-baseweb="tab"] {{
        flex: 0 0 auto !important;
        min-width: 45px !important;
        font-size: 10px !important;
        padding: 6px 6px !important;
    }}
    
    /* 버튼 크기 축소 및 오버플로 완전 방지 */
    div.stButton > button {{
        font-size: 10px !important;
        padding: 5px 3px !important;
        min-height: 32px !important;
        max-width: 100% !important;
        width: 100% !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        white-space: nowrap !important;
        box-sizing: border-box !important;
        text-align: center !important;
        margin: 0 !important;
    }}
    
    /* 버튼 컨테이너도 오버플로 방지 */
    div.stButton {{
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}
    
    /* 모든 입력 필드 100% 너비 */
    input[type=\"text\"],
    input[type=\"date\"],
    input[type=\"time\"],
    input[type=\"number\"],
    textarea,
    select {{
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}
    
    /* Streamlit 입력 위젯 */
    div[data-baseweb=\"input\"],
    div[data-baseweb=\"select\"],
    div[data-baseweb=\"textarea\"] {{
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}
    
    /* 날짜/시간 입력 */
    div[data-testid=\"stDateInput\"],
    div[data-testid=\"stTimeInput\"],
    div[data-testid=\"stTextInput\"] {{
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}
    
    div[data-testid=\"stDateInput\"] > div,
    div[data-testid=\"stTimeInput\"] > div,
    div[data-testid=\"stTextInput\"] > div {{
        width: 100% !important;
        max-width: 100% !important;
    }}
    
    .cal-table td {{
        height: 78px;  /* 고정 높이 */
    }}
    
    .stTabs [data-baseweb="tab"] {{
        font-size: 10px !important;
        height: 34px !important;
    }}
    
    /* 조원 탭 4등분 */
    .stTabs[data-tabs-count="4"] [data-baseweb="tab"] {{
        flex: 1 1 25% !important;
        min-width: 25% !important;
        max-width: 25% !important;
    }}

    .stats-container {{
        flex-wrap: wrap;
        justify-content: center;
    }}
    .stat-box {{
        flex: 1 1 30%;
        max-width: none;
        min-width: 92px;
    }}
    .cal-table {{
        padding: 10px;
        border-spacing: 2px;
    }}
}}

@media screen and (max-width: 400px) {{
    .block-container {{
        padding: 4px 2px 80px 2px !important;
        width: 100vw !important;
    }}
    
    .main .block-container {{
        width: 100vw !important;
        padding-left: 2px !important;
        padding-right: 2px !important;
    }}
    
    /* 컬럼 간격 최소화 */
    [data-testid="column"] {{
        padding: 0 1px !important;
    }}
    
    div[data-testid="stHorizontalBlock"] {{
        gap: 2px !important;
    }}
    
    /* 2개 컬럼 */
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2),
    div[data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child:nth-last-child(2) ~ [data-testid="column"] {{
        max-width: calc(50% - 2px) !important;
        width: calc(50% - 2px) !important;
    }}
    
    div.stButton > button {{
        font-size: 9px !important;
        padding: 4px 2px !important;
        min-height: 30px !important;
    }}
    
    .main-title {{
        font-size: 18px !important;
    }}
    
    .month-title {{
        font-size: 14px !important;
    }}
    
    .stTabs [data-baseweb="tab"] {{
        font-size: 9px !important;
        min-width: 35px !important;
        padding: 4px 4px !important;
    }}
    
    .cal-table td {{
        height: 78px !important;  /* 고정 높이 */
    }}

    .cal-table {{
        padding: 6px !important;
    }}
}}

/* ============================================
   🧩 Segmented Tabs (라디오 버튼 탭 스타일)
   ============================================ */
.segmented-tabs {{
    margin: 6px 0 10px 0;
}}

.segmented-tabs div[data-testid="stRadio"] > div {{
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 4px !important;
    width: 100% !important;
    padding: 4px !important;
    background: {bg_secondary} !important;
    border-radius: 10px !important;
    box-sizing: border-box !important;
}}

.segmented-tabs div[data-testid="stRadio"] > div > label {{
    flex: 1 1 calc(25% - 4px) !important;
    min-width: 60px !important;
    background: {tab_inactive_bg} !important;
    border: 1px solid {border_color} !important;
    border-radius: 8px !important;
    padding: 8px 6px !important;
    margin: 0 !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    text-align: center !important;
    color: {tab_inactive_text} !important;
    transition: all 0.2s ease !important;
    cursor: pointer !important;
    box-sizing: border-box !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}}

.segmented-tabs div[data-testid="stRadio"] > div > label:hover {{
    border-color: {primary} !important;
    color: {text_primary} !important;
    background: {hover_bg} !important;
}}

.segmented-tabs div[data-testid="stRadio"] > div > label:has(input:checked) {{
    background: {primary} !important;
    border-color: {primary} !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
}}

.segmented-tabs div[data-testid="stRadio"] > div > label:has(input:checked) span {{
    color: #FFFFFF !important;
}}

.segmented-tabs div[data-testid="stRadio"] > div > label > div:first-child {{
    display: none !important;
}}

/* 7개 조 선택용 레이아웃 - 6개 첫줄, 7조만 두번째 줄 */
.segmented-tabs--seven div[data-testid="stRadio"] > div {{
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 4px !important;
}}

.segmented-tabs--seven div[data-testid="stRadio"] > div > label {{
    flex: 1 1 calc(16.666% - 4px) !important;
    min-width: calc(16.666% - 4px) !important;
    max-width: calc(16.666% - 4px) !important;
}}

/* 7번째 버튼(7조)만 전체 너비 */
.segmented-tabs--seven div[data-testid="stRadio"] > div > label:nth-child(7) {{
    flex: 1 1 100% !important;
    min-width: 100% !important;
    max-width: 100% !important;
}}

@media screen and (max-width: 768px) {{
    .segmented-tabs div[data-testid="stRadio"] > div > label {{
        flex: 1 1 calc(33.333% - 4px) !important;
        font-size: 11px !important;
        padding: 7px 4px !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label {{
        flex: 1 1 calc(16.666% - 4px) !important;
        min-width: calc(16.666% - 4px) !important;
        max-width: calc(16.666% - 4px) !important;
        font-size: 11px !important;
        padding: 7px 2px !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label:nth-child(7) {{
        flex: 1 1 100% !important;
        min-width: 100% !important;
        max-width: 100% !important;
    }}
}}

@media screen and (max-width: 480px) {{
    .segmented-tabs div[data-testid="stRadio"] > div > label {{
        flex: 1 1 calc(33.333% - 4px) !important;
        min-width: 48px !important;
        font-size: 10px !important;
        padding: 6px 2px !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label {{
        flex: 1 1 calc(16.666% - 3px) !important;
        min-width: calc(16.666% - 3px) !important;
        max-width: calc(16.666% - 3px) !important;
        font-size: 10px !important;
        padding: 6px 1px !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label:nth-child(7) {{
        flex: 1 1 100% !important;
        min-width: 100% !important;
        max-width: 100% !important;
    }}
}}

@media screen and (max-width: 360px) {{
    div[data-testid="stRadio"] > div {{
        gap: 1px !important;
    }}
    
    div[data-testid="stRadio"] > div > label {{
        padding: 5px 0 !important;
        font-size: 9px !important;
        border-radius: 5px !important;
        border-width: 1px !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label {{
        flex: 1 1 calc(16.666% - 2px) !important;
        min-width: calc(16.666% - 2px) !important;
        max-width: calc(16.666% - 2px) !important;
        font-size: 9px !important;
        padding: 5px 0 !important;
    }}

    .segmented-tabs--seven div[data-testid="stRadio"] > div > label:nth-child(7) {{
        flex: 1 1 100% !important;
        min-width: 100% !important;
        max-width: 100% !important;
    }}
}}

/* ============================================
   Scrollbar
   ============================================ */
::-webkit-scrollbar {{
    width: 5px;
    height: 5px;
}}

::-webkit-scrollbar-track {{
    background: transparent;
}}

::-webkit-scrollbar-thumb {{
    background: {border_color};
    border-radius: 3px;
}}

/* ============================================
   Animation
   ============================================ */
@keyframes fadeIn {{
    from {{ opacity: 0; transform: translateY(8px); }}
    to {{ opacity: 1; transform: translateY(0); }}
}}

.card, .activity-item, .notice-card {{
    animation: fadeIn 0.25s ease-out;
}}

/* ============================================
   ui_config.py에서 생성된 반응형 CSS
   이 섹션은 자동으로 덮어씁니다
   ============================================ */
{responsive_css}

</style>
""", unsafe_allow_html=True)


def render_dark_mode_toggle():
    """다크모드 토글 버튼을 렌더링합니다. (비어있음 - kuba.py에서 직접 처리)"""
    pass
