/**
 * KUBA Main Application
 * 탭 전환, 초기화, 딥링크
 */

document.addEventListener('DOMContentLoaded', () => {
    setupTabLayout();
    initTabs();
    initTheme();
    initTabDragScroll();
    // 서베이 탭 표시 설정 로드
    loadSurveyTabVisibility();
    // 초기 캘린더 로드
    if (typeof initCalendar === 'function') {
        initCalendar();
    }
    
    // Deep link navigation (overrides saved tab)
    var deepLink = _parseDeepLink();
    if (deepLink) {
        setTimeout(function() { _navigateDeepLink(deepLink); }, 200);
    }
    
    // 초기 탭 체류 시간 추적 시작
    var activeBtn = document.querySelector('.tab-btn.active');
    if (activeBtn) trackTabEnter(activeBtn.dataset.tab);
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
 * 탭 체류 시간 추적 시스템
 * 탭 전환 시 이전 탭의 체류 시간을 서버에 전송
 */
var _tabTrackState = {
    currentTab: null,
    enterTime: null
};

function trackTabEnter(tabName) {
    // 이전 탭 체류 시간 전송
    trackTabLeave();
    // 새 탭 진입
    _tabTrackState.currentTab = tabName;
    _tabTrackState.enterTime = Date.now();
}

function trackTabLeave() {
    if (!_tabTrackState.currentTab || !_tabTrackState.enterTime) return;
    var durationSec = Math.round((Date.now() - _tabTrackState.enterTime) / 1000);
    if (durationSec < 1) durationSec = 1;
    if (durationSec > 7200) durationSec = 7200; // 최대 2시간 cap
    try {
        fetch('/api/analytics/track', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ tab: _tabTrackState.currentTab, duration: durationSec })
        }).catch(() => {});
    } catch (e) {}
    _tabTrackState.currentTab = null;
    _tabTrackState.enterTime = null;
}

// 페이지 닫을 때 남은 체류 시간 전송
window.addEventListener('beforeunload', function() {
    if (_tabTrackState.currentTab && _tabTrackState.enterTime) {
        var durationSec = Math.round((Date.now() - _tabTrackState.enterTime) / 1000);
        if (durationSec < 1) durationSec = 1;
        if (durationSec > 7200) durationSec = 7200;
        try {
            navigator.sendBeacon('/api/analytics/track',
                new Blob([JSON.stringify({ tab: _tabTrackState.currentTab, duration: durationSec })], { type: 'application/json' })
            );
        } catch (e) {}
    }
});

// 페이지 숨김(탭 전환 등) 시에도 전송
document.addEventListener('visibilitychange', function() {
    if (document.hidden) {
        trackTabLeave();
    } else {
        // 다시 보이면 현재 활성 탭 다시 추적 시작
        var activeBtn = document.querySelector('.tab-btn.active');
        if (activeBtn) {
            _tabTrackState.currentTab = activeBtn.dataset.tab;
            _tabTrackState.enterTime = Date.now();
        }
    }
});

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
            
            // 분석 추적 (체류 시간 기반)
            trackTabEnter(tabName);
            
            // URL 해시 업데이트
            _updateUrlHash(tabName);
            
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


/* ========================
   Deep Link System
   URL format: ?goto=tab/subtab/itemId or #tab/subtab/itemId
   ======================== */

/**
 * Parse deep link from ?goto= param, hash, or KUBA_GOTO template variable
 * Returns array like ['notices', 'group', '42'] or null
 */
function _parseDeepLink() {
    // Priority 1: ?goto= query parameter (works through login redirect)
    var params = new URLSearchParams(window.location.search);
    var goto = params.get('goto');
    if (goto) return goto.split('/').filter(Boolean);
    
    // Priority 2: KUBA_GOTO template variable (set by server)
    if (typeof KUBA_GOTO !== 'undefined' && KUBA_GOTO) {
        return KUBA_GOTO.split('/').filter(Boolean);
    }
    
    // Priority 3: URL hash
    var hash = window.location.hash.replace('#', '');
    if (hash) return hash.split('/').filter(Boolean);
    
    return null;
}

/**
 * Navigate to a deep link destination
 */
function _navigateDeepLink(parts) {
    if (!parts || parts.length === 0) return;
    var tabName = parts[0];
    var subName = parts.length > 1 ? parts[1] : null;
    var extraParts = parts.slice(2); // remaining segments (inner tab, itemId, etc.)
    
    // Click the main tab button
    var btn = document.querySelector('.tab-btn[data-tab="' + tabName + '"]');
    if (!btn) return;
    btn.click();
    
    // Clean ?goto= from URL (replace with hash)
    if (window.location.search.indexOf('goto=') >= 0) {
        history.replaceState(null, '', window.location.pathname + '#' + parts.join('/'));
    }
    
    // Navigate to sub-tab if specified
    if (subName) {
        setTimeout(function() {
            _navigateSubTab(tabName, subName, extraParts);
        }, 300);
    }
}

/**
 * Navigate to a sub-tab within a main tab
 * @param {string} tabName - main tab name
 * @param {string} subName - sub-tab name
 * @param {Array} extraParts - remaining path segments (inner tab, itemId, etc.)
 */
function _navigateSubTab(tabName, subName, extraParts) {
    extraParts = extraParts || [];
    var itemId = null;

    if (tabName === 'notices') {
        // Notices sub-tabs use onclick="showNoticeSubTab('xxx')"
        var subBtns = document.querySelectorAll('#tab-notices .sub-tab');
        subBtns.forEach(function(btn) {
            var onclick = btn.getAttribute('onclick') || '';
            if (onclick.indexOf("'" + subName + "'") >= 0) btn.click();
        });
        itemId = extraParts[0] || null;
    } else if (tabName === 'group') {
        // Group sub-tabs use data-subtab attribute
        var subBtn = document.querySelector('#tab-group .sub-tab[data-subtab="' + subName + '"]');
        if (subBtn) subBtn.click();
        itemId = extraParts[0] || null;
    } else if (tabName === 'admin') {
        // Admin sub-tabs use onclick="showAdminSubTab('xxx')"
        var subBtns = document.querySelectorAll('#tab-admin .sub-tab');
        subBtns.forEach(function(btn) {
            var onclick = btn.getAttribute('onclick') || '';
            if (onclick.indexOf("'" + subName + "'") >= 0) btn.click();
        });
        itemId = extraParts[0] || null;
    } else if (tabName === 'korean') {
        // Korean sub-tabs: slang, drink, quiz, ranking, group-rank
        if (typeof switchKoreanTab === 'function') {
            switchKoreanTab(subName);
        }
        // Activate the button visually
        document.querySelectorAll('.korean-sub-tab').forEach(function(btn) {
            btn.classList.remove('active');
            var onclick = btn.getAttribute('onclick') || '';
            if (onclick.indexOf("'" + subName + "'") >= 0) btn.classList.add('active');
        });
        // Handle nested drink sub-tabs: korean/drink/culture
        if (subName === 'drink' && extraParts[0] && typeof switchDrinkTab === 'function') {
            setTimeout(function() { switchDrinkTab(extraParts[0]); }, 300);
            itemId = extraParts[1] || null;
        } else {
            itemId = extraParts[0] || null;
        }
    } else if (tabName === 'kubammunity') {
        // Handle langex nested: kubammunity/langex/join
        if (subName === 'langex') {
            // First switch to langex tab
            if (typeof showKmTab === 'function') showKmTab('langex');
            // Then switch langex inner tab if specified
            if (extraParts[0] && typeof switchMainTab === 'function') {
                setTimeout(function() { switchMainTab(extraParts[0]); }, 400);
                itemId = extraParts[1] || null;
            } else {
                itemId = extraParts[0] || null;
            }
        } else if (subName === 'chat') {
            // Chat tab: kubammunity/chat
            if (typeof showKmTab === 'function') showKmTab('chat');
            if (extraParts[0] && typeof switchChatSub === 'function') {
                setTimeout(function() { switchChatSub(extraParts[0]); }, 400);
            }
            itemId = extraParts[1] || null;
        } else {
            // Main kubammunity sub-tabs: global, group-board, self-intro
            if (typeof showKmTab === 'function') showKmTab(subName);
            // Inner tabs: kubammunity/global/qna, kubammunity/group-board/member-intro
            if (extraParts[0] && typeof showKmInnerTab === 'function') {
                setTimeout(function() {
                    showKmInnerTab(subName, extraParts[0]);
                }, 300);
                itemId = extraParts[1] || null;
            } else {
                itemId = extraParts[0] || null;
            }
        }
    } else if (tabName === 'activity-recommend') {
        // Top-level sub-tabs: bingo, recommend, ranking, create
        if (typeof showArTab === 'function') showArTab(subName);
        // Handle nested recommend inner tabs: activity-recommend/recommend/babjo
        if (subName === 'recommend' && extraParts[0] && typeof showArInnerTab === 'function') {
            setTimeout(function() { showArInnerTab(extraParts[0]); }, 400);
            itemId = extraParts[1] || null;
        } else {
            itemId = extraParts[0] || null;
        }
    } else if (tabName === 'games') {
        // Games: basketball, ladder, roulette, tower
        if (typeof openGame === 'function') openGame(subName);
        itemId = extraParts[0] || null;
    } else if (tabName === 'kumap') {
        // KUMAP: building by index
        var idx = parseInt(subName);
        if (!isNaN(idx) && typeof kumapSelectPlace === 'function') {
            setTimeout(function() { kumapSelectPlace(idx); }, 400);
        }
        itemId = extraParts[0] || null;
    }

    // Scroll to specific item if itemId present
    if (itemId) {
        setTimeout(function() { _highlightItem(itemId); }, 800);
    }
}

/**
 * Highlight and scroll to a specific item
 */
function _highlightItem(itemId) {
    // Try multiple selectors
    var el = document.querySelector('[data-notice-id="' + itemId + '"]');
    if (!el) el = document.querySelector('[data-item-id="' + itemId + '"]');
    if (!el) el = document.getElementById('notice-' + itemId);
    if (!el) el = document.getElementById('item-' + itemId);
    if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        el.classList.add('deeplink-highlight');
        setTimeout(function() { el.classList.remove('deeplink-highlight'); }, 3000);
    }
}

/**
 * Update URL hash when tab/sub-tab changes
 */
function _updateUrlHash(tabName, subName) {
    var hash = tabName || '';
    if (subName) hash += '/' + subName;
    if (hash) {
        history.replaceState(null, '', '#' + hash);
    }
}

/**
 * Copy a deep link URL to clipboard
 * @param {string} tab - Main tab name
 * @param {string} sub - Sub-tab name (optional)
 * @param {string} itemId - Item ID (optional)
 */
function copyDeepLink(tab, sub, itemId) {
    var path = tab;
    if (sub) path += '/' + sub;
    if (itemId) path += '/' + itemId;
    var url = window.location.origin + window.location.pathname + '?goto=' + encodeURIComponent(path);
    
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function() {
            _showCopyToast();
        }).catch(function() {
            _fallbackCopy(url);
        });
    } else {
        _fallbackCopy(url);
    }
}

function _fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.cssText = 'position:fixed;opacity:0;left:-9999px;';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch(e) {}
    document.body.removeChild(ta);
    _showCopyToast();
}

function _showCopyToast() {
    var existing = document.getElementById('kuba-copy-toast');
    if (existing) existing.remove();
    
    // Inject keyframes if not yet added
    if (!document.getElementById('kuba-toast-style')) {
        var style = document.createElement('style');
        style.id = 'kuba-toast-style';
        style.textContent = '@keyframes kubaToastIn{from{opacity:0;transform:translateX(-50%) translateY(10px)}to{opacity:1;transform:translateX(-50%) translateY(0)}}@keyframes kubaToastOut{from{opacity:1}to{opacity:0;transform:translateX(-50%) translateY(10px)}}.deeplink-highlight{animation:kubaHighlight 3s ease!important}@keyframes kubaHighlight{0%,100%{box-shadow:none}10%,90%{box-shadow:0 0 0 3px var(--primary,#4A90D9);border-radius:12px}}';
        document.head.appendChild(style);
    }
    
    var toast = document.createElement('div');
    toast.id = 'kuba-copy-toast';
    toast.textContent = (typeof window.IS_BUDDY !== 'undefined' && window.IS_BUDDY) ? 'Link copied!' : '\ub9c1\ud06c\uac00 \ubcf5\uc0ac\ub418\uc5c8\uc2b5\ub2c8\ub2e4';
    toast.style.cssText = 'position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:var(--text,#333);color:#fff;padding:10px 24px;border-radius:24px;font-size:13px;font-weight:600;z-index:10000;animation:kubaToastIn 0.3s ease;box-shadow:0 4px 16px rgba(0,0,0,0.25);white-space:nowrap;';
    document.body.appendChild(toast);
    setTimeout(function() {
        toast.style.animation = 'kubaToastOut 0.3s ease forwards';
        setTimeout(function() { toast.remove(); }, 300);
    }, 2000);
}

function loadSurveyTabVisibility() {
    var btn = document.getElementById('survey-tab-btn');
    if (!btn) return;
    fetch('/api/admin/survey-setting').then(function(r){return r.json();}).then(function(d){
        btn.style.display = d.survey_visible ? '' : 'none';
    }).catch(function(){
        btn.style.display = '';
    });
}
