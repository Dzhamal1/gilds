/* Часть 6: документы, поручения и уведомления. Интерфейс работает с разрешёнными проекциями и ручным сохранением. */
(function() {
  'use strict';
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
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const btn = (text, action, cls = 'secondary') => {
    let b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  };
  const submit = text => {
    let b = h('button', text, 'primary');
    b.type = 'submit';
    return b;
  };
  const heading = text => {
    let x = h('h2', text);
    x.tabIndex = -1;
    return x;
  };
  const labels = {
    id: 'ID',
    number: 'Регистрационный номер',
    title: 'Тема',
    kind: 'Направление',
    template: 'Шаблон',
    service: 'Профильная служба',
    state: 'Состояние',
    version: 'Версия карточки',
    content_version: 'Версия документа',
    deadline: 'Срок',
    registered_at: 'Дата регистрации',
    created: 'Создано',
    created_at: 'Создано',
    stamp: 'Дата',
    body: 'Текст',
    sender: 'Отправитель',
    recipient: 'Адресат',
    creator: 'Инициатор',
    registrar: 'Регистратор',
    executor: 'Исполнитель',
    coexecutors: 'Соисполнители',
    reviewers: 'Согласующие',
    approver: 'Утверждающий',
    controller: 'Контролёр',
    initiator: 'Инициатор',
    resolution: 'Резолюция',
    actor: 'Автор',
    role: 'Рабочая роль',
    login: 'Логин',
    reason: 'Основание',
    action: 'Действие',
    sha256: 'Контрольная сумма SHA-256',
    name: 'Имя файла',
    mime: 'Тип файла',
    size: 'Размер',
    visibility: 'Доступ',
    transmitted_at: 'Передано имитатору',
    delivered_at: 'Учебная доставка',
    case_index: 'Индекс дела (учебный)',
    retain_until: 'Учебный срок хранения',
    hold: 'Отметка спора / проверки',
    hold_reason: 'Причина отметки',
    report: 'Отчёт',
    evidence: 'Доказательство',
    result: 'Результат',
    doc_id: 'Документ ID',
    task_id: 'Поручение ID',
    description: 'Содержание поручения',
    pending_transfer: 'Запрос передачи',
    to: 'Новый исполнитель',
    from: 'Предыдущий исполнитель',
    accepted_at: 'Дата принятия',
    read_at: 'Прочитано',
    registry: 'Реестр',
    entry_id: 'Карточка',
    event: 'Событие',
    message: 'Сообщение',
    fields: 'Поля шаблона',
    links: 'Связанные карточки',
    approved_at: 'Дата учебного подтверждения',
    approved_by: 'Учебно подтвердил',
    proof_sha256: 'Хэш учебного подтверждения',
    details: 'Детали события',
    file_id: 'Файл ID',
    execution_proof: 'Проверяемое доказательство'
  };
  const words = {
    apu: 'АПУ',
    kau: 'КАУ',
    uit: 'УИТ',
    president: 'Президент',
    member: 'Член Ассоциации',
    incoming: 'Входящий',
    outgoing: 'Исходящий',
    internal: 'Внутренний',
    appeal: 'Обращение',
    reply: 'Ответ',
    instruction: 'Поручение',
    letter: 'Письмо',
    act: 'Учебный проект акта (не акт КК/ДК)',
    protocol: 'Учебный проект протокола (не решение Совета)',
    technical: 'Технический документ',
    original: 'Входящий оригинал',
    new: 'Новый',
    registered: 'Зарегистрирован',
    assigned: 'Назначен исполнитель',
    received: 'Получение подтверждено',
    draft: 'Проект',
    review: 'На согласовании',
    returned: 'Возвращён на доработку',
    reviewed: 'Согласован',
    approved: 'Учебно утверждён',
    queued: 'В локальной очереди',
    created: 'Создана локальная очередь',
    transmitted: 'Передан имитатору',
    delivered: 'Учебно доставлен',
    execution_review: 'Исполнение на независимой проверке',
    executed: 'Исполнен',
    archived: 'Архив',
    issued: 'Выдано',
    accepted: 'Принято',
    in_progress: 'В работе',
    reported: 'Отчёт на проверке',
    closed: 'Закрыто',
    pending: 'Ожидает принятия',
    internal_file: 'Внутренний',
    member_file: 'Разрешён члену',
    none: 'Нет',
    register: 'Регистрация',
    resolve: 'Резолюция',
    receive: 'Получение',
    revise: 'Редакция проекта',
    submit: 'Направление на согласование',
    approve: 'Учебное утверждение',
    queue: 'Постановка в локальную очередь',
    simulate: 'Локальная имитация',
    execute: 'Исполнение',
    confirm_execution: 'Подтверждение исполнения',
    return_execution: 'Возврат исполнения',
    archive: 'Архивирование',
    amend: 'Новая редакция',
    hold: 'Отметка спора',
    release_hold: 'Снятие отметки',
    report: 'Отчёт',
    close: 'Закрытие',
    transfer: 'Передача',
    accept_transfer: 'Принятие передачи',
    decline_transfer: 'Отклонение передачи',
    cancel_transfer: 'Отмена передачи'
  };
  const names = {documents6: 'Документы', tasks6: 'Поручения', notifications6: 'Уведомления', action6: 'Требует моего действия'};
  const actionLabels = {
    register: 'Зарегистрировать',
    resolve: 'Оформить резолюцию',
    receive: 'Подтвердить получение',
    revise: 'Редактировать проект',
    submit: 'Отправить на согласование',
    review: 'Согласовать',
    approve: 'Утвердить учебно',
    return: 'Вернуть на доработку',
    queue: 'Поставить в учебную очередь',
    simulate: 'Учебная имитация',
    execute: 'Завершить исполнение',
    confirm_execution: 'Подтвердить учебное исполнение',
    return_execution: 'Вернуть исполнение',
    archive: 'В архив',
    amend: 'Новая редакция',
    hold: 'Установить отметку спора',
    release_hold: 'Снять отметку спора',
    accept: 'Принять поручение',
    start: 'Начать работу',
    report: 'Передать отчёт',
    close: 'Закрыть поручение',
    transfer: 'Передать исполнение',
    accept_transfer: 'Принять передачу',
    decline_transfer: 'Отклонить передачу',
    cancel_transfer: 'Отменить передачу'
  };
  const validId = x => Number.isSafeInteger(x) && x > 0;
  const sectionFor = r => ({1: 'organizations', 4: 'contracts', 5: 'objects'})[r];
  function display(v) {
    if (v === undefined || v === null || v === '') return 'Нет сведений';
    if (typeof v === 'boolean') return v ? 'Да': 'Нет';
    if (Array.isArray(v)) return v.length ? v.map(display).join('; '): 'Нет записей';
    if (typeof v === 'object') {
      if (own(v, 'login') && own(v, 'role')) return String(v.login) + ' · ' + display(v.role);
      return Object.entries(v).map(([k, x]) => (labels[k] || 'Сведения') + ': ' + display(x)).join('; ');
    }
    return own(words, v) ? words[v]: String(v);
  }
  function info(data, keys) {
    let d = h('dl', null, 'w6-fields');
    for (const k of keys) if (own(data, k)) add(d, h('dt', labels[k] || 'Сведения'), h('dd', k === 'visibility' ? (data[k] === 'member' ? 'Разрешён члену': data[k] === 'internal' ? 'Внутренний': display(data[k])): display(data[k])));
    return d;
  }
  function msg(text, bad = false) {
    let p = h('p', text, 'w6-message' + (bad ? ' w6-error': ''));
    p.setAttribute('role', bad ? 'alert': 'status');
    return p;
  }
  const allowed = (d, k) => Array.isArray(d?.capabilities) ? d.capabilities.includes(k): d?.capabilities?.[k] === true;
  function choice(name, options, value = '') {
    let c = h('select');
    c.name = name;
    for (const [v, t] of options) {
      let o = h('option', t);
      o.value = String(v);
      c.append(o);
    }
    c.value = String(value ?? '');
    return c;
  }
  const label = (t, x) => add(h('label', t), x);
  function field(name, title, type = 'text', required = false, value = '') {
    let x = type === 'textarea' ? h('textarea'): h('input');
    x.name = name;
    x.required = required;
    x.value = value ?? '';
    if (type === 'textarea') {
      x.rows = name === 'body' ? 8: 4;
      x.maxLength = name === 'body' ? 20000: 4000;
    } else {
      x.type = type;
      if (type === 'text') x.maxLength = 500;
    }
    return [label(title + (required ? ' *': ''), x), x];
  }
  function actorKey(a) {
    return a && typeof a.login === 'string' && typeof a.role === 'string' ? a.login + '|' + a.role: '';
  }
  function actorSelect(name, title, items, required = true, value) {
    const options = [['', 'Выберите участника'], ...items.filter(a => actorKey(a)).map(a => [actorKey(a), display(a)])];
    let s = choice(name, options, actorKey(value));
    s.required = required;
    return [label(title + (required ? ' *': ''), s), s];
  }
  function actorValue(items, key) {
    const x = items.find(a => actorKey(a) === key);
    return x ? {login: x.login, role: x.role}: null;
  }
  function actorChecks(title, name, items) {
    const p = h('fieldset', null, 'w6-checks'), controls = [];
    p.append(h('legend', title));
    for (const a of items.filter(x => actorKey(x))) {
      let x = h('input');
      x.type = 'checkbox';
      x.name = name;
      x.value = actorKey(a);
      controls.push(x);
      p.append(add(h('label', display(a), 'w6-check'), x));
    }
    if (!controls.length) p.append(h('p', 'Нет доступных кандидатов', 'muted'));
    return [p, () => controls.filter(x => x.checked).map(x => actorValue(items, x.value)).filter(Boolean)];
  }
  function tabs(container, sections, initial) {
    const bar = h('div', null, 'w6-tabs');
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Разделы карточки');
    const content = h('div', null, 'w6-tab-content');
    content.id = 'w6-tab-panel';
    content.setAttribute('role', 'tabpanel');
    const buttons = [];
    let epoch = 0, selectedTab = 0;
    function activate(i, focus = false) {
      selectedTab = i;
      buttons.forEach((b, j) => {
        b.setAttribute('aria-selected', String(j === i));
        b.tabIndex = j === i ? 0: -1;
      });
      content.setAttribute('aria-labelledby', buttons[i].id);
      content.replaceChildren();
      const mount = h('div', null, 'w6-tab-body');
      content.append(mount);
      const token = ++epoch;
      sections[i][1](mount, () => token === epoch && mount.isConnected);
      if (focus) buttons[i].focus();
    }
    sections.forEach(([title], i) => {
      let b = btn(title, () => activate(i), 'w6-tab');
      b.setAttribute('role', 'tab');
      b.id = 'w6-tab-' + i;
      b.setAttribute('aria-controls', content.id);
      b.addEventListener('keydown', e => {
        let j;
        if (e.key === 'ArrowRight') j = (i + 1) % sections.length; else if (e.key === 'ArrowLeft') j = (i + sections.length - 1) % sections.length; else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = sections.length - 1; else return;
        e.preventDefault();
        activate(j, true);
      });
      buttons.push(b);
      bar.append(b);
    });
    add(container, bar, content);
    const i = sections.findIndex(([title]) => title === initial);
    activate(i < 0 ? 0: i);
    return () => sections[selectedTab][0];
  }
  async function render(container, {
    section,
    api,
    token,
    role,
    navigate,
    registerDirty,
    isActive,
    initialId,
    initialFilter,
    notify = () => {},
    onNavigate,
    onNotificationsChanged,
    viewState,
    login,
    part13
  }) {
    if (!['documents6', 'tasks6', 'notifications6', 'action6'].includes(section)) throw Error('Раздел недоступен');
    const roleId = typeof role === 'object' ? role.id: role, root = h('section', null, 'w6-view registry-view');
    container.replaceChildren(root);
    let revision = 0, watched = null, baseline = new Map(), dirtyHeld = false;
    const docStates = [
      'new',
      'registered',
      'assigned',
      'received',
      'draft',
      'review',
      'returned',
      'reviewed',
      'approved',
      'queued',
      'transmitted',
      'delivered',
      'execution_review',
      'executed',
      'archived'
    ],
      taskStates = ['issued', 'accepted', 'in_progress', 'reported', 'returned', 'closed'];
    const states = section === 'documents6' ? docStates: taskStates;
    const stored = viewState ? (viewState[section] ??= {}): {};
    const listTableView = window.RegistryTable.view({viewState, role, login, initialFilter}, section);
    const actionCategories = {overdue: 'Просрочено', today: 'Сегодня', soon: 'Ближайшие 7 дней', later: 'Позднее', unknown: 'Без срока'};
    const deadlineCategory = v => typeof v === 'string' && own(actionCategories, v) ? v: 'all';
    // Состояние очереди относится к текущему сеансу и сбрасывается явным фильтром маршрута.
    let actionCategory = deadlineCategory(initialFilter !== undefined ? initialFilter: listTableView?.deadlineCategory);
    let search = initialFilter !== undefined ? '': stored.search || '',
      serviceFilter = initialFilter !== undefined ? '': stored.serviceFilter || '',
      status = initialFilter !== undefined ? (states.includes(initialFilter) ? initialFilter: ''): stored.status || '',
      direction = initialFilter !== undefined ? '': stored.direction || '',
      filter = initialFilter !== undefined ? (['mine', 'action', 'due-soon', 'overdue', 'active', 'unread'].includes(initialFilter) ? initialFilter: ''): stored.filter || '';
    const live = () => container.isConnected && root.isConnected && (!isActive || isActive());
    const err = e => e?.message || 'Операция не выполнена';
    const denied = e => [401, 403, 404].includes(Number(e?.status));
    const tell = (s, bad = false) => {
      if (live()) notify(s, bad);
    };
    const controls = f => f ? Array.from(f.querySelectorAll?.('input,select,textarea') || walk(f).filter(n => ['input', 'select', 'textarea'].includes(String(n.tagName).toLowerCase()))): [];
    function walk(f) {
      return [f, ...Array.from(f.children || []).flatMap(walk)];
    }
    function val(x) {
      return x.type === 'checkbox' ? String(!!x.checked): x.type === 'file' ? Array.from(x.files || []).map(f => f.name + ':' + f.size + ':' + f.lastModified).join('|'): String(x.value ?? '');
    }
    function isDirty() {
      return !!(live() && (dirtyHeld || watched && (controls(watched).length !== baseline.size || controls(watched).some(x => !baseline.has(x) || baseline.get(x) !== val(x)))));
    }
    function clearDirty() {
      watched = null;
      baseline = new Map();
      dirtyHeld = false;
      if (live()) registerDirty?.(null);
    }
    function checkDirty({clear = false} = {}) {
      if (!live()) return false;
      if (!isDirty()) return true;
      const confirm = typeof window.confirm === 'function' ? window.confirm.bind(window): globalThis.confirm;
      if (!confirm || !confirm('Есть несохранённый ввод. Уйти без сохранения?')) return false;
      if (clear) clearDirty();
      return true;
    }
    checkDirty.isDirty = isDirty;
    function watch(f) {
      watched = f;
      baseline = new Map(controls(f).map(x => [x, val(x)]));
      dirtyHeld = false;
      registerDirty?.(checkDirty);
    }
    function syncControls() {
      if (!watched) return;
      const now = controls(watched);
      for (const x of baseline.keys()) if (!now.includes(x)) baseline.delete(x);
      for (const x of now) if (!baseline.has(x)) baseline.set(x, val(x));
    }
    function leave(fn) {
      if (checkDirty({clear: true})) return fn();
    }
    function show(...xs) {
      clearDirty();
      revision++;
      root.replaceChildren(...xs);
    }
    function loading(s = 'Загрузка…') {
      show(msg(s));
    }
    const go = (target, id, initialFilter) => leave(() => {
      if (typeof navigate === 'function' && live()) return navigate(target, validId(id) ? id: undefined, undefined, initialFilter);
    });
    const path = (kind, id) => '/api/' + kind + (validId(id) ? '/' + encodeURIComponent(id): '');
    const listPath = (kind, params = {}) => path(kind) + '?' + Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '' && v !== 'all').map(([k, v]) => encodeURIComponent(k) + '=' + encodeURIComponent(v)).join('&');
    function current(kind, id, title) {
      if (kind === section) onNavigate?.(id ?? null, title ?? undefined);
    }
    function failure(e, again) {
      show(heading('Раздел недоступен'), msg(err(e), true), btn('Повторить', again));
    }
    async function list(kind = section) {
      if (kind === section) Object.assign(stored, {search, status, direction, filter, serviceFilter});
      loading();
      const revisionAt = revision;
      try {
        const d = await api(listPath(kind, {
          q: search,
          status,
          direction: kind === 'documents6' ? direction: '',
          service: kind === 'documents6' ? serviceFilter: '',
          filter
        }), 'GET');
        if (revisionAt !== revision || !live()) return;
        const title = heading(names[kind]), tools = h('div', null, 'w6-toolbar'), f = h('form', null, 'w6-list-filter'), q = h('input');
        q.type = 'search';
        q.name = 'q';
        q.value = search;
        q.placeholder = 'Поиск по доступным сведениям';
        q.setAttribute('aria-label', 'Поиск ' + names[kind].toLowerCase());
        const statusOptions = kind === 'documents6' ? docStates: taskStates;
        const s = choice('status', [['', 'Все этапы'], ...statusOptions.map(x => [x, display(x)])], status),
          fl = choice(
            'filter',
            [
              ['', 'Все доступные'],
              ['mine', 'Мои'],
              ['action', 'Требует действия'],
              ['due-soon', 'Срок в течение 3 дней'],
              ['overdue', 'Просрочено'],
              ...(kind === 'tasks6' ? [['active', 'Открытые']]: [])
            ],
            filter
          ),
          dir = choice('direction', [['', 'Все направления'], ['incoming', 'Входящие'], ['outgoing', 'Исходящие'], ['internal', 'Внутренние']], direction);
        add(f, q, label('Состояние', s), label('Выборка', fl));
        const service = choice('service_filter', [['', 'Все службы'], ['apu', 'АПУ'], ['kau', 'КАУ'], ['uit', 'УИТ']], serviceFilter);
        if (kind === 'documents6' && roleId !== 'uit') {
          f.append(label('Направление', dir));
          if (roleId !== 'member') f.append(label('Служба', service));
        }
        f.append(submit('Найти'));
        f.append(btn('Сбросить', () => {
          search = status = direction = filter = serviceFilter = '';
          list(kind);
        }));
        f.addEventListener('submit', e => {
          e.preventDefault();
          search = q.value.trim();
          status = s.value;
          filter = fl.value;
          direction = dir.value;
          serviceFilter = service.value;
          list(kind);
        });
        tools.append(f);
        if (d.can_create === true && !(kind === 'tasks6' && roleId === 'member')) tools.append(btn(kind === 'documents6' ? 'Создать документ': 'Выдать поручение', () => kind === 'documents6' ? createDocument(): createTask(), 'primary'));
        const T = window.RegistryTable,
          items = Array.isArray(d.items) ? d.items: [],
          labelText = r => kind === 'documents6' ? (roleId === 'uit' ? 'Документ №' + r.id: r.title || 'Документ №' + r.id): (roleId === 'uit' && r.technical !== true ? 'Поручение №' + r.id: r.description || r.title || 'Поручение №' + r.id),
          source = r => kind === 'tasks6' && roleId === 'uit' && r.technical !== true ? {doc_id: r.doc_id, state: r.state, deadline: r.deadline}: r,
          keys = kind === 'documents6' ? (roleId === 'uit' ? ['id', 'service', 'state', 'deadline']: ['number', 'kind', 'service', 'state', 'deadline']): ['doc_id', 'state', 'deadline', 'executor'];
        const records = T.table(
          items,
          [{label: kind === 'documents6' ? 'Тема': 'Поручение', value: labelText}, ...T.columns(items, keys, labels, source, display)],
          {name: names[kind], open: r => open(kind, r.id), total: d.total, format: display, view: kind === section ? listTableView: undefined, selection: [search, status, direction, serviceFilter, filter]}
        );
        records.className += ' w6-list';
        show(title, tools, msg('Доступные записи: ' + (typeof d.total === 'number' ? d.total: items.length)), records);
        current(kind, null);
        title.focus();
      } catch (e) {
        if (revisionAt === revision && live()) failure(e, () => list(kind));
      }
    }
    async function open(kind, id, tab = 'Общие сведения') {
      if (!validId(Number(id))) return;
      loading();
      const rev = revision;
      try {
        const d = await api(path(kind, Number(id)), 'GET');
        if (rev !== revision || !live()) return;
        kind === 'documents6' ? documentDetail(d, tab): taskDetail(d, tab);
      } catch (e) {
        if (rev === revision && live()) {
          show(heading('Карточка недоступна'), msg(err(e), true), btn('К списку', () => list(kind)));
        }
      }
    }
    function back(kind) {
      return leave(() => kind === section ? list(kind): go(kind));
    }
    function timeline(d, p) {
      const flow = [
        'new',
        'registered',
        'assigned',
        'received',
        'draft',
        'review',
        'reviewed',
        'approved',
        ...(d.kind === 'outgoing' || d.queue || d.participants?.recipient ? ['queued', 'transmitted', 'delivered']: []),
        ...(d.regulated ? ['execution_review']: []),
        'executed',
        'archived'
      ];
      const bar = h('ol', null, 'w6-timeline');
      for (const s of flow) {
        const item = h('li', display(s), s === d.state || s === 'draft' && d.state === 'returned' ? 'w6-stage current': 'w6-stage');
        if (s === d.state || s === 'draft' && d.state === 'returned') item.setAttribute('aria-current', 'step');
        bar.append(item);
      }
      p.append(bar);
      if (d.state === 'returned') p.append(msg('Документ возвращён в подготовку. Замечания и прежние сроки сохранены в доступной истории.'));
      const next = Object.keys(actionLabels).filter(x => allowed(d, x) && [
        'register',
        'resolve',
        'receive',
        'revise',
        'submit',
        'review',
        'approve',
        'return',
        'queue',
        'simulate',
        'execute',
        'confirm_execution',
        'return_execution',
        'archive',
        'amend',
        'hold',
        'release_hold'
      ].includes(x));
      if (next.length) p.append(msg('Доступные действия: ' + next.map(x => actionLabels[x]).join(', ')));
    }
    function documentDetail(d, initial) {
      const title = heading(roleId === 'uit' ? 'Документ №' + d.id: d.title || 'Документ №' + d.id), bar = h('div', null, 'w6-toolbar');
      bar.append(btn('К списку', () => back('documents6')));
      const actions = [
        'register',
        'resolve',
        'receive',
        'revise',
        'submit',
        'review',
        'approve',
        'return',
        'queue',
        'simulate',
        'execute',
        'confirm_execution',
        'return_execution',
        'archive',
        'amend',
        'hold',
        'release_hold'
      ];
      for (const a of actions) {
        if (!allowed(d, a) || roleId === 'uit' && a !== 'register' || roleId === 'member' && !['revise'].includes(a)) continue;
        if (a === 'simulate') {
          let step = d.state === 'transmitted' || d.queue?.state === 'transmitted' ? 'deliver': 'transmit';
          bar.append(btn(step === 'transmit' ? 'Передать имитатору': 'Учебно доставить', () => docAction(d, a, {step}), 'primary'));
        } else bar.append(btn(actionLabels[a], () => docAction(d, a), ['register', 'receive', 'approve', 'submit'].includes(a) ? 'primary': a === 'archive' ? 'secondary registry-danger': 'secondary'));
      }
      if (roleId !== 'uit' && (allowed(d, 'upload') || allowed(d, 'files') || allowed(d, 'attach'))) bar.append(btn('Прикрепить файл', () => fileForm(d)));
      if (roleId !== 'uit' && allowed(d, 'export')) bar.append(btn('Экспорт ZIP', () => download('documents6', d.id, 'export', 'Дело-' + d.id + '.zip')));
      const meta = info(d, roleId === 'uit' ? ['id', 'service', 'state', 'version', 'deadline']: ['id', 'number', 'kind', 'template', 'service', 'state', 'version', 'content_version', 'deadline', 'registered_at']);
      const body = h('div', null, 'w6-card-sections'),
        sections = [['Общие сведения', p => {
          if (roleId === 'uit') {
            p.append(msg(d.technical === true ? 'Учебный технический контур. Деловые сведения не используются.': 'Только разрешённые технические сведения.'));
            return;
          }
          if (own(d, 'body')) p.append(h('h3', 'Текст документа'), h('div', display(d.body), 'w6-body'));
          p.append(info(d, roleId === 'member' ? ['sender', 'recipient']: ['sender', 'recipient', 'resolution', 'result', 'evidence', 'execution_proof', 'case_index', 'retain_until', 'hold', 'hold_reason']));
          if (roleId === 'member' && d.queue) p.append(h('h3', 'Доступный статус учебной доставки'), info(d.queue, ['state', 'created_at', 'transmitted_at', 'delivered_at']));
          if (Array.isArray(d.links) && d.links.length) {
            p.append(h('h3', 'Связанные карточки'));
            for (const l of d.links) {
              const target = sectionFor(l.registry);
              const text = l.title || ((l.registry === 1 ? 'Организация': l.registry === 4 ? 'Договор': 'Объект') + ' №' + l.entry_id);
              if (target && validId(l.entry_id)) p.append(btn(text, () => go(target, l.entry_id), 'linkbutton'));
            }
          }
        }]];
      if (roleId !== 'member' && roleId !== 'uit') sections.push(['Маршрут', p => {
        timeline(d, p);
        if (d.participants && typeof d.participants === 'object') {
          p.append(h('h3', 'Участники'), info(d.participants, ['creator', 'registrar', 'executor', 'coexecutors', 'reviewers', 'approver', 'controller', 'sender', 'recipient']));
          if (d.state === 'review' && Number.isInteger(d.review_index) && d.participants.reviewers?.[d.review_index]) p.append(msg('Текущий согласующий: ' + display(d.participants.reviewers[d.review_index])));
        }
        if (d.queue) {
          p.append(h('h3', 'Учебная очередь (без внешней отправки)'), info(d.queue, ['state', 'recipient', 'created_at', 'transmitted_at', 'delivered_at']));
        }
      }]);
      if (Array.isArray(d.versions) && roleId !== 'uit') sections.push(['Версии', p => {
        if (!d.versions.length) p.append(msg('Нет доступных редакций'));
        for (const v of d.versions) {
          const card = h('article', null, 'w6-record');
          card.append(h('h3', 'Версия документа ' + v.version), info(v, ['title', 'state', 'actor', 'stamp', 'sha256', 'approved_at', 'approved_by', 'proof_sha256']));
          if (own(v, 'body')) card.append(h('div', display(v.body), 'w6-body'));
          p.append(card);
        }
      }]);
      if (Array.isArray(d.attachments) && roleId !== 'uit') sections.push(['Приложения', p => {
        if (!d.attachments.length) p.append(msg('Нет доступных приложений'));
        for (const f of d.attachments) {
          const card = h('article', null, 'w6-record');
          card.append(
            h('h3', f.name),
            info(f, ['content_version', 'mime', 'size', 'sha256', 'visibility', 'actor', 'stamp']),
            btn('Скачать ' + f.name, () => download('documents6', d.id, 'files/' + encodeURIComponent(f.id), f.name))
          );
          p.append(card);
        }
      }]);
      if (roleId !== 'member') sections.push(['Поручения', async(p, active) => {
        p.append(msg('Загрузка связанных поручений…'));
        try {
          const t = await api(listPath('tasks6', {doc: d.id}), 'GET');
          if (!active() || !live()) return;
          p.replaceChildren();
          if (!(t.items || []).length) p.append(msg('Нет доступных связанных поручений'));
          if (t.items?.length) {
            const T = window.RegistryTable, items = t.items;
            const source = x => roleId === 'uit' && x.technical !== true ? {state: x.state, deadline: x.deadline}: x;
            p.append(T.table(
              items,
              [{
                label: 'Поручение',
                value: x => roleId === 'uit' && x.technical !== true ? 'Поручение №' + x.id: x.description || x.title || 'Поручение №' + x.id
              }, ...T.columns(items, ['state', 'deadline', 'executor'], labels, source, display)],
              {name: 'Связанные поручения', open: x => go('tasks6', x.id), format: display}
            ));
          }
        } catch (e) {
          if (active() && live()) p.replaceChildren(msg(err(e), true));
        }
      }]);
      if (Array.isArray(d.history) && !['member', 'uit'].includes(roleId)) sections.push(['История', p => history(p, d.history)]);
      const activeTab = tabs(body, sections, initial);
      meta.className = 'w6-fields registry-meta';
      const returned = d.state === 'returned' && roleId !== 'member' && roleId !== 'uit' && Array.isArray(d.history) ? [...d.history].reverse().find(x => x.action === 'return'): null;
      show(
        title,
        bar,
        meta,
        ...(d.regulated ? [msg('Учебный проект: не юридический акт, протокол или распоряжение. Специализированные решения оформляются только в профильном процессе.')]: []),
        ...(returned?.reason ? [msg('Причина возврата: ' + returned.reason, true)]: []),
        body
      );
      current('documents6', d.id, d.title);
      title.focus();
      // Доступ на чтение документа не равен полномочию выдачи поручения.
      // Используем тот же серверный список кандидатов, что и форма, и отсеиваем
      // запоздалый ответ при переходе к другой карточке или завершении сеанса.
      if (roleId !== 'member' && validId(d.id)) {
        const cardRev = revision;
        const currentCard = () => live() && revision === cardRev && bar.isConnected;
        api('/api/tasks6/candidates?doc=' + encodeURIComponent(d.id), 'GET').then(result => {
          if (!currentCard() || result.can_create !== true) return;
          bar.append(btn('Выдать поручение', () => {
            if (currentCard()) return leave(() => createTask(d.id, activeTab()));
          }, 'primary'));
        }).catch(() => { /* Недоступное действие не показывается. */ });
      }
    }
    function history(p, rows) {
      if (!rows.length) p.append(msg('Нет доступных событий'));
      for (const x of rows) {
        let c = h('article', null, 'w6-record');
        c.append(h('h3', display(x.action ?? x.state ?? 'Событие')), info(x, ['version', 'actor', 'role', 'stamp', 'reason', 'from', 'to', 'state', 'result', 'evidence', 'deadline', 'details']));
        p.append(c);
      }
    }
    function taskDetail(d, initial) {
      const title = heading(roleId === 'uit' && d.technical !== true ? 'Поручение №' + d.id: d.description || d.title || 'Поручение №' + d.id),
        bar = h('div', null, 'w6-toolbar');
      bar.append(btn('К списку', () => back('tasks6')));
      for (const a of ['accept', 'start', 'report', 'return', 'close', 'transfer', 'accept_transfer', 'decline_transfer', 'cancel_transfer']) if (allowed(d, a) && roleId !== 'member') {
        bar.append(btn(
          a === 'return' ? 'Вернуть отчёт': actionLabels[a],
          () => taskAction(d, a),
          ['accept', 'start', 'report', 'close', 'accept_transfer'].includes(a) ? 'primary': ['decline_transfer', 'cancel_transfer'].includes(a) ? 'secondary registry-danger': 'secondary'
        ));
      }
      const content = h('div', null, 'w6-card-sections'),
        sections = [['Общие сведения', p => {
          if (roleId === 'uit' && d.technical !== true) p.append(msg('Только разрешённые технические сведения.')); else p.append(info(d, ['description', 'initiator', 'executor', 'coexecutors', 'controller', 'created', 'accepted_at', 'report', 'evidence', 'pending_transfer']));
          if (d.regulated) {
            p.append(msg('Учебное регламентируемое поручение: необходим утверждённый файл и независимая проверка контролёра.'));
            if (d.proof) p.append(info(d.proof, ['doc_id', 'content_version', 'file_id', 'name', 'sha256', 'proof_sha256']));
          }
          if (validId(d.doc_id)) p.append(btn('Открыть связанный документ', () => go('documents6', d.doc_id), 'linkbutton'));
          const next = ['accept', 'start', 'report', 'return', 'close', 'transfer', 'accept_transfer', 'decline_transfer', 'cancel_transfer'].filter(a => allowed(d, a));
          if (next.length) p.append(msg('Доступные действия: ' + next.map(a => a === 'return' ? 'Вернуть отчёт': actionLabels[a]).join(', ')));
        }]];
      if (Array.isArray(d.history) && (roleId !== 'uit' || d.technical === true)) sections.push(['История', p => history(p, d.history)]);
      tabs(content, sections, initial);
      const meta = info(d, ['id', 'doc_id', 'state', 'version', 'deadline']);
      meta.className = 'w6-fields registry-meta';
      show(title, bar, meta, content);
      current('tasks6', d.id, d.description || d.title);
      title.focus();
    }
    function newForm(title, help, withReason = true) {
      const f = h('form', null, 'w6-form'), grid = h('div', null, 'w6-grid'), feedback = h('div');
      feedback.setAttribute('aria-live', 'polite');
      const [reasonLabel, reason] = field('reason', 'Основание', 'textarea', withReason);
      return {title: heading(title), help, f, grid, feedback, reasonLabel, reason, withReason};
    }
    function finish(z, text, cancel) {
      const save = submit(text);
      z.f.append(z.grid);
      if (z.withReason) z.f.append(z.reasonLabel);
      add(z.f, z.feedback, add(h('div', null, 'w6-toolbar'), save, btn('Отмена', () => leave(cancel))));
      show(z.title, msg(z.help), z.f);
      watch(z.f);
      z.title.focus();
      return save;
    }
    function bind(z, save, handler, refresh, probe) {
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled) return;
        save.disabled = true;
        z.feedback.replaceChildren();
        const rev = revision;
        try {
          if (z.withReason && !String(z.reason.value).trim()) throw Error('Укажите основание.');
          await handler(() => rev === revision && live());
        } catch (ex) {
          if (rev !== revision || !live()) return;
          z.feedback.replaceChildren(msg(err(ex), true));
          if (denied(ex)) {
            let stillReadable = false;
            if ([403, 404].includes(Number(ex?.status)) && probe) try {
              await probe();
              stillReadable = true;
            } catch{}
            if (rev !== revision || !live()) return;
            if (!stillReadable) {
              clearDirty();
              show(
                heading('Операция недоступна'),
                msg('Доступ или полномочия изменились. Введённые данные не отправлены повторно.', true),
                btn('К списку', () => list(section === 'tasks6' ? 'tasks6': 'documents6'))
              );
            } else {
              dirtyHeld = true;
              registerDirty?.(checkDirty);
              if (refresh) z.feedback.append(btn('Открыть актуальную версию', () => leave(refresh)));
            }
          } else if (Number(ex?.status) === 409 && refresh) {
            dirtyHeld = true;
            registerDirty?.(checkDirty);
            z.feedback.append(btn('Открыть актуальную версию', () => leave(refresh)));
          }
        } finally {
          save.disabled = false;
        }
      });
    }
    function createTechnicalDocument() {
      const z = newForm(
        'Создать учебный технический документ',
        'Технический контур УИТ: только фиксированный шаблон, без произвольного делового текста, связанных бизнес-карточек или отправки.',
        false
      ),
        [dl, deadline] = field('deadline', 'Учебный срок', 'date');
      z.grid.append(h('p', 'Учебный технический документ'), msg('Технический контур; деловые сведения не используются.'), dl);
      const save = finish(z, 'Создать документ', () => list('documents6'));
      bind(
        z,
        save,
        async still => {
          const next = await api(
            '/api/documents6',
            'POST',
            {
              kind: 'internal',
              template: 'technical',
              service: 'uit',
              title: 'Учебный технический документ',
              body: 'Технический контур; деловые сведения не используются.',
              deadline: deadline.value || null,
              links: []
            }
          );
          if (still()) {
            clearDirty();
            documentDetail(next, 'Общие сведения');
            tell('Технический документ создан.');
          }
        }
      );
    }
    async function createDocument() {
      if (roleId === 'uit') return createTechnicalDocument();
      loading('Загрузка учебных шаблонов…');
      const rev = revision;
      try {
        const t = await api('/api/documents6/templates', 'GET');
        const regs = roleId === 'member' ? [[1, 'organizations']]: [[1, 'organizations'], [4, 'contracts'], [5, 'objects']];
        const links = await Promise.all(regs.map(async ([registry, target]) => {
          try {
            const r = await api('/api/' + target + '?q=', 'GET');
            return (r.items || []).filter(x => validId(x.id)).map(x => ({registry, entry_id: x.id, title: x.title || 'Карточка №' + x.id}));
          } catch{
            return [];
          }
        }));
        if (rev !== revision || !live()) return;
        const specialized = t.specialized || [];
        const templates = (t.items || []).filter(x => roleId !== 'member' || x.kind === 'incoming' && (x.id ?? x.code) === 'appeal'),
          z = newForm('Создать документ', 'Учебный шаблон определяет направление и поля. Никакой юридической формы, подписи или внешней отправки.', false),
          kind = choice('kind', roleId === 'member' ? [['incoming', 'Входящий']]: [['incoming', 'Входящий'], ['outgoing', 'Исходящий'], ['internal', 'Внутренний']], 'incoming'),
          template = choice('template', [], ''),
          service = choice('service', [], '');
        kind.required = template.required = service.required = true;
        const hints = h('div', null, 'w6-template-hints');
        const [tl, title] = field('title', 'Тема', 'text', true),
          [bl, body] = field('body', 'Текст документа', 'textarea', true),
          [dl, deadline] = field('deadline', 'Срок', 'date');
        function drawTemplates() {
          const available = templates.filter(x => x.kind === kind.value);
          const previous = template.value;
          template.replaceChildren();
          for (const x of available) {
            let o = h('option', x.title || display(x.id ?? x.code));
            o.value = String(x.id ?? x.code);
            template.append(o);
          }
          template.value = available.some(x => String(x.id ?? x.code) === previous) ? previous: String(available[0]?.id ?? available[0]?.code ?? '');
          drawService();
        }
        function drawService() {
          const t = templates.find(x => String(x.id ?? x.code) === template.value);
          const services = t?.services || ['apu', 'kau'];
          const prev = service.value;
          service.replaceChildren();
          for (const val of services) {
            let o = h('option', display(val));
            o.value = val;
            service.append(o);
          }
          service.value = services.includes(prev) ? prev: services.includes(roleId) ? roleId: (services[0] || '');
          hints.replaceChildren();
          if (Array.isArray(t?.fields) && t.fields.length) {
            hints.append(h('strong', 'Поля учебного шаблона'), h('p', t.fields.map(x => typeof x === 'string' ? (labels[x] || x): display(x)).join(', ')));
            if (t.regulated) {
              hints.append(msg('Учебный проект. Протокол Совета, акт КК/ДК, распоряжение Президента и справка главбуха оформляются только в профильном процессе.'));
              for (const item of Array.isArray(specialized) ? specialized: []) if (item.section === 'membership7') hints.append(btn('Открыть дела членства', () => go('membership7'), 'linkbutton'));
            }
          }
        }
        kind.addEventListener('change', drawTemplates);
        template.addEventListener('change', drawService);
        drawTemplates();
        const linkGroup = h('fieldset', null, 'w6-checks'), check = [];
        linkGroup.append(h('legend', 'Связанные карточки'));
        for (const l of links.flat()) {
          const x = h('input');
          x.type = 'checkbox';
          x.name = 'links';
          x.value = l.registry + ':' + l.entry_id;
          if (roleId === 'member' && links.flat().length === 1) x.checked = true;
          check.push([x, l]);
          linkGroup.append(add(h('label', l.title, 'w6-check'), x));
        }
        if (!check.length) linkGroup.append(msg('Нет доступных связанных карточек'));
        add(z.grid, label('Направление *', kind), label('Шаблон *', template), label('Профильная служба *', service), tl, dl, bl, hints, linkGroup);
        const save = finish(z, 'Создать документ', () => list('documents6'));
        bind(
          z,
          save,
          async still => {
            const selected = check.filter(([x]) => x.checked).map(([, l]) => ({registry: l.registry, entry_id: l.entry_id}));
            if (!title.value.trim() || !body.value.trim() || !template.value || !service.value) throw Error('Заполните обязательные поля документа.');
            if (roleId === 'member' && !selected.some(l => l.registry === 1)) throw Error('Выберите свою организацию.');
            const next = await api(
              '/api/documents6',
              'POST',
              {
                kind: kind.value,
                template: template.value,
                service: service.value,
                title: title.value.trim(),
                body: body.value,
                deadline: deadline.value || null,
                links: selected
              }
            );
            if (still()) {
              clearDirty();
              documentDetail(next, 'Общие сведения');
              tell('Документ создан.');
            }
          }
        );
      } catch (e) {
        if (rev === revision && live()) failure(e, () => list('documents6'));
      }
    }
    function proofPicker(d, z) {
      const options = Array.isArray(d.proof_options) ? d.proof_options: [],
        pick = choice('proof_file_id', [['', 'Выберите утверждённый файл'], ...options.map(x => [x.file_id, x.name + ' · версия ' + x.content_version])], '');
      pick.required = true;
      z.grid.append(label('Доказательство из утверждённой версии *', pick), msg(options.length ? 'Выберите существующий файл текущей утверждённой версии.': 'Нет доступного утверждённого файла. Подготовьте новый проект и проверьте его.'));
      return {
        options,
        pick,
        value: () => {
          const v = options.find(x => String(x.file_id) === String(pick.value));
          if (!v) throw Error('Выберите проверяемое доказательство.');
          return {doc_id: v.doc_id, content_version: v.content_version, file_id: v.file_id};
        }
      };
    }
    function docAction(d, action, extra = {}) {
      if (!allowed(d, action)) return;
      const text = action === 'simulate' ? (extra.step === 'transmit' ? 'Передать имитатору': 'Учебно доставить'): actionLabels[action],
        z = newForm(text, 'Ручная операция учебного маршрута. Укажите основание; подтверждение не является юридически значимой подписью.');
      const fields = {};
      const fieldTo = (k, title, type = 'text', required = true, value = '') => {
        const [l, x] = field(k, title, type, required, value);
        fields[k] = x;
        z.grid.append(l);
      };
      if (action === 'revise' || action === 'amend') {
        fieldTo('title', 'Тема', 'text', true, d.title || '');
        fieldTo('body', 'Текст редакции', 'textarea', true, d.body ?? '');
      }
      let evidencePicker = null;
      if (action === 'execute') {
        fieldTo('result', 'Результат исполнения', 'textarea');
        if (d.regulated) evidencePicker = proofPicker(d, z); else fieldTo('evidence', 'Доказательство исполнения', 'textarea');
      }
      if (['confirm_execution', 'return_execution'].includes(action) && d.execution_proof) {
        z.grid.append(info(d.execution_proof, ['doc_id', 'content_version', 'file_id', 'name', 'sha256', 'proof_sha256']), btn('Скачать проверяемый файл', () => download('documents6', d.id, 'files/' + d.execution_proof.file_id, d.execution_proof.name), 'linkbutton'));
      }
      if (action === 'archive') {
        fieldTo('case_index', 'Учебный индекс дела');
        fieldTo('retain_until', 'Учебный срок хранения', 'date');
      }
      if (action === 'queue' || action === 'simulate') z.grid.append(msg('Только локальная имитация отправки. Реальные письма не отправляются.'));
      if (action === 'resolve') {
        fieldTo('deadline', 'Срок', 'date', true, d.deadline || '');
        fieldTo('resolution', 'Резолюция', 'textarea');
      }
      let candidatePayload = () => ({});
      const save = finish(z, action === 'revise' || action === 'amend' ? 'Сохранить редакцию': text, () => documentDetail(d, 'Общие сведения'));
      if (action === 'resolve') {
        save.disabled = true;
        const v = revision;
        const candidateNote = msg('Загрузка доступных участников…');
        z.grid.append(candidateNote);
        api(path('documents6', d.id) + '/candidates', 'GET').then(c => {
          if (v !== revision || !live()) return;
          candidateNote.textContent = 'Выберите доступных участников маршрута.';
          const items = (c.items || []).filter(x => x.role !== 'member' && x.role !== 'uit');
          const recipients = c.recipients || c.items || [];
          const [le, ex] = actorSelect('executor', 'Исполнитель', items, true, d.participants?.executor),
            [lc, ct] = actorSelect('controller', 'Контролёр', d.regulated ? items.filter(x => x.can_regulated_review === true): items, true, d.participants?.controller),
            [la, ap] = actorSelect('approver', 'Учебный утверждающий', items.filter(x => x.can_approve === true), true, d.participants?.approver),
            [lr, rec] = actorSelect('recipient', 'Адресат (при необходимости)', recipients, false, d.participants?.recipient);
          const [co, coValue] = actorChecks('Соисполнители', 'coexecutors', items), ordered = h('fieldset', null, 'w6-checks'), reviewers = [];
          ordered.append(h('legend', 'Согласование по порядку'));
          function addReviewer() {
            const i = reviewers.length + 1, [l, s] = actorSelect('reviewer_' + i, 'Согласующий ' + i, items, true);
            reviewers.push(s);
            ordered.append(l);
          }
          addReviewer();
          ordered.append(btn('Добавить согласующего', () => addReviewer()));
          add(z.grid, le, lc, la, lr, co, ordered);
          candidatePayload = () => {
            const out = {
              executor: actorValue(items, ex.value),
              controller: actorValue(items, ct.value),
              approver: actorValue(items, ap.value),
              coexecutors: coValue(),
              reviewers: reviewers.map(s => actorValue(items, s.value)).filter(Boolean)
            };
            if (!out.executor || !out.controller || !out.approver || out.reviewers.length !== reviewers.length) throw Error('Назначьте всех обязательных участников маршрута.');
            const recipient = actorValue(recipients, rec.value);
            if (recipient) out.recipient = recipient;
            return out;
          };
          save.disabled = false;
          syncControls();
        }).catch (e => {
          if (v === revision) z.feedback.append(msg(err(e), true));
        });
      }
      bind(
        z,
        save,
        async still => {
          let vals = {};
          for (const [k, x] of Object.entries(fields)) {
            if (x.required && !String(x.value).trim()) throw Error('Заполните поле «' + labels[k] + '».');
            vals[k] = x.value;
          }
          const next = await api(
            path('documents6', d.id) + '/action',
            'POST',
            {
              action,
              version: d.version,
              reason: z.reason.value.trim(),
              ...vals,
              ...(evidencePicker ? {proof: evidencePicker.value()}: {}),
              ...candidatePayload(),
              ...extra
            }
          );
          if (still()) {
            clearDirty();
            documentDetail(next, ['revise', 'amend'].includes(action) ? 'Версии': ['hold', 'release_hold'].includes(action) ? 'Общие сведения': 'Общие сведения');
            tell('Операция зарегистрирована.');
          }
        },
        () => open('documents6', d.id),
        () => api(path('documents6', d.id), 'GET')
      );
    }
    function fileForm(d) {
      const z = newForm('Прикрепить учебный файл', 'TXT, PDF, PNG, JPEG, DOCX, XLSX, PPTX до 512 КБ. Макроформаты и исполняемые файлы запрещены. Скачивание отдельным вложением, без исполнения.'),
        f = h('input');
      f.type = 'file';
      f.name = 'file';
      f.required = true;
      f.accept = '.txt,.pdf,.png,.jpg,.jpeg,.docx,.xlsx,.pptx';
      const vis = choice('visibility', roleId === 'member' ? [['member', 'Разрешён члену']]: [['internal', 'Внутренний'], ['member', 'Разрешён члену']], roleId === 'member' ? 'member': 'internal');
      add(z.grid, label('Файл *', f), label('Доступ', vis));
      const save = finish(z, 'Прикрепить', () => documentDetail(d, 'Приложения'));
      bind(
        z,
        save,
        async still => {
          const file = f.files?.[0],
            ext = file?.name.split('.').at( -1).toLowerCase(),
            mime = {
              txt: 'text/plain',
              pdf: 'application/pdf',
              png: 'image/png',
              jpg: 'image/jpeg',
              jpeg: 'image/jpeg',
              docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
              xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
              pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
            }[ext];
          if (!file || !mime || file.size < 1 || file.size > 512 * 1024) throw Error('Допустим указанный тип непустого учебного файла до 512 КБ.');
          const bytes = new Uint8Array(await file.arrayBuffer());
          let binary = '';
          for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
          const next = await api(path('documents6', d.id) + '/files', 'POST', {
            version: d.version,
            name: file.name,
            mime,
            content_b64: btoa(binary),
            reason: z.reason.value.trim(),
            visibility: vis.value
          });
          if (still()) {
            clearDirty();
            documentDetail(next, 'Приложения');
            tell('Файл прикреплён.');
          }
        },
        () => open('documents6', d.id, 'Приложения'),
        () => api(path('documents6', d.id), 'GET')
      );
    }
    async function download(kind, id, suffix, name) {
      try {
        const response = await fetch(path(kind, id) + '/' + suffix, {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!response.ok) throw Object.assign(Error('Вложение недоступно.'), {status: response.status});
        const blob = await response.blob();
        if (!live()) return;
        const url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = String(name || 'учебный-файл').split(/[\\/]/).at( -1);
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (e) {
        tell(err(e), true);
        if (denied(e) && live()) await open(kind, id, 'Приложения');
      }
    }
    async function createTask(preselected, returnTab = 'Поручения') {
      if (roleId === 'member') return;
      loading('Загрузка доступных документов…');
      const rv = revision;
      try {
        const docs = validId(preselected) ? {items: [{id: preselected, title: 'Документ №' + preselected}]}: await api(listPath('documents6'), 'GET');
        if (rv !== revision || !live()) return;
        const z = newForm('Выдать поручение', 'Поручение связано с документом. Выберите действующего исполнителя и контролёра; это не выдаёт новые права доступа.');
        const doc = choice('doc_id', [['', 'Выберите документ'], ...(docs.items || []).map(x => [x.id, x.title || 'Документ №' + x.id])], preselected || '');
        doc.required = true;
        const fixedDoc = validId(preselected);
        if (fixedDoc) doc.disabled = true;
        const selectedDoc = () => fixedDoc ? preselected : Number(doc.value);
        const [dl, deadline] = field('deadline', 'Срок', 'date', true),
          [xl, description] = field('description', 'Содержание поручения', 'textarea', true),
          people = h('div', null, 'w6-grid');
        add(z.grid, label('Документ *', doc), dl, xl, people);
        const save = finish(z, 'Выдать поручение', () => fixedDoc ? open('documents6', preselected, returnTab): list('tasks6'));
        let options = [], executor = null, controller = null, coValue = () => [], candidateRev = 0;
        async function loadPeople() {
          const id = selectedDoc(), rv = revision, seq = ++candidateRev;
          save.disabled = true;
          people.replaceChildren(msg('Выберите документ для назначения участников.'));
          if (!validId(id)) return;
          try {
            const result = await api('/api/tasks6/candidates?doc=' + id, 'GET');
            if (rv !== revision || seq !== candidateRev || !live()) return;
            options = (result.items || []).filter(a => a.role !== 'member');
            people.replaceChildren();
            if (result.can_create !== true) {
              people.append(msg('Выдача поручения по этому документу недоступна.', true));
              return;
            }
            let [le, ex] = actorSelect('executor', 'Ответственный исполнитель', options),
              [lc, ct] = actorSelect('controller', 'Контролёр', result.regulated ? options.filter(x => x.can_regulated_review === true): options),
              [cg, values] = actorChecks('Соисполнители', 'coexecutors', options);
            executor = ex;
            controller = ct;
            coValue = values;
            add(people, le, lc, cg);
            save.disabled = false;
          } catch (e) {
            if (rv === revision && seq === candidateRev) people.replaceChildren(msg(err(e), true));
          }
        }
        doc.addEventListener('change', async() => {
          await loadPeople();
          syncControls();
        });
        bind(
          z,
          save,
          async still => {
            const exec = actorValue(options, executor?.value), ctrl = actorValue(options, controller?.value);
            if (!exec || !ctrl || !deadline.value || !description.value.trim()) throw Error('Укажите исполнителя, контролёра, срок и содержание.');
            const co = coValue();
            if (exec.login === ctrl.login || exec.login === login || co.some(x => x.login === exec.login || x.login === ctrl.login || x.login === login) || new Set(co.map(x => x.login)).size !== co.length) throw Error('Исполнитель, контролёр и соисполнители должны соответствовать правилу независимости.');
            const next = await api(
              '/api/tasks6',
              'POST',
              {
                doc_id: selectedDoc(),
                executor: exec,
                coexecutors: co,
                controller: ctrl,
                deadline: deadline.value,
                description: description.value.trim(),
                reason: z.reason.value.trim()
              }
            );
            if (still()) {
              clearDirty();
              if (section === 'tasks6') taskDetail(next, 'Общие сведения'); else go('tasks6', next.id);
              tell('Поручение выдано.');
            }
          }
        );
        await loadPeople();
        if (live() && revision !== rv) syncControls();
      } catch (e) {
        if (rv === revision && live()) failure(e, () => list('tasks6'));
      }
    }
    function taskAction(d, action) {
      if (!allowed(d, action)) return;
      const text = action === 'return' ? 'Вернуть отчёт': actionLabels[action],
        z = newForm(text, 'Основание фиксируется в истории. Срок и данные прежнего исполнителя не перезаписываются автоматически.');
      let report = null, evidence = null, to = null, options = [], evidencePicker = null;
      if (action === 'report') {
        const [r, x] = field('report', 'Отчёт', 'textarea', true);
        report = x;
        z.grid.append(r);
        if (d.regulated) evidencePicker = proofPicker(d, z); else {
          const [e, y] = field('evidence', 'Доказательство', 'textarea', true);
          evidence = y;
          z.grid.append(e);
        }
      }
      if (action === 'close' && d.regulated && d.proof) {
        z.grid.append(info(d.proof, ['doc_id', 'content_version', 'file_id', 'name', 'sha256', 'proof_sha256']), btn('Скачать проверяемый файл', () => download('documents6', d.doc_id, 'files/' + d.proof.file_id, d.proof.name), 'linkbutton'));
      }
      if (action === 'transfer') z.grid.append(msg('Передача действует после подтверждения новым исполнителем; прежний срок сохраняется.'));
      const save = finish(z, text, () => taskDetail(d, 'Общие сведения'));
      if (action === 'transfer') {
        save.disabled = true;
        const rev = revision;
        api('/api/tasks6/candidates?doc=' + encodeURIComponent(d.doc_id), 'GET').then(result => {
          if (rev !== revision || !live()) return;
          const forbidden = new Set([d.initiator, d.executor, d.controller, ...(d.coexecutors || [])].filter(Boolean).map(x => x.login));
          options = (result.items || []).filter(x => !forbidden.has(x.login));
          const [l, x] = actorSelect('to', 'Новый исполнитель', options);
          to = x;
          z.grid.append(l);
          save.disabled = !options.length;
          watch(z.f);
        }).catch (e => {
          if (rev === revision) z.feedback.append(msg(err(e), true));
        });
      }
      bind(
        z,
        save,
        async still => {
          const extra = {};
          if (action === 'report') {
            if (!report.value.trim()) throw Error('Укажите результат отчёта.');
            extra.report = report.value.trim();
            if (evidencePicker) extra.proof = evidencePicker.value(); else {
              if (!evidence.value.trim()) throw Error('Укажите доказательство.');
              extra.evidence = evidence.value.trim();
            }
          }
          if (action === 'transfer') {
            extra.to = actorValue(options, to?.value);
            if (!extra.to) throw Error('Выберите доступного исполнителя.');
          }
          const next = await api(path('tasks6', d.id) + '/action', 'POST', {action, version: d.version, reason: z.reason.value.trim(), ...extra});
          if (still()) {
            clearDirty();
            if (next.left_scope) {
              await list('tasks6');
              tell('Передача отклонена. Поручение больше не входит в вашу область.');
              return;
            }
            taskDetail(next, 'Общие сведения');
            tell('Операция зарегистрирована.');
          }
        },
        () => open('tasks6', d.id),
        () => api(path('tasks6', d.id), 'GET')
      );
    }
    async function notifications() {
      loading();
      const rv = revision;
      try {
        const d = await api('/api/notifications6', 'GET');
        if (rv !== revision || !live()) return;
        const title = heading('Уведомления'), bar = h('div', null, 'w6-toolbar'), unread = typeof d.unread === 'number' ? d.unread: null;
        const choiceFilter = choice('notification_filter', [['all', 'Все доступные'], ['unread', 'Непрочитанные']], filter === 'unread' ? 'unread': 'all');
        bar.append(msg('Непрочитанные: ' + (unread ?? 'Нет данных')), label('Выборка', choiceFilter), btn('Обновить', notifications));
        const cards = h('div', null, 'w6-list');
        const all = Array.isArray(d.items) ? d.items: [];
        function draw() {
          filter = choiceFilter.value === 'unread' ? 'unread': 'all';
          stored.filter = filter;
          cards.replaceChildren();
          const visible = all.filter(r => filter !== 'unread' || r.read === false);
          const T = window.RegistryTable;
          const actions = r => {
            const cell = h('div', null, 'registry-row-actions');
            if (validId(r.doc_id)) cell.append(btn('Открыть документ', () => go('documents6', r.doc_id), 'linkbutton'));
            if (validId(r.task_id) && roleId !== 'member') cell.append(btn('Открыть поручение', () => go('tasks6', r.task_id), 'linkbutton'));
            if (!r.read) {
              let b = btn('Отметить прочитанным', async() => {
                if (b.disabled) return;
                b.disabled = true;
                const before = revision;
                try {
                  await api('/api/notifications6/' + encodeURIComponent(r.id) + '/read', 'POST', {});
                  if (before === revision && live()) await notifications();
                } catch (e) {
                  if (before === revision) {
                    tell(err(e), true);
                    b.disabled = false;
                  }
                }
              });
              cell.append(b);
            }
            return cell;
          };
          cards.append(T.table(
            visible,
            [
              {label: 'Сообщение', value: r => r.message || display(r.event)},
              {label: 'Состояние', value: r => r.read ? 'Прочитано': 'Не прочитано', status: true},
              ...T.columns(visible, ['created', 'read_at'], labels, x => x, display),
              {label: 'Действия', render: actions, sort: false}
            ],
            {
              name: 'Уведомления',
              format: display,
              empty: filter === 'unread' ? 'Нет доступных непрочитанных уведомлений': 'Нет доступных уведомлений'
            }
          ));
        }
        choiceFilter.addEventListener('change', draw);
        draw();
        show(title, bar, cards);
        current('notifications6', null);
        if (typeof onNotificationsChanged === 'function') onNotificationsChanged(unread);
        title.focus();
      } catch (e) {
        if (rv === revision && live()) failure(e, notifications);
      }
    }
    async function employeeInbox() {
      loading();
      const rv = revision;
      try {
        const data = await api('/api/workspace5/actions', 'GET');
        if (rv !== revision || !live()) return;
        const title = heading('Мои действия'), cards = h('div', null, 'w6-list');
        const categories = actionCategories;
        const items = data.items || [], picker = h('select');
        picker.setAttribute('aria-label', 'Срок действия');
        const option = (k,v) => {const node = h('option',v);node.value=k;return node;};
        picker.append(option('all','Все сроки'));
        for (const [k,v] of Object.entries(categories)) picker.append(option(k,v));
        picker.value = actionCategory;
        const count = h('span', null, 'muted'), bar = h('div', null, 'w6-toolbar');
        add(bar, picker, count, btn('Обновить', employeeInbox));
        const T = window.RegistryTable;
        function draw() {
          actionCategory = deadlineCategory(picker.value);
          if (listTableView) listTableView.deadlineCategory = actionCategory;
          const selected = actionCategory === 'all' ? items: items.filter(r => r.category === actionCategory);
          count.textContent = 'Действий: ' + selected.length;
          cards.replaceChildren(T.table(selected, [
            {label: 'Карточка', value: x => x.title || 'Карточка №' + x.id},
            {label: 'Раздел', value: x => x.section_title},
            {label: 'Что сделать', value: x => x.reason},
            {label: 'Срок', value: x => x.deadline || 'Не установлен'},
            {label: 'Приоритет', value: x => categories[x.category] || 'Без срока'}
          ], {name: 'Мои действия', open: x => go(x.section, x.id, x.initial_filter || undefined),
            format: display, empty: 'Нет доступных действий с выбранным сроком',
            view: listTableView, selection: [actionCategory]}));
        }
        picker.addEventListener('change', draw);
        draw();
        show(title, h('p', 'Только действия текущей роли. Неизвестный срок не считается просрочкой.', 'muted'), bar, cards);
        current('action6', null);title.focus();
      } catch (e) {
        if (rv === revision && live()) failure(e, employeeInbox);
      }
    }
    async function inbox() {
      if (part13) return employeeInbox();
      loading();
      const rv = revision;
      const calls = [api(listPath('documents6', {filter: 'action'}), 'GET')];
      if (roleId !== 'member') calls.push(api(listPath('tasks6', {filter: 'action'}), 'GET'));
      const results = await Promise.allSettled(calls);
      if (rv !== revision || !live()) return;
      const title = heading('Требует моего действия'), cards = h('div', null, 'w6-list'), items = [];
      for (let i = 0; i < results.length; i++) {
        const r = results[i], kind = i === 0 ? 'documents6': 'tasks6';
        if (r.status === 'fulfilled') for (const v of r.value.items || []) items.push({...v, section: kind}); else cards.append(msg('Не удалось получить ' + names[kind].toLowerCase(), true));
      }
      items.sort((a, b) => {
        if (!a.deadline && !b.deadline) return 0;
        if (!a.deadline) return 1;
        if (!b.deadline) return -1;
        return String(a.deadline).localeCompare(String(b.deadline));
      });
      const T = window.RegistryTable;
      cards.append(T.table(
        items,
        [
          {
            label: 'Карточка',
            value: x => roleId === 'uit' && x.technical !== true ? 'Карточка №' + x.id: x.title || x.description || 'Карточка №' + x.id
          },
          {label: 'Раздел', value: x => names[x.section] || 'Запись'},
          ...T.columns(items, ['state', 'deadline'], labels, x => x, display)
        ],
        {
          name: 'Требует моего действия',
          open: x => go(x.section, x.id),
          format: display,
          empty: 'Нет доступных действий в текущей роли'
        }
      ));
      show(title, h('p', 'Порядок по установленному сроку. Ожидание согласования не означает просрочку.', 'muted'), btn('Обновить', inbox), cards);
      current('action6', null);
      title.focus();
    }
    if (section === 'notifications6') await notifications(); else if (section === 'action6') await inbox(); else if (validId(Number(initialId))) await open(section, Number(initialId)); else await list(section);
  }
  window.Workspace6 = Object.freeze({render});
})();
