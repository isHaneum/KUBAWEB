(() => {
    const pane = document.getElementById('subtab-group-progress');
    const group = pane.querySelector('#gp-group');
    const search = pane.querySelector('#gp-search');
    const refresh = pane.querySelector('#gp-refresh');
    const feedback = pane.querySelector('#gp-feedback');
    const results = pane.querySelector('#gp-results');
    const views = pane.querySelector('#gp-views');
    const summary = pane.querySelector('#gp-summary');
    const missionOptions = ['미정', '참여', '불참'];
    const weekendOptions = ['', '출석', '결석', '공결'];
    let data;
    let view = 'mission';
    let saving = 0;

    function append(parent, tag, label) {
        const element = document.createElement(tag);
        if (label !== undefined) element.textContent = label;
        parent.append(element);
        return element;
    }

    function columns() {
        if (view === 'mission') {
            return data.months.map(month => ({
                label: month + '월', key: month, options: missionOptions,
                values: member => member.missions
            }));
        }
        if (view === 'weekend') {
            return data.events.map(event => ({
                label: event.name.replace('주말 조모임 ', ''),
                key: event.name, options: weekendOptions, values: member => member.weekends
            }));
        }
        return [{label: '참여 횟수', options: ['0', '1', '2', '3']}];
    }

    async function save(member, column, kind, control) {
        const values = column.values?.(member);
        const previous = String(values ? values[column.key] : member.langex);
        const next = control.value;
        const payload = {
            name: member.name, group: member.group, kind,
            value: kind === 'langex' ? Number(next) : next
        };
        if (kind === 'weekend') payload.event = column.key;
        if (kind === 'mission') payload.month = column.key;
        saving++;
        control.disabled = true;
        refresh.disabled = true;
        group.disabled = true;
        search.disabled = true;
        feedback.textContent = member.name + ' 저장 중…';
        try {
            const response = await fetch('/api/admin/group-progress', {
                method: 'PATCH',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (!response.ok || !result.success) throw new Error(result.error || '저장 실패');
            if (values) values[column.key] = next;
            else member.langex = Number(next);
            feedback.textContent = member.name + ' · ' + column.label + ' 저장됨';
        } catch (error) {
            control.value = previous;
            feedback.textContent = member.name + ' · ' + (error.message || '저장 실패');
        } finally {
            saving--;
            control.disabled = false;
            refresh.disabled = saving > 0;
            group.disabled = saving > 0;
            search.disabled = saving > 0;
        }
    }

    function render() {
        if (!data) return;
        const members = data.members.filter(member => member.group === group.value);
        summary.textContent = group.value ? group.value + ' · 조원 ' + members.length + '명' : '조원 현황';
        const query = search.value.trim().toLowerCase();
        const matches = members.filter(member => member.name.toLowerCase().includes(query));
        const fields = columns();
        results.replaceChildren();
        if (!matches.length) {
            append(results, 'p', query ? '검색 결과가 없습니다.' : '표시할 조원이 없습니다.');
            return;
        }
        const table = append(results, 'table');
        const headings = append(append(table, 'thead'), 'tr');
        ['이름', ...fields.map(field => field.label)].forEach(label => {
            append(headings, 'th', label).scope = 'col';
        });
        const body = append(table, 'tbody');
        const kind = view;
        matches.forEach(member => {
            const row = append(body, 'tr');
            append(row, 'th', member.name).scope = 'row';
            if (member.editable === false) {
                append(row, 'td', '동명이인 확인 필요').colSpan = fields.length;
                return;
            }
            fields.forEach(field => {
                const select = append(append(row, 'td'), 'select');
                const current = String(field.values ? field.values(member)[field.key] : member.langex);
                const choices = field.options.includes(current) ? field.options : [...field.options, current];
                choices.forEach(value => {
                    const option = append(select, 'option', kind === 'langex' ? value + '회' : value || '미정');
                    option.value = value;
                });
                select.value = current;
                select.setAttribute('aria-label', member.name + ' ' + (field.key || field.label));
                select.addEventListener('change', () => save(member, field, kind, select));
            });
        });
    }

    async function load(force = false) {
        if (refresh.disabled || (!force && data)) return;
        refresh.disabled = true;
        group.disabled = true;
        // Prevent a save from racing a manual refresh of the same snapshot.
        results.inert = true;
        feedback.textContent = '조원 현황을 불러오는 중…';
        try {
            const response = await fetch('/api/admin/group-progress', {cache: 'no-store'});
            if (!response.ok) throw new Error('조원 현황을 불러오지 못했습니다.');
            data = await response.json();
            data.members.sort((a, b) => a.name.localeCompare(b.name, 'ko'));
            const previous = group.value || window.USER_GROUP;
            const groups = [...new Set(data.members.map(member => member.group))].sort();
            if (groups.includes(window.USER_GROUP)) {
                groups.splice(groups.indexOf(window.USER_GROUP), 1);
                groups.unshift(window.USER_GROUP);
            }
            group.replaceChildren(...groups.map(value => new Option(value, value)));
            if (groups.includes(previous)) group.value = previous;
            group.hidden = groups.length < 2;
            feedback.textContent = '';
            render();
        } catch (error) {
            feedback.textContent = error.message;
        } finally {
            refresh.disabled = false;
            group.disabled = false;
            results.inert = false;
        }
    }

    views.addEventListener('click', event => {
        const button = event.target.closest('button[data-view]');
        if (!button || saving) return;
        view = button.dataset.view;
        for (const item of views.querySelectorAll('button')) {
            item.setAttribute('aria-pressed', String(item === button));
        }
        render();
    });
    group.addEventListener('change', render);
    search.addEventListener('input', render);
    refresh.addEventListener('click', () => load(true));
    window.loadGroupProgress = load;
})();
