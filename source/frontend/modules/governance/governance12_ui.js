/* Часть 12: регистрация исходов коллегиальных решений, независимая проверка и контроль исполнения. */
(function() {
  'use strict';
  const C = window.Control9UI,
    F = window.FlowRecordUI,
    {h, btn, msg, section, table, cap, date, int, num, lines} = C,
    {flow, proof, literal: L, options: O, check, pairs, cols, recordTable, files, history} = F;
  const base = '/api/governance12',
    orgs = [['council', 'Совет'], ['assembly', 'Общее собрание'], ['director', 'Генеральный директор'], ['president', 'Президент']],
    meetingOrg = orgs.slice(0, 2),
    states = [['draft', 'Черновик'], ['convened', 'Повестка зафиксирована'], ['recorded', 'Внешний результат зарегистрирован']],
    formats = [['in_person', 'Очное'], ['remote', 'Дистанционное'], ['absentee', 'Заочное']],
    kinds = {
      council: [
        'membership_accept',
        'membership_reapply',
        'membership_level_change',
        'membership_payment_extension',
        'membership_exclusion',
        'control_plan',
        'control_plan_next_year',
        'disciplinary_appeal',
        'disciplinary_recommendation',
        'compensation_payout',
        'appoint_director',
        'appoint_committee',
        'council_suspend',
        'council_policy',
        'council_other'
      ],
      assembly: [
        'assembly_charter',
        'assembly_budget',
        'assembly_funds',
        'assembly_elect_council',
        'assembly_elect_president',
        'assembly_appeal_exclusion',
        'assembly_cancel_council',
        'assembly_other'
      ]
    };
  const names = {
    membership_accept: 'Приём члена',
    membership_reapply: 'Повторный приём',
    membership_level_change: 'Уровни ответственности',
    membership_payment_extension: 'Срок оплаты',
    membership_exclusion: 'Исключение',
    control_plan: 'План проверок',
    control_plan_next_year: 'Перенос плана',
    disciplinary_appeal: 'Обжалование ДК',
    disciplinary_recommendation: 'Рекомендация ДК',
    compensation_payout: 'Учебный вопрос о выплате из КФ',
    appoint_director: 'Назначение ГД',
    appoint_committee: 'Назначение комитета',
    council_suspend: 'Приостановление полномочий',
    council_policy: 'Политика Совета',
    council_other: 'Другой вопрос Совета',
    assembly_charter: 'Устав',
    assembly_budget: 'Смета',
    assembly_funds: 'Фонды',
    assembly_elect_council: 'Избрание Совета',
    assembly_elect_president: 'Избрание Президента',
    assembly_appeal_exclusion: 'Жалоба исключённого',
    assembly_cancel_council: 'Отмена решения Совета',
    assembly_other: 'Другой вопрос ОС'
  };
  const readyNames = {
    agenda: 'Повестка',
    premeeting_notice: 'Предварительное уведомление',
    premeeting_materials: 'Материалы до заседания',
    final_materials: 'Итоговый комплект'
  };
  const ready = x => x === true ? 'Подтверждено': x === false ? 'Не подтверждено': 'Нет данных';
  const choose = (ed, key, label, rs, initial = '', optional = false) => {
    const x=ed.searchSelect(key,label,[['',optional?'Не применимо':'Выберите'],...(rs||[]).map(r=>[String(r.id),r.name||r.title||'№'+r.id])],initial,!optional);
    return ()=>x.value;
  };
  const stamp = x => {
    if (!x) return '';
    return x.length === 16 ? x + ':00+03:00': x;
  };
  function meetingCreate(s, ed) {
    const organ = O(ed, 'organ', 'Орган', meetingOrg, 'council'),
      format = O(ed, 'format', 'Формат', formats, 'in_person'),
      title = L(ed, 'title', 'Название'),
      scheduled = L(ed, 'scheduled_at', 'Дата и время (МСК)', 'datetime-local'),
      convened = L(ed, 'convened_on', 'Дата созыва', 'date'),
      initiative = O(ed, 'initiative', 'Инициатива', [['president', 'Президент'], ['director', 'ГД'], ['members', 'Группа участников'], ['council', 'Совет']], 'president'),
      count = L(ed, 'initiative_count', 'Число инициаторов (для группы)', 'number', '', false),
      total = L(ed, 'initiative_total', 'Списочный состав (для группы)', 'number', '', false);
    return () => ({
      organ: organ(),
      format: format(),
      title: title(),
      scheduled_at: stamp(scheduled()),
      convened_on: convened(),
      initiative: initiative(),
      ...initiative() === 'members' && {initiative_count: num(count()), initiative_total: num(total())}
    });
  }
  const evKinds = [
    ['notice', 'Предварительное уведомление'],
    ['pre_materials', 'Доступность материалов до заседания'],
    ['materials', 'Итоговый комплект'],
    ['protocol', 'Протокол'],
    ['mandate', 'Мандат'],
    ['commission', 'Комиссия'],
    ['ballot', 'Доказательство внешнего опроса'],
    ['signature', 'Учебное удостоверение'],
    ['withdrawal', 'Основание отзыва проекта'],
    ['recusal', 'Отвод'],
    ['initiative', 'Инициатива'],
    ['roster', 'Состав']
  ];
  function questionRows(group, q, d, reports) {
    // Отдельные строки вместо ввода технических кодов через разделитель.
    const recused = [], points = [], recBox=h('div',null,'c9-repeating'), pointBox=h('div',null,'c9-repeating');
    group.append(h('h4','Отводы'),recBox,h('h4','Пункты решения'),pointBox);
    let ri=0,pi=0;
    function row(box,values,controls,label) {
      const n=h('fieldset',null,'c9-checkboxes');n.append(h('legend',label));
      for(const [wrapper] of controls)n.append(wrapper);
      const value=controls.map(x=>x[1]);values.push(value);
      n.append(btn('Убрать',()=>{values.splice(values.indexOf(value),1);n.hidden=true;for(const x of value)x.required=false;}));
      box.append(n);
    }
    function rec() {
      const key=q.id+'_'+(++ri);
      row(recBox,recused,[
        C.searchField('recusal_mandate_'+key,'Мандат участника',[['','Выберите'],...(d.roster||[]).map(x=>[x.id,x.member_key || '№'+x.id])]),
        C.searchField('recusal_evidence_'+key,'Доказательство отвода',[['','Выберите'],...(d.evidence||[]).filter(x=>x.kind==='recusal').map(x=>[x.id,x.name||'№'+x.id])])
      ],'Отвод '+ri);
    }
    function point() {
      const key=q.id+'_'+(++pi);
      const [kl,k]=C.field('point_kind_'+key,'Вид пункта','select','information',true,[['information','Информационный'],['instruction','Поручение'],['profile_handoff','Передача в профильный раздел']]),
        title=C.field('point_title_'+key,'Название','text','',false),
        body=C.field('point_body_'+key,'Текст','textarea','',false),
        task=C.searchField('point_task_'+key,'Поручение с представленным отчётом (необязательно)',[['','Не выбрано'],...reports.map(x=>[x.id,x.title || 'Поручение №'+x.id])],'',false);
      row(pointBox,points,[[kl,k],title,body,task],'Пункт '+pi);
    }
    group.append(btn('Добавить отвод',rec,'secondary','add-recusal-'+q.id),btn('Добавить пункт',point,'secondary','add-point-'+q.id));
    point();
    return {
      recused:()=>recused.map(([m,e])=>({mandate_id:int(m.value),evidence_id:int(e.value)})),
      points:()=>points.filter(([k,t,b,a])=>t.value.trim()||b.value.trim()||a.value||k.value!=='information').map(([k,t,b,a])=>{
        if(!t.value.trim()||!b.value.trim())throw Error('Укажите название и текст пункта.');
        return {kind:k.value,title:t.value.trim(),body:b.value.trim(),requires_execution:k.value!=='information',taskId:a.value};
      })
    };
  }
  async function externalRecord(s, d, ed) {
    const actors=await C.loadChoices(s.api,base+'/meetings/'+d.id+'/candidates',{mode:'offset',active:s.active});
    const reports=await C.loadChoices(s.api,base+'/execution?state=reported&organ='+encodeURIComponent(d.organ),{mode:'offset',active:s.active});
    const actorSelect=(key,label,fn)=>{const x=ed.searchSelect(key,label,C.named(actors.filter(a=>a.function===fn)));return ()=>x.value;};
    const numP = L(ed, 'protocol_number', 'Номер состоявшегося протокола'),
      held = L(ed, 'held_on', 'Дата состоявшегося заседания', 'date'),
      chair = actorSelect('chair_login', 'Председательствующий','chair'),
      sec = actorSelect('secretary_login', 'Секретарь','secretary'),
      mand = choose(ed, 'chair_mandate_id', 'Мандат председательствующего', (d.roster || []).map(x => ({...x, title: x.member_key || '№' + x.id})), '', d.organ === 'assembly'),
      pick = (key, label, k, opt = false) => choose(ed, key, label, (d.evidence || []).filter(x => x.kind === k), '', opt);
    const pe = pick('protocol_evidence_id', 'Протокол', 'protocol'),
      me = pick('materials_evidence_id', 'Итоговый комплект', 'materials'),
      ne = pick('notice_evidence_id', 'Предварительное уведомление', 'notice'),
      pre = pick('pre_materials_evidence_id', 'Материалы до заседания', 'pre_materials'),
      re = pick('roster_evidence_id', 'Состав', 'roster'),
      att = ed.checks('attendance', 'Фактически присутствовали (не голосование)', (d.roster || []).map(x => [x.id, x.member_key || '№' + x.id]));
    const substitute = pick('substitute_evidence_id', 'Основание замещения председательствующего', 'mandate', true),
      attendanceProof = (() => {
        const container=h('fieldset',null,'c9-checkboxes'),rows=[];
        container.append(h('legend','Дополнительные факты присутствия'));
        ed.grid.append(container);
        let serial=0;
        function add(){
          const n=++serial,row=h('fieldset',null,'c9-checkboxes'),[ml,m]=C.searchField('attendance_mandate_'+n,'Мандат участника',[['','Выберите'],...(d.roster||[]).map(x=>[x.id,x.member_key||'№'+x.id])]),
            [pl,p]=C.searchField('attendance_proxy_'+n,'Доверенность',[['','Не применимо'],...(d.evidence||[]).filter(x=>x.kind==='mandate').map(x=>[x.id,x.name||'№'+x.id])],'',false),
            [rl,r]=C.field('attendance_representative_'+n,'Ключ представителя по доверенности','text','',false),
            [bl,b]=C.searchField('attendance_ballot_'+n,'Бюллетень',[['','Не применимо'],...(d.evidence||[]).filter(x=>x.kind==='ballot').map(x=>[x.id,x.name||'№'+x.id])],'',false);
          const rec={m,p,r,b};rows.push(rec);row.append(h('legend','Факт '+n),ml,pl,rl);
          if(d.format==='absentee')row.append(bl);
          row.append(btn('Убрать',()=>{rows.splice(rows.indexOf(rec),1);row.hidden=true;m.required=false;}));container.append(row);
        }
        container.append(btn('Добавить факт присутствия',add,'secondary','add-attendance'));
        return () => {
          const used=new Set(),result=new Map(),present=new Set(att());
          for(const {m,p,r,b} of rows){
            const id=int(m.value);if(used.has(id)||!present.has(id))throw Error('Выберите уникального присутствовавшего участника.');
            used.add(id); result.set(id,{...p.value&&{evidence_id:int(p.value)},...r.value.trim()&&{representative_key:r.value.trim()},...b.value&&{ballot_evidence_id:int(b.value)}});
          }
          return result;
        };
      })(),
      poll = d.format === 'absentee' ? L(ed, 'poll_end', 'Зафиксированная дата окончания внешнего опроса', 'date'): null,
      commissions = [];
    if (d.organ === 'assembly') for (const kind of ['mandate', 'counting', 'editorial']) {
      const people = L(ed, 'commission_' + kind, 'Состав комиссии ' + kind + ' (по одному ключу в строке)', 'textarea'),
        ev = pick('commission_evidence_' + kind, 'Протокол комиссии ' + kind, 'commission');
      commissions.push(() => ({kind, member_keys: lines(people()), evidence_id: int(ev())}));
    }
    const questions = [];
    for (const q of d.agenda || []) {
      const group = h('fieldset', null, 'c9-checkboxes');
      group.append(h('legend', q.title || 'Вопрос №' + q.id));
      ed.grid.append(group);
      const fieldQ = (name, label, type = 'number', v = '', required = true) => {
        const [l, x] = C.field(name + '_' + q.id, label, type, v, required);
        group.append(l);
        return () => x.value.trim();
      };
      const yes = fieldQ('yes', 'За'),
        no = fieldQ('no', 'Против'),
        abstain = fieldQ('abstain', 'Воздержались'),
        invalid = fieldQ('invalid', 'Недействительные', 'number', '0'),
        nv = fieldQ('not_voted', 'Не голосовали', 'number', '0'),
        cv = (()=>{const [l,x]=C.field('chair_vote_'+q.id,'Решающий голос председательствующего','select','',false,[['','Не применимо'],['yes','За'],['no','Против']]);group.append(l);return ()=>x.value;})(),
        out=(()=>{const [l,x]=C.field('outcome_'+q.id,'Зафиксированный итог','select','approved',true,[['approved','Одобрено'],['rejected','Отклонено'],['deferred','Отложено']]);group.append(l);return ()=>x.value;})(),
        structured = questionRows(group,q,d,reports);
      group.append(h(
        'p',
        'Для решения о закрытии выберите информационный пункт и поручение с представленным отчётом. Версия и хэш автоматически запрашиваются из разрешённого источника. Само решение не закрывает поручение.',
        'c9-help'
      ));
      let sourceFields = null;
      if (q.kind === 'compensation_payout') {
        const result = await C.loadChoices(s.api,'/api/legal10/actions?kind=cf_payout&state=reviewed',{active:s.active});
        if (!s.active()) throw Error('Сеанс завершён');
        const candidates = result.filter(x => C.idOK(x.id) && x.kind === 'cf_payout' && x.state === 'reviewed' && Number.isSafeInteger(x.amount_cents) && x.amount_cents > 0 && ['VV', 'ODO'].includes(x.fund));
        const [sl, select] = C.searchField('source_id_' + q.id,
          'Проверенный проект юридического действия о выплате',
          [['', 'Выберите проект'], ...candidates.map(x => [String(x.id), '№' + x.id + ' · ' + (x.title || 'Проект') + ' · ' + x.amount_cents + ' коп. · ' + x.fund])]
        );
        group.append(sl);
        const [al, amount] = C.field('amount_cents_' + q.id, 'Зафиксированная сумма, целое число копеек', 'number', '', true),
          [fl, fund] = C.field('fund_' + q.id, 'Компенсационный фонд', 'select', '', true, [['', 'Выберите'], ['VV', 'КФ ВВ'], ['ODO', 'КФ ОДО']]),
          [ol, outcome] = C.field('source_outcome_' + q.id, 'Фактический результат по проекту', 'select', 'approve', true, [['approve', 'Одобрено'], ['refuse', 'Отказано']]);
        amount.min = '1';
        amount.step = '1';
        group.append(
          al,
          fl,
          ol,
          h('p', 'Это регистрация результата внешнего заседания, не перечисление денежных средств. Сумма и фонд сверяются с точной версией проекта.', 'c9-help')
        );
        if (!candidates.length) group.append(msg('Нет доступного независимо проверенного проекта выплаты.'));
        select.addEventListener('change', () => {
          const c = candidates.find(x => x.id === Number(select.value));
          amount.value = c ? String(c.amount_cents): '';
          fund.value = c?.fund || '';
        });
        sourceFields = async() => {
          const id = int(select.value), selected = candidates.find(x => x.id === id), n = Number(amount.value);
          if (!selected || !Number.isSafeInteger(n) || n <= 0 || n !== selected.amount_cents || fund.value !== selected.fund) throw Error('Сумма и фонд должны совпадать с проверенным юридическим проектом.');
          const src = await s.api(base + '/sources/legal10/' + id, 'GET');
          if (src.module !== 'legal10' || src.id !== id || !C.idOK(src.version) || !src.sha256) throw Error('Точная версия источника недоступна');
          return {
            source_ref: {module: 'legal10', id},
            source_version: src.version,
            source_sha256: src.sha256,
            source_payload: {outcome: outcome.value, amount_cents: n, fund: fund.value}
          };
        };
      } else if (q.kind.startsWith('membership_') || ['control_plan', 'control_plan_next_year', 'disciplinary_recommendation', 'disciplinary_appeal'].includes(q.kind)) {
        const sourceId = fieldQ('source_id', 'ID предметного основания', 'number'),
          decisionNo = fieldQ('source_number', 'Реквизиты решения / протокола', 'text'),
          sourceOutcome = fieldQ('source_outcome', 'Предметный итог approve/refuse', 'text', 'approve'),
          registry = fieldQ('registry_number', 'Номер реестра (если применим)', 'text', '', false),
          payments = fieldQ('payments', 'Требования к оплате: entry_fee/vv/odo | сумма 0.00', 'textarea', '', false),
          newDeadline = fieldQ('new_deadline', 'Новый срок (если применим)', 'date', '', false),
          shift = fieldQ('shift_id', 'ID переноса (если применим)', 'number', '', false),
          start = fieldQ('new_start', 'Новая дата и время начала (МСК)', 'datetime-local', '', false),
          end = fieldQ('new_end', 'Новая дата и время окончания (МСК)', 'datetime-local', '', false),
          effectiveDate = q.kind === 'membership_exclusion' ? fieldQ('effective_date', 'Дата вступления исключения в силу (если одобрено)', 'date', '', false): null,
          effectiveBasis = q.kind === 'membership_exclusion' ? fieldQ('effective_basis', 'Подтверждённое основание даты вступления (если одобрено)', 'textarea', '', false): null;
        sourceFields = async() => {
          const member = q.kind.startsWith('membership_'),
            discipline = q.kind.startsWith('disciplinary_'),
            module = member ? 'membership7': discipline ? 'disciplinary10': 'control9',
            id = int(sourceId()),
            src = await s.api(base + '/sources/' + module + '/' + id, 'GET');
          const payment_requirements = Object.fromEntries(lines(payments()).map(z => z.split('|').map(v => v.trim())));
          if (q.kind === 'membership_exclusion' && sourceOutcome() === 'approve' && (!effectiveDate() || !effectiveBasis())) throw Error('Укажите подтверждённую дату и основание вступления исключения в силу.');
          return {
            source_ref: {module, id},
            source_version: src.version,
            source_sha256: src.sha256,
            source_payload: member ? {
              outcome: sourceOutcome(),
              decision_number: decisionNo(),
              registry_number: registry() || null,
              payment_requirements,
              ...q.kind === 'membership_payment_extension' && {new_deadline: newDeadline()},
              ...q.kind === 'membership_exclusion' && sourceOutcome() === 'approve' && {effective_date: effectiveDate(), effective_basis: effectiveBasis()}
            }: discipline ? {result: sourceOutcome(), protocol: decisionNo()}: {
              outcome: sourceOutcome(),
              protocol: decisionNo(),
              ...q.kind === 'control_plan_next_year' && {shift_id: int(shift()), new_start: stamp(start()), new_end: stamp(end())}
            }
          };
        };
      }
      questions.push(async() => ({
        agenda_id: q.id,
        yes: num(yes()),
        no: num(no()),
        abstain: num(abstain()),
        invalid: num(invalid()),
        not_voted: num(nv()),
        recused: structured.recused(),
        chair_vote: cv() || null,
        outcome: out(),
        points: await Promise.all(structured.points().map(async ({taskId,...point}) => {
          const {kind}=point;
          if (taskId) {
            if (kind !== 'information' || point.requires_execution) throw Error('Отчётное поручение допустимо только в информационном пункте без нового исполнения.');
            if (!/^\d+$/.test(taskId)) throw Error('Укажите числовой ID поручения с представленным отчётом.');
            const id = int(taskId), src = await s.api(base + '/sources/governance12_execution/' + id, 'GET');
            if (!s.active() || src.module !== 'governance12_execution' || src.id !== id || !C.idOK(src.version) || !/^([a-f0-9]{64})$/.test(src.sha256 || '')) throw Error('Точная версия представленного отчёта недоступна');
            Object.assign(point, {source_ref: {module: 'governance12_execution', id}, source_version: src.version, source_sha256: src.sha256});
          }
          return point;
        })),
        ...sourceFields && await sourceFields()
      }));
    }
    ed.grid.append(h('p', 'Запишите факты уже состоявшегося внешнего заседания. Не подавайте индивидуальный голос. Состав и пороги проверяет сервер.', 'c9-help'));
    return async() => {
      const byMandate=attendanceProof();
      return ({
      meeting_id: d.id,
      meeting_version: d.version,
      protocol_number: numP(),
      held_on: held(),
      chair_login: chair(),
      secretary_login: sec(),
      chair_mandate_id: mand() ? int(mand()): null,
      protocol_evidence_id: int(pe()),
      materials_evidence_id: int(me()),
      notice_evidence_id: ne() ? int(ne()): null,
      pre_materials_evidence_id: pre() ? int(pre()): null,
      roster_evidence_id: int(re()),
      attendance: att().map(mandate_id => ({mandate_id,...byMandate.get(mandate_id)})),
      questions: await Promise.all(questions.map(x => x())),
      ...substitute() && {substitute_evidence_id: int(substitute())},
      ...poll && {poll_end: poll()},
      ...commissions.length && {commissions: commissions.map(x => x())},
      ...d.prior_record?.state === 'withdrawn' && {supersedes_id: d.prior_record.id}
    });};
  }
  function meetingAction(s, d, a, ed) {
    if (a === 'agenda') {
      const container=h('div',null,'c9-repeating'),rows=[];ed.grid.append(container);
      let serial=0;
      function add(value={}){
        const n=++serial,row=h('fieldset',null,'c9-checkboxes'),
          [kl,k]=C.field('agenda_kind_'+n,'Компетенция','select',value.kind||'',true,[['','Выберите'],...(kinds[d.organ]||[]).map(x=>[x,names[x]])]),
          [tl,t]=C.field('agenda_title_'+n,'Название вопроса','text',value.title||'');
        const rec={k,t};rows.push(rec);row.append(h('legend','Вопрос '+n),kl,tl,btn('Убрать',()=>{rows.splice(rows.indexOf(rec),1);row.hidden=true;k.required=t.required=false;}));container.append(row);
      }
      for(const q of d.agenda?.length?d.agenda:[{}])add(q);
      container.append(btn('Добавить вопрос',()=>add(),'secondary','add-agenda'));
      return () => ({items:rows.map(({k,t})=>{if(!k.value||!t.value.trim())throw Error('Укажите компетенцию и название вопроса');return {kind:k.value,title:t.value.trim()};})});
    }
    if (a === 'evidence') {
      const k = O(ed, 'kind', 'Вид доказательства', evKinds, 'notice'),
        obs = L(ed, 'observed_on', 'Дата зафиксированного факта', 'date'),
        file = ed.file('file', 'Учебный документ TXT/PDF', true);
      return async() => {
        const f = await C.filePayload(file.files?.[0], 256 * 1024, true);
        return {kind: k(), observed_on: obs(), name: f.name, content_b64: f.content_b64};
      };
    }
    if (a === 'register') return externalRecord(s, d, ed);
    return () => ({});
  }
  function meetingTabs(s, d) {
    const t = [
      ['Обзор', p => {
        p.append(section('Календарь заседания', 'Сроки и документарная готовность - разные факты.'), pairs(d, [
          ['organ', 'Орган'],
          ['format', 'Форма'],
          ['scheduled_at', 'Дата и время'],
          ['convened_on', 'Дата созыва', date],
          ['state', 'Состояние'],
          ['initiative', 'Инициатива']
        ]));
        if (d.readiness) p.append(recordTable(Object.entries(readyNames).map(([k, label]) => ({label, value: d.readiness[k]})), [['Проверка', 'label'], ['Наличие доказательства', r => ready(r.value)]], 'Готовность')); else p.append(msg('Сведения о готовности не представлены.'));
      }],
      ['Повестка', p => p.append(section('Вопросы компетенции'), recordTable(d.agenda, [['№', 'id'], ['Вид', r => names[r.kind] || r.kind], ['Вопрос', 'title']], 'Повестка'))],
      ['Материалы', p => p.append(section('Доказательства', 'Предварительные уведомления и ознакомление не заменяются итоговым файлом.'), recordTable(
        d.evidence,
        [['Вид', r => evKinds.find(x => x[0] === r.kind)?.[1] || r.kind], ['Файл', 'name'], ['Дата факта', 'observed_on', date], ['SHA-256', 'sha256']],
        'Опись доказательств'
      ))],
      ['Состав', p => p.append(
        section('Подтверждённый состав'),
        pairs(d, [['roster_count', 'Число мандатов'], ['roster_hash', 'SHA-256 состава']]),
        recordTable(d.roster, [['Мандат', 'id'], ['Участник', 'member_key'], ['Независимый', 'independent']], 'Состав')
      )]
    ];
    return s.role === 'uit' ? t.slice(0, 1): t;
  }
  const meeting = {
    base: base + '/meetings',
    title: 'Календарь и заседания',
    cursor: 'cursor',
    createTitle: 'Новое учебное заседание',
    columns: cols(
      ['Заседание', x => x.title || '№' + x.id],
      ['Орган', 'organ'],
      ['Дата', 'scheduled_at'],
      ['Состояние', 'state'],
      ['Повестка', x => ready(x.readiness?.agenda)],
      ['Материалы заранее', x => ready(x.readiness?.premeeting_materials)],
      ['Итоговый комплект', x => ready(x.readiness?.final_materials)]
    ),
    filters: [['organ', 'Орган', meetingOrg], ['state', 'Этап', states], ['q', 'Поиск']],
    tabs: meetingTabs,
    create: meetingCreate,
    actions: {
      agenda: 'Сохранить повестку',
      evidence: 'Приложить документарное доказательство',
      convene: 'Зафиксировать созыв',
      register: 'Зарегистрировать результат внешнего заседания'
    },
    action: meetingAction,
    actionPath: (d, a) => a === 'evidence' ? {path: base + '/meetings/' + d.id + '/evidence', omitAction: true}: a === 'register' ? {path: base + '/records', omitAction: true, omitVersion: true, target: 'governance12-records'}: null,
    roleAction: r => r !== 'uit'
  };
  function calendarRows(items, open, d) {
    const box = h('div', null, 'gov12-calendar'), groups = new Map();
    box.append(h('p', 'Календарь доступных записей текущей страницы. Пустые месяцы и скрытые записи не подсчитываются.', 'c9-help'));
    for (const x of items) {
      const k = String(x.scheduled_at || '').slice(0, 7) || 'Дата не указана';
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(x);
    }
    if (!groups.size) box.append(msg('Нет доступных заседаний.'));
    for (const [month, rows] of [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
      box.append(h('h3', month), table(rows.sort((a, b) => String(a.scheduled_at).localeCompare(String(b.scheduled_at))), meeting.columns, 'Заседания ' + month, open));
    }
    return box;
  }
  const recordTabs = (s, d) => [
    ['Обзор', p => {
      p.append(section('Документарный протокол', 'Зафиксированный внешний результат, не электронное голосование и не юридическая подпись.'), pairs(d, [
        ['meeting_id', 'Заседание'],
        ['organ', 'Орган'],
        ['protocol_number', 'Номер'],
        ['held_on', 'Дата', date],
        ['state', 'Состояние'],
        ['sha256', 'SHA-256'],
        ['chair_login', 'Председательствующий'],
        ['secretary_login', 'Секретарь']
      ]));
    }],
    ['Вопросы и решения', p => p.append(section('Разрешённые вопросы'), table(
      d.decisions || [],
      cols(['Решение', x => x.title || x.number || '№' + x.id], ['Вид', x => names[x.kind] || x.kind], ['Состояние', 'state'], ['Версия', 'version']),
      'Решения',
      x => s.navigate?.('governance12-decisions', x.id)
    ))],
    ['Удостоверения', p => p.append(section('Учебные независимые подтверждения'), recordTable(d.attestations, [['Роль', 'role'], ['Дата', 'stamp', date], ['Доказательство', 'evidence_id']], 'Подтверждения'))],
    ['История', p => history(p, d.history)]
  ];
  const records = {
    base: base + '/records',
    title: 'Заседания и внешние протоколы',
    cursor: 'cursor',
    columns: cols(['Протокол', x => x.protocol_number || '№' + x.id], ['Орган', 'organ'], ['Дата', 'held_on', date], ['Состояние', 'state']),
    filters: [
      ['organ', 'Орган', meetingOrg],
      [
        'state',
        'Этап',
        [
          ['pending_chair', 'Ожидает председателя'],
          ['pending_secretary', 'Ожидает секретаря'],
          ['sealed', 'Удостоверено'],
          ['withdrawn', 'Отозван проект']
        ]
      ],
      ['q', 'Поиск']
    ],
    tabs: recordTabs,
    actions: {
      attest_chair: 'Учебное удостоверение председательствующего',
      attest_secretary: 'Учебное удостоверение секретаря',
      withdraw_pending: 'Отозвать незавершённый проект с основанием'
    },
    action: async(s, d, a, ed) => {
      const m = await s.api(base + '/meetings/' + d.meeting_id, 'GET');
      const e = choose(ed, 'evidence_id', 'Точное доказательство удостоверения', (m.evidence || []).filter(x => x.kind === (a === 'withdraw_pending' ? 'withdrawal': 'signature')));
      return () => ({evidence_id: int(e())});
    },
    roleAction: r => r !== 'uit'
  };
  async function printExtract(s, d) {
    try {
      const x = await s.api(base + '/decisions/' + d.id + '/extract', 'GET');
      if (!s.active() || x.id !== d.id || x.version !== d.version || x.sha256 !== d.sha256) return;
      const page = h('section', null, 'gov12-print-extract');
      page.append(
        h('h2', x.notice || 'Учебная выписка · не юридически значимая'),
        pairs(x, [
          ['id', 'ID решения'],
          ['number', 'Номер'],
          ['organ', 'Орган'],
          ['outcome', 'Итог'],
          ['version', 'Версия'],
          ['sha256', 'SHA-256'],
          ['registered_at', 'Дата регистрации', date],
          ['title', 'Вопрос']
        ]),
        recordTable(x.points, [['Пункт', 'title'], ['Текст', 'body'], ['Вид', 'kind']], 'Пункты')
      );
      document.body.append(page);
      try {
        window.print?.();
      } finally {
        page.remove?.();
      }
    } catch (e) {
      if (s.active()) window.alert?.(e?.message || 'Выписка недоступна');
    }
  }
  const decisionNames = {
    ...names,
    president_instruction: 'Распоряжение Президента',
    weekly_meeting: 'Еженедельное совещание ГД',
    monthly_meeting: 'Ежемесячное совещание ГД',
    quarterly_report: 'Квартальный отчёт ГД'
  };
  const decisions = {
    base: base + '/decisions',
    title: 'Единый реестр решений',
    cursor: 'cursor',
    columns: cols(
      ['Решение', x => x.title || x.number || '№' + x.id],
      ['Орган', 'organ'],
      ['Вид', x => decisionNames[x.kind] || x.kind],
      ['Номер', 'number'],
      ['Дата', 'registered_at', date],
      ['Исполнение', 'execution_state'],
      ['Срок', x => x.due ?? null, date],
      ['Ответственный', x => Array.isArray(x.responsible) ? x.responsible.join(', '): x.responsible]
    ),
    filters: [
      ['organ', 'Орган', [...meetingOrg, ['president', 'Президент'], ['director', 'Генеральный директор']]],
      ['kind', 'Вид', [...Object.entries(decisionNames)]],
      ['outcome', 'Итог', [['approved', 'Принято'], ['rejected', 'Отклонено'], ['deferred', 'Перенесено'], ['recorded', 'Зарегистрировано']]],
      [
        'execution_state',
        'Исполнение',
        [
          ['not_required', 'Не требуется'],
          ['draft', 'Черновик'],
          ['in_progress', 'В работе'],
          ['overdue', 'Просрочено'],
          ['closed', 'Закрыто'],
          ['unknown', 'Нет данных']
        ]
      ],
      ['due_from', 'Срок с', null, 'date'],
      ['due_before', 'Срок до', null, 'date'],
      ['responsible', 'Точный логин ответственного', null, 'text'],
      ['q', 'Номер или вопрос']
    ],
    tabs: (s, d) => [
      ['Решение', p => p.append(
        section('Удостоверенная версия'),
        pairs(d, [
          ['number', 'Номер'],
          ['organ', 'Орган'],
          ['kind', 'Вид'],
          ['state', 'Состояние'],
          ['title', 'Вопрос'],
          ['sha256', 'SHA-256'],
          ['registered_at', 'Дата', date],
          ['outcome', 'Исход'],
          ['execution_state', 'Исполнение'],
          ['due', 'Срок', date],
          ['responsible', 'Ответственный']
        ]),
        recordTable(d.points, [['Пункт', 'title'], ['Текст', 'body'], ['Вид', 'kind'], ['Исполнение', 'requires_execution']], 'Пункты')
      )],
      ['Исполнение', p => p.append(
        section('Исполнительские черновики Part6'),
        btn('Поручения', () => s.navigate?.('governance12-execution')),
        recordTable(d.execution, [['Поручение', 'title'], ['Состояние', 'state'], ['Срок', 'deadline', date]], 'Исполнение')
      )],
      ['История', p => history(p, d.history)]
    ],
    actions: {},
    extra: (s, d, bar) => {
      if (d.sha256 && s.role !== 'uit') bar.append(btn('Печать учебной выписки', () => printExtract(s, d), 'secondary'));
    }
  };
  const execActions = {
    assign: 'Проверить и назначить исполнителя',
    move_deadline: 'Документировать перенос срока',
    accept: 'Принять поручение',
    start: 'Начать работу',
    report: 'Представить отчёт',
    return: 'Вернуть отчёт',
    transfer: 'Предложить передачу поручения',
    accept_transfer: 'Принять передачу',
    decline_transfer: 'Отклонить передачу',
    cancel_transfer: 'Отменить предложение передачи',
    close: 'Независимо подтвердить закрытие'
  };
  async function execAction(s, d, a, ed) {
    function actorChoice(rows,key,label,fn) {
      const list=rows.filter(x=>x.function===fn), encode=x=>JSON.stringify([x.login,x.role]);
      const field=ed.searchSelect(key,label,[['','Выберите'],...list.map(x=>[encode(x),x.name+' · '+({apu:'АПУ',kau:'КАУ',president:'Президент'}[x.role]||x.role)])]);
      return ()=>{const match=list.find(x=>encode(x)===field.value);if(!match)throw Error('Выберите разрешённого сотрудника.');return {login:match.login,role:match.role};};
    }
    if (a === 'assign') {
      const rows=await C.loadChoices(s.api,base+'/execution/'+d.id+'/candidates?kind=assign',{mode:'offset',active:s.active});
      const ex=actorChoice(rows,'executor_actor','Исполнитель','executor'),
        ctl=actorChoice(rows,'controller_actor','Независимый проверяющий','controller'),
        dl = L(ed, 'deadline', 'Срок', 'date'),
        body = L(ed, 'description', 'Проверенное описание', 'textarea', d.body || '');
      return () => ({executor:ex(),controller:ctl(),deadline:dl(),description:body()});
    }
    if (a === 'move_deadline') {
      const x = L(ed, 'deadline', 'Новый срок', 'date');
      return () => ({deadline: x()});
    }
    if (a === 'transfer') {
      const rows=await C.loadChoices(s.api,base+'/execution/'+d.id+'/candidates?kind=transfer',{mode:'offset',active:s.active});
      const next=actorChoice(rows,'to_actor','Новый исполнитель','executor');
      return () => ({action:'task_action',task_version:d.task?.version,task_action:'transfer',to:next()});
    }
    if (['accept', 'start', 'report', 'return', 'accept_transfer', 'decline_transfer', 'cancel_transfer'].includes(a)) {
      const r = a === 'report' ? L(ed, 'report', 'Отчёт', 'textarea'): null, e = a === 'report' ? L(ed, 'evidence', 'Подтверждение', 'textarea'): null;
      return () => ({action: 'task_action', task_version: d.task?.version, task_action: a, ...r && {report: r(), evidence: e()}});
    }
    if (a === 'close') {
      const id = L(ed, 'closure_decision_id', 'ID подтверждённого решения о закрытии (если требуется)', 'number', '', false),
        pt = L(ed, 'closure_point_id', 'ID пункта', 'number', '', false),
        v = L(ed, 'closure_version', 'Версия', 'number', '', false),
        sha = L(ed, 'closure_sha256', 'SHA-256', 'text', '', false);
      return () => ({
        task_version: d.task?.version,
        ...id() && {closure_decision_id: int(id()), closure_point_id: int(pt()), closure_version: int(v()), closure_sha256: sha()}
      });
    }
    return () => ({});
  }
  const execution = {
    base: base + '/execution',
    title: 'Исполнение решений',
    columns: cols(['Поручение', x => x.title || '№' + x.id], ['Орган', 'organ'], ['Состояние', 'state'], ['Срок', 'deadline', date], ['Исполнитель', x => x.executor?.login]),
    filters: [['organ', 'Орган', orgs], ['state', 'Этап', [['draft', 'Черновик'], ['issued', 'Назначено'], ['closed', 'Закрыто']]], ['q', 'Поиск']],
    tabs: (s, d) => [
      ['Поручение', p => p.append(
        section('Проверяемый исполнительский пункт', 'Черновик не назначен автоматически; результат не означает закрытие.'),
        pairs(d, [
          ['decision_id', 'Решение'],
          ['decision_version', 'Версия решения'],
          ['decision_sha256', 'SHA-256 решения'],
          ['point_id', 'Пункт'],
          ['state', 'Состояние'],
          ['body', 'Содержание'],
          ['initial_deadline', 'Первоначальный срок', date],
          ['deadline', 'Действующий срок', date],
          ['task_id', 'Поручение Part6']
        ]),
        pairs(d.executor, [['login', 'Исполнитель'], ['role', 'Роль']]),
        pairs(d.controller, [['login', 'Проверяющий'], ['role', 'Роль']])
      )],
      ['Отчёт и проверка', p => p.append(
        section('Связанный факт Part6'),
        pairs(d.task, [['state', 'Состояние'], ['report', 'Отчёт'], ['evidence', 'Доказательство'], ['version', 'Версия']]),
        ...d.task?.pending_transfer ? [
          section('Ожидается ответ на передачу'),
          pairs(d.task.pending_transfer.to, [['login', 'Предлагаемый исполнитель'], ['role', 'Роль']]),
          pairs(d.task.pending_transfer, [['stamp', 'Дата предложения', date], ['reason', 'Основание']])
        ]: []
      )],
      ['История', p => history(p, d.history)]
    ],
    actions: execActions,
    action: execAction,
    roleAction: r => r !== 'uit'
  };
  const servicesBase = base + '/services',
    serviceKinds = [['aho', 'АХО'], ['agent', 'Агент'], ['committee', 'Комитет']],
    serviceMetrics = {
      today: 'Задачи сегодня',
      overdue: 'Просрочено',
      pending_approval: 'Ожидает проверки',
      completed: 'Закрыто за период'
    };
  async function newRequest(s, ed, listData) {
    const allowed = listData?.capabilities?.create_kinds || [],
      k = O(ed, 'kind', 'Служба', serviceKinds.filter(x => allowed.includes(x[0])), allowed[0] || ''),
      type = L(ed, 'request_type', 'Тип заявки / рекомендации (repair, procurement, service, asset / contact, followup, report / recommendation, review)'),
      title = L(ed, 'title', 'Название'),
      desc = L(ed, 'description', 'Содержание', 'textarea');
    let organizations = [];
    if (allowed.includes('agent')) {
      const x = await s.api(servicesBase + '/organizations', 'GET');
      organizations = x.items || [];
    }
    const org = choose(ed, 'org_id', 'Назначенная организация (агент)', organizations, '', true),
      committee = O(ed, 'committee', 'Код комитета', [['', 'Не применимо'], ['technical', 'Технический'], ['development', 'Развитие'], ['public_procurement', 'Закупки']]);
    return () => ({
      kind: k(),
      request_type: type(),
      title: title(),
      description: desc(),
      ...k() === 'agent' && {org_id: int(org())},
      ...k() === 'committee' && {committee: committee()}
    });
  }
  async function serviceAction(s, d, a, ed) {
    if (a === 'assign') {
      const candidates = await s.api(servicesBase + '/candidates?request_id=' + d.id, 'GET'),
        x = O(ed, 'executor', 'Исполнитель', (candidates.items || []).map(y => [y.login, y.name || y.login])),
        due = L(ed, 'due', 'Срок', 'date');
      return () => ({executor: x(), due: due()});
    }
    if (a === 'report') {
      const x = L(ed, 'result', 'Отчёт', 'textarea'), f = choose(ed, 'evidence_id', 'Подтверждающий файл', d.files);
      return () => ({result: x(), evidence_id: int(f())});
    }
    if (a === 'upload') {
      const f = ed.file('file', 'Файл учебного доказательства', true);
      return async() => {
        const x = await C.filePayload(f.files?.[0], 256 * 1024, true);
        return {name: x.name, content_b64: x.content_b64};
      };
    }
    return () => ({});
  }
  const services = {
    base: servicesBase + '/requests',
    title: 'АХО, агенты и комитеты',
    cursor: 'after',
    createTitle: 'Новая учебная заявка',
    columns: cols(['Заявка', x => x.title || '№' + x.id], ['Служба', 'kind'], ['Тип', 'request_type'], ['Состояние', 'state'], ['Срок', 'due', date], ['Исполнитель', 'executor']),
    filters: [
      ['kind', 'Служба', serviceKinds],
      ['state', 'Этап', [['new', 'Новая'], ['assigned', 'Назначена'], ['reported', 'Ожидает проверки'], ['returned', 'Возвращена'], ['closed', 'Закрыта']]],
      ['filter', 'Быстрый фильтр', Object.entries(serviceMetrics)],
      ['q', 'Поиск']
    ],
    initialFilters: o => Object.keys(serviceMetrics).includes(o.initialFilter) ? {filter: o.initialFilter, state: '', days: [7, 30, 90].includes(Number(o.orgId)) ? String(o.orgId): '7'}: {},
    create: newRequest,
    tabs: (s, d) => [
      ['Заявка', p => p.append(section('Учебная работа службы'), pairs(d, [
        ['kind', 'Служба'],
        ['request_type', 'Тип'],
        ['org_id', 'Организация'],
        ['committee', 'Комитет'],
        ['description', 'Содержание'],
        ['state', 'Состояние'],
        ['executor', 'Исполнитель'],
        ['due', 'Срок', date],
        ['result', 'Отчёт'],
        ['outcome', 'Итог']
      ]))],
      ['Файлы', p => p.append(section('Доказательства'), C.table(
        d.files || [],
        [
          {
            label: 'Файл',
            value: x => x.name,
            render: x => btn(
              x.name || 'Файл',
              async() => {
                try {
                  const f = await s.api(servicesBase + '/requests/' + d.id + '/files/' + x.id, 'GET');
                  if (!s.active()) return;
                  const bytes = Uint8Array.from(atob(f.content_b64), ch => ch.charCodeAt(0));
                  const url = URL.createObjectURL(new Blob([bytes], {type: 'application/octet-stream'})), a = h('a');
                  a.href = url;
                  a.download = String(x.name || 'Файл').split(/[\\/]/).at( -1);
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(url), 1000);
                } catch (e) {
                  if (s.active()) window.alert?.(e?.message || 'Файл недоступен');
                }
              },
              'linkbutton'
            )
          },
          {label: 'SHA-256', value: x => x.sha256},
          {label: 'Размер', value: x => x.size}
        ],
        'Файлы'
      ))],
      ['История', p => history(p, d.history)]
    ],
    actions: {
      assign: 'Назначить',
      upload: 'Приложить подтверждение',
      report: 'Представить отчёт',
      return: 'Вернуть на доработку',
      close: 'Подтвердить закрытие'
    },
    action: serviceAction,
    actionPath: (d, a) => a === 'upload' ? {path: servicesBase + '/requests/' + d.id + '/files', omitAction: true}: null,
    roleAction: r => r !== 'uit'
  };
  function graph(points, label) {
    const block = h('div', null, 'gov12-graph'),
      valid = Array.isArray(points) ? points: [],
      known = valid.filter(x => typeof x.value === 'number' && Number.isFinite(x.value));
    if (!known.length) {
      block.append(msg('Нет подтверждённых данных за период.'));
      return block;
    }
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 640 220');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', label + ' · значения в таблице ниже');
    const top = Math.max(1, ...known.map(x => x.value)), w = 600 / (Math.max(1, valid.length - 1));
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
    valid.forEach((p, i) => {
      if (typeof p.value !== 'number' || !Number.isFinite(p.value)) {
        flush();
        return;
      }
      seg.push([20 + i * w, 200 - p.value / top * 180]);
    });
    flush();
    block.append(svg);
    return block;
  }
  const dashboards = new WeakMap();
  async function dashboard(root, o, service) {
    const generation = {};
    dashboards.set(root, generation);
    let seq = 0, period = 7, kind = '';
    const alive = n => dashboards.get(root) === generation && root.isConnected !== false && (!o.isActive || o.isActive()) && n === seq;
    const shell = h('section', null, 'flow-record gov12-dashboard'),
      head = h('div', null, 'c9-heading'),
      controls = h('div', null, 'c9-actionbar'),
      body = h('div');
    head.append(h('h2', service ? 'Рабочая панель вспомогательных служб': 'Динамика исполнения решений'));
    shell.append(head, controls, body);
    root.replaceChildren(shell);
    const buttons = [7, 30, 90].map(days => {
      const b = btn(days + ' дней', () => {
        period = days;
        return load();
      });
      b.setAttribute('data-period', String(days));
      controls.append(b);
      return [days, b];
    });
    let select = null;
    if (service) {
      const [label, x] = C.field('kind', 'Служба', 'select', '', false, [['', 'Все разрешённые'], ...serviceKinds]);
      controls.append(label);
      select = x;
      x.addEventListener('change', () => {
        kind = x.value;
        return load();
      });
    }
    async function load() {
      const n = ++seq;
      for (const [v, b] of buttons) b.setAttribute('aria-pressed', String(period === v));
      body.replaceChildren(msg('Загрузка…'));
      try {
        const d = await o.api((service ? servicesBase + '/overview': base + '/execution/performance') + '?period=' + period + (kind ? '&kind=' + encodeURIComponent(kind): ''), 'GET');
        if (!alive(n)) return;
        const metrics = service ? d.metrics: d.current;
        const labels = service ? serviceMetrics: {
          closed: 'Подтверждено закрытие',
          overdue: 'Просрочено',
          awaiting: 'Ожидается',
          draft: 'Черновики',
          issued: 'Назначено'
        };
        const summary = h('div', null, 'gov12-metrics');
        for (const [k, label] of Object.entries(labels)) {
          if (!metrics || !Object.hasOwn(metrics, k)) continue;
          const n = h('div', null, 'gov12-metric');
          n.append(h('span', label), h('strong', metrics[k] === null ? 'Нет данных': C.display(metrics[k])));
          if (service && metrics[k] !== null) n.append(btn('Открыть список', () => o.navigate?.('governance12-services', undefined, period, k), 'linkbutton'));
          summary.append(n);
        }
        body.replaceChildren(
          h('p', 'Дата расчёта: ' + (d.as_of || 'Нет данных') + ' · ' + (d.coverage || 'Охват не указан'), 'c9-help'),
          h('p', d.basis || d.note || 'Только подтверждённые события локальной области.', 'c9-help'),
          summary
        );
        if (select && Array.isArray(d.kinds)) {
          for (const opt of Array.from(select.children || [])) {
            if (opt.value && !d.kinds.includes(opt.value)) opt.disabled = true;
          }
        }
        let series = [];
        if (service) series = [{label: 'Подтверждённые закрытия', points: d.history}]; else if (Array.isArray(d.history)) {
          if (d.history.every(x => typeof x.date === 'string')) series = [{label: 'Подтверждённые факты', points: d.history}]; else series = d.history;
        } else if (Array.isArray(d.series)) series = ['closed', 'overdue', 'awaiting'].map(k => ({label: labels[k], points: d.series.map(p => ({date: p.date, value: p[k]}))}));
        for (const x of series) {
          const points = x.points || x.history || [], label = x.label || x.key || 'Факты исполнения';
          body.append(section(label), graph(points, label), recordTable(points, [['Дата', 'date'], ['Фактическое значение', p => p.value === null ? 'Нет данных': p.value]], label));
        }
        if (!series.length) body.append(msg('Динамика не представлена для доступной области.'));
        if (service && Array.isArray(d.workers) && d.workers.length) body.append(section('Фактическая нагрузка'), recordTable(d.workers, [['Сотрудник', 'name'], ...Object.entries(serviceMetrics).map(([k, l]) => [l, k])], 'Нагрузка'));
      } catch (e) {
        if (alive(n)) body.replaceChildren(msg(e?.message || 'Данные недоступны', true));
      }
    }
    await load();
  }
  const orders = {
    base: base + '/execution/orders',
    title: 'Документы Президента и ГД',
    createTitle: 'Новая учебная документарная запись',
    columns: cols(['Документ', x => x.title || '№' + x.id], ['Орган', 'organ'], ['Номер', 'number'], ['Дата', 'meeting_date', date], ['Состояние', 'state']),
    filters: [['organ', 'Орган', orgs.slice(2)]],
    tabs: (s, d) => [['Документ', p => p.append(
      section('Фактический внешний документ', 'Не коллегиальное голосование; поручения возникают как черновики лишь после подтверждения.'),
      pairs(d, [['organ', 'Орган'], ['number', 'Номер'], ['meeting_date', 'Дата', date], ['state', 'Состояние'], ['sha256', 'SHA-256']]),
      recordTable(d.points, [['Пункт', 'title'], ['Содержание', 'body'], ['Вид', 'kind'], ['Требует исполнения', 'requires_execution']], 'Пункты')
    )], ['Доказательства', p => p.append(section('Документарные доказательства'), recordTable(d.evidence, [['Стадия', 'phase'], ['Файл', 'name'], ['SHA-256', 'sha256'], ['Дата', 'stamp', date]], 'Опись'))]],
    create: (s, ed) => {
      const organ = O(ed, 'organ', 'Орган', orgs.slice(2), 'director'),
        title = L(ed, 'title', 'Название'),
        number = L(ed, 'number', 'Номер'),
        day = L(ed, 'meeting_date', 'Дата факта', 'date'),
        points = L(ed, 'points', 'Строка: вид instruction/information/profile_handoff | название | текст | модуль источника (необязательно) | ID источника (необязательно)', 'textarea'),
        ev = proof(ed);
      return async() => ({
        organ: organ(),
        title: title(),
        number: number(),
        meeting_date: day(),
        points: await Promise.all(lines(points()).map(async z => {
          const [kind, title, body, module, id] = z.split('|').map(v => v.trim());
          let ref = null, ver = null, sha = null;
          if (module && id) {
            const x = await s.api(base + '/sources/' + encodeURIComponent(module) + '/' + int(id), 'GET');
            ref = {module, id: int(id)};
            ver = x.version;
            sha = x.sha256;
          }
          return {
            kind,
            title,
            body,
            requires_execution: kind !== 'information',
            source_ref: ref,
            source_version: ver,
            source_sha256: sha
          };
        })),
        ...await ev()
      });
    },
    actions: {review: 'Независимо проверить учебный документ', register: 'Зарегистрировать учебный документ'},
    action: (s, d, a, ed) => proof(ed),
    roleAction: r => r !== 'uit'
  };
  async function mandates(root, o) {
    const g = {};
    dashboards.set(root, g);
    const alive = () => dashboards.get(root) === g && root.isConnected !== false && (!o.isActive || o.isActive());
    let pending = false, dirty = false;
    const guard = () => !pending && (!dirty || window.confirm?.('Есть несохранённый ввод. Уйти без сохранения?'));
    guard.isDirty = () => alive() && (pending || dirty);
    const go = async() => {
      if (!alive() || !guard()) return;
      dirty = false;
      o.registerDirty?.(null);
      root.replaceChildren(msg('Загрузка…'));
      try {
        const d = await o.api(servicesBase + '/mandates', 'GET');
        if (!alive()) return;
        const page = h('section', null, 'flow-record c9-workspace'), head = h('div', null, 'c9-heading'), forms = h('div');
        head.append(h('h2', 'Назначения вспомогательных служб'));
        const rows = d.items || [];
        page.append(
          head,
          table(
            rows,
            [
              {label: 'Логин', value: x => x.login},
              {label: 'Роль', value: x => x.role},
              {label: 'Область', value: x => x.scope_key},
              {label: 'Начало', value: x => x.start},
              {label: 'Окончание', value: x => x.end},
              {label: 'Состояние', value: x => x.state},
              ...(d.can_issue === true ? [{
                label: 'Действие',
                value: x => x.state,
                render: x => x.state === 'revoked' ? h('span', 'Прекращено'): btn('Прекратить', () => {
                  if (guard()) edit(x);
                }, 'secondary')
              }]: [])
            ],
            'Назначения'
          ),
          forms
        );
        if (d.can_issue === true) head.append(btn('Новое агентское назначение', () => {
          if (guard()) edit(null);
        }, 'primary'));
        root.replaceChildren(page);
        async function edit(r) {
          if (!alive()) return;
          forms.replaceChildren();
          let opts = null;
          if (!r) {
            opts = await o.api(servicesBase + '/mandate-options', 'GET');
            if (!alive()) return;
          }
          const ed = C.editor(forms, r ? 'revoke': 'create', r ? 'Прекратить назначение': 'Выдать отдельное учебное назначение');
          let payload = () => ({});
          if (!r) {
            const l = O(ed, 'login', 'Доступный агент', (opts.agents || []).map(x => [x.login, x.name || x.login])),
              org = choose(ed, 'org_id', 'Организация', opts.organizations || []),
              start = L(ed, 'start', 'Начало UTC', 'datetime-local'),
              end = L(ed, 'end', 'Окончание UTC', 'datetime-local'),
              basis = L(ed, 'basis', 'Основание', 'textarea');
            payload = () => ({login: l(), role: 'guild_agent', org_id: int(org()), start: start() + ':00Z', end: end() + ':00Z', basis: basis()});
          }
          const reason = ed.field('reason', 'Основание', 'textarea');
          const save = h('button', 'Сохранить действие', 'primary');
          save.type = 'submit';
          ed.f.append(save, btn('Отмена', () => {
            if (guard()) {
              dirty = false;
              forms.replaceChildren();
              o.registerDirty?.(null);
            }
          }));
          ed.f.addEventListener('input', () => {
            dirty = true;
          });
          ed.f.addEventListener('change', () => {
            dirty = true;
          });
          o.registerDirty?.(guard);
          ed.f.addEventListener('submit', async e => {
            e.preventDefault();
            if (!alive() || pending) return;
            pending = true;
            save.disabled = true;
            try {
              await o.api(servicesBase + '/mandates' + (r ? '/' + r.id + '/revoke': ''), 'POST', {...payload(), reason: reason.value.trim()});
              if (alive()) {
                pending = false;
                dirty = false;
                await go();
              }
            } catch (e) {
              if (alive()) {
                pending = false;
                save.disabled = false;
                if ([401, 403, 404].includes(Number(e.status))) {
                  root.replaceChildren(msg(e.message, true));
                  dirty = false;
                  o.registerDirty?.(null);
                } else forms.append(msg(e.message, true));
              }
            }
          });
        }
      } catch (e) {
        if (alive()) root.replaceChildren(msg(e?.message || 'Назначения недоступны', true));
      }
    };
    return go();
  }
  window.Governance12UI = Object.freeze({render: (root, o) => {
    const section = o.section || 'governance12-meetings';
    if (section === 'governance12-reports' || section === 'governance12-services-overview') return dashboard(root, o, section === 'governance12-services-overview');
    if (section === 'governance12-mandates') return mandates(root, o);
    const spec = section === 'governance12-orders' || section === 'governance12-gd' ? orders: section === 'governance12-records' ? records: section === 'governance12-decisions' ? decisions: section === 'governance12-execution' ? execution: section === 'governance12-services' ? services: section === 'governance12-calendar' ? {...meeting, title: 'Календарь заседаний', listView: calendarRows}: section === 'governance12-agendas' ? {...meeting, title: 'Повестки заседаний'}: meeting;
    return flow(root, o, o.role === 'uit' ? {...spec, filters: (spec.filters || []).filter(x => ['organ', 'state', 'outcome'].includes(x[0]))}: spec);
  }});
})();
