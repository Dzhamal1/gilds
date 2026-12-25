/* Договоры и объекты учебного стенда. Полномочие на действие определяют серверные capabilities, не видимость кнопки. */
(function() {
  'use strict';
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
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
  const btn = (text, action, cls = 'secondary') => {
    let b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  };
  const submit = (text) => {
    let b = h('button', text, 'primary');
    b.type = 'submit';
    return b;
  };
  const labels = {
    id: 'Номер карточки',
    title: 'Наименование',
    version: 'Версия карточки',
    workflow: 'Рабочее состояние',
    quality: 'Качество сведений',
    organization: 'Организация',
    organization_title: 'Организация',
    number: 'Номер договора',
    date: 'Дата заключения',
    subject: 'Предмет договора',
    customer: 'Заказчик',
    customer_inn: 'ИНН заказчика',
    procurement_type: 'Вид закупки',
    source: 'Источник',
    external_id: 'Внешний ID',
    eis_id: 'Идентификатор ЕИС',
    price: 'Текущая цена',
    currency: 'Валюта',
    start: 'Начало работ',
    end: 'Окончание работ',
    advance: 'Аванс',
    execution_status: 'Статус исполнения',
    responsible: 'Ответственный',
    original_price: 'Первоначальная цена',
    original_start: 'Первоначальное начало',
    original_end: 'Первоначальное окончание',
    address: 'Адрес или описание участка',
    region: 'Регион',
    work_type: 'Вид работ',
    object_type: 'Тип объекта',
    object_code: 'Код объекта',
    technical_customer: 'Технический заказчик',
    contractor: 'Подрядчик',
    status: 'Статус объекта',
    amendment_number: 'Номер допсоглашения',
    amendment_date: 'Дата допсоглашения',
    amendment_source: 'Источник допсоглашения',
    reason: 'Основание',
    actor: 'Автор',
    stamp: 'Дата',
    state: 'Состояние',
    kind: 'Вид изменения',
    size: 'Размер',
    mime: 'Тип файла',
    visibility: 'Доступ',
    sha256: 'Контрольная сумма',
    archived: 'Архив',
    link_id: 'Номер связи',
    link_version: 'Версия связи',
    relation_id: 'Номер связи',
    relation_version: 'Версия связи',
    relation_type: 'Тип связи',
    card_version: 'Версия карточки',
    object_id: 'Объект',
    contract_id: 'Договор',
    action: 'Действие',
    reviewer: 'Рассмотрел',
    review_reason: 'Основание решения',
    review_stamp: 'Дата решения',
    previous_contract: 'Предыдущий договор',
    amendment: 'Допсоглашение',
    link: 'Связь',
    file: 'Файл',
    role: 'Роль участника',
    changes: 'Предложенные изменения'
  };
  const vocab = {
    draft: 'Черновик',
    submitted: 'На проверке',
    returned: 'Возвращён',
    confirmed: 'Подтверждён',
    archived: 'Архив',
    pending: 'Ожидает подтверждения',
    rejected: 'Отклонён',
    terms: 'Условия договора / сроки',
    status: 'Предметный статус',
    amendment: 'Допсоглашение',
    correction: 'Исправление сведений',
    archive: 'Архивирование',
    responsible: 'Смена ответственного',
    internal: 'Внутренний',
    member: 'Разрешён члену',
    RUB: 'RUB (рубли)',
    add: 'Добавление связи',
    remove: 'Прекращение связи',
    confirm: 'Подтверждение связи',
    contract_object: 'Договор — объект',
    unverified: 'Непроверено'
  };
  const label = k => labels[k] || 'Сведения';
  function display(v) {
    if (v === null || v === undefined || v === '') return 'Нет сведений';
    if (typeof v === 'boolean') return v ? 'Да': 'Нет';
    if (Array.isArray(v)) return v.length ? v.map(display).join('; '): 'Нет сведений';
    if (typeof v === 'object') return Object.entries(v).map(([k, x]) => label(k) + ': ' + display(x)).join('; ');
    return own(vocab, v) ? vocab[v]: String(v);
  }
  const rows = (d, keys) => keys.filter(k => own(d, k)).map(k => [k, d[k]]);
  function relationInfo(event) {
    const link = event?.changes?.link?.new;
    const value = link && typeof link === 'object' ? link: event || {};
    return {
      id: value.link_id ?? value.relation_id ?? (link ? value.id: undefined),
      version: value.link_version ?? value.relation_version
    };
  }
  function relationKey(event) {
    const x = relationInfo(event);
    return x.id != null && x.version != null ? String(x.id) + ':' + String(x.version): null;
  }
  function returnedReason(d) {
    if (d.workflow !== 'returned' || !Array.isArray(d.history)) return '';
    const event = [...d.history].filter(x => x.changes?.workflow?.new === 'returned').sort((a, b) => (b.version ?? 0) - (a.version ?? 0))[0];
    return typeof event?.reason === 'string' ? event.reason.trim(): '';
  }

  function dl(items) {
    let n = h('dl', null, 'ctr-fields');
    for (const [k, v] of items) add(n, h('dt', label(k)), h('dd', display(v)));
    return n;
  }
  function showData(p, data, keys) {
    const r = rows(data, keys);
    p.append(r.length ? dl(r): h('p', 'Нет доступных сведений', 'ctr-message'));
  }
  const msg = (text, bad = false) => {
    let n = h('p', text, 'ctr-message' + (bad ? ' ctr-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  };
  const heading = text => {
    let n = h('h2', text);
    n.tabIndex = -1;
    return n;
  };
  const has = (d, keys) => keys.some(k => own(d, k));
  const cGeneral = ['organization', 'number', 'date', 'subject', 'customer', 'customer_inn', 'procurement_type', 'source', 'external_id', 'eis_id', 'responsible'];
  const cTerms = ['original_price', 'price', 'currency', 'advance', 'original_start', 'start', 'original_end', 'end', 'execution_status', 'previous_contract'];
  const oGeneral = [
    'organization',
    'address',
    'region',
    'work_type',
    'object_type',
    'object_code',
    'technical_customer',
    'contractor',
    'source',
    'external_id',
    'responsible'
  ];
  const oTerms = ['start', 'end', 'status'];
  const cDraft = [
    'title',
    'organization',
    'number',
    'date',
    'subject',
    'customer',
    'customer_inn',
    'procurement_type',
    'source',
    'external_id',
    'eis_id',
    'price',
    'currency',
    'start',
    'end',
    'advance',
    'execution_status'
  ];
  const oDraft = [
    'title',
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
    'status'
  ];
  const cOrdinary = ['title', 'subject', 'procurement_type'];
  const oOrdinary = ['title', 'address', 'region', 'work_type', 'object_type', 'technical_customer', 'contractor'];
  function choices(name, options, value) {
    let s = h('select');
    s.name = name;
    for (const [v, t] of options) {
      let o = h('option', t);
      o.value = String(v);
      s.append(o);
    }
    s.value = value == null ? '': String(value);
    return s;
  }
  function field(k, value = '', required = false, orgs = []) {
    let x;
    if (k === 'organization') {
      x = choices(k, [['', 'Выберите организацию'], ...orgs.map(o => [o.id, o.title])], value);
    } else if (k === 'currency') {
      x = choices(k, [['', 'Не указана'], ['RUB', 'RUB (рубли)']], value);
    } else if (k === 'subject' || k === 'address') {
      x = h('textarea');
      x.rows = 2;
      x.value = value ?? '';
      x.maxLength = 2000;
    } else {
      x = h('input');
      x.type = ['date', 'start', 'end', 'amendment_date'].includes(k) ? 'date': ['price', 'advance'].includes(k) ? 'number': 'text';
      x.value = value ?? '';
      x.maxLength = 500;
      if (['price', 'advance'].includes(k)) {
        x.min = '0';
        x.step = '0.01';
      }
      if (k === 'customer_inn') x.inputMode = 'numeric';
    }
    x.name = k;
    x.required = required;
    return [add(h('label', label(k) + (required ? ' *': '')), x), x];
  }
  function reasonInput() {
    let x = h('textarea');
    x.name = 'reason';
    x.required = true;
    x.maxLength = 2000;
    x.rows = 3;
    return [add(h('label', 'Основание *'), x), x];
  }
  function tabs(container, sections, initial) {
    const bar = h('div', null, 'ctr-tabs');
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Разделы карточки');
    const content = h('div', null, 'ctr-tab-content');
    content.id = 'ctr-tab-content';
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
    sections.forEach(([name], i) => {
      let b = btn(name, () => activate(i), 'ctr-tab');
      b.setAttribute('role', 'tab');
      b.id = 'ctr-tab-' + i;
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
    const {
      api,
      token,
      role,
      section = 'contracts',
      orgId,
      initialId,
      notify = () => {},
      openOrganization,
      navigate,
      onNavigate,
      part5 = false,
      asOf
    } = options;
    if (!['contracts', 'objects'].includes(section)) throw Error('Раздел недоступен');
    const roleId = typeof role === 'object' ? role.id: role,
      canMutate = ['member', 'kau'].includes(roleId),
      isC = section === 'contracts',
      base = '/api/' + section,
      other = isC ? 'objects': 'contracts',
      singular = isC ? 'договор': 'объект',
      plural = isC ? 'Договоры': 'Объекты',
      listName = roleId === 'member' ? 'Мои ' + plural.toLowerCase(): plural;
    const root = h('section', null, 'ctr-view registry-view');
    container.replaceChildren(root);
    const R = window.Registry5;
    if (part5 && !R) throw Error('Интерфейс реестров недоступен');
    const guard = part5 ? R.guard(options, root): {live: () => root.isConnected, clear() {}, watch() {}, sync() {}, leave: f => f()};
    const live = guard.live, view = part5 ? R.state(options, section, roleId, orgId): null;
    const tableView = part5 ? window.RegistryTable.view(options, section + ':' + (orgId ?? 'all')) || {}: undefined;
    let revision = 0, search = view?.v.q || '', filter = view?.v.filter || 'all', orgs = [], lastItems = [];
    const appPath = id => base + '/' + encodeURIComponent(id),
      errorText = e => {
        const message = e?.message || 'Не удалось выполнить операцию.';
        return message.replace(/(Для подтверждения нужны поля: )([a-z_, ]+)$/, (_, prefix, keys) => prefix + keys.split(',').map(k => label(k.trim())).join(', ')).replace(/(: )([a-z_]+)$/, (_, prefix, key) => prefix + (labels[key] || key));
      },
      denied = e => [401, 403, 404].includes(Number(e?.status));
    const tell = (text, bad = false) => {
      if (live()) notify(text, bad);
    };
    function show(...xs) {
      if (!live()) return;
      guard.clear();
      revision++;
      root.replaceChildren(...xs);
    }
    function loading(text = 'Загрузка…') {
      show(msg(text));
    }
    async function deniedForm() {
      if (!live()) return;
      guard.clear();
      tell('Доступ или операция изменились. Несохранённый ввод очищен.', true);
      await list();
    }
    function go(target, id, org) {
      if (navigate) return navigate(target, id, org);
      return guard.leave(() => render(container, {...options, section: target, orgId: org, initialId: id, initialFilter: undefined}));
    }
    function listUrl(target, q = '', org) {
      return '/api/' + target + '?q=' + encodeURIComponent(q) + (org != null ? '&org=' + encodeURIComponent(org): '');
    }
    function back() {
      return list(search, true);
    }
    async function list(q = search, focus = true) {
      if (!live()) return;
      search = q;
      if (view) view.v.q = q;
      loading();
      const v = revision;
      try {
        const T=window.RegistryTable;
        const d = await api(listUrl(section, q, orgId) + (part5 ? T.pageParams(tableView, section, q, view.v.filter, asOf): ''), 'GET');
        if (v !== revision || !live()) return;
        if (part5 && T.resetIfShrunk(d, tableView)) return list(q, focus);
        const paged = part5 && T.serverPage(d);
        orgs = Array.isArray(d.organizations) ? d.organizations: [];
        const title = heading(listName), bar = h('div', null, 'ctr-toolbar'), f = h('form', null, 'ctr-search'), input = h('input');
        input.type = 'search';
        input.name = 'query';
        input.value = q;
        input.placeholder = 'Поиск по доступным данным';
        input.setAttribute('aria-label', 'Поиск ' + plural.toLowerCase());
        add(f, input, submit('Найти'));
        f.addEventListener('submit', e => {
          e.preventDefault();
          list(input.value.trim(), false);
        });
        if (q) f.append(btn('Очистить', () => list('', false)));
        bar.append(f);
        if (canMutate && d.can_create === true) bar.append(btn('Создать ' + singular, () => form(null), 'primary'));
        lastItems = Array.isArray(d.items) ? d.items: [];
        const results = h('div', null, 'ctr-list'), status = h('p', null, 'ctr-message');
        status.setAttribute('role', 'status');
        let filters;
        let sel;
        if (part5) {
          filters = R.toolbar(section, lastItems, view, (k, resetQuery = false) => {
            view.v.filter = k;
            filter = k;
            return list(resetQuery ? '': search, false);
          }, paged);
          filter = view.v.filter;
        } else {
          filters = h('div', null, 'ctr-toolbar');
          sel = choices(
            'workflow_filter',
            [
              ['all', 'Все доступные'],
              ['draft', roleId === 'member' ? 'Мои черновики': 'Черновики'],
              ['submitted', roleId === 'kau' ? 'Очередь проверки': 'На проверке'],
              ['returned', 'Возвращённые'],
              ['confirmed', 'Подтверждённые'],
              ['archived', 'Архив']
            ],
            filter
          );
          add(filters, add(h('label', 'Рабочее состояние'), sel));
        }
        function draw() {
          if (sel) filter = sel.value || 'all';
          results.replaceChildren();
          let filtered = paged ? lastItems: lastItems.filter(x => part5 ? R.matches(section, x, filter, asOf): filter === 'all' || x.workflow === filter);
          status.textContent = part5 ? 'Показано: ' + filtered.length + ' из ' + (paged ? d.total: lastItems.length): 'Доступные записи: ' + (filter === 'all' ? (d.total ?? filtered.length): filtered.length);
          const T = window.RegistryTable;
          results.append(T.table(
            filtered,
            [
              {label: 'Наименование', key: 'title', value: item => item.title ?? 'Карточка №' + item.id},
              ...T.columns(
                filtered,
                isC ? ['number', 'subject', 'organization', 'price', 'currency', ...(part5 ? ['end', 'execution_status']: [])]: ['address', 'region', 'work_type', 'object_code', ...(part5 ? ['end', 'status']: [])],
                labels,
                x => x.data,
                display
              ),
              ...T.columns(filtered, ['workflow', 'quality', 'version'], labels, x => x, display)
            ],
            {
              name: plural,
              open: item => open(item.id),
              total: d.total > lastItems.length ? d.total: filtered.length,
              format: display, view: tableView, selection: [q, filter], server: paged ? {data:d,reload: () => list(q, true)}: undefined
            }
          ));
        }
        if (sel) sel.addEventListener('change', draw);
        draw();
        show(
          title,
          bar,
          filters,
          status,
          ...(part5 && R.dateKeys.has(filter) ? [msg('Календарные сроки на ' + (asOf || new Date().toISOString().slice(0, 10)) + '. Фактическое нарушение срока не установлено.')]: []),
          results
        );
        if (part5) onNavigate?.(null);
        if (focus) title.focus(); else root.querySelector('input[type="search"]')?.focus();
      } catch (e) {
        if (v !== revision || !live()) return;
        show(heading(listName), msg(errorText(e), true), btn('Повторить', () => list(q)));
      }
    }
    async function open(id, tab = 'Общие сведения') {
      if (!live()) return;
      loading();
      const v = revision;
      try {
        const d = await api(appPath(id), 'GET');
        if (v !== revision || !live()) return;
        detail(d, tab);
      } catch (e) {
        if (v !== revision || !live()) return;
        show(heading('Карточка недоступна'), msg(errorText(e), true), btn('К списку', back));
      }
    }
    function detail(d, initial = 'Общие сведения') {
      const data = d.data || {}, cap = canMutate ? (d.capabilities || {}): {};
      const title = heading(d.title ?? 'Карточка №' + d.id), bar = h('div', null, 'ctr-toolbar');
      bar.append(btn('К списку', back));
      if (isC && part5 && window.NotificationsR && roleId !== 'uit' && typeof navigate === 'function') bar.append(btn('Уведомления по договору', () => guard.leave(() => navigate('notifications-r', undefined, data.organization, 'contract:' + d.id))));
      if (cap.edit === true) bar.append(btn('Редактировать', () => form(d), 'primary'));
      if (cap.submit === true) bar.append(btn('Отправить на проверку', () => simple(d, 'submit', 'Отправка на проверку', 'Отправить')));
      if (cap.review === true) {
        bar.append(btn('Подтвердить', () => simple(d, 'review', 'Подтверждение ' + singular + 'а', 'Подтвердить', {action: 'confirm'}), 'primary'));
        bar.append(btn('Вернуть на уточнение', () => simple(d, 'review', 'Возврат на уточнение', 'Вернуть', {action: 'return'})));
      }
      if (cap.request === true) bar.append(btn('Предложить изменение', () => proposal(d)));
      if (cap.upload === true) bar.append(btn('Прикрепить файл', () => fileForm(d)));
      if (part5 && isC && cap.link === true && Array.isArray(d.objects) && roleId !== 'uit') {
        const cardRevision = revision + 1;
        bar.append(btn('Связать с объектом', () => {
          if (live() && revision === cardRevision) return guard.leave(() => linkForm(d, initial));
        }));
      }
      const content = h('div', null, 'registry-detail'),
        sections = [['Общие сведения', p => {
          showData(p, data, isC ? cGeneral: oGeneral);
          if (openOrganization && Number.isSafeInteger(data.organization) && roleId !== 'uit') p.append(btn('Открыть организацию', () => guard.leave(() => openOrganization(data.organization)), 'linkbutton'));
        }]];
      if (has(data, isC ? cTerms: oTerms)) sections.push([isC ? 'Условия и исполнение': 'Сроки и состояние', p => {
        showData(p, data, isC ? cTerms: oTerms);
        if (isC && Number.isSafeInteger(data.previous_contract)) p.append(btn('Открыть предыдущий договор', () => go('contracts', data.previous_contract, undefined), 'linkbutton'));
      }]);
      const rel = isC ? d.objects: d.contracts;
      if (Array.isArray(rel) && roleId !== 'uit') sections.push([isC ? 'Объекты': 'Договоры', p => {
        if (!part5 && isC && cap.link === true) p.append(btn('Связать с объектом', () => linkForm(d), 'primary'));
        if (!rel.length) p.append(msg(isC ? 'Нет доступных связанных объектов. Черновик можно сохранить без объекта; подтверждение требует подтверждённый объект.': 'Нет доступных связанных договоров.'));
        for (const r of rel) {
          let card = h('article', null, 'ctr-record');
          card.append(btn(r.title ?? 'Карточка №' + r.id, () => go(other, r.id, undefined), 'linkbutton'));
          const values = rows(r, [
            'workflow',
            ...(r.version != null ? ['version']: []),
            'link_id',
            'relation_id',
            'relation_type',
            ...(own(r, 'link_version') ? ['link_version']: ['relation_version'])
          ]);
          if (values.length) card.append(dl(values));
          if (isC && cap.link === true) card.append(btn('Прекратить связь', () => simple(d, 'links', 'Прекращение связи с объектом', 'Прекратить связь', {action: 'remove', object_id: r.id}, 'Объекты'), 'secondary registry-danger'));
          p.append(card);
        }
      }]);
      if (!isC && Array.isArray(d.participants) && roleId !== 'uit') sections.push(['Участники', p => {
        if (!d.participants.length) p.append(msg('Нет доступных подтверждённых участников.'));
        for (const r of d.participants) {
          const a = h('article', null, 'ctr-record');
          a.append(h('strong', r.title ?? 'Участник'));
          if (own(r, 'role')) a.append(h('p', display(r.role)));
          p.append(a);
        }
      }]);
      if (Array.isArray(d.files) && roleId !== 'uit') sections.push(['Документы', p => {
        if (!d.files.length) p.append(msg('Нет доступных документов.'));
        for (const x of d.files) {
          let a = h('article', null, 'ctr-record');
          a.append(h('h3', x.name));
          a.append(dl(rows(x, ['visibility', 'size', 'mime', 'sha256'])));
          a.append(btn('Скачать ' + x.name, () => download(d, x)));
          p.append(a);
        }
      }]);
      if (Array.isArray(d.requests) && roleId !== 'uit') sections.push(['Изменения и допсоглашения', p => {
        if (!d.requests.length) p.append(msg('Нет доступных предложений изменений.'));
        for (const r of d.requests) {
          let a = h('article', null, 'ctr-record');
          a.append(h('h3', display(r.kind)));
          a.append(dl(rows(r, ['id', 'state', 'version', 'actor', 'stamp', 'reason', 'reviewer', 'review_reason', 'review_stamp'])));
          if (r.changes && typeof r.changes === 'object') a.append(dl(Object.entries(r.changes)));
          if (roleId === 'kau' && r.can_review === true && r.state === 'pending') {
            a.append(btn(
              'Подтвердить изменение',
              () => simple(d, 'changes/' + encodeURIComponent(r.id) + '/review', 'Подтверждение изменения', 'Подтвердить изменение', {action: 'confirm'}, 'Изменения и допсоглашения'),
              'primary'
            ));
            a.append(btn('Вернуть изменение', () => simple(d, 'changes/' + encodeURIComponent(r.id) + '/review', 'Возврат изменения', 'Вернуть изменение', {action: 'return'}, 'Изменения и допсоглашения')));
            a.append(btn(
              'Отклонить изменение',
              () => simple(d, 'changes/' + encodeURIComponent(r.id) + '/review', 'Отклонение изменения', 'Отклонить изменение', {action: 'reject'}, 'Изменения и допсоглашения'),
              'secondary registry-danger'
            ));
          }
          p.append(a);
        }
      }]);
      const relationEvents = Array.isArray(d.relation_history) ? d.relation_history: [],
        relationKeys = new Set(relationEvents.map(relationKey).filter(Boolean));
      if (Array.isArray(d.history) && roleId !== 'uit') sections.push(['История', p => {
        let count = 0;
        for (const r of d.history) {
          const duplicate = relationKeys.has(relationKey(r)),
            changes = Object.entries(r.changes || {}).filter(([k]) => !(duplicate && k === 'link'));
          if (duplicate && !changes.length) continue;
          let a = h('article', null, 'ctr-record');
          a.append(h('h3', r.version != null ? 'Версия карточки ' + r.version: 'Изменение карточки'));
          a.append(dl(rows(r, ['actor', 'stamp', 'reason', ...(!duplicate ? ['relation_id', 'link_id', 'relation_version', 'link_version', 'relation_type']: [])])));
          for (const [k, x] of changes) {
            const item = h('div', null, 'ctr-change');
            item.append(h('strong', label(k)));
            if (x && typeof x === 'object' && ('old' in x || 'new' in x)) {
              item.append(h('p', 'Было: ' + display(x.old)), h('p', 'Стало: ' + display(x.new)));
            } else item.append(h('p', display(x)));
            a.append(item);
          }
          p.append(a);
          count++;
        }
        if (!count) p.append(msg('Нет доступных записей истории карточки.'));
      }]);
      if (Array.isArray(d.relation_history) && roleId !== 'uit') sections.push(['История связей', p => {
        if (!relationEvents.length) p.append(msg('Нет доступных записей истории связей.'));
        const seen = new Set();
        for (const r of relationEvents) {
          const relation = relationInfo(r), key = relationKey(r);
          if (key && seen.has(key)) continue;
          if (key) seen.add(key);
          let a = h('article', null, 'ctr-record');
          const titleParts = [];
          if (relation.id != null) titleParts.push('Связь №' + relation.id);
          if (relation.version != null) titleParts.push('Версия связи ' + relation.version);
          a.append(h('h3', titleParts.join(' · ') || 'Изменение связи'));
          a.append(dl(rows(r, ['relation_type', 'contract_id', 'object_id', 'action', 'actor', 'stamp', 'reason', 'card_version'])));
          p.append(a);
        }
      }]);
      tabs(content, sections, initial);
      const reason = roleId === 'uit' ? '': returnedReason(d);
      const meta = dl(rows(d, ['id', 'version', 'workflow', 'quality']));
      meta.className = 'ctr-fields registry-meta';
      show(title, bar, meta, ...(reason ? [msg('Причина возврата: ' + reason, true)]: []), content);
      if (part5) onNavigate?.(d.id, d.title);
      title.focus();
    }
    function ordinaryFields(d) {
      return d.workflow === 'confirmed' ? (isC ? cOrdinary: oOrdinary): (isC ? cDraft: oDraft).filter(k => k !== 'organization');
    }
    function makeForm(titleText, helpText) {
      const title = heading(titleText), f = h('form', null, 'ctr-form'), feedback = h('div'), grid = h('div', null, 'ctr-grid');
      feedback.setAttribute('aria-live', 'polite');
      const [l, reason] = reasonInput();
      return {title, f, feedback, grid, reason, reasonLabel: l, helpText};
    }
    function finishForm(z, saveText, cancel) {
      const save = submit(saveText);
      add(z.f, z.grid, z.reasonLabel, z.feedback, add(h('div', null, 'ctr-toolbar'), save, btn('Отмена', () => guard.leave(cancel))));
      show(z.title, h('p', z.helpText, 'help'), z.f);
      guard.watch(z.f);
      z.title.focus();
      return save;
    }
    function stale(e) {
      return Number(e?.status) === 409 && /верси|устар|конфликт/i.test(errorText(e)) && !/дубликат|дублиру/i.test(errorText(e));
    }
    function handleError(e, z, refresh) {
      z.feedback.replaceChildren(msg(errorText(e), true));
      if (stale(e) && refresh) z.feedback.append(btn('Получить актуальную версию', refresh));
    }
    function form(d) {
      const isNew = !d;
      const z = makeForm(isNew ? 'Новый ' + singular: 'Редактирование', isNew ? 'Сохранение создаёт учебный черновик. Объект договора можно связать позже.': 'Обычная правка сохраняется с основанием. Защищённые условия подтверждённой карточки меняются отдельным предложением.');
      const values = {...(d?.data || {}), title: d?.title ?? ''},
        keys = isNew ? (isC ? cDraft: oDraft): ordinaryFields(d).filter(k => k === 'title' || own(values, k));
      let version = d?.version, baseline = {...values}, inputs = {};
      for (const k of keys) {
        let preferred = k === 'organization' && isNew ? (orgId ?? (orgs.length === 1 ? orgs[0].id: '')): values[k];
        const required = isNew && (['title', 'source'].includes(k) || (isC && k === 'subject') || (!isC && k === 'address') || (roleId !== 'member' && k === 'organization')) || part5 && (['title', 'source'].includes(k) || isC && k === 'subject');
        if (k === 'organization' && roleId === 'member' && !orgs.length) continue;
        const [l, x] = field(k, preferred, required, orgs);
        inputs[k] = x;
        z.grid.append(l);
      }
      let previous = null, previousRevision = 0;
      if (isC && (isNew || d.workflow !== 'confirmed')) {
        previous = choices('previous_contract', [['', 'Не связан']], values.previous_contract);
        z.grid.append(add(h('label', 'Предыдущий договор (повторная закупка)'), previous));
        inputs.previous_contract = previous;
      }
      if (part5) z.grid.append(R.duplicateHint(z.f, section, lastItems, () => ({...values, ...Object.fromEntries(Object.entries(inputs).map(([k, x]) => [k, x.value]))}), d?.id));
      const save = finishForm(z, 'Сохранить', () => isNew ? back(): detail(d));
      async function loadPrevious() {
        if (!previous) return;
        const formRevision = revision, attempt = ++previousRevision, org = inputs.organization?.value || values.organization || orgId;
        if (!org) {
          previous.replaceChildren();
          let empty = h('option', 'Сначала выберите организацию');
          empty.value = '';
          previous.append(empty);
          previous.value = '';
          previous.disabled = true;
          guard.sync(previous);
          return;
        }
        previous.disabled = true;
        try {
          const result = await api(listUrl('contracts', '', org), 'GET');
          if (revision !== formRevision || attempt !== previousRevision || !live()) return;
          const available = (result.items || []).filter(x => x.id !== d?.id && ['confirmed', 'archived'].includes(x.workflow));
          previous.replaceChildren();
          for (const [v, t] of [['', 'Не связан'], ...available.map(x => [x.id, x.title])]) {
            let o = h('option', t);
            o.value = String(v);
            previous.append(o);
          }
          const old = String(values.previous_contract ?? '');
          previous.value = available.some(x => String(x.id) === old) ? old: '';
          previous.disabled = !available.length || !!old && !available.some(x => String(x.id) === old);
          guard.sync(previous);
        } catch (ex) {
          if (revision === formRevision && attempt === previousRevision && live()) {
            previous.replaceChildren();
            let o = h('option', 'Нет доступных предыдущих договоров');
            o.value = '';
            previous.append(o);
            previous.value = '';
            previous.disabled = true;
            guard.sync(previous);
          }
        }
      }
      if (previous && inputs.organization) inputs.organization.addEventListener('change', () => loadPrevious());
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        z.feedback.replaceChildren();
        if (part5 && !R.validate(z.f, z.feedback)) return;
        save.disabled = true;
        const v = revision,
          entered = Object.fromEntries(Object.entries(inputs).filter(([, x]) => !x.disabled).map(([k, x]) => [k, x.value.trim()]));
        const changes = Object.fromEntries(Object.entries(entered).filter(([k, x]) => x !== String(baseline[k] ?? '')));
        try {
          let next;
          if (isNew) {
            let {title, ...data} = entered;
            data = Object.fromEntries(Object.entries(data).filter(([, x]) => x !== ''));
            if (data.organization) data.organization = Number(data.organization);
            if (data.previous_contract) data.previous_contract = Number(data.previous_contract);
            next = await api(base, 'POST', {title, data, reason: z.reason.value.trim()});
          } else {
            if (!Object.keys(changes).length) {
              z.feedback.append(msg('Нет изменений.'));
              return;
            }
            if (own(changes, 'previous_contract') && changes.previous_contract) changes.previous_contract = Number(changes.previous_contract);
            next = await api(appPath(d.id) + '/edit', 'POST', {version, changes, reason: z.reason.value.trim()});
          }
          if (v !== revision || !live()) return;
          detail(next);
          tell(isNew ? 'Учебный черновик создан.': 'Изменения сохранены.');
        }
        catch (ex) {
          if (v !== revision || !live()) return;
          if (denied(ex)) {
            if (part5) await deniedForm(); else {
              tell('Доступ изменён или операция недоступна.', true);
              if (isNew) await list(); else await open(d.id);
            }
            return;
          }
          handleError(
            ex,
            z,
            isNew ? undefined: async() => {
              try {
                const fresh = await api(appPath(d.id), 'GET');
                if (v !== revision || !live()) return;
                if (!fresh.capabilities?.edit) {
                  if (part5) await deniedForm(); else detail(fresh);
                  return;
                }
                const latest = {...fresh.data, title: fresh.title};
                if (part5) for (const [k, x] of Object.entries(inputs)) if ((!ordinaryFields(fresh).includes(k) && !(k === 'previous_contract' && fresh.workflow !== 'confirmed')) || !own(latest, k)) {
                  x.value = '';
                  x.disabled = true;
                  if (x.parentNode) x.parentNode.hidden = true;
                  guard.sync(x);
                  delete inputs[k];
                }
                const comparison = h('div', null, 'ctr-record');
                comparison.append(h('h3', 'Актуальная версия ' + fresh.version));
                for (const [k, x] of Object.entries(changes)) if (own(inputs, k) && own(latest, k)) comparison.append(h('p', label(k) + ': сейчас «' + display(latest[k]) + '», ваш ввод «' + display(x) + '»'));
                comparison.append(btn('Продолжить с актуальной версией', () => {
                  if (!live() || v !== revision) return;
                  version = fresh.version;
                  baseline = latest;
                  for (const [k, x] of Object.entries(inputs)) {
                    if ((!ordinaryFields(fresh).includes(k) && !(k === 'previous_contract' && fresh.workflow !== 'confirmed')) || !own(latest, k)) {
                      x.disabled = true;
                      delete inputs[k];
                    } else if (!own(changes, k)) {
                      x.value = latest[k] ?? '';
                      guard.sync(x);
                    }
                  }
                  z.feedback.replaceChildren(msg('Проверьте значения и нажмите «Сохранить» повторно.'));
                }));
                z.feedback.replaceChildren(comparison);
              } catch (err) {
                if (!live() || v !== revision) return;
                if (part5 && denied(err)) await deniedForm(); else z.feedback.append(msg(errorText(err), true));
              }
            }
          );
        } finally {
          save.disabled = false;
        }
      });
      return loadPrevious();
    }
    function simple(d, action, titleText, saveText, extra = {}, tab = 'Общие сведения') {
      const z = makeForm(titleText, 'Укажите основание. Сервер повторно проверит полномочия, состояние и версию карточки.');
      if (action === 'review' && extra.action === 'confirm' && isC && !d.objects?.length) z.grid.append(msg('У договора нет подтверждённой связи с объектом. Подтверждение невозможно без неё.', true));
      if (part5 && action === 'review' && extra.action === 'confirm') {
        const required = (isC ? ['number', 'date', 'subject', 'customer', 'price', 'currency', 'start', 'end']: ['address', 'region', 'work_type']).filter(k => own(d.data, k) && (d.data[k] === null || d.data[k] === ''));
        if (required.length) z.grid.append(msg('Перед подтверждением заполните: ' + required.map(label).join(', ') + '.', true));
      }
      if (action.startsWith('changes/')) z.grid.append(msg('Решение по предложению не является юридически значимой подписью.'));
      const save = finishForm(z, saveText, () => detail(d, tab));
      bindAction(z, save, d, action, () => extra, tab);
    }
    function bindAction(z, save, d, action, body, tab) {
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        z.feedback.replaceChildren();
        if (part5 && !R.validate(z.f, z.feedback)) return;
        save.disabled = true;
        const v = revision;
        try {
          const next = await api(appPath(d.id) + '/' + action, 'POST', {version: d.version, ...body(), reason: z.reason.value.trim()});
          if (v !== revision || !live()) return;
          detail(next, tab);
          tell('Операция выполнена.');
        } catch (ex) {
          if (v !== revision || !live()) return;
          if (part5 && denied(ex)) {
            await deniedForm();
            return;
          }
          handleError(ex, z, () => guard.leave(() => open(d.id, tab)));
          if (denied(ex)) z.feedback.append(btn('Вернуться к доступным карточкам', () => list()));
        } finally {
          save.disabled = false;
        }
      });
    }
    async function linkForm(d, cancelTab = 'Объекты') {
      const z = makeForm('Связать с объектом', 'Можно выбрать только доступную карточку. Повторное добавление не создаёт вторую активную связь.');
      const save = finishForm(z, 'Добавить связь', () => detail(d, cancelTab));
      save.disabled = true;
      const v = revision;
      z.grid.append(msg('Загрузка доступных объектов…'));
      try {
        const found = await api(listUrl('objects'), 'GET');
        if (v !== revision || !live()) return;
        const used = new Set((d.objects || []).map(x => x.id));
        const candidates = (found.items || []).filter(x => !used.has(x.id));
        const sel = choices('object_id', [['', 'Выберите объект'], ...candidates.map(x => [x.id, x.title + ' — ' + display(x.workflow)])], '');
        sel.required = true;
        z.grid.replaceChildren(add(h('label', 'Объект *'), sel));
        guard.sync(sel);
        if (!candidates.length) z.grid.append(msg('Нет доступных объектов для новой связи.'));
        if (canMutate && found.can_create === true) z.grid.append(btn('Перейти к объектам', () => go('objects', undefined, orgId)));
        save.disabled = !candidates.length;
        bindAction(z, save, d, 'links', () => ({action: 'add', object_id: Number(sel.value)}), 'Объекты');
      } catch (e) {
        if (v === revision && live()) z.grid.replaceChildren(msg(errorText(e), true));
      }
    }
    function proposal(d) {
      const z = makeForm('Предложить изменение', 'До отдельного подтверждения действующие данные и первоначальные условия не меняются.');
      const types = isC ? ['terms', 'status', 'amendment', 'correction', 'archive', 'responsible']: ['terms', 'status', 'correction', 'archive', 'responsible'];
      const kind = choices('kind', types.map(k => [k, vocab[k]]), types[0]);
      const bodyFields = h('div', null, 'ctr-grid');
      z.grid.append(add(h('label', 'Вид изменения'), kind), bodyFields);
      let controls = {};
      const value = {...(d.data || {}), title: d.title};
      function redraw() {
        const k = kind.value || types[0];
        let fields = [];
        if (k === 'terms') fields = isC ? ['price', 'currency', 'start', 'end', 'advance']: ['start', 'end'];
        if (k === 'status') fields = [isC ? 'execution_status': 'status'];
        if (k === 'amendment') fields = ['amendment_number', 'amendment_date', 'amendment_source', 'price', 'currency', 'start', 'end', 'advance'];
        if (k === 'correction') fields = (isC ? ['title', 'number', 'date', 'subject', 'customer', 'customer_inn', 'procurement_type', 'source', 'external_id', 'eis_id']: ['title', 'address', 'region', 'work_type', 'object_type', 'object_code', 'technical_customer', 'contractor', 'source', 'external_id']).filter(x => own(value, x));
        if (k === 'responsible') fields = ['responsible'];
        controls = {};
        bodyFields.replaceChildren();
        if (k === 'archive') bodyFields.append(msg('Архивирование требует отдельного решения. Записи и история не удаляются.'));
        for (const x of fields) {
          const isMeta = x.startsWith('amendment_');
          const required = isMeta || k === 'status' || x === 'responsible';
          const [l, c] = field(x, isMeta ? '': value[x], required);
          controls[x] = c;
          bodyFields.append(l);
        }
      }
      kind.addEventListener('change', redraw);
      redraw();
      const save = finishForm(z, 'Отправить предложение', () => detail(d));
      bindAction(
        z,
        save,
        d,
        'changes',
        () => {
          const k = kind.value || types[0], changes = {};
          for (const [f, x] of Object.entries(controls)) {
            const v = x.value.trim();
            if (f === 'amendment_source') changes.source = v; else if (f.startsWith('amendment_') || v !== String(value[f] ?? '')) changes[f] = v;
          }
          return {kind: k, changes};
        },
        'Изменения и допсоглашения'
      );
    }
    function fileForm(d) {
      const z = makeForm('Прикрепление учебного документа', 'Учебные TXT/PDF до 256 КБ. Разрешение на файл проверяется отдельно.');
      const file = h('input');
      file.type = 'file';
      file.name = 'file';
      file.required = true;
      file.accept = '.txt,.pdf,text/plain,application/pdf';
      const vis = choices('visibility', roleId === 'member' ? [['member', 'Разрешён члену']]: [['internal', 'Внутренний'], ['member', 'Разрешён члену']], roleId === 'member' ? 'member': 'internal');
      add(z.grid, add(h('label', 'Файл *'), file), add(h('label', 'Доступ'), vis));
      const save = finishForm(z, 'Прикрепить', () => detail(d, 'Документы'));
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (save.disabled || !live()) return;
        z.feedback.replaceChildren();
        if (part5 && !R.validate(z.f, z.feedback)) return;
        save.disabled = true;
        const v = revision;
        try {
          const f = file.files[0];
          if (!f || f.size < 1 || f.size > 256 * 1024 || !/[.](pdf|txt)$/i.test(f.name)) throw Error('Выберите непустой TXT или PDF до 256 КБ.');
          const bytes = new Uint8Array(await f.arrayBuffer());
          if (v !== revision || !live()) return;
          let binary = '';
          for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
          const next = await api(
            appPath(d.id) + '/files',
            'POST',
            {
              version: d.version,
              name: f.name,
              mime: /[.]pdf$/i.test(f.name) ? 'application/pdf': 'text/plain',
              content_b64: btoa(binary),
              visibility: vis.value,
              reason: z.reason.value.trim()
            }
          );
          if (v !== revision || !live()) return;
          detail(next, 'Документы');
          tell('Документ прикреплён.');
        } catch (ex) {
          if (v === revision && live()) {
            if (part5 && denied(ex)) await deniedForm(); else handleError(ex, z, () => guard.leave(() => open(d.id, 'Документы')));
          }
        } finally {
          save.disabled = false;
        }
      });
    }
    async function download(d, f) {
      try {
        const response = await fetch(appPath(d.id) + '/files/' + encodeURIComponent(f.id), {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!response.ok) throw Object.assign(Error('Документ недоступен.'), {status: response.status});
        const blob = await response.blob();
        if (!live()) return;
        const url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = f.name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (ex) {
        tell(errorText(ex), true);
        if (denied(ex) && live()) await open(d.id, 'Документы');
      }
    }
    if (initialId != null) await open(initialId); else await list();
  }
  window.ContractUI = Object.freeze({render});
})();
