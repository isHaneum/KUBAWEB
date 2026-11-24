/**
 * KUBA Main Application
 * 탭 전환 및 초기화
 */

document.addEventListener('DOMContentLoaded', () => {
    setupTabLayout();
    initTabs();
    initTheme();
    initTabDragScroll();
    initLiveDataReload();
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
    updateThemeBanner(savedTheme);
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
    updateThemeBanner(newTheme);
}

function updateThemeBanner(theme) {
    const src = theme === 'dark'
        ? '/static/images/branding/kuba47-banner-dark.png'
        : '/static/images/branding/kuba47-banner-light.png';
    document.querySelectorAll('[data-theme-banner]').forEach((banner) => {
        if (banner.getAttribute('src') !== src) banner.setAttribute('src', src);
    });
}

/**
 * 테마 아이콘 업데이트
 */
function updateThemeIcon(theme) {
    const icon = document.getElementById('theme-icon');
    if (icon) {
        icon.textContent = theme === 'dark' ? '' : '';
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
    const tabNav = document.querySelector('.tab-nav');
    const setActiveTabClass = () => {};

    // Apply a newly introduced default tab once per browser session/version.
    const defaultTab = tabNav?.dataset.defaultTab;
    const tabVersion = tabNav?.dataset.tabVersion;
    if (defaultTab && tabVersion && sessionStorage.getItem('kuba_tab_version') !== tabVersion) {
        sessionStorage.removeItem('kuba_active_tab');
        localStorage.removeItem('kuba_active_tab');
        sessionStorage.setItem('kuba_tab_version', tabVersion);
    }
    
    // 저장된 탭 복원
    // 창마다 서로 다른 탭을 보고 있을 수 있으므로 sessionStorage를 사용한다.
    let savedTab = sessionStorage.getItem('kuba_active_tab');
    if (!savedTab) {
        savedTab = localStorage.getItem('kuba_active_tab');
        if (savedTab) sessionStorage.setItem('kuba_active_tab', savedTab);
        localStorage.removeItem('kuba_active_tab');
    }
    if (savedTab === 'admin' && document.getElementById('tab-group')) savedTab = 'group';
    if (savedTab) {
        const savedBtn = Array.from(tabBtns).find(btn => btn.dataset.tab === savedTab);
        const savedPane = document.getElementById(`tab-${savedTab}`);
        if (savedBtn && savedPane) {
            tabBtns.forEach(b => b.classList.remove('active'));
            tabPanes.forEach(p => p.classList.remove('active'));
            savedBtn.classList.add('active');
            savedPane.classList.add('active');
            setActiveTabClass(savedTab);
            if (savedTab === 'hoi' && typeof initHoi === 'function') initHoi();
            if (savedTab === 'group' && typeof openGroupTab === 'function') openGroupTab();
        } else {
            sessionStorage.removeItem('kuba_active_tab');
            setActiveTabClass(document.querySelector('.tab-btn.active')?.dataset.tab || 'calendar');
        }
    } else {
        setActiveTabClass(document.querySelector('.tab-btn.active')?.dataset.tab || 'calendar');
    }
    
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabName = btn.dataset.tab;
            
            // 탭 상태 저장
            sessionStorage.setItem('kuba_active_tab', tabName);
            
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
            setActiveTabClass(tabName);
            if (tabName === 'hoi' && typeof initHoi === 'function') {
                initHoi();
            }
            if (tabName === 'group' && typeof openGroupTab === 'function') openGroupTab();
            if (tabName !== 'group' && typeof stopPendingPolling === 'function') stopPendingPolling();
            
            // 탭별 콜백 (initCalendar는 호출하지 않음 - 중복 방지)
            // 캘린더는 이미 초기화되어 있으므로 다시 호출할 필요 없음
            
            // 언어 번역 적용
            if (typeof setMainLang === 'function' && typeof mainLang !== 'undefined' && mainLang !== 'ko') {
                setTimeout(function() { setMainLang(mainLang); }, 100);
            }
        });
    });

    restoreReloadViewState();
}

const RELOAD_VIEW_STATE_KEY = 'kuba_reload_view_state_v1';
let _dataRevision = null;
let _reloadStarted = false;
let _revisionTimer = null;
let _revisionChannel = null;

function captureReloadViewState() {
    const activeTab = document.querySelector('.tab-btn.active')?.dataset.tab ||
        sessionStorage.getItem('kuba_active_tab') || 'calendar';
    const nestedTabs = {};
    document.querySelectorAll('.tab-pane').forEach((pane) => {
        const active = pane.querySelector('.sub-tab.active[data-subtab]');
        if (pane.id && active) nestedTabs[pane.id] = active.dataset.subtab;
    });
    const activePane = document.getElementById(`tab-${activeTab}`);
    const state = {
        activeTab,
        scrollY: window.scrollY,
        tabNavScrollLeft: document.querySelector('.tab-nav')?.scrollLeft || 0,
        nestedTabs,
        nestedScrollLeft: activePane ? Array.from(activePane.querySelectorAll('.sub-tabs')).map((el) => el.scrollLeft) : [],
        savedAt: Date.now()
    };
    sessionStorage.setItem('kuba_active_tab', activeTab);
    sessionStorage.setItem(RELOAD_VIEW_STATE_KEY, JSON.stringify(state));
}

function restoreReloadViewState() {
    let state;
    try {
        state = JSON.parse(sessionStorage.getItem(RELOAD_VIEW_STATE_KEY) || 'null');
    } catch (_) {
        state = null;
    }
    if (!state || Date.now() - Number(state.savedAt || 0) > 30000) return;
    sessionStorage.removeItem(RELOAD_VIEW_STATE_KEY);

    Object.entries(state.nestedTabs || {}).forEach(([paneId, subtab]) => {
        const pane = document.getElementById(paneId);
        const button = pane?.querySelector(`.sub-tab[data-subtab="${CSS.escape(subtab)}"]`);
        if (button && !button.classList.contains('active')) button.click();
    });

    const nav = document.querySelector('.tab-nav');
    if (nav) nav.scrollLeft = Number(state.tabNavScrollLeft || 0);
    const activePane = document.getElementById(`tab-${state.activeTab}`);
    if (activePane) {
        Array.from(activePane.querySelectorAll('.sub-tabs')).forEach((el, index) => {
            el.scrollLeft = Number((state.nestedScrollLeft || [])[index] || 0);
        });
    }

    const targetY = Math.max(0, Number(state.scrollY || 0));
    if (!targetY) return;
    let attempts = 0;
    const restoreScroll = () => {
        attempts += 1;
        const maxY = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        if (maxY >= targetY - 4 || attempts >= 12) {
            window.scrollTo({top: Math.min(targetY, maxY), behavior: 'auto'});
            return;
        }
        setTimeout(restoreScroll, 250);
    };
    requestAnimationFrame(restoreScroll);
}

// 편집 화면은 저장 후 자체적으로 UI를 갱신하므로 전체 새로고침 대상에서 제외한다.
const EDITING_PANE_SELECTOR = [
    '#tab-survey.active', '#tab-group.active', '#tab-admin.active',
    '#tab-activities.active', '#tab-buddy.active', '#tab-profile.active'
].join(', ');
// 사용자가 조작을 멈춘 뒤 이 시간이 지나야 다른 사람의 변경을 새로고침으로 반영한다.
const RELOAD_IDLE_MS = 60000;
let _lastUserActivity = Date.now();
let _pendingReload = false;

function isUserEditing() {
    if (document.querySelector(EDITING_PANE_SELECTOR)) return true;
    const el = document.activeElement;
    if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return true;
    // 모달·오버레이가 열려 있으면 작성 중인 내용을 잃지 않도록 미룬다.
    if (document.querySelector('.modal.active, .modal.show, .modal-overlay.active, dialog[open]')) return true;
    return false;
}

function reloadPreservingView() {
    _pendingReload = true;
    maybeReloadForNewData();
}

function maybeReloadForNewData() {
    if (!_pendingReload || _reloadStarted) return;
    // 편집 중이면 미루고, 화면을 보고 있는 동안에는 최근 조작이 없을 때만 새로고침한다.
    if (isUserEditing()) return;
    if (!document.hidden && Date.now() - _lastUserActivity < RELOAD_IDLE_MS) return;
    _reloadStarted = true;
    captureReloadViewState();
    window.location.reload();
}

async function checkDataRevision() {
    if (_reloadStarted) return;
    try {
        const response = await fetch('/api/data-revision', {
            credentials: 'include',
            cache: 'no-store',
            headers: {'Accept': 'application/json'}
        });
        if (!response.ok) return;
        const data = await response.json();
        const nextRevision = String(data.revision || '');
        if (!nextRevision) return;
        if (_dataRevision === null) {
            _dataRevision = nextRevision;
            return;
        }
        if (_dataRevision !== nextRevision) {
            _dataRevision = nextRevision;
            if (_revisionChannel) _revisionChannel.postMessage({type: 'data-changed'});
            reloadPreservingView();
        }
    } catch (_) {
        // 일시적인 네트워크 오류는 다음 주기의 확인으로 복구한다.
    }
}

function initLiveDataReload() {
    if (!document.querySelector('.tab-nav')) return;
    if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
    if ('BroadcastChannel' in window) {
        _revisionChannel = new BroadcastChannel('kuba-data-revision');
        _revisionChannel.addEventListener('message', (event) => {
            if (event.data?.type === 'data-changed') reloadPreservingView();
        });
    }
    const markActivity = () => { _lastUserActivity = Date.now(); };
    ['pointerdown', 'keydown', 'input', 'change', 'wheel', 'touchstart', 'scroll'].forEach((type) => {
        window.addEventListener(type, markActivity, {capture: true, passive: true});
    });
    // 초기 화면의 자체 로딩이 끝난 뒤 기준 revision을 잡는다.
    setTimeout(() => {
        checkDataRevision();
        _revisionTimer = setInterval(() => {
            checkDataRevision();
            maybeReloadForNewData();
        }, 4000);
    }, 1200);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') checkDataRevision();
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
