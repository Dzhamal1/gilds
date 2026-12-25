"""Part 6 isolated business tasks and local notifications (no external transport)."""
import datetime,json,re,sqlite3,os
import access,app
from organization import Reject

TASK='/api/tasks6'; NOTICE='/api/notifications6'
WORKERS={'apu','kau','president','uit'}
STATES={'issued','accepted','in_progress','reported','returned','closed'}
TASK_EVENTS={'issued':'Выдано поручение','accepted':'Поручение принято','started':'Поручение в работе','reported':'Отчёт передан на проверку','returned':'Поручение возвращено в работу','closed':'Поручение закрыто','transfer':'Предложена передача поручения','accept_transfer':'Передача поручения принята','decline_transfer':'Передача поручения отклонена','cancel_transfer':'Предложение передачи отменено','due-soon':'До срока поручения не более трёх дней','overdue':'Срок поручения истёк'}
DOC_EVENTS={'registered':'Документ зарегистрирован','resolved':'Назначена резолюция','received':'Получение подтверждено','revised':'Подготовлена версия','submitted':'Документ передан на согласование','reviewed':'Документ согласован','returned':'Документ возвращён','approved':'Документ учебно утверждён','queued':'Создана локальная очередь','transmitted':'Передано локальному имитатору','delivered':'Учебная доставка','execution_reported':'Учебное исполнение на проверке','execution_returned':'Учебное исполнение возвращено','executed':'Документ исполнен','archived':'Документ архивирован','amended':'Подготовлено изменение','hold':'Введена учебная отметка хранения','released':'Снята учебная отметка хранения'}
MEMBER_EVENTS={'registered','delivered','executed','archived'}
ISSUE_STATES={'registered','assigned','received','draft','review','returned','reviewed','approved','queued','transmitted','delivered','executed'}
REQUIRED_ACTIONS={'accept','start','report','return','close','accept_transfer','decline_transfer'}

def fail(status,message):raise Reject(status,message)
def error(e):return (e.status,{'error':e.message}) if isinstance(e,Reject) else (400,{'error':'Некорректные данные'})
def now():return access.now()
def today():return datetime.datetime.now(datetime.timezone.utc).date()
def date(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Некорректный срок')
    return datetime.date.fromisoformat(v).isoformat()
def j(v):return access.j(v)
def exact(d,fields):access.exact(d,fields)
def actor_value(v):
    exact(v,{'login','role'});login=access.text(v['login'],'логин',160);role=v['role']
    if not isinstance(role,str) or role not in WORKERS:fail(403,'Недопустимый получатель')
    return {'login':login,'role':role}
def same(a,b):return bool(a and b and a['login']==b['login'] and a['role']==b['role'])
def person(a,b):return bool(a and b and a['login']==b['login'])

def ensure(c):
    # Separate tables from legacy access_tasks; DDL via execute avoids an implicit commit during a caller transaction.
    for sql in (
        '''CREATE TABLE IF NOT EXISTS business_tasks6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL,initiator TEXT NOT NULL,executor TEXT NOT NULL,coexecutors TEXT NOT NULL,controller TEXT NOT NULL,deadline TEXT NOT NULL,description TEXT NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,technical INTEGER NOT NULL,assignment INTEGER NOT NULL DEFAULT 1,received_at TEXT,report TEXT,evidence TEXT,pending_transfer TEXT)''',
        '''CREATE INDEX IF NOT EXISTS tasks6_doc ON business_tasks6(doc_id,state)''',
        '''CREATE INDEX IF NOT EXISTS tasks6_open_deadline ON business_tasks6(deadline,state) WHERE state!='closed' ''',
        '''CREATE INDEX IF NOT EXISTS tasks6_state ON business_tasks6(state,id)''',
        '''CREATE TABLE IF NOT EXISTS business_task_history6(id INTEGER PRIMARY KEY,task_id INTEGER NOT NULL REFERENCES business_tasks6(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,state TEXT NOT NULL,deadline TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(task_id,version))''',
        '''CREATE TABLE IF NOT EXISTS notifications6(id INTEGER PRIMARY KEY,login TEXT NOT NULL,role TEXT NOT NULL,kind TEXT NOT NULL,target_id INTEGER NOT NULL,event TEXT NOT NULL,dedupe TEXT NOT NULL,created TEXT NOT NULL,read_at TEXT,UNIQUE(login,role,kind,target_id,dedupe))''',
        '''CREATE INDEX IF NOT EXISTS notifications6_recipient ON notifications6(login,role,id)'''):
        c.execute(sql)
    columns={r['name'] for r in c.execute('PRAGMA table_info(business_tasks6)')}
    if 'regulated' not in columns:c.execute('ALTER TABLE business_tasks6 ADD COLUMN regulated INTEGER NOT NULL DEFAULT 0')
    if 'proof' not in columns:c.execute('ALTER TABLE business_tasks6 ADD COLUMN proof TEXT')
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='documents6'").fetchone():c.execute("UPDATE business_tasks6 SET regulated=1 WHERE regulated=0 AND EXISTS(SELECT 1 FROM documents6 d WHERE d.id=business_tasks6.doc_id AND d.template IN ('act','protocol'))")
def init():
    with app.connect() as c:ensure(c)
def has_open(c,doc_id):
    return bool(c.execute("SELECT 1 FROM business_tasks6 WHERE doc_id=? AND state!='closed' LIMIT 1",(doc_id,)).fetchone())

def open_document_ids(c,ids):
    """Отметки незакрытых поручений для списка документов в одном снимке.

    None означает, что контур ещё не инициализирован; архивирование в этом
    случае не разрешается. Не передаём содержимое поручений в документный API.
    """
    if not table_exists(c,'business_tasks6'):return None
    result=set();ids=sorted(set(ids))
    for i in range(0,len(ids),500):
        chunk=ids[i:i+500];placeholders=','.join('?'*len(chunk))
        result.update(x['doc_id'] for x in c.execute(f"SELECT DISTINCT doc_id FROM business_tasks6 WHERE state!='closed' AND doc_id IN ({placeholders})",chunk))
    return result

def doc_context(c,u,doc_id,candidate=False):
    import documents6
    # These are data-free eligibility checks supplied by the owning document module.
    if not candidate:return documents6.task_context(c,u,doc_id)
    a=documents6.task_candidate(c,u,doc_id)
    if isinstance(a,dict):return a
    return documents6.task_context(c,u,doc_id) if a else None

def technical(d):return bool(d and d.get('service')=='uit' and d.get('kind')=='internal' and d.get('technical') is True)
def issue_allowed(c,d,u):
    import documents6
    return bool(d and u['role'] in WORKERS and (u['role']!='uit' or technical(d)) and d.get('state') in ISSUE_STATES and documents6.procedure_allowed(c,u,d,'tasks_issue'))
def regulated_controller(c,u,t):
    import documents6
    d=doc_context(c,u,t['doc_id'])
    return bool(d and same(u,t['controller']) and not person(u,t['executor']) and documents6.procedure_allowed(c,u,d,'regulated_execute'))
def candidate(c,u,doc_id,tech):
    if not isinstance(u,dict) or u['role'] not in WORKERS or not access.has_role(c,u) or (u['role']=='uit' and not tech):return False
    return bool(doc_context(c,u,doc_id,candidate=True))
def decode_task(r):
    if not r:return None
    out=dict(r)
    for k in ('initiator','executor','coexecutors','controller','pending_transfer'):out[k]=json.loads(out[k]) if out[k] is not None else None
    out['technical']=bool(out['technical']);out['regulated']=bool(out.get('regulated'));out['proof']=json.loads(out['proof']) if out.get('proof') else None;return out
def task_row(c,id):return decode_task(c.execute('SELECT * FROM business_tasks6 WHERE id=?',(id,)).fetchone())
def all_people(t,pending=True):
    return [t[k] for k in ('initiator','executor','controller')]+t['coexecutors']+([t['pending_transfer']['to']] if pending and t['pending_transfer'] else [])
def participant(u,t):return any(same(u,x) for x in all_people(t))
def table_exists(c,name):return bool(c.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?',('table',name)).fetchone())
def technical_participant(c,u,doc_id):
    if not table_exists(c,'business_tasks6'):return False
    return any(participant(u,decode_task(r)) for r in c.execute('SELECT * FROM business_tasks6 WHERE doc_id=? AND technical=1',(doc_id,)))
class TaskReadContext:
    """One read transaction's policy results only; never saved or used on a write."""
    def __init__(self,c):
        self.c=c;self.roles={};self.documents={};self.candidates={};self.tasks={};self.document_rows=None;self.document_scopes={}
    def prepare_documents(self,ids):
        if table_exists(self.c,'documents6'):
            import documents6
            self.document_rows=documents6.load_document_rows(self.c,ids)
    def document_scope(self,u):
        if self.document_rows is None:return None
        key=(u['login'],u['role'])
        if key not in self.document_scopes:
            import documents6
            self.document_scopes[key]=documents6.DocumentReadScope(self.c,u,self.document_rows,versions=u['role']=='member')
        return self.document_scopes[key]
    def has_role(self,u):
        key=(u['login'],u['role'])
        if key not in self.roles:
            scope=self.document_scope(u);self.roles[key]=scope.active if scope else access.has_role(self.c,u)
        return self.roles[key]
    def document(self,u,id):
        key=(u['login'],u['role'],id)
        if key not in self.documents:
            scope=self.document_scope(u)
            if scope:
                import documents6
                self.documents[key]=documents6.task_context(self.c,u,id,scope)
            else:self.documents[key]=doc_context(self.c,u,id)
        return self.documents[key]
    def candidate(self,u,id,tech):
        key=(u['login'],u['role'],id,tech)
        if key not in self.candidates:
            scope=self.document_scope(u)
            if scope:
                import documents6
                self.candidates[key]=u['role'] in WORKERS and (u['role']!='uit' or tech) and bool(documents6.task_candidate(self.c,u,id,scope))
            else:self.candidates[key]=candidate(self.c,u,id,tech)
        return self.candidates[key]
    def task(self,id):
        if id not in self.tasks:self.tasks[id]=task_row(self.c,id)
        return self.tasks[id]

def visible(c,u,t,scope=None):
    if not t or not u or u['role']=='member':return False
    if u['role']=='president' or u['role']=='uit' and not t['technical']:
        return (scope.has_role(u) if scope else access.has_role(c,u)) and bool(scope.document(u,t['doc_id']) if scope else doc_context(c,u,t['doc_id']))
    return participant(u,t) and (scope.has_role(u) if scope else access.has_role(c,u)) and (scope.candidate(u,t['doc_id'],t['technical']) if scope else candidate(c,u,t['doc_id'],t['technical']))
def get_task(c,u,id):
    t=task_row(c,id)
    if not visible(c,u,t):fail(404,'Поручение не найдено')
    return t
def can_work(c,u,t,scope=None):
    return t['state']!='closed' and participant(u,t) and (scope.candidate(u,t['doc_id'],t['technical']) if scope else candidate(c,u,t['doc_id'],t['technical']))
def caps(c,u,t,scope=None):
    if os.environ.get('GUILD_PART12')=='1':
        import governance12_execution as g12
        if not g12.generic_task_action_allowed(c,u,t,None):return []
    if not can_work(c,u,t,scope):return []
    a=[];pending=t['pending_transfer'];creator=same(u,t['initiator']);executor=same(u,t['executor'])
    if pending:
        if same(u,pending['to']):
            if (scope.candidate(pending['by'],t['doc_id'],t['technical']) if scope else candidate(c,pending['by'],t['doc_id'],t['technical'])):a.append('accept_transfer')
            a.append('decline_transfer')
        if creator or same(u,pending['by']):a.append('cancel_transfer')
        return a
    if executor:
        if t['state']=='issued':a.append('accept')
        if t['state']=='accepted':a.append('start')
        if t['state'] in {'in_progress','returned'}:a.append('report')
    if t['state']=='reported' and t['report'] and t['evidence']:
        if (regulated_controller(c,u,t) if t.get('regulated') else creator and not person(u,t['executor'])):
            a.append('return')
            if not t.get('regulated') or t.get('proof'):a.append('close')
    if (creator or executor) and t['state']!='reported':a.append('transfer')
    return a

def view(c,u,t,detail=False,scope=None):
    technical_only=u['role']=='uit' and not t['technical']
    out={k:t[k] for k in ('id','doc_id','deadline','state','version','created','updated','technical','received_at','regulated')}
    out['capabilities']=[] if technical_only else caps(c,u,t,scope)
    out['action_required']=bool(REQUIRED_ACTIONS.intersection(out['capabilities']))
    if technical_only:
        out.pop('regulated',None)
        return out|{'description':f'Поручение №{t["id"]} (технические сведения)'}
    out.update({k:t[k] for k in ('initiator','executor','coexecutors','controller','description','reason','report','evidence','pending_transfer')})
    if detail:
        if t.get('regulated'):
            import documents6
            r=documents6.raw(c,t['doc_id']);out['proof']=t['proof'];out['proof_options']=documents6.proof_options(c,u,r) if r else []
        out['history']=[{**dict(r),'actor':json.loads(r['actor']),'details':json.loads(r['details'])} for r in c.execute('SELECT version,action,actor,state,deadline,stamp,reason,details FROM business_task_history6 WHERE task_id=? ORDER BY version',(t['id'],))]
    return out

def record(c,u,t,action,reason,details=None):
    c.execute('INSERT INTO business_task_history6(task_id,version,action,actor,state,deadline,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?,?)',(t['id'],t['version'],action,j(u),t['state'],t['deadline'],now(),reason,j(details or {})))
    # No report/evidence or descriptions in generic audit; business history stays behind task scope.
    access.audit(c,u,'business_task6_'+action,t['id'],'ok','Учебное поручение')
def notice(c,u,kind,id,event,key):
    c.execute('INSERT OR IGNORE INTO notifications6(login,role,kind,target_id,event,dedupe,created) VALUES(?,?,?,?,?,?,?)',(u['login'],u['role'],kind,id,event,str(key),now()))
def emit_doc(c,doc_id,event,actors):
    """Called in an authorized document transaction after its version changes. No business content in notifications."""
    if event not in DOC_EVENTS:raise ValueError('Неизвестное событие документа')
    for a in actors:
        if not isinstance(a,dict):a={'login':a[0],'role':a[1]}
        if not access.has_role(c,a):continue
        d=doc_context(c,a,doc_id)
        if not d or (a['role']=='member' and event not in MEMBER_EVENTS):continue
        # All recipients of a given version see one notification for the event.
        notice(c,a,'document',doc_id,event,f'{event}:{d["version"]}')
def emit_task(c,t,event,actors):
    for a in actors:
        if visible(c,a,t):notice(c,a,'task',t['id'],event,f'{event}:{t["version"]}')

def specialized_issue(c,id):
    # Поручения из решения выдаются исключительно через профильный реестр.
    if os.environ.get('GUILD_PART12')!='1':return False
    import governance12_execution as g12
    return g12.is_anchor(c,id)

def candidates(c,u,id):
    d=doc_context(c,u,id);issue=issue_allowed(c,d,u) and not specialized_issue(c,id)
    # Transfer is a task operation, not a document grant. The assigned, scoped
    # executor can find eligible people even when original document is hidden.
    transfer=None
    if not issue:
        for r in c.execute('SELECT id FROM business_tasks6 WHERE doc_id=? AND state!=?',(id,'closed')).fetchall():
            t=task_row(c,r['id'])
            if visible(c,u,t) and 'transfer' in caps(c,u,t):transfer=t;break
    if not d and not transfer:fail(404,'Документ не найден')
    if not issue and not transfer:return {'items':[],'can_create':False}
    rows=[];tech=technical(d) if issue else transfer['technical']
    for r in c.execute('SELECT login FROM accounts WHERE active=1 ORDER BY login'):
        for role in access.roles_for(c,r['login']):
            a={'login':r['login'],'role':role}
            if candidate(c,a,id,tech):rows.append(a)
    regulated=bool(d and d.get('regulated') or transfer and transfer.get('regulated'))
    if regulated:
        import documents6
        authorized=[]
        for a in rows:
            ctx=doc_context(c,a,id)
            if ctx:authorized.append(a|{'can_regulated_review':documents6.procedure_allowed(c,a,ctx,'regulated_execute')})
        rows=authorized
    available=any(not person(a,u) and (not regulated or any(x['can_regulated_review'] and not person(a,x) for x in rows)) for a in rows)
    return {'items':rows,'can_create':bool(issue and available),'regulated':regulated}
def create(c,u,d):
    exact(d,{'doc_id','executor','coexecutors','controller','deadline','description','reason'})
    if u['role'] not in WORKERS:fail(403,'Нет полномочий выдачи поручения')
    id=access.ident(d['doc_id'])
    if specialized_issue(c,id):fail(403,'Поручение из решения оформляется через реестр исполнения')
    doc=doc_context(c,u,id)
    if not doc:fail(404,'Документ не найден')
    if not issue_allowed(c,doc,u):fail(403,'Документ или роль не допускает выдачу поручения')
    ex=actor_value(d['executor']);ctl=actor_value(d['controller']);co=d['coexecutors']
    if not isinstance(co,list) or len(co)>15:raise ValueError('Недопустимые соисполнители')
    co=[actor_value(a) for a in co];tech=technical(doc)
    if person(ex,u) or person(ex,ctl) or any(person(a,ex) or person(a,u) or person(a,ctl) for a in co) or len({a['login'] for a in co})!=len(co):fail(403,'Участники поручения должны быть независимы')
    if not all(candidate(c,a,id,tech) for a in [ex,ctl,*co]):fail(403,'У получателя нет действующего назначения')
    if doc.get('regulated'):
        import documents6
        ctl_doc=doc_context(c,ctl,id)
        if not ctl_doc or not documents6.procedure_allowed(c,ctl,ctl_doc,'regulated_execute'):fail(403,'Контролёр не имеет компетенции регламентируемого исполнения')
        if not doc_context(c,ex,id):fail(403,'Исполнитель должен иметь доступ к документу доказательства')
    deadline=date(d['deadline']);description=access.text(d['description'],'описание',8000);reason=access.text(d['reason'],'основание',2000);stamp=now()
    tid=c.execute('INSERT INTO business_tasks6(doc_id,initiator,executor,coexecutors,controller,deadline,description,reason,state,version,created,updated,technical,regulated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(id,j(u),j(ex),j(co),j(ctl),deadline,description,reason,'issued',1,stamp,stamp,int(tech),int(bool(doc.get('regulated'))))).lastrowid
    t=task_row(c,tid);record(c,u,t,'issued',reason,{'executor':ex,'coexecutors':co,'controller':ctl});emit_task(c,t,'issued',[ex,*co,ctl]);return 201,view(c,u,t,True)

def act(c,u,t,d):
    if not isinstance(d,dict):raise ValueError('Запрос')
    action=d.get('action')
    if os.environ.get('GUILD_PART12')=='1':
        import governance12_execution as g12
        if not g12.generic_task_action_allowed(c,u,t,action):fail(403,'Поручение из решения исполняется через реестр исполнения')
    if not isinstance(action,str):raise ValueError('Действие')
    extra={'report':{'report','proof'} if t.get('regulated') else {'report','evidence'},'transfer':{'to'}}.get(action,set())
    if action not in {'accept','start','report','return','close','transfer','accept_transfer','decline_transfer','cancel_transfer'}:raise ValueError('Неизвестное действие')
    exact(d,{'action','version','reason'}|extra)
    ver=access.ident(d['version']);reason=access.text(d['reason'],'основание',2000)
    if ver!=t['version']:fail(409,'Версия изменилась. Обновите карточку')
    if not participant(u,t) or not candidate(c,u,t['doc_id'],t['technical']):fail(403,'Нет полномочий на действие')
    if t['state']=='closed':fail(409,'Поручение закрыто')
    creator=same(u,t['initiator']);executor=same(u,t['executor']);p=t['pending_transfer']
    # Role permission and state conflicts are separate: only actual participants may receive the latter.
    if action in {'accept','start','report'} and not executor:fail(403,'Только ответственный исполнитель')
    if action in {'return','close'} and not (regulated_controller(c,u,t) if t.get('regulated') else creator and not person(u,t['executor'])):fail(403,'Только независимый компетентный проверяющий')
    if action=='transfer' and not (creator or executor):fail(403,'Только инициатор или исполнитель')
    if action in {'accept_transfer','decline_transfer'} and (not p or not same(u,p['to'])):fail(403,'Только назначаемый получатель')
    if action=='cancel_transfer' and (not p or not (creator or same(u,p['by']))):fail(403,'Только инициатор или автор передачи')
    if t.get('regulated') and action=='accept_transfer' and not doc_context(c,u,t['doc_id']):fail(403,'Новый исполнитель не видит доказательство')
    if action=='accept_transfer' and not candidate(c,p['by'],t['doc_id'],t['technical']):fail(403,'Автор передачи утратил назначение')
    if action not in caps(c,u,t):fail(409,'Недоступно на текущем этапе')
    changes={};details={};event=action;to=[]
    if action=='accept':changes={'state':'accepted','received_at':now()};event='accepted';to=[t['initiator'],t['controller'],*t['coexecutors']]
    elif action=='start':changes={'state':'in_progress'};event='started';to=[t['initiator'],t['controller']]
    elif action=='report':
        report=access.text(d['report'],'отчёт',8000)
        if t.get('regulated'):
            import documents6
            r=documents6.raw(c,t['doc_id']);claim=documents6.regulated_proof(c,u,r,d['proof']);evidence=claim['name'];changes={'state':'reported','report':report,'evidence':evidence,'proof':j(claim)};details={'report':report,'proof':claim}
        else:
            evidence=access.text(d['evidence'],'доказательство',8000);changes={'state':'reported','report':report,'evidence':evidence};details={'report':report,'evidence':evidence}
        event='reported';to=[t['initiator'],t['controller']]
    elif action=='return':changes={'state':'returned'};event='returned';to=[t['executor'],t['controller'],*t['coexecutors']]
    elif action=='close':
        if not t['report'] or not t['evidence']:fail(409,'Нет подтверждённого отчёта и доказательства')
        if t.get('regulated'):
            import documents6
            if not t.get('proof'):fail(409,'Нет проверяемого доказательства')
            details={'proof':documents6.regulated_proof(c,u,documents6.raw(c,t['doc_id']),t['proof'])}
        changes={'state':'closed'};event='closed';to=[t['executor'],t['controller'],*t['coexecutors']]
    elif action=='transfer':
        dest=actor_value(d['to'])
        if any(person(dest,a) for a in [t['initiator'],t['executor'],t['controller'],*t['coexecutors']]) or not candidate(c,dest,t['doc_id'],t['technical']):fail(403,'Новый исполнитель недоступен или не независим')
        if t.get('regulated') and not doc_context(c,dest,t['doc_id']):fail(403,'Новый исполнитель не видит доказательство')
        pending={'to':dest,'from':t['executor'],'by':u,'reason':reason,'stamp':now()};changes={'pending_transfer':j(pending)};details=pending;to=[dest,t['initiator'],t['executor'],t['controller']]
    elif action=='accept_transfer':
        # Prior executor may lose a grant; a still-authorized initiator can hand off the work.
        changes={'executor':j(u),'state':'accepted','received_at':now(),'pending_transfer':None,'assignment':t['assignment']+1};details=p;to=[t['initiator'],t['controller'],*t['coexecutors']]
    elif action in {'decline_transfer','cancel_transfer'}:
        changes={'pending_transfer':None};details=p;to=[t['initiator'],t['executor'],t['controller']]
    changes.update(version=t['version']+1,updated=now())
    # Every transition is a compare-and-swap; failures roll back history and notices together.
    if c.execute('UPDATE business_tasks6 SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',tuple(changes.values())+(t['id'],t['version'])).rowcount!=1:fail(409,'Версия изменилась. Обновите карточку')
    updated=task_row(c,t['id']);record(c,u,updated,action,reason,details);emit_task(c,updated,event,to)
    if not visible(c,u,updated):return 200,{'id':updated['id'],'version':updated['version'],'state':updated['state'],'capabilities':[],'action_required':False,'left_scope':True}
    return 200,view(c,u,updated,True)

def reminder_event(t,date_now):
    if t['state']=='closed':return None
    day=(datetime.date.fromisoformat(t['deadline'])-date_now).days
    return 'overdue' if day<0 else 'due-soon' if day<=3 else None

def due_participant_tasks(c,u):
    if u['role']=='member':return []
    d=today();result=[]
    for r in c.execute("SELECT * FROM business_tasks6 WHERE state!='closed' AND deadline<=?",((d+datetime.timedelta(days=3)).isoformat(),)):
        t=decode_task(r);event=reminder_event(t,d)
        if event and (same(u,t['executor']) or event=='overdue' and same(u,t['controller'])):result.append((t,event))
    return result

def refresh(c,u,scope=None,due=None,existing=None):
    for t,event in due if due is not None else due_participant_tasks(c,u):
        if not visible(c,u,t,scope):continue
        key=f'{event}:{t["deadline"]}:{t["assignment"]}'
        if existing is None or (t['id'],key) not in existing:notice(c,u,'task',t['id'],event,key)
def notification_visible(c,u,r,scope=None):
    if r['login']!=u['login'] or r['role']!=u['role']:return False
    if r['kind']=='document':return bool(scope.document(u,r['target_id']) if scope else doc_context(c,u,r['target_id'])) and (u['role']!='member' or r['event'] in MEMBER_EVENTS)
    t=scope.task(r['target_id']) if scope else task_row(c,r['target_id'])
    return visible(c,u,t,scope) and participant(u,t)
def notice_view(r):
    kind=r['kind'];event=r['event'];msg=(DOC_EVENTS if kind=='document' else TASK_EVENTS).get(event,'Учебное уведомление')
    return {'id':r['id'],'kind':kind,'event':event,'doc_id' if kind=='document' else 'task_id':r['target_id'],'created':r['created'],'read':r['read_at'] is not None,'read_at':r['read_at'],'message':msg}
def notifications(c,u,refresh_due=True):
    scope=TaskReadContext(c)
    sql='SELECT * FROM notifications6 WHERE login=? AND role=? ORDER BY id DESC';params=(u['login'],u['role'])
    before=c.execute(sql,params).fetchall();due=due_participant_tasks(c,u) if refresh_due else []
    # Batch notification target lookup; a notification conveys no independent grant.
    ids=list({r['target_id'] for r in before if r['kind']=='task'});docs={r['target_id'] for r in before if r['kind']=='document'}
    for i in range(0,len(ids),500):
        chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
        scope.tasks.update(dict.fromkeys(chunk,None))
        for row in c.execute(f'SELECT * FROM business_tasks6 WHERE id IN ({ph})',chunk):scope.tasks[row['id']]=decode_task(row)
    scope.tasks.update({t['id']:t for t,_ in due})
    docs.update(t['doc_id'] for t in scope.tasks.values() if t)
    scope.prepare_documents(docs)
    existing={(r['target_id'],r['dedupe']) for r in before if r['kind']=='task'}
    if refresh_due:refresh(c,u,scope,due,existing)
    rows=[notice_view(r) for r in (c.execute(sql,params) if refresh_due else before) if notification_visible(c,u,r,scope)]
    return {'items':rows,'unread':sum(not r['read'] for r in rows)}
def read_notice(c,u,id,d):
    exact(d,set());r=c.execute('SELECT * FROM notifications6 WHERE id=?',(id,)).fetchone()
    if not r or not notification_visible(c,u,r):fail(404,'Уведомление не найдено')
    if r['read_at'] is None:c.execute('UPDATE notifications6 SET read_at=? WHERE id=? AND read_at IS NULL',(now(),id))
    return 200,notice_view(c.execute('SELECT * FROM notifications6 WHERE id=?',(id,)).fetchone())

def param(q,k,default=''):
    v=q.get(k,default)
    if isinstance(v,list):
        if len(v)!=1:raise ValueError('Фильтр')
        v=v[0]
    if not isinstance(v,str):raise ValueError('Фильтр')
    return v
def qid(v):
    if not re.fullmatch(r'[1-9][0-9]{0,18}',v):raise ValueError('ID')
    return access.ident(int(v))
def get_list(c,u,q):
    c.execute('SAVEPOINT tasks6_list_read')
    try:return _get_list(c,u,q,TaskReadContext(c))
    finally:c.execute('RELEASE tasks6_list_read')

def _get_list(c,u,q,scope):
    doc=param(q,'doc');did=qid(doc) if doc else None
    can=False
    if did is None and u['role'] in WORKERS and table_exists(c,'documents6'):
        ids=[r['id'] for r in c.execute('SELECT id FROM documents6')];scope.prepare_documents(ids)
        can=any(issue_allowed(c,scope.document(u,id),u) for id in ids)
    if did is not None:
        d=scope.document(u,did)
        if not d:
            # A task recipient can list only their own explicitly scoped task, never infer other document data.
            if not any(visible(c,u,decode_task(x),scope) for x in c.execute('SELECT * FROM business_tasks6 WHERE doc_id=?',(did,))):fail(404,'Документ не найден')
        can=bool(d and issue_allowed(c,d,u))
    f=param(q,'filter','all');state=param(q,'state',param(q,'status'));needle=param(q,'q').casefold().strip()
    if f not in {'','all','mine','action','overdue','closed','active','due-soon'} and f not in STATES:raise ValueError('Фильтр')
    if state and state not in STATES:raise ValueError('Состояние')
    if u['role']=='member':return {'items':[],'total':0,'can_create':False}
    where=[];params=[];at=today()
    if did is not None:where.append('doc_id=?');params.append(did)
    if state:where.append('state=?');params.append(state)
    if f in STATES:where.append('state=?');params.append(f)
    if f in {'active','overdue','due-soon'}:where.append("state!='closed'")
    if f=='overdue':where.append('deadline<?');params.append(at.isoformat())
    if f=='due-soon':where.extend(('deadline>=?','deadline<=?'));params.extend((at.isoformat(),(at+datetime.timedelta(days=3)).isoformat()))
    rows=[decode_task(r) for r in c.execute('SELECT * FROM business_tasks6'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY id DESC',params)];items=[]
    scope.prepare_documents([t['doc_id'] for t in rows])
    for t in rows:
        if f=='mine' and not participant(u,t):continue
        if not visible(c,u,t,scope):continue
        x=view(c,u,t,scope=scope)
        if f=='action' and not x['action_required']:continue
        if needle:
            searchable=[str(x['id']),str(x['doc_id']),x['state'],x['deadline'],x.get('description','')]
            if u['role']!='uit' or t['technical']:searchable.extend([x.get('reason') or '',x.get('report') or '',x.get('evidence') or ''])
            if not any(needle in s.casefold() for s in searchable):continue
        items.append(x)
    return {'items':items,'total':len(items),'can_create':can}

def get(c,u,path,q):
    if os.environ.get('GUILD_PART06')!='1':return 403,{'error':'Раздел недоступен в этом режиме'}
    try:
        u=access.actor(c,u)
        if path==TASK:return 200,get_list(c,u,q)
        if path==TASK+'/candidates':return 200,candidates(c,u,qid(param(q,'doc')))
        m=re.fullmatch(TASK+r'/([1-9][0-9]{0,18})',path)
        if m:return 200,view(c,u,get_task(c,u,qid(m[1])),True)
        if path==NOTICE:
            c.execute('SAVEPOINT notifications6_refresh')
            try:r=notifications(c,u);c.execute('RELEASE notifications6_refresh');return 200,r
            except Exception:c.execute('ROLLBACK TO notifications6_refresh');c.execute('RELEASE notifications6_refresh');raise
        return 404,{'error':'Не найдено'}
    except (Reject,ValueError,TypeError,OverflowError) as e:return error(e)
    except sqlite3.OperationalError as e:
        if 'locked' in str(e).lower() or 'busy' in str(e).lower():return 409,{'error':'Данные изменились. Повторите запрос'}
        raise

def post(c,u,path,d):
    if os.environ.get('GUILD_PART06')!='1':return 403,{'error':'Раздел недоступен в этом режиме'}
    c.execute('SAVEPOINT business_task6_change')
    try:
        u=access.actor(c,u)
        if path==TASK:result=create(c,u,d)
        else:
            m=re.fullmatch(TASK+r'/([1-9][0-9]{0,18})/action',path);n=re.fullmatch(NOTICE+r'/([1-9][0-9]{0,18})/read',path)
            if m:result=act(c,u,get_task(c,u,qid(m[1])),d)
            elif n:result=read_notice(c,u,qid(n[1]),d)
            else:fail(404,'Не найдено')
        c.execute('RELEASE business_task6_change');return result
    except (Reject,ValueError,TypeError,OverflowError,sqlite3.IntegrityError,sqlite3.OperationalError) as e:
        c.execute('ROLLBACK TO business_task6_change');c.execute('RELEASE business_task6_change')
        if isinstance(e,sqlite3.OperationalError):
            if 'locked' in str(e).lower() or 'busy' in str(e).lower():return 409,{'error':'Данные изменились. Повторите запрос'}
            raise
        return error(e)
