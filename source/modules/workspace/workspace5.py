"""Read-only Part5 workspace. Aggregate/search only previously authorized projections."""
import datetime,json,os,re
import app,access,organization as org,contracts

BASE='/api/workspace5/'
SECTIONS={'organizations':1,'contracts':4,'objects':5}
TITLES={'organizations':'Организации','contracts':'Договоры','objects':'Объекты','access':'Сотрудники и доступы','my-access':'Мои назначения'}
WORKFLOW={'draft':'Черновики','submitted':'На проверке','returned':'Возвращённые','confirmed':'Подтверждённые','archived':'Архив'}
QUALITY={'подтверждено':('Подтверждено','confirmed-quality'),'непроверено':('Непроверено','unverified'),'отсутствует':('Сведения отсутствуют','absent'),'противоречие':('Противоречие','conflict')}
TERMINAL={'исполнен','исполнено','расторгнут','расторгнуто','завершён','завершен','завершено','прекращён','прекращен','прекращено','отменён','отменен','отменено','completed','terminated','cancelled','canceled'}
DATES={'overdue':'Срок по карточке прошёл','due-soon':'Срок до 7 дней','unknown-date':'Срок не указан или не распознан'}
DATE_NOTE='Календарные сроки подтверждённых карточек; прошедшая дата сама по себе не доказывает неисполнение. Срез на дату UTC.'
SEARCH_FIELDS={'organizations':('inn','short_name','registry_number'),'contracts':('number',),'objects':('address',)}
REQUIRED_ORG={'inn':'ИНН','registry_number':'Реестровый номер','subject_type':'Тип субъекта','source':'Источник'}

def today():return datetime.datetime.now(datetime.timezone.utc).date()
def strict_date(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):return None
    try:return datetime.date.fromisoformat(v)
    except ValueError:return None

def data_of(item):return item.get('data') or {}
def ids(c,reg):return [r['id'] for r in c.execute('SELECT id FROM entries WHERE registry=? ORDER BY id',(reg,))]
def projected(c,u,section):
    """Use canonical batched role projections, then preserve the workspace ID order."""
    pairs,_=org.list_projected(c,u) if section=='organizations' else contracts.list_projected(c,u,SECTIONS[section])
    return sorted(pairs,key=lambda pair:pair[0]['id']) if section=='organizations' else pairs
def details_for(c,u,section,r):
    return org.detail(c,u,r) if section=='organizations' else contracts.detail(c,u,r)

def section_available(c,u,section,rows):
    if rows:return True
    reg=SECTIONS[section]
    if access.covers(c,u,reg):return True
    return any(a['scope_kind']=='organization' or a['scope_kind']==access.REG_TARGET[reg] for a in access.appointment_rows(c,u['login'],u['role'])) and reg in access.READ[u['role']]

def item_ref(item,section):
    result={'id':item['id'],'title':item['title']}
    if section!='organizations':result['workflow']=item.get('workflow')
    return result

def missing_org(item):
    d=data_of(item);missing=[label for k,label in REQUIRED_ORG.items() if k in d and d[k] in (None,'')]
    if not item.get('title'):missing.append('Наименование')
    return missing

def deadline(item,section,at):
    """Calendar classification, never a legal/actual breach conclusion."""
    d=data_of(item)
    if item.get('workflow')!='confirmed' or 'end' not in d:return None
    state=d.get('execution_status' if section=='contracts' else 'status')
    if isinstance(state,str) and state.strip().casefold() in TERMINAL:return None
    end=strict_date(d['end'])
    if end is None:return 'unknown-date'
    if end<at:return 'overdue'
    if end<=at+datetime.timedelta(days=7):return 'due-soon'
    return 'later'

def visible_documents(c,u,section,r,d):
    role=u['role']
    if section=='organizations':return len(d.get('files',[])) if role in {'apu','president','member'} else None
    # Contract/object file totals are currently shown only to the President.
    return len(d.get('files',[])) if role=='president' else None

def get_all(c,u):return {s:projected(c,u,s) for s in SECTIONS}
def metric(label,value,section,filter=None,note=None):
    result={'label':label,'value':value,'section':section}
    if filter is not None:result['filter']=filter
    if note:result['note']=note
    return result

def bucket(label,value,filter=None):
    out={'label':label,'value':value}
    if filter is not None:out['filter']=filter
    return out

def count_by(items,fn,states):
    return {s:sum(fn(item)==s for item in items) for s in states}

def dashboard(c,u,full_actions=False):
    from read_context import snapshot
    with snapshot(c):return _dashboard(c,u,full_actions)

def _dashboard(c,u,full_actions=False):
    is7=os.environ.get('GUILD_PART07')=='1'
    if is7:
        import workspace7
        import workspace_next
        restricted_next=workspace_next.narrow(c,u)
        narrow=u['role'] in workspace7.NARROW or restricted_next
        c.execute('SAVEPOINT workspace7_snapshot')
        try:
            if narrow:result=workspace7.empty(u,today())
            else:
                result=_base_dashboard(c,u);append_part6(c,u,result,today())
            if not restricted_next:workspace7.append(c,u,result,today())
            if os.environ.get('GUILD_PART08')=='1' and not restricted_next:
                import workspace8
                workspace8.append(c,u,result,today())
            if workspace_next.p9() or workspace_next.p11():workspace_next.append(c,u,result,today())
            import employee_actions
            employee_actions.attach(c,u,result,today(),full_actions)
            return result
        finally:c.execute('RELEASE workspace7_snapshot')
    c.execute('SAVEPOINT workspace5_snapshot')
    try:result=_base_dashboard(c,u)
    finally:c.execute('RELEASE workspace5_snapshot')
    if os.environ.get('GUILD_PART06')=='1':append_part6(c,u,result,today())
    return result

def _base_dashboard(c,u,all_rows=None,at=None):
    at=today() if at is None else at;role=u['role'];all_rows=get_all(c,u) if all_rows is None else all_rows
    registries=[];metrics=[];charts=[]
    notes=['Текущий срез разрешённых данных, без вымышленной динамики.']
    if os.environ.get('GUILD_PART09')=='1':
        notes.append('Риски КАУ доступны только в рамках полномочий. Несоответствия КК доступны в пределах назначенной функции.')
    elif os.environ.get('GUILD_PART08')=='1':
        notes.append('Риски КАУ доступны только в рамках полномочий. Несоответствия КК — следующая часть.')
    else:
        notes.append('Риски и несоответствия: в следующей части; оценка рисков не рассчитана.')
    for section,rows in all_rows.items():
        if section_available(c,u,section,rows):registries.append({'section':section,'title':TITLES[section],'count':len(rows)})
    available={x['section'] for x in registries}
    if role!='uit' and 'organizations' in available and role in {'president','apu','member'}:
        items=[x for _,x in all_rows['organizations']];qual=count_by(items,lambda x:x.get('quality'),QUALITY)
        charts.append({'title':'Качество сведений организаций','section':'organizations','buckets':[bucket(label,qual[k],key) for k,(label,key) in QUALITY.items()]})
        for k,(label,key) in QUALITY.items():metrics.append(metric(f'Организации: {label.lower()}',qual[k],'organizations',key))
        if role in {'apu','president'}:
            eligible=[x for x in items if any(k in data_of(x) for k in REQUIRED_ORG)]
            value=sum(bool(missing_org(x)) for x in eligible) if eligible else None
            metrics.append(metric('Организации с незаполненными видимыми реквизитами',value,'organizations',note='Только видимые обязательные поля, не вывод о нарушении. Открыть список и карточку.'))
    if role in {'president','kau','member'}:
        for section in ('contracts','objects'):
            if section not in available:continue
            items=[x for _,x in all_rows[section]];states=count_by(items,lambda x:x.get('workflow'),WORKFLOW)
            buckets=[bucket(label,states[key],key) for key,label in WORKFLOW.items()]
            unknown=len(items)-sum(states.values())
            if unknown:buckets.append(bucket('Неизвестное состояние',unknown))
            charts.append({'title':TITLES[section]+': состояния','section':section,'buckets':buckets})
            for key in ('submitted','returned','confirmed'):
                metrics.append(metric(f'{TITLES[section]}: {WORKFLOW[key].lower()}',states[key],section,key))
            applicable=[deadline(x,section,at) for x in items];applicable=[x for x in applicable if x is not None]
            # Missing/hidden dates cannot be counted as overdue. If no visible eligible records, no number.
            if applicable:
                known=any(v!='unknown-date' for v in applicable)
                for key,label in DATES.items():
                    value=applicable.count(key) if key=='unknown-date' or known else None
                    note=DATE_NOTE if value is not None else 'Нет распознанных видимых дат для расчёта. '+DATE_NOTE
                    metrics.append(metric(f'{TITLES[section]}: {label.lower()}',value,section,key,note))
            elif any('end' in data_of(x) for x in items):
                metrics.append(metric(f'{TITLES[section]}: календарные сроки',None,section,note='Нет подтверждённых карточек с применимым видимым сроком.'))
    for section,rows in all_rows.items():
        if section not in available or role=='uit' or role=='apu' and section!='organizations' or role=='kau' and section=='organizations':continue
        # Use the same access-policy predicates for the counts, without reading
        # histories, relationship histories or attachment contents per card.
        originals=[r for r,_ in rows]
        pending,file_count=org.summary_counts(c,u,originals) if section=='organizations' else contracts.summary_counts(c,u,originals,SECTIONS[section])
        metrics.append(metric(f'{TITLES[section]}: видимые заявки на рассмотрении',pending,section,note='Заявки внутри доступных карточек; закрытые области не учитываются.'))
        if section=='organizations' and role in {'president','apu','member'}:
            for fact,label in [('dues','взносам'),('nrs','НРС')]:
                arrays=[data_of(d)[fact] for _,d in rows if isinstance(data_of(d).get(fact),list)];facts=[v for records in arrays for v in records]
                confirmed=sum(f.get('quality')=='подтверждено' for f in facts)
                metrics.append(metric(f'Подтверждённые видимые записи по {label}',confirmed if facts else None,section,note='Количество сведений, не расчёт задолженности; отсутствие записей не означает нулевое обязательство.'))
                if facts and role!='member':metrics.append(metric(f'Видимые записи по {label} без подтверждения',len(facts)-confirmed,section,note='Неподтверждённые сведения не являются нарушением.'))
        if role=='president':
            metrics.append(metric(f'{TITLES[section]}: видимые файлы',file_count,section,note='Количество доступных файлов, не проверка комплектности.'))
    # Technical overview uses existing read-only role-filtered projection, not raw task/assignment data.
    access_section='access' if role in access.ROOT else 'my-access'
    av=access.projection(c,u['login'],role,role in access.ROOT)
    assignments=av.get('assignments',[]);registries.append({'section':access_section,'title':TITLES[access_section],'count':len(assignments)})
    if role in access.ROOT:
        own_view=access.my_view(c,u['login'],role)
        registries.append({'section':'my-access','title':TITLES['my-access'],'count':len(own_view.get('assignments',[]))})
    if role in access.ROOT or role in {'apu','kau'}:
        states={'active':'Действуют','future':'Будущие','expired':'Истекли','revoked':'Отозваны'};counts=count_by(assignments,lambda r:r.get('state'),states)
        charts.append({'title':'Назначения по состоянию','section':access_section,'buckets':[bucket(label,counts[key],key) for key,label in states.items()]})
        metrics.append(metric('Назначения с истечением до 3 дней',len(av.get('notices',[])),access_section,'expiring-soon',note='Только локальные уведомления в пределах доступной области.'))
    if role in access.ROOT:
        req=av.get('requests',[]);tr=av.get('transfers',[])
        metrics.append(metric('Запросы широкого доступа на рассмотрении',sum(r.get('state')=='pending' for r in req),access_section,'registry-pending'))
        metrics.append(metric('Решения о доступе ожидают оформления',sum(r.get('state')=='confirmed' for r in req),access_section,'registry-confirmed'))
        metrics.append(metric('Передачи поручений на рассмотрении',sum(r.get('state')=='pending' for r in tr),access_section,'transfer-pending'))
        metrics.append(metric('Передачи ожидают приёма',sum(r.get('state')=='confirmed' for r in tr),access_section,'transfer-confirmed'))
    if role in access.ROOT or role in {'apu','kau'}:
        tasks=[t for t in av.get('tasks',[]) if t.get('state')=='open']
        metrics.append(metric('Открытые поручения',len(tasks),access_section,'tasks-open'))
        dates=[v for t in tasks if (v:=strict_date(t.get('due'))) is not None]
        count=sum(v<at for v in dates) if dates or not tasks else None
        metrics.append(metric('Поручения с истёкшим сроком',count,access_section,'tasks-overdue',note='Открытые поручения с известной датой срока.' if count is not None else 'Нет распознанных дат для расчёта.'))
        if any(strict_date(t.get('due')) is None for t in tasks):notes.append('Часть видимых поручений не имеет распознанного срока; они не отнесены к просроченным.')
    result={'as_of':at.isoformat(),'role':role,'registries':registries,'metrics':metrics,'charts':charts,'notes':notes}
    return result

def append_part6(c,u,out,at,lists=None):
    # Only public, role-scoped list projections; business tasks are independent of access appointments.
    import documents6,tasks6
    def list_view(module,path):
        code,d=module.get(c,u,path,{})
        if code!=200:raise org.Reject(code,d.get('error','Раздел недоступен'))
        return d
    documents,tasks,notices=lists if lists is not None else (list_view(documents6,'/api/documents6'),list_view(tasks6,'/api/tasks6'),list_view(tasks6,'/api/notifications6'))
    doc_items=documents.get('items',[]);task_items=tasks.get('items',[])
    role=u['role'];has_task=role!='member' or bool(task_items)
    registries=out['registries'];metrics=out['metrics'];charts=out['charts']
    registries.append({'section':'documents6','title':'Документы','count':len(doc_items)})
    if has_task:registries.append({'section':'tasks6','title':'Поручения','count':len(task_items)})
    registries.append({'section':'notifications6','title':'Уведомления','count':len(notices.get('items',[]))})
    doc_action=documents6.INBOX
    task_action=tasks6.REQUIRED_ACTIONS
    def actions(v):return {k for k,y in v.items() if y is True} if isinstance(v,dict) else set(v or [])
    def actionable(rows,section,keys):
        result=[]
        for item in rows:
            enabled=actions(item.get('capabilities'))&keys
            if enabled:
                result.append({'section':section,'id':item['id'],'title':item.get('title') or item.get('description') or f'Карточка №{item["id"]}','state':item.get('state'),'deadline':item.get('deadline'),'actions':sorted(enabled)})
        return result
    da=actionable(doc_items,'documents6',doc_action);ta=actionable(task_items,'tasks6',task_action) if has_task else []
    inbox=sorted(da+ta,key=lambda x:(strict_date(x.get('deadline')) is None,strict_date(x.get('deadline')) or datetime.date.max,x['section'],x['id']))
    registries.append({'section':'action6','title':'Требует моего действия','count':len(inbox)})
    out.update({'part06':True,'unread':notices.get('unread',0),'action_items':inbox[:8],'action_count':len(inbox)})
    metrics.append(metric('Документы: требуют моего действия',len(da),'documents6','action'))
    if has_task:
        metrics.append(metric('Поручения: требуют моего действия',len(ta),'tasks6','action'))
        eligible=[x for x in task_items if x.get('state')!='closed' and strict_date(x.get('deadline')) is not None]
        metrics.append(metric('Поручения: срок истёк',sum(strict_date(x.get('deadline'))<at for x in eligible),'tasks6','overdue'))
    metrics.append(metric('Непрочитанные уведомления',out['unread'],'notifications6','unread'))
    doc_states={'new':'Новые','registered':'Зарегистрированы','assigned':'Назначены','received':'Получены','draft':'Проекты','review':'Согласование','reviewed':'Согласованы','returned':'Возвращены','approved':'Утверждены','queued':'В очереди','transmitted':'Переданы имитатору','delivered':'Учебно доставлены','executed':'Исполнены','archived':'Архив'}
    task_states={'issued':'Выданы','accepted':'Приняты','in_progress':'В работе','reported':'Отчёт на проверке','returned':'Возвращены','closed':'Закрыты'}
    def state_chart(items,states,title,section):
        present={item.get('state') for item in items};buckets=[bucket(label,sum(x.get('state')==code for x in items),code) for code,label in states.items() if code in present]
        unknown=present-set(states)
        if unknown:buckets.append(bucket('Другие видимые состояния',sum(x.get('state') in unknown for x in items),'all'))
        if buckets:charts.append({'title':title,'section':section,'buckets':buckets})
    state_chart(doc_items,doc_states,'Документы: текущие этапы','documents6')
    if has_task:state_chart(task_items,task_states,'Поручения: состояние','tasks6')
    out['notes'].append('Документы и поручения: учебная регистрация, утверждение и только локальная имитация отправки; не юридическая подпись.')

def search(c,u,q):
    # The pure adapter tests replace DB projections and pass no connection.
    if c is None:return _search(c,u,q)
    from read_context import snapshot
    with snapshot(c):return _search(c,u,q)

def _search(c,u,q):
    # Доступность разделов определяется той же политикой, что рабочее меню.
    # Не вызываем dashboard/refresh уведомлений: поиск не меняет данные.
    import workspace_search as es
    q=q.strip().casefold()
    if not q:return {'items':[],'total':0,'total_exact':True,'partial':False,'sections':[],'failed_sections':[],'limit':es.RESULT_LIMIT}
    # Та же эффективная конфигурация и флаги, что в центральном HTTP-слое.
    import suite,workspace7,workspace_next,next12_integration
    modes=suite.current_modes()
    active7=modes[7]
    narrow7=active7 and u['role'] in workspace7.NARROW
    narrow_control=workspace_next.control_only(c,u)
    narrow_finance=workspace_next.finance_only(c,u)
    narrow_new=next12_integration.narrow(c,u)
    restricted_next=narrow_control or narrow_finance or narrow_new
    narrow=narrow7 or restricted_next
    result=[];covered=[];visible=set();count=0
    if not narrow:
        for section in SECTIONS:
            rows=projected(c,u,section)
            if not section_available(c,u,section,rows):continue
            covered.append(section)
            for _,item in rows:
                d=data_of(item);explicit=[item['title']]+[str(d[k]) for k in SEARCH_FIELDS[section] if k in d and d[k] is not None and type(d[k]) in (str,int,float)]
                if not any(q in str(v).casefold() for v in explicit):continue
                subtitle=' · '.join(str(d[k]) for k in SEARCH_FIELDS[section] if k in d and d[k] not in (None,'') and type(d[k]) in (str,int,float))
                count+=1
                if len(result)<es.RESULT_LIMIT:result.append({'section':section,'id':item['id'],'title':item['title'],'subtitle':subtitle or f'Карточка №{item["id"]}'})
        if os.environ.get('GUILD_PART06')=='1':
            visible.update(('documents6','tasks6'))
    if active7:
        # Используем существующие scoped GET для профильных меню, не SQL бизнес-таблиц.
        snapshot=workspace7.empty(u,today())
        if not restricted_next:workspace7.append(c,u,snapshot,today())
        if os.environ.get('GUILD_PART08')=='1' and not restricted_next:
            import workspace8
            workspace8.append(c,u,snapshot,today())
        if workspace_next.p9() or workspace_next.p11():workspace_next.append(c,u,snapshot,today())
        visible.update(r['section'] for r in snapshot['registries'])
    if narrow:
        visible=es.narrow_visible(c,u,visible,modes,narrow7,narrow_control,narrow_finance,narrow_new)
    failed=[]
    extra,extra_count,scan_partial,sections=es.extended_search(c,u,q,visible,failed=failed)
    result.extend(extra[:es.RESULT_LIMIT-len(result)]);covered.extend(sections)
    count+=extra_count
    # total — число совпадений в проверенных разрешённых проекциях,
    # не количество возвращённых карточек и не общий объём скрытого реестра.
    return {'items':result,'total':count,'total_exact':not scan_partial,'partial':scan_partial or count>len(result),'sections':covered,'failed_sections':failed,'limit':es.RESULT_LIMIT}

def organization_summary(c,u,id):
    from read_context import snapshot
    with snapshot(c):return _organization_summary(c,u,id)

def _organization_summary(c,u,id):
    r=org.row(c,u,id);d=org.detail(c,u,r);role=u['role']
    contract_rows=[];object_rows=[];pending=[]
    for req in d.get('requests',[]):
        if req.get('state')=='pending':pending.append({'section':'organizations','id':req['id'],'kind':req.get('kind'),'state':'pending','entry_id':d['id']})
    if role!='uit':
        # Один снимок разрешённых проекций. Не загружаем историю и файлы
        # каждого договора/объекта только ради ID и статуса заявки.
        pairs=[(cr,cp) for cr,cp in projected(c,u,'contracts') if data_of(cp).get('organization')==id]
        contract_rows=[item_ref(cp,'contracts') for cr,cp in pairs]
        native=[cr for cr,cp in pairs]
        linked=contracts.summary_linked_object_ids(c,native)
        pending.extend(contracts.summary_pending(c,u,native,4))
        objects=[(ob,op) for ob,op in projected(c,u,'objects') if data_of(op).get('organization')==id or op['id'] in linked]
        object_rows=[item_ref(op,'objects') for ob,op in objects]
        pending.extend(contracts.summary_pending(c,u,[ob for ob,op in objects],5))
    data=data_of(d);docs=visible_documents(c,u,'organizations',r,d)
    notes=['Только доступные карточки, поля и связанные записи. Неизвестные данные не считаются нарушением.', 'Количество документов означает доступные файлы; правила обязательной комплектности пока не реализованы.']
    if data.get('dues')==[]:notes.append('Нет доступных записей о взносах; отсутствие записи не означает нулевой долг.')
    if data.get('nrs')==[]:notes.append('Нет доступных записей НРС; это не доказывает отсутствие специалистов.')
    from organization360 import related
    related_groups=related(c,u,id,{x['id'] for x in contract_rows},{x['id'] for x in object_rows})
    return {'organization':item_ref(d,'organizations'),'contracts':contract_rows,'objects':object_rows,'related':related_groups,'facts':{'dues':data['dues'] if isinstance(data.get('dues'),list) else None,'nrs':data['nrs'] if isinstance(data.get('nrs'),list) else None,'documents':{'count':docs} if docs is not None else None},'pending_requests':pending,'missing_fields':missing_org(d),'notes':notes}

def get(c,u,path,query):
    if not isinstance(path,str) or not path.startswith(BASE):return None
    try:
        # Never use legacy projection fallback even on a direct module call.
        if not any(os.environ.get(k)=='1' for k in ('GUILD_PART05','GUILD_PART06')) or not org.part4():org.fail(403,'Режим недоступен')
        u=access.actor(c,u)
        if not isinstance(query,dict):raise ValueError('Некорректный запрос')
        tail=path[len(BASE):]
        if tail=='dashboard':
            if query:raise ValueError('Некорректный запрос')
            return 200,dashboard(c,u)
        if tail=='actions':
            import employee_actions
            if not employee_actions.enabled():org.fail(404,'Раздел недоступен')
            if query:raise ValueError('Некорректный запрос')
            d=dashboard(c,u,full_actions=True)
            return 200,{'items':d['action_items'],'total':d['action_count'],'as_of':d['as_of']}
        if tail=='search':
            if set(query)-{'q'}:raise ValueError('Некорректный запрос')
            values=query.get('q',[''])
            if not isinstance(values,list) or len(values)!=1 or not isinstance(values[0],str):raise ValueError('Некорректный запрос')
            q=org.clean_text(values[0],'поиск',500);return 200,search(c,u,q)
        m=re.fullmatch(r'organization/([1-9][0-9]{0,17})',tail)
        if m:
            if query:raise ValueError('Некорректный запрос')
            return 200,organization_summary(c,u,int(m.group(1)))
        if tail.startswith('organization/'):raise ValueError('Некорректный идентификатор')
        return 404,{'error':'Не найдено'}
    except org.Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректный запрос'}
