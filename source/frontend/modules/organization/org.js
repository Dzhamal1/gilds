/* Карточка организации и общие примитивы реестра. Доступные поля, связи и действия выдаёт сервер. */
(function () {
  'use strict';
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const h = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  };
  const add = (p, ...nodes) => {
    p.append(...nodes);
    return p;
  };
  const btn = (text, action, cls = 'secondary') => {
    const b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  };
  const labels = {
    title: 'Полное наименование',
    id: 'Номер карточки',
    version: 'Версия',
    status: 'Рабочий статус',
    quality: 'Качество сведений',
    archived: 'Архив',
    registry_number: 'Реестровый номер',
    inn: 'ИНН',
    ogrn: 'ОГРН / ОГРНИП',
    short_name: 'Краткое наименование',
    subject_type: 'Тип субъекта',
    kpp: 'КПП',
    address: 'Адрес',
    region: 'Регион',
    phone: 'Телефон',
    email: 'Электронная почта',
    director: 'ФИО руководителя',
    director_position: 'Должность',
    director_date: 'Дата актуальности сведений о руководителе',
    member_status: 'Статус членства',
    member_since: 'Дата вступления',
    member_decision: 'Решение о членстве',
    level_vv: 'Уровень ответственности КФ ВВ',
    level_odo: 'Уровень ответственности КФ ОДО',
    source: 'Источник',
    external_id: 'Внешний ID',
    acquired_at: 'Дата получения',
    verified_at: 'Дата проверки',
    responsible: 'Ответственный',
    activities: 'Виды деятельности',
    founders: 'Учредители',
    dues: 'Взносы',
    nrs: 'НРС',
    period: 'Период',
    kind: 'Вид',
    currency: 'Валюта',
    accrued: 'Начислено',
    paid: 'Оплачено',
    debt: 'Задолженность',
    verified: 'Подтверждено',
    as_of: 'По состоянию на',
    nrs_number: 'Номер НРС',
    specialty: 'Специальность',
    name: 'Наименование',
    stamp: 'Дата',
    state: 'Состояние',
    text: 'Описание',
    actor: 'Автор',
    reason: 'Основание',
    evidence: 'Источник / доказательство',
    actor_role: 'Роль автора',
    reviewer: 'Рассмотрел',
    review_reason: 'Основание решения',
    review_stamp: 'Дата решения',
    changes: 'Предложенные значения',
    visibility: 'Доступ',
    files: 'Файлы',
    size: 'Размер',
    mime: 'Тип файла',
    sha256: 'Контрольная сумма',
    basis_type: 'Вид основания',
    evidence_id: 'Документ основания №',
    evidence_version: 'Версия основания',
    evidence_sha256: 'Контрольная сумма основания',
    request: 'Заявка',
    file: 'Файл',
    nrs_status: 'Статус НРС',
    nrs_name: 'ФИО специалиста',
    status_quality: 'Качество сведений',
    count: 'Количество подтверждённых записей'
  };
  const vocabulary = {
    organization: 'Организация',
    ip: 'ИП',
    confirmed: 'Подтверждено',
    unverified: 'Непроверено',
    missing: 'Отсутствует',
    conflict: 'Противоречие',
    pending: 'Ожидает рассмотрения',
    returned: 'Возвращено',
    rejected: 'Отклонено',
    acknowledged: 'Принято к сведению',
    internal: 'Внутренний',
    member: 'Разрешён члену',
    correction: 'Исправление сведений',
    registry_correction: 'Сверка официальных реквизитов / источника',
    registry_record: 'Запись реестра / реквизиты',
    source_verification: 'Сверка источника и качества',
    levels: 'Уровни ответственности',
    status: 'Изменение статуса',
    archive: 'Архивирование',
    responsible: 'Смена ответственного'
  };
  const display = (v) => v === null || v === undefined || v === '' ? 'Нет сведений': typeof v === 'boolean' ? (v ? 'Да': 'Нет'): Array.isArray(v) ? v.map(display).join(', '): typeof v === 'object' ? Object.entries(v).map(([k, x]) => (labels[k] || 'Сведения') + ': ' + display(x)).join('; '): (own(vocabulary, v) ? vocabulary[v]: String(v));
  const label = (k) => labels[k] || 'Сведения';
  const has = (o, keys) => keys.some(k => own(o, k));
  const ordinary = [
    'title',
    'short_name',
    'kpp',
    'address',
    'region',
    'phone',
    'email',
    'director',
    'director_position',
    'director_date',
    'source',
    'external_id',
    'activities',
    'founders'
  ];
  const identity = ['subject_type', 'registry_number', 'inn', 'ogrn'];
  const overview = [
    'registry_number',
    'inn',
    'ogrn',
    'short_name',
    'subject_type',
    'kpp',
    'region',
    'address',
    'phone',
    'email',
    'activities',
    'founders',
    'member_status',
    'member_since',
    'member_decision'
  ];
  const leader = ['director', 'director_position', 'director_date'];
  const liability = ['level_vv', 'level_odo'];
  const provenance = ['source', 'external_id', 'acquired_at', 'verified_at', 'responsible', 'quality'];
  const rowTable = (rows) => {
    const list = h('dl', null, 'org-fields');
    for (const [k, v] of rows) add(list, h('dt', label(k)), h('dd', display(v)));
    return list;
  };
  const visibleRows = (d, keys) => keys.filter(k => own(d, k)).map(k => [k, d[k]]);
  function dataRows(p, d, keys) {
    const rows = visibleRows(d, keys);
    p.append(rows.length ? rowTable(rows): h('p', 'Нет доступных сведений', 'org-empty'));
  }
  function facts(p, rows) {
    if (!Array.isArray(rows) || !rows.length) {
      p.append(h('p', 'Нет доступных сведений', 'org-empty'));
      return;
    }
    for (const fact of rows) {
      const a = h('article', null, 'org-record');
      if (fact && typeof fact === 'object') a.append(rowTable(Object.entries(fact))); else a.append(h('p', display(fact)));
      p.append(a);
    }
  }
  function field(key, value = '', required = false) {
    let x;
    if (key === 'subject_type') {
      x = h('select');
      for (const [v, t] of [['organization', 'Организация'], ['ip', 'ИП']]) {
        const o = h('option', t);
        o.value = v;
        x.append(o);
      }
      x.value = value || 'organization';
    } else if (['activities', 'founders'].includes(key)) {
      x = h('textarea');
      x.rows = 3;
      x.value = value ?? '';
    } else {
      x = h('input');
      x.type = key === 'director_date' ? 'date': key === 'email' ? 'email': key === 'phone' ? 'tel': 'text';
      x.value = value ?? '';
      x.maxLength = 500;
      if (['inn', 'ogrn', 'kpp'].includes(key)) x.inputMode = 'numeric';
    }
    x.name = key;
    x.required = required;
    return [add(h('label', label(key) + (required ? ' *': '')), x), x];
  }
  function area(text, name) {
    const t = h('textarea');
    t.name = name;
    t.rows = 3;
    t.required = true;
    t.maxLength = 2000;
    return [add(h('label', text), t), t];
  }
  function submit(text) {
    const b = h('button', text, 'primary');
    b.type = 'submit';
    return b;
  }
  function message(text, kind = 'info') {
    const n = h('p', text, 'org-message ' + kind);
    n.setAttribute('role', kind === 'error' ? 'alert': 'status');
    return n;
  }
  function heading(text) {
    const n = h('h2', text);
    n.tabIndex = -1;
    return n;
  }
  // Общая семантическая таблица: сортировка только разрешённой выборки, без чтения скрытых полей или изменения записей. Заголовок строки — обычная кнопка.
  const RegistryTable = (() => {
    const collator = new Intl.Collator('ru', {numeric: true, sensitivity: 'base'});
    function compare(a, b) {
      if (a === null || a === undefined || a === '') return b === null || b === undefined || b === '' ? 0: 1;
      if (b === null || b === undefined || b === '') return -1;
      if (typeof a === 'number' && typeof b === 'number') return a - b;
      return collator.compare(String(a), String(b));
    }
    function decimalCompare(a, b) {
      const parse = v => {
        const m = /^([+-]?)([0-9]+)(?:\.([0-9]+))?$/.exec(String(v));
        if (!m) return null;
        const whole = m[2].replace(/^0+(?=[0-9])/, '');
        const fraction = (m[3] || '').replace(/0+$/, '');
        return {sign: m[1] === '-' && (whole !== '0' || fraction) ? -1: 1, whole, fraction};
      };
      const x = parse(a), y = parse(b);
      if (!x || !y) return compare(a, b);
      if (x.sign !== y.sign) return x.sign - y.sign;
      const n = Math.max(x.fraction.length, y.fraction.length);
      return x.sign * (x.whole.length - y.whole.length || x.whole.localeCompare(y.whole) || x.fraction.padEnd(n, '0').localeCompare(y.fraction.padEnd(n, '0')));
    }
    function columns(items, keys, labels, source = x => x, format = display) {
      return keys.filter(k => items.some(x => own(source(x), k))).map(k => {
        const value = x => {
          const data = source(x);
          return own(data, k) ? data[k]: undefined;
        },
          status = ['state', 'workflow', 'status', 'quality', 'active', 'archived', 'read'].includes(k);
        return {
          label: labels[k] || k,
          key: k,
          value,
          format,
          status,
          compare: ['price', 'advance', 'accrued', 'paid', 'debt', 'amount'].includes(k) ? decimalCompare: undefined,
          sortValue: status || ['role', 'roles', 'scope_kind', 'kind', 'service'].includes(k) ? x => value(x) == null ? value(x): format(value(x)): undefined
        };
      });
    }
    // Временная память списка живёт только в объекте текущего сеанса оболочки.
    // При смене пользователя/роли старые значения выбрасываются, даже если вызывающий передал тот же объект.
    function view(opts, key) {
      if (!opts?.viewState || typeof key !== 'string') return undefined;
      const owner = JSON.stringify([opts.login ?? '', typeof opts.role === 'object' ? opts.role?.id: opts.role]);
      let memory = opts.viewState.tableViews;
      if (!memory || memory.owner !== owner) memory = opts.viewState.tableViews = {owner, lists: Object.create(null)};
      if (opts.initialFilter !== undefined) delete memory.lists[key];
      return memory.lists[key] ??= {};
    }
    // Настоящая страница запрашивается у сервера; фильтры и сортировка
    // применяются по всему разрешённому реестру, а не только по видимым строкам.
    function pageParams(memory, section, q, filter, asOf) {
      const signature = JSON.stringify([q, filter, asOf]);
      if (memory.serverSignature !== signature) Object.assign(memory, {serverSignature: signature, serverOffset: 0, top: 0, left: 0});
      const size = [25, 50, 100].includes(memory.serverSize) ? memory.serverSize: 25;
      const offset = Number.isSafeInteger(memory.serverOffset) && memory.serverOffset >= 0 ? memory.serverOffset: 0;
      const params = new URLSearchParams({limit: String(size), offset: String(offset), sort: memory.serverSort || 'id',
        order: memory.serverOrder || (section === 'organizations' ? 'desc': 'asc'), filter: filter || 'all'});
      if (typeof asOf === 'string') params.set('as_of', asOf);
      return '&' + params.toString();
    }
    function serverPage(data) {
      return !!data && Number.isSafeInteger(data.total) && data.total >= 0 &&
        [25,50,100].includes(data.limit) && Number.isSafeInteger(data.offset) && data.offset >= 0;
    }
    function resetIfShrunk(data, memory) {
      if (!serverPage(data) || data.total === 0 || data.offset < data.total) return false;
      memory.serverOffset = Math.floor((data.total - 1) / data.limit) * data.limit;
      return true;
    }
    function table(rows, defs, {name = 'Реестр', open, total, empty = 'Нет доступных записей.', format = display, view: memory, selection = [], server} = {}) {
      const items = Array.isArray(rows) ? rows: [], wrap = h('div', null, 'registry-table-scroll');
      const remote = memory && serverPage(server?.data) && typeof server.reload === 'function' ? server.data: null;
      // Изменение выборки сбрасывает позицию; после изменения данных страница будет ограничена ниже.
      const signature = JSON.stringify(selection);
      if (memory && memory.signature !== signature) Object.assign(memory, {signature, page: 0, top: 0, left: 0});
      if (!items.length) {
        if (memory) Object.assign(memory, {page: 0, top: 0, left: 0});
        wrap.append(h('p', empty, 'registry-table-empty'));
        return wrap;
      }
      wrap.setAttribute('role', 'region');
      wrap.setAttribute('aria-label', name + ' — таблица');
      wrap.tabIndex = 0;
      if (!remote && Number.isFinite(total) && total > items.length) wrap.append(h('p', 'Сортировка только загруженных записей', 'registry-table-note'));
      const t = h('table', null, 'registry-table');
      t.setAttribute('aria-label', name);
      const head = h('thead'), tr = h('tr'), body = h('tbody'), headers = [];
      let selected = remote ? defs.findIndex(d => d.key === remote.sort && d.value && d.sort !== false): memory?.sort ? defs.findIndex(d => d.label === memory.sort && d.value && d.sort !== false): -1,
        ascending = remote ? remote.order === 'asc': memory?.ascending !== false,
        pageSize = remote ? remote.limit: [25, 50, 100].includes(memory?.pageSize) ? memory.pageSize: 25,
        page = remote ? Math.floor(remote.offset / remote.limit): Number.isSafeInteger(memory?.page) && memory.page >= 0 ? memory.page: 0;
      const bounded = remote ? page: Math.min(page, Math.max(0, Math.ceil(items.length / pageSize) - 1));
      if (bounded !== page && memory) Object.assign(memory, {top: 0, left: 0});
      page = bounded;
      const position = {top: memory?.top || 0, left: memory?.left || 0};
      function remember() {
        if (memory) Object.assign(memory, {
          sort: selected >= 0 ? defs[selected].label: null, ascending, page, pageSize,
          top: Math.max(0, Number(wrap.scrollTop) || 0), left: Math.max(0, Number(wrap.scrollLeft) || 0)
        });
      }
      function go(item) {
        remember();
        return open(item);
      }
      if (memory) wrap.addEventListener('scroll', remember);
      const resetPosition = () => {
        wrap.scrollTop = 0;
        wrap.scrollLeft = 0;
      };
      const footer = h('div', null, 'registry-pagination'), pageStatus = h('span', null, 'registry-page-status');
      pageStatus.setAttribute('aria-live', 'polite');
      const prev = btn('Назад', () => {
        if (page > 0) {
          if (remote) { memory.serverOffset = Math.max(0, remote.offset - pageSize); resetPosition(); return server.reload(); }
          page--;
          resetPosition();
          draw();
        }
      }, 'secondary'),
        next = btn('Далее', () => {
          if (remote) { if (remote.offset + pageSize < remote.total) { memory.serverOffset = remote.offset + pageSize; resetPosition(); return server.reload(); } return; }
          if ((page + 1) * pageSize < items.length) {
            page++;
            draw();
          }
        }, 'secondary');
      const size = h('select');
      size.setAttribute('aria-label', 'Строк на странице');
      for (const n of [25, 50, 100]) {
        const opt = h('option', String(n));
        opt.value = String(n);
        size.append(opt);
      }
      size.value = String(pageSize);
      size.addEventListener('change', () => {
        const v = Number(size.value);
        if ([25, 50, 100].includes(v)) {
          if (remote) { memory.serverSize = v; memory.serverOffset = 0; resetPosition(); return server.reload(); }
          pageSize = v;
          page = 0;
          resetPosition();
          draw();
        }
      });
      footer.append(pageStatus, prev, next, size);
      function draw() {
        body.replaceChildren();
        let visible = items.map((item, index) => ({item, index}));
        if (!remote && selected >= 0) {
          const def = defs[selected];
          visible.sort((a, b) => {
            const value = def.sortValue || def.value, x = value?.(a.item), y = value?.(b.item), missing = x == null || x === '' || y == null || y === '';
            const av = typeof x === 'object' && x !== null ? format(x): x, bv = typeof y === 'object' && y !== null ? format(y): y;
            return (missing ? compare(av, bv): (def.compare || compare)(av, bv) * (ascending ? 1: -1)) || a.index - b.index;
          });
        }
        const start = remote ? 0: page * pageSize, end = Math.min(start + pageSize, visible.length), offset = remote ? remote.offset: 0;
        pageStatus.textContent = String(offset + start + 1) + '–' + String(offset + end) + ' из ' + String(remote ? remote.total: visible.length);
        prev.disabled = remote ? remote.offset === 0: page === 0;
        next.disabled = remote ? offset + pageSize >= remote.total: end >= visible.length;
        for (const {item} of visible.slice(start, end)) {
          const r = h('tr', null, open ? 'registry-row-open': null);
          if (open) {
            r.tabIndex = -1;
            r.addEventListener('click', e => {
              if (!e.target?.closest?.('button,a,input,select,textarea,label')) go(item);
            });
            r.addEventListener('keydown', e => {
              if ((e.target === r || !e.target) && ['Enter', ' '].includes(e.key)) {
                e.preventDefault();
                go(item);
              }
            });
          }
          defs.forEach((def, i) => {
            const cell = h('td', null, def.status ? 'registry-table-status': null);
            const v = def.value?.(item);
            if (def.render) {
              const rendered = def.render(item);
              if (rendered) cell.append(rendered);
            } else if (i === 0 && open) {
              const title = def.format ? def.format(v): format(v);
              cell.append(btn(title, () => go(item), 'linkbutton registry-row-title'));
            } else if (v !== undefined) {
              cell.textContent = (def.format || format)(v);
            } else {
              cell.textContent = '—';
            }
            r.append(cell);
          });
          body.append(r);
        }
        remember();
      }
      defs.forEach((def, i) => {
        const th = h('th');
        th.setAttribute('scope', 'col');
        headers.push(th);
        if (def.sort === false || !def.value || remote && !def.key) {
          th.textContent = def.label;
        } else {
          th.setAttribute('aria-sort', selected === i ? (ascending ? 'ascending': 'descending'): 'none');
          const b = btn(
            def.label,
            () => {
              if (remote) { memory.serverSort = def.key; memory.serverOrder = selected === i && ascending ? 'desc': 'asc'; memory.serverOffset = 0; resetPosition(); return server.reload(); }
              ascending = selected === i ? !ascending: true;
              selected = i;
              page = 0;
              resetPosition();
              headers.forEach((x, j) => {
                if (defs[j].value && defs[j].sort !== false) x.setAttribute('aria-sort', i === j ? (ascending ? 'ascending': 'descending'): 'none');
              });
              draw();
            },
            'registry-sort'
          );
          th.append(b);
        }
        tr.append(th);
      });
      head.append(tr);
      t.append(head, body);
      wrap.append(t);
      if (remote ? remote.total > 25 || remote.limit > 25: items.length > 25) wrap.append(footer);
      draw();
      if (memory) {
        // После вставки браузер ограничивает смещение фактическими размерами таблицы.
        wrap.scrollTop = position.top;
        wrap.scrollLeft = position.left;
        // Не перезаписываем сохранённую позицию пустым смещением ещё не вставленной таблицы.
        Object.assign(memory, position);
        if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(() => {
          if (!wrap.isConnected) return;
          wrap.scrollTop = position.top;
          wrap.scrollLeft = position.left;
          remember();
        });
      }
      return wrap;
    }
    return Object.freeze({table, columns, view, pageParams, serverPage, resetIfShrunk});
  })();
  window.RegistryTable = RegistryTable;
  // Общая работа с формой и видом реестра. Память задана оболочкой для текущего сеанса и роли.
  const Registry5 = (() => {
    const labels = {
      all: 'Все записи',
      active: 'Не в архиве',
      archived: 'Архив',
      draft: 'Черновики',
      submitted: 'На проверке',
      returned: 'Возвращённые',
      confirmed: 'Подтверждённые',
      'confirmed-quality': 'Подтверждённые сведения',
      unverified: 'Непроверенные сведения',
      absent: 'Сведения отсутствуют',
      conflict: 'Противоречие',
      overdue: 'Календарный срок истёк',
      'due-soon': 'Срок наступит в ближайшие 7 дней',
      'unknown-date': 'Срок неизвестен'
    };
    const orgKeys = ['all', 'active', 'archived', 'confirmed-quality', 'unverified', 'absent', 'conflict'];
    const ctrKeys = ['all', 'draft', 'submitted', 'returned', 'confirmed', 'archived', 'overdue', 'due-soon', 'unknown-date'];
    const dateKeys = new Set(['overdue', 'due-soon', 'unknown-date']);
    const terminal = new Set([
      'исполнен',
      'исполнено',
      'расторгнут',
      'расторгнуто',
      'завершён',
      'завершен',
      'завершено',
      'прекращён',
      'прекращен',
      'прекращено',
      'отменён',
      'отменен',
      'отменено',
      'completed',
      'terminated',
      'cancelled',
      'canceled'
    ]);
    const accepted = (section, value) => (section === 'organizations' ? orgKeys: ctrKeys).includes(value) ? value: 'all';
    const day = value => {
      if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
      const t = Date.parse(value + 'T00:00:00Z');
      return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === value ? t: null;
    };
    function matches(section, item, key, asOf) {
      key = accepted(section, key);
      if (key === 'all') return true;
      if (section === 'organizations') {
        if (key === 'active' || key === 'archived') return own(item, 'archived') && item.archived === (key === 'archived');
        const quality = {
          'confirmed-quality': 'подтверждено',
          unverified: 'непроверено',
          absent: 'отсутствует',
          conflict: 'противоречие'
        };
        return item.quality === quality[key];
      }
      if (!dateKeys.has(key)) return item.workflow === key;
      const data = item.data || {};
      if (item.workflow !== 'confirmed' || !own(data, 'end') || terminal.has(String(data[section === 'contracts' ? 'execution_status': 'status'] ?? '').trim().toLowerCase())) return false;
      const end = day(data.end);
      if (key === 'unknown-date') return end === null;
      const today = day(asOf) || day(new Date().toISOString().slice(0, 10));
      return end !== null && (key === 'overdue' ? end < today: end >= today && end <= today + 7 * 86400000);
    }
    function state(opts, section, role, orgId) {
      const scoped = opts.viewState || {}, byRole = scoped.registryViews ??= {};
      const roleViews = byRole[role] ??= {contexts: {}, definitions: {}};
      const key = section + ':' + (orgId ?? 'all');
      const v = roleViews.contexts[key] ??= {q: '', filter: 'all'};
      if (opts.initialFilter !== undefined && opts.initialFilter !== null) {
        v.q = '';
        v.filter = accepted(section, opts.initialFilter);
      } else v.filter = accepted(section, v.filter);
      let storage = null, storageKey = null, persistent = false;
      const hash = opts.savedViewsKey;
      if (typeof hash === 'string' && /^[a-f0-9]{64}$/.test(hash) && ['apu', 'kau', 'member', 'president', 'uit'].includes(role)) {
        try {
          storage = window.localStorage;
          storageKey = 'guild5:registry-filter:' + hash + ':' + role + ':' + section;
          const stored = storage?.getItem(storageKey);
          if (stored !== null && stored !== undefined && accepted(section, stored) === stored) {
            roleViews.definitions[section] = stored;
            persistent = true;
          }
        } catch{
          storage = null;
          storageKey = null;
        }
      }
      return {v, definitions: roleViews.definitions, storage, storageKey, persistent};
    }
    function toolbar(section, items, view, changed, paged = false) {
      const row = h('div', null, 'registry5-filters'), select = h('select');
      select.name = 'view_filter';
      select.setAttribute('aria-label', 'Фильтр записей');
      const allowed = section === 'organizations' ? orgKeys: ctrKeys.filter(k => !dateKeys.has(k) || paged || items.some(x => x.workflow === 'confirmed' && own(x.data, 'end')) || view.v.filter === k);
      for (const k of allowed) {
        const o = h('option', labels[k]);
        o.value = k;
        select.append(o);
      }
      select.value = accepted(section, view.v.filter);
      select.addEventListener('change', () => changed(accepted(section, select.value)));
      const caption = h('span', null, 'registry5-help');
      function update() {
        const exists = own(view.definitions, section);
        openSaved.disabled = !exists;
        removeSaved.disabled = !exists;
        caption.textContent = exists ? (view.persistent ? 'Сохранено для этого локального адреса: ': 'Сохранено в этом сеансе: ') + labels[view.definitions[section]]: 'Сохраняется только выбранный предустановленный фильтр; результаты и поисковый ввод не сохраняются.';
      }
      const saved = btn('Сохранить представление', () => {
        const v = accepted(section, view.v.filter);
        view.definitions[section] = v;
        view.persistent = false;
        try {
          if (view.storage && view.storageKey) {
            view.storage.setItem(view.storageKey, v);
            view.persistent = true;
          }
        } catch{}
        update();
      });
      const openSaved = btn('Открыть сохранённое', () => {
        if (own(view.definitions, section)) return changed(accepted(section, view.definitions[section]), true);
      });
      const removeSaved = btn('Удалить сохранённое', () => {
        delete view.definitions[section];
        try {
          if (view.storage && view.storageKey) view.storage.removeItem(view.storageKey);
        } catch{}
        view.persistent = false;
        update();
      });
      update();
      add(row, add(h('label', 'Фильтр'), select), btn('Сбросить фильтр', () => changed('all')), saved, openSaved, removeSaved, caption);
      return row;
    }
    function controls(f) {
      const out = [];
      function visit(n) {
        if (['input', 'select', 'textarea'].includes(String(n.tagName).toLowerCase())) out.push(n);
        for (const c of Array.from(n.children || [])) visit(c);
      }
      visit(f);
      return out;
    }
    function value(n) {
      return ['checkbox', 'radio'].includes(n.type) ? String(!!n.checked) + ':' + String(n.value ?? ''): n.type === 'file' ? Array.from(n.files || []).map(x => [x.name, x.size, x.lastModified]).join('|'): String(n.value ?? '');
    }
    function guard(opts, root) {
      let f = null, baseline = new Map(), held = false;
      const live = () => root.isConnected && (!opts.isActive || opts.isActive());
      const dirty = () => !!(opts.part5 && live() && (held || f && (controls(f).length !== baseline.size || controls(f).some(x => !baseline.has(x) || baseline.get(x) !== value(x)))));
      const clear = () => {
        f = null;
        baseline = new Map();
        held = false;
        if (opts.part5 && live()) opts.registerDirty?.(null);
      };
      const check = ({clear: discard = false} = {}) => {
        if (!live()) return false;
        if (!dirty()) return true;
        const confirm = typeof window.confirm === 'function' ? window.confirm.bind(window): globalThis.confirm;
        if (!confirm || !confirm('Есть несохранённый ввод. Уйти без сохранения?')) return false;
        if (discard) clear();
        return true;
      };
      check.isDirty = dirty;
      function watch(form) {
        if (!opts.part5 || !live()) return;
        f = form;
        form.noValidate = true;
        baseline = new Map(controls(f).map(x => [x, value(x)]));
        opts.registerDirty?.(check);
      }
      return {
        live,
        clear,
        watch,
        hold: () => {
          if (opts.part5 && live()) {
            held = true;
            opts.registerDirty?.(check);
          }
        },
        sync: x => {
          if (f && controls(f).includes(x)) baseline.set(x, value(x));
        },
        leave: fn => {
          if (check({clear: true})) return fn();
        },
        check,
        dirty
      };
    }
    function validate(f, feedback) {
      const invalid = controls(f).filter(n => !n.disabled && (n.required && !value(n).trim() || n.validity && n.validity.valid === false));
      for (const n of controls(f)) n.setAttribute('aria-invalid', String(invalid.includes(n)));
      if (!invalid.length) return true;
      feedback.replaceChildren(message('Заполните обязательные поля (*) и исправьте формат указанных данных.', 'error'));
      invalid[0]?.focus();
      return false;
    }
    const text = v => String(v ?? '').trim().toLowerCase();
    function duplicate(section, items, values, exclude) {
      return items.some(x => {
        if (x.id === exclude) return false;
        const d = x.data || {}, equal = k => text(values[k]) !== '' && own(d, k) && text(values[k]) === text(d[k]);
        if (section === 'organizations') return ['inn', 'ogrn', 'registry_number'].some(equal) || (equal('external_id') && equal('source'));
        if (section === 'contracts') return equal('eis_id') || equal('external_id') && equal('source') || equal('organization') && equal('number') && equal('date');
        return equal('external_id') && equal('source') || equal('object_code') && equal('source');
      });
    }
    function duplicateHint(f, section, items, read, exclude) {
      const warn = message('', 'info');
      warn.className += ' registry5-warning';
      warn.setAttribute('aria-live', 'polite');
      warn.hidden = true;
      function check() {
        warn.hidden = !duplicate(section, items, read(), exclude);
        warn.textContent = warn.hidden ? '': 'В загруженных доступных записях есть возможное совпадение. Проверьте реквизиты перед сохранением. Окончательную проверку выполнит сервер.';
      }
      f.addEventListener('input', check);
      f.addEventListener('change', check);
      check();
      return warn;
    }
    return Object.freeze({accepted, matches, state, toolbar, guard, validate, duplicateHint, dateKeys, labels});
  })();
  window.Registry5 = Registry5;
  async function render(container, options) {
    const {
      api,
      token,
      role,
      notify = () => {},
      openContracts,
      openObjects,
      initialId,
      part4 = false,
      part5 = false,
      navigate,
      asOf,
      onNavigate
    } = options;
    const roleId = typeof role === 'object' ? role.id: role;
    const root = h('section', null, 'org-view registry-view');
    container.replaceChildren(root);
    const guard = Registry5.guard(options, root), live = guard.live, view = part5 ? Registry5.state(options, 'organizations', roleId): null;
    const tableView = part5 ? RegistryTable.view(options, 'organizations') || {}: undefined;
    let revision = 0, screenVersion = 0, search = view?.v.q || '', lastItems = [];
    const errText = e => e && e.message ? e.message: 'Не удалось выполнить операцию. Повторите попытку.';
    const isDenied = e => [401, 403, 404].includes(Number(e?.status));
    const tell = (text, bad = false) => {
      if (live()) notify(text, bad);
    };
    const show = (...nodes) => {
      if (!live()) return;
      guard.clear();
      screenVersion++;
      root.replaceChildren(...nodes);
    };
    async function deniedForm() {
      if (!live()) return;
      guard.clear();
      tell('Доступ или операция изменились. Несохранённый ввод очищен.', true);
      await list();
    }
    function loading(text = 'Загрузка…') {
      show(message(text));
    }
    async function list(q = search, focus = true) {
      if (!live()) return;
      search = q;
      if (view) view.v.q = q;
      const stamp = ++revision;
      loading();
      try {
        const data = await api('/api/organizations?q=' + encodeURIComponent(q) + (part5 ? RegistryTable.pageParams(tableView, 'organizations', q, view.v.filter, asOf): ''), 'GET');
        if (stamp !== revision || !live()) return;
        if (part5 && RegistryTable.resetIfShrunk(data, tableView)) return list(q,focus);
        const paged = part5 && RegistryTable.serverPage(data);
        const title = heading(roleId === 'member' ? 'Моя организация': 'Организации');
        const toolbar = h('div', null, 'org-toolbar');
        const f = h('form', null, 'org-search'), input = h('input');
        input.type = 'search';
        input.value = q;
        input.placeholder = 'Наименование, ИНН или номер';
        input.name = 'query';
        input.setAttribute('aria-label', 'Поиск организаций');
        f.addEventListener('submit', e => {
          e.preventDefault();
          list(input.value.trim(), false);
        });
        add(f, input, submit('Найти'));
        if (q) f.append(btn('Очистить', () => list('', false)));
        add(toolbar, f);
        if (data.can_create === true) toolbar.append(btn('Создать организацию', () => form(null), 'primary'));
        lastItems = Array.isArray(data.items) ? data.items: [];
        const selected = part5 && !paged ? lastItems.filter(x => Registry5.matches('organizations', x, view.v.filter, asOf)): lastItems;
        const filters = part5 ? Registry5.toolbar('organizations', lastItems, view, (k, resetQuery = false) => {
          view.v.filter = k;
          return list(resetQuery ? '': search, false);
        }, paged): null;
        const results = RegistryTable.table(
          selected,
          [
            {label: 'Наименование', key: 'title', value: item => item.title ?? ('Карточка №' + item.id)},
            ...RegistryTable.columns(selected, ['registry_number', 'inn', 'region'], labels, x => x.data),
            ...RegistryTable.columns(selected, ['status', 'quality', 'archived'], labels)
          ],
          {
            name: 'Организации',
            open: item => open(item.id),
            total: data.total > lastItems.length ? data.total: selected.length,
            empty: 'Нет доступных организаций.',
            view: tableView,
            selection: [q, view?.v.filter], server: paged ? {data, reload: () => list(q, true)}: undefined
          }
        );
        results.className += ' org-list';
        show(
          title,
          toolbar,
          ...(filters ? [filters]: []),
          message(part5 ? 'Показано: ' + selected.length + ' из ' + (paged ? data.total: lastItems.length): 'Доступные записи: ' + (data.total ?? selected.length)),
          results
        );
        if (part5) onNavigate?.(null);
        if (focus) title.focus(); else root.querySelector('input[type="search"]')?.focus();
      } catch (e) {
        if (stamp !== revision || !live()) return;
        show(heading('Организации'), message(errText(e), 'error'), btn('Повторить', () => list(q)));
      }
    }
    async function open(id, tab = 'Общие сведения') {
      if (!live()) return;
      const stamp = ++revision;
      loading();
      try {
        const d = await api('/api/organizations/' + encodeURIComponent(id), 'GET');
        if (stamp !== revision || !live()) return;
        detail(d, tab);
      } catch (e) {
        if (stamp !== revision || !live()) return;
        show(heading('Карточка недоступна'), message(errText(e), 'error'), btn('К списку', () => list()));
      }
    }
    function tabs(node, sections, initial) {
      const bar = h('div', null, 'org-tabs');
      bar.setAttribute('role', 'tablist');
      bar.setAttribute('aria-label', 'Разделы карточки');
      const content = h('div', null, 'org-tab-content');
      content.id = 'org-tab-content';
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
        if (focus) buttons[i].focus();
      }
      sections.forEach(([title], i) => {
        const b = btn(title, () => activate(i));
        b.className = 'org-tab';
        b.id = 'org-tab-' + i;
        b.setAttribute('role', 'tab');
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
      add(node, bar, content);
      const i = sections.findIndex(x => x[0] === initial);
      activate(i < 0 ? 0: i);
    }
    function detail(d, initial = 'Общие сведения') {
      const data = d.data || {}, caps = d.capabilities || {};
      const title = heading(d.title ?? ('Карточка №' + d.id));
      const toolbar = h('div', null, 'org-toolbar');
      toolbar.append(btn('К списку', () => list()));
      if (roleId !== 'uit' && openContracts) toolbar.append(btn('Договоры организации', () => guard.leave(() => openContracts(d.id))));
      if (roleId !== 'uit' && openObjects) toolbar.append(btn('Объекты организации', () => guard.leave(() => openObjects(d.id))));
      if (caps.edit === true) toolbar.append(btn('Редактировать', () => form(d), 'primary'));
      if (caps.request === true && (!part4 || Array.isArray(caps.request_kinds) && caps.request_kinds.length)) toolbar.append(btn('Подать заявку', () => request(d)));
      if (caps.upload === true) toolbar.append(btn('Прикрепить файл', () => fileForm(d)));
      // Открываем ту же форму с обоснованием по конкретной доступной заявке.
      if (part5 && part4 && roleId === 'apu' && Array.isArray(d.requests)) {
        const cardScreen = screenVersion + 1;
        for (const r of d.requests) if (r.state === 'pending' && r.can_review === true && Number.isSafeInteger(r.id)) {
          toolbar.append(btn('Подтвердить заявку №' + r.id, () => {
            if (live() && screenVersion === cardScreen) return guard.leave(() => reviewOrgRequest(d, r, 'confirm'));
          }));
        }
      }
      const meta = visibleRows(d, roleId === 'member' ? ['id', 'version', 'quality', 'archived']: ['id', 'version', 'status', 'quality', 'archived']);
      const contents = h('div', null, 'registry-detail');
      const sections = [['Общие сведения', p => dataRows(p, data, overview)]];
      if (part5 && window.Workspace5?.renderOrganization) sections.unshift(['Сводка', p => {
        const panel = h('div');
        p.append(panel);
        return window.Workspace5.renderOrganization(panel, {api, navigate, id: d.id, isActive: () => live() && panel.isConnected});
      }]);
      if (has(data, leader)) sections.push(['Руководитель', p => dataRows(p, data, leader)]);
      if (has(data, liability)) sections.push(['Уровни ответственности', p => dataRows(p, data, liability)]);
      if (own(data, 'dues')) sections.push(['Взносы', p => facts(p, data.dues)]);
      if (own(data, 'nrs')) sections.push(['НРС', p => facts(p, data.nrs)]);
      if (has(data, provenance)) sections.push(['Источники и проверка', p => dataRows(p, data, provenance)]);
      if (Array.isArray(d.files) && roleId !== 'uit') sections.push(['Файлы', p => {
        if (!d.files.length) p.append(h('p', 'Нет доступных файлов', 'org-empty'));
        for (const file of d.files) {
          const a = h('article', null, 'org-record');
          a.append(h('h3', file.name));
          a.append(rowTable([['visibility', file.visibility], ['size', file.size == null ? null: file.size + ' Б'], ...visibleRows(file, ['mime', 'sha256'])]));
          a.append(btn('Скачать ' + file.name, () => download(d.id, file)));
          p.append(a);
        }
      }]);
      if (Array.isArray(d.history) && roleId !== 'uit') sections.push(['История', p => {
        if (!d.history.length) p.append(h('p', 'Нет доступных изменений', 'org-empty'));
        for (const v of d.history) {
          const a = h('article', null, 'org-record');
          a.append(h('h3', 'Версия ' + v.version));
          a.append(rowTable(visibleRows(v, ['actor', 'stamp', 'reason'])));
          for (const [k, x] of Object.entries(v.changes || {})) {
            const values = x && typeof x === 'object' && ('old' in x || 'new' in x) ? [['Было', x.old], ['Стало', x.new]]: [['Значение', x]];
            const sub = h('div', null, 'org-change');
            sub.append(h('strong', label(k)));
            for (const [l, y] of values) sub.append(h('p', l + ': ' + display(y)));
            a.append(sub);
          }
          p.append(a);
        }
      }]);
      if (Array.isArray(d.requests) && roleId !== 'uit') sections.push(['Заявки', p => {
        if (!d.requests.length) p.append(h('p', 'Нет доступных заявок', 'org-empty'));
        for (const r of d.requests) {
          const a = h('article', null, 'org-record');
          a.append(h('h3', display(r.kind)));
          a.append(rowTable(visibleRows(r, part4 ? [
            'id',
            'state',
            'text',
            'actor',
            'actor_role',
            'stamp',
            'version',
            'reason',
            'evidence',
            'basis_type',
            'evidence_id',
            'evidence_version',
            'evidence_sha256',
            'reviewer',
            'review_reason',
            'review_stamp'
          ]: ['state', 'text', 'actor', 'stamp', 'version'])));
          if (part4 && r.changes && typeof r.changes === 'object') {
            a.append(h('strong', 'Предложенные значения'));
            a.append(rowTable(Object.entries(r.changes)));
          }
          if (part4 && roleId === 'apu' && r.state === 'pending') {
            if (r.can_review === true) a.append(btn('Подтвердить заявку', () => reviewOrgRequest(d, r, 'confirm'), 'primary'));
            if (r.can_disposition === true || r.can_review === true) {
              a.append(btn('Вернуть заявку', () => reviewOrgRequest(d, r, 'return')));
              a.append(btn('Отклонить заявку', () => reviewOrgRequest(d, r, 'reject'), 'secondary registry-danger'));
            }
          }
          p.append(a);
        }
      }]);
      tabs(contents, sections, initial);
      const metadata = rowTable(meta);
      metadata.className = 'org-fields registry-meta';
      show(title, toolbar, metadata, contents);
      if (part5) onNavigate?.(d.id, d.title);
      title.focus();
    }
    function form(d) {
      const isNew = !d;
      const title = heading(isNew ? 'Новая организация': 'Редактирование организации');
      const values = {...(d?.data || {}), title: d?.title ?? ''};
      const keys = isNew ? ['title', ...identity, ...ordinary.filter(k => k !== 'title')]: ordinary.filter(k => (k === 'title' || own(values, k)) && (!Array.isArray(d?.capabilities?.edit_fields) || d.capabilities.edit_fields.includes(k)));
      const f = h('form', null, 'org-form'), grid = h('div', null, 'org-form-grid'), inputs = {};
      for (const k of keys) {
        const [l, x] = field(k, values[k], isNew && ['title', 'inn', 'registry_number', 'subject_type', 'source'].includes(k) || part5 && ['title', 'source'].includes(k));
        inputs[k] = x;
        grid.append(l);
      }
      const nrsRows = [], nrsSection = h('section', null, 'org-record');
      nrsSection.append(h('h3', 'Реестр специалистов (НРС)'), h('p', 'Новые сведения добавляются как непроверенные. Подтверждённые записи не заменяются.', 'help'));
      if (d && own(values, 'nrs')) facts(nrsSection, values.nrs);
      if (isNew || own(values, 'nrs')) nrsSection.append(btn('Добавить запись НРС', () => {
        const row = h('div', null, 'org-form-grid'), controls = {};
        for (const k of ['nrs_number', 'specialty', 'source']) {
          const [l, x] = field(k, '', k !== 'specialty');
          x.name = k === 'nrs_number' ? 'new_nrs_number': 'new_nrs_' + k;
          controls[k] = x;
          row.append(l);
        }
        nrsRows.push(controls);
        row.append(btn('Убрать новую запись', () => {
          nrsRows.splice(nrsRows.indexOf(controls), 1);
          row.remove();
        }));
        nrsSection.append(row);
      }));
      const [rl, reason] = area('Основание изменения *', 'reason');
      const feedback = h('div');
      feedback.setAttribute('aria-live', 'polite');
      const save = submit('Сохранить');
      let version = d?.version, base = {...values};
      const actions = add(h('div', null, 'org-toolbar'), save, btn('Отмена', () => guard.leave(() => isNew ? list(): detail(d))));
      add(f, grid);
      if (isNew || own(values, 'nrs')) f.append(nrsSection);
      if (part5) f.append(Registry5.duplicateHint(f, 'organizations', lastItems, () => Object.fromEntries(Object.entries(inputs).map(([k, x]) => [k, x.value])), d?.id));
      add(f, rl, feedback, actions);
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        feedback.replaceChildren();
        if (part5 && !Registry5.validate(f, feedback)) return;
        save.disabled = true;
        const stamp = screenVersion;
        const entries = Object.fromEntries(Object.entries(inputs).map(([k, x]) => [k, x.value.trim()]));
        const changes = Object.fromEntries(Object.entries(entries).filter(([k, v]) => v !== String(base[k] ?? '')));
        const nrs = nrsRows.map(controls => Object.fromEntries(Object.entries(controls).map(([k, x]) => [k, x.value.trim()]).filter(([, v]) => v !== '')));
        if (nrs.length) changes.nrs = nrs;
        try {
          if (isNew) {
            const {title, ...data} = entries;
            const result = await api('/api/organizations', 'POST', {
              title,
              data: {...Object.fromEntries(Object.entries(data).filter(([, v]) => v !== '')), ...(nrs.length ? {nrs}: {})},
              reason: reason.value.trim()
            });
            if (!live() || stamp !== screenVersion) return;
            guard.clear();
            tell('Организация создана');
            await open(result.id);
          }
          else {
            if (!Object.keys(changes).length) {
              feedback.append(message('Нет изменений.'));
              return;
            }
            const updated = await api('/api/organizations/' + encodeURIComponent(d.id) + '/edit', 'POST', {version, changes, reason: reason.value.trim()});
            if (!live() || stamp !== screenVersion) return;
            tell('Изменения сохранены');
            detail(updated);
          }
        } catch (e) {
          if (!live() || stamp !== screenVersion) return;
          if (isDenied(e)) {
            if (part5) await deniedForm(); else {
              tell('Доступ к карточке изменён.', true);
              await list();
            }
            return;
          }
          feedback.append(message(errText(e), 'error'));
          if (!isNew && (/верси|конфликт|устар/i.test(errText(e)) && !/дубликат|дублиру/i.test(errText(e)))) feedback.append(btn('Сравнить с актуальной версией', async() => {
            try {
              const latest = await api('/api/organizations/' + encodeURIComponent(d.id), 'GET');
              if (!live() || stamp !== screenVersion) return;
              if (!latest.capabilities?.edit) {
                if (part5) await deniedForm(); else await list();
                return;
              }
              const latestValues = {...latest.data, title: latest.title};
              if (part5) for (const [k, x] of Object.entries(inputs)) if (!own(latestValues, k)) {
                x.value = '';
                x.disabled = true;
                if (x.parentNode) x.parentNode.hidden = true;
                guard.sync(x);
                delete inputs[k];
              }
              const compare = h('div', null, 'org-record');
              compare.append(h('h3', 'Актуальная версия ' + latest.version));
              for (const [k, v] of Object.entries(changes)) if (own(inputs, k) && own(latestValues, k)) compare.append(h('p', label(k) + ': сейчас «' + display(latestValues[k]) + '», ваш ввод «' + display(v) + '»'));
              compare.append(btn('Продолжить с актуальной версией', () => {
                if (!live() || stamp !== screenVersion) return;
                version = latest.version;
                base = latestValues;
                for (const [k, x] of Object.entries(inputs)) {
                  if (!own(latestValues, k)) {
                    x.disabled = true;
                    delete inputs[k];
                  } else if (!own(changes, k)) {
                    x.value = latestValues[k] ?? '';
                    guard.sync(x);
                  }
                }
                feedback.replaceChildren(message('Проверьте значения и нажмите «Сохранить» повторно.'));
              }));
              feedback.replaceChildren(compare);
            } catch (ex) {
              if (!live()) return;
              if (isDenied(ex)) {
                if (part5) await deniedForm(); else await list();
              } else feedback.append(message(errText(ex), 'error'));
            }
          }));
        } finally {
          save.disabled = false;
        }
      });
      show(
        title,
        h(
          'p',
          isNew ? 'Учебные сведения. Уровни ответственности, взносы и статус членства не устанавливаются этой формой.': 'Обычные правки с основанием. Для идентичности, статуса, архивирования и уровней ответственности подайте отдельную заявку.',
          'help'
        ),
        f
      );
      guard.watch(f);
      title.focus();
    }
    function request(d) {
      if (part4 && roleId !== 'member') return structuredOrgRequest(d);
      const title = heading('Заявка на изменение');
      const f = h('form', null, 'org-form'), select = h('select');
      select.name = 'kind';
      const kinds = roleId === 'member' ? ['correction']: roleId === 'kau' ? ['levels']: ['correction', 'status', 'archive', 'responsible', 'levels'];
      for (const k of kinds) {
        const o = h('option', vocabulary[k]);
        o.value = k;
        select.append(o);
      }
      const [l, text] = area('Описание заявки *', 'text');
      const feedback = h('div'), save = submit('Отправить заявку');
      add(f, add(h('label', 'Тип заявки'), select), l, feedback, add(h('div', null, 'org-toolbar'), save, btn('Отмена', () => guard.leave(() => detail(d)))));
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        feedback.replaceChildren();
        if (part5 && !Registry5.validate(f, feedback)) return;
        save.disabled = true;
        const stamp = screenVersion;
        try {
          const next = await api('/api/organizations/' + encodeURIComponent(d.id) + '/request', 'POST', {version: d.version, kind: select.value, text: text.value.trim()});
          if (!live() || stamp !== screenVersion) return;
          detail(next, 'Заявки');
          tell('Заявка передана на рассмотрение. Действующие сведения пока не меняются.');
        } catch (ex) {
          if (!live() || stamp !== screenVersion) return;
          if (isDenied(ex)) {
            if (part5) await deniedForm(); else await list();
            return;
          }
          feedback.append(message(errText(ex), 'error'));
        } finally {
          save.disabled = false;
        }
      });
      show(title, message('Это запрос на рассмотрение. Статус, архив и защищённые данные автоматически не меняются.'), f);
      guard.watch(f);
      title.focus();
    }
    function structuredOrgRequest(d) {
      const title = heading('Заявка на изменение'), f = h('form', null, 'org-form'), kind = h('select');
      kind.name = 'kind';
      const kinds = (d.capabilities?.request_kinds || []).filter(k => ['correction', 'status', 'archive', 'responsible', 'levels', 'registry_correction'].includes(k));
      for (const k of kinds) {
        const o = h('option', vocabulary[k]);
        o.value = k;
        kind.append(o);
      }
      kind.value = kinds[0] || '';
      const grid = h('div', null, 'org-form-grid'),
        feedback = h('div'),
        [reasonLabel, reason] = area('Основание изменения *', 'reason'),
        [evidenceLabel, evidence] = area('Источник / доказательство *', 'evidence'),
        save = submit('Отправить заявку');
      const data = {...d.data, title: d.title};
      let controls = {};
      const basis = h('select'),
        proof = h('select'),
        basisTypes = d.capabilities?.registry_basis_types || {},
        proofFiles = (d.files || []).filter(x => Number.isSafeInteger(x.id) && Number.isSafeInteger(x.version));
      basis.name = 'basis_type';
      proof.name = 'evidence_id';
      for (const k of Object.keys(basisTypes)) {
        const o = h('option', display(k));
        o.value = k;
        basis.append(o);
      }
      basis.value = Object.keys(basisTypes)[0] || '';
      for (const [v, t] of [['', 'Выберите прикреплённое основание'], ...proofFiles.map(x => [x.id, x.name + ' · версия ' + x.version])]) {
        const o = h('option', t);
        o.value = String(v);
        proof.append(o);
      }
      proof.value = '';
      const basisLabel = add(h('label', 'Тип реестрового основания *'), basis),
        proofLabel = add(h('label', 'Прикреплённый документ и версия *'), proof);
      function draw() {
        grid.replaceChildren();
        controls = {};
        const k = kind.value, typed = k === 'registry_correction';
        basisLabel.hidden = proofLabel.hidden = !typed;
        basis.required = proof.required = typed;
        basis.disabled = proof.disabled = !typed;
        evidenceLabel.hidden = typed;
        evidence.required = !typed;
        evidence.disabled = typed;
        if (k === 'archive') {
          grid.append(message('Архивирование выполняется отдельной учебной сверкой и не удаляет запись, документы или историю.'));
          return;
        }
        const legacy = k === 'levels' ? ['level_vv', 'level_odo']: k === 'status' ? ['member_status', 'member_since', 'member_decision']: k === 'responsible' ? ['responsible']: k === 'correction' ? [...ordinary, 'subject_type', 'registry_number', 'inn', 'ogrn', 'quality', 'verified_at']: [];
        const keys = typed ? (basisTypes[basis.value] || []): (d.capabilities?.request_fields?.[k] || legacy);
        if (typed) grid.append(message('Сначала прикрепите неизменяемый учебный документ основания в своей карточке. Сверка реквизитов не является реестровой записью или юридической подписью.'));
        for (const key of keys.filter(key => own(data, key) || key === 'responsible' && k === 'responsible')) {
          let l, x;
          if (key === 'quality') {
            x = h('select');
            x.name = key;
            for (const val of ['', 'подтверждено', 'непроверено', 'отсутствует', 'противоречие']) {
              const o = h('option', val || 'Нет сведений');
              o.value = val;
              x.append(o);
            }
            x.value = data[key] ?? '';
            l = add(h('label', label(key)), x);
          } else {
            [l, x] = field(key, data[key]);
            if (['member_since', 'verified_at', 'acquired_at'].includes(key)) x.type = 'date';
            if (['level_vv', 'level_odo'].includes(key)) {
              x.type = 'number';
              x.min = '1';
              x.max = '99';
              x.step = '1';
            }
            if (key === 'subject_type' && !data[key]) {
              const empty = h('option', 'Не указано');
              empty.value = '';
              x.append(empty);
              x.value = '';
            }
            if (key === 'member_status') x.placeholder = 'Например: Действующий';
          }
          controls[key] = x;
          grid.append(l);
        }
        if (!Object.keys(controls).length) grid.append(message('Нет доступных полей для изменения.'));
      }
      kind.addEventListener('change', draw);
      basis.addEventListener('change', draw);
      draw();
      add(
        f,
        add(h('label', 'Тип заявки'), kind),
        basisLabel,
        proofLabel,
        grid,
        reasonLabel,
        evidenceLabel,
        feedback,
        add(h('div', null, 'org-toolbar'), save, btn('Отмена', () => guard.leave(() => detail(d))))
      );
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        feedback.replaceChildren();
        if (part5 && !Registry5.validate(f, feedback)) return;
        const changes = {};
        for (const [k, x] of Object.entries(controls)) {
          const v = String(x.value ?? '').trim();
          if (v !== String(data[k] ?? '')) changes[k] = ['level_vv', 'level_odo'].includes(k) && v !== '' ? Number(v): v;
        }
        const typed = kind.value === 'registry_correction', file = typed && proofFiles.find(x => String(x.id) === proof.value);
        if (!kinds.includes(kind.value) || !reason.value.trim() || (!typed && !evidence.value.trim()) || (typed && (!file || !own(basisTypes, basis.value))) || (kind.value !== 'archive' && !Object.keys(changes).length)) {
          feedback.append(message('Укажите изменение, основание и допустимый документ доказательства.', 'error'));
          return;
        }
        if (kind.value === 'status' && !own(changes, 'member_status')) changes.member_status = String(data.member_status ?? '');
        if (kind.value === 'status' && !changes.member_status) {
          feedback.append(message('Укажите статус членства.', 'error'));
          return;
        }
        save.disabled = true;
        const stamp = screenVersion;
        const payload = {
          version: d.version,
          kind: kind.value,
          changes,
          reason: reason.value.trim(),
          ...(typed ? {basis_type: basis.value, evidence_id: file.id, evidence_version: file.version}: {evidence: evidence.value.trim()})
        };
        try {
          const next = await api('/api/organizations/' + encodeURIComponent(d.id) + '/request', 'POST', payload);
          if (stamp !== screenVersion || !live()) return;
          detail(next, 'Заявки');
          tell('Заявка передана отдельно на рассмотрение. Действующие сведения пока не меняются.');
        } catch (ex) {
          if (stamp !== screenVersion || !live()) return;
          if (isDenied(ex)) {
            if (part5) await deniedForm(); else await list();
            return;
          }
          feedback.append(message(errText(ex), 'error'));
        } finally {
          save.disabled = false;
        }
      });
      show(
        title,
        message((d.capabilities?.approval_notice || 'Это проект изменения.') + ' Для принятия требуется отдельное действующее назначение подтверждающего; до подтверждения запись не меняется.'),
        f
      );
      guard.watch(f);
      title.focus();
    }
    function reviewOrgRequest(d, r, action) {
      const title = heading(action === 'confirm' ? 'Подтверждение заявки': action === 'return' ? 'Возврат заявки': 'Отклонение заявки'),
        f = h('form', null, 'org-form'),
        [l, reason] = area('Основание решения *', 'reason'),
        feedback = h('div'),
        save = submit(action === 'confirm' ? 'Подтвердить заявку': action === 'return' ? 'Вернуть заявку': 'Отклонить заявку');
      const summary = h('article', null, 'org-record');
      summary.append(
        h('h3', display(r.kind)),
        ...(d.capabilities?.approval_notice ? [message(d.capabilities.approval_notice)]: []),
        rowTable(visibleRows(r, ['actor', 'version', 'reason', 'evidence', 'basis_type', 'evidence_id', 'evidence_version', 'evidence_sha256', 'text']))
      );
      if (r.changes && typeof r.changes === 'object') summary.append(rowTable(Object.entries(r.changes))); else if (action === 'confirm') summary.append(message('Текстовое обращение будет принято к сведению. Оно не изменяет реквизиты.'));
      add(f, l, feedback, add(h('div', null, 'org-toolbar'), save, btn('Отмена', () => guard.leave(() => detail(d, 'Заявки')))));
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        feedback.replaceChildren();
        if (part5 && !Registry5.validate(f, feedback)) return;
        save.disabled = true;
        const stamp = screenVersion;
        try {
          const next = await api('/api/organizations/' + encodeURIComponent(d.id) + '/requests/' + encodeURIComponent(r.id) + '/review', 'POST', {version: d.version, action, reason: reason.value.trim()});
          if (stamp !== screenVersion || !live()) return;
          detail(next, 'Заявки');
          tell('Решение зарегистрировано.');
        } catch (ex) {
          if (stamp !== screenVersion || !live()) return;
          if (isDenied(ex)) {
            if (part5) await deniedForm(); else await open(d.id, 'Заявки');
            return;
          }
          feedback.append(message(errText(ex), 'error'));
          if (Number(ex?.status) === 409) feedback.append(btn('Открыть актуальную версию', () => guard.leave(() => open(d.id, 'Заявки'))));
        } finally {
          save.disabled = false;
        }
      });
      show(title, summary, f);
      guard.watch(f);
      title.focus();
    }
    function fileForm(d) {
      const title = heading('Прикрепление учебного файла'), f = h('form', null, 'org-form'), input = h('input'), visibility = h('select');
      input.type = 'file';
      input.accept = '.txt,.pdf,text/plain,application/pdf';
      input.required = true;
      for (const [v, t] of [['internal', 'Внутренний'], ['member', 'Разрешён члену']]) {
        const o = h('option', t);
        o.value = v;
        visibility.append(o);
      }
      const [l, reason] = area('Основание изменения *', 'reason');
      const feedback = h('div'), save = submit('Прикрепить');
      add(
        f,
        add(h('label', 'Файл (TXT или PDF, до 256 КБ)'), input),
        add(h('label', 'Доступ к файлу'), visibility),
        l,
        feedback,
        add(h('div', null, 'org-toolbar'), save, btn('Отмена', () => guard.leave(() => detail(d, 'Файлы'))))
      );
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        feedback.replaceChildren();
        if (part5 && !Registry5.validate(f, feedback)) return;
        save.disabled = true;
        const stamp = screenVersion;
        try {
          const file = input.files[0];
          if (!file || file.size < 1 || file.size > 256 * 1024 || !/[.](pdf|txt)$/i.test(file.name)) throw Error('Выберите непустой TXT или PDF размером до 256 КБ.');
          const bytes = new Uint8Array(await file.arrayBuffer());
          if (!live() || stamp !== screenVersion) return;
          let binary = '';
          for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
          const next = await api(
            '/api/organizations/' + encodeURIComponent(d.id) + '/files',
            'POST',
            {
              version: d.version,
              name: file.name,
              mime: /[.]pdf$/i.test(file.name) ? 'application/pdf': 'text/plain',
              content_b64: btoa(binary),
              visibility: visibility.value,
              reason: reason.value.trim()
            }
          );
          if (!live() || stamp !== screenVersion) return;
          detail(next, 'Файлы');
          tell('Файл прикреплён');
        } catch (ex) {
          if (!live() || stamp !== screenVersion) return;
          if (isDenied(ex)) {
            if (part5) await deniedForm(); else await list();
            return;
          }
          feedback.append(message(errText(ex), 'error'));
        } finally {
          save.disabled = false;
        }
      });
      show(title, message('Только учебные файлы. Содержимое выдаётся после отдельной серверной проверки доступа.'), f);
      guard.watch(f);
      title.focus();
    }
    async function download(id, file) {
      try {
        const response = await fetch('/api/organizations/' + encodeURIComponent(id) + '/files/' + encodeURIComponent(file.id), {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!response.ok) {
          const e = new Error('Файл недоступен.');
          e.status = response.status;
          throw e;
        }
        const blob = await response.blob();
        if (!live()) return;
        const url = URL.createObjectURL(blob);
        const a = h('a');
        a.href = url;
        a.download = file.name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (e) {
        tell(errText(e), true);
        if (isDenied(e)) await open(id, 'Файлы');
      }
    }
    if (initialId != null) await open(initialId); else await list();
  }
  window.OrganizationUI = Object.freeze({render});
})();
