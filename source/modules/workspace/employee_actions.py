"""Единая очередь учебных действий: только разрешённые профильные проекции.

Очередь ничего не назначает и не меняет. Источник истины — действующие
capabilities профильного экрана; право просмотра не считается действием.
"""
import datetime as dt
import os
from dataclasses import dataclass, field
from importlib import import_module

@dataclass(frozen=True)
class Rule:
    section: str
    title: str
    module: str
    path: str
    actions: dict
    paging: str
    detail: bool = False
    query: dict = field(default_factory=dict)
    deadline: dict = field(default_factory=dict)
    entity: str = ''
    states: frozenset = frozenset()


def enabled():
    return os.environ.get('GUILD_PART13') == '1'


TERMINAL = {'closed', 'archived', 'executed', 'applied', 'refused', 'payment_expired',
            'rejected', 'confirmed', 'act_approved', 'voided', 'withdrawn'}
REVIEW = {'confirm':'Подтвердить', 'return':'Вернуть на доработку', 'reject':'Отклонить'}
DOC = {
    'register':'Зарегистрировать', 'resolve':'Назначить исполнителя', 'receive':'Принять',
    'revise':'Подготовить редакцию', 'submit':'Передать на согласование',
    'review':'Согласовать', 'approve':'Утвердить', 'return':'Вернуть на доработку',
    'queue':'Подготовить отправку', 'simulate':'Учебно передать', 'execute':'Исполнить',
    'confirm_execution':'Проверить исполнение', 'return_execution':'Вернуть исполнителю'
}
TASK = {'accept':'Принять', 'start':'Начать исполнение', 'report':'Предоставить отчёт',
        'return':'Вернуть отчёт', 'close':'Проверить и закрыть',
        'accept_transfer':'Принять передачу', 'decline_transfer':'Отклонить передачу'}
MEMBERSHIP = {
    'submit':'Подать дело', 'register':'Зарегистрировать', 'return':'Вернуть на исправление',
    'check':'Проверить комплектность', 'kk_confirm':'Подтвердить заключение КК',
    'finance_confirm':'Подтвердить финансовое основание', 'finance_reopen':'Возобновить сверку',
    'council_decide':'Оформить решение Совета', 'council_sign':'Подтвердить решение',
    'council_certify':'Зарегистрировать решение', 'council_reopen':'Возобновить рассмотрение',
    'payment_extend':'Оформить продление', 'payment_expire':'Зафиксировать истечение срока',
    'notify':'Уведомить', 'apply':'Внести изменение в реестр',
    'correction_initiate':'Начать сверку', 'correction_register':'Зарегистрировать сверку',
    'correction_refer':'Направить ответственному', 'correction_review':'Сверить расхождение',
    'correction_block':'Подтвердить временное ограничение',
    'correction_certificate':'Подготовить справку', 'correction_order':'Оформить распоряжение',
    'correction_prepare':'Подготовить реестровое действие', 'correction_notify':'Оформить уведомление'
}
RISK = {'verify':'Проверить сигнал', 'assess':'Оценить риск', 'confirm':'Подтвердить оценку',
        'return':'Вернуть оценку', 'close':'Рассмотреть закрытие риска'}
# Не помещаем в очередь постоянно доступные вспомогательные операции
# (добавить файл, изменить план, предложить публикацию, создать карточку).
# Не используем окончание периода сверки как срок работы сотрудника.
RULES = (
    Rule('documents6','Документы','documents6','/api/documents6',DOC,'none',
         query={'filter':'action'},deadline=dict.fromkeys(DOC,'deadline')),
    Rule('tasks6','Поручения','tasks6','/api/tasks6',TASK,'none',
         query={'filter':'action'},deadline=dict.fromkeys(TASK,'deadline')),
    Rule('membership7','Дела членства','membership7','/api/membership7/cases',MEMBERSHIP,'cursor',True,
         {'filter':'action'},{k:'deadline' for k in ('submit','check','kk_confirm','council_decide','payment_expire','finance_confirm')}),
    Rule('selfcontrol7','Самоконтроль','selfcontrol7','/api/selfcontrol7',
         {'assign':'Назначить проверяющего','review':'Проверить чек-лист','return':'Вернуть чек-лист','submit':'Повторно подать чек-лист'},
         'after',True,deadline={'submit':'deadline'},states=frozenset({'submitted','returned'})),
    Rule('monitor13-findings','Наблюдения мониторинга','monitor13','/api/monitor13/findings',
         # Закрытие требует отдельного актуального подтверждения в нативном
         # процессе; этот факт список наблюдений не удостоверяет.
         {'acknowledge':'Подтвердить получение наблюдения','review':'Рассмотреть наблюдение'},
         'offset',states=frozenset({'open','acknowledged'})),
    Rule('risks8','Риски КАУ','risks8','/api/risks8',RISK,'offset',True,
         {'filter':'action'}),
    Rule('control9-plans','График контроля','control9_schedule','/api/control9/schedule/plans',
         {'consolidate':'Согласовать график','approve':'Утвердить график'},'offset'),
    Rule('control9-checklists','Чек-листы контроля','control9_schedule','/api/control9/schedule/checklists',
         {'approve':'Утвердить программу'},'offset'),
    Rule('control9-inspections','Проверки','control9_schedule','/api/control9/schedule/inspections',
         {'assign':'Сформировать группу проверки','authorize':'Подтвердить назначение проверки',
          'program':'Подготовить программу','notice_prepare':'Подготовить уведомление',
          'notice_approve':'Утвердить уведомление','notice_queue':'Поставить уведомление в очередь',
          'notice_transmit':'Учебно передать уведомление','notice_deliver':'Зафиксировать доставку',
          'start':'Начать проверку','complete':'Завершить проверку',
          'notice_acknowledge':'Подтвердить получение уведомления'},'offset',
         deadline={'complete':'end'}),
    Rule('control9-findings','Несоответствия','control9_findings','/api/control9/findings',
         {'verify':'Проверить несоответствие','verify_remediation':'Проверить устранение','close':'Закрыть несоответствие'},
         'offset',True,deadline={'verify_remediation':'deadline','close':'deadline'}),
    Rule('control9-acts','Акты КК','control9_acts','/api/control9/acts',
         {'review_kau':'Рассмотреть акт','revise':'Доработать акт','chair_approve':'Утвердить акт'},'offset',True,
         deadline={'review_kau':'deadlines.kau_review_due','chair_approve':'deadlines.act_due'}),
    Rule('control9-member-requests','Запросы документов','control9_member','/api/control9/member-requests',
         {'approve':'Подтвердить запрос','deliver':'Вручить запрос','submit':'Ответить на запрос','verify':'Проверить ответ','return':'Вернуть ответ'},
         'offset',True,deadline={'submit':'due'}),
    Rule('finance11-movements','Финансовые предложения','finance11_ledger','/api/finance11/proposals',
         {'review':'Рассмотреть предложение'},'cursor',True,{'state':'pending'},entity='proposals'),
    Rule('finance11-imports','Импорт и сверка','finance11_reconcile','/api/finance11/imports',
         REVIEW|{'submit':'Передать на сверку'},'cursor',True,entity='imports'),
    Rule('finance11-reconciliations','Сверка счетов','finance11_reconcile','/api/finance11/reconciliations',
         REVIEW|{'submit':'Передать сверку','approve_act':'Утвердить акт'},'cursor',True,entity='reconciliations'),
    Rule('finance11-review','Сводные акты','finance11_reconcile','/api/finance11/fund-acts',
         REVIEW|{'approve_act':'Утвердить сводный акт'},'cursor',True,{'state':'pending'},entity='fund-acts'),
    *(Rule('finance11-review',title,'finance11_obligations','/api/finance11/'+entity,
            REVIEW,'after',True,entity=entity,states=frozenset({'pending'}))
      for entity,title in [('obligations','Начисления'),('rules','Правила начисления'),('allocations','Распределения'),
                           ('charge-corrections','Корректировки'),('markers','Финансовые основания'),('member-acts','Акты сверки')]),
    *(Rule('finance11-review',title,'finance11_loans','/api/finance11/'+entity,
            REVIEW,'cursor',False,{'state':'pending'},entity=entity)
      for entity,title in [('loans','Исторические займы'),('loan-terms','Условия займа'),('loan-allocations','Распределения займа'),
                           ('security','Обеспечение'),('loan-handoffs','Пакеты займа'),('loan-voids','Отмена наблюдения'),
                           ('placements','Размещения'),('placement-terms','Условия размещения')]),
    Rule('discipline10-cases','Дисциплинарные дела','discipline10','/api/discipline10/cases',
         {'register':'Зарегистрировать дело','return_intake':'Вернуть материалы',
          'register_external_decision':'Зарегистрировать принятое решение',
          'confirm_record':'Подтвердить протокол','return_record':'Вернуть протокол',
          'record_kk_result':'Зафиксировать результат проверки КК',
          'register_execution_result':'Зарегистрировать исполнение',
          'confirm_execution':'Рассмотреть исполнение','register_council_receipt':'Зарегистрировать получение Советом',
          'register_council_result':'Зарегистрировать решение Совета'},
         'offset',True,deadline={'register_external_decision':'due','confirm_record':'due'}),
    Rule('legal10-cases','Юридические дела','legal10','/api/legal10/cases',
         {'open':'Рассмотреть открытие дела','close':'Рассмотреть закрытие дела'},'cursor',True),
    Rule('legal10-actions','Юридические действия','legal10','/api/legal10/actions',
         {'review':'Проверить проект','return':'Вернуть проект','reject':'Отклонить проект',
          'authorize':'Подтвердить полномочие','council_record':'Зарегистрировать решение Совета',
          'council_confirm':'Удостоверить решение'},'cursor',True),
    Rule('governance12-services','АХО, агенты и комитеты','governance12_services','/api/governance12/services/requests',
         {'assign':'Назначить исполнителя'},'after',True,states=frozenset({'new'})),
    Rule('governance12-services','АХО, агенты и комитеты','governance12_services','/api/governance12/services/requests',
         {'report':'Предоставить отчёт','return':'Вернуть отчёт','close':'Проверить и закрыть'},'after',True,
         states=frozenset({'assigned','returned','reported'})),
    Rule('governance12-meetings','Заседания и протоколы','governance12_core','/api/governance12/meetings',
         {'convene':'Оформить созыв','register':'Зарегистрировать протокол'},'cursor',True),
    Rule('governance12-records','Регистрация протоколов','governance12_record','/api/governance12/records',
         {'attest_chair':'Подтвердить председателем','attest_secretary':'Подтвердить секретарём'},'cursor',True),
    Rule('governance12-execution','Исполнение решений','governance12_execution','/api/governance12/execution',
         TASK|{'assign':'Назначить поручение'},'offset',False,deadline=dict.fromkeys(TASK,'deadline')),
)


def _path(row, key):
    value = row
    for part in key.split('.'):
        value = value.get(part) if isinstance(value,dict) else None
    return value


def _deadline(row,key):
    from workspace5 import strict_date
    value=_path(row,key)
    date=strict_date(value)
    # end — документированный timestamp утверждённого интервала проверки.
    # Не интерпретируем произвольный текст или локальное время без зоны.
    if date is None and key=='end' and isinstance(value,str):
        try:
            stamp=dt.datetime.fromisoformat(value)
            if stamp.tzinfo is not None and stamp.utcoffset() is not None:
                date=stamp.astimezone(dt.timezone.utc).date()
        except (ValueError,OverflowError):pass
    return date


def _stage_caps(rule,row,caps):
    if rule.section=='selfcontrol7':
        # Переназначение уже выбранного проверяющего — не обязательная стадия.
        # После назначения оставляем только его доступное рассмотрение.
        if row.get('reviewer'):caps=caps-{'assign'}
        return caps
    if rule.section!='control9-inspections':return caps
    # В профильном экране часть полномочий означает возможность работы
    # с уведомлением вообще. Для очереди нужен конкретный текущий этап.
    state=row.get('state')
    notice=row.get('notice') if isinstance(row.get('notice'),dict) else {}
    notice_state=notice.get('state')
    flags={
        'assign':state=='planned' and not row.get('group'),
        'authorize':bool(row.get('group')) and state=='planned',
        'program':state=='authorized' and not row.get('program_version') and not notice,
        'notice_prepare':state=='preparing' and bool(row.get('program_version')) and not notice,
        'notice_approve':notice_state=='draft',
        'notice_queue':notice_state=='approved_for_local_delivery',
        'notice_transmit':notice_state=='queued',
        'notice_deliver':notice_state=='transmitted_local',
        'notice_acknowledge':notice_state=='delivered_local',
    }
    return {action for action in caps if flags.get(action,True)}


def action_item(rule, row, at):
    """Минимальная, лишённая технических полей проекция для очереди."""
    identifier = row.get('id')
    if type(identifier) is not int or identifier <= 0 or row.get('state') in TERMINAL:
        return None
    if rule.states and row.get('state') not in rule.states:
        return None
    capabilities = row.get('capabilities')
    if isinstance(capabilities, dict):
        caps = {k for k,v in capabilities.items() if v is True}
    elif isinstance(capabilities,list):
        caps = {k for k in capabilities if isinstance(k,str)}
    else:
        caps = set()
    if row.get('can_review') is True:
        caps.add('review')
    caps=_stage_caps(rule,row,caps)
    # 'confirmed' является промежуточной стадией риска, но не ожидаемым
    # обязательным переходом в текущей очереди. Закрытые дела не включаются.
    acts = [k for k in rule.actions if k in caps]
    if not acts:
        return None
    dates = [_deadline(row,rule.deadline[k]) for k in acts if k in rule.deadline]
    dates = [date for date in dates if date is not None]
    due = min(dates) if dates else None
    category = ('unknown' if due is None else 'overdue' if due < at else
                'today' if due == at else 'soon' if due <= at+dt.timedelta(days=7) else 'later')
    title = next((str(row[k]) for k in ('title','subject','description','protocol_number','number') if isinstance(row.get(k),str) and row[k]),f'{rule.title} №{identifier}')
    return {'section':rule.section,'section_title':rule.title,'id':identifier,
            'title':title,'state':row.get('state'),'deadline':due.isoformat() if due else None,
            'category':category,'reason':' / '.join(rule.actions[k] for k in acts),
            'actions':acts,'initial_filter':{'entity':rule.entity} if rule.entity else None}


def _pages(c,u,module,rule):
    """Листаем только разрешённый список, не сырые SQL-записи."""
    q={k:[v] for k,v in rule.query.items()}
    if rule.paging != 'none':
        q['limit']=['100']
    seen=set()
    offset=0
    while True:
        result=module.get(c,u,rule.path,q)
        if not result or result[0]!=200 or not isinstance(result[1],dict):
            return
        data=result[1]
        rows=data.get('items',[])
        if not rows:return
        for row in rows:
            if isinstance(row,dict):yield row
        if rule.paging=='none':return
        if rule.paging=='offset':
            offset+=len(rows)
            if offset>=data.get('total',offset) or offset>100000:return
            cursor=offset
        else:
            cursor=data.get('next_cursor' if rule.paging=='cursor' else 'next_after')
            if cursor is None:return
        if type(cursor) is not int or cursor<=0 or cursor in seen:return
        seen.add(cursor);q[rule.paging]=[str(cursor)]


def read_actions(c,u,rule,at):
    module=import_module(rule.module)
    for row in _pages(c,u,module,rule):
        if type(row.get('id')) is not int or row['id']<=0:continue
        if row.get('state') in TERMINAL or rule.states and row.get('state') not in rule.states:continue
        if rule.detail:
            result=module.get(c,u,rule.path+'/'+str(row['id']),{})
            if not result or result[0]!=200 or not isinstance(result[1],dict):continue
            row=result[1]
        if rule.section=='selfcontrol7' and row.get('capabilities',{}).get('assign') is True and row.get('reviewer'):
            # Нативная область проверяющего могла быть отозвана. Тогда дело
            # опять требует назначения, хотя старая ссылка ещё в карточке.
            reviewer=row['reviewer']
            if not module.staff_scope(c,reviewer,row['org_id'],True):
                row=dict(row,reviewer=None)
        item=action_item(rule,row,at)
        if item:yield item


def _pending_requests(c,table,ids):
    """Только заявки видимых карточек и только незавершённые.
    
    Имена таблиц заданы вызывающей стороной, ID переданы параметрами.
    """
    import json
    if not ids:return {}
    if table not in {'org_requests','co_requests'}:raise ValueError('Раздел заявок')
    out={}
    for q in c.execute('SELECT * FROM '+table+" WHERE state='pending' AND entry_id IN (SELECT value FROM json_each(?)) ORDER BY id",(json.dumps(ids),)):
        out.setdefault(q['entry_id'],[]).append(q)
    return out


def registry_actions(c,u,allowed,at):
    """Карточки организаций/договоров доступны только при реальной
    компетенции рассмотрения. Ссылка ведёт в карточку, не выполняет действие.
    """
    if u['role']=='apu' and 'organizations' in allowed:
        import organization as org
        pairs,_=org.list_projected(c,u)
        pending=_pending_requests(c,'org_requests',[r['id'] for r,_ in pairs])
        rule=Rule('organizations','Организации','organization','/api/organizations',
                  {'request_review':'Рассмотреть заявки','request_return':'Вернуть или отклонить заявки'},'none')
        for raw,projected in pairs:
            reviews=[];returns=[]
            for q in pending.get(raw['id'],()):
                # Правила существующей карточки, включая действующую
                # независимую компетенцию, актуальную версию и доказательства.
                if not org.request_visible(u,q):continue
                if org.can_review(c,u,raw,q):reviews.append(q['id'])
                elif org.can_disposition(c,u,raw,q):returns.append(q['id'])
            if not (reviews or returns):continue
            item=action_item(rule,{'id':projected['id'],'title':projected.get('title'),'state':'pending',
                                   'capabilities':{'request_review':bool(reviews),'request_return':bool(returns)}},at)
            parts=[]
            if reviews:parts.append('Рассмотреть № '+', '.join(map(str,reviews)))
            if returns:parts.append('Вернуть или отклонить № '+', '.join(map(str,returns)))
            item['reason']='Открыть карточку, вкладку «Заявки»: '+'; '.join(parts)
            yield item
    if u['role']!='kau':return
    import contracts as co
    for section,reg,title,singular in [('contracts',4,'Договоры','договор'),('objects',5,'Объекты','объект')]:
        if section not in allowed:continue
        pairs,_=co.list_projected(c,u,reg)
        pending=_pending_requests(c,'co_requests',[r['id'] for r,_ in pairs])
        rule=Rule(section,title,'contracts','/api/'+section,
                  {'review':'Проверить '+singular,'changes_review':'Рассмотреть изменения'},'none')
        for raw,projected in pairs:
            if raw['workflow'] not in {'submitted','confirmed'}:continue
            can_review=raw['workflow']=='submitted' and co.capability(c,u,raw)['review'] is True
            changes=[q['id'] for q in pending.get(raw['id'],())
                     if raw['workflow']=='confirmed' and co.request_visible(c,u,raw,q)
                     and co.request_can_review(c,u,raw,q)]
            if not (can_review or changes):continue
            item=action_item(rule,{'id':projected['id'],'title':projected.get('title'),
                                  'state':'submitted' if can_review else 'pending',
                                  'capabilities':{'review':can_review,'changes_review':bool(changes)}},at)
            if changes:item['reason']='Открыть карточку, вкладку «Изменения и допсоглашения»: рассмотреть № '+', '.join(map(str,changes))
            yield item


def collect(c,u,out,at):
    """Только маршруты разрешённой панели и действующей роли.
    
    Узкие кабинеты дополнительно ограничены теми же типами маршрутов,
    что и внешний HTTP-диспетчер. Список сам по себе прав не выдаёт.
    """
    import workspace_next,workspace7,next12_integration
    allowed={r['section'] for r in out['registries']}
    narrow_control=workspace_next.control_only(c,u)
    narrow_finance=workspace_next.finance_only(c,u)
    narrow_new=next12_integration.narrow(c,u)
    narrow7=u['role'] in workspace7.NARROW
    narrow=narrow_control or narrow_finance or narrow_new or narrow7
    items=[] if narrow else list(registry_actions(c,u,allowed,at))
    for rule in RULES:
        if rule.section not in allowed:continue
        if narrow:
            section=rule.section
            permitted=(section=='membership7' and narrow7 and not(narrow_control or narrow_finance or narrow_new)
                       or section.startswith('control9-') and narrow_control
                       or section.startswith('finance11-') and not narrow_new and
                          (narrow_finance or narrow7 and not narrow_control and u['role']=='applicant')
                       or section.startswith(('governance12-','discipline10-','legal10-','monitor13-')))
            if not permitted:continue
        # У финансового предложения и протокола разные вкладки с
        # пересекающимися ID; entity — часть ключа, а не только подпись.
        items.extend(read_actions(c,u,rule,at))
    # Выпущенное поручение Совета может уже быть в основной очереди;
    # сохраняем обе карточки только если для каждой свой переход.
    return sorted(items,key=lambda r:(r['deadline'] is None,r['deadline'] or '',
                  r['section'],r['id'],str(r['initial_filter'])))


def attach(c,u,out,at,full=False):
    if not enabled():return
    rows=collect(c,u,out,at)
    existing=next((x for x in out['registries'] if x['section']=='action6'),None)
    registry={'section':'action6','title':'Мои действия','count':len(rows)}
    if existing is None:out['registries'].append(registry)
    else:existing.update(registry)
    # Старые отдельные метрики не меняют смысла; единый список дополнителен.
    out.update(employee_actions=True,action_count=len(rows),action_items=rows if full else rows[:8])
