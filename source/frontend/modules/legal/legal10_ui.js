/* Юридические дела: явные этапы по назначению; нет внешней подачи документов или платежей. */
(function() {
  'use strict';
  const C = window.Control9UI,
    F = window.FlowRecordUI,
    {h, section, btn, msg, cap, date, int, lines} = C,
    {flow, proof, literal: L, options: O, pairs, cols, recordTable, files, history} = F;
  const base = '/api/legal10',
    K = [
      ['debt', 'Задолженность'],
      ['contract', 'Договор'],
      ['claim', 'Претензия'],
      ['court', 'Суд'],
      ['enforcement', 'Исполнение'],
      ['bankruptcy', 'Банкротство'],
      ['cf_threat', 'Угроза КФ']
    ],
    ACT = [
      ['claim', 'Претензия'],
      ['lawsuit', 'Иск'],
      ['court_position', 'Позиция в суде'],
      ['appeal', 'Обжалование'],
      ['enforcement', 'Исполнительное производство'],
      ['bankruptcy_claim', 'Требование кредитора'],
      ['settlement', 'Урегулирование'],
      ['cf_payout', 'Проект выплаты КФ'],
      ['risk_notice', 'Уведомление о риске'],
      ['legal_analysis', 'Анализ']
    ],
    FUNDS = [['', 'Не применимо'], ['VV', 'КФ ВВ'], ['ODO', 'КФ ОДО']];
  const options = x => (x || []).map(y => [String(y.id), y.name || y.title || '№' + y.id]),
    ids = (ed, n, label, rows) => ed.checks(n, label, options(rows));
  const labels = {
    open: 'Открыть юридическое дело',
    refresh_source: 'Сверить новую версию источника',
    analysis: 'Записать правовой анализ',
    upload: 'Прикрепить доказательство',
    deadline: 'Зафиксировать срок и основание',
    verify_deadline: 'Независимо проверить срок',
    event: 'Зафиксировать документированный факт',
    verify_event: 'Независимо сверить факт',
    request_close: 'Предложить завершение',
    close: 'Подтвердить завершение',
    draft_action: 'Новый проект юридического действия',
    create_action: 'Новый проект юридического действия',
    review: 'Независимо согласовать проект',
    return: 'Вернуть проект',
    reject: 'Отклонить',
    authorize: 'Подтвердить в пределах полномочия',
    council_record: 'Записать внешнее решение Совета',
    council_confirm: 'Независимо подтвердить запись Совета'
  };
  const roleAction = (r) => r !== 'uit' && r !== 'member' && r !== 'president';
  function create(s, ed) {
    const k = O(ed, 'kind', 'Тип дела', K, 'debt'),
      org = L(ed, 'org_id', 'ID доступной организации', 'number'),
      contract = L(ed, 'contract_id', 'ID договора', 'number', '', false),
      sk = O(
        ed,
        'source_kind',
        'Тип основания',
        [['manual', 'Документированное основание'], ['contract', 'Договор'], ['risk_handoff', 'Переданный риск'], ['finance_packet', 'Финансовый пакет']],
        'manual'
      ),
      sid = L(ed, 'source_id', 'ID источника', 'number', '', false),
      sv = L(ed, 'source_version', 'Версия источника', 'number', '', false),
      ref = L(ed, 'source_reference', 'Ссылка/реквизиты основания'),
      title = L(ed, 'title', 'Название'),
      subject = L(ed, 'subject', 'Предмет', 'textarea'),
      parties = L(ed, 'parties', 'Стороны', 'textarea'),
      amount = L(ed, 'claim_amount', 'Предполагаемая сумма, не подтверждение оплаты', 'text', '', false),
      fund = O(ed, 'fund', 'Вид КФ', FUNDS),
      p = proof(ed);
    return async() => ({
      kind: k(),
      org_id: int(org()),
      contract_id: contract() ? int(contract()): null,
      source: {kind: sk(), id: sid() ? int(sid()): null, version: sv() ? int(sv()): null, reference: ref()},
      title: title(),
      subject: subject(),
      parties: parties(),
      claim_amount: amount() || null,
      fund: fund() || null,
      basis: (await p()).evidence
    });
  }
  function draft(s, d, ed) {
    const k = O(ed, 'kind', 'Вид проекта', ACT, 'claim'),
      title = L(ed, 'title', 'Название'),
      body = L(ed, 'body', 'Проект текста', 'textarea'),
      basis = L(ed, 'basis', 'Правовое основание', 'textarea'),
      e = ids(ed, 'evidence_ids', 'Разрешённые доказательства', d.files),
      amount = L(ed, 'amount', 'Сумма', 'text', '', false),
      fund = O(ed, 'fund', 'Вид КФ', FUNDS);
    return () => ({
      kind: k(),
      title: title(),
      body: body(),
      basis: basis(),
      evidence_ids: e(),
      amount: amount() || null,
      fund: fund() || null
    });
  }
  function awaitableCase(s, d) {
    return s.api(base + '/cases/' + d.case_id, 'GET');
  }
  function action(s, d, a, ed) {
    const f = () => proof(ed);
    if (a === 'analysis') {
      const x = L(ed, 'analysis', 'Правовой анализ', 'textarea'),
        n = L(ed, 'normative_basis', 'Норма, редакция и применимость', 'textarea'),
        e = ids(ed, 'evidence_ids', 'Доказательства', d.files);
      return () => ({analysis: x(), normative_basis: n(), evidence_ids: e()});
    }
    if (a === 'upload') {
      const k = O(
        ed,
        'kind',
        'Назначение файла',
        [
          ['manual_document', 'Документ'],
          ['court_document', 'Судебный документ'],
          ['financial_document', 'Финансовый документ'],
          ['director_authority', 'Полномочие ГД'],
          ['power_of_attorney', 'Доверенность'],
          ['council_protocol', 'Протокол Совета'],
          ['delivery_proof', 'Факт вручения'],
          ['external_record', 'Внешняя запись']
        ],
        'manual_document'
      ),
        p = f();
      return async() => ({file: {...(await p()).evidence, kind: k()}});
    }
    if (a === 'refresh_source') {
      const v = L(ed, 'source_version', 'Новая версия', 'number', d.source?.version || '', false),
        id = L(ed, 'source_id', 'ID источника', 'number', d.source?.id || '', false),
        r = L(ed, 'source_reference', 'Реквизиты', 'text', d.source?.reference || ''),
        p = f();
      return async() => ({
        source: {kind: d.source?.kind, id: id() ? int(id()): null, version: v() ? int(v()): null, reference: r()},
        basis: (await p()).evidence
      });
    }
    if (a === 'deadline') {
      const t = L(ed, 'deadline_type', 'Тип срока'),
        n = L(ed, 'normative_basis', 'Процессуальное основание и редакция', 'textarea'),
        o = L(ed, 'observed_at', 'Дата зафиксированного события', 'date'),
        due = L(ed, 'due_at', 'Срок по подтверждённому основанию', 'date'),
        ev = O(ed, 'evidence_id', 'Доказательство', options(d.files));
      return () => ({deadline_type: t(), normative_basis: n(), observed_at: o(), due_at: due(), evidence_id: int(ev())});
    }
    if (a === 'verify_deadline' || a === 'verify_event') {
      const key = a === 'verify_deadline' ? 'deadline_id': 'event_id',
        x = O(ed, key, 'Точный факт', options(a === 'verify_deadline' ? d.deadlines: d.events));
      return () => ({[key]: int(x())});
    }
    if (a === 'event') {
      const k = L(ed, 'event_kind', 'Тип документированного события'),
        o = L(ed, 'observed_at', 'Дата факта', 'date'),
        r = L(ed, 'reference', 'Реквизиты'),
        ev = O(ed, 'evidence_id', 'Доказательство', options(d.files)),
        act = O(ed, 'action_id', 'Связанный проект', [['', 'Не применимо'], ...options(d.actions)]),
        amount = L(ed, 'amount', 'Фактическая сумма (если применимо)', 'text', '', false);
      return () => ({
        event_kind: k(),
        observed_at: o(),
        reference: r(),
        evidence_id: int(ev()),
        ...act() && {action_id: int(act())},
        ...amount() && {amount: amount()}
      });
    }
    if (a === 'request_close') {
      const k = O(
        ed,
        'resolution_kind',
        'Документированный итог',
        [
          ['paid_verified', 'Оплата подтверждена отдельно'],
          ['procedure_completed_unpaid', 'Процедура завершена без оплаты'],
          ['other_documented', 'Иной документированный итог']
        ],
        'other_documented'
      ),
        ev = O(ed, 'evidence_id', 'Подтверждающий документ', options(d.files));
      return () => ({resolution_kind: k(), evidence_id: int(ev())});
    }
    if (['draft_action', 'create_action'].includes(a)) return draft(s, d, ed);
    if (a === 'authorize') {
      const m = O(ed, 'mandate_id', 'Действующее полномочие', (d.mandates || []).map(x => [String(x.id), x.action_kind + ' · ' + x.basis]));
      return () => ({mandate_id: int(m())});
    }
    if (a === 'council_record' && s.options.part12) {
      return awaitableCase(s, d).then(caseData => {
        const i = L(ed, 'governance_decision_id', 'ID удостоверенного решения Совета из единого реестра', 'number'),
          e = O(ed, 'evidence_id', 'Точная копия внешнего протокола', options((caseData.files || []).filter(f => f.kind === 'council_protocol')));
        ed.grid.append(h(
          'p',
          'Укажите удостоверенное решение Совета по этому юридическому проекту. Сумма, фонд, версия и доказательство протокола проверяются сервером. В системе не создаётся платёж.',
          'c9-help'
        ), btn('Единый реестр решений', () => s.navigate?.('governance12-decisions'), 'linkbutton'));
        return () => ({governance_decision_id: int(i()), evidence_id: int(e())});
      });
    }
    if (a === 'council_record') {
      const c = awaitableCase(s, d);
      return c.then(caseData => {
        const number = L(ed, 'protocol_number', 'Номер протокола'),
          day = L(ed, 'date', 'Дата внешнего заседания', 'date'),
          listed = L(ed, 'listed', 'Списочный состав', 'number'),
          present = L(ed, 'present', 'Присутствовали', 'number'),
          recused = L(ed, 'recused', 'Отведены', 'number'),
          yes = L(ed, 'for_votes', 'За по протоколу', 'number'),
          no = L(ed, 'against', 'Против', 'number'),
          ab = L(ed, 'abstained', 'Воздержались', 'number'),
          out = O(ed, 'outcome', 'Зафиксированный итог', [['approve', 'Одобрено'], ['refuse', 'Отказано']], 'approve'),
          e = O(ed, 'evidence_id', 'Файл внешнего протокола', options((caseData.files || []).filter(f => f.kind === 'council_protocol'))),
          basis = L(ed, 'basis', 'Основание', 'textarea');
        return () => ({protocol: {
          number: number(),
          date: day(),
          listed: C.num(listed()),
          present: C.num(present()),
          recused: C.num(recused()),
          for_votes: C.num(yes()),
          against: C.num(no()),
          abstained: C.num(ab()),
          outcome: out(),
          evidence_id: int(e()),
          basis: basis()
        }});
      });
    }
    return () => ({});
  }
  function tabs(s, d) {
    return [
      ['Обзор', p => {
        p.append(
          section('Юридическое дело', 'Требование не является взысканием или фактическим платежом; внешняя подача/оплата отключены.'),
          pairs(d, [
            ['org_id', 'Организация'],
            ['kind', 'Вид'],
            ['state', 'Состояние'],
            ['contract_id', 'Договор'],
            ['subject', 'Предмет'],
            ['parties', 'Стороны'],
            ['claim_amount_cents', 'Сумма требования, коп.'],
            ['fund', 'Фонд']
          ]),
          pairs(d.source, [['kind', 'Источник'], ['id', 'ID'], ['version', 'Версия'], ['reference', 'Основание']])
        );
        if (Array.isArray(d.readiness)) p.append(recordTable(d.readiness, [['Проверка', x => x.label || x.item], ['Состояние', x => x.status || x.state], ['Ответственный', 'owner'], ['Срок', 'due', date]], 'Готовность')); else if (d.readiness) p.append(pairs(d.readiness, Object.keys(d.readiness).filter(k => ['analysis', 'source', 'evidence', 'review', 'authority', 'finance', 'closure'].includes(k)).map(k => [k, k])));
      }],
      ['Анализ и материалы', p => {
        p.append(section('Разрешённый анализ'), pairs(d, [['analysis', 'Анализ'], ['normative_basis', 'Нормативное основание']]), files(s, d, d.files || [], 'files'));
      }],
      ['Сроки и факты', p => {
        p.append(
          section('Проверяемые даты', 'Вычисление судебных сроков и юридические последствия не автоматизированы.'),
          recordTable(d.deadlines, [['Тип', 'deadline_type'], ['Основание', 'normative_basis'], ['Дата факта', 'observed_at', date], ['Срок', 'due_at', date], ['Состояние', 'state']], 'Сроки'),
          recordTable(d.events, [['Факт', 'event_kind'], ['Дата', 'observed_at', date], ['Реквизиты', 'reference'], ['Состояние', 'state']], 'Факты')
        );
      }],
      ['Проекты действий', p => {
        p.append(section('Проекты юридических действий'), C.table(d.actions || [], cols(['Проект', x => x.title || '№' + x.id], ['Вид', 'kind'], ['Состояние', 'state'], ['Версия', 'version']), 'Проекты', x => s.navigate?.('legal10-actions', x.id)));
      }],
      ['История', p => history(p, d.history)]
    ];
  }
  const cases = {
    base: base + '/cases',
    title: 'Юридические дела',
    createTitle: 'Новое учебное юридическое дело',
    cursor: 'cursor',
    columns: cols(['Дело', x => x.title || '№' + x.id], ['Организация', 'org_id'], ['Вид', 'kind'], ['Состояние', 'state'], ['Фонд', 'fund']),
    filters: [
      ['q', 'Поиск'],
      ['kind', 'Вид', K],
      ['org_id', 'ID организации'],
      ['state', 'Состояние', [['draft', 'Черновик'], ['open', 'Открыто'], ['closed', 'Закрыто']]]
    ],
    create,
    tabs,
    actions: Object.fromEntries(Object.entries(labels).filter(([a]) => !['review', 'return', 'reject', 'authorize', 'council_record', 'council_confirm'].includes(a))),
    action,
    actionPath: (d, a) => ['draft_action', 'create_action'].includes(a) ? {path: base + '/cases/' + d.id + '/actions', omitAction: true, reload: true}: null,
    roleAction
  };
  const child = {
    base: base + '/actions',
    title: 'Юридические проекты и решения',
    cursor: 'cursor',
    columns: cols(['Проект', x => x.title || '№' + x.id], ['Дело', 'case_id'], ['Вид', 'kind'], ['Состояние', 'state']),
    filters: [
      ['q', 'Поиск'],
      ['kind', 'Вид', ACT],
      [
        'state',
        'Состояние',
        [
          ['draft', 'Черновик'],
          ['reviewed', 'Согласовано'],
          ['returned', 'Возвращено'],
          ['rejected', 'Отклонено'],
          ['council_recorded', 'Совет: запись'],
          ['council_refused', 'Совет: отказ'],
          ['authorized_local', 'Учебно подтверждено']
        ]
      ]
    ],
    tabs: (s, d) => [['Проект', p => p.append(
      section('Документарный проект, не внешняя подача'),
      pairs(d, [
        ['case_id', 'Дело'],
        ['kind', 'Вид'],
        ['state', 'Состояние'],
        ['body', 'Текст проекта'],
        ['basis', 'Основание'],
        ['amount_cents', 'Сумма, коп.'],
        ['fund', 'Фонд']
      ]),
      btn('Связанное дело', () => s.navigate?.('legal10-cases', d.case_id))
    )], ['История', p => history(p, d.history)]],
    actions: Object.fromEntries(Object.entries(labels).filter(([a]) => ['review', 'return', 'reject', 'authorize', 'council_record', 'council_confirm'].includes(a))),
    action,
    roleAction
  };
  const packets = {
    base: base + '/finance-packets',
    title: 'Финансовые пакеты',
    cursor: 'cursor',
    filters: [['kind', 'Источник', [['obligation', 'Начисление'], ['loan_handoff', 'Пакет займа']]], ['org_id', 'ID организации']],
    createTitle: 'Подготовить документированный финансовый пакет',
    create: (s, ed) => {
      const k = O(ed, 'source_kind', 'Источник', [['obligation', 'Начисление'], ['loan_handoff', 'Пакет займа']], 'obligation'),
        id = L(ed, 'source_id', 'ID источника', 'number'),
        v = L(ed, 'source_version', 'Версия', 'number'),
        org = L(ed, 'org_id', 'Организация ID', 'number'),
        day = L(ed, 'as_of', 'Дата сверки', 'date'),
        ev = L(ed, 'evidence_id', 'ID доказательства финансовой сверки', 'number'),
        amount = L(ed, 'verified_amount', 'Точная подтверждённая сумма (необязательно)', 'text', '', false);
      return () => ({
        source_kind: k(),
        source_id: int(id()),
        source_version: int(v()),
        org_id: int(org()),
        as_of: day(),
        evidence_id: int(ev()),
        ...amount() && {verified_amount: amount()}
      });
    },
    columns: cols(['Пакет', x => x.title || '№' + x.id], ['Организация', 'org_id'], ['Источник', 'source_kind'], ['Дата', 'created_at', date]),
    tabs: (s, d) => [['Пакет', p => p.append(
      section('Подтверждённая финансовая опись', 'Взыскание и платежи не создаются этой карточкой.'),
      pairs(d, [['org_id', 'Организация'], ['state', 'Состояние'], ['source_version', 'Версия'], ['source_hash', 'SHA-256'], ['current', 'Актуальность']]),
      pairs(d.snapshot, [
        ['quality', 'Качество'],
        ['coverage', 'Охват'],
        ['as_of', 'Дата сверки', date],
        ['recorded_remaining_cents', 'Учтённый остаток, коп.'],
        ['verified_claim_cents', 'Подтверждённая сумма требования, коп.'],
        ['paid_cents', 'Подтверждённая оплата, коп.'],
        ['notice', 'Оговорка']
      ])
    )]],
    actions: {}
  };
  window.Legal10UI = Object.freeze({render: (root, o) => {
    const s = o.section === 'legal10-actions' ? child: o.section === 'legal10-finance-packets' ? packets: o.section === 'legal10-fund' ? {...cases, title: 'Угрозы компенсационным фондам', initialFilters: () => ({kind: 'cf_threat'})}: cases;
    const active = o.part12 && s === child ? {
      ...s,
      actions: Object.fromEntries(Object.entries(s.actions).filter(([a]) => a !== 'council_confirm')),
      roleAction: (r, a) => a !== 'council_confirm' && roleAction(r, a)
    }: s;
    return flow(root, o, o.role === 'uit' ? {...active, filters: (active.filters || []).filter(f => f[0] === 'state')}: active);
  }});
})();
