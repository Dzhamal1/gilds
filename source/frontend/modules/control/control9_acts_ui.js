/* Часть 9: акты КК. Для члена — разрешённая версия; вручение и подписи только учебные записи. */
(function() {
  'use strict';
  const C = window.Control9UI, {h, add, cap, btn, section, info, table, display, date, int, msg} = C;
  const actions = {
    revise: 'Новая редакция',
    review_kau: 'Согласовать КАУ',
    chair_approve: 'Подтвердить учебный акт КК',
    return_for_revision: 'Вернуть на доработку',
    record_delivery: 'Зафиксировать учебное вручение',
    extend_objections: 'Согласовать срок возражений',
    object: 'Подать возражение',
    committee_vote: 'Учебное подтверждение члена КК',
    committee_review: 'Оформить учебное рассмотрение КК',
    recheck: 'Повторная сверка',
    close: 'Снять акт с контроля',
    handoff_dk: 'Подготовить пакет для части 10 (ДК)'
  };
  const anaNames = {
    risks: 'Рейтинговая оценка и риски',
    dynamics: 'Динамика нарушений и устранения',
    contracts: 'Договорные сведения / риски сроков',
    forecast: 'Прогноз и неопределённость',
    recommendations: 'Рекомендации и мониторинг'
  };
  const outcomes = [['no_violation', 'Нет подтверждённых нарушений'], ['recheck', 'Повторная проверка'], ['handoff', 'Подготовить материалы ДК']];
  const cols = [
    {label: 'Акт', value: x => 'Акт №' + x.id},
    {label: 'Проверка', value: x => x.inspection_id},
    {label: 'Организация', value: x => x.organization},
    {label: 'Состояние', value: x => x.state, status: true},
    {label: 'Редакция', value: x => x.revision},
    {label: 'Получение', value: x => x.receipt_date, format: date},
    {label: 'Возражения до', value: x => x.objection_due, format: date}
  ];
  function resultInfo(p, d, s) {
    const member = s.role === 'member', n = section('Акт', 'Учебная фиксация. Не юридическая подпись и не внешняя отправка.');
    n.append(info(d, [
      ['organization', 'Организация ID'],
      ['inspection_id', 'Проверка ID'],
      ['state', 'Состояние'],
      ['revision', 'Редакция'],
      ['receipt_date', 'Получено', date],
      ['objection_due', 'Срок возражений', date],
      ['public_act_sha256', 'SHA-256 публичной версии']
    ]));
    const body = member ? (d.result ?? d.public_act?.result): d.snapshot?.result;
    n.append(info({result: body}, [['result', 'Разрешённый итог']]));
    if (!member) {
      n.append(
        info(d.snapshot || {}, [['place', 'Место'], ['reason', 'Основание']]),
        info(d.snapshot?.program || {}, [
          ['procedure', 'Форма'],
          ['program_version', 'Версия программы'],
          ['checklist_version', 'Версия чек-листа'],
          ['completed_at', 'Завершение проверки', date],
          ['act_due', 'Срок акта', date],
          ['calendar', 'Календарь']
        ]),
        info(d.deadlines || {}, Object.keys(d.deadlines || {}).map(k => [k, k, date]))
      );
      for (const w of Array.isArray(d.deadline_warnings) ? d.deadline_warnings: []) n.append(msg(typeof w === 'string' ? w: display(w)));
    }
    const findings = member ? (d.findings || d.public_act?.findings || []): (d.snapshot?.manifest?.findings || []);
    n.append(table(
      findings,
      [
        {label: 'Замечание', value: x => x.id},
        {label: 'Норма', value: x => (x.norm?.document || '') + ' · ' + (x.norm?.clause || '')},
        {label: 'Срок', value: x => x.deadline, format: date},
        ...(!member ? [{label: 'Описание', value: x => x.description}, {label: 'Состояние', value: x => x.state}]: [])
      ],
      'Выбранные обоснованные замечания',
      member ? undefined: x => s.nav('control9-findings', x.id)
    ));
    p.append(n);
  }
  function tabs(s, d) {
    const t = [['Обзор', p => resultInfo(p, d, s)], ['Возражения', p => {
      const n = section('Возражения', 'Отдельные неизменяемые поступления; просрочка не означает согласие.');
      n.append(table(
        d.objections || [],
        [{label: 'Текст', value: x => x.body}, {label: 'Дата', value: x => x.stamp, format: date}, {label: 'Срок', value: x => x.late ? 'Позднее срока': 'По сроку'}],
        'Возражения'
      ));
      p.append(n);
    }]];
    if (s.role === 'member') {
      t.push(['Мои доказательства', p => {
        const n = section('Мои доказательства возражений');
        n.append(table(
          (d.evidence || []).filter(x => x.purpose === 'object'),
          [{label: 'Файл', value: x => x.name, render: x => btn(x.name || 'Вложение', () => s.download(d, x), 'linkbutton')}, {label: 'SHA-256', value: x => x.sha256}],
          'Собственные доказательства'
        ));
        p.append(n);
      }]);
      return t;
    }
    if (s.role === 'uit') return t;
    t.splice(
      1,
      0,
      ['Аналитическая записка', p => {
        const n = section('Обязательная аналитическая записка', 'Разрешённые внутренние данные; выводы сохраняются с версией.');
        n.append(info(d.snapshot?.analysis || {}, Object.entries(anaNames)));
        p.append(n);
      }]
    );
    t.push(['Доказательства и вручение', p => {
      const f = section('Учебные доказательства');
      f.append(table(
        d.evidence || [],
        [
          {label: 'Файл', value: x => x.name, render: x => btn(x.name || 'Вложение', () => s.download(d, x), 'linkbutton')},
          {label: 'Назначение', value: x => x.purpose},
          {label: 'SHA-256', value: x => x.sha256},
          {label: 'Дата', value: x => x.stamp, format: date}
        ],
        'Доказательства'
      ));
      const n = section('Экземпляры и получение', 'Два экземпляра одинаковой публичной редакции.');
      n.append(table(d.copies || [], [{label: 'Экземпляр', value: x => x.copy_no}, {label: 'Адресат', value: x => x.recipient}, {label: 'SHA-256', value: x => x.sha256}], 'Экземпляры'), table(
        d.receipts || [],
        [
          {label: 'Исход', value: x => x.outcome},
          {label: 'Дата получения', value: x => x.receipt_date, format: date},
          {label: 'Дата записи', value: x => x.stamp, format: date}
        ],
        'Учебное вручение'
      ));
      p.append(f, n);
    }]);
    t.push(['Рассмотрение и ДК', p => {
      const n = section('Учебное рассмотрение КК', 'Независимые отметки и протокол; не официальный кворум или решение ДК.');
      n.append(table(d.votes || [], [{label: 'Участник', value: x => x.actor}, {label: 'Выбор', value: x => x.vote}, {label: 'Дата', value: x => x.stamp, format: date}], 'Учебные подтверждения'));
      const pkg = section('Пакет следующей части');
      if (d.handoff) pkg.append(info(d.handoff, [['state', 'Состояние'], ['sha256', 'SHA-256'], ['created', 'Дата', date], ['sent_at', 'Получение/передача', date]]), msg(d.handoff.state === 'stale' ? 'Пакет устарел. Требуется новая сверка.': 'Локальный пакет готов. Получение ДК не подтверждено; производство и мера не созданы.')); else pkg.append(msg('Пакет ДК не сформирован.'));
      p.append(n, pkg);
    }]);
    t.push(['История', p => {
      const n = section('История акта');
      n.append(table(
        d.history || [],
        [
          {label: 'Версия', value: x => x.version},
          {label: 'Действие', value: x => actions[x.action] || x.action},
          {label: 'Участник', value: x => x.actor},
          {label: 'Дата', value: x => x.stamp, format: date},
          {label: 'Основание', value: x => x.reason}
        ],
        'История'
      ));
      p.append(n);
    }]);
    return t;
  }
  async function listExtra(s, root, heading, d, n) {
    if (!['cc', 'kau'].includes(s.role)) return;
    let rows = [];
    try {
      if (s.listState.inspection_id) {
        const x = await s.api('/api/control9/schedule/inspections/' + s.listState.inspection_id, 'GET');
        if (Number(x?.id) === Number(s.listState.inspection_id) && C.canCreateForInspection(x, s.role, 'act_create')) rows = [x];
      } else rows = (await s.selectInspect('act_create')).filter(x => C.canCreateForInspection(x, s.role, 'act_create'));
    } catch{}
    if (!s.active(n)) return;
    if (rows.length) heading.append(btn('Новый акт', () => s.create(rows), 'primary', 'create')); else heading.append(btn('К проверкам', () => s.nav('control9-inspections')));
  }
  function contentFields(ed, snapshot) {
    const an = {};
    for (const [k, l] of Object.entries(anaNames)) an[k] = ed.field('analysis_' + k, l, 'textarea', snapshot?.analysis?.[k] || '', true);
    const result = ed.field('result', 'Итог, доступный члену', 'textarea', snapshot?.result || ''),
      place = ed.field('place', 'Место', 'text', snapshot?.place || '');
    return () => ({
      analysis: Object.fromEntries(Object.entries(an).map(([k, x]) => [k, x.value.trim()])),
      result: result.value.trim(),
      place: place.value.trim()
    });
  }
  async function createForm(s, rows, ed) {
    const i = ed.select('inspection_id', 'Проверка', [['', 'Выберите'], ...rows.map(x => [String(x.id), x.title || 'Проверка №' + x.id])], rows.length === 1 ? String(rows[0].id): '', true),
      slot = h('div');
    ed.grid.append(slot);
    let pg = null, choices = () => [], epoch = 0;
    async function refresh() {
      const gen = ++epoch, seq = s.seq(), inter = s.interaction();
      pg = null;
      slot.replaceChildren();
      if (!C.idOK(i.value)) return;
      try {
        const d = await s.api('/api/control9/acts/inspections/' + int(i.value), 'GET');
        if (!s.active(seq, inter) || gen !== epoch) return;
        pg = d.program;
        const fs = h('fieldset', null, 'c9-checkboxes'), checks = [];
        fs.append(h('legend', 'Замечания (не включаются автоматически)'));
        for (const x of d.findings || []) {
          const c = h('input');
          c.type = 'checkbox';
          c.name = 'finding_ids';
          c.value = String(x.id);
          checks.push(c);
          fs.append(add(h('label', x.subject_key || 'Замечание №' + x.id), c));
        }
        if (!checks.length) fs.append(msg('Связанных проверенных замечаний нет.'));
        choices = () => checks.filter(x => x.checked).map(x => int(x.value));
        slot.replaceChildren(fs);
      } catch (e) {
        if (s.active(seq, inter) && gen === epoch) slot.replaceChildren(msg(e?.message || 'Проверка недоступна', true));
      }
    }
    i.addEventListener('change', () => refresh());
    await refresh();
    const content = contentFields(ed);
    return () => {
      if (!pg || !C.idOK(pg.inspection_version)) throw Error('Не получен утверждённый снимок проверки.');
      return {
        inspection_id: int(i.value),
        inspection_version: Number(pg.inspection_version),
        finding_ids: choices(),
        ...content()
      };
    };
  }
  async function actionForm(s, d, a, ed) {
    if (a === 'revise') {
      const c = await s.api('/api/control9/acts/inspections/' + d.inspection_id, 'GET');
      const ids = ed.checks('finding_ids', 'Подтверждённые замечания', (c.findings || []).map(x => [x.id, x.subject_key || '№' + x.id]), (d.snapshot?.manifest?.findings || []).map(x => x.id)),
        body = contentFields(ed, d.snapshot);
      return () => ({inspection_version: int(c.program?.inspection_version), finding_ids: ids(), ...body()});
    }
    let extras = () => ({});
    if (a === 'review_kau') {
      const out = ed.select('outcome', 'Решение', [['approve', 'Согласовано'], ['return', 'Возврат']], 'approve');
      extras = () => ({outcome: out.value});
    }
    if (a === 'record_delivery') {
      const out = ed.select('outcome', 'Исход вручения', [['received', 'Получено'], ['refused', 'Отказ'], ['absent', 'Отсутствовал']], 'received'),
        r = ed.field('received_date', 'Дата получения', 'date', C.today(), false);
      extras = () => ({outcome: out.value, received_date: out.value === 'received' ? r.value: null});
    }
    if (a === 'extend_objections') {
      const n = ed.field('new_due', 'Новый согласованный срок', 'date', d.objection_due || '');
      extras = () => ({new_due: n.value});
    }
    if (a === 'object') {
      const body = ed.field('text', 'Возражение', 'textarea'),
        fs = ed.checks(
          'finding_ids',
          'Конкретные пункты (без выбора — акт в целом)',
          (d.findings || d.public_act?.findings || []).map(x => [x.id, 'Замечание №' + x.id + ' · ' + (x.norm?.clause || '')])
        );
      extras = () => ({text: body.value.trim(), finding_ids: fs()});
    }
    if (a === 'committee_vote') {
      const out = ed.select('vote', 'Учебный выбор', outcomes, 'no_violation');
      extras = () => ({vote: out.value});
    }
    if (a === 'committee_review') {
      const out = ed.select('outcome', 'Результат', outcomes, 'no_violation'),
        n = ed.field('meeting_number', 'Номер протокола'),
        r = ed.field('meeting_result', 'Мотивированный результат', 'textarea');
      extras = () => ({outcome: out.value, meeting: {number: n.value.trim(), result: r.value.trim()}});
    }
    const proof = ed.file('evidence', 'Учебное доказательство TXT/PDF до 256 КБ', true);
    return async() => ({...extras(), evidence: await C.filePayload(proof.files?.[0], 256 * 1024, true)});
  }
  const spec = {
    base: '/api/control9/acts',
    title: 'Акты КК',
    createTitle: 'Новый проект акта',
    inspectionFilter: true,
    inspectionCreateCapability: 'act_create',
    columns: cols,
    detailTitle: d => 'Акт №' + d.id,
    tabs,
    actions,
    roleAction: (r, a) => r === 'member' ? a === 'object': !['uit', 'president'].includes(r) && a !== 'object',
    actionTab: {
      review_kau: 'Аналитическая записка',
      record_delivery: 'Доказательства и вручение',
      extend_objections: 'Возражения',
      object: 'Возражения',
      committee_vote: 'Рассмотрение и ДК',
      committee_review: 'Рассмотрение и ДК',
      handoff_dk: 'Рассмотрение и ДК',
      recheck: 'Рассмотрение и ДК',
      close: 'Рассмотрение и ДК'
    },
    listExtra,
    createForm,
    actionForm
  };
  window.Control9ActsUI = Object.freeze({render: (root, opts) => C.createController(root, opts, spec).run()});
})();
