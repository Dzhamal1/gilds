/* Часть 8: портфель КАУ. Состав записей, разрешённые поля и возможности получаются из профильного API. */
(function() {
  'use strict';
  const BASE = '/api/portfolio8',
    TYPES = {'portfolio8-contracts': 'contracts', 'portfolio8-objects': 'objects', 'portfolio8-parties': 'parties'};
  const TITLES = {contracts: 'Портфель договоров', objects: 'Портфель объектов', parties: 'Заказчики и участники'};
  const h = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n
  },
    add = (p, ...xs) => {
      p.append(...xs);
      return p
    };
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k), idOK = v => Number.isSafeInteger(Number(v)) && Number(v) > 0;
  const array = x => Array.isArray(x) ? x: [], clean = v => String(v ?? '').trim();
  const btn = (text, action, cls = 'secondary') => {
    let b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b
  };
  const heading = (text, type = 'h2') => {
    const n = h(type, text);
    n.tabIndex = -1;
    return n
  };
  const msg = (text, bad = false) => {
    const n = h('p', text, 'p8-message' + (bad ? ' p8-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n
  };
  const label = (s, n) => add(h('label', s), n);
  const field = (name, type = 'text', value = '', required = false) => {
    let n = h(type === 'textarea' ? 'textarea': 'input');
    n.name = name;
    if (type !== 'textarea') n.type = type; else n.rows = 3;
    n.value = value ?? '';
    n.required = required;
    return n
  };
  function select(name, choices, value = '') {
    const n = h('select');
    n.name = name;
    for (const [v, t] of choices) {
      const o = h('option', t);
      o.value = String(v);
      n.append(o)
    }
    n.value = String(value ?? '');
    return n
  }
  const words = {
    draft: 'Черновик',
    submitted: 'На проверке',
    returned: 'Возвращено',
    confirmed: 'Подтверждено',
    archived: 'Архив',
    pending: 'На рассмотрении',
    rejected: 'Отклонено',
    unknown: 'Неизвестно',
    missing: 'Отсутствует',
    conflict: 'Противоречие',
    available: 'В наличии',
    not_applicable: 'Не применяется',
    organization: 'Организация',
    specialist: 'Специалист НРС',
    laboratory: 'Лаборатория',
    '44fz': '44-ФЗ',
    '223fz': '223-ФЗ',
    mkd: 'Капремонт МКД',
    other: 'Иной режим',
    same: 'Совпадает',
    different: 'Отличается',
    customer: 'Заказчик',
    technical_customer: 'Технический заказчик',
    developer: 'Застройщик',
    contractor: 'Подрядчик',
    subcontractor: 'Субподрядчик',
    nrs: 'Специалист НРС',
    facts: 'Уточнение сведений',
    party_link: 'Связь со стороной',
    repeat: 'Повторная закупка',
    checklist: 'Чек-лист',
    link: 'Связать',
    unlink: 'Завершить связь',
    create: 'Создание',
    review: 'Рассмотрение',
    confirm: 'Подтверждение',
    return: 'Возврат',
    reject: 'Отклонение',
    revise: 'Доработка',
    confirm_change: 'Подтверждение уточнения'
  };
  const labels = {
    procurement_number: 'Номер закупки',
    ikz: 'ИКЗ',
    regime: 'Режим закупки',
    volume: 'Текущий объём',
    original_volume: 'Исходный объём',
    stages: 'Этапы исполнения',
    treasury: 'Казначейское сопровождение',
    security: 'Обеспечение',
    kf_odo: 'Факт КФ ОДО',
    acceptance: 'Приёмка',
    execution: 'Исполнение',
    termination: 'Расторжение',
    claims: 'Претензии',
    lawsuits: 'Судебные дела',
    rnp: 'Сведения о РНП',
    bankruptcy: 'Сведения о банкротстве',
    kf_threat: 'Угроза КФ',
    obligations: 'Обязательства, RUB',
    limit: 'Проверенный лимит, RUB',
    schedule: 'График',
    psd: 'ПСД',
    estimate: 'Сметы',
    pos: 'ПОС',
    ppr: 'ППР',
    technical: 'Технические сведения',
    journal: 'Журнал работ',
    monthly_report: 'Ежемесячные сведения',
    nrs: 'НРС',
    laboratory: 'Лаборатории',
    number: 'Номер договора',
    date: 'Дата договора',
    subject: 'Предмет',
    customer: 'Заказчик (исходная карточка)',
    customer_inn: 'ИНН заказчика',
    source: 'Источник',
    external_id: 'Ключ источника',
    eis_id: 'ID ЕИС',
    price: 'Цена',
    original_price: 'Исходная цена',
    currency: 'Валюта',
    start: 'Начало',
    end: 'Окончание',
    advance: 'Аванс',
    execution_status: 'Состояние исполнения',
    responsible: 'Ответственный',
    organization: 'Организация (ID)',
    address: 'Адрес',
    region: 'Регион',
    work_type: 'Вид работ',
    object_type: 'Вид объекта',
    object_code: 'Код объекта',
    technical_customer: 'Технический заказчик',
    contractor: 'Подрядчик',
    status: 'Состояние',
    title: 'Наименование',
    inn: 'ИНН',
    registry_number: 'Реестровый номер',
    kind: 'Тип стороны',
    entry_id: 'Карточка-источник',
    evidence: 'Доказательство / ссылка на материал',
    reason: 'Основание',
    verified_at: 'Дата подтверждения',
    actor: 'Автор',
    reviewer: 'Рассмотрел',
    review_reason: 'Основание решения',
    review_stamp: 'Дата решения',
    created_at: 'Создано',
    state: 'Состояние',
    version: 'Версия портфеля',
    base_version: 'Версия основной карточки',
    workflow: 'Состояние основной карточки',
    quality: 'Качество сведений',
    observed_at: 'Дата проверки',
    confirmed_at: 'Дата подтверждения',
    stamp: 'Дата',
    relation_type: 'Тип связи',
    party_id: 'Сторона (ID)',
    previous_id: 'Предыдущий договор (ID)',
    action: 'Действие',
    template_version: 'Версия шаблона',
    started: 'Начало связи',
    ended: 'Завершение связи'
  };
  const CONTRACT = [
    'procurement_number',
    'ikz',
    'regime',
    'volume',
    'original_volume',
    'stages',
    'treasury',
    'security',
    'kf_odo',
    'acceptance',
    'execution',
    'termination',
    'claims',
    'lawsuits',
    'rnp',
    'bankruptcy',
    'kf_threat',
    'obligations',
    'limit'
  ];
  const OBJECT = ['schedule', 'psd', 'estimate', 'pos', 'ppr', 'technical', 'journal', 'monthly_report'];
  const CHECK = ['psd', 'estimate', 'pos', 'ppr', 'schedule', 'technical', 'nrs', 'laboratory', 'journal', 'monthly_report'];
  const BOOL = new Set(['claims', 'lawsuits', 'rnp', 'bankruptcy', 'kf_threat', 'kf_odo']);
  const MONEY = new Set(['obligations', 'limit']);
  const VOLUME = new Set(['volume', 'original_volume']);
  const STAGES = new Set(['stages', 'schedule']);
  const COMMON = ['source', 'external_id', 'observed_at', 'evidence'];
  const QUALITY = [['confirmed', 'Подтверждено'], ['unknown', 'Неизвестно'], ['missing', 'Отсутствует'], ['conflict', 'Противоречие']];
  const CHECK_STATES = [
    ['unknown', 'Неизвестно'],
    ['available', 'В наличии'],
    ['missing', 'Отсутствует'],
    ['conflict', 'Противоречие'],
    ['not_applicable', 'Не применяется']
  ];
  const WORKFLOW = [
    ['all', 'Все состояния'],
    ['confirmed', 'Подтверждённые'],
    ['draft', 'Черновики'],
    ['submitted', 'На проверке'],
    ['returned', 'Возвращённые'],
    ['archived', 'Архив']
  ];
  const REGIME = [['all', 'Все режимы'], ['44fz', '44-ФЗ'], ['223fz', '223-ФЗ'], ['mkd', 'Капремонт МКД'], ['other', 'Иной режим'], ['unknown', 'Не подтверждён']];
  const RELATIONS = {
    contracts: ['customer', 'technical_customer', 'contractor', 'subcontractor', 'nrs', 'laboratory'],
    objects: ['customer', 'technical_customer', 'developer', 'contractor', 'subcontractor', 'nrs', 'laboratory']
  };
  const format = v => {
    if (v === null || v === undefined || v === '') return 'Нет сведений';
    if (typeof v === 'boolean') return v ? 'Да': 'Нет';
    if (Array.isArray(v)) return v.length ? v.map(x => typeof x === 'object' ? (x.title ? `${x.title} · ${x.start || '—'} – ${x.end || '—'}${x.volume ? ' · ' + format(x.volume): ''}`: format(x)): format(x)).join('; '): 'Нет записей';
    if (typeof v === 'object' && own(v, 'amount') && own(v, 'unit')) return String(v.amount) + ' ' + String(v.unit);
    if (typeof v === 'object') return 'Сведения в карточке';
    return own(words, v) ? words[v]: String(v)
  };
  function info(data, keys) {
    const n = h('dl', null, 'p8-fields');
    for (const k of keys) if (own(data, k)) add(n, h('dt', labels[k] || k), h('dd', format(data[k])));
    return n
  }
  const col = (label, value, extra = {}) => ({label, value, sort: false, format, ...extra});
  function table(rows, defs, opts = {}) {
    return window.RegistryTable.table(rows, defs, {
      name: opts.name || 'Записи',
      open: opts.open,
      total: opts.total,
      empty: opts.empty || 'Нет доступных записей.',
      format, view: opts.view, selection: opts.selection
    })
  }
  function proofInfo(x) {
    return info(x, [...COMMON, 'quality', 'version', 'base_version', 'confirmed_at'])
  }
  function exactDecimal(v, places = 6) {
    const s = clean(v);
    if (!new RegExp('^\\d+(?:\\.\\d{1,' + places + '})?$').test(s)) throw Error('Введите неотрицательное точное число с точкой и не более ' + places + ' знаков после неё.');
    return s
  }
  function choiceValue(n) {
    if (!clean(n.value)) throw Error('Выберите значение.');
    return n.value;
  }
  function required(n, name) {
    const v = clean(n.value);
    if (!v) throw Error('Заполните «' + name + '».');
    return v
  }
  function proofFields(grid, prefix = '', initial = {}) {
    const fields = {};
    for (const k of COMMON) {
      const n = field(prefix + k, k === 'observed_at' ? 'date': k === 'evidence' ? 'textarea': 'text', initial?.[k] ?? '');
      n.maxLength = k === 'evidence' ? 2000: k === 'external_id' ? 200: 500;
      fields[k] = n;
      grid.append(label(labels[k], n))
    }
    return fields
  }
  function proofValue(fields, optional = false) {
    const out = Object.fromEntries(COMMON.map(k => [k, clean(fields[k].value) || null]));
    if (optional && COMMON.every(k => out[k] === null)) return out;
    for (const k of COMMON) if (out[k] === null) throw Error('Укажите «' + labels[k] + '» или оставьте весь источник пустым только для неизвестного состояния.');
    return out
  }
  function choicePairs(values) {
    return values.map(x => [x, words[x] || x])
  }

  // Повторное подключение в тот же контейнер аннулирует предыдущий набор ответов.
  const mounts = new WeakMap();
  async function render(root, options = {}) {
    const generation = {};
    mounts.set(root, generation);
    const {api, role, section, notify, navigate, registerDirty, isActive, initialId, initialFilter, orgId, onNavigate} = options;
    const type = TYPES[section];
    const live = () => mounts.get(root) === generation && root.isConnected !== false && (typeof isActive !== 'function' || isActive());
    const tell = (m, b = false) => {
      if (live()) notify?.(m, b)
    };
    if (!type || !['kau', 'president'].includes(role)) {
      root.replaceChildren(msg('Портфель КАУ недоступен для текущей роли.', true));
      return;
    }
    const store = options.viewState || {}, key = 'p8:' + type + ':' + (idOK(orgId) ? orgId: 'all');
    const state = store[key] || (store[key] = {q: '', workflow: 'all', regime: 'all', sort: 'id', order: 'asc', offset: 0});
    const tableView = window.RegistryTable?.view(options, key);
    if (initialFilter !== undefined) {
      state.q = '';
      state.offset = 0;
      state.workflow = WORKFLOW.some(x => x[0] === initialFilter) ? initialFilter: 'all';
      state.regime = REGIME.some(x => x[0] === initialFilter) ? initialFilter: 'all'
    }
    let rev = 0, dirty = false, guard = null;
    const clear = () => {
      dirty = false;
      guard = null;
      if (live()) registerDirty?.(null)
    };
    function canLeave(opts = {}) {
      if (!live()) return false;
      if (!dirty) return true;
      if (typeof window.confirm === 'function' && !window.confirm('Есть несохранённые изменения. Покинуть форму?')) return false;
      if (opts.clear !== false) clear();
      return true;
    }
    function watch(f) {
      dirty = false;
      guard = opts => canLeave(opts || {});
      guard.isDirty = () => dirty;
      registerDirty?.(guard);
      f.addEventListener('input', () => {
        dirty = true
      });
      f.addEventListener('change', () => {
        dirty = true
      });
    }
    function paint(...xs) {
      if (!live()) return;
      rev++;
      root.replaceChildren(add(h('div', null, 'p8-view'), ...xs))
    }
    function failure(e, retry) {
      if (!live()) return;
      clear();
      paint(msg(e?.message || 'Не удалось загрузить запись.', true), btn('Повторить', retry));
    }
    const path = (kind, id) => BASE + '/' + kind + (idOK(id) ? '/' + Number(id): '');
    const go = (target, id) => {
      if (!live()) return;
      return navigate?.(target, id)
    };
    const writable = d => role === 'kau' && d?.capabilities?.propose === true;
    function current(id, title = '') {
      if (live()) onNavigate?.(id ?? null, title)
    }
    async function list() {
      if (!canLeave()) return;
      clear();
      paint(msg('Загрузка реестра…'));
      const seq = rev;
      current(null);
      let query = new URLSearchParams();
      query.set('q', state.q || '');
      query.set('limit', '25');
      query.set('offset', String(state.offset || 0));
      if (type !== 'parties') {
        query.set('workflow', state.workflow || 'all');
        query.set('regime', state.regime || 'all');
        query.set('sort', state.sort || 'id');
        query.set('order', state.order || 'asc');
        if (idOK(orgId)) query.set('org', String(orgId));
      }
      try {
        const d = await api(path(type) + '?' + query.toString(), 'GET');
        if (seq !== rev || !live()) return;
        if (Number.isSafeInteger(d?.total) && state.offset > 0 && state.offset >= d.total) {
          state.offset = Math.max(0, Math.floor((d.total - 1) / 25) * 25);
          return list();
        }
        const title = heading(TITLES[type]),
          f = h('form', null, 'p8-filter'),
          q = field('q', 'search', state.q),
          workflow = select('workflow', WORKFLOW, state.workflow),
          regime = select('regime', REGIME, state.regime),
          sort = select(
            'sort',
            [
              ['id', 'По номеру карточки'],
              ['title', 'По наименованию'],
              ...(type === 'contracts' ? [['number', 'По номеру договора'], ['procurement_number', 'По номеру закупки']]: [])
            ],
            state.sort
          ),
          order = select('order', [['asc', 'По возрастанию'], ['desc', 'По убыванию']], state.order);
        q.placeholder = type === 'parties' ? 'Наименование, ИНН или ключ источника': 'Номер, ИКЗ, заказчик, адрес или наименование';
        q.maxLength = 500;
        f.append(label('Поиск', q));
        if (type !== 'parties') {
          f.append(label('Состояние', workflow));
          if (type === 'contracts') f.append(label('Режим закупки', regime));
          f.append(label('Сортировка всего реестра', sort), label('Порядок', order));
        }
        const submit = h('button', 'Применить', 'primary');
        submit.type = 'submit';
        f.append(add(h('div', null, 'p8-actions'), submit, btn('Очистить', () => {
          Object.assign(state, {q: '', workflow: 'all', regime: 'all', sort: 'id', order: 'asc', offset: 0});
          return list()
        })));
        f.addEventListener('submit', e => {
          e.preventDefault();
          Object.assign(state, {
            q: clean(q.value),
            workflow: workflow.value,
            regime: type === 'contracts' ? regime.value: 'all',
            sort: sort.value,
            order: order.value,
            offset: 0
          });
          return list()
        });
        const rows = array(d?.items).filter(x => idOK(x.id)),
          total = Number.isSafeInteger(d?.total) && d.total >= 0 ? d.total: null,
          defs = [col('Наименование', x => x.title || 'Карточка №' + x.id)];
        if (type === 'contracts') defs.push(
          col('Номер договора', x => x.number),
          col('Номер закупки', x => x.procurement_number),
          col('ИКЗ', x => x.ikz),
          col('Заказчик', x => x.typed_customer?.title ? x.typed_customer.title + (x.typed_customer.inn ? ' · ' + x.typed_customer.inn: ''): x.customer),
          col('Режим', x => x.regime),
          col('Состояние', x => x.workflow),
          col('Качество', x => x.quality)
        );
        else if (type === 'objects') defs.push(col('Адрес', x => x.address), col('Состояние', x => x.workflow), col('Качество', x => x.quality)); else defs.push(col('Тип стороны', x => x.kind), col('ИНН', x => x.inn), col('Реестровый номер', x => x.registry_number), col('Состояние', x => x.state));
        const offset = Number.isSafeInteger(d?.offset) ? d.offset: state.offset,
          summary = msg(total === null ? 'Количество недоступно': rows.length ? `${offset + 1}–${offset + rows.length} из ${total}`: `Доступные записи: ${total}`),
          previous = btn('Предыдущая страница', () => {
            state.offset = Math.max(0, offset - 25);
            return list()
          }),
          next = btn('Следующая страница', () => {
            state.offset = offset + 25;
            return list()
          });
        previous.disabled = offset <= 0;
        next.disabled = total === null ? rows.length < 25: offset + 25 >= total;
        const surface = add(
          h('section', null, 'p8-surface'),
          f,
          summary,
          table(rows, defs, {name: TITLES[type], open: x => open(x.id), empty: 'Нет доступных записей по заданной выборке.', view: tableView, selection: [state.q, state.workflow, state.regime, state.sort, state.order, offset]}),
          add(h('div', null, 'p8-pagination'), previous, next)
        );
        if (type === 'parties') surface.append(h('p', 'Стороны сортируются сервером по наименованию. Новую сторону регистрируют из подтверждённой карточки договора или объекта с доступным действием.', 'muted'));
        paint(title, surface);
        title.focus();
      } catch (e) {
        if (seq === rev && live()) failure(e, list)
      }
    }
    async function open(id, tab) {
      if (!idOK(id) || !canLeave()) return;
      clear();
      paint(msg('Загрузка карточки…'));
      const seq = rev;
      try {
        const d = await api(path(type, id), 'GET');
        if (seq !== rev || !live()) return;
        if (type === 'parties') partyDetail(d, tab); else detail(d, tab)
      } catch (e) {
        if (seq === rev && live()) failure(e, () => open(id, tab))
      }
    }
    function tabFrame(d, tabs, selected, draw, topActions = []) {
      if (!live()) return;
      const top = h('div', null, 'p8-detail-head'), title = heading(d.title || 'Карточка №' + d.id), line = h('div', null, 'p8-meta');
      line.append(h('span', 'ID ' + d.id), h('span', format(d.workflow ?? d.state), 'p8-status'), h('span', 'Версия ' + format(d.version)));
      if (own(d, 'base_version')) line.append(h('span', 'Основная карточка: версия ' + format(d.base_version)));
      top.append(add(h('div'), btn('К списку', list, 'linkbutton'), title, line), add(h('div', null, 'p8-actions'), ...topActions));
      const bar = h('div', null, 'p8-tabs');
      bar.setAttribute('role', 'tablist');
      bar.setAttribute('aria-label', 'Разделы карточки');
      const panel = h('section', null, 'p8-surface p8-tabpanel');
      panel.id = 'p8-tabpanel';
      panel.setAttribute('role', 'tabpanel');
      const chosen = tabs.includes(selected) ? selected: tabs[0];
      const buttons = [];
      tabs.forEach((s, i) => {
        const b = btn(s, () => draw(s, true), 'p8-tab');
        b.setAttribute('role', 'tab');
        b.setAttribute('aria-selected', String(s === chosen));
        b.setAttribute('aria-controls', 'p8-tabpanel');
        b.tabIndex = s === chosen ? 0: -1;
        b.id = 'p8-tab-' + i;
        b.addEventListener('keydown', e => {
          const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End'];
          if (!keys.includes(e.key)) return;
          e.preventDefault();
          const n = e.key === 'Home' ? 0: e.key === 'End' ? tabs.length - 1: (i + (e.key === 'ArrowRight' ? 1: -1) + tabs.length) % tabs.length;
          draw(tabs[n], true)
        });
        buttons.push(b);
        bar.append(b)
      });
      panel.setAttribute('aria-labelledby', 'p8-tab-' + tabs.indexOf(chosen));
      paint(top, bar, panel);
      current(d.id, d.title);
      return {panel, title, buttons, chosen};
    }
    function detail(d, tab = 'Основные сведения', focusTab = false) {
      clear();
      const tabs = ['Основные сведения', 'Проверенные факты', 'Стороны', type === 'contracts' ? 'Сравнение': 'Чек-лист', 'Предложения', 'История'];
      const topActions = [btn(type === 'contracts' ? 'Открыть договор': 'Открыть объект', () => go(type, d.id))];
      const frame = tabFrame(d, tabs, tab, (s, f) => detail(d, s, f), topActions);
      if (!frame) return;
      const {panel, chosen} = frame;
      if (focusTab) frame.buttons[tabs.indexOf(chosen)].focus(); else frame.title.focus();
      if (chosen === 'Основные сведения') {
        panel.append(
          h('h3', 'Основная карточка'),
          info(d, ['workflow', 'quality', 'version', 'base_version']),
          info(d.core || {}, type === 'contracts' ? [
            'number',
            'date',
            'subject',
            'organization',
            'customer',
            'customer_inn',
            'source',
            'external_id',
            'eis_id',
            'price',
            'currency',
            'start',
            'end',
            'advance',
            'execution_status',
            'responsible'
          ]: [
            'organization',
            'address',
            'region',
            'work_type',
            'object_type',
            'object_code',
            'technical_customer',
            'contractor',
            'start',
            'end',
            'source',
            'external_id',
            'status',
            'responsible'
          ])
        );
        if (!Object.keys(d.core || {}).length) panel.append(msg('Подтверждённые основные сведения недоступны.'));
        if (idOK(d.core?.organization)) panel.append(btn('Открыть организацию', () => go('organizations', d.core.organization)));
        panel.append(h('p', 'Основные условия и значимые изменения сохраняются в исходном реестре. Здесь фиксируются проверенные дополнительные сведения.', 'muted'));
      }
      else if (chosen === 'Проверенные факты') factsTab(panel, d); else if (chosen === 'Стороны') partiesTab(panel, d); else if (chosen === 'Сравнение') compareTab(panel, d); else if (chosen === 'Чек-лист') checklistTab(panel, d); else if (chosen === 'Предложения') requestsTab(panel, d); else historyTab(panel, d);
    }
    function factsTab(p, d) {
      p.append(h('h3', 'Дополнительные факты'), h('p', 'Отсутствие сведений или материалов не означает нарушение. Подтверждение факта требует отдельной проверки.', 'muted'));
      const rows = (type === 'contracts' ? CONTRACT: OBJECT).map(k => ({field: k, record: d.facts?.[k]}));
      const defs = [
        col('Сведения', x => labels[x.field]),
        col('Значение', x => x.record ? x.record.value: null),
        col('Качество', x => x.record?.quality || 'Сведения не внесены'),
        col('Источник', x => x.record?.source),
        col('Ключ', x => x.record?.external_id),
        col('Дата проверки', x => x.record?.observed_at),
        col('Доказательство', x => x.record?.evidence),
        col('Версия', x => x.record?.version)
      ];
      if (writable(d)) defs.push({
        label: 'Действие',
        sort: false,
        render: x => btn(x.record ? 'Уточнить': 'Предложить', () => factForm(d, x.field), 'linkbutton')
      });
      p.append(table(rows, defs, {name: 'Проверенные факты'}))
    }
    function partiesTab(p, d) {
      p.append(h('h3', 'Типизированные связи'));
      if (writable(d)) p.append(add(h('div', null, 'p8-actions'), btn('Связать сторону', () => linkForm(d), 'primary'), btn('Зарегистрировать сторону', () => createParty(d))));
      const defs = [
        col('Сторона', x => x.party?.title || 'Сторона №' + x.party_id),
        col('Тип связи', x => x.relation_type),
        col('ИНН', x => x.party?.inn),
        col('Источник', x => x.source),
        col('Дата проверки', x => x.observed_at),
        col('Доказательство', x => x.evidence),
        col('Версия связи', x => x.version)
      ];
      if (writable(d)) defs.push({label: 'Действие', sort: false, render: x => btn('Предложить завершение связи', () => linkForm(d, x), 'linkbutton')});
      p.append(table(array(d.parties), defs, {
        name: 'Стороны',
        open: x => go('portfolio8-parties', x.party_id),
        empty: 'Нет доступных подтверждённых типизированных связей.'
      }))
    }
    async function compareTab(p, d) {
      p.append(h('h3', 'Сопоставление условий'), msg('Загрузка подтверждённых условий…'));
      const seq = rev;
      try {
        const result = await api(path(type, d.id) + '/compare', 'GET');
        if (seq !== rev || !live()) return;
        p.replaceChildren(h('h3', 'Исходные и текущие условия'));
        const fields = ['price', 'start', 'end', 'volume', 'source', 'external_id', 'procurement_number', 'ikz', 'regime'];
        const compareRows = fields.map(k => ({field: k, before: result.original?.[k], now: result.current?.[k], difference: result.difference?.[k]}));
        const defs = [
          col('Показатель', x => labels[x.field]),
          col('Исходные', x => x.before),
          col('Текущие', x => x.now),
          col('Разница', x => x.difference === null || x.difference === undefined ? 'Нет сопоставимых данных': (['start', 'end'].includes(x.field) ? String(x.difference) + ' дн.': x.difference))
        ];
        p.append(table(compareRows, defs, {name: 'Исходные и текущие условия'}));
        p.append(h('h3', 'Предыдущая и повторная закупка'));
        if (writable(d)) p.append(btn('Предложить связь повторной закупки', () => repeatForm(d), 'primary'));
        if (!result.previous) p.append(msg('Нет доступной подтверждённой предыдущей закупки.')); else {
          const pr = result.previous;
          p.append(
            btn(pr.title || 'Предыдущий договор №' + pr.id, () => open(pr.id, 'Сравнение'), 'linkbutton'),
            proofInfo(pr.relation || {}),
            table(
              fields.map(k => ({field: k, before: pr.current?.[k], now: result.current?.[k], difference: pr.difference?.[k]})),
              [col('Показатель', x => labels[x.field]), col('Предыдущая закупка', x => x.before), defs[2], defs[3]],
              {name: 'Предыдущая и повторная закупка'}
            )
          )
        }
        for (const note of array(result.notes)) p.append(h('p', note, 'muted'));
      } catch (e) {
        if (seq === rev && live()) {
          p.replaceChildren(msg(e?.message || 'Не удалось загрузить сравнение.', true), btn('Повторить', () => detail(d, 'Сравнение')));
          if ([401, 403, 404].includes(e?.status)) await probeScope(d)
        }
      }
    }
    function checklistTab(p, d) {
      const c = d.checklist;
      p.append(h('h3', 'Экспресс-чек-лист подготовки объекта'), h('p', 'Чек-лист фиксирует наличие и качество сведений. Отсутствие не считается нарушением.', 'muted'));
      if (c) {
        const n = h('div', null, 'p8-meta');
        n.append(h('span', 'Версия ' + c.version), h('span', 'Шаблон ' + c.template_version));
        for (const [k, l] of CHECK_STATES) if (own(c.counts, k)) n.append(h('span', l + ': ' + format(c.counts[k])));
        p.append(n)
      } else p.append(msg('Чек-лист ещё не подтверждён.'));
      if (writable(d)) p.append(btn('Предложить чек-лист', () => checklistForm(d), 'primary'));
      p.append(table(
        CHECK.map(k => ({field: k, record: c?.items?.[k]})),
        [
          col('Материал', x => labels[x.field]),
          col('Состояние', x => x.record?.state || 'unknown'),
          col('Источник', x => x.record?.source),
          col('Дата проверки', x => x.record?.observed_at),
          col('Доказательство', x => x.record?.evidence)
        ],
        {name: 'Чек-лист'}
      ))
    }
    function requestsTab(p, d) {
      p.append(h('h3', 'Предложения и согласования'));
      p.append(table(
        array(d.requests),
        [
          col('Предложение', x => 'Предложение №' + x.id),
          col('Вид', x => x.kind),
          col('Состояние', x => x.state),
          col('Автор', x => x.actor),
          col('Дата', x => x.stamp),
          col('Основание', x => x.reason)
        ],
        {name: 'Предложения', open: x => requestDetail(d, x), empty: 'Нет доступных предложений.'}
      ))
    }
    function requestChanges(p, r) {
      const v = r.changes || {};
      if (r.kind === 'facts') {
        for (const [k, x] of Object.entries(v)) if (own(labels, k) && x) {
          p.append(h('h3', labels[k]), h('p', 'Предлагаемое значение: ' + format(x.value)), proofInfo(x))
        }
      } else if (r.kind === 'party_link') p.append(info(v, ['action', 'relation_type', 'party_id', ...COMMON])); else if (r.kind === 'repeat') p.append(info(v, ['previous_id', ...COMMON])); else if (r.kind === 'checklist') {
        p.append(info(v, ['template_version']), table(
          CHECK.filter(k => own(v.items, k)).map(k => ({field: k, record: v.items[k]})),
          [
            col('Материал', x => labels[x.field]),
            col('Состояние', x => x.record.state),
            col('Источник', x => x.record.source),
            col('Доказательство', x => x.record.evidence)
          ],
          {name: 'Изменения чек-листа'}
        ))
      }
    }
    function requestDetail(d, r) {
      clear();
      const title = heading('Предложение №' + r.id),
        p = add(
          h('section', null, 'p8-surface'),
          h('p', 'Вид предложения: ' + format(r.kind)),
          info(r, ['state', 'version', 'base_version', 'actor', 'stamp', 'reason', 'reviewer', 'review_reason', 'review_stamp'])
        );
      requestChanges(p, r);
      if (role === 'kau' && d.capabilities?.review === true && r.can_review === true) p.append(reviewButtons(action => reviewForm(d, r, action, false))); else if (r.state === 'pending') p.append(h('p', 'Подтверждение недоступно: требуется независимое полномочие и актуальная версия.', 'muted'));
      paint(btn('К предложениям', () => detail(d, 'Предложения'), 'linkbutton'), title, p);
      title.focus()
    }
    function historyTab(p, d) {
      p.append(
        h('h3', 'Версии проверенных фактов'),
        table(
          array(d.fact_history),
          [
            col('Поле', x => labels[x.field]),
            col('Значение', x => x.value),
            col('Качество', x => x.quality),
            col('Версия', x => x.version),
            col('Источник', x => x.source),
            col('Доказательство', x => x.evidence),
            col('Дата подтверждения', x => x.confirmed_at)
          ],
          {name: 'История фактов'}
        ),
        h('h3', 'История связей'),
        table(
          array(d.party_history),
          [
            col('Сторона', x => x.party?.title),
            col('Тип связи', x => x.relation_type),
            col('Начало', x => x.started),
            col('Завершение', x => x.ended),
            col('Версия связи', x => x.version),
            col('Источник', x => x.source),
            col('Доказательство', x => x.evidence)
          ],
          {name: 'История связей'}
        )
      );
      if (type === 'objects') p.append(h('h3', 'Версии чек-листа'), table(
        array(d.checklist_history),
        [
          col('Версия', x => x.version),
          col('Шаблон', x => x.template_version),
          col('Дата', x => x.stamp),
          col('В наличии', x => x.counts?.available),
          col('Отсутствует', x => x.counts?.missing),
          col('Неизвестно', x => x.counts?.unknown)
        ],
        {name: 'История чек-листа'}
      ))
    }
    function reviewButtons(action) {
      return add(
        h('div', null, 'p8-actions p8-review-actions'),
        btn('Подтвердить', () => action('confirm'), 'primary'),
        btn('Вернуть', () => action('return')),
        btn('Отклонить', () => action('reject'), 'secondary p8-danger')
      )
    }

    function partyDetail(d, tab = 'Основные сведения', focusTab = false) {
      clear();
      const tabs = ['Основные сведения', 'Предложения', 'История'];
      const frame = tabFrame(d, tabs, tab, (s, f) => partyDetail(d, s, f));
      if (!frame) return;
      const p = frame.panel;
      if (focusTab) frame.buttons[tabs.indexOf(frame.chosen)].focus(); else frame.title.focus();
      if (frame.chosen === 'Основные сведения') {
        p.append(h('h3', 'Реквизиты стороны'), info(d, [
          'kind',
          'inn',
          'registry_number',
          'state',
          'source',
          'external_id',
          'entry_id',
          'evidence',
          'reason',
          'verified_at',
          'actor',
          'reviewer',
          'review_reason'
        ]));
        if (role === 'kau' && d.can_propose === true) p.append(btn('Предложить уточнение', () => partyEdit(d, false), 'primary'));
        if (role === 'kau' && d.can_revise === true) p.append(btn('Доработать сторону', () => partyEdit(d, true), 'primary'));
        if (role === 'kau' && d.can_review === true) p.append(reviewButtons(action => reviewForm(d, null, action, true)));
        if (own(d, 'name_candidates')) p.append(
          h('h3', 'Возможные совпадения по названию'),
          h('p', 'Совпадение названия не объединяет записи. Проверьте ИНН и устойчивый ключ источника.', 'muted'),
          table(
            array(d.name_candidates),
            [col('Наименование', x => x.title), col('ИНН', x => x.inn), col('Состояние', x => x.state)],
            {name: 'Кандидаты к сверке', open: x => open(x.id), empty: 'Нет доступных совпадений.'}
          )
        );
      } else if (frame.chosen === 'Предложения') {
        p.append(table(
          array(d.requests),
          [
            col('Предложение', x => 'Предложение №' + x.id),
            col('Состояние', x => x.state),
            col('Автор', x => x.actor),
            col('Основание', x => x.reason),
            col('Доказательство', x => x.evidence)
          ],
          {name: 'Предложения стороны', open: r => partyRequest(d, r)}
        ))
      } else p.append(table(
        array(d.history),
        [
          col('Версия', x => x.version),
          col('Действие', x => x.action),
          col('Автор', x => x.actor),
          col('Дата', x => x.stamp),
          col('Основание', x => x.reason),
          col('Изменения', x => Object.entries(x.changes || {}).filter(([k]) => own(labels, k)).map(([k, v]) => labels[k] + ': ' + format(v.old) + ' → ' + format(v.new)).join('; '))
        ],
        {name: 'История стороны'}
      ))
    }
    function partyRequest(d, r) {
      clear();
      const title = heading('Предложение №' + r.id),
        p = add(
          h('section', null, 'p8-surface'),
          info(r, ['state', 'version', 'actor', 'stamp', 'reason', 'evidence', 'reviewer', 'review_reason']),
          h('h3', 'Предлагаемые реквизиты'),
          info(r.changes || {}, ['title', 'inn', 'registry_number'])
        );
      if (role === 'kau' && r.can_review === true) p.append(reviewButtons(a => reviewForm(d, r, a, true)));
      paint(btn('К предложениям', () => partyDetail(d, 'Предложения'), 'linkbutton'), title, p);
      title.focus()
    }

    function newForm(title, note, back) {
      const t = heading(title),
        f = h('form', null, 'p8-form p8-surface'),
        grid = h('div', null, 'p8-form-grid'),
        feedback = h('div', null, 'p8-feedback'),
        reason = field('reason', 'textarea', '', true);
      reason.maxLength = 2000;
      f.append(h('p', note, 'muted'), grid, label('Основание *', reason), feedback);
      paint(btn('Назад', () => {
        if (canLeave()) back()
      }, 'linkbutton'), t, f);
      watch(f);
      t.focus();
      return {f, grid, feedback, reason, rev};
    }
    async function probeScope(d) {
      if (!live()) return false;
      const seq = rev;
      try {
        const fresh = await api(path(type, d.id), 'GET');
        if (seq !== rev || !live()) return false;
        clear();
        if (type === 'parties') partyDetail(fresh); else detail(fresh);
        tell('Действие недоступно. Карточка обновлена; проверьте полномочия.', true);
        return true
      } catch (e) {
        if (seq === rev && live()) {
          clear();
          paint(msg('Карточка не может быть повторно проверена для активной роли.', true), btn('К списку', list));
          return false
        }
        return false
      }
    }
    function bind(z, title, send, done, probe) {
      const save = h('button', title, 'primary');
      save.type = 'submit';
      z.f.append(add(h('div', null, 'p8-actions'), save));
      let busy = false;
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (busy || z.rev !== rev || !live()) return;
        busy = true;
        save.disabled = true;
        z.feedback.replaceChildren(msg('Сохранение…'));
        try {
          const response = await send(required(z.reason, 'Основание'));
          if (z.rev !== rev || !live()) return;
          clear();
          await done(response);
          tell('Действие зарегистрировано.');
        } catch (e) {
          if (z.rev !== rev || !live()) return;
          z.feedback.replaceChildren(msg(e?.message || 'Действие не выполнено.', true));
          if ([401, 403, 404].includes(e?.status) && probe) await probeScope(probe); else if (e?.status === 409) z.feedback.append(h('p', 'Данные формы сохранены. Вернитесь к карточке, чтобы сверить новую версию.', 'muted'));
        } finally {
          busy = false;
          save.disabled = false
        }
      });
      return save
    }
    function proposed(d, z, kind, changes, tab) {
      bind(
        z,
        'Отправить предложение',
        reason => api(path(type, d.id) + '/propose', 'POST', {version: d.version, base_version: d.base_version, kind, changes: changes(), reason}),
        () => open(d.id, tab || 'Предложения'),
        d
      )
    }
    function stageControl(parent, initial) {
      const wrap = h('div', null, 'p8-stages');
      const rows = [];
      function addRow(item = {}) {
        const line = h('fieldset', null, 'p8-stage'),
          controls = {
            key: field('stage_key', 'text', item.key || ''),
            title: field('stage_title', 'text', item.title || ''),
            start: field('stage_start', 'date', item.start || ''),
            end: field('stage_end', 'date', item.end || ''),
            amount: field('stage_amount', 'text', item.volume?.amount || ''),
            unit: field('stage_unit', 'text', item.volume?.unit || '')
          };
        controls.amount.setAttribute('inputmode', 'decimal');
        const record = {line, controls};
        rows.push(record);
        line.append(
          h('legend', 'Этап'),
          ...Object.entries(controls).map(([k, n]) => label(({
            key: 'Ключ этапа',
            title: 'Наименование',
            start: 'Начало',
            end: 'Окончание',
            amount: 'Объём (необязательно)',
            unit: 'Единица объёма'
          })[k], n)),
          btn('Удалить этап', () => {
            if (rows.length <= 1) return;
            rows.splice(rows.indexOf(record), 1);
            wrap.replaceChildren(...rows.map(r => r.line), more);
            dirty = true
          })
        );
        wrap.replaceChildren(...rows.map(r => r.line), more)
      }
      const more = btn('Добавить этап', () => {
        if (rows.length < 100) {
          addRow();
          dirty = true
        }
      });
      for (const x of array(initial)) addRow(x);
      if (!rows.length) addRow();
      parent.append(wrap);
      return () => {
        const keys = new Set();
        return rows.map(({controls: c}) => {
          const v = {
            key: required(c.key, 'Ключ этапа'),
            title: required(c.title, 'Наименование'),
            start: required(c.start, 'Начало'),
            end: required(c.end, 'Окончание')
          };
          if (keys.has(v.key) || v.start > v.end) throw Error('Проверьте уникальность ключей и даты этапов.');
          keys.add(v.key);
          if (clean(c.amount.value) || clean(c.unit.value)) v.volume = {amount: exactDecimal(c.amount.value), unit: required(c.unit, 'Единица объёма')};
          return v
        })
      }
    }
    function factForm(d, key) {
      if (!writable(d)) return;
      const existing = d.facts?.[key],
        z = newForm(
          'Предложить: ' + labels[key],
          'Сведения вступят в силу после отдельного независимого подтверждения. Неизвестное значение не равно нулю.',
          () => detail(d, 'Проверенные факты')
        ),
        quality = select('quality', QUALITY, existing?.quality || 'confirmed'),
        vbox = h('div', null, 'p8-value');
      z.grid.append(label('Качество', quality), vbox);
      let getValue;
      const v = existing?.value;
      if (BOOL.has(key)) {
        const n = select('value', [['', 'Выберите'], ['true', 'Да'], ['false', 'Нет']], typeof v === 'boolean' ? String(v): '');
        vbox.append(label('Значение', n));
        getValue = () => choiceValue(n) === 'true'
      } else if (VOLUME.has(key)) {
        const a = field('value', 'text', v?.amount || ''), u = field('unit', 'text', v?.unit || '');
        a.setAttribute('inputmode', 'decimal');
        vbox.append(label('Объём', a), label('Единица', u));
        getValue = () => ({amount: exactDecimal(a.value), unit: required(u, 'Единица')})
      } else if (STAGES.has(key)) getValue = stageControl(vbox, v); else if (key === 'regime') {
        const n = select('value', [['', 'Выберите'], ...REGIME.filter(x => !['all', 'unknown'].includes(x[0]))], v || '');
        vbox.append(label('Режим закупки', n));
        getValue = () => choiceValue(n)
      } else {
        const n = field('value', MONEY.has(key) || key === 'ikz' || key === 'procurement_number' ? 'text': 'textarea', v ?? '');
        if (MONEY.has(key)) n.setAttribute('inputmode', 'decimal');
        vbox.append(label('Значение', n));
        getValue = () => MONEY.has(key) ? exactDecimal(n.value, 2): required(n, 'Значение')
      }
      function toggle() {
        vbox.hidden = quality.value !== 'confirmed'
      }
      quality.addEventListener('change', toggle);
      toggle();
      const proof = proofFields(z.grid, '', existing);
      proposed(
        d,
        z,
        'facts',
        () => ({[key]: {
          value: quality.value === 'confirmed' ? getValue(): null,
          quality: choiceValue(quality),
          ...proofValue(proof, quality.value === 'unknown')
        }}),
        'Предложения'
      )
    }
    function lookup(z, kind, name, header, params, filter, labeler) {
      const wrap = h('div', null, 'p8-lookup'),
        q = field('candidate_query', 'search', ''),
        sel = select(name, [['', 'Выберите запись']]),
        status = msg('Загрузка доступных записей…'),
        search = btn('Искать', () => load(0)),
        prev = btn('Назад', () => load(Math.max(0, offset - 25))),
        next = btn('Далее', () => load(offset + 25));
      let generation = 0, offset = 0, available = [], allItems = [];
      wrap.append(label(header, q), add(h('div', null, 'p8-actions'), search, prev, next), status, label('Доступная запись', sel));
      z.grid.append(wrap);
      q.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          e.preventDefault();
          load(0)
        }
      });
      function refresh() {
        available = allItems.filter(filter);
        const selected = sel.value;
        sel.replaceChildren();
        const blank = h('option', 'Выберите запись');
        blank.value = '';
        sel.append(blank);
        for (const x of available) {
          const o = h('option', labeler(x));
          o.value = String(x.id);
          sel.append(o)
        }
        sel.value = available.some(x => String(x.id) === selected) ? selected: '';
        status.textContent = available.length ? 'Доступные варианты на странице: ' + available.length: 'Нет подходящих записей на этой странице.'
      }
      async function load(pos) {
        const seq = ++generation, qs = new URLSearchParams({q: clean(q.value), limit: '25', offset: String(pos), ...params});
        allItems = [];
        refresh();
        status.textContent = 'Поиск…';
        try {
          const data = await api(path(kind) + '?' + qs.toString(), 'GET');
          if (z.rev !== rev || seq !== generation || !live()) return;
          offset = pos;
          allItems = array(data.items).filter(x => idOK(x.id));
          refresh();
          prev.disabled = offset === 0;
          next.disabled = Number.isSafeInteger(data.total) ? offset + 25 >= data.total: allItems.length < 25
        } catch (e) {
          if (z.rev === rev && seq === generation && live()) status.textContent = e?.message || 'Поиск не выполнен.'
        }
      }
      return {
        sel,
        refresh,
        load,
        selected: () => {
          const x = available.find(x => String(x.id) === String(sel.value));
          if (!x) throw Error('Выберите доступную запись из результатов поиска.');
          return Number(x.id)
        }
      }
    }
    function linkForm(d, existing) {
      if (!writable(d)) return;
      const z = newForm(existing ? 'Предложить завершение связи': 'Предложить связь со стороной', 'Связь изменится только после независимого подтверждения.', () => detail(d, 'Стороны'));
      let chosen, relation;
      if (existing) {
        z.grid.append(info(existing, ['party_id', 'relation_type']));
        chosen = () => existing.party_id;
        relation = () => existing.relation_type
      } else {
        const rt = select('relation_type', choicePairs(RELATIONS[type]), RELATIONS[type][0]);
        z.grid.append(label('Тип связи', rt));
        const l = lookup(
          z,
          'parties',
          'party_id',
          'Поиск подтверждённой стороны',
          {},
          x => x.state === 'confirmed' && x.kind === (rt.value === 'nrs' ? 'specialist': rt.value === 'laboratory' ? 'laboratory': 'organization'),
          x => x.title + (x.inn ? ' · ' + x.inn: '')
        );
        rt.addEventListener('change', l.refresh);
        l.load(0);
        chosen = l.selected;
        relation = () => choiceValue(rt)
      }
      const proof = proofFields(z.grid, '', existing);
      proposed(d, z, 'party_link', () => ({party_id: chosen(), relation_type: relation(), action: existing ? 'unlink': 'link', ...proofValue(proof)}), 'Предложения')
    }
    function repeatForm(d) {
      if (!writable(d)) return;
      const z = newForm(
        'Предложить связь повторной закупки',
        'Нужны разные подтверждённые номера закупок и доступ к обеим карточкам. Связь проверяется независимо.',
        () => detail(d, 'Сравнение')
      );
      const l = lookup(
        z,
        'contracts',
        'previous_id',
        'Поиск предыдущего договора',
        {workflow: 'all', ...(idOK(d.organization) ? {org: String(d.organization)}: {})},
        x => x.id !== d.id && ['confirmed', 'archived'].includes(x.workflow) && x.procurement_number,
        x => x.title + ' · ' + x.procurement_number
      );
      l.load(0);
      const proof = proofFields(z.grid);
      proposed(d, z, 'repeat', () => ({previous_id: l.selected(), ...proofValue(proof)}), 'Предложения')
    }
    function checklistForm(d) {
      if (!writable(d)) return;
      const z = newForm(
        'Предложить чек-лист',
        'Укажите состояние и подтверждающий источник для каждого проверенного материала. Неизвестное можно оставить без источника.',
        () => detail(d, 'Чек-лист')
      );
      const entries = {};
      for (const k of CHECK) {
        const p = h('fieldset', null, 'p8-check-row'), x = d.checklist?.items?.[k] || {}, s = select('state_' + k, CHECK_STATES, x.state || 'unknown');
        p.append(h('legend', labels[k]), label('Состояние', s));
        entries[k] = {s, proof: proofFields(p, k + '_', x)};
        z.grid.append(p)
      }
      proposed(
        d,
        z,
        'checklist',
        () => ({
          template_version: 1,
          items: Object.fromEntries(CHECK.map(k => [k, {state: choiceValue(entries[k].s), ...proofValue(entries[k].proof, entries[k].s.value === 'unknown')}]))
        }),
        'Предложения'
      )
    }
    function createParty(d) {
      if (!writable(d)) return;
      const z = newForm(
        'Зарегистрировать сторону',
        'Создаётся отдельная проверяемая карточка. Совпадение названия не означает, что записи относятся к одной стороне.',
        () => detail(d, 'Стороны')
      ),
        title = field('title', 'text', '', true),
        kind = select('kind', choicePairs(['organization', 'specialist', 'laboratory']), 'organization'),
        inn = field('inn', 'text', ''),
        number = field('registry_number', 'text', ''),
        source = field('source', 'text', '', true),
        ext = field('external_id', 'text', '', true),
        evidence = field('evidence', 'textarea', '', true);
      for (const [k, n] of Object.entries({title, kind, inn, registry_number: number, source, external_id: ext, evidence})) z.grid.append(label(labels[k], n));
      bind(
        z,
        'Зарегистрировать на проверку',
        reason => api(
          path('parties'),
          'POST',
          {
            entry_id: d.id,
            title: required(title, 'Наименование'),
            kind: choiceValue(kind),
            inn: kind.value === 'organization' ? required(inn, 'ИНН'): clean(inn.value) || null,
            registry_number: kind.value === 'organization' ? clean(number.value) || null: required(number, 'Реестровый номер'),
            source: required(source, 'Источник'),
            external_id: required(ext, 'Ключ источника'),
            evidence: required(evidence, 'Доказательство'),
            reason
          }
        ),
        p => go('portfolio8-parties', p.id),
        d
      )
    }
    function partyEdit(d, revise) {
      if (role !== 'kau' || !(revise ? d.can_revise: d.can_propose)) return;
      const z = newForm(
        revise ? 'Доработать сторону': 'Предложить уточнение стороны',
        'Устойчивый ключ и ID сохраняются; изменение подтверждает другой уполномоченный сотрудник.',
        () => partyDetail(d)
      ),
        title = field('title', 'text', d.title, true),
        inn = field('inn', 'text', d.inn || ''),
        number = field('registry_number', 'text', d.registry_number || ''),
        evidence = field('evidence', 'textarea', '', true);
      for (const [k, n] of Object.entries({title, inn, registry_number: number, evidence})) z.grid.append(label(labels[k], n));
      bind(
        z,
        revise ? 'Отправить доработку': 'Отправить предложение',
        reason => {
          const values = {
            title: required(title, 'Наименование'),
            inn: clean(inn.value) || null,
            registry_number: clean(number.value) || null
          },
            changes = {};
          for (const [k, v] of Object.entries(values)) if (v !== (d[k] ?? null)) changes[k] = v;
          if (!revise && !Object.keys(changes).length) throw Error('Укажите изменение реквизитов.');
          return api(path('parties', d.id) + (revise ? '/revise': '/propose'), 'POST', {version: d.version, changes, reason, evidence: required(evidence, 'Доказательство')})
        },
        () => open(d.id, revise ? 'Основные сведения': 'Предложения'),
        d
      )
    }
    function reviewForm(d, r, action, party) {
      if (role !== 'kau') return;
      const z = newForm(
        ({confirm: 'Подтвердить', return: 'Вернуть на доработку', reject: 'Отклонить'})[action],
        'Решение и основание сохраняются в истории. Самоподтверждение запрещено.',
        () => party ? (r ? partyRequest(d, r): partyDetail(d)): requestDetail(d, r)
      );
      const reviewPath = path(party ? 'parties': type, d.id) + (r ? '/requests/' + r.id + '/review': '/review');
      bind(
        z,
        'Сохранить решение',
        reason => api(reviewPath, 'POST', {version: d.version, ...(party ? {}: {base_version: d.base_version}), action, reason}),
        () => open(d.id, party ? (r ? 'Предложения': 'Основные сведения'): 'Предложения'),
        d
      )
    }
    if (idOK(initialId)) await open(Number(initialId)); else await list();
  }
  window.Portfolio8UI = Object.freeze({render});
})();
