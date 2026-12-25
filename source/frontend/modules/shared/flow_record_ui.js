/* Общий цикл локальной записи: список, карточка, ручное сохранение, версии и доказательства. */
(function() {
  'use strict';
  if (window.FlowRecordUI) return;
  const C = window.Control9UI, {h, btn, msg, table, editor, cap, idOK, display, field, info, section, date} = C, mounts = new WeakMap();
  const children = n => [n, ...Array.from(n.children || []).flatMap(children)],
    inputs = n => children(n).filter(x => ['input', 'select', 'textarea'].includes(String(x.tagName).toLowerCase())),
    value = n => n.type === 'checkbox' ? String(!!n.checked): n.type === 'file' ? Array.from(n.files || []).map(f => [f.name, f.size, f.lastModified].join(':')).join('|'): String(n.value ?? '');
  const check = (ed, n, label, checked = false) => {
    const x = h('input');
    x.type = 'checkbox';
    x.name = n;
    x.checked = checked;
    const l = h('label', label);
    l.append(x);
    ed.grid.append(l);
    return x;
  };
  const error = e => e?.message || 'Действие недоступно';
  function flow(container, o, spec) {
    const generation = {};
    mounts.set(container, generation);
    const root = h('section', null, 'flow-record c9-workspace registry-view');
    container.replaceChildren(root);
    const tableView = window.RegistryTable?.view?.(o, 'flow:' + (o.section || spec.base) + ':' + (o.orgId ?? 'all'));
    const remembered = tableView?.flow;
    let seq = 0, watched = null, baseline = [], pending = false, detail = null,
      listPage = remembered?.page || 0, cursors = remembered?.cursors ? [...remembered.cursors]: [''], filters = {...remembered?.filters};
    const role = typeof o.role === 'object' ? o.role.id: o.role,
      live = () => mounts.get(container) === generation && root.isConnected !== false && container.isConnected !== false && (!o.isActive || o.isActive()),
      active = n => live() && n === seq;
    function dirty() {
      return !!(live() && (pending || watched && (inputs(watched).length !== baseline.length || inputs(watched).some((n, i) => baseline[i]?.[0] !== n || baseline[i]?.[1] !== value(n)))));
    }
    function clear() {
      watched = null;
      baseline = [];
      if (live()) o.registerDirty?.(null);
    }
    function guard() {
      if (!live() || pending) return false;
      if (!dirty()) return true;
      return !!window.confirm?.('Есть несохранённый ввод. Уйти без сохранения?');
    }
    guard.isDirty = dirty;
    function header(title, subtitle, extra) {
      const z = h('div', null, 'c9-heading'), g = h('div'), t = h('h2', title);
      t.tabIndex = -1;
      g.append(t, h('p', subtitle || 'Учебный контур · только разрешённые записи', 'c9-help'));
      z.append(g);
      if (extra) z.append(extra);
      return [z, t];
    }
    function failure(e, retry) {
      clear();
      root.replaceChildren(msg(error(e), true));
      if (retry) root.append(btn('Повторить', retry));
    }
    function state() {
      const n = seq;
      return {api: o.api, role, options: o, navigate: o.navigate, open, download, list, active: () => active(n)};
    }
    async function download(d, f, segment = 'evidence') {
      if (!live() || !o.token || !idOK(f.id)) return;
      const n = seq;
      try {
        const r = await fetch(spec.base + '/' + d.id + '/' + segment + '/' + f.id, {headers: {Authorization: 'Bearer ' + o.token}, cache: 'no-store', credentials: 'same-origin'});
        if (!r.ok) throw Object.assign(Error('Вложение недоступно.'), {status: r.status});
        const bytes = await r.blob();
        if (!active(n)) return;
        const url = URL.createObjectURL(bytes), a = h('a');
        a.href = url;
        a.download = String(f.name || 'Вложение').split(/[\\/]/).at( -1);
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (e) {
        if (active(n)) {
          if ([401, 403, 404].includes(Number(e.status))) failure(e); else o.notify?.(error(e), true);
        }
      }
    }
    async function list(reset = false) {
      if (!guard()) return;
      clear();
      detail = null;
      if (reset) {
        listPage = 0;
        cursors = [''];
      }
      if (tableView) tableView.flow = {page: listPage, cursors: [...cursors], filters: {...filters}};
      const n = ++seq;
      root.replaceChildren(msg('Загрузка…'));
      try {
        const p = new URLSearchParams({limit: '25'});
        if (spec.cursor) {
          if (cursors[listPage]) p.set(spec.cursor, cursors[listPage]);
        } else p.set('offset', String(listPage * 25));
        for (const [k, v] of Object.entries(filters)) if (v) p.set(k, v);
        const d = await o.api(spec.base + '?' + p, 'GET');
        if (!active(n)) return;
        if (listPage > 0 && !d.items?.length) {
          listPage = spec.cursor ? listPage - 1: Math.max(0, Math.min(listPage - 1, Math.floor(((d.total ?? 0) - 1) / 25)));
          return list();
        }
        const [head, t] = header(spec.title);
        const allowed = d.can_create === true || d.capabilities?.create === true;
        if (allowed && spec.create && role !== 'uit') head.append(btn(spec.createTitle || 'Создать учебный черновик', () => edit(null, 'create', root, undefined, d), 'primary', 'create'));
        const f = h('form', null, 'c9-filters');
        for (const q of spec.filters || []) {
          const [k, label, options, type] = q;
          const [l, x] = field(k, label, options ? 'select': type || 'search', filters[k] || '', false, options ? [['', 'Все'], ...options]: null);
          f.append(l);
          if (options) x.addEventListener('change', () => {
            filters[k] = x.value;
            return list(true);
          });
        }
        if ((spec.filters || []).some(x => !x[2])) {
          const go = h('button', 'Найти', 'primary');
          go.type = 'submit';
          f.append(go);
        }
        f.addEventListener('submit', e => {
          e.preventDefault();
          for (const x of inputs(f)) filters[x.name] = x.value.trim();
          return list(true);
        });
        const items = (d.items || []).filter(x => idOK(x.id)), pager = h('div', null, 'c9-pager');
        pager.append(
          h('span', 'Доступно: ' + (typeof d.total === 'number' ? d.total: 'Нет данных')),
          btn('Назад', () => {
            if (listPage > 0) {
              listPage--;
              return list();
            }
          }),
          btn('Далее', () => {
            listPage++;
            return list();
          })
        );
        pager.children[1].disabled = listPage === 0;
        let next = d.next_cursor ?? d.next_after ?? d.cursor;
        if (spec.cursor && next) cursors[listPage + 1] = String(next);
        pager.children[2].disabled = spec.cursor ? !next: typeof d.total === 'number' ? listPage * 25 + items.length >= d.total: items.length < 25;
        root.replaceChildren(head, f);
        if (spec.listExtra) await spec.listExtra(state(), root, d, head);
        if (!active(n)) return;
        root.append(spec.listView ? spec.listView(items, x => open(x.id), d): table(items, spec.columns, spec.title, x => open(x.id), d.total, {view: tableView, selection: [listPage, filters]}), pager);
        o.onNavigate?.(undefined, '');
        t.focus();
      } catch (e) {
        if (active(n)) failure(e, () => list());
      }
    }
    async function open(id, preferred) {
      if (!idOK(id) || !guard()) return;
      clear();
      const n = ++seq;
      root.replaceChildren(msg('Загрузка записи…'));
      try {
        const d = await o.api(spec.base + '/' + id, 'GET');
        if (!active(n)) return;
        if (Number(d.id) !== Number(id)) throw Error('Некорректная запись');
        render(d, preferred);
      } catch (e) {
        if (active(n)) failure(e, () => open(id));
      }
    }
    function render(d, preferred) {
      clear();
      detail = d;
      const title = spec.detailTitle?.(d) || d.title || d.subject || spec.title + ' №' + d.id;
      o.onNavigate?.(d.id, title);
      const [head, t] = header(title, 'Учебный контур · версия ' + display(d.version), btn('К списку', () => list()));
      const bar = h('div', null, 'c9-actionbar'), tabs = h('div', null, 'c9-tabs'), body = h('div', null, 'c9-detail-body');
      tabs.setAttribute('role', 'tablist');
      tabs.setAttribute('aria-label', 'Разделы записи');
      body.setAttribute('role', 'tabpanel');
      body.id = 'flow-tabs-panel';
      const defs = spec.tabs(state(), d), names = defs.map(x => x[0]);
      let chosen = names.includes(preferred) ? preferred: names[0], slot = null;
      function show(name, force = false, focus = false) {
        if (!force && !guard()) return;
        clear();
        chosen = name;
        for (const x of tabs.children) {
          const yes = x.textContent === name;
          x.setAttribute('aria-selected', String(yes));
          x.tabIndex = yes ? 0: -1;
          if (yes) {
            body.setAttribute('aria-labelledby', x.id);
            if (focus) x.focus();
          }
        }
        const content = h('div', null, 'c9-tab-body');
        slot = h('div', null, 'c9-editor');
        body.replaceChildren(content, slot);
        defs.find(x => x[0] === name)?.[1](content);
      }
      for (const [k, s] of Object.entries(spec.actions || {})) if (cap(d, k) && (!spec.roleAction || spec.roleAction(role, k))) {
        bar.append(btn(s, () => {
          if (!guard()) return;
          clear();
          slot.replaceChildren();
          return edit(d, k, slot, chosen);
        }, 'secondary', k));
      }
      if (!bar.children.length) bar.append(h('span', 'Нет доступных действий на этом этапе', 'c9-help'));
      if (spec.extra) spec.extra(state(), d, bar);
      names.forEach((name, index) => {
        const b = btn(name, () => show(name), 'c9-tab');
        b.setAttribute('role', 'tab');
        b.id = 'flow-tab-' + index;
        b.setAttribute('aria-controls', body.id);
        b.addEventListener('keydown', e => {
          let i;
          if (e.key === 'ArrowRight') i = (index + 1) % names.length; else if (e.key === 'ArrowLeft') i = (index + names.length - 1) % names.length; else if (e.key === 'Home') i = 0; else if (e.key === 'End') i = names.length - 1; else return;
          e.preventDefault();
          show(names[i], false, true);
        });
        tabs.append(b);
      });
      root.replaceChildren(head, bar, tabs, body);
      show(chosen, true);
      t.focus();
    }
    async function edit(d, a, mount, preferred, listData) {
      if (!live() || d && !cap(d, a)) return;
      if (!d) {
        const [head] = header(spec.createTitle || 'Новая запись', 'Учебный черновик', btn('К списку', () => list()));
        root.replaceChildren(head);
        mount = h('div');
        root.append(mount);
      }
      const n = ++seq;
      clear();
      const ed = editor(mount, a, d ? spec.actions[a]: spec.createTitle || 'Новая запись');
      let build;
      try {
        build = await (d ? spec.action(state(), d, a, ed): spec.create(state(), ed, listData));
        if (!active(n)) return;
        const reason = ed.field('reason', 'Основание', 'textarea'), save = h('button', 'Сохранить действие', 'primary');
        save.type = 'submit';
        ed.f.append(save, btn('Отмена', () => {
          if (!guard()) return;
          clear();
          if (d) render(d, preferred); else list();
        }));
        watched = ed.f;
        baseline = inputs(ed.f).map(x => [x, value(x)]);
        o.registerDirty?.(guard);
        ed.f.addEventListener('submit', async e => {
          e.preventDefault();
          if (!active(n) || pending) return;
          pending = true;
          save.disabled = true;
          const status = h('div', null, 'c9-form-result');
          status.setAttribute('aria-live', 'polite');
          ed.f.append(status);
          try {
            const extra = await build();
            if (!active(n)) return;
            const custom = d && spec.actionPath?.(d, a, extra),
              body = d ? {action: a, version: d.version, reason: reason.value.trim(), ...extra}: {reason: reason.value.trim(), ...extra};
            if (custom?.omitAction) delete body.action;
            if (custom?.omitVersion) delete body.version;
            let x = await o.api(custom?.path || (d ? spec.base + '/' + d.id + '/action': spec.base), 'POST', body);
            if (!active(n)) return;
            if (custom?.target && idOK(x?.id)) {
              pending = false;
              clear();
              if (o.navigate) o.navigate(custom.target, x.id); else root.replaceChildren(msg('Учебная запись создана №' + x.id), btn('К списку', () => list()));
              return;
            }
            if (custom?.reload || !idOK(x?.id)) {
              const id = d?.id ?? x?.id;
              if (!idOK(id)) throw Error('Запись не получена');
              x = await o.api(spec.base + '/' + id, 'GET');
            }
            if (!active(n)) return;
            pending = false;
            clear();
            render(x, preferred);
            o.notify?.('Учебное действие сохранено');
          } catch (e) {
            if (active(n)) {
              pending = false;
              save.disabled = false;
              if ([401, 403, 404].includes(Number(e.status))) failure(e); else {
                status.replaceChildren(msg(error(e), true));
                if (Number(e.status) === 409 && d) status.append(btn('Обновить запись', () => open(d.id, preferred)));
              }
            }
          } finally {
            if (active(n)) pending = false;
          }
        });
      } catch (e) {
        if (active(n)) failure(e);
      }
    }
    if (spec.filters?.some(x => x[0] === 'state') && o.initialFilter && o.initialFilter !== 'all') filters.state = o.initialFilter;
    if (spec.initialFilters && !remembered) Object.assign(filters, spec.initialFilters(o));
    return idOK(o.initialId) ? open(Number(o.initialId)): list();
  }
  const proof = ed => {
    const f = ed.file('evidence', 'Учебное доказательство TXT/PDF', true);
    return async() => ({evidence: await C.filePayload(f.files?.[0], 256 * 1024, true)});
  };
  const literal = (ed, name, label, type = 'text', v = '', required = true) => {
    const x = ed.field(name, label, type, v, required);
    return () => x.value.trim();
  };
  const options = (ed, name, label, items, v = '') => {
    const x = ed.select(name, label, items, v);
    return () => x.value;
  };
  const pairs = (data, keys) => info(data || {}, keys);
  const cols = (...xs) => xs.map(([label, key, format]) => ({label, value: r => typeof key === 'function' ? key(r): r[key], format}));
  const recordTable = (data, defs, name) => table(Array.isArray(data) ? data: [], cols(...defs), name);
  const files = (s, d, rows, segment = 'evidence') => table(
    rows || [],
    [
      {label: 'Файл', value: x => x.name, render: x => btn(x.name || 'Файл', () => s.download(d, x, segment), 'linkbutton')},
      {label: 'SHA-256', value: x => x.sha256},
      {label: 'Назначение', value: x => x.purpose || x.kind},
      {label: 'Дата', value: x => x.stamp, format: date}
    ],
    'Доказательства'
  );
  const history = (p, rows) => p.append(section('История'), recordTable(
    rows,
    [
      ['Версия', 'version'],
      ['Событие', r => r.action || r.event || r.state],
      ['Дата', r => r.stamp || r.at || r.created_at, date],
      ['Участник', 'actor'],
      ['Основание', 'reason']
    ],
    'Журнал'
  ));
  window.FlowRecordUI = Object.freeze({flow, check, proof, literal, options, pairs, cols, recordTable, files, history});
})();
