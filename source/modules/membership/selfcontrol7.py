"""Part 7: versioned synthetic self-control, manual completeness review and referral only."""
import base64,binascii,hashlib,json,os,re,sqlite3
import app,access,documents6 as doc,membership7_access as policy,tasks6
from organization import Reject,fail,now,j,clean_text

BASE='/api/selfcontrol7'
ROLES={'member','apu','kau','president'}
ANSWERS={'yes','no','unknown','not_applicable'}
# Stable question IDs survive wording revisions. Educational examples, not legal criteria.
TEMPLATES={
    1:[('records','Учебная проверка: актуальны ли собственные сведения организации?'),
       ('documents','Учебная проверка: есть ли подтверждающие материалы за период?')],
    2:[('records','Учебная проверка: проверены ли и актуализированы собственные сведения за период?'),
       ('documents','Учебная проверка: есть ли актуальные подтверждающие материалы за период?'),
       ('followup','Учебная проверка: выполнены ли ранее согласованные мероприятия, если применимо?')]
}
CURRENT=max(TEMPLATES)
MAX_FILES=60
def enabled():return os.environ.get('GUILD_PART07')=='1'
def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS selfcontrol_cases7(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),period_start TEXT NOT NULL,period_end TEXT NOT NULL,deadline TEXT NOT NULL,template_version INTEGER NOT NULL,questions TEXT NOT NULL,answers TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL,creator TEXT NOT NULL,reviewer TEXT,submitted_by TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(org_id,period_start,period_end));
        CREATE INDEX IF NOT EXISTS selfcontrol_org7 ON selfcontrol_cases7(org_id,id);
        CREATE TABLE IF NOT EXISTS selfcontrol_files7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES selfcontrol_cases7(id),question_id TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(case_id,question_id,name,sha256));
        CREATE INDEX IF NOT EXISTS selfcontrol_file7 ON selfcontrol_files7(case_id,id);
        CREATE TABLE IF NOT EXISTS selfcontrol_submissions7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES selfcontrol_cases7(id),version INTEGER NOT NULL,public_version INTEGER NOT NULL,stamp TEXT NOT NULL,actor TEXT NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,UNIQUE(case_id,version));
        CREATE TABLE IF NOT EXISTS selfcontrol_history7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES selfcontrol_cases7(id),version INTEGER NOT NULL,public_version INTEGER NOT NULL,action TEXT NOT NULL,state TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,public INTEGER NOT NULL,UNIQUE(case_id,version));
        CREATE TABLE IF NOT EXISTS selfcontrol_referrals7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES selfcontrol_cases7(id),submission_id INTEGER NOT NULL REFERENCES selfcontrol_submissions7(id),question_id TEXT NOT NULL,specialist_login TEXT NOT NULL,specialist_role TEXT NOT NULL,reason TEXT NOT NULL,evidence TEXT NOT NULL,task_id INTEGER,creator TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(case_id,submission_id,question_id,specialist_login,specialist_role));
        CREATE INDEX IF NOT EXISTS selfcontrol_referrals_assignee7 ON selfcontrol_referrals7(specialist_login,specialist_role,id);
        CREATE TABLE IF NOT EXISTS selfcontrol_notices7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES selfcontrol_cases7(id),login TEXT NOT NULL,role TEXT NOT NULL,event TEXT NOT NULL,version INTEGER NOT NULL,stamp TEXT NOT NULL,read_at TEXT,referral_id INTEGER REFERENCES selfcontrol_referrals7(id),UNIQUE(case_id,login,role,event,version));
        CREATE INDEX IF NOT EXISTS selfcontrol_notices_recipient7 ON selfcontrol_notices7(login,role,id);
        ''')
def actor(c,u):
    u=policy.actor(c,u)
    if u['role'] not in ROLES:fail(403,'Раздел недоступен')
    return u
def question_list(v):
    if type(v) is not int or v not in TEMPLATES:raise ValueError('Версия учебного шаблона')
    return [{'id':k,'title':t,'required':True} for k,t in TEMPLATES[v]]
def templates():
    return {'items':[{'version':v,'questions':question_list(v)} for v in sorted(TEMPLATES)],'current_version':CURRENT,'local_only':True,'note':'Учебный чек-лист, не нормативное заключение.'}
def digest(v):return hashlib.sha256(j(v).encode('utf-8')).hexdigest()
def raw(c,id):
    r=c.execute('SELECT * FROM selfcontrol_cases7 WHERE id=?',(id,)).fetchone()
    if not r:return None
    r=dict(r)
    for k in ('questions','answers','creator','reviewer','submitted_by'):
        r[k]=json.loads(r[k]) if r[k] is not None else None
    return r
def staff_scope(c,u,id,approve=False):
    return u['role'] in {'apu','kau'} and access.covers(c,u,1,entry_id=id,approve=approve)
def full_read(c,u,r):
    if not r:return False
    if u['role']=='president':return True
    if u['role']=='member':return policy.member_can(c,u,r['org_id'],'selfcontrol')
    if u['role']=='apu':return r['state']!='draft' and staff_scope(c,u,r['org_id'])
    return False
def row(c,u,id):
    r=raw(c,id)
    if not full_read(c,u,r):fail(404,'Чек-лист недоступен')
    return r
def same(a,b):return bool(a and b and a['login']==b['login'] and a['role']==b['role'])
def independent(a,b):return not b or a['login']!=b['login']
def caps(c,u,r):
    member=u['role']=='member' and policy.member_can(c,u,r['org_id'],'selfcontrol',True)
    staff=u['role']=='apu' and staff_scope(c,u,r['org_id'])
    review=staff and same(u,r['reviewer']) and staff_scope(c,u,r['org_id'],True) and independent(u,r['submitted_by'])
    return {'save':bool(member and r['state'] in {'draft','returned'}),
            'submit':bool(member and r['state'] in {'draft','returned'}),
            'upload':bool(member and r['state'] in {'draft','returned'}),
            'assign':bool(staff and r['state']=='submitted'),
            'return':bool(review and r['state']=='submitted'),
            'review':bool(review and r['state']=='submitted'),
            'refer':bool(review and r['state']=='reviewed'),'link_task':bool(review and r['state']=='reviewed')}
def version(u,r):return r['public_version'] if u['role']=='member' else r['version']
def exact_version(u,r,d):
    if type(d.get('version')) is not int or d['version']!=version(u,r):fail(409,'Версия изменилась. Обновите чек-лист.')
def file_meta(f):return {k:f[k] for k in ('id','question_id','name','mime','size','sha256','stamp')}
def all_files(c,r):return [dict(f) for f in c.execute('SELECT id,question_id,name,mime,size,sha256,stamp FROM selfcontrol_files7 WHERE case_id=? ORDER BY id',(r['id'],))]
def file_row(c,r,id,question=None):
    f=c.execute('SELECT * FROM selfcontrol_files7 WHERE case_id=? AND id=?',(r['id'],doc.ident(id))).fetchone()
    if not f or question is not None and f['question_id']!=question:fail(404,'Доказательство недоступно')
    if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность доказательства')
    # The independent immutable submission inventory also seals the evidence metadata.
    for sub in submission_rows(c,r):
        for sealed in sub['files']:
            if sealed['id']==id and sealed!=file_meta(f):fail(409,'Нарушена целостность переданного доказательства')
    return f
def question(r,k):
    if not isinstance(k,str) or not any(q['id']==k for q in r['questions']):raise ValueError('Неизвестный вопрос')
    return k
def evidence(c,r,k,ids):
    if not isinstance(ids,list) or len(ids)>20 or any(type(i) is not int for i in ids) or len(set(ids))!=len(ids):raise ValueError('Список доказательств')
    return [file_meta(file_row(c,r,i,k)) for i in ids]
def sanitize_answers(c,r,values):
    if not isinstance(values,dict) or len(values)>len(r['questions']):raise ValueError('Ответы чек-листа')
    out={}
    for k,v in values.items():
        question(r,k);doc.exact(v,{'answer','reason','evidence_ids'})
        if not isinstance(v['answer'],str) or v['answer'] not in ANSWERS:raise ValueError('Недопустимый ответ')
        reason=clean_text(v['reason'],'основание',2000,v['answer']=='not_applicable')
        refs=evidence(c,r,k,v['evidence_ids'])
        out[k]={'answer':v['answer'],'reason':reason,'evidence_ids':[f['id'] for f in refs]}
    return out
def event(c,u,r,a,reason,details,public=True):
    c.execute('INSERT INTO selfcontrol_history7(case_id,version,public_version,action,state,actor,stamp,reason,details,public) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],r['version'],r['public_version'],a,r['state'],j(u),now(),reason,j(details),int(public)))
def bump(c,u,r,a,reason,changes=None,details=None,public=True):
    changes=dict(changes or {})
    for k in {'answers','reviewer','submitted_by'}&changes.keys():changes[k]=j(changes[k]) if changes[k] is not None else None
    changes.update(version=r['version']+1,public_version=r['public_version']+int(public),updated_at=now())
    if c.execute('UPDATE selfcontrol_cases7 SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
    r=raw(c,r['id']);event(c,u,r,a,reason,details or {},public);return r
def submission_rows(c,r):
    out=[]
    for f in c.execute('SELECT * FROM selfcontrol_submissions7 WHERE case_id=? ORDER BY id',(r['id'],)):
        snap=json.loads(f['snapshot'])
        if digest(snap)!=f['sha256']:fail(409,'Нарушена целостность переданной версии')
        out.append({'id':f['id'],'version':f['public_version'],'stamp':f['stamp'],'sha256':f['sha256'],**snap})
    return out
def referral_row(c,f,u):
    ev=json.loads(f['evidence']);r=raw(c,f['case_id'])
    s=next((x for x in submission_rows(c,r) if x['id']==f['submission_id']),None)
    if not s:fail(409,'Исходная версия недоступна')
    q=next((x for x in s['questions'] if x['id']==f['question_id']),None)
    if not q or not ev or any(x not in s['files'] or x['question_id']!=q['id'] for x in ev):fail(409,'Исходное доказательство недоступно')
    answer=dict(s['answers'][q['id']]);answer['evidence_ids']=[x['id'] for x in ev]
    task=tasks6.task_row(c,f['task_id']) if f['task_id'] else None
    task_id=f['task_id'] if task and tasks6.visible(c,u,task) else None
    return {'id':f['id'],'case_id':f['case_id'],'org_id':r['org_id'],'submission_id':f['submission_id'],'question_id':f['question_id'],'question':q,'answer':answer,'evidence':ev,'specialist':{'login':f['specialist_login'],'role':f['specialist_role']},'reason':f['reason'],'task_id':task_id,'state':'task_linked' if task_id else 'prepared','created_at':f['stamp'],'local_only':True}
def specialist_read(c,u,r,f):
    return bool(r and f['specialist_login']==u['login'] and f['specialist_role']==u['role'] and staff_scope(c,u,r['org_id']))
def referred_files(c,u,r):
    if not r or u['role'] not in {'apu','kau'} or not staff_scope(c,u,r['org_id']):return {}
    result={}
    for f in c.execute('SELECT * FROM selfcontrol_referrals7 WHERE case_id=? AND specialist_login=? AND specialist_role=?',(r['id'],u['login'],u['role'])):
        for x in json.loads(f['evidence']):result[x['id']]=x
    return result
def basic(c,u,r):
    return {'id':r['id'],'org_id':r['org_id'],'period_start':r['period_start'],'period_end':r['period_end'],'deadline':r['deadline'],'template_version':r['template_version'],'state':r['state'],'version':version(u,r),'local_only':True}
def detail(c,u,r):
    member=u['role']=='member';sub=submission_rows(c,r)
    # APU only receives the most recent submitted content, not edits during correction.
    private_draft=u['role']=='apu' and r['state']=='returned'
    files=list({f['id']:f for snap in sub for f in snap['files']}.values()) if u['role']=='apu' else all_files(c,r)
    answers=sub[-1]['answers'] if private_draft and sub else r['answers']
    history=[]
    for h in c.execute('SELECT * FROM selfcontrol_history7 WHERE case_id=? ORDER BY version',(r['id'],)):
        if member and not h['public'] or u['role']=='apu' and h['action'] in {'save','upload'}:continue
        history.append({'version':h['public_version'] if member else h['version'],'action':h['action'],'state':h['state'],'stamp':h['stamp'],'reason':h['reason'],**({} if member else {'actor':json.loads(h['actor']),'details':json.loads(h['details'])})})
    referrals=[]
    if not member:
        referrals=[referral_row(c,f,u) for f in c.execute('SELECT * FROM selfcontrol_referrals7 WHERE case_id=? ORDER BY id',(r['id'],))]
    return basic(c,u,r)|{'questions':r['questions'],'answers':answers,'files':files,'submissions':sub,'history':history,'referrals':referrals,'reviewer':None if member else r['reviewer'],'capabilities':caps(c,u,r)}
def notify(c,r,u,event,referral_id=None):
    if u and access.has_role(c,u):
        c.execute('INSERT OR IGNORE INTO selfcontrol_notices7(case_id,login,role,event,version,stamp,referral_id) VALUES(?,?,?,?,?,?,?)',(r['id'],u['login'],u['role'],event,r['version'],now(),referral_id))
def notices(c,u):
    out=[]
    for f in c.execute('SELECT * FROM selfcontrol_notices7 WHERE login=? AND role=? ORDER BY id DESC',(u['login'],u['role'])):
        r=raw(c,f['case_id'])
        if f['referral_id']:
            ref=c.execute('SELECT * FROM selfcontrol_referrals7 WHERE id=? AND case_id=?',(f['referral_id'],f['case_id'])).fetchone()
            if not ref or not specialist_read(c,u,r,ref):continue
        elif not full_read(c,u,r):continue
        out.append({'id':f['id'],'case_id':f['case_id'],'event':f['event'],'created':f['stamp'],'read':f['read_at'] is not None,'referral_id':f['referral_id']})
    return {'items':out,'unread':sum(not f['read'] for f in out),'local_only':True}
def create(c,u,d):
    doc.exact(d,{'org_id','period_start','period_end','deadline','template_version'})
    id=doc.ident(d['org_id'])
    if u['role']!='member':fail(403,'Только представитель члена создаёт чек-лист')
    if not policy.member_can(c,u,id,'selfcontrol'):fail(404,'Организация недоступна')
    if not policy.member_can(c,u,id,'selfcontrol',True):fail(403,'Нет полномочий подачи')
    start,end,due=[doc.date(d[k]) for k in ('period_start','period_end','deadline')]
    if start>end or due<end:raise ValueError('Период и срок')
    questions=question_list(d['template_version']);stamp=now()
    if c.execute('SELECT 1 FROM selfcontrol_cases7 WHERE org_id=? AND period_start=? AND period_end=?',(id,start,end)).fetchone():fail(409,'Чек-лист за этот период уже есть')
    rid=c.execute("INSERT INTO selfcontrol_cases7(org_id,period_start,period_end,deadline,template_version,questions,answers,state,version,public_version,creator,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'draft',1,1,?,?,?)",(id,start,end,due,d['template_version'],j(questions),j({}),j(u),stamp,stamp)).lastrowid
    r=raw(c,rid);event(c,u,r,'create','Создан учебный черновик',{});return 201,detail(c,u,r)
def specialist_value(v):
    doc.exact(v,{'login','role'})
    if v['role'] not in {'apu','kau'}:fail(403,'Недопустимый специалист')
    return {'login':clean_text(v['login'],'логин',160,True),'role':v['role']}
def candidates(c,u,r):
    if u['role']!='apu' or not staff_scope(c,u,r['org_id']):fail(403,'Назначение недоступно')
    reviewers=[];specialists=[]
    for row in c.execute('SELECT login FROM accounts WHERE active=1 ORDER BY login'):
        login=row['login']
        for role in access.roles_for(c,login):
            a={'login':login,'role':role}
            if role=='apu' and independent(a,r['submitted_by']) and staff_scope(c,a,r['org_id'],True):reviewers.append(a)
            if role in {'apu','kau'} and independent(a,u) and staff_scope(c,a,r['org_id']):specialists.append(a)
    return {'reviewers':reviewers,'specialists':specialists}
def validate_task(c,u,r,specialist,id):
    if id is None:return
    t=tasks6.task_row(c,doc.ident(id))
    if not t or t['technical'] or t['state']=='closed' or not same(t['executor'],specialist) or not tasks6.visible(c,u,t) or not tasks6.visible(c,specialist,t):fail(404,'Поручение недоступно')
    ctx=doc.task_context(c,u,t['doc_id'])
    if not ctx or ctx['links']!=[{'registry':1,'entry_id':r['org_id']}]:fail(404,'Поручение не относится к этой организации')
def act(c,u,r,d):
    action=d.get('action') if isinstance(d,dict) else None
    extras={'save':{'answers'},'submit':set(),'assign':{'reviewer'},'return':set(),'review':set(),'refer':{'question_id','evidence_ids','specialist'},'link_task':{'referral_id','task_id'}}
    if not isinstance(action,str) or action not in extras:raise ValueError('Неизвестное действие')
    doc.exact(d,{'action','version','reason'}|extras[action],{'task_id'} if action=='refer' else ())
    if not caps(c,u,r)[action]:fail(403,'Действие недоступно')
    exact_version(u,r,d);reason=clean_text(d['reason'],'основание',2000,True);changes={};info={};public=True
    if action=='save':changes['answers']=sanitize_answers(c,r,d['answers'])
    elif action=='submit':
        answers=sanitize_answers(c,r,r['answers'])
        if len(answers)!=len(r['questions']):fail(409,'Заполните все вопросы')
        files=[f for k,v in answers.items() for f in evidence(c,r,k,v['evidence_ids'])]
        snapshot={'template_version':r['template_version'],'period_start':r['period_start'],'period_end':r['period_end'],'deadline':r['deadline'],'questions':r['questions'],'answers':answers,'files':files}
        c.execute('INSERT INTO selfcontrol_submissions7(case_id,version,public_version,stamp,actor,snapshot,sha256) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version']+1,r['public_version']+1,now(),j(u),j(snapshot),digest(snapshot)))
        changes={'state':'submitted','submitted_by':u}
        if r['reviewer'] and not independent(u,r['reviewer']):changes['reviewer']=None
    elif action=='assign':
        a=specialist_value(d['reviewer'])
        if a['role']!='apu' or not independent(a,r['submitted_by']) or not staff_scope(c,a,r['org_id'],True):fail(403,'Нужен независимый действующий специалист АПУ')
        changes['reviewer']=a;public=False
    elif action=='return':changes['state']='returned'
    elif action=='review':changes['state']='reviewed'
    elif action=='refer':
        k=question(r,d['question_id']);specialist=specialist_value(d['specialist']);sub=submission_rows(c,r)[-1]
        if not staff_scope(c,specialist,r['org_id']):fail(403,'Нет назначения специалиста')
        if not independent(specialist,u):fail(403,'Выберите другого специалиста')
        if sub['answers'][k]['answer'] not in {'no','unknown'}:fail(409,'Нет замечания для передачи')
        ev=evidence(c,r,k,d['evidence_ids'])
        if not ev or any(x not in sub['files'] for x in ev):fail(409,'Выберите доказательство из переданной версии')
        task=d.get('task_id');validate_task(c,u,r,specialist,task)
        if c.execute('SELECT 1 FROM selfcontrol_referrals7 WHERE case_id=? AND submission_id=? AND question_id=? AND specialist_login=? AND specialist_role=?',(r['id'],sub['id'],k,specialist['login'],specialist['role'])).fetchone():fail(409,'Замечание уже подготовлено')
        rid=c.execute('INSERT INTO selfcontrol_referrals7(case_id,submission_id,question_id,specialist_login,specialist_role,reason,evidence,task_id,creator,stamp) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],sub['id'],k,specialist['login'],specialist['role'],reason,j(ev),task,j(u),now())).lastrowid
        info={'referral_id':rid};public=False
    elif action=='link_task':
        f=c.execute('SELECT * FROM selfcontrol_referrals7 WHERE case_id=? AND id=?',(r['id'],doc.ident(d['referral_id']))).fetchone()
        if not f:fail(404,'Передача недоступна')
        if f['task_id'] is not None:fail(409,'Поручение уже связано')
        specialist={'login':f['specialist_login'],'role':f['specialist_role']}
        if not staff_scope(c,specialist,r['org_id']):fail(403,'Назначение специалиста прекращено')
        task=doc.ident(d['task_id']);validate_task(c,u,r,specialist,task)
        for ev in json.loads(f['evidence']):
            if ev!=file_meta(file_row(c,r,ev['id'],f['question_id'])):fail(409,'Нарушена целостность доказательства')
        rid=f['id']
        c.execute('UPDATE selfcontrol_referrals7 SET task_id=? WHERE id=? AND task_id IS NULL',(task,rid))
        info={'referral_id':rid,'task_id':task};public=False
    r=bump(c,u,r,action,reason,changes,info,public)
    if action in {'submit','assign'}:notify(c,r,r['reviewer'],'submitted' if action=='submit' else 'assigned')
    elif action in {'review','return'}:notify(c,r,r['submitted_by'],action)
    elif action in {'refer','link_task'}:notify(c,r,specialist,'referral' if action=='refer' else 'task_linked',rid)
    return detail(c,u,r)
def upload(c,u,r,d):
    doc.exact(d,{'version','question_id','name','mime','content_b64','reason'})
    if not caps(c,u,r)['upload']:fail(403,'Прикрепление недоступно')
    exact_version(u,r,d);k=question(r,d['question_id']);name=clean_text(d['name'],'имя файла',120,True);reason=clean_text(d['reason'],'основание',2000,True)
    mime=d['mime'];b=d['content_b64']
    if not isinstance(mime,str) or not isinstance(b,str) or len(b)>(doc.MAX_FILE+2)//3*4:raise ValueError('Размер или тип файла')
    content=base64.b64decode(b,validate=True)
    if not 0<len(content)<=doc.MAX_FILE:raise ValueError('Размер файла')
    doc.verify_file(name,mime,content);sha=hashlib.sha256(content).hexdigest()
    if c.execute('SELECT COUNT(*) FROM selfcontrol_files7 WHERE case_id=?',(r['id'],)).fetchone()[0]>=MAX_FILES:fail(409,'Достигнут учебный лимит вложений')
    if c.execute('SELECT 1 FROM selfcontrol_files7 WHERE case_id=? AND question_id=? AND name=? AND sha256=?',(r['id'],k,name,sha)).fetchone():fail(409,'Файл уже прикреплён')
    id=c.execute('INSERT INTO selfcontrol_files7(case_id,question_id,name,mime,size,sha256,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],k,name,mime,len(content),sha,content,j(u),now(),reason)).lastrowid
    return detail(c,u,bump(c,u,r,'upload',reason,details={'file_id':id,'sha256':sha}))
def list_cases(c,u,q):
    if set(q)-{'org','after','limit'}:raise ValueError('Фильтр')
    if u['role']=='kau':return {'items':[],'total':0,'next_after':None,'local_only':True}
    org=tasks6.param(q,'org');after=tasks6.param(q,'after','0');limit=tasks6.param(q,'limit','50')
    if not re.fullmatch(r'[0-9]{1,18}',after) or not re.fullmatch(r'[0-9]{1,3}',limit) or not 1<=int(limit)<=100:raise ValueError('Страница')
    clauses=[];params=[]
    if org:clauses.append('s.org_id=?');params.append(tasks6.qid(org))
    if u['role']=='member':
        ids=[id for id,(read,write) in policy.permission_map(c,u['login']).items() if 'selfcontrol' in read]
        if not ids:return {'items':[],'total':0,'next_after':None,'local_only':True}
        clauses.append('s.org_id IN (SELECT value FROM json_each(?))');params.append(j(ids))
    elif u['role']=='apu':
        scope=access.ReadScope(c,u);ids=[id for id in scope.org_ids if scope.covers_key(1,id,id)]
        if not ids:return {'items':[],'total':0,'next_after':None,'local_only':True}
        clauses.extend(["s.org_id IN (SELECT value FROM json_each(?))","s.state!='draft'"]);params.append(j(ids))
    where=' AND '.join(clauses) if clauses else '1'
    total=c.execute('SELECT COUNT(*) FROM selfcontrol_cases7 s WHERE '+where,params).fetchone()[0]
    rows=c.execute('SELECT id,org_id,period_start,period_end,deadline,template_version,state,version,public_version FROM selfcontrol_cases7 s WHERE '+where+' AND s.id>? ORDER BY s.id LIMIT ?',(*params,int(after),int(limit)+1)).fetchall()
    return {'items':[basic(c,u,r) for r in rows[:int(limit)]],'total':total,'next_after':rows[int(limit)-1]['id'] if len(rows)>int(limit) else None,'local_only':True}
def route(path):
    if path==BASE:return ()
    for k in ('templates','referrals','notices'):
        if path==BASE+'/'+k:return (k,)
    m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})(?:/(action|files|candidates)(?:/([1-9][0-9]{0,17}))?)?',path)
    if m:
        id,a,n=m.groups();return int(id),a,int(n) if n else None
    m=re.fullmatch(re.escape(BASE)+r'/notices/([1-9][0-9]{0,17})/read',path)
    if m:return 'read',int(m[1])
    return None
def get(c,u,path,q):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    if not enabled():return 403,{'error':'Режим недоступен'}
    c.execute('SAVEPOINT selfcontrol7_read')
    try:
        u=actor(c,u)
        if rt==():return 200,list_cases(c,u,q)
        if q:raise ValueError('Некорректный запрос')
        if rt==('templates',):return 200,templates()
        if rt==('notices',):return 200,notices(c,u)
        if rt==('referrals',):
            result=[]
            for f in c.execute('SELECT * FROM selfcontrol_referrals7 WHERE specialist_login=? AND specialist_role=? ORDER BY id',(u['login'],u['role'])):
                if specialist_read(c,u,raw(c,f['case_id']),f):result.append(referral_row(c,f,u))
            return 200,{'items':result,'local_only':True}
        if len(rt)!=3:fail(404,'Не найдено')
        id,a,n=rt;r=raw(c,id)
        if a=='files' and n and r:
            ref=None
            if not full_read(c,u,r):
                ref=referred_files(c,u,r).get(n)
                if not ref:fail(404,'Доказательство недоступно')
            elif u['role']=='apu':
                subs=submission_rows(c,r)
                if not subs or not any(x['id']==n for s in subs for x in s['files']):fail(404,'Доказательство недоступно')
            f=file_row(c,r,n)
            if ref and ref!=file_meta(f):fail(409,'Нарушена целостность доказательства')
            return 200,f['content'],f['mime'],f['name']
        if not full_read(c,u,r):fail(404,'Чек-лист недоступен')
        if a=='candidates' and n is None:return 200,candidates(c,u,r)
        if a is not None:fail(404,'Не найдено')
        return 200,detail(c,u,r)
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}
    finally:c.execute('RELEASE selfcontrol7_read')
def post(c,u,path,d):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    if not enabled():return 403,{'error':'Режим недоступен'}
    c.execute('SAVEPOINT selfcontrol7_write')
    try:
        u=actor(c,u)
        if rt==():result=create(c,u,d)
        elif len(rt)==2 and rt[0]=='read':
            doc.exact(d,set());id=rt[1]
            if not any(n['id']==id for n in notices(c,u)['items']):fail(404,'Уведомление недоступно')
            c.execute('UPDATE selfcontrol_notices7 SET read_at=COALESCE(read_at,?) WHERE id=?',(now(),id));result=(200,notices(c,u))
        elif len(rt)==3 and rt[1] in {'action','files'} and rt[2] is None:
            r=row(c,u,rt[0]);result=(200,(act if rt[1]=='action' else upload)(c,u,r,d))
        else:fail(404,'Не найдено')
        c.execute('RELEASE selfcontrol7_write');return result
    except Exception as e:
        c.execute('ROLLBACK TO selfcontrol7_write');c.execute('RELEASE selfcontrol7_write')
        if isinstance(e,Reject):return e.status,{'error':e.message}
        if isinstance(e,sqlite3.OperationalError) and ('locked' in str(e).lower() or 'busy' in str(e).lower()):return 409,{'error':'Данные изменились. Повторите запрос'}
        if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,UnicodeError,binascii.Error,sqlite3.IntegrityError)):return 400,{'error':'Некорректный запрос'}
        raise
