/* Часть 8: локальная загрузка и профильная сверка. Технический оператор не получает содержимое чужих строк. */
(function() {
  'use strict';
  const BASE = '/api/import8', MAX_BYTES = 256 * 1024, PAGE = 50;
  const states = {
    staged: 'Ожидает сверки',
    unchanged: 'Без изменений',
    duplicate: 'Повтор содержания',
    quarantined: 'Карантин',
    returned: 'Возвращено',
    proposal_created: 'Запрос создан',
    draft_created: 'Черновик создан',
    reconcile: 'Нужна отдельная сверка'
  };
  const fields = {
    organization_inn: 'ИНН организации из источника',
    external_id: 'Внешний ключ',
    title: 'Наименование договора',
    subject: 'Предмет',
    number: 'Номер договора',
    date: 'Дата договора',
    customer: 'Заказчик',
    price: 'Цена',
    currency: 'Валюта',
    start: 'Начало работ',
    end: 'Окончание работ',
    advance: 'Аванс',
    execution_status: 'Состояние исполнения',
    customer_inn: 'ИНН заказчика',
    eis_id: 'ID ЕИС',
    procurement_type: 'Вид закупки'
  };
  const actions = {
    confirm: 'Подтвердить сверку',
    return: 'Вернуть на доработку',
    quarantine: 'В карантин',
    refresh: 'Обновить сверку'
  };
  const actionWords = {
    stage: 'Предварительная проверка',
    confirm: 'Сверка',
    return: 'Возврат',
    quarantine: 'Карантин',
    refresh: 'Повторная сверка'
  };
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const idOK = v => Number.isSafeInteger(v) && v > 0;
  const h = (tag, t, cl) => {
    const n = document.createElement(tag);
    if (t !== undefined && t !== null) n.textContent = String(t);
    if (cl) n.className = cl;
    return n;
  };
  const add = (n, ...x) => {
    n.append(...x);
    return n;
  };
  const btn = (t, fn, cl = 'secondary') => {
    let b = h('button', t, cl);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const title = t => {
    let n = h('h2', t);
    n.tabIndex = -1;
    return n;
  };
  const control = (name, caption, type = 'text', required = false) => {
    const x = h(type === 'textarea' ? 'textarea': 'input');
    x.name = name;
    x.required = required;
    if (type !== 'textarea') x.type = type;
    if (type === 'textarea') {
      x.rows = 3;
      x.maxLength = 2000;
    } else if (type === 'text') x.maxLength = 500;
    return [add(h('label', caption + (required ? ' *': '')), x), x];
  };
  function select(name, caption, options) {
    const x = h('select');
    x.name = name;
    for (const [v, t] of options) {
      let o = h('option', t);
      o.value = String(v);
      x.append(o);
    }
    x.value = '';
    return [add(h('label', caption), x), x];
  }
  const statusText = s => own(states, s) ? states[s]: 'Неизвестное состояние';
  const value = v => v === null || v === undefined || v === '' ? 'Нет сведений': typeof v === 'string' || typeof v === 'number' ? String(v): 'Нет сведений';
  const dateOK = v => {
    if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    let d = new Date(v + 'T00:00:00Z');
    return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
  };
  function message(t, bad = false) {
    let n = h('p', t, 'i8-message' + (bad ? ' i8-error': ''));
    n.setAttribute('role', bad ? 'alert': 'status');
    return n;
  }
  function table(headers, rows, label) {
    let t = h('table', null, 'i8-table'), head = h('thead'), row = h('tr');
    t.setAttribute('aria-label', label);
    for (const x of headers) {
      let th = h('th', x);
      th.setAttribute('scope', 'col');
      row.append(th);
    }
    head.append(row);
    let body = h('tbody');
    for (const cells of rows) {
      let r = h('tr');
      for (const x of cells) {
        let td = h('td');
        if (x && typeof x === 'object' && typeof x.tagName === 'string') td.append(x); else td.textContent = value(x);
        r.append(td);
      }
      body.append(r);
    }
    t.append(head, body);
    let wrap = h('div', null, 'i8-scroll');
    wrap.tabIndex = 0;
    wrap.setAttribute('aria-label', label);
    wrap.append(t);
    return wrap;
  }
  function facts(entries) {
    const d = h('dl', null, 'i8-facts');
    for (const [label, v] of entries) d.append(h('dt', label), h('dd', value(v)));
    return d;
  }
  function counts(data) {
    return Object.keys(states).filter(k => Number.isInteger(data?.[k]) && data[k] > 0).map(k => statusText(k) + ': ' + data[k]).join(' · ') || 'Нет строк';
  }
  function metadata(b) {
    return facts([
      ['Организация', idOK(b.organization) ? 'Карточка №' + b.organization: null],
      ['Источник', b.source],
      ['Охват', b.coverage],
      ['Дата источника', b.observed_at],
      ['Формат', b.format === 'manual' ? 'Ручной ввод': b.format === 'csv' ? 'CSV': b.format === 'json' ? 'JSON': null],
      ['Имя файла', b.name],
      ['Строк', b.row_count],
      ['Размер, байт', b.size],
      ['SHA-256', b.sha256],
      ['Дата загрузки', b.created]
    ]);
  }
  function bytes64(buffer) {
    const bytes = new Uint8Array(buffer);
    let s = '';
    for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(s);
  }
  // Старая загрузка не меняет хлебные крошки и форму нового подключения.
  const mounts = new WeakMap();
  async function render(root, options = {}) {
    const generation = {};
    mounts.set(root, generation);
    const {api, notify = () => {}, navigate = () => {}, registerDirty = () => {}, onNavigate = () => {}, isActive = () => true} = options;
    const role = typeof options.role === 'object' ? options.role?.id: options.role,
      technical = role === 'uit',
      business = role === 'kau' || role === 'president';
    const live = () => mounts.get(root) === generation && root.isConnected !== false && isActive();
    const page = h('section', null, 'i8-page');
    root.replaceChildren(page);
    const views = options.viewState ? (options.viewState.import8 ??= {}): {};
    const roleView = views[role] ??= {offset: 0, rowFilters: {}};
    let rev = 0,
      dirtyCheck = null,
      busy = false,
      listOffset = Number.isInteger(roleView.offset) ? Math.max(0, roleView.offset): 0,
      permissions = {upload: false, manual: false, review: role === 'kau'};
    const report = (t, bad = false) => {
      if (live()) notify(t, bad);
    };
    const clearDirty = () => {
      dirtyCheck = null;
      if (live()) registerDirty(null);
    };
    function guard() {
      if (!live() || busy) return false;
      if (!dirtyCheck) return true;
      return dirtyCheck({clear: true});
    }
    function watch(signature) {
      const initial = signature();
      const check = ({clear = true} = {}) => {
        if (busy) return false;
        const changed = signature() !== initial;
        if (changed && !window.confirm('Есть несохранённые данные. Покинуть форму?')) return false;
        if (clear) clearDirty();
        return true;
      };
      check.isDirty = () => signature() !== initial;
      dirtyCheck = check;
      registerDirty(check);
    }
    function show(...nodes) {
      if (live()) page.replaceChildren(...nodes);
    }
    function focusHeading() {
      const n = page.querySelector?.('h2');
      n?.focus();
    }
    const next = () => ++rev;
    const valid = n => live() && n === rev;
    const err = e => e?.message || 'Операция недоступна';
    function loading(t = 'Загрузка…') {
      show(title('Импорт и сверка'), message(t));
    }
    function fatal(e, again) {
      show(title('Импорт и сверка'), message(err(e), true), btn('Повторить', again));
    }
    function goContract(id) {
      if (business && idOK(id) && guard() && live()) return navigate('contracts', id);
    }
    function nav(id, label) {
      if (live()) onNavigate(id, label);
    }
    if (options.section && options.section !== 'import8' || !technical && !business) {
      show(title('Импорт и сверка'), message('Раздел недоступен для текущей роли.', true));
      return;
    }
    async function list(offset = listOffset, skip = false) {
      if (!skip && !guard()) return;
      clearDirty();
      const token = next();
      listOffset = Math.max(0, offset);
      roleView.offset = listOffset;
      loading();
      try {
        const d = await api(BASE + '?limit=' + PAGE + '&offset=' + listOffset, 'GET');
        if (!valid(token)) return;
        permissions = {
          upload: technical && d.can_upload === true,
          manual: role === 'kau' && d.can_manual === true,
          review: role === 'kau' && d.can_review === true
        };
        const head = title('Импорт и сверка'), bar = h('div', null, 'i8-toolbar');
        if (permissions.upload) bar.append(btn('Загрузить файл', () => newForm(false), 'primary'));
        if (permissions.manual) bar.append(btn('Ручной ввод', () => newForm(true), 'primary'));
        bar.append(btn('Обновить', () => list()));
        let rows = (Array.isArray(d.items) ? d.items: []).filter(v => idOK(v.id)).map(b => [
          btn('Пакет №' + b.id, () => openBatch(b.id), 'linkbutton'),
          b.source,
          idOK(b.organization) ? '№' + b.organization: null,
          b.observed_at,
          b.name,
          b.row_count,
          counts(b.counts)
        ]);
        const total = Number.isInteger(d.total) && d.total >= 0 ? d.total: rows.length;
        const pager = h('div', null, 'i8-toolbar');
        if (listOffset > 0) pager.append(btn('Предыдущая страница', () => list(Math.max(0, listOffset - PAGE))));
        if (listOffset + rows.length < total && rows.length) pager.append(btn('Следующая страница', () => list(listOffset + PAGE)));
        pager.append(h('span', 'Показано ' + (rows.length ? listOffset + 1: 0) + '–' + (listOffset + rows.length) + ' из ' + total, 'muted'));
        show(
          head,
          h(
            'p',
            technical ? 'Локальная техническая загрузка. Содержимое строк доступно только уполномоченному КАУ.': 'Проверка подтверждённых сведений. Сверка создаёт проект или запрос, а не утверждает договор.',
            'muted'
          ),
          bar,
          rows.length ? table(['Пакет', 'Источник', 'Организация', 'Дата', 'Файл', 'Строк', 'Результат'], rows, 'Пакеты импорта'): message('Нет доступных пакетов импорта.'),
          pager
        );
        nav(undefined, '');
        focusHeading();
      } catch (e) {
        if (valid(token)) fatal(e, () => list(listOffset, true));
      }
    }
    async function openBatch(id, skip = false) {
      if (!idOK(id) || !skip && !guard()) return;
      clearDirty();
      const token = next();
      loading('Загрузка пакета…');
      try {
        const b = await api(BASE + '/' + id, 'GET');
        if (!valid(token)) return;
        const head = title('Пакет №' + id),
          bar = add(h('div', null, 'i8-toolbar'), btn('Все пакеты', () => list()), btn('Обновить пакет', () => openBatch(id)));
        const rows = (Array.isArray(b.rows) ? b.rows: []).filter(r => idOK(r.id) && Number.isInteger(r.line));
        const [fl, filter] = select('row_filter', 'Состояние строки', [['', 'Все состояния'], ...Object.entries(states)]);
        const saved = roleView.rowFilters[id];
        filter.value = own(states, saved) ? saved: '';
        const results = h('div');
        function draw() {
          const selected = rows.filter(r => !filter.value || r.state === filter.value);
          const cells = selected.map(r => technical ? [r.line, statusText(r.state), r.version]: [
            btn('Строка ' + r.line, () => openRow(id, r.id), 'linkbutton'),
            statusText(r.state),
            r.state === 'quarantined' ? null: r.external_id,
            r.state === 'quarantined' || !idOK(r.record_id) ? null: '№' + r.record_id,
            r.version,
            r.reason
          ]);
          results.replaceChildren(cells.length ? table(technical ? ['Строка', 'Состояние', 'Версия']: ['Строка', 'Состояние', 'Ключ источника', 'Договор', 'Версия', 'Результат'], cells, 'Строки импорта'): message('Нет строк, соответствующих фильтру.'), h('p', 'Показано ' + cells.length + ' из ' + rows.length + ' строк', 'muted'));
        }
        filter.addEventListener('change', () => {
          roleView.rowFilters[id] = own(states, filter.value) ? filter.value: '';
          draw();
        });
        draw();
        show(head, bar, metadata(b), h('h3', 'Результат проверки'), h('p', counts(b.counts), 'i8-summary'), fl, results);
        nav(id, 'Пакет №' + id);
        focusHeading();
      } catch (e) {
        if (valid(token)) fatal(e, () => openBatch(id, true));
      }
    }
    async function openRow(batch, id, skip = false) {
      if (!business || !idOK(batch) || !idOK(id) || !skip && !guard()) return;
      clearDirty();
      const token = next();
      loading('Загрузка строки…');
      try {
        const r = await api(BASE + '/' + batch + '/rows/' + id, 'GET');
        if (valid(token)) showRow(batch, id, r);
      } catch (e) {
        if (valid(token)) fatal(e, () => openRow(batch, id, true));
      }
    }
    function showRow(batch, id, r) {
      const head = title('Строка ' + value(r.line) + ' · пакет №' + batch),
        bar = add(h('div', null, 'i8-toolbar'), btn('Назад к пакету', () => openBatch(batch)), btn('Обновить строку', () => openRow(batch, id)));
      const content = [head, bar, facts([['Состояние', statusText(r.state)], ['Версия строки', r.version], ['Результат', r.reason]])];
      // Дополнительная защита: не показывать скрытое/карантинное содержимое даже при ошибочной проекции.
      if (r.state !== 'quarantined') {
        const p = r.payload || {}, shown = Object.entries(fields).filter(([k]) => own(p, k)).map(([k, label]) => [label, p[k]]);
        if (shown.length) content.push(h('h3', 'Сведения источника'), facts(shown));
        const diffs = Object.entries(r.changes || {}).filter(([k, v]) => own(fields, k) && v && typeof v === 'object' && own(v, 'old') && own(v, 'new')).map(([k, v]) => [fields[k], value(v.old), value(v.new)]);
        if (diffs.length) content.push(h('h3', 'Предлагаемые изменения'), table(['Поле', 'Текущее подтверждённое', 'Из источника'], diffs, 'Сравнение подтверждённых и новых сведений'));
        else content.push(message('Нет показанных различий. Отсутствующее значение не считается нулём или удалением.'));
        if (idOK(r.record_id)) {
          let link = add(h('div', null, 'i8-toolbar'), btn('Открыть договор №' + r.record_id, () => goContract(r.record_id), 'linkbutton'));
          if (idOK(r.request_id)) link.append(h('span', 'Запрос №' + r.request_id + ' ожидает решения в карточке договора.', 'muted'));
          content.push(link);
        }
        const candidates = (Array.isArray(r.candidates) ? r.candidates: []).filter(c => idOK(c.id));
        if (candidates.length) content.push(
          h('h3', 'Возможные совпадения'),
          h('p', 'Совпадение названия не подтверждает, что это тот же договор.', 'muted'),
          table(['Карточка', 'Наименование'], candidates.map(c => [btn('Открыть №' + c.id, () => goContract(c.id), 'linkbutton'), c.title]), 'Кандидаты к ручной сверке')
        );
        const permitted = Array.isArray(r.history) ? r.history: [];
        if (permitted.length) content.push(h('h3', 'История сверки'), table(
          ['Версия', 'Действие', 'Состояние', 'Дата', 'Основание'],
          permitted.map(v => [v.version, actionWords[v.action] || 'Действие', statusText(v.state), v.stamp, v.reason]),
          'История строки'
        ));
      }
      if (role === 'kau' && permissions.review && Number.isInteger(r.version) && r.version > 0) {
        const bar = h('div', null, 'i8-toolbar');
        if (r.state === 'staged') bar.append(btn(actions.confirm, () => reviewForm(batch, id, r, 'confirm'), 'primary'));
        if (['staged', 'reconcile'].includes(r.state)) bar.append(btn(actions.return, () => reviewForm(batch, id, r, 'return')), btn(actions.quarantine, () => reviewForm(batch, id, r, 'quarantine')));
        if (['staged', 'reconcile', 'returned'].includes(r.state)) bar.append(btn(actions.refresh, () => reviewForm(batch, id, r, 'refresh')));
        if (bar.children.length) content.push(h('h3', 'Решение по строке'), bar);
      }
      show(...content);
      nav(batch, 'Строка ' + value(r.line));
      focusHeading();
    }
    function formFooter(form, caption, cancel) {
      const submit = h('button', caption, 'primary');
      submit.type = 'submit';
      const feedback = h('div', null, 'i8-form-feedback');
      form.append(feedback, add(h('div', null, 'i8-toolbar'), submit, btn('Отмена', cancel)));
      return {submit, feedback};
    }
    async function newForm(manual) {
      if (!guard() || manual && !permissions.manual || !manual && !permissions.upload) return;
      clearDirty();
      const token = next();
      loading('Загрузка доступных организаций…');
      try {
        const response = await api('/api/organizations?q=', 'GET');
        if (!valid(token)) return;
        const orgs = (Array.isArray(response.items) ? response.items: []).filter(x => idOK(x.id));
        // УИТ не показывает названия/ИНН организаций даже при ошибочном ответе.
        const allowed = manual ? orgs.filter(o => typeof o.data?.inn === 'string' && /^\d{10}(?:\d{2})?$/.test(o.data.inn)): orgs;
        const [ol, organization] = select('organization', 'Организация *', [['', 'Выберите организацию'], ...allowed.map(o => [o.id, manual ? value(o.title) + ' · ИНН ' + o.data.inn: 'Карточка №' + o.id])]);
        organization.required = true;
        const [sl, source] = control('source', 'Источник', 'text', true),
          [dl, observed] = control('observed_at', 'Дата полученных сведений', 'date', true),
          [cl, coverage] = control('coverage', 'Охват источника', 'textarea', true);
        const form = h('form', null, 'i8-form'), grid = add(h('div', null, 'i8-grid'), ol, sl, dl, cl);
        form.append(grid);
        let file = null, records = [];
        if (!allowed.length) form.append(message('Нет доступных организаций с необходимыми реквизитами.', true));
        if (manual) {
          const area = h('div', null, 'i8-manual-rows');
          function updateInn() {
            const o = allowed.find(a => String(a.id) === organization.value);
            for (const rec of records) rec.inputs.organization_inn.value = o?.data?.inn || '';
          }
          function addRow() {
            if (records.length >= 20) {
              report('До 20 строк за один ручной ввод.', true);
              return;
            }
            const group = h('fieldset', null, 'i8-fields-group'), inputs = {};
            group.append(h('legend', 'Строка ' + (records.length + 1)));
            const rowGrid = h('div', null, 'i8-grid');
            for (const [key, caption] of Object.entries(fields)) {
              const [label, x] = control(key, caption, ['date', 'start', 'end'].includes(key) ? 'date': 'text', ['organization_inn', 'external_id'].includes(key));
              if (key === 'organization_inn') x.readOnly = true;
              if (['price', 'advance'].includes(key)) x.inputMode = 'decimal';
              if (key === 'currency') x.placeholder = 'RUB';
              inputs[key] = x;
              rowGrid.append(label);
            }
            const rec = {group, inputs};
            records.push(rec);
            group.append(rowGrid);
            group.append(btn('Удалить строку', () => {
              if (records.length <= 1) return;
              records = records.filter(x => x !== rec);
              area.replaceChildren(...records.map((x, i) => {
                x.group.children[0].textContent = 'Строка ' + (i + 1);
                return x.group;
              }));
            }));
            area.append(group);
            updateInn();
          }
          addRow();
          organization.addEventListener('change', updateInn);
          form.append(
            h('h3', 'Строки источника'),
            h(
              'p',
              'Для существующего договора укажите внешний ключ и только новые сведения. Для нового договора заполните все основные поля. ИНН берётся из выбранной карточки; пустые значения не стирают данные.',
              'muted'
            ),
            area,
            btn('Добавить строку', addRow)
          );
        } else {
          const [label, x] = control('file', 'Файл CSV или JSON', 'file', true);
          file = x;
          file.accept = '.csv,.json,text/csv,application/json';
          form.append(
            label,
            h('p', 'UTF-8, до 256 КиБ и 500 строк. В каждой строке обязательны organization_inn и external_id. Обработка локальная; содержание не показывается УИТ.', 'muted'),
            h('details', null, 'i8-example')
          );
          const details = form.children[form.children.length - 1];
          details.append(h('summary', 'Учебный пример формата'), h('pre', 'organization_inn,external_id,price\n0000000000,EXAMPLE-001,100.00'));
        }
        const footer = formFooter(form, manual ? 'Сохранить предварительные сведения': 'Загрузить на предварительную проверку', () => list());
        const signature = () => JSON.stringify([
          organization.value,
          source.value,
          observed.value,
          coverage.value,
          file?.files?.[0] ? [file.files[0].name, file.files[0].size, file.files[0].lastModified]: null,
          records.map(r => Object.values(r.inputs).map(x => x.value))
        ]);
        watch(signature);
        form.addEventListener('submit', async e => {
          e.preventDefault();
          if (busy || !valid(token)) return;
          footer.feedback.replaceChildren();
          let payload;
          try {
            const o = allowed.find(a => String(a.id) === organization.value);
            if (!o || !source.value.trim() || !coverage.value.trim() || !dateOK(observed.value)) throw Error('Выберите организацию и заполните паспорт источника.');
            payload = {organization: o.id, source: source.value.trim(), coverage: coverage.value.trim(), observed_at: observed.value};
            if (manual) {
              const rows = records.map(rec => {
                let item = {organization_inn: o.data.inn};
                for (const [k, x] of Object.entries(rec.inputs)) if (k !== 'organization_inn' && x.value.trim()) {
                  let v = x.value.trim();
                  if (/^[=+\-@]/.test(v) || /[\x00-\x1f]/.test(v)) throw Error('Недопустимый символ в строке источника.');
                  if (['price', 'advance'].includes(k) && !/^\d{1,15}(?:\.\d{1,2})?$/.test(v)) throw Error('Цена и аванс: число с точкой, не более двух знаков после неё.');
                  if (['date', 'start', 'end'].includes(k) && !dateOK(v)) throw Error('Некорректная дата в строке источника.');
                  item[k] = v;
                }
                if (!item.external_id) throw Error('Укажите внешний ключ каждой строки.');
                return item;
              });
              payload.rows = rows;
            } else {
              const f = file.files?.[0];
              let ext = typeof f?.name === 'string' ? f.name.toLowerCase().split('.').pop(): '';
              if (!f || !['csv', 'json'].includes(ext) || !Number.isInteger(f.size) || f.size < 1 || f.size > MAX_BYTES) throw Error('Выберите файл CSV/JSON размером до 256 КиБ.');
              busy = true;
              footer.submit.disabled = true;
              const bytes = await f.arrayBuffer();
              if (!valid(token)) return;
              if (!bytes || bytes.byteLength !== f.size || bytes.byteLength > MAX_BYTES) throw Error('Размер файла изменился.');
              payload = {...payload, name: f.name, format: ext, content_b64: bytes64(bytes)};
            }
            busy = true;
            footer.submit.disabled = true;
            const result = await api(BASE + (manual ? '/manual': '/upload'), 'POST', payload);
            if (!valid(token)) return;
            if (!idOK(result?.id)) throw Error('Пакет не подтверждён сервером.');
            busy = false;
            clearDirty();
            report(result.duplicate ? 'Файл уже был загружен.': 'Предварительные сведения сохранены.');
            await openBatch(result.id, true);
          } catch (e) {
            if (valid(token)) {
              footer.feedback.replaceChildren(message(err(e), true));
              report(err(e), true);
            }
          }
          finally {
            busy = false;
            if (valid(token)) footer.submit.disabled = false;
          }
        });
        show(title(manual ? 'Ручной ввод источника': 'Техническая загрузка'), btn('Все пакеты', () => list()), form);
        focusHeading();
      } catch (e) {
        if (valid(token)) fatal(e, () => newForm(manual));
      }
    }
    function reviewForm(batch, id, r, action) {
      if (!guard() || role !== 'kau' || !permissions.review || !own(actions, action) || !Number.isInteger(r.version)) return;
      clearDirty();
      const token = next(), form = h('form', null, 'i8-form'), [rl, reason] = control('reason', 'Основание', 'textarea', true);
      reason.maxLength = 1500;
      const note = action === 'confirm' ? 'Подтверждение сверки создаёт черновик или запрос на изменение. Договор не утверждается автоматически.': action === 'refresh' ? 'Будет повторно проверена исходная строка и её сопоставление; первичный источник не изменится.': action === 'quarantine' ? 'Строка будет исключена из рабочего рассмотрения.': 'Строка будет возвращена без изменения договора.';
      form.append(h('p', note, 'i8-message'), rl);
      const footer = formFooter(form, action === 'confirm' ? 'Сохранить решение': actions[action], () => openRow(batch, id));
      watch(() => reason.value);
      form.addEventListener('submit', async e => {
        e.preventDefault();
        if (busy || !valid(token)) return;
        if (!reason.value.trim()) {
          footer.feedback.replaceChildren(message('Укажите основание.', true));
          return;
        }
        busy = true;
        footer.submit.disabled = true;
        footer.feedback.replaceChildren();
        try {
          await api(BASE + '/' + batch + '/rows/' + id + '/review', 'POST', {action, version: r.version, reason: reason.value.trim()});
          if (!valid(token)) return;
          busy = false;
          clearDirty();
          report('Решение сохранено.');
          await openRow(batch, id, true);
        }
        catch (e) {
          if (valid(token)) {
            footer.feedback.replaceChildren(message(err(e), true));
            footer.feedback.append(btn('Проверить текущую версию', () => openRow(batch, id), 'secondary'));
            report(err(e), true);
          }
        }
        finally {
          busy = false;
          if (valid(token)) footer.submit.disabled = false;
        }
      });
      show(title(actions[action] + ' · строка ' + value(r.line)), btn('Назад к строке', () => openRow(batch, id)), form);
      focusHeading();
    }
    if (idOK(options.initialId)) await openBatch(options.initialId, true); else await list(listOffset, true);
  }
  window.Import8UI = {render};
})();
