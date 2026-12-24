/* Дисциплинарные карточки. Решения внешнего заседания регистрируются в учебном реестре, не принимаются автоматически. */
(function() {
  'use strict';
  const C = window.Control9UI,
    F = window.FlowRecordUI,
    {h, section, btn, msg, cap, date, int, lines} = C,
    {flow, proof, literal: L, options: O, check, pairs, cols, recordTable, files, history} = F;
  const base = '/api/discipline10/cases',
    kinds = [['court', 'Судебный акт'], ['government', 'Госнадзор'], ['complaint', 'Жалоба'], ['finance', 'Финансовый пакет']],
    outcomes = [
      ['apply', 'Применить меру'],
      ['refuse', 'Отказать'],
      ['extend', 'Продлить'],
      ['remove', 'Снять меру'],
      ['terminate', 'Прекратить'],
      ['recommend_exclusion', 'Рекомендовать исключение']
    ],
    measures = [
      ['warning', 'Предупреждение'],
      ['prescription', 'Предписание'],
      ['fine', 'Штраф'],
      ['suspension', 'Приостановление'],
      ['recommend_exclusion', 'Рекомендация исключения'],
      ['none', 'Без меры']
    ];
  const labels = {
    register: 'Зарегистрировать учебное поступление',
    return_intake: 'Вернуть материалы',
    schedule_meeting: 'Назначить заседание',
    record_notice: 'Зафиксировать учебное извещение',
    submit_material: 'Представить объяснение / материал',
    register_external_decision: 'Зарегистрировать результат внешнего заседания',
    confirm_record: 'Независимо подтвердить запись',
    return_record: 'Вернуть запись на уточнение',
    record_decision_delivery: 'Зафиксировать вручение решения',
    submit_remediation: 'Представить устранение',
    submit_extension: 'Подать ходатайство о сроке',
    submit_appeal: 'Подать жалобу',
    request_kk_recheck: 'Запросить сверку КК',
    record_kk_result: 'Зафиксировать подтверждённый результат КК',
    register_execution_result: 'Зарегистрировать внешний результат исполнения',
    confirm_execution: 'Подтвердить учебное рассмотрение исполнения',
    prepare_council_handoff: 'Подготовить комплект Совету',
    register_council_receipt: 'Зарегистрировать учебное поступление в Совет',
    register_council_result: 'Зафиксировать внешний результат Совета',
    confirm_council_result: 'Независимо подтвердить запись Совета'
  };
  function form(s, d, a, ed) {
    const text = (k, l, t = 'textarea') => L(ed, k, l, t), f = () => proof(ed);
    if (a === 'register') {
      const r = L(ed, 'recipient_login', 'Логин адресата'), b = check(ed, 'basis_confirmed', 'Опись, основания и актуальность сверены');
      return () => ({recipient_login: r(), basis_confirmed: b.checked});
    }
    if (a === 'return_intake' || a === 'request_kk_recheck' || a === 'return_record') {
      const x = text('comment', 'Мотивированный комментарий');
      return () => ({comment: x()});
    }
    if (a === 'schedule_meeting') {
      const m = L(ed, 'meeting_date', 'Дата заседания', 'date'), x = text('agenda', 'Повестка');
      return () => ({meeting_date: m(), agenda: x()});
    }
    if (a === 'record_notice' || a === 'record_decision_delivery') {
      const r = a === 'record_notice' ? L(ed, 'recipient_login', 'Точный адресат'): null,
        o = O(ed, 'outcome', 'Зафиксированный исход', [['received', 'Получено'], ['refused', 'Отказ'], ['absent', 'Неявка']], 'received'),
        p = f();
      return async() => ({...r && {recipient_login: r()}, outcome: o(), ...await p()});
    }
    if (['submit_material', 'submit_remediation', 'submit_extension', 'submit_appeal'].includes(a)) {
      const k = a === 'submit_material' ? O(ed, 'kind', 'Вид', [['explanation', 'Объяснение'], ['objection', 'Возражение'], ['motion', 'Ходатайство'], ['evidence', 'Доказательство']], 'explanation'): null,
        t = text('text', 'Текст'),
        p = f(),
        idx = a === 'submit_remediation' ? O(ed, 'term_index', 'Точное требование', (d.requirements || []).map((x, i) => [String(i), x.requirement || 'Требование ' + (i + 1)]), '0'): null;
      return async() => ({...k && {kind: k()}, ...idx && {term_index: Number(idx())}, text: t(), ...await p()});
    }
    if (a === 'record_kk_result') {
      const i = L(ed, 'inspection_id', 'ID подтверждённой проверки КК', 'number'), x = text('finding_ids', 'ID замечаний, через запятую');
      return () => ({inspection_id: int(i()), finding_ids: x().split(/[ ,\n]+/).filter(Boolean).map(int)});
    }
    if (a === 'register_external_decision') {
      const dt = L(ed, 'meeting_date', 'Фактическая дата заседания', 'date'),
        r = text('roster', 'Фактический состав: строка логин | присутствовал (да/нет) | отвод (да/нет)'),
        yes = L(ed, 'for', 'Фактически голосов за', 'number'),
        no = L(ed, 'against', 'Фактически против', 'number'),
        ab = L(ed, 'abstained', 'Воздержались', 'number'),
        o = O(ed, 'outcome', 'Зафиксированный исход', outcomes, 'apply'),
        m = O(ed, 'measure', 'Мера по внешнему протоколу', measures, 'warning'),
        terms = text('terms', 'Требования: строка требование | YYYY-MM-DD (можно оставить пустым)'),
        result = text('result', 'Мотивированный итог'),
        protocol = L(ed, 'protocol', 'Реквизиты внешнего учебного протокола'),
        p = f();
      ed.grid.append(h('p', 'Голосование не проводится здесь. Введите агрегаты уже состоявшегося заседания; состав и компетенцию сверяет сервер.', 'c9-help'));
      const policy = ed.field('policy_review', 'Отдельное подтверждение спорного правила (если нужно)', 'file', '', false);
      policy.accept = '.txt,.pdf';
      return async() => {
        const roster = lines(r()).map(line => {
          const [login, present, recused] = line.split('|').map(x => x.trim());
          if (!login || !['да', 'нет'].includes(present) || !['да', 'нет'].includes(recused)) throw Error('Проверьте строки состава');
          return {login, present: present === 'да', recused: recused === 'да'};
        });
        return {
          meeting_date: dt(),
          roster,
          votes: {for: C.num(yes()), against: C.num(no()), abstained: C.num(ab())},
          outcome: o(),
          measure: o() === 'recommend_exclusion' ? 'recommend_exclusion': o() === 'apply' ? m(): null,
          terms: lines(terms()).map(line => {
            const [requirement, due] = line.split('|').map(x => x.trim());
            if (!requirement || !due) throw Error('Укажите требование и срок');
            return {requirement, due};
          }),
          result: result(),
          protocol: protocol(),
          ...await p(),
          ...policy.files?.[0] && {policy_review: await C.filePayload(policy.files[0], 256 * 1024, true)}
        };
      };
    }
    if (a === 'confirm_execution' || a === 'register_execution_result') {
      const p = L(ed, 'protocol', 'Внешний учебный протокол'), ev = f();
      return async() => ({protocol: p(), ...await ev()});
    }
    if (['confirm_record', 'prepare_council_handoff', 'register_council_receipt', 'confirm_council_result'].includes(a)) return f();
    if (a === 'register_council_result' && s.options.part12) {
      const i = L(ed, 'governance_decision_id', 'ID удостоверенного решения Совета из единого реестра', 'number'), ev = f();
      ed.grid.append(h(
        'p',
        'Выберите удостоверенное решение Совета в едином реестре и приложите точную копию протокола. Результат и полномочия сверяются сервером, заново вводить агрегаты не требуется.',
        'c9-help'
      ));
      ed.grid.append(btn('Единый реестр решений', () => s.navigate?.('governance12-decisions'), 'linkbutton'));
      return async() => ({governance_decision_id: int(i()), ...await ev()});
    }
    if (a === 'register_council_result') {
      const r = text('result', 'Фактический результат'),
        p = L(ed, 'protocol', 'Реквизиты учебного протокола'),
        dt = L(ed, 'meeting_date', 'Дата внешнего заседания', 'date'),
        roster = text('roster', 'Состав: логин | присутствовал да/нет | отвод да/нет'),
        yes = L(ed, 'for', 'За по протоколу', 'number'),
        no = L(ed, 'against', 'Против по протоколу', 'number'),
        ab = L(ed, 'abstained', 'Воздержались по протоколу', 'number'),
        quorum = L(ed, 'quorum_reference', 'Основание и подтверждение кворума'),
        ev = f();
      return async() => ({
        result: r(),
        protocol: p(),
        meeting_date: dt(),
        roster: lines(roster()).map(z => {
          const [login, present, recused] = z.split('|').map(v => v.trim());
          if (!login || !['да', 'нет'].includes(present) || !['да', 'нет'].includes(recused)) throw Error('Проверьте состав');
          return {login, present: present === 'да', recused: recused === 'да'};
        }),
        votes: {for: C.num(yes()), against: C.num(no()), abstained: C.num(ab())},
        quorum_reference: quorum(),
        ...await ev()
      });
    }
    throw Error('Действие требует отдельной согласованной формы');
  }
  function create(s, ed) {
    const organization = L(ed, 'organization', 'ID доступной организации', 'number'),
      kind = O(ed, 'kind', 'Тип материала', kinds, 'court'),
      subject = L(ed, 'subject', 'Предмет'),
      reference = L(ed, 'reference', 'Документированное основание', 'textarea'),
      effective = L(ed, 'effective_date', 'Дата вступления / факта', 'date'),
      packet = L(ed, 'finance_act_id', 'ID финансового акта (только финансовая ветвь)', 'number', '', false),
      p = proof(ed);
    return async() => ({
      organization: int(organization()),
      kind: kind(),
      subject: subject(),
      reference: reference(),
      effective_date: effective(),
      ...kind() === 'finance' && {finance_act_id: int(packet())},
      ...await p()
    });
  }
  function tabs(s, d) {
    const t = [
      ['Обзор', p => {
        p.append(section('Состояние дела', 'Учебная фиксация. Не юридическое производство и не санкция автоматически.'), pairs(d, [
          ['organization', 'Организация'],
          ['kind', 'Основание'],
          ['intake_state', 'Поступление'],
          ['decision_state', 'Решение'],
          ['execution_state', 'Исполнение'],
          ['appeal_state', 'Жалоба'],
          ['received_at', 'Зафиксировано поступление', date],
          ['due', 'Срок', date]
        ]));
        if (Array.isArray(d.readiness)) p.append(section('Готовность'), recordTable(d.readiness, [['Материал', 'item'], ['Состояние', 'state'], ['Ответственный', 'owner'], ['Срок', 'due', date]], 'Готовность')); else if (d.readiness) p.append(section('Готовность'), pairs(d.readiness, [['source', 'Исходный материал'], ['notice', 'Извещение'], ['meeting', 'Заседание'], ['decision', 'Решение']])); else p.append(msg('Сведения о готовности не представлены.'));
        if (Array.isArray(d.timeline)) p.append(section('Единая шкала событий'), recordTable(d.timeline, [['Событие', x => x.action || x.event || x.label], ['Дата', x => x.stamp || x.at || x.date, date], ['Состояние', 'state'], ['Основание', 'reason']], 'Шкала событий'));
      }],
      ['Материалы', p => {
        p.append(section('Разрешённый комплект'), recordTable(d.materials, [['Вид', 'kind'], ['Текст', 'text'], ['Дата', 'stamp', date]], 'Материалы'));
        const ev = (d.materials || []).map(x => x.evidence).filter(Boolean);
        if (d.decision?.evidence) ev.push(d.decision.evidence);
        if (d.notice?.evidence) ev.push(d.notice.evidence);
        if (ev.length && s.role !== 'cc') p.append(files(s, d, ev));
        if (d.source && ['dk', 'president'].includes(s.role)) p.append(pairs(d.source, [['kind', 'Источник'], ['id', 'ID'], ['version', 'Версия'], ['sha256', 'SHA-256'], ['reference', 'Основание']]));
      }],
      ['Заседание', p => {
        p.append(
          section('Факты заседания и уведомления', 'Регистрация внешнего результата; встроенного голосования нет.'),
          pairs(d, [['meeting_date', 'Дата'], ['agenda', 'Повестка']]),
          pairs(d.notice, [['outcome', 'Исход'], ['received_at', 'Получено', date], ['state', 'Состояние']])
        );
        if (d.decision?.votes) p.append(pairs(d.decision.votes, [['for', 'За'], ['against', 'Против'], ['abstained', 'Воздержались']]));
      }],
      ['Решение', p => {
        p.append(section('Зарегистрированная версия', 'Только учебная запись документированного решения.'), pairs(d.decision, [['protocol', 'Протокол'], ['outcome', 'Исход'], ['measure', 'Мера'], ['result', 'Мотивировка'], ['sha256', 'SHA-256'], ['meeting_date', 'Дата']]));
      }],
      ['Исполнение и жалобы', p => {
        p.append(section('Требование / ответ члена / проверка КК', 'Отсутствие ответа не означает виновность или подтверждённое исполнение.'), recordTable(
          d.requirements,
          [
            ['Требование', 'requirement'],
            ['Срок', 'due', date],
            ['Ответ члена', x => Array.isArray(x.member_response) ? x.member_response.map(m => m.text).join(' · '): x.member_response],
            ['Результат КК', 'kk_result']
          ],
          'Сопоставление устранения'
        ));
        if (d.council_package) p.append(pairs(d.council_package, [['type', 'Вид передачи'], ['state', 'Состояние'], ['decision_sha256', 'SHA-256 решения'], ['received_at', 'Поступление', date]]));
        if (d.council_result) p.append(pairs(d.council_result, [['state', 'Состояние'], ['result', 'Результат'], ['protocol', 'Протокол']]));
        if (d.appeals) p.append(recordTable(d.appeals, [['Текст', 'text'], ['Состояние', 'state'], ['Срок', 'due', date]], 'Жалобы'));
      }]
    ];
    if (Array.isArray(d.history) && !['member', 'dk_participant', 'uit'].includes(s.role)) t.push(['История', p => history(p, d.history)]);
    return t;
  }
  const spec = {
    base,
    title: 'Дисциплинарные дела',
    detailTitle: d => d.subject || 'Дело №' + d.id,
    createTitle: 'Новый учебный входящий материал',
    columns: cols(
      ['Дело', x => x.subject || '№' + x.id],
      ['Организация', 'organization'],
      ['Поступление', 'intake_state'],
      ['Решение', 'decision_state'],
      ['Исполнение', 'execution_state'],
      ['Жалоба', 'appeal_state'],
      ['Срок', 'due', date]
    ),
    filters: [['organization', 'ID организации'], [
      'state',
      'Этап',
      [
        ['draft', 'Черновик'],
        ['registered', 'Поступило'],
        ['meeting', 'Заседание'],
        ['confirmed_local', 'Решение подтверждено'],
        ['reported', 'Ответ представлен'],
        ['checking', 'Сверка'],
        ['submitted', 'Жалоба подана'],
        ['closed_local', 'Исполнение закрыто']
      ]
    ]],
    tabs,
    create,
    action: form,
    actions: labels,
    roleAction: (r, a) => !['president', 'uit'].includes(r) && (!['member', 'dk_participant'].includes(r) || ['submit_material', 'submit_remediation', 'submit_extension', 'submit_appeal'].includes(a))
  };
  window.Discipline10UI = Object.freeze({render: (root, o) => flow(root, o, {
    ...spec,
    initialFilters: () => o.section === 'discipline10-incoming' ? {state: 'draft'}: o.section === 'discipline10-appeals' ? {state: 'submitted'}: {}
  })});
})();
