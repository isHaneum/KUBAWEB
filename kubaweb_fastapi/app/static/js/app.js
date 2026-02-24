/**
 * KUBA Main Application
 * 탭 전환 및 초기화
 */

document.addEventListener('DOMContentLoaded', () => {
    setupTabLayout();
    initTabs();
    initTheme();
    initTabDragScroll();
    // 초기 캘린더 로드
    if (typeof initCalendar === 'function') {
        initCalendar();
    }
});

/**
 * 테마 초기화
 */
function initTheme() {
    const savedTheme = localStorage.getItem('theme') || 'light';
    document.documentElement.setAttribute('data-theme', savedTheme);
    updateThemeIcon(savedTheme);
}

/**
 * 테마 토글
 */
function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme') || 'light';
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
    
    document.documentElement.setAttribute('data-theme', newTheme);
    localStorage.setItem('theme', newTheme);
    updateThemeIcon(newTheme);
}

/**
 * 테마 아이콘 업데이트
 */
function updateThemeIcon(theme) {
    const icon = document.getElementById('theme-icon');
    if (icon) {
        icon.textContent = theme === 'dark' ? '☀️' : '🌙';
    }
}

/**
 * 탭 레이아웃 설정 (5개까지 균등, 6개 이상 스크롤)
 */
function setupTabLayout() {
    const tabNav = document.querySelector('.tab-nav');
    const tabBtns = document.querySelectorAll('.tab-btn');
    
    if (tabNav && tabBtns.length > 0) {
        if (tabBtns.length > 5) {
            // 6개 이상: 스크롤 모드
            tabNav.classList.add('scrollable');
        } else {
            // 5개 이하: 균등 배분
            tabNav.classList.remove('scrollable');
        }
    }
}

/**
 * 탭 초기화
 */
function initTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');
    
    // 저장된 탭 복원
    const savedTab = localStorage.getItem('kuba_active_tab');
    if (savedTab) {
        const savedBtn = document.querySelector(`.tab-btn[data-tab="${savedTab}"]`);
        const savedPane = document.getElementById(`tab-${savedTab}`);
        if (savedBtn && savedPane) {
            tabBtns.forEach(b => b.classList.remove('active'));
            tabPanes.forEach(p => p.classList.remove('active'));
            savedBtn.classList.add('active');
            savedPane.classList.add('active');
        }
    }
    
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabName = btn.dataset.tab;
            
            // 탭 상태 저장
            localStorage.setItem('kuba_active_tab', tabName);
            
            // 모든 버튼 비활성화
            tabBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            
            // 모든 패널 숨기기
            tabPanes.forEach(pane => pane.classList.remove('active'));
            
            // 선택된 패널 표시
            const targetPane = document.getElementById(`tab-${tabName}`);
            if (targetPane) {
                targetPane.classList.add('active');
            }
            
            // 탭별 콜백 (initCalendar는 호출하지 않음 - 중복 방지)
            // 캘린더는 이미 초기화되어 있으므로 다시 호출할 필요 없음
            
            // 언어 번역 적용
            if (typeof setMainLang === 'function' && typeof mainLang !== 'undefined' && mainLang !== 'ko') {
                setTimeout(function() { setMainLang(mainLang); }, 100);
            }
        });
    });
}

/**
 * 날짜 포맷
 */
function formatDate(date) {
    const d = new Date(date);
    const year = d.getFullYear();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

/**
 * 현재 날짜 정보
 */
function getCurrentDate() {
    const now = new Date();
    return {
        year: now.getFullYear(),
        month: now.getMonth() + 1,
        day: now.getDate()
    };
}

/**
 * 탭 네비게이션 마우스 드래그 스크롤 (데스크탑)
 */
function initTabDragScroll() {
    const nav = document.querySelector('.tab-nav');
    if (!nav) return;
    
    let isDown = false;
    let startX = 0;
    let scrollLeft = 0;
    let moved = false;
    
    nav.addEventListener('mousedown', (e) => {
        isDown = true;
        moved = false;
        startX = e.pageX - nav.offsetLeft;
        scrollLeft = nav.scrollLeft;
        nav.style.cursor = 'grabbing';
        nav.style.userSelect = 'none';
    });
    
    nav.addEventListener('mouseleave', () => {
        if (isDown) { isDown = false; nav.style.cursor = 'grab'; nav.style.removeProperty('user-select'); }
    });
    
    nav.addEventListener('mouseup', (e) => {
        isDown = false;
        nav.style.cursor = 'grab';
        nav.style.removeProperty('user-select');
        // 드래그 중이었으면 클릭 이벤트 무시
        if (moved) {
            e.preventDefault();
            e.stopPropagation();
        }
    });
    
    nav.addEventListener('mousemove', (e) => {
        if (!isDown) return;
        e.preventDefault();
        const x = e.pageX - nav.offsetLeft;
        const walk = (x - startX) * 1.5;
        if (Math.abs(walk) > 3) moved = true;
        nav.scrollLeft = scrollLeft - walk;
    });
    
    // 6개 이상이면 grab 커서
    if (nav.querySelectorAll('.tab-btn').length > 5) {
        nav.style.cursor = 'grab';
    }
    
    // sub-tabs에도 동일 적용
    document.querySelectorAll('.sub-tabs').forEach(function(subNav) {
        let sd = false, sx = 0, sl = 0, sm = false;
        subNav.addEventListener('mousedown', (e) => { sd = true; sm = false; sx = e.pageX - subNav.offsetLeft; sl = subNav.scrollLeft; subNav.style.cursor = 'grabbing'; subNav.style.userSelect = 'none'; });
        subNav.addEventListener('mouseleave', () => { if (sd) { sd = false; subNav.style.cursor = 'grab'; subNav.style.removeProperty('user-select'); } });
        subNav.addEventListener('mouseup', (e) => { sd = false; subNav.style.cursor = 'grab'; subNav.style.removeProperty('user-select'); if (sm) { e.preventDefault(); e.stopPropagation(); } });
        subNav.addEventListener('mousemove', (e) => { if (!sd) return; e.preventDefault(); const x = e.pageX - subNav.offsetLeft; const w = (x - sx) * 1.5; if (Math.abs(w) > 3) sm = true; subNav.scrollLeft = sl - w; });
        subNav.style.cursor = 'grab';
    });
}
