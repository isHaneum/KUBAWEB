"""
KUBA 캘린더 스타일 관리
Figma 디자인 시안 수준의 High-Quality UI
"""
import streamlit as st


def apply_styles():
    """Streamlit 앱에 CSS 스타일을 적용합니다."""
    st.set_page_config(page_title="KUBA CALENDAR", layout="centered")
    
    # 다크모드 상태 확인
    is_dark = st.session_state.get('dark_mode', False)
    
    # ============================================
    # 🎨 Design Tokens (Figma Specs)
    # ============================================
    if is_dark:
        # Dark Mode Colors
        primary = "#B82E2E"
        primary_hover = "#D43D3D"
        primary_light = "rgba(184, 46, 46, 0.15)"
        bg_main = "#0D0D0D"
        bg_secondary = "#1A1A1A"
        bg_card = "#1F1F1F"
        bg_input = "#252525"
        text_primary = "#FFFFFF"
        text_secondary = "#A0A0A0"
        text_muted = "#6B6B6B"
        border_color = "#2D2D2D"
        border_light = "#3A3A3A"
        shadow_color = "rgba(0, 0, 0, 0.4)"
        hover_bg = "#2A2A2A"
        tab_inactive_bg = "#252525"
        tab_inactive_text = "#808080"
        calendar_cell_bg = "#1A1A1A"
        calendar_today_bg = "#2D2518"
        calendar_today_border = "#FFD43B"
    else:
        # Light Mode Colors (Figma Specs)
        primary = "#881C1C"
        primary_hover = "#A82828"
        primary_light = "rgba(136, 28, 28, 0.08)"
        bg_main = "#FFFFFF"
        bg_secondary = "#F8F9FA"
        bg_card = "#FFFFFF"
        bg_input = "#FFFFFF"
        text_primary = "#333333"
        text_secondary = "#868E96"
        text_muted = "#ADB5BD"
        border_color = "#E9ECEF"
        border_light = "#F1F3F5"
        shadow_color = "rgba(0, 0, 0, 0.05)"
        hover_bg = "#FFF5F5"
        tab_inactive_bg = "#F1F3F5"
        tab_inactive_text = "#ADB5BD"
        calendar_cell_bg = "#FFFFFF"
        calendar_today_bg = "#FFF9DB"
        calendar_today_border = "#FFD43B"
    
    st.markdown(f"""
<style>
/* ============================================
   🔤 Font Import (Pretendard / Noto Sans KR)
   ============================================ */
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css');
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@300;400;500;600;700&display=swap');

/* ============================================
   🌐 Global Resets & Base Styles
   ============================================ */
*, *::before, *::after {{
    box-sizing: border-box;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}}

html, body, [class*="css"] {{
    font-family: 'Pretendard Variable', 'Pretendard', 'Noto Sans KR', -apple-system, BlinkMacSystemFont, sans-serif;
    background-color: {bg_main} !important;
    color: {text_primary} !important;
}}

.stApp {{
    background-color: {bg_main} !important;
}}

/* Hide Streamlit Header & Footer */
header[data-testid="stHeader"] {{
    visibility: hidden !important;
    height: 0 !important;
}}

#MainMenu {{
    visibility: hidden !important;
}}

footer {{
    visibility: hidden !important;
}}

div[data-testid="stDecoration"] {{
    visibility: hidden !important;
}}

/* Main Container - Mobile Optimized */
.block-container {{
    padding: 12px 16px 100px 16px !important;
    max-width: 480px !important;
    margin: 0 auto !important;
    background-color: {bg_main} !important;
}}

/* ============================================
   📝 Typography
   ============================================ */
h1, h2, h3, h4, h5, h6 {{
    font-family: 'Pretendard Variable', 'Pretendard', 'Noto Sans KR', sans-serif !important;
    color: {text_primary} !important;
    font-weight: 600 !important;
}}

p, span, div, label {{
    color: {text_primary} !important;
}}

/* Title Styles */
.main-title {{
    text-align: center;
    color: {primary} !important;
    font-size: 28px;
    font-weight: 700;
    margin: 16px 0 6px 0;
    letter-spacing: -0.5px;
}}

.sub-title {{
    text-align: center;
    color: {text_secondary} !important;
    font-size: 13px;
    font-weight: 400;
    margin-bottom: 24px;
}}

.login-title {{
    text-align: center;
    color: {primary} !important;
    font-size: 42px;
    font-weight: 800;
    margin: 32px 0 8px 0;
    letter-spacing: -1px;
}}

.login-subtitle {{
    text-align: center;
    color: {text_muted} !important;
    font-size: 11px;
    font-weight: 500;
    margin-bottom: 32px;
    letter-spacing: 3px;
    text-transform: uppercase;
}}

.month-title {{
    font-size: 20px;
    font-weight: 700;
    color: {text_primary} !important;
    text-align: center;
    line-height: 44px;
    height: 44px;
    display: flex;
    align-items: center;
    justify-content: center;
    letter-spacing: -0.3px;
}}

.section-title {{
    font-size: 15px;
    font-weight: 700;
    color: {text_primary} !important;
    margin: 28px 0 14px 0;
    padding-bottom: 10px;
    border-bottom: 2px solid {primary};
    letter-spacing: -0.3px;
}}

/* ============================================
   🔘 Navigation Tabs (Pill Style)
   ============================================ */
.stTabs {{
    background: transparent !important;
}}

.stTabs [data-baseweb="tab-list"] {{
    gap: 6px !important;
    background-color: {bg_secondary} !important;
    padding: 6px !important;
    border-radius: 16px !important;
    border: none !important;
    flex-wrap: nowrap !important;
}}

.stTabs [data-baseweb="tab"] {{
    flex: 1 !important;
    height: 42px !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    background-color: {tab_inactive_bg} !important;
    border-radius: 12px !important;
    color: {tab_inactive_text} !important;
    border: none !important;
    white-space: nowrap !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
    padding: 0 12px !important;
}}

.stTabs [data-baseweb="tab"]:hover {{
    background-color: {hover_bg} !important;
    color: {text_primary} !important;
}}

.stTabs [aria-selected="true"] {{
    background-color: {primary} !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 12px rgba(136, 28, 28, 0.3) !important;
    transform: scale(1.02);
}}

/* Tab Panel */
.stTabs [data-baseweb="tab-panel"] {{
    padding-top: 20px !important;
}}

/* Remove tab underline indicator */
.stTabs [data-baseweb="tab-highlight"] {{
    display: none !important;
}}

.stTabs [data-baseweb="tab-border"] {{
    display: none !important;
}}

/* ============================================
   📅 Calendar (HTML Table) - Core Component
   ============================================ */
.cal-table {{
    width: 100%;
    border-collapse: separate;
    border-spacing: 4px;
    table-layout: fixed;
    margin: 16px 0;
    background: {bg_card};
    box-shadow: 0 4px 20px {shadow_color};
    border-radius: 16px;
    padding: 12px;
    border: 1px solid {border_color};
}}

.cal-table th {{
    padding: 10px 4px;
    text-align: center;
    font-size: 12px;
    font-weight: 600;
    color: {text_secondary} !important;
    background: transparent;
    border-radius: 8px;
}}

.cal-table th.sun {{ 
    color: #FA5252 !important;
}}

.cal-table th.sat {{ 
    color: #339AF0 !important;
}}

.cal-table td {{
    padding: 4px;
    text-align: right;
    vertical-align: top;
    height: 56px;
    border-radius: 10px;
    background-color: {calendar_cell_bg};
    border: 1px solid {border_light};
    transition: all 0.15s ease;
    position: relative;
}}

.cal-table td:hover {{
    background-color: {hover_bg};
    transform: translateY(-1px);
    box-shadow: 0 2px 8px {shadow_color};
}}

.cal-table td.empty {{
    background-color: transparent;
    border: 1px dashed {border_light};
}}

.cal-table td.empty:hover {{
    transform: none;
    box-shadow: none;
}}

.cal-table td.today {{
    background-color: {calendar_today_bg} !important;
    box-shadow: inset 0 0 0 2px {calendar_today_border} !important;
}}

.cal-table td.official {{
    box-shadow: inset 0 0 0 2px {primary} !important;
}}

.cal-table td.today.official {{
    box-shadow: inset 0 0 0 2px {primary}, inset 0 0 0 4px {calendar_today_border} !important;
}}

/* Date Number - Top Right, Lighter Weight */
.date-num {{
    font-size: 12px;
    font-weight: 500;
    display: block;
    text-align: right;
    padding-right: 4px;
    margin-bottom: 2px;
    color: {text_primary} !important;
}}

.date-num.sun {{ color: #FA5252 !important; }}
.date-num.sat {{ color: #339AF0 !important; }}

/* Holiday Label */
.holiday-label {{
    font-size: 8px;
    color: #FA5252 !important;
    font-weight: 500;
    display: block;
    text-align: center;
    margin-top: 1px;
}}

/* Schedule Label */
.schedule-label {{
    font-size: 7px;
    color: {primary} !important;
    font-weight: 600;
    background: {primary_light};
    border-radius: 4px;
    padding: 2px 4px;
    margin-top: 2px;
    display: inline-block;
}}

/* Activity Dots */
.activity-dot {{
    width: 6px;
    height: 6px;
    border-radius: 50%;
    display: inline-block;
    margin: 0 1px;
}}

.dot-bobjo {{ background: #FF6B6B; }}
.dot-mission {{ background: #51CF66; }}
.dot-langex {{ background: #339AF0; }}
.dot-weekend {{ background: #FAB005; }}

/* Activity Marker - Full Cell Background */
.activity-marker {{
    position: absolute;
    bottom: 4px;
    left: 4px;
    right: 4px;
    padding: 2px 4px;
    border-radius: 6px;
    font-size: 8px;
    font-weight: 600;
    text-align: center;
    color: #FFFFFF !important;
}}

.marker-bobjo {{ background: linear-gradient(135deg, #FF6B6B, #FA5252); }}
.marker-mission {{ background: linear-gradient(135deg, #51CF66, #40C057); }}
.marker-langex {{ background: linear-gradient(135deg, #339AF0, #228BE6); }}
.marker-weekend {{ background: linear-gradient(135deg, #FAB005, #F59F00); }}

/* ============================================
   🎴 Info Cards (Activity List)
   ============================================ */
.info-card {{
    background: {bg_card};
    padding: 16px;
    border-radius: 16px;
    margin-bottom: 12px;
    border: 1px solid {border_color};
    box-shadow: 0 4px 20px {shadow_color};
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    cursor: pointer;
}}

.info-card:hover {{
    transform: translateY(-2px);
    box-shadow: 0 8px 30px {shadow_color};
    border-color: {primary};
}}

.info-card-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 10px;
}}

.info-card-badge {{
    display: inline-block;
    padding: 4px 10px;
    border-radius: 20px;
    font-size: 11px;
    font-weight: 600;
    color: #FFFFFF !important;
}}

.badge-bobjo {{ background: linear-gradient(135deg, #FF6B6B, #FA5252); }}
.badge-mission {{ background: linear-gradient(135deg, #51CF66, #40C057); }}
.badge-langex {{ background: linear-gradient(135deg, #339AF0, #228BE6); }}
.badge-weekend {{ background: linear-gradient(135deg, #FAB005, #F59F00); }}
.badge-official {{ background: linear-gradient(135deg, {primary}, {primary_hover}); }}

.info-card-date {{
    font-size: 12px;
    color: {text_secondary} !important;
    font-weight: 500;
}}

.info-card-content {{
    font-size: 14px;
    color: {text_primary} !important;
    font-weight: 500;
    line-height: 1.5;
}}

.info-card-meta {{
    display: flex;
    gap: 12px;
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px solid {border_light};
}}

.info-card-meta-item {{
    font-size: 12px;
    color: {text_secondary} !important;
    display: flex;
    align-items: center;
    gap: 4px;
}}

/* Legacy Activity Item Styles */
.vote-container, .activity-item {{
    background: {bg_card};
    padding: 16px;
    border-radius: 16px;
    margin-bottom: 12px;
    border: 1px solid {border_color};
    box-shadow: 0 4px 20px {shadow_color};
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}}

.vote-container:hover, .activity-item:hover {{
    transform: translateY(-2px);
    box-shadow: 0 8px 30px {shadow_color};
}}

.activity-item-title {{
    font-weight: 600;
    color: {text_primary} !important;
    font-size: 14px;
    margin-bottom: 6px;
}}

.activity-item-content {{
    font-size: 13px;
    color: {text_secondary} !important;
    line-height: 1.6;
}}

/* ============================================
   🔲 Buttons
   ============================================ */
div.stButton > button {{
    border-radius: 12px !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    padding: 12px 20px !important;
    border: 1px solid {border_color} !important;
    min-height: 44px !important;
    background-color: {bg_card} !important;
    color: {text_primary} !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
    box-shadow: 0 2px 8px {shadow_color} !important;
}}

div.stButton > button:hover {{
    background-color: {hover_bg} !important;
    border-color: {primary} !important;
    transform: translateY(-1px) !important;
    box-shadow: 0 4px 12px {shadow_color} !important;
}}

div.stButton > button:active {{
    transform: translateY(0) !important;
}}

/* Primary Button */
div.stButton > button[kind="primary"],
div.stButton > button[data-testid="baseButton-primary"] {{
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%) !important;
    color: #FFFFFF !important;
    border: none !important;
    box-shadow: 0 4px 16px rgba(136, 28, 28, 0.3) !important;
}}

div.stButton > button[kind="primary"]:hover,
div.stButton > button[data-testid="baseButton-primary"]:hover {{
    box-shadow: 0 6px 20px rgba(136, 28, 28, 0.4) !important;
    transform: translateY(-2px) !important;
}}

/* Small Edit Button */
.edit-btn {{
    background: transparent !important;
    border: none !important;
    padding: 4px 8px !important;
    font-size: 16px !important;
    cursor: pointer;
    opacity: 0.6;
    transition: opacity 0.2s;
}}

.edit-btn:hover {{
    opacity: 1;
}}

/* ============================================
   📊 Statistics Box
   ============================================ */
.stats-container {{
    display: flex;
    justify-content: center;
    gap: 12px;
    margin: 24px 0;
}}

.stat-box {{
    flex: 1;
    max-width: 110px;
    background: linear-gradient(135deg, {primary} 0%, {primary_hover} 100%);
    padding: 16px 12px;
    border-radius: 16px;
    text-align: center;
    box-shadow: 0 4px 16px rgba(136, 28, 28, 0.25);
}}

.stat-label {{
    font-size: 11px;
    color: rgba(255,255,255,0.85) !important;
    font-weight: 500;
    margin-bottom: 4px;
}}

.stat-value {{
    font-size: 26px;
    font-weight: 700;
    color: #FFFFFF !important;
    letter-spacing: -1px;
}}

/* ============================================
   🏷️ Legend Box
   ============================================ */
.legend-box {{
    display: flex;
    justify-content: center;
    flex-wrap: wrap;
    gap: 14px;
    margin: 20px 0;
    padding: 14px 16px;
    background: {bg_secondary};
    border-radius: 14px;
    border: 1px solid {border_color};
}}

.legend-item {{
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    font-weight: 500;
    color: {text_secondary} !important;
}}

/* ============================================
   📝 Input Elements (Form Styling)
   ============================================ */
/* Text Input */
div[data-baseweb="input"] > div {{
    background-color: {bg_input} !important;
    border: 1.5px solid {border_color} !important;
    border-radius: 12px !important;
    transition: all 0.2s ease !important;
}}

div[data-baseweb="input"] > div:focus-within {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 3px {primary_light} !important;
}}

div[data-baseweb="input"] input {{
    color: {text_primary} !important;
    font-size: 14px !important;
}}

input::placeholder, textarea::placeholder {{
    color: {text_muted} !important;
    opacity: 1 !important;
}}

/* Select Box */
div[data-baseweb="select"] > div {{
    background-color: {bg_input} !important;
    border: 1.5px solid {border_color} !important;
    border-radius: 12px !important;
    transition: all 0.2s ease !important;
}}

div[data-baseweb="select"] > div:focus-within {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 3px {primary_light} !important;
}}

div[data-baseweb="select"] span {{
    color: {text_primary} !important;
}}

/* Select Dropdown */
div[data-baseweb="popover"] {{
    border-radius: 12px !important;
    overflow: hidden !important;
    box-shadow: 0 8px 30px {shadow_color} !important;
}}

div[data-baseweb="popover"] > div {{
    background-color: {bg_card} !important;
}}

div[data-baseweb="popover"] li {{
    background-color: {bg_card} !important;
    color: {text_primary} !important;
    padding: 12px 16px !important;
    transition: background 0.15s ease !important;
}}

div[data-baseweb="popover"] li:hover {{
    background-color: {hover_bg} !important;
}}

div[data-baseweb="popover"] li[aria-selected="true"] {{
    background-color: {primary_light} !important;
    color: {primary} !important;
}}

/* Date Input */
div[data-baseweb="input"][data-testid="stDateInput"] > div {{
    border-radius: 12px !important;
}}

/* Date Picker Calendar */
div[data-baseweb="calendar"] {{
    background-color: {bg_card} !important;
    border: 1px solid {border_color} !important;
    border-radius: 16px !important;
    box-shadow: 0 8px 30px {shadow_color} !important;
}}

div[data-baseweb="calendar-header"] * {{
    color: {text_primary} !important;
}}

div[data-baseweb="calendar"] thead * {{
    color: {text_secondary} !important;
}}

div[data-baseweb="calendar"] [role="gridcell"],
div[data-baseweb="calendar"] [role="gridcell"] > div {{
    color: {text_primary} !important;
    border-radius: 8px !important;
}}

div[data-baseweb="calendar"] [aria-selected="true"],
div[data-baseweb="calendar"] [aria-selected="true"] > div {{
    background-color: {primary} !important;
    color: #FFFFFF !important;
}}

/* Text Area */
div[data-baseweb="textarea"] > div {{
    background-color: {bg_input} !important;
    border: 1.5px solid {border_color} !important;
    border-radius: 12px !important;
}}

div[data-baseweb="textarea"] > div:focus-within {{
    border-color: {primary} !important;
    box-shadow: 0 0 0 3px {primary_light} !important;
}}

div[data-baseweb="textarea"] textarea {{
    color: {text_primary} !important;
}}

/* ============================================
   🔽 Expander
   ============================================ */
.streamlit-expanderHeader {{
    background-color: {bg_secondary} !important;
    border-radius: 12px !important;
    border: 1px solid {border_color} !important;
    color: {text_primary} !important;
    font-weight: 600 !important;
    padding: 12px 16px !important;
}}

.streamlit-expanderHeader:hover {{
    background-color: {hover_bg} !important;
    border-color: {primary} !important;
}}

.streamlit-expanderContent {{
    background-color: {bg_card} !important;
    border: 1px solid {border_color} !important;
    border-top: none !important;
    border-radius: 0 0 12px 12px !important;
    padding: 16px !important;
}}

details[open] > summary {{
    border-radius: 12px 12px 0 0 !important;
}}

/* ============================================
   ✅ Checkbox & Radio
   ============================================ */
div[data-testid="stCheckbox"] label span {{
    color: {text_primary} !important;
}}

div[data-testid="stRadio"] label {{
    color: {text_primary} !important;
}}

div[data-baseweb="checkbox"] {{
    border-radius: 6px !important;
}}

/* ============================================
   📊 Metric
   ============================================ */
div[data-testid="stMetricValue"] {{
    color: {text_primary} !important;
    font-weight: 700 !important;
}}

div[data-testid="stMetricLabel"] {{
    color: {text_secondary} !important;
}}

/* ============================================
   📱 Horizontal Layout (Columns)
   ============================================ */
div[data-testid="stHorizontalBlock"] {{
    display: flex !important;
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    gap: 8px !important;
    align-items: center !important;
}}

div[data-testid="stHorizontalBlock"] > div {{
    flex: 1 1 0 !important;
    min-width: 0 !important;
}}

/* ============================================
   📱 Responsive Design (Mobile First)
   ============================================ */
@media screen and (max-width: 768px) {{
    .block-container {{
        padding: 8px 12px 90px 12px !important;
        max-width: 100% !important;
    }}
    
    div[data-testid="stHorizontalBlock"] {{
        gap: 6px !important;
    }}
    
    div.stButton > button {{
        font-size: 12px !important;
        padding: 8px 12px !important;
        min-height: 40px !important;
    }}
    
    .cal-table {{
        padding: 8px;
        border-spacing: 3px;
    }}
    
    .cal-table td {{
        height: 52px;
    }}
    
    .cal-table th {{
        font-size: 11px;
        padding: 8px 2px;
    }}
    
    .date-num {{
        font-size: 11px;
    }}
    
    .stTabs [data-baseweb="tab"] {{
        font-size: 11px !important;
        height: 38px !important;
        padding: 0 8px !important;
    }}
    
    .info-card {{
        padding: 14px;
    }}
    
    .stat-box {{
        padding: 12px 8px;
    }}
    
    .stat-value {{
        font-size: 22px;
    }}
}}

@media screen and (max-width: 400px) {{
    .block-container {{
        padding: 6px 8px 80px 8px !important;
    }}
    
    div.stButton > button {{
        font-size: 11px !important;
        padding: 6px 8px !important;
    }}
    
    .month-title {{
        font-size: 18px;
    }}
    
    .main-title {{
        font-size: 24px;
    }}
    
    .stTabs [data-baseweb="tab"] {{
        font-size: 10px !important;
        height: 36px !important;
    }}
    
    .cal-table td {{
        height: 48px;
    }}
    
    .date-num {{
        font-size: 10px;
    }}
}}

/* ============================================
   🎭 Animations
   ============================================ */
@keyframes fadeIn {{
    from {{ opacity: 0; transform: translateY(10px); }}
    to {{ opacity: 1; transform: translateY(0); }}
}}

.info-card, .stat-box, .vote-container, .activity-item {{
    animation: fadeIn 0.3s ease-out;
}}

/* ============================================
   🎨 Scrollbar Styling
   ============================================ */
::-webkit-scrollbar {{
    width: 6px;
    height: 6px;
}}

::-webkit-scrollbar-track {{
    background: {bg_secondary};
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb {{
    background: {border_color};
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb:hover {{
    background: {text_muted};
}}

/* ============================================
   🖼️ Image & File Upload
   ============================================ */
div[data-testid="stFileUploader"] {{
    border: 2px dashed {border_color} !important;
    border-radius: 16px !important;
    padding: 20px !important;
    background: {bg_secondary} !important;
    transition: all 0.2s ease !important;
}}

div[data-testid="stFileUploader"]:hover {{
    border-color: {primary} !important;
    background: {primary_light} !important;
}}

div[data-testid="stFileUploader"] label {{
    color: {text_secondary} !important;
}}

/* ============================================
   ⚠️ Alerts & Messages
   ============================================ */
div[data-testid="stAlert"] {{
    border-radius: 12px !important;
    border: none !important;
}}

.stSuccess {{
    background-color: rgba(81, 207, 102, 0.1) !important;
    color: #2B8A3E !important;
}}

.stError {{
    background-color: rgba(250, 82, 82, 0.1) !important;
    color: #C92A2A !important;
}}

.stWarning {{
    background-color: rgba(250, 176, 5, 0.1) !important;
    color: #E67700 !important;
}}

.stInfo {{
    background-color: rgba(51, 154, 240, 0.1) !important;
    color: #1864AB !important;
}}
</style>
""", unsafe_allow_html=True)


def render_dark_mode_toggle():
    """다크모드 토글 버튼을 렌더링합니다."""
    is_dark = st.session_state.get('dark_mode', False)
    
    col1, col2 = st.columns([5, 1])
    with col2:
        icon = "☀️" if is_dark else "🌙"
        if st.button(icon, key="dark_toggle", help="다크모드 전환"):
            st.session_state['dark_mode'] = not is_dark
            st.rerun()


def render_info_card(card_type: str, title: str, date: str, content: str, meta: dict = None) -> str:
    """정보 카드 HTML을 생성합니다.
    
    Args:
        card_type: 'bobjo', 'mission', 'langex', 'weekend', 'official'
        title: 카드 제목/뱃지 텍스트
        date: 날짜 문자열
        content: 카드 내용
        meta: 추가 메타 정보 딕셔너리 (예: {'참여': '5명', '장소': '카페'})
    
    Returns:
        HTML 문자열
    """
    badge_class = f"badge-{card_type}"
    
    meta_html = ""
    if meta:
        meta_items = "".join([
            f'<div class="info-card-meta-item"><span>{k}:</span> {v}</div>'
            for k, v in meta.items()
        ])
        meta_html = f'<div class="info-card-meta">{meta_items}</div>'
    
    return f"""
    <div class="info-card">
        <div class="info-card-header">
            <span class="info-card-badge {badge_class}">{title}</span>
            <span class="info-card-date">{date}</span>
        </div>
        <div class="info-card-content">{content}</div>
        {meta_html}
    </div>
    """


def render_stat_box(label: str, value: str) -> str:
    """통계 박스 HTML을 생성합니다."""
    return f"""
    <div class="stat-box">
        <div class="stat-label">{label}</div>
        <div class="stat-value">{value}</div>
    </div>
    """


def render_legend() -> str:
    """범례 HTML을 생성합니다."""
    return """
    <div class="legend-box">
        <div class="legend-item">
            <span class="activity-dot dot-bobjo"></span>
            <span>밥조</span>
        </div>
        <div class="legend-item">
            <span class="activity-dot dot-mission"></span>
            <span>미션</span>
        </div>
        <div class="legend-item">
            <span class="activity-dot dot-langex"></span>
            <span>랭귀지</span>
        </div>
        <div class="legend-item">
            <span class="activity-dot dot-weekend"></span>
            <span>주말</span>
        </div>
    </div>
    """
