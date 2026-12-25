/* Часть 9: общие примитивы карточки/таблицы и график проверок. Права не вычисляются из оформления. */
(function() {
  'use strict';
  const mounts = new WeakMap(),
    h = (tag, text, cls) => {
      let n = document.createElement(tag);
      if (text !== undefined && text !== null) n.textContent = String(text);
      if (cls) n.className = cls;
      return n;
    },
    add = (p, ...xs) => {
      p.append(...xs);
      return p;
    },
    own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k),
    idOK = v => Number.isSafeInteger(Number(v)) && Number(v) > 0;
  const words = {
    draft: 'Черновик',
    verified: 'Проверено',
    closed: 'Закрыто',
    returned: 'Возвращено',
    open: 'Открыто',
    submitted: 'Передано',
    approved: 'Утверждено',
    rejected: 'Отклонено',
    pending: 'Ожидает рассмотрения',
    kau_approved: 'Согласовано КАУ',
    chair_approved: 'Подтверждено КК',
    issued: 'Оформлено учебно',
    committee_reviewed: 'Рассмотрено КК',
    ready: 'Готово к последующей передаче',
    received: 'Получено',
    absent: 'Представитель отсутствовал',
    refused: 'Отказ',
    recheck: 'Повторная проверка',
    handoff: 'Пакет ДК',
    no_violation: 'Нет подтверждённых нарушений',
    inspection: 'Проверка',
    risk: 'Риск КАУ',
    selfcontrol: 'Самоконтроль',
    observation: 'Наблюдение',
    remediation: 'Устранение',
    field: 'Выездная',
    camera: 'Камеральная',
    documentary: 'Документарная',
    planned: 'Запланировано',
    unplanned: 'Внеплановая',
    consolidated: 'Сведено КК',
    authorized: 'Основание оформлено',
    preparing: 'Подготовка',
    in_progress: 'В работе',
    cancelled: 'Отменено',
    approved_for_local_delivery: 'Согласовано для учебной доставки',
    queued: 'В локальной очереди',
    transmitted_local: 'Учебно передано',
    delivered_local: 'Учебно доставлено',
    acknowledged: 'Ознакомлено',
    notified: 'Уведомлено',
    completed: 'Выполнено',
    assigned: 'Назначено',
    active: 'Действует',
    conflict: 'Конфликт',
    unknown: 'Неизвестно'
  };
  const display = v => v === undefined || v === null || v === '' ? 'Нет сведений': typeof v === 'boolean' ? (v ? 'Да': 'Нет'): typeof v === 'number' ? String(v): typeof v === 'object' ? (v.login ? String(v.login): 'Сведения'): (words[v] || String(v));
  const date = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v) ? v.slice(0, 10).split('-').reverse().join('.'): 'Нет сведений';
  const today = () => new Date().toISOString().slice(0, 10);
  const msg = (s, bad = false) => {
    const a = h('p', s, 'c9-message' + (bad ? ' c9-error': ''));
    a.setAttribute('role', bad ? 'alert': 'status');
    return a;
  };
  const btn = (s, fn, cls = 'secondary', action = null) => {
    const a = h('button', s, cls);
    a.type = 'button';
    a.addEventListener('click', fn);
    if (action) a.setAttribute('data-action', action);
    return a;
  };
  const cap = (o, k) => Array.isArray(o?.capabilities) ? o.capabilities.includes(k): o?.capabilities?.[k] === true;
  // Прямые формы не подменяют проверку полномочий. Завершение проверки — условие создания акта;
  // отменённая проверка не является основанием для новой записи.
  const canCreateForInspection = (d, role, key) => idOK(d?.id) && !['cancelled', 'closed'].includes(d.state) &&
    (key === 'finding_create' ? role === 'cc': key === 'act_create' && ['cc', 'kau'].includes(role) && d.state === 'completed') && cap(d, key);
  function section(title, sub) {
    const p = h('section', null, 'c9-section');
    p.append(h('h3', title));
    if (sub) p.append(h('p', sub, 'c9-help'));
    return p;
  }
  function info(data, keys) {
    const n = h('dl', null, 'c9-fields');
    for (const [k, l, f] of keys) if (own(data, k)) add(n, h('dt', l), h('dd', (f || display)(data[k])));
    return n;
  }
  function table(rows, defs, name, open, total, memory = {}) {
    if (window.RegistryTable) return window.RegistryTable.table(Array.isArray(rows) ? rows: [], defs, {name, open, total, format: display, empty: 'Нет доступных записей.', ...memory});
    const w = h('div', null, 'registry-table-scroll'), t = h('table', null, 'registry-table'), th = h('thead'), r = h('tr'), tb = h('tbody');
    t.setAttribute('aria-label', name);
    for (const col of defs) {
      const a = h('th', col.label);
      a.setAttribute('scope', 'col');
      r.append(a);
    }
    th.append(r);
    for (const row of rows || []) {
      const tr = h('tr');
      defs.forEach((d, i) => {
        const td = h('td');
        if (d.render) td.append(d.render(row)); else if (i === 0 && open) td.append(btn((d.format || display)(d.value(row)), () => open(row), 'linkbutton')); else td.textContent = (d.format || display)(d.value(row));
        tr.append(td);
      });
      tb.append(tr);
    }
    t.append(th, tb);
    w.append(t);
    return w;
  }
  const walk = n => [n, ...Array.from(n.children || []).flatMap(walk)],
    controls = n => walk(n).filter(x => ['input', 'select', 'textarea'].includes(String(x.tagName).toLowerCase())),
    val = x => x.type === 'checkbox' ? String(!!x.checked): x.type === 'file' ? Array.from(x.files || []).map(f => [f.name, f.size, f.lastModified].join(':')).join('|'): String(x.value ?? '');
  function field(name, title, type = 'text', value = '', required = true, opts = null) {
    const input = h(type === 'textarea' ? 'textarea': type === 'select' ? 'select': 'input');
    input.name = name;
    input.required = required;
    if (type === 'textarea') {
      input.rows = 4;
      input.maxLength = 5000;
    } else if (type === 'select') {
      for (const [v, t] of opts || []) {
        const o = h('option', t);
        o.value = String(v ?? '');
        input.append(o);
      }
    } else {
      input.type = type;
      if (type === 'text') input.maxLength = 500;
    }
    input.value = value ?? '';
    return [add(h('label', title + (required ? ' *': '')), input), input];
  }
  // Читаем все страницы уже разрешённого сервером реестра. Повторный/битый
  // курсор или смена роли не превращаются в тихий неполный список.
  async function loadChoices(api, path, {mode = 'cursor', limit = 100, active = () => true} = {}) {
    const rows = [], seen = new Set();
    let offset = 0, cursor = null;
    const base = path.split('?')[0], params = new URLSearchParams(path.split('?')[1] || '');
    params.set('limit', String(limit));
    for (;;) {
      if (!active()) throw Error('Сеанс завершён');
      if (mode === 'offset') params.set('offset', String(offset));
      else if (cursor !== null) params.set('cursor', String(cursor));
      const d = await api(base + '?' + params.toString(), 'GET');
      if (!active()) throw Error('Сеанс завершён');
      if (!Array.isArray(d?.items)) throw Error('Не удалось получить варианты выбора');
      rows.push(...d.items);
      if (mode === 'offset') {
        offset += d.items.length;
        if (Number.isSafeInteger(d.total) && offset >= d.total || !Number.isSafeInteger(d.total) && d.items.length < limit) break;
        if (!d.items.length) throw Error('Список изменился. Обновите варианты выбора.');
      } else {
        const next = d.next_cursor;
        if (next === null || next === undefined || next === '') {
          if (Number.isSafeInteger(d.total) && rows.length < d.total) throw Error('Список изменился. Обновите варианты выбора.');
          break;
        }
        if (!d.items.length || seen.has(String(next))) throw Error('Не удалось продолжить список выбора');
        seen.add(String(next));
        cursor = next;
      }
    }
    return rows;
  }
  // Набор вариантов получен из разрешённой карточки/реестра: поиск только
  // по отображаемому названию. Уже выбранная запись не теряется при фильтрации.
  function searchField(name, title, opts, value = '', required = true) {
    const wrapper = h('div', null, 'c9-choice'), [l, select] = field(name, title, 'select', value, required, []),
      [sl, input] = field('', 'Найти: ' + title, 'text', '', false);
    input.setAttribute('data-choice-search', 'true');
    input.type = 'search';
    input.setAttribute('autocomplete','off');
    let allOptions = opts;
    function draw(previous = select.value) {
      const q = String(input.value || '').trim().toLocaleLowerCase('ru');
      select.replaceChildren();
      for (const [v, label] of allOptions) {
        if (q && String(v) !== '' && String(v) !== String(previous) && !String(label).toLocaleLowerCase('ru').includes(q)) continue;
        const o = h('option', label); o.value = String(v ?? ''); select.append(o);
      }
      select.value = allOptions.some(([v]) => String(v ?? '') === String(previous)) ? String(previous): '';
    }
    select.setChoices = (next, initial = '') => { allOptions = next; input.value = ''; draw(initial); };
    input.addEventListener('input', () => draw());
    wrapper.append(sl, l); draw(value);
    return [wrapper, select];
  }
  const formGuard = s => {
    const n = s.seq(), i = s.interaction();
    return () => s.active(n, i);
  };
  const named = rows => [['', 'Выберите'], ...rows.map(x => [x.login,x.name || x.login])];
  const fileMap = {
    txt: 'text/plain',
    pdf: 'application/pdf',
    png: 'image/png',
    jpg: 'image/jpeg',
    jpeg: 'image/jpeg',
    docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
  };
  async function filePayload(f, limit = 512 * 1024, restricted = false) {
    if (!f || !f.name || f.size < 1 || f.size > limit) throw Error('Выберите допустимый файл. Размер ограничен ' + Math.round(limit / 1024) + ' КБ.');
    const mime = fileMap[String(f.name).split('.').at( -1).toLowerCase()];
    if (!mime || restricted && !['text/plain', 'application/pdf'].includes(mime) || f.type && f.type !== mime) throw Error('Недопустимый формат файла.');
    const bytes = new Uint8Array(await f.arrayBuffer());
    if (!bytes.length || bytes.length > limit) throw Error('Недопустимый размер файла.');
    let raw = '';
    for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return {name: f.name, mime, content_b64: btoa(raw)};
  }
  const int = v => {
    if (!idOK(v)) throw Error('Выберите доступную запись.');
    return Number(v);
  };
  const num = v => {
    if (!Number.isFinite(Number(v)) || String(v).trim() === '') throw Error('Введите число.');
    return Number(v);
  };
  const lines = v => String(v || '').split('\n').map(x => x.trim()).filter(Boolean);
  function editor(parent, action, title) {
    const f = h('form', null, 'c9-form');
    f.setAttribute('data-form', action);
    f.append(h('h3', title));
    const grid = h('div', null, 'c9-form-grid');
    f.append(grid);
    const fieldIn = (n, t, type = 'text', v = '', required = true, opts = null) => {
      const [l, x] = field(n, t, type, v, required, opts);
      grid.append(l);
      return x;
    };
    const select = (n, t, opts, v = '', required = true) => fieldIn(n, t, 'select', v, required, opts);
    const searchSelect = (n,t,opts,v='',required=true) => {const [l,x]=searchField(n,t,opts,v,required);grid.append(l);return x;};
    const checks = (n, t, items, chosen = []) => {
      const box = h('fieldset', null, 'c9-checkboxes');
      box.append(h('legend', t));
      const fields = [], labels=[];
      if(items.length>20){
        const [l,search]=field('', 'Найти вариант', 'text','',false);
        search.type='search';search.setAttribute('data-choice-search','true');box.append(l);
        search.addEventListener('input',()=>{
          const q=String(search.value||'').trim().toLocaleLowerCase('ru');
          for(const [item,label,text] of labels)label.hidden=!!q&&!item.checked&&!text.toLocaleLowerCase('ru').includes(q);
        });
      }
      for (const [v, lab] of items) {
        const x = h('input');
        x.type = 'checkbox';
        x.name = n;
        x.value = String(v);
        x.checked = chosen.map(String).includes(String(v));
        const wrapper=add(h('label', lab),x);box.append(wrapper);
        fields.push(x);labels.push([x,wrapper,String(lab)]);
      }
      if (!fields.length) box.append(h('p', 'Нет доступных элементов', 'c9-help'));
      grid.append(box);
      return () => fields.filter(x => x.checked).map(x => int(x.value));
    };
    const file = (n = 'evidence', t = 'Учебное доказательство', restricted = false) => {
      let x = fieldIn(n, t, 'file', '', true);
      x.accept = restricted ? '.txt,.pdf': Object.keys(fileMap).map(x => '.' + x).join(',');
      return x;
    };
    parent.append(f);
    return {f, grid, field: fieldIn, select, searchSelect, checks, file};
  }
  function error(e) {
    return e?.message || 'Операция недоступна.';
  }
  function createController(container, o, spec) {
    const generation = {};
    mounts.set(container, generation);
    const root = h('section', null, 'c9-workspace registry-view');
    container.replaceChildren(root);
    const role = typeof o.role === 'object' ? o.role.id: o.role;
    const tableView = window.RegistryTable?.view?.(o, (o.section || spec.base) + ':' + (idOK(o.orgId) ? Number(o.orgId): 'all'));
    const defaultList = {offset: 0, state: '', q: '', inspection_id: idOK(o.orgId) ? Number(o.orgId): null};
    let seq = 0,
      interaction = 0,
      watched = null,
      baseline = new Map(),
      busy = false,
      detail = null,
      listState = tableView ? (tableView.list ??= defaultList): defaultList;
    if (spec.states?.includes(o.initialFilter)) listState.state = o.initialFilter;
    const live = () => mounts.get(container) === generation && root.isConnected !== false && container.isConnected !== false && (!o.isActive || o.isActive());
    const active = (n, i = null) => live() && seq === n && (i === null || interaction === i);
    const tell = (s, bad = false) => {
      if (live()) o.notify?.(s, bad);
    };
    function dirty() {
      return !!(live() && (busy || watched && (controls(watched).length !== baseline.size || controls(watched).some(c => !baseline.has(c) || baseline.get(c) !== val(c)))));
    }
    function clear() {
      watched = null;
      baseline = new Map();
      if (live()) o.registerDirty?.(null);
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
      baseline = new Map(controls(f).map(x => [x, val(x)]));
      o.registerDirty?.(guard);
    }
    const state = {
      role,
      root,
      options: o,
      api: o.api,
      live,
      active,
      tell,
      guard,
      clear,
      watch,
      detail: () => detail,
      interaction: () => interaction,
      seq: () => seq,
      listState,
      open,
      list,
      create,
      action,
      download,
      mutate,
      selectInspect,
      nav: (...x) => {
        if (live() && guard({clear: true})) return o.navigate?.(...x);
      }
    };
    const denied = e => [401, 403, 404].includes(Number(e?.status));
    function failure(e, retry) {
      clear();
      detail = null;
      root.replaceChildren(msg(denied(e) ? 'Запись недоступна активной роли.': error(e), true), btn('К списку', () => list(false)));
      if (retry && !denied(e)) root.append(btn('Повторить', retry));
      tell(error(e), true);
    }
    function header(title, sub, extra = null) {
      const x = h('div', null, 'c9-heading'), a = h('div'), t = h('h2', title);
      t.tabIndex = -1;
      a.append(t, h('p', sub, 'c9-help'));
      x.append(a);
      if (extra) x.append(extra);
      return [x, t];
    }
    async function list(reset = false) {
      if (!guard({clear: true})) return;
      if (reset) listState.offset = 0;
      const n = ++seq;
      interaction++;
      clear();
      detail = null;
      o.onNavigate?.(undefined, '');
      root.replaceChildren(msg('Загрузка…'));
      try {
        const q = new URLSearchParams({limit: '25', offset: String(listState.offset)});
        if (spec.search && listState.q) q.set('q', listState.q);
        if (spec.states?.length && listState.state) q.set('state', listState.state);
        if (spec.inspectionFilter && listState.inspection_id) q.set('inspection_id', String(listState.inspection_id));
        const d = await o.api(spec.base + '?' + q.toString(), 'GET');
        if (!active(n)) return;
        if (Number.isSafeInteger(d.total) && listState.offset > 0 && listState.offset >= d.total) {
          listState.offset = Math.max(0, Math.floor((d.total - 1) / 25) * 25);
          return list(false);
        }
        const [head, t] = header(spec.title, spec.subtitle || 'Учебный контур · только разрешённые записи');
        const filters = h('form', null, 'c9-filters');
        if (spec.search) {
          const [l, x] = field('q', 'Поиск', 'search', listState.q, false);
          filters.append(l);
          x.addEventListener('change', () => {
            listState.q = x.value.trim();
          });
        }
        if (spec.states?.length) {
          const [l, x] = field('state', 'Состояние', 'select', listState.state, false, [['', 'Все'], ...spec.states.map(x => [x, display(x)])]);
          filters.append(l);
          x.addEventListener('change', () => {
            listState.state = x.value;
            return list(true);
          });
        }
        if (spec.inspectionFilter && listState.inspection_id) filters.append(h('span', 'Проверка №' + listState.inspection_id, 'c9-help'), btn('Все проверки', () => {
          listState.inspection_id = null;
          return list(true);
        }));
        if (spec.search) {
          const go = h('button', 'Найти', 'primary');
          go.type = 'submit';
          filters.append(go);
          filters.addEventListener('submit', e => {
            e.preventDefault();
            const x = controls(filters).find(x => x.name === 'q');
            listState.q = x.value.trim();
            return list(true);
          });
        }
        const rows = (d.items || []).filter(x => idOK(x.id)), pager = h('div', null, 'c9-pager');
        pager.append(
          h('span', 'Доступно: ' + display(d.total)),
          btn('Назад', () => {
            listState.offset = Math.max(0, listState.offset - 25);
            return list(false);
          }),
          btn('Далее', () => {
            listState.offset += 25;
            return list(false);
          })
        );
        pager.children[1].disabled = listState.offset === 0;
        pager.children[2].disabled = listState.offset + rows.length >= d.total || !rows.length;
        root.replaceChildren(head, filters, table(rows, spec.columns, state.options.section || spec.title, row => open(row.id), d.total, {view: tableView, selection: [listState.q, listState.state, listState.inspection_id, listState.offset]}), pager);
        if (spec.listExtra) await spec.listExtra(state, root, head, d, n);
        if (active(n)) t.focus();
      } catch (e) {
        if (active(n)) failure(e, () => list(false));
      }
    }
    async function open(id, preferred = null) {
      if (!idOK(id) || !guard({clear: true})) return;
      const n = ++seq;
      interaction++;
      clear();
      root.replaceChildren(msg('Загрузка записи…'));
      try {
        const d = await o.api(spec.base + '/' + encodeURIComponent(id), 'GET');
        if (active(n) && Number(d.id) === Number(id)) renderDetail(d, preferred); else if (active(n)) failure(Error('Некорректный ответ'));
      } catch (e) {
        if (active(n)) failure(e, () => open(id));
      }
    }
    function renderDetail(d, preferred = null) {
      if (!idOK(d.id)) {
        failure(Error('Некорректная запись'));
        return;
      }
      interaction++;
      clear();
      detail = d;
      const title = spec.detailTitle ? spec.detailTitle(d, role): spec.title + ' №' + d.id;
      o.onNavigate?.(d.id, title);
      const [head, t] = header(title, display(d.state) + ' · версия ' + display(d.version), btn('К списку', () => list(false)));
      const actionbar = h('div', null, 'c9-actionbar'), tabs = h('div', null, 'c9-tabs'), body = h('div', null, 'c9-detail-body');
      tabs.setAttribute('role', 'tablist');
      tabs.setAttribute('aria-label', 'Разделы записи');
      body.setAttribute('role', 'tabpanel');
      body.id = 'c9-tab-content';
      let editorMount = null;
      const defs = spec.tabs(state, d);
      const names = defs.map(x => x[0]);
      let chosen = names.includes(preferred) ? preferred: names[0];
      function show(name, force = false, focus = false) {
        if (!force && !guard({clear: true})) return false;
        interaction++;
        clear();
        chosen = names.includes(name) ? name: names[0];
        for (const b of tabs.children) {
          const yes = b.textContent === chosen;
          b.setAttribute('aria-selected', String(yes));
          b.tabIndex = yes ? 0: -1;
          if (yes) {
            body.setAttribute('aria-labelledby', b.id);
            if (focus) b.focus();
          }
        }
        const content = h('div', null, 'c9-tab-body');
        editorMount = h('div', null, 'c9-editor');
        body.replaceChildren(content, editorMount);
        defs.find(x => x[0] === chosen)?.[1](content);
        return true;
      }
      function go(a) {
        if (!live() || detail !== d || !guard({clear: true})) return;
        interaction++;
        const target = spec.actionTab?.[a] || chosen;
        if (target !== chosen) show(target, true); else {
          clear();
          editorMount.replaceChildren();
        }
        return action(d, a, editorMount, chosen);
      }
      for (const [a, label] of Object.entries(spec.actions || {})) if (cap(d, a) && (!spec.roleAction || spec.roleAction(role, a)) && (!spec.actionVisible || spec.actionVisible(d, a))) actionbar.append(btn(label, () => go(a), 'secondary', a));
      spec.quickActions?.(state, d, actionbar);
      if (!actionbar.children.length) actionbar.append(h('span', 'Нет доступных действий на этом этапе', 'c9-help'));
      names.forEach((name, i) => {
        const b = btn(name, () => show(name), 'c9-tab');
        b.setAttribute('role', 'tab');
        b.id = 'c9-tab-' + i;
        b.setAttribute('aria-controls', body.id);
        b.addEventListener('keydown', e => {
          let j;
          if (e.key === 'ArrowRight') j = (i + 1) % names.length; else if (e.key === 'ArrowLeft') j = (i + names.length - 1) % names.length; else if (e.key === 'Home') j = 0; else if (e.key === 'End') j = names.length - 1; else return;
          e.preventDefault();
          show(names[j], false, true);
        });
        tabs.append(b);
      });
      root.replaceChildren(head, actionbar, tabs, body);
      show(chosen, true);
      t.focus();
    }
    async function action(d, a, mount, preferred) {
      const n = seq, i = interaction;
      if (!cap(d, a) || spec.roleAction && !spec.roleAction(role, a)) return;
      try {
        const ed = editor(mount, a, spec.actions[a]), build = await spec.actionForm(state, d, a, ed);
        if (!active(n, i) || detail !== d) return;
        const reason = ed.field('reason', 'Основание', 'textarea', '', true);
        finish(ed, async() => ({action: a, version: d.version, reason: reason.value.trim(), ...await build()}), spec.base + '/' + d.id + '/action', preferred);
      } catch (e) {
        if (active(n, i)) {
          mount.replaceChildren(msg(error(e), true));
          tell(error(e), true);
        }
      }
    }
    function finish(ed, body, url, preferred, cancel = null) {
      const save = h('button', 'Сохранить действие', 'primary');
      save.type = 'submit';
      ed.f.append(save, btn('Отмена', () => {
        if (guard({clear: true})) {
          if (cancel) return cancel();
          ed.f.parentNode?.replaceChildren();
          clear();
        }
      }));
      watch(ed.f);
      ed.f.addEventListener('submit', e => {
        e.preventDefault();
        return mutate(ed.f, save, url, body, preferred);
      });
    }
    async function mutate(f, save, url, body, preferred) {
      if (!live() || busy) return;
      const n = seq, i = interaction;
      busy = true;
      save.disabled = true;
      const m = h('div', null, 'c9-form-result');
      m.setAttribute('aria-live', 'polite');
      f.append(m);
      try {
        const payload = await body();
        if (!active(n, i)) return;
        const d = await o.api(url, 'POST', payload);
        if (!active(n, i)) return;
        busy = false;
        clear();
        renderDetail(d, preferred);
        tell('Учебное действие сохранено');
      } catch (e) {
        if (active(n, i)) {
          busy = false;
          save.disabled = false;
          if (denied(e)) failure(e); else {
            m.replaceChildren(msg(error(e), true));
            tell(error(e), true);
            if (Number(e?.status) === 409 && detail) m.append(btn('Обновить запись', () => open(detail.id, preferred)));
          }
        }
      } finally {
        if (active(n, i)) busy = false;
      }
    }
    async function create(context) {
      if (!guard({clear: true}) || !spec.createForm) return;
      const n = ++seq;
      interaction++;
      const i = interaction;
      clear();
      detail = null;
      const [head] = header(spec.createTitle || 'Новая запись', 'Учебный черновик. Полномочия и условия проверяет сервер.', btn('К списку', () => list(false)));
      const mount = h('div');
      root.replaceChildren(head, mount);
      const ed = editor(mount, 'create', spec.createTitle || 'Новая запись');
      try {
        const build = await spec.createForm(state, context, ed);
        if (!active(n, i)) return;
        const reason = ed.field('reason', 'Основание', 'textarea', '', true);
        finish(ed, async() => ({...await build(), reason: reason.value.trim()}), spec.base, null, o.initialFilter === 'new-for-inspection' && spec.inspectionCreateCapability ? () => list(false): null);
      } catch (e) {
        if (active(n, i)) failure(e);
      }
    }
    async function download(d, f) {
      if (!live() || !o.token || !idOK(f.id)) return tell('Вложение недоступно.', true);
      const n = seq;
      try {
        const res = await fetch(spec.base + '/' + d.id + '/evidence/' + f.id, {headers: {Authorization: 'Bearer ' + o.token}, cache: 'no-store', credentials: 'same-origin'});
        if (!res.ok) throw Object.assign(Error('Вложение недоступно.'), {status: res.status});
        const blob = await res.blob();
        if (!active(n) || detail !== d) return;
        const u = URL.createObjectURL(blob), a = h('a');
        a.href = u;
        a.download = String(f.name || 'доказательство').split(/[\\/]/).at( -1);
        a.click();
        setTimeout(() => URL.revokeObjectURL(u), 1000);
      } catch (e) {
        if (active(n)) {
          tell(error(e), true);
          if (denied(e)) failure(e);
        }
      }
    }
    async function selectInspect(actionKey) {
      const n=seq,i=interaction;
      const rows = await loadChoices(o.api,'/api/control9/schedule/inspections',{mode:'offset',active:()=>active(n,i)});
      return rows.filter(x => idOK(x.id) && (!actionKey || cap(x, actionKey)));
    }
    state.finish = finish;
    state.failure = failure;
    async function run() {
      if (idOK(o.initialId)) return open(Number(o.initialId));
      if (o.initialFilter !== 'new-for-inspection' || !spec.inspectionCreateCapability) return list(true);
      const n = ++seq;
      const id = Number(o.orgId);
      listState.inspection_id = idOK(id) ? id: null;
      listState.offset = 0;
      root.replaceChildren(msg('Проверка полномочий…'));
      try {
        if (!idOK(id)) throw Object.assign(Error('Проверка недоступна.'), {status: 404});
        const d = await o.api('/api/control9/schedule/inspections/' + id, 'GET');
        if (!active(n)) return;
        if (Number(d?.id) !== id || !canCreateForInspection(d, role, spec.inspectionCreateCapability))
          throw Object.assign(Error('Создание для этой проверки недоступно.'), {status: 403});
        // Используем только проверенный контекст этой проверки, без выбора других записей.
        return create([d]);
      } catch (e) {
        if (active(n)) failure(e);
      }
    }
    return {state, run};
  }
  window.Control9UI = Object.freeze({
    h,
    add,
    own,
    idOK,
    display,
    date,
    today,
    msg,
    btn,
    cap,
    canCreateForInspection,
    section,
    info,
    table,
    field,
    searchField,
    loadChoices,
    formGuard,
    named,
    editor,
    filePayload,
    int,
    num,
    lines,
    createController
  });
  // Ниже — график и проверочные карточки; общие примитивы используются и в других разделах.
})();
(function() {
  'use strict';
  const C = window.Control9UI, {h, add, cap, btn, section, info, table, display, date, int, num, lines, msg} = C;
  const P = '/api/control9/schedule/',
    types = {camera: 'Камеральная', on_site: 'Выездная'},
    functions = {
      inspector: 'Проверяющий КК',
      chair: 'Председатель КК',
      secretary: 'Секретарь КК',
      committee: 'Член КК',
      kau_lead: 'Руководитель КАУ'
    },
    roleFor = {inspector: 'cc', chair: 'cc', secretary: 'cc', committee: 'cc', kau_lead: 'kau'},
    answerStates = {
      confirmed_compliance: 'Соответствие подтверждено',
      potentially_inconsistent: 'Возможное несоответствие',
      confirmed_fact: 'Факт подтверждён',
      insufficient_data: 'Недостаточно данных',
      not_applicable: 'Неприменимо',
      not_assessed: 'Не оценено'
    },
    coverage = {
      due: 'Подлежит планированию',
      within_cycle: 'В пределах периода',
      new: 'Новый / нужна исходная дата',
      unknown: 'Требуется уточнение'
    };
  const category = {
    1: '1 · Низкий',
    2: '2 · Умеренный',
    3: '3 · Средний',
    4: '4 · Значительный',
    5: '5 · Высокий',
    6: '6 · Чрезвычайно высокий'
  };
  const names = {
    profiles: 'Риск-профили контроля',
    plans: 'График проверок',
    checklists: 'Программы и чек-листы',
    inspections: 'Проверки КК'
  };
  const labels = {
    consolidate: 'Свести график КК',
    vote: 'Учебное подтверждение',
    approve: 'Зафиксировать учебное утверждение',
    place_row: 'Разместить мероприятие',
    load_confirm: 'Подтвердить исключение нагрузки',
    load_return: 'Вернуть исключение нагрузки',
    resolve_row: 'Зафиксировать нерешённую строку',
    reschedule_propose: 'Предложить перенос',
    reschedule_vote: 'Учебное подтверждение переноса',
    reschedule_approve: 'Подтвердить перенос по компетенции',
    assign: 'Назначить рабочую группу',
    authorize: 'Оформить учебное основание ГД',
    program: 'Подготовить программу',
    attach_source: 'Принять связанный источник',
    propose_source: 'Предложить передачу источника',
    upload_evidence: 'Добавить доказательство пункта',
    notice_prepare: 'Подготовить уведомление',
    notice_approve: 'Согласовать уведомление',
    notice_queue: 'Поставить в учебную очередь',
    notice_transmit: 'Учебная передача',
    notice_deliver: 'Учебная доставка',
    notice_acknowledge: 'Подтвердить ознакомление',
    extend_period: 'Зафиксировать продление',
    start: 'Начать проверку',
    answers: 'Сохранить ответы чек-листа',
    complete: 'Завершить мероприятие'
  };
  const opts = (rows, label = x => '№' + x.id) => [['', 'Выберите'], ...(rows || []).filter(x => C.idOK(x.id)).map(x => [String(x.id), label(x)])];
  const formatTime = v => typeof v === 'string' && v && !Number.isNaN(Date.parse(v)) ? new Date(v).toISOString().slice(0, 16).replace('T', ' ') + ' UTC': 'Нет сведений';
  const inputTime = v => typeof v === 'string' && v && !Number.isNaN(Date.parse(v)) ? new Date(v).toISOString().slice(0, 16): '';
  function utc(v) {
    const x = String(v || '');
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/.test(x)) throw Error('Укажите дату и время UTC.');
    return x + (x.length === 16 ? ':00': '') + '+00:00';
  }
  function hist(p, d) {
    const n = section('История изменений', 'Учебные события и основания сохраняются раздельно.');
    n.append(table(
      d.history || [],
      [
        {label: 'Версия', value: x => x.version},
        {label: 'Действие', value: x => labels[x.action] || x.action},
        {label: 'Участник', value: x => x.actor && typeof x.actor === 'string' ? x.actor: display(x.actor)},
        {label: 'Дата', value: x => x.stamp, format: date},
        {label: 'Основание', value: x => x.reason}
      ],
      'История'
    ));
    p.append(n);
  }
  function profileTabs(s, d) {
    return [['Обзор', p => {
      const n = section('Контрольный риск-профиль', 'Не равен приоритету сигнала КАУ. Неизвестная категория не нарушение.');
      n.append(info(d, [
        ['organization', 'Организация ID'],
        ['episode', 'Эпизод членства'],
        ['version', 'Версия'],
        ['category', 'Категория', x => category[x] || 'Неизвестно'],
        ['methodology', 'Методика'],
        ['source', 'Источник'],
        ['source_version', 'Версия источника'],
        ['last_inspection', 'Последняя проверка', date],
        ['duration_minutes', 'Расчётная длительность, мин'],
        ['reason', 'Основание'],
        ['stamp', 'Зафиксировано', date]
      ]));
      p.append(n);
    }]];
  }
  function planTabs(s, d) {
    return [
      ['Охват', p => {
        const n = section('Годовой проект', 'Все действующие члены; неизвестные категории и непомещённые строки остаются видимыми.');
        n.append(info(d, [
          ['year', 'Год'],
          ['procedure', 'Форма', x => types[x] || display(x)],
          ['state', 'Состояние'],
          ['protocol', 'Учебный протокол'],
          ['approved_sha', 'Хеш утверждённого снимка']
        ]));
        if (d.policy) n.append(info(d.policy, [['source', 'Источник'], ['calendar', 'Календарь']]));
        const rows = d.rows || [];
        n.append(table(
          rows,
          [
            {label: 'Организация ID', value: x => x.org_id},
            {label: 'Охват', value: x => coverage[x.coverage] || x.coverage},
            {label: 'Категория', value: x => category[x.category] || 'Неизвестно'},
            {label: 'Предельный срок', value: x => x.due, format: date},
            {label: 'Проверяющий', value: x => x.inspector},
            {label: 'Начало UTC', value: x => x.start, format: formatTime},
            {label: 'Окончание UTC', value: x => x.end, format: formatTime},
            {label: 'Обоснование', value: x => x.reason}
          ],
          'Строки графика'
        ));
        p.append(n);
      }],
      ['Нагрузка', p => {
        const n = section('Расчётная нагрузка', 'Только минуты/интервалы из текущих строк плана. Исключение не отменяет конфликт интересов и несовместимое назначение.');
        const per = new Map();
        for (const r of d.rows || []) if (r.inspector && r.start && r.end && Number.isFinite(Date.parse(r.start)) && Number.isFinite(Date.parse(r.end))) {
          const x = per.get(r.inspector) || {login: r.inspector, minutes: 0, count: 0};
          x.minutes += (Date.parse(r.end) - Date.parse(r.start)) / 60000;
          x.count++;
          per.set(r.inspector, x);
        }
        n.append(table(
          [...per.values()],
          [
            {label: 'Проверяющий', value: x => x.login},
            {label: 'Назначено строк', value: x => x.count},
            {label: 'Минуты назначенных интервалов', value: x => x.minutes}
          ],
          'Нагрузка'
        ), table(
          d.load_exceptions || [],
          [
            {label: 'Исключение', value: x => x.id},
            {label: 'Проверяющий', value: x => x.inspector},
            {label: 'Ёмкость, мин', value: x => x.capacity_minutes},
            {label: 'Превышение, мин', value: x => x.excess_minutes},
            {label: 'Состояние', value: x => x.state, status: true},
            {label: 'Альтернативы', value: x => x.alternatives},
            {label: 'Основание', value: x => x.reason}
          ],
          'Исключения'
        ));
        p.append(n);
      }],
      ['Переносы и решения', p => {
        const n = section('Версии и переносы', 'Внутри года — председатель; в следующий год — Совет. Исходный снимок остаётся неизменным.');
        n.append(table(
          d.shifts || [],
          [
            {label: 'Перенос', value: x => x.id},
            {label: 'Строка', value: x => x.row_id},
            {label: 'Старая дата', value: x => x.old_start, format: formatTime},
            {label: 'Новая дата', value: x => x.new_start, format: formatTime},
            {label: 'Состояние', value: x => x.state},
            {label: 'Основание', value: x => x.reason}
          ],
          'Переносы'
        ), table(d.votes || [], [{label: 'Участник', value: x => x.login}, {label: 'Учебное подтверждение', value: x => x.vote}, {label: 'Основание', value: x => x.reason}], 'Решения'));
        p.append(n);
      }],
      ['История', p => hist(p, d)]
    ];
  }
  function checklistTabs(s, d) {
    return [
      ['Пункты', p => {
        const n = section('Версия чек-листа', 'Применяется только утверждённая учебная версия.');
        n.append(info(d, [['title', 'Название'], ['procedure', 'Процедура', x => types[x] || display(x)], ['state', 'Статус'], ['protocol', 'Протокол'], ['sha256', 'SHA-256']]), table(
          d.items || [],
          [
            {label: 'Код', value: x => x.id},
            {label: 'Норма', value: x => x.norm},
            {label: 'Вопрос', value: x => x.question},
            {label: 'Доказательство', value: x => x.evidence},
            {label: 'Обязательный', value: x => x.required}
          ],
          'Пункты'
        ));
        p.append(n);
      }],
      ['Решения', p => {
        const n = section('Учебные подтверждения КК');
        n.append(table(d.votes || [], [{label: 'Участник', value: x => x.login}, {label: 'Решение', value: x => x.vote}, {label: 'Основание', value: x => x.reason}], 'Решения'));
        p.append(n);
      }],
      ['История', p => hist(p, d)]
    ];
  }
  function inspectionQuickActions(s, d, bar) {
    if (s.role === 'member') {
      bar.append(btn('Мои акты этой проверки', () => s.nav('control9-acts', undefined, d.id), 'secondary', 'open-acts'));
      return;
    }
    if (s.role === 'uit') return;
    if (cap(d, 'finding_read') || cap(d, 'finding_create')) bar.append(btn('Связанные замечания', () => s.nav('control9-findings', undefined, d.id), 'secondary', 'open-findings'));
    if (C.canCreateForInspection(d, s.role, 'finding_create')) bar.append(btn('Создать замечание', () => s.nav('control9-findings', undefined, d.id, 'new-for-inspection'), 'secondary', 'create-finding'));
    if (cap(d, 'act_read') || cap(d, 'act_create')) bar.append(btn('Связанные акты', () => s.nav('control9-acts', undefined, d.id), 'secondary', 'open-acts'));
    if (C.canCreateForInspection(d, s.role, 'act_create')) bar.append(btn('Создать акт', () => s.nav('control9-acts', undefined, d.id, 'new-for-inspection'), 'secondary', 'create-act'));
  }
  function inspectionTabs(s, d) {
    const t = [['Обзор', p => {
      const n = section('Сведения о проверке', 'Учебная процедура и сроки. Доставка/оформление не юридически значимы.');
      n.append(info(d, [
        ['org_id', 'Организация ID'],
        ['procedure', 'Форма', x => types[x] || display(x)],
        ['state', 'Состояние'],
        ['origin', 'Основание'],
        ['order_ref', 'Приказ/решение'],
        ['start', 'Начало', formatTime],
        ['end', 'Окончание', formatTime],
        ['completed_at', 'Факт завершения', formatTime]
      ]));
      p.append(n);
    }], ['Уведомление', p => {
      const n = section('Учебное уведомление', 'Получение, доставка и ознакомление — отдельные действия.');
      n.append(info(d.notice || {}, [['state', 'Состояние'], ['reference', 'Ссылка/основание'], ['program_version', 'Версия программы']]));
      if (s.role !== 'member') n.append(table(d.notice?.events || [], [{label: 'Состояние', value: x => x.state}, {label: 'Дата', value: x => x.stamp, format: date}, {label: 'Участник', value: x => x.actor}], 'Учебная доставка'));
      p.append(n);
    }]];
    if (s.role === 'member' || s.role === 'uit') return t;
    t.splice(
      1,
      0,
      ['Группа и программа', p => {
        const n = section('Рабочая группа', 'Действующие персональные назначения. Конфликт интересов — абсолютный запрет независимо от загрузки.');
        n.append(table(d.group || [], [{label: 'Логин', value: x => x.login}, {label: 'Функция', value: x => functions[x.function] || x.function}, {label: 'Роль', value: x => x.role}], 'Рабочая группа'));
        const a = section('Утверждённая программа');
        a.append(info(d, [['program_version', 'Версия программы'], ['checklist_id', 'Чек-лист ID'], ['checklist_version', 'Версия чек-листа']]), info(d.program || {}, [['text', 'Содержание программы']]));
        p.append(n, a);
      }]
    );
    t.push(['Чек-лист', p => {
      const n = section('Пункты проверки', 'Ответы фиксируют факты. Недостаток данных не автоматически нарушение.');
      n.append(table(
        d.checklist || [],
        [
          {label: 'Код', value: x => x.id},
          {label: 'Норма', value: x => x.norm},
          {label: 'Вопрос', value: x => x.question},
          {label: 'Ответ', value: x => answerStates[d.answers?.[x.id]?.state] || 'Не оценено'},
          {label: 'Основание', value: x => d.answers?.[x.id]?.reason},
          {label: 'Доказательство', value: x => d.answers?.[x.id]?.evidence}
        ],
        'Чек-лист'
      ));
      n.append(table(
        d.evidence || [],
        [
          {label: 'Доказательство', value: x => x.name, render: x => btn(x.name || 'Файл', () => s.download(d, x), 'linkbutton')},
          {label: 'Пункт', value: x => x.item_id},
          {label: 'SHA-256', value: x => x.sha256}
        ],
        'Доказательства пунктов'
      ));
      p.append(n);
    }]);
    t.push(['Источники', p => {
      const n = section('Принятые источники', 'Только явно связанный пакет по проверке.');
      n.append(table(
        d.source_refs || [],
        [
          {label: 'Тип', value: x => x.kind},
          {label: 'Источник ID', value: x => x.source_id},
          {label: 'Версия', value: x => x.source_version},
          {label: 'Дата', value: x => x.stamp, format: date}
        ],
        'Источники'
      ));
      p.append(n);
    }]);
    t.push(['История', p => hist(p, d)]);
    return t;
  }
  function extra(s, root, heading, d, n) {
    if (d.can_create === true && !['member', 'uit', 'president'].includes(s.role)) heading.append(btn(
      s.options.section === 'control9-plans' ? 'Сформировать проект': s.options.section === 'control9-checklists' ? 'Новый чек-лист': s.options.section === 'control9-profiles' ? 'Новый профиль': 'Новая проверка',
      () => s.create(null),
      'primary',
      'create'
    ));
  }
  async function profileCreate(s, ctx, ed) {
    let rows = [];
    try {
      const d = await s.api('/api/organizations', 'GET');
      rows = d.items || [];
    } catch{}
    const org = rows.length ? ed.select('org_id', 'Организация', opts(rows, x => x.title || '№' + x.id), ''): ed.field('org_id', 'ID организации из доступного реестра', 'number', ''),
      cat = ed.select('category', 'Категория контрольного профиля', [['', 'Не подтверждена'], ...Object.entries(category)], '', false),
      source = ed.field('source', 'Источник подтверждённой категории'),
      version = ed.field('source_version', 'Версия источника'),
      last = ed.field('last_inspection', 'Последняя проверка', 'date', '', false),
      duration = ed.field('duration_minutes', 'Расчётная длительность, минут', 'number', '');
    ed.grid.append(h('p', 'Методика учебного планирования S2-v1. Не заменяет оценку риска Part 8.', 'c9-help'));
    return () => ({
      org_id: int(org.value),
      category: cat.value ? int(cat.value): null,
      methodology: 'S2-v1',
      source: source.value.trim(),
      source_version: version.value.trim(),
      last_inspection: last.value || null,
      duration_minutes: num(duration.value)
    });
  }
  function planCreate(s, ctx, ed) {
    const year = ed.field('year', 'Год', 'number', String(new Date().getUTCFullYear() + 1)),
      p = ed.select('procedure', 'Вид', Object.entries(types), 'camera');
    return () => ({year: num(year.value), procedure: p.value});
  }
  function checklistCreate(s, ctx, ed) {
    const p = ed.select('procedure', 'Вид', Object.entries(types), 'camera'), title = ed.field('title', 'Название'), rows = [];
    let serial = 0;
    const box = h('div', null, 'c9-repeating');
    ed.grid.append(box);
    function row() {
      const n = ++serial, part = h('fieldset', null, 'c9-checkboxes');
      part.append(h('legend', 'Пункт ' + n));
      const [li, i] = C.field('item_id_' + n, 'Код', 'text', '', true),
        [ln, norm] = C.field('item_norm_' + n, 'Норма', 'text', '', true),
        [lq, q] = C.field('item_question_' + n, 'Вопрос', 'textarea', '', true),
        [le, e] = C.field('item_evidence_' + n, 'Требуемое доказательство', 'text', '', true),
        r = h('input');
      r.type = 'checkbox';
      r.name = 'item_required_' + n;
      r.checked = true;
      part.append(li, ln, lq, le, add(h('label', 'Обязательный'), r));
      box.append(part);
      const entry = {i, norm, q, e, r};
      rows.push(entry);
      part.append(btn('Убрать пункт', () => {
        if (rows.length <= 1) return;
        rows.splice(rows.indexOf(entry), 1);
        part.hidden = true;
        for (const x of [i, norm, q, e]) x.required = false;
      }));
    }
    row();
    box.append(btn('Добавить пункт', () => row()));
    return () => ({
      procedure: p.value,
      title: title.value.trim(),
      items: rows.map(x => ({
        id: x.i.value.trim(),
        norm: x.norm.value.trim(),
        question: x.q.value.trim(),
        evidence: x.e.value.trim(),
        required: !!x.r.checked
      }))
    });
  }
  async function inspectionCreate(s, ctx, ed) {
    const plans = await C.loadChoices(s.api,P + 'plans?state=approved',{mode:'offset',active:C.formGuard(s)});
    const mode = ed.select('mode', 'Основание', [['plan', 'Утверждённый график'], ['other', 'Внеплановая / повторная']], plans.length ? 'plan': 'other'),
      plan = ed.searchSelect('plan_id', 'Утверждённый график', opts(plans, x => 'Год ' + x.year + ' · ' + (types[x.procedure] || x.procedure)), ''),
      slot = h('div'),
      special = h('div', null, 'c9-form-grid');
    ed.grid.append(slot, special);
    let row;
    function update() {
      const x = plans.find(x => Number(x.id) === Number(plan.value));
      const [l, r] = C.field('row_id', 'Назначенная строка', 'select', '', true, opts((x?.rows || []).filter(y => y.start && y.end), y => 'Организация ' + y.org_id + ' · ' + formatTime(y.start)));
      row = r;
      slot.replaceChildren(l);
      slot.hidden = mode.value !== 'plan';
      special.hidden = mode.value === 'plan';
      plan.parentNode?.parentNode && (plan.parentNode.parentNode.hidden = mode.value !== 'plan');
      plan.required = mode.value === 'plan';
      row.required = mode.value === 'plan';
      for (const f of [org, procedure, start, end, basis]) f.required = mode.value !== 'plan';
    }
    const [lo, org] = C.field('org_id', 'ID организации из разрешённой области', 'number', '', false),
      [lp, procedure] = C.field('procedure', 'Вид', 'select', 'camera', false, Object.entries(types)),
      [ls, start] = C.field('start', 'Начало UTC', 'datetime-local', '', false),
      [le, end] = C.field('end', 'Окончание UTC', 'datetime-local', '', false),
      [lb, basis] = C.field('basis', 'Основание внеплановой/повторной', 'textarea', '', false),
      [lr, parent] = C.field('parent_id', 'Предыдущая проверка ID (если есть)', 'number', '', false);
    special.append(lo, lp, ls, le, lb, lr);
    plan.addEventListener('change', update);
    mode.addEventListener('change', update);
    update();
    return () => mode.value === 'plan' ? {plan_id: int(plan.value), row_id: int(row.value)}: {
      org_id: int(org.value),
      procedure: procedure.value,
      start: utc(start.value),
      end: utc(end.value),
      basis: basis.value.trim(),
      ...(parent.value ? {parent_id: int(parent.value)}: {})
    };
  }
  function voteForm(ed) {
    const v = ed.select('vote', 'Учебный выбор', [['approve', 'Одобрить'], ['reject', 'Отклонить']], 'approve');
    return () => ({vote: v.value});
  }
  async function planAction(s, d, a, ed) {
    if (a === 'vote') return voteForm(ed);
    if (a === 'approve' && d.governance_required) {
      const id = ed.field('governance_decision_id', 'ID удостоверенного решения Совета', 'number');
      return () => ({governance_decision_id: int(id.value)});
    }
    if (a === 'approve') {
      const p = ed.field('protocol', 'Учебный протокол');
      return () => ({protocol: p.value.trim()});
    }
    if (a === 'place_row' || a === 'reschedule_propose') {
      const row = ed.select('row_id', 'Строка графика', opts(d.rows, x => 'Организация ' + x.org_id + ' · ' + (coverage[x.coverage] || x.coverage)), String(d.rows?.[0]?.id || '')),
        start = ed.field('start', 'Начало UTC', 'datetime-local'),
        end = ed.field('end', 'Окончание UTC', 'datetime-local');
      if (a === 'reschedule_propose') return () => ({row_id: int(row.value), start: utc(start.value), end: utc(end.value)});
      const who = ed.searchSelect('inspector', 'Проверяющий', [['','Выберите']]), alt = ed.field('alternatives', 'Рассмотренные альтернативы', 'textarea');
      const status = msg(''), live = C.formGuard(s);
      ed.grid.append(status);
      let serial = 0, ready = false;
      async function refresh() {
        const n = ++serial, previous = who.value; ready=false;who.disabled=true;who.setChoices([['','Выберите']]);
        if (!row.value) {status.textContent='Выберите строку графика';return;}
        const params = new URLSearchParams({row_id:row.value});
        status.textContent='Проверяем доступные назначения…';
        try{
          if(start.value && end.value){params.set('start',utc(start.value));params.set('end',utc(end.value));}
          const candidates = await C.loadChoices(s.api,P+'plans/'+d.id+'/candidates?'+params,{mode:'offset',active:()=>live()&&n===serial});
          if(!live()||n!==serial)return;
          who.setChoices(C.named(candidates),previous);who.disabled=false;ready=true;
          status.textContent=candidates.length ? '': 'Нет доступных проверяющих на выбранный интервал.';
        }catch(e){if(live()&&n===serial)status.textContent=e.message;}
      }
      for(const field of [row,start,end])field.addEventListener('change',refresh);
      await refresh();
      ed.grid.append(h('p', 'Конфликт интересов и пересечение интервалов не устраняются исключением.', 'c9-help'));
      return () => {if(!ready||!who.value)throw Error('Выберите доступного проверяющего.');return ({
        row_id: int(row.value),
        inspector: who.value.trim(),
        start: utc(start.value),
        end: utc(end.value),
        alternatives: alt.value.trim()
      });};
    }
    if (a === 'resolve_row') {
      const x = ed.select('row_id', 'Нерешённая строка', opts((d.rows || []).filter(x => ['unknown', 'new'].includes(x.coverage) || x.coverage === 'due' && !x.start), x => 'Организация ' + x.org_id), '');
      const disposition = ed.select('disposition', 'Решение строки', [['manual_review', 'Ручное уточнение'], ['excluded_with_reason', 'Исключение с основанием']], 'manual_review');
      return () => ({row_id: int(x.value), disposition: disposition.value});
    }
    if (a === 'load_confirm' || a === 'load_return') {
      const x = ed.select(
        'exception_id',
        'Предложение превышения',
        opts((d.load_exceptions || []).filter(x => x.state === 'pending'), x => '№' + x.id + ' · ' + x.inspector + ' · ' + x.excess_minutes + ' мин'),
        ''
      );
      return () => ({exception_id: int(x.value)});
    }
    if (a === 'reschedule_vote' || a === 'reschedule_approve') {
      const x = ed.select('shift_id', 'Перенос', opts((d.shifts || []).filter(x => x.state === 'pending'), x => '№' + x.id + ' · ' + formatTime(x.new_start)), '');
      if (d.governance_required && a === 'reschedule_approve') {
        const id = ed.field('governance_decision_id', 'ID решения Совета (перенос на другой год)', 'number', '', false),
          p = ed.field('protocol', 'Учебное решение председателя (внутри года)', 'text', '', false);
        return () => {
          const shift = d.shifts.find(v => Number(v.id) === Number(x.value));
          return {
            shift_id: int(x.value),
            ...(shift && shift.old_start.slice(0, 4) !== shift.new_start.slice(0, 4) ? {governance_decision_id: int(id.value)}: {protocol: p.value.trim()})
          };
        };
      }
      const f = a === 'reschedule_vote' ? voteForm(ed): (() => {
        const p = ed.field('protocol', 'Учебное решение / протокол');
        return () => ({protocol: p.value.trim()});
      })();
      return () => ({shift_id: int(x.value), ...f()});
    }
    return () => ({});
  }
  async function inspectAction(s, d, a, ed) {
    if (a === 'extend_period') {
      const end = ed.field('new_end', 'Новый срок UTC', 'datetime-local'),
        ref = ed.field('decision_ref', 'Подтверждённое учебное основание');
      return () => ({new_end: utc(end.value), decision_ref: ref.value.trim()});
    }
    if (a === 'assign') {
      const rows = [], box = h('div', null, 'c9-repeating');
      const candidates = await C.loadChoices(s.api,P+'inspections/'+d.id+'/candidates?kind=group',{mode:'offset',active:C.formGuard(s)});
      ed.grid.append(box);
      let rowNumber=0;
      function addRow(initial = {}) {
        const j = ++rowNumber,
          n = h('fieldset', null, 'c9-checkboxes'),
          [fl, f] = C.field('group_function_' + j, 'Функция', 'select', initial.function || 'inspector', true, Object.entries(functions)),
          [l, login] = C.searchField('group_login_' + j, 'Сотрудник', C.named(candidates.filter(x=>x.function===f.value)), initial.login || '');
        f.addEventListener('change',()=>login.setChoices(C.named(candidates.filter(x=>x.function===f.value)),login.value));
        n.append(h('legend', 'Участник ' + j), fl, l);
        box.append(n);
        const row = {login, f};
        rows.push(row);
        n.append(btn('Убрать', () => {
          rows.splice(rows.indexOf(row), 1);
          n.hidden = true;
          login.required = false;
          f.required = false;
        }));
      }
      for (const x of (d.group?.length ? d.group: ['inspector', 'chair', 'secretary', 'kau_lead'].map(function_ => ({function: function_})))) addRow(x);
      box.append(btn('Добавить участника', () => addRow()));
      ed.grid.append(h('p', 'Только действующие персональные назначения. Конфликт интересов блокирует действие на сервере.', 'c9-help'));
      return () => ({group: rows.map(x => ({login: x.login.value.trim(), function: x.f.value, role: roleFor[x.f.value]}))});
    }
    if (a === 'authorize') {
      const order = ed.field('order_ref', 'Учебный приказ/решение');
      return () => ({order_ref: order.value.trim()});
    }
    if (a === 'program') {
      const rows = await C.loadChoices(s.api,P + 'checklists?state=approved&procedure=' + encodeURIComponent(d.procedure),{mode:'offset',active:C.formGuard(s)});
      const cl = ed.searchSelect('checklist_id', 'Утверждённый чек-лист', opts(rows, x => x.title || '№' + x.id), d.checklist_id || ''),
        p = ed.field('program', 'Индивидуальная программа', 'textarea', d.program?.text || '');
      return () => ({checklist_id: int(cl.value), program: p.value.trim()});
    }
    if (a === 'attach_source' || a === 'propose_source') {
      const type = ed.select('source_type', 'Тип принятого пакета', [['risk', 'Риск КАУ, готовый пакет'], ['selfcontrol', 'Направление самоконтроля']], 'risk'),
        id = ed.field('source_id', 'ID пакета', 'number'),
        v = ed.field('source_version', 'Версия пакета', 'number');
      return () => ({source: {type: type.value, id: int(id.value), version: int(v.value)}});
    }
    if (a === 'notice_prepare') {
      const candidates=await C.loadChoices(s.api,P+'inspections/'+d.id+'/candidates?kind=notice',{mode:'offset',active:C.formGuard(s)});
      const ref = ed.field('reference', 'Учебная ссылка/основание уведомления'),
        recipient = ed.searchSelect('recipient_login', 'Уполномоченный представитель', C.named(candidates));
      return () => ({reference: ref.value.trim(), recipient_login: recipient.value.trim()});
    }
    if (a === 'upload_evidence') {
      const x = ed.select('item_id', 'Пункт чек-листа', (d.checklist || []).map(x => [x.id, x.question || x.id]), ''),
        f = ed.file('file', 'Доказательство пункта до 512 КБ');
      return async() => ({item_id: x.value, ...await C.filePayload(f.files?.[0])});
    }
    if (a === 'answers') {
      const fields = [];
      for (const x of d.checklist || []) {
        const n = h('fieldset', null, 'c9-checkboxes');
        n.append(h('legend', x.question || x.id), h('p', x.norm, 'c9-help'));
        const old = d.answers?.[x.id] || {},
          [l, a] = C.field('answer_state_' + x.id, 'Ответ', 'select', old.state || 'not_assessed', true, Object.entries(answerStates)),
          [lr, r] = C.field('answer_reason_' + x.id, 'Основание', 'textarea', old.reason || '', true),
          [le, e] = C.field('answer_evidence_' + x.id, 'Доказательство / ссылка', 'textarea', old.evidence || '', false);
        n.append(l, lr, le);
        const proof = [];
        for (const f of (d.evidence || []).filter(f => f.item_id === x.id)) {
          const ck = h('input');
          ck.type = 'checkbox';
          ck.name = 'evidence_ids_' + x.id;
          ck.value = String(f.id);
          ck.checked = (old.evidence_ids || []).map(String).includes(String(f.id));
          n.append(add(h('label', f.name || 'Доказательство №' + f.id), ck));
          proof.push(ck);
        }
        ed.grid.append(n);
        fields.push([x.id, a, r, e, proof]);
      }
      return () => ({answers: Object.fromEntries(fields.map(([id, a, r, e, proof]) => [id, {
        state: a.value,
        reason: r.value.trim(),
        evidence: e.value.trim(),
        evidence_ids: proof.filter(x => x.checked).map(x => int(x.value))
      }]))});
    }
    return () => ({});
  }
  const common = {
    listExtra: extra,
    roleAction: (r, a) => r === 'member' ? a === 'notice_acknowledge': !['president', 'uit'].includes(r) && a !== 'notice_acknowledge'
  };
  const conf = {
    profiles: {
      title: names.profiles,
      createTitle: 'Новый профиль',
      columns: [
        {label: 'Профиль', value: x => '№' + x.id},
        {label: 'Организация', value: x => x.organization},
        {label: 'Категория', value: x => category[x.category] || 'Неизвестно'},
        {label: 'Версия', value: x => x.version},
        {label: 'Последняя проверка', value: x => x.last_inspection, format: date}
      ],
      tabs: profileTabs,
      createForm: profileCreate,
      actions: {}
    },
    plans: {
      title: names.plans,
      createTitle: 'Сформировать учебный проект',
      states: ['draft', 'consolidated', 'approved'],
      columns: [
        {label: 'График', value: x => 'Год ' + x.year},
        {label: 'Процедура', value: x => types[x.procedure] || x.procedure},
        {label: 'Состояние', value: x => x.state, status: true},
        {label: 'Версия', value: x => x.version}
      ],
      tabs: planTabs,
      createForm: planCreate,
      actions: Object.fromEntries([
        'consolidate',
        'vote',
        'approve',
        'place_row',
        'resolve_row',
        'load_confirm',
        'load_return',
        'reschedule_propose',
        'reschedule_vote',
        'reschedule_approve'
      ].map(k => [k, labels[k]])),
      actionTab: {
        place_row: 'Охват',
        resolve_row: 'Охват',
        load_confirm: 'Нагрузка',
        load_return: 'Нагрузка',
        reschedule_propose: 'Переносы и решения',
        reschedule_vote: 'Переносы и решения',
        reschedule_approve: 'Переносы и решения',
        vote: 'Переносы и решения',
        approve: 'Переносы и решения'
      },
      actionForm: planAction
    },
    checklists: {
      title: names.checklists,
      createTitle: 'Новый учебный чек-лист',
      states: ['draft', 'approved'],
      columns: [
        {label: 'Чек-лист', value: x => x.title},
        {label: 'Вид', value: x => types[x.procedure] || x.procedure},
        {label: 'Состояние', value: x => x.state, status: true},
        {label: 'Версия', value: x => x.version}
      ],
      tabs: checklistTabs,
      createForm: checklistCreate,
      actions: {vote: labels.vote, approve: labels.approve},
      actionTab: {vote: 'Решения', approve: 'Решения'},
      actionForm: (s, d, a, ed) => a === 'vote' ? voteForm(ed): (() => {
        const p = ed.field('protocol', 'Учебный протокол');
        return () => ({protocol: p.value.trim()});
      })()
    },
    inspections: {
      title: names.inspections,
      createTitle: 'Новая учебная проверка',
      states: ['planned', 'authorized', 'preparing', 'notified', 'in_progress', 'completed', 'cancelled'],
      columns: [
        {label: 'Проверка', value: x => '№' + x.id},
        {label: 'Организация', value: x => x.org_id || x.organization},
        {label: 'Вид', value: x => types[x.procedure] || x.procedure},
        {label: 'Состояние', value: x => x.state, status: true},
        {label: 'Начало UTC', value: x => x.start, format: formatTime},
        {label: 'Конец UTC', value: x => x.end, format: formatTime}
      ],
      tabs: inspectionTabs,
      quickActions: inspectionQuickActions,
      createForm: inspectionCreate,
      actions: Object.fromEntries([
        'assign',
        'authorize',
        'program',
        'attach_source',
        'propose_source',
        'upload_evidence',
        'notice_prepare',
        'notice_approve',
        'notice_queue',
        'notice_transmit',
        'notice_deliver',
        'notice_acknowledge',
        'extend_period',
        'start',
        'answers',
        'complete'
      ].map(k => [k, labels[k]])),
      actionTab: {
        assign: 'Группа и программа',
        authorize: 'Обзор',
        program: 'Группа и программа',
        attach_source: 'Источники',
        propose_source: 'Источники',
        upload_evidence: 'Чек-лист',
        notice_prepare: 'Уведомление',
        notice_approve: 'Уведомление',
        notice_queue: 'Уведомление',
        notice_transmit: 'Уведомление',
        notice_deliver: 'Уведомление',
        notice_acknowledge: 'Уведомление',
        extend_period: 'Обзор',
        answers: 'Чек-лист',
        complete: 'Чек-лист'
      },
      actionForm: inspectAction,
      actionVisible: (d, a) => {
        const expected = {
          notice_prepare: null,
          notice_approve: 'draft',
          notice_queue: 'approved_for_local_delivery',
          notice_transmit: 'queued',
          notice_deliver: 'transmitted_local',
          notice_acknowledge: 'delivered_local'
        };
        return !C.own(expected, a) || (d.notice?.state || null) === expected[a];
      }
    }
  };
  window.Control9ScheduleUI = Object.freeze({render: (root, opts) => {
    const kind = String(opts.section || 'control9-plans').replace(/^control9-/, '');
    if (!conf[kind]) throw Error('Раздел недоступен');
    return C.createController(root, opts, {...common, ...conf[kind], base: P + kind}).run();
  }});
})();
