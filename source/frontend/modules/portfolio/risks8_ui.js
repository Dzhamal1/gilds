/* Часть 8: сигналы и дела риска. Учебная оценка не является установленным нарушением или санкцией. */
(function() {
  'use strict';
  const BASE = '/api/risks8',
    h = (tag, text, cls) => {
      const n = document.createElement(tag);
      if (text != null) n.textContent = String(text);
      if (cls) n.className = cls;
      return n;
    },
    add = (p, ...xs) => {
      p.append(...xs);
      return p;
    },
    own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k),
    idOK = v => Number.isSafeInteger(v) && v > 0;
  const btn = (text, action, cls = 'secondary') => {
    const b = h('button', text, cls);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  },
    heading = text => {
      const n = h('h2', text);
      n.tabIndex = -1;
      return n;
    },
    msg = (text, error = false) => {
      const n = h('p', text, 'risk-message' + (error ? ' error': ''));
      n.setAttribute('role', error ? 'alert': 'status');
      return n;
    };
  const labels = {
    id: 'Номер',
    contract_id: 'Договор №',
    organization: 'Организация №',
    rule_key: 'Ключ правила',
    rule_id: 'Правило №',
    rule_version: 'Версия правила',
    contract_version: 'Версия договора',
    classification: 'Классификация факта',
    state: 'Состояние',
    version: 'Версия',
    priority: 'Приоритет оценки',
    outcome: 'Результат оценки',
    function: 'Назначенная функция',
    previous_id: 'Предыдущее дело №',
    created: 'Создано',
    updated: 'Обновлено',
    summary: 'Экспертная оценка',
    assessor: 'Оценил',
    verifier: 'Сверил',
    approver: 'Подтвердил',
    source: 'Источник',
    external_id: 'Внешний ID',
    reference: 'Реквизит источника',
    description: 'Описание доказательства',
    actor: 'Автор',
    stamp: 'Дата',
    reason: 'Основание',
    action: 'Действие',
    details: 'Детали',
    changes: 'Изменения',
    old: 'Было',
    new: 'Стало',
    evidence_id: 'Доказательство №',
    handoff_id: 'Пакет №',
    customer: 'Заказчик',
    name: 'Файл',
    mime: 'Тип файла',
    sha256: 'Контрольная сумма SHA-256',
    kind: 'Тип',
    target: 'Адресат',
    responsible: 'Ответственный',
    evidence_ids: 'Доказательства №',
    deadline: 'Срок',
    case_version: 'Версия дела',
    task_id: 'Поручение №',
    doc_id: 'Документ №',
    revision: 'Редакция',
    result: 'Результат',
    instructions: 'Действия',
    materials: 'Разрешённые материалы',
    author: 'Автор проекта',
    reviewer: 'Рассмотрел',
    published_at: 'Опубликовано',
    key: 'Ключ',
    threshold: 'Учебный порог',
    proposer: 'Предложил',
    approved_at: 'Решение принято',
    approval_reason: 'Основание решения',
    login: 'Сотрудник',
    starts_at: 'Начало',
    expires_at: 'Окончание',
    issuer: 'Назначил',
    revoked_at: 'Отзыв',
    revoked_by: 'Кем отозвано',
    revoke_reason: 'Основание отзыва',
    end: 'Календарный срок',
    status: 'Состояние исполнения',
    band: 'Группа срока',
    note: 'Пояснение',
    original: 'Первоначальное значение',
    current: 'Текущее значение',
    currency: 'Валюта',
    absolute_percent: 'Абсолютное изменение, %',
    advance: 'Аванс',
    gap_days: 'Разрыв, дни',
    difference: 'Разница',
    quality: 'Качество источника',
    value: 'Значение',
    evidence: 'Доказательство',
    confirmed_at: 'Дата подтверждения',
    proof: 'Подтверждённый первичный факт',
    repeat: 'Повторная закупка',
    previous_id: 'Предыдущий договор №',
    obligations: 'Обязательства',
    limit: 'Лимит',
    stages: 'Этапы'
  };
  const words = {
    signal: 'Новый сигнал',
    verified: 'Сверено',
    assessed: 'Оценено, ожидает подтверждения',
    confirmed: 'Риск подтверждён',
    not_confirmed: 'Риск не подтверждён',
    needs_evidence: 'Нужны доказательства',
    reassessed: 'Повторно оценено',
    close_pending: 'Закрытие ожидает решения',
    closed: 'Закрыто',
    below: 'Подтверждённый факт ниже порога',
    reconcile: 'Требует сверки — не риск',
    published: 'Опубликовано',
    proposed: 'Проект',
    active: 'Действует',
    superseded: 'Заменено новой версией',
    returned: 'Возвращено',
    future: 'Запланировано',
    expired: 'Истекло',
    revoked: 'Отозвано',
    unknown: 'Срок назначения не подтверждён',
    ready: 'Готово к передаче (не отправлено)',
    escalated: 'Учебная эскалация',
    monitor: 'Мониторинг КАУ',
    lead: 'Руководитель проекта',
    chief: 'Начальник КАУ',
    low: 'Низкий',
    medium: 'Средний',
    high: 'Высокий',
    critical: 'Критический',
    deadline: 'Календарный срок',
    price_change_pct: 'Изменение цены, %',
    repeat_procurement: 'Повторная закупка',
    stage_gap: 'Разрыв этапов',
    obligation_limit: 'Обязательства и лимит',
    claims: 'Претензии',
    lawsuits: 'Иски',
    rnp: 'РНП',
    bankruptcy: 'Банкротство',
    advance: 'Аванс',
    kf_threat: 'Угроза КФ',
    kk: 'КК — будущий получатель',
    legal: 'Юридический отдел — будущий получатель',
    gd: 'ГД — будущий получатель',
    president: 'Президент',
    approaching: 'Приближается',
    overdue: 'Календарный срок истёк',
    terminal: 'Исполнение завершено',
    later: 'Срок позднее порога'
  };
  const kinds = [
    'deadline',
    'price_change_pct',
    'repeat_procurement',
    'stage_gap',
    'obligation_limit',
    'claims',
    'lawsuits',
    'rnp',
    'bankruptcy',
    'advance',
    'kf_threat'
  ],
    states = ['signal', 'verified', 'assessed', 'confirmed', 'not_confirmed', 'needs_evidence', 'reassessed', 'close_pending', 'closed'],
    classes = ['signal', 'below', 'reconcile'];
  const actionLabels = {
    verify: 'Сверить сигнал',
    assess: 'Оценить',
    reassess: 'Повторно оценить',
    confirm: 'Подтвердить оценку',
    return: 'Вернуть на сверку',
    evidence: 'Добавить доказательство',
    evidence_file: 'Прикрепить доказательство',
    link_task: 'Связать поручение',
    escalate: 'Эскалировать Президенту',
    handoff: 'Подготовить пакет передачи',
    qualify: 'Квалифицировать индикатор → КК/ГД',
    close_propose: 'Предложить закрытие',
    close: 'Закрыть риск',
    publish_propose: 'Подготовить публикацию',
    publish_approve: 'Утвердить публикацию',
    publish_return: 'Вернуть публикацию'
  };
  const sectionNames = {
    risks8: 'Риски',
    signals8: 'Сигналы и факты',
    'risk-rules8': 'Правила сигналов',
    'risk-assignments8': 'Назначения КАУ'
  };
  function display(v) {
    if (v == null || v === '') return 'Нет сведений';
    if (typeof v === 'boolean') return v ? 'Да': 'Нет';
    if (Array.isArray(v)) return v.length ? v.map(display).join('; '): 'Нет записей';
    if (typeof v === 'object') return Object.entries(v).map(([k, x]) => (labels[k] || 'Параметр') + ': ' + display(x)).join('; ');
    return own(words, v) ? words[v]: own(actionLabels, v) ? actionLabels[v]: String(v);
  }
  function info(data, keys) {
    const n = h('dl', null, 'risk-fields');
    for (const k of keys) if (own(data, k)) add(n, h('dt', labels[k] || 'Сведения'), h('dd', display(data[k])));
    return n;
  }
  function field(name, title, type = 'text', required = true, value = '') {
    const n = h(type === 'textarea' ? 'textarea': 'input');
    n.name = name;
    n.required = required;
    n.value = value ?? '';
    if (type === 'textarea') {
      n.rows = 4;
      n.maxLength = 4000;
    } else {
      n.type = type;
      if (type === 'text') n.maxLength = 1000;
    }
    return [add(h('label', title + (required ? ' *': '')), n), n];
  }
  function choice(name, opts, value = '') {
    const x = h('select');
    x.name = name;
    for (const [v, t] of opts) {
      const o = h('option', t);
      o.value = String(v);
      x.append(o);
    }
    x.value = String(value ?? '');
    return x;
  }
  const selectField = (name, title, opts, value = '', required = true) => {
    const n = choice(name, opts, value);
    n.required = required;
    return [add(h('label', title + (required ? ' *': '')), n), n];
  };
  const opts = xs => xs.map(v => [v, display(v)]);
  const validId = v => {
    const n = Number(v);
    if (!idOK(n)) throw Error('Укажите положительный ID.');
    return n;
  };
  function tabs(container, sections, initial) {
    const bar = h('div', null, 'risk-tabs'), content = h('section', null, 'risk-tab-content');
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Разделы дела');
    content.id = 'risk-tab-content';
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
      const b = btn(title, () => activate(i), 'risk-tab');
      b.id = 'risk-tab-' + i;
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
    add(container, bar, content);
    const i = sections.findIndex(x => x[0] === initial);
    activate(i < 0 ? 0: i);
  }
  async function render(container, options) {
    const {
      api,
      role,
      section = 'risks8',
      notify = () => {},
      navigate,
      registerDirty,
      isActive,
      initialId,
      initialFilter,
      viewState,
      login,
      token,
      onNavigate
    } = options;
    const roleId = typeof role === 'object' ? role.id: role, member = roleId === 'member', president = roleId === 'president', kau = roleId === 'kau';
    const root = h('section', null, 'risk-view registry-view');
    container.replaceChildren(root);
    const R = window.Registry5, T = window.RegistryTable, guard = R.guard({...options, part5: true}, root), live = guard.live;
    let epoch = 0;
    const byRole = (viewState || {}).riskViews ??= {};
    const roleViews = byRole[roleId] ??= {};
    const state = roleViews[section] ??= {q: '', status: '', filter: '', offset: 0};
    const tableView = T?.view(options, section);
    const filters = ['action', 'active', 'closed'], statuses = section === 'signals8' ? classes: member ? ['published']: states;
    if (initialFilter !== undefined) {
      state.q = '';
      state.offset = 0;
      state.status = statuses.includes(initialFilter) ? initialFilter: '';
      state.filter = !member && section === 'risks8' && filters.includes(initialFilter) && !statuses.includes(initialFilter) ? initialFilter: '';
    }
    const show = (...xs) => {
      if (!live()) return;
      guard.clear();
      epoch++;
      root.replaceChildren(...xs);
    };
    const tell = (s, bad = false) => {
      if (live()) notify(s, bad);
    };
    const error = e => e?.message || 'Операция не выполнена';
    const denied = e => [401, 403, 404].includes(Number(e?.status));
    const load = () => {
      show(msg('Загрузка…'));
      return epoch;
    };
    const still = v => live() && epoch === v;
    const current = (id, title) => {
      if (live()) onNavigate?.(id, title);
    };
    async function go(section, id, org) {
      if (!navigate) return guard.leave(() => section === 'risks8' && idOK(id) ? open(id): undefined);
      if (!guard.check({clear: false})) return;
      const wasDirty = guard.dirty();
      if (wasDirty) registerDirty?.(null);
      try {
        return await navigate(section, id, org, undefined);
      } catch (e) {
        if (live()) tell(error(e), true);
      } finally {
        if (wasDirty && live()) registerDirty?.(guard.check);
      }
    }
    function errorScreen(e, retry) {
      show(heading('Раздел недоступен'), msg(error(e), true), btn('Повторить', retry));
    }
    function columns(items, keys) {
      return T.columns(items, keys, labels, x => x, display);
    }
    function table(items, first, keys, openRow, name, total) {
      return T.table(items, [first, ...columns(items, keys)], {name, open: openRow, total, format: display, empty: 'Нет доступных записей.'});
    }
    const notice = () => msg('Четыре рабочих приоритета не являются официальными шестью категориями риска. Сигнал — повод для проверки. Подтверждённый факт, экспертная оценка и правовой результат разделены; система не устанавливает нарушение и не назначает санкции автоматически.');
    if (!R || !T || !own(sectionNames, section) || !(president || kau || member && section === 'risks8')) {
      show(heading('Раздел недоступен'), msg('Раздел недоступен для текущей роли.', true));
      return;
    }
    function query() {
      const p = new URLSearchParams();
      p.set('q', state.q || '');
      if (statuses.includes(state.status)) p.set('status', state.status);
      if (!member && section === 'risks8' && filters.includes(state.filter)) p.set('filter', state.filter);
      p.set('limit', '50');
      p.set('offset', String(Math.max(0, state.offset || 0)));
      return '?' + p.toString();
    }
    async function list() {
      const v = load();
      try {
        const observations = section === 'signals8', path = BASE + (observations ? '/observations': '') + query(), d = await api(path, 'GET');
        if (!still(v)) return;
        if (Number.isSafeInteger(d.total) && state.offset > 0 && state.offset >= d.total) {
          state.offset = Math.max(0, Math.floor((d.total - 1) / 50) * 50);
          return list();
        }
        const items = Array.isArray(d.items) ? d.items: [],
          title = heading(member ? 'Разрешённые публикации': sectionNames[section]),
          bar = h('div', null, 'risk-toolbar'),
          f = h('form', null, 'risk-filter'),
          search = h('input');
        search.type = 'search';
        search.name = 'q';
        search.value = state.q;
        search.placeholder = member ? 'Поиск по разрешённому результату': 'Договор № или ключ правила';
        search.setAttribute('aria-label', 'Поиск по реестру');
        const st = choice('status', [['', 'Все состояния'], ...opts(statuses)], state.status),
          fl = choice('filter', [['', 'Все доступные'], ['action', 'Требует действия'], ['active', 'Открытые'], ['closed', 'Закрытые']], state.filter);
        const submit = h('button', 'Найти', 'primary');
        submit.type = 'submit';
        add(f, search, add(h('label', 'Состояние'), st));
        if (!member && !observations) f.append(add(h('label', 'Выборка'), fl));
        add(f, submit, btn('Сбросить', () => {
          Object.assign(state, {q: '', status: '', filter: '', offset: 0});
          return list();
        }));
        f.addEventListener('submit', e => {
          e.preventDefault();
          Object.assign(state, {q: search.value.trim(), status: st.value, filter: member || observations ? '': fl.value, offset: 0});
          return list();
        });
        bar.append(f);
        if (!member && navigate) bar.append(btn(observations ? 'К делам рисков': 'К сигналам и фактам', () => go(observations ? 'risks8': 'signals8'), 'linkbutton'));
        if (!member) {
          const presets = state.presets ??= {}, row = h('div', null, 'risk-presets'), name = h('input');
          name.type = 'text';
          name.name = 'preset_name';
          name.maxLength = 60;
          name.placeholder = 'Название фильтра';
          name.setAttribute('aria-label', 'Название фильтра');
          const selected = choice('saved_filter', [['', 'Сохранённые фильтры']], ''),
            note = h('span', 'Сохраняются только состояние и выборка в текущем сеансе; поисковый текст не сохраняется.', 'muted');
          function drawPresets() {
            const previous = selected.value;
            selected.replaceChildren();
            for (const n of ['', ...Object.keys(presets)]) {
              const o = h('option', n || 'Сохранённые фильтры');
              o.value = n;
              selected.append(o);
            }
            selected.value = own(presets, previous) ? previous: '';
          }
          drawPresets();
          add(
            row,
            name,
            btn('Сохранить фильтр', () => {
              const n = name.value.trim();
              if (!n || n.length > 60 || ['__proto__', 'prototype', 'constructor'].includes(n)) {
                tell('Укажите название фильтра до 60 символов.', true);
                return;
              }
              presets[n] = {
                status: statuses.includes(st.value) ? st.value: '',
                filter: !observations && filters.includes(fl.value) ? fl.value: ''
              };
              drawPresets();
              selected.value = n;
              name.value = '';
            }),
            selected,
            btn('Открыть фильтр', () => {
              const p = own(presets, selected.value) ? presets[selected.value]: null;
              if (p) {
                Object.assign(state, {
                  q: '',
                  status: statuses.includes(p.status) ? p.status: '',
                  filter: !observations && filters.includes(p.filter) ? p.filter: '',
                  offset: 0
                });
                return list();
              }
            }),
            btn('Удалить фильтр', () => {
              if (own(presets, selected.value)) {
                delete presets[selected.value];
                drawPresets();
              }
            }),
            note
          );
          bar.append(row);
        }
        if (kau && d.can_create === true && (d.functions || []).includes('monitor')) bar.append(btn('Зафиксировать факт по правилу', evaluateForm, 'primary'));
        const first = {
          label: member ? 'Публикация': observations ? 'Факт / сигнал': 'Дело',
          value: x => member ? 'Публикация №' + x.id: observations ? 'Факт №' + x.id: 'Дело №' + x.id
        };
        const keys = member ? ['contract_id', 'revision', 'result', 'deadline', 'published_at']: observations ? ['contract_id', 'rule_key', 'rule_version', 'classification', 'stamp']: ['contract_id', 'organization', 'rule_key', 'state', 'priority', 'outcome', 'function', 'updated'];
        const projectedFacts = observations ? T.columns(items, ['customer', 'source', 'reason', 'note'], labels, x => x.fact || {}, display): [];
        const content = T.table(
          items,
          [first, ...columns(items, keys), ...projectedFacts],
          {
            name: sectionNames[section],
            open: x => observations ? observation(x): open(x.id),
            total: d.total,
            format: display,
            empty: 'Нет доступных записей.',
            view: tableView, selection: [state.q, state.status, state.filter, state.offset]
          }
        );
        const page = h('div', null, 'risk-toolbar risk-pagination'), total = typeof d.total === 'number' ? d.total: items.length;
        page.append(h('span', items.length ? `Показано ${state.offset + 1}–${state.offset + items.length} из ${total}`: `Доступные записи: ${total}`));
        let prev = btn('Предыдущая страница', () => {
          state.offset = Math.max(0, state.offset - 50);
          return list();
        });
        prev.disabled = state.offset === 0;
        let next = btn('Следующая страница', () => {
          state.offset += 50;
          return list();
        });
        next.disabled = state.offset + 50 >= total;
        add(page, prev, next);
        show(title, member ? msg('Отображены только отдельно утверждённые публикации вашей организации.'): notice(), bar, content, page);
        current(null);
        title.focus();
      } catch (e) {
        if (still(v)) errorScreen(e, list);
      }
    }
    async function open(id, initial) {
      const v = load();
      try {
        const d = await api(BASE + '/' + encodeURIComponent(validId(id)), 'GET');
        if (!still(v)) return;
        if (member) publicationDetail(d); else detail(d, initial);
      } catch (e) {
        if (still(v)) errorScreen(e, list);
      }
    }
    function publicationDetail(d) {
      const title = heading('Публикация №' + d.id), bar = h('div', null, 'risk-toolbar');
      bar.append(btn('К списку', list));
      if (idOK(d.contract_id) && navigate) bar.append(btn('Открыть договор', () => go('contracts', d.contract_id), 'linkbutton'));
      const data = info(d, ['contract_id', 'revision', 'published_at', 'deadline', 'result', 'instructions', 'materials']);
      show(title, msg('Отдельно утверждённый неизменяемый снимок. Внутренние оценки и доказательства недоступны.'), bar, data);
      current(d.id, title.textContent);
      title.focus();
    }
    function observation(o) {
      const title = heading('Факт №' + o.id), bar = h('div', null, 'risk-toolbar');
      bar.append(btn('К списку', list));
      if (idOK(o.contract_id) && navigate) bar.append(btn('Открыть договор', () => go('contracts', o.contract_id), 'linkbutton'));
      if (idOK(o.case_id)) bar.append(btn('Открыть дело риска', () => go('risks8', o.case_id), 'primary'));
      show(
        title,
        notice(),
        bar,
        info(o, ['contract_id', 'rule_key', 'rule_version', 'contract_version', 'classification', 'actor', 'stamp']),
        h('h3', 'Первичный подтверждённый факт / основание сверки'),
        info(o.fact || {}, Object.keys(o.fact || {}))
      );
      current(null);
      title.focus();
    }
    function detail(d, initial = 'Общие сведения') {
      const title = heading('Дело риска №' + d.id),
        bar = h('div', null, 'risk-toolbar'),
        allowed = new Set(kau && Array.isArray(d.capabilities) ? d.capabilities: []);
      bar.append(btn('К списку', list));
      if (idOK(d.contract_id) && navigate) bar.append(btn('Открыть договор', () => go('contracts', d.contract_id), 'linkbutton'));
      if (idOK(d.previous_id)) bar.append(btn('Предыдущее дело', () => open(d.previous_id), 'linkbutton'));
      for (const a of Object.keys(actionLabels)) {
        if (!allowed.has(a) || a === 'escalate' && !['high', 'critical'].includes(d.priority) || ['publish_approve', 'publish_return'].includes(a) && d.publication?.state !== 'proposed' || a === 'publish_propose' && d.publication?.state === 'proposed') continue;
        bar.append(btn(
          actionLabels[a],
          () => caseForm(d, a),
          ['verify', 'assess', 'confirm', 'close', 'publish_approve'].includes(a) ? 'primary': ['return', 'publish_return'].includes(a) ? 'secondary registry-danger': 'secondary'
        ));
      }
      const body = h('div', null, 'registry-detail'),
        sections = [['Общие сведения', p => {
          p.append(info(d, [
            'contract_id',
            'organization',
            'rule_key',
            'state',
            'priority',
            'outcome',
            'summary',
            'function',
            'verifier',
            'assessor',
            'approver',
            'created',
            'updated'
          ]));
          if (idOK(d.previous_id)) p.append(msg('Повторное дело: прежнее закрытие сохранено.'));
        }]];
      sections.push(['Сигналы и факты', p => {
        const all = Array.isArray(d.observations) ? d.observations: [];
        if (!all.length) p.append(msg('Нет доступных наблюдений.'));
        for (const x of all) {
          const s = h('section', null, 'risk-record');
          s.append(h('h3', 'Факт №' + x.id), info(x, ['classification', 'rule_key', 'rule_version', 'contract_version', 'stamp', 'actor']), info(x.fact || {}, Object.keys(x.fact || {})));
          if (idOK(x.contract_id) && navigate) s.append(btn('Перейти к первичной карточке', () => go('contracts', x.contract_id), 'linkbutton'));
          p.append(s);
        }
      }]);
      sections.push(['Доказательства', p => {
        const all = Array.isArray(d.evidence) ? d.evidence: [];
        if (!all.length) p.append(msg('Нет доступных доказательств.'));
        for (const e of all) {
          const s = h('section', null, 'risk-record');
          s.append(h('h3', 'Доказательство №' + e.id), info(e, ['source', 'reference', 'description', 'stamp', 'actor', 'name', 'mime', 'sha256']));
          if (e.name && e.sha256) s.append(btn('Скачать ' + e.name, () => download(d.id, e)));
          p.append(s);
        }
      }]);
      sections.push(['Поручения', p => {
        p.append(msg('Связь с поручением не открывает другую область доступа. Для закрытия сервер повторно проверяет незавершённые связанные поручения.'));
        const all = Array.isArray(d.tasks) ? d.tasks: [];
        p.append(table(all, {label: 'Поручение', value: x => 'Поручение №' + x.id}, ['doc_id', 'state', 'deadline'], navigate ? x => go('tasks6', x.id): null, 'Связанные поручения'));
        if (allowed.has('link_task')) p.append(btn('Связать поручение', () => caseForm(d, 'link_task'), 'primary'));
        if (navigate) p.append(btn('Перейти к поручениям', () => go('tasks6'), 'linkbutton'));
      }]);
      sections.push(['Передача и эскалация', p => {
        p.append(msg('Пакет будущему КК, юристу или ГД сохраняется как готовый к передаче. Доставка и решение этих органов не имитируются.'));
        const all = Array.isArray(d.handoffs) ? d.handoffs: [];
        if (!all.length) p.append(msg('Нет доступных пакетов.'));
        for (const x of all) {
          const s = h('section', null, 'risk-record');
          s.append(h('h3', 'Пакет №' + x.id), info(x, ['kind', 'target', 'responsible', 'deadline', 'state', 'case_version', 'evidence_ids', 'task_id', 'actor', 'stamp']));
          p.append(s);
        }
      }]);
      sections.push(['Публикация члену', p => {
        p.append(msg('Только специально подготовленный результат, действия, срок и разрешённые материалы. Не копируйте внутреннюю оценку, сведения других организаций или доказательства.'));
        if (d.publication) p.append(info(d.publication, ['revision', 'state', 'result', 'instructions', 'deadline', 'materials', 'author', 'reviewer', 'published_at'])); else p.append(msg('Нет подготовленных публикаций.'));
      }]);
      sections.push(['История', p => {
        const all = Array.isArray(d.history) ? d.history: [];
        if (!all.length) p.append(msg('Нет доступных событий.'));
        for (const x of all) {
          const s = h('section', null, 'risk-record');
          s.append(h('h3', display(x.action)), info(x, ['version', 'state', 'actor', 'stamp', 'reason', 'details']));
          p.append(s);
        }
      }]);
      tabs(body, sections, initial);
      const meta = info(d, ['state', 'version', 'priority']);
      meta.className = 'risk-fields registry-meta';
      show(title, meta, notice(), bar, body);
      current(d.id, title.textContent);
      title.focus();
    }
    function newForm(titleText, help, back) {
      const title = heading(titleText), f = h('form', null, 'risk-form'), grid = h('div', null, 'risk-form-grid'), feedback = h('div');
      feedback.setAttribute('aria-live', 'polite');
      const [reasonLabel, reason] = field('reason', 'Основание', 'textarea'), save = h('button', 'Сохранить', 'primary');
      save.type = 'submit';
      add(f, grid, reasonLabel, feedback, add(h('div', null, 'risk-toolbar'), save, btn('Отмена', () => guard.leave(back))));
      show(title, msg(help), f);
      guard.watch(f);
      title.focus();
      return {title, f, grid, feedback, reason, save, back};
    }
    function bind(z, work, reload) {
      z.f.addEventListener('submit', async e => {
        e.preventDefault();
        if (z.save.disabled || !live()) return;
        z.feedback.replaceChildren();
        if (!R.validate(z.f, z.feedback)) return;
        z.save.disabled = true;
        const v = epoch;
        let conflict = false;
        try {
          await work(() => still(v));
        } catch (e) {
          if (still(v)) {
            if (denied(e)) {
              guard.clear();
              tell('Область доступа изменилась. Несохранённый ввод очищен.', true);
              await listOrAdmin();
            } else {
              z.feedback.append(msg(error(e), true));
              if (Number(e?.status) === 409) {
                conflict = true;
                z.feedback.append(btn('Открыть актуальную версию', () => guard.leave(reload)));
              }
            }
          }
        } finally {
          if (!conflict && still(v)) z.save.disabled = false;
        }
      });
    }
    function evidenceChecks(z, d) {
      const box = h('fieldset', null, 'risk-checks'), controls = [];
      box.append(h('legend', 'Выберите доказательства *'));
      for (const e of d.evidence || []) {
        const x = h('input');
        x.type = 'checkbox';
        x.name = 'evidence_ids';
        x.value = String(e.id);
        controls.push(x);
        box.append(add(h('label', '№' + e.id + ' — ' + (e.description || e.name || 'Доказательство'), 'risk-check'), x));
      }
      if (!controls.length) box.append(msg('Нет доступных доказательств. Сначала добавьте подтверждающий материал.'));
      z.grid.append(box);
      return () => {
        const ids = controls.filter(x => x.checked).map(x => validId(x.value));
        if (!ids.length) throw Error('Выберите хотя бы одно доступное доказательство.');
        return ids;
      };
    }
    function actionHelp(action, contractId) {
      switch (action) {
        case 'qualify':
          return 'Подтверждённое основание формирует обязательный локальный пакет КК → ГД; не приказ, не санкция, не отправка.';
        case 'handoff':
          return 'Подготавливается локальный пакет, без отправки будущему получателю.';
        case 'escalate':
          return 'Нужны существенная подтверждённая оценка, назначенный ответственный и связанное открытое поручение ответственному.';
        case 'publish_propose':
          return 'Подготовьте отдельный текст для члена без внутренних оценок, чужих данных и доказательств.';
        case 'link_task':
          return 'Укажите ID реально созданного поручения СЭД. Его документ должен быть связан именно с договором №' + contractId + ' и не содержать чужих связей.';
        case 'close':
        case 'close_propose':
          return 'Закрытие требует доказательства, независимого решения и отсутствия открытых связанных поручений.';
        case 'verify':
          return 'Сверка подтверждает исходный факт, не устанавливает нарушение.';
        default:
          return 'Операция фиксирует решение, основание и версию; данные меняются только при ручном сохранении.';
      }
    }
    function caseForm(d, a) {
      if (!kau || !d.capabilities?.includes(a)) return;
      const title = actionLabels[a], back = () => detail(d), help = actionHelp(a, d.contract_id);
      const z = newForm(title, help, back), inputs = {};
      let chosen = null;
      function put(k, label, type = 'text', value = '') {
        let [l, x] = field(k, label, type, true, value);
        inputs[k] = x;
        z.grid.append(l);
        return x;
      }
      function pick(k, label, values, value = '') {
        const [l, x] = selectField(k, label, values, value);
        inputs[k] = x;
        z.grid.append(l);
        return x;
      }
      if (a === 'assess' || a === 'reassess') {
        pick('outcome', 'Результат экспертной оценки', opts(['confirmed', 'not_confirmed', 'needs_evidence']), d.outcome || 'needs_evidence');
        pick('priority', 'Приоритет', opts(['low', 'medium', 'high', 'critical']), d.priority || 'medium');
        put('summary', 'Обоснованная экспертная оценка', 'textarea', a === 'reassess' ? d.summary || '': '');
      }
      if (a === 'evidence' || a === 'evidence_file') {
        put('source', 'Источник');
        put('reference', 'Реквизит источника');
        put('description', 'Описание доказательства', 'textarea');
        if (a === 'evidence_file') {
          const file = put('file', 'Учебный файл TXT/PDF до 256 КБ', 'file');
          file.accept = '.txt,.pdf,text/plain,application/pdf';
        }
      }
      if (a === 'link_task') {
        put('task_id', 'ID поручения', 'number');
        if (navigate) z.grid.append(btn('Перейти к поручениям', () => go('tasks6'), 'linkbutton'));
      }
      if (a === 'qualify') {
        chosen = evidenceChecks(z, d);
        pick(
          'indicator',
          'Документированное основание',
          [
            ['contract_failure', 'Риск срыва обязательств'],
            ['disciplinary_repeat', 'Два и более дисциплинарных воздействия'],
            ['documented_damage', 'Документированный ущерб'],
            ['reporting_repeat', 'Неоднократная просрочка отчётности']
          ]
        );
        put('deadline', 'Срок', 'date');
      }
      if (['escalate', 'handoff', 'close_propose'].includes(a)) {
        chosen = evidenceChecks(z, d);
        if (a !== 'close_propose') {
          if (a === 'handoff') pick('target', 'Будущий получатель', opts(['kk', 'legal', 'gd']), 'kk'); else {
            put('responsible', 'Логин назначенного ответственного');
            z.grid.append(msg('Связанные доступные поручения: ' + ((d.tasks || []).map(t => '№' + t.id + ' (' + display(t.state) + ')').join(', ') || 'Нет доступных.')));
          }
          put('deadline', 'Срок', 'date');
        }
      }
      if (a === 'publish_propose') {
        put('result', 'Разрешённый итог', 'textarea');
        put('instructions', 'Конкретные действия', 'textarea');
        put('deadline', 'Срок', 'date');
        put('materials', 'Разрешённые материалы', 'textarea');
      }
      if (['publish_approve', 'publish_return'].includes(a) && d.publication) z.grid.append(info(d.publication, ['revision', 'result', 'instructions', 'deadline', 'materials']));
      guard.watch(z.f);
      bind(
        z,
        async ok => {
          const data = {action: a, version: d.version, reason: z.reason.value.trim()};
          for (const [k, x] of Object.entries(inputs)) if (k !== 'file') data[k] = k === 'task_id' ? validId(x.value): String(x.value).trim();
          if (chosen) data.evidence_ids = chosen();
          if (a === 'escalate') data.target = 'president';
          if (a === 'evidence_file') {
            const f = inputs.file.files?.[0];
            if (!f || f.size < 1 || f.size > 256 * 1024 || !/\.(txt|pdf)$/i.test(f.name)) throw Error('Выберите непустой TXT или PDF до 256 КБ.');
            const bytes = new Uint8Array(await f.arrayBuffer());
            if (!ok()) return;
            let binary = '';
            for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
            data.name = f.name;
            data.mime = /\.pdf$/i.test(f.name) ? 'application/pdf': 'text/plain';
            data.content_b64 = btoa(binary);
          }
          const out = await api(BASE + '/' + d.id + '/action', 'POST', data);
          if (ok()) {
            guard.clear();
            detail(out, ['evidence', 'evidence_file'].includes(a) ? 'Доказательства': a === 'link_task' ? 'Поручения': ['handoff', 'escalate', 'qualify'].includes(a) ? 'Передача и эскалация': a.startsWith('publish_') ? 'Публикация члену': 'Общие сведения');
            tell(['handoff', 'qualify'].includes(a) ? 'Пакет сохранён. Не отправлен.': 'Решение зарегистрировано.');
          }
        },
        () => open(d.id)
      );
    }
    async function download(id, e) {
      const v = epoch;
      try {
        const response = await fetch(BASE + '/' + encodeURIComponent(id) + '/evidence/' + encodeURIComponent(e.id), {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!response.ok) throw Object.assign(Error('Файл недоступен.'), {status: response.status});
        const blob = await response.blob();
        if (!still(v)) return;
        const url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = e.name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (ex) {
        if (still(v)) {
          tell(error(ex), true);
          if (denied(ex)) await open(id);
        }
      }
    }
    async function evaluateForm() {
      const v = load();
      try {
        const [a, c, r] = await Promise.all([api(BASE + '/assignments', 'GET'), api('/api/contracts?q=', 'GET'), api(BASE + '/rules', 'GET')]);
        if (!still(v)) return;
        const t = Date.now(),
          ids = new Set((a.items || []).filter(x => x.function === 'monitor' && !x.revoked_at && Date.parse(x.starts_at) <= t && Date.parse(x.expires_at) > t).map(x => x.contract_id));
        const contracts = (c.items || []).filter(x => ids.has(x.id) && idOK(x.version)), rules = (r.items || []).filter(x => x.state === 'active');
        const z = newForm(
          'Зафиксировать первичный факт',
          'Выберите разрешённый договор и действующую версию правила. Факт ниже порога сохраняется; недостаток подтверждённых сведений относится к сверке.',
          list
        );
        const [cl, contract] = selectField('contract_id', 'Договор', [['', 'Выберите договор'], ...contracts.map(x => [x.id, x.title || 'Договор №' + x.id])]),
          [rl, rule] = selectField('rule_id', 'Версия правила', [['', 'Выберите правило'], ...rules.map(x => [x.id, display(x.kind) + ' · ' + x.key + ' · версия ' + x.version])]);
        add(z.grid, cl, rl);
        z.save.disabled = !contracts.length || !rules.length;
        if (z.save.disabled) z.feedback.append(msg('Нет действующего назначения мониторинга или правила.'));
        guard.watch(z.f);
        bind(
          z,
          async ok => {
            const id = validId(contract.value), rid = validId(rule.value), x = contracts.find(y => y.id === id);
            if (!x || !rules.some(y => y.id === rid)) throw Error('Выберите доступный договор и правило.');
            const out = await api(BASE, 'POST', {contract_id: id, contract_version: x.version, rule_id: rid, reason: z.reason.value.trim()});
            if (ok()) {
              guard.clear();
              tell(out.duplicate ? 'Этот факт уже зарегистрирован.': 'Факт зарегистрирован.');
              if (out.case) detail(out.case, 'Сигналы и факты'); else observation(out.observation);
            }
          },
          evaluateForm
        );
      } catch (e) {
        if (still(v)) errorScreen(e, list);
      }
    }
    async function listOrAdmin() {
      return section === 'risk-rules8' ? rulesList(): section === 'risk-assignments8' ? assignmentList(): list();
    }
    async function rulesList() {
      const v = load();
      try {
        const [d, perms] = await Promise.all([api(BASE + '/rules', 'GET'), kau ? api(BASE + '?limit=1', 'GET'): Promise.resolve({functions: []})]);
        if (!still(v)) return;
        const title = heading('Версии правил сигналов'),
          bar = h('div', null, 'risk-toolbar'),
          canPropose = president || kau && perms.functions?.includes('chief');
        if (canPropose) bar.append(btn('Предложить правило', () => ruleForm('propose'), 'primary'));
        const items = d.items || [];
        const first = {label: 'Ключ правила', value: x => x.key + ' · версия ' + x.version};
        const local = h('input');
        local.type = 'search';
        local.name = 'q';
        local.value = state.q;
        local.placeholder = 'Поиск по ключу и типу';
        local.setAttribute('aria-label', 'Поиск правил');
        bar.append(local);
        const p = h('div');
        function draw() {
          state.q = local.value;
          const q = state.q.trim().toLocaleLowerCase('ru'),
            rows = items.filter(x => !q || [x.key, display(x.kind), display(x.state)].some(v => String(v).toLocaleLowerCase('ru').includes(q)));
          p.replaceChildren(table(rows, first, ['kind', 'threshold', 'version', 'state', 'proposer', 'created'], x => ruleDetail(x, canPropose), 'Версии правил'));
        }
        local.addEventListener('input', draw);
        draw();
        show(title, msg('Порог учебный. Новая версия не переписывает прежний факт. Подтверждение правила независимо от авторства.'), bar, p);
        current(null);
        title.focus();
      } catch (e) {
        if (still(v)) errorScreen(e, rulesList);
      }
    }
    function ruleDetail(r, canPropose) {
      const title = heading(r.key + ' · версия ' + r.version), bar = h('div', null, 'risk-toolbar');
      bar.append(btn('К списку', rulesList));
      if (canPropose) bar.append(btn('Предложить новую версию', () => ruleForm('propose', r), 'primary'));
      if (president && r.state === 'proposed' && r.proposer !== login) {
        bar.append(btn('Утвердить правило', () => ruleForm('approve', r), 'primary'), btn('Вернуть правило', () => ruleForm('return', r)));
      }
      show(title, bar, info(r, ['key', 'kind', 'threshold', 'version', 'state', 'proposer', 'reason', 'created', 'approver', 'approved_at', 'approval_reason']));
      current(null);
      title.focus();
    }
    function ruleForm(action, r) {
      const z = newForm(
        action === 'propose' ? 'Предложить правило': action === 'approve' ? 'Утвердить правило': 'Вернуть правило',
        'Используются учебные пороги; это не автоматическое нарушение или юридическая норма.',
        rulesList
      ),
        inputs = {};
      if (action === 'propose') {
        const [l, key] = field('key', 'Ключ (латиница, цифры, дефис или подчёркивание)', 'text', true, r?.key || '');
        key.pattern = '[a-z][a-z0-9_-]{0,63}';
        const [kl, kind] = selectField('kind', 'Тип правила', opts(kinds), r?.kind || 'deadline');
        const [tl, threshold] = field('threshold', 'Учебный порог', 'text', true, r?.threshold || '');
        threshold.pattern = '[0-9]{1,15}(\\.[0-9]{1,6})?';
        const hint = msg('');
        function explain() {
          hint.textContent = ['deadline', 'stage_gap'].includes(kind.value) ? 'Целое количество дней (для срока — не более 365).': kind.value === 'price_change_pct' ? 'Процент изменения подтверждённой цены.': ['advance', 'obligation_limit'].includes(kind.value) ? 'Учебное денежное значение в RUB, только сопоставимые подтверждённые суммы.': 'Булев подтверждённый признак, порог 1.';
        }
        kind.addEventListener('change', explain);
        explain();
        add(z.grid, l, kl, tl, hint);
        Object.assign(inputs, {key, kind, threshold});
        if (r) {
          key.readOnly = true;
          kind.disabled = true;
        }
      } else z.grid.append(info(r, ['key', 'kind', 'threshold', 'version', 'proposer', 'reason']));
      guard.watch(z.f);
      bind(
        z,
        async ok => {
          const data = {action, reason: z.reason.value.trim()};
          if (action === 'propose') {
            for (const [k, x] of Object.entries(inputs)) data[k] = x.value.trim();
          } else Object.assign(data, {id: r.id, version: r.version});
          await api(BASE + '/rules', 'POST', data);
          if (ok()) {
            tell('Решение по правилу сохранено.');
            await rulesList();
          }
        },
        rulesList
      );
    }
    function assignmentState(r) {
      const start = Date.parse(r.starts_at), end = Date.parse(r.expires_at);
      return r.revoked_at ? 'revoked': !Number.isFinite(start) || !Number.isFinite(end) ? 'unknown': end <= Date.now() ? 'expired': start > Date.now() ? 'future': 'active';
    }
    async function assignmentList() {
      const v = load();
      try {
        const d = await api(BASE + '/assignments', 'GET');
        if (!still(v)) return;
        const items = (d.items || []).map(r => ({...r, state: assignmentState(r)})),
          title = heading('Назначения функций КАУ'),
          bar = h('div', null, 'risk-toolbar');
        if (president) bar.append(btn('Назначить функцию', grantForm, 'primary'));
        const q = h('input');
        q.type = 'search';
        q.name = 'q';
        q.value = state.q;
        q.placeholder = 'Поиск по договору, функции или сотруднику';
        q.setAttribute('aria-label', 'Поиск назначений');
        bar.append(q);
        const part = h('div');
        function draw() {
          state.q = q.value;
          const needle = state.q.trim().toLocaleLowerCase('ru'),
            rows = items.filter(x => !needle || [x.contract_id, x.login, display(x.function), display(x.state)].some(y => String(y).toLocaleLowerCase('ru').includes(needle)));
          part.replaceChildren(table(
            rows,
            {label: 'Назначение', value: x => 'Назначение №' + x.id},
            ['contract_id', 'organization', 'function', 'login', 'state', 'starts_at', 'expires_at'],
            assignmentDetail,
            'Назначения КАУ'
          ));
        }
        q.addEventListener('input', draw);
        draw();
        show(title, msg('Мониторинг, экспертная оценка и независимое подтверждение требуют разных действующих назначений и разрешённой области договора.'), bar, part);
        current(null);
        title.focus();
      } catch (e) {
        if (still(v)) errorScreen(e, assignmentList);
      }
    }
    function assignmentDetail(r) {
      const title = heading('Назначение №' + r.id), bar = h('div', null, 'risk-toolbar');
      bar.append(btn('К списку', assignmentList));
      if (president && !r.revoked_at) bar.append(btn(
        'Отозвать назначение',
        () => {
          const z = newForm('Отзыв назначения', 'Отзывается только эта функциональная область.', assignmentList);
          z.grid.append(info(r, ['contract_id', 'function', 'login', 'expires_at']));
          guard.watch(z.f);
          bind(
            z,
            async ok => {
              await api(BASE + '/assignments', 'POST', {action: 'revoke', id: r.id, reason: z.reason.value.trim()});
              if (ok()) {
                tell('Назначение отозвано.');
                await assignmentList();
              }
            },
            assignmentList
          );
        },
        'secondary registry-danger'
      ));
      show(
        title,
        bar,
        info(r, [
          'contract_id',
          'organization',
          'function',
          'login',
          'state',
          'starts_at',
          'expires_at',
          'reason',
          'issuer',
          'created',
          'revoked_at',
          'revoked_by',
          'revoke_reason'
        ])
      );
      title.focus();
    }
    async function grantForm() {
      const v = load();
      try {
        const d = await api('/api/contracts?q=', 'GET');
        if (!still(v)) return;
        const contracts = d.items || [],
          z = newForm(
            'Назначить функцию КАУ',
            'Назначение не расширяет первоначальную область договора. Получатель должен иметь действующий доступ; функции независимы. Введите локальное время, период сохраняется в UTC.',
            assignmentList
          ),
          [cl, contract] = selectField('contract_id', 'Договор', [['', 'Выберите договор'], ...contracts.map(x => [x.id, x.title || 'Договор №' + x.id])]),
          [fl, fn] = selectField('function', 'Функция', opts(['monitor', 'lead', 'chief']), 'monitor'),
          people = h('div'),
          [sl, start] = field('starts_at', 'Начало', 'datetime-local'),
          [el, end] = field('expires_at', 'Окончание', 'datetime-local');
        add(z.grid, cl, fl, people, sl, el);
        z.save.disabled = true;
        let candidates = [], select = null, seq = 0;
        async function loadCandidates() {
          if (guard.dirty()) guard.hold();
          let n = ++seq, ev = epoch;
          z.save.disabled = true;
          people.replaceChildren(msg('Загрузка допустимых сотрудников…'));
          const id = Number(contract.value);
          if (!idOK(id)) {
            people.replaceChildren(msg('Выберите договор.'));
            return;
          }
          try {
            const result = await api(BASE + '/candidates?contract_id=' + id, 'GET');
            if (!still(ev) || seq !== n) return;
            candidates = result.items || [];
            const [l, x] = selectField('login', 'Сотрудник', [['', 'Выберите сотрудника'], ...candidates.map(a => [a.login, a.login])]);
            select = x;
            people.replaceChildren(l);
            z.save.disabled = !candidates.length;
            if (!candidates.length) people.append(msg('Нет допустимых сотрудников.'));
            guard.watch(z.f);
          } catch (e) {
            if (still(ev) && seq === n) people.replaceChildren(msg(error(e), true));
          }
        }
        contract.addEventListener('change', loadCandidates);
        guard.watch(z.f);
        await loadCandidates();
        bind(
          z,
          async ok => {
            if (!select || !candidates.some(x => x.login === select.value) || !contracts.some(x => x.id === Number(contract.value))) throw Error('Выберите допустимого сотрудника и договор.');
            const s = new Date(start.value), e = new Date(end.value);
            if (!Number.isFinite(s.getTime()) || !Number.isFinite(e.getTime()) || s >= e) throw Error('Укажите корректный период.');
            await api(
              BASE + '/assignments',
              'POST',
              {
                action: 'grant',
                contract_id: validId(contract.value),
                function: fn.value,
                login: select.value,
                starts_at: s.toISOString(),
                expires_at: e.toISOString(),
                reason: z.reason.value.trim()
              }
            );
            if (ok()) {
              tell('Назначение оформлено.');
              await assignmentList();
            }
          },
          assignmentList
        );
      } catch (e) {
        if (still(v)) errorScreen(e, assignmentList);
      }
    }
    if (section === 'risk-rules8') await rulesList(); else if (section === 'risk-assignments8') await assignmentList(); else if (section === 'risks8' && idOK(initialId)) await open(initialId); else await list();
  }
  window.Risks8UI = Object.freeze({render});
})();
