/* Часть 4: назначения и доступы. Интерфейс показывает только проекции и возможности, полученные от сервера. */
(function() {
  'use strict';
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
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const labels = {
    id: 'Номер',
    login: 'Логин',
    name: 'ФИО / учебное имя',
    role: 'Рабочая роль',
    roles: 'Роли',
    department: 'Подразделение',
    position: 'Функция / должность',
    active: 'Активен',
    scope_kind: 'Область',
    scope_id: 'Технический ID',
    start: 'Начало',
    end: 'Окончание',
    approve: 'Локальное согласование записи (не подпись)',
    state: 'Состояние',
    status: 'Состояние',
    reason: 'Основание',
    issuer: 'Оформил',
    actor: 'Автор',
    reviewer: 'Рассмотрел',
    review_reason: 'Основание решения',
    review_stamp: 'Дата решения',
    applier: 'Применил',
    applied_at: 'Дата оформления',
    stamp: 'Дата',
    created: 'Создано',
    action: 'Операция',
    result: 'Результат',
    reg: 'Реестр',
    entry_id: 'Карточка №',
    owner: 'Ответственный',
    due: 'Срок',
    title: 'Учебное поручение',
    from: 'Прежний ответственный',
    to: 'Новый ответственный',
    task_ids: 'Поручения №',
    operations: 'Разрешённые операции',
    fields: 'Разрешённые поля',
    expires_at: 'Окончание',
    expiry: 'Окончание',
    message: 'Уведомление',
    assignment_id: 'Назначение №',
    days_left: 'Дней осталось',
    apply_actor: 'Оформил',
    source_id: 'Исходное назначение',
    parent_id: 'Исходное назначение',
    registries: 'Разрешённые реестры',
    overlapping_appointment_ids: 'Пересекающиеся назначения',
    substitute_of: 'Исходное назначение',
    recipient: 'Получатель',
    accept_reason: 'Основание приёма',
    accepted_at: 'Дата приёма',
    requester: 'Автор запроса',
    target: 'Целевой идентификатор',
    procedure: 'Процедура',
    basis: 'Основание учебной компетенции',
    matrix_version: 'Версия учебной матрицы',
    recorder: 'Зарегистрировал',
    revoked_at: 'Дата отзыва',
    revoked_by: 'Кем отозвано',
    revoke_reason: 'Основание отзыва',
    scope_kinds: 'Допустимые области'
  };
  const vocab = {
    uit: 'УИТ',
    president: 'Президент',
    apu: 'АПУ',
    kau: 'КАУ',
    member: 'Член Ассоциации',
    cc: 'Контрольный комитет',
    accountant: 'Бухгалтерия',
    council: 'Совет',
    council_secretary: 'Секретарь Совета',
    deputy_council: 'Заместитель председателя Совета',
    director: 'Генеральный директор',
    membership: 'Процесс членства',
    membership_expertise: 'Экспертная проверка КК',
    membership_finance: 'Финансовая сверка',
    membership_council: 'Фиксация решения Совета',
    membership_council_secretary: 'Регистрация и проверка протокола',
    membership_deputy_review: 'Сверка зампредседателя',
    membership_director: 'Процедура ГД',
    membership_president: 'Процедура председателя Совета',
    membership_registry_apply: 'Техническая запись реестра',
    membership_register: 'Регистрация заявления и уведомления',
    organization: 'Конкретная организация',
    contract: 'Конкретный договор',
    object: 'Конкретный объект',
    registry: 'Весь реестр',
    global: 'Общая область',
    process: 'Процесс подразделения',
    case: 'Дело членства',
    authority: 'Регистрация учебных компетенций',
    registry_id_correct: 'Сверка официальных реквизитов реестра',
    tasks_issue: 'Выдача поручений',
    documents_approve: 'Согласование учебного документа',
    regulated_execute: 'Проверка регламентируемого исполнения',
    authority_manage: 'Регистрация учебных компетенций',
    active: 'Действует',
    future: 'Запланировано',
    expired: 'Истекло',
    revoked: 'Отозвано',
    pending: 'Ожидает решения',
    approved: 'Согласовано',
    confirmed: 'Подтверждено',
    applied: 'Оформлено',
    returned: 'Возвращено',
    rejected: 'Отклонено',
    open: 'Открыто',
    closed: 'Закрыто',
    accepted: 'Принято',
    read: 'Просмотр',
    write: 'Изменение',
    create: 'Создание',
    review: 'Подтверждение',
    approve: 'Подтверждение',
    scope: 'Назначение',
    disable: 'Блокировка',
    enable: 'Разблокировка',
    reset: 'Сброс пароля',
    true: 'Да',
    false: 'Нет'
  };
  const roleNames = r => vocab[r] || String(r ?? '');
  function display(v) {
    if (v === undefined || v === null || v === '') return 'Не указано';
    if (typeof v === 'boolean') return v ? 'Да': 'Нет';
    if (Array.isArray(v)) return v.length ? v.map(display).join(', '): 'Нет записей';
    if (typeof v === 'object') return Object.entries(v).map(([k, x]) => (labels[k] || 'Параметр') + ': ' + display(x)).join('; ');
    return own(vocab, v) ? vocab[v]: String(v);
  }
  const msg = (text, bad = false) => {
    let n = h('p', text, 'access-message' + (bad ? ' error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  };
  const heading = text => {
    let n = h('h2', text);
    n.tabIndex = -1;
    return n;
  };
  function listOf(p, object, keys) {
    let d = h('dl', null, 'access-fields');
    for (const k of keys) if (own(object, k)) add(d, h('dt', labels[k] || 'Параметр'), h('dd', display(object[k])));
    p.append(d);
  }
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
  function labeled(label, control) {
    return add(h('label', label), control);
  }
  function field(name, title, type = 'text', required = true, value = '') {
    let x = type === 'textarea' ? h('textarea'): h('input');
    if (type === 'textarea') {
      x.rows = 3;
      x.maxLength = 2000;
    } else {
      x.type = type;
      if (type === 'text') x.maxLength = 500;
    }
    x.name = name;
    x.required = required;
    x.value = value ?? '';
    return [labeled(title + (required ? ' *': ''), x), x];
  }
  const accountRoles = [['apu', 'АПУ'], ['kau', 'КАУ'], ['member', 'Член Ассоциации']];
  const scopeKinds = [['organization', 'Конкретная организация'], ['contract', 'Конкретный договор'], ['object', 'Конкретный объект'], ['registry', 'Весь реестр']];
  const rootRole = r => ['uit', 'president'].includes(r);
  const activeState = r => ['active', 'future', 'scheduled', 'запланировано', 'действует'].includes(r.state);
  const pendingState = r => ['pending', 'requested', 'submitted'].includes(r.state);
  const approvedState = r => ['approved', 'confirmed'].includes(r.state);
  const allowed = (r, key, fallback) => own(r, key) ? r[key] === true: fallback;
  const scopeId = o => Number(o.id ?? o.scope_id);
  const techName = (kind, id) => `${kind === 'registry' ? 'Реестр': kind === 'organization' ? 'Организация': kind === 'contract' ? 'Договор': kind === 'object' ? 'Объект': 'Карточка'} №${id}`;
  const toISO = v => {
    if (!v) throw Error('Укажите дату и время.');
    const date = new Date(v);
    if (Number.isNaN(date.getTime())) throw Error('Некорректная дата.');
    return date.toISOString();
  };
  const localInput = d => {
    const x = new Date(d), offset = x.getTimezoneOffset() * 60000;
    return new Date(x.getTime() - offset).toISOString().slice(0, 16);
  };
  function tabs(container, sections, initial, onActive) {
    const bar = h('div', null, 'access-tabs');
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Разделы полномочий');
    const content = h('div', null, 'access-tab-content');
    content.id = 'access-tab-content';
    content.setAttribute('role', 'tabpanel');
    const buttons = [];
    function activate(i, focus = false) {
      buttons.forEach((b, j) => {
        b.setAttribute('aria-selected', String(j === i));
        b.tabIndex = j === i ? 0: -1;
      });
      content.setAttribute('aria-labelledby', buttons[i].id);
      content.replaceChildren();
      sections[i][1](content);
      onActive?.(sections[i][0]);
      if (focus) buttons[i].focus();
    }
    sections.forEach(([name], i) => {
      let b = btn(name, () => activate(i), 'access-tab');
      b.setAttribute('role', 'tab');
      b.id = 'access-tab-' + i;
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
    let i = sections.findIndex(([name]) => name === initial);
    activate(i < 0 ? 0: i);
  }
  async function render(container, options) {
    const {api, role, notify = () => {}, section = 'access', onSwitch, part5 = false, asOf} = options;
    const root = h('section', null, 'access-view registry-view');
    container.replaceChildren(root);
    const roleId = typeof role === 'object' ? role.id: role,
      admin = section === 'access' && roleId === 'uit',
      president = section === 'access' && roleId === 'president';
    let revision = 0, model = {}, me = {};
    const accessTableMemory = part5 ? window.RegistryTable.view(options, 'access:' + section): undefined;
    const localSearches = accessTableMemory ? (accessTableMemory.searches ??= new Map()): new Map();
    let auditFilter = '';
    const R = window.Registry5,
      guard = part5 ? R.guard(options, root): {live: () => root.isConnected, clear() {}, watch() {}, hold() {}, leave: f => f()},
      live = guard.live;
    const filterLabels = {
      active: 'Действующие назначения',
      future: 'Запланированные назначения',
      expired: 'Истёкшие назначения',
      revoked: 'Отозванные назначения',
      'registry-pending': 'Запросы широкого доступа на рассмотрении',
      'registry-confirmed': 'Решения ожидают оформления',
      'expiring-soon': 'Назначения с истечением до 3 дней',
      'tasks-open': 'Открытые поручения',
      'tasks-overdue': 'Открытые поручения с истёкшим сроком',
      'transfer-pending': 'Передачи на рассмотрении',
      'transfer-confirmed': 'Передачи ожидают приёма',
      'transfer-accepted': 'Принятые передачи'
    };
    const accessState = part5 ? ((options.viewState || {}).accessViews ??= {}): {};
    const scoped = accessState[roleId + ':' + section] ??= {filter: 'all'};
    const validFilter = k => own(filterLabels, k) ? k: 'all';
    let selected = part5 ? validFilter(options.initialFilter ?? scoped.filter): 'all', currentTab;
    scoped.filter = selected;
    const filterTab = () => ['active', 'future', 'expired', 'revoked'].includes(selected) ? 'Назначения': selected.startsWith('registry-') ? 'Подтверждения': selected === 'expiring-soon' ? 'Уведомления': selected.startsWith('tasks-') || selected.startsWith('transfer-') ? 'Поручения и передача': null;
    const date = v => {
      if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null;
      const t = Date.parse(v + 'T00:00:00Z');
      return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === v ? t: null;
    };
    function subset(q, all, group) {
      let result = all, filterApplied = false;
      if (part5) {
        if (group === 'appointments' && ['active', 'future', 'expired', 'revoked'].includes(selected)) {
          result = all.filter(x => x.state === selected);
          filterApplied = true;
        } else if (group === 'registry' && selected.startsWith('registry-')) {
          result = all.filter(x => x.state === selected.slice(9));
          filterApplied = true;
        } else if (group === 'tasks' && selected.startsWith('tasks-')) {
          const today = date(asOf) ?? date(new Date().toISOString().slice(0, 10));
          result = all.filter(x => {
            const due = date(x.due);
            return x.state === 'open' && (selected === 'tasks-open' || due !== null && due < today);
          });
          filterApplied = true;
        } else if (group === 'transfer' && selected.startsWith('transfer-')) {
          result = all.filter(x => x.state === selected.slice(9));
          filterApplied = true;
        } else if (group === 'notices' && selected === 'expiring-soon') {
          filterApplied = true;
        }
        if (filterApplied) q.append(msg(filterLabels[selected] + ' · Показано: ' + result.length + ' из ' + all.length));
      }
      return result;
    }
    const err = e => e?.message || 'Операция не выполнена.';
    const tell = (text, bad = false) => {
      if (live()) notify(text, bad);
    };
    function show(...xs) {
      if (!live()) return;
      guard.clear();
      revision++;
      root.replaceChildren(...xs);
    }
    const accounts = () => Array.isArray(model.accounts) ? model.accounts: [];
    const ordinary = () => accounts().filter(x => !!x.active && !rootRole(x.role) && x.login !== me.login);
    const staff = () => ordinary().filter(x => ['apu', 'kau'].includes(x.role));
    const managed = () => admin && model.capabilities?.manage === true;
    const reviewing = () => president && model.capabilities?.review === true;
    const accepting = () => model.capabilities?.accept === true;
    function roleOptions() {
      const values = me.available_roles ?? me.roles ?? [];
      return (Array.isArray(values) ? values: []).map(x => typeof x === 'string' ? [x, roleNames(x)]: [x.id ?? x.role, x.name ?? roleNames(x.id ?? x.role)]).filter(x => x[0]);
    }
    async function reload(tab) {
      if (!live()) return;
      show(msg('Загрузка полномочий…'));
      const stamp = revision;
      try {
        if (section === 'my-access' || !admin && !president) {
          const ownView = await api('/api/access/me', 'GET');
          if (stamp !== revision || !live()) return;
          me = ownView || {};
          model = ownView?.my_view || ownView || {};
        } else {
          const results = await Promise.all([api('/api/access/overview', 'GET'), api('/api/access/me', 'GET')]);
          if (stamp !== revision || !live()) return;
          model = results[0] || {};
          me = results[1] || {};
        }
        screen(tab);
      } catch (e) {
        if (stamp !== revision || !live()) return;
        show(heading('Полномочия'), msg(err(e), true), btn('Повторить', () => reload(tab)));
      }
    }
    function recordDetail(titleText, item, fields, actions, tab) {
      const title = heading(titleText), bar = h('div', null, 'access-toolbar'), content = h('section', null, 'registry-detail');
      bar.append(btn('К списку', () => screen(tab)));
      if (actions) {
        const extra = actions(item);
        if (extra.children.length) bar.append(extra);
      }
      listOf(content, item, fields);
      show(title, bar, content);
      title.focus();
    }
    function recordTable(panel, items, {name, title, fields, summary = fields, actions, tab, empty = 'Нет доступных записей.', format = display}) {
      const T = window.RegistryTable, key = tab + ':' + name;
      const defs = [{label: name, value: title}, ...T.columns(items, summary, labels, x => x, format)];
      if (actions && items.some(x => actions(x).children.length)) {
        defs.push({label: 'Действия', render: actions, sort: false});
      }
      const content = h('div', null, 'access-list'), filter = h('input');
      filter.type = 'search';
      filter.name = 'registry_local_search';
      filter.value = localSearches.get(key) || '';
      filter.placeholder = 'Поиск по таблице';
      filter.setAttribute('aria-label', 'Поиск: ' + name);
      const count = h('span', null, 'registry-table-note');
      count.setAttribute('role', 'status');
      function draw() {
        const q = filter.value.trim().toLocaleLowerCase('ru');
        localSearches.set(key, filter.value);
        const shown = q ? items.filter(item => defs.some(def => def.value && format(def.value(item)).toLocaleLowerCase('ru').includes(q))): items;
        count.textContent = 'Показано: ' + shown.length + ' из ' + items.length;
        content.replaceChildren(T.table(shown, defs, {
          name,
          open: item => recordDetail(title(item), item, fields, actions, tab),
          format,
          empty: q ? 'Нет результатов поиска.': empty,
          view: accessTableMemory ? ((accessTableMemory.tables ??= Object.create(null))[key] ??= {}): undefined,
          selection: [q, selected]
        }));
      }
      if (items.length) {
        filter.addEventListener('input', draw);
        panel.append(add(h('div', null, 'access-toolbar registry-local-search'), filter, btn('Очистить поиск', () => {
          filter.value = '';
          draw();
          filter.focus();
        }), count));
      }
      panel.append(content);
      draw();
    }
    function accountActions(a) {
      const actions = h('div', null, 'registry-row-actions');
      if (managed() && !rootRole(a.role) && a.login !== me.login && a.login !== undefined) {
        if (['apu', 'kau', 'member'].includes(a.role)) actions.append(btn('Изменить профиль ' + a.login, () => profileForm(a)));
        if (a.credential_protected) actions.append(h('span', 'Защищённые учётные данные', 'muted')); else actions.append(btn(a.active ? 'Блокировать': 'Включить', () => accountAction(a, a.active ? 'disable': 'enable'), a.active ? 'secondary registry-danger': 'secondary'), btn('Сбросить пароль', () => accountAction(a, 'reset')));
      }
      return actions;
    }
    function assignmentActions(a) {
      const actions = h('div', null, 'registry-row-actions');
      if (managed() && !rootRole(a.role) && allowed(a, 'can_revoke', activeState(a))) actions.append(btn('Отозвать', () => reasonAction('Отзыв назначения', 'Отозвать', '/api/access/revoke', {id: a.id}, 'Назначения'), 'secondary registry-danger'));
      if (managed() && ['apu', 'kau'].includes(a.role) && allowed(a, 'can_substitute', a.state === 'active')) actions.append(btn('Замещение', () => substituteForm(a)));
      return actions;
    }
    function requestActions(r) {
      const actions = h('div', null, 'registry-row-actions');
      if (reviewing() && r.actor !== me.login && allowed(r, 'can_review', pendingState(r))) for (const [action, text] of [['confirm', 'Подтвердить запрос'], ['return', 'Вернуть запрос'], ['reject', 'Отклонить запрос']]) actions.append(btn(
        text,
        () => reasonAction(text, text, '/api/access/registry/review', {id: r.id, action}, 'Подтверждения'),
        action === 'confirm' ? 'primary': action === 'reject' ? 'secondary registry-danger': 'secondary'
      ));
      if (managed() && allowed(r, 'can_apply', approvedState(r))) actions.append(btn('Оформить согласованный доступ', () => reasonAction('Оформление согласованного доступа', 'Оформить', '/api/access/registry/apply', {id: r.id}, 'Подтверждения'), 'primary'));
      return actions;
    }
    function transferActions(r) {
      const actions = h('div', null, 'registry-row-actions');
      if (reviewing() && r.actor !== me.login && allowed(r, 'can_review', pendingState(r))) for (const [action, text] of [['confirm', 'Подтвердить передачу'], ['return', 'Вернуть передачу'], ['reject', 'Отклонить передачу']]) actions.append(btn(
        text,
        () => reasonAction(text, text, '/api/access/transfers/review', {id: r.id, action}, 'Поручения и передача'),
        action === 'confirm' ? 'primary': action === 'reject' ? 'secondary registry-danger': 'secondary'
      ));
      if (!admin && !president && accepting() && allowed(r, 'can_accept', approvedState(r) && (r.to ?? r.recipient) === me.login)) actions.append(btn('Принять поручения', () => reasonAction('Приём поручений', 'Принять', '/api/access/transfers/accept', {id: r.id}, 'Поручения и передача'), 'primary'));
      return actions;
    }
    function screen(initial) {
      const title = heading(section === 'my-access' ? 'Мои полномочия': 'Сотрудники и доступы'),
        p = h('div'),
        top = h('div', null, 'access-toolbar');
      top.append(btn('Обновить', () => reload(currentTab || initial)));
      if (part5 && selected !== 'all') {
        top.append(msg('Фильтр: ' + filterLabels[selected] + ' · ' + filterTab()), btn('Сбросить фильтр', () => {
          selected = 'all';
          scoped.filter = 'all';
          return reload(currentTab);
        }));
      }
      const sections = [];
      if (section === 'my-access' || !admin && !president) {
        sections.push(['Мой доступ', q => {
          listOf(q, {login: me.login, role: me.role ?? me.current_role ?? roleId}, ['login', 'role']);
          const opts = roleOptions();
          if (onSwitch && opts.length) {
            const s = choice('working_role', opts, me.role ?? me.current_role ?? roleId);
            q.append(add(
              h('div', null, 'access-toolbar'),
              labeled('Рабочая роль', s),
              btn('Переключить роль', async() => {
                if (!s.value || s.value === (me.role ?? me.current_role ?? roleId)) return;
                try {
                  await onSwitch(s.value);
                } catch (e) {
                  tell(err(e), true);
                }
              })
            ));
          }
          if (me.active_role === false) q.append(msg('Текущая роль больше не действует. Выберите другую доступную роль или обратитесь в УИТ.', true));
          q.append(msg('Технический доступ действует в назначенной области и периоде. Компетенция процедуры фиксируется отдельно; должность в профиле и согласование записи не являются юридической подписью.'));
        }]);
      }
      if (admin || president) {
        sections.push(['Сотрудники', q => {
          if (managed()) q.append(btn('Создать аккаунт', () => accountForm(), 'primary'));
          recordTable(
            q,
            accounts(),
            {
              name: 'Сотрудник',
              title: a => a.name || a.login,
              fields: ['login', 'department', 'position', 'role', 'roles', 'active'],
              actions: accountActions,
              tab: 'Сотрудники',
              empty: 'Нет доступных аккаунтов.'
            }
          );
        }]);
        sections.push(['Структура', q => {
          q.append(msg('Учебная организационная структура. Должность и рабочая роль не совпадают автоматически.'));
          const groups = new Map();
          for (const a of accounts()) {
            const key = a.department || 'Подразделение не задано';
            if (!groups.has(key)) groups.set(key, []);
            groups.get(key).push(a);
          }
          for (const [department, people] of groups) {
            const group = h('section', null, 'access-record');
            group.append(h('h3', department));
            const T = window.RegistryTable;
            group.append(T.table(
              people,
              [
                {label: 'Сотрудник', value: a => a.name || a.login},
                {label: 'Должность', value: a => a.position && a.position !== 'Не указана' ? a.position: 'Должность не указана'},
                {label: 'Роль', value: a => 'Роль: ' + roleNames(a.role)},
                ...T.columns(people, ['active'], labels, x => x, display)
              ],
              {name: department, format: display}
            ));
            q.append(group);
          }
          if (!groups.size) q.append(msg('Нет доступных сведений о структуре.'));
        }]);
      }
      sections.push(['Назначения', q => {
        if (managed()) q.append(btn('Новое назначение', () => assignmentForm(), 'primary'));
        if (model.competencies) q.append(msg('Это технические права доступа. Компетенции процедуры оформляются в отдельном разделе, не назначением УИТ.'));
        const all = subset(q, model.assignments || [], 'appointments');
        recordTable(
          q,
          all,
          {
            name: 'Назначение',
            title: a => `Назначение №${a.id} · ${roleNames(a.role)}`,
            fields: ['login', 'role', 'scope_kind', 'scope_id', 'start', 'end', 'approve', 'state', 'reason', 'issuer', 'source_id', 'parent_id', 'substitute_of'],
            summary: ['login', 'scope_kind', 'scope_id', 'end', 'approve', 'state'],
            actions: assignmentActions,
            tab: 'Назначения',
            empty: 'Нет доступных назначений.'
          }
        );
      }]);
      if (model.competencies) sections.push(['Компетенции', q => {
        const c = model.competencies;
        q.append(msg(c.notice || 'Учебная компетенция по зафиксированному основанию; действует только вместе с разрешённым техническим доступом и областью. Не юридическая подпись.'));
        if (president && c.can_record === true) q.append(btn('Зарегистрировать учебную компетенцию', () => competenceForm(c), 'primary'));
        const actions = a => {
          const p = h('div', null, 'registry-row-actions');
          if (president && a.can_revoke === true) p.append(btn(
            'Отозвать компетенцию',
            () => reasonAction('Отзыв учебной компетенции', 'Отозвать компетенцию', '/api/access/competencies/revoke', {id: a.id}, 'Компетенции'),
            'secondary registry-danger'
          ));
          return p;
        };
        recordTable(
          q,
          c.items || [],
          {
            name: 'Компетенция',
            title: a => 'Компетенция №' + a.id + ' · ' + display(a.procedure),
            fields: [
              'login',
              'role',
              'procedure',
              'position',
              'scope_kind',
              'scope_id',
              'start',
              'end',
              'issuer',
              'basis',
              'matrix_version',
              'recorder',
              'created',
              'state',
              'revoked_at',
              'revoked_by',
              'revoke_reason'
            ],
            summary: ['login', 'role', 'scope_kind', 'scope_id', 'end', 'state'],
            tab: 'Компетенции',
            actions,
            empty: 'Нет зарегистрированных учебных компетенций.'
          }
        );
        if ((c.matrix || []).length) {
          q.append(h('h3', 'Утверждённая учебная матрица компетенций'));
          for (const m of c.matrix) {
            const p = h('section', null, 'access-record');
            p.append(h('h3', display(m.procedure)));
            listOf(p, m, ['roles', 'scope_kinds', 'issuer', 'position', 'matrix_version']);
            q.append(p);
          }
        }
      }]);
      sections.push(['Подтверждения', q => {
        const all = subset(q, model.requests || [], 'registry');
        recordTable(
          q,
          all,
          {
            name: 'Запрос доступа',
            title: r => 'Запрос доступа №' + r.id,
            fields: [
              'login',
              'role',
              'scope_kind',
              'scope_id',
              'start',
              'end',
              'approve',
              'state',
              'reason',
              'issuer',
              'actor',
              'requester',
              'reviewer',
              'review_reason',
              'review_stamp',
              'applier',
              'apply_actor',
              'applied_at'
            ],
            summary: ['login', 'role', 'scope_kind', 'scope_id', 'end', 'state'],
            actions: requestActions,
            tab: 'Подтверждения',
            empty: 'Нет доступных запросов доступа к реестру.'
          }
        );
      }]);
      sections.push(['Уведомления', q => {
        const all = subset(q, model.notices ?? me.notices ?? [], 'notices').map(n => typeof n === 'string' ? {message: n}: n);
        recordTable(
          q,
          all,
          {
            name: 'Уведомление',
            title: n => n.message || 'Уведомление №' + (n.id ?? n.assignment_id ?? ''),
            fields: ['message', 'assignment_id', 'id', 'login', 'role', 'scope_kind', 'scope_id', 'end', 'expiry', 'expires_at', 'state', 'days_left'],
            summary: ['login', 'role', 'end', 'state'],
            tab: 'Уведомления',
            empty: 'Нет доступных уведомлений.'
          }
        );
      }]);
      sections.push(['Поручения и передача', q => {
        const all = model.tasks || [], requests = model.transfers || [];
        if (managed()) {
          q.append(add(h('div', null, 'access-toolbar'), btn('Новое учебное поручение', () => taskForm()), btn('Передать поручения', () => transferForm(), 'primary')));
        }
        if (!part5 || !selected.startsWith('transfer-')) {
          const shown = subset(q, all, 'tasks');
          q.append(h('h3', 'Доступные поручения'));
          recordTable(
            q,
            shown,
            {
              name: 'Поручение',
              title: t => t.title || 'Поручение №' + t.id,
              fields: ['id', 'reg', 'entry_id', 'owner', 'due', 'state'],
              summary: ['reg', 'entry_id', 'owner', 'due', 'state'],
              tab: 'Поручения и передача',
              empty: 'Нет доступных поручений.'
            }
          );
        }
        if (!part5 || !selected.startsWith('tasks-')) {
          const shown = subset(q, requests, 'transfer');
          q.append(h('h3', 'Запросы передачи'));
          recordTable(
            q,
            shown,
            {
              name: 'Передача',
              title: r => 'Передача №' + r.id,
              fields: [
                'from',
                'to',
                'recipient',
                'task_ids',
                'state',
                'reason',
                'actor',
                'issuer',
                'reviewer',
                'review_reason',
                'review_stamp',
                'accepted_at',
                'accept_reason'
              ],
              summary: ['from', 'to', 'recipient', 'task_ids', 'state'],
              actions: transferActions,
              tab: 'Поручения и передача',
              empty: 'Нет доступных запросов передачи.'
            }
          );
        }
      }]);
      if (admin || president) {
        sections.push(['Матрица прав', q => {
          q.append(msg('Утверждённая учебная матрица. Просмотр без редактирования.'));
          for (const r of model.matrix || []) {
            const c = h('article', null, 'access-record');
            c.append(h('h3', roleNames(r.role)));
            listOf(c, r, ['operations', 'fields', 'registries']);
            q.append(c);
          }
        }]);
        sections.push(['Журнал полномочий', q => {
          const all = model.audit || [];
          if (!all.length) q.append(msg('Нет доступных событий.'));
          const filter = choice('audit_filter', [['', 'Все сотрудники'], ...accounts().map(a => [a.login, a.login])], auditFilter);
          q.append(labeled('Фильтр по сотруднику', filter), msg('Сортировка загруженного журнала (до 1000 событий).'));
          const list = h('div', null, 'access-list');
          q.append(list);
          function draw() {
            auditFilter = filter.value;
            list.replaceChildren();
            const shown = all.filter(x => !filter.value || [x.login, x.actor, x.target].some(v => typeof v === 'string' && v === filter.value));
            recordTable(
              list,
              shown,
              {
                name: 'Событие',
                title: r => display(r.action),
                fields: ['stamp', 'action', 'actor', 'role', 'target', 'login', 'assignment_id', 'result', 'reason'],
                summary: ['stamp', 'actor', 'role', 'target', 'result'],
                tab: 'Журнал полномочий',
                empty: 'Нет доступных событий.'
              }
            );
          }
          filter.addEventListener('change', draw);
          draw();
        }]);
      }
      tabs(p, sections, initial || filterTab(), name => {
        currentTab = name;
      });
      show(title, top, p);
      title.focus();
    }
    function newForm(title, help) {
      const f = h('form', null, 'access-form'), grid = h('div', null, 'access-form-grid'), feedback = h('div');
      feedback.setAttribute('aria-live', 'polite');
      const [reasonLabel, reason] = field('reason', 'Основание', 'textarea');
      return {title: heading(title), help, f, grid, feedback, reasonLabel, reason};
    }
    function finish(z, text, cancelTab) {
      const save = submit(text);
      add(z.f, z.grid, z.reasonLabel, z.feedback, add(h('div', null, 'access-toolbar'), save, btn('Отмена', () => guard.leave(() => screen(cancelTab)))));
      show(z.title, msg(z.help), z.f);
      guard.watch(z.f);
      z.title.focus();
      return save;
    }
    function bind(z, save, handler) {
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        z.feedback.replaceChildren();
        if (part5 && !R.validate(z.f, z.feedback)) return;
        save.disabled = true;
        const stamp = revision;
        try {
          await handler(() => stamp === revision && live());
        } catch (ex) {
          if (stamp === revision && live()) {
            if (part5 && [401, 403, 404].includes(Number(ex?.status))) {
              tell('Доступ или операция изменились. Несохранённый ввод очищен.', true);
              await reload(currentTab);
            } else z.feedback.append(msg(err(ex), true));
          }
        } finally {
          save.disabled = false;
        }
      });
    }
    async function send(path, payload, tab, still) {
      const out = await api(path, 'POST', payload);
      if (still()) {
        tell('Операция выполнена.');
        await reload(tab);
      }
      return out;
    }
    function reasonAction(title, text, path, payload, tab) {
      const z = newForm(title, 'Операция выполняется по установленным полномочиям и только с основанием.');
      const save = finish(z, text, tab);
      bind(z, save, still => send(path, {...payload, reason: z.reason.value.trim()}, tab, still));
    }
    function passwordOnce(out, tab) {
      const password = out?.password ?? out?.temporary_password;
      const title = heading('Учётные данные');
      const data = h('div', null, 'access-record');
      if (password) {
        data.append(
          h('p', 'Логин: ' + String(out.login ?? '')),
          h('p', String(password), 'access-secret'),
          msg('Пароль показывается один раз. Передайте сотруднику безопасным способом. После закрытия повторно не отображается.')
        );
      } else data.append(msg('Операция выполнена. Пароль не возвращён.'));
      show(title, data, btn('Закрыть', () => reload(tab), 'primary'));
      title.focus();
    }
    function accountForm() {
      const z = newForm('Создание учебного аккаунта', 'Новый индивидуальный аккаунт получает случайный пароль. Роли президента и УИТ недоступны для выдачи здесь.');
      const [ll, login] = field('login', 'Логин'),
        [nl, name] = field('name', 'ФИО / учебное имя'),
        [dl, department] = field('department', 'Подразделение'),
        [pl, position] = field('position', 'Должность / функция', 'text', false);
      const r = choice('role', accountRoles, 'apu'),
        org = choice('organization', [['', 'Выберите организацию'], ...(model.scope_options || []).filter(o => o.kind === 'organization').map(o => [scopeId(o), techName(o.kind, scopeId(o))])], '');
      const orgLabel = labeled('Организация члена *', org);
      function toggle() {
        orgLabel.hidden = r.value !== 'member';
        org.required = r.value === 'member';
      }
      r.addEventListener('change', toggle);
      toggle();
      add(z.grid, ll, nl, dl, pl, labeled('Начальная роль *', r), orgLabel);
      const save = finish(z, 'Создать', 'Сотрудники');
      bind(
        z,
        save,
        async still => {
          const body = {
            login: login.value.trim(),
            name: name.value.trim(),
            department: department.value.trim(),
            role: r.value,
            reason: z.reason.value.trim()
          };
          if (position.value.trim()) body.position = position.value.trim();
          if (r.value === 'member') body.organization = Number(org.value);
          const out = await api('/api/access/accounts', 'POST', body);
          if (still()) passwordOnce(out, 'Сотрудники');
        }
      );
    }
    function profileForm(a) {
      if (!managed() || rootRole(a.role) || a.login === me.login) return;
      const z = newForm('Изменение профиля ' + a.login, 'Технические сведения о сотруднике. Изменение имени, подразделения или должности не выдаёт и не отзывает рабочие роли или назначения. Укажите основание и подтвердите сохранение.');
      const [nl, name] = field('name', 'ФИО / учебное имя', 'text', true, a.name ?? ''),
        [dl, department] = field('department', 'Подразделение', 'text', true, a.department ?? ''),
        [pl, position] = field('position', 'Должность / функция', 'text', false, a.position === 'Не указана' ? '': a.position ?? '');
      add(z.grid, nl, dl, pl, h('p', 'Исходная роль аккаунта: ' + roleNames(a.role) + ' (не изменяется)', 'help'));
      const save = finish(z, 'Сохранить профиль', 'Сотрудники');
      bind(
        z,
        save,
        still => send(
          '/api/access/accounts/profile',
          {
            login: a.login,
            name: name.value.trim(),
            department: department.value.trim(),
            position: position.value.trim() || 'Не указана',
            reason: z.reason.value.trim()
          },
          'Сотрудники',
          still
        )
      );
    }
    function accountAction(a, action) {
      const title = action === 'reset' ? 'Сброс пароля': action === 'disable' ? 'Блокировка аккаунта': 'Включение аккаунта';
      const z = newForm(title + ' ' + a.login, 'Сброс или блокировка отзывают прежние сеансы. Пароль показывается один раз.');
      const save = finish(z, title, 'Сотрудники');
      bind(
        z,
        save,
        async still => {
          const out = await api('/api/access/accounts/action', 'POST', {login: a.login, action, reason: z.reason.value.trim()});
          if (still()) {
            if (action === 'reset') passwordOnce({login: a.login, ...out}, 'Сотрудники'); else {
              tell('Операция выполнена.');
              await reload('Сотрудники');
            }
          }
        }
      );
    }
    function competenceForm(c) {
      if (!president || c.can_record !== true) return;
      const z = newForm('Регистрация утверждённой учебной компетенции', 'Фиксируется предварительно утверждённое учебное основание, а не реальное должностное назначение, юридическая подпись или право доступа. Орган и функция заданы матрицей.');
      const matrix = (c.matrix || []).filter(m => m.procedure !== 'authority_manage'),
        proc = choice('procedure', matrix.map(m => [m.procedure, display(m.procedure)]), matrix[0]?.procedure),
        login = choice('login', [['', 'Выберите сотрудника'], ...accounts().filter(a => a.active && a.login !== me.login).map(a => [a.login, a.login])]),
        role = choice('role', []),
        kind = choice('scope_kind', []),
        id = choice('scope_id', []),
        info = h('div'),
        [sl, start] = field('start', 'Начало', 'datetime-local', true, localInput(Date.now())),
        [el, end] = field('end', 'Окончание', 'datetime-local', true, localInput(Date.now() + 7 * 86400000));
      const pick = (node, opts) => {
        const prev = node.value;
        node.replaceChildren();
        for (const [v, t] of opts) {
          const o = h('option', t);
          o.value = String(v);
          node.append(o);
        }
        node.value = opts.some(([v]) => String(v) === prev) ? prev: String(opts[0]?.[0] ?? '');
      };
      const spec = () => matrix.find(m => m.procedure === proc.value);
      function scopes() {
        const m = spec(), k = kind.value, r = role.value;
        const opts = k === 'process' ? (m?.processes || (['tasks_issue', 'documents_approve', 'regulated_execute'].includes(proc.value) ? (r === 'president' ? ['apu', 'kau', 'uit']: [r]): ['membership'])).filter(x => r !== 'uit' || x === 'uit' || x === 'membership').map(x => [x, display(x)]): k === 'case' ? (c.case_options || []).map(o => [o.id, 'Дело №' + o.id]): (model.scope_options || []).filter(o => o.kind === k).map(o => [scopeId(o), techName(o.kind, scopeId(o))]);
        pick(id, [['', 'Выберите область'], ...opts]);
      }
      function redraw() {
        const m = spec();
        pick(role, (m?.roles || []).map(r => [r, roleNames(r)]));
        pick(kind, (m?.scope_kinds || []).map(k => [k, display(k)]));
        info.replaceChildren(msg((m?.issuer || '') + ' · ' + (m?.position || '')));
        scopes();
      }
      proc.addEventListener('change', redraw);
      role.addEventListener('change', scopes);
      kind.addEventListener('change', scopes);
      redraw();
      login.required = proc.required = role.required = kind.required = id.required = true;
      add(
        z.grid,
        labeled('Сотрудник *', login),
        labeled('Процедура *', proc),
        labeled('Рабочая роль *', role),
        labeled('Область *', kind),
        labeled('Конкретная область *', id),
        sl,
        el,
        info
      );
      const save = finish(z, 'Зарегистрировать', 'Компетенции');
      bind(
        z,
        save,
        still => {
          const body = {
            login: login.value,
            role: role.value,
            procedure: proc.value,
            scope_kind: kind.value,
            scope_id: kind.value === 'process' ? id.value: Number(id.value),
            start: toISO(start.value),
            end: toISO(end.value),
            basis: z.reason.value.trim()
          };
          if (!login.value || !id.value || !body.basis || body.start >= body.end) throw Error('Укажите конкретную область, период и основание утверждённого учебного назначения.');
          return send('/api/access/competencies/record', body, 'Компетенции', still);
        }
      );
    }
    function assignmentForm(initial = {}) {
      const z = newForm('Новое назначение', 'Выберите разрешённую роль, область и период. Конкретное назначение можно оформить после предпросмотра; весь реестр требует отдельного решения. Время указано в часовом поясе компьютера.');
      const login = choice('login', [['', 'Выберите сотрудника'], ...ordinary().map(a => [a.login, a.login])], initial.login || ''),
        r = choice('role', accountRoles, initial.role || 'apu'),
        kind = choice('scope_kind', scopeKinds, initial.scope_kind || 'organization'),
        id = choice('scope_id', [], initial.scope_id ?? ''),
        approve = h('input');
      approve.type = 'checkbox';
      approve.name = 'approve';
      approve.checked = !!initial.approve;
      z.reason.value = initial.reason || '';
      const [sl, start] = field('start', 'Начало', 'datetime-local', true, localInput(initial.start || Date.now())),
        [el, end] = field('end', 'Окончание', 'datetime-local', true, localInput(initial.end || Date.now() + 7 * 86400000));
      login.required = r.required = kind.required = id.required = true;
      function options() {
        const prev = id.value, opts = (model.scope_options || []).filter(o => o.kind === kind.value);
        id.replaceChildren();
        for (const [v, t] of [['', 'Выберите техническую область'], ...opts.map(o => [scopeId(o), techName(o.kind, scopeId(o))])]) {
          let o = h('option', t);
          o.value = String(v);
          id.append(o);
        }
        id.value = opts.some(o => String(scopeId(o)) === prev) ? prev: '';
        approve.disabled = r.value === 'member';
        if (approve.disabled) approve.checked = false;
      }
      function roleChanged() {
        if (r.value === 'member') {
          kind.value = 'organization';
          for (const o of kind.children) o.disabled = o.value !== 'organization';
        } else for (const o of kind.children) o.disabled = false;
        options();
      }
      function accountChanged() {
        const a = ordinary().find(x => x.login === login.value);
        if (a) {
          const member = a.role === 'member';
          for (const o of r.children) o.disabled = member ? o.value !== 'member': o.value === 'member';
          if (member) r.value = 'member'; else if (r.value === 'member') r.value = a.role === 'kau' ? 'kau': 'apu';
        }
        roleChanged();
      }
      login.addEventListener('change', accountChanged);
      r.addEventListener('change', roleChanged);
      kind.addEventListener('change', options);
      accountChanged();
      if (initial.scope_id != null && Array.from(id.children).some(o => o.value === String(initial.scope_id))) id.value = String(initial.scope_id);
      add(
        z.grid,
        labeled('Сотрудник *', login),
        labeled('Роль *', r),
        labeled('Область *', kind),
        labeled('Технический ID *', id),
        sl,
        el,
        labeled('Локальное согласование записи (не подпись)', approve)
      );
      const save = finish(z, 'Предпросмотр', 'Назначения');
      if (part5 && initial.reason) guard.hold();
      bind(
        z,
        save,
        async still => {
          const payload = {
            login: login.value,
            role: r.value,
            scope_kind: kind.value,
            scope_id: Number(id.value),
            start: toISO(start.value),
            end: toISO(end.value),
            approve: !!approve.checked,
            reason: z.reason.value.trim()
          };
          if (!payload.login || !payload.scope_id || payload.start >= payload.end || !payload.reason) throw Error('Заполните назначение, основание и допустимый период.');
          const view = await api('/api/access/preview', 'POST', payload);
          if (!still()) return;
          preview(view, payload);
        }
      );
    }
    function preview(view, payload) {
      const title = heading('Предпросмотр назначения'), card = h('article', null, 'access-record');
      card.append(msg('Предпросмотр не создаёт право доступа.'));
      listOf(card, payload, ['login', 'role', 'scope_kind', 'scope_id', 'start', 'end', 'approve', 'reason']);
      listOf(card, view, ['operations', 'fields', 'expiry']);
      if (Array.isArray(view.technical_matches)) {
        const list = h('div', null, 'access-list');
        list.append(h('h3', 'Совпадения по техническим ID'));
        for (const r of view.technical_matches) {
          if (typeof r === 'number' || typeof r === 'string') list.append(h('p', 'ID ' + String(r))); else if (r && typeof r === 'object') list.append(h('p', r.reg != null ? 'Реестр №' + String(r.reg) + ' · карточка №' + String(r.id): techName(r.kind ?? r.scope_kind, scopeId(r))));
        }
        card.append(list);
      }
      if (Array.isArray(view.details)) for (const d of view.details) if (typeof d === 'string') card.append(h('p', d));
      if (view.details && typeof view.details === 'object' && !Array.isArray(view.details)) listOf(card, view.details, ['overlapping_appointment_ids', 'start', 'end']);
      if (!view.valid) card.append(msg('Назначение не прошло проверку.', true));
      if (model.competencies) card.append(msg('Предпросмотр технических прав не создаёт должностную компетенцию или юридическую подпись.'));
      if (view.requires_approval) card.append(msg('Требуется независимое решение Президента. До решения права доступа не расширяются.'));
      const actions = h('div', null, 'access-toolbar'), feedback = h('div');
      actions.append(btn('Вернуться к форме', () => assignmentForm(payload)));
      if (view.valid === true) {
        let b = btn(
          view.requires_approval ? 'Запросить доступ к реестру': 'Оформить назначение',
          async() => {
            if (b.disabled || !live()) return;
            b.disabled = true;
            const stamp = revision;
            try {
              await api('/api/access/grant', 'POST', {...payload});
              if (stamp === revision && live()) {
                tell(view.requires_approval ? 'Запрос направлен на подтверждение.': 'Назначение оформлено.');
                await reload(view.requires_approval ? 'Подтверждения': 'Назначения');
              }
            } catch (e) {
              if (stamp === revision && live()) {
                if (part5 && [401, 403, 404].includes(Number(e?.status))) {
                  tell('Доступ или операция изменились. Несохранённый ввод очищен.', true);
                  await reload(currentTab);
                } else feedback.replaceChildren(msg(err(e), true));
              }
            } finally {
              b.disabled = false;
            }
          },
          'primary'
        );
        actions.append(b);
      }
      show(title, card, feedback, actions);
      if (part5) guard.hold();
      title.focus();
    }
    function substituteForm(a) {
      const z = newForm('Временное замещение', 'Замещение наследует только область и разрешения исходного назначения, не может выходить за его период.');
      const login = choice('login', [['', 'Выберите сотрудника'], ...staff().filter(x => x.login !== a.login).map(x => [x.login, x.login])], ''),
        [sl, start] = field('start', 'Начало', 'datetime-local', true, localInput(Date.now())),
        [el, end] = field('end', 'Окончание', 'datetime-local', true, a.end ? localInput(a.end): localInput(Date.now() + 86400000));
      login.required = true;
      z.grid.append(labeled('Замещающий сотрудник *', login), sl, el);
      const save = finish(z, 'Выдать замещение', 'Назначения');
      bind(
        z,
        save,
        still => send('/api/access/substitute', {id: a.id, login: login.value, start: toISO(start.value), end: toISO(end.value), reason: z.reason.value.trim()}, 'Назначения', still)
      );
    }
    function taskForm() {
      const z = newForm('Новое учебное поручение', 'Привязка только по техническому идентификатору карточки. Срок и ответственный сохраняются.');
      const [tl, title] = field('title', 'Учебное поручение'),
        kind = choice('reg', [['1', 'Организации'], ['4', 'Договоры'], ['5', 'Объекты']], '1'),
        id = choice('entry_id', [], ''),
        owner = choice('owner', [['', 'Выберите сотрудника'], ...staff().map(a => [a.login, a.login])], ''),
        [dl, due] = field('due', 'Срок', 'date');
      function redraw() {
        const k = ({'1': 'organization', '4': 'contract', '5': 'object'})[kind.value];
        id.replaceChildren();
        for (const [v, t] of [['', 'Выберите карточку'], ...(model.scope_options || []).filter(x => x.kind === k).map(x => [scopeId(x), techName(x.kind, scopeId(x))])]) {
          let o = h('option', t);
          o.value = String(v);
          id.append(o);
        }
        id.value = '';
      }
      kind.addEventListener('change', redraw);
      redraw();
      owner.required = id.required = true;
      add(z.grid, tl, labeled('Реестр *', kind), labeled('Техническая карточка *', id), labeled('Ответственный *', owner), dl);
      const save = finish(z, 'Создать поручение', 'Поручения и передача');
      bind(
        z,
        save,
        still => send(
          '/api/access/tasks',
          {
            reg: Number(kind.value),
            entry_id: Number(id.value),
            owner: owner.value,
            title: title.value.trim(),
            due: due.value,
            reason: z.reason.value.trim()
          },
          'Поручения и передача',
          still
        )
      );
    }
    function transferForm() {
      const z = newForm('Передача открытых поручений', 'Выберите прежнего, нового ответственного и конкретные открытые поручения. Передача не расширяет назначения автоматически и требует решения и приёма.');
      const owners = [...new Set((model.tasks || []).filter(t => t.state === 'open').map(t => t.owner))],
        from = choice('from', [['', 'Кто передаёт'], ...owners.map(x => [x, x])], ''),
        to = choice('to', [['', 'Кто принимает'], ...staff().map(a => [a.login, a.login])], ''),
        tasks = h('div', null, 'access-list');
      let choices = [];
      function draw() {
        choices = [];
        tasks.replaceChildren(h('h3', 'Открытые поручения'));
        for (const t of (model.tasks || []).filter(x => x.state === 'open' && x.owner === from.value)) {
          let box = h('input');
          box.type = 'checkbox';
          box.name = 'task_ids';
          box.value = String(t.id);
          choices.push(box);
          tasks.append(add(h('label', `№${t.id} · ${t.title} · срок ${display(t.due)}`, 'access-task-choice'), box));
        }
        if (!choices.length) tasks.append(msg('Нет открытых поручений выбранного ответственного.'));
      }
      from.addEventListener('change', draw);
      draw();
      from.required = to.required = true;
      add(z.grid, labeled('Прежний ответственный *', from), labeled('Новый ответственный *', to), tasks);
      const save = finish(z, 'Направить на подтверждение', 'Поручения и передача');
      bind(
        z,
        save,
        still => {
          const ids = choices.filter(x => x.checked).map(x => Number(x.value));
          if (!from.value || !to.value || from.value === to.value || !ids.length) throw Error('Укажите разных ответственных и выберите открытые поручения.');
          return send('/api/access/transfers', {from: from.value, to: to.value, task_ids: ids, reason: z.reason.value.trim()}, 'Поручения и передача', still);
        }
      );
    }
    await reload();
  }
  window.AccessUI = Object.freeze({render});
})();
