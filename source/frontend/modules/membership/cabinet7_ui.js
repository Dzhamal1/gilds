/* Часть 7: кабинет члена, представители и самоконтроль. Изменения отправляются только по явной команде. */
(function() {
  'use strict';
  const SC = '/api/selfcontrol7', REP = '/api/membership7/representatives';
  const h = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  };
  const add = (p, ...xs) => {
    p.append(...xs);
    return p;
  };
  const btn = (t, f, cls = 'secondary') => {
    const b = h('button', t, cls);
    b.type = 'button';
    b.addEventListener('click', f);
    return b;
  };
  const words = {
    profile: 'Профиль',
    contracts: 'Договоры и объекты',
    documents: 'Документооборот',
    selfcontrol: 'Самоконтроль',
    representatives: 'Представители',
    draft: 'Черновик',
    submitted: 'Передан на проверку',
    returned: 'Возвращён',
    reviewed: 'Проверено',
    yes: 'Да',
    no: 'Нет',
    unknown: 'Нет сведений',
    not_applicable: 'Неприменимо',
    pending: 'На рассмотрении',
    confirmed: 'Подтверждена',
    applied: 'Действует',
    future: 'Вступит в силу',
    expired: 'Истекло',
    revoked: 'Отозвано',
    rejected: 'Отклонено',
    prepared: 'Подготовлена передача',
    task_linked: 'Связано с поручением',
    assigned: 'Назначен специалист',
    referral: 'Передано замечание',
    review: 'Проверено',
    return: 'Возвращено',
    submit: 'Передано',
    create: 'Создано',
    upload: 'Прикреплено',
    save: 'Сохранено',
    assign: 'Назначено',
    refer: 'Передача',
    link_task: 'Связь с поручением',
    membership_fee: 'Членский взнос',
    vv: 'КФ ВВ',
    odo: 'КФ ОДО',
    apu: 'АПУ',
    kau: 'КАУ',
    uit: 'УИТ'
  };
  const labels = {
    scopes: 'Области',
    can_submit: 'Право подачи',
    start: 'Начало полномочий',
    end: 'Окончание полномочий',
    reason: 'Основание',
    inn: 'ИНН',
    ogrn: 'ОГРН',
    registry_number: 'Реестровый номер',
    director: 'Руководитель',
    director_position: 'Должность',
    member_since: 'Дата вступления',
    member_status: 'Статус',
    member_decision: 'Решение',
    level_vv: 'КФ ВВ',
    level_odo: 'КФ ОДО',
    short_name: 'Краткое название',
    region: 'Регион',
    address: 'Адрес',
    phone: 'Телефон',
    email: 'Электронная почта',
    nrs: 'НРС',
    quality: 'Качество',
    period: 'Период',
    kind: 'Вид',
    currency: 'Валюта',
    paid: 'Оплачено',
    accrued: 'Начислено',
    amount: 'Сумма',
    date: 'Дата',
    decision_number: 'Учебное решение',
    nrs_number: 'Номер НРС',
    specialty: 'Специальность'
  };
  const display = x => x == null || x === '' ? 'Нет сведений': typeof x === 'boolean' ? x ? 'Да': 'Нет': Array.isArray(x) ? x.length ? x.map(display).join('; '): 'Нет записей': typeof x === 'object' ? Object.entries(x).map(([k, v]) => (labels[k] || k) + ': ' + display(v)).join('; '): words[x] || String(x);
  const valid = x => Number.isSafeInteger(Number(x)) && Number(x) > 0;
  const msg = (t, bad = false) => {
    const p = h('p', t, 'c7-message' + (bad ? ' c7-error': ''));
    p.setAttribute('role', bad ? 'alert': 'status');
    return p;
  };
  const label = (t, x) => add(h('label', t, 'c7-field'), x);
  function field(name, title, type = 'text', value = '') {
    let x = h(type === 'textarea' ? 'textarea': 'input');
    x.name = name;
    if (type !== 'textarea') x.type = type; else {
      x.rows = 3;
      x.maxLength = 2000;
    }
    x.value = value ?? '';
    return [label(title, x), x];
  }
  function select(name, items, value = '') {
    const s = h('select');
    s.name = name;
    for (const [v, t] of items) {
      const o = h('option', t);
      o.value = String(v);
      s.append(o);
    }
    s.value = String(value ?? '');
    return s;
  }
  function info(obj, keys) {
    const d = h('dl', null, 'c7-fields');
    for (const k of keys) if (Object.prototype.hasOwnProperty.call(obj || {}, k)) add(d, h('dt', labels[k] || k), h('dd', display(obj[k])));
    return d;
  }
  const columns = (items, keys) => window.RegistryTable.columns(
    items,
    keys,
    {
      ...labels,
      id: 'ID',
      login: 'Логин',
      scopes: 'Область',
      can_submit: 'Подача',
      state: 'Состояние',
      start: 'Начало',
      end: 'Окончание',
      period_start: 'Начало',
      period_end: 'Окончание',
      deadline: 'Срок',
      version: 'Версия',
      created: 'Дата',
      event: 'Событие',
      read: 'Прочитано',
      name: 'Файл',
      sha256: 'SHA-256',
      size: 'Размер',
      stamp: 'Дата',
      reason: 'Основание',
      action: 'Действие',
      question_id: 'Вопрос',
      template_version: 'Версия шаблона'
    },
    x => x,
    display
  );
  function table(items, keys, opt = {}) {
    return window.RegistryTable.table(items || [], columns(items || [], keys), {format: display, ...opt});
  }
  function heading(t) {
    let n = h('h2', t);
    n.tabIndex = -1;
    return n;
  }
  const actorKey = a => a?.login && a?.role ? a.login + '|' + a.role: '';
  const actorFrom = (items, k) => items.find(a => actorKey(a) === k);
  const controls = n => Array.isArray(n) ? n.flatMap(controls): [n, ...Array.from(n.children || []).flatMap(controls)].filter(x => ['input', 'select', 'textarea'].includes(String(x.tagName).toLowerCase()));
  const value = x => x.type === 'checkbox' ? String(!!x.checked): x.type === 'file' ? Array.from(x.files || []).map(f => f.name + ':' + f.size).join('|'): String(x.value ?? '');
  const snapshot = n => new Map(controls(n).map(x => [x, value(x)]));
  const changed = (n, m) => controls(n).length !== m.size || controls(n).some(x => !m.has(x) || m.get(x) !== value(x));
  async function render(container, opts) {
    const {api, section, token, notify = () => {}, navigate, registerDirty, isActive, initialId, orgId, onNavigate} = opts,
      role = typeof opts.role === 'object' ? opts.role.id: opts.role;
    const root = h('section', null, 'c7-view registry-view');
    container.replaceChildren(root);
    let rev = 0, watch = null, base = new Map(), busy = false;
    const live = () => container.isConnected && root.isConnected && (!isActive || isActive());
    const tell = (text, bad = false) => {
      if (live()) notify(text, bad);
    };
    const dirty = () => !!(live() && watch && changed(watch, base));
    const check = ({clear = false} = {}) => {
      if (!live() || busy) return false;
      if (!dirty()) return true;
      const confirm = window.confirm;
      if (!confirm || !confirm('Есть несохранённый ввод. Уйти без сохранения?')) return false;
      if (clear) clearWatch();
      return true;
    };
    check.isDirty = dirty;
    function clearWatch() {
      watch = null;
      base = new Map();
      if (live()) registerDirty?.(null);
    }
    function track(node) {
      watch = node;
      base = snapshot(node);
      if (live()) registerDirty?.(check);
    }
    function show(...ns) {
      if (!live()) return;
      rev++;
      clearWatch();
      root.replaceChildren(...ns);
    }
    function go(fn) {
      if (check({clear: true})) return fn();
    }
    function nav(s, id, org) {
      return go(() => navigate?.(s, id, org));
    }
    function start() {
      show(msg('Загрузка…'));
      return rev;
    }
    function ok(r) {
      return live() && r === rev;
    }
    function failure(e, again) {
      show(heading('Раздел недоступен'), msg(e.message || 'Ошибка запроса', true), btn('Повторить', again));
    }
    function report(title, items) {
      const wrap = h('section', null, 'c7-section');
      wrap.append(heading(title));
      for (const x of items) wrap.append(x);
      return wrap;
    }
    function actions(items) {
      return window.RegistryTable.table(
        items || [],
        [{label: 'Действие', value: x => x.label}, {label: 'Срок', value: x => x.deadline, format: display}],
        {
          name: 'Требуется моё действие',
          open: x => nav(x.section, x.id, x.org_id),
          empty: 'Нет действий, требующих вашего участия.'
        }
      );
    }
    async function cabinet() {
      let r = start();
      try {
        const d = await api('/api/cabinet7', 'GET');
        if (!ok(r)) return;
        const title = heading('Личный кабинет члена'), parts = [title, report('Что от меня требуется', [actions(d.actions)])];
        for (const o of d.organizations || []) {
          const bar = h('div', null, 'c7-toolbar'), keys = o.scopes || [];
          if (keys.includes('profile')) bar.append(btn('Профиль организации', () => nav('organizations', o.id, o.id)));
          if (keys.includes('contracts')) bar.append(btn('Договоры', () => nav('contracts', undefined, o.id)), btn('Объекты', () => nav('objects', undefined, o.id)));
          if (keys.includes('documents')) bar.append(btn('Документы', () => nav('documents6', undefined, o.id)), btn('Уведомления', () => nav('notifications6', undefined, o.id)));
          if (keys.includes('representatives')) bar.append(btn('Представители', () => nav('representatives7', undefined, o.id)));
          if (keys.includes('selfcontrol')) bar.append(btn('Самоконтроль', () => nav('selfcontrol7', undefined, o.id)));
          parts.push(heading(o.title), msg('Доступные области: ' + display(keys)), bar);
          if (o.profile) {
            parts.push(info(o.profile, [
              'registry_number',
              'inn',
              'ogrn',
              'region',
              'address',
              'director',
              'director_position',
              'member_status',
              'member_since',
              'member_decision',
              'level_vv',
              'level_odo'
            ]), report('НРС', [table(o.profile.nrs || [], ['nrs_number', 'specialty', 'quality'], {name: 'НРС'})]));
          }
          if (o.financial) parts.push(report('Подтверждённые учебные взносы', [
            msg(o.financial.note || 'Отсутствие сведений не означает отсутствие задолженности.'),
            table(o.financial.dues, ['period', 'kind', 'accrued', 'paid', 'currency'], {name: 'Взносы'}),
            table(o.financial.payments, ['kind', 'amount', 'currency', 'date', 'decision_number'], {name: 'Подтверждения платежей'})
          ]));
          if (keys.includes('representatives')) parts.push(report('Действующие представители', [table(o.representatives, ['login', 'scopes', 'can_submit', 'start', 'end'], {name: 'Представители'})]));
        }
        show(...parts);
        title.focus();
      } catch (e) {
        if (ok(r)) failure(e, cabinet);
      }
    }
    async function memberOrgs(scope, write = false) {
      const d = await api('/api/cabinet7', 'GET');
      return (d.organizations || []).filter(o => (write ? o.write_scopes: o.scopes || []).includes(scope));
    }
    async function staffOrgs() {
      const d = await api('/api/organizations', 'GET');
      return d.items || [];
    }
    async function chooseMembersOrgs(scope, write = false) {
      return role === 'member' ? memberOrgs(scope, write): staffOrgs();
    }
    async function listSC(after = 0) {
      let r = start();
      try {
        const promises = [api(SC + '?limit=100' + (after ? '&after=' + after: '') + (valid(orgId) ? '&org=' + Number(orgId): ''), 'GET'), api(SC + '/notices', 'GET')];
        if (role === 'member') promises.push(memberOrgs('selfcontrol', true)); else if (role === 'kau') promises.push(api(SC + '/referrals', 'GET'));
        const [d, n, extra] = await Promise.all(promises);
        if (!ok(r)) return;
        const title = heading('Самоконтроль'),
          tools = h('div', null, 'c7-toolbar'),
          parts = [title, tools, msg('Учебный чек-лист. Отрицательный ответ сам по себе не создаёт нарушения, риска или санкции.')];
        if (role === 'member' && extra.length) tools.append(btn('Создать чек-лист', () => go(() => newSC(extra)), 'primary'));
        tools.append(btn('Обновить', () => go(() => listSC(after))));
        if (role === 'kau') parts.push(table(extra.items, ['question_id', 'org_id', 'state', 'created_at'], {name: 'Переданные мне замечания', open: x => go(() => refDetail(x))}));
        else parts.push(window.RegistryTable.table(
          d.items || [],
          [{label: 'Чек-лист', value: x => 'Чек-лист №' + x.id}, ...columns(d.items || [], ['org_id', 'period_start', 'period_end', 'deadline', 'state', 'template_version'])],
          {name: 'Чек-листы', open: x => go(() => openSC(x.id)), total: d.total, format: display}
        ));
        if (after) tools.append(btn('К первой странице', () => go(() => listSC(0))));
        if (d.next_after) tools.append(btn('Загрузить следующую страницу', () => go(() => listSC(d.next_after))));
        parts.push(report('Уведомления', [window.RegistryTable.table(
          n.items || [],
          [{label: 'Событие', value: x => display(x.event)}, ...columns(n.items || [], ['created', 'read'])],
          {name: 'Уведомления', open: x => go(() => notice(x)), format: display}
        )]));
        show(...parts);
        onNavigate?.(null, '');
        title.focus();
      } catch (e) {
        if (ok(r)) failure(e, () => listSC(after));
      }
    }
    async function notice(n) {
      let r = rev;
      try {
        if (!n.read) await api(SC + '/notices/' + n.id + '/read', 'POST', {});
        if (!ok(r)) return;
        if (role === 'kau') {
          const d = await api(SC + '/referrals', 'GET');
          if (ok(r)) {
            const f = d.items.find(x => x.id === n.referral_id);
            if (f) refDetail(f); else listSC();
          }
        } else openSC(n.case_id);
      } catch (e) {
        tell(e.message, true);
      }
    }
    async function newSC(orgs) {
      let r = start();
      try {
        const t = await api(SC + '/templates', 'GET');
        if (!ok(r)) return;
        const f = h('div', null, 'c7-form'),
          selectOrg = select('org_id', orgs.map(o => [o.id, o.title]), valid(orgId) && orgs.some(o => o.id === Number(orgId)) ? orgId: orgs[0].id),
          template = select('template_version', t.items.map(x => [x.version, 'Учебный шаблон ' + x.version]), t.current_version);
        const [a, startDate] = field('period_start', 'Начало периода', 'date'),
          [b, endDate] = field('period_end', 'Конец периода', 'date'),
          [c, due] = field('deadline', 'Срок передачи', 'date');
        add(
          f,
          label('Организация', selectOrg),
          label('Версия шаблона', template),
          a,
          b,
          c,
          btn(
            'Создать черновик',
            () => mutate(SC, {
              org_id: Number(selectOrg.value),
              template_version: Number(template.value),
              period_start: startDate.value,
              period_end: endDate.value,
              deadline: due.value
            }, drawSC),
            'primary'
          )
        );
        show(heading('Новый учебный чек-лист'), btn('К списку', () => go(() => listSC())), f);
        track(f);
      } catch (e) {
        if (ok(r)) failure(e, () => listSC());
      }
    }
    async function openSC(id) {
      if (!valid(id)) return;
      let r = start();
      try {
        const d = await api(SC + '/' + Number(id), 'GET');
        if (ok(r)) drawSC(d);
      } catch (e) {
        if (ok(r)) failure(e, listSC);
      }
    }
    async function mutate(path, data, done) {
      if (busy || !live()) return;
      busy = true;
      const r = rev;
      try {
        const result = await api(path, 'POST', data);
        if (ok(r)) {
          busy = false;
          done(result);
          tell('Учебное действие сохранено.');
        }
      } catch (e) {
        if (ok(r)) {
          tell(e.message || 'Действие не выполнено', true);
          if ([401, 403, 404].includes(Number(e.status))) show(heading('Доступ прекращён'), msg('Текущая запись более недоступна.', true), btn('К списку', () => listSC()));
        }
      } finally {
        busy = false;
      }
    }
    const scAction = (d, a, fields = {}, reason = 'Учебное действие') => mutate(SC + '/' + d.id + '/action', {action: a, version: d.version, reason, ...fields}, drawSC);
    function drawSC(d) {
      const parts = [
        heading('Чек-лист №' + d.id),
        btn('К списку', () => go(() => listSC())),
        msg(display(d.state) + ' · ' + d.period_start + ' — ' + d.period_end + ' · срок ' + d.deadline + ' · шаблон ' + d.template_version + ' · версия ' + d.version)
      ];
      const form = h('div', null, 'c7-form'), groups = [], enabled = d.capabilities || {}, editable = enabled.save === true;
      for (const q of d.questions || []) {
        const row = h('fieldset', null, 'c7-question');
        row.append(h('legend', q.title));
        const answer = d.answers?.[q.id] || {};
        if (editable) {
          const choices = [['', 'Выберите ответ'], ['yes', 'Да'], ['no', 'Нет'], ['unknown', 'Нет сведений'], ['not_applicable', 'Неприменимо']],
            s = select('answer-' + q.id, choices, answer.answer || ''),
            [rl, reason] = field('reason-' + q.id, 'Основание / комментарий', 'textarea', answer.reason || '');
          add(row, label('Ответ', s), rl);
          const refs = [];
          for (const f of (d.files || []).filter(f => f.question_id === q.id)) {
            const x = h('input');
            x.type = 'checkbox';
            x.name = 'evidence-' + f.id;
            x.checked = (answer.evidence_ids || []).includes(f.id);
            refs.push([x, f.id]);
            row.append(label('Доказательство ' + f.name, x));
          }
          groups.push([q.id, s, reason, refs]);
        } else row.append(msg('Ответ: ' + display(answer.answer)), h('p', answer.reason || ''));
        form.append(row);
      }
      const answerBase = snapshot(form), uploadForm = h('div', null, 'c7-form');
      let uploadBase = snapshot(uploadForm);
      if (editable) form.append(btn(
        'Сохранить ответы',
        () => {
          if (changed(uploadForm, uploadBase)) {
            tell('Сначала прикрепите или очистите выбранный файл.', true);
            return;
          }
          const answers = {};
          for (const [id, s, reason, refs] of groups) if (s.value) answers[id] = {answer: s.value, reason: reason.value, evidence_ids: refs.filter(([x]) => x.checked).map(([, id]) => id)};
          return scAction(d, 'save', {answers}, 'Ручное сохранение ответов');
        },
        'primary'
      ));
      if (enabled.submit) form.append(btn('Передать на проверку', () => {
        if (dirty()) {
          tell('Сначала сохраните ответы и прикрепите выбранные доказательства.', true);
          return;
        }
        return scAction(d, 'submit', {}, 'Передача учебного чек-листа');
      }));
      parts.push(form);
      if (enabled.upload) {
        const file = h('input');
        file.type = 'file';
        file.name = 'file';
        file.accept = '.txt,.pdf,.png,.jpg,.jpeg,.docx,.xlsx,.pptx';
        const ques = select('question_id', d.questions.map(x => [x.id, x.title]), d.questions[0]?.id),
          [rl, reason] = field('upload_reason', 'Основание вложения', 'textarea');
        add(
          uploadForm,
          heading('Прикрепить доказательство'),
          label('Вопрос', ques),
          label('Файл до 512 КБ', file),
          rl,
          btn('Прикрепить файл', async() => {
            if (changed(form, answerBase)) {
              tell('Сначала вручную сохраните ответы.', true);
              return;
            }
            const f = file.files?.[0],
              ext = f?.name.split('.').at( -1).toLowerCase(),
              mime = {
                txt: 'text/plain',
                pdf: 'application/pdf',
                png: 'image/png',
                jpg: 'image/jpeg',
                jpeg: 'image/jpeg',
                docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
              }[ext];
            if (!f || !mime || f.size < 1 || f.size > 512 * 1024 || !reason.value.trim()) {
              tell('Выберите допустимый файл и укажите основание.', true);
              return;
            }
            const r = rev;
            try {
              const bytes = new Uint8Array(await f.arrayBuffer());
              if (!ok(r)) return;
              let s = '';
              for (let i = 0; i < bytes.length; i += 8192) s += String.fromCharCode(...bytes.subarray(i, i + 8192));
              await mutate(SC + '/' + d.id + '/files', {version: d.version, question_id: ques.value, name: f.name, mime, reason: reason.value, content_b64: btoa(s)}, drawSC);
            } catch (e) {
              tell(e.message, true);
            }
          })
        );
        uploadBase = snapshot(uploadForm);
        parts.push(uploadForm);
      }
      const files = (d.files || []).map(f => ({...f}));
      parts.push(report('Доказательства', [window.RegistryTable.table(
        files,
        [{label: 'Файл', value: x => x.name, render: x => btn(x.name, () => download(d.id, x), 'linkbutton')}, ...columns(files, ['question_id', 'size', 'sha256', 'stamp'])],
        {name: 'Доказательства', format: display}
      )]));
      const staffForm = enabled.assign || enabled.return || enabled.review || enabled.refer || enabled.link_task ? staffControls(d): null;
      if (staffForm) parts.push(staffForm);
      const submissions = d.submissions || [];
      parts.push(report('Неизменяемые переданные версии', [window.RegistryTable.table(
        submissions,
        [{label: 'Версия', value: x => x.version}, ...columns(submissions, ['stamp', 'sha256'])],
        {name: 'Переданные версии', open: x => go(() => submission(d, x)), format: display}
      )]), report('История', [table(d.history || [], ['version', 'action', 'state', 'stamp', 'reason'], {name: 'История'})]));
      if (d.referrals?.length) parts.push(report('Ручные передачи', [table(d.referrals, ['question_id', 'state', 'reason'], {name: 'Ручные передачи', open: x => go(() => refDetail(x, d))})]));
      show(...parts);
      track([form, uploadForm, ...(staffForm ? [staffForm]: [])]);
      onNavigate?.(d.id, 'Чек-лист №' + d.id);
    }
    function submission(d, s) {
      const rows = Object.entries(s.answers || {}).map(([k, a]) => ({question: s.questions?.find(q => q.id === k)?.title || k, answer: display(a.answer), reason: a.reason}));
      show(
        heading('Переданная версия ' + s.version),
        btn('К чек-листу', () => openSC(d.id)),
        msg('Контрольная сумма: ' + s.sha256),
        window.RegistryTable.table(
          rows,
          [{label: 'Вопрос', value: x => x.question}, {label: 'Ответ', value: x => x.answer}, {label: 'Основание', value: x => x.reason}],
          {name: 'Ответы переданной версии'}
        ),
        report('Доказательства', [window.RegistryTable.table(
          s.files || [],
          [{label: 'Файл', value: x => x.name, render: x => btn(x.name, () => download(d.id, x), 'linkbutton')}, ...columns(s.files || [], ['sha256', 'size'])],
          {name: 'Доказательства версии'}
        )])
      );
    }
    function staffControls(d) {
      const w = h('section', null, 'c7-section'), a = d.capabilities;
      w.append(heading('Ручная проверка'));
      const [l, reason] = field('staff_reason', 'Основание действия', 'textarea');
      w.append(l);
      const reasonOK = () => reason.value.trim() || '';
      const send = (act, fields = {}) => reasonOK() ? scAction(d, act, fields, reasonOK()): tell('Укажите основание действия.', true);
      if (a.review) w.append(btn('Проверено', () => send('review'), 'primary'));
      if (a.return) w.append(btn('Вернуть на доработку', () => send('return')));
      if (a.assign || a.refer) w.append(btn(a.assign ? 'Назначить проверяющего': 'Подготовить ручную передачу', () => {
        if (reasonOK()) assignment(d, a.assign ? 'assign': 'refer', reasonOK()); else tell('Укажите основание действия.', true);
      }));
      if (a.link_task && d.referrals?.some(x => x.state === 'prepared')) {
        const ref = select('referral', d.referrals.filter(x => x.state === 'prepared').map(x => [x.id, 'Передача №' + x.id]), d.referrals.find(x => x.state === 'prepared').id),
          [tl, task] = field('task_id', 'ID существующего поручения', 'number');
        add(
          w,
          label('Передача', ref),
          tl,
          btn('Связать поручение', () => {
            if (valid(task.value)) send('link_task', {referral_id: Number(ref.value), task_id: Number(task.value)}); else tell('Укажите ID поручения.', true);
          })
        );
      }
      return w;
    }
    async function assignment(d, action, reason) {
      const r = start();
      try {
        const data = await api(SC + '/' + d.id + '/candidates', 'GET');
        if (!ok(r)) return;
        const f = h('div', null, 'c7-form'),
          people = action === 'assign' ? data.reviewers: data.specialists,
          who = select('specialist', people.map(x => [actorKey(x), x.login + ' · ' + display(x.role)]), '');
        f.append(label('Специалист', who));
        let q, proof = [];
        if (action === 'refer') {
          const subs = d.submissions?.at( -1),
            questions = (subs?.questions || []).filter(x => ['no', 'unknown'].includes(subs.answers?.[x.id]?.answer));
          q = select('question_id', questions.map(x => [x.id, x.title]), questions[0]?.id);
          const checks = h('div');
          function renderProof() {
            checks.replaceChildren();
            proof = [];
            for (const x of (subs?.files || []).filter(x => x.question_id === q.value)) {
              const c = h('input');
              c.type = 'checkbox';
              c.name = 'ref-proof-' + x.id;
              proof.push([c, x.id]);
              checks.append(label(x.name, c));
            }
          }
          q.addEventListener('change', () => {
            renderProof();
          });
          renderProof();
          add(f, label('Замечание', q), checks, msg('Передача вручную, без автоматического создания риска или санкции.'));
        }
        f.append(btn(
          action === 'assign' ? 'Назначить': 'Подготовить передачу',
          () => {
            const person = actorFrom(people, who.value);
            if (!person) {
              tell('Выберите действующего специалиста.', true);
              return;
            }
            if (action === 'assign') return scAction(d, 'assign', {reviewer: person}, reason);
            const ids = proof.filter(([x]) => x.checked).map(([, id]) => id);
            if (!ids.length) {
              tell('Выберите доказательство из переданной версии.', true);
              return;
            }
            return scAction(d, 'refer', {specialist: person, question_id: q.value, evidence_ids: ids}, reason);
          },
          'primary'
        ));
        show(heading(action === 'assign' ? 'Назначение проверяющего': 'Подготовка передачи'), btn('К чек-листу', () => go(() => openSC(d.id))), f);
        track(f);
      } catch (e) {
        if (ok(r)) failure(e, () => openSC(d.id));
      }
    }
    function refDetail(x, d) {
      show(
        heading('Передача №' + x.id),
        btn(d ? 'К чек-листу': 'К списку', () => d ? openSC(d.id): listSC()),
        msg(display(x.state)),
        h('h3', x.question?.title || x.question_id),
        msg('Ответ: ' + display(x.answer?.answer)),
        h('p', x.answer?.reason || ''),
        h('p', x.reason || ''),
        window.RegistryTable.table(
          x.evidence || [],
          [{label: 'Доказательство', value: y => y.name, render: y => btn(y.name, () => download(x.case_id, y), 'linkbutton')}, ...columns(x.evidence || [], ['sha256', 'size'])],
          {name: 'Переданные доказательства'}
        ),
        ...(x.task_id ? [btn('Открыть связанное поручение', () => nav('tasks6', x.task_id, x.org_id))]: [msg('Связь с поручением ещё не оформлена.')])
      );
    }
    async function download(id, file) {
      const r = rev;
      try {
        const res = await fetch(SC + '/' + id + '/files/' + file.id, {headers: {Authorization: 'Bearer ' + token}, cache: 'no-store', credentials: 'same-origin'});
        if (!res.ok) throw Error('Доказательство недоступно');
        const blob = await res.blob();
        if (!ok(r)) return;
        const url = URL.createObjectURL(blob), a = h('a');
        a.href = url;
        a.download = String(file.name).split(/[\\/]/).at( -1);
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (e) {
        tell(e.message, true);
      }
    }
    async function reps(selected = orgId) {
      const r = start();
      try {
        const orgs = await chooseMembersOrgs('representatives');
        if (!ok(r)) return;
        const chosen = orgs.find(o => o.id === Number(selected)) || orgs[0];
        if (!chosen) {
          show(heading('Представители'), msg('Нет доступных организаций.'));
          return;
        }
        const d = await api(REP + '?org=' + chosen.id, 'GET');
        if (!ok(r)) return;
        const menu = select('representative_org', orgs.map(o => [o.id, o.title]), chosen.id);
        menu.addEventListener('change', () => go(() => reps(Number(menu.value))));
        const op = h('div', null, 'c7-toolbar');
        op.append(label('Организация', menu));
        if (d.can_request) op.append(btn('Запросить представителя', () => go(() => repForm(chosen, orgs)), 'primary'));
        const displayRows = role === 'member' ? (d.items || []).filter(x => ['applied', 'future'].includes(x.state)): d.items || [];
        show(
          heading('Представители'),
          op,
          report('Назначения', [table(displayRows, ['login', 'scopes', 'can_submit', 'state', 'start', 'end'], {name: 'Назначения', open: x => go(() => repDetail(x, chosen))})]),
          report('Заявки', [table(d.requests || [], ['login', 'scopes', 'can_submit', 'state', 'start', 'end'], {name: 'Заявки', open: x => go(() => repDetail(x, chosen))})])
        );
      } catch (e) {
        if (ok(r)) failure(e, () => reps(selected));
      }
    }
    function repForm(org) {
      const f = h('div', null, 'c7-form'),
        [ll, login] = field('rep_login', 'Логин нового представителя'),
        [sl, start] = field('rep_start', 'Начало полномочий', 'datetime-local'),
        [el, end] = field('rep_end', 'Окончание полномочий', 'datetime-local'),
        [rl, reason] = field('rep_reason', 'Основание', 'textarea'),
        scope = [],
        write = h('input');
      write.type = 'checkbox';
      write.name = 'rep_write';
      f.append(ll, sl, el, rl, heading('Индивидуальные области'));
      for (const k of ['profile', 'contracts', 'documents', 'selfcontrol', 'representatives']) {
        const c = h('input');
        c.type = 'checkbox';
        c.name = 'scope-' + k;
        scope.push([c, k]);
        f.append(label(display(k), c));
      }
      f.append(label('Разрешить подачу и изменения в выбранных областях', write), btn(
        'Подать заявку',
        () => {
          try {
            const scopes = scope.filter(([c]) => c.checked).map(([, k]) => k);
            if (!login.value.trim() || !reason.value.trim() || !scopes.length || !start.value || !end.value) throw Error('Заполните заявку и сроки.');
            return mutate(
              REP,
              {
                org_id: org.id,
                login: login.value.trim(),
                scopes,
                start: new Date(start.value).toISOString(),
                end: new Date(end.value).toISOString(),
                reason: reason.value.trim(),
                can_submit: !!write.checked
              },
              () => reps(org.id)
            );
          } catch (e) {
            tell(e.message, true);
          }
        },
        'primary'
      ));
      show(heading('Заявка на представителя'), btn('К списку', () => go(() => reps(org.id))), f);
      track(f);
    }
    function repDetail(d, org) {
      const f = h('div', null, 'c7-form'),
        caps = d.capabilities || {},
        [rl, reason] = field('rep_action_reason', 'Основание действия', 'textarea');
      if (Object.values(caps).some(Boolean)) f.append(rl);
      const actions = [
        ['confirm', 'Подтвердить', caps.confirm],
        ['return', 'Вернуть', caps.confirm],
        ['reject', 'Отклонить', caps.confirm],
        ['apply', 'Технически оформить', caps.apply],
        ['revoke', 'Отозвать', caps.revoke]
      ];
      for (const [a, t, enabled] of actions) if (enabled) f.append(btn(t, () => {
        if (!reason.value.trim()) {
          tell('Укажите основание.', true);
          return;
        }
        return mutate(
          REP + '/' + d.id + '/action',
          {action: a, version: d.version, reason: reason.value.trim()},
          next => {
            if (next.password) {
              const pwd = next.password;
              show(
                heading('Одноразовые учебные данные'),
                msg('Сохраните пароль сейчас. После закрытия этой записи он больше не отображается.'),
                h('p', 'Логин: ' + next.login),
                h('p', 'Пароль: ' + pwd, 'c7-credential'),
                btn('Закрыть', () => reps(org.id))
              );
            } else reps(org.id);
          }
        );
      }));
      show(
        heading('Представитель ' + d.login),
        btn('К списку', () => go(() => reps(org.id))),
        msg(display(d.state) + ' · версия ' + d.version),
        info(d, ['scopes', 'can_submit', 'start', 'end', 'reason']),
        f
      );
      track(f);
    }
    if (section === 'cabinet7') await cabinet(); else if (section === 'representatives7') await reps(); else if (section === 'selfcontrol7') {
      if (valid(initialId) && role !== 'kau') await openSC(Number(initialId)); else await listSC();
    } else show(msg('Раздел недоступен.', true));
  }
  window.Cabinet7UI = Object.freeze({render});
})();
