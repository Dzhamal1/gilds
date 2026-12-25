/* Часть 11: учётные финансовые факты, предложения и отдельные подтверждения; без денежных операций. */
(function() {
  'use strict';
  const BASE = '/api/finance11', PAGE = 25, MAX = 2 * 1024 * 1024;
  // Метаданные представления не выдают прав; актуальные поля и действия сверяет сервер.
  const {names, titles, words, label, biz, writers, idOK, money, val, T4, schemas, parseSchedule, parseLinks, nullable} = window.Finance11Metadata;
  const h = (tag, t, cl) => {
    let n = document.createElement(tag);
    if (t !== undefined && t !== null) n.textContent = String(t);
    if (cl) n.className = cl;
    return n;
  };
  const btn = (t, fn, cl = 'secondary') => {
    let b = h('button', t, cl);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const heading = t => {
    let n = h('h2', t);
    n.tabIndex = -1;
    return n;
  };
  const msg = (t, bad = false) => {
    let n = h('p', t, 'f11-message' + (bad ? ' f11-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  };
  const bar = (...x) => {
    let n = h('div', null, 'f11-bar');
    n.append(...x);
    return n;
  };
  const object = v => {
    if (typeof v === 'string') {
      try {
        return JSON.parse(v);
      } catch{
        return null;
      }
    }
    return v;
  };
  function table(cols, rows, title) {
    let t = h('table'), head = h('thead'), r = h('tr');
    t.setAttribute('aria-label', title);
    for (let c of cols) {
      let th = h('th', c);
      th.setAttribute('scope', 'col');
      r.append(th);
    }
    head.append(r);
    let b = h('tbody');
    for (let row of rows) {
      let tr = h('tr');
      for (let v of row) {
        let td = h('td');
        if (v && typeof v === 'object' && v.tagName) td.append(v); else td.textContent = String(v ?? 'Неизвестно');
        tr.append(td);
      }
      b.append(tr);
    }
    t.append(head, b);
    let wrap = h('div', null, 'f11-scroll');
    wrap.tabIndex = 0;
    wrap.setAttribute('aria-label', title);
    wrap.append(t);
    return wrap;
  }
  function facts(row, fields) {
    let d = h('dl', null, 'f11-facts');
    for (let k of fields) {
      if (!Object.hasOwn(row || {}, k)) continue;
      d.append(h('dt', label[k] || k), h('dd', val(row[k], k)));
    }
    return d;
  }
  function field(name, caption, type = 'text', required = true, options) {
    let x = h(type === 'select' ? 'select': type === 'textarea' ? 'textarea': 'input');
    x.name = name;
    x.required = required;
    if (type === 'select') {
      let empty = h('option', '— Выберите —');
      empty.value = '';
      x.append(empty);
      for (let [id, t] of options || []) {
        let o = h('option', t);
        o.value = String(id);
        x.append(o);
      }
    } else if (type !== 'textarea') x.type = type;
    if (type === 'textarea') x.rows = 3;
    if (type === 'number') {
      x.min = '1';
      x.step = '1';
    }
    let l = h('label', caption + (required ? ' *': ''));
    l.append(x);
    return [l, x];
  }
  const files64 = async f => {
    if (!f || !f.size || f.size > MAX) throw Error('Выберите локальный файл до 2 МБ');
    let a = new Uint8Array(await f.arrayBuffer()), s = '';
    for (let i = 0; i < a.length; i += 8192) s += String.fromCharCode(...a.subarray(i, i + 8192));
    return btoa(s);
  };
  const string64 = s => {
    let a = new TextEncoder().encode(s);
    if (!a.length || a.length > MAX) throw Error('Недопустимый размер строки');
    let b = '';
    for (let i = 0; i < a.length; i += 8192) b += String.fromCharCode(...a.subarray(i, i + 8192));
    return btoa(b);
  };
  // Активность привязана к вызову render, а не только к существованию контейнера.
  const mounts = new WeakMap();
  async function render(root, o = {}) {
    const generation = {};
    mounts.set(root, generation);
    const {api, registerDirty = () => {}, notify = () => {}, onNavigate = () => {}, navigate = () => {}, isActive = () => true} = o,
      role = typeof o.role === 'object' ? o.role.id: o.role,
      tech = role === 'uit',
      section = String(o.section || 'finance11-overview').replace(/^finance11-/, '');
    const rememberedView = window.RegistryTable?.view?.(o, 'finance11:' + section);
    const previousList = !idOK(o.initialId) ? rememberedView?.finance: null;
    const page = h('section', null, 'f11-page');
    root.replaceChildren(page);
    let rev = 0,
      dirty = null,
      busy = false,
      accounts = [],
      filter = o.initialFilter && typeof o.initialFilter === 'object' && !Array.isArray(o.initialFilter) ? {...o.initialFilter}: {...previousList?.filter},
      type = '',
      rowId = null,
      priorCursors = previousList?.priorCursors ? [...previousList.priorCursors]: [],
      cursor = previousList?.cursor || 0;
    const live = () => mounts.get(root) === generation && root.isConnected !== false && isActive(), valid = t => live() && t === rev;
    const show = (...nodes) => {
      if (live()) page.replaceChildren(...nodes);
    },
      head = t => heading(t),
      clear = () => {
        dirty = null;
        if (live()) registerDirty(null);
      };
    const guard = () => live() && !busy && (!dirty || dirty({clear: true}));
    const watch = fn => {
      let sig = fn();
      let f = ({clear: clean = true} = {}) => {
        if (busy) return false;
        if (fn() !== sig && !window.confirm('Есть несохранённые данные. Покинуть форму?')) return false;
        if (clean) clear();
        return true;
      };
      f.isDirty = () => fn() !== sig;
      dirty = f;
      registerDirty(f);
    };
    const safeError = e => e?.status === 403 || e?.status === 404 ? 'Запись недоступна': e?.status === 401 ? 'Сеанс завершён': e?.status === 409 ? 'Конфликт версии: обновите данные. ' + (e.message || ''): e?.message || 'Ошибка запроса';
    const fail = e => {
      if (live()) {
        clear();
        show(head(names[section] || 'Финансы'), msg(safeError(e), true));
      }
    };
    const loading = t => show(head(t), msg('Загрузка…'));
    const path = (k, id) => BASE + '/' + k + (idOK(id) ? '/' + id: '');
    const cap = (a, op) => a?.capabilities?.[op] === true;
    const canAccount = (op, id) => accounts.some(a => (id === undefined || a.id === id) && cap(a, op));
    const financial = role !== 'uit' && biz.includes(role);
    const members = ['member', 'applicant', 'apu'];
    if (!names[section] || (!financial && !tech && !members.includes(role)) || (members.includes(role) && !['member', 'case'].includes(section)) || (section === 'member' && role !== 'member') || (section === 'case' && !members.includes(role))) {
      show(head('Финансы'), msg('Раздел недоступен для текущего назначения.', true));
      return;
    }
    const tabsFor = {
      vv: ['accounts', 'entries', 'placements', 'acts', 'fund-acts'],
      odo: ['accounts', 'entries', 'placements', 'loans', 'acts', 'fund-acts'],
      movements: ['entries', 'proposals', 'evidence'],
      imports: ['imports', 'evidence'],
      reconciliations: ['reconciliations', 'imports'],
      obligations: ['obligations', 'rules', 'allocations', 'charge-corrections', 'markers', 'member-acts'],
      loans: ['loans', 'loan-allocations', 'loan-terms', 'loan-handoffs', 'loan-voids'],
      security: ['security'],
      review: [
        'proposals',
        'imports',
        'reconciliations',
        'allocations',
        'obligations',
        'rules',
        'charge-corrections',
        'markers',
        'member-acts',
        'fund-acts',
        'loans',
        'loan-allocations',
        'security',
        'placements',
        'loan-terms',
        'placement-terms',
        'loan-handoffs',
        'loan-voids'
      ],
      acts: ['acts', 'fund-acts', 'member-acts']
    };
    if (section === 'vv' || section === 'odo') filter.fund = section.toUpperCase();
    function tabbar() {
      return bar(...(tabsFor[section] || []).filter(k => !tech || ['accounts', 'entries', 'proposals', 'evidence', 'imports', 'reconciliations', 'acts', 'fund-acts', ...T4].includes(k)).map(k => {
        let b = btn(titles[k], () => openList(k, true), 'f11-tab');
        b.setAttribute('aria-pressed', String(k === type));
        return b;
      }));
    }
    const breadcrumbs = (id, t) => onNavigate(id, t);
    function form(title, descriptors, save, back, defaults = {}, op = null) {
      const f = h('form', null, 'f11-form'), status = h('div'), fields = {};
      for (let [k, c, t = 'text', required = true, opts] of descriptors) {
        let options = t === 'account' ? accounts.filter(a => (!filter.fund || a.fund === filter.fund) && (!op || cap(a, op))).map(a => [a.id, a.alias || 'Счёт №' + a.id]): (opts || []).map(v => Array.isArray(v) ? v: [v, val(v)]);
        let [l, x] = t === 'account' ? window.Control9UI.searchField(k,c,[['','Выберите'],...options],'',required):field(k, c, t, required, options);
        if (k === 'prior_level') x.min = '0';
        if (defaults[k] !== undefined && defaults[k] !== null) x.value = String(defaults[k]);
        fields[k] = x;
        f.append(l);
      }
      const signature = () => JSON.stringify(Object.entries(fields).map(([k, x]) => [k, x.value, x.files?.[0]?.name, x.files?.[0]?.size]));
      const submit = h('button', 'Сохранить', 'primary');
      submit.type = 'submit';
      f.append(status, bar(submit, btn('Отмена', back)));
      watch(signature);
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (busy || !live()) return;
        let current = rev, b = {};
        try {
          for (let [k, c, t = 'text', required = true] of descriptors) {
            let x = fields[k], v = t === 'file' ? x.files?.[0]: String(x.value || '').trim();
            if (required && !v) throw Error('Заполните: ' + c);
            if (v) {
              if (t === 'number' || t === 'account') {
                v = Number(v);
                if (k === 'prior_level' ? (!Number.isSafeInteger(v) || v < 0): !idOK(v)) throw Error('Некорректный номер: ' + c);
              }
              b[k] = v;
            }
          }
          busy = true;
          submit.disabled = true;
          await save(b, current);
          if (valid(current)) {
            clear();
            notify('Учебная запись сохранена');
          }
        } catch (e) {
          if (valid(current)) {
            if (e?.status === 401 || e?.status === 403 || e?.status === 404) {
              fail(e);
            } else {
              status.replaceChildren(msg(safeError(e), true));
              if (e?.status === 409) status.append(btn('Проверить текущую версию', back));
            }
          }
        } finally {
          busy = false;
          submit.disabled = false;
        }
      });
      page.append(head(title), f);
    }
    async function overview() {
      let t = ++rev;
      loading(names.overview);
      try {
        const d = await api(path('funds'), 'GET');
        if (!valid(t)) return;
        let items = d.items || [];
        let content = h('div', null, 'f11-kpis');
        for (let v of items) {
          let box = h('section', null, 'f11-kpi');
          box.append(
            h('h3', val(v.fund)),
            h('strong', tech ? 'Техническая область': money(v.ledger_balance_cents)),
            h('p', tech ? 'Счета: ' + val(v.account_count): 'Учётный остаток · ' + val(v.coverage)),
            h('p', tech ? '': ('Банковский: ' + money(v.balance_cents))),
            btn('Открыть счета', () => navigate(v.fund === 'VV' ? 'finance11-vv': v.fund === 'ODO' ? 'finance11-odo': 'finance11-movements', undefined, undefined, {fund: v.fund}))
          );
          content.append(box);
        }
        show(
          head(names.overview),
          msg('Учебный контур · Только подтверждённые факты, не банковские операции.'),
          content,
          tech ? msg('Доступна только техническая информация.'): msg('Динамика: нет подтверждённого исторического ряда. Учётный остаток не равен банковскому и нормативному размеру фонда.')
        );
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    function query(k) {
      const params = new URLSearchParams();
      params.set('limit', String(PAGE));
      if (cursor) params.set(['rules', 'obligations', 'allocations', 'charge-corrections', 'markers', 'member-acts'].includes(k) ? 'after': 'cursor', String(cursor));
      let ledger = ['accounts', 'entries', 'proposals', 'evidence'].includes(k),
        recon = ['imports', 'reconciliations', 'acts', 'fund-acts'].includes(k),
        loan = T4.includes(k),
        ob = schemas[k] && !ledger && !recon && !loan;
      if (filter.account && k !== 'fund-acts' && k !== 'markers') params.set(ob ? 'account': 'account_id', String(filter.account));
      if (filter.fund && (ledger || recon || loan) && !(tech && k === 'fund-acts')) params.set('fund', filter.fund);
      if (filter.period && recon) params.set('period', filter.period);
      if (filter.state && (['proposals', 'imports', 'reconciliations', 'acts', 'fund-acts'].includes(k) || loan)) params.set('state', filter.state);
      if (filter.q && !tech && (ledger || recon && k !== 'fund-acts' || loan)) params.set('q', filter.q);
      if (loan && ['loans', 'placements'].includes(k) && filter.as_of) params.set('as_of', filter.as_of);
      if (k === 'loans' && !tech && filter.org_id) params.set('org_id', filter.org_id);
      if (k === 'entries') {
        if (filter.start) params.set('start', filter.start);
        if (filter.end) params.set('end', filter.end);
      }
      return '?' + params.toString();
    }
    function filterbar(k) {
      const f = h('form', null, 'f11-filter'), inputs = {};
      const L = ['accounts', 'entries', 'proposals', 'evidence'].includes(k),
        R = ['imports', 'reconciliations', 'acts', 'fund-acts'].includes(k),
        L4 = T4.includes(k);
      let fields = [];
      if (k !== 'fund-acts' && k !== 'markers') fields.push(['account', 'Счёт', 'select', false, accounts.map(a => [a.id, a.alias || 'Счёт №' + a.id])]);
      if ((L || R || L4) && !['vv', 'odo'].includes(section) && !(tech && k === 'fund-acts')) fields.push([
        'fund',
        'Фонд',
        'select',
        false,
        [['VV', 'КФ ВВ'], ['ODO', 'КФ ОДО'], ['OPERATING', 'Обычные взносы']].filter(v => k !== 'fund-acts' || v[0] !== 'OPERATING')
      ]);
      if (R) fields.push(['period', 'Месяц', 'month', false]);
      if (k === 'entries') fields.push(['start', 'С', 'date', false], ['end', 'По', 'date', false]);
      if (L4 && ['loans', 'placements'].includes(k)) fields.push(['as_of', 'На дату', 'date', false]);
      if (k === 'loans' && !tech) fields.push(['org_id', 'Организация №', 'number', false]);
      if (!tech && (L || R && k !== 'fund-acts' || L4)) fields.push(['q', 'Поиск', 'text', false]);
      let ss = {
        proposals: ['pending', 'confirmed', 'duplicate', 'returned', 'rejected'],
        imports: ['preview', 'submitted', 'confirmed', 'returned', 'rejected'],
        reconciliations: ['draft', 'submitted', 'operational', 'act_approved', 'returned', 'rejected', 'superseded'],
        acts: ['operational', 'act_approved'],
        'fund-acts': ['pending', 'act_approved', 'returned', 'rejected']
      }[k] || (L4 ? ['pending', 'confirmed', 'returned', 'rejected', ...(['loans', 'placements'].includes(k) ? ['voided']: [])]: null);
      if (ss) fields.push(['state', 'Состояние', 'select', false, ss.map(s => [s, val(s)])]);
      for (let [n, c, t, r, opts] of fields) {
        let [l, x] = n === 'account' ? window.Control9UI.searchField(n,c,[['','Все счета'],...opts],String(filter[n]||''),false):field(n, c, t, r, opts);
        x.value = String(filter[n] || '');
        inputs[n] = x;
        f.append(l);
      }
      let b = h('button', 'Применить', 'secondary');
      b.type = 'submit';
      f.append(b);
      f.addEventListener('submit', e => {
        e.preventDefault();
        for (let [n, x] of Object.entries(inputs)) filter[n] = x.value;
        cursor = 0;
        priorCursors = [];
        openList(k);
      });
      return f;
    }
    const opFor = {
      evidence: 'evidence',
      proposals: 'propose',
      imports: 'reconcile',
      reconciliations: 'reconcile',
      rules: 'obligations',
      obligations: 'obligations',
      allocations: 'allocate',
      'charge-corrections': 'obligations',
      markers: 'obligations',
      'member-acts': 'obligations',
      'fund-acts': 'review_reconciliation',
      loans: 'propose',
      'loan-allocations': 'allocate',
      security: 'propose',
      placements: 'propose'
    };
    function allowedCreate(k, d) {
      if (!financial) return false;
      const op = opFor[k];
      if (!op) return false;
      if (d?.can_create === false) return false;
      if (d?.can_create === true && (['imports', 'reconciliations', 'fund-acts'].includes(k) || T4.includes(k))) return true;
      return canAccount(op);
    }
    const fieldsBy = {
      accounts: ['alias', 'fund', 'currency', 'basis'],
      entries: ['account_id', 'booking_date', 'kind', 'direction', 'amount_cents', 'purpose', 'reversed_by'],
      proposals: ['account_id', 'kind', 'state', 'version', 'actor'],
      evidence: ['account_id', 'source_kind', 'source_ref', 'observed_at', 'sha256'],
      imports: ['account_id', 'source_kind', 'format', 'period_start', 'period_end', 'state', 'version'],
      reconciliations: ['account_id', 'period', 'revision', 'result', 'coverage', 'state'],
      acts: ['account_id', 'period', 'revision', 'state'],
      'fund-acts': ['fund', 'period', 'revision', 'state'],
      obligations: ['account_id', 'kind', 'period', 'due', 'amount_cents', 'paid_cents', 'remaining_cents', 'state'],
      rules: ['account_id', 'kind', 'rule_key', 'basis_method', 'prior_level', 'level', 'amount_cents', 'state'],
      allocations: ['event_id', 'obligation_id', 'amount_cents', 'state'],
      'charge-corrections': ['obligation_id', 'state'],
      markers: ['case_id', 'case_version', 'state'],
      'member-acts': ['org_id', 'episode', 'as_of', 'state'],
      loans: ['account_id', 'org_id', 'contract_number', 'issued_at', 'state', 'principal_cents', 'due_at'],
      'loan-allocations': ['event_id', 'loan_id', 'component', 'amount_cents', 'state'],
      security: ['loan_id', 'kind', 'amount_cents', 'state'],
      placements: ['account_id', 'contract_number', 'placed_at', 'state', 'nominal_cents'],
      'loan-terms': ['loan_id', 'terms_version', 'maturity_date', 'state'],
      'placement-terms': ['placement_id', 'terms_version', 'maturity_date', 'state'],
      'loan-handoffs': ['loan_id', 'state'],
      'loan-voids': ['loan_id', 'placement_id', 'state']
    };
    const techFields = ['account_id', 'fund', 'kind', 'state', 'version', 'booking_date', 'period', 'revision', 'format', 'created_at'];
    async function openList(k = type, reset = false, skip = false) {
      if (!skip && !guard()) return;
      if (reset || k !== type) {
        cursor = 0;
        priorCursors = [];
        if (k !== type) {
          delete filter.state;
          delete filter.q;
          if (section === 'review') filter.state = {proposals: 'pending', imports: 'submitted', reconciliations: 'submitted', 'fund-acts': 'pending'}[k] || (T4.includes(k) ? 'pending': '');
        }
      }
      type = k;
      rowId = null;
      clear();
      breadcrumbs(null, '');
      if (rememberedView) rememberedView.finance = {type, filter: {...filter}, priorCursors: [...priorCursors], cursor};
      let t = ++rev;
      loading(titles[k]);
      try {
        let d = await api(path(k) + query(k), 'GET');
        if (!valid(t)) return;
        if (cursor && !d.items?.length) {
          cursor = priorCursors.pop() ?? 0;
          return openList(k);
        }
        let fields = (fieldsBy[k] || ['state']).filter(v => !tech || techFields.includes(v)), rows = (d.items || []).filter(r => idOK(r.id));
        let toolbar = bar(btn('Обновить', () => openList(k)));
        if (k === 'imports') {
          // Прямые входы в прежние формы. Разрешение на импорт выдаёт сервер,
          // а список счетов формы ограничен доступом на сверку.
          if (d.can_create === true && allowedCreate(k, d) && accounts.some(a => (!filter.fund || a.fund === filter.fund) && cap(a, 'reconcile'))) {
            const openImport = format => { if (valid(t)) create(k, {format}); };
            toolbar.append(
              btn('CSV / JSON', () => openImport('csv'), 'primary'),
              btn('Ручная строка', () => openImport('manual'), 'secondary')
            );
          }
        } else if (allowedCreate(k, d) && (schemas[k] || ['proposals', 'loans', 'loan-allocations', 'security', 'placements'].includes(k))) toolbar.append(btn('Создать учебную запись', () => create(k), 'primary'));
        let pager = bar();
        if (priorCursors.length) pager.append(btn('Назад', () => {
          cursor = priorCursors.pop();
          openList(k);
        }));
        let next = d.next_cursor ?? d.next_after;
        if (idOK(next)) pager.append(btn('Далее', () => {
          priorCursors.push(cursor);
          cursor = next;
          openList(k);
        }));
        const positionKey = JSON.stringify([k, filter, cursor]);
        if (rememberedView && rememberedView.financeScroll?.key !== positionKey) rememberedView.financeScroll = {key: positionKey, top: 0, left: 0};
        const position = rememberedView?.financeScroll;
        const records = rows.length ? table(['Запись', ...fields.map(f => label[f] || f)], rows.map(r => [btn('№' + r.id, () => {
          captureScroll();
          return detail(k, r.id);
        }, 'linkbutton'), ...fields.map(f => val(r[f], f))]), titles[k]): msg('Нет записей в доступной области. Это не подтверждённый нулевой остаток.');
        function captureScroll() {
          if (position) {
            position.top = Math.max(0, Number(records.scrollTop) || 0);
            position.left = Math.max(0, Number(records.scrollLeft) || 0);
          }
        }
        if (position) records.addEventListener('scroll', captureScroll);
        show(
          head(names[section]),
          tabbar(),
          head(titles[k]),
          toolbar,
          filterbar(k),
          h('p', Number.isInteger(d.total) ? 'Записей в доступной области: ' + d.total: 'Записей в доступной области: ' + rows.length),
          records,
          pager
        );
        if (position) {
          records.scrollTop = position.top;
          records.scrollLeft = position.left;
        }
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    function actionForm(k, r, action, caption, extra = null) {
      const title = caption + ' · №' + r.id;
      const t = ++rev;
      show(head(titles[k]), btn('Назад к записи', () => detail(k, r.id)));
      let desc = [['reason', 'Основание', 'textarea']];
      if (extra) desc.push(...extra);
      form(
        title,
        desc,
        async(b, current) => {
          let endpoint = path(k, r.id) + (['allocations', 'loan-allocations'].includes(k) && action === 'reverse' ? '/reverse': [
            'proposals',
            'imports',
            'reconciliations',
            'acts',
            'fund-acts',
            'loans',
            'loan-allocations',
            'security',
            'placements',
            'loan-terms',
            'placement-terms',
            'loan-handoffs',
            'loan-voids'
          ].includes(k) ? '/action': '/review');
          let body = action === 'reverse' ? (k === 'loan-allocations' ? {version: r.version, ...b}: b): {version: r.version, action, ...b};
          let result = await api(endpoint, 'POST', body);
          if (valid(current)) {
            clear();
            busy = false;
            await detail(k, action === 'reverse' && idOK(result.id) ? result.id: r.id, true);
          }
        },
        () => detail(k, r.id)
      );
    }
    function importSubmit(r) {
      ++rev;
      show(head('Отправка пакета №' + r.id), msg('Выберите только допустимые строки. Для исключений и возможных дублей укажите отдельные основания.'));
      let selection = {};
      for (let x of r.rows || []) {
        if (x.state === 'duplicate') continue;
        let row = h('div', null, 'f11-import-line'), check = h('input');
        check.type = 'checkbox';
        check.name = 'select_' + x.id;
        check.checked = x.state === 'new';
        check.disabled = !['new', 'candidate'].includes(x.state);
        let [l, why] = field('reason_' + x.id, 'Основание по строке', 'text', false);
        let title = h('label', 'Строка ' + x.line + ' · ' + val(x.state));
        title.append(check);
        row.append(title, l);
        selection[x.id] = {check, why, x};
        page.append(row);
      }
      let f = h('form', null, 'f11-form'), [l, reason] = field('reason', 'Основание пакета', 'textarea');
      let status = h('div'), submit = h('button', 'Сохранить и отправить', 'primary');
      submit.type = 'submit';
      f.append(l, status, bar(submit, btn('Отмена', () => detail('imports', r.id))));
      page.append(f);
      watch(() => JSON.stringify([reason.value, ...Object.values(selection).map(s => [s.check.checked, s.why.value])]));
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (busy || !live()) return;
        let now = rev,
          b = {
            version: r.version,
            action: 'submit',
            reason: reason.value.trim(),
            selected: [],
            duplicate_reasons: {},
            excluded_reasons: {}
          };
        try {
          if (!b.reason) throw Error('Укажите основание пакета');
          for (let [id, s] of Object.entries(selection)) {
            let chosen = !s.check.disabled && s.check.checked, why = s.why.value.trim();
            if (chosen) b.selected.push(Number(id));
            if (chosen && s.x.state === 'candidate') {
              if (!why) throw Error('Укажите различающее основание строки ' + s.x.line);
              b.duplicate_reasons[id] = why;
            }
            if (!chosen) {
              if (!why) throw Error('Укажите основание исключения строки ' + s.x.line);
              b.excluded_reasons[id] = why;
            }
          }
          busy = true;
          submit.disabled = true;
          await api(path('imports', r.id) + '/action', 'POST', b);
          if (valid(now)) {
            clear();
            busy = false;
            await detail('imports', r.id, true);
          }
        } catch (e) {
          if (valid(now)) {
            if ([401, 403, 404].includes(e.status)) fail(e); else status.replaceChildren(msg(safeError(e), true));
          }
        } finally {
          busy = false;
          submit.disabled = false;
        }
      });
    }
    function proofButton(id) {
      return btn('Доказательство №' + id, () => detail('evidence', id), 'linkbutton');
    }
    function subTable(title, rows, keys) {
      if (!Array.isArray(rows) || !rows.length) return msg('Нет сведений: ' + title);
      return table(keys.map(k => label[k] || k), rows.map(r => keys.map(k => val(r[k], k))), title);
    }
    async function detail(k, id, skip = false) {
      if (!idOK(id) || !skip && !guard()) return;
      clear();
      type = k;
      rowId = id;
      let t = ++rev;
      loading(titles[k] || names[section]);
      try {
        let r = await api(path(k, id) + (['loans', 'placements'].includes(k) && filter.as_of ? '?as_of=' + encodeURIComponent(filter.as_of): ''), 'GET');
        if (!valid(t)) return;
        breadcrumbs(id, (titles[k] || 'Запись') + ' №' + id);
        let action = bar(btn('Назад к реестру', () => openList(k)), btn('Обновить', () => detail(k, id)));
        let nodes = [head(names[section]), tabbar(), head((titles[k] || 'Запись') + ' №' + id), action];
        let fields = tech ? techFields: [...new Set([
          ...(fieldsBy[k] || []),
          'state',
          'version',
          'coverage',
          'source_kind',
          'source_ref',
          'source_version',
          'observed_at',
          'evidence_id',
          'sha256',
          'snapshot_hash',
          'snapshot_sha256',
          'reason',
          'reviewer',
          'chair',
          'approved_at',
          'created_at',
          'payer_ref',
          'external_id',
          'bank_source',
          'org_id',
          'episode',
          'case_id',
          'case_version',
          'reverses_id',
          'reversed_by'
        ])];
        nodes.push(facts(r, fields));
        if (!tech) {
          if (r.reversed_by || r.active === false) nodes.push(msg('Отменён компенсирующим событием. История сохранена.'));
          if (idOK(r.evidence_id) && k !== 'evidence') nodes.push(proofButton(r.evidence_id));
          if (k === 'evidence') {
            nodes.push(msg('Доказательство — локальный файл; SHA-256 проверяется сервером. Само наличие файла не доказывает юридическую подлинность.'));
            action.append(btn('Получить локальную копию доказательства', async() => {
              if (busy || !live()) return;
              busy = true;
              try {
                const proof = await api(path(k, id) + '/content', 'GET');
                if (!valid(t)) return;
                const raw = atob(proof.content_b64);
                if (!raw.length || raw.length > MAX) throw Error('Недопустимый размер файла');
                let a = h('a', 'Сохранить локальную копию');
                let url = URL.createObjectURL(new Blob([Uint8Array.from(raw, x => x.charCodeAt(0))], {type: 'application/octet-stream'}));
                a.href = url;
                a.download = 'finance-proof-' + id + '.bin';
                a.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              } catch (e) {
                if (valid(t)) {
                  if ([401, 403, 404].includes(e.status)) fail(e); else page.append(msg(safeError(e), true));
                }
              } finally {
                busy = false;
              }
            }));
          }
          if (k === 'accounts') {
            let b = await api(path(k, id) + '/balance', 'GET');
            if (!valid(t)) return;
            nodes.push(
              head('Остатки'),
              facts(b, ['as_of', 'opening_cents', 'movement_net_cents', 'ledger_balance_cents', 'balance_cents', 'coverage']),
              msg('Учётный остаток не подтверждает банковский без сверки.')
            );
          }
          if (k === 'proposals' && r.payload) {
            let p = object(r.payload);
            if (p) nodes.push(head('Предложенный факт'), facts(p, Object.keys(label)));
          }
          if (k === 'imports') {
            nodes.push(head('Предварительная сверка строк'), table(
              ['Строка', 'Состояние', 'Дата', 'Сумма', 'Назначение', 'Диагностика'],
              (r.rows || []).map(x => [x.line, val(x.state), x.normalized?.booking_date || 'Неизвестно', val(x.normalized?.amount), val(x.normalized?.purpose), val(x.diagnostic)]),
              'Строки импорта'
            ));
            if (r.capabilities?.submit === true) action.append(btn('Отправить на проверку', () => importSubmit(r), 'primary'));
          }
          if (k === 'entries' && r.kind === 'movement' && r.direction === 'credit' && r.active === true && !r.transfer_id && canAccount('allocate', r.account_id)) {
            action.append(btn('Предложить распределение', () => allocationSuggestions(r), 'primary'));
          }
          if (k === 'entries' && r.active === true && canAccount('propose', r.account_id) && r.kind !== 'reversal') action.append(btn('Запросить компенсирующую запись', () => create('proposals', {account_id: r.account_id, kind: 'reversal', event_id: r.id})));
          if (['allocations', 'loan-allocations'].includes(k) && r.capabilities?.reverse === true) action.append(btn('Запросить компенсацию распределения', () => actionForm(k, r, 'reverse', 'Компенсация', [['evidence_id', 'Доказательство №', 'number']])));
          if (['loans', 'placements'].includes(k)) {
            let sum = r.summary || {};
            nodes.push(
              head('Подтверждённые компоненты'),
              facts(sum, [
                'principal_recorded_outstanding_cents',
                'principal_paid_cents',
                'interest_due_cents',
                'interest_paid_cents',
                'confirmed_overdue_cents',
                'nominal_recorded_outstanding_cents',
                'planned_interest_cents',
                'nominal_returned_cents',
                'as_of'
              ]),
              msg('Тело, проценты и обеспечение не являются денежным остатком фонда.')
            );
            if (r.terms) {
              nodes.push(
                head('Условия договора'),
                facts(r.terms, ['terms_version', 'effective_from', 'maturity_date', 'planned_interest_cents', 'interest_basis', 'evidence_id']),
                subTable('График', r.terms.schedule || r.schedule, ['slot_key', 'due_at', 'principal_due_cents', 'interest_due_cents'])
              );
            }
            for (let proof of [r.contract_evidence_id, r.decision_evidence_id]) if (idOK(proof)) nodes.push(proofButton(proof));
          }
          if (k === 'security') nodes.push(
            facts(r, ['security_key', 'limit_cents', 'valuation_cents', 'valuation_date', 'valuation_valid_until', 'expires_at', 'quality', 'responsible_login']),
            msg('Оценка обеспечения не равна денежному остатку.'),
            subTable('Связи с займами', r.links, ['loan_id', 'limit_cents'])
          );
          if (['loans', 'placements'].includes(k)) {
            let c = r.capabilities || {};
            if (c.create_terms === true) action.append(btn('Предложить новую версию условий', () => nestedLoan(k, r, 'terms')));
            if (c.create_allocation === true) action.append(btn('Предложить распределение поступления', () => create('loan-allocations', k === 'loans' ? {loan_id: r.id, terms_id: r.terms?.id}: {placement_id: r.id, terms_id: r.terms?.id})));
            if (c.create_handoff === true && k === 'loans') action.append(btn('Подготовить пакет юристу', () => nestedLoan(k, r, 'handoff')));
            if (c.void_observation === true) action.append(btn('Предложить исправление наблюдения', () => nestedLoan(k, r, 'void')));
            if (idOK(r.terms?.id)) nodes.push(btn('Открыть версию условий №' + r.terms.id, () => detail(k === 'loans' ? 'loan-terms': 'placement-terms', r.terms.id), 'linkbutton'));
          }
          if (k === 'loan-terms' && r.schedule) nodes.push(head('График'), subTable('График условий', r.schedule, ['slot_key', 'due_at', 'principal_due_cents', 'interest_due_cents']));
          if (k === 'loan-handoffs') nodes.push(msg('Локальный пакет. Не отправляет документы, не создаёт иск или санкцию.'));
          if (r.review) nodes.push(head('Независимое рассмотрение'), facts(r.review, ['state', 'reviewer', 'reason', 'reviewed_at']));
          const snap = object(r.snapshot);
          if (snap && typeof snap === 'object') {
            nodes.push(head('Снимок источников'), facts(snap, [
              'result',
              'coverage',
              'period',
              'as_of',
              'bank_opening_cents',
              'accounting_opening_cents',
              'ledger_opening_cents',
              'bank_closing_cents',
              'accounting_closing_cents',
              'cash_balance_cents',
              'ledger_balance_cents',
              'balance_cents',
              'difference_cents',
              'full_payment_date',
              'decision_number',
              'case_id',
              'case_version',
              'snapshot_hash',
              'evidence_snapshot_hash'
            ]));
            for (let [key, caption] of [
              ['accounts', 'Счета'],
              ['required_obligations', 'Применимые обязательства'],
              ['items', 'Строки'],
              ['differences', 'Расхождения'],
              ['matches', 'Совпадения']
            ]) if (Array.isArray(snap[key])) nodes.push(head(caption), subTable(
              caption,
              snap[key],
              [
                'id',
                'account_id',
                'kind',
                'period',
                'amount_cents',
                'cash_balance_cents',
                'state',
                'result',
                'type',
                'bank_rows',
                'accounting_rows',
                'event_ids',
                'reason',
                'snapshot_hash'
              ]
            ));
          }
          if (snap && typeof snap === 'object' && ['reconciliations', 'acts'].includes(k)) {
            for (let [n, caption] of [
              ['bank_source', 'Банковская выписка'],
              ['accounting_source', 'Копия учёта'],
              ['bank_balance_proof', 'Доказательство банковского остатка'],
              ['accounting_balance_proof', 'Доказательство учётного остатка']
            ]) {
              let q = snap[n];
              if (q) {
                nodes.push(head(caption), facts(q, ['source_kind', 'source_ref', 'source_version', 'observed_at', 'sha256', 'coverage']));
                if (idOK(q.evidence_id)) nodes.push(proofButton(q.evidence_id)); else if (n.endsWith('_proof') && idOK(q.id)) nodes.push(proofButton(q.id));
                if (n.endsWith('_source') && idOK(q.id)) nodes.push(btn('Открыть пакет №' + q.id, () => detail('imports', q.id), 'linkbutton'));
              }
            }
            if (snap.resolution) nodes.push(head('Устранение расхождений'), facts(snap.resolution, ['reason', 'responsible_login', 'due_at']));
          }
          if (Array.isArray(r.history)) nodes.push(head('История'), subTable('История', r.history, ['version', 'action', 'actor', 'role', 'reason', 'stamp']));
          const caps = r.capabilities || {};
          let review = r.can_review === true || caps.review === true;
          for (let [a, caption] of [
            ['submit', 'Отправить на проверку'],
            ['confirm', 'Подтвердить операционно'],
            ['return', 'Вернуть на доработку'],
            ['reject', 'Отклонить'],
            ['approve_act', 'Утвердить акт председателем']
          ]) {
            if ((a === 'submit' && k === 'imports') || !(caps[a] === true || review && ['confirm', 'return', 'reject'].includes(a))) continue;
            action.append(btn(a === 'confirm' && k !== 'reconciliations' ? 'Подтвердить проверку': caption, () => actionForm(k, r, a, caption), a === 'confirm' || a === 'approve_act' ? 'primary': 'secondary'));
          }
        }
        show(...nodes);
        page.querySelector?.('h2')?.focus();
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    async function allocationSuggestions(r) {
      if (!guard()) return;
      let t = ++rev;
      loading('Предложение распределения');
      try {
        let d = await api(path('allocation-suggestions', r.id), 'GET');
        if (!valid(t)) return;
        show(
          head('Распределение подтверждённого поступления №' + r.id),
          facts(d, ['unallocated_cents']),
          msg('Предложение не является оплатой. Остаток не распределяется автоматически. ' + val(d.quality)),
          table(
            ['Начисление', 'Осталось', 'Максимум', 'Основание'],
            (d.items || []).map(x => [
              btn('№' + x.obligation_id, () => create('allocations', {event_id: r.id, obligation_id: x.obligation_id}), 'linkbutton'),
              money(x.remaining_cents),
              money(x.maximum_cents),
              x.reason
            ]),
            'Точные сопоставления'
          ),
          bar(btn('Ручное предложение', () => create('allocations', {event_id: r.id})), btn('Назад к записи', () => detail('entries', r.id)))
        );
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    function nestedLoan(k, r, kind) {
      if (!guard()) return;
      ++rev;
      show(head(titles[k] + ' №' + r.id), msg('Учебный проект: не совершает банковскую или правовую операцию.'));
      let desc = [['evidence_id', 'Новое документированное доказательство №', 'number'], ['reason', 'Основание', 'textarea']],
        defaults = {},
        entity = kind === 'handoff' ? 'loan-handoffs': kind === 'void' ? 'loan-voids': k === 'loans' ? 'loan-terms': 'placement-terms';
      if (kind === 'terms') {
        desc.unshift(
          ['base_terms_id', 'Базовая версия №', 'number'],
          ['maturity_date', 'Срок', 'date'],
          ['effective_from', 'Действует с', 'date'],
          ['interest_basis', 'Договорное основание процентов', 'textarea', false]
        );
        defaults = {base_terms_id: r.terms?.id, maturity_date: r.terms?.maturity_date, interest_basis: r.terms?.interest_basis};
        if (k === 'loans') {
          desc.push(['schedule', 'График: ключ; дата; тело; проценты (пусто, если неизвестно)', 'textarea']);
          defaults.schedule = (r.terms?.schedule || []).map(x => [
            x.slot_key,
            x.due_at,
            Number.isSafeInteger(x.principal_due_cents) ? (x.principal_due_cents / 100).toFixed(2): '',
            Number.isSafeInteger(x.interest_due_cents) ? (x.interest_due_cents / 100).toFixed(2): ''
          ].join(';')).join('\n');
        } else desc.push(['planned_interest', 'План процентов (если известен)', 'text', false]);
      }
      form(
        kind === 'terms' ? 'Новая версия условий': kind === 'handoff' ? 'Пакет к передаче юристу': 'Документированное исправление',
        desc,
        async(b, t) => {
          if (kind === 'terms') {
            if (!('interest_basis' in b)) b.interest_basis = null;
            if (k === 'loans') b.schedule = parseSchedule(b.schedule); else if (!('planned_interest' in b)) b.planned_interest = null;
          }
          let res = await api(path(k, r.id) + '/' + kind, 'POST', b);
          if (valid(t)) {
            clear();
            busy = false;
            await detail(entity, res.id, true);
          }
        },
        () => detail(k, r.id),
        defaults
      );
    }
    function create(k, defaults = {}) {
      if (!guard() || !financial) return;
      clear();
      ++rev;
      show(head(titles[k]), msg('Локальные учебные документы. Запись не выполняет банковскую операцию.'), btn('Назад к реестру', () => openList(k)));
      const done = async(b, t) => {
        let r = await api(path(k), 'POST', b);
        if (valid(t)) {
          clear();
          busy = false;
          await detail(k, r.id, true);
        }
      };
      if (k === 'imports') {
        const common = [
          ['account_id', 'Счёт', 'account'],
          ['source_kind', 'Вид источника', 'select', true, ['statement', 'accounting_copy']],
          ['source_ref', 'Ссылка на источник'],
          ['source_version', 'Версия', 'number'],
          ['observed_at', 'Дата источника', 'date'],
          ['period_start', 'Начало периода', 'date'],
          ['period_end', 'Конец периода', 'date'],
          ['coverage', 'Заявленный охват', 'select', true, ['partial', 'full', 'unknown']]
        ];
        const chooser = bar(btn('CSV / JSON', () => create('imports', {format: 'csv'})), btn('Ручная строка', () => create('imports', {format: 'manual'})));
        page.append(chooser);
        if (defaults.format === 'manual') {
          let desc = common.filter(x => x[0] !== 'source_kind');
          desc.push(
            ['booking_date', 'Дата факта', 'date'],
            ['direction', 'Направление', 'select', true, ['credit', 'debit']],
            ['amount', 'Сумма, ₽'],
            ['bank_source', 'Банковский источник'],
            ['external_id', 'Внешний ключ', 'text', false],
            ['payer_ref', 'Плательщик', 'text', false],
            ['purpose', 'Назначение'],
            ['evidence_id', 'Отдельное доказательство №', 'number']
          );
          form(
            'Ручной ввод',
            desc,
            async(b, t) => {
              let a = accounts.find(a => a.id === b.account_id);
              let row = {account_alias: a.alias, currency: 'RUB'};
              for (let key of ['booking_date', 'direction', 'amount', 'bank_source', 'external_id', 'payer_ref', 'purpose']) if (b[key] !== undefined) {
                row[key] = b[key];
                delete b[key];
              }
              if (b.coverage === 'full') throw Error('Ручная строка не подтверждает полный охват');
              b.source_kind = 'manual_document';
              b.format = 'manual';
              b.content_b64 = string64(JSON.stringify({schema_version: 1, rows: [row]}));
              await done(b, t);
            },
            () => openList(k),
            {coverage: 'partial'},
            'reconcile'
          );
        }
        else {
          form(
            'Загрузка источника',
            common.concat([
              ['format', 'Формат', 'select', true, ['csv', 'json']],
              ['delimiter', 'Разделитель CSV', 'select', false, [[',', 'Запятая'], [';', 'Точка с запятой'], ['TAB', 'Табуляция']]],
              ['file', 'Локальный UTF-8 файл до 2 МБ', 'file']
            ]),
            async(b, t) => {
              if (b.format === 'json') delete b.delimiter; else if (!b.delimiter) throw Error('Выберите разделитель CSV'); else if (b.delimiter === 'TAB') b.delimiter = '\t';
              if (!b.file.name.toLowerCase().endsWith('.' + b.format)) throw Error('Расширение не соответствует формату');
              b.content_b64 = await files64(b.file);
              delete b.file;
              await done(b, t);
            },
            () => openList(k),
            {format: 'csv', delimiter: ';'},
            'reconcile'
          );
        }
        return;
      }
      if (k === 'proposals') {
        let kind = defaults.kind || 'movement';
        page.append(bar(...['movement', 'opening', 'transfer', 'reversal'].map(v => btn(val(v), () => create(k, {...defaults, kind: v})))));
        let desc = [['account_id', 'Счёт', 'account'], ['booking_date', 'Дата совершённого факта', 'date'], ['evidence_id', 'Доказательство №', 'number']];
        if (kind !== 'reversal') desc.push(['amount', 'Сумма, ₽']);
        if (kind === 'movement') desc.push(
          ['direction', 'Направление', 'select', true, ['credit', 'debit']],
          ['bank_source', 'Источник'],
          ['purpose', 'Назначение'],
          ['external_id', 'Внешний ключ', 'text', false],
          ['payer_ref', 'Плательщик', 'text', false],
          ['duplicate_reason', 'Основание различения дубля', 'text', false]
        );
        if (kind === 'transfer') desc.push(
          ['to_account_id', 'Второй счёт', 'account'],
          ['bank_source', 'Источник первого счёта'],
          ['external_id', 'Внешний ключ первого'],
          ['to_bank_source', 'Источник второго'],
          ['to_external_id', 'Внешний ключ второго'],
          ['to_evidence_id', 'Доказательство второго счёта №', 'number']
        );
        if (kind === 'reversal') desc.push(['event_id', 'Отменяемый факт №', 'number'], ['to_evidence_id', 'Доказательство второй стороны (для пары)', 'number', false]);
        desc.push(['reason', 'Основание', 'textarea']);
        form('Запрос: ' + val(kind), desc, async(b, t) => {
          const {account_id, reason, ...payload} = b;
          await done({account_id, kind, payload, reason}, t);
        }, () => openList(k), defaults, 'propose');
        return;
      }
      let desc = schemas[k];
      if (!desc) {
        page.append(msg('Форма этого вида недоступна.', true));
        return;
      }
      form(
        'Новая запись · ' + titles[k],
        desc,
        async(b, t) => {
          for (let x of nullable[k] || []) if (!(x in b)) b[x] = null;
          if (k === 'evidence') {
            b.content_b64 = await files64(b.file);
            delete b.file;
          }
          if (k === 'loans') b.schedule = parseSchedule(b.schedule);
          if (k === 'security') b.links = parseLinks(b.links);
          if (k === 'loan-allocations' && !!b.loan_id === !!b.placement_id) throw Error('Выберите только займ или размещение');
          if (k === 'fund-acts') {
            b.reconciliation_ids = b.reconciliation_ids.split(',').map(x => Number(x.trim()));
            if (!b.reconciliation_ids.length || b.reconciliation_ids.some(x => !idOK(x))) throw Error('Укажите номера сверок через запятую');
          }
          await done(b, t);
        },
        () => openList(k),
        defaults,
        opFor[k]
      );
    }
    let selectedProjection = Number(section === 'member' ? o.orgId || o.initialId: o.initialId || filter.caseId) || null;
    async function projectionPicker(cursor = 0) {
      let t = ++rev;
      loading(names[section]);
      try {
        const d = await api(section === 'member' ? '/api/cabinet7': '/api/membership7/cases?limit=25&cursor=' + Number(cursor || 0), 'GET');
        if (!valid(t)) return;
        const rows = (section === 'member' ? (d.organizations || []).filter(x => x.scopes?.includes('profile')): d.items || []).filter(x => idOK(x.id));
        let nodes = [head(names[section]), msg(section === 'member' ? 'Выберите организацию из вашей доступной области.': 'Выберите заявление из доступных дел.')];
        for (const x of rows) nodes.push(btn(x.title || 'Запись №' + x.id, () => {
          selectedProjection = Number(x.id);
          return safeProjection();
        }, 'linkbutton'));
        if (!rows.length) nodes.push(msg('Нет доступных записей.'));
        if (section === 'case' && idOK(d.next_cursor)) nodes.push(btn('Следующие дела', () => projectionPicker(d.next_cursor)));
        show(...nodes);
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    async function safeProjection() {
      let id = selectedProjection, endpoint = section === 'member' ? 'member-obligations': 'case-obligations';
      if (!idOK(id)) {
        return projectionPicker();
      }
      let t = ++rev;
      loading(names[section]);
      try {
        let r = await api(path(endpoint, id), 'GET');
        if (!valid(t)) return;
        let rows = (r.items || []);
        let nodes = [
          head(names[section]),
          btn('Выбрать другую запись', () => {
            selectedProjection = null;
            return projectionPicker();
          }),
          msg('Учебное состояние, без реальной оплаты. Отсутствие подтверждения не означает долг.')
        ];
        if (role === 'apu') nodes.push(facts(r, ['case_id', 'case_version', 'status', 'full_payment_date', 'marker_id', 'version', 'evidence_snapshot_hash'])); else nodes.push(table(
          ['Вид', 'Период', 'Срок', 'Начислено', 'Подтверждено', 'Остаётся', 'Состояние'],
          rows.map(x => [val(x.kind), val(x.period), val(x.due), money(x.amount_cents), money(x.paid_cents), money(x.remaining_cents), val(x.status)]),
          'Подтверждённые обязательства'
        ), ...(!rows.length ? [msg('Нет подтверждённых начислений. Проверяется.')]: []));
        if (section === 'member' && r.acts?.length) nodes.push(head('Акты сверки'), ...r.acts.map(x => btn('Акт №' + x.id + ' · ' + x.as_of, () => memberAct(x.id))));
        show(...nodes);
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    async function memberAct(id) {
      if (!guard() || role !== 'member' || !idOK(id)) return;
      let t = ++rev;
      loading('Акт расчётов');
      try {
        let r = await api(path('member-acts', id), 'GET');
        if (!valid(t)) return;
        show(
          head('Акт расчётов №' + id),
          facts(r, ['as_of', 'episode', 'current', 'acknowledged', 'snapshot_sha256']),
          msg('Ознакомление не является признанием долга или подтверждением платежа.'),
          subTable('Обязательства', r.items || r.obligations, ['kind', 'period', 'amount_cents', 'paid_cents', 'remaining_cents']),
          bar(btn('Назад', safeProjection), ...(r.capabilities?.acknowledge === true && r.current === true && !r.acknowledged ? [btn('Ознакомлен с актом', async() => {
            if (busy) return;
            busy = true;
            try {
              await api(path('member-acts', id) + '/acknowledge', 'POST', {version: r.version, snapshot_sha256: r.snapshot_sha256});
              if (valid(t)) {
                busy = false;
                await memberAct(id);
              }
            } catch (e) {
              if (valid(t)) fail(e);
            } finally {
              busy = false;
            }
          })]: []))
        );
      } catch (e) {
        if (valid(t)) fail(e);
      }
    }
    if (section === 'overview') {
      await overview();
      return;
    }
    if (section === 'member' || section === 'case') {
      await safeProjection();
      return;
    }
    let t = ++rev;
    loading(names[section]);
    try {
      const rows = await window.Control9UI.loadChoices(api,path('accounts'),{limit:200,active:()=>valid(t)});
      if (!valid(t)) return;
      accounts = rows.filter(a => idOK(a.id));
      let allowed = (tabsFor[section] || []).filter(k => !tech || techFields && ['accounts', 'entries', 'proposals', 'evidence', 'imports', 'reconciliations', 'acts', 'fund-acts', ...T4].includes(k));
      type = allowed.includes(filter.entity) ? filter.entity: allowed.includes(previousList?.type) ? previousList.type: allowed[0];
      if (previousList?.type !== type) {cursor = 0; priorCursors = [];}
      if (section === 'review' && !filter.state) filter.state = {proposals: 'pending', imports: 'submitted', reconciliations: 'submitted', 'fund-acts': 'pending'}[type] || (T4.includes(type) ? 'pending': '');
      if (!type) {
        show(head(names[section]), msg('Раздел недоступен.'));
        return;
      }
      if (idOK(o.initialId)) await detail(type, o.initialId, true); else await openList(type, false, true);
    } catch (e) {
      if (valid(t)) fail(e);
    }
  }
  window.Finance11UI = {render};
  if (typeof globalThis !== 'undefined') globalThis.Finance11UI = window.Finance11UI;
})();
