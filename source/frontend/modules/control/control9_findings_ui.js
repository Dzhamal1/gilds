/* Часть 9: карточки несоответствий, проверенные ссылки на источники и независимое подтверждение устранения. */
(function() {
  'use strict';
  const C = window.Control9UI;
  const {h, add, cap, btn, section, info, table, display, date, int, lines, msg} = C;
  const actions = {
    attach_source: 'Связать источник',
    add_evidence: 'Добавить доказательство',
    verify: 'Подтвердить замечание',
    remediation: 'Представить устранение',
    verify_remediation: 'Проверить устранение',
    close: 'Снять замечание с контроля',
    recur_propose: 'Предложить повторный эпизод',
    recur_approve: 'Подтвердить повторный эпизод',
    recur_reject: 'Отклонить повторный эпизод'
  };
  const opts = x => [['', 'Выберите'], ...(x || []).filter(y => C.idOK(y.id)).map(y => [String(y.id), y.title || y.name || 'Запись №' + y.id])];
  function evidenceOptions(d, purpose) {
    return (d.evidence || []).filter(x => x.purpose === purpose).map(x => [x.id, x.name || 'Файл №' + x.id]);
  }
  function srcOptions(ctx) {
    const base = Object.entries(ctx.answers || {}).filter(([id, a]) => a?.state === 'confirmed_fact' && Array.isArray(a.evidence_ids) && a.evidence_ids.length).map(([item_id]) => ({type: 'inspection', id: ctx.id, version: ctx.version, item_id})),
      other = Array.isArray(ctx.source_refs) ? ctx.source_refs: [];
    for (const x of other) {
      const type = x.type || x.kind, id = x.id || x.source_id, version = x.version || x.source_version;
      if (['risk', 'selfcontrol'].includes(type) && C.idOK(id) && C.idOK(version)) base.push({type, id: Number(id), version: Number(version)});
    }
    return base;
  }
  async function inspectionPicker(s, ed, rows, selected = null) {
    const i = ed.select('inspection_id', 'Проверка', opts(rows), selected ? String(selected): rows.length === 1 ? String(rows[0].id): '', true);
    const slot = h('div');
    ed.grid.append(slot);
    let refs = [], pick = null, epoch = 0;
    async function update() {
      const serial = ++epoch, seq = s.seq(), interaction = s.interaction();
      const id = Number(i.value);
      slot.replaceChildren();
      if (!C.idOK(id)) {
        refs = [];
        return;
      }
      let ctx = rows.find(x => Number(x.id) === id);
      if (!ctx || !C.idOK(ctx.version) || !ctx.answers) ctx = await s.api('/api/control9/schedule/inspections/' + id, 'GET');
      if (!s.active(seq, interaction) || serial !== epoch) return;
      refs = srcOptions(ctx);
      const [l, x] = C.field('source', 'Источник', 'select', '0', true, refs.map((r, j) => [String(j), display(r.type) + ' №' + r.id + ' · версия ' + r.version + (r.item_id ? ' · пункт ' + r.item_id: '')]));
      pick = x;
      slot.replaceChildren(l);
    }
    i.addEventListener('change', () => update());
    await update();
    return () => {
      const r = refs[Number(pick?.value)];
      if (!r) throw Error('Выберите разрешённый источник.');
      return {inspection_id: int(i.value), source: r};
    };
  }
  const defs = [
    {label: 'Замечание', value: x => x.subject_key || '№' + x.id},
    {label: 'Организация', value: x => x.organization},
    {label: 'Норма', value: x => x.norm?.document + ' · ' + x.norm?.clause},
    {label: 'Эпизод', value: x => x.episode},
    {label: 'Состояние', value: x => x.state, status: true},
    {label: 'Срок', value: x => x.deadline, format: date}
  ];
  function tabs(s, d) {
    const t = [['Обзор', p => {
      const n = section('Сведения', 'Факт, норма и состояние не являются автоматической санкцией.');
      n.append(info(d, [
        ['organization', 'Организация ID'],
        ['canonical_id', 'Корневое замечание'],
        ['episode', 'Эпизод'],
        ['previous_id', 'Предыдущее замечание'],
        ['subject_key', 'Предмет'],
        ['description', 'Описание'],
        ['state', 'Состояние'],
        ['deadline', 'Срок', date],
        ['closed_at', 'Снято', date]
      ]), info(d.norm || {}, [['document', 'Документ'], ['clause', 'Пункт']]));
      for (const i of d.inspection_ids || []) n.append(btn('Проверка №' + i, () => s.nav('control9-inspections', i)));
      p.append(n);
    }]];
    if (s.role === 'kau' || s.role === 'member' || s.role === 'uit') return t;
    t.push(['Источники и файлы', p => {
      const n = section('Связанные источники', 'Разрешённые версии; не копировать чужое дело.');
      n.append(table(
        d.sources || [],
        [
          {label: 'Источник', value: x => x.kind},
          {label: 'ID', value: x => x.source_id},
          {label: 'Версия', value: x => x.source_version},
          {label: 'Проверка', value: x => x.inspection_id},
          {label: 'SHA-256', value: x => x.sha256}
        ],
        'Источники'
      ));
      const f = section('Доказательства');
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
      p.append(n, f);
    }]);
    t.push(['Устранение', p => {
      const n = section('Меры устранения', 'Частичное устранение не закрывает остальные меры.');
      n.append(table(
        d.measures || [],
        [
          {label: 'Мера', value: x => x.title},
          {label: 'Состояние', value: x => x.state, status: true},
          {label: 'Результат проверки', value: x => x.review_reason},
          {label: 'Дата', value: x => x.updated, format: date}
        ],
        'Меры'
      ));
      const recur = section('Повторные эпизоды');
      recur.append(table(
        d.recurrences || [],
        [
          {label: 'Предложение', value: x => x.id},
          {label: 'Проверка', value: x => x.inspection_id},
          {label: 'Состояние', value: x => x.state},
          {label: 'Основание', value: x => x.reason},
          {
            label: 'Новое замечание',
            value: x => x.new_finding_id,
            render: x => x.new_finding_id ? btn('№' + x.new_finding_id, () => s.open(x.new_finding_id), 'linkbutton'): h('span', '—')
          }
        ],
        'Повторные эпизоды'
      ));
      p.append(n, recur);
    }]);
    t.push(['История', p => {
      const n = section('История изменений');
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
    if (s.role !== 'cc') return;
    let rows = [];
    try {
      if (s.listState.inspection_id) {
        const x = await s.api('/api/control9/schedule/inspections/' + s.listState.inspection_id, 'GET');
        if (Number(x?.id) === Number(s.listState.inspection_id) && C.canCreateForInspection(x, s.role, 'finding_create')) rows = [x];
      } else rows = (await s.selectInspect('finding_create')).filter(x => C.canCreateForInspection(x, s.role, 'finding_create'));
    } catch{}
    if (!s.active(n)) return;
    if (rows.length) heading.append(btn('Новое замечание', () => s.create(rows), 'primary', 'create')); else heading.append(btn('К проверкам', () => s.nav('control9-inspections')));
  }
  async function createForm(s, rows, ed) {
    const selection = await inspectionPicker(s, ed, rows, s.listState.inspection_id),
      nd = ed.field('norm_document', 'Документ / норма'),
      nc = ed.field('norm_clause', 'Конкретный пункт'),
      subject = ed.field('subject_key', 'Устойчивый предмет замечания'),
      desc = ed.field('description', 'Фактическое наблюдение', 'textarea'),
      deadline = ed.field('deadline', 'Срок устранения', 'date'),
      measures = ed.field('measures', 'Меры устранения, по одной строке', 'textarea');
    return () => ({
      ...selection(),
      norm: {document: nd.value.trim(), clause: nc.value.trim()},
      subject_key: subject.value.trim(),
      description: desc.value.trim(),
      deadline: deadline.value,
      measures: lines(measures.value)
    });
  }
  async function actionForm(s, d, a, ed) {
    if (a === 'attach_source' || a === 'recur_propose') {
      let rows = await s.selectInspect('finding_create');
      const selected = d.inspection_ids?.[0];
      rows = rows.filter(x => !C.own(x, 'org_id') || Number(x.org_id) === Number(d.organization));
      const choose = await inspectionPicker(s, ed, rows, a === 'attach_source' ? selected: null);
      if (a === 'attach_source') return choose;
      const desc = ed.field('description', 'Новый факт', 'textarea'),
        deadline = ed.field('deadline', 'Срок', 'date'),
        measures = ed.field('measures', 'Меры, по одной строке', 'textarea');
      return () => ({...choose(), description: desc.value.trim(), deadline: deadline.value, measures: lines(measures.value)});
    }
    if (a === 'add_evidence') {
      const purpose = ed.select('purpose', 'Назначение', [['observation', 'Наблюдение'], ...(d.state === 'verified' ? [['remediation', 'Устранение']]: [])], 'observation'),
        file = ed.file('file', 'Доказательство до 512 КБ'),
        scope = ed.select('inspection_id', 'Проверка', opts((d.inspection_ids || []).map(id => ({id, title: 'Проверка №' + id}))), String(d.inspection_ids?.[0] || ''), true);
      return async() => ({purpose: purpose.value, inspection_id: int(scope.value), ...await C.filePayload(file.files?.[0])});
    }
    if (a === 'verify') {
      const selected = ed.checks('evidence_ids', 'Доказательства наблюдения', evidenceOptions(d, 'observation'));
      return () => ({evidence_ids: selected()});
    }
    if (a === 'remediation') {
      const m = ed.select('measure_id', 'Мера', opts((d.measures || []).filter(x => ['open', 'returned'].includes(x.state))), '');
      const e = ed.checks('evidence_ids', 'Доказательства устранения', evidenceOptions(d, 'remediation'));
      return () => ({measure_id: int(m.value), evidence_ids: e()});
    }
    if (a === 'verify_remediation') {
      const m = ed.select('measure_id', 'Представленная мера', opts((d.measures || []).filter(x => x.state === 'submitted')), ''),
        o = ed.select('outcome', 'Решение', [['accepted', 'Подтвердить устранение'], ['returned', 'Вернуть']], 'accepted');
      return () => ({measure_id: int(m.value), outcome: o.value});
    }
    if (['recur_approve', 'recur_reject'].includes(a)) {
      const p = ed.select('proposal_id', 'Предложение повторного эпизода', opts((d.recurrences || []).filter(x => x.state === 'pending')), '');
      return () => ({proposal_id: int(p.value)});
    }
    return () => ({});
  }
  const spec = {
    base: '/api/control9/findings',
    title: 'Несоответствия',
    createTitle: 'Новое замечание',
    search: true,
    inspectionFilter: true,
    inspectionCreateCapability: 'finding_create',
    states: ['draft', 'verified', 'closed'],
    columns: defs,
    detailTitle: d => d.subject_key || 'Замечание №' + d.id,
    tabs,
    actions,
    roleAction: r => r === 'cc',
    actionTab: {
      attach_source: 'Источники и файлы',
      add_evidence: 'Источники и файлы',
      verify: 'Источники и файлы',
      remediation: 'Устранение',
      verify_remediation: 'Устранение',
      close: 'Устранение',
      recur_propose: 'Устранение',
      recur_approve: 'Устранение',
      recur_reject: 'Устранение'
    },
    listExtra,
    createForm,
    actionForm
  };
  window.Control9FindingsUI = Object.freeze({render: (root, opts) => C.createController(root, opts, spec).run()});
})();
