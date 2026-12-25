/* Запросы документов КК. Общий контроллер Control9 проверяет актуальность экрана и версию записи. */
(function() {
  'use strict';
  const C = window.Control9UI, {h, btn, section, info, table, date, int, cap, msg} = C;
  const kinds = {
    initial: 'Первичный комплект',
    supplementary: 'Дополнительный комплект',
    explanation_contradiction: 'Пояснение противоречий',
    explanation_representative: 'Пояснение представителя',
    remediation: 'Подтверждение устранения'
  };
  const actions = {
    approve: 'Утвердить учебный запрос',
    deliver: 'Зафиксировать учебное вручение',
    submit: 'Представить ответ',
    verify: 'Проверить комплект',
    return: 'Вернуть на уточнение'
  };
  function tabs(s, d) {
    const t = [['Запрос', p => {
      const n = section('Запрос материалов', 'Учебный контур. Запрос не отправляется за пределы системы.');
      n.append(info(d, [
        ['organization', 'Организация'],
        ['inspection_id', 'Проверка'],
        ['kind', 'Вид', x => kinds[x] || x],
        ['subject', 'Тема'],
        ['body', 'Содержание'],
        ['state', 'Состояние'],
        ['delivered_at', 'Учебное вручение', date],
        ['due', 'Срок', date]
      ]), info(d.policy || {}, [['source', 'Источник правила'], ['calendar', 'Календарь'], ['warning', 'Оговорка']]));
      if (d.overdue) n.append(msg('Срок прошёл. Ответ по-прежнему принимается.'));
      p.append(n);
    }], ['Ответы и файлы', p => {
      const n = section('Последовательные ответы', 'Учебные версии не перезаписываются. Получение не означает проверки.');
      n.append(table(
        d.responses || [],
        [
          {label: 'Редакция', value: x => x.revision},
          {label: 'Ответ', value: x => x.text},
          {label: 'Дата', value: x => x.stamp, format: date},
          {label: 'Срок', value: x => x.late ? 'Поздний ответ': 'В срок'},
          {label: 'Результат', value: x => x.comment || 'Ожидает проверки'}
        ],
        'Ответы'
      ));
      for (const x of d.responses || []) n.append(table(
        x.evidence || [],
        [{label: 'Файл', value: y => y.name, render: y => btn(y.name, () => s.download(d, y), 'linkbutton')}, {label: 'SHA-256', value: y => y.sha256}],
        'Файлы ответа №' + x.revision
      ));
      p.append(n);
    }]];
    if (s.role !== 'member') t.push(['История', p => {
      const n = section('Учебный журнал');
      n.append(table(
        d.history || [],
        [
          {label: 'Версия', value: x => x.version},
          {label: 'Действие', value: x => actions[x.action] || x.action},
          {label: 'Дата', value: x => x.stamp, format: date},
          {label: 'Основание', value: x => x.reason}
        ],
        'Журнал'
      ));
      if (d.delivery_evidence) n.append(btn('Доказательство вручения', () => s.download(d, {id: d.delivery_evidence, name: 'Доказательство вручения'}), 'linkbutton'));
      p.append(n);
    }]);
    return t;
  }
  async function listExtra(s, root, heading, d, n) {
    if (d.can_create !== true || !['cc', 'kau'].includes(s.role)) return;
    let rows = [];
    try {
      const items=await C.loadChoices(s.api,'/api/control9/schedule/inspections',{mode:'offset',active:()=>s.active(n)});
      rows = items.filter(y => cap(y, 'act_create') || cap(y, 'finding_create') || y.group?.some(g => g.function === 'kau_lead'));
      if (s.listState.inspection_id) rows = rows.filter(y => Number(y.id) === Number(s.listState.inspection_id));
    } catch(e){if(s.active(n))heading.append(msg('Не удалось получить доступные проверки: '+e.message,true));}
    if (s.active(n) && rows.length) heading.append(btn('Новый запрос', () => s.create(rows), 'primary', 'create'));
  }
  async function createForm(s, rows, ed) {
    const i = ed.searchSelect('inspection_id', 'Проверка', rows.map(x => [String(x.id), 'Проверка №' + x.id + ' · Организация №' + x.org_id]), String(rows[0]?.id || '')),
      kind = ed.select('kind', 'Вид запроса', Object.entries(kinds), 'initial'),
      recipient = ed.searchSelect('recipient_login', 'Уполномоченный представитель', [['','Выберите']]),
      subject = ed.field('subject', 'Тема'),
      body = ed.field('request', 'Требуемые материалы', 'textarea'),
      days = ed.field('days', 'Учебный срок, рабочих дней', 'number', '5');
    const live=C.formGuard(s), status=msg('');
    ed.grid.append(status);
    let requestNo=0, ready=false;
    async function refresh() {
      const n=++requestNo;ready=false;recipient.disabled=true;recipient.setChoices([['','Выберите']]);
      if(!i.value)return;
      status.textContent='Получаем доступных представителей…';
      try{
        const list=await C.loadChoices(s.api,'/api/control9/schedule/inspections/'+int(i.value)+'/candidates?kind=request',{mode:'offset',active:()=>live()&&n===requestNo});
        if(!live()||n!==requestNo)return;
        recipient.setChoices(C.named(list));recipient.disabled=false;ready=true;status.textContent=list.length?'':'Нет доступных представителей.';
      }catch(e){if(live()&&n===requestNo)status.textContent=e.message;}
    }
    i.addEventListener('change',refresh);
    await refresh();
    kind.addEventListener('change', () => {
      days.value = String(['supplementary', 'explanation_representative'].includes(kind.value) ? 3: 5);
    });
    ed.grid.append(h('p', 'Учебные сроки определяются отдельно по виду запроса. Для выездной проверки применимость сверяется отдельно.', 'c9-help'));
    return () => {if(!ready||!recipient.value)throw Error('Выберите доступного представителя.');return ({
      inspection_id: int(i.value),
      inspection_version: Number(rows.find(x => Number(x.id) === Number(i.value))?.version),
      kind: kind.value,
      recipient_login: recipient.value.trim(),
      subject: subject.value.trim(),
      request: body.value.trim(),
      days: Number(days.value)
    });};
  }
  function actionForm(s, d, a, ed) {
    if (a === 'deliver') {
      const f = ed.file('evidence', 'Доказательство учебного вручения TXT/PDF до 256 КБ', true);
      return async() => ({evidence: await C.filePayload(f.files?.[0], 256 * 1024, true)});
    }
    if (a === 'submit') {
      const t = ed.field('text', 'Ответ', 'textarea'), f = ed.file('evidence', 'Подтверждающие файлы TXT/PDF до 256 КБ каждый', true);
      f.multiple = true;
      return async() => ({
        text: t.value.trim(),
        evidence: await Promise.all(Array.from(f.files || []).map(x => C.filePayload(x, 256 * 1024, true)))
      });
    }
    if (['verify', 'return'].includes(a)) {
      const c = ed.field('comment', 'Заключение для представителя', 'textarea');
      return () => ({comment: c.value.trim()});
    }
    return () => ({});
  }
  const spec = {
    base: '/api/control9/member-requests',
    title: 'Запросы документов и пояснений',
    createTitle: 'Новый учебный запрос',
    inspectionFilter: true,
    states: ['draft', 'approved', 'delivered', 'submitted', 'returned', 'verified'],
    columns: [
      {label: 'Запрос', value: x => x.subject},
      {label: 'Проверка', value: x => x.inspection_id},
      {label: 'Организация', value: x => x.organization},
      {label: 'Вид', value: x => kinds[x.kind] || x.kind},
      {label: 'Состояние', value: x => x.state, status: true},
      {label: 'Срок', value: x => x.due, format: date}
    ],
    detailTitle: d => d.subject,
    tabs,
    actions,
    roleAction: (r, a) => r === 'member' ? a === 'submit': !['president', 'uit'].includes(r) && a !== 'submit',
    actionTab: {submit: 'Ответы и файлы', verify: 'Ответы и файлы', return: 'Ответы и файлы'},
    listExtra,
    createForm,
    actionForm
  };
  window.Control9MemberUI = Object.freeze({render: (root, opts) => C.createController(root, opts, spec).run()});
})();
