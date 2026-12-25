/* Часть 13: обмен, мониторинг и детерминированные помощники. Внешнее выполнение и реальные решения не подключены. */
(function() {
  'use strict';
  const C = window.Control9UI,
    {h, btn, msg, section, table, info, date, display, int, editor} = C,
    mounts = new WeakMap(),
    EX = '/api/exchange13',
    BR = '/api/exchange13-bridge',
    AI = '/api/assistants13',
    MON = '/api/monitor13';
  const col = (label, value, format) => ({label, value: typeof value === 'function' ? value: r => r[value], format}),
    cols = (...a) => a.map(x => col(...x));
  const states = {
    valid: 'Проверено',
    partial: 'Частичный пакет',
    failed: 'Ошибка загрузки',
    conflict: 'Конфликт',
    quarantined: 'Карантин',
    stale: 'Устаревшее',
    unchanged: 'Без изменений',
    new_candidate: 'Новый кандидат',
    changed_candidate: 'Изменение-кандидат',
    pending_native: 'Ожидает профильной проверки',
    native_applied: 'Подтверждённое применение',
    observation_only: 'Только наблюдение',
    native_rejected: 'Отклонено',
    available: 'Настроен',
    unavailable: 'Не настроен',
    disabled: 'Отключён',
    queued: 'В очереди',
    draft: 'Проект',
    accepted_local: 'Принято к сведению',
    returned: 'Возвращено',
    rejected: 'Отклонено',
    success: 'Выполнено',
    retry_wait: 'Ожидает повтора'
  };
  const state = x => states[x] || display(x), bool = x => x === true || x === 1 ? 'Да': x === false || x === 0 ? 'Нет': 'Нет данных';
  const walk = n => [n, ...Array.from(n.children || []).flatMap(walk)],
    inputs = n => walk(n).filter(x => ['input', 'select', 'textarea'].includes(String(x.tagName).toLowerCase())),
    val = n => n.type === 'file' ? Array.from(n.files || []).map(f => [f.name, f.size, f.lastModified].join('|')).join(','): n.type === 'checkbox' ? String(!!n.checked): String(n.value ?? '');
  const scopeLabel = x => x === 0 ? 'Общий справочник': display(x);
  const safeObject = x => x && typeof x === 'object' && !Array.isArray(x) ? Object.entries(x).map(([field, value]) => ({field, value: typeof value === 'object' && value !== null ? JSON.stringify(value): value})): [];
  const keyOK = x => typeof x === 'string' && /^[a-z_]{1,60}$/.test(x), passportOK = x => typeof x === 'string' && /^AI-[a-z_]{1,60}$/.test(x);
  const e13 = (p, k, label, v = '', type = 'text', required = true) => {
    const a = p.field(k, label, type, v, required);
    return () => a.value.trim();
  };
  const select = (p, k, label, opts, v = '') => {
    const a = p.select(k, label, opts, v);
    return () => a.value;
  };
  const has = (d, k) => Array.isArray(d?.capabilities) ? d.capabilities.includes(k): d?.capabilities?.[k] === true;
  function localFile(file) {
    if (!file || !/^[-\w.а-яёА-ЯЁ ]{1,120}\.(json|csv)$/i.test(file.name) || file.name.includes('..') || file.size < 1 || file.size > 256 * 1024) throw Error('Выберите локальный JSON/CSV до 256 КБ.');
    return file.arrayBuffer().then(buf => {
      const bytes = new Uint8Array(buf);
      if (bytes.length < 1 || bytes.length > 256 * 1024) throw Error('Размер пакета');
      let raw = '';
      for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
      return {filename: file.name, format: file.name.split('.').at( -1).toLowerCase(), content_b64: btoa(raw)};
    });
  }
  const fields = (data, defs) => info(data || {}, defs),
    valueTable = (data, title) => table(safeObject(data), cols(['Поле', 'field'], ['Значение', 'value']), title);
  const counts = (d, title) => {
    const n = section(title);
    if (d === null || d === undefined) n.append(msg('Нет подтверждённых данных')); else n.append(valueTable(d, title));
    return n;
  };
  const localToday = () => new Date(Date.now() + 3 * 3600000).toISOString().slice(0, 10);
  function workspace(container, o) {
    const mount = {};
    mounts.set(container, mount);
    const root = h('section', null, 'p13-workspace flow-record c9-workspace registry-view');
    container.replaceChildren(root);
    let serial = 0, busy = false, watched = null, baseline = [], page = 0, cursors = [''], filter = {}, listKind = '', selected = null;
    const role = typeof o.role === 'object' ? o.role.id: o.role,
      live = () => mounts.get(container) === mount && root.isConnected !== false && container.isConnected !== false && (!o.isActive || o.isActive()),
      active = n => live() && serial === n;
    function dirty() {
      return !!(live() && (busy || watched && (inputs(watched).length !== baseline.length || inputs(watched).some((n, i) => baseline[i]?.[0] !== n || baseline[i]?.[1] !== val(n)))));
    }
    function clear() {
      watched = null;
      baseline = [];
      if (live()) o.registerDirty?.(null);
    }
    function guard() {
      return live() && !busy && (!dirty() || !!window.confirm?.('Есть несохранённый ввод. Уйти без сохранения?'));
    }
    guard.isDirty = dirty;
    function fail(e, retry) {
      clear();
      root.replaceChildren(msg(e?.message || 'Данные недоступны', true));
      if (retry) root.append(btn('Повторить', retry));
    }
    function head(title, subtitle = 'Учебный контур · только локальные записи', back = false) {
      const n = h('div', null, 'c9-heading'), g = h('div'), t = h('h2', title);
      t.tabIndex = -1;
      g.append(t, h('p', subtitle, 'c9-help'));
      n.append(g);
      if (back) n.append(btn('К списку', () => list(listKind, true)));
      root.replaceChildren(n);
      return n;
    }
    function actionBar(d) {
      const bar = h('div', null, 'c9-actionbar');
      root.append(bar);
      return bar;
    }
    function edit(a, title, path, build, after) {
      if (!guard()) return;
      clear();
      const n = ++serial, prior = Array.from(root.children).find(x => x.className === 'p13-editor');
      if (prior) prior.replaceChildren();
      const slot = prior || h('div', null, 'p13-editor');
      if (!prior) root.append(slot);
      const ed = editor(slot, a, title);
      let produce;
      try {
        produce = build(ed);
      } catch (e) {
        fail(e);
        return;
      }
      const save = h('button', 'Сохранить действие', 'primary');
      save.type = 'submit';
      ed.f.append(save, btn('Отмена', () => {
        if (guard()) {
          clear();
          slot.replaceChildren();
        }
      }));
      watched = ed.f;
      baseline = inputs(ed.f).map(x => [x, val(x)]);
      o.registerDirty?.(guard);
      ed.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (!active(n) || busy) return;
        busy = true;
        save.disabled = true;
        const status = h('div', null, 'c9-form-result');
        status.setAttribute('aria-live', 'polite');
        ed.f.append(status);
        try {
          const payload = await produce();
          if (!active(n)) return;
          const r = await o.api(path, 'POST', payload);
          if (!active(n)) return;
          busy = false;
          clear();
          after(r);
          o.notify?.('Учебное действие сохранено');
        } catch (e) {
          if (active(n)) {
            busy = false;
            save.disabled = false;
            if ([401, 403, 404].includes(Number(e.status))) fail(e); else status.replaceChildren(msg(e?.message || 'Действие не сохранено', true), ...Number(e.status) === 409 ? [btn('Обновить запись', () => selected?.())]: []);
          }
        } finally {
          if (active(n)) busy = false;
        }
      });
    }
    async function load(path, after) {
      if (!guard()) return;
      clear();
      const n = ++serial;
      root.replaceChildren(msg('Загрузка…'));
      try {
        const d = await o.api(path, 'GET');
        if (active(n)) after(d);
      } catch (e) {
        if (active(n)) fail(e, () => load(path, after));
      }
    }
    const kindSpec = {
      sources: {
        base: EX + '/sources',
        title: 'Паспорта источников',
        cursor: true,
        columns: cols(
          ['Источник', x => x.label || x.key],
          ['Область', x => scopeLabel(x.organization_id)],
          ['Версия', 'version'],
          ['Доступ', 'enabled', bool],
          ['Владелец', x => (x.owner_roles || []).join(', ')],
          ['Последний успешный', x => x.last_success?.observed_at, date]
        ),
        filters: [['source_key', 'Код источника']],
        open: openSource
      },
      runs: {
        base: EX + '/runs',
        title: 'Пакеты и запуски обмена',
        cursor: true,
        columns: cols(
          ['Пакет', x => '№' + x.id],
          ['Источник', 'source_key'],
          ['Область', x => scopeLabel(x.organization_id)],
          ['Слот МСК', 'slot', date],
          ['Наблюдение', 'observed_at', date],
          ['Состояние', 'state', state],
          ['Предыдущий успех', x => x.last_success?.observed_at, date]
        ),
        filters: [
          ['source_key', 'Источник'],
          ['organization_id', 'ID области'],
          ['state', 'Состояние', [['valid', 'Проверено'], ['partial', 'Частично'], ['failed', 'Ошибка']]]
        ],
        open: x => openRun(x.id)
      },
      passports: {
        base: AI + '/passports',
        title: '26 паспортов помощников',
        plain: true,
        columns: cols(['Помощник', x => x.name || x.id], ['Группа', 'group'], ['Владелец', 'owner'], ['Состояние', 'availability', state], ['Причина', x => x.unavailable_reason || null]),
        open: x => openPassport(x.id)
      },
      jobs: {
        base: AI + '/jobs',
        title: 'Задания помощников',
        cursor: true,
        columns: cols(['Задание', x => '№' + x.id], ['Помощник', 'passport_id'], ['Версия', 'version'], ['Состояние', 'state', state], ['Дата', 'created', date]),
        filters: [['passport', 'ID паспорта']],
        open: x => openJob(x.id)
      }
    };
    async function list(kind, reset = false) {
      if (!guard()) return;
      clear();
      if (reset || listKind !== kind) {
        page = 0;
        cursors = [''];
        filter = {};
      }
      listKind = kind;
      const spec = kindSpec[kind];
      if (!spec) return;
      const q = new URLSearchParams();
      if (!spec.plain) {
        q.set('limit', '25');
        if (spec.cursor && cursors[page]) q.set('cursor', cursors[page]);
        if (spec.offset) q.set('offset', String(page * 25));
        for (const [k, v] of Object.entries(filter)) if (v) q.set(k, v);
      }
      const path = spec.base + (q.toString() ? '?' + q.toString(): '');
      return load(path, d => {
        selected = () => list(kind);
        const hd = head(spec.title);
        o.onNavigate?.(undefined, '');
        if (kind === 'articles' || kind === 'issues') {
          hd.append(btn(kind === 'articles' ? 'Учебные выпуски': 'Учебные материалы', () => list(kind === 'articles' ? 'issues': 'articles', true)));
          if (d.can_create === true || d.capabilities?.create === true) hd.append(btn(kind === 'articles' ? 'Создать материал из наблюдения': 'Собрать учебный выпуск', () => kind === 'articles' ? createArticle(): createIssue(), 'primary', 'create'));
        }
        if (kind === 'passports') {
          hd.append(btn('Мои задания', () => list('jobs', true)));
          const g = d.global;
          root.append(fields(g, [['enabled', 'Общий режим', bool], ['version', 'Версия настройки']]));
          if (Array.isArray(d.items) && d.items.some(x => x.can_toggle === true) && g) {
            const bar = actionBar();
            bar.append(btn(g.enabled ? 'Отключить все сценарии': 'Включить настроенные сценарии', () => toggle('all', g.version, !g.enabled, () => list('passports')), 'secondary', 'toggle_all'));
          }
        }
        const f = h('form', null, 'c9-filters');
        for (const [k, label, options] of spec.filters || []) {
          const [l, x] = C.field(k, label, options ? 'select': 'search', filter[k] || '', false, options ? [['', 'Все'], ...options]: null);
          f.append(l);
          if (options) x.addEventListener('change', () => {
            for (const n of inputs(f)) filter[n.name] = n.value.trim();
            page = 0;
            cursors = [''];
            return list(kind);
          });
        }
        if ((spec.filters || []).length) {
          const b = h('button', 'Найти', 'primary');
          b.type = 'submit';
          f.append(b);
          f.addEventListener('submit', e => {
            e.preventDefault();
            for (const n of inputs(f)) filter[n.name] = n.value.trim();
            page = 0;
            cursors = [''];
            return list(kind);
          });
          root.append(f);
        }
        const items = d.items || [];
        root.append(table(items, spec.columns, spec.title, spec.open, d.total));
        if (spec.cursor || spec.offset) {
          const pager = h('div', null, 'c9-pager');
          pager.append(
            h('span', 'Доступно: ' + (typeof d.total === 'number' ? d.total: 'Нет данных')),
            btn('Назад', () => {
              if (page) {
                page--;
                return list(kind);
              }
            }),
            btn('Далее', () => {
              if (spec.cursor ? d.next_cursor: (page + 1) * 25 < d.total) {
                if (spec.cursor) cursors[page + 1] = d.next_cursor;
                page++;
                return list(kind);
              }
            })
          );
          pager.children[1].disabled = page === 0;
          pager.children[2].disabled = spec.cursor ? !d.next_cursor: (page + 1) * 25 >= d.total;
          root.append(pager);
        }
      });
    }
    async function openSource(row) {
      if (!keyOK(row.key) || !Number.isInteger(row.organization_id)) return;
      return load(EX + '/sources/' + row.key, d => {
        const r = {
          ...row,
          ...d,
          organization_id: row.organization_id,
          capabilities: row.capabilities,
          last_success: row.last_success
        };
        selected = () => openSource(row);
        o.onNavigate?.(undefined, r.label || r.key);
        head(r.label || r.key, 'Справочник источников · ссылка не подтверждает юридический статус и не означает разрешение на сбор данных', true);
        root.append(fields(r, [
          ['key', 'Код'],
          ['organization_id', 'Область', scopeLabel],
          ['version', 'Версия'],
          ['sha256', 'SHA-256'],
          ['official_url', 'Официальный адрес (справочно)'],
          ['entity_type', 'Тип данных'],
          ['enabled', 'Активен', bool],
          ['owner_roles', 'Владельцы'],
          ['fields', 'Разрешённые поля']
        ]));
        root.append(section('Последний успешный пакет'), fields(r.last_success, [['id', 'Запуск'], ['observed_at', 'Дата наблюдения', date], ['created_at', 'Зафиксировано', date]]));
        if (r.enabled && has(r, 'stage')) actionBar().append(btn(
          'Загрузить локальный пакет',
          () => edit(
            'stage',
            'Загрузка JSON/CSV',
            EX + '/sources/' + r.key + '/stage',
            ed => {
              const slot = e13(ed, 'slot', 'Логический день МСК', localToday(), 'date'),
                file = ed.field('package', 'Локальный учебный JSON/CSV до 256 КБ', 'file'),
                reason = e13(ed, 'reason', 'Основание', '', 'textarea');
              file.accept = '.json,.csv';
              return async() => ({
                passport_version: r.version,
                organization_id: r.organization_id,
                slot: slot(),
                ...await localFile(file.files?.[0]),
                reason: reason()
              });
            },
            showRun
          ),
          'primary',
          'stage'
        )); else root.append(msg('Загрузка для этого назначения недоступна.'));
      });
    }
    async function openRun(id) {
      return load(EX + '/runs/' + int(id), showRun);
    }
    function showRun(d) {
      listKind = 'runs';
      selected = () => openRun(d.id);
      o.onNavigate?.(['exchange13-runs', 'exchange13-quarantine', 'exchange13-reconciliations'].includes(o.section) ? d.id : undefined, 'Пакет №' + d.id);
      head('Пакет №' + d.id, 'Пакет получен ≠ сведения утверждены. Прошлый успешный пакет сохраняется при ошибках.', true);
      root.append(fields(d, [
        ['source_key', 'Источник'],
        ['organization_id', 'Область', scopeLabel],
        ['passport_version', 'Версия паспорта'],
        ['slot', 'Слот МСК', date],
        ['observed_at', 'Наблюдение', date],
        ['coverage', 'Охват'],
        ['state', 'Состояние', state],
        ['error_code', 'Код ошибки'],
        ['sha256', 'SHA-256'],
        ['run_fingerprint', 'Отпечаток'],
        ['duplicate_run', 'Повтор запуска', bool]
      ]));
      if (d.state === 'failed' || d.state === 'partial') root.append(msg('Пакет не является полным успешным обменом. Последняя успешная версия ниже.', true));
      root.append(
        section('Последний успешный пакет'),
        fields(d.last_success, [['id', 'Запуск'], ['observed_at', 'Наблюдение', date]]),
        counts(d.counts, 'Фактически зарегистрированные строки')
      );
      if (Array.isArray(d.observations)) {
        root.append(section('Наблюдения, конфликты и карантин'), table(
          d.observations,
          cols(
            ['Строка', x => '№' + x.line],
            ['ID', x => x.external_id || 'Не сохранён'],
            ['Тип', 'entity_type'],
            ['Состояние', 'state', state],
            ['Код', 'reason_code'],
            ['Предыдущая версия', 'previous_id']
          ),
          'Наблюдения',
          x => openObservation(x.id)
        ));
      } else root.append(msg('Содержательные наблюдения недоступны в технической проекции.'));
      actionBar().append(btn(
        'Сверка пакета',
        () => load(BR + '/runs/' + int(d.id) + '/reconcile', r => {
          selected = () => openRun(d.id);
          head('Сверка пакета №' + d.id, 'Только проверенные состояния связей и измеренные строки; частичный охват не означает отсутствие записей.', true);
          root.append(
            counts(r.observation_counts, 'Наблюдения'),
            counts(r.native_counts, 'Последние проверенные профильные состояния'),
            fields(r, [['coverage', 'Охват'], ['native_counts_as', 'Основание счёта']]),
            btn('К пакету', () => openRun(d.id))
          );
        }),
        'secondary',
        'reconcile'
      ));
    }
    async function openObservation(id) {
      return load(BR + '/observations/' + int(id), showObservation);
    }
    function showObservation(w) {
      const d = w.observation;
      if (!d || !C.idOK(d.id)) {
        fail(Error('Наблюдение недоступно'));
        return;
      }
      selected = () => openObservation(d.id);
      o.onNavigate?.(o.section === 'exchange13-observations' ? d.id : undefined, 'Наблюдение №' + d.id);
      head('Наблюдение №' + d.id, 'Наблюдение или кандидат на изменение · не утверждённые сведения', true);
      root.append(fields(d, [
        ['run_id', 'Пакет'],
        ['source_key', 'Источник'],
        ['external_id', 'Устойчивый внешний ID'],
        ['organization_id', 'Область', scopeLabel],
        ['version', 'Версия'],
        ['sha256', 'SHA-256'],
        ['state', 'Состояние', state],
        ['reason_code', 'Основание'],
        ['observed_at', 'Дата', date],
        ['previous_id', 'Предыдущее наблюдение']
      ]));
      if (d.payload) root.append(valueTable(d.payload, 'Наблюдаемые значения'));
      if (C.idOK(d.previous_id)) {
        root.append(btn('Предыдущее наблюдение', () => openObservation(d.previous_id)), btn('Сравнить наблюдаемые версии', () => load(EX + '/observations/' + int(d.previous_id), p => {
          selected = () => openObservation(d.id);
          head('Сравнение наблюдений №' + p.id + ' и №' + d.id, 'Сравнение фактических полей источника, не каноническое изменение', true);
          if (p.source_key !== d.source_key || p.organization_id !== d.organization_id || p.external_id !== d.external_id) {
            root.append(msg('Предыдущая версия не относится к той же записи.', true));
            return;
          }
          const before = p.payload || {}, after = d.payload || {}, keys = [...new Set([...Object.keys(before), ...Object.keys(after)])];
          root.append(table(
            keys.map(k => ({
              field: k,
              before: Object.hasOwn(before, k) ? display(before[k]): 'Не представлено',
              after: Object.hasOwn(after, k) ? display(after[k]): 'Не представлено'
            })),
            cols(['Поле', 'field'], ['Предыдущее', 'before'], ['Текущее', 'after']),
            'Сравнение версий'
          ), btn('К наблюдению', () => openObservation(d.id)));
        })));
      }
      root.append(btn('К пакету', () => openRun(d.run_id)));
      const bar = actionBar();
      if (has(w, 'stage')) bar.append(btn(
        'Подготовить профильную сверку',
        () => edit(
          'stage_native',
          'Создать профильную предварительную сверку',
          BR + '/observations/' + d.id + '/stage',
          ed => {
            const r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, sha256: d.sha256, reason: r()});
          },
          showLink
        ),
        'primary',
        'stage_native'
      ));
      if (w.link) bar.append(btn('Связанная профильная сверка', () => showLink(w.link), 'secondary'));
    }
    async function openLink(id) {
      return load(BR + '/links/' + int(id), showLink);
    }
    function showLink(d) {
      selected = () => openLink(d.id);
      o.onNavigate?.(undefined, 'Связь профильной сверки №' + d.id);
      head('Связь профильной сверки №' + d.id, 'Ожидание профильного подтверждения не означает применение; проверка и решение остаются в профильном процессе.', true);
      root.append(fields(d, [
        ['observation_id', 'Наблюдение'],
        ['source_key', 'Источник'],
        ['observation_sha256', 'SHA-256 наблюдения'],
        ['state', 'Состояние связи', state],
        ['native_state', 'Профильное состояние', state],
        ['native_batch_id', 'Пакет предварительной сверки'],
        ['native_row_id', 'Строка'],
        ['native_record_id', 'Профильная карточка'],
        ['native_request_id', 'Запрос изменения'],
        ['native_record_version', 'Версия'],
        ['actual_verified', 'Применение проверено', bool],
        ['applied_version', 'Применённая версия'],
        ['checked_at', 'Последняя сверка', date]
      ]));
      const bar = actionBar();
      if (C.idOK(d.native_batch_id)) bar.append(btn('Открыть профильную сверку Part8', () => o.navigate?.('import8', d.native_batch_id), 'secondary'));
      if (C.idOK(d.observation_id)) bar.append(btn('К наблюдению', () => openObservation(d.observation_id)));
      if (has(d, 'refresh')) bar.append(btn(
        'Сверить фактическое состояние',
        () => edit(
          'refresh',
          'Проверка профильного состояния',
          BR + '/links/' + d.id + '/refresh',
          ed => {
            const r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, reason: r()});
          },
          showLink
        ),
        'secondary',
        'refresh'
      ));
    }
    async function openPassport(id) {
      if (!passportOK(id)) return;
      return load(AI + '/passports/' + id, showPassport);
    }
    function toggle(id, version, enabled, after) {
      edit(
        id === 'all' ? 'toggle_all': 'toggle',
        'Изменение режима помощника',
        AI + '/settings',
        ed => {
          const r = e13(ed, 'reason', 'Основание', '', 'textarea');
          ed.grid.append(h('p', enabled ? 'Включить только настроенный сценарий.': 'Отключение помощника не блокирует профильный процесс.', 'c9-help'));
          return () => ({version, passport_id: id, enabled, reason: r()});
        },
        after
      );
    }
    function showPassport(d) {
      selected = () => openPassport(d.id);
      o.onNavigate?.(undefined, d.name || d.id);
      head(d.name || d.id, 'Детерминированное локальное правило, не внешняя модель и не юридическое заключение.', true);
      root.append(fields(d, [
        ['id', 'Паспорт'],
        ['group', 'Группа'],
        ['owner', 'Владелец'],
        ['function', 'Назначение'],
        ['frequency', 'Режим'],
        ['sources', 'Разрешённые источники'],
        ['source_module', 'Модуль'],
        ['review_mode', 'Проверка'],
        ['limits', 'Ограничения'],
        ['version', 'Версия паспорта'],
        ['rule_version', 'Версия правил'],
        ['availability', 'Состояние', state],
        ['unavailable_reason', 'Причина недоступности'],
        ['global_enabled', 'Общий режим', bool]
      ]));
      const bar = actionBar();
      if (d.can_enqueue === true && d.availability === 'available') bar.append(btn(
        'Создать задание',
        () => edit(
          'enqueue',
          'Новый учебный проект',
          AI + '/jobs',
          ed => {
            const id = e13(ed, 'source_id', 'ID разрешённой карточки источника', '', 'number'),
              notes = ['uit', 'ai', 'security'].includes(role) ? null: e13(ed, 'notes', 'Примечание (не инструкция)', '', 'textarea', false);
            return () => ({passport_id: d.id, source_id: int(id()), ...notes && notes() && {notes: notes()}});
          },
          showJob
        ),
        'primary',
        'enqueue'
      ));
      if (d.can_toggle === true) bar.append(btn(d.enabled ? 'Отключить помощника': 'Включить настроенный помощник', () => toggle(d.id, d.version_setting, !d.enabled, () => openPassport(d.id)), 'secondary', 'toggle'));
      bar.append(btn('К заданиям', () => list('jobs', true)));
    }
    async function openJob(id) {
      return load(AI + '/jobs/' + int(id), showJob);
    }
    function showJob(d) {
      listKind = 'jobs';
      selected = () => openJob(d.id);
      o.onNavigate?.(o.section === 'assistants13-jobs' ? d.id : undefined, 'Задание №' + d.id);
      head('Задание №' + d.id, 'Учебный проект по проверяемому правилу, не санкция, платёж, подпись или профильное решение.', true);
      root.append(fields(d, [
        ['passport_id', 'Паспорт'],
        ['passport_version', 'Версия паспорта'],
        ['rule_version', 'Версия правил'],
        ['version', 'Версия'],
        ['state', 'Состояние', state],
        ['source_current', 'Источник актуален', bool],
        ['created', 'Создано', date],
        ['updated', 'Изменено', date]
      ]));
      if (!d.technical_only && d.source_ref) {
        root.append(section('Точное основание'), fields(d.source_ref, [['module', 'Модуль'], ['id', 'ID'], ['version', 'Версия'], ['hash', 'SHA-256'], ['observed_at', 'Дата', date]]));
        const link = d.source_ref.module === 'governance12' ? btn('Открыть разрешённую карточку источника', () => o.navigate?.('governance12-meetings', d.source_ref.id), 'secondary'): d.source_ref.module === 'finance11_reconcile' ? btn('Открыть разрешённую карточку сверки', () => o.navigate?.('finance11-reconciliations', d.source_ref.id), 'secondary'): nativeLink(d.source_ref.module, d.source_ref.id);
        if (link) root.append(link);
        if (d.draft) root.append(section('Проверяемый проект', d.draft.notice), table(
          d.draft.items || [],
          cols(
            ['Проверка', x => x.key || x.item || x.field],
            ['Состояние', 'state'],
            ['Фактическое значение', x => typeof (x.detail ?? x.value) === 'object' ? JSON.stringify(x.detail ?? x.value): x.detail ?? x.value]
          ),
          'Проект'
        ));
        if (d.notes) root.append(fields(d, [['notes', 'Учебное примечание']]));
        if (Array.isArray(d.history)) root.append(section('История'), table(d.history, cols(['Версия', 'version'], ['Событие', 'action'], ['Состояние', 'state', state], ['Дата', 'stamp', date], ['Основание', 'reason']), 'История'));
      } else if (d.technical_only) root.append(msg('Техническая проекция задания без бизнес-источника и содержания.')); else if (d.source_current === false) root.append(msg('Источник изменился. Устаревший результат не доступен.', true));
      const bar = actionBar();
      for (const [a, label] of Object.entries({
        run: 'Выполнить локальное правило',
        accept: 'Принять проект к сведению',
        return: 'Вернуть проект',
        reject: 'Отклонить проект'
      })) if (has(d, a)) bar.append(btn(
        label,
        () => edit(
          a,
          label,
          AI + '/jobs/' + d.id + '/action',
          ed => {
            const r = a === 'run' ? null: e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, action: a, ...r && {reason: r()}});
          },
          showJob
        ),
        'secondary',
        a
      ));
    }
    const directionNames = {
      bulletin: 'Вестник',
      contracts: 'Договорные обязательства',
      control: 'КК/ДК',
      governance: 'Решения и поручения',
      management: 'Управленческий отчёт',
      monthly: 'Управленческий отчёт'
    },
      directions = Object.entries(directionNames).filter(([k]) => k !== 'monthly');
    const nativeSections = {
      exchange13: 'exchange13-runs',
      portfolio8: 'portfolio8-contracts',
      contracts: 'portfolio8-contracts',
      risks8: 'risks8',
      control9: 'control9-inspections',
      discipline10: 'discipline10-cases',
      governance12: 'governance12-execution',
      tasks6: 'tasks6',
      membership7: 'membership7',
      selfcontrol7: 'selfcontrol7',
      legal10: 'legal10-cases'
    };
    const nativeLink = (module, id) => nativeSections[module] && C.idOK(id) ? btn('Открыть разрешённую карточку источника', () => o.navigate?.(nativeSections[module], id), 'secondary'): null;
    kindSpec.monitor_runs = {
      base: MON + '/runs',
      title: 'Журнал запусков мониторинга',
      offset: true,
      columns: cols(
        ['Запуск', x => '№' + x.id],
        ['Направление', x => directionNames[x.direction] || x.direction],
        ['Слот МСК', 'slot_msk'],
        ['Состояние', 'state', state],
        ['Попытка', 'attempt'],
        ['Охват', 'coverage']
      ),
      filters: [['direction', 'Направление', directions], ['state', 'Состояние', [['success', 'Выполнено'], ['failed', 'Ошибка'], ['retry_wait', 'Ожидает повтора'], ['running', 'В работе']]]],
      open: x => openMonitorRun(x.id)
    };
    kindSpec.monitor_findings = {
      base: MON + '/findings',
      title: 'Наблюдения мониторинга',
      offset: true,
      columns: cols(
        ['Наблюдение', x => '№' + x.id],
        ['Направление', x => directionNames[x.direction] || x.direction],
        ['Сигнал', 'issue'],
        ['Состояние', 'state', state],
        ['Источник', 'module'],
        ['ID', 'entity_id'],
        ['Последнее наблюдение', 'last_observed', date]
      ),
      filters: [['direction', 'Направление', directions], ['state', 'Состояние', [['open', 'Открыто'], ['acknowledged', 'Принято к сведению'], ['in_review', 'На проверке'], ['resolved', 'Закрыто']]]],
      open: x => openFinding(x.id)
    };
    async function openMonitorRun(id) {
      return load(MON + '/runs/' + int(id), showMonitorRun);
    }
    function showMonitorRun(d) {
      listKind = 'monitor_runs';
      selected = () => openMonitorRun(d.id);
      o.onNavigate?.(o.section === 'monitor13-runs' ? d.id : undefined, 'Запуск мониторинга №' + d.id);
      head('Запуск мониторинга №' + d.id, 'Наблюдение на сохранённый слот не заменяет профильный контроль.', true);
      root.append(fields(d, [
        ['direction', 'Направление', x => directionNames[x] || x],
        ['slot_msk', 'Слот МСК'],
        ['scheduled_at', 'По расписанию', date],
        ['started', 'Начало', date],
        ['finished', 'Окончание', date],
        ['version', 'Версия'],
        ['state', 'Состояние', state],
        ['attempt', 'Попытка'],
        ['error_code', 'Код ошибки'],
        ['next_retry', 'Повтор после', date],
        ['coverage', 'Охват'],
        ['input_sha256', 'SHA-256']
      ]), counts(d.counts, 'Наблюдаемые счётчики'));
      if (Array.isArray(d.history)) root.append(section('История попыток'), table(
        d.history,
        cols(['Попытка', 'attempt'], ['Начало', 'started', date], ['Окончание', 'finished', date], ['Состояние', 'state', state], ['Ошибка', 'error_code'], ['Причина', 'reason']),
        'Попытки'
      ));
      if (has(d, 'retry')) actionBar().append(btn(
        'Повторить запуск',
        () => edit(
          'retry',
          'Причина ручного повтора',
          MON + '/runs/' + d.id + '/retry',
          ed => {
            const r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, reason: r()});
          },
          showMonitorRun
        ),
        'secondary',
        'retry'
      ));
    }
    async function openFinding(id) {
      return load(MON + '/findings/' + int(id), showFinding);
    }
    function showFinding(d) {
      listKind = 'monitor_findings';
      selected = () => openFinding(d.id);
      o.onNavigate?.(o.section === 'monitor13-findings' ? d.id : undefined, 'Наблюдение мониторинга №' + d.id);
      head('Наблюдение мониторинга №' + d.id, 'Сигнал не является нарушением и не меняет профильные данные.', true);
      root.append(fields(d, [
        ['direction', 'Направление', x => directionNames[x] || x],
        ['issue', 'Наблюдаемый признак'],
        ['state', 'Состояние', state],
        ['version', 'Версия'],
        ['module', 'Источник'],
        ['entity_id', 'Карточка'],
        ['source_version', 'Версия источника'],
        ['source_sha256', 'SHA-256'],
        ['first_observed', 'Первое наблюдение', date],
        ['last_observed', 'Последнее наблюдение', date]
      ]));
      if (d.fact) root.append(fields(d.fact, [['issue', 'Признак'], ['state', 'Фактическое состояние'], ['due', 'Срок', date], ['sha256', 'SHA-256']]), valueTable(d.fact.extra, 'Разрешённые параметры наблюдения'));
      const source = nativeLink(d.module, d.entity_id);
      if (source) root.append(source);
      if (Array.isArray(d.history)) root.append(section('История'), table(d.history, cols(['Версия', 'version'], ['Действие', 'action'], ['Дата', 'stamp', date], ['Основание', 'reason'], ['Источник', 'source_sha256']), 'История'));
      const bar = actionBar();
      for (const [a, label] of Object.entries({acknowledge: 'Принять к сведению', review: 'Начать проверку', resolve: 'Подтвердить разрешение'})) if (has(d, a) && (a !== 'review' || d.state === 'acknowledged')) bar.append(btn(
        label,
        () => edit(
          a,
          label,
          MON + '/findings/' + d.id + '/action',
          ed => {
            const r = e13(ed, 'reason', 'Основание', '', 'textarea'),
              proof = a === 'resolve' ? e13(ed, 'evidence', 'SHA-256 актуального подтверждённого факта закрытия'): null;
            return () => ({version: d.version, action: a, reason: r(), ...proof && {evidence: proof()}});
          },
          showFinding
        ),
        'secondary',
        a
      ));
    }
    function showMonitorJob(d) {
      selected = () => monitor('monitor13-overview');
      o.onNavigate?.(undefined, d.title || directionNames[d.direction] || d.direction);
      head(d.title || directionNames[d.direction] || d.direction, 'Учебный планировщик действует только при активном локальном сервере.');
      root.append(
        fields(d, [
          ['direction', 'Направление'],
          ['hour', 'Час МСК'],
          ['minute', 'Минута'],
          ['next_slot_msk', 'Следующий слот'],
          ['version', 'Версия расписания'],
          ['calendar', 'Календарь']
        ]),
        section('Последний успешный запуск'),
        fields(d.last_success, [['id', 'Запуск'], ['finished', 'Окончание', date], ['coverage', 'Охват']]),
        counts(d.last_success?.counts, 'Подтверждённые счётчики'),
        section('Последняя ошибка'),
        fields(d.last_error, [['id', 'Запуск'], ['error_code', 'Ошибка'], ['attempt', 'Попытка'], ['state', 'Состояние', state]])
      );
      if (C.idOK(d.last_success?.id)) root.append(btn('Открыть успешный запуск', () => openMonitorRun(d.last_success.id)));
      const bar = actionBar();
      if (has(d, 'run')) bar.append(btn(
        'Запустить сейчас',
        () => edit(
          'run',
          'Локальный ручной запуск',
          MON + '/jobs/' + d.id + '/run',
          ed => {
            const r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, reason: r()});
          },
          showMonitorRun
        ),
        'primary',
        'run'
      ));
      if (has(d, 'schedule')) bar.append(btn(
        'Изменить расписание',
        () => edit(
          'schedule',
          'Расписание МСК',
          MON + '/jobs/' + d.id + '/schedule',
          ed => {
            const h = e13(ed, 'hour', 'Час МСК', String(d.hour), 'number'),
              m = e13(ed, 'minute', 'Минута', String(d.minute), 'number'),
              r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => ({version: d.version, hour: C.num(h()), minute: C.num(m()), reason: r()});
          },
          showMonitorJob
        ),
        'secondary',
        'schedule'
      ));
      bar.append(btn('К направлениям', () => monitor('monitor13-overview')));
    }
    function graph(points) {
      const n = h('div', null, 'p13-graph'), known = points.filter(x => typeof x.value === 'number' && Number.isFinite(x.value));
      if (!known.length) {
        n.append(msg('Недостаточно данных за период.'));
        return n;
      }
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 640 220');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', 'Фактические значения по сохранённым запускам; таблица ниже');
      const top = Math.max(1, ...known.map(x => x.value)), step = 600 / Math.max(1, points.length - 1);
      let seg = [];
      function flush() {
        if (!seg.length) return;
        const tag = document.createElementNS('http://www.w3.org/2000/svg', seg.length === 1 ? 'circle': 'polyline');
        if (seg.length === 1) {
          tag.setAttribute('cx', seg[0][0]);
          tag.setAttribute('cy', seg[0][1]);
          tag.setAttribute('r', '3');
          tag.setAttribute('fill', 'currentColor');
        } else {
          tag.setAttribute('points', seg.map(x => x.join(',')).join(' '));
          tag.setAttribute('fill', 'none');
          tag.setAttribute('stroke', 'currentColor');
          tag.setAttribute('stroke-width', '2');
        }
        svg.append(tag);
        seg = [];
      }
      points.forEach((p, i) => {
        if (typeof p.value !== 'number' || !Number.isFinite(p.value)) {
          flush();
          return;
        }
        seg.push([20 + step * i, 200 - p.value / top * 180]);
      });
      flush();
      n.append(svg);
      return n;
    }
    const BUL = '/api/bulletin13';
    kindSpec.articles = {
      base: BUL + '/articles',
      title: 'Материалы внутреннего вестника',
      cursor: true,
      columns: cols(['Материал', x => x.title || '№' + x.id], ['Источник', 'source_key'], ['Редакция', 'article_revision'], ['Дата наблюдения', 'observed_at', date], ['Состояние', 'state', state]),
      filters: [['source_key', 'Источник'], [
        'state',
        'Состояние',
        [
          ['draft', 'Черновик'],
          ['subject_reviewed', 'Предметно проверен'],
          ['approved_internal', 'Учебно утверждён'],
          ['returned', 'Возвращён'],
          ['withdrawn', 'Отозван']
        ]
      ]],
      open: x => openArticle(x.id)
    };
    kindSpec.issues = {
      base: BUL + '/issues',
      title: 'Учебные выпуски внутреннего вестника',
      cursor: true,
      columns: cols(['Выпуск', x => '№' + x.id], ['Дата', 'issue_date', date], ['Материалы', 'article_count'], ['Состояние', 'state', state]),
      filters: [['state', 'Состояние', [['draft', 'Черновик'], ['approved_internal', 'Учебно утверждён'], ['returned', 'Возвращён']]]],
      open: x => openIssue(x.id)
    };
    function createArticle() {
      edit(
        'create',
        'Материал только из разрешённого наблюдения',
        BUL + '/articles',
        ed => {
          const id = e13(ed, 'observation_id', 'ID учебного новостного наблюдения', '', 'number'),
            r = e13(ed, 'reason', 'Основание', '', 'textarea');
          return async() => {
            const n = int(id()), d = await o.api(EX + '/observations/' + n, 'GET');
            if (Number(d.id) !== n || d.entity_type !== 'news' || d.organization_id !== 0 || !C.idOK(d.version) || !d.sha256) throw Error('Разрешённое новостное наблюдение не найдено');
            return {observation_id: n, observation_version: d.version, source_sha256: d.sha256, reason: r()};
          };
        },
        showArticle
      );
    }
    async function createIssue() {
      if (!guard()) return;
      const n = ++serial;
      try {
        const items = await C.loadChoices(o.api,BUL + '/articles?state=approved_internal',{active:()=>active(n)});
        if (!active(n)) return;
        const rows = items.filter(x => !x.superseded && C.idOK(x.id) && C.idOK(x.version) && x.sha256 && x.state === 'approved_internal');
        edit(
          'create',
          'Выпуск из точных утверждённых редакций',
          BUL + '/issues',
          ed => {
            const day = e13(ed, 'issue_date', 'Дата учебного выпуска', localToday(), 'date'),
              ids = ed.checks('article_ids', 'Утверждённые доступные редакции', rows.map(x => [x.id, (x.title || '№' + x.id) + ' · версия ' + x.version])),
              r = e13(ed, 'reason', 'Основание', '', 'textarea');
            return () => {
              const chosen = ids();
              if (!chosen.length) throw Error('Выберите проверенные материалы');
              return {
                issue_date: day(),
                article_ids: chosen.map(id => {
                  const a = rows.find(x => x.id === id);
                  return {id: a.id, version: a.version, sha256: a.sha256};
                }),
                reason: r()
              };
            };
          },
          showIssue
        );
      } catch (e) {
        if (active(n)) fail(e);
      }
    }
    function articleAction(d, a, label, after, which) {
      edit(a, label, BUL + '/' + which + '/' + d.id + '/action', ed => {
        const r = e13(ed, 'reason', 'Основание', '', 'textarea');
        return () => ({version: d.version, action: a, reason: r()});
      }, after);
    }
    async function openArticle(id) {
      return load(BUL + '/articles/' + int(id), showArticle);
    }
    function showArticle(d) {
      listKind = 'articles';
      selected = () => openArticle(d.id);
      o.onNavigate?.(o.section === 'bulletin13-articles' ? d.id : undefined, d.title || 'Материал №' + d.id);
      head(d.title || 'Материал №' + d.id, 'Только внутренний учебный вестник: не публикация, не отправка, не юридическое утверждение.', true);
      root.append(fields(d, [
        ['source_key', 'Источник'],
        ['article_revision', 'Редакция'],
        ['supersedes_id', 'Предыдущая редакция'],
        ['observation_id', 'Наблюдение'],
        ['observation_version', 'Версия наблюдения'],
        ['source_sha256', 'SHA-256 источника'],
        ['publication_date', 'Дата материала', date],
        ['category', 'Вид'],
        ['source_url', 'Официальная ссылка (справочно)'],
        ['summary', 'Учебная справка'],
        ['superseded', 'Новая версия источника доступна', bool],
        ['state', 'Состояние', state],
        ['version', 'Версия'],
        ['sha256', 'SHA-256']
      ]));
      if (Array.isArray(d.history)) root.append(section('История'), table(d.history, cols(['Версия', 'version'], ['Действие', 'action'], ['Состояние', 'state', state], ['Дата', 'stamp', date], ['Основание', 'reason']), 'История'));
      const bar = actionBar();
      if (C.idOK(d.observation_id)) bar.append(btn('К исходному наблюдению', () => openObservation(d.observation_id)));
      for (const [a, label] of Object.entries({
        subject_accept: 'Предметно проверить',
        return: 'Вернуть материал',
        editor_approve: 'Подтвердить учебную редакцию',
        withdraw: 'Отозвать черновик'
      })) if (has(d, a)) bar.append(btn(label, () => articleAction(d, a, label, showArticle, 'articles'), 'secondary', a));
    }
    async function openIssue(id) {
      return load(BUL + '/issues/' + int(id), showIssue);
    }
    function showIssue(d) {
      listKind = 'issues';
      selected = () => openIssue(d.id);
      o.onNavigate?.(o.section === 'bulletin13-issues' ? d.id : undefined, 'Учебный выпуск №' + d.id);
      head('Учебный выпуск №' + d.id, 'Внутренний выпуск. Публичный сайт и отправка не подключены.', true);
      root.append(fields(d, [['issue_date', 'Дата', date], ['article_count', 'Число материалов'], ['state', 'Состояние', state], ['version', 'Версия'], ['sha256', 'SHA-256']]));
      if (Array.isArray(d.articles)) root.append(table(d.articles, kindSpec.articles.columns, 'Точные редакции', x => openArticle(x.id)));
      if (Array.isArray(d.history)) root.append(section('История'), table(d.history, cols(['Версия', 'version'], ['Действие', 'action'], ['Дата', 'stamp', date], ['Основание', 'reason']), 'История'));
      const bar = actionBar();
      for (const [a, label] of Object.entries({approve: 'Утвердить учебный выпуск', return: 'Вернуть выпуск'})) if (has(d, a)) bar.append(btn(label, () => articleAction(d, a, label, showIssue, 'issues'), 'secondary', a));
    }
    function start() {
      const k = o.section || 'exchange13-sources';
      if (k === 'exchange13-sources') return list('sources', true);
      if (['exchange13-runs', 'exchange13-observations', 'exchange13-quarantine', 'exchange13-reconciliations'].includes(k)) {
        listKind = 'runs';
        if (C.idOK(o.initialId)) return k === 'exchange13-observations' ? openObservation(o.initialId): openRun(o.initialId);
        return list('runs', true);
      }
      if (k === 'assistants13-jobs') {
        listKind = 'jobs';
        return C.idOK(o.initialId) ? openJob(o.initialId): list('jobs', true);
      }
      if (k === 'assistants13-passports') return list('passports', true);
      if (k === 'bulletin13-articles' || k === 'bulletin13-issues') {
        listKind = k === 'bulletin13-articles' ? 'articles': 'issues';
        return C.idOK(o.initialId) ? (listKind === 'articles' ? openArticle(o.initialId): openIssue(o.initialId)): list(listKind, true);
      }
      if (k === 'monitor13-runs') {
        listKind = 'monitor_runs';
        return C.idOK(o.initialId) ? openMonitorRun(o.initialId): list('monitor_runs', true);
      }
      if (k === 'monitor13-findings') {
        listKind = 'monitor_findings';
        return C.idOK(o.initialId) ? openFinding(o.initialId): list('monitor_findings', true);
      }
      return monitor(k);
    }
    async function monitor(k, period = 7) {
      if (!guard()) return;
      clear();
      const n = ++serial;
      root.replaceChildren(msg('Загрузка…'));
      try {
        const d = await o.api(MON + '/jobs', 'GET');
        if (!active(n)) return;
        selected = () => monitor(k, period);
        o.onNavigate?.(undefined, '');
        head('Пять направлений мониторинга', 'Локальный worker, МСК. Недоступные направления не подменяются фиктивными показателями.');
        root.append(table(
          d.items || [],
          cols(
            ['Направление', x => x.title || directionNames[x.direction]],
            ['Расписание МСК', x => String(x.hour).padStart(2, '0') + ':' + String(x.minute).padStart(2, '0')],
            ['Следующий слот', 'next_slot_msk'],
            ['Последний успех', x => x.last_success?.finished, date],
            ['Последняя ошибка', x => x.last_error?.error_code]
          ),
          'Разрешённые направления',
          showMonitorJob
        ));
        const bar = actionBar();
        bar.append(btn('Журнал запусков', () => list('monitor_runs', true)), btn('Наблюдения', () => list('monitor_findings', true)));
        const controls = actionBar();
        for (const days of [7, 30, 90]) {
          const b = btn(days + ' дней', () => monitor(k, days));
          b.setAttribute('data-period', String(days));
          b.setAttribute('aria-pressed', String(days === period));
          controls.append(b);
        }
        const chart = h('div');
        root.append(chart);
        const history = await o.api(MON + '/history?period=' + period, 'GET');
        if (!active(n)) return;
        const points = (history.series || []).map(x => ({date: x.date, value: x.successful, failed: x.failed, other: x.pending}));
        chart.append(
          section('Фактические успешные запуски', history.basis || 'Дни без записей: нет данных, не ноль.'),
          fields(history, [['as_of', 'Дата расчёта', date], ['coverage', 'Охват']]),
          graph(points),
          table(points, cols(['Дата', 'date'], ['Успешные запуски', 'value'], ['Ошибка', 'failed'], ['Ожидающие', 'other']), 'Фактические сохранённые запуски')
        );
      } catch (e) {
        if (active(n)) fail(e, () => monitor(k, period));
      }
    }
    return start();
  }
  window.Part13UI = Object.freeze({render: workspace});
})();
