"""Поиск по явно выбранным полям уже разрешённых реестров.

Не читаем исходные таблицы, вложенные данные, историю, доказательства
или произвольный JSON. Каждый адаптер вызывает штатный GET раздела.
"""
import importlib

PAGE_SIZE=25
PAGE_LIMIT=20  # не более 500 карточек на реестр за запрос
RESULT_LIMIT=100

# section: (module, list path, paging, display title, safe title/number fields, detail link)
# Ссылки на записи только там, где UI действительно поддерживает initialId.
# Поля дополнительных заголовков используются лишь в уже отфильтрованной проекции.
REGISTRIES={
    'documents6':('documents6','/api/documents6','all','Документ',('title','number'),True),
    'tasks6':('tasks6','/api/tasks6','all','Поручение',('description',),True),
    'membership7':('membership7','/api/membership7/cases','cursor','Дело членства',('title','inn','ogrn'),True),
    'selfcontrol7':('selfcontrol7','/api/selfcontrol7','after','Чек-лист самоконтроля',(),True),
    'portfolio8-contracts':('portfolio8','/api/portfolio8/contracts','offset','Договор',('title','number','procurement_number'),True),
    'portfolio8-objects':('portfolio8','/api/portfolio8/objects','offset','Объект',('title',),True),
    'portfolio8-parties':('portfolio8','/api/portfolio8/parties','offset','Участник',('title','name','inn'),True),
    'risks8':('risks8','/api/risks8','offset','Дело риска',('title','rule_key','contract_id'),True),
    'signals8':('risks8','/api/risks8/observations','offset','Сигнал',('title','rule_key','contract_id'),False),
    'risk-rules8':('risks8','/api/risks8/rules','all','Правило сигнала',('title','key'),False),
    'risk-assignments8':('risks8','/api/risks8/assignments','all','Назначение КАУ',(),False),
    'import8':('import8','/api/import8','offset','Пакет сверки',('title','name','number'),True),
    'notifications-r':('notifications_r','/api/notifications-r','all','Уведомление СРО',('title','number'),True),
    'control9-profiles':('control9_schedule','/api/control9/schedule/profiles','offset','Категория риска контроля',('title','number'),True),
    'control9-plans':('control9_schedule','/api/control9/schedule/plans','offset','График КК',('title','number'),True),
    'control9-checklists':('control9_schedule','/api/control9/schedule/checklists','offset','Программа проверки',('title','number'),True),
    'control9-inspections':('control9_schedule','/api/control9/schedule/inspections','offset','Проверка',('title','number'),True),
    'control9-findings':('control9_findings','/api/control9/findings','offset','Несоответствие',('title','subject_key','number'),True),
    'control9-acts':('control9_acts','/api/control9/acts','offset','Акт КК',('title','number'),True),
    'control9-member-requests':('control9_member','/api/control9/member-requests','offset','Запрос документов',('subject','number'),True),
    'discipline10-cases':('discipline10','/api/discipline10/cases','offset','Дисциплинарное дело',('subject','number'),True),
    'legal10-cases':('legal10','/api/legal10/cases','cursor','Юридическое дело',('title','number'),True),
    'legal10-actions':('legal10','/api/legal10/actions','cursor','Юридическое действие',('title','number'),True),
    'legal10-finance-packets':('legal10','/api/legal10/finance-packets','cursor','Финансовый пакет',('title','number'),True),
    'finance11-vv':('finance11_ledger','/api/finance11/accounts','cursor','Счёт КФ ВВ',('alias','number'),True),
    'finance11-odo':('finance11_ledger','/api/finance11/accounts','cursor','Счёт КФ ОДО',('alias','number'),True),
    'finance11-movements':('finance11_ledger','/api/finance11/entries','cursor','Движение',('title','number','external_id'),True),
    'finance11-imports':('finance11_reconcile','/api/finance11/imports','cursor','Импорт',('title','source_ref','number'),True),
    'finance11-reconciliations':('finance11_reconcile','/api/finance11/reconciliations','cursor','Сверка счёта',('title','period','number'),True),
    'finance11-obligations':('finance11_obligations','/api/finance11/obligations','after','Начисление',('title','reference','number'),True),
    'finance11-loans':('finance11_loans','/api/finance11/loans','cursor','Исторический заём',('title','number','contract_number'),True),
    'finance11-security':('finance11_loans','/api/finance11/security','cursor','Обеспечение',('title','number'),True),
    'finance11-review':('finance11_ledger','/api/finance11/proposals','cursor','Проект движения',('title','number'),True),
    'finance11-acts':('finance11_reconcile','/api/finance11/acts','cursor','Акт сверки',('title','number'),True),
    'governance12-meetings':('governance12_core','/api/governance12/meetings','cursor','Заседание',('title','number'),True),
    'governance12-records':('governance12_record','/api/governance12/records','cursor','Протокол',('title','protocol_number','number'),True),
    'governance12-decisions':('governance12_record','/api/governance12/decisions','cursor','Решение',('title','number'),True),
    'governance12-orders':('governance12_execution','/api/governance12/execution/orders','offset','Распоряжение',('title','number'),True),
    'governance12-execution':('governance12_execution','/api/governance12/execution','offset','Исполнение решения',('title','number'),True),
    'governance12-services':('governance12_services','/api/governance12/services/requests','after','Обращение службы',('title','number'),True),
    'exchange13-sources':('exchange13','/api/exchange13/sources','cursor','Источник обмена',('title','name','source_key','key'),False),
    'exchange13-runs':('exchange13','/api/exchange13/runs','cursor','Пакет обмена',('title','number','source_key'),True),
    'monitor13-overview':('monitor13','/api/monitor13/jobs','all','Задание мониторинга',('title','name'),False),
    'monitor13-runs':('monitor13','/api/monitor13/runs','offset','Запуск мониторинга',('title','number'),True),
    'monitor13-findings':('monitor13','/api/monitor13/findings','offset','Наблюдение',('title','issue','number'),True),
    'assistants13-passports':('assistants13','/api/assistants13/passports','all','Паспорт помощника',('title','name','id'),False),
    'assistants13-jobs':('assistants13','/api/assistants13/jobs','cursor','Черновик помощника',('title','number','passport_id'),True),
    'bulletin13-articles':('bulletin13','/api/bulletin13/articles','cursor','Материал вестника',('title','number'),True),
    'bulletin13-issues':('bulletin13','/api/bulletin13/issues','cursor','Выпуск вестника',('title','issue_date','number'),True),
    'reference13-documents':('reference13','/api/reference13/documents','offset','Справочный документ',('title','version'),False),
    'reference13-organizations':('reference13','/api/reference13/organizations','offset','Справочная организация',('legal_entity_name','inn'),False),
}


def narrow_visible(c,u,visible,modes,narrow7,narrow_control,narrow_finance,narrow_new):
    """Доступность панели сама по себе не выдаёт доступ к типу HTTP-маршрута."""
    import core_routes,next12_integration,next13_integration
    allowed=set()
    for section,(_,path,*_) in REGISTRIES.items():
        if section not in visible:continue
        specialist=next12_integration.route(path) or next13_integration.route(path)
        route=core_routes.match(path,'GET',modes,specialist)
        if route is None:continue
        plan_reader=False
        if modes.get(12) and route.kind=='control9' and path.startswith(core_routes.CONTROL+'schedule/plans'):
            import control9_schedule
            plan_reader=control9_schedule.function(c,u,'council_reader')
        if core_routes.narrow_route_allowed(route.kind,u['role'],narrow7=narrow7,
                narrow_control=narrow_control,narrow_finance=narrow_finance,narrow_new=narrow_new,
                plan_reader=plan_reader):
            allowed.add(section)
    return allowed


def _scalar(v):
    return str(v) if type(v) in (str,int) and v != '' else ''

def _result(section,row,label,fields,deep,q):
    rid=row.get('id');identifier=_scalar(rid)
    vals=[_scalar(row.get(k)) for k in fields];vals=[v for v in vals if v]
    if not identifier and not vals:return None
    # ID сам по себе допустим только в уже доступной проекции.
    fallback=label+(f' №{identifier}' if identifier else '')
    if not any(q in v.casefold() for v in (identifier,fallback,*vals)):return None
    title=vals[0] if vals else fallback
    subtitle=' · '.join(vals[1:])
    if not subtitle and not vals:subtitle=''
    item={'section':section,'title':title,'subtitle':subtitle}
    if deep and type(rid) is int and 0<rid<2**53:item['id']=rid
    else:
        item['id']=None
        item['section_only']=True
        item['subtitle']=' · '.join(v for v in (subtitle,identifier if identifier!=title else '', 'Открыть раздел') if v)
        if section in {'reference13-documents','reference13-organizations'} and isinstance(rid,str):
            # Справочный UI использует строковый ID; не подменяем его числом.
            item['filter']='ref:'+rid
    return item

def extended_search(c,u,q,visible,read=None,failed=None):
    """Ограниченные результаты, число найденных, неполный охват и реестры."""
    q=q.strip().casefold()
    if not q:return [],0,False,[]
    if read is None:
        def read(mod,path,params):return importlib.import_module(mod).get(c,u,path,params)
    results=[];count=0;partial=False;covered=[]
    for section,(mod,path,paging,label,fields,deep) in REGISTRIES.items():
        if section not in visible:continue
        # Для КАУ самоконтроль — другой тип записи (направленные замечания);
        # не выдаём ссылку на недоступный исходный чек-лист.
        if section=='selfcontrol7' and u.get('role')=='kau':
            path+='/referrals';paging='all';deep=False;fields=('title',);label='Направленное замечание'
        if section=='notifications-r' and u.get('role')=='uit':continue
        cursor=None;offset=0
        for _ in range(PAGE_LIMIT):
            params={} if paging=='all' else {'limit':[str(PAGE_SIZE)]}
            if section in {'finance11-vv','finance11-odo'}:params['fund']=[{'finance11-vv':'VV','finance11-odo':'ODO'}[section]]
            if paging=='offset' and offset:params['offset']=[str(offset)]
            if paging in {'cursor','after'} and cursor is not None:params[paging]=[str(cursor)]
            response=read(mod,path,params)
            if not response or response[0]!=200 or not isinstance(response[1],dict):
                # Отказ до первой страницы может быть штатным отсутствием
                # полномочий. Ошибку доступного реестра нельзя считать нулём.
                if cursor is not None or offset or not response or response[0] not in {403,404}:
                    partial=True
                    if failed is not None:failed.append(section)
                break
            data=response[1];rows=data.get('items')
            if not isinstance(rows,list):
                partial=True
                if failed is not None:failed.append(section)
                break
            if section not in covered:covered.append(section)
            if paging=='all' and len(rows)>PAGE_SIZE*PAGE_LIMIT:
                rows=rows[:PAGE_SIZE*PAGE_LIMIT];partial=True
            for row in rows:
                if isinstance(row,dict):
                    item=_result(section,row,label,fields,deep,q)
                    if item:
                        count+=1
                        if len(results)<RESULT_LIMIT:results.append(item)
            if paging=='all':break
            if paging=='offset':
                next_offset=data.get('next_offset')
                total=data.get('total')
                if next_offset is None:
                    if not rows or len(rows)<PAGE_SIZE or isinstance(total,int) and offset+len(rows)>=total:break
                    next_offset=offset+len(rows)
                if type(next_offset) is not int or next_offset<=offset:partial=True;break
                offset=next_offset
            else:
                nxt=data.get('next_cursor' if paging=='cursor' else 'next_after')
                if nxt is None:break
                if nxt==cursor:partial=True;break
                cursor=nxt
        else:partial=True
    return results,count,partial,covered
