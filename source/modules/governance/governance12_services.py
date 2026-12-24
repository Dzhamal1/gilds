"""Part12 auxiliary services, explicitly synthetic and locally documented.
No financial commitment, external contact, sanction, or Council decision.
The named appointment and active native role are both checked on every request.
"""
import base64,contextlib,datetime as dt,hashlib,json,re,secrets,sqlite3
BASE='/api/governance12/services'
ROLE_LABELS={'aho_worker':'АХО — специалист','aho_supervisor':'АХО — руководитель','guild_agent':'Агент Гильдии','agent_supervisor':'Руководитель агентов','committee_expert':'Комитет — эксперт','committee_chair':'Комитет — председатель'}
WORKER={'aho':'aho_worker','agent':'guild_agent','committee':'committee_expert'}
MANAGER={'aho':'aho_supervisor','agent':'agent_supervisor','committee':'committee_chair'}
TYPE={'aho':{'repair','procurement','service','asset'},'agent':{'contact','followup','report'},'committee':{'recommendation','review'}}
COMMITTEES={'technical','development','public_procurement'}
STATES={'new','assigned','reported','returned','closed'}
MAX_FILE=2*1024*1024

class Reject(Exception):
 def __init__(self,status,message):self.status=status;self.message=message;super().__init__(message)
def fail(status,message):raise Reject(status,message)
def now():return dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
def today():return now()[:10]
def j(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def stamp(x):
 if not isinstance(x,str):raise ValueError('Дата назначения')
 d=dt.datetime.fromisoformat(x)
 if not d.tzinfo:raise ValueError('Часовой пояс обязателен')
 return d.astimezone(dt.timezone.utc).isoformat(timespec='microseconds')
def date(x):
 if not isinstance(x,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',x):raise ValueError('Дата')
 return dt.date.fromisoformat(x).isoformat()
def txt(x,maximum=4000):
 if not isinstance(x,str) or not x.strip() or len(x.strip())>maximum or '\x00' in x:raise ValueError('Текст или размер поля')
 return x.strip()
def ident(x):
 if type(x) is not int or not 1<=x<=2**63-1:raise ValueError('Идентификатор')
 return x
def exact(d,required,optional=()):
 if not isinstance(d,dict) or not required<=d.keys() or d.keys()-required-set(optional):raise ValueError('Некорректные поля')
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
@contextlib.contextmanager
def atomic(c):
 c.execute('SAVEPOINT gov12_service')
 try:
  yield
  c.execute('RELEASE gov12_service')
 except:
  c.execute('ROLLBACK TO gov12_service');c.execute('RELEASE gov12_service');raise

def init():
 import app
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS gov12_service_people(login TEXT PRIMARY KEY REFERENCES accounts(login),person_key TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS gov12_service_mandates(
 id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,kind TEXT NOT NULL,scope_key TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,issuer TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,revoked_at TEXT,revoked_by TEXT,revoke_reason TEXT);
 CREATE INDEX IF NOT EXISTS gov12_service_mandate_scope ON gov12_service_mandates(login,role,kind,scope_key,start,end,revoked_at);
 CREATE TABLE IF NOT EXISTS gov12_service_requests(
 id INTEGER PRIMARY KEY,kind TEXT NOT NULL,request_type TEXT NOT NULL,scope_key TEXT NOT NULL,org_id INTEGER REFERENCES entries(id),committee TEXT,title TEXT NOT NULL,description TEXT NOT NULL,
 state TEXT NOT NULL,version INTEGER NOT NULL,creator TEXT NOT NULL,creator_role TEXT NOT NULL,created_at TEXT NOT NULL,executor TEXT,due TEXT,assignment_version INTEGER,creator_mandate INTEGER REFERENCES gov12_service_mandates(id),assignment_mandate INTEGER REFERENCES gov12_service_mandates(id),
 result TEXT,evidence_id INTEGER,reporter TEXT,reporter_person TEXT,reported_at TEXT,closed_by TEXT,closed_at TEXT,outcome TEXT,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS gov12_service_requests_scope ON gov12_service_requests(kind,scope_key,id);
 CREATE INDEX IF NOT EXISTS gov12_service_requests_owner ON gov12_service_requests(executor,state,due);
 CREATE INDEX IF NOT EXISTS gov12_service_requests_closed ON gov12_service_requests(closed_at);
 CREATE TABLE IF NOT EXISTS gov12_service_events(
 id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES gov12_service_requests(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(request_id,version));
 CREATE INDEX IF NOT EXISTS gov12_service_event_scope ON gov12_service_events(request_id,action,stamp);
 CREATE TABLE IF NOT EXISTS gov12_service_files(
 id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES gov12_service_requests(id),version INTEGER NOT NULL,name TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS gov12_service_file_scope ON gov12_service_files(request_id,id);
 """)
 # A draft older than this binding is deliberately not restored to an agent.
 cols={r['name'] for r in c.execute('PRAGMA table_info(gov12_service_requests)')}
 for col in ('creator_mandate','assignment_mandate'):
  if col not in cols:c.execute('ALTER TABLE gov12_service_requests ADD COLUMN '+col+' INTEGER REFERENCES gov12_service_mandates(id)')
 for t in ('gov12_service_events','gov12_service_files'):
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_immutable_update BEFORE UPDATE ON {t} BEGIN SELECT RAISE(ABORT,'unchangeable evidence'); END")
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_immutable_delete BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT,'unchangeable evidence'); END")

def native(c,u):
 if not isinstance(u,dict) or not isinstance(u.get('login'),str):return False
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(u['login'],)).fetchone()
 if not (a and a['active'] and a['role']==u.get('role')):return False
 # The local observer mandate supplements, never restores, global authority.
 if u['role']=='president':
  if not table(c,'access_appointments'):return False
  import access
  return any(x['scope_kind']=='global' and x['scope_id'] is None for x in access.appointment_rows(c,u['login'],'president'))
 return True
def org(c,id):
 ident(id);return c.execute('SELECT id,title FROM entries WHERE id=? AND registry=1',(id,)).fetchone()
def person(c,u):
 r=c.execute('SELECT person_key FROM gov12_service_people WHERE login=?',(u['login'],)).fetchone()
 if not r:fail(403,'Не подтверждена учебная личность')
 return r[0]
def scope_valid(c,role,kind,scope):
 if kind not in TYPE:raise ValueError('Вид службы')
 if role=='president':
  if scope!='all':raise ValueError('Область наблюдения')
 elif role=='director':
  if kind!='agent' or scope!='issuer':raise ValueError('Область ГД')
 elif role not in {WORKER[kind],MANAGER[kind]}:fail(403,'Роль не соответствует службе')
 elif kind=='agent':
  if not org(c,scope):fail(404,'Организация недоступна')
 elif kind=='committee':
  if scope not in COMMITTEES:raise ValueError('Комитет')
 elif scope!='aho':raise ValueError('Область АХО')
 return str(scope)
def seed_mandate(c,login,role,kind,scope_id,*,start,end,basis,issuer='Учебный приказ/назначение уполномоченного органа',reason='Учебная компетенция',person_key=None):
 """Trusted fixture or a strictly authorized director recording an agent order."""
 u={'login':login,'role':role}
 if not native(c,u):fail(403,'Учётная запись или роль недоступна')
 scope=scope_valid(c,role,kind,scope_id);start,end=stamp(start),stamp(end)
 if start>=end:raise ValueError('Период назначения')
 key=txt(person_key or login,200);r=c.execute('SELECT person_key FROM gov12_service_people WHERE login=?',(login,)).fetchone()
 if r and r[0]!=key:fail(409,'Учебная личность уже определена')
 if c.execute('SELECT 1 FROM gov12_service_mandates WHERE login=? AND role=? AND kind=? AND scope_key=? AND revoked_at IS NULL AND start<? AND end>?',(login,role,kind,scope,end,start)).fetchone():fail(409,'Пересекающееся назначение')
 c.execute('INSERT OR IGNORE INTO gov12_service_people VALUES(?,?)',(login,key))
 return c.execute('INSERT INTO gov12_service_mandates(login,role,kind,scope_key,start,end,basis,issuer,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(login,role,kind,scope,start,end,txt(basis),txt(issuer,300),txt(reason),now())).lastrowid

def mandates(c,u):
 if not table(c,'gov12_service_mandates') or not native(c,u):return []
 t=now();return [dict(x) for x in c.execute('SELECT * FROM gov12_service_mandates WHERE login=? AND role=? AND revoked_at IS NULL AND start<=? AND end>? ORDER BY id',(u['login'],u['role'],t,t))]
def extra_roles(c,login):
 if not table(c,'gov12_service_mandates'):return []
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(login,)).fetchone()
 if not a or not a['active'] or a['role'] not in set(ROLE_LABELS)|{'director'}:return []
 return [a['role']] if mandates(c,{'login':login,'role':a['role']}) else []
def narrow(c,u):
 return bool(u.get('role') in ROLE_LABELS or u.get('role')=='director' and table(c,'gov12_service_mandates') and c.execute("SELECT 1 FROM gov12_service_mandates WHERE login=? AND role='director' AND scope_key='issuer'",(u.get('login'),)).fetchone())
def has(c,u,kind,scope,rows=None):
 return any(m['kind']==kind and (m['scope_key']==scope or u['role']=='president' and m['scope_key']=='all') for m in (mandates(c,u) if rows is None else rows))
def ensure(c,u):
 ms=mandates(c,u)
 if not ms:fail(403,'Нет действующего учебного назначения службы')
 return ms
def live_mandate_id(c,u,kind,scope,rows=None):
 return next((m['id'] for m in (mandates(c,u) if rows is None else rows) if m['kind']==kind and m['scope_key']==scope),None)
def manager(u,kind):return u['role']==MANAGER[kind]
def worker(u,kind):return u['role']==WORKER[kind]
def allowed(c,u,r,ms=None):
 ms=mandates(c,u) if ms is None else ms
 if not has(c,u,r['kind'],r['scope_key'],ms):return False
 if manager(u,r['kind']) or u['role']=='president':return True
 if not worker(u,r['kind']):return False
 mid=live_mandate_id(c,u,r['kind'],r['scope_key'],ms) if r['kind']=='agent' else None
 return bool(r['executor']==u['login'] and (r['kind']!='agent' or r['assignment_mandate']==mid) or r['state']=='new' and r['creator']==u['login'] and (r['kind']!='agent' or r['creator_mandate']==mid))
def read_row(c,u,id):
 ensure(c,u);r=c.execute('SELECT * FROM gov12_service_requests WHERE id=?',(ident(id),)).fetchone()
 if not r or not allowed(c,u,r):fail(404,'Запись недоступна')
 return dict(r)
def capabilities(c,u,r):
 kind=r['kind'];mgr=manager(u,kind);own=worker(u,kind) and r['executor']==u['login'];state=r['state']
 different=bool(r['reporter_person'] and (mgr and r['reporter_person']!=person(c,u)))
 return {'assign':mgr and state in {'new','assigned','returned'},'report':own and state in {'assigned','returned'},'return':mgr and state=='reported' and different,'close':mgr and state=='reported' and different,'upload':(own and state in {'assigned','returned'}) or (state=='new' and (mgr or r['creator']==u['login']) and u['role']!='president')}
def public_row(r):
 return {k:v for k,v in dict(r).items() if k not in {'scope_key','assignment_version','reporter_person','creator_mandate','assignment_mandate'}}|{'local_only':True}
def detail(c,u,id):
 r=read_row(c,u,id);out=public_row(r)
 out['capabilities']=capabilities(c,u,r)
 out['files']=[dict(x) for x in c.execute('SELECT id,name,size,sha256,actor,stamp FROM gov12_service_files WHERE request_id=? ORDER BY id',(id,))]
 out['history']=[dict(x)|{'details':json.loads(x['details'])} for x in c.execute('SELECT version,action,actor,role,stamp,reason,details FROM gov12_service_events WHERE request_id=? ORDER BY version',(id,))]
 return out
def event(c,u,id,version,action,reason,details):
 c.execute('INSERT INTO gov12_service_events(request_id,version,action,actor,role,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?)',(id,version,action,u['login'],u['role'],now(),reason,j(details)))
def create(c,u,d):
 exact(d,{'kind','request_type','title','description','reason'},{'org_id','committee'})
 kind=d['kind'];rtype=d['request_type']
 if kind not in TYPE or rtype not in TYPE[kind]:raise ValueError('Тип заявки')
 oid=d.get('org_id');comm=d.get('committee')
 if kind=='agent':
  if comm is not None or not org(c,oid):fail(404,'Организация недоступна')
  scope=str(oid)
 elif kind=='committee':
  if oid is not None or comm not in COMMITTEES:raise ValueError('Комитет')
  scope=comm
 else:
  if oid is not None or comm is not None:raise ValueError('Область АХО')
  scope='aho'
 if not (worker(u,kind) or manager(u,kind)) or not has(c,u,kind,scope):fail(403,'Создание в этой области недоступно')
 t=now();mid=live_mandate_id(c,u,kind,scope) if kind=='agent' and worker(u,kind) else None
 id=c.execute("INSERT INTO gov12_service_requests(kind,request_type,scope_key,org_id,committee,title,description,state,version,creator,creator_role,created_at,updated_at,creator_mandate) VALUES(?,?,?,?,?,?,?,'new',1,?,?,?,?,?)",(kind,rtype,scope,oid,comm,txt(d['title'],200),txt(d['description']),u['login'],u['role'],t,t,mid)).lastrowid
 event(c,u,id,1,'create',txt(d['reason']),{'kind':kind,'type':rtype});return detail(c,u,id)
def update(c,u,r,action,reason,fields=None,details=None):
 version=r['version']+1;fields=(fields or {})|{'version':version,'updated_at':now()}
 if c.execute('UPDATE gov12_service_requests SET '+','.join(k+'=?' for k in fields)+' WHERE id=? AND version=?',(*fields.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 event(c,u,r['id'],version,action,reason,details or {})
 return detail(c,u,r['id'])
def checked_version(r,d):
 if type(d.get('version')) is not int or d['version']!=r['version']:fail(409,'Версия изменилась; обновите запись')
def candidates(c,u,id):
 r=read_row(c,u,id)
 if not manager(u,r['kind']):fail(403,'Назначение недоступно')
 t=now();return {'items':[dict(x) for x in c.execute("SELECT DISTINCT a.login,COALESCE(p.name,a.login) name FROM gov12_service_mandates m JOIN accounts a ON a.login=m.login AND a.role=m.role AND a.active=1 JOIN gov12_service_people ip ON ip.login=a.login LEFT JOIN access_people p ON p.login=a.login WHERE m.role=? AND m.kind=? AND m.scope_key=? AND m.revoked_at IS NULL AND m.start<=? AND m.end>? AND ip.person_key<>? ORDER BY a.login",(WORKER[r['kind']],r['kind'],r['scope_key'],t,t,person(c,u)))]}
def attachment_mime(name,raw):
 import documents6
 if not isinstance(name,str) or name!=name.strip() or any(ord(ch)<32 or 127<=ord(ch)<=159 for ch in name) or re.match(r'(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)',name):raise ValueError('Небезопасное имя файла')
 mime='text/plain' if name.lower().endswith('.txt') else 'application/pdf' if name.lower().endswith('.pdf') else None
 if mime is None:raise ValueError('Разрешены только TXT и PDF')
 documents6.verify_file(name,mime,raw)
 return mime
def verify_file(c,r,id,reporter=None):
 f=c.execute('SELECT * FROM gov12_service_files WHERE id=? AND request_id=?',(ident(id),r['id'])).fetchone()
 if not f or f['size']!=len(f['content']) or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нет актуального доказательства')
 attachment_mime(f['name'],f['content'])
 if reporter is not None and (f['actor']!=reporter or not r['assignment_version'] or f['version']<=r['assignment_version']):fail(409,'Нужно новое доказательство исполнителя после назначения/возврата')
 return f
def action(c,u,id,d):
 if not isinstance(d,dict) or d.get('action') not in {'assign','report','return','close'}:raise ValueError('Недопустимое действие')
 a=d['action'];required={'version','action','reason'}|({'executor','due'} if a=='assign' else {'result','evidence_id'} if a=='report' else set())
 exact(d,required);r=read_row(c,u,id);checked_version(r,d)
 if not capabilities(c,u,r)[a]:fail(403,'Действие недоступно в текущей роли или состоянии')
 reason=txt(d['reason'])
 if a=='assign':
  target=txt(d['executor'],200);due=date(d['due'])
  if due<today():fail(409,'Новый срок не может быть в прошлом')
  if target not in {x['login'] for x in candidates(c,u,id)['items']}:fail(403,'Исполнитель вне действующей независимой области')
  if r['executor'] and target!=r['executor'] and c.execute('SELECT 1 FROM gov12_service_files WHERE request_id=? AND version>?',(id,r['assignment_version'] or 0)).fetchone():fail(409,'После получения доказательства требуется отдельная новая заявка, а не передача чужого отчёта')
  if r['executor'] and target!=r['executor'] and r['reporter']:fail(409,'Нельзя передавать чужой отчёт; создайте отдельную заявку')
  mid=live_mandate_id(c,{'login':target,'role':WORKER[r['kind']]},r['kind'],r['scope_key']) if r['kind']=='agent' else None
  if r['kind']=='agent' and not mid:fail(403,'Нет действующего точного агентского назначения')
  changes={'state':'assigned','executor':target,'due':due,'assignment_version':r['version']+1,'assignment_mandate':mid,'result':None,'evidence_id':None,'reporter':None,'reporter_person':None,'reported_at':None}
  details={'executor':target,'due':due}
 elif a=='report':
  f=verify_file(c,r,d['evidence_id'],u['login'])
  changes={'state':'reported','result':txt(d['result']),'evidence_id':f['id'],'reporter':u['login'],'reporter_person':person(c,u),'reported_at':now()}
  details={'result':changes['result'],'evidence_id':f['id'],'sha256':f['sha256']}
 elif a=='return':
  changes={'state':'returned','assignment_version':r['version']+1};details={'previous_result':r['result'],'previous_evidence_id':r['evidence_id']}
 else:
  verify_file(c,r,r['evidence_id'],r['reporter'])
  changes={'state':'closed','closed_by':u['login'],'closed_at':now(),'outcome':'recommendation_ready' if r['kind']=='committee' else 'report_confirmed'}
  details={'outcome':changes['outcome'],'evidence_id':r['evidence_id'],'transmitted':False}
 return update(c,u,r,a,reason,changes,details)
def upload(c,u,id,d):
 exact(d,{'version','name','content_b64','reason'})
 r=read_row(c,u,id);checked_version(r,d)
 if not capabilities(c,u,r)['upload']:fail(403,'Прикрепление недоступно')
 name=txt(d['name'],200)
 if name!=d['name']:raise ValueError('Небезопасное имя файла')
 if '/' in name or '\\' in name or name in {'.','..'}:raise ValueError('Имя файла')
 data=d['content_b64']
 if not isinstance(data,str) or len(data)>4*((MAX_FILE+2)//3):raise ValueError('Размер файла')
 raw=base64.b64decode(data,validate=True)
 if not raw or len(raw)>MAX_FILE:raise ValueError('Размер файла')
 attachment_mime(name,raw)
 sha=hashlib.sha256(raw).hexdigest();fid=c.execute('INSERT INTO gov12_service_files(request_id,version,name,size,sha256,content,actor,stamp) VALUES(?,?,?,?,?,?,?,?)',(id,r['version']+1,name,len(raw),sha,raw,u['login'],now())).lastrowid
 return update(c,u,r,'upload',txt(d['reason']),details={'file_id':fid,'sha256':sha})
def download(c,u,id,fid):
 r=read_row(c,u,id);f=verify_file(c,r,fid)
 return {'id':fid,'name':f['name'],'size':f['size'],'sha256':f['sha256'],'content_b64':base64.b64encode(f['content']).decode(),'local_only':True}

def scope_sql(c,u,ms,kind=None):
 scopes=[]
 for m in ms:
  k=m['kind'];key=m['scope_key']
  if kind is not None and kind!=k:continue
  if u['role']=='president':scopes.append([k,'all','manager',None])
  elif manager(u,k):scopes.append([k,key,'manager',None])
  elif worker(u,k):scopes.append([k,key,'worker',m['id'] if k=='agent' else None])
 return """EXISTS (SELECT 1 FROM json_each(?) m WHERE json_extract(m.value,'$[0]')=r.kind AND (json_extract(m.value,'$[1]')='all' OR json_extract(m.value,'$[1]')=r.scope_key) AND (json_extract(m.value,'$[2]')='manager' OR (r.executor=? AND (r.kind<>'agent' OR r.assignment_mandate=json_extract(m.value,'$[3]'))) OR (r.state='new' AND r.creator=? AND (r.kind<>'agent' OR r.creator_mandate=json_extract(m.value,'$[3]')))))""",[j(scopes),u['login'],u['login']]
def qval(q,k,default=None):
 v=q.get(k,default)
 if isinstance(v,list):
  if len(v)!=1:raise ValueError('Повтор фильтра')
  return v[0]
 return v
def qnum(q,k,default,low,high):
 v=qval(q,k,default)
 if not str(v).isdigit() or not low<=int(v)<=high:raise ValueError('Параметр')
 return int(v)
def period(q,field='period'):
 n=qnum(q,field,7,7,90)
 if n not in (7,30,90):raise ValueError('Период')
 return n
def since(n):return (dt.date.fromisoformat(today())-dt.timedelta(days=n-1)).isoformat()
def filter_sql(q):
 kind=qval(q,'kind');state=qval(q,'state');f=qval(q,'filter')
 if kind not in (None,*TYPE) or state not in (None,*STATES) or f not in (None,'all','today','overdue','pending_approval','completed'):raise ValueError('Фильтр')
 cond=[];args=[]
 if state:cond.append('r.state=?');args.append(state)
 if f=='today':cond.append("r.state<>'closed' AND r.due=?");args.append(today())
 if f=='overdue':cond.append("r.state<>'closed' AND r.due<?");args.append(today())
 if f=='pending_approval':cond.append("r.state='reported'")
 if f=='completed':cond.append("r.state='closed' AND substr(r.closed_at,1,10) BETWEEN ? AND ?");args.extend((since(period(q,'days')),today()))
 return kind,cond,args
def listing(c,u,q):
 if set(q)-{'kind','state','after','limit','filter','days','q'}:raise ValueError('Фильтр')
 ms=ensure(c,u);kind,cond,args=filter_sql(q);where,vals=scope_sql(c,u,ms,kind);params=vals+args
 if cond:where+=' AND '+' AND '.join(cond)
 search=qval(q,'q')
 if search:
  term=txt(search,200);where+=' AND instr(lower(r.title),lower(?))>0';params.append(term)
 limit=qnum(q,'limit',25,1,100);after=qnum(q,'after',0,0,2**63-1)
 count=c.execute('SELECT COUNT(*) FROM gov12_service_requests r WHERE '+where,params).fetchone()[0]
 rows=c.execute('SELECT r.* FROM gov12_service_requests r WHERE '+where+' AND r.id>? ORDER BY r.id LIMIT ?',(*params,after,limit+1)).fetchall()
 kinds=sorted({m['kind'] for m in ms if worker(u,m['kind']) or manager(u,m['kind'])})
 return {'items':[public_row(x) for x in rows[:limit]],'total':count,'next_after':rows[limit-1]['id'] if len(rows)>limit else None,'capabilities':{'create':bool(kinds if kind is None else kind in kinds),'create_kinds':kinds},'local_only':True}
def dashboard(c,u,period=7,kind=None):
 ms=ensure(c,u)
 if period not in (7,30,90) or kind not in (None,*TYPE):raise ValueError('Период или служба')
 where,params=scope_sql(c,u,ms,kind);start=since(period);end=today()
 # A single scoped aggregate and one grouped actual history; no fabricated rows.
 sql="""SELECT COUNT(*) n,MIN(substr(r.created_at,1,10)) first,
 SUM(CASE WHEN r.state<>'closed' AND r.due=? THEN 1 ELSE 0 END) today,
 SUM(CASE WHEN r.state<>'closed' AND r.due<? THEN 1 ELSE 0 END) overdue,
 SUM(CASE WHEN r.state='reported' THEN 1 ELSE 0 END) pending_approval,
 SUM(CASE WHEN r.state='closed' AND substr(r.closed_at,1,10) BETWEEN ? AND ? THEN 1 ELSE 0 END) completed FROM gov12_service_requests r WHERE """
 row=dict(c.execute(sql+where,(end,end,start,end,*params)).fetchone())
 values={k:row[k] if row['n'] else None for k in ('today','overdue','pending_approval','completed')}
 closes={x[0]:x[1] for x in c.execute("""SELECT substr(r.closed_at,1,10),COUNT(*) FROM gov12_service_requests r WHERE """+where+" AND r.state='closed' AND substr(r.closed_at,1,10) BETWEEN ? AND ? GROUP BY 1",(*params,start,end))}
 history=[]
 for i in range(period):
  day=(dt.date.fromisoformat(start)+dt.timedelta(days=i)).isoformat()
  history.append({'date':day,'value':closes.get(day,0) if row['first'] and day>=row['first'] else None})
 # manager worker breakdown reuses exact scope predicate, not a global roster.
 workers=[]
 if u['role']=='president' or any(manager(u,m['kind']) for m in ms):
  for x in c.execute("""SELECT r.executor login,COALESCE(p.name,r.executor) name,
 SUM(CASE WHEN r.state<>'closed' AND r.due=? THEN 1 ELSE 0 END) today,
 SUM(CASE WHEN r.state<>'closed' AND r.due<? THEN 1 ELSE 0 END) overdue,
 SUM(CASE WHEN r.state='reported' THEN 1 ELSE 0 END) pending_approval,
 SUM(CASE WHEN r.state='closed' AND substr(r.closed_at,1,10) BETWEEN ? AND ? THEN 1 ELSE 0 END) completed
 FROM gov12_service_requests r LEFT JOIN access_people p ON p.login=r.executor WHERE """+where+' AND r.executor IS NOT NULL GROUP BY r.executor,p.name ORDER BY r.executor',(end,end,start,end,*params)):workers.append(dict(x))
 coverage='unknown' if not row['n'] else 'partial' if row['first']>start else 'observed'
 return {'as_of':end,'period':period,'coverage':coverage,'metrics':values,'history':history,'workers':workers,'kinds':sorted({m['kind'] for m in ms if m['scope_key']!='issuer'}),'basis':'Только фактические локальные заявки и подтверждённые закрытия; период до первого наблюдения неизвестен.','local_only':True}
def organizations(c,u):
 ms=ensure(c,u);ids=sorted({int(m['scope_key']) for m in ms if m['kind']=='agent' and m['scope_key'].isdigit()})
 return {'items':[dict(x) for x in c.execute('SELECT id,title FROM entries WHERE registry=1 AND id IN (SELECT value FROM json_each(?)) ORDER BY id',(j(ids),))]}
def mandate_view(c,u):
 ms=ensure(c,u)
 if u['role']=='director' and has(c,u,'agent','issuer',ms):
  rows=[dict(x) for x in c.execute("SELECT * FROM gov12_service_mandates WHERE kind='agent' AND role='guild_agent' ORDER BY id")]
 else:rows=ms
 for r in rows:r['state']='revoked' if r['revoked_at'] else 'future' if r['start']>now() else 'expired' if r['end']<=now() else 'active'
 return {'items':rows,'can_issue':u['role']=='director' and has(c,u,'agent','issuer',ms),'local_only':True}
def mandate_options(c,u):
 if u['role']!='director' or not has(c,u,'agent','issuer'):fail(403,'Нет отдельной компетенции ГД')
 return {'organizations':[dict(x) for x in c.execute('SELECT id,title FROM entries WHERE registry=1 ORDER BY id')], 'agents':[dict(x) for x in c.execute("SELECT a.login,COALESCE(p.name,a.login) name FROM accounts a LEFT JOIN access_people p ON p.login=a.login WHERE a.active=1 AND a.role='guild_agent' ORDER BY a.login")], 'local_only':True}
def mandate_action(c,u,d,id=None):
 if u['role']!='director' or not has(c,u,'agent','issuer'):fail(403,'Нет отдельной компетенции ГД на учебное назначение')
 if id is not None:
  exact(d,{'reason'});r=c.execute("SELECT * FROM gov12_service_mandates WHERE id=? AND kind='agent' AND role='guild_agent'",(id,)).fetchone()
  if not r:fail(404,'Назначение недоступно')
  if r['revoked_at']:fail(409,'Назначение уже прекращено')
  c.execute('UPDATE gov12_service_mandates SET revoked_at=?,revoked_by=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now(),u['login'],txt(d['reason']),id))
  return {'id':id,'state':'revoked','local_only':True}
 exact(d,{'login','role','org_id','start','end','basis','reason'})
 if d['role']!='guild_agent':fail(403,'Только агентское назначение')
 if stamp(d['end'])<=now():raise ValueError('Назначение уже истекло')
 id=seed_mandate(c,txt(d['login'],200),d['role'],'agent',ident(d['org_id']),start=d['start'],end=d['end'],basis=d['basis'],issuer=u['login'],reason=d['reason'])
 return {'id':id,'state':'active' if stamp(d['start'])<=now() else 'future','local_only':True}
def route(path):
 if not path.startswith(BASE+'/'):return None
 return path[len(BASE)+1:].split('/')
def get(c,u,path,q):
 p=route(path)
 if p is None:return None
 try:
  ensure(c,u)
  if p==['overview']:
   if set(q)-{'period','kind'}:raise ValueError('Фильтр')
   return 200,dashboard(c,u,period(q),qval(q,'kind'))
  if p==['requests']:return 200,listing(c,u,q)
  if p==['organizations']:return 200,organizations(c,u)
  if p==['mandates']:return 200,mandate_view(c,u)
  if p==['mandate-options']:return 200,mandate_options(c,u)
  if p==['candidates']:return 200,candidates(c,u,qnum(q,'request_id',0,1,2**63-1))
  if len(p)==2 and p[0]=='requests' and p[1].isdigit():return 200,detail(c,u,int(p[1]))
  if len(p)==4 and p[0]=='requests' and p[1].isdigit() and p[2]=='files' and p[3].isdigit():return 200,download(c,u,int(p[1]),int(p[3]))
  fail(404,'Раздел недоступен')
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректные данные'}
def post(c,u,path,d):
 p=route(path)
 if p is None:return None
 try:
  ensure(c,u)
  with atomic(c):
   if p==['requests']:return 201,create(c,u,d)
   if p==['mandates']:return 201,mandate_action(c,u,d)
   if len(p)==3 and p[1].isdigit():
    if p[0]=='mandates' and p[2]=='revoke':return 200,mandate_action(c,u,d,int(p[1]))
    if p[0]=='requests' and p[2]=='action':return 200,action(c,u,int(p[1]),d)
    if p[0]=='requests' and p[2]=='files':return 201,upload(c,u,int(p[1]),d)
   fail(404,'Раздел недоступен')
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректные данные'}
 except sqlite3.IntegrityError:return 409,{'error':'Конфликт версии или доказательства'}

def seed(c,credentials):
 """Build only disclosed synthetic services in a new Part12 database.
 The caller owns the exclusive marker check and enclosing transaction.
 """
 import portal
 if c.execute('SELECT 1 FROM gov12_service_mandates LIMIT 1').fetchone():raise RuntimeError('Учебные службы уже созданы')
 labels={x['label']:x for x in credentials};extra=[]
 if not all(x in labels for x in ('Президент','Член А','Член Б')):raise RuntimeError('Учебная основа служб отсутствует')
 t=dt.datetime.now(dt.timezone.utc);start=(t-dt.timedelta(days=30)).isoformat();end=(t+dt.timedelta(days=3650)).isoformat()
 def make(label,role,department):
  login='training-p12-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
  c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?)',(login,label,department,label))
  extra.append({'login':login,'role':role,'label':label,'password':password})
  return {'login':login,'role':role}
 def grant(u,kind,scope,basis='Вымышленная учебная компетенция, не реальная должность'):
  return seed_mandate(c,u['login'],u['role'],kind,scope,start=start,end=end,basis=basis,issuer='Синтетическое документарное основание части 12',reason='Явное назначение в ограниченной учебной области')
 president={'login':labels['Президент']['login'],'role':'president'}
 for kind in TYPE:grant(president,kind,'all','Учебное наблюдение Президента; только чтение')
 aw=make('АХО — специалист','aho_worker','Учебная АХО');am=make('АХО — руководитель','aho_supervisor','Учебная АХО')
 grant(aw,'aho','aho');grant(am,'aho','aho')
 director=make('ГД — агентские назначения','director','Учебный агентский контур');grant(director,'agent','issuer','Отдельное учебное полномочие ГД по документированному назначению агентов')
 manager_user=make('Руководитель агентов','agent_supervisor','Учебный агентский контур')
 ag={}
 for tag in ('А','Б'):
  oid=c.execute('SELECT organization FROM member_accounts WHERE login=?',(labels['Член '+tag]['login'],)).fetchone()[0]
  a=make('Агент Гильдии '+tag,'guild_agent','Учебный агентский контур')
  grant(a,'agent',oid,'Вымышленный приказ ГД о закреплении исключительно этой организации');grant(manager_user,'agent',oid)
  ag[tag]=(a,oid)
 committees={}
 for code,label in (('technical','Технический комитет'),('development','Комитет развития'),('public_procurement','Комитет общественного контроля закупок')):
  w=make(label+' — эксперт','committee_expert',label);m=make(label+' — председатель','committee_chair',label)
  grant(w,'committee',code);grant(m,'committee',code);committees[code]=(w,m)
 reason='Учебная локальная фиксация; не реальная закупка, выплата, контакт или санкция'
 def p(u,path,data,status):
  code,r=post(c,u,BASE+path,data)
  if code!=status:raise RuntimeError('Учебный сценарий службы: '+str(code)+' '+str(r.get('error')))
  return r
 def request(u,kind,rtype,title,**kwargs):return p(u,'/requests',{'kind':kind,'request_type':rtype,'title':title,'description':'Вымышленное учебное задание. Без внешнего исполнения.', 'reason':reason,**kwargs},201)
 def act(u,r,a,**fields):return p(u,'/requests/'+str(r['id'])+'/action',{'version':r['version'],'action':a,'reason':reason,**fields},200)
 def assign(m,r,w,due):return act(m,r,'assign',executor=w['login'],due=due)
 def report(w,r,msg):
  r=p(w,'/requests/'+str(r['id'])+'/files',{'version':r['version'],'name':'учебный-отчёт.txt','content_b64':base64.b64encode(('Вымышленное учебное доказательство: '+msg).encode('utf-8')).decode(),'reason':reason},201)
  return act(w,r,'report',result=msg,evidence_id=r['files'][-1]['id'])
 r=assign(am,request(am,'aho','repair','Учебная проверка рабочего места'),aw,today());act(am,report(aw,r,'Учебный осмотр завершён'), 'close')
 assign(am,request(aw,'aho','service','Учебная хозяйственная заявка на обслуживание'),aw,today())
 # Pre-dated *synthetic workflow events*, disclosed replay; no actual overdue fact.
 from unittest.mock import patch
 import sys
 past=(t-dt.timedelta(days=2)).isoformat(timespec='microseconds')
 with patch.object(sys.modules[__name__],'now',lambda:past):
  assign(am,request(am,'aho','procurement','Учебная просроченная заявка: проект закупки'),aw,(t.date()-dt.timedelta(days=1)).isoformat())
 for tag,(a,oid) in ag.items():
  r=assign(manager_user,request(a,'agent','contact','Учебное обращение по организации '+tag,org_id=oid),a,today())
  if tag=='А':report(a,r,'Учебный отчёт о работе; контакт во внешнюю систему не отправлен')
 for code,(w,m) in committees.items():
  r=assign(m,request(m,'committee','recommendation','Учебный экспертный вопрос: '+code,committee=code),w,today())
  if code=='technical':act(m,report(w,r,'Учебная рекомендация для рассмотрения Советом'), 'close')
  elif code=='development':report(w,r,'Учебный проект рекомендации на проверке')
 return list(credentials)+extra
