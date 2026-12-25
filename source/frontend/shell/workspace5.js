/* Часть 5: рабочий срез и поиск. Показатели получаются из разрешённого API; неизвестные значения не равны нулю. */
(function() {
  'use strict';
  // Разделы каталога и меню используют один инвентарь, включая части 9–13.
  const NS = 'http://www.w3.org/2000/svg',
    sectionNames = window.GuildSectionCatalog.titles,
    sections = new Set(window.GuildSectionCatalog.registryIds);
  const roleNames = {
    president: 'Президент',
    apu: 'АПУ',
    kau: 'КАУ',
    uit: 'УИТ',
    member: 'Член Ассоциации',
    applicant: 'Кандидат',
    cc: 'КК',
    accountant: 'Бухгалтерия',
    council: 'Совет'
  };
  const states = {
    draft: 'Черновик',
    submitted: 'На проверке',
    returned: 'Возвращён',
    confirmed: 'Подтверждён',
    archived: 'Архив',
    pending: 'Ожидает рассмотрения',
    active: 'Действует',
    future: 'Запланировано',
    expired: 'Истекло',
    revoked: 'Отозвано',
    terms: 'Условия договора',
    status: 'Изменение статуса',
    amendment: 'Допсоглашение',
    correction: 'Исправление сведений',
    archive: 'Архивирование',
    responsible: 'Смена ответственного',
    levels: 'Уровни ответственности'
  };
  const names = {
    id: 'Номер',
    period: 'Период',
    kind: 'Вид',
    currency: 'Валюта',
    accrued: 'Начислено',
    paid: 'Оплачено',
    source: 'Источник',
    verified_at: 'Дата проверки',
    quality: 'Качество сведений',
    status: 'Статус',
    nrs_number: 'Номер НРС',
    specialty: 'Специальность',
    state: 'Состояние',
    entry_id: 'Карточка',
    title: 'Наименование',
    count: 'Количество'
  };
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const h = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  };
  const add = (p, ...xs) => {
    p.append(...xs);
    return p;
  };
  const svg = (tag, attrs = {}) => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    return n;
  };
  const nf = new Intl.NumberFormat('ru-RU');
  const num = v => typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v: null;
  const figure = v => num(v) === null ? 'Нет данных': nf.format(v);
  const display = v => v === null || v === undefined || v === '' ? 'Нет сведений': typeof v === 'boolean' ? (v ? 'Да': 'Нет'): typeof v === 'number' ? nf.format(v): own(states, v) ? states[v]: String(v);
  const dateText = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v) ? v.slice(0, 10).split('-').reverse().join('.'): 'Дата не указана';
  const heading = (text, tag = 'h2') => {
    let n = h(tag, text);
    n.tabIndex = -1;
    return n;
  };
  const button = (text, action, cls = 'w5-textbutton') => {
    const b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  };
  const msg = (text, bad = false) => {
    const n = h('p', text, 'w5-message' + (bad ? ' w5-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  };
  const validId = id => Number.isSafeInteger(id) && id > 0;
  function route(navigate, section, id, orgId, filter) {
    if (!sections.has(section) || typeof navigate !== 'function') return;
    return navigate(section, validId(id) ? id: undefined, validId(orgId) ? orgId: undefined, typeof filter === 'string' ? filter: undefined);
  }
  // Локальные линейные пиктограммы; внешний поставщик в момент запуска не нужен.
  function icon(kind) {
    if (window.TablerIcons && typeof window.TablerIcons.workspace === 'function') {
      const extra = {
        'control9-member-requests': 'mail',
        'finance11-overview': 'chart-bar',
        'finance11-vv': 'wallet',
        'finance11-odo': 'wallet',
        'finance11-movements': 'history',
        'finance11-imports': 'upload',
        'finance11-reconciliations': 'scale',
        'finance11-obligations': 'file-text',
        'finance11-loans': 'briefcase',
        'finance11-security': 'shield-check',
        'finance11-review': 'clipboard-check',
        'finance11-acts': 'file-text',
        'finance11-member': 'wallet',
        'finance11-case': 'file-text',
        'discipline10-cases': 'file-text',
        'legal10-cases': 'file-text',
        'legal10-actions': 'clipboard-check',
        'legal10-finance-packets': 'file-text',
        'governance12-records': 'file-text',
        'governance12-orders': 'file-text',
        'governance12-calendar': 'calendar',
        'governance12-agendas': 'file-text',
        'governance12-meetings': 'calendar',
        'governance12-decisions': 'file-text',
        'governance12-execution': 'clipboard-check',
        'governance12-reports': 'chart-bar',
        'governance12-services-overview': 'chart-bar',
        'governance12-services': 'file-text',
        'governance12-mandates': 'shield-check',
        'exchange13-sources': 'upload',
        'exchange13-runs': 'file-text',
        'monitor13-overview': 'chart-bar',
        'monitor13-runs': 'file-text',
        'monitor13-findings': 'clipboard-check',
        'assistants13-passports': 'file-text',
        'assistants13-jobs': 'clipboard-check',
        'bulletin13-articles': 'file-text',
        'bulletin13-issues': 'file-text',
        'reference13-summary': 'chart-bar',
        'reference13-documents': 'file-text',
        'reference13-organizations': 'file-text',
        'reference13-sources': 'upload'
      };
      return own(extra, kind) ? window.TablerIcons.icon(extra[kind]): window.TablerIcons.workspace(kind);
    }
    const paths = {
      dashboard: ['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'],
      organizations: ['M3 21h18 M5 21V6l7-3v18 M12 9h7v12 M8 8v2 M8 13v2 M16 12v2 M16 17v2'],
      contracts: ['M6 3h9l3 3v15H6z M14 3v5h4 M9 12h6 M9 16h6'],
      objects: ['M3 21h18 M5 21V10l7-6 7 6v11 M10 21v-6h4v6'],
      access: ['M12 3 21 7v5c0 5-4 8-9 10-5-2-9-5-9-10V7z M9 12l2 2 4-5'],
      'my-access': ['M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M4 21v-3c0-3 3-5 8-5s8 2 8 5v3'],
      documents6: ['M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h8'],
      tasks6: ['M5 3h14v18H5z M8 8l2 2 4-4 M8 15h8'],
      'notifications-r': ['M4 5h16v14H4z M4 6l8 7 8-7'],
      notifications6: ['M6 17h12 M7 17v-6a5 5 0 0 1 10 0v6 M12 21h1'],
      action6: ['M12 3 21 18H3z M12 9v4 M12 16v1'],
      search: ['M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14z M15 15l6 6'],
      chevron: ['M9 5l7 7-7 7'],
      menu: ['M4 6h16 M4 12h16 M4 18h16'],
      logout: ['M10 4H4v16h6 M10 12h11 M17 8l4 4-4 4']
    };
    const n = svg('svg', {
      viewBox: '0 0 24 24',
      width: 18,
      height: 18,
      fill: 'none',
      stroke: 'currentColor',
      'stroke-width': 1.5,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      'aria-hidden': 'true',
      focusable: 'false'
    });
    for (const p of own(paths, kind) ? paths[kind]: paths.chevron) n.append(svg('path', {d: p}));
    return n;
  }
  // Новое подключение отменяет старые ответы и освобождает график даже в том же контейнере.
  const mounts = new WeakMap();
  function begin(root, options = {}) {
    const previous = mounts.get(root);
    if (previous) previous.dispose?.();
    const state = {dispose: null, sequence: 0};
    mounts.set(root, state);
    state.alive = () => root.isConnected && mounts.get(root) === state && (typeof options.isActive !== 'function' || options.isActive());
    return state;
  }
  function panel(title, subtitle) {
    const n = h('section', null, 'w5-panel');
    if (title) n.append(h('h2', title, 'w5-section-title'));
    if (subtitle) n.append(h('p', subtitle, 'w5-muted'));
    return n;
  }
  function notes(p, items, title = 'О данных') {
    if (!Array.isArray(items) || !items.some(x => typeof x === 'string' && x.trim())) return;
    const n = h('aside', null, 'w5-notes');
    n.setAttribute('aria-label', 'Основания и ограничения');
    n.append(h('h3', title));
    for (const s of items) if (typeof s === 'string' && s.trim()) n.append(h('p', s));
    p.append(n);
  }
  const sectionGroups = window.GuildSectionCatalog.catalogueGroups;
  function registryCard(r, navigate) {
    const b = button('', () => route(navigate, r.section, undefined, undefined, 'all'), 'w5-registry');
    const meta = ({
      organizations: 'Реестр №1',
      contracts: 'Реестр №4',
      objects: 'Реестр №5',
      'my-access': 'Полномочия',
      access: 'Структура',
      documents6: 'СЭД',
      tasks6: 'Исполнение',
      notifications6: 'События',
      action6: 'Очередь'
    })[r.section] || 'Доступные записи';
    const text = add(h('span', null, 'w5-registry-text'), h('strong', r.title || sectionNames[r.section]), h('small', meta, 'w5-muted'));
    add(b, icon(r.section), text, h('span', figure(r.count), 'w5-count'), icon('chevron'));
    b.setAttribute('aria-label', (r.title || sectionNames[r.section]) + ': ' + figure(r.count) + ', открыть реестр');
    if (!sections.has(r.section)) b.disabled = true;
    return b;
  }
  function catalogue(rows, navigate) {
    const n = panel('Доступные реестры', 'Количество записей в области активной роли');
    n.className = 'w5-panel w5-catalogue';
    const known = Array.isArray(rows) ? rows.filter(r => sections.has(r.section)): [];
    if (!known.length) {
      n.append(msg('Нет доступных реестров'));
      return n;
    }
    for (const [title, keys] of sectionGroups) {
      const group = known.filter(r => keys.includes(r.section));
      if (!group.length) continue;
      const section = add(h('div', null, 'w5-catalogue-group'), h('h3', title, 'w5-catalogue-label'));
      for (const r of group) section.append(registryCard(r, navigate));
      n.append(section);
    }
    return n;
  }
  function kpi(m, navigate) {
    const n = h('article', null, 'w5-kpi'),
      b = button('', () => route(navigate, m.section, undefined, undefined, m.filter || 'all'), 'w5-kpi-link');
    b.append(h('span', m.label || 'Показатель', 'w5-kpi-label'), h('strong', figure(m.value), 'w5-figure'));
    if (m.note) b.append(h('p', m.note, 'w5-kpi-note'));
    if (sections.has(m.section)) b.append(h('span', m.filter ? 'Открыть выборку': 'Открыть раздел', 'w5-linkhint')); else b.disabled = true;
    n.append(b);
    return n;
  }
  const rolePriorities = {
    president: ['tasks-overdue', 'submitted', 'overdue', 'registry-pending', 'pending-requests', 'tasks-open'],
    apu: ['unverified', 'absent', 'conflict', 'submitted', 'tasks-overdue', 'active'],
    kau: ['submitted', 'overdue', 'returned', 'due-soon', 'confirmed', 'tasks-overdue'],
    uit: ['expiring-soon', 'registry-pending', 'transfer-confirmed', 'tasks-overdue', 'tasks-open'],
    member: ['submitted', 'returned', 'confirmed', 'unknown-date', 'due-soon']
  };
  function ranked(metrics, role) {
    const p = rolePriorities[role] || [];
    const priority = m => {
      const i = p.indexOf(m.filter);
      if (i >= 0) return 100 - i;
      return /ожида|просроч|возвращ|истека|на проверке/i.test(String(m.label || '')) ? 2: 1;
    };
    return [...metrics].sort((a, b) => priority(b) - priority(a));
  }
  function splitMetrics(metrics, role) {
    const featured = [], seen = new Set();
    for (const m of ranked(Array.isArray(metrics) ? metrics: [], role)) {
      const key = (m.section || '') + ':' + (m.filter || m.label || '');
      if (featured.length >= 4 || seen.has(key)) continue;
      featured.push(m);
      seen.add(key);
    }
    return [featured, (metrics || []).filter(m => !featured.includes(m))];
  }
  function metricsSection(items, navigate, period) {
    const n = panel('Ключевые показатели', period === 'current' ? 'Текущая выборка': 'Текущий срез выбранного направления · не исторический остаток');
    n.className = 'w5-panel w5-featured';
    const g = h('div', null, 'w5-kpi-grid');
    for (const m of items) g.append(kpi(m, navigate));
    if (!items.length) g.append(msg('Нет доступных показателей'));
    n.append(g);
    return n;
  }
  function moreMetrics(items, navigate) {
    const n = panel('Дополнительные показатели');
    n.className = 'w5-panel w5-additional';
    if (!items.length) {
      n.hidden = true;
      return n;
    }
    const groups = new Map();
    for (const m of items) {
      const key = m.section || 'other';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(m);
    }
    for (const [section, rows] of groups) {
      const group = h('details', null, 'w5-metric-details');
      group.append(h('summary', (sectionNames[section] || 'Другие показатели') + ' · ' + nf.format(rows.length)));
      const list = h('div', null, 'w5-kpi-list');
      for (const m of rows) list.append(kpi(m, navigate));
      group.append(list);
      n.append(group);
    }
    return n;
  }
  function choice(name, options, value, label, change) {
    const select = h('select');
    select.name = name;
    select.setAttribute('aria-label', label);
    for (const [k, t] of options) {
      const option = h('option', t);
      option.value = k;
      select.append(option);
    }
    select.value = value;
    select.addEventListener('change', () => change(select.value));
    const wrap = add(h('label', null, 'w5-select-label'), h('span', label), select);
    return {select, wrap};
  }
  const {currentPlot, historyPlot} = window.Workspace5Plots.create({h, add, svg, nf, num, figure, dateText, button, msg, route, sections, icon});
  function directionsFor(d) {
    return [{section: 'all', title: 'Все направления'}, ...(Array.isArray(d?.registries) ? d.registries: []).filter(x => sections.has(x.section)).map(x => ({section: x.section, title: x.title || sectionNames[x.section]}))];
  }
  function safeDirections(data, fallback) {
    const seen = new Set(), out = [];
    for (const x of Array.isArray(data) ? data: fallback) {
      if (!x || x.section !== 'all' && !sections.has(x.section) || seen.has(x.section)) continue;
      seen.add(x.section);
      out.push({section: x.section, title: String(x.title || sectionNames[x.section] || 'Все направления')});
    }
    if (!seen.has('all')) out.unshift({section: 'all', title: 'Все направления'});
    return out;
  }
  async function renderDashboard(root, options) {
    const {api, navigate, role, onData, onRender} = options, state = begin(root, options);
    root.replaceChildren(msg('Загрузка рабочего среза…'));
    try {
      const d = await api('/api/workspace5/dashboard', 'GET');
      if (!state.alive()) return;
      const page = h('div', null, 'w5-dashboard'), header = h('div', null, 'w5-dashboard-head'), asOfLabel = h('strong', dateText(d.as_of));
      const quickMembership = h('div');
      header.append(add(h('div'), h('h2', 'Рабочий срез', 'w5-display'), h('p', roleNames[d.role ?? role] || String(d.role ?? role ?? ''), 'w5-muted'), quickMembership), add(h('div', null, 'w5-date'), h('span', 'Данные на (UTC)', 'w5-muted'), asOfLabel));
      const kpis = h('div', null, 'w5-kpi-area'),
        analytics = h('section', null, 'w5-analytics'),
        filters = h('div', null, 'w5-filterbar'),
        status = h('p', null, 'w5-filter-status'),
        plot = h('div', null, 'w5-primary-plot'),
        comp = h('div', null, 'w5-complement'),
        extra = h('div', null, 'w5-extra-area'),
        cat = h('div', null, 'w5-catalogue-mount'),
        noteMount = h('div', null, 'w5-note-mount');
      status.setAttribute('role', 'status');
      const bar = add(h('div', null, 'w5-analysis-head'), h('h2', 'Аналитика', 'w5-section-title'), status);
      analytics.append(bar, filters, add(h('div', null, 'w5-analysis-grid'), plot, comp));
      page.append(header, kpis, analytics, cat, extra, noteMount);
      root.replaceChildren(page);
      let selectedPeriod = 'current',
        selectedDirection = 'all',
        availableDirections = directionsFor(d),
        plotCleanup = () => {},
        currentResult = null,
        plotIndex = 0,
        directionSelect = null,
        directionSignature = '';
      state.dispose = () => {
        plotCleanup();
      };
      const periodButtons = [];
      const periodControl = h('div', null, 'w5-segmented');
      periodControl.setAttribute('role', 'group');
      periodControl.setAttribute('aria-label', 'Период аналитики');
      for (const [key, label] of [['current', 'Текущий срез'], ['7', '7 дней'], ['30', '30 дней'], ['90', '90 дней']]) {
        const b = button(label, () => {
          if (!state.alive() || selectedPeriod === key) return;
          selectedPeriod = key;
          return load();
        }, 'w5-period');
        b.setAttribute('data-period', key);
        periodButtons.push([key, b]);
        periodControl.append(b);
      }
      const directionMount = h('div', null, 'w5-direction');
      filters.append(periodControl, directionMount);
      function drawControls() {
        for (const [key, b] of periodButtons) b.setAttribute('aria-pressed', String(key === selectedPeriod));
        const signature = JSON.stringify(availableDirections);
        if (!directionSelect || signature !== directionSignature) {
          const focused = document.activeElement === directionSelect;
          const control = choice(
            'direction',
            availableDirections.map(x => [x.section, x.title]),
            selectedDirection,
            'Направление',
            v => {
              if (!state.alive() || v === selectedDirection || !availableDirections.some(x => x.section === v)) return;
              selectedDirection = v;
              return load();
            }
          );
          directionSelect = control.select;
          directionSignature = signature;
          directionMount.replaceChildren(control.wrap);
          if (focused) directionSelect.focus();
        }
        directionSelect.value = selectedDirection;
      }
      function renderPlot(result) {
        plotCleanup();
        plotCleanup = () => {};
        plot.replaceChildren();
        const historical = selectedPeriod !== 'current';
        let list = historical ? (Array.isArray(result.history) ? result.history: []): (Array.isArray(result.current?.charts) ? result.current.charts: []);
        if (historical) list = [...list].sort((a, b) => Number(b.availability === 'available') - Number(a.availability === 'available'));
        if (!list.length) {
          plot.append(msg(historical ? 'Нет истории для выбранного направления': 'Нет доступных данных для графика'));
          return;
        }
        const selectable = list.map((x, i) => [String(i), historical ? String(x.label || 'События') + (x.availability !== 'available' ? ' (нет истории)': ''): String(x.title || sectionNames[x.section] || 'Срез')]);
        if (plotIndex >= list.length) plotIndex = 0;
        if (list.length > 1) plot.append(choice(
          'series',
          selectable,
          String(plotIndex),
          historical ? 'События': 'График',
          v => {
            if (!state.alive() || currentResult !== result) return;
            plotIndex = Number(v) || 0;
            renderPlot(result);
          }
        ).wrap);
        const chosen = list[plotIndex];
        if (!chosen) return;
        const alive = () => state.alive() && currentResult === result && list[plotIndex] === chosen;
        const drawn = historical ? historyPlot(chosen, alive): currentPlot(chosen, navigate, alive);
        plot.append(drawn.node);
        plotCleanup = drawn.mount();
      }
      function showResult(result, offline = false) {
        if (!state.alive()) return;
        const snap = result.snapshot;
        if (!snap || !Array.isArray(snap.registries) || snap.role !== (d.role ?? role)) throw Error('Актуальные сведения о доступе не получены');
        if (typeof onData === 'function') onData(snap);
        if (!state.alive()) return;
        asOfLabel.textContent = dateText(snap.as_of);
        cat.replaceChildren(catalogue(snap.registries, navigate));
        noteMount.replaceChildren();
        notes(noteMount, snap.notes);
        currentResult = result;
        quickMembership.replaceChildren();
        if (snap.part07 === true && snap.membership_can_create === true &&
            ['member', 'applicant', 'apu'].includes(snap.role) &&
            snap.registries.some(x => x.section === 'membership7') && typeof navigate === 'function') {
          quickMembership.append(button('Новое заявление', () => {
            if (state.alive() && currentResult === result) return navigate('membership7', undefined, undefined, 'create');
          }, 'primary'));
        }
        plotIndex = 0;
        availableDirections = safeDirections(result.directions, availableDirections);
        if (!availableDirections.some(x => x.section === selectedDirection)) selectedDirection = 'all';
        drawControls();
        const current = result.current || {};
        const [main, rest] = splitMetrics(Array.isArray(current.metrics) ? current.metrics: [], d.role ?? role);
        kpis.replaceChildren(metricsSection(main, navigate, selectedPeriod));
        extra.replaceChildren(moreMetrics(rest, navigate));
        const from = result.from, to = result.to;
        status.textContent = offline ? 'Текущие показатели · история недоступна': selectedPeriod === 'current' ? 'Текущий срез · ' + dateText(result.as_of || d.as_of): 'События с ' + dateText(from) + ' по ' + dateText(to);
        comp.replaceChildren();
        notes(
          comp,
          [
            selectedPeriod === 'current' ? 'Нажмите на категорию или число, чтобы открыть соответствующий текущий реестр.': 'История содержит события видимых сейчас карточек. Это не восстановление состояния реестра на выбранную дату.',
            ...(Array.isArray(result.notes) ? result.notes: []),
            ...(offline ? ['Не удалось загрузить аналитический API; показан исходный текущий срез.']: [])
          ],
          'Как читать график'
        );
        renderPlot(result);
        if (state.alive() && typeof onRender === 'function') onRender(page, snap);
      }
      async function load() {
        const seq = ++state.sequence;
        const requested = {period: selectedPeriod, direction: selectedDirection};
        plotCleanup();
        plotCleanup = () => {};
        currentResult = null;
        quickMembership.replaceChildren();
        asOfLabel.textContent = '—';
        cat.replaceChildren();
        noteMount.replaceChildren();
        if (typeof options.onClear === 'function') options.onClear(page);
        if (typeof onData === 'function') onData({role: d.role ?? role, registries: [], part06: !!d.part06, unread: 0, action_items: [], action_count: 0});
        drawControls();
        status.textContent = 'Загрузка данных…';
        kpis.replaceChildren(msg('Загрузка показателей…'));
        plot.replaceChildren(msg('Загрузка графика…'));
        comp.replaceChildren();
        extra.replaceChildren();
        try {
          if (!d.part06) {
            const fresh = await api('/api/workspace5/dashboard', 'GET');
            if (seq !== state.sequence || !state.alive()) return;
            const current = {
              metrics: (fresh.metrics || []).filter(x => requested.direction === 'all' || x.section === requested.direction),
              charts: (fresh.charts || []).filter(x => requested.direction === 'all' || x.section === requested.direction)
            };
            showResult({snapshot: fresh, as_of: fresh.as_of, directions: directionsFor(fresh), current, history: []}, true);
            return;
          }
          const r = await api('/api/workspace5/analytics?period=' + encodeURIComponent(requested.period) + '&direction=' + encodeURIComponent(requested.direction), 'GET');
          if (seq !== state.sequence || !state.alive()) return;
          if (!r || !r.current || !Array.isArray(r.current.metrics) || !Array.isArray(r.current.charts)) throw Error('Аналитические данные недоступны');
          showResult(r);
        } catch (e) {
          if (seq !== state.sequence || !state.alive()) return;
          if ([401, 403].includes(Number(e?.status))) {
            page.replaceChildren(msg('Доступ к рабочему срезу прекращён. Проверьте активную роль. ', true), button('Обновить', () => renderDashboard(root, options), 'secondary'));
            return;
          }
          // Только ранняя часть 5 без аналитического API может использовать свежий начальный срез. При отказе части 6 старые данные не возвращаются.
          if (!d.part06 && Number(e?.status) === 404 && requested.period === 'current' && requested.direction === 'all' && seq === 1) {
            showResult({
              snapshot: d,
              as_of: d.as_of,
              from: d.as_of,
              to: d.as_of,
              directions: availableDirections,
              current: {metrics: d.metrics || [], charts: d.charts || []},
              history: []
            }, true);
            return;
          }
          status.textContent = 'Данные не загружены';
          kpis.replaceChildren(msg('Нет данных для выбранного периода или направления'));
          plot.replaceChildren(msg(e?.message || 'Аналитика недоступна', true), button('Повторить', load, 'secondary'));
          comp.replaceChildren();
          extra.replaceChildren();
        }
      }
      drawControls();
      if (d.part06 === false || d.part06 === undefined) {
        for (const [key, b] of periodButtons) if (key !== 'current') b.disabled = true;
        showResult({
          snapshot: d,
          as_of: d.as_of,
          directions: availableDirections,
          current: {metrics: d.metrics || [], charts: d.charts || []},
          history: []
        }, true);
      } else await load();
    } catch (e) {
      if (state.alive()) root.replaceChildren(msg(e?.message || 'Не удалось загрузить показатели', true), button('Повторить', () => renderDashboard(root, options), 'secondary'));
    }
  }
  async function renderSearch(root, options) {
    const {api, navigate, query = '', onQuery, part6 = false} = options, state = begin(root, options);
    let generation = 0;
    const page = h('div', null, 'w5-search-page'),
      title = heading('Поиск по реестрам'),
      form = h('form', null, 'w5-search-form'),
      field = h('input');
    field.name = 'query';
    field.type = 'search';
    field.value = query ?? '';
    field.placeholder = part6 ? 'Название или номер доступной записи': 'ИНН, номер договора, адрес или название';
    field.maxLength = 500;
    field.setAttribute('aria-label', 'Поиск по доступным реестрам');
    const go = h('button', 'Найти', 'primary');
    go.type = 'submit';
    const clear = button('Очистить', () => {
      field.value = '';
      run('');
      field.focus();
    }, 'secondary');
    add(form, field, go, clear);
    const results = h('section', null, 'w5-search-results');
    results.setAttribute('aria-live', 'polite');
    add(page, title, h('p', 'Поиск по названию и номеру разрешённых записей активной роли. До 100 результатов, без содержимого файлов и скрытых сведений.', 'w5-muted'), form, results);
    root.replaceChildren(page);
    form.addEventListener('submit', e => {
      e.preventDefault();
      return run(field.value);
    });
    async function run(text) {
      let q = String(text ?? '').trim(), seq = ++generation;
      if (!state.alive()) return;
      if (typeof onQuery === 'function') onQuery(q);
      if (!q) {
        results.replaceChildren(msg('Введите запрос для поиска по реестрам'));
        return;
      }
      results.replaceChildren(msg('Поиск…'));
      try {
        const d = await api('/api/workspace5/search?q=' + encodeURIComponent(q), 'GET');
        if (seq !== generation || !state.alive()) return;
        const items = Array.isArray(d.items) ? d.items.filter(x => sections.has(x.section) && (validId(x.id) || x.section_only === true)): [];
        results.replaceChildren(h('p', 'Доступные результаты: ' + (d.total_exact === false ? 'не менее ' : '') + figure(d.total) + (d.partial ? ' (выборка ограничена, показано ' + figure(items.length) + ')': ''), 'w5-result-count'));
        if (d.partial) results.append(msg(d.total_exact === true ? 'Показаны первые совпадения. Уточните запрос или откройте реестр.' : 'Проверена ограниченная выборка. Для полного просмотра откройте нужный реестр.'));
        if (Array.isArray(d.sections) && d.sections.length) results.append(h('p', 'Проверены: ' + d.sections.filter(x => sections.has(x)).map(x => sectionNames[x]).join(', '), 'w5-muted'));
        const failed = Array.isArray(d.failed_sections) ? d.failed_sections.filter(x => sections.has(x)).map(x => sectionNames[x]) : [];
        if (failed.length) results.append(msg('Не удалось проверить полностью: ' + failed.join(', ')), button('Повторить поиск', () => run(q), 'secondary'));
        if (!items.length) {
          results.append(msg(d.total_exact === false ? 'Нет совпадений в проверенной выборке; полный результат неизвестен.' : 'Нет доступных совпадений'));
          return;
        }
        for (const section of new Set([
          'organizations',
          'contracts',
          'objects',
          'documents6',
          'my-access',
          'access',
          'tasks6',
          'notifications6',
          'action6',
          ...window.GuildSectionCatalog.registryIds
        ])) {
          const group = items.filter(x => x.section === section);
          if (!group.length) continue;
          const p = panel(sectionNames[section]);
          p.className = 'w5-panel w5-search-group';
          for (const r of group) {
            const b = button('', () => {
              if (state.alive()) route(navigate, r.section, r.section_only ? undefined : r.id, undefined, r.section_only ? r.filter : undefined);
            }, 'w5-result');
            const text = add(h('span', null, 'w5-result-text'), h('strong', r.title ?? 'Карточка №' + r.id));
            if (r.subtitle) text.append(h('small', r.subtitle));
            add(b, icon(r.section), text, icon('chevron'));
            p.append(b);
          }
          results.append(p);
        }
      } catch (e) {
        if (seq === generation && state.alive()) results.replaceChildren(msg(e?.message || 'Поиск не выполнен', true), button('Повторить', () => run(q), 'secondary'));
      }
    }
    await run(query);
    if (state.alive()) title.focus();
  }
  function linked(title, section, items, navigate) {
    const p = panel(title);
    if (!Array.isArray(items)) {
      p.append(msg('Нет доступных сведений'));
      return p;
    }
    if (!items.length) {
      p.append(msg('Нет доступных записей'));
      return p;
    }
    for (const r of items) {
      const b = button('', () => route(navigate, section, r.id, undefined, undefined), 'w5-result');
      const text = add(h('span', null, 'w5-result-text'), h('strong', r.title ?? 'Карточка №' + r.id));
      if (own(r, 'workflow')) text.append(h('small', display(r.workflow)));
      add(b, icon(section), text, icon('chevron'));
      p.append(b);
    }
    return p;
  }
  function facts(title, value) {
    const p = panel(title);
    if (value === null || value === undefined) {
      p.append(msg('Нет доступных сведений'));
      return p;
    }
    if (Array.isArray(value)) {
      if (!value.length) {
        p.append(msg('Нет доступных записей'));
        return p;
      }
      for (const r of value) {
        const d = h('dl', null, 'w5-fact');
        for (const [k, x] of Object.entries(r || {})) if (own(names, k)) add(d, h('dt', names[k]), h('dd', display(x)));
        p.append(d);
      }
    } else if (typeof value === 'object' && own(value, 'count')) p.append(h('strong', figure(value.count), 'w5-figure')); else p.append(msg('Нет доступных сведений'));
    return p;
  }
  async function renderOrganization(root, options) {
    const {api, navigate, id} = options, state = begin(root, options);
    root.replaceChildren(msg('Загрузка сводки организации…'));
    if (!validId(Number(id))) {
      root.replaceChildren(msg('Организация недоступна', true));
      return;
    }
    try {
      const d = await api('/api/workspace5/organization/' + encodeURIComponent(id), 'GET');
      if (!state.alive()) return;
      const page = h('div', null, 'w5-org-summary'),
        title = heading(d.organization?.title ? 'Организация 360° · ' + d.organization.title: 'Сводка организации');
      const header = add(
        h('div', null, 'w5-summary-head'),
        add(h('div'), title, h('p', 'Только разрешённые связи и подтверждённые или явно обозначенные неизвестные сведения', 'w5-muted')),
        button('Карточка организации', () => {
          if (state.alive()) route(navigate, 'organizations', Number(id));
        }, 'secondary')
      );
      page.append(header);
      const grid = h('div', null, 'w5-summary-grid');
      const scoped = (...x) => {
        if (state.alive()) navigate?.(...x);
      };
      grid.append(linked('Договоры', 'contracts', d.contracts, scoped), linked('Объекты', 'objects', d.objects, scoped));
      if (Array.isArray(d.related)) {
        const relatedStates = {
          planned: 'Запланировано', authorized: 'Разрешено', preparing: 'Подготовка', notified: 'Уведомлено',
          issued: 'Выдано', accepted: 'Принято', in_progress: 'В работе', completed: 'Завершено',
          cancelled: 'Отменено', verified: 'Проверено', assessed: 'Оценено', closed: 'Закрыто',
          signal: 'Сигнал', needs_evidence: 'Нужны доказательства', not_confirmed: 'Не подтверждено',
          approved: 'Утверждено', rejected: 'Отклонено', deferred: 'Отложено', recorded: 'Зафиксировано',
          confirmed_full: 'Полностью оплачено', partial: 'Частично оплачено',
          pending_verification: 'Ожидает сверки', unmatched: 'Не сопоставлено'
        };
        const money = cents => Number.isSafeInteger(cents) ? new Intl.NumberFormat('ru-RU', {style: 'currency', currency: 'RUB'}).format(cents / 100): 'Нет сведений';
        for (const group of d.related) {
          if (!Array.isArray(group.items)) continue;
          const linkedGroup = panel(group.title || 'Связанные карточки');
          for (const r of group.items) {
            if (!sections.has(r.section) || !validId(r.id)) continue;
            const target = validId(r.target_id) ? r.target_id: r.id;
            const b = button('', () => route(scoped, r.section, target, undefined, undefined), 'w5-result');
            const text = add(h('span', null, 'w5-result-text'), h('strong', r.title || 'Карточка №' + r.id));
            if (r.state != null) text.append(h('small', own(relatedStates, r.state) ? relatedStates[r.state]: display(r.state)));
            if (own(r, 'amount_cents')) text.append(h('small', 'Начислено: ' + money(r.amount_cents)));
            if (own(r, 'remaining_cents')) text.append(h('small', 'Расчётный остаток (не долг): ' + money(r.remaining_cents)));
            if (r.deadline != null) text.append(h('small', (r.section === 'control9-acts' ? 'Срок возражений: ': 'Срок: ') + dateText(r.deadline)));
            linkedGroup.append(add(b, icon(r.section), text, icon('chevron')));
          }
          grid.append(linkedGroup);
        }
      }
      const f = d.facts || {};
      grid.append(facts('Взносы', f.dues), facts('НРС', f.nrs), facts('Документы', f.documents));
      const req = panel('Ожидающие заявки');
      if (!Array.isArray(d.pending_requests)) req.append(msg('Нет доступных сведений')); else if (!d.pending_requests.length) req.append(msg('Нет доступных ожидающих заявок')); else for (const r of d.pending_requests) {
        const text = (states[r.kind] || r.kind || 'Заявка') + ' · ' + display(r.state);
        const b = button(text, () => route(scoped, r.section, validId(r.entry_id) ? r.entry_id: undefined, undefined, undefined), 'w5-result');
        if (!sections.has(r.section)) b.disabled = true;
        req.append(b);
      }
      grid.append(req);
      const missing = panel('Недостающие сведения');
      if (!Array.isArray(d.missing_fields)) missing.append(msg('Нет доступных сведений')); else if (!d.missing_fields.length) missing.append(msg('Нет отмеченных недостающих видимых полей')); else for (const r of d.missing_fields) if (typeof r === 'string') missing.append(h('p', r, 'w5-missing'));
      missing.append(h('small', 'Отсутствие сведений не означает нарушение или отсутствие обязательного документа'));
      grid.append(missing);
      page.append(grid);
      notes(page, d.notes);
      root.replaceChildren(page);
      title.focus();
    } catch (e) {
      if (state.alive()) root.replaceChildren(msg(e?.message || 'Сводка недоступна', true), button('Повторить', () => renderOrganization(root, options), 'secondary'));
    }
  }
  const usesLightChrome = (enabled, mode) => !!enabled || mode === 'part05';
  async function savedViewKey(login) {
    try {
      if (!login || !globalThis.crypto?.subtle || typeof TextEncoder === 'undefined') return undefined;
      const buffer = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(String(login)));
      return Array.from(new Uint8Array(buffer), x => x.toString(16).padStart(2, '0')).join('');
    } catch{
      return undefined;
    }
  }
  window.Workspace5 = Object.freeze({renderDashboard, renderSearch, renderOrganization, icon, usesLightChrome, savedViewKey});
})();
