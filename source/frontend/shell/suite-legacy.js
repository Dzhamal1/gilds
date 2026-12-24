'use strict';
// Старые учебные режимы: реестры, пользователи, локальная сверка.
function metric(name, value, accent = false) {
  return append(el('div', null, 'metric' + (accent ? ' accent': '')), el('span', name), el('strong', value))
}
function renderDashboard(p) {
  let c = dash.counts, total = c.reduce((a, x) => a + x.count, 0), open = c.reduce((a, x) => a + x.open, 0);
  let m = el('div', null, 'metrics');
  append(m, metric('Доступные реестры', c.length), metric('Карточки', total, true), metric('Открытые карточки', open), metric('Сигналы к проверке', dash.signal_count ?? 0));
  p.append(m);
  if (dash.member) {
    let q = panel('Моя организация', dash.member.organization);
    append(q, button('Перейти в личный кабинет', () => show('module:member'), 'primary'));
    p.append(q)
  }
  let wrap = el('div', null, 'columns'),
    signals = panel('Требуют внимания', 'Сигналы на основе введённых данных, не установленные нарушения'),
    registries = panel('Состояние реестров');
  if (dash.signals.length) signals.append(table(['Карточка', 'Основание'], dash.signals.slice(0, 12).map(x => [button('#' + x.id + ' ' + x.title, () => openRegistry(x.registry), 'linkbutton'), el('span', x.reason, 'tag warn')]))); else signals.append(el('p', 'Нет доступных сигналов', 'empty'));
  registries.append(table(['Реестр', 'Всего', 'Открыто'], c.filter(x => x.count > 0).map(x => [dash.role_id === 'member' ? x.name: button(x.name, () => openRegistry(x.registry), 'linkbutton'), x.count, x.open])));
  append(wrap, signals, registries);
  p.append(wrap);
  let q = panel('Рабочие разделы'), grid = el('div', null, 'reglist');
  for (let m of dash.modules) {
    let b = button('', () => show('module:' + m.id), 'regcard');
    append(b, el('strong', m.name), el('span', m.description));
    grid.append(b)
  }
  q.append(grid);
  p.append(q)
}
async function renderRegistries(p, context) {
  const current = await context.api('/api/suite/dashboard');
  if (!context.alive()) return;
  dash = current;
  let q = panel('Единый каталог реестров', 'Доступ в соответствии с назначенной ролью'), s = input('search');
  s.placeholder = 'Название реестра';
  let grid = el('div', null, 'reglist');
  function redraw() {
    if (!context.alive()) return;
    grid.replaceChildren();
    for (let x of dash.counts.filter(x => x.name.toLowerCase().includes(s.value.toLowerCase()))) {
      let b = button('', () => openRegistry(x.registry), 'regcard');
      append(b, el('span', 'Реестр № ' + x.registry), el('strong', x.name), el('b', x.count));
      grid.append(b)
    }
  }
  s.oninput = redraw;
  redraw();
  append(q, s, el('div', null, 'divider'), grid);
  p.append(q)
}
async function openRegistry(id) {
  if (dash.role_id === 'member') return show('module:member');
  let schema = schemas.find(x => x.id === id);
  if (!schema) return notify('Нет доступа', true);
  activeReg = schema;
  offset = 0;
  query = '';
  section = 'registries';
  $('pageTitle').textContent = schema.name;
  for (let b of $('nav').children) b.classList.toggle('active', b.dataset.section === 'registries');
  const p = el('div');
  $('content').replaceChildren(p);
  const context = pageContext(p);
  let loadSequence = 0;
  let q = panel(schema.name, 'Ответственный: ' + schema.owner),
    bar = el('div', null, 'toolbar'),
    left = el('div', null, 'row'),
    s = input('search');
  s.placeholder = 'Поиск по названию и полям';
  s.className = 'search';
  let records = el('div'),
    info = el('span', ''),
    prev = button('Назад', () => {
      offset = Math.max(0, offset - 100);
      load()
    }),
    next = button('Далее', () => {
      offset += 100;
      load()
    });
  // Поздний ответ от старого фильтра/страницы не перерисовывает более свежий результат.
  async function load() {
    if (!context.alive()) return;
    const sequence = ++loadSequence, pageOffset = offset, pageQuery = query;
    try {
      const rs = await context.api('/api/records?registry=' + id + '&q=' + encodeURIComponent(pageQuery) + '&limit=100&offset=' + pageOffset);
      if (!context.alive() || sequence !== loadSequence) return;
      records.replaceChildren(rs.length ? table(['№', 'Наименование', 'Статус', 'Срок', 'Источник'], rs.map(r => [r.id, button(r.title, () => showRecord(r), 'linkbutton'), el('span', r.status, 'tag'), r.deadline || '—', r.source || '—'])): el('p', 'Записей нет', 'empty'));
      info.textContent = rs.length ? (pageOffset + 1) + '–' + (pageOffset + rs.length) : '0';
      prev.disabled = pageOffset === 0;
      next.disabled = rs.length < 100
    } catch (e) {
      if (sequence === loadSequence) context.notify(e.message, true);
    }
  }
  append(left, button('Все реестры', () => show('registries')), s, button('Найти', () => {
    offset = 0;
    query = s.value;
    load()
  }));
  s.onkeydown = e => {
    if (e.key === 'Enter') {
      offset = 0;
      query = s.value;
      load()
    }
  };
  bar.append(left);
  if (schema.writable) bar.append(button('Новая карточка', () => createCard(schema, load, context).catch (e => context.notify(e.message, true)), 'primary'));
  append(q, bar, el('div', null, 'divider'), records, el('div', null, 'divider'), append(el('div', null, 'toolbar'), prev, info, next));
  p.append(q);
  await load()
}
function showRecord(r) {
  let list = el('dl', null, 'detail-list');
  for (let [k, v] of Object.entries({
    Номер: r.id,
    Название: r.title,
    Статус: r.status,
    Источник: r.source,
    Ответственный: r.owner,
    Срок: r.deadline,
    ...r.data
  })) {
    if (v !== undefined && v !== null) append(list, el('dt', k), el('dd', typeof v === 'object' ? JSON.stringify(v): v))
  }
  dialog('Карточка №' + r.id, list)
}
async function refs(target, context) {
  let rows = [];
  for (let off = 0; off < 100000; off += 1000) {
    let a = await context.api('/api/records?registry=' + target + '&limit=1000&offset=' + off);
    rows.push(...a);
    if (a.length < 1000) break
  }
  return rows
}
async function createCard(schema, refresh, context) {
  if (!context.alive()) return;
  const references = new Map();
  let p = el('div'),
    grid = el('div', null, 'form-grid'),
    title = input(),
    source = input(),
    deadline = input('date'),
    fields = {};
  append(grid, label('Наименование *', title), label('Источник *', source), label('Срок', deadline));
  for (let f of schema.fields) {
    let x;
    if (f.type === 'ref') {
    // Один справочник может использоваться несколькими полями одной формы.
      if (!references.has(f.target)) {
        const values = schemas.some(s => s.id === f.target) ? await refs(f.target, context) : [];
        if (!context.alive()) return;
        references.set(f.target, values);
      }
      const items = references.get(f.target);
      x = select([['', '—'], ...items.map(r => [r.id, '#' + r.id + ' ' + r.title])])
    } else {
      x = input(f.type === 'date' ? 'date': ['int', 'money'].includes(f.type) ? 'number': 'text');
      if (f.type === 'money') x.step = '0.01';
      if (f.type === 'int') x.step = '1'
    }
    fields[f.key] = x;
    grid.append(label(f.key + (f.required ? ' *': ''), x))
  }
  const save = button(
    'Создать карточку',
    async () => {
      if (save.disabled || !context.alive()) return;
      save.disabled = true;
      try {
        const result = await context.api(
          '/api/records',
          'POST',
          {
            registry: schema.id,
            title: title.value,
            source: source.value,
            deadline: deadline.value,
            data: Object.fromEntries(Object.entries(fields).filter(([, x]) => x.value !== '').map(([k, x]) => [k, x.value]))
          }
        );
        if (!context.alive()) return;
        closeDialog();
        context.notify('Карточка №' + result.ids[0] + ' создана');
        await refresh();
      } catch (e) {
        context.notify(e.message, true);
      } finally {
        save.disabled = false;
      }
    },
    'primary'
  );
  append(p, grid, el('div', null, 'divider'), save);
  if (context.alive()) dialog('Новая карточка — ' + schema.name, p);
}
async function renderAccounts(p, context) {
  let d = await context.api('/api/suite/accounts'),
    q = panel('Учётные записи', 'Пароли создаются автоматически и показываются только один раз.');
  let cn = q.firstElementChild;
  cn.append(button('Создать пользователя', () => newAccount(d, context), 'primary'));
  q.append(table(['Логин', 'Роль', 'Состояние', 'Организация / область', 'Действия'], d.accounts.map(a => [
    a.login,
    d.roles.find(x => x.id === a.role)?.name || a.role,
    el('span', a.active ? 'Активна': 'Заблокирована', 'tag ' + (a.active ? 'ok': 'warn')),
    a.organization ?? (a.assigned + ' карточек'),
    accountButtons(a, d, context)
  ])));
  p.append(q);
  let h = panel('Журнал управления доступом');
  h.append(table(['Дата', 'Администратор', 'Пользователь', 'Операция'], d.history.map(x => [x.stamp, x.actor, x.target, x.action])));
  p.append(h)
}
function accountButtons(a, d, context) {
  let r = el('div', null, 'actions');
  if (a.login !== dash.login) {
    r.append(button('Пароль', () => confirmAction('Сбросить пароль ' + a.login + '?', {action: 'reset', login: a.login}, context)), button(a.active ? 'Блокировать': 'Включить', () => confirmAction('Изменить состояние ' + a.login + '?', {action: a.active ? 'disable': 'enable', login: a.login}, context)));
  }
  if (d.roles.find(x => x.id === a.role)?.restricted && a.role !== 'member') r.append(button('Назначить карточку', () => scopeAccount(a, context)));
  return r
}
function passwordReveal(d) {
  let p = el('div');
  append(
    p,
    el('p', 'Логин: ' + d.login),
    el('div', d.password, 'password-reveal'),
    el('p', 'Передайте пароль лично. При первом входе пользователь может изменить его.', 'help')
  );
  dialog('Учётные данные', p)
}
async function executeAccount(data, context = null) {
  const requestToken = token;
  const d = context ? await context.api('/api/suite/account', 'POST', data) : await api('/api/suite/account', data);
  if (token !== requestToken || context && !context.alive()) return;
  closeDialog();
  if (d.password) passwordReveal(d);
  notify('Действие выполнено');
  await show('accounts')
}
function confirmAction(title, data, context) {
  let p = el('div');
  append(
    p,
    el('p', 'Текущие сеансы пользователя будут прекращены.'),
    button('Подтвердить', () => executeAccount(data, context).catch (e => context.notify(e.message, true)), 'primary')
  );
  dialog(title, p)
}
async function newAccount(d, context) {
  let p = el('div'), login = input(), role = select(d.roles.map(r => [r.id, r.name])), org = input('number');
  role.value = 'president';
  let orgLabel = label('ID учебной организации для члена *', org);
  orgLabel.hidden = true;
  role.onchange = () => orgLabel.hidden = role.value !== 'member';
  append(
    p,
    label('Логин (латинские буквы и цифры)', login),
    label('Роль', role),
    orgLabel,
    el('p', 'Для члена укажите номер карточки организации. Для ограниченных ролей назначьте карточки после создания.', 'help'),
    button(
      'Создать',
      () => executeAccount({action: 'create', login: login.value, role: role.value, organization: org.value}, context).catch (e => context.notify(e.message, true)),
      'primary'
    )
  );
  dialog('Новый пользователь', p)
}
function scopeAccount(a, context) {
  let p = el('div'), id = input('number'), act = select([['grant', 'Предоставить доступ'], ['revoke', 'Отозвать доступ']]);
  append(
    p,
    label('Номер карточки', id),
    label('Действие', act),
    button('Выполнить', () => executeAccount({action: act.value, login: a.login, entry: id.value}, context).catch (e => context.notify(e.message, true)), 'primary')
  );
  dialog('Область доступа — ' + a.login, p)
}
async function renderAssistant(p, context) {
  let q = panel('Локальные помощники', 'Анализ по правилам на основе разрешённых карточек. Внешняя языковая модель не подключена.'),
    agents = await context.api('/api/suite/assistants'),
    list = el('div', null, 'assistant-list');
  if (!agents.length) list.append(el('p', 'Нет помощника, закреплённого за данной ролью.', 'empty'));
  for (let a of agents) {
    let v = el('article');
    append(
      v,
      el('h3', a.name),
      el('p', a.function),
      button(
        'Подготовить сводку',
        async() => {
          try {
            let d = await context.api('/api/suite/assistant', 'POST', {agent: a.id}), b = el('div');
            append(
              b,
              el('p', d.mode, 'banner'),
              el('h3', 'Доступные показатели'),
              table(['Реестр', 'Всего', 'Открыто'], d.counts.filter(x => x.count).map(x => [x.name, x.count, x.open])),
              el('h3', 'Сигналы'),
              table(['Карточка', 'Основание'], d.signals.map(x => [x.title, x.reason]))
            );
            for (let r of d.recommendations) b.append(el('p', r, 'help'));
            dialog(d.agent, b)
          } catch (e) {
            context.notify(e.message, true);
          }
        },
        'primary'
      )
    );
    list.append(v)
  }
  q.append(list);
  p.append(q)
}

async function renderImports(p, context) {
  let q = panel('Входящие пакеты данных', 'Ручная загрузка JSON, проверка и отдельное принятие ответственным. Реальные внешние источники не подключены.');
  if (dash.role_id === 'uit') {
    let file = input('file');
    file.accept = '.json,application/json';
    append(
      q,
      el('p', 'Формат: массив объектов source, external_id, record. До принятия карточки не меняются.', 'help'),
      label('Учебный пакет (до 500 записей)', file),
      button(
        'Загрузить на сверку',
        async() => {
          try {
            if (!file.files[0]) throw Error('Выберите файл');
            let raw = await file.files[0].text(), rows = JSON.parse(raw);
            let d = await context.api('/api/suite/import-batch', 'POST', {rows});
            context.notify('Принято на сверку: ' + d.unique);
            await show('imports')
          } catch (e) {
            context.notify(e.message, true);
          }
        },
        'primary'
      ),
      el('div', null, 'divider')
    )
  }
  let rows = await context.api('/api/suite/imports');
  if (!rows.length) q.append(el('p', 'Нет доступных пакетов', 'empty')); else q.append(table(['№', 'Источник', 'Внешний ID', 'Реестр', 'Состояние', 'Действие'], rows.map(r => [
    r.id,
    r.source,
    r.external_id,
    r.name,
    el('span', ({pending: 'Ожидает сверки', accepted: 'Принято', rejected: 'Отклонено'})[r.state] || r.state, 'tag'),
    r.can_review ? button('Рассмотреть', () => reviewImport(r, context)): '—'
  ])));
  p.append(q)
}
function reviewImport(r, context) {
  let p = el('div'), reason = el('textarea');
  reason.rows = 3;
  let details = el('pre', JSON.stringify(r.record, null, 2));
  async function act(action) {
    try {
      let d = await context.api('/api/suite/import-review', 'POST', {id: r.id, action, note: reason.value});
      closeDialog();
      context.notify(d.entry ? 'Создана карточка № ' + d.entry : 'Пакет отклонён');
      await show('imports')
    } catch (e) {
      context.notify(e.message, true);
    }
  }
  append(
    p,
    details,
    label('Основание решения *', reason),
    append(el('div', null, 'toolbar'), button('Отклонить', () => act('reject')), button('Принять в реестр', () => act('accept'), 'primary'))
  );
  dialog('Сверка пакета № ' + r.id, p)
}
