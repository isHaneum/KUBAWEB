/**
 * KUBA Calendar - 스케줄 밴드 + 날짜 상세 팝업
 */

var CalendarState = {
    year: new Date().getFullYear(),
    month: new Date().getMonth() + 1,
    initialized: false,
    loading: false,
    weekData: []
};

// 색상 매핑
var COLOR_MAP = {
    'holiday': '#DC3545',
    'kuba': '#8B2635',
    'OT': '#8B2635',
    'EVENT': '#8B2635',
    'school': '#666666',
    'exam': '#666666',
    'group': '#FF9800',
    'personal': '#198754',
    'vacation': '#198754',
    'notice': '#0D6EFD'
};

// 중요도 (낮을수록 먼저)
var PRIORITY_MAP = {
    'holiday': 1,
    'kuba': 2, 'OT': 2, 'EVENT': 2,
    'exam': 3,
    'school': 4,
    'group': 5,
    'personal': 6, 'vacation': 6,
    'notice': 3
};

function getColor(type, custom) {
    return custom || COLOR_MAP[type] || '#8B2635';
}

function getPriority(type) {
    return PRIORITY_MAP[type] || 7;
}

function truncate(text, max) {
    if (!text) return '';
    // 10글자 이상이고 공백이 있으면 2줄로
    if (text.length >= 10 && text.indexOf(' ') > 0) {
        var parts = text.split(' ');
        if (parts.length >= 2) {
            return parts[0] + '\n' + parts.slice(1).join(' ');
        }
    }
    return text.length > max ? text.slice(0, max) + '..' : text;
}

// Get display name based on current language
function getLangName(obj) {
    var lang = localStorage.getItem('kuba-lang') || 'ko';
    if (lang === 'en' && obj && obj.name_en) return obj.name_en;
    return obj ? (obj.name || '') : '';
}

function initCalendar() {
    if (CalendarState.initialized) return;
    
    var body = document.getElementById('calendar-body');
    if (!body) return;
    
    var prevBtn = document.getElementById('prev-month');
    var nextBtn = document.getElementById('next-month');
    
    if (prevBtn) {
        prevBtn.onclick = function(e) {
            e.preventDefault();
            if (CalendarState.loading) return;
            CalendarState.month--;
            if (CalendarState.month < 1) {
                CalendarState.month = 12;
                CalendarState.year--;
            }
            loadCalendar();
            loadStats();
        };
    }
    
    if (nextBtn) {
        nextBtn.onclick = function(e) {
            e.preventDefault();
            if (CalendarState.loading) return;
            CalendarState.month++;
            if (CalendarState.month > 12) {
                CalendarState.month = 1;
                CalendarState.year++;
            }
            loadCalendar();
            loadStats();
        };
    }
    
    CalendarState.initialized = true;
    loadCalendar();
    loadStats();
}

// ===== 트래픽 최적화: 클라이언트 캐시 =====
// 동일 월 데이터를 sessionStorage에 캐싱하여 반복 API 호출 방지
// 캐시 유효시간: 60초 (서버 캐시 30초보다 길게)
var CLIENT_CACHE_TTL = 60000; // 밀리초

function _getCachedCalendar(key) {
    try {
        var raw = sessionStorage.getItem('cal_' + key);
        if (raw) {
            var entry = JSON.parse(raw);
            if (Date.now() - entry.t < CLIENT_CACHE_TTL) return entry.d;
            sessionStorage.removeItem('cal_' + key);
        }
    } catch(e) {}
    return null;
}

function _setCachedCalendar(key, data) {
    try {
        sessionStorage.setItem('cal_' + key, JSON.stringify({d: data, t: Date.now()}));
    } catch(e) {
        // sessionStorage 용량 초과 시 기존 캐시 정리
        try {
            for (var i = sessionStorage.length - 1; i >= 0; i--) {
                var k = sessionStorage.key(i);
                if (k && k.indexOf('cal_') === 0) sessionStorage.removeItem(k);
            }
        } catch(e2) {}
    }
}

function loadCalendar() {
    var title = document.getElementById('month-title');
    var body = document.getElementById('calendar-body');
    
    if (!body) return;
    
    if (title) {
        title.textContent = CalendarState.year + '.' + String(CalendarState.month).padStart(2, '0');
    }
    
    // 클라이언트 캐시 확인
    var cacheKey = CalendarState.year + '-' + CalendarState.month;
    var cached = _getCachedCalendar(cacheKey);
    if (cached) {
        renderCalendar(cached);
        // 백그라운드에서 최신 데이터 갱신 (stale-while-revalidate 패턴)
        var xhr2 = new XMLHttpRequest();
        xhr2.open('GET', '/api/calendar/' + CalendarState.year + '/' + CalendarState.month);
        xhr2.onload = function() {
            if (xhr2.status === 200) {
                try {
                    var data = JSON.parse(xhr2.responseText);
                    _setCachedCalendar(cacheKey, data.weeks || []);
                } catch(e) {}
            }
        };
        xhr2.send();
        return;
    }
    
    body.innerHTML = '<div class="loading-center">로딩 중...</div>';
    CalendarState.loading = true;
    
    var xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/calendar/' + CalendarState.year + '/' + CalendarState.month);
    xhr.onload = function() {
        CalendarState.loading = false;
        if (xhr.status === 200) {
            try {
                var data = JSON.parse(xhr.responseText);
                var weeks = data.weeks || [];
                _setCachedCalendar(cacheKey, weeks);
                renderCalendar(weeks);
            } catch (e) {
                body.innerHTML = '<div class="empty-state">오류 발생</div>';
            }
        } else {
            body.innerHTML = '<div class="empty-state">로드 실패</div>';
        }
    };
    xhr.onerror = function() {
        CalendarState.loading = false;
        body.innerHTML = '<div class="empty-state">네트워크 오류</div>';
    };
    xhr.send();
}

/**
 * 캘린더 렌더링 함수
 * 
 * 각 주(week)의 렌더링 순서 (위→아래):
 *   1. .week-cells    - 날짜 숫자 + 활동 dots (7칸 그리드)
 *   2. .week-events   - 당일 일정 라벨 (7칸 그리드, 날짜 바로 아래)
 *   3. .week-bands    - 기간 일정 밴드 (여러 날에 걸치는 일정)
 * 
 * 위치 조정:
 *   - 날짜↔일정 간격: calendar.html의 .calendar-day min-height 줄이기
 *   - 일정↔밴드 간격: .week-events margin-bottom 또는 .week-bands margin-top
 *   - 주↔주 간격: .calendar-week padding-top/bottom
 */
function renderCalendar(weeks) {
    var body = document.getElementById('calendar-body');
    if (!body) return;
    
    CalendarState.weekData = weeks;
    
    // 기간 일정 수집
    var allPeriods = collectPeriods(weeks);
    
    var html = '';
    
    for (var w = 0; w < weeks.length; w++) {
        // 주 래퍼
        html += '<div class="calendar-week" data-week="' + w + '">';
        
        // === [1단계] 날짜 숫자 셀 (맨 위) ===
        // .week-cells > .calendar-day 로 구성
        // 각 날짜 셀에는 날짜 숫자(.day-number)와 활동 dots(.day-dots)만 포함
        // 높이 조정: calendar.html의 .calendar-day min-height 값 변경
        html += '<div class="week-cells">';
        for (var d = 0; d < weeks[w].length; d++) {
            var day = weeks[w][d];
            
            if (!day) {
                html += '<div class="calendar-day empty"></div>';
                continue;
            }
            
            var cls = ['calendar-day'];
            if (day.is_today) cls.push('today');
            if (d === 0) cls.push('sunday');
            if (d === 6) cls.push('saturday');
            if (day.holiday) cls.push('holiday');
            
            // 활동 dots
            var dots = '';
            if (day.activities && day.activities.length > 0) {
                var types = {};
                for (var i = 0; i < day.activities.length; i++) {
                    types[day.activities[i].type] = true;
                }
                dots = '<div class="day-dots">';
                if (types['밥조']) dots += '<span class="dot dot-bobjo"></span>';
                if (types['미션']) dots += '<span class="dot dot-mission"></span>';
                if (types['랭익']) dots += '<span class="dot dot-langex"></span>';
                if (types['주말 조모임']) dots += '<span class="dot dot-weekend"></span>';
                if (day.notices && day.notices.length > 0) dots += '<span class="dot dot-notice"></span>';
                dots += '</div>';
            } else if (day.notices && day.notices.length > 0) {
                dots = '<div class="day-dots"><span class="dot dot-notice"></span></div>';
            }
            
            html += '<div class="' + cls.join(' ') + '" onclick="showDayDetail(\'' + day.date + '\')">';
            html += '<span class="day-number">' + day.day + '</span>';
            html += dots;
            html += '</div>';
        }
        html += '</div>'; // .week-cells
        
        // === [2단계] 기간 일정 밴드 (날짜 바로 아래, 위에 표시) ===
        // .week-bands > .band-row > .schedule-band 로 구성
        // 여러 날에 걸치는 일정을 가로 밴드로 표시 (grid-column 사용)
        // 기간 일정이 당일 일정보다 위에 오도록 먼저 렌더링
        var bandResult = renderBands(weeks[w], allPeriods);
        var bandsContent = (bandResult && bandResult.html) ? bandResult.html : '';
        html += '<div class="week-bands">' + bandsContent + '</div>';
        
        // === [3단계] 당일 일정 라벨 (밴드 아래) ===
        // .week-events > .day-event-cell > .day-event-label 로 구성
        // 공휴일, 학사일정 등 당일 일정 이름을 밴드 아래에 표시
        // 최대 2개 표시 후 "+N" 더보기 표시
        // 항상 렌더링하여 일정 없는 주도 동일한 프레임 사이즈 유지
        var eventsHtml = '';
        for (var d2 = 0; d2 < weeks[w].length; d2++) {
            var day2 = weeks[w][d2];
            if (!day2) {
                eventsHtml += '<div class="day-event-cell"></div>';
                continue;
            }
            
            var events = [];
            if (day2.holiday && day2.holiday.name) {
                events.push({name: getLangName(day2.holiday), type: 'holiday', color: '#DC3545'});
            }
            if (day2.schedules) {
                for (var s = 0; s < day2.schedules.length; s++) {
                    var sch = day2.schedules[s];
                    // 조원면접은 캘린더에서 제외
                    if (sch.name && sch.name.indexOf('조원면접') >= 0) continue;
                    if (sch.name && sch.name !== 'undefined') {
                        events.push({
                            name: getLangName(sch),
                            type: sch.type,
                            color: getColor(sch.type, sch.color),
                            priority: getPriority(sch.type)
                        });
                    }
                }
            }
            // 조별 공지 일정
            if (day2.notices && day2.notices.length > 0) {
                for (var n = 0; n < day2.notices.length; n++) {
                    var notice = day2.notices[n];
                    events.push({
                        name: notice.title,
                        type: 'notice',
                        color: '#FF9800',
                        priority: 5
                    });
                }
            }
            events.sort(function(a, b) {
                return (a.priority || 7) - (b.priority || 7);
            });
            
            var labels = '';
            for (var e = 0; e < Math.min(events.length, 2); e++) {
                var ev = events[e];
                var typeClass = ev.type ? ' type-' + ev.type : '';
                var displayName = truncate(ev.name, 10);
                labels += '<div class="day-event-label' + typeClass + '">' + displayName + '</div>';
            }
            if (events.length > 2) {
                labels += '<div class="day-more">+' + (events.length - 2) + '</div>';
            }
            
            eventsHtml += '<div class="day-event-cell" onclick="showDayDetail(\'' + day2.date + '\')">' + labels + '</div>';
        }
        // 항상 week-events를 렌더링하여 일정 없는 주도 동일한 높이 유지
        html += '<div class="week-events">' + eventsHtml + '</div>';
        
        html += '</div>'; // .calendar-week
    }
    
    body.innerHTML = html;
}

// 기간 일정 수집
function collectPeriods(weeks) {
    var periods = {};
    for (var w = 0; w < weeks.length; w++) {
        for (var d = 0; d < weeks[w].length; d++) {
            var day = weeks[w][d];
            if (!day || !day.period) continue;
            var ps = Array.isArray(day.period) ? day.period : [day.period];
            for (var i = 0; i < ps.length; i++) {
                var p = ps[i];
                var key = p.name + '|' + p.start + '|' + p.end;
                if (!periods[key]) {
                    periods[key] = {
                        name: p.name, name_en: p.name_en || p.name, type: p.type, color: p.color,
                        start: p.start, end: p.end,
                        start_time: p.start_time || null,
                        end_time: p.end_time || null
                    };
                }
            }
        }
    }
    var result = [];
    for (var k in periods) {
        // 조원면접은 캘린더에서 제외
        if (periods[k].name && periods[k].name.indexOf('조원면접') >= 0) continue;
        result.push(periods[k]);
    }
    return result;
}

// 밴드 렌더링 - 그리드 행 방식 (겹침 없음, 빈 레벨 채우기)
function renderBands(weekDays, allPeriods) {
    // 1. 이 주에 표시할 밴드 수집 + 시작/끝 column 계산
    var bands = [];
    for (var i = 0; i < allPeriods.length; i++) {
        var p = allPeriods[i];
        var startCol = -1, endCol = -1;
        
        for (var d = 0; d < weekDays.length; d++) {
            var day = weekDays[d];
            if (!day) continue;
            if (day.date >= p.start && day.date <= p.end) {
                if (startCol < 0) startCol = d;
                endCol = d;
            }
        }
        
        if (startCol < 0) continue;
        bands.push({ period: p, startCol: startCol, endCol: endCol });
    }
    
    if (bands.length === 0) return null;
    
    // 2. 우선순위 정렬: 긴 밴드 먼저 (더 많은 칸을 차지하는 밴드 우선 배치)
    bands.sort(function(a, b) {
        var spanA = a.endCol - a.startCol;
        var spanB = b.endCol - b.startCol;
        if (spanB !== spanA) return spanB - spanA; // 긴 것 먼저
        return a.startCol - b.startCol; // 같으면 왼쪽 먼저
    });
    
    // 3. 레벨 할당 - 겹치지 않으면 같은 레벨 사용 (greedy)
    var levels = []; // levels[n] = [{startCol, endCol}, ...]
    for (var b = 0; b < bands.length; b++) {
        var band = bands[b];
        var placed = false;
        for (var lv = 0; lv < levels.length; lv++) {
            var canPlace = true;
            for (var k = 0; k < levels[lv].length; k++) {
                var existing = levels[lv][k];
                if (band.startCol <= existing.endCol && band.endCol >= existing.startCol) {
                    canPlace = false;
                    break;
                }
            }
            if (canPlace) {
                levels[lv].push(band);
                band.level = lv;
                placed = true;
                break;
            }
        }
        if (!placed) {
            band.level = levels.length;
            levels.push([band]);
        }
    }
    
    // 4. 그리드 행 방식 렌더링 — 각 레벨을 하나의 7-column 그리드 행으로
    // grid-column 은 1-based (1~8)
    var html = '';
    for (var lv = 0; lv < levels.length; lv++) {
        var lvBands = levels[lv].slice().sort(function(a, b) { return a.startCol - b.startCol; });
        
        html += '<div class="band-row">';
        for (var i = 0; i < lvBands.length; i++) {
            var band = lvBands[i];
            var p = band.period;
            
            var gcStart = band.startCol + 1; // CSS grid-column is 1-based
            var gcEnd = band.endCol + 2;      // end is exclusive
            var bgColor = getColor(p.type, p.color);
            var bandBg = hexToRgba(bgColor, 0.18);
            
            var timeInfo = '';
            if (p.start_time && p.end_time) {
                timeInfo = p.start_time + '~' + p.end_time;
            }
            
            html += '<div class="schedule-band" data-type="' + (p.type||'') + '" style="grid-column:' + gcStart + '/' + gcEnd + ';background:' + bandBg + ';border-left:2px solid ' + bgColor + ';" title="' + escHtml(getLangName(p)) + '">';
            html += '<span class="band-label">' + truncate(getLangName(p), 14) + '</span>';
            if (timeInfo) {
                html += '<span class="band-time">' + timeInfo + '</span>';
            }
            html += '</div>';
        }
        html += '</div>';
    }
    
    return { html: html, levelCount: levels.length };
}

function hexToRgba(hex, alpha) {
    if (!hex) return 'rgba(139,38,53,' + alpha + ')';
    if (hex.indexOf('rgba') === 0 || hex.indexOf('rgb') === 0) return hex;
    hex = hex.replace('#', '');
    if (hex.length === 3) hex = hex[0]+hex[0]+hex[1]+hex[1]+hex[2]+hex[2];
    var r = parseInt(hex.substring(0,2), 16);
    var g = parseInt(hex.substring(2,4), 16);
    var b = parseInt(hex.substring(4,6), 16);
    return 'rgba(' + r + ',' + g + ',' + b + ',' + alpha + ')';
}

function escHtml(s) {
    return s ? s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;') : '';
}

// 점수 정보 매핑
var SCORE_INFO = {
    '조원OT': {kr:'지각 -1.0 / 결석 -1.5', en:'Late -1.0 / Absent -1.5'},
    '전체 OT': {kr:'지각 -1.0 / 결석 -1.5', en:'Late -1.0 / Absent -1.5'},
    '응원 OT': {kr:'지각 -0.5 / 결석 -1.0', en:'Late -0.5 / Absent -1.0'},
    'Field Day': {kr:'지각 -0.5 / 결석 -1.0', en:'Late -0.5 / Absent -1.0'},
    'ISF': {kr:'지각 -0.5 / 결석 -1.0', en:'Late -0.5 / Absent -1.0'},
    '입실렌티': {kr:'지각 -0.5 / 결석 -1.0', en:'Late -0.5 / Absent -1.0'},
    'City Tour': {kr:'선택 참여 (감점 없음)', en:'Optional (no penalty)'}
};

function showDayDetail(date) {
    var xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/calendar/day/' + date);
    xhr.onload = function() {
        if (xhr.status === 200) {
            try {
                var data = JSON.parse(xhr.responseText);
                showModal(date, data);
            } catch (e) {}
        }
    };
    xhr.send();
}

function showModal(date, data) {
    var old = document.getElementById('day-modal');
    if (old) old.remove();
    
    var lang = localStorage.getItem('kuba-lang') || 'ko';
    var parts = date.split('-');
    var d = new Date(date);
    var days = lang === 'en' ? ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'] : ['일', '월', '화', '수', '목', '금', '토'];
    var title = lang === 'en'
        ? days[d.getDay()] + ', ' + parts[1] + '/' + parts[2]
        : parts[1] + '월 ' + parts[2] + '일 (' + days[d.getDay()] + ')';
    
    var content = '';
    
    // 공휴일
    if (data.holiday) {
        content += '<div class="modal-item">';
        content += '<div class="item-header">';
        content += '<span class="item-badge" style="background:#DC3545;">' + (lang==='en'?'Holiday':'공휴일') + '</span>';
        content += '<span class="item-title">' + escHtml(getLangName(data.holiday)) + '</span>';
        content += '</div>';
        if (lang === 'en' && data.holiday.desc_en) {
            content += '<div class="item-details"><div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(data.holiday.desc_en) + '</span></div></div>';
        }
        content += '</div>';
    }
    
    // 기간
    var periods = data.period;
    if (periods) {
        if (!Array.isArray(periods)) periods = [periods];
        for (var i = 0; i < periods.length; i++) {
            var p = periods[i];
            content += '<div class="modal-item">';
            content += '<div class="item-header">';
            content += '<span class="item-badge" style="background:' + getColor(p.type, p.color) + ';">' + (lang==='en'?'Period':'기간') + '</span>';
            content += '<span class="item-title">' + escHtml(getLangName(p)) + '</span>';
            content += '</div>';
            content += '<div class="item-details">';
            content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + p.start + ' ~ ' + p.end + '</span></div>';
            if (p.start_time) {
                content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + p.start_time + ' ~ ' + (p.end_time || '') + '</span></div>';
            }
            if (lang === 'en' && p.desc_en) {
                content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(p.desc_en) + '</span></div>';
            }
            content += '</div>';
            content += '</div>';
        }
    }
    
    // 일정
    if (data.schedules && data.schedules.length > 0) {
        for (var i = 0; i < data.schedules.length; i++) {
            var s = data.schedules[i];
            content += '<div class="modal-item">';
            content += '<div class="item-header">';
            content += '<span class="item-badge" style="background:' + getColor(s.type, s.color) + ';">' + (lang==='en'?'Schedule':'일정') + '</span>';
            content += '<span class="item-title">' + escHtml(getLangName(s)) + '</span>';
            content += '</div>';
            content += '<div class="item-details">';
            if (s.time) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(s.time) + '</span></div>';
            if (s.location) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(s.location) + '</span></div>';
            if (s.required) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + (lang==='en'?'Required':'필수 참석') + '</span></div>';
            // 점수 정보
            var sName = s.name || getLangName(s);
            var scoreInfo = SCORE_INFO[sName];
            if (scoreInfo) {
                content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value" style="color:var(--primary);font-weight:600;">' + (lang==='en'?scoreInfo.en:scoreInfo.kr) + '</span></div>';
            }
            content += '</div>';
            content += '</div>';
        }
    }
    
    // 공지 일정
    if (data.notices && data.notices.length > 0) {
        for (var i = 0; i < data.notices.length; i++) {
            var n = data.notices[i];
            var badge = n.notice_type === 'group' ? (lang==='en'?'Group Notice':'조별 공지') : (lang==='en'?'Notice':'공지');
            var badgeColor = n.notice_type === 'group' ? '#FF9800' : '#0D6EFD';
            content += '<div class="modal-item">';
            content += '<div class="item-header">';
            content += '<span class="item-badge" style="background:' + badgeColor + ';">' + badge + '</span>';
            content += '<span class="item-title">' + escHtml(n.title) + '</span>';
            content += '</div>';
            content += '<div class="item-details">';
            if (n.event_time) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(n.event_time) + (n.event_end_time ? ' ~ ' + escHtml(n.event_end_time) : '') + '</span></div>';
            if (n.event_place) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(n.event_place) + '</span></div>';
            if (n.content) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(n.content.length > 80 ? n.content.substring(0, 80) + '...' : n.content) + '</span></div>';
            content += '<div class="detail-row" style="margin-top:6px;"><button class="notice-detail-btn" onclick="goToNoticeDetail(\'' + escHtml(n.id) + '\')" style="background:#FF9800;color:#fff;border:none;border-radius:6px;padding:6px 14px;font-size:13px;cursor:pointer;font-weight:600;">' + (lang==='en'?'View Details':'자세히 보기') + '</button></div>';
            content += '</div></div>';
        }
    }
    
    // 활동
    if (data.activities && data.activities.length > 0) {
        for (var i = 0; i < data.activities.length; i++) {
            var a = data.activities[i];
            content += '<div class="modal-item">';
            content += '<div class="item-header">';
            content += '<span class="item-badge" style="background:#8B2635;">' + escHtml(a.type) + '</span>';
            content += '<span class="item-title">' + (lang==='en'?'Activity Record':'활동 기록') + '</span>';
            content += '</div>';
            content += '<div class="item-details">';
            if (a.place) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(a.place) + '</span></div>';
            if (a.members) content += '<div class="detail-row"><span class="detail-label"></span><span class="detail-value">' + escHtml(a.members) + '</span></div>';
            content += '</div></div>';
        }
    }
    
    if (!content) {
        content = '<div class="empty-state">' + (lang==='en'?'No schedules registered.':'등록된 일정이 없습니다.') + '</div>';
    }
    
    var modal = '<div id="day-modal" class="modal" style="display:flex;">';
    modal += '<div class="modal-overlay" onclick="closeModal()"></div>';
    modal += '<div class="modal-content">';
    modal += '<div class="modal-header"><h3 class="modal-title">' + title + '</h3>';
    modal += '<button class="modal-close" onclick="closeModal()">✕</button></div>';
    modal += '<div class="modal-body">' + content + '</div></div></div>';
    
    document.body.insertAdjacentHTML('beforeend', modal);
}

function goToNoticeDetail(noticeId) {
    // 모달 닫기
    closeModal();
    // 공지 탭으로 전환
    var noticeTabBtn = document.querySelector('.tab-btn[data-tab="notices"]');
    if (noticeTabBtn) {
        noticeTabBtn.click();
    }
    // 조별 공지 서브탭 활성화 후 해당 공지 하이라이트
    setTimeout(function() {
        if (typeof showNoticeSubTab === 'function') {
            showNoticeSubTab('group');
        }
        setTimeout(function() {
            // 해당 공지 찾아서 스크롤 및 하이라이트
            var noticeEl = document.querySelector('[data-notice-id="' + noticeId + '"]');
            if (noticeEl) {
                noticeEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
                noticeEl.style.transition = 'background 0.3s';
                noticeEl.style.background = 'rgba(255,152,0,0.15)';
                setTimeout(function() { noticeEl.style.background = ''; }, 2500);
            }
        }, 500);
    }, 300);
}

function closeModal() {
    var m = document.getElementById('day-modal');
    if (m) m.remove();
}

function loadStats() {
    var xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/calendar/stats/' + CalendarState.year + '/' + CalendarState.month);
    xhr.onload = function() {
        if (xhr.status === 200) {
            try {
                var data = JSON.parse(xhr.responseText);
                var b = document.getElementById('stat-bobjo');
                var m = document.getElementById('stat-mission');
                var l = document.getElementById('stat-langex');
                if (b) b.textContent = data.bobjo || 0;
                if (m) m.textContent = data.mission || 0;
                if (l) l.textContent = data.langex || 0;
            } catch (e) {}
        }
    };
    xhr.send();
}

// 초기화
(function() {
    function init() {
        if (document.getElementById('calendar-body')) {
            initCalendar();
        }
    }
    
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
    setTimeout(function() {
        if (!CalendarState.initialized) init();
    }, 500);
})();
