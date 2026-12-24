"""Part13 offline deterministic checklist drafts. No native mutation or model/tool calls."""
import datetime as dt, hashlib, json, os, re, sqlite3
from pathlib import Path
import access, app
from organization import Reject
BASE='/api/assistants13'
CATALOG={x['id']:x for x in json.loads(Path(__file__).with_name('assistants13_passports.json').read_text(encoding='utf-8'))}
TECH={'uit','ai','security'}
TIME_SENSITIVE={'membership','selfcontrol','inspection','task','contract','legal'}
def enabled():return os.environ.get('GUILD_PART13')=='1'
def fail(code,message):raise Reject(code,message)
def j(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def sha(v):return hashlib.sha256(j(v).encode()).hexdigest()
def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()
def now():return access.now()
def exact(d,required,optional=()):
 if not isinstance(d,dict) or not set(required)<=set(d)<=set(required)|set(optional):raise ValueError('Некорректные поля')
def actor(c,u):
 if not enabled():fail(403,'Режим недоступен')
 return access.actor(c,u)
def init_schema(c):
 # DDL statements individually preserve caller transaction.
 for sq in (
 'CREATE TABLE IF NOT EXISTS assistant13_settings(passport_id TEXT PRIMARY KEY,enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),version INTEGER NOT NULL)',
 'CREATE TABLE IF NOT EXISTS assistant13_settings_history(passport_id TEXT NOT NULL,version INTEGER NOT NULL,enabled INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(passport_id,version))',
 'CREATE TABLE IF NOT EXISTS assistant13_jobs(id INTEGER PRIMARY KEY,passport_id TEXT NOT NULL,passport_version INTEGER NOT NULL,rule_version INTEGER NOT NULL,login TEXT NOT NULL,role TEXT NOT NULL,source_id INTEGER NOT NULL,source_ref TEXT NOT NULL,notes TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,draft TEXT,created TEXT NOT NULL,updated TEXT NOT NULL)',
 'CREATE INDEX IF NOT EXISTS assistant13_jobs_owner ON assistant13_jobs(login,role,id DESC)',
 'CREATE TABLE IF NOT EXISTS assistant13_events(job_id INTEGER NOT NULL REFERENCES assistant13_jobs(id),version INTEGER NOT NULL,state TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,snapshot TEXT NOT NULL,PRIMARY KEY(job_id,version))',
 'CREATE TRIGGER IF NOT EXISTS assistant13_events_immutable_update BEFORE UPDATE ON assistant13_events BEGIN SELECT RAISE(ABORT,\'immutable\'); END',
 'CREATE TRIGGER IF NOT EXISTS assistant13_events_immutable_delete BEFORE DELETE ON assistant13_events BEGIN SELECT RAISE(ABORT,\'immutable\'); END',
 'CREATE TRIGGER IF NOT EXISTS assistant13_settings_immutable_update BEFORE UPDATE ON assistant13_settings_history BEGIN SELECT RAISE(ABORT,\'immutable\'); END',
 'CREATE TRIGGER IF NOT EXISTS assistant13_settings_immutable_delete BEFORE DELETE ON assistant13_settings_history BEGIN SELECT RAISE(ABORT,\'immutable\'); END',
 ):
  c.execute(sq)
 for k in ['all',*CATALOG]:c.execute('INSERT OR IGNORE INTO assistant13_settings VALUES(?,1,1)',(k,))
def init():
 with app.connect() as c:init_schema(c)
def setting(c,k):
 r=c.execute('SELECT * FROM assistant13_settings WHERE passport_id=?',(k,)).fetchone()
 if not r:fail(404,'Паспорт недоступен')
 return dict(r)
def active(c,p):
 return bool(p['adapter'] and setting(c,'all')['enabled'] and setting(c,p['id'])['enabled'])
def passport(c,u,id):
 u=actor(c,u);p=CATALOG.get(id)
 if not p:fail(404,'Паспорт недоступен')
 return passport_projection(u,p,setting(c,id),setting(c,'all'))
def passport_projection(u,p,s,glob):
 ok=bool(p['adapter'] and glob['enabled'] and s['enabled'])
 return p|{'availability':'unavailable' if not p['adapter'] else 'available' if ok else 'disabled','enabled':bool(s['enabled']),'version_setting':s['version'],'global_enabled':bool(glob['enabled']),'can_enqueue':ok and u['role'] in p['roles'],'can_toggle':u['role']=='president','local_only':True}
def catalogue(c,u):
 """Роль проверена на входе; настройки всех паспортов — один снимок БД."""
 settings={r['passport_id']:dict(r) for r in c.execute('SELECT * FROM assistant13_settings')}
 if not {'all',*CATALOG}<=settings.keys():fail(409,'Неполный каталог настроек')
 glob=settings['all']
 return {'items':[passport_projection(u,p,settings[k],glob) for k,p in CATALOG.items()],'global':glob,'local_only':True}
def select(c,u,p,id):
 """Only approved native projections, then explicit safe structured field extraction."""
 if u['role'] not in p['roles'] or not p['adapter']:fail(403,'Сценарий недоступен')
 kind=p['adapter'];facts={};version=None
 if kind=='membership':
  import membership7 as m
  raw=m.row(c,u,id);r=m.detail(c,u,raw);version=r['version']
  for x in r['requirements']:
   if x['applicable'] and x['status']=='verified':m.verify_stored_proof(c,raw,x.get('file_id'),x.get('sha256'))
  facts={'state':r['state'],'deadline':r['deadline'],'requirements':[{'id':x['id'],'applicable':x['applicable'],'status':x['status'],'file_id':x.get('file_id')} for x in r['requirements']], 'files':[{'id':x['id'],'sha256':x['sha256']} for x in r['files']]}
 elif kind=='selfcontrol':
  import selfcontrol7 as m
  raw=m.row(c,u,id);r=m.detail(c,u,raw);version=r['version']
  for q,v in r['answers'].items():
   for eid in v.get('evidence_ids',[]):m.file_row(c,raw,eid,q)
  facts={'state':r['state'],'deadline':r['deadline'],'questions':[{'id':x['id'],'required':x['required']} for x in r['questions']], 'answers':{k:{'answer':v.get('answer'),'evidence_ids':v.get('evidence_ids',[])} for k,v in r['answers'].items()},'files':[{'id':x['id'],'sha256':x['sha256']} for x in r['files']]}
 elif kind=='contract':
  import contracts as m
  r=m.projection(c,u,m.row(c,u,id,4));version=r['version'];facts={'workflow':r['workflow'],'quality':r['quality'],'data':{k:r['data'][k] for k in ('end','execution_status') if k in r['data']}}
 elif kind=='inspection':
  import control9_schedule as m
  raw=m.row(c,'inspections',id);r=m.detail(c,u,'inspections',raw);version=r['version']
  for e in r.get('evidence',[]):m.inspection_file_rows(c,raw,[e['id']],e['item_id'])
  facts={'state':r['state'],'deadline':r['end'],'program_present':bool(r.get('program')),'checklist_present':bool(r.get('checklist')),'answers_count':len(r.get('answers') or {}),'evidence':[{'id':x['id'],'sha256':x['sha256']} for x in r.get('evidence',[])]}
 elif kind=='discipline':
  import discipline10 as m
  r=m.raw(c,id)
  if not m.read(c,u,r):fail(404,'Источник недоступен')
  r=m.detail(c,u,r);version=r['version'];facts={'state':r['intake_state'],'deadline':r.get('due'),'readiness':[{'item':x['item'],'state':x['state'],'due':x['due']} for x in r['readiness']]}
 elif kind=='meeting':
  import governance12_core as m
  r=m.detail(c,u,id)
  if r['organ']!='council':fail(404,'Источник недоступен')
  version=r['version']
  for e in r['evidence']:m.proof(c,id,e['id'])
  facts={'state':r['state'],'scheduled_at':r['scheduled_at'],'readiness':r['readiness'],'evidence':[{'id':x['id'],'sha256':x['sha256']} for x in r['evidence']]}
 elif kind=='task':
  import tasks6 as m
  r=m.get_task(c,u,id);version=r['version'];facts={'state':r['state'],'deadline':r['deadline'],'received':bool(r['received_at']),'report_present':bool(r['report']),'evidence_present':bool(r['evidence'])}
 elif kind=='finance':
  import finance11_reconcile as m
  r=m.reconciliation_detail(c,u,id);version=r['version']
  _,end=m.month(r['period']);cov=m.coverage(c,u,r['account_id'],end)
  facts={'state':r['state'],'period':r['period'],'coverage':cov['coverage'] if cov['reconciliation_id']==id else 'unknown','balance_cents':cov['balance_cents'] if cov['reconciliation_id']==id else None,'snapshot_hash':r['snapshot_hash'],'is_current_revision':r['is_current_revision']}
 elif kind=='exchange':
  import exchange13 as m
  code,r=m.get(c,u,m.BASE+'/runs/'+str(id),{})
  if code!=200:fail(404,'Источник недоступен')
  version=r['passport_version'];facts={k:r[k] for k in ('state','error_code','sha256','size','counts','observed_at')}
 elif kind=='legal':
  import legal10 as m
  r=m.case_detail(c,u,id);version=r['version'];facts={'state':r['state'],'source_current':r['source_current'],'readiness':[{'key':x['key'],'status':x['status']} for x in r['readiness']],'deadlines':[{'id':x['id'],'state':x['state'],'due_at':x['due_at']} for x in r['deadlines']],'evidence':[{'id':x['id'],'sha256':x['sha256']} for x in r['files']]}
 else:fail(403,'Сценарий недоступен')
 if type(version) is not int or version<1:fail(409,'Версия источника неизвестна')
 return {'module':p['source_module'],'id':id,'version':version,'hash':sha(facts),'observed_at':now()},facts
def result(p,ref,f):
 """Pure deterministic inference, no input text evaluation or external calls."""
 lines=[];as_of=today()
 def item(key,state,detail=None):lines.append({'key':key,'state':state,'detail':detail,'source':ref,'rule_version':p['rule_version']})
 kind=p['adapter']
 if kind=='membership':
  ids={x['id'] for x in f['files']}
  for x in f['requirements']:
   if x['applicable']:item(x['id'],'ready' if x['status']=='verified' and x['file_id'] in ids else 'missing_or_unverified',x['status'])
 elif kind=='selfcontrol':
  ids={x['id'] for x in f['files']}
  for x in f['questions']:
   if x['required']:
    ans=f['answers'].get(x['id'],{});e=ans.get('evidence_ids',[])
    item(x['id'],'evidence_present' if e and set(e)<=ids else 'missing_or_unverified',ans.get('answer','unknown'))
 elif kind=='contract':
  from workspace5 import TERMINAL
  d=f['data'];end=d.get('end');state=d.get('execution_status')
  item('quality',str(f['quality']))
  if f['workflow']!='confirmed':item('deadline','unknown','Договор не подтверждён')
  elif isinstance(state,str) and state.strip().casefold() in TERMINAL:item('deadline','not_applicable','Отмечен завершённым')
  else:
   try:valid=dt.date.fromisoformat(end).isoformat()==end
   except (ValueError,TypeError):valid=False
   item('deadline','calendar_elapsed' if valid and end<as_of else 'calendar_pending' if valid else 'unknown',end if valid else None)
 elif kind=='inspection':
  for k in ('program_present','checklist_present'):item(k,'ready' if f[k] else 'missing')
  item('answers','recorded' if f['answers_count'] else 'missing',f['answers_count'])
  item('evidence','recorded' if f['evidence'] else 'missing',len(f['evidence']))
 elif kind=='discipline':
  for x in f['readiness']:item(x['item'],x['state'],x['due'])
 elif kind=='meeting':
  for k,v in f['readiness'].items():item(k,'ready' if v else 'missing')
 elif kind=='task':
  item('receipt','recorded' if f['received'] else 'missing');item('report','recorded' if f['report_present'] and f['evidence_present'] else 'missing_or_unverified')
 elif kind=='finance':
  item('coverage',f['coverage'],f['period']);item('balance','verified' if f['coverage']=='verified' and f['balance_cents'] is not None else 'unknown',f['balance_cents'] if f['coverage']=='verified' else None)
 elif kind=='exchange':
  item('run_state',f['state'],f['error_code']);item('counts','recorded',f['counts'])
 elif kind=='legal':
  for x in f['readiness']:item(x['key'],x['status'])
  for x in f['deadlines']:item('deadline:'+str(x['id']),'calendar_elapsed' if x['state']=='verified' and x['due_at']<as_of else 'recorded' if x['state']=='verified' else 'unknown',x['due_at'] if x['state']=='verified' else None)
 if kind in {'membership','selfcontrol','inspection','task'}:
  date=f.get('deadline');item('deadline','calendar_elapsed' if date and date<as_of and f['state'] not in {'closed','completed','applied','refused','archived','approved'} else 'recorded' if date else 'unknown',date)
 return {'items':lines,'as_of':as_of,'local_only':True,'notice':'Учебный проект по правилам. Не заключение, решение, подпись, платёж или санкция.'}
def decode(r):
 if not r:fail(404,'Задание недоступно')
 d=dict(r);d['source_ref']=json.loads(d['source_ref']);d['draft']=json.loads(d['draft']) if d['draft'] else None;return d
def row(c,id):
 r=c.execute('SELECT * FROM assistant13_jobs WHERE id=?',(access.ident(id),)).fetchone()
 return decode(r)
def owner(u,r):return r['login']==u['login'] and r['role']==u['role']
def current(c,u,r):
 if not owner(u,r):fail(404,'Задание недоступно')
 p=CATALOG[r['passport_id']]
 ref,f=select(c,u,p,r['source_id'])
 original=r['source_ref']
 fresh=all(ref[k]==original[k] for k in ('module','id','version','hash')) and p['version']==r['passport_version'] and p['rule_version']==r['rule_version']
 return p,ref,f,fresh
def draft_current(p,r):
 # Calendar-dependent output is an immutable observation of its own date,
 # not a durable assertion about a record with an unchanged revision.
 return r['draft'] is None or p['adapter'] not in TIME_SENSITIVE or r['draft'].get('as_of')==today()
def view(c,u,r,detail=False,checked=None):
 out={k:r[k] for k in ('id','passport_id','passport_version','rule_version','version','state','created','updated')}
 if u['role'] in TECH and not owner(u,r):return out|{'technical_only':True,'capabilities':[],'local_only':True}
 p,ref,f,fresh=checked or current(c,u,r)
 draft_fresh=draft_current(p,r)
 out.update(source_ref=r['source_ref'] if fresh else None,source_current=fresh and draft_fresh,source_version_current=fresh,draft_current=fresh and draft_fresh,local_only=True,capabilities=[])
 if fresh and not draft_fresh:
  out.update(stale_reason='calendar_date_changed',draft_as_of=r['draft']['as_of'])
  if detail:out['historical_draft']=r['draft']
 if fresh and draft_fresh and active(c,p):
  if r['state']=='queued':out['capabilities']=['run']
  if r['state']=='draft':out['capabilities']=['accept','return','reject']
 if detail and fresh:
  if draft_fresh:out['draft']=r['draft']
  out['notes']=r['notes']
  out['history']=[dict(x) for x in c.execute('SELECT version,state,action,stamp,reason FROM assistant13_events WHERE job_id=? ORDER BY version',(r['id'],))]
 return out
def event(c,u,r,action,reason):
 c.execute('INSERT INTO assistant13_events VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],r['version'],r['state'],action,u['login'],u['role'],reason,now(),j({'source_ref':r['source_ref'],'draft':r['draft']})))
def enqueue(c,u,typed):
 u=actor(c,u);exact(typed,{'passport_id','source_id'},{'notes'})
 p=CATALOG.get(typed['passport_id'])
 if not p or not active(c,p) or u['role'] not in p['roles']:fail(403,'Сценарий недоступен')
 id=access.ident(typed['source_id']);notes=typed.get('notes','')
 if notes!='':
  if u['role'] in TECH:fail(403,'Технический сценарий не принимает текст')
  notes=access.text(notes,'примечание',500)
 ref,f=select(c,u,p,id);stamp=now()
 rid=c.execute("INSERT INTO assistant13_jobs(passport_id,passport_version,rule_version,login,role,source_id,source_ref,notes,state,version,created,updated) VALUES(?,?,?,?,?,?,?,?,'queued',1,?,?)",(p['id'],p['version'],p['rule_version'],u['login'],u['role'],id,j(ref),notes,stamp,stamp)).lastrowid
 r=row(c,rid);event(c,u,r,'enqueue','Учебный проект');return view(c,u,r,True,(p,ref,f,True))
def change(c,u,r,state,action,reason,draft):
 if c.execute('UPDATE assistant13_jobs SET state=?,version=version+1,draft=?,updated=? WHERE id=? AND version=?',(state,j(draft) if draft is not None else None,now(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 q=row(c,r['id']);event(c,u,q,action,reason);return q
def check(c,u,id,version,state):
 u=actor(c,u);r=row(c,id)
 p,ref,f,fresh=current(c,u,r)
 if type(version) is not int or version!=r['version'] or state!=r['state'] or not fresh or not active(c,p):fail(409,'Версия/источник изменились или сценарий отключён')
 if not draft_current(p,r):fail(409,'Дата проекта устарела. Создайте новый проект на текущую дату')
 return u,r,p,ref,f
def run_draft(c,u,id,version):
 u,r,p,ref,f=check(c,u,id,version,'queued')
 q=change(c,u,r,'draft','run','Локальное правило',result(p,r['source_ref'],f))
 return view(c,u,q,True,(p,ref,f,True))
def review(c,u,id,version,action,reason):
 if action not in {'accept','return','reject'}:fail(400,'Действие недоступно')
 u,r,p,ref,f=check(c,u,id,version,'draft')
 reason=access.text(reason,'основание',500)
 q=change(c,u,r,{'accept':'accepted_local','return':'returned','reject':'rejected'}[action],action,reason,r['draft'])
 return view(c,u,q,True,(p,ref,f,True))
def toggle(c,u,d):
 u=actor(c,u);exact(d,{'version','passport_id','enabled','reason'});k=d['passport_id']
 if u['role']!='president':fail(403,'Изменение недоступно')
 if k!='all' and k not in CATALOG:fail(404,'Паспорт недоступен')
 old=setting(c,k);v=d['version'];e=d['enabled'];reason=access.text(d['reason'],'основание',500)
 if type(v) is not int or type(e) is not bool:raise ValueError('Версия/состояние')
 if old['version']!=v:fail(409,'Версия изменилась')
 if c.execute('UPDATE assistant13_settings SET enabled=?,version=version+1 WHERE passport_id=? AND version=?',(int(e),k,v)).rowcount!=1:fail(409,'Версия изменилась')
 c.execute('INSERT INTO assistant13_settings_history VALUES(?,?,?,?,?,?)',(k,v+1,int(e),u['login'],now(),reason));return setting(c,k)
def list_jobs(c,u,q):
 exact(q,set(),{'limit','cursor','passport'})
 def scalar(k,default):
  x=q.get(k,default)
  if isinstance(x,list):
   if len(x)!=1:raise ValueError('Фильтр')
   x=x[0]
  return x
 limit=int(scalar('limit',20));cursor=int(scalar('cursor',2**63-1));p=scalar('passport','')
 if not 1<=limit<=30 or not 1<=cursor<=2**63-1 or p and p not in CATALOG:raise ValueError('Фильтр')
 wh=['id<?'];args=[cursor]
 if u['role'] not in TECH:wh+=['login=?','role=?'];args += [u['login'],u['role']]
 if p:wh+=['passport_id=?'];args+=[p]
 # Bounded by cursor, no scan of all business objects, cache one native read per source on page.
 rows=c.execute('SELECT * FROM assistant13_jobs WHERE '+' AND '.join(wh)+' ORDER BY id DESC LIMIT ?',(*args,limit+1)).fetchall()
 out=[];cache={}
 for entry in rows[:limit]:
  r=decode(entry)
  try:
   if owner(u,r):
    k=(r['passport_id'],r['source_id']);stored=cache.get(k)
    if stored is None:
     stored=select(c,u,CATALOG[r['passport_id']],r['source_id']);cache[k]=stored
    ref,f=stored;p=CATALOG[r['passport_id']]
    fresh=all(ref[k]==r['source_ref'][k] for k in ('module','id','version','hash')) and p['version']==r['passport_version'] and p['rule_version']==r['rule_version']
    out.append(view(c,u,r,False,(p,ref,f,fresh)))
   else:out.append(view(c,u,r))
  except Reject:continue
 return {'items':out,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'local_only':True}
def get(c,u,path,q):
 c.execute('SAVEPOINT assistant13_read')
 try:return _get(c,u,path,q)
 finally:c.execute('RELEASE assistant13_read')
def _get(c,u,path,q):
 try:
  u=actor(c,u)
  if path==BASE+'/passports':
   exact(q,set());return 200,catalogue(c,u)
  if path==BASE+'/jobs':return 200,list_jobs(c,u,q)
  exact(q,set())
  m=re.fullmatch(BASE+r'/passports/(AI-[a-z_]+)',path)
  if m:return 200,passport(c,u,m[1])
  m=re.fullmatch(BASE+r'/jobs/([1-9][0-9]{0,18})',path)
  if m:return 200,view(c,u,row(c,int(m[1])),True)
  fail(404,'Не найдено')
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 c.execute('SAVEPOINT assistant13_change')
 try:
  u=actor(c,u)
  if path==BASE+'/jobs':code,out=201,enqueue(c,u,d)
  elif path==BASE+'/settings':code,out=200,toggle(c,u,d)
  else:
   m=re.fullmatch(BASE+r'/jobs/([1-9][0-9]{0,18})/action',path)
   if not m:fail(404,'Не найдено')
   exact(d,{'version','action'},{'reason'})
   if d['action']=='run':
    exact(d,{'version','action'});out=run_draft(c,u,int(m[1]),d['version'])
   else:out=review(c,u,int(m[1]),d['version'],d['action'],d.get('reason'))
   code=200
  c.execute('RELEASE assistant13_change');return code,out
 except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError) as e:
  c.execute('ROLLBACK TO assistant13_change');c.execute('RELEASE assistant13_change')
  return (e.status,{'error':e.message}) if isinstance(e,Reject) else (409 if isinstance(e,sqlite3.IntegrityError) else 400,{'error':'Некорректный запрос или конфликт версии'})
 except Exception:
  c.execute('ROLLBACK TO assistant13_change');c.execute('RELEASE assistant13_change');raise

def seed(c,credentials):
 """One synthetic meeting for actual checklist demonstration; no new authority."""
 import governance12_core as g
 init_schema(c)
 sec=next((x for x in credentials if x['label']=='Секретарь Совета'),None)
 if sec and not c.execute("SELECT 1 FROM g12_meetings WHERE organ='council' LIMIT 1").fetchone():
  scheduled=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=10)).isoformat()
  g.create(c,{'login':sec['login'],'role':sec['role']},{'organ':'council','format':'in_person','title':'Учебная повестка — проверка комплектности','scheduled_at':scheduled,'convened_on':today(),'initiative':'president','reason':'Учебное локальное заседание; не созвано и не опубликовано'})
 return credentials
