"""Part13 local-only monitoring. No external I/O, native write or automatic resolution."""
import datetime as dt,hashlib,json,os,re,sqlite3,secrets
import app,access,documents6 as doc,core_http
from organization import Reject,fail,j
BASE='/api/monitor13';MSK=dt.timezone(dt.timedelta(hours=3),'MSK');UTC=dt.timezone.utc
DIRECTIONS={'bulletin':(8,0,'Вестник'), 'contracts':(9,0,'Договорные обязательства'),'control':(10,0,'КК/ДК'),'governance':(11,0,'Решения и поручения'),'management':(16,0,'Управленческий отчёт')}
ROLES={'bulletin':{'uit','president','first_deputy'},'contracts':{'kau','president'},'control':{'cc','dk','president'},'governance':{'council_secretary','director','president','first_deputy','exec_secretary'},'management':{'director','president','first_deputy'}}
RETRY=(5,15,30);MAX_CATCHUP=31;MAX_FACTS=1000

def enabled():return os.environ.get('GUILD_PART13')=='1'
def clock(value=None):
 if callable(value):value=value()
 if value is None:value=dt.datetime.now(UTC)
 if isinstance(value,str):value=dt.datetime.fromisoformat(value)
 if not isinstance(value,dt.datetime) or value.tzinfo is None:raise ValueError('Часы')
 return value.astimezone(UTC)
def stamp(t=None):return clock(t).isoformat(timespec='microseconds')
def hashobj(v):return hashlib.sha256(j(v).encode()).hexdigest()
def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_jobs(id INTEGER PRIMARY KEY,direction TEXT NOT NULL,login TEXT NOT NULL,role TEXT NOT NULL,hour INTEGER NOT NULL,minute INTEGER NOT NULL,revision INTEGER NOT NULL DEFAULT 1,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,revoked_at TEXT,UNIQUE(direction,login,role))''')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_schedule_versions(job_id INTEGER NOT NULL REFERENCES monitor13_jobs(id),revision INTEGER NOT NULL,hour INTEGER NOT NULL,minute INTEGER NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(job_id,revision))''')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_runs(id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL REFERENCES monitor13_jobs(id),direction TEXT NOT NULL,revision INTEGER NOT NULL,slot_msk TEXT NOT NULL,scheduled_at TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,attempt INTEGER NOT NULL DEFAULT 0,started TEXT,finished TEXT,next_retry TEXT,lease_token TEXT,lease_until TEXT,error_code TEXT,coverage TEXT,counts TEXT,input_sha256 TEXT,scope_sha256 TEXT,manual INTEGER NOT NULL DEFAULT 0,UNIQUE(job_id,revision,slot_msk))''')
 if 'scope_sha256' not in {x[1] for x in c.execute('PRAGMA table_info(monitor13_runs)')}:c.execute('ALTER TABLE monitor13_runs ADD COLUMN scope_sha256 TEXT')
 c.execute('CREATE INDEX IF NOT EXISTS monitor13_runs_job ON monitor13_runs(job_id,state,id)')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_attempts(id INTEGER PRIMARY KEY,run_id INTEGER NOT NULL REFERENCES monitor13_runs(id),attempt INTEGER NOT NULL,started TEXT NOT NULL,finished TEXT NOT NULL,state TEXT NOT NULL,error_code TEXT,reason TEXT NOT NULL,UNIQUE(run_id,attempt))''')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_findings(id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL REFERENCES monitor13_jobs(id),direction TEXT NOT NULL,rule_version INTEGER NOT NULL,module TEXT NOT NULL,entity_id INTEGER NOT NULL,issue TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,source_version INTEGER NOT NULL,source_sha256 TEXT NOT NULL,fact TEXT NOT NULL,state TEXT NOT NULL,first_observed TEXT NOT NULL,last_observed TEXT NOT NULL,run_id INTEGER NOT NULL REFERENCES monitor13_runs(id),UNIQUE(job_id,rule_version,module,entity_id,issue))''')
 c.execute('CREATE INDEX IF NOT EXISTS monitor13_findings_job ON monitor13_findings(job_id,state,id)')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_run_facts(id INTEGER PRIMARY KEY,run_id INTEGER NOT NULL REFERENCES monitor13_runs(id),module TEXT NOT NULL,entity_id INTEGER NOT NULL,issue TEXT NOT NULL,source_version INTEGER NOT NULL,source_sha256 TEXT NOT NULL,fact TEXT NOT NULL,UNIQUE(run_id,module,entity_id,issue))''')
 c.execute('CREATE INDEX IF NOT EXISTS monitor13_run_facts_lookup ON monitor13_run_facts(run_id,id)')
 c.execute('''CREATE TABLE IF NOT EXISTS monitor13_finding_events(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES monitor13_findings(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,source_sha256 TEXT NOT NULL,UNIQUE(finding_id,version))''')
 for name in ('monitor13_attempts','monitor13_schedule_versions','monitor13_finding_events','monitor13_run_facts'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {name}_no_{op.lower()} BEFORE {op} ON {name} BEGIN SELECT RAISE(ABORT,'Immutable monitoring history'); END")
def native_live(c,u):
 a=access.active_account(c,u['login'])
 if not a or a['role']!=u['role']:return False
 if u['role']=='president':return any(x['scope_kind']=='global' for x in access.appointment_rows(c,u['login'],'president'))
 return access.has_role(c,u)
def seed(c,login,role,direction,start=None,end=None,basis='Учебная зона наблюдения'):
 if direction not in DIRECTIONS or role not in ROLES[direction] or not native_live(c,{'login':login,'role':role}):fail(403,'Нет действующей роли мониторинга')
 st=stamp(start) if start else stamp();en=stamp(end) if end else access.future(3650)
 if st>=en:raise ValueError('Период назначения')
 h,m,_=DIRECTIONS[direction];id=c.execute('INSERT INTO monitor13_jobs(direction,login,role,hour,minute,start,end,basis) VALUES(?,?,?,?,?,?,?,?)',(direction,login,role,h,m,st,en,doc.text(basis,'основание',2000))).lastrowid
 c.execute('INSERT INTO monitor13_schedule_versions VALUES(?,?,?,?,?,?,?)',(id,1,h,m,j({'login':login,'role':role}),basis,st));return id
def ujob(job):return {'login':job['login'],'role':job['role']}
def jobs(c,u=None,at=None):
 st=stamp(at);where='enabled=1 AND revoked_at IS NULL AND start<=? AND end>?';args=[st,st]
 if u:where+=' AND login=? AND role=?';args.extend((u['login'],u['role']))
 return [dict(r) for r in c.execute('SELECT * FROM monitor13_jobs WHERE '+where+' ORDER BY id',args)]
def monthly(day):
 if day.weekday()>=5:return False
 n=day+dt.timedelta(days=1)
 while n.weekday()>=5:n+=dt.timedelta(days=1)
 return n.month!=day.month

def schedule_slots(job,at):
 local=at.astimezone(MSK);first=clock(job['start']).astimezone(MSK).date();start=max(first,local.date()-dt.timedelta(days=MAX_CATCHUP-1))
 for n in range((local.date()-start).days+1):
  day=start+dt.timedelta(days=n)
  if job['direction']=='management' and not monthly(day):continue
  slot=dt.datetime.combine(day,dt.time(job['hour'],job['minute']),MSK);when=slot.astimezone(UTC)
  if when<=at and stamp(when)>=job['start']:yield slot.isoformat(timespec='minutes'),stamp(when)
def make_run(c,job,slot,when,manual=False):
 c.execute('INSERT OR IGNORE INTO monitor13_runs(job_id,direction,revision,slot_msk,scheduled_at,state,manual) VALUES(?,?,?,?,?,?,?)',(job['id'],job['direction'],job['revision'],slot,when,'pending',int(manual)))
 return dict(c.execute('SELECT * FROM monitor13_runs WHERE job_id=? AND revision=? AND slot_msk=?',(job['id'],job['revision'],slot)).fetchone())
def paged(module,c,u,path,params=None):
 out=[];offset=0;q=dict(params or {})
 while offset<MAX_FACTS:
  status,d=module.get(c,u,path,q|{'limit':[str(min(100,MAX_FACTS-offset))],'offset':[str(offset)]})
  if status!=200:fail(status,'Нативный источник недоступен')
  items=d.get('items',[]);out+=items;offset+=len(items)
  if not items or offset>=d.get('total',offset):return out,offset==d.get('total',offset)
 return out,False
def fact(module,id,version,issue,state,due=None,extra=None):
 core={'module':module,'entity_id':id,'version':version,'issue':issue,'state':state,'due':due,'extra':extra or {}};return core|{'sha256':hashobj(core)}
def collect(c,u,direction,at):
 """Use actor's existing scoped domain read adapters. Technical lanes return metadata only."""
 facts=[];input_refs=[];observed=0;complete=True;today=at.astimezone(MSK).date().isoformat()
 if not native_live(c,u):fail(403,'Назначение утрачено')
 if direction=='bulletin':
  import exchange13 as ex
  status,d=ex.get(c,u,ex.BASE+'/runs',{'limit':'100'})
  if status!=200:fail(status,'Нет доступа к источникам обмена')
  observed=d['total'];complete=not d.get('next_cursor')
  for r in d['items']:
   facts.append(fact('exchange13',r['id'],r['passport_version'],'source_observation',r['state'],None,{'source_key':r['source_key'],'coverage':r['coverage'],'error_code':r['error_code'],'observed_at':r['observed_at'],'run_fingerprint':r['run_fingerprint']}))
 elif direction=='contracts':
  import portfolio8 as p,risks8 as risks
  rows=p.facts_for_many(c,u,4);observed=len(rows)
  for r in rows[:MAX_FACTS]:
   # Include exact version and content hash even for healthy contracts without an alert.
   input_refs.append({'module':'portfolio8','id':r['id'],'base_version':r['base_version'],'version':r['version'],'sha256':hashobj({'core':r['core'],'facts':r['facts'],'repeat':r['repeat'],'workflow':r['workflow'],'quality':r['quality']})})
   core=r['core'];due=core.get('end') or core.get('end_date') or core.get('deadline');state=core.get('execution_status')
   if core and state in {'исполнен','исполнено','расторгнут','расторгнутый','завершен','завершён'}:facts.append(fact('portfolio8',r['id'],r['base_version'],'confirmed_closed',state,due,{'organization':r['organization']}))
   if core and due and state and state not in {'исполнен','исполнено','расторгнут','расторгнутый','завершен','завершён'} and due<today:facts.append(fact('portfolio8',r['id'],r['base_version'],'contract_overdue',state,due,{'organization':r['organization']}))
   if r.get('repeat'):facts.append(fact('portfolio8',r['id'],r['version'],'repeat_procurement','confirmed',None,{'previous_id':r['repeat']['previous_id'],'organization':r['organization']}))
  rr,ok=paged(risks,c,u,risks.BASE);complete=ok and len(rows)<=MAX_FACTS
  for r in rr:
   input_refs.append({'module':'risks8','id':r['id'],'version':r['version'],'sha256':hashobj(r)})
   facts.append(fact('risks8',r['id'],r['version'],'confirmed_closed' if r['state']=='closed' else 'existing_risk',r['state'],None,{'priority':r['priority'],'contract_id':r['contract_id'],'organization':r['organization']}))
 elif direction=='control':
  import control9_schedule as sc,discipline10 as dk
  if u['role'] in {'cc','president'}:
   rows,ok=paged(sc,c,u,sc.BASE+'/inspections');complete=complete and ok;observed+=len(rows)
   for r in rows:
    facts.append(fact('control9',r['id'],r['version'],'confirmed_closed' if r['state']=='completed' else 'inspection_open',r['state'],r.get('end'),{'organization':r.get('org_id')}))
   import control9_findings as cf,control9_acts as ca
   rr,ok=paged(cf,c,u,cf.BASE);complete=complete and ok;observed+=len(rr)
   for r in rr:facts.append(fact('control9_findings',r['id'],r['version'],'confirmed_closed' if r['state']=='closed' else 'remediation_pending',r['state'],r['deadline'],{'organization':r['organization']}))
   rr,ok=paged(ca,c,u,ca.BASE);complete=complete and ok;observed+=len(rr)
   for r in rr:facts.append(fact('control9_acts',r['id'],r['version'],'confirmed_closed' if r['state']=='closed' else 'act_pending',r['state'],r.get('objection_due'),{'organization':r['organization'],'inspection_id':r['inspection_id']}))
  if u['role'] in {'dk','president'}:
   rows,ok=paged(dk,c,u,dk.BASE);complete=complete and ok;observed+=len(rows)
   for r in rows:
    facts.append(fact('discipline10',r['id'],r['version'],'confirmed_closed' if r['execution_state']=='closed_local' else 'discipline_pending',r['decision_state'],r.get('due'),{'organization':r['organization']}))
 elif direction in {'governance','management'}:
  import governance12_execution as g,tasks6 as task
  rows=g.scoped_rows(c,u);observed=len(rows);complete=len(rows)<=MAX_FACTS
  for r in rows[:MAX_FACTS]:
   if r['state']=='draft':issue='draft_unassigned'
   elif r['state']=='closed':issue='confirmed_closed'
   elif r['deadline'] and r['deadline']<today:issue='overdue'
   else:issue='awaiting'
   facts.append(fact('governance12',r['id'],r['version'],issue,r['state'],r['deadline'],{'organ':r['organ'],'task_id':r['task_id']}))
  if u['role']=='president':
   s,d=task.get(c,u,task.TASK,{})
   if s!=200:fail(s,'Поручения недоступны')
   linked={r['task_id'] for r in rows};standalone=[r for r in d['items'] if r['id'] not in linked];observed+=len(standalone)
   for t in standalone[:MAX_FACTS]:facts.append(fact('tasks6',t['id'],t['version'],'confirmed_closed' if t['state']=='closed' else 'overdue' if t['deadline']<today else 'awaiting',t['state'],t['deadline']))
   complete=complete and len(standalone)<=MAX_FACTS
 return {'coverage':'partial' if observed else 'unknown','scope_complete':complete,'input_refs':sorted(input_refs,key=lambda x:(x['module'],x['id'])),'facts':facts[:MAX_FACTS],'counts':{'observed':observed if observed else None,'issues':len(facts) if observed else None}}
def scope_stamp(c,u,direction):
 """Read-time live native scope fingerprint. A changed scope hides old report contents rather than leaking previous access."""
 if not native_live(c,u):fail(403,'Назначение утрачено')
 grants=[dict(x) for x in access.appointment_rows(c,u['login'],u['role'])];keys=[]
 if direction=='bulletin':
  import exchange13 as ex
  keys=[(x['source_key'],x['organization_id'],x['mode']) for x in ex.grants(c,u)]
 elif direction=='contracts':
  import portfolio8 as p,risks8 as risks
  keys=[('portfolio8',x['id'],x['organization']) for x in p.facts_for_many(c,u,4)]
  rows,_=paged(risks,c,u,risks.BASE);keys += [('risks8',x['id'],x['organization']) for x in rows]
 elif direction=='control':
  import control9_schedule as sc,discipline10 as dk
  if u['role'] in {'cc','president'}:
   keys += [('control9',x) for x in sc.readable_inspection_ids(c,u)]
   import control9_findings as cf,control9_acts as ca
   for mod in (cf,ca):
    rows,_=paged(mod,c,u,mod.BASE);keys += [(mod.BASE,x['id'],x.get('organization')) for x in rows]
  if u['role'] in {'dk','president'}:
   rows,_=paged(dk,c,u,dk.BASE);keys += [('discipline10',x['id'],x['organization']) for x in rows]
 elif direction in {'governance','management'}:
  import governance12_execution as g,tasks6 as task
  keys=[('governance12',x['id'],x['organ']) for x in g.scoped_rows(c,u)]
  if u['role']=='president':
   status,d=task.get(c,u,task.TASK,{})
   if status!=200:fail(status,'Поручения недоступны')
   keys += [('tasks6',x['id'],x['doc_id']) for x in d['items']]
 return hashobj({'actor':u,'grants':grants,'keys':sorted(keys,key=lambda x:j(x))})
def finding_event(c,r,action,actor,at,reason):
 c.execute('INSERT INTO monitor13_finding_events(finding_id,version,action,actor,stamp,reason,source_sha256) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],action,j(actor),stamp(at),reason,r['source_sha256']))
def record_facts(c,job,run,report,at):
 for f in report['facts']:
  c.execute('INSERT INTO monitor13_run_facts(run_id,module,entity_id,issue,source_version,source_sha256,fact) VALUES(?,?,?,?,?,?,?)',(run['id'],f['module'],f['entity_id'],f['issue'],f['version'],f['sha256'],j(f)))
  if f['issue']=='confirmed_closed':continue
  old=c.execute('SELECT * FROM monitor13_findings WHERE job_id=? AND rule_version=? AND module=? AND entity_id=? AND issue=?',(job['id'],job['revision'],f['module'],f['entity_id'],f['issue'])).fetchone()
  if not old:
   id=c.execute('INSERT INTO monitor13_findings(job_id,direction,rule_version,module,entity_id,issue,source_version,source_sha256,fact,state,first_observed,last_observed,run_id) VALUES(?,?,?,?,?,?,?,?,?,\'open\',?,?,?)',(job['id'],job['direction'],job['revision'],f['module'],f['entity_id'],f['issue'],f['version'],f['sha256'],j(f),stamp(at),stamp(at),run['id'])).lastrowid;finding_event(c,c.execute('SELECT * FROM monitor13_findings WHERE id=?',(id,)).fetchone(),'observed',ujob(job),at,'Локальное наблюдение')
  elif old['source_sha256']!=f['sha256']:
   c.execute("UPDATE monitor13_findings SET version=version+1,source_version=?,source_sha256=?,fact=?,state='open',last_observed=?,run_id=? WHERE id=?",(f['version'],f['sha256'],j(f),stamp(at),run['id'],old['id']));finding_event(c,c.execute('SELECT * FROM monitor13_findings WHERE id=?',(old['id'],)).fetchone(),'changed',ujob(job),at,'Изменилось исходное наблюдение')
  else:c.execute('UPDATE monitor13_findings SET last_observed=?,run_id=? WHERE id=?',(stamp(at),run['id'],old['id']))
def manual_key(at,report_sha,scope):return 'manual:'+at.astimezone(MSK).date().isoformat()+':'+hashobj({'input_sha256':report_sha,'scope_sha256':scope})
def existing_manual_result(c,job,at,report_sha,scope,exclude=None,day=None):
 # A retry can have completed with a newer input under its original lease/slot.
 # Do not generate a second successful report for the same date, revision and input.
 return c.execute("SELECT * FROM monitor13_runs WHERE job_id=? AND revision=? AND manual=1 AND substr(slot_msk,8,10)=? AND state='success' AND input_sha256=? AND scope_sha256=? AND id<>? ORDER BY id DESC LIMIT 1",(job['id'],job['revision'],day or at.astimezone(MSK).date().isoformat(),report_sha,scope,exclude or 0)).fetchone()
def manual_refresh(c,job,at,reason):
 try:
  report=collect(c,ujob(job),job['direction'],at);scope=scope_stamp(c,ujob(job),job['direction']);digest=hashobj(report);existing=existing_manual_result(c,job,at,digest,scope)
  if existing:return existing
  slot=manual_key(at,digest,scope);prepared=(report,scope)
 except Exception as e:
  # There is no trustworthy input snapshot when the source fails. Persist a bounded
  # failure/lease for this day; a retry or genuinely recovered input may advance it.
  slot=manual_key(at,'source_unavailable',None);prepared=e
 run=make_run(c,job,slot,stamp(at),True);process(c,job,run,at,reason,prepared=prepared);return c.execute('SELECT * FROM monitor13_runs WHERE id=?',(run['id'],)).fetchone()
def process(c,job,run,at,reason='Локальный планировщик',prepared=None):
 # Наблюдение всегда принадлежит неизменяемой редакции расписания.
 if run['revision']!=job['revision']:fail(409,'Редакция расписания изменилась; нужен новый запуск')
 s=stamp(at);token=secrets.token_hex(12);until=stamp(at+dt.timedelta(minutes=5));a=run['attempt']+1
 if run['state']=='running' and run['lease_until'] and run['lease_until']<=s:
  c.execute('INSERT OR IGNORE INTO monitor13_attempts VALUES(NULL,?,?,?,?,?,?,?)',(run['id'],run['attempt'],run['started'],s,'failed','lease_expired','Восстановление после прерывания'))
 if c.execute("UPDATE monitor13_runs SET state='running',version=version+1,attempt=?,started=?,lease_token=?,lease_until=? WHERE id=? AND version=? AND (state='pending' OR state='retry_wait' AND next_retry<=? OR state='running' AND lease_until<=?)",(a,s,token,until,run['id'],run['version'],s,s)).rowcount!=1:return None
 c.execute('SAVEPOINT monitor13_observe')
 try:
  if isinstance(prepared,Exception):raise prepared
  report,scope=prepared if prepared is not None else (collect(c,ujob(job),job['direction'],at),scope_stamp(c,ujob(job),job['direction']));digest=hashobj(report)
  other=existing_manual_result(c,job,at,digest,scope,exclude=run['id'],day=run['slot_msk'][7:17]) if run['manual'] and run['slot_msk'].startswith('manual:') else None
  if other:
   state='superseded';error=None;next_retry=None;coverage=None;counts=None;digest=None;scope=None;reason+='; тот же актуальный вход уже подтверждён запуском №'+str(other['id'])
  else:
   record_facts(c,job,run,report,at);state='success';error=None;next_retry=None;coverage=report['coverage'];counts=j(report['counts'])
  c.execute('RELEASE monitor13_observe')
 except Exception as e:
  c.execute('ROLLBACK TO monitor13_observe');c.execute('RELEASE monitor13_observe');error='scope_revoked' if isinstance(e,Reject) and e.status in {401,403,404} else 'source_error';state='retry_wait' if a<len(RETRY) and error!='scope_revoked' else 'failed';next_retry=stamp(at+dt.timedelta(minutes=RETRY[a-1])) if state=='retry_wait' else None;coverage=None;counts=None;digest=None;scope=None
 c.execute('INSERT INTO monitor13_attempts(run_id,attempt,started,finished,state,error_code,reason) VALUES(?,?,?,?,?,?,?)',(run['id'],a,s,s,state,error,reason))
 c.execute('UPDATE monitor13_runs SET state=?,version=version+1,finished=?,next_retry=?,lease_token=NULL,lease_until=NULL,error_code=?,coverage=?,counts=?,input_sha256=?,scope_sha256=? WHERE id=? AND lease_token=?',(state,s,next_retry,error,coverage,counts,digest,scope,run['id'],token));return run['id']
def tick(c,clock_value=None):
 if not enabled():return []
 at=clock(clock_value);out=[]
 for job in jobs(c,at=at):
  for slot,when in schedule_slots(job,at):make_run(c,job,slot,when)
  for row in c.execute("SELECT * FROM monitor13_runs WHERE job_id=? AND revision=? AND (state='pending' OR state='retry_wait' AND next_retry<=? OR state='running' AND lease_until<=?) ORDER BY scheduled_at,id LIMIT ?",(job['id'],job['revision'],stamp(at),stamp(at),MAX_CATCHUP)).fetchall():
   id=process(c,job,dict(row),at)
   if id:out.append(id)
 return out

def can_view(c,u,job):
 return bool(native_live(c,u) and ujob(job)==u and job['revoked_at'] is None and job['enabled'] and job['start']<=stamp()<job['end'])
def current_scope(c,u,job):
 try:return scope_stamp(c,u,job['direction'])
 except (Reject,ValueError,TypeError,KeyError):return None
 except sqlite3.OperationalError as e:
  # Временная занятость источника не означает отсутствия области доступа.
  if core_http.sqlite_busy(e):raise
  # Остальные неизвестные источники по-прежнему скрываются.
  return None
def job_projection(c,u,job):
 last=c.execute("SELECT id,finished,coverage,counts,scope_sha256 FROM monitor13_runs WHERE job_id=? AND state='success' ORDER BY id DESC LIMIT 1",(job['id'],)).fetchone();error=c.execute("SELECT a.run_id id,a.finished,a.error_code,a.attempt,a.state FROM monitor13_attempts a JOIN monitor13_runs r ON r.id=a.run_id WHERE r.job_id=? AND a.error_code IS NOT NULL ORDER BY a.id DESC LIMIT 1",(job['id'],)).fetchone();a=clock();future=None
 for n in range(63):
  day=a.astimezone(MSK).date()+dt.timedelta(days=n)
  if job['direction']=='management' and not monthly(day):continue
  when=dt.datetime.combine(day,dt.time(job['hour'],job['minute']),MSK)
  if when.astimezone(UTC)>a:future=when.isoformat(timespec='minutes');break
 return {k:job[k] for k in ('id','direction','hour','minute','revision','login','role','enabled')}|{'title':DIRECTIONS[job['direction']][2],'version':job['revision'],'last_success':dict(last)|{'counts':json.loads(last['counts'])} if last and last['scope_sha256']==current_scope(c,u,job) else None,'last_error':dict(error) if error else None,'next_slot_msk':future,'capabilities':{'schedule':True,'run':True},'catchup_limit_days':MAX_CATCHUP,'local_only':True,'calendar':'UTC+03; рабочие дни Пн–Пт, без производственных праздников'}
def run_view(r,scope=None,revision=None):
 a={k:r[k] for k in ('id','job_id','direction','revision','slot_msk','scheduled_at','state','version','attempt','started','finished','next_retry','error_code','coverage','input_sha256','manual')};visible_scope=scope is not None and r['scope_sha256']==scope;a['counts']=json.loads(r['counts']) if r['counts'] and visible_scope else None
 if not visible_scope:a.update(coverage=None,input_sha256=None)
 a['capabilities']={'retry':r['state'] in {'failed','retry_wait'} and r['attempt']<6 and (revision is None or r['revision']==revision)};a['local_only']=True;return a
def find_view(r):
 return {k:r[k] for k in ('id','job_id','direction','module','entity_id','issue','version','source_version','source_sha256','state','first_observed','last_observed','run_id')}|{'fact':json.loads(r['fact']),'capabilities':{'acknowledge':r['state']=='open','review':r['state']=='acknowledged','resolve':r['state']=='in_review'},'local_only':True}
def get(c,u,path,q):
 try:
  if not enabled() or not native_live(c,u):fail(403,'Режим или роль недоступны')
  gs=jobs(c,u);ids={x['id'] for x in gs};p=path.removeprefix(BASE).strip('/').split('/')
  if p==['jobs'] or p==['']:return 200,{'items':[job_projection(c,u,x) for x in gs],'total':len(gs),'local_only':True}
  if p==['history']:
   doc.exact(q,set(),{'period'});v=q.get('period','7');period=int(v[0] if isinstance(v,list) else v)
   if period not in {7,30,90}:raise ValueError('Период')
   day=clock().astimezone(MSK).date();start=day-dt.timedelta(days=period-1);rows={x['day']:dict(x) for x in c.execute("SELECT substr(slot_msk,CASE WHEN manual=1 THEN 8 ELSE 1 END,10) day,COUNT(*) observed,SUM(state='success') successful,SUM(state='failed') failed,SUM(state IN ('pending','running','retry_wait')) pending FROM monitor13_runs WHERE job_id IN (SELECT value FROM json_each(?)) GROUP BY day",(j(sorted(ids)),))};series=[]
   for n in range(period):
    d=(start+dt.timedelta(days=n)).isoformat();r=rows.get(d);series.append({'date':d,'successful':r['successful'] if r else None,'failed':r['failed'] if r else None,'pending':r['pending'] if r else None})
   return 200,{'period':period,'as_of':day.isoformat(),'coverage':'partial' if rows else 'unknown','series':series,'basis':'Фактические локальные запуски по МСК, неизвестные даты не равны нулю','local_only':True}
  if p[0] not in {'runs','findings'}:fail(404,'Не найдено')
  tab='monitor13_'+p[0];scopes={x['id']:current_scope(c,u,x) for x in gs};revisions={x['id']:x['revision'] for x in gs};view=lambda r:run_view(r,scopes.get(r['job_id']),revisions.get(r['job_id'])) if p[0]=='runs' else find_view(r)
  if len(p)==2:
   r=c.execute('SELECT * FROM '+tab+' WHERE id=?',(int(p[1]),)).fetchone()
   if not r or r['job_id'] not in ids:fail(404,'Запись недоступна')
   if p[0]=='findings' and not c.execute('SELECT 1 FROM monitor13_runs WHERE id=? AND scope_sha256=?',(r['run_id'],scopes.get(r['job_id']))).fetchone():fail(404,'Область наблюдения изменилась')
   out=view(r)
   if p[0]=='runs':out['facts']=[json.loads(x['fact']) for x in c.execute('SELECT fact FROM monitor13_run_facts WHERE run_id=? ORDER BY id',(r['id'],))] if r['scope_sha256'] and r['scope_sha256']==scopes.get(r['job_id']) else []
   out['history']=[dict(x) for x in c.execute('SELECT attempt,started,finished,state,error_code,reason FROM monitor13_attempts WHERE run_id=? ORDER BY attempt',(r['id'],))] if p[0]=='runs' else [dict(x) for x in c.execute('SELECT version,action,stamp,reason,source_sha256 FROM monitor13_finding_events WHERE finding_id=? ORDER BY version',(r['id'],))];return 200,out
  if len(p)!=1:fail(404,'Не найдено')
  doc.exact(q,set(),{'direction','state','limit','offset'});val=lambda k,d='':q.get(k,[d])[0] if isinstance(q.get(k,[d]),list) else q.get(k,d);limit=int(val('limit',25));offset=int(val('offset',0))
  if not 1<=limit<=100 or offset<0:raise ValueError('Страница')
  where='job_id IN (SELECT value FROM json_each(?))';args=[j(sorted(ids))]
  if p[0]=='findings':where+=" AND EXISTS(SELECT 1 FROM monitor13_runs rr JOIN json_each(?) j ON rr.job_id=json_extract(j.value,'$[0]') AND rr.scope_sha256=json_extract(j.value,'$[1]') WHERE rr.id=monitor13_findings.run_id)";args.append(j([[k,v] for k,v in scopes.items() if v]))
  for k in ('direction','state'):
   if val(k):where+=' AND '+k+'=?';args.append(val(k))
  count=c.execute('SELECT count(*) FROM '+tab+' WHERE '+where,args).fetchone()[0];rows=[view(r) for r in c.execute('SELECT * FROM '+tab+' WHERE '+where+' ORDER BY id DESC LIMIT ? OFFSET ?',(*args,limit,offset))];return 200,{'items':rows,'total':count,'limit':limit,'offset':offset,'local_only':True}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,AttributeError):return 400,{'error':'Некорректный запрос или недоступный источник'}
def supersede_schedule_runs(c,job,at,reason):
 """Отмена незавершённых слотов старой редакции сохраняет журнал попыток.
 Готовые отчёты остаются историческими доказательствами, не переписываются.
 """
 st=stamp(at)
 c.execute("""INSERT OR IGNORE INTO monitor13_attempts(run_id,attempt,started,finished,state,error_code,reason)
 SELECT id,attempt,started,?,'superseded','schedule_replaced',? FROM monitor13_runs
 WHERE job_id=? AND revision=? AND state='running' AND attempt>0 AND started IS NOT NULL""",
 (st,reason,job['id'],job['revision']))
 c.execute("""UPDATE monitor13_runs SET state='superseded',version=version+1,finished=?,next_retry=NULL,
 lease_token=NULL,lease_until=NULL,error_code='schedule_replaced'
 WHERE job_id=? AND revision=? AND state IN ('pending','retry_wait','running')""",
 (st,job['id'],job['revision']))

def post(c,u,path,d):
 c.execute('SAVEPOINT monitor13_write')
 try:
  if not enabled() or not native_live(c,u):fail(403,'Режим или роль недоступны')
  p=path.removeprefix(BASE).strip('/').split('/');doc.exact(d,{'version','reason'},{'action','hour','minute','evidence'});reason=doc.text(d['reason'],'основание',2000);at=clock();version=doc.ident(d['version']);gs=jobs(c,u)
  if len(p)==3 and p[0]=='jobs' and p[2] in {'run','schedule'}:
   job=next((x for x in gs if x['direction']==p[1] or str(x['id'])==p[1]),None)
   if not job:fail(404,'Задание недоступно')
   if job['revision']!=version:fail(409,'Версия расписания изменилась')
   if p[2]=='schedule':
    doc.exact(d,{'version','reason','hour','minute'});h,m=d['hour'],d['minute']
    if type(h) is not int or type(m) is not int or not 0<=h<24 or not 0<=m<60:raise ValueError('Расписание')
    if c.execute('UPDATE monitor13_jobs SET revision=revision+1,hour=?,minute=?,start=? WHERE id=? AND revision=?',(h,m,stamp(at),job['id'],version)).rowcount!=1:fail(409,'Версия расписания изменилась')
    supersede_schedule_runs(c,job,at,reason)
    c.execute('INSERT INTO monitor13_schedule_versions VALUES(?,?,?,?,?,?,?)',(job['id'],version+1,h,m,j(u),reason,stamp(at)));out=job_projection(c,u,dict(c.execute('SELECT * FROM monitor13_jobs WHERE id=?',(job['id'],)).fetchone()))
   else:
    doc.exact(d,{'version','reason'});r=manual_refresh(c,job,at,reason);out=run_view(r,current_scope(c,u,job),job['revision'])
  elif len(p)==3 and p[0] in {'runs','findings'}:
   tab='monitor13_'+p[0];r=c.execute('SELECT * FROM '+tab+' WHERE id=?',(int(p[1]),)).fetchone();job=next((x for x in gs if r and x['id']==r['job_id']),None)
   if not job:fail(404,'Запись недоступна')
   if r['version']!=version:fail(409,'Версия изменилась')
   if p[0]=='runs' and p[2]=='retry':
    if r['revision']!=job['revision'] or r['state'] not in {'failed','retry_wait'} or r['attempt']>=6:fail(409,'Повтор недоступен; для новой редакции используйте новый запуск')
    c.execute("UPDATE monitor13_runs SET state='retry_wait',next_retry=?,version=version+1 WHERE id=? AND version=?",(stamp(at),r['id'],version));r=dict(c.execute('SELECT * FROM monitor13_runs WHERE id=?',(r['id'],)).fetchone());process(c,job,r,at,reason);out=run_view(c.execute('SELECT * FROM monitor13_runs WHERE id=?',(r['id'],)).fetchone(),current_scope(c,u,job),job['revision'])
   elif p[0]=='findings' and p[2]=='action':
    if not c.execute('SELECT 1 FROM monitor13_runs WHERE id=? AND scope_sha256=?',(r['run_id'],current_scope(c,u,job))).fetchone():fail(404,'Область наблюдения изменилась')
    a=d.get('action');target={'acknowledge':('open','acknowledged'),'review':('acknowledged','in_review'),'resolve':('in_review','resolved')}.get(a)
    if not target or target[0]!=r['state']:fail(409,'Этап недоступен')
    # Closure must reference an actual current native observation, not an arbitrary text claim.
    if a=='resolve':
     current=collect(c,u,job['direction'],at);f=next((x for x in current['facts'] if x['module']==r['module'] and x['entity_id']==r['entity_id'] and x['issue']=='confirmed_closed'),None)
     if not f or d.get('evidence')!=f['sha256']:fail(409,'Нет подтверждённого актуального факта закрытия')
    c.execute('UPDATE monitor13_findings SET state=?,version=version+1 WHERE id=? AND version=?',(target[1],r['id'],version));r=c.execute('SELECT * FROM monitor13_findings WHERE id=?',(r['id'],)).fetchone();finding_event(c,r,a,u,at,reason);out=find_view(r)
   else:fail(404,'Не найдено')
  else:fail(404,'Не найдено')
  c.execute('RELEASE monitor13_write');return 200,out
 except Exception as e:
  c.execute('ROLLBACK TO monitor13_write');c.execute('RELEASE monitor13_write')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,(ValueError,TypeError,KeyError,AttributeError,sqlite3.IntegrityError)):return 400,{'error':'Некорректный запрос или недоступный источник'}
  raise

def seed_training(c,credentials):
 # Existing specialist accounts only, no duplicate login or grant expansion.
 for direction,label in [('bulletin','УИТ'),('contracts','КАУ А'),('control','КК А — председатель'),('control','КК Б — председатель'),('governance','Секретарь Совета'),('management','Президент')]:
  a=next((x for x in credentials if x['label']==label),None)
  if a and native_live(c,a):seed(c,a['login'],a['role'],direction,basis='Отдельное учебное наблюдение Part13; нативные права не расширены')
 # Additional independent DK lane if provisioned by prior isolated Part10.
 for a in credentials:
  if a['role']=='dk' and 'председател' in a['label'].casefold() and native_live(c,a):seed(c,a['login'],a['role'],'control',basis='Отдельное учебное наблюдение ДК')
 # President has five independent oversight scopes via live global appointment; never reuse an operational actor's job or native grants.
 pres=next((x for x in credentials if x['label']=='Президент'),None)
 if pres and native_live(c,pres):
  for direction in DIRECTIONS:
   if not c.execute('SELECT 1 FROM monitor13_jobs WHERE direction=? AND login=? AND role=?',(direction,pres['login'],pres['role'])).fetchone():seed(c,pres['login'],pres['role'],direction,basis='Отдельная учебная сводка Президента; без подмены ответственного')
 at=clock()
 for job in jobs(c,at=at):
  manual_refresh(c,job,at,'Первичная локальная учебная сверка')
 return []

def run(c,u,direction,slot=None,version=None,reason='Ручная локальная проверка'):
 """HTTP-equivalent manual run. Arbitrary future/historical slots are not user inputs."""
 if slot is not None and slot!=clock().astimezone(MSK).date().isoformat():fail(409,'Ручной запуск только на текущую дату')
 if version is None:
  job=next((x for x in jobs(c,u) if x['direction']==direction),None)
  if not job:fail(404,'Задание недоступно')
  version=job['revision']
 return post(c,u,BASE+'/jobs/'+direction+'/run',{'version':version,'reason':reason})
def report(c,u,id):return get(c,u,BASE+'/runs/'+str(doc.ident(id)),{})
def findings(c,u,filters):return get(c,u,BASE+'/findings',filters)
