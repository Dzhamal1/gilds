/* Локальные учебные уведомления членов СРО; без внешней рассылки и электронной подписи. */
(function() {
  'use strict';
  const BASE = '/api/notifications-r';
  const kinds = {
    contract_new: 'Заключение договора',
    contract_change: 'Существенное изменение',
    contract_close: 'Исполнение / закрывающий акт',
    contract_terminate: 'Расторжение договора',
    claim_1: 'Иск: определение суда (1 рабочий день)',
    claim_7: 'Претензия/иск: уставное основание (7 дней)',
    nrs_hire: 'НРС: приём',
    nrs_exit: 'НРС: увольнение',
    nrs_transfer: 'НРС: перевод',
    nrs_change: 'НРС: изменение сведений'
  };
  const states = {submitted: 'Подано учебно', registered: 'Зарегистрировано локально', verified: 'Сверено локально'};
  const proofs = {
    contract_new: 'contract',
    contract_change: 'amendment',
    contract_close: 'acceptance',
    contract_terminate: 'termination',
    claim_1: 'claim',
    claim_7: 'claim',
    nrs_hire: 'employment',
    nrs_exit: 'dismissal',
    nrs_transfer: 'transfer',
    nrs_change: 'change'
  };
  const H = (t, v, cls) => {
    let n = document.createElement(t);
    if (v != null) n.textContent = String(v);
    if (cls) n.className = cls;
    return n;
  };
  const button = (t, fn) => {
    let b = H('button', t, 'secondary');
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  function field(root, label, type = 'text', value = '') {
    let l = H('label', label), x = H(type === 'textarea' ? 'textarea': 'input');
    if (type !== 'textarea') x.type = type;
    if (type !== 'file') x.value = value;
    l.append(x);
    root.append(l);
    return x;
  }
  function select(root, label, values) {
    const l = H('label', label), x = H('select');
    for (const [v, t] of Object.entries(values)) {
      const a = H('option', t);
      a.value = v;
      x.append(a);
    }
    l.append(x);
    root.append(l);
    return x;
  }
  function id(v) {
    const n = Number(v);
    if (!Number.isSafeInteger(n) || n <= 0) throw Error('Нужен корректный номер карточки');
    return n;
  }
  async function file64(f) {
    if (!f || f.size < 1 || f.size > 256 * 1024 || !/[.](pdf|txt)$/i.test(f.name)) throw Error('Выберите учебный TXT/PDF до 256 КБ');
    const bytes = new Uint8Array(await f.arrayBuffer());
    let s = '';
    for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return {name: f.name, content_b64: btoa(s)};
  }
  async function render(container, options) {
    const {api, role, notify = () => {}, isActive, onNavigate, initialId, login, token, initialFilter, orgId} = options,
      roleId = typeof role === 'object' ? role.id: role;
    const root = H('section', null, 'nr-view registry-view');
    container.replaceChildren(root);
    const guard = window.Registry5?.guard({...options, part5: true}, root);
    const live = () => root.isConnected && (!isActive || isActive());
    let serial = 0, contractFilter = /^contract:[1-9][0-9]*$/.test(initialFilter || '') ? Number(initialFilter.split(':')[1]): null;
    const show = (...nodes) => {
      if (!live()) return;
      guard?.clear();
      root.replaceChildren(...nodes);
      serial++;
    };
    const title = t => H('h2', t);
    const local = () => H(
      'p',
      'Учебное уведомление: только локальная регистрация, без отправки, электронной подписи и изменения реестра. Рабочие сроки рассчитаны по учебному календарю Пн–Пт без праздников.',
      'nr-note'
    );
    const error = e => notify(e?.message || 'Операция недоступна', true);
    const leave = fn => guard ? guard.leave(fn): fn();
    async function run(p, method = 'GET', d) {
      return api(BASE + p, method, d);
    }
    function form(titleText, fields, save, back) {
      const f = H('form', null, 'nr-form'), submit = H('button', 'Сохранить', 'primary'), feedback = H('p');
      submit.type = 'submit';
      feedback.setAttribute('role', 'alert');
      f.append(fields, feedback, submit, button('Отмена', () => leave(back)));
      show(title(titleText), local(), f);
      guard?.watch(f);
      f.addEventListener('submit', async e => {
        e.preventDefault();
        if (!live() || submit.disabled) return;
        const seq = serial;
        submit.disabled = true;
        feedback.textContent = '';
        try {
          const result = await save();
          if (live() && seq === serial) {
            guard?.clear();
            notify('Сохранено локально');
            detail(result);
          }
        } catch (e) {
          if (live() && seq === serial) {
            feedback.textContent = e.message || 'Ошибка';
            if ([401, 403, 404].includes(Number(e.status))) {
              guard?.clear();
              await list();
            }
          }
        } finally {
          submit.disabled = false;
        }
      });
    }
    async function list() {
      show(title('Уведомления членов'), local(), H('p', 'Загрузка…'));
      const seq = serial;
      try {
        const d = roleId === 'uit' ? await run('/quarterly'): await run('');
        if (!live() || seq !== serial) return;
        if (roleId === 'uit') {
          show(title('Техническая квартальная сверка'), local(), H('p', d.quarter + ' · требуется локальная подготовка, внешние данные не загружены'));
          return;
        }
        const bar = H('div', null, 'nr-actions');
        if (d.can_submit) bar.append(button('Новое уведомление', create));
        if (contractFilter) bar.append(button('Показать все договоры', () => {
          contractFilter = null;
          list();
        }));
        if (['president', 'apu'].includes(roleId)) bar.append(button('Квартальная сверка НРС', quarterly));
        const table = H('table'), head = H('tr');
        for (const x of ['Вид события', 'Организация', 'Дата', 'Срок', 'Статус', 'Карточка']) head.append(H('th', x));
        table.append(head);
        for (const r of (d.items || []).filter(x => !contractFilter || x.contract_id === contractFilter)) {
          const tr = H('tr');
          for (const v of [kinds[r.kind], r.organization, r.event_date, r.due, states[r.state]]) tr.append(H('td', v));
          const td = H('td');
          td.append(button('Открыть №' + r.id, () => open(r.id)));
          tr.append(td);
          table.append(tr);
        }
        show(title('Уведомления членов'), local(), bar, table);
        onNavigate?.(null, 'Уведомления членов');
      } catch (e) {
        if (live()) error(e);
      }
    }
    async function quarterly() {
      try {
        const d = await run('/quarterly');
        if (!live()) return;
        const items = H('ul');
        for (const r of d.items || []) items.append(H('li', 'Организация №' + r.organization + ' · требуется сверка'));
        show(title('Квартальная сверка НРС'), local(), H('p', d.quarter + ' · без подмены сверки НОСТРОЙ'), button('К списку', list), items);
      } catch (e) {
        error(e);
      }
    }
    async function open(i) {
      show(title('Загрузка'));
      const seq = serial;
      try {
        const d = await run('/' + id(i));
        if (live() && serial === seq) detail(d);
      } catch (e) {
        if (live()) {
          error(e);
          await list();
        }
      }
    }
    function detail(d) {
      const bar = H('div', null, 'nr-actions'), facts = H('dl', null, 'nr-facts');
      const add = (k, v) => facts.append(H('dt', k), H('dd', v == null ? 'Нет сведений': String(v)));
      bar.append(button('К списку', list));
      if (roleId === 'apu' && d.state === 'submitted') bar.append(button('Зарегистрировать', () => action(d, 'register')));
      if (d.state === 'registered' && (roleId === 'kau' && d.kind.startsWith('contract') || roleId === 'apu' && d.kind.startsWith('nrs'))) bar.append(button('Сверить комплект', () => action(d, 'verify')));
      if (['member', 'apu'].includes(roleId) && d.author === login && ['submitted', 'registered'].includes(d.state)) bar.append(button('Дополнить доказательства', () => supplement(d)));
      for (const [k, v] of [
        ['Вид', kinds[d.kind]],
        ['Организация', d.organization],
        ['Договор', d.contract_id],
        ['Дата события', d.event_date],
        ['Срок', d.due],
        ['Состояние', states[d.state]],
        ['Комплект', d.missing?.join(', ') || 'Приложен'],
        ['Срок подготовки изменения НРС', d.registry_due],
        ['Основание', d.reason]
      ]) add(k, v);
      if (d.obligations_check) {
        add('Заявлено, RUB', d.obligations_check.declared);
        add('Подтверждённый расчёт, RUB', d.obligations_check.computed);
        add('Сопоставление', d.obligations_check.reason);
      }
      const proof = H('ul');
      for (const e of d.evidence || []) {
        const li = H('li', e.kind + ' · ' + e.name + ' · SHA256 ' + e.sha256);
        li.append(button('Скачать', async() => {
          try {
            const response = await fetch(BASE + '/' + d.id + '/evidence/' + e.id, {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
            if (!response.ok) throw Error('Доказательство недоступно');
            const blob = await response.blob();
            if (!live()) return;
            const url = URL.createObjectURL(blob), a = H('a');
            a.href = url;
            a.download = e.name;
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          } catch (x) {
            error(x);
          }
        }));
        proof.append(li);
      }
      const history = H('ul');
      for (const e of d.history || []) history.append(H('li', e.stamp + ' · ' + e.action + ' · ' + e.reason));
      show(title('Уведомление №' + d.id), local(), bar, facts, H('h3', 'Доказательства'), proof, H('h3', 'История'), history);
      onNavigate?.(d.id, 'Уведомление №' + d.id);
    }
    function action(d, a) {
      const box = H('div'), why = field(box, 'Основание', 'textarea');
      form(a === 'register' ? 'Локальная регистрация': 'Независимая сверка', box, () => run('/' + d.id + '/' + a, 'POST', {version: d.version, reason: why.value.trim()}), () => detail(d));
    }
    function supplement(d) {
      const box = H('div'),
        kind = field(box, 'Вид доказательства', 'text', d.missing?.[0] || ''),
        file = field(box, 'Учебный файл', 'file'),
        why = field(box, 'Основание', 'textarea');
      form(
        'Дополнение комплекта',
        box,
        async() => run('/' + d.id + '/evidence', 'POST', {
          version: d.version,
          reason: why.value.trim(),
          evidence: [{kind: kind.value.trim(), ...await file64(file.files?.[0])}]
        }),
        () => detail(d)
      );
    }
    function create() {
      const box = H('div'),
        org = field(box, 'Номер организации', 'number', orgId || ''),
        kind = select(box, 'Вид события', kinds),
        event = field(box, 'Дата события', 'date'),
        key = field(box, 'Устойчивый локальный номер'),
        why = field(box, 'Основание', 'textarea'),
        extra = H('div'),
        evidenceKind = field(box, 'Вид доказательства', 'text', proofs[kind.value]),
        file = field(box, 'Учебный файл', 'file');
      box.append(extra);
      let inputs = {};
      function draw() {
        extra.replaceChildren();
        inputs = {};
        const f = (k, l, t = 'text') => inputs[k] = field(extra, l, t);
        if (kind.value.startsWith('contract')) {
          f('contract_id', 'Номер договора', 'number');
          if (contractFilter) inputs.contract_id.value = String(contractFilter);
          inputs.competitive = select(extra, 'Способ заключения', {'yes': 'Конкурентный', 'no': 'Иной'});
          f('obligations', 'Заявленная совокупность конкурентных обязательств, RUB');
          f('coverage_date', 'Дата заявленной совокупности', 'date');
        }
        else if (kind.value.startsWith('claim')) {
          f('contract_id', 'Номер договора (если есть)', 'number');
          f('court', 'Суд');
          f('case_number', 'Номер дела');
          f('amount', 'Сумма');
          f('basis', 'Обоснование вида события и срока');
          f('hearing', 'Дата заседания (если есть)', 'date');
        }
        else {
          f('specialist', 'Учебный специалист');
          f('nrs_number', 'Реквизит НРС');
          f('basis', 'Основание кадрового изменения');
        }
        evidenceKind.value = proofs[kind.value];
      }
      kind.addEventListener('change', draw);
      draw();
      form(
        'Новое учебное уведомление',
        box,
        async() => {
          const details = {};
          for (const [k, v] of Object.entries(inputs)) if (k !== 'contract_id') details[k] = k === 'competitive' ? v.value === 'yes': v.value.trim();
          return run(
            '',
            'POST',
            {
              organization: id(org.value),
              kind: kind.value,
              event_date: event.value,
              source_key: key.value.trim(),
              reason: why.value.trim(),
              contract_id: inputs.contract_id?.value ? id(inputs.contract_id.value): null,
              details,
              evidence: [{kind: evidenceKind.value.trim(), ...await file64(file.files?.[0])}]
            }
          );
        },
        list
      );
    }
    if (initialId && roleId !== 'uit') await open(initialId); else await list();
  }
  window.NotificationsR = Object.freeze({render});
})();
