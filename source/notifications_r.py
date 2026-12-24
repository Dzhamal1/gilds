"""Local synthetic notifications, not a signature, external delivery or register amendment."""
import base64, datetime as dt, hashlib, json, os, re, sqlite3
from decimal import Decimal
import app, access, contracts, organization as org

BASE='/api/notifications-r'
CONTRACT={'contract_new','contract_change','contract_close','contract_terminate'}
CLAIMS={'claim_1','claim_7'}
NRS={'nrs_hire','nrs_exit','nrs_transfer','nrs_change'}
KINDS=CONTRACT|CLAIMS|NRS
REQUIRED={'contract_new':{'contract'},'contract_change':{'amendment'},'contract_close':{'acceptance'},'contract_terminate':{'termination'},'claim_1':{'claim'},'claim_7':{'claim'},'nrs_hire':{'employment','nrs'},'nrs_exit':{'dismissal'},'nrs_transfer':{'transfer'},'nrs_change':{'change'}}
MAX_BYTES=2*1024*1024
def enabled():return os.environ.get('GUILD_PART08')=='1' and org.part4()
def fail(status,msg):raise org.Reject(status,msg)
def init():
 with app.connect() as c:
  c.executescript("""
 CREATE TABLE IF NOT EXISTS notifications_r(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),kind TEXT NOT NULL,contract_id INTEGER REFERENCES entries(id),event_date TEXT NOT NULL,due TEXT NOT NULL,source_key TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,author TEXT NOT NULL,created TEXT NOT NULL,registered TEXT,verifier TEXT,verified TEXT,registry_due TEXT,complete_received TEXT,UNIQUE(organization,kind,source_key));
 CREATE INDEX IF NOT EXISTS notifications_r_scope ON notifications_r(organization,kind,id);
 CREATE TABLE IF NOT EXISTS notification_evidence_r(id INTEGER PRIMARY KEY,notification_id INTEGER REFERENCES notifications_r(id),kind TEXT NOT NULL,name TEXT NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,UNIQUE(notification_id,kind,sha256));
 CREATE TABLE IF NOT EXISTS notification_history_r(id INTEGER PRIMARY KEY,notification_id INTEGER REFERENCES notifications_r(id),version INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(notification_id,version));
 """)
  if "complete_received" not in {r["name"] for r in c.execute("PRAGMA table_info(notifications_r)")}:c.execute("ALTER TABLE notifications_r ADD COLUMN complete_received TEXT")
def exact(d,fields):access.exact(d,fields)
def text(v,k='значение',length=500):return access.text(v,k,length)
def date(v):return dt.date.fromisoformat(contracts.clean_date(v,'дата события'))
def today():return dt.datetime.now(dt.timezone.utc).date()
def deadline(start,days):
 # Explicit учебный calendar: weekends only. No official holiday claim.
 while days:
  start+=dt.timedelta(days=1)
  if start.weekday()<5:days-=1
 return start.isoformat()
def policy(c,u):
 u=access.actor(c,u)
 if u['role'] not in {'president','member','apu','kau','uit'}:fail(403,'Раздел недоступен')
 return u,access.ReadScope(c,u)
def allowed(p,r):
 if p.role=='uit':return False
 if r['kind'] in CONTRACT:
  return p.covers_key(4,r['contract_id'],r['organization'])
 if p.role=='kau':return bool(r['contract_id'] and p.covers_key(4,r['contract_id'],r['organization'])) if r['kind'] in CLAIMS else False
 return p.covers_organization(r['organization'])
def create_allowed(c,u,p,r):
 if u['role'] not in {'member','apu'}:return False
 if not allowed(p,r):return False
 if u['role']=='member' and access.part7():return access.membership_policy().member_can(c,u,r['organization'],'contracts' if r['kind'] in CONTRACT else 'profile',True)
 return u['role']=='apu' or p.member_submit
def owner_current(c,r):
 return not r['contract_id'] or bool(c.execute('SELECT 1 FROM co_meta WHERE entry_id=? AND organization=?',(r['contract_id'],r['organization'])).fetchone())
def raw(c,id):
 return c.execute('SELECT * FROM notifications_r WHERE id=?',(id,)).fetchone()
def row(c,p,id):
 r=raw(c,id)
 if not r or not owner_current(c,r) or not allowed(p,r):fail(404,'Уведомление недоступно')
 return r
def normalize_details(kind,d):
 if kind in CONTRACT:
  exact(d,{'competitive','obligations','coverage_date'})
  if type(d['competitive']) is not bool:raise ValueError('Способ заключения')
  amount=d['obligations']
  if not isinstance(amount,str) or not re.fullmatch(r'\d{1,15}(?:\.\d{1,2})?',amount):raise ValueError('Совокупный размер')
  return dict(d,obligations=format(Decimal(amount).quantize(Decimal('.01')),'f'),coverage_date=date(d['coverage_date']).isoformat())
 if kind in CLAIMS:
  exact(d,{'court','case_number','amount','basis','hearing'})
  # Different trigger, not interchangeable clocks.
  if not isinstance(d['amount'],str) or not re.fullmatch(r'\d{1,15}(?:\.\d{1,2})?',d['amount']):raise ValueError('Сумма иска')
  return {'court':text(d['court']),'case_number':text(d['case_number']),'amount':d['amount'],'basis':text(d['basis'],'основание выбранного срока',2000),'hearing':date(d['hearing']).isoformat() if d['hearing'] else None}
 exact(d,{'specialist','nrs_number','basis'})
 return {k:text(d[k],k,1000) for k in d}
def normalize_evidence(items):
 if not isinstance(items,list) or not 1<=len(items)<=8:raise ValueError('Доказательства')
 out=[];size=0
 for e in items:
  exact(e,{'kind','name','content_b64'});kind=text(e['kind']);name=text(e['name'],'имя файла',120)
  if not re.fullmatch(r'[\w .()-]+',name,re.UNICODE) or '..' in name or not isinstance(e['content_b64'],str) or len(e['content_b64'])>MAX_BYTES*2:raise ValueError('Файл')
  data=base64.b64decode(e['content_b64'],validate=True);size+=len(data)
  if not data or size>MAX_BYTES:raise ValueError('Размер')
  if name.lower().endswith('.txt'):data.decode('utf-8')
  elif name.lower().endswith('.pdf') and data.startswith(b'%PDF-') and b'%%EOF' in data[-1024:]:pass
  else:raise ValueError('Только учебные TXT/PDF')
  out.append((kind,name,hashlib.sha256(data).hexdigest(),data))
 return out
def aggregate(c,u,r,details):
 p=access.ReadScope(c,u)
 d={'declared':details['obligations'],'as_of':details['coverage_date'],'computed':None,'comparison':'requires_reconciliation','reason':'Нет полной сопоставимой подтверждённой выборки'}
 owner=r['organization']
 # Never count other contracts for an explicitly assigned contract-only user.
 if u['role'] not in {'president','kau'} or not p.covers_key(4,None,owner):return d|{'reason':'Сводный расчёт недоступен в текущей области'}
 rows=c.execute("""SELECT m.entry_id,m.version,m.workflow,m.quality,e.data,o.value obligation,o.quality oq,o.observed_at od,o.base_version ob
 FROM co_meta m JOIN entries e ON e.id=m.entry_id AND e.registry=4
 LEFT JOIN p8_facts o ON o.entry_id=m.entry_id AND o.field='obligations'
 WHERE m.organization=? ORDER BY m.entry_id""",(owner,))
 amount=Decimal(0);count=0
 for x in rows:
  if not p.covers_key(4,x['entry_id'],owner):return d
  core=json.loads(x['data']);when=core.get('date')
  if not when:return d
  if when>details['coverage_date']:continue
  if x['workflow'] not in {'confirmed','archived'} or x['quality']!='подтверждено':return d
  kind=str(core.get('procurement_type','')).strip().casefold()
  if kind in {'неконкурентный','noncompetitive','единственный поставщик'}:continue
  if kind not in {'конкурентный','competitive','конкурентная закупка','коммерческий тендер'}:return d|{'reason':'Не подтверждён конкурентный способ по всей выборке'}
  if x['oq']!='confirmed' or x['od']!=details['coverage_date'] or x['ob']!=x['version'] or not x['obligation']:return d|{'reason':'Нет подтверждённого остатка обязательств на указанную дату по всей выборке'}
  try:value=Decimal(str(json.loads(x['obligation'])))
  except (ValueError,TypeError,ArithmeticError):return d
  if not value.is_finite() or value<0:return d
  amount+=value;count+=1
 if not count:return d
 return d|{'computed':format(amount.quantize(Decimal('.01')),'f'),'comparison':'match' if amount==Decimal(details['obligations']) else 'mismatch','reason':'Сопоставление по подтверждённым остаткам на одну дату; не изменение уровня'}
def view(c,u,r):
 d=dict(r);d['details']=json.loads(r['details']);d['local_only']=True;d['calendar']='Учебный календарь Пн–Пт, без производственных праздников';d['overdue']=bool(r['registered'] and r['registered'][:10]>r['due'] or not r['registered'] and today().isoformat()>r['due'])
 d['evidence']=[dict(x) for x in c.execute('SELECT id,kind,name,sha256 FROM notification_evidence_r WHERE notification_id=? ORDER BY id',(r['id'],))]
 d['missing']=sorted(REQUIRED[r['kind']]-{x['kind'] for x in d['evidence']})
 if r['kind'] in CONTRACT:d['obligations_check']=aggregate(c,u,r,d['details'])
 d['history']=[dict(x) for x in c.execute('SELECT version,actor,action,reason,stamp FROM notification_history_r WHERE notification_id=? ORDER BY version',(r['id'],))]
 if u['role']=='member':
  d.pop('verifier',None)
  d['history']=[{k:v for k,v in h.items() if k in {'version','action','stamp'} or h['actor']==u['login']} for h in d['history']]
  if r['author']!=u['login']:
   d.pop('author',None);d.pop('reason',None);d['evidence']=[];d['details']={k:v for k,v in d['details'].items() if k in {'competitive','obligations','coverage_date'}}
 return d
def log(c,r,u,action,reason):
 c.execute('INSERT INTO notification_history_r(notification_id,version,actor,action,reason,stamp) VALUES(?,?,?,?,?,?)',(r['id'],r['version'],u['login'],action,reason,access.now()))
def create(c,u,p,d):
 exact(d,{'organization','kind','contract_id','event_date','source_key','reason','details','evidence'})
 owner=access.ident(d['organization']);kind=d['kind']
 if kind not in KINDS:raise ValueError('Вид события')
 rid=access.ident(d['contract_id']) if d['contract_id'] is not None else None
 if kind in CONTRACT and rid is None or kind in NRS and rid is not None:raise ValueError('Связь')
 r={'organization':owner,'kind':kind,'contract_id':rid}
 if not owner_current(c,r) or not allowed(p,r):fail(404,'Область недоступна')
 if not create_allowed(c,u,p,r):fail(403,'Подача недоступна')
 start=date(d['event_date'])
 if start>today():raise ValueError('Дата в будущем')
 details=normalize_details(kind,d['details']);items=normalize_evidence(d['evidence'])
 if kind in CONTRACT and details['coverage_date']<start.isoformat():raise ValueError('Дата совокупности')
 # Internal 1 рабочий vs 7 calendar days (different legal facts); basis stored.
 due=(start+dt.timedelta(days=7)).isoformat() if kind=='claim_7' else deadline(start,1 if kind=='claim_1' else 3)
 reason=text(d['reason'],'основание',2000);key=text(d['source_key'],'устойчивый ключ',200)
 id=c.execute("INSERT INTO notifications_r(organization,kind,contract_id,event_date,due,source_key,reason,details,state,version,author,created) VALUES(?,?,?,?,?,?,?,?,'submitted',1,?,?)",(owner,kind,rid,start.isoformat(),due,key,reason,access.j(details),u['login'],access.now())).lastrowid
 c.executemany('INSERT INTO notification_evidence_r(notification_id,kind,name,sha256,content) VALUES(?,?,?,?,?)',[(id,*e) for e in items]);
 if not REQUIRED[kind]-{e[0] for e in items}:c.execute('UPDATE notifications_r SET complete_received=? WHERE id=?',(access.now(),id))
 r=raw(c,id);log(c,r,u,'submit',reason)
 return 201,view(c,u,r)
def transition(c,u,p,r,d,action):
 exact(d,{'version','reason'})
 if type(d['version']) is not int or d['version']!=r['version']:fail(409,'Версия изменилась')
 if action=='register':
  if u['role']!='apu' or not p.covers_organization(r['organization']):fail(403,'Регистрация АПУ')
  if r['state']!='submitted':fail(409,'Уже зарегистрировано')
  values={'state':'registered','registered':access.now()}
 else:
  if u['role']!=('kau' if r['kind'] in CONTRACT else 'apu') or r['kind'] in CLAIMS or r['author']==u['login']:fail(403,'Нет полномочий независимой сверки')
  if r['state']!='registered':fail(409,'Сначала регистрация')
  ev=list(c.execute('SELECT kind,sha256,content FROM notification_evidence_r WHERE notification_id=?',(r['id'],)))
  if REQUIRED[r['kind']]-{x['kind'] for x in ev}:fail(409,'Комплект неполный')
  if any(hashlib.sha256(x['content']).hexdigest()!=x['sha256'] for x in ev):fail(409,'Нарушена целостность')
  values={'state':'verified','verifier':u['login'],'verified':access.now(),'registry_due':deadline(dt.date.fromisoformat(r['complete_received'][:10]),5) if r['kind'] in NRS and r['complete_received'] else None}
 reason=text(d['reason'],'основание',2000);sql=','.join(k+'=?' for k in values)
 if c.execute(f'UPDATE notifications_r SET {sql},version=version+1 WHERE id=? AND version=?',[*values.values(),r['id'],r['version']]).rowcount!=1:fail(409,'Версия изменилась')
 r=raw(c,r['id']);log(c,r,u,action,reason);return 200,view(c,u,r)
def supplement(c,u,p,r,d):
 exact(d,{'version','reason','evidence'})
 if r['author']!=u['login'] or not create_allowed(c,u,p,r):fail(403,'Дополнение недоступно')
 if r['state'] not in {'submitted','registered'} or type(d['version']) is not int or d['version']!=r['version']:fail(409,'Версия изменилась')
 items=normalize_evidence(d['evidence']);reason=text(d['reason'],'основание',2000)
 count,size=c.execute('SELECT count(*),coalesce(sum(length(content)),0) FROM notification_evidence_r WHERE notification_id=?',(r['id'],)).fetchone()
 if count+len(items)>8 or size+sum(len(e[3]) for e in items)>MAX_BYTES:raise ValueError('Размер комплекта')
 c.executemany('INSERT INTO notification_evidence_r(notification_id,kind,name,sha256,content) VALUES(?,?,?,?,?)',[(r['id'],*e) for e in items])
 if c.execute('UPDATE notifications_r SET version=version+1 WHERE id=? AND version=?',(r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 if not r['complete_received'] and REQUIRED[r['kind']]<={v[0] for v in c.execute('SELECT DISTINCT kind FROM notification_evidence_r WHERE notification_id=?',(r['id'],))}:c.execute('UPDATE notifications_r SET complete_received=? WHERE id=?',(access.now(),r['id']))
 r=raw(c,r['id']);log(c,r,u,'supplement',reason);return 200,view(c,u,r)
def quarterly(c,u,p):
 if u['role'] not in {'president','apu','uit'}:fail(403,'Нет полномочий')
 quarter=(today().month-1)//3+1
 # Queue local preparation, never pretend a NOSTROY request or completed reconciliation.
 if u['role']=='uit':return {'quarter':f'{today().year}-Q{quarter}','state':'local_preparation','technical_only':True,'items':[]}
 ids=[r['id'] for r in c.execute('SELECT id FROM entries WHERE registry=1') if p.covers_organization(r['id'])]
 if access.part7():
  current=access.membership_policy().membership_projection_map(c,ids);ids=[i for i in ids if current.get(i,{}).get('active')]
 return {'quarter':f'{today().year}-Q{quarter}','state':'local_preparation','items':[{'organization':i,'state':'requires_reconciliation'} for i in ids]}
def get(c,u,path,q):
 if not enabled():return 403,{'error':'Раздел недоступен'}
 c.execute('SAVEPOINT nr_read')
 try:
  u,p=policy(c,u)
  if q:raise ValueError('Параметры')
  if path==BASE+'/quarterly':return 200,quarterly(c,u,p)
  if u['role']=='uit':fail(403,'Только техническая очередь')
  if path==BASE:
   rows=[dict(r) for r in c.execute('SELECT n.id,n.organization,n.kind,n.contract_id,n.event_date,n.due,n.state,n.version,n.registered,m.organization current_owner FROM notifications_r n LEFT JOIN co_meta m ON m.entry_id=n.contract_id ORDER BY n.id DESC') if (not r['contract_id'] or r['organization']==r['current_owner']) and allowed(p,r)]
   for r in rows:r.pop('current_owner')
   return 200,{'items':rows,'total':len(rows),'can_submit':bool(u['role']=='apu' or u['role']=='member' and p.member_submit and (not access.part7() or access.membership_policy().member_any(c,u,'contracts',True) or access.membership_policy().member_any(c,u,'profile',True))),'local_only':True}
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
  if not m:fail(404,'Не найдено')
  r=row(c,p,int(m[1]))
  if m[2]:
   if u['role']=='member' and r['author']!=u['login']:fail(404,'Доказательство недоступно')
   e=c.execute('SELECT name,content,sha256 FROM notification_evidence_r WHERE notification_id=? AND id=?',(r['id'],int(m[2]))).fetchone()
   if not e:fail(404,'Доказательство недоступно')
   if hashlib.sha256(e['content']).hexdigest()!=e['sha256']:fail(409,'Нарушена целостность')
   return 200,e['content'],'application/pdf' if e['name'].lower().endswith('.pdf') else 'text/plain',e['name']
  return 200,view(c,u,r)
 except org.Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError):return 400,{'error':'Некорректные данные'}
 finally:c.execute('RELEASE nr_read')
def post(c,u,path,d):
 if not enabled():return 403,{'error':'Раздел недоступен'}
 c.execute('SAVEPOINT nr_write')
 try:
  u,p=policy(c,u)
  if path==BASE:result=create(c,u,p,d)
  else:
   m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/(register|verify|evidence)',path)
   if not m:fail(404,'Не найдено')
   r=row(c,p,int(m[1]));result=supplement(c,u,p,r,d) if m[2]=='evidence' else transition(c,u,p,r,d,m[2])
  c.execute('RELEASE nr_write');return result
 except Exception as e:
  c.execute('ROLLBACK TO nr_write');c.execute('RELEASE nr_write')
  if isinstance(e,org.Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Конфликт / повторное событие'}
  if isinstance(e,(ValueError,TypeError,KeyError,UnicodeError,OverflowError)):return 400,{'error':'Некорректные данные'}
  raise
