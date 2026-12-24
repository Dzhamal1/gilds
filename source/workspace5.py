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
    """Existing scoped row/projection; no direct reading of private data for metrics."""
    result=[]
    for id in ids(c,SECTIONS[section]):
        try:
            if section=='organizations':r=org.row(c,u,id);item=org.projection(c,u,r)
            else:r=contracts.row(c,u,id,SECTIONS[section]);item=contracts.projection(c,u,r)
        except org.Reject as e:
            if e.status!=404:raise
            continue
        result.append((r,item))
    return result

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

def dashboard(c,u):
    at=today();role=u['role'];all_rows=get_all(c,u)
    registries=[];metrics=[];charts=[]
    notes=['Текущий срез разрешённых данных, без вымышленной динамики.', 'Риски и несоответствия: в следующей части; оценка рисков не рассчитана.']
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
        details=[(r,details_for(c,u,section,r)) for r,_ in rows]
        # Only the pending requests exposed by the existing per-card detail endpoint.
        pending=sum(sum(q.get('state')=='pending' for q in d.get('requests',[])) for _,d in details)
        metrics.append(metric(f'{TITLES[section]}: видимые заявки на рассмотрении',pending,section,note='Заявки внутри доступных карточек; закрытые области не учитываются.'))
        if section=='organizations' and role in {'president','apu','member'}:
            for fact,label in [('dues','взносам'),('nrs','НРС')]:
                arrays=[data_of(d)[fact] for _,d in details if isinstance(data_of(d).get(fact),list)];facts=[v for records in arrays for v in records]
                confirmed=sum(f.get('quality')=='подтверждено' for f in facts)
                metrics.append(metric(f'Подтверждённые видимые записи по {label}',confirmed if facts else None,section,note='Количество сведений, не расчёт задолженности; отсутствие записей не означает нулевое обязательство.'))
                if facts and role!='member':metrics.append(metric(f'Видимые записи по {label} без подтверждения',len(facts)-confirmed,section,note='Неподтверждённые сведения не являются нарушением.'))
        if role=='president':
            counts=[v for r,d in details if (v:=visible_documents(c,u,section,r,d)) is not None]
            metrics.append(metric(f'{TITLES[section]}: видимые файлы',sum(counts) if counts else None,section,note='Количество доступных файлов, не проверка комплектности.'))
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
    return {'as_of':at.isoformat(),'role':role,'registries':registries,'metrics':metrics,'charts':charts,'notes':notes}

def search(c,u,q):
    q=q.strip().casefold()
    if not q:return {'items':[],'total':0}
    result=[]
    for section in SECTIONS:
        for _,item in projected(c,u,section):
            d=data_of(item);explicit=[item['title']]+[str(d[k]) for k in SEARCH_FIELDS[section] if k in d and d[k] is not None and type(d[k]) in (str,int,float)]
            if not any(q in str(v).casefold() for v in explicit):continue
            subtitle=' · '.join(str(d[k]) for k in SEARCH_FIELDS[section] if k in d and d[k] not in (None,'') and type(d[k]) in (str,int,float))
            result.append({'section':section,'id':item['id'],'title':item['title'],'subtitle':subtitle or f'Карточка №{item["id"]}'})
    return {'items':result,'total':len(result)}

def organization_summary(c,u,id):
    r=org.row(c,u,id);d=org.detail(c,u,r);role=u['role']
    contract_rows=[];object_refs={};object_rows=[];pending=[]
    def collect(section,record):
        for req in record.get('requests',[]):
            if req.get('state')=='pending':pending.append({'section':section,'id':req['id'],'kind':req.get('kind'),'state':'pending','entry_id':record['id']})
    collect('organizations',d)
    if role!='uit':
        for cr,cp in projected(c,u,'contracts'):
            if data_of(cp).get('organization')!=id:continue
            contract_rows.append(item_ref(cp,'contracts'));cd=contracts.detail(c,u,cr);collect('contracts',cd)
            for obj in cd.get('objects',[]):object_refs[obj['id']]=item_ref(obj,'objects')
        for ob,op in projected(c,u,'objects'):
            if data_of(op).get('organization')!=id and op['id'] not in object_refs:continue
            object_rows.append(item_ref(op,'objects'));collect('objects',contracts.detail(c,u,ob))
    data=data_of(d);docs=visible_documents(c,u,'organizations',r,d)
    notes=['Только доступные карточки, поля и связанные записи. Неизвестные данные не считаются нарушением.', 'Количество документов означает доступные файлы; правила обязательной комплектности пока не реализованы.']
    if data.get('dues')==[]:notes.append('Нет доступных записей о взносах; отсутствие записи не означает нулевой долг.')
    if data.get('nrs')==[]:notes.append('Нет доступных записей НРС; это не доказывает отсутствие специалистов.')
    return {'organization':item_ref(d,'organizations'),'contracts':contract_rows,'objects':object_rows,'facts':{'dues':data['dues'] if isinstance(data.get('dues'),list) else None,'nrs':data['nrs'] if isinstance(data.get('nrs'),list) else None,'documents':{'count':docs} if docs is not None else None},'pending_requests':pending,'missing_fields':missing_org(d),'notes':notes}

def get(c,u,path,query):
    if not isinstance(path,str) or not path.startswith(BASE):return None
    try:
        # Never use legacy projection fallback even on a direct module call.
        if os.environ.get('GUILD_PART05')!='1' or not org.part4():org.fail(403,'Режим недоступен')
        u=access.actor(c,u)
        if not isinstance(query,dict):raise ValueError('Некорректный запрос')
        tail=path[len(BASE):]
        if tail=='dashboard':
            if query:raise ValueError('Некорректный запрос')
            return 200,dashboard(c,u)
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
