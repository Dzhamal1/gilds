/* Часть 7: дела членства. Доступные данные и следующий шаг определяет сервер. */
(function() {
  'use strict';
  const BASE = '/api/membership7/cases', mounts = new WeakMap(), own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const states = {
    draft: 'Черновик',
    submitted: 'Подано',
    registered: 'Зарегистрировано',
    returned: 'Возвращено',
    checked: 'Комплект проверен',
    kk_confirmed: 'КК подтвердил',
    finance_confirmed: 'Финансовая сверка завершена',
    council_recorded: 'Протокол зафиксирован',
    council_signed: 'Подпись председательствующего',
    payment_expired: 'Срок оплаты истёк',
    payment_extension_recorded: 'Продление на подписи',
    payment_extension_signed: 'Продление у секретаря',
    council_decided: 'Решение принято',
    notified: 'Уведомление оформлено',
    applied: 'Реестровое действие выполнено',
    refused: 'Отказ сообщён'
  };
  Object.assign(states, {
    correction_initiated: 'ГД инициировал',
    correction_registered: 'Зарегистрировано секретарём',
    correction_referred: 'Передано зампреду',
    correction_reviewed: 'Данные сверены',
    correction_blocked: 'Уровень на проверке',
    correction_certified: 'Справка бухгалтерии',
    correction_ordered: 'Распоряжение Президента',
    correction_prepared: 'Реестровая запись подготовлена'
  });
  const kinds = {
    level_correction: 'Сверка уровня / техническая ошибка',
    accept: 'Приём',
    reapply: 'Повторное вступление',
    level_change: 'Изменение уровней',
    exit: 'Выход',
    exclusion: 'Исключение'
  };
  const roles = {
    applicant: 'Кандидат',
    member: 'Член Ассоциации',
    apu: 'АПУ',
    cc: 'КК',
    accountant: 'Бухгалтерия',
    council: 'Совет',
    council_secretary: 'Секретарь Совета',
    deputy_council: 'Зампред Совета',
    director: 'ГД',
    uit: 'УИТ',
    president: 'Президент'
  };
  const reqs = {
    missing: 'Отсутствует',
    received: 'Получено, не проверено',
    verified: 'Проверено',
    conflict: 'Противоречие',
    returned: 'Возвращено',
    not_applicable: 'Неприменимо'
  };
  const actions = {
    revise: 'Изменить черновик',
    submit: 'Подать заявление',
    register: 'Зарегистрировать',
    return: 'Вернуть на доработку',
    requirement: 'Проверить позицию',
    check: 'Подтвердить комплект',
    kk_confirm: 'Подтвердить проверку КК',
    finance_confirm: 'Подтвердить финансовую сверку',
    finance_reopen: 'Вернуть утратившую актуальность финансовую отметку',
    council_decide: 'Зафиксировать протокол Совета',
    council_reopen: 'Отозвать незавершённый протокол с основанием',
    council_sign: 'Подтвердить подпись председательствующего',
    council_certify: 'Подтвердить подпись секретаря',
    payment_expire: 'Зафиксировать отсутствие оплаты',
    payment_extend: 'Зафиксировать продление Советом',
    notify: 'Оформить учебное уведомление',
    apply: 'Выполнить реестровое действие',
    assign: 'Назначить участника',
    acknowledge: 'Подтвердить ознакомление',
    upload: 'Прикрепить доказательство',
    'draft-request': 'Подготовить дозапрос',
    'reapply-draft': 'Подготовить повторное заявление'
  };
  const correctionActions = {
    correction_initiate: ['director', 'Инициировать сверку'],
    correction_register: ['council_secretary', 'Зарегистрировать материалы'],
    correction_refer: ['president', 'Направить зампреду'],
    correction_review: ['deputy_council', 'Подтвердить сверку'],
    correction_block: ['president', 'Оформить временную отметку уровня'],
    correction_certificate: ['accountant', 'Подтвердить справку о фактической оплате'],
    correction_order: ['president', 'Зафиксировать распоряжение'],
    correction_prepare: ['uit', 'Технически подготовить запись'],
    correction_notify: ['director', 'Подготовить локальный проект уведомления']
  };
  for (const [a, [_r, label]] of Object.entries(correctionActions)) actions[a] = label;
  const paymentNames = {
    entry_fee: 'Учебный вступительный взнос',
    membership_fee: 'Учебный членский взнос',
    vv: 'Учебный платёж КФ ВВ',
    odo: 'Учебный платёж КФ ОДО'
  };
  const outcomeNames = {approve: 'Одобрено', refuse: 'Отказано'};
  const dateUTC = () => new Date().toISOString().slice(0, 10), later = () => new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10);
  const h = (tag, text, cls) => {
    let n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  };
  const add = (p, ...xs) => {
    p.append(...xs);
    return p;
  };
  const button = (text, fn, cls = 'secondary') => {
    let b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const head = (text, tag = 'h2') => {
    let n = h(tag, text);
    n.tabIndex = -1;
    return n;
  };
  const msg = (text, bad = false) => {
    let n = h('p', text, 'm7-message' + (bad ? ' m7-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  };
  const idOK = v => Number.isSafeInteger(Number(v)) && Number(v) > 0;
  const applicants = new Set(['applicant', 'member']);
  const display = v => v === undefined || v === null || v === '' ? 'Нет сведений': typeof v === 'boolean' ? (v ? 'Да': 'Нет'): typeof v === 'number' ? String(v): states[v] || kinds[v] || roles[v] || reqs[v] || outcomeNames[v] || actions[v] || paymentNames[v] || String(v);
  const dateLabel = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v) ? v.slice(0, 10).split('-').reverse().join('.'): 'Нет сведений';
  const fmt = v => typeof v === 'number' ? new Intl.NumberFormat('ru-RU').format(v): display(v);
  const path = id => BASE + '/' + encodeURIComponent(id);
  function field(name, title, type = 'text', value = '', required = false) {
    let x = h(type === 'textarea' ? 'textarea': 'input');
    x.name = name;
    x.required = required;
    x.value = value ?? '';
    if (type === 'textarea') {
      x.rows = 3;
      x.maxLength = 2000;
    } else {
      x.type = type;
      if (type === 'text') x.maxLength = 500;
    }
    return [add(h('label', title + (required ? ' *': '')), x), x];
  }
  function choice(name, title, opts, value = '', required = false) {
    let x = h('select');
    x.name = name;
    x.required = required;
    for (const [v, t] of opts) {
      let o = h('option', t);
      o.value = String(v ?? '');
      x.append(o);
    }
    x.value = String(value ?? '');
    return [add(h('label', title + (required ? ' *': '')), x), x];
  }
  function info(data, keys) {
    let d = h('dl', null, 'm7-fields');
    for (const [k, label, format] of keys) if (own(data, k)) add(d, h('dt', label), h('dd', (format || display)(data[k])));
    return d;
  }
  function panel(title, description) {
    let n = h('section', null, 'm7-section');
    n.append(h('h3', title));
    if (description) n.append(h('p', description, 'm7-help'));
    return n;
  }
  const walk = n => [n, ...Array.from(n.children || []).flatMap(walk)];
  const controls = f => walk(f).filter(n => ['input', 'select', 'textarea'].includes(String(n.tagName).toLowerCase()));
  const fieldVal = x => x.type === 'file' ? Array.from(x.files || []).map(f => [f.name, f.size, f.lastModified].join(':')).join('|'): String(x.value ?? '');
  function table(rows, defs, name, open, total, memory = {}) {
    if (window.RegistryTable) return window.RegistryTable.table(rows, defs, {name, open, total, format: display, empty: 'Нет доступных записей.', ...memory});
    const wrap = h('div', null, 'registry-table-scroll');
    if (!rows.length) {
      wrap.append(msg('Нет доступных записей.'));
      return wrap;
    }
    const t = h('table', null, 'registry-table'), th = h('thead'), tr = h('tr'), tb = h('tbody');
    t.setAttribute('aria-label', name);
    for (const d of defs) {
      let n = h('th', d.label);
      n.setAttribute('scope', 'col');
      tr.append(n);
    }
    th.append(tr);
    for (const row of rows) {
      let r = h('tr');
      defs.forEach((d, i) => {
        let td = h('td');
        if (d.render) td.append(d.render(row)); else if (i === 0 && open) td.append(button((d.format || display)(d.value(row)), () => open(row), 'linkbutton')); else td.textContent = (d.format || display)(d.value(row));
        r.append(td);
      });
      tb.append(r);
    }
    t.append(th, tb);
    wrap.append(t);
    return wrap;
  }
  function allowed(d, role, a) {
    if (d?.capabilities?.[a] !== true) return false;
    const rule = {
      revise: ['applicant', 'member', 'apu'],
      submit: ['applicant', 'member', 'apu'],
      register: ['apu'],
      return: ['apu', 'cc', 'accountant', 'council'],
      requirement: ['apu'],
      check: ['apu'],
      kk_confirm: ['cc'],
      finance_confirm: ['accountant'],
      finance_reopen: ['accountant'],
      council_decide: ['council'],
      council_reopen: ['council'],
      council_sign: ['president'],
      council_certify: ['council_secretary'],
      payment_extend: ['council'],
      payment_expire: ['accountant'],
      notify: ['apu'],
      apply: ['uit'],
      assign: ['apu', 'president'],
      acknowledge: ['applicant', 'member'],
      upload: ['applicant', 'member', 'apu', 'cc', 'accountant', 'council', 'president', 'council_secretary', 'director', 'deputy_council']
    };
    return (rule[a] || [correctionActions[a]?.[0]]).includes(role);
  }
  const mimeMap = {
    txt: 'text/plain',
    pdf: 'application/pdf',
    png: 'image/png',
    jpg: 'image/jpeg',
    jpeg: 'image/jpeg',
    docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
  };
  async function filePayload(file) {
    if (!file || !file.name || file.size < 1 || file.size > 512 * 1024) throw Error('Выберите файл размером до 512 КБ.');
    const mime = mimeMap[String(file.name).split('.').at( -1).toLowerCase()];
    if (!mime || file.type && file.type !== mime) throw Error('Недопустимый формат вложения.');
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (!bytes.length || bytes.length > 512 * 1024) throw Error('Недопустимый размер файла.');
    let binary = '';
    for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return {name: file.name, mime, content_b64: btoa(binary)};
  }
  function level(v, required = false) {
    const s = String(v ?? '').trim();
    if (!s && !required) return null;
    const n = Number(s);
    if (!/^\d{1,2}$/.test(s) || n < 1 || n > 99) throw Error('Укажите учебный уровень от 1 до 99.');
    return n;
  }
  function fileId(value) {
    if (!idOK(value)) throw Error('Выберите доказательство.');
    return Number(value);
  }
  const errorText = e => e?.message || 'Операция не выполнена';
  const denied = e => [401, 403, 404].includes(Number(e?.status));
  async function render(container, options) {
    const {
      api,
      role: roleValue,
      section = 'membership7',
      token,
      notify = () => {},
      registerDirty,
      onNavigate,
      isActive,
      initialId,
      initialFilter,
      viewState,
      orgId,
      login
    } = options;
    if (section !== 'membership7') throw Error('Раздел недоступен');
    const role = typeof roleValue === 'object' ? roleValue.id: roleValue;
    const generation = {};
    mounts.set(container, generation);
    const root = h('section', null, 'm7-view registry-view');
    container.replaceChildren(root);
    let seq = 0,
      interaction = 0,
      watched = null,
      baseline = new Map(),
      busy = false,
      current = null,
      tab = 'Обзор',
      stateFilter = '',
      kindFilter = '',
      actionFilter = 'all',
      search = '',
      cursor = 0,
      cursors = [];
    const saved = viewState ? (viewState.membership7 ??= {}): {};
    const tableView = window.RegistryTable?.view(options, 'membership7');
    if (initialFilter === undefined) {
      stateFilter = own(states, saved.state) ? saved.state: '';
      kindFilter = own(kinds, saved.kind) ? saved.kind: '';
      actionFilter = saved.filter === 'action' ? 'action': 'all';
      search = typeof saved.q === 'string' ? saved.q: '';
      cursor = Number.isSafeInteger(saved.cursor) && saved.cursor >= 0 ? saved.cursor: 0;
      cursors = Array.isArray(saved.cursors) ? saved.cursors.filter(n => Number.isSafeInteger(n) && n >= 0): [];
    } else if (own(states, initialFilter)) stateFilter = initialFilter; else if (initialFilter === 'action') actionFilter = 'action';
    const live = () => mounts.get(container) === generation && container.isConnected !== false && root.isConnected !== false && (!isActive || isActive());
    const active = n => live() && seq === n;
    const tell = (s, bad = false) => {
      if (live()) notify(s, bad);
    };
    function dirty() {
      return !!(live() && (busy || watched && (controls(watched).length !== baseline.size || controls(watched).some(c => !baseline.has(c) || baseline.get(c) !== fieldVal(c)))));
    }
    function clear() {
      watched = null;
      baseline = new Map();
      if (live()) registerDirty?.(null);
    }
    function guard({clear: drop = false} = {}) {
      if (!live() || busy) return false;
      if (!dirty()) return true;
      const confirm = window.confirm || globalThis.confirm;
      if (!confirm || !confirm('Есть несохранённый ввод. Уйти без сохранения?')) return false;
      if (drop) clear();
      return true;
    }
    guard.isDirty = dirty;
    function watch(f) {
      watched = f;
      baseline = new Map(controls(f).map(c => [c, fieldVal(c)]));
      registerDirty?.(guard);
    }
    const nav = (id, title) => {
      if (live()) onNavigate?.(id, title);
    };
    const actionButton = (a, fn) => {
      const b = button(actions[a] || a, fn, ['apply', 'council_decide', 'submit', 'register', 'check', 'kk_confirm', 'finance_confirm', 'notify'].includes(a) ? 'primary': 'secondary');
      b.setAttribute('data-action', a);
      return b;
    };
    function failure(e, again) {
      if (!live()) return;
      clear();
      current = null;
      root.replaceChildren(msg(denied(e) ? 'Дело недоступно в активной роли.': errorText(e), true), button('К списку', () => list(false)));
      if (!denied(e) && again) root.append(button('Повторить', again));
      tell(errorText(e), true);
    }
    function storeFilters() {
      saved.state = stateFilter;
      saved.kind = kindFilter;
      saved.filter = actionFilter;
      saved.q = search;
      saved.cursor = cursor;
      saved.cursors = [...cursors];
    }
    const canCreate = d => d?.can_create === true && ['applicant', 'member', 'apu'].includes(role);
    async function list(reset = false, openCreate = false) {
      if (!guard({clear: true})) return;
      if (reset) {
        cursor = 0;
        cursors = [];
      }
      const n = ++seq;
      clear();
      current = null;
      nav(undefined, '');
      root.replaceChildren(msg('Загрузка дел членства…'));
      storeFilters();
      try {
        const q = new URLSearchParams({filter: actionFilter, limit: '25', cursor: String(cursor)});
        if (stateFilter) q.set('state', stateFilter);
        if (kindFilter) q.set('kind', kindFilter);
        if (search) q.set('q', search);
        const d = await api(BASE + '?' + q.toString(), 'GET');
        if (!active(n)) return;
        if (openCreate && canCreate(d)) return createForm();
        if (cursor > 0 && !d.items?.length) {
          cursor = cursors.pop() ?? 0;
          return list(false);
        }
        renderList(d);
        if (openCreate) tell('Создание заявления недоступно в текущей роли.', true);
      } catch (e) {
        if (active(n)) failure(e, () => list(false));
      }
    }
    function renderList(d) {
      const header = h('div', null, 'm7-heading'), title = head(applicants.has(role) ? 'Мои дела членства': 'Членство · дела');
      header.append(add(h('div'), title, h('p', 'Учебные заявления, решения и реестровые действия', 'm7-muted')));
      if (canCreate(d)) header.append(button('Новое заявление', () => createForm(), 'primary'));
      const filters = h('form', null, 'm7-filterbar'),
        [lq, qi] = field('q', 'Поиск', 'search', search),
        [ls, si] = choice('state', 'Состояние', [['', 'Все состояния'], ...Object.entries(states).filter(([k]) => !applicants.has(role) || k !== 'council_decided')], stateFilter),
        [lk, ki] = choice('kind', 'Вид дела', [['', 'Все виды'], ...Object.entries(kinds)], kindFilter),
        [lf, fi] = choice('filter', 'Очередь', [['all', 'Все доступные'], ['action', 'Требует моего действия']], actionFilter);
      const apply = h('button', 'Найти', 'primary');
      apply.type = 'submit';
      const reset = button('Сбросить', () => {
        search = '';
        stateFilter = '';
        kindFilter = '';
        actionFilter = 'all';
        list(true);
      });
      filters.append(lq, ls, lk, lf, apply, reset);
      filters.addEventListener('submit', e => {
        e.preventDefault();
        search = qi.value.trim();
        stateFilter = si.value;
        kindFilter = ki.value;
        actionFilter = fi.value;
        return list(true);
      });
      for (const x of [si, ki, fi]) x.addEventListener('change', () => {
        search = qi.value.trim();
        stateFilter = si.value;
        kindFilter = ki.value;
        actionFilter = fi.value;
        return list(true);
      });
      const rows = (Array.isArray(d.items) ? d.items: []).filter(x => idOK(x.id)),
        defs = [
          {label: 'Дело', value: x => role === 'uit' ? 'Дело №' + x.id: x.title || 'Дело №' + x.id},
          {label: 'Вид', value: x => x.kind},
          {label: 'Состояние', value: x => x.state, status: true},
          {label: 'Следующий участник', value: x => x.next_role},
          {label: 'Срок', value: x => x.deadline, format: dateLabel}
        ];
      if (role !== 'uit' && rows.some(x => own(x, 'inn'))) defs.splice(1, 0, {label: 'ИНН', value: x => x.inn});
      const pager = h('div', null, 'registry-pagination m7-server-pagination'),
        back = button('Предыдущие дела', () => {
          if (cursors.length) {
            cursor = cursors.pop();
            return list(false);
          }
        }),
        next = button('Следующие дела', () => {
          if (idOK(d.next_cursor)) {
            cursors.push(cursor);
            cursor = Number(d.next_cursor);
            return list(false);
          }
        });
      back.disabled = !cursors.length;
      next.disabled = !idOK(d.next_cursor);
      const summary = h('p', 'Доступно по фильтру: ' + fmt(d.total), 'm7-count');
      summary.setAttribute('aria-live', 'polite');
      pager.append(summary, back, next);
      const preset = presets();
      root.replaceChildren(header, filters, preset, table(rows, defs, 'Дела членства', row => open(row.id), d.total, {view: tableView, selection: [search, stateFilter, kindFilter, actionFilter, cursor]}), pager);
      title.focus();
    }
    function presets() {
      const p = h('div', null, 'm7-presets'),
        list = Array.isArray(saved.presets) ? saved.presets.filter(x => x && typeof x.name === 'string').slice(0, 10): [];
      const [l, v] = choice('preset', 'Сохранённые фильтры', [['', 'Выберите'], ...list.map((x, i) => [String(i), x.name])]);
      const [nl, n] = field('preset_name', 'Название набора', 'text');
      n.maxLength = 60;
      const store = button('Сохранить набор', () => {
        let name = n.value.trim();
        if (!name || name.length > 60) return tell('Укажите короткое название набора.', true);
        const row = {name, state: stateFilter, kind: kindFilter, filter: actionFilter};
        saved.presets = [...list.filter(x => x.name !== name), row].slice( -10);
        return list(true);
      });
      v.addEventListener('change', () => {
        const x = list[Number(v.value)];
        if (v.value === '' || !x) return;
        stateFilter = own(states, x.state) ? x.state: '';
        kindFilter = own(kinds, x.kind) ? x.kind: '';
        actionFilter = x.filter === 'action' ? 'action': 'all';
        search = '';
        return list(true);
      });
      p.append(l, nl, store);
      if (!viewState) p.hidden = true;
      return p;
    }
    async function open(id, preferred = 'Обзор') {
      if (!idOK(id) || !guard({clear: true})) return;
      const n = ++seq;
      clear();
      root.replaceChildren(msg('Загрузка дела…'));
      try {
        const d = await api(path(id), 'GET');
        if (active(n) && Number(d.id) === Number(id)) renderDetail(d, preferred); else if (active(n)) failure(Error('Некорректный ответ карточки'));
      } catch (e) {
        if (active(n)) failure(e, () => open(id, preferred));
      }
    }
    async function createForm(prefill = null) {
      if (!guard({clear: true})) return;
      const n = ++seq;
      clear();
      current = null;
      const title = head('Новое заявление'), back = button('К списку', () => list(false)), page = h('div', null, 'm7-create');
      root.replaceChildren(add(h('div', null, 'm7-heading'), title, back), page);
      nav(undefined, 'Новое заявление');
      let organizations = [];
      if (['apu', 'member'].includes(role)) {
        try {
          const d = await api('/api/organizations', 'GET');
          if (!active(n)) return;
          organizations = (d.items || []).filter(x => idOK(x.id));
        } catch (e) {
          if (!active(n)) return;
          if (role === 'member') return failure(e);
          tell('Список организаций недоступен. Можно оформить новый приём.', true);
        }
      }
      const kindOptions = role === 'applicant' ? ['accept', 'reapply']: role === 'member' ? ['level_change', 'exit']: Object.keys(kinds);
      const f = h('form', null, 'm7-form');
      f.setAttribute('data-form', 'create');
      const group = h('div', null, 'm7-form-grid'), data = prefill?.data || {};
      const contextOrg = idOK(orgId) && organizations.some(x => Number(x.id) === Number(orgId));
      const defaultKind = contextOrg && kindOptions.includes('level_change') ? 'level_change': kindOptions[0];
      const [kl, k] = choice('kind', 'Вид заявления', kindOptions.map(x => [x, kinds[x]]), prefill?.kind || defaultKind, true);
      const [ol, o] = choice('org_id', 'Связанная организация', [['', 'Выберите'], ...organizations.map(x => [String(x.id), x.title || 'Организация №' + x.id])], contextOrg ? String(orgId): '');
      const [tl, t] = field('title', 'Наименование', 'text', data.title, true),
        [il, i] = field('inn', 'ИНН', 'text', data.inn, true),
        [gl, g] = field('ogrn', 'ОГРН', 'text', data.ogrn, true),
        [sl, s] = choice('subject_type', 'Тип субъекта', [['organization', 'Организация'], ['ip', 'ИП']], data.subject_type || 'organization', true),
        [rl, r] = field('representative', 'Представитель (учебный)', 'text', '', true),
        [vl, v] = field('level_vv', 'Заявленный уровень ВВ', 'number', '1'),
        [dl, d] = field('level_odo', 'Заявленный уровень ОДО', 'number', ''),
        [al, a] = field('applicant_login', 'Логин кандидата (если есть)', 'text', ''),
        [bl, reason] = field('reason', 'Основание', 'textarea', '', true);
      i.maxLength = 12;
      g.maxLength = 15;
      v.min = d.min = 1;
      v.max = d.max = 99;
      function update() {
        const linked = ['level_change', 'level_correction', 'exit', 'exclusion'].includes(k.value);
        ol.hidden = !linked;
        o.required = linked;
        al.hidden = role !== 'apu';
        v.required = !['exit', 'exclusion'].includes(k.value);
      }
      k.addEventListener('change', update);
      const populate = () => {
        const org = organizations.find(x => Number(x.id) === Number(o.value));
        if (!org) return;
        const q = org.data || org;
        t.value = org.title || t.value;
        i.value = q.inn ?? i.value;
        g.value = q.ogrn ?? g.value;
        s.value = q.subject_type || s.value;
        v.value = q.level_vv ?? v.value;
        d.value = q.level_odo ?? '';
      };
      o.addEventListener('change', populate);
      update();
      if (!prefill && o.value && ['level_change', 'level_correction', 'exit', 'exclusion'].includes(k.value)) populate();
      group.append(kl, ol, tl, il, gl, sl, rl, vl, dl, al);
      if (prefill) page.append(msg('Перенесены только устойчивые реквизиты: ' + prefill.copied_fields.map(x => ({title: 'наименование', inn: 'ИНН', ogrn: 'ОГРН', subject_type: 'тип субъекта'})[x] || 'поле').join(', ') + '. Решения, платежи и доказательства не перенесены.'));
      const save = h('button', 'Сохранить черновик', 'primary');
      save.type = 'submit';
      f.append(group, bl, h('p', 'Данные и суммы учебные. Сохранение не означает приём в Ассоциацию.', 'm7-help'), save);
      page.append(f);
      watch(f);
      f.addEventListener('submit', e => {
        e.preventDefault();
        return mutate(
          f,
          save,
          BASE,
          async() => {
            const payload = {
              kind: k.value,
              title: t.value.trim(),
              inn: i.value.trim(),
              ogrn: g.value.trim(),
              subject_type: s.value,
              representative: r.value.trim(),
              levels: {level_vv: level(v.value, !['exit', 'exclusion'].includes(k.value)), level_odo: level(d.value)},
              reason: reason.value.trim()
            };
            if (['level_change', 'level_correction', 'exit', 'exclusion'].includes(k.value)) payload.org_id = fileId(o.value);
            if (prefill && k.value === 'reapply') payload.previous_case_id = Number(prefill.previous_case_id);
            if (role === 'apu' && a.value.trim()) payload.applicant_login = a.value.trim();
            return payload;
          },
          'Черновик сохранён',
          'Обзор'
        );
      });
      title.focus();
    }
    async function mutate(f, save, url, body, success, preferred) {
      if (!live() || busy) return;
      const n = seq;
      busy = true;
      save.disabled = true;
      const notice = h('div', null, 'm7-form-result');
      notice.setAttribute('aria-live', 'polite');
      f.append(notice);
      try {
        const payload = await body();
        if (!active(n)) return;
        const d = await api(url, 'POST', payload);
        if (!active(n)) return;
        busy = false;
        clear();
        renderDetail(d, preferred);
        tell(success);
      } catch (e) {
        if (!active(n)) return;
        busy = false;
        save.disabled = false;
        if (denied(e)) failure(e); else {
          notice.replaceChildren(msg(errorText(e), true));
          tell(errorText(e), true);
          if (Number(e?.status) === 409 && current) notice.append(button('Обновить дело', () => open(current.id, tab)));
        }
      } finally {
        if (active(n)) busy = false;
      }
    }
    function renderDetail(d, preferred = 'Обзор') {
      if (!idOK(d?.id)) {
        failure(Error('Некорректная карточка'));
        return;
      }
      current = d;
      clear();
      const tech = role === 'uit', title = head(tech ? 'Дело №' + d.id: d.title || 'Дело №' + d.id);
      nav(d.id, tech ? 'Дело №' + d.id: d.title);
      const header = h('div', null, 'm7-heading'), sub = h('div', null, 'm7-subline');
      sub.append(h('span', 'Дело №' + d.id), h('span', display(d.kind)), h('span', display(d.state), 'm7-status'));
      header.append(add(h('div'), title, sub), button('К списку', () => list(false)));
      const route = add(
        h('div', null, 'm7-route'),
        add(h('div'), h('span', 'Следующий участник', 'm7-muted'), h('strong', display(d.next_role))),
        add(h('div'), h('span', 'Срок', 'm7-muted'), h('strong', dateLabel(d.deadline))),
        add(h('div'), h('span', 'Версия', 'm7-muted'), h('strong', display(d.version)))
      );
      const toolbar = h('div', null, 'm7-actionbar'), body = h('div', null, 'm7-detail-body'), bar = h('div', null, 'm7-tabs');
      bar.setAttribute('role', 'tablist');
      bar.setAttribute('aria-label', 'Разделы дела');
      body.setAttribute('role', 'tabpanel');
      body.id = 'm7-tab-content';
      let editor = null;
      const tabs = tech ? ['Обзор', 'Решение и уведомление']: [
        'Обзор',
        'Пакет',
        ...(!applicants.has(role) ? ['Проверки']: []),
        'Решение и уведомление',
        'Файлы',
        'История',
        ...(allowed(d, role, 'assign') ? ['Назначения']: [])
      ];
      const labelsFor = {
        revise: 'Обзор',
        submit: 'Обзор',
        register: 'Обзор',
        return: 'Обзор',
        requirement: 'Пакет',
        check: 'Проверки',
        kk_confirm: 'Проверки',
        finance_confirm: 'Проверки',
        finance_reopen: 'Проверки',
        council_decide: 'Решение и уведомление',
        council_sign: 'Решение и уведомление',
        council_certify: 'Решение и уведомление',
        payment_extend: 'Решение и уведомление',
        payment_expire: 'Решение и уведомление',
        notify: 'Решение и уведомление',
        apply: 'Решение и уведомление',
        assign: 'Назначения',
        acknowledge: 'Решение и уведомление',
        upload: 'Файлы'
      };
      function selectTab(name, focus = false, force = false) {
        if (!force && !guard({clear: true})) return false;
        interaction++;
        clear();
        tab = tabs.includes(name) ? name: 'Обзор';
        for (const b of bar.children) {
          const yes = b.textContent === tab;
          b.setAttribute('aria-selected', String(yes));
          b.tabIndex = yes ? 0: -1;
          if (yes) {
            body.setAttribute('aria-labelledby', b.id);
            if (focus) b.focus();
          }
        }
        body.replaceChildren();
        let content = h('div', null, 'm7-tab-content');
        editor = h('div', null, 'm7-editor');
        body.append(content, editor);
        switch (tab) {
          case 'Обзор': overview(content, d, tech); break;
          case 'Пакет': packageView(content, d, goAction); break;
          case 'Проверки': checkView(content, d); break;
          case 'Решение и уведомление': decisionView(content, d, tech); break;
          case 'Файлы': filesView(content, d); break;
          case 'История': historyView(content, d); break;
          case 'Назначения':
            content.append(panel('Назначения на дело', 'Независимые участники получают только ограниченное назначение с указанным сроком. Действия проверяет сервер.'));
            break;
        }
        return true;
      }
      function goAction(a, extra = null) {
        if (!live() || current !== d || !guard({clear: true})) return;
        interaction++;
        if (a === 'draft-request') return localDraft(d, editor);
        if (a === 'reapply-draft') return loadPrefill(d);
        const dest = a === 'upload' && tab === 'Пакет' ? 'Пакет': labelsFor[a] || 'Обзор';
        if (tab !== dest) selectTab(dest, false, true); else {
          clear();
          editor.replaceChildren();
        }
        if (allowed(d, role, a)) actionForm(editor, d, a, extra);
      }
      for (const a of [
        'revise',
        'submit',
        'register',
        'return',
        'requirement',
        'check',
        'kk_confirm',
        'finance_confirm',
        'finance_reopen',
        'council_decide',
        'council_sign',
        'council_certify',
        'council_reopen',
        'payment_extend',
        'payment_expire',
        'notify',
        'apply',
        'assign',
        'acknowledge',
        'upload',
        ...Object.keys(correctionActions)
      ]) if (allowed(d, role, a)) toolbar.append(actionButton(a, () => goAction(a)));
      if (['applicant', 'apu'].includes(role) && d.state === 'applied') toolbar.append(actionButton('reapply-draft', () => goAction('reapply-draft')));
      if (!toolbar.children.length) toolbar.append(h('span', 'Нет доступных действий на этом этапе', 'm7-muted'));
      tabs.forEach((name, i) => {
        const b = button(name, () => selectTab(name), 'm7-tab');
        b.setAttribute('role', 'tab');
        b.id = 'm7-tab-' + i;
        b.setAttribute('aria-controls', body.id);
        b.addEventListener('keydown', e => {
          let j;
          if (e.key === 'ArrowRight') j = (i + 1) % tabs.length; else if (e.key === 'ArrowLeft') j = (i + tabs.length - 1) % tabs.length; else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = tabs.length - 1; else return;
          e.preventDefault();
          selectTab(tabs[j], true);
        });
        bar.append(b);
      });
      root.replaceChildren(header, route, toolbar, bar, body);
      selectTab(preferred, false, true);
      title.focus();
    }
    function overview(p, d, tech) {
      const n = panel('Сведения о деле', 'Текущая версия · учебный процесс');
      n.append(info(d, [
        ['id', 'ID дела'],
        ['kind', 'Вид'],
        ['state', 'Состояние'],
        ['created_at', 'Создано', dateLabel],
        ['registered_at', 'Регистрация', dateLabel],
        ['template_version', 'Версия учебного перечня']
      ]));
      if (!tech) {
        n.append(info(d, [
          ['inn', 'ИНН'],
          ['ogrn', 'ОГРН'],
          ['subject_type', 'Тип субъекта', x => x === 'ip' ? 'ИП': 'Организация'],
          ['representative', 'Представитель'],
          ['applicant_login', 'Логин заявителя'],
          ['responsible', 'Ответственный'],
          ['source', 'Источник', x => ({candidate: 'Самостоятельная подача', apu: 'АПУ', member: 'Член Ассоциации'})[x] || display(x)],
          ['previous_case_id', 'Предыдущее дело']
        ]));
        n.append(info(d.levels || {}, [['level_vv', 'Заявленный уровень ВВ'], ['level_odo', 'Заявленный уровень ОДО']]));
        if (d.kind === 'level_change') {
          n.append(info(d.prior_levels || {}, [['level_vv', 'Исходный подтверждённый ВВ'], ['level_odo', 'Исходный подтверждённый ОДО']]));
          n.append(msg(d.level_payment_basis_unavailable ? 'Исходное основание требует документированной сверки.': 'Повышение уровня: только дополнительный взнос. Оплата в течение 5 календарных дней.'));
        }
        if (Array.isArray(d.copied_fields) && d.copied_fields.length) n.append(h('p', 'Реквизиты перенесены из прежнего дела. Доказательства и решения не перенесены.', 'm7-help'));
        const returned = (Array.isArray(d.history) ? d.history: []).filter(x => x.action === 'return').at( -1);
        if (d.state === 'returned' && returned?.reason) n.append(msg('Причина возврата: ' + returned.reason));
      }
      p.append(n);
    }
    function packageView(p, d, go) {
      const n = panel('Пакет кандидата', 'Получение файла не является проверкой. Неизвестные сведения не считаются подтверждёнными.');
      const rows = (d.requirements || []).filter(x => x && typeof x.id === 'string');
      const applicable = rows.filter(x => x.applicable), verified = applicable.filter(x => x.status === 'verified').length;
      const progress = add(h('div', null, 'm7-progress'), h('strong', `${verified} из ${applicable.length} проверено`));
      const track = h('progress');
      track.max = Math.max(1, applicable.length);
      track.value = verified;
      track.setAttribute('aria-label', 'Проверенные применимые позиции');
      progress.append(track);
      n.append(progress, table(
        rows,
        [
          {label: 'Позиция', value: x => x.title},
          {label: 'Применимость', value: x => x.applicable},
          {label: 'Состояние', value: x => x.status, status: true},
          {label: 'Доказательство', value: x => x.file_id ? 'Прикреплено': 'Нет файла'}
        ],
        'Учебный пакет'
      ));
      if (allowed(d, role, 'requirement')) n.append(actionButton('draft-request', () => go('draft-request')));
      p.append(n);
    }
    function checkView(p, d) {
      const a = panel('Проверки', 'Подтверждения и основания по отдельным этапам.');
      for (const [key, value] of Object.entries(d.checks || {})) {
        const n = h('section', null, 'm7-subsection');
        n.append(h('h4', actions[key] || display(key)), info(value, [['result', 'Результат', x => x === 'pass' ? 'Подтверждено': display(x)], ['actor', 'Участник'], ['stamp', 'Дата', dateLabel], ['reason', 'Основание']]));
        a.append(n);
      }
      if (!Object.keys(d.checks || {}).length) a.append(msg('Подтверждённых проверок нет.'));
      const f = panel('Платёжные доказательства', 'Учебные суммы не устанавливают правовые тарифы. Одна итоговая финансовая отметка.');
      if (d.finance11_required) f.append(msg(d.finance11_marker ? 'Актуальное подтверждение № ' + d.finance11_marker.marker_id: 'Ожидается независимое финансовое подтверждение части 11.'));
      f.append(table(
        d.payments || [],
        [
          {label: 'Вид платежа', value: x => x.kind},
          {label: 'Сумма', value: x => x.amount},
          {label: 'Валюта', value: x => x.currency},
          {label: 'Дата', value: x => x.date, format: dateLabel},
          {label: 'Источник', value: x => x.source},
          {label: 'Качество', value: x => x.quality === 'confirmed' ? 'Подтверждено': display(x.quality)}
        ],
        'Финансовая сверка'
      ));
      p.append(a, f);
    }
    function decisionView(p, d, tech) {
      const n = panel('Решение и уведомление', 'Учебная фиксация решения. Никакой внешней отправки или юридической регистрации.');
      if (d.decision) {
        n.append(info(d.decision, [
          ['outcome', 'Решение'],
          ['effective_date', 'Дата действия', dateLabel],
          ['decision_number', 'Номер решения'],
          ['registry_number', 'Реестровый номер'],
          ...(!tech ? [['reason', 'Основание']]: [])
        ]));
      } else n.append(msg('Доступного решения пока нет.'));
      if (d.state === 'notified' || d.state === 'applied' || d.state === 'refused') n.append(h('p', 'Учебное уведомление оформлено. Ознакомление и исполнение учитываются отдельно.', 'm7-help'));
      if (d.acknowledged === true) n.append(msg('Ознакомление подтверждено.'));
      p.append(n);
    }
    function filesView(p, d) {
      const n = panel('Доказательства', 'Только разрешённые вложения; загрузка не изменяет ранее сохранённые версии.');
      n.append(table(
        d.files || [],
        [
          {label: 'Файл', value: x => x.name, render: x => button(x.name || 'Вложение', () => download(d, x), 'linkbutton')},
          {label: 'Тип', value: x => x.mime},
          {label: 'Размер, байт', value: x => x.size},
          {label: 'Доступ', value: x => x.visibility === 'applicant' ? 'Доступно заявителю': 'Внутренний'},
          {label: 'SHA-256', value: x => x.sha256}
        ],
        'Файлы дела'
      ));
      p.append(n);
    }
    function historyView(p, d) {
      const n = panel('История дела', 'Неизменяемые события в доступной области.');
      n.append(table(
        d.history || [],
        [
          {label: 'Версия', value: x => x.version},
          {label: 'Дата', value: x => x.stamp, format: dateLabel},
          {label: 'Действие', value: x => x.action},
          {label: 'Состояние', value: x => x.state, status: true},
          ...(!applicants.has(role) ? [{label: 'Участник', value: x => x.actor}, {label: 'Роль', value: x => x.role}]: []),
          {label: 'Основание', value: x => x.reason}
        ],
        'История'
      ));
      const v = panel('Снимки версий', 'Предыдущие сведения не перезаписываются. Откройте версию для просмотра её разрешённых полей.'),
        snapshot = h('div', null, 'm7-snapshot');
      function showSnapshot(row) {
        if (!live() || current !== d) return;
        const q = panel('Версия ' + display(row.version));
        q.append(info(row, [['title', 'Наименование'], ['representative', 'Представитель'], ['state', 'Состояние'], ['inn', 'ИНН'], ['ogrn', 'ОГРН']]), info(row.levels || {}, [['level_vv', 'Уровень ВВ'], ['level_odo', 'Уровень ОДО']]));
        if (Array.isArray(row.requirements)) q.append(table(
          row.requirements,
          [{label: 'Позиция', value: x => x.title}, {label: 'Состояние', value: x => x.status}, {label: 'Файл', value: x => x.file_id ? 'Прикреплено': 'Нет файла'}],
          'Снимок перечня'
        ));
        if (!applicants.has(role)) {
          if (row.checks || row.payments) checkView(q, row);
          if (row.decision) decisionView(q, row, false);
        }
        snapshot.replaceChildren(q);
      }
      ;
      v.append(table(
        d.versions || [],
        [
          {label: 'Версия', value: x => x.version},
          {label: 'Наименование', value: x => x.title},
          {label: 'Состояние', value: x => x.state},
          {label: 'Уровень ВВ', value: x => x.levels?.level_vv},
          {label: 'Уровень ОДО', value: x => x.levels?.level_odo}
        ],
        'Версии дела',
        showSnapshot
      ), snapshot);
      p.append(n, v);
    }
    async function download(d, f) {
      if (!live() || current !== d || role === 'uit' || !idOK(f.id) || !token) return tell('Загрузка файла недоступна.', true);
      const n = seq;
      try {
        const res = await fetch(path(d.id) + '/files/' + encodeURIComponent(f.id), {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!res.ok) throw Object.assign(Error('Вложение недоступно.'), {status: res.status});
        const blob = await res.blob();
        if (!active(n) || current !== d) return;
        const url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = String(f.name || 'доказательство').split(/[\\/]/).at( -1);
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (e) {
        if (active(n)) {
          tell(errorText(e), true);
          if (denied(e)) failure(e);
        }
      }
    }
    async function localDraft(d, mount) {
      const n = seq, op = interaction;
      mount.replaceChildren(msg('Формирование локального черновика…'));
      try {
        const x = await api(path(d.id) + '/draft-request', 'GET');
        if (!active(n) || current !== d || interaction !== op) return;
        const [l, t] = field('draft_text', 'Черновик дозапроса', 'textarea', x.draft || '');
        const wrap = h('div', null, 'm7-form');
        wrap.append(
          l,
          h('p', 'Можно отредактировать и копировать. Ничего не отправляется автоматически.', 'm7-help'),
          button('Копировать', async() => {
            try {
              if (globalThis.navigator?.clipboard?.writeText) {
                await navigator.clipboard.writeText(t.value);
                tell('Черновик скопирован');
              } else {
                t.focus();
                t.select();
                tell('Выделен текст для копирования.');
              }
            } catch{
              t.focus();
              t.select();
            }
          })
        );
        mount.replaceChildren(wrap);
        watch(wrap);
      } catch (e) {
        if (active(n) && interaction === op) {
          if (denied(e)) failure(e); else {
            mount.replaceChildren(msg(errorText(e), true));
            tell(errorText(e), true);
          }
        }
      }
    }
    async function loadPrefill(d) {
      const n = seq, op = interaction;
      try {
        const x = await api(path(d.id) + '/reapply-draft', 'GET');
        if (active(n) && current === d && interaction === op) await createForm(x);
      } catch (e) {
        if (active(n) && interaction === op) {
          if (denied(e)) failure(e); else tell(errorText(e), true);
        }
      }
    }
    function actionForm(mount, d, a, extra) {
      const f = h('form', null, 'm7-form');
      f.setAttribute('data-form', a);
      const title = head(actions[a], 'h3');
      f.append(title);
      const grid = h('div', null, 'm7-form-grid');
      f.append(grid);
      const [lr, reason] = field('reason', 'Основание', 'textarea', '', true);
      let values = () => ({});
      const input = (name, label, type = 'text', value = '', required = false) => {
        const [l, x] = field(name, label, type, value, required);
        grid.append(l);
        return x;
      };
      const select = (name, label, opts, value = '', required = false) => {
        const [l, x] = choice(name, label, opts, value, required);
        grid.append(l);
        return x;
      };
      const fileOptions = (items = d.files || []) => [['', 'Выберите доказательство'], ...items.filter(x => idOK(x.id)).map(x => [String(x.id), x.name || 'Файл №' + x.id])];
      const ownProofs = (d.files || []).filter(x => (!x.role || x.role === role) && (!login || !x.actor || x.actor === login));
      const proof = () => select('evidence_id', 'Доказательство', fileOptions(ownProofs), '', true);
      if (a === 'revise') {
        const t = input('title', 'Наименование', 'text', d.title, true),
          r = input('representative', 'Представитель', 'text', d.representative, true),
          v = input('level_vv', 'Уровень ВВ', 'number', d.levels?.level_vv ?? ''),
          o = input('level_odo', 'Уровень ОДО', 'number', d.levels?.level_odo ?? '');
        values = () => ({changes: {
          title: t.value.trim(),
          representative: r.value.trim(),
          levels: {level_vv: level(v.value, !['exit', 'exclusion'].includes(d.kind)), level_odo: level(o.value)}
        }});
      }
      if (a === 'return' || a === 'register') {
        const dl = input('deadline', 'Срок (необязательно)', 'date', d.deadline || '');
        values = () => dl.value ? {deadline: dl.value}: {};
      }
      if (a === 'requirement') {
        const rows = (d.requirements || []),
          r = select('requirement_id', 'Позиция', rows.map(x => [x.id, x.title]), extra || rows[0]?.id || '', true),
          s = select('status', 'Результат', Object.entries(reqs).filter(([k]) => k !== 'received'), 'verified', true);
        let fileMount = h('div');
        grid.append(fileMount);
        let file;
        const refresh = () => {
          const q = rows.find(x => x.id === r.value);
          const [l, x] = choice('file_id', 'Доказательство', fileOptions((d.files || []).filter(x => x.requirement_id === r.value)), q?.file_id ? String(q.file_id): '');
          file = x;
          fileMount.replaceChildren(l);
        };
        r.addEventListener('change', refresh);
        refresh();
        values = () => ({requirement_id: r.value, status: s.value, ...(file.value ? {file_id: fileId(file.value)}: {})});
      }
      if (a === 'check' || a === 'kk_confirm') {
        const p = proof(),
          r = select('result', 'Результат', [['pass', 'Соответствует'], ['fail', 'Не соответствует / неполный комплект']], 'pass', true);
        values = () => ({result: r.value, evidence_id: fileId(p.value)});
      }
      if (a === 'finance_confirm' && d.finance11_required) {
        grid.append(msg(d.finance11_marker ? 'Подтверждение части 11 № ' + d.finance11_marker.marker_id + ', полная оплата ' + d.finance11_marker.full_payment_date: 'Нет актуального финансового подтверждения'));
        values = () => ({marker_id: d.finance11_marker?.marker_id});
      } else if (a === 'finance_confirm') {
        const required = d.decision?.payment_requirements || {}, entries = [];
        grid.append(msg(d.kind === 'level_change' ? 'Дополнительный взнос, синтетическая методика delta-v1. Не реальный тариф.': 'Синтетическая методика v1. Не реальный тариф.'));
        for (const [k, amount] of Object.entries(required)) {
          const box = h('fieldset', null, 'm7-payment');
          box.append(h('legend', paymentNames[k] || k), h('p', 'Требуемая сумма: ' + amount + ' RUB'));
          const [la, am] = field('amount_' + k, 'Сумма, RUB', 'text', amount, true),
            [ld, dt] = field('date_' + k, 'Дата', 'date', dateUTC(), true),
            [ls, s] = field('source_' + k, 'Источник', 'text', '', true),
            [le, e] = choice('evidence_' + k, 'Отдельное доказательство', fileOptions(ownProofs), '', true);
          box.append(la, ld, ls, le);
          grid.append(box);
          entries.push([k, am, dt, s, e]);
        }
        values = () => ({payments: entries.map(([kind, am, dt, s, e]) => ({
          kind,
          amount: am.value.trim(),
          currency: 'RUB',
          date: dt.value,
          source: s.value.trim(),
          evidence_id: fileId(e.value),
          quality: 'confirmed'
        }))});
      }
      const meeting = () => {
        const mode = select('mode', 'Форма заседания', [['in_person', 'Очное'], ['remote', 'Дистанционное'], ['absentee', 'Заочное']], 'in_person', true),
          total = input('total', 'Членов Совета', 'number', '', true),
          present = input('present', 'Участников', 'number', '', true),
          yes = input('yes', 'За', 'number', '', true),
          no = input('no', 'Против', 'number', '0', true),
          abstain = input('abstain', 'Воздержалось', 'number', '0', true),
          chair = input('chair_login', 'Логин председательствующего', 'text', '', true),
          vote = select('chair_vote', 'Голос председательствующего', [['yes', 'За'], ['no', 'Против'], ['abstain', 'Воздержался']], 'yes', true);
        return () => ({
          mode: mode.value,
          total: Number(total.value),
          present: Number(present.value),
          yes: Number(yes.value),
          no: Number(no.value),
          abstain: Number(abstain.value),
          chair_login: chair.value.trim(),
          chair_vote: vote.value
        });
      };
      if (a === 'council_decide' && options.part12) {
        const id = input('governance_decision_id', 'ID удостоверенного решения из общего реестра', 'number', '', true), p = proof();
        grid.append(msg('Сначала загрузите точную копию уже состоявшегося внешнего протокола в дело. Затем зарегистрируйте решение в реестре органов с актуальной версией дела. После удостоверения выберите тот же ранее загруженный файл; реквизиты и итоги заполняются сервером.'));
        values = () => ({governance_decision_id: Number(id.value), evidence_id: fileId(p.value)});
      } else if (a === 'council_decide') {
        const out = select('outcome', 'Решение', [['approve', 'Условно принять учебно'], ['refuse', 'Отказать']], 'approve', true),
          num = input('decision_number', 'Номер протокола', 'text', '', true),
          reg = input('registry_number', 'Реестровый номер', 'text', ''),
          p = proof(),
          m = meeting();
        const amounts = {};
        if (['accept', 'reapply'].includes(d.kind)) amounts.entry_fee = '100.00';
        if (['accept', 'reapply'].includes(d.kind)) {
          amounts.vv = (100 * d.levels.level_vv).toFixed(2);
          if (d.levels.level_odo != null) amounts.odo = (100 * d.levels.level_odo).toFixed(2);
        } else if (d.kind === 'level_change') Object.assign(amounts, d.proposed_payment_requirements || {});
        grid.append(msg((d.kind === 'level_change' ? 'Дополнительные взносы только за повышение уровня; 5 календарных дней. ': 'Учебная ведомость v1. ') + 'Не нормативный тариф: ' + JSON.stringify(amounts)));
        values = () => ({
          outcome: out.value,
          decision_number: num.value.trim(),
          ...(reg.value.trim() ? {registry_number: reg.value.trim()}: {}),
          evidence_id: fileId(p.value),
          meeting: m(),
          payment_requirements: out.value === 'approve' ? amounts: {}
        });
      }
      if (a === 'council_sign' || a === 'council_certify' || a === 'payment_expire') {
        const p = proof();
        values = () => ({evidence_id: fileId(p.value)});
      }
      if (a === 'notify') {
        const received = input('received_date', 'Учебная дата получения', 'date', dateUTC(), true);
        values = () => ({received_date: received.value});
      }
      if (a === 'payment_extend' && options.part12) {
        const id = input('governance_decision_id', 'ID удостоверенного решения о продлении', 'number', '', true), p = proof();
        grid.append(msg('Сначала загрузите точную копию внешнего протокола в дело, затем зарегистрируйте решение о продлении с актуальной версией дела. Новый срок берётся из удостоверенной записи; выберите ранее загруженный файл.'));
        values = () => ({governance_decision_id: Number(id.value), evidence_id: fileId(p.value)});
      } else if (a === 'payment_extend') {
        const due = input('new_deadline', 'Новый срок', 'date', '', true), p = proof(), m = meeting();
        values = () => ({new_deadline: due.value, evidence_id: fileId(p.value), meeting: m()});
      }
      if (a === 'register' && d.kind === 'exit') {
        const received = input('received_date', 'Дата поступления заявления', 'date', dateUTC(), true),
          legal = input('legal_date', 'Подтверждённая дата прекращения', 'date', dateUTC(), true),
          basis = input('legal_basis', 'Основание даты', 'textarea', '', true),
          p = proof();
        values = () => ({
          received_date: received.value,
          legal_date: legal.value,
          legal_basis: basis.value.trim(),
          evidence_id: fileId(p.value)
        });
      }
      if (correctionActions[a] && a !== 'correction_prepare') {
        const p = proof();
        values = () => ({evidence_id: fileId(p.value)});
        if (a === 'correction_certificate') {
          const vv = input('paid_vv', 'Подтверждённый уровень ВВ', 'number', d.levels.level_vv, true),
            odo = input('paid_odo', 'Подтверждённый уровень ОДО (пусто, если не применимо)', 'number', d.levels.level_odo ?? ''),
            num = input('certificate_number', 'Номер справки', 'text', '', true);
          values = () => {
            const paid_levels = {level_vv: Number(vv.value), level_odo: odo.value === '' ? null: Number(odo.value)},
              payments = {vv: (paid_levels.level_vv * 100).toFixed(2)};
            if (paid_levels.level_odo !== null) payments.odo = (paid_levels.level_odo * 100).toFixed(2);
            return {evidence_id: fileId(p.value), paid_levels, payment_amounts: payments, certificate_number: num.value.trim()};
          };
        }
        if (a === 'correction_order') {
          const num = input('order_number', 'Номер распоряжения', 'text', '', true);
          values = () => ({evidence_id: fileId(p.value), order_number: num.value.trim()});
        }
      }
      if (a === 'assign') {
        const l = input('login', 'Логин участника', 'text', '', true),
          r = select(
            'role',
            'Роль',
            [
              ['cc', 'КК'],
              ['accountant', 'Бухгалтерия'],
              ['council', 'Совет'],
              ['council_secretary', 'Секретарь Совета'],
              ['deputy_council', 'Зампред Совета'],
              ['director', 'ГД'],
              ['uit', 'УИТ'],
              ['apu', 'АПУ']
            ],
            'cc',
            true
          ),
          start = input('start', 'Начало (UTC)', 'date', dateUTC(), true),
          end = input('end', 'Окончание (UTC)', 'date', later(), true);
        values = () => ({login: l.value.trim(), role: r.value, start: start.value, end: end.value});
      }
      if (a === 'upload') {
        const candidate = applicants.has(role),
          requirements = (d.requirements || []).filter(x => x.applicable),
          canReq = candidate || role === 'apu',
          opts = [...(!candidate ? [['', 'Внутреннее доказательство']]: []), ...(canReq ? requirements.map(x => [x.id, x.title]): [])],
          r = select('requirement_id', 'Позиция перечня', opts, candidate ? requirements[0]?.id || '': extra || ''),
          file = input('file', 'Файл до 512 КБ', 'file', '', true);
        file.accept = Object.keys(mimeMap).map(x => '.' + x).join(',');
        values = async() => ({
          ...await filePayload(file.files?.[0]),
          ...(r.value ? {requirement_id: r.value}: {}),
          visibility: r.value || candidate ? 'applicant': 'internal'
        });
      }
      if (a === 'finance_reopen') grid.append(msg('Старая финансовая отметка сохранится в истории. Потребуется новая независимая сверка; членство ещё не оформлено.'));
      if (['apply', 'notify', 'council_decide', 'return', 'finance_confirm', 'finance_reopen'].includes(a)) f.append(h('p', 'Запишите основание. Это отдельное учебное действие; внешняя отправка не производится.', 'm7-help'));
      f.append(lr);
      const save = h('button', a === 'upload' ? 'Сохранить вложение': actions[a], 'primary');
      save.type = 'submit';
      f.append(save, button('Отмена', () => {
        if (guard({clear: true})) {
          mount.replaceChildren();
          clear();
        }
      }));
      mount.replaceChildren(f);
      watch(f);
      title.focus();
      f.addEventListener('submit', e => {
        e.preventDefault();
        if (!allowed(d, role, a) || current !== d) return;
        return mutate(
          f,
          save,
          path(d.id) + (a === 'upload' ? '/files': '/action'),
          async() => ({...(a === 'upload' ? {}: {action: a}), version: d.version, reason: reason.value.trim(), ...await values()}),
          'Действие сохранено',
          tab
        );
      });
    }
    if (idOK(initialId)) await open(Number(initialId)); else await list(true, initialFilter === 'create');
  }
  window.Membership7UI = Object.freeze({render});
})();
