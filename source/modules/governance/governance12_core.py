"""Local Part12 calendar and documentary scope. No live voting/signature."""
import base64,contextlib,datetime as dt,hashlib,json,re,sqlite3
import app,access
from organization import Reject,fail,now,j
BASE='/api/governance12'
ORGANS={'council','assembly'}
ROLES={'council_secretary','council','president','deputy_council','assembly_secretary','assembly_commission','member','director','uit'}
FORMATS={'in_person','remote','absentee'}
COUNCIL={'membership_accept','membership_reapply','membership_level_change','membership_payment_extension','membership_exclusion','control_plan','control_plan_next_year','disciplinary_appeal','disciplinary_recommendation','compensation_payout','appoint_director','appoint_committee','council_suspend','council_policy','council_other'}
ASSEMBLY={'assembly_charter','assembly_budget','assembly_funds','assembly_elect_council','assembly_elect_president','assembly_appeal_exclusion','assembly_cancel_council','assembly_other'}
EXCLUSIVE=ASSEMBLY-{'assembly_other'}
EVIDENCE={'notice','pre_materials','materials','protocol','mandate','commission','ballot','signature','recusal','initiative','roster','withdrawal'}
MAX_FILE=2*1024*1024
MAX_SEATS=20000
MAX_ITEMS=100
def extra_roles(c,login):
 if not table(c,'g12_grants'):return set()
 return {r[0] for r in c.execute("SELECT DISTINCT g.role FROM g12_grants g JOIN accounts a ON a.login=g.login AND a.role=g.role AND a.active=1 WHERE g.login=? AND g.role IN ('assembly_secretary','assembly_commission') AND g.start<=? AND g.end>? AND g.revoked_at IS NULL",(login,today(),today()))}
def seed_training(c,credentials):
 import secrets,portal
 init_schema(c)
 if c.execute('SELECT 1 FROM g12_grants LIMIT 1').fetchone():fail(409,'Учебные полномочия уже созданы')
 original=list(credentials);new=[]
 def by_role(role):return next((x for x in original if x['role']==role),None)
 def add(label,role):
  login='training-'+role+'-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
  if table(c,'access_people'):c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?)',(login,label,'Учебное управление',label))
  who={'label':label,'role':role,'login':login,'password':password};new.append(who);return who
 pres=by_role('president');sec=by_role('council_secretary');board=next((x for x in original if x['label']=='Совет — учебное решение'),by_role('council'));plan_members=[x for x in original if x['label'] in {'Совет — проверяющий 1','Совет — проверяющий 2'}]
 if not pres or not sec or not board:fail(409,'Нет основы учебного Совета')
 asec=add('Секретарь Общего собрания','assembly_secretary');commission=add('Комиссии Общего собрания','assembly_commission')
 for who,organs in [(pres,ORGANS),(sec,{'council'}),(board,{'council'}),(asec,{'assembly'}),(commission,{'assembly'}),(by_role('deputy_council'),{'council'}),(by_role('director'),ORGANS),(by_role('uit'),ORGANS)]:
  if who:
   for organ in organs:seed(c,who['login'],who['role'],organ,person_key=who['login'])
 seed_mandate(c,'council',pres['login'],'Учебный мандат 1')
 seed_mandate(c,'council',board['login'],'Учебный мандат 2')
 for i,who in enumerate(plan_members,3):
  seed(c,who['login'],who['role'],'council',person_key=who['login']);seed_mandate(c,'council',who['login'],'Учебный мандат '+str(i))
 for i in range(3+len(plan_members),8):seed_mandate(c,'council','synthetic-council-'+str(i),'Учебный мандат '+str(i),independent=i>=5)
 if table(c,'membership_current7'):
  for x in c.execute('SELECT org_id FROM membership_current7 WHERE active=1 ORDER BY org_id'):
   seed_mandate(c,'assembly','synthetic-delegate-'+str(x['org_id']),'Учебный член №'+str(x['org_id']),org_id=x['org_id'])
 return original+new
def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS g12_people(login TEXT PRIMARY KEY,person_key TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS g12_grants(id INTEGER PRIMARY KEY,login TEXT NOT NULL,role TEXT NOT NULL,organ TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id INTEGER,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,revoked_at TEXT);
 CREATE INDEX IF NOT EXISTS g12_grant_login ON g12_grants(login,role,organ,scope_kind,scope_id);
 CREATE TABLE IF NOT EXISTS g12_mandates(id INTEGER PRIMARY KEY,organ TEXT NOT NULL,person_key TEXT NOT NULL,member_key TEXT NOT NULL,independent INTEGER NOT NULL,org_id INTEGER,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,revoked_at TEXT);
 CREATE INDEX IF NOT EXISTS g12_mandate_org ON g12_mandates(organ,member_key,start,end);
 CREATE TABLE IF NOT EXISTS g12_meetings(id INTEGER PRIMARY KEY,organ TEXT NOT NULL,format TEXT NOT NULL,title TEXT NOT NULL,scheduled_at TEXT NOT NULL,convened_on TEXT NOT NULL,initiative TEXT NOT NULL,initiative_count INTEGER,initiative_total INTEGER,reason TEXT NOT NULL,actor TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'draft',created_at TEXT NOT NULL,agenda TEXT NOT NULL DEFAULT '[]',roster TEXT NOT NULL DEFAULT '[]',roster_hash TEXT);
 CREATE TABLE IF NOT EXISTS g12_evidence(id INTEGER PRIMARY KEY,meeting_id INTEGER NOT NULL REFERENCES g12_meetings(id),kind TEXT NOT NULL,name TEXT NOT NULL,observed_on TEXT NOT NULL,sha256 TEXT NOT NULL,size INTEGER NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,person_key TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS g12_evidence_meet ON g12_evidence(meeting_id,kind,id);
 CREATE TABLE IF NOT EXISTS g12_meeting_history(id INTEGER PRIMARY KEY,meeting_id INTEGER NOT NULL REFERENCES g12_meetings(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,snapshot TEXT NOT NULL,UNIQUE(meeting_id,version));
 """)
 for table in ('g12_evidence','g12_meeting_history'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable documentary evidence'); END")
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
def ident(v):
 if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Номер')
 return v
def txt(v,n=2000):
 if not isinstance(v,str) or not v.strip() or len(v)>n:raise ValueError('Текст')
 return v.strip()
def date(v):
 if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата')
 return dt.date.fromisoformat(v).isoformat()
def timestamp(v):
 if not isinstance(v,str) or len(v)>40:raise ValueError('Дата и время')
 d=dt.datetime.fromisoformat(v)
 if d.tzinfo is None:raise ValueError('Укажите часовой пояс')
 return d.astimezone(dt.timezone.utc).isoformat()
def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()
def day_of(v):return dt.datetime.fromisoformat(v).astimezone(dt.timezone(dt.timedelta(hours=3))).date().isoformat()
def exact(d,required,optional=()):
 if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля')
def hashobj(v):return hashlib.sha256(j(v).encode('utf-8')).hexdigest()
def base_account(c,u):
 if not isinstance(u,dict) or u.get('role') not in ROLES or not isinstance(u.get('login'),str):return False
 return bool(c.execute("SELECT 1 FROM accounts WHERE login=? AND role=? AND active=1",(u['login'],u['role'])).fetchone())
def account(c,u):
 if not base_account(c,u):return False
 # Real integrated mode retains the existing role boundary in addition to the
 # documentary appointment. Isolated test fixtures lack these access tables.
 if table(c,'access_appointments'):
  if u['role'] in {'president','uit'}:return any(r['scope_kind']=='global' for r in access.appointment_rows(c,u['login'],u['role']))
  if u['role'] not in {'assembly_secretary','assembly_commission'}:return access.has_role(c,u)
 return True
def person(c,u):
 if not account(c,u):fail(403,'Учётная запись недоступна')
 r=c.execute("SELECT person_key FROM g12_people WHERE login=?",(u['login'],)).fetchone()
 if not r:fail(403,'Нет подтверждённого назначения личности')
 return r[0]
def person_key(c,u):return person(c,u)
@contextlib.contextmanager
def atomic(c,name='g12_write'):
 c.execute('SAVEPOINT '+name)
 try:yield;c.execute('RELEASE '+name)
 except BaseException:c.execute('ROLLBACK TO '+name);c.execute('RELEASE '+name);raise
def seed(c,login,role,organ,scope_kind='organ',scope_id=None,person_key=None,start=None,end=None,basis='Учебное подтверждённое назначение'):
 if organ not in ORGANS or role not in ROLES or scope_kind not in {'organ','meeting'} or not base_account(c,dict(login=login,role=role)):fail(403,'Недопустимое назначение')
 if (scope_kind=='meeting')!=(scope_id is not None):raise ValueError('Область')
 if scope_id is not None and not c.execute('SELECT 1 FROM g12_meetings WHERE id=? AND organ=?',(ident(scope_id),organ)).fetchone():fail(404,'Заседание недоступно')
 start=date(start or '2000-01-01');end=date(end or '2099-12-31')
 if start>=end:raise ValueError('Период назначения')
 key=txt(person_key or login,120);old=c.execute('SELECT person_key FROM g12_people WHERE login=?',(login,)).fetchone()
 if old and old[0]!=key:fail(409,'Личность уже связана')
 c.execute('INSERT OR IGNORE INTO g12_people VALUES(?,?)',(login,key))
 return c.execute('INSERT INTO g12_grants(login,role,organ,scope_kind,scope_id,start,end,basis) VALUES(?,?,?,?,?,?,?,?)',(login,role,organ,scope_kind,scope_id,start,end,txt(basis))).lastrowid
OPS={'read':ROLES,'agenda':{'council_secretary','assembly_secretary'},'evidence':{'council_secretary','assembly_secretary','president','deputy_council','assembly_commission'},'convene':{'president'},'register':{'council_secretary','assembly_secretary'},'chair':{'president','deputy_council'},'secretary':{'council_secretary','assembly_secretary'},'execution':{'president','director','deputy_council'}}
def can(c,u,organ,action,meeting_id=None):
 if not account(c,u) or organ not in ORGANS or u['role'] not in OPS.get(action,set()):return False
 role=u['role']
 if action in {'agenda','register','secretary'} and role!=('council_secretary' if organ=='council' else 'assembly_secretary'):return False
 if action=='chair' and organ=='assembly' and role!='president':return False
 if role in {'council_secretary','council','deputy_council'} and organ!='council':return False
 if role in {'assembly_secretary','assembly_commission','member'} and organ!='assembly':return False
 return bool(c.execute("""SELECT 1 FROM g12_grants WHERE login=? AND role=? AND organ=? AND start<=? AND end>? AND revoked_at IS NULL
 AND (scope_kind='organ' OR (scope_kind='meeting' AND scope_id=?)) LIMIT 1""",(u['login'],role,organ,today(),today(),meeting_id)).fetchone())
def has_grant(c,u):
 if not account(c,u):return False
 return bool(c.execute("SELECT 1 FROM g12_grants g WHERE g.login=? AND g.role=? AND g.start<=? AND g.end>? AND g.revoked_at IS NULL AND (g.scope_kind='organ' OR EXISTS(SELECT 1 FROM g12_meetings m WHERE m.id=g.scope_id AND m.organ=g.organ))",(u['login'],u['role'],today(),today())).fetchone())
def scope_sql(c,u,alias='m'):
 if not account(c,u):return '0',[]
 # Apply role/organ compatibility at query time (not after selecting rows).
 role=u['role'];allowed=[o for o in ORGANS if not (role in {'council_secretary','council','deputy_council'} and o!='council' or role in {'assembly_secretary','assembly_commission','member'} and o!='assembly')]
 return f"""{alias}.organ IN (SELECT value FROM json_each(?)) AND EXISTS(SELECT 1 FROM g12_grants g WHERE g.login=? AND g.role=? AND g.organ={alias}.organ AND g.start<=? AND g.end>? AND g.revoked_at IS NULL AND (g.scope_kind='organ' OR (g.scope_kind='meeting' AND g.scope_id={alias}.id)))""",[j(allowed),u['login'],role,today(),today()]
def seed_mandate(c,organ,person_key,member_key,independent=False,org_id=None,start=None,end=None,basis='Учебный мандат'):
 if organ not in ORGANS or type(independent) is not bool or organ=='assembly' and independent:raise ValueError('Мандат')
 person_key=txt(person_key,120);member_key=txt(member_key,120);start=date(start or '2000-01-01');end=date(end or '2099-12-31')
 if start>=end:raise ValueError('Период мандата')
 if org_id is not None:ident(org_id)
 if c.execute("SELECT 1 FROM g12_mandates WHERE organ=? AND (person_key=? OR member_key=?) AND revoked_at IS NULL AND start<? AND end>?",(organ,person_key,member_key,end,start)).fetchone():fail(409,'Перекрывающийся мандат')
 return c.execute('INSERT INTO g12_mandates(organ,person_key,member_key,independent,org_id,start,end,basis) VALUES(?,?,?,?,?,?,?,?)',(organ,person_key,member_key,int(independent),org_id,start,end,txt(basis))).lastrowid
def mandate_live(c,id,organ,at):
 r=c.execute('SELECT * FROM g12_mandates WHERE id=? AND organ=? AND start<=? AND end>? AND revoked_at IS NULL',(ident(id),organ,date(at),at)).fetchone()
 if not r:fail(409,'Мандат не действует')
 return dict(r)
def roster(c,organ,at):
 # Only trusted local appointments; no inference from arbitrary roster numbers.
 rows=[dict(x) for x in c.execute('SELECT id,person_key,member_key,independent,org_id,start,end,basis FROM g12_mandates WHERE organ=? AND start<=? AND end>? AND revoked_at IS NULL ORDER BY id',(organ,at,at))]
 if not rows or len(rows)>MAX_SEATS or len({x['member_key'] for x in rows})!=len(rows) or len({x['person_key'] for x in rows})!=len(rows):fail(409,'Неполный или противоречивый состав')
 if organ=='council' and (len(rows)<7 or 3*sum(x['independent'] for x in rows)<len(rows)):fail(409,'Не подтверждён состав Совета: минимум 7 и не менее 1/3 независимых')
 if organ=='assembly' and table(c,'membership_episode_events7'):
  # Snapshot effective membership, never arbitrary client total or account count.
  expected={x[0] for x in c.execute('SELECT h.org_id FROM membership_episode_events7 h WHERE h.effective_date<=? AND h.active=1 AND NOT EXISTS(SELECT 1 FROM membership_episode_events7 z WHERE z.org_id=h.org_id AND z.effective_date<=? AND z.version>h.version)',(at,at))}
  if table(c,'membership_exit_orders7'):
   for x in c.execute('SELECT org_id,episode,effective_date FROM membership_exit_orders7 WHERE effective_date<=?',(at,)):
    cur=c.execute('SELECT episode FROM membership_episode_events7 WHERE org_id=? AND effective_date<=? ORDER BY version DESC LIMIT 1',(x['org_id'],at)).fetchone()
    if cur and cur[0]==x['episode']:expected.discard(x['org_id'])
  if not expected or any(x['org_id'] is None for x in rows) or len({x['org_id'] for x in rows})!=len(rows) or {x['org_id'] for x in rows}!=expected:fail(409,'Состав ОС не соответствует подтверждённому реестру членства на дату созыва')
 return rows
def raw(c,id):
 r=c.execute('SELECT * FROM g12_meetings WHERE id=?',(ident(id),)).fetchone()
 if not r:fail(404,'Заседание недоступно')
 a=dict(r);a['agenda']=json.loads(a['agenda']);a['roster']=json.loads(a['roster']);return a
def scoped(c,u,id,action='read'):
 r=raw(c,id)
 if not can(c,u,r['organ'],'read',id):fail(404,'Заседание недоступно')
 if action!='read' and not can(c,u,r['organ'],action,id):fail(403,'Действие недоступно')
 return r
def proof(c,meeting,id,kind=None):
 r=c.execute('SELECT * FROM g12_evidence WHERE meeting_id=? AND id=?',(meeting,ident(id))).fetchone()
 if not r:fail(404,'Доказательство недоступно')
 a=dict(r);content=a.pop('content')
 if not content or len(content)!=a['size'] or hashlib.sha256(content).hexdigest()!=a['sha256']:fail(409,'Нарушена целостность доказательства')
 if kind and a['kind'] not in ({kind} if isinstance(kind,str) else kind):fail(409,'Неподходящее доказательство')
 return a
def meta(c,id):
 return [dict(x) for x in c.execute('SELECT id,kind,name,observed_on,sha256,size,actor,actor_role,reason,created_at FROM g12_evidence WHERE meeting_id=? ORDER BY id',(id,))]
def readiness(r,e):
 held=dt.date.fromisoformat(day_of(r['scheduled_at']));n=30 if r['organ']=='assembly' and r['format']!='absentee' else 5 if r['organ']=='council' and r['format']!='absentee' else 1;mat=10 if r['organ']=='assembly' and r['format']!='absentee' else 1
 def timely(kind,minimum):return any(x['kind']==kind and (held-dt.date.fromisoformat(x['observed_on'])).days>=minimum for x in e)
 return {'agenda':bool(r['agenda']),'premeeting_notice':timely('notice',n),'premeeting_materials':timely('pre_materials',mat),'final_materials':any(x['kind']=='materials' and x['observed_on']>=held.isoformat() for x in e)}
def detail(c,u,id):
 r=scoped(c,u,id);base={k:r[k] for k in ('id','version','organ','format','scheduled_at','convened_on','state','created_at')}
 if u['role']=='uit':return base|{'capabilities':{}}
 e=meta(c,id);base.update(title=r['title'],initiative=r['initiative'],reason=r['reason'],agenda=r['agenda'],readiness=readiness(r,e),evidence=e,roster_count=len(r['roster']),roster_hash=r['roster_hash'],capabilities={k:bool(can(c,u,r['organ'],k,id) and (r['state']=='draft' if k in {'agenda','convene'} else r['state']=='convened' if k=='register' else r['state'] in {'draft','convened'})) for k in ('agenda','convene','register','evidence')})
 if r['state']=='convened' and can(c,u,r['organ'],'register',id):
  if table(c,'g12_records'):
   prev=c.execute('SELECT id,state,version FROM g12_records WHERE meeting_id=? ORDER BY id DESC LIMIT 1',(id,)).fetchone()
   if prev:
    base['prior_record']=dict(prev);base['capabilities']['register']=prev['state']=='withdrawn'
  # Source roster keys are synthetic; never expose physical identity key in general views.
  base['roster']=[{k:x[k] for k in ('id','member_key','org_id','independent')} for x in r['roster']]
 return base
def history(c,u,r,action,reason):
 c.execute('INSERT INTO g12_meeting_history(meeting_id,version,action,actor,reason,stamp,snapshot) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],action,u['login'],reason,now(),j(r)))
def bump(c,u,r,action,reason,updates=None):
 fields=updates or {};args={k:j(v) if k in {'agenda','roster'} else v for k,v in fields.items()}
 if c.execute('UPDATE g12_meetings SET version=version+1'+(' ,'+','.join(k+'=?' for k in args) if args else '')+' WHERE id=? AND version=?',(*args.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия заседания изменилась')
 x=raw(c,r['id']);history(c,u,x,action,reason);return x
def check_version(d,r):
 if type(d.get('version')) is not int or d['version']!=r['version']:fail(409,'Версия заседания изменилась')
def create(c,u,d):
 exact(d,{'organ','format','title','scheduled_at','convened_on','initiative','reason'},{'initiative_count','initiative_total'})
 organ=d['organ'];fmt=d['format'];initiative=d['initiative'];scheduled=timestamp(d['scheduled_at']);conv=date(d['convened_on'])
 if organ not in ORGANS or fmt not in FORMATS or initiative not in {'president','director','members','council'} or conv>day_of(scheduled) or conv>today():raise ValueError('Тип и сроки заседания')
 if fmt=='absentee' and initiative!='president' and not (organ=='assembly' and initiative=='council'):fail(409,'Недопустимая инициатива заочного опроса')
 if not can(c,u,organ,'agenda'):fail(403,'Создание недоступно')
 cnt=d.get('initiative_count');total=d.get('initiative_total')
 if initiative=='members':
  if type(cnt) is not int or type(total) is not int or not 0<cnt<=total or cnt*3<total:fail(409,'Недостаточно инициативных участников')
 elif cnt is not None or total is not None:raise ValueError('Лишние сведения инициативы')
 with atomic(c):
  id=c.execute('INSERT INTO g12_meetings(organ,format,title,scheduled_at,convened_on,initiative,initiative_count,initiative_total,reason,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(organ,fmt,txt(d['title'],200),scheduled,conv,initiative,cnt,total,txt(d['reason']),u['login'],now())).lastrowid
  history(c,u,raw(c,id),'create',d['reason']);return detail(c,u,id)
def add_evidence(c,u,id,d):
 exact(d,{'version','kind','name','observed_on','content_b64','reason'})
 with atomic(c):
  r=scoped(c,u,id,'evidence');check_version(d,r)
  if r['state'] not in {'draft','convened'}:fail(409,'Комплект заседания зафиксирован')
  k=d['kind'];obs=date(d['observed_on']);name=txt(d['name'],150);reason=txt(d['reason'])
  if k not in EVIDENCE or obs>today():raise ValueError('Вид или дата документа')
  if k=='signature' and u['role'] not in {'president','deputy_council','council_secretary','assembly_secretary'}:fail(403,'Удостоверение недоступно')
  b=d['content_b64']
  if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер документа')
  try:content=base64.b64decode(b,validate=True)
  except Exception:raise ValueError('Кодировка доказательства')
  if not content or len(content)>MAX_FILE:raise ValueError('Размер документа')
  sha=hashlib.sha256(content).hexdigest()
  if c.execute('SELECT 1 FROM g12_evidence WHERE meeting_id=? AND kind=? AND sha256=?',(id,k,sha)).fetchone():fail(409,'Повтор доказательства')
  e=c.execute('INSERT INTO g12_evidence(meeting_id,kind,name,observed_on,sha256,size,content,actor,actor_role,person_key,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(id,k,name,obs,sha,len(content),content,u['login'],u['role'],person(c,u),reason,now())).lastrowid
  bump(c,u,r,'evidence',reason);return detail(c,u,id)|{'evidence_id':e}
def action(c,u,id,d):
 if not isinstance(d,dict):raise ValueError('Действие')
 a=d.get('action');exact(d,{'version','action','reason','items'} if a=='agenda' else {'version','action','reason'})
 if a not in {'agenda','convene'}:fail(403,'Допустима только регистрация документарных фактов')
 with atomic(c):
  r=scoped(c,u,id,a);check_version(d,r)
  if r['state']!='draft':fail(409,'Повестка уже зафиксирована')
  if a=='agenda':
   items=d['items']
   if not isinstance(items,list) or not 1<=len(items)<=MAX_ITEMS:raise ValueError('Повестка')
   out=[];kinds=COUNCIL if r['organ']=='council' else ASSEMBLY
   for i,x in enumerate(items,1):
    exact(x,{'kind','title'})
    if x['kind'] not in kinds or r['format']=='absentee' and x['kind'] in EXCLUSIVE:fail(409,'Вопрос вне компетенции или формы заседания')
    out.append({'id':i,'kind':x['kind'],'title':txt(x['title'],200)})
   bump(c,u,r,a,txt(d['reason']),{'agenda':out})
  else:
   if not r['agenda']:fail(409,'Нет повестки')
   e=meta(c,id)
   if not any(x['kind']=='roster' for x in e):fail(409,'Нет документированного состава')
   if r['initiative']!='president' and not any(x['kind']=='initiative' for x in e):fail(409,'Нет доказательства инициативы')
   rows=roster(c,r['organ'],r['convened_on'])
   bump(c,u,r,a,txt(d['reason']),{'state':'convened','roster':rows,'roster_hash':hashobj(rows)})
  return detail(c,u,id)
def qvalue(q,key,default=None):
 v=q.get(key,default)
 if isinstance(v,list):
  if len(v)!=1:raise ValueError('Фильтр')
  v=v[0]
 return v
def qnum(q,k,default,low,high):
 v=qvalue(q,k,str(default))
 if not isinstance(v,str) or not v.isdigit() or not low<=int(v)<=high:raise ValueError('Параметр страницы')
 return int(v)
def listing(c,u,q):
 exact(q,set(),{'organ','state','cursor','limit','q'})
 if not has_grant(c,u):fail(403,'Раздел недоступен')
 where,args=scope_sql(c,u);cond=[where]
 for k,options in [('organ',ORGANS),('state',{'draft','convened','recorded'})]:
  v=qvalue(q,k)
  if v is not None:
   if v not in options:raise ValueError('Фильтр')
   cond.append('m.'+k+'=?');args.append(v)
 term=qvalue(q,'q','')
 if term:
  if u['role']=='uit':fail(403,'Поиск технических сведений ограничен')
  cond.append('m.title LIKE ? ESCAPE \'!\'');args.append('%'+txt(term,150).replace('!','!!').replace('%','!%').replace('_','!_')+'%')
 limit=qnum(q,'limit',25,1,100);cursor=qnum(q,'cursor',0,0,2**63-1);base=' FROM g12_meetings m WHERE '+' AND '.join(cond)
 n=c.execute('SELECT count(*)'+base,args).fetchone()[0];fields='m.id,m.organ,m.format,m.scheduled_at,m.convened_on,m.version,m.state'
 if u['role']!='uit':fields+=',m.title,json_array_length(m.agenda) agenda_count,EXISTS(SELECT 1 FROM g12_evidence e WHERE e.meeting_id=m.id AND e.kind=\'notice\' AND julianday(date(m.scheduled_at,\'+3 hours\'))-julianday(e.observed_on)>=CASE WHEN m.organ=\'assembly\' AND m.format<>\'absentee\' THEN 30 WHEN m.organ=\'council\' AND m.format<>\'absentee\' THEN 5 ELSE 1 END) notice,EXISTS(SELECT 1 FROM g12_evidence e WHERE e.meeting_id=m.id AND e.kind=\'pre_materials\' AND julianday(date(m.scheduled_at,\'+3 hours\'))-julianday(e.observed_on)>=CASE WHEN m.organ=\'assembly\' AND m.format<>\'absentee\' THEN 10 ELSE 1 END) pre_materials,EXISTS(SELECT 1 FROM g12_evidence e WHERE e.meeting_id=m.id AND e.kind=\'materials\' AND e.observed_on>=date(m.scheduled_at,\'+3 hours\')) materials'
 rows=[dict(x) for x in c.execute('SELECT '+fields+base+(' AND m.id<?' if cursor else '')+' ORDER BY m.id DESC LIMIT ?',(*args,*([cursor] if cursor else []),limit+1))]
 if u['role']!='uit':
  for x in rows:x['readiness']={'agenda':bool(x.pop('agenda_count')),'premeeting_notice':bool(x.pop('notice')),'premeeting_materials':bool(x.pop('pre_materials')),'final_materials':bool(x.pop('materials'))}
 return {'items':rows[:limit],'total':n,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'can_create':any(can(c,u,o,'agenda') for o in ORGANS)}
def form_name(c,login,role):
 if table(c,'access_people'):
  a=c.execute('SELECT name FROM access_people WHERE login=?',(login,)).fetchone()
  if a and a[0] and a[0]!=login:return a[0]
 if table(c,'training_picker_people'):
  a=c.execute('SELECT label FROM training_picker_people WHERE login=? AND role=?',(login,role)).fetchone()
  if a:return a[0]
 return login
def record_candidates(c,u,id,q):
 # Только участники конкретного созванного заседания для регистратора.
 exact(q,set(),{'limit','offset'})
 scalar=lambda k,v:q.get(k,[v])[0] if isinstance(q.get(k,[v]),list) else q.get(k,v)
 limit=int(scalar('limit',100));offset=int(scalar('offset',0))
 if not 1<=limit<=100 or offset<0:raise ValueError('Страница')
 m=scoped(c,u,id,'register')
 if m['state']!='convened':fail(404,'Кандидаты недоступны')
 if table(c,'g12_records'):
  prev=c.execute('SELECT state FROM g12_records WHERE meeting_id=? ORDER BY id DESC LIMIT 1',(id,)).fetchone()
  if prev and prev['state']!='withdrawn':fail(404,'Кандидаты недоступны')
 people={x['person_key'] for x in m['roster']}
 rows=[]
 for a in c.execute("SELECT DISTINCT a.login,a.role FROM accounts a JOIN g12_people p ON p.login=a.login WHERE a.active=1 AND a.role IN ('president','deputy_council','council_secretary','assembly_secretary')").fetchall():
  actor=dict(a);role=a['role'];f='chair' if role in {'president','deputy_council'} else 'secretary'
  if not can(c,actor,m['organ'],f,id):continue
  if f=='chair' and m['organ']=='council' and person(c,actor) not in people:continue
  rows.append({'login':a['login'],'name':form_name(c,a['login'],role),'function':f})
 rows.sort(key=lambda x:(x['name'].casefold(),x['login'],x['function']))
 return {'items':rows[offset:offset+limit],'limit':limit,'offset':offset,'total':len(rows)}
def route(path):
 m=re.fullmatch(re.escape(BASE)+r'/meetings(?:/([1-9][0-9]{0,17})(?:/(action|evidence|candidates))?)?',path)
 return (int(m[1]) if m[1] else None,m[2]) if m else None
def ours(path):return route(path) is not None
def get(c,u,path,q):
 r=route(path)
 if not r:return None
 try:
  id,a=r
  if a=='candidates' and id:return 200,record_candidates(c,u,id,q)
  if a:fail(404,'Запись недоступна')
  return 200,detail(c,u,id) if id else listing(c,u,q)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 r=route(path)
 if not r:return None
 try:
  id,a=r
  if not id:return 201,create(c,u,d)
  if a=='evidence':return 201,add_evidence(c,u,id,d)
  if a=='action':return 200,action(c,u,id,d)
  fail(403,'Прямые изменения запрещены')
 except Reject as e:return e.status,{'error':e.message}
 except sqlite3.IntegrityError:return 409,{'error':'Конфликт версии или доказательства'}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректные данные'}
