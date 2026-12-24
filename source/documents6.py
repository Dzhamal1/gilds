"""Part 6 isolated, versioned synthetic documents and local-only delivery."""
import base64,binascii,datetime,hashlib,io,json,os,re,sqlite3,stat,zipfile,zlib,struct
from pathlib import PurePosixPath
import app,access,organization as org
from organization import Reject,fail,now,j

BASE='/api/documents6';STAFF={'apu','kau'};ROOT={'president','uit'}
TEMPLATES={'appeal':('Обращение','incoming'),'reply':('Учебный ответ','outgoing'),'instruction':('Внутреннее поручение','internal'),'letter':('Учебное письмо','outgoing'),'act':('Учебный проект акта (не акт КК/ДК)','internal'),'protocol':('Учебный проект протокола (не решение Совета)','internal'),'technical':('Учебный технический документ','internal')}
SPECIALIZED={'council_protocol':'Членство / решение Совета','cc_act':'Профиль КК (часть 9)','dk_decision':'Профиль ДК (часть 10)','dk_act':'Профиль ДК (часть 10)','cc_protocol':'Профиль КК (часть 9)','president_order':'Профильный процесс распоряжения Президента','chief_accountant_certificate':'Профильный финансовый процесс / справка главбуха'}
REGULATED={'act','protocol'}
TECH_TITLE='Учебный технический документ';TECH_BODY='Технический контур; деловые сведения не используются.'
STATES={'new','registered','assigned','received','draft','review','returned','reviewed','approved','queued','transmitted','delivered','execution_review','executed','archived'}
KINDS={'incoming','outgoing','internal'}
ACTIONS={'register','resolve','receive','revise','submit','review','approve','return','queue','simulate','execute','confirm_execution','return_execution','archive','amend','hold','release_hold'}
INBOX=ACTIONS-{'amend','hold','release_hold'}
MAX_FILE=512*1024;MAX_BODY=20000
MIME_EXT={'text/plain':'.txt','application/pdf':'.pdf','image/png':'.png','image/jpeg':'.jpg','application/vnd.openxmlformats-officedocument.wordprocessingml.document':'.docx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'.xlsx','application/vnd.openxmlformats-officedocument.presentationml.presentation':'.pptx'}
OFFICE={' .docx'.strip():'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}

def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS documents6(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,template TEXT NOT NULL,service TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,content_version INTEGER NOT NULL,number TEXT UNIQUE,registered_at TEXT,creator TEXT NOT NULL,sender TEXT NOT NULL,recipient TEXT,participants TEXT NOT NULL,links TEXT NOT NULL,deadline TEXT,initial_deadline TEXT,resolution TEXT,review_index INTEGER NOT NULL DEFAULT 0,hold INTEGER NOT NULL DEFAULT 0,case_index TEXT,retain_until TEXT,result TEXT,evidence TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS doc_seq6(year INTEGER PRIMARY KEY,last INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS doc_versions6(doc_id INTEGER NOT NULL REFERENCES documents6(id),version INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL,approved_at TEXT,approved_by TEXT,proof_sha256 TEXT,recipient TEXT,PRIMARY KEY(doc_id,version));
        CREATE TABLE IF NOT EXISTS doc_files6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),content_version INTEGER NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,FOREIGN KEY(doc_id,content_version) REFERENCES doc_versions6(doc_id,version));
        CREATE INDEX IF NOT EXISTS doc_files6_card ON doc_files6(doc_id,id);
        CREATE INDEX IF NOT EXISTS doc_files6_version ON doc_files6(doc_id,content_version,id);
        CREATE INDEX IF NOT EXISTS documents6_state ON documents6(state,id);
        CREATE INDEX IF NOT EXISTS documents6_draft_owner ON documents6(creator,sender,kind,template,service,deadline) WHERE state='new' AND number IS NULL;
        CREATE TABLE IF NOT EXISTS doc_history6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),version INTEGER NOT NULL,content_version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(doc_id,version));
        CREATE TABLE IF NOT EXISTS doc_queues6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),content_version INTEGER NOT NULL,recipient TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,transmitted_at TEXT,delivered_at TEXT,UNIQUE(doc_id,content_version),FOREIGN KEY(doc_id,content_version) REFERENCES doc_versions6(doc_id,version));
        ''')

def enabled():return os.environ.get('GUILD_PART06')=='1' and org.part4()
def actor(c,u):return access.actor(c,u)
def text(v,key,limit=500,required=True):return org.clean_text(v,key,limit,required)
def date(v,required=True):
    if v in (None,'') and not required:return None
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Некорректная дата')
    return datetime.date.fromisoformat(v).isoformat()
def ident(v):
    if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Некорректный ID')
    return v
def exact(d,required,optional=()):
    if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')
def same(a,b):return bool(a and b and a['login']==b['login'] and a['role']==b['role'])
def person(a,b):return bool(a and b and a['login']==b['login'])
def identity(v):
    exact(v,{'login','role'});role=text(v['role'],'роль',40);login=text(v['login'],'логин',48)
    if role not in STAFF|ROOT|{'member'}:raise ValueError('Роль недопустима')
    return {'login':login,'role':role}
def identities(values):
    if not isinstance(values,list) or len(values)>20:raise ValueError('Список участников')
    result=[identity(x) for x in values]
    if len({x['login'] for x in result})!=len(result):raise ValueError('Дубликаты участников')
    return result

def decode_document(r):
    if not r:return None
    d=dict(r)
    for k in ('creator','sender','recipient','participants','links'):d[k]=json.loads(d[k]) if d[k] is not None else None
    d['hold']=bool(d['hold']);return d

def raw(c,id):return decode_document(c.execute('SELECT * FROM documents6 WHERE id=?',(id,)).fetchone())

def doc_revision(c,doc_id):
    r=c.execute('SELECT version FROM documents6 WHERE id=?',(doc_id,)).fetchone();return r['version'] if r else None

def member_document_link(c,u,reg,id,write=False):
    valid,owner=access.resolve_owner(c,reg,id,None)
    return bool(valid and owner is not None and access.membership_policy().member_can(c,u,owner,'documents',write))
def links_valid(c,u,links,scope=None):
    return all(scope.covers_link(x) if scope else member_document_link(c,u,x['registry'],x['entry_id']) if access.part7() and u['role']=='member' else access.covers(c,u,x['registry'],entry_id=x['entry_id']) for x in links)
def member_document_write(c,u,r,scope=None):
    if not access.part7():return True
    if not r['links']:return False
    if scope:
        permissions=scope.active_policy.member_permissions or {};return all((row:=scope.links.get(x['entry_id'])) and row[0]==x['registry'] and 'documents' in permissions.get(row[1],(set(),set()))[1] for x in r['links'])
    return all(member_document_link(c,u,x['registry'],x['entry_id'],True) for x in r['links'])
def in_participants(u,r):
    return any(same(u,x) for x in people(r))
def people(r):
    p=r['participants'];out=[r['creator'],r['sender'],r['recipient']]
    out.extend(p.get(k) for k in ('registrar','executor','approver','controller'));out.extend(p.get('coexecutors',[]));out.extend(p.get('reviewers',[]))
    result=[]
    for a in out:
        if a and not any(same(a,b) for b in result):result.append(a)
    return result

def member_original(u,r):return r['kind']=='incoming' and r['sender']['role']=='member' and same(u,r['sender'])
def approved_for(c,u,r):
    if u['role']!='member':return []
    return [dict(v) for v in c.execute("SELECT * FROM doc_versions6 WHERE doc_id=? AND state='approved' ORDER BY version",(r['id'],)) if v['recipient'] and same(u,json.loads(v['recipient']))]

def technical(r):return bool(r and r['service']=='uit' and r['kind']=='internal' and r['template']=='technical' and not r['links'])
def access_read(c,u,r,scope=None):
    if not r or not (scope.active if scope else access.has_role(c,u)):return False
    role=u['role']
    if technical(r):return role in ROOT
    if role in ROOT:return True
    if not links_valid(c,u,r['links'],scope):return False
    if role=='member':return bool(member_original(u,r) or (scope.member_versions(r) if scope else approved_for(c,u,r))) and bool(r['links'])
    # Linked documents may be registered only by their scoped profile service; once registered,
    # explicit participation plus live coverage is required. Unlinked internal cases stay private.
    if role in STAFF:
        return in_participants(u,r) or r['state']=='new' and r['kind']=='incoming' and role==r['service'] and bool(r['links'])
    return False

def allowed(c,u,doc_id):return bool(enabled() and access_read(c,u,raw(c,doc_id)))
def row(c,u,id):
    r=raw(c,id)
    if not access_read(c,u,r):fail(404,'Документ недоступен')
    return r

def regulated(r):return bool(r and r.get('template') in REGULATED)
def stored_execution_proof(r):
    if not regulated(r) or not r.get('evidence'):return None
    try:
        value=json.loads(r['evidence']);return value if isinstance(value,dict) else None
    except (ValueError,TypeError):return None

def procedure_allowed(c,u,r,procedure):
    import authority_r
    if not u or not access.has_role(c,u):return False
    if r.get('links'):
        return all(authority_r.allowed(c,u,procedure,reg=x['registry'],entry_id=x['entry_id'],service=r['service']) for x in r['links'])
    return authority_r.allowed(c,u,procedure,service=r['service'])

def context(r,metadata_only=False,tech=None):
    return {'id':r['id'],'state':r['state'],'service':r['service'],'kind':r['kind'],'version':r['version'],'deadline':r['deadline'],'links':[] if metadata_only else r['links'],'technical':technical(r) if tech is None else tech,'regulated':regulated(r) if not metadata_only else False}
def task_context(c,u,doc_id,scope=None):
    if not enabled():return None
    r=scope.rows.get(doc_id) if scope else raw(c,doc_id)
    if not access_read(c,u,r,scope):return None
    if u['role']=='uit':
        permit=technical(r) and same(u,r['creator'])
        if technical(r) and not permit and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='business_tasks6'").fetchone():
            import tasks6
            if hasattr(tasks6,'technical_participant'):permit=tasks6.technical_participant(c,u,doc_id)
        return context(r,True,bool(permit))
    return context(r)
def task_candidate(c,u,doc_id,scope=None):
    if not enabled() or not u or not (scope.active if scope else access.has_role(c,u)):return None
    r=scope.rows.get(doc_id) if scope else raw(c,doc_id)
    if not r:return None
    if u['role']=='president':return context(r)
    if technical(r):return context(r,True,True) if u['role']=='uit' else None
    if u['role'] not in STAFF or (not links_valid(c,u,r['links'],scope) if r['links'] else not in_participants(u,r)):return None
    return context(r)

def can_cand(c,r,a,member=False,new_participant=True):
    if not access.has_role(c,a):return False
    if a['role']=='member':return member and bool(r['links']) and links_valid(c,a,r['links'])
    if a['role'] not in STAFF:return False
    if r['links']:return links_valid(c,a,r['links'])
    return in_participants(a,r) or new_participant and a['role']==r['service']

def approved_org_scope(c,a,id):
    return any(x['scope_kind']=='organization' and x['scope_id']==id and x['approve'] for x in access.appointment_rows(c,a['login'],a['role']))
def approve_scope(c,r,a):
    if a['role']!=r['service'] or a['role'] not in STAFF or not can_cand(c,r,a):return False
    if not procedure_allowed(c,a,r,'documents_approve'):return False
    if not r['links']:return True
    for x in r['links']:
        reg,id=x['registry'],x['entry_id']
        if reg in access.APPROVE[a['role']]:
            if not access.covers(c,a,reg,entry_id=id,approve=True):return False
        else:
            if reg==1:owner=id
            else:
                cr=c.execute('SELECT organization FROM co_meta WHERE entry_id=?',(id,)).fetchone();owner=cr['organization'] if cr else None
            if not owner or not approved_org_scope(c,a,owner):return False
    return True

def preparers(r):
    p=r['participants'];return [r['creator'],p.get('executor')]+p.get('coexecutors',[])
def independent(r,a):return not any(person(a,b) for b in preparers(r))
def candidate_list(c,u,r):
    if u['role'] not in STAFF or not can_resolution(u,r) and not in_participants(u,r):return {'items':[],'recipients':[]}
    items=[];recipients=[]
    for a in c.execute('SELECT login FROM accounts WHERE active=1 ORDER BY login'):
        for role in access.roles_for(c,a['login']):
            ident={'login':a['login'],'role':role}
            if can_cand(c,r,ident,member=True):
                recipients.append(ident)
                if role in STAFF:items.append(ident|{'can_approve':approve_scope(c,r,ident) and independent(r,ident),'can_regulated_review':procedure_allowed(c,ident,r,'regulated_execute') and independent(r,ident) if regulated(r) else False})
    return {'items':items,'recipients':recipients}

def can_resolution(u,r):return r['state']=='registered' and same(u,r['participants'].get('registrar'))
def queue_row(c,r,version=None):
    q=c.execute('SELECT * FROM doc_queues6 WHERE doc_id=? AND content_version=?',(r['id'],version if version is not None else r['content_version'])).fetchone()
    if not q:return None
    return {k:q[k] for k in ('state','created_at','transmitted_at','delivered_at')}|{'recipient':json.loads(q['recipient']),'local_only':True}
def can_archive(c,r):
    try:
        import tasks6
        return not tasks6.has_open(c,r['id'])
    except (ImportError,sqlite3.OperationalError):return False

def capabilities(c,u,r,scope=None):
    out={x:False for x in sorted(ACTIONS|{'upload','export'})};role=u['role'];p=r['participants'];s=r['state'];creator=same(u,r['creator']);registrar=same(u,p.get('registrar'));executor=same(u,p.get('executor'));worker=executor or any(same(u,a) for a in p.get('coexecutors',[]));controller=same(u,p.get('controller'));approver=same(u,p.get('approver'));reviewers=p.get('reviewers',[]);reviewer=r['review_index']<len(reviewers) and same(u,reviewers[r['review_index']]);
    if os.environ.get('GUILD_PART12')=='1':
        import governance12_execution as g12
        if g12.is_anchor(c,r['id']):
            out['export']=role!='uit';return out
    if role=='uit':
        if technical(r) and creator and s=='new':out['register']=True
        return out
    out['export']=True
    if role=='president':return out
    if role=='member':out['upload']=member_original(u,r) and s=='new' and member_document_write(c,u,r,scope);return out
    if role not in STAFF:return out
    out['register']=s=='new' and role==r['service'] and (creator or r['kind']=='incoming')
    out['resolve']=can_resolution(u,r)
    out['receive']=s=='assigned' and executor
    out['revise']=s=='new' and creator or s in {'received','returned','draft'} and worker
    out['submit']=s=='draft' and executor
    out['review']=s=='review' and reviewer and independent(r,u)
    out['return']=(s=='review' and reviewer or s=='reviewed' and approver) and independent(r,u)
    out['approve']=s=='reviewed' and approver and independent(r,u) and not any(person(u,x) for x in reviewers) and approve_scope(c,r,u)
    out['queue']=s=='approved' and (executor or registrar) and r['kind']!='internal' and bool(r['recipient']) and can_cand(c,r,r['recipient'],member=True)
    out['simulate']=s in {'queued','transmitted'} and (executor or registrar) and bool(r['recipient']) and can_cand(c,r,r['recipient'],member=True)
    no_send=r['kind']=='internal' or r['kind']=='incoming' and r['recipient'] is None
    out['execute']=executor and (s=='delivered' or s=='approved' and no_send)
    if regulated(r):
        permit=controller and independent(r,u) and procedure_allowed(c,u,r,'regulated_execute')
        out['confirm_execution']=out['return_execution']=bool(s=='execution_review' and permit)
    out['archive']=s=='executed' and (executor or registrar or controller) and can_archive(c,r)
    out['amend']=s in {'approved','delivered','executed'} and worker
    out['hold']=not r['hold'] and (registrar or controller) and s!='new'
    out['release_hold']=r['hold'] and (registrar or controller)
    # Received and returned versions are frozen; revise to a new draft before adding files.
    out['upload']=s=='new' and creator or s=='draft' and worker
    return out

def version_rows(c,r):return [dict(x) for x in c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? ORDER BY version',(r['id'],))]
def member_versions(c,u,r):
    versions=[]
    if member_original(u,r):
        v=c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? AND version=1',(r['id'],)).fetchone()
        if v:versions.append(dict(v))
    versions += [v for v in approved_for(c,u,r) if v['version'] not in {x['version'] for x in versions}]
    return versions

def version_view(v,member=False,index=None):
    result={k:v[k] for k in ('version','title','body','sha256','stamp','state','approved_at','proof_sha256')}
    result['actor']='Участник' if member else json.loads(v['actor'])
    if not member and v['approved_by']:result['approved_by']=json.loads(v['approved_by'])
    if member:
        result['version']=index;result['state']='approved' if v['state']=='approved' else 'original'
    return result

def visible_versions(c,u,r):return member_versions(c,u,r) if u['role']=='member' else version_rows(c,r)
def file_visible(c,u,r,f):
    if u['role']=='uit':return False
    if u['role']!='member':return True
    return f['visibility']=='member' and f['content_version'] in {v['version'] for v in member_versions(c,u,r)}
def member_state(c,u,r,vs,scope=None):
    if r['state']=='archived':return 'archived'
    approved=[v for v in vs if v['state']=='approved']
    if approved:
        q=scope.queues.get((r['id'],approved[-1]['version'])) if scope else queue_row(c,r,approved[-1]['version'])
        return 'delivered' if q and q['state']=='delivered' else 'approved'
    return 'new' if r['state']=='new' and member_original(u,r) else 'registered'

def detail(c,u,r):
    caps=capabilities(c,u,r);role=u['role']
    if role=='uit':
        d={'id':r['id'],'title':f'Документ №{r["id"]}','state':r['state'],'version':r['version'],'deadline':r['deadline'],'capabilities':caps,'links':[],'participants':{},'versions':[],'attachments':[],'history':[],'queue':None}
        if technical(r):d.update(kind='internal',template='technical',service='uit',technical=True,number=r['number'])
        return d
    vs=visible_versions(c,u,r);latest=vs[-1];member=role=='member';ids={v['version']:i+1 for i,v in enumerate(vs)}
    files=[]
    for f in c.execute('SELECT id,name,mime,size,sha256,visibility,content_version,actor,stamp FROM doc_files6 WHERE doc_id=? ORDER BY id',(r['id'],)):
        if file_visible(c,u,r,f):
            item={k:f[k] for k in ('id','name','mime','size','sha256','visibility','content_version')}
            if member:item['content_version']=ids[f['content_version']]
            else:item.update(actor=json.loads(f['actor']),stamp=f['stamp'])
            files.append(item)
    version_list=[version_view(v,member,ids[v['version']]) for v in vs]
    if member:
        approved=[v for v in vs if v['state']=='approved'];q=queue_row(c,r,approved[-1]['version']) if approved else None
        if q:q={k:q[k] for k in ('state','created_at','transmitted_at','delivered_at','local_only')}
        p={};history=[];links=[x for x in r['links'] if access.covers(c,u,x['registry'],entry_id=x['entry_id'])]
        # Never disclose internal revisions, participant names, resolution, internal deadline or hidden transition count.
        return {'id':r['id'],'title':vs[0]['title'],'body':latest['body'],'number':r['number'],'registered_at':r['registered_at'],'kind':r['kind'],'template':r['template'],'service':r['service'],'state':member_state(c,u,r,vs),'version':r['version'] if r['state']=='new' else None,'content_version':len(vs),'deadline':r['initial_deadline'] if member_original(u,r) else None,'links':links,'participants':p,'versions':version_list,'attachments':files,'history':history,'queue':q,'capabilities':caps}
    history=[]
    for h in c.execute('SELECT * FROM doc_history6 WHERE doc_id=? ORDER BY version',(r['id'],)):
        item={k:h[k] for k in ('action','version','content_version','stamp','reason','state')};a=json.loads(h['actor']);item.update(actor=a['login'],role=a['role'],details=json.loads(h['details']));history.append(item)
    p=r['participants']|{'creator':r['creator'],'sender':r['sender'],'recipient':r['recipient']}
    return {'id':r['id'],'number':r['number'],'registered_at':r['registered_at'],'title':latest['title'],'body':latest['body'],'kind':r['kind'],'template':r['template'],'service':r['service'],'state':r['state'],'version':r['version'],'content_version':r['content_version'],'deadline':r['deadline'],'links':r['links'],'participants':p,'resolution':r['resolution'],'review_index':r['review_index'],'hold':r['hold'],'case_index':r['case_index'],'retain_until':r['retain_until'],'result':r['result'],'evidence':None if regulated(r) else r['evidence'],'versions':version_list,'attachments':files,'history':history,'queue':queue_row(c,r),'capabilities':caps,'regulated':regulated(r),'nonlegal':True,'execution_proof':stored_execution_proof(r),'proof_options':proof_options(c,u,r) if regulated(r) else []}

def visible(c,u,doc_id):
    r=raw(c,doc_id)
    return detail(c,u,r) if enabled() and access_read(c,u,r) else None

def log(c,u,r,action,reason,details=None):
    c.execute('INSERT INTO doc_history6(doc_id,version,content_version,action,actor,stamp,reason,state,details) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],r['version'],r['content_version'],action,j(u),now(),reason,r['state'],j(details or {})))
    access.audit(c,u,'document6_'+action,r['id'],'ok','Учебный документ')
def emit(c,r,event):
    # The standalone document schema may be initialized before tasks; final suite initializes both.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notifications6'").fetchone():return
    import tasks6
    tasks6.emit_doc(c,r['id'],event,people(r))
def bump(c,u,r,action,reason,event,fields=None,details=None):
    fields=fields or {};allowed_fields={'state','content_version','number','registered_at','participants','recipient','deadline','resolution','review_index','hold','case_index','retain_until','result','evidence'}
    if set(fields)-allowed_fields:raise ValueError('Неверные поля версии')
    values={k:j(v) if k in {'participants','recipient'} and v is not None else v for k,v in fields.items()};values['updated_at']=now();columns=', '.join(f'{k}=?' for k in values)
    if c.execute(f'UPDATE documents6 SET {columns},version=version+1 WHERE id=? AND version=?',(*values.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия устарела')
    q=raw(c,r['id']);log(c,u,q,action,reason,details)
    if event:emit(c,q,event)
    return q

def add_version(c,r,u,title,body,state='draft'):
    ver=r['content_version']+1;digest=hashlib.sha256(j({'title':title,'body':body}).encode()).hexdigest()
    c.execute('INSERT INTO doc_versions6(doc_id,version,title,body,sha256,actor,stamp,state) VALUES(?,?,?,?,?,?,?,?)',(r['id'],ver,title,body,digest,j(u),now(),state));return ver

def duplicate_draft(c,u,kind,template,service,title,body,deadline,links,sender,recipient):
    """Reject only the actor's still-unregistered, exact visible duplicate."""
    identity_key=j(u);digest=hashlib.sha256(j({'title':title,'body':body}).encode()).hexdigest()
    sql="""SELECT d.* FROM documents6 d JOIN doc_versions6 v ON v.doc_id=d.id AND v.version=d.content_version
      WHERE d.state='new' AND d.number IS NULL AND d.creator=? AND d.sender=? AND d.kind=? AND d.template=?
      AND d.service=? AND d.deadline IS ? AND d.recipient IS ? AND v.sha256=? AND v.title=? AND v.body=?"""
    params=(identity_key,j(sender),kind,template,service,deadline,j(recipient) if recipient else None,digest,title,body)
    wanted={(x['registry'],x['entry_id']) for x in links}
    for row in c.execute(sql,params):
        r=decode_document(row)
        if wanted=={(x['registry'],x['entry_id']) for x in r['links']} and access_read(c,u,r):fail(409,'Идентичный ваш незарегистрированный документ уже существует')

def create(c,u,d):
    if u['role'] not in STAFF|{'member','uit'}:fail(403,'Создание документа не разрешено')
    exact(d,{'kind','template','service','title','body','deadline','links'},{'sender','recipient'});kind=d['kind'];template=d['template'];service=d['service'];role=u['role']
    if isinstance(template,str) and template in SPECIALIZED:fail(403,'Специализированный документ недоступен в общем СЭД. Используйте: '+SPECIALIZED[template])
    if kind not in KINDS or template not in TEMPLATES or TEMPLATES[template][1]!=kind or service not in STAFF|{'uit'}:raise ValueError('Вид или шаблон документа')
    if role=='uit' and (template!='technical' or service!='uit' or kind!='internal' or d.get('links')!=[] or d.get('title')!=TECH_TITLE or d.get('body')!=TECH_BODY or d.get('recipient') is not None):fail(403,'Разрешён только учебный технический шаблон без деловых сведений')
    if role!='uit' and (template=='technical' or service=='uit'):fail(403,'Технический шаблон предназначен УИТ')
    if role=='member' and access.part7() and not access.membership_policy().member_any(c,u,'documents',True):fail(403,'Подача документов не разрешена представителю')
    if role=='member' and (kind!='incoming' or template!='appeal') or role in STAFF and role!=service:fail(403,'Шаблон не входит в компетенцию роли')
    title=text(d['title'],'тема',500);body=text(d['body'],'текст',MAX_BODY);deadline=date(d['deadline'],False)
    links=d['links']
    if not isinstance(links,list) or len(links)>30:raise ValueError('Связи документа')
    out=[]
    for x in links:
        exact(x,{'registry','entry_id'});reg=ident(x['registry']);id=ident(x['entry_id'])
        if reg not in {1,4,5}:raise ValueError('Тип связанной карточки')
        item={'registry':reg,'entry_id':id}
        if item in out:raise ValueError('Дублирующая связь')
        if role=='member' and access.part7():
            if not member_document_link(c,u,reg,id,True) or reg!=1 and not access.covers(c,u,reg,entry_id=id):fail(404,'Связанная карточка недоступна')
        elif not access.covers(c,u,reg,entry_id=id):fail(404,'Связанная карточка недоступна')
        out.append(item)
    if role=='member' and not any(x['registry']==1 for x in out):fail(403,'Обращение должно быть связано со своей организацией')
    if kind!='internal' and not out:raise ValueError('Укажите связанную организацию, договор или объект')
    sender=identity(d['sender']) if d.get('sender') else u
    if not same(sender,u):fail(403,'Подмена отправителя запрещена')
    recipient=identity(d['recipient']) if d.get('recipient') else None
    if role=='member':
        if recipient:fail(403,'Назначение адресата обращения выполняет служба')
        recipient=u # eventual approved answer addressed to original sender
    p={'registrar':None,'executor':None,'coexecutors':[],'reviewers':[],'approver':None,'controller':None}
    prospective={'links':out,'creator':u,'sender':sender,'recipient':recipient,'participants':p,'service':service}
    if recipient and not can_cand(c,prospective,recipient,member=True):fail(404,'Адресат недоступен')
    duplicate_draft(c,u,kind,template,service,title,body,deadline,out,sender,recipient)
    t=now();id=c.execute('INSERT INTO documents6(kind,template,service,state,version,content_version,creator,sender,recipient,participants,links,deadline,initial_deadline,created_at,updated_at) VALUES(?,?,?,\'new\',1,0,?,?,?,?,?,?,?,?,?)',(kind,template,service,j(u),j(sender),j(recipient) if recipient else None,j(p),j(out),deadline,deadline,t,t)).lastrowid
    r=raw(c,id);v=add_version(c,r,u,title,body,'original' if role=='member' else 'draft');c.execute('UPDATE documents6 SET content_version=? WHERE id=?',(v,id));r=raw(c,id);log(c,u,r,'create','Создание учебного документа');return 201,detail(c,u,r)

def register_number(c):
    year=datetime.datetime.now(datetime.timezone.utc).year;c.execute('INSERT OR IGNORE INTO doc_seq6(year,last) VALUES(?,0)',(year,));c.execute('UPDATE doc_seq6 SET last=last+1 WHERE year=?',(year,));n=c.execute('SELECT last FROM doc_seq6 WHERE year=?',(year,)).fetchone()[0];return f'УЧ-{year}-{n:06d}'
def check_version(r,d):
    if type(d.get('version')) is not int:raise ValueError('Укажите версию')
    if d['version']!=r['version']:fail(409,'Версия устарела')
def proof(c,r,content_version=None):
    cv=r['content_version'] if content_version is None else content_version
    v=c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? AND version=?',(r['id'],cv)).fetchone()
    if not v:fail(409,'Версия недоступна')
    original=hashlib.sha256(j({'title':v['title'],'body':v['body']}).encode()).hexdigest()
    if original!=v['sha256']:fail(409,'Нарушена целостность версии')
    files=[]
    for f in c.execute('SELECT * FROM doc_files6 WHERE doc_id=? AND content_version=? ORDER BY id',(r['id'],cv)):
        if hashlib.sha256(f['content']).hexdigest()!=f['sha256'] or len(f['content'])!=f['size']:fail(409,'Нарушена целостность файла')
        files.append({'id':f['id'],'sha256':f['sha256'],'size':f['size'],'name':f['name'],'visibility':f['visibility']})
    recipient=json.loads(v['recipient']) if v['state']=='approved' and v['recipient'] else r['recipient'] if v['state']!='approved' else None
    digest=hashlib.sha256(j({'version':v['version'],'sha256':original,'files':files,'recipient':recipient}).encode()).hexdigest()
    if v['state']=='approved' and v['proof_sha256']!=digest:fail(409,'Нарушена целостность утверждённой версии')
    return digest

def proof_options(c,u,r):
    if not access_read(c,u,r):return []
    cv=r['content_version'];v=c.execute("SELECT 1 FROM doc_versions6 WHERE doc_id=? AND version=? AND state='approved'",(r['id'],cv)).fetchone()
    if not v:return []
    return [{'doc_id':r['id'],'content_version':cv,'file_id':f['id'],'name':f['name'],'sha256':f['sha256']} for f in c.execute('SELECT id,name,sha256,visibility,content_version FROM doc_files6 WHERE doc_id=? AND content_version=? ORDER BY id',(r['id'],cv)) if file_visible(c,u,r,f)]
def regulated_proof(c,u,r,claim):
    exact(claim,{'doc_id','content_version','file_id'},{'name','sha256','proof_sha256'})
    if not r or not access_read(c,u,r) or ident(claim['doc_id'])!=r['id']:fail(404,'Документ доказательства недоступен')
    cv=ident(claim['content_version']);fid=ident(claim['file_id'])
    if cv!=r['content_version']:fail(409,'Версия доказательства устарела')
    v=c.execute("SELECT 1 FROM doc_versions6 WHERE doc_id=? AND version=? AND state='approved'",(r['id'],cv)).fetchone()
    if not v:fail(409,'Нужна утверждённая учебная версия доказательства')
    f=file_row(c,u,r,fid)
    if f['content_version']!=cv:fail(409,'Файл не относится к текущей утверждённой версии')
    result={'doc_id':r['id'],'content_version':cv,'file_id':fid,'name':f['name'],'sha256':f['sha256'],'proof_sha256':proof(c,r,cv)}
    if any(k in claim and claim[k]!=result[k] for k in ('name','sha256','proof_sha256')):fail(409,'Доказательство изменилось')
    return result

def perform(c,u,r,d):
    if not isinstance(d,dict) or not {'action','version','reason'}<=set(d):raise ValueError('Поля действия')
    a=d['action'];reason=text(d['reason'],'основание',2000);check_version(r,d)
    if a not in ACTIONS:raise ValueError('Недопустимое действие')
    caps=capabilities(c,u,r)
    if not caps[a]:
        # Explicit state conflicts must not erase the existing record. Unauthorized actors still fail closed.
        if a=='archive' and r['state']=='executed' and u['role'] in STAFF and any(same(u,r['participants'].get(k)) for k in ('registrar','executor','controller')):fail(409,'Связанное поручение открыто или проверка недоступна')
        if a=='register' and r['number'] and same(u,r['participants'].get('registrar')) or a=='simulate' and r['state']=='delivered' and any(same(u,r['participants'].get(k)) for k in ('registrar','executor')):fail(409,'Действие уже выполнено')
        fail(403,'Действие недоступно')
    common={'action','version','reason'};p=r['participants'];id=r['id'];fields={};details={};event=None
    if a=='register':
        exact(d,common);p['registrar']=u;fields={'state':'registered','number':register_number(c),'registered_at':now(),'participants':p};event='registered'
    elif a=='resolve':
        exact(d,common|{'executor','coexecutors','reviewers','approver','controller','deadline','resolution'},{'recipient'});executor=identity(d['executor']);co=identities(d['coexecutors']);reviewers=identities(d['reviewers']);approver=identity(d['approver']);controller=identity(d['controller']);deadline=date(d['deadline']);resolution=text(d['resolution'],'резолюция',2000)
        if not reviewers:raise ValueError('Нужен согласующий')
        if any(person(executor,x) for x in co):raise ValueError('Повтор исполнителя')
        if any(not can_cand(c,r,x) for x in [executor,*co,*reviewers,approver,controller]):fail(404,'Участник вне области полномочий')
        preparing=[r['creator'],executor,*co]
        if any(person(x,y) for x in [*reviewers,approver] for y in preparing):fail(403,'Автор или исполнитель не согласует и не утверждает собственный документ')
        if any(person(approver,x) for x in reviewers):fail(403,'Утверждающий должен отличаться от согласующих сотрудников')
        if not approve_scope(c,r,approver):fail(403,'У утверждающего нет отдельного полномочия')
        if regulated(r) and (any(person(controller,x) for x in preparing) or not procedure_allowed(c,controller,r,'regulated_execute')):fail(403,'Для учебного регламентируемого исполнения нужен независимый компетентный контролёр')
        rec=identity(d['recipient']) if d.get('recipient') else r['recipient']
        if member_original(r['sender'],r) and not same(rec,r['sender']):fail(403,'Нельзя изменить адресата ответа заявителю')
        if rec and not can_cand(c,r,rec,member=True):fail(404,'Адресат вне области полномочий')
        p.update(executor=executor,coexecutors=co,reviewers=reviewers,approver=approver,controller=controller);fields={'state':'assigned','participants':p,'deadline':deadline,'resolution':resolution,'recipient':rec,'review_index':0};details={'participants':p,'deadline':deadline,'resolution':resolution};event='resolved'
    elif a=='receive':exact(d,common);fields={'state':'received'};event='received'
    elif a in {'revise','amend'}:
        exact(d,common|{'title','body'});title=text(d['title'],'тема',500);body=text(d['body'],'текст',MAX_BODY);v=add_version(c,r,u,title,body)
        fields={'content_version':v,'review_index':0,'state':'new' if r['state']=='new' else 'draft'};event='amended' if a=='amend' else 'revised'
    elif a=='submit':
        exact(d,common);proof(c,r);fields={'state':'review','review_index':0};event='submitted'
    elif a=='review':
        exact(d,common);proof(c,r);idx=r['review_index']+1;fields={'review_index':idx,'state':'reviewed' if idx==len(p['reviewers']) else 'review'};event='reviewed';details={'review_index':idx}
    elif a=='return':exact(d,common);fields={'state':'returned','review_index':0};event='returned'
    elif a=='approve':
        exact(d,common);digest=proof(c,r)
        # Seal current immutable content and inventory; mark approval only once.
        cur=c.execute("UPDATE doc_versions6 SET state='approved',approved_at=?,approved_by=?,proof_sha256=?,recipient=? WHERE doc_id=? AND version=? AND state!='approved'",(now(),j(u),digest,j(r['recipient']) if r['recipient'] else None,id,r['content_version']))
        if cur.rowcount!=1:fail(409,'Версия уже утверждена')
        fields={'state':'approved'};event='approved';details={'proof_sha256':digest,'nonlegal':True}
    elif a=='queue':
        exact(d,common);proof(c,r)
        if not r['recipient'] or not can_cand(c,r,r['recipient'],member=True):fail(403,'Адресат недоступен')
        v=c.execute('SELECT state,recipient FROM doc_versions6 WHERE doc_id=? AND version=?',(id,r['content_version'])).fetchone()
        if not v or v['state']!='approved' or not v['recipient'] or not same(json.loads(v['recipient']),r['recipient']):fail(409,'Адресат не соответствует утверждённой версии')
        c.execute('INSERT INTO doc_queues6(doc_id,content_version,recipient,state,created_at) VALUES(?,?,?,\'created\',?)',(id,r['content_version'],j(r['recipient']),now()));fields={'state':'queued'};event='queued'
    elif a=='simulate':
        exact(d,common|{'step'});step=d['step'];q=queue_row(c,r)
        if not q or not r['recipient'] or not can_cand(c,r,r['recipient'],member=True):fail(403,'Очередь или адресат недоступны')
        if step=='transmit' and q['state']=='created':state='transmitted';column='transmitted_at'
        elif step=='deliver' and q['state']=='transmitted':state='delivered';column='delivered_at'
        else:fail(409,'Неверный или повторный этап имитатора')
        c.execute(f'UPDATE doc_queues6 SET state=?,{column}=? WHERE doc_id=? AND content_version=?',(state,now(),id,r['content_version']));fields={'state':state};event=state;details={'local_only':True}
    elif a=='execute':
        if regulated(r):
            exact(d,common|{'result','proof'});claim=regulated_proof(c,u,r,d['proof']);fields={'state':'execution_review','result':text(d['result'],'результат',5000),'evidence':j(claim)};details={'proof':claim,'nonlegal':True};event='execution_reported'
        else:
            exact(d,common|{'result','evidence'});fields={'state':'executed','result':text(d['result'],'результат',5000),'evidence':text(d['evidence'],'доказательство',5000)};event='executed'
    elif a=='confirm_execution':
        exact(d,common);claim=regulated_proof(c,u,r,stored_execution_proof(r));fields={'state':'executed'};details={'proof':claim,'nonlegal':True};event='executed'
    elif a=='return_execution':
        exact(d,common);fields={'state':'approved','result':None,'evidence':None};event='execution_returned'
    elif a=='archive':
        exact(d,common|{'case_index','retain_until'});fields={'state':'archived','case_index':text(d['case_index'],'номенклатура',200),'retain_until':date(d['retain_until'])};event='archived'
    elif a in {'hold','release_hold'}:
        exact(d,common);fields={'hold':int(a=='hold')};event='hold' if a=='hold' else 'released'
    r=bump(c,u,r,a,reason,event,fields,details);return detail(c,u,r)


def verify_png(b):
    if not b.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Сигнатура PNG')
    pos=8;first=True;ended=False
    while pos+12<=len(b):
        size=struct.unpack('>I',b[pos:pos+4])[0];end=pos+12+size
        if end>len(b):raise ValueError('Повреждён PNG')
        kind=b[pos+4:pos+8];payload=b[pos+8:pos+8+size]
        if zlib.crc32(kind+payload)&0xffffffff!=int.from_bytes(b[pos+8+size:end],'big'):raise ValueError('Нарушена целостность PNG')
        if first and (kind!=b'IHDR' or size!=13):raise ValueError('Заголовок PNG')
        first=False;pos=end
        if kind==b'IEND':ended=size==0 and pos==len(b);break
    if not ended:raise ValueError('Повреждён PNG')
def verify_office(b,ext):
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            rows=z.infolist()
            if not rows or len(rows)>256 or sum(x.file_size for x in rows)>4*1024*1024:raise ValueError('Превышен размер офисного контейнера')
            names=set()
            for x in rows:
                n=x.filename;path=PurePosixPath(n);lower=n.casefold()
                if not n or path.is_absolute() or '..' in path.parts or '\\' in n or ':' in n or n in names or x.flag_bits&1 or x.compress_type not in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED} or stat.S_ISLNK(x.external_attr>>16):raise ValueError('Небезопасный офисный контейнер')
                if 'vbaproject' in lower or 'macros' in lower or lower.endswith(('.exe','.dll','.bat','.cmd','.js','.vbs','.ps1','.xlsm','.docm','.pptm')):raise ValueError('Макроформаты и исполняемые вложения запрещены')
                names.add(n)
            if '[Content_Types].xml' not in names or OFFICE[ext] not in names or z.testzip() is not None:raise ValueError('Повреждён офисный контейнер')
            ct=z.read('[Content_Types].xml').lower()
            wanted={'.docx':b'wordprocessingml.document.main+xml','.xlsx':b'spreadsheetml.sheet.main+xml','.pptx':b'presentationml.presentation.main+xml'}[ext]
            if wanted not in ct or any(x in ct for x in (b'macroenabled',b'vbaproject',b'<!doctype',b'<!entity')):raise ValueError('Неверный офисный формат')
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,OSError) as exc:raise ValueError('Повреждён офисный контейнер') from exc

def verify_file(name,mime,contents):
    if any(ch in name for ch in '/\\:\r\n\x00') or name in ('.','..') or any(ord(ch)<32 for ch in name):raise ValueError('Небезопасное имя файла')
    ext=MIME_EXT.get(mime)
    if not ext or not (name.lower().endswith(ext) or mime=='image/jpeg' and name.lower().endswith('.jpeg')):raise ValueError('Тип файла не соответствует имени')
    if ext=='.txt':
        v=contents.decode('utf-8')
        if any(ord(x)<32 and x not in '\r\n\t' for x in v):raise ValueError('Недопустимый TXT')
    elif ext=='.pdf':
        if not contents.startswith(b'%PDF-') or b'%%EOF' not in contents[-1024:]:raise ValueError('Сигнатура PDF')
    elif ext=='.png':verify_png(contents)
    elif ext=='.jpg':
        if len(contents)<4 or not contents.startswith(b'\xff\xd8\xff') or not contents.endswith(b'\xff\xd9'):raise ValueError('Сигнатура JPEG')
    else:verify_office(contents,ext)

def attach(c,u,r,d):
    exact(d,{'version','name','mime','content_b64','reason'},{'visibility'});check_version(r,d)
    if not capabilities(c,u,r)['upload']:fail(403,'Прикрепление недоступно')
    name=text(d['name'],'имя файла',120);mime=d['mime'];reason=text(d['reason'],'основание',2000);vis=d.get('visibility','member' if u['role']=='member' else 'internal');b=d['content_b64']
    if vis not in {'internal','member'} or u['role']=='member' and vis!='member':fail(403,'Недопустимая область вложения')
    if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
    content=base64.b64decode(b,validate=True)
    if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
    verify_file(name,mime,content);digest=hashlib.sha256(content).hexdigest();id=r['id'];cv=r['content_version']
    if c.execute('SELECT 1 FROM doc_files6 WHERE doc_id=? AND content_version=? AND name=? AND sha256=? AND visibility=?',(id,cv,name,digest,vis)).fetchone():fail(409,'Файл уже прикреплён')
    c.execute('INSERT INTO doc_files6(doc_id,content_version,name,mime,size,sha256,visibility,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(id,cv,name,mime,len(content),digest,vis,content,j(u),now(),reason));r=bump(c,u,r,'attach',reason,None,details={'name':name,'mime':mime,'sha256':digest,'visibility':vis});return detail(c,u,r)

def file_row(c,u,r,id):
    f=c.execute('SELECT * FROM doc_files6 WHERE doc_id=? AND id=?',(r['id'],id)).fetchone()
    if not f or not file_visible(c,u,r,f):fail(404,'Файл недоступен')
    if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность файла')
    proof(c,r,f['content_version'])
    return f

def export(c,u,r):
    if not capabilities(c,u,r)['export']:fail(403,'Экспорт недоступен')
    d=detail(c,u,r);parts={'document.json':j(d).encode('utf-8')}
    for original in visible_versions(c,u,r):proof(c,r,original['version'])
    for v in d['versions']:
        if hashlib.sha256(j({'title':v['title'],'body':v['body']}).encode()).hexdigest()!=v['sha256']:fail(409,'Нарушена целостность версии')
        parts[f'version-{v["version"]}.txt']=(v['title']+'\n\n'+v['body']).encode('utf-8')
    for f in d['attachments']:
        x=file_row(c,u,r,f['id']);parts[f'attachments/file-{x["id"]}-{x["name"]}']=x['content']
    inventory={'local_only':True,'document_id':r['id'],'items':[{'name':name,'size':len(b),'sha256':hashlib.sha256(b).hexdigest()} for name,b in parts.items()]}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,b in parts.items():z.writestr(name,b)
        z.writestr('inventory.json',j(inventory).encode())
    return 200,out.getvalue(),'application/zip',f'doc-{r["id"]}.zip'

def list_item(c,u,r,d):
    keys=('id','number','title','kind','template','service','state','version','deadline','capabilities')
    return {k:d[k] for k in keys if k in d}
def search_hit(c,u,r,d,q):
    if not q:return True
    if u['role']=='uit':return q in d['title'].casefold()
    parts=[d.get('number') or '',d['title']]
    for v in d['versions']:parts.extend((v['title'],v['body']))
    if any(q in str(x).casefold() for x in parts):return True
    for f in d['attachments']:
        if f['mime']=='text/plain':
            x=file_row(c,u,r,f['id'])
            if q in x['content'].decode('utf-8').casefold():return True
    return False

def query_value(q,key):
    vs=q.get(key,[''])
    if not isinstance(vs,list) or len(vs)!=1 or not isinstance(vs[0],str):raise ValueError('Некорректный фильтр')
    return text(vs[0],key,500,False)
def load_document_rows(c,ids):
    """Trusted backend-only raw document rows for a batched permission context."""
    result=[];ids=sorted(set(ids))
    for i in range(0,len(ids),500):
        chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
        result.extend(decode_document(x) for x in c.execute(f'SELECT * FROM documents6 WHERE id IN ({ph})',chunk))
    return result

class DocumentReadScope:
    """One read snapshot with trusted linked-card keys and visible version rows.
    No cross-request cache; direct actions, proof checking and exports stay unchanged.
    """
    def __init__(self,c,u,rows,body=False,versions=True):
        self.u=u;self.active_policy=access.ReadScope(c,u);self.active=bool(self.active_policy.grants)
        self.rows={r['id']:r for r in rows};self.links={};self.versions={};self.queues={}
        ids=sorted({x['entry_id'] for r in rows for x in r['links']})
        if u['role'] not in ROOT:
            for i in range(0,len(ids),500):
                chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
                for x in c.execute(f'SELECT e.id,e.registry,m.organization FROM entries e LEFT JOIN co_meta m ON m.entry_id=e.id WHERE e.id IN ({ph})',chunk):
                    self.links[x['id']]=(x['registry'],x['id'] if x['registry']==1 else x['organization'])
        if not versions or u['role']=='uit':return
        # First exclude scopes without coverage; a member may need approved-version
        # metadata to establish access, but never sees unapproved internal revisions.
        ids=[r['id'] for r in rows if (links_valid(c,u,r['links'],self) if u['role']=='member' else access_read(c,u,r,self))]
        fields='doc_id,version,title,state,recipient'+(',body' if body else '')
        for i in range(0,len(ids),500):
            chunk=ids[i:i+500];ph=','.join('?'*len(chunk));extra=" AND (version=1 OR state='approved')" if u['role']=='member' else ''
            for x in c.execute(f'SELECT {fields} FROM doc_versions6 WHERE doc_id IN ({ph})'+extra+' ORDER BY doc_id,version',chunk):
                self.versions.setdefault(x['doc_id'],[]).append(dict(x))
            if u['role']=='member':
                for q in c.execute(f'SELECT doc_id,content_version,state FROM doc_queues6 WHERE doc_id IN ({ph})',chunk):self.queues[(q['doc_id'],q['content_version'])]=dict(q)
    def covers_link(self,x):
        row=self.links.get(x['entry_id']);reg=x['registry']
        if access.part7() and self.u['role']=='member':return bool(row and row[0]==reg and 'documents' in (self.active_policy.member_permissions or {}).get(row[1],(set(),set()))[0])
        return bool(row and row[0]==reg and self.active_policy.covers_key(reg,x['entry_id'],row[1]))
    def member_versions(self,r):
        original=member_original(self.u,r)
        return [v for v in self.versions.get(r['id'],()) if original and v['version']==1 or v['state']=='approved' and v['recipient'] and same(self.u,json.loads(v['recipient']))]
    def visible_versions(self,r):
        return self.member_versions(r) if self.u['role']=='member' else self.versions.get(r['id'],[])

def list_projection(c,u,r,scope):
    """Only metadata already exposed by detail; payload parity without history."""
    caps=capabilities(c,u,r,scope);role=u['role'];d={'id':r['id'],'state':r['state'],'version':r['version'],'deadline':r['deadline'],'capabilities':caps}
    if role=='uit':
        d['title']=f'Документ №{r["id"]}'
        if technical(r):d.update(kind='internal',template='technical',service='uit',number=r['number'])
        return d
    vs=scope.visible_versions(r)
    if not vs:fail(409,'Версия недоступна')
    d.update({k:r[k] for k in ('number','kind','template','service')})
    if role=='member':
        d.update(title=vs[0]['title'],state=member_state(c,u,r,vs,scope),version=r['version'] if r['state']=='new' else None,deadline=r['initial_deadline'] if member_original(u,r) else None)
    else:d['title']=vs[-1]['title']
    return d

def list_search_hit(c,u,r,d,scope,q):
    if not q:return True
    if u['role']=='uit':return q in d['title'].casefold()
    vs=scope.visible_versions(r)
    # Search only authorized projected fields and versions. Preserve file integrity
    # checks by using file_row for permitted TXT attachments when needed.
    parts=[d.get('number') or '',d['title']]
    for v in vs:parts.extend((v['title'],v['body']))
    if any(q in str(x).casefold() for x in parts):return True
    visible_ids={v['version'] for v in vs}
    for f in c.execute("SELECT id,visibility,content_version FROM doc_files6 WHERE doc_id=? AND mime='text/plain' ORDER BY id",(r['id'],)):
        if u['role']=='member' and (f['visibility']!='member' or f['content_version'] not in visible_ids):continue
        x=file_row(c,u,r,f['id'])
        if q in x['content'].decode('utf-8').casefold():return True
    return False

def list_docs(c,u,query):
    c.execute('SAVEPOINT documents6_list_read')
    try:return _list_docs(c,u,query)
    finally:c.execute('RELEASE documents6_list_read')

def _list_docs(c,u,query):
    if not isinstance(query,dict) or set(query)-{'q','status','direction','filter','service'}:raise ValueError('Некорректный фильтр')
    q=query_value(query,'q').casefold();status=query_value(query,'status');direction=query_value(query,'direction');f=query_value(query,'filter');service=query_value(query,'service')
    if status and status not in STATES or direction and direction not in KINDS or service and service not in STAFF|{'uit'} or f not in STATES|{'','all','action','mine','overdue','due-soon','archive'}:raise ValueError('Некорректный фильтр')
    where=[];params=[];role=u['role']
    if role!='member':
        if status:where.append('state=?');params.append(status)
        if f=='archive' or f in STATES:where.append('state=?');params.append('archived' if f=='archive' else f)
    if role not in {'member','uit'}:
        if direction:where.append('kind=?');params.append(direction)
        if service:where.append('service=?');params.append(service)
    rows=[decode_document(x) for x in c.execute('SELECT * FROM documents6'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY id DESC',params)]
    if f=='mine':rows=[r for r in rows if in_participants(u,r)]
    scope=DocumentReadScope(c,u,rows,body=bool(q));now_date=datetime.datetime.now(datetime.timezone.utc).date();items=[]
    for r in rows:
        if not access_read(c,u,r,scope):continue
        d=list_projection(c,u,r,scope)
        if status and d['state']!=status or direction and d.get('kind')!=direction or service and d.get('service')!=service:continue
        if f=='action' and not any(d['capabilities'].get(k) for k in INBOX):continue
        if f=='archive' and d['state']!='archived' or f in STATES and d['state']!=f:continue
        if f in {'overdue','due-soon'}:
            if d['state'] in {'executed','archived','delivered'} or not d.get('deadline'):continue
            due=datetime.date.fromisoformat(d['deadline'])
            if f=='overdue' and due>=now_date or f=='due-soon' and not now_date<=due<=now_date+datetime.timedelta(days=3):continue
        if list_search_hit(c,u,r,d,scope,q):items.append(d)
    return {'items':items,'total':len(items),'can_create':u['role'] in STAFF|{'member','uit'} and (not access.part7() or role!='member' or access.membership_policy().member_any(c,u,'documents',True))}

def template_items(u):
    if u['role']=='president':return []
    if u['role']=='uit':return [{'id':'technical','code':'technical','title':TECH_TITLE,'kind':'internal','fields':['title','body','deadline'],'services':['uit'],'fixed':{'title':TECH_TITLE,'body':TECH_BODY}}]
    return [{'id':k,'code':k,'title':v[0],'kind':v[1],'fields':['title','body','deadline','links'],'services':sorted(STAFF) if u['role']=='member' else [u['role']],'regulated':k in REGULATED,'nonlegal':True} for k,v in TEMPLATES.items() if k!='technical' and (u['role']!='member' or k=='appeal')]
def route(path):
    if path==BASE:return ()
    if path==BASE+'/templates':return ('templates',)
    m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})(?:/(action|files|export|candidates)(?:/([1-9][0-9]{0,17}))?)?',path)
    if not m:return None
    id,a,n=m.groups();return int(id),a,int(n) if n else None

def get(c,u,path,query):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    try:
        if not enabled():fail(403,'Режим недоступен')
        u=actor(c,u)
        if rt==():return 200,list_docs(c,u,query)
        if rt==('templates',):
            if query:raise ValueError('Некорректный запрос')
            return 200,{'items':template_items(u),'specialized': [{'id':k,'description':v,'section':'membership7' if k=='council_protocol' and access.part7() and u['role']=='apu' else None} for k,v in SPECIALIZED.items()] if u['role'] in STAFF else []}
        if query:raise ValueError('Некорректный запрос')
        id,action,n=rt;r=row(c,u,id)
        if action is None:return 200,detail(c,u,r)
        if action=='candidates' and n is None:return 200,candidate_list(c,u,r)
        if action=='files' and n:
            f=file_row(c,u,r,n);access.audit(c,u,'document6_download',id,'ok','Учебное вложение');return 200,f['content'],f['mime'],f['name']
        if action=='export' and n is None:
            result=export(c,u,r);access.audit(c,u,'document6_export',id,'ok','Учебная опись');return result
        fail(404,'Не найдено')
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}

def post(c,u,path,d):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    if not enabled():return 403,{'error':'Режим недоступен'}
    id=None;c.execute('SAVEPOINT doc6_change')
    try:
        u=actor(c,u)
        if rt==():result=create(c,u,d)
        elif len(rt)!=3:fail(404,'Не найдено')
        else:
            id,a,n=rt;r=row(c,u,id)
            if os.environ.get('GUILD_PART12')=='1':
                import governance12_execution as g12
                if g12.is_anchor(c,id):fail(403,'Основание решения неизменно; используйте реестр исполнения')
            if n or a not in {'action','files'}:fail(404,'Не найдено')
            result=(200,(perform if a=='action' else attach)(c,u,r,d))
        c.execute('RELEASE doc6_change');return result
    except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError,binascii.Error,UnicodeError) as e:
        c.execute('ROLLBACK TO doc6_change');c.execute('RELEASE doc6_change');status=e.status if isinstance(e,Reject) else 400
        if u:access.audit(c,u,'document6_denied',id,str(status),'Операция отклонена')
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректный запрос'}
