/**
 * 호이 AI 챗봇 프론트엔드
 * Gemini API 스트리밍 기반 실시간 채팅 + 흑화모드 + 유저 컨텍스트
 */

(function() {
    'use strict';

    // 채팅 히스토리 (세션 스토리지)
    var STORAGE_KEY = 'hoi_messages';
    var DARK_KEY = 'hoi_dark_mode';
    var messages = [];
    var isSending = false;
    var isDarkMode = false;

    function loadMessages() {
        try {
            var saved = sessionStorage.getItem(STORAGE_KEY);
            if (saved) messages = JSON.parse(saved);
            isDarkMode = sessionStorage.getItem(DARK_KEY) === 'true';
        } catch(e) {}

        if (messages.length === 0) {
            var userName = window.USER_NAME || '친구';
            messages.push({
                role: 'assistant',
                content: '안녕 ' + userName + ', 나는 호이야. KUBA의 AI 친구인데, 궁금한 거 있으면 편하게 물어봐!',
                time: _now()
            });
        }
        _applyDarkMode();
    }

    function saveMessages() {
        try {
            var toSave = messages.slice(-50);
            sessionStorage.setItem(STORAGE_KEY, JSON.stringify(toSave));
        } catch(e) {}
    }

    function _now() {
        var d = new Date();
        return String(d.getHours()).padStart(2,'0') + ':' + String(d.getMinutes()).padStart(2,'0');
    }

    function _escapeHtml(str) {
        var div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }

    var HOI_IMG = '/uploads/Hoi.png';
    var HOI_DARK_IMG = '/uploads/Hoi_dark.png';

    function _applyDarkMode() {
        var container = document.getElementById('hoi-container');
        var nameLabel = document.getElementById('hoi-name-label');
        var statusLabel = document.getElementById('hoi-status-label');
        var avatar = document.getElementById('hoi-avatar');
        if (!container) return;
        if (isDarkMode) {
            container.classList.add('dark-mode');
            if (nameLabel) nameLabel.textContent = '흑화 호이';
            if (statusLabel) { statusLabel.textContent = '...'; statusLabel.style.color = '#C62828'; }
            if (avatar) avatar.src = HOI_DARK_IMG;
        } else {
            container.classList.remove('dark-mode');
            if (nameLabel) nameLabel.textContent = '호이';
            if (statusLabel) { statusLabel.textContent = 'online'; statusLabel.style.color = ''; }
            if (avatar) avatar.src = HOI_IMG;
        }
        sessionStorage.setItem(DARK_KEY, isDarkMode ? 'true' : 'false');
    }

    function _toggleDarkMode(activate) {
        isDarkMode = activate;
        _applyDarkMode();
        var userName = window.USER_NAME || '친구';
        if (isDarkMode) {
            messages.push({
                role: 'assistant',
                content: '...흑화 모드 활성화. ' + userName + ', 이제부터 넌 뒤졌어 ㅋㅋ',
                time: _now()
            });
        } else {
            messages.push({
                role: 'assistant',
                content: userName + ', 나 돌아왔어! 다시 편하게 얘기하자.',
                time: _now()
            });
        }
        renderMessages();
        saveMessages();
    }

    function renderMessages() {
        var area = document.getElementById('hoi-chat-area');
        if (!area) return;

        var html = '<div class="hoi-chat-spacer"></div>';
        for (var i = 0; i < messages.length; i++) {
            var msg = messages[i];
            var escaped = _escapeHtml(msg.content);
            if (msg.role === 'user') {
                html += '<div class="hoi-msg-row user">'
                    + '<div class="hoi-msg-body">'
                    + '<div class="hoi-msg-bubble user-bubble">' + escaped + '</div>'
                    + '<div class="hoi-msg-time right">' + (msg.time || '') + '</div>'
                    + '</div></div>';
            } else {
                var senderName = isDarkMode ? '흑화 호이' : '호이';
                var avatarSrc = isDarkMode ? HOI_DARK_IMG : HOI_IMG;
                html += '<div class="hoi-msg-row bot">'
                    + '<img src="' + avatarSrc + '" alt="호이" class="hoi-msg-avatar">'
                    + '<div class="hoi-msg-body">'
                    + '<div class="hoi-msg-sender">' + senderName + '</div>'
                    + '<div class="hoi-msg-bubble bot-bubble">' + escaped + '</div>'
                    + '<div class="hoi-msg-time">' + (msg.time || '') + '</div>'
                    + '</div></div>';
            }
        }
        var typingAvatar = isDarkMode ? HOI_DARK_IMG : HOI_IMG;
        html += '<div class="hoi-typing" id="hoi-typing">'
            + '<img src="' + typingAvatar + '" alt="호이" class="hoi-msg-avatar">'
            + '<div class="hoi-typing-bubble">'
            + '<div class="hoi-typing-dots"><span></span><span></span><span></span></div>'
            + '</div></div>';
        area.innerHTML = html;
        area.scrollTop = area.scrollHeight;

        var quickArea = document.getElementById('hoi-quick-area');
        if (quickArea) {
            quickArea.style.display = messages.length <= 1 ? 'flex' : 'none';
        }
    }

    function showTyping() {
        var el = document.getElementById('hoi-typing');
        if (el) el.classList.add('show');
        var area = document.getElementById('hoi-chat-area');
        if (area) area.scrollTop = area.scrollHeight;
    }

    function hideTyping() {
        var el = document.getElementById('hoi-typing');
        if (el) el.classList.remove('show');
    }

    function setInputEnabled(enabled) {
        var input = document.getElementById('hoi-input');
        var btn = document.getElementById('hoi-send-btn');
        if (input) input.disabled = !enabled;
        if (btn) btn.disabled = !enabled;
    }

    async function sendMessage(text) {
        if (isSending || !text.trim()) return;

        var trimmed = text.trim();

        // 흑화모드 토글 명령어 체크
        if (trimmed === '흑화모드') {
            _toggleDarkMode(!isDarkMode);
            return;
        }

        isSending = true;
        setInputEnabled(false);

        messages.push({ role: 'user', content: trimmed, time: _now() });
        renderMessages();
        saveMessages();
        showTyping();

        // API 호출용 메시지 (최근 20개 - 컨텍스트 유지 강화)
        var apiMsgs = messages.slice(-20).map(function(m) {
            return { role: m.role, content: m.content };
        });

        var botReply = '';

        try {
            var resp = await fetch('/api/hoi/chat/stream', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ messages: apiMsgs, darkMode: isDarkMode })
            });

            if (!resp.ok || !resp.body) throw new Error('Stream not available');

            hideTyping();
            messages.push({ role: 'assistant', content: '', time: _now() });
            var botIdx = messages.length - 1;

            var reader = resp.body.getReader();
            var decoder = new TextDecoder();
            var buffer = '';

            while (true) {
                var result = await reader.read();
                if (result.done) break;

                buffer += decoder.decode(result.value, { stream: true });
                var lines = buffer.split('\n');
                buffer = lines.pop() || '';

                for (var j = 0; j < lines.length; j++) {
                    var line = lines[j].trim();
                    if (!line.startsWith('data: ')) continue;
                    var dataStr = line.substring(6);
                    if (dataStr === '[DONE]') break;
                    try {
                        var chunk = JSON.parse(dataStr);
                        if (chunk.text) {
                            botReply += chunk.text;
                            messages[botIdx].content = botReply;
                            renderMessages();
                        }
                    } catch(e) {}
                }
            }

            if (!botReply) messages[botIdx].content = isDarkMode ? '...말이 안 나온다. 다시 해봐.' : '음, 다시 한번 말해줄래?';

        } catch(streamErr) {
            try {
                var resp2 = await fetch('/api/hoi/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ messages: apiMsgs, darkMode: isDarkMode })
                });
                var data = await resp2.json();
                hideTyping();
                botReply = data.reply || (isDarkMode ? '....' : '음, 다시 한번 말해줄래?');
                messages.push({ role: 'assistant', content: botReply, time: _now() });
            } catch(e2) {
                hideTyping();
                messages.push({ role: 'assistant', content: '앗, 잠깐 문제가 생겼어! 다시 시도해줘~', time: _now() });
            }
        }

        renderMessages();
        saveMessages();
        isSending = false;
        setInputEnabled(true);
        var input = document.getElementById('hoi-input');
        if (input) input.focus();
    }

    // 전역 함수 등록
    window.hoiSendInput = function() {
        var input = document.getElementById('hoi-input');
        if (!input || !input.value.trim()) return;
        var text = input.value;
        input.value = '';
        sendMessage(text);
    };

    window.hoiSend = function(text) {
        sendMessage(text);
    };

    window.hoiClearChat = function() {
        isDarkMode = false;
        _applyDarkMode();
        var userName = window.USER_NAME || '친구';
        messages = [{
            role: 'assistant',
            content: '안녕 ' + userName + ', 새로운 대화를 시작할게. 뭐든 편하게 물어봐!',
            time: _now()
        }];
        saveMessages();
        renderMessages();
    };

    // 서버 리로드 (유한음 전용)
    window.hoiReloadServer = async function() {
        var btn = document.getElementById('hoi-reload-btn');
        if (btn) { btn.classList.add('loading'); btn.textContent = '...'; }
        try {
            var resp = await fetch('/api/hoi/reload', { method: 'POST' });
            var data = await resp.json();
            if (btn) {
                btn.textContent = data.ok ? 'done' : 'fail';
                setTimeout(function() { btn.textContent = 'reload'; btn.classList.remove('loading'); }, 1500);
            }
        } catch(e) {
            if (btn) { btn.textContent = 'err'; setTimeout(function() { btn.textContent = 'reload'; btn.classList.remove('loading'); }, 1500); }
        }
    };

    function init() {
        loadMessages();
        renderMessages();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    var observer = new MutationObserver(function(mutations) {
        for (var i = 0; i < mutations.length; i++) {
            var target = mutations[i].target;
            if (target.id === 'tab-hoi' && !target.classList.contains('hidden') && target.style.display !== 'none') {
                setTimeout(function() {
                    var area = document.getElementById('hoi-chat-area');
                    if (area) area.scrollTop = area.scrollHeight;
                }, 100);
            }
        }
    });

    var hoiTab = document.getElementById('tab-hoi');
    if (hoiTab) {
        observer.observe(hoiTab, { attributes: true, attributeFilter: ['class', 'style'] });
    }
})();
