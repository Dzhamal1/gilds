"""Part12 decision execution queue and real Part6 task adapter. Local educational only.
No automatic profile writes, votes, external deliveries or financial operations.
"""
import datetime as dt,hashlib,json,os,re,sqlite3
import app,access,authority_r,documents6 as doc,tasks6 as task
from organization import Reject,fail,now,j
BASE='/api/governance12/execution'
ORGANS={'council','assembly','president','director'}
OPEN={'issued','accepted','in_progress','reported','returned'}
POINTS={'instruction','profile_handoff'}

def enabled():return os.environ.get('GUILD_PART12')=='1'
def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()
def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.execute('''CREATE TABLE IF NOT EXISTS governance12_task_drafts(id INTEGER PRIMARY KEY,decision_id INTEGER NOT NULL,decision_version INTEGER NOT NULL,decision_sha256 TEXT NOT NULL,meeting_id INTEGER,point_id INTEGER NOT NULL,organ TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,source_ref TEXT,source_version INTEGER,source_sha256 TEXT,owner TEXT,owner_person TEXT,point_sha256 TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'draft',version INTEGER NOT NULL DEFAULT 1,task_id INTEGER UNIQUE,doc_id INTEGER UNIQUE,initial_deadline TEXT,deadline TEXT,issuer TEXT,executor TEXT,controller TEXT,created TEXT NOT NULL,updated TEXT NOT NULL,UNIQUE(decision_id,point_id,kind))''')
 c.execute('CREATE INDEX IF NOT EXISTS g12_exec_organ ON governance12_task_drafts(organ,meeting_id,state,id)')
 c.execute('CREATE INDEX IF NOT EXISTS g12_exec_task ON governance12_task_drafts(task_id)')
 c.execute('''CREATE TABLE IF NOT EXISTS governance12_exec_history(id INTEGER PRIMARY KEY,draft_id INTEGER NOT NULL REFERENCES governance12_task_drafts(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(draft_id,version))''')
 c.execute('CREATE INDEX IF NOT EXISTS g12_exec_history_lookup ON governance12_exec_history(draft_id,version)')
 for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS g12_exec_history_no_{op.lower()} BEFORE {op} ON governance12_exec_history BEGIN SELECT RAISE(ABORT,'Immutable execution history'); END")
 c.execute('''CREATE TABLE IF NOT EXISTS g12_officer_grants(id INTEGER PRIMARY KEY,login TEXT NOT NULL,role TEXT NOT NULL,organ TEXT NOT NULL,function TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,revoked_at TEXT)''')
 c.execute('CREATE INDEX IF NOT EXISTS g12_officer_lookup ON g12_officer_grants(login,role,organ,function,start,end)')
 c.execute('''CREATE TABLE IF NOT EXISTS g12_officer_records(id INTEGER PRIMARY KEY,organ TEXT NOT NULL,number TEXT NOT NULL,title TEXT NOT NULL,meeting_date TEXT NOT NULL,record_type TEXT NOT NULL DEFAULT 'instruction',points TEXT NOT NULL,creator TEXT NOT NULL,creator_person TEXT NOT NULL,owner TEXT,owner_person TEXT,state TEXT NOT NULL,version INTEGER NOT NULL,created TEXT NOT NULL,registered_at TEXT,sha256 TEXT,UNIQUE(organ,number))''')
 if 'record_type' not in {x[1] for x in c.execute('PRAGMA table_info(g12_officer_records)')}:c.execute("ALTER TABLE g12_officer_records ADD COLUMN record_type TEXT NOT NULL DEFAULT 'instruction'")
 c.execute('''CREATE TABLE IF NOT EXISTS g12_officer_evidence(id INTEGER PRIMARY KEY,record_id INTEGER NOT NULL REFERENCES g12_officer_records(id),phase TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,content BLOB NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,person_key TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(record_id,phase))''')
 for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS g12_officer_evidence_no_{op.lower()} BEFORE {op} ON g12_officer_evidence BEGIN SELECT RAISE(ABORT,'Immutable documentary proof'); END")
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
def actor(c,u):
 if not u:fail(401,'Войдите')
 if not isinstance(u,dict) or not access.active_account(c,u.get('login')):fail(403,'Учётная запись недоступна')
 a=access.active_account(c,u['login'])
 if a['role']!=u.get('role') and not access.has_role(c,u):fail(403,'Роль недоступна')
 return {'login':u['login'],'role':u['role']}
def person_key(c,u):
 actor(c,u);r=c.execute('SELECT person_key FROM g12_people WHERE login=?',(u['login'],)).fetchone()
 if not r:fail(403,'Нет подтверждённой учебной личности')
 return r[0]
def seed_person(c,login,key):
 if not access.active_account(c,login):fail(403,'Учётная запись недоступна')
 key=doc.text(key,'учебная личность',120);old=c.execute('SELECT person_key FROM g12_people WHERE login=?',(login,)).fetchone()
 if old and old[0]!=key:fail(409,'Личность уже связана')
 c.execute('INSERT OR IGNORE INTO g12_people VALUES(?,?)',(login,key))
def decision_snapshot(c,id,version,sha):
 if id>=OFFICER_BASE:return noncollegiate_snapshot(c,id,version,sha)
 import governance12_record as decision
 return decision.execution_snapshot(c,id,version,sha)
def base_president(c,u):return bool(u['role']!='president' or any(a['scope_kind']=='global' and a['scope_id'] is None for a in access.appointment_rows(c,u['login'],'president')))
def governance_can(c,u,r,action):
 if not base_president(c,u):return False
 if r['organ'] in {'president','director'}:
  return officer_can(c,u,r['organ'],{'owner','deputy'}) if action=='execution' else officer_read(c,u,r['organ']) if action=='read' else False
 import governance12_core as core
 return bool(u['role'] not in {'member','uit','assembly_commission'} and core.can(c,u,r['organ'],action,r.get('meeting_id')))
def raw(c,id):
 r=c.execute('SELECT * FROM governance12_task_drafts WHERE id=?',(id,)).fetchone()
 if not r:return None
 a=dict(r)
 for k in ('source_ref','owner','issuer','executor','controller'):a[k]=json.loads(a[k]) if a[k] else None
 return a
def action_actor(c,u,v):
 doc.exact(v,{'login','role'});a=actor(c,v)
 if a['role'] not in {'apu','kau','president'}:fail(403,'Недопустимый исполнитель или контролёр')
 if not base_president(c,a) or not access.has_role(c,a):fail(403,'Нет действующего назначения')
 return a

def profile_source(c,ref):
 """Trusted exact source snapshot, no write. Public projection never includes raw source records."""
 doc.exact(ref,{'module','id'});mid=ref['module'];id=doc.ident(ref['id']);links=[]
 if mid=='membership7':
  import membership7 as m
  r=m.raw(c,id)
  if not r or r['state'] not in {'kk_confirmed','council_recorded','council_signed','council_decided','notified','payment_extension_recorded','payment_extension_signed','finance_confirmed','applied','refused','correction_reviewed','correction_certified','correction_ordered','correction_prepared'}:fail(409,'Нет готового точного пакета членства')
  if r['org_id'] is not None:links=[{'registry':1,'entry_id':r['org_id']}]
  # Recompute file bytes referenced by requirements, checks, decision and finance rather than trust metadata alone.
  files=[]
  for f in c.execute('SELECT id,name,size,sha256,content FROM membership_files7 WHERE case_id=? ORDER BY id',(id,)):
   if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность пакета членства')
   files.append({k:f[k] for k in ('id','name','size','sha256')})
  version=r['version'];sha=digest({'source':m.snapshot(r),'files':files,'id':id,'version':version})
 elif mid=='control9':
  import control9_schedule as s
  r=s.row(c,'plans',id)
  if not r or r['state'] not in {'consolidated','approved'}:fail(409,'Нет сведённого плана КК')
  rows=s.plan_rows(c,id)
  if r['state']=='approved' and digest(rows)!=r['approved_sha']:fail(409,'Снимок плана изменён')
  version=r['version'];sha=digest({'id':id,'version':version,'state':r['state'],'rows':rows,'protocol':r['protocol'],'approved_sha':r['approved_sha'],'shifts':[dict(x) for x in c.execute('SELECT * FROM control9_shifts WHERE plan_id=? ORDER BY id',(id,))],'load_exceptions':[dict(x) for x in c.execute('SELECT * FROM control9_load_exceptions WHERE plan_id=? ORDER BY id',(id,))]})
 elif mid=='finance11':
  import finance11_reconcile as f
  r=f.raw_fund_act(c,id)
  if r['state']!='act_approved' or digest(r['snapshot'])!=r['snapshot_hash']:fail(409,'Нет подтверждённого сводного акта')
  if c.execute('SELECT 1 FROM f11_fund_acts WHERE fund=? AND period=? AND revision>?',(r['fund'],r['period'],r['revision'])).fetchone():fail(409,'Есть более новая версия акта')
  fresh,_=f.fund_snapshot(c,{'login':r['chair'],'role':'president'},r['fund'],r['period'],[a['reconciliation_id'] for a in r['snapshot']['accounts']],'business',require_live_review=False)
  if digest(fresh)!=r['snapshot_hash']:fail(409,'Сводный акт устарел')
  version=r['version'];sha=r['snapshot_hash']
 elif mid=='local':
  r=doc.raw(c,id)
  if not r or r['state'] not in {'approved','queued','transmitted','delivered','executed','archived'} or is_anchor(c,id):fail(409,'Нет самостоятельного утверждённого документа')
  version=r['version'];sha=doc.proof(c,r);links=r['links']
 elif mid=='governance12_execution':
  r=raw(c,id)
  if not r or r['state']!='reported' or not r['task_id']:fail(409,'Нет проверяемого отчёта поручения')
  t=task.task_row(c,r['task_id'])
  if not t or t['state']!='reported' or not t['report'] or not t['evidence']:fail(409,'Нет отчёта поручения')
  version=r['version'];sha=digest({'id':id,'version':version,'task_id':t['id'],'task_version':t['version'],'report':t['report'],'evidence':t['evidence'],'decision_sha256':r['decision_sha256']})
 elif mid=='legal10':
  # The legal module owns the exact current payout project + financial/documentary proofs.
  # A packet is a documentary basis only, never a financial payment instruction.
  import legal10
  if not hasattr(legal10,'payout_snapshot'):fail(409,'Проверяемый профиль юридического основания недоступен')
  src=legal10.payout_snapshot(c,id)
  if not isinstance(src,dict) or src.get('module')!='legal10' or src.get('id')!=id or type(src.get('version')) is not int or not isinstance(src.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',src['sha256']) or src.get('local_only') is not True:fail(409,'Нет точной проверяемой версии юридического основания')
  links=src.get('links')
  if not isinstance(links,list) or not 1<=len(links)<=2:fail(409,'Нет точной области юридического основания')
  for x in links:
   doc.exact(x,{'registry','entry_id'});reg=x['registry'];entry=doc.ident(x['entry_id'])
   if reg not in {1,4} or not access.target_exists(c,access.REG_TARGET[reg],entry):fail(409,'Область юридического основания изменилась')
  orgs=[x['entry_id'] for x in links if x['registry']==1];contracts=[x['entry_id'] for x in links if x['registry']==4]
  if len(orgs)!=1 or len(contracts)>1 or contracts and access.resolve_owner(c,4,contracts[0],orgs[0])!=(True,orgs[0]):fail(409,'Договор не относится к точной области юридического основания')
  payload=src.get('source_payload')
  if not isinstance(payload,dict) or payload.get('outcome')!='approve' or payload.get('fund') not in {'VV','ODO'} or type(payload.get('amount_cents')) is not int or payload['amount_cents']<=0:fail(409,'Нет точного предмета решения по КФ')
  return src
 elif mid=='disciplinary10':
  import discipline10 as dk
  r=dk.raw(c,id)
  if not r or r['decision_state']!='confirmed_local' or not r['council_package'] or not r['council_receipt']:fail(409,'Нет подтверждённого и принятого пакета ДК')
  dk.current_source(c,r);z,s=dk.decision(c,r,True);pkg=json.loads(r['council_package']);recv=json.loads(r['council_receipt']);materials=dk.materials(c,r)
  if pkg['state']!='ready' or pkg['case_id']!=id or pkg['decision_id']!=z['id'] or pkg['decision_sha256']!=z['sha256'] or pkg['materials_sha256']!=digest(materials) or recv['package_sha256']!=digest(pkg):fail(409,'Пакет ДК изменился')
  dk.verify_proof(c,r,pkg['evidence']);dk.verify_proof(c,r,recv['evidence']);dk.file(c,r,z['confirm_evidence'])
  for m in materials:dk.verify_proof(c,r,m['evidence'])
  files=[]
  for f in c.execute('SELECT id FROM dk10_evidence WHERE case_id=? ORDER BY id',(id,)):
   x=dk.file(c,r,f['id']);files.append({k:x[k] for k in ('id','size','sha256','name','purpose')})
  result=json.loads(r['council_result']) if r['council_result'] else None
  if result:
   if result['package_sha256']!=digest(pkg):fail(409,'Результат не соответствует пакету')
   dk.verify_proof(c,r,result['evidence'])
   if result.get('confirmation_evidence'):dk.verify_proof(c,r,result['confirmation_evidence'])
  version=r['version'];sha=digest({'id':id,'version':version,'source_sha256':r['source_sha256'],'decision_sha256':z['sha256'],'package':pkg,'receipt':recv,'result':result,'files':files});links=[{'registry':1,'entry_id':r['organization']}]
 else:fail(409,'Неизвестный профиль источника')
 return {'version':version,'sha256':sha,'links':links,'module':mid,'id':id,'local_only':True}
def membership_progression(c,r,application,src):
 """Verify the exact application snapshot and each allowed native successor.
 Never treat a generic newer source version as approval of the old point.
 """
 import membership7 as m
 from governance12_record import execution_snapshot
 id=r['source_ref']['id'];current=m.raw(c,id)
 first=application['source_version'];last=src['version'];result=application['result_version']
 if result!=first+1 or last<result:fail(409,'Нарушена последовательность применения')
 events={x['version']:dict(x) for x in c.execute('SELECT version,action,role,actor,details,snapshot,state FROM membership_events7 WHERE case_id=? AND version BETWEEN ? AND ? ORDER BY version',(id,first,last))}
 if set(events)!=set(range(first,last+1)):fail(409,'Неполная история профильного действия')
 files={}
 for f in c.execute('SELECT id,name,size,sha256,content,case_version,requirement_id,actor,role FROM membership_files7 WHERE case_id=? ORDER BY id',(id,)):
  if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность пакета членства')
  files[f['id']]=dict(f)
 def snap(v):return json.loads(events[v]['snapshot'])
 def at_hash(v):
  rows=[{k:f[k] for k in ('id','name','size','sha256')} for f in files.values() if f['case_version']<=v]
  return digest({'source':snap(v),'files':rows,'id':id,'version':v})
 def only(a,b,allowed):
  if any(a.get(k)!=b.get(k) for k in (set(a)|set(b))-set(allowed)):fail(409,'Изменилось исходное содержание заявления')
 def origin_check(origin,version,expected_kind):
  if not isinstance(origin,dict) or origin.get('source_version')!=version-1:fail(409,'Нет точной связи профильного решения')
  a=c.execute('SELECT * FROM g12_profile_applications WHERE decision_id=?',(origin.get('decision_id'),)).fetchone()
  if not a or (a['module'],a['source_id'],a['source_version'],a['source_sha256'],a['result_version'],a['result_sha256'])!=('membership7',id,version-1,origin.get('source_sha256'),version,at_hash(version)) or at_hash(version-1)!=origin.get('source_sha256'):fail(409,'Историческая версия применения не подтверждена')
  sealed=execution_snapshot(c,origin['decision_id'],1,origin['sha256'])
  if sealed['kind']!=expected_kind or sealed['source_ref']!={'module':'membership7','id':id} or sealed['source_version']!=version-1 or sealed['source_sha256']!=origin['source_sha256']:fail(409,'Решение относится к другому основанию')
  if json.loads(events[version]['details']).get('governance_origin')!=origin or a['actor']!=events[version]['actor']:fail(409,'Событие профильного применения не соответствует решению')
  return sealed
 def proof_check(p,sha):
  if not isinstance(p,dict) or p.get('sha256')!=sha or p.get('id') not in files or files[p['id']]['sha256']!=sha:fail(409,'Подтверждение не соответствует документу')
 def extension_apply(a,b,v):
  if a['state']!='notified' or b['state']!='payment_extension_recorded':fail(409,'Неподтвержденное продление')
  only(a,b,{'state','decision'});old=a['decision'];new=b['decision'];only(old,new,{'pending_extension'})
  ext=new.get('pending_extension') or {};origin=ext.get('governance_origin')
  sealed=origin_check(origin,v,'membership_payment_extension')
  if sealed['source_payload'].get('outcome')!='approve' or ext.get('new_deadline')!=sealed['source_payload'].get('new_deadline') or ext.get('meeting')!=sealed['meeting'] or ext.get('signatures')!={}:fail(409,'Продление не соответствует удостоверенной записи')
  proof_check(ext.get('proof'),sealed['protocol_sha256'])
  return sealed
 a=snap(first);b=snap(result);e=events[result]
 if at_hash(first)!=application['source_sha256'] or at_hash(result)!=application['result_sha256'] or b.get('state')!=e['state']:fail(409,'Историческое основание изменилось')
 if e['action']=='council_decide' and e['role']=='council' and a['state']=='kk_confirmed' and b['state']=='council_recorded':
  only(a,b,{'state','decision'})
  d=b['decision'];main=origin_check(d.get('governance_origin'),result,'membership_'+b['kind'])
  if d['governance_origin']['decision_id']!=r['decision_id'] or d['sha256']!=main['protocol_sha256'] or d.get('meeting')!=main['meeting'] or d.get('outcome')!=main['source_payload'].get('outcome') or d.get('decision_number')!=main['source_payload'].get('decision_number') or d.get('decision_date')!=main['held_on']:fail(409,'Применение не соответствует исходному решению')
  proof_check({'id':d['evidence_id'],'sha256':d['sha256']},main['protocol_sha256']);extension=None
 elif e['action']=='payment_extend' and e['role']=='council':
  extension=extension_apply(a,b,result)
  if b['decision']['pending_extension']['governance_origin']['decision_id']!=r['decision_id']:fail(409,'Продление относится к другому решению')
  main=m.verified_governance_origin(c,current,b['decision'])
  if not main:fail(409,'Нет исходного удостоверенного решения')
 else:fail(409,'Не подтверждено профильное действие')
 # Only explicitly typed forward transitions; new material must be an
 # append-only upload in the appropriate state, never a new requirement.
 for v in range(result+1,last+1):
  a,b=b,snap(v);ev=events[v];action=ev['action'];role=ev['role'];old=a['decision'];new=b['decision'];details=json.loads(ev['details'])
  if b['state']!=ev['state']:fail(409,'Состояние не соответствует истории')
  if action=='upload':
   only(a,b,set());fid=details.get('file_id');f=files.get(fid)
   roles={'council_recorded':'president','council_signed':'council_secretary','notified':('council','accountant'),'payment_extension_recorded':'president','payment_extension_signed':'council_secretary'}
   allowed=roles.get(a['state'],());allowed=(allowed,) if isinstance(allowed,str) else allowed
   if role not in allowed or not f or f['case_version']!=v or f['requirement_id'] is not None or f['actor']!=ev['actor'] or f['role']!=role or f['sha256']!=details.get('sha256') or details.get('reused'):fail(409,'Не подтверждено новое доказательство')
  elif action=='acknowledge' and role in m.APPLICANTS and a['state'] in {'notified','refused','applied'}:
   only(a,b,set())
  elif action=='payment_extend' and role=='council':
   extension=extension_apply(a,b,v)
  elif action in {'council_sign','council_certify'}:
   key='president' if action=='council_sign' else 'council_secretary'
   if role!=key:fail(409,'Не соответствует роль удостоверения')
   is_ext=a['state'] in {'payment_extension_recorded','payment_extension_signed'}
   expected=('payment_extension_recorded','payment_extension_signed') if is_ext and action=='council_sign' else ('payment_extension_signed','notified') if is_ext else ('council_recorded','council_signed') if action=='council_sign' else ('council_signed','council_decided')
   if (a['state'],b['state'])!=expected:fail(409,'Неверный переход удостоверения')
   if is_ext:
    if not extension:fail(409,'Нет удостоверенного продления')
    old_ext=old['pending_extension'];new_ext=new['pending_extension'] if action=='council_sign' else new['extension']
    only(a,b,{'state','decision','deadline'} if action=='council_certify' else {'state','decision'});only(old,new,{'pending_extension','extension'} if action=='council_certify' else {'pending_extension'})
    only(old_ext,new_ext,{'signatures'})
    if action=='council_certify' and ('pending_extension' in new or b['deadline']!=new_ext['new_deadline']):fail(409,'Срок продления не соответствует решению')
    target=extension
   else:
    only(a,b,{'state','decision'});target=main;old_ext,new_ext=old,new
    allowed={'signatures'}
    if action=='council_certify' and b['kind']=='exclusion' and new.get('outcome')=='approve':allowed|={'effective_date','legal_basis','actor'}
    only(old,new,allowed)
   osig,nsig=old_ext['signatures'],new_ext['signatures']
   if key in osig or set(nsig)!=set(osig)|{key} or any(nsig[k]!=osig[k] for k in osig) or nsig[key].get('login')!=ev['actor']:fail(409,'История удостоверения изменена')
   proof_check(nsig[key],target['chair_attestation' if key=='president' else 'secretary_attestation']['evidence_sha256'])
  elif action=='notify' and role=='apu' and a['state']=='council_decided' and b['state'] in {'notified','refused'}:
   only(a,b,{'state','decision','deadline'});only(old,new,{'received_date','notice_due'})
   received=new.get('received_date')
   if not received or received<new['decision_date'] or b['state']!=('notified' if new['outcome']=='approve' else 'refused') or b['deadline']!=(m.payment_deadline(b['kind'],received) if b['state']=='notified' and b['kind'] not in {'exit','exclusion'} else None):fail(409,'Уведомление не соответствует решению')
  elif action=='finance_confirm' and role=='accountant' and (a['state'],b['state'])==('notified','finance_confirmed'):
   only(a,b,{'state','payments','decision','checks','deadline'});only(old,new,{'effective_date'});only(a['checks'],b['checks'],{'finance_confirm'})
   if not b['checks'].get('finance_confirm',{}).get('marker'):fail(409,'Нет финансового подтверждения')
  elif action=='apply' and role=='uit' and a['state'] in {'finance_confirmed','notified'} and b['state']=='applied':
   only(a,b,{'state','org_id'})
   if b['org_id']!=details.get('org_id') or (a['org_id'] is not None and a['org_id']!=b['org_id']) or details.get('effective_date')!=new.get('effective_date'):fail(409,'Реестровое действие не соответствует решению')
  else:fail(409,'Исходный пакет изменился; требуется новый согласованный источник')
 if b!=m.snapshot(current) or at_hash(last)!=src['sha256']:fail(409,'Текущий пакет не соответствует неизмененной истории')
 # New files may only be the exact versioned uploads examined above.
 if any(f['case_version']>result and (f['case_version']>last or events[f['case_version']]['action']!='upload' or json.loads(events[f['case_version']]['details']).get('file_id')!=f['id']) for f in files.values()):fail(409,'Неподтвержденное изменение комплекта')
 if current['state'] in {'finance_confirmed','applied'}:m.verify_apply(c,current)
 return True

def verify_source(c,r):
 if r['source_ref'] is None:return {'links':[],'local_only':True}
 src=profile_source(c,r['source_ref'])
 if src['version']!=r['source_version'] or src['sha256']!=r['source_sha256']:
  application=c.execute('SELECT * FROM g12_profile_applications WHERE decision_id=?',(r.get('decision_id'),)).fetchone() if table(c,'g12_profile_applications') and r.get('decision_id') is not None else None
  if not application or (application['module'],application['source_id'],application['source_version'],application['source_sha256'])!=(r['source_ref']['module'],r['source_ref']['id'],r['source_version'],r['source_sha256']):fail(409,'Исходный пакет изменился; требуется новый согласованный источник')
  if r['source_ref']['module']=='membership7':membership_progression(c,r,application,src)
  elif (application['result_version'],application['result_sha256'])!=(src['version'],src['sha256']):fail(409,'Исходный пакет изменился; требуется новый согласованный источник')
  src['confirmed_application']={'decision_id':r['decision_id'],'result_version':application['result_version'],'result_sha256':application['result_sha256'],'stamp':application['stamp']}
 return src

def history(c,r,action,actor_,reason,details=None):
 c.execute('INSERT INTO governance12_exec_history(draft_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],action,j(actor_),now(),reason,j(details or {})))
def on_decision_registered(c,decision_id,expected_version,expected_sha256):
 """Called in the same attestation transaction, never from GET. Retry is idempotent."""
 if not enabled():fail(403,'Режим недоступен')
 snap=decision_snapshot(c,doc.ident(decision_id),doc.ident(expected_version),expected_sha256)
 if snap.get('outcome','approved')!='approved':return []
 if (snap['id'],snap['version'],snap['sha256'])!=(decision_id,expected_version,expected_sha256) or snap['organ'] not in ORGANS:fail(409,'Не подтверждена версия решения')
 ids=[]
 for p in snap['points']:
  if not p['requires_execution']:continue
  if p['kind'] not in POINTS or p['decision_id']!=decision_id or p['kind']=='profile_handoff' and p['source_ref'] is None:fail(409,'Нет компетенции исполнительского пункта')
  point_sha=digest(p);existing=c.execute('SELECT id,decision_version,decision_sha256,point_sha256 FROM governance12_task_drafts WHERE decision_id=? AND point_id=? AND kind=?',(decision_id,p['id'],p['kind'])).fetchone()
  if existing:
   if existing['decision_sha256']!=expected_sha256 or existing['point_sha256']!=point_sha:fail(409,'Уже существует иной утверждённый исполнительский пункт; нужна отдельная корректировка')
   ids.append(existing['id']);continue
  if p['source_ref'] is not None:verify_source(c,p)
  owner=snap.get('owner');owner_person=snap.get('owner_person')
  stamp=now();id=c.execute('INSERT INTO governance12_task_drafts(decision_id,decision_version,decision_sha256,meeting_id,point_id,organ,kind,title,body,source_ref,source_version,source_sha256,owner,owner_person,point_sha256,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(decision_id,expected_version,expected_sha256,snap.get('meeting_id'),p['id'],snap['organ'],p['kind'],doc.text(p['title'],'пункт',500),doc.text(p['body'],'решение',8000),j(p['source_ref']) if p['source_ref'] is not None else None,p['source_version'],p['source_sha256'],j(owner) if owner else None,owner_person,point_sha,stamp,stamp)).lastrowid
  history(c,raw(c,id),'draft_created',owner or {'login':'local_attestation','role':'system'},'Автоматический учебный черновик из удостоверённого пункта',{'decision_sha256':expected_sha256,'point_sha256':point_sha});ids.append(id)
 return ids

def verify_decision(c,r):
 snap=decision_snapshot(c,r['decision_id'],r['decision_version'],r['decision_sha256']);p=next((x for x in snap['points'] if x['id']==r['point_id']),None)
 if not p or not p['requires_execution'] or digest(p)!=r['point_sha256']:fail(409,'Исполнительский пункт изменился')
 return verify_source(c,r)
def is_anchor(c,doc_id):return bool(enabled() and table(c,'governance12_task_drafts') and c.execute('SELECT 1 FROM governance12_task_drafts WHERE doc_id=?',(doc_id,)).fetchone())
def generic_task_action_allowed(c,u,t,action):return not (enabled() and t and table(c,'governance12_task_drafts') and c.execute('SELECT 1 FROM governance12_task_drafts WHERE task_id=?',(t['id'],)).fetchone())
def participant(u,r):return any(task.same(u,r[k]) for k in ('issuer','executor','controller'))
def candidate(c,u,links,procedure):
 if not base_president(c,u) or not access.has_role(c,u) or u['role'] not in {'apu','kau','president'}:return False
 if links:return all(authority_r.allowed(c,u,procedure,reg=x['registry'],entry_id=x['entry_id']) for x in links)
 return authority_r.allowed(c,u,procedure,service=u['role']) or u['role']=='president' and any(authority_r.allowed(c,u,procedure,service=svc) for svc in ('apu','kau'))
def visible(c,u,r):
 if not r:return False
 if governance_can(c,u,r,'read'):return True
 if not r['task_id']:return False
 t=task.task_row(c,r['task_id']);pending=t.get('pending_transfer') if t else None
 if not participant(u,r) and not (pending and task.same(u,pending['to'])):return False
 if task.same(u,r['issuer']):return governance_can(c,u,r,'execution')
 d=doc.raw(c,r['doc_id']);return bool(d and candidate(c,u,d['links'],'regulated_execute' if task.same(u,r['controller']) else 'tasks_issue'))
def scoped(c,u,id):
 r=raw(c,id)
 if not visible(c,u,r):fail(404,'Поручение недоступно')
 return r
def bump(c,r,u,action,reason,changes,details=None):
 changes=dict(changes,version=r['version']+1,updated=now())
 if c.execute('UPDATE governance12_task_drafts SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 q=raw(c,r['id']);history(c,q,action,u,reason,details);return q

def make_anchor(c,u,r,ex,ctl,links,deadline,description,reason):
 participants={'registrar':u,'executor':ex,'coexecutors':[],'reviewers':[],'approver':None,'controller':ctl}
 # Local read-only instructional reference, never a generic approved protocol or signature.
 stamp=now();id=c.execute("INSERT INTO documents6(kind,template,service,state,version,content_version,number,registered_at,creator,sender,participants,links,deadline,initial_deadline,created_at,updated_at) VALUES('internal','instruction',?,'registered',1,0,?,?,?,?,?,?,?,?,?,?)",(ex['role'] if ex['role'] in {'apu','kau'} else 'apu',doc.register_number(c),stamp,j(u),j(u),j(participants),j(links),deadline,deadline,stamp,stamp)).lastrowid
 d=doc.raw(c,id);v=doc.add_version(c,d,u,'Учебное поручение по зарегистрированному решению',description+'\nУчебная ссылка на удостоверённый исполнительский пункт; юридической силы не создаёт.','original');c.execute('UPDATE documents6 SET content_version=? WHERE id=?',(v,id));doc.log(c,u,doc.raw(c,id),'governance_anchor',reason,{'decision_id':r['decision_id'],'point_id':r['point_id'],'decision_sha256':r['decision_sha256']});return id

def assign(c,u,r,d,reason):
 if not governance_can(c,u,r,'execution'):fail(403,'Нет компетентного назначения на исполнение')
 if r['state']!='draft':fail(409,'Поручение уже назначено')
 src=verify_decision(c,r);links=src['links'];ex=action_actor(c,u,d['executor']);ctl=action_actor(c,u,d['controller'])
 if len({person_key(c,x) for x in (u,ex,ctl)})!=3:fail(403,'Проверяющий и исполнитель должны быть независимы')
 if len(links)>30 or not candidate(c,ex,links,'tasks_issue') or not candidate(c,ctl,links,'regulated_execute'):fail(403,'Нет точной компетенции исполнителя или контролёра')
 deadline=doc.date(d['deadline']);description=doc.text(d['description'],'описание',8000);did=make_anchor(c,u,r,ex,ctl,links,deadline,description,reason)
 t=now();tid=c.execute("INSERT INTO business_tasks6(doc_id,initiator,executor,coexecutors,controller,deadline,description,reason,state,version,created,updated,technical,regulated) VALUES(?,?,?,?,?,?,?,?,'issued',1,?,?,0,0)",(did,j(u),j(ex),'[]',j(ctl),deadline,description,reason,t,t)).lastrowid
 q=bump(c,r,u,'assigned',reason,{'state':'issued','task_id':tid,'doc_id':did,'issuer':j(u),'executor':j(ex),'controller':j(ctl),'initial_deadline':deadline,'deadline':deadline},{'task_id':tid,'doc_id':did,'deadline':deadline});task.record(c,u,task.task_row(c,tid),'issued',reason,{'executor':ex,'controller':ctl,'decision_id':r['decision_id'],'point_id':r['point_id']});task.emit_task(c,task.task_row(c,tid),'issued',[ex,ctl]);return q

def task_update(c,r,u,t,a,reason,fields,details=None):
 fields=dict(fields,version=t['version']+1,updated=now())
 if c.execute('UPDATE business_tasks6 SET '+','.join(k+'=?' for k in fields)+' WHERE id=? AND version=?',(*fields.values(),t['id'],t['version'])).rowcount!=1:fail(409,'Версия поручения изменилась')
 new=task.task_row(c,t['id']);event={'accept':'accepted','start':'started','report':'reported','return':'returned','close':'closed'}.get(a,a);task.record(c,u,new,event,reason,details or {});task.emit_task(c,new,event,[x for x in (new['initiator'],new['executor'],new['controller']) if x and x!=u]);return new

def perform(c,u,r,d):
 a=d.get('action');required={'action','version','reason'};extras={'assign':{'executor','controller','deadline','description'},'move_deadline':{'deadline'},'task_action':{'task_version','task_action'},'close':{'task_version'}}
 if a not in extras:raise ValueError('Действие')
 optional={'report','evidence','to'} if a=='task_action' else {'closure_decision_id','closure_point_id','closure_version','closure_sha256'} if a=='close' else set();doc.exact(d,required|extras[a],optional);reason=doc.text(d['reason'],'основание',2000)
 if doc.ident(d['version'])!=r['version']:fail(409,'Версия изменилась')
 if a=='assign':return assign(c,u,r,d,reason)
 if not r['task_id'] or r['state']=='closed':fail(409,'Поручение не действует')
 src=verify_decision(c,r);t=task.task_row(c,r['task_id']);anchor=doc.raw(c,r['doc_id']);links=anchor['links'] if anchor else []
 if not t or t['state']!=r['state']:fail(409,'Связанное поручение изменилось')
 if a=='move_deadline':
  if not governance_can(c,u,r,'execution'):fail(403,'Нет компетенции изменения срока')
  deadline=doc.date(d['deadline']);old=t['deadline'];move={'old_deadline':old,'new_deadline':deadline,'initial_deadline':r['initial_deadline'],'was_overdue':old<dt.date.today().isoformat()};task_update(c,r,u,t,'deadline_moved',reason,{'deadline':deadline},move);return bump(c,r,u,a,reason,{'deadline':deadline},move)
 if doc.ident(d['task_version'])!=t['version']:fail(409,'Версия поручения изменилась')
 if a=='close':
  if r['kind']=='profile_handoff' and not src.get('confirmed_application'):fail(409,'Профильное исполнение не подтверждено компетентным модулем')
  if t['state']!='reported' or not t['report'] or not t['evidence']:fail(409,'Нет проверенного отчёта')
  if not governance_can(c,u,r,'execution') or person_key(c,u)==person_key(c,r['executor']):fail(403,'Нет независимой компетенции закрытия')
  if r['organ']=='president':
   owner=r['owner'] or r['issuer']
   if u['role']!='president' or not owner or person_key(c,u)!=(r['owner_person'] or person_key(c,owner)):fail(403,'Только Президент закрывает своё поручение')
   details={'owner_confirmation':True}
  elif r['organ']=='director':
   if u['role']!='director' or not r['owner'] or person_key(c,u)!=(r['owner_person'] or person_key(c,r['owner'])):fail(403,'Только компетентный ГД закрывает своё оперативное поручение')
   details={'owner_confirmation':True}
  else:
   if not {'closure_decision_id','closure_point_id','closure_version','closure_sha256'}<=set(d):fail(409,'Нужно отдельное удостоверённое решение компетентного органа')
   snap=decision_snapshot(c,doc.ident(d['closure_decision_id']),doc.ident(d['closure_version']),d['closure_sha256']);p=next((x for x in snap['points'] if x['id']==d['closure_point_id']),None);cur=profile_source(c,{'module':'governance12_execution','id':r['id']})
   if snap['organ']!=r['organ'] or snap['id']==r['decision_id'] or not p or p['source_ref']!={'module':'governance12_execution','id':r['id']} or p['source_version']!=cur['version'] or p['source_sha256']!=cur['sha256'] or p['requires_execution']:fail(409,'Нет точного удостоверённого решения о закрытии')
   details={'closure_decision_id':snap['id'],'closure_point_id':p['id'],'closure_sha256':snap['sha256']}
  task_update(c,r,u,t,'close',reason,{'state':'closed'},details);return bump(c,r,u,'closed',reason,{'state':'closed'},details)
 sub=d['task_action'];ex=task.same(u,r['executor']);ctl=task.same(u,r['controller']);state=t['state'];fields={};details={};pending=t['pending_transfer']
 if pending and sub not in {'accept_transfer','decline_transfer','cancel_transfer'}:fail(409,'Ожидается ответ на передачу')
 if sub=='transfer':
  if not (ex and candidate(c,u,links,'tasks_issue') or governance_can(c,u,r,'execution')) or state=='reported':fail(403,'Нет полномочий передачи')
  dest=action_actor(c,u,d['to']);
  if not candidate(c,dest,links,'tasks_issue') or person_key(c,dest) in {person_key(c,r[k]) for k in ('issuer','executor','controller')}:fail(403,'Новый исполнитель недоступен или не независим')
  details={'to':dest,'by':u,'from':r['executor'],'stamp':now(),'reason':reason};fields={'pending_transfer':j(details)}
 elif sub in {'accept_transfer','decline_transfer','cancel_transfer'}:
  if not pending:fail(409,'Нет предложения передачи')
  if sub=='cancel_transfer':
   if not (governance_can(c,u,r,'execution') or task.same(u,pending['by'])):fail(403,'Нет полномочий отмены')
  elif not task.same(u,pending['to']) or not candidate(c,u,links,'tasks_issue'):fail(403,'Только назначаемый получатель')
  fields={'pending_transfer':None};details=pending
  if sub=='accept_transfer':
   if not (governance_can(c,pending['by'],r,'execution') or candidate(c,pending['by'],links,'tasks_issue')):fail(403,'Автор передачи утратил назначение')
   fields.update(executor=j(u),state='accepted',received_at=now(),assignment=t['assignment']+1);p=dict(anchor['participants'],executor=u);doc.bump(c,u,anchor,'governance_transfer',reason,None,{'participants':p})
 elif sub in {'accept','start','report'}:
  if not ex or not candidate(c,u,links,'tasks_issue'):fail(403,'Только назначенный исполнитель')
  if sub=='accept' and state=='issued':fields={'state':'accepted','received_at':now()}
  elif sub=='start' and state=='accepted':fields={'state':'in_progress'}
  elif sub=='report' and state in {'in_progress','returned'}:
   doc.exact(d,required|extras[a]|{'report','evidence'});fields={'state':'reported','report':doc.text(d['report'],'отчёт',8000),'evidence':doc.text(d['evidence'],'доказательство',8000)};details={'report_sha256':digest(fields)}
  else:fail(409,'Неверный этап исполнения')
 elif sub=='return':
  if not ctl or not candidate(c,u,links,'regulated_execute') or person_key(c,u)==person_key(c,r['executor']):fail(403,'Только независимый контролёр')
  if state!='reported':fail(409,'Нет отчёта для возврата')
  fields={'state':'returned'}
 else:raise ValueError('Действие поручения')
 new=task_update(c,r,u,t,sub,reason,fields,details);changes={'state':new['state']}
 if sub=='accept_transfer':changes['executor']=j(u)
 if sub=='transfer':task.notice(c,details['to'],'task',new['id'],'transfer',f'transfer:{new["version"]}')
 return bump(c,r,u,sub,reason,changes,details)

def caps_data(u,r,owner,p):
 state=r['state'];ex=task.same(u,r['executor']);ctl=task.same(u,r['controller'])
 if p:return {'accept_transfer':task.same(u,p['to']),'decline_transfer':task.same(u,p['to']),'cancel_transfer':owner or task.same(u,p['by'])}
 return {'assign':owner and state=='draft','move_deadline':owner and state in OPEN,'accept':ex and state=='issued','start':ex and state=='accepted','report':ex and state in {'in_progress','returned'},'return':ctl and state=='reported','transfer':(owner or ex) and state in OPEN-{'reported'},'close':owner and state=='reported' and (r['organ']!='president' or u['role']=='president') and (r['organ']!='director' or u['role']=='director')}
def caps(c,u,r):
 t=task.task_row(c,r['task_id']) if r['task_id'] else None
 return caps_data(u,r,governance_can(c,u,r,'execution'),t.get('pending_transfer') if t else None)

def page_projection_context(c,u,rows):
 # Use the same live role/organ/meeting and officer rules as governance_can;
 # only the already-scoped page contributes task IDs to the batch.
 import governance12_core as core
 role=u['role'];read_org={o for o in ('president','director') if officer_read(c,u,o)}
 execute_org={o for o in ('president','director') if officer_can(c,u,o,{'owner','deputy'})}
 grants=set()
 if role not in {'member','uit','assembly_commission'} and core.account(c,u):
  at=core.today()
  grants={(x['organ'],x['scope_kind'],x['scope_id']) for x in c.execute('SELECT organ,scope_kind,scope_id FROM g12_grants WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],role,at,at))}
 def can(r,action):
  organ=r['organ']
  if organ in {'president','director'}:return organ in (execute_org if action=='execution' else read_org)
  if organ not in core.ORGANS or role not in core.OPS[action] or role in {'council_secretary','council','deputy_council'} and organ!='council' or role in {'assembly_secretary','assembly_commission','member'} and organ!='assembly':return False
  return (organ,'organ',None) in grants or (organ,'meeting',r['meeting_id']) in grants
 ids=sorted({r['task_id'] for r in rows if r['task_id']})
 pending={x['id']:json.loads(x['pending_transfer']) if x['pending_transfer'] else None for x in c.execute('SELECT id,pending_transfer FROM business_tasks6 WHERE id IN (SELECT value FROM json_each(?))',(j(ids),))} if ids else {}
 return {r['id']:{'read':can(r,'read'),'caps':caps_data(u,r,can(r,'execution'),pending.get(r['task_id']))} for r in rows}

def projection(c,u,r,detail=False,page=None):
 out={k:r[k] for k in ('id','decision_id','decision_version','decision_sha256','point_id','organ','kind','title','body','source_ref','source_version','source_sha256','state','version','task_id','doc_id','initial_deadline','deadline','executor','controller','created','updated')};out['local_only']=True;out['capabilities']=page['caps'] if page is not None else caps(c,u,r)
 readable=page['read'] if page is not None else governance_can(c,u,r,'read')
 if not readable:
  # An executor receives only the explicitly assigned instructional task, not the organ's record or source metadata.
  out.update(title='Учебное поручение',body=None,source_ref=None,source_version=None,source_sha256=None,decision_sha256=None)
 if detail:
  t=task.task_row(c,r['task_id']) if r['task_id'] else None
  out['task']={k:t[k] for k in ('id','version','state','description','report','evidence','deadline','received_at','pending_transfer')} if t else None
  out['history']=[dict(x)|{'actor':json.loads(x['actor']),'details':json.loads(x['details'])} for x in c.execute('SELECT version,action,actor,stamp,reason,details FROM governance12_exec_history WHERE draft_id=? ORDER BY version',(r['id'],))]
  if not readable:out['history']=[{k:x[k] for k in ('version','action','stamp')} for x in out['history']]
 return out

def execution_scope(c,u):
 """One read snapshot: explicit organ/meeting grants plus exact task participants.
 SQL scopes organ records directly; participant candidates are batch-checked with
 current ACL and authority appointments instead of querying each assigned row.
 """
 import governance12_core as core
 clauses=[];params={};t=now();role=u['role'];login=u['login']
 if not base_president(c,u):return '0',{}
 if role not in {'member','uit','assembly_commission'}:
  # The core scope helper matches its meeting ID alias. Officer records use a separate grant table.
  scope,args=core.scope_sql(c,u,'m')
  # Convert positional placeholders to named for composition with pagination filters.
  for n,v in enumerate(args):key='core'+str(n);scope=scope.replace('?',':'+key,1);params[key]=v
  clauses.append('EXISTS(SELECT 1 FROM g12_meetings m WHERE m.id=r.meeting_id AND m.organ=r.organ AND ('+scope+'))')
  oscope=[o for o in ('president','director') if officer_read(c,u,o)];params['officers']=j(oscope);clauses.append('r.organ IN (SELECT value FROM json_each(:officers))')
 if role in {'apu','kau','president'} and access.has_role(c,u):
  from collections import defaultdict
  read=access.ReadScope(c,u);allowed=defaultdict(set)
  for x in c.execute('SELECT * FROM authority_appointments_r WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(login,role,t,t)):
   spec=authority_r.MATRIX.get(x['procedure'])
   if spec and role in spec[0] and x['scope_kind'] in spec[1] and x['matrix_version']==authority_r.VERSION and x['issuer']==spec[2] and x['position']==spec[3]:allowed[x['procedure']].add((x['scope_kind'],x['scope_id']))
  # Restrict to actual participant and pending-transfer rows before loading links.
  rows=list(c.execute("""SELECT r.id,d.links,r.executor,r.controller,t.pending_transfer FROM governance12_task_drafts r JOIN documents6 d ON d.id=r.doc_id JOIN business_tasks6 t ON t.id=r.task_id
   WHERE (json_extract(r.executor,'$.login')=? AND json_extract(r.executor,'$.role')=?) OR (json_extract(r.controller,'$.login')=? AND json_extract(r.controller,'$.role')=?) OR (json_extract(t.pending_transfer,'$.to.login')=? AND json_extract(t.pending_transfer,'$.to.role')=?)""",(login,role,login,role,login,role)))
  linkids={x['entry_id'] for r in rows for x in json.loads(r['links'])};owners={}
  if linkids:
   for e in c.execute('SELECT e.id,e.registry,CASE WHEN e.registry=1 THEN e.id ELSE m.organization END owner FROM entries e LEFT JOIN co_meta m ON m.entry_id=e.id WHERE e.id IN (SELECT value FROM json_each(?))',(j(sorted(linkids)),)):owners[(e['registry'],e['id'])]=e['owner']
  ids=[]
  for r in rows:
   ctl=json.loads(r['controller']) if r['controller'] else None;procedure='regulated_execute' if task.same(u,ctl) else 'tasks_issue';grants=allowed[procedure];links=json.loads(r['links'])
   if links:
    ok=True
    for x in links:
     reg,id=x['registry'],x['entry_id'];owner=owners.get((reg,id));targets={(access.REG_TARGET.get(reg),id),('organization',owner)}
     if owner is None or not read.covers_key(reg,id,owner) or not targets&grants:ok=False;break
   else:ok=('process',role) in grants or role=='president' and bool({('process','apu'),('process','kau')}&grants)
   if ok:ids.append(r['id'])
  params['participants']=j(ids);clauses.append('r.id IN (SELECT value FROM json_each(:participants))')
 return '('+' OR '.join(clauses or ['0'])+')',params

def scoped_rows(c,u):
 scope,args=execution_scope(c,u);return [dict(x)|{k:json.loads(x[k]) if x[k] else None for k in ('source_ref','owner','issuer','executor','controller')} for x in c.execute('SELECT r.* FROM governance12_task_drafts r WHERE '+scope+' ORDER BY id DESC',args)]
def performance(c,u,period):
 if period not in {7,30,90}:raise ValueError('Период')
 rows=scoped_rows(c,u);issued=[r for r in rows if r['task_id']];day=dt.datetime.now(dt.timezone.utc).date();start=day-dt.timedelta(days=period-1);series=[];events=[]
 if issued:
  ids=j([r['task_id'] for r in issued]);events=[dict(x) for x in c.execute('SELECT task_id,state,deadline,stamp,action FROM business_task_history6 WHERE task_id IN (SELECT value FROM json_each(?)) ORDER BY stamp,id',(ids,))]
 first=min((x['stamp'][:10] for x in events),default=None)
 latest={};index=0
 for n in range(period):
  at=(start+dt.timedelta(days=n)).isoformat()
  while index<len(events) and events[index]['stamp'][:10]<=at:
   x=events[index];latest[x['task_id']]=x;index+=1
  known=bool(first and at>=first and latest);series.append({'date':at,'closed':sum(x['state']=='closed' for x in latest.values()) if known else None,'overdue':sum(x['state']!='closed' and x['deadline']<at for x in latest.values()) if known else None,'awaiting':sum(x['state']!='closed' and x['deadline']>=at for x in latest.values()) if known else None})
 known=bool(issued and events);current={'closed':sum(r['state']=='closed' for r in issued) if known else None,'overdue':sum(r['state']!='closed' and r['deadline']<day.isoformat() for r in issued) if known else None,'awaiting':sum(r['state']!='closed' and r['deadline']>=day.isoformat() for r in issued) if known else None,'draft':sum(r['state']=='draft' for r in rows)}
 return {'period':period,'as_of':day.isoformat(),'coverage':'partial' if known else 'unknown','basis':'Подтверждённые события Part6; учебный охват назначенных поручений, отсутствие отчёта не означает неисполнение','known_tasks':len(issued),'current':current,'series':series,'local_only':True}

def get(c,u,path,q):
 c.execute('SAVEPOINT g12_exec_read')
 try:
  if not enabled():fail(403,'Режим недоступен')
  u=actor(c,u)
  if path==BASE+'/orders' or path.startswith(BASE+'/orders/'):return orders_get(c,u,path,q)
  if path==BASE+'/performance':doc.exact(q,set(),{'period'});return 200,performance(c,u,int(task.param(q,'period','30')))
  if path==BASE:
   doc.exact(q,set(),{'organ','state','kind','q','limit','offset'});limit=int(task.param(q,'limit','25'));offset=int(task.param(q,'offset','0'));needle=task.param(q,'q').casefold()
   if not 1<=limit<=100 or offset<0 or len(needle)>300:raise ValueError('Фильтр')
   scope,args=execution_scope(c,u);where=[scope]
   for key in ('organ','state','kind'):
    v=task.param(q,key)
    if v:where.append('r.'+key+'=:'+key);args[key]=v
   if needle:
    # Python Unicode casefold registered as a deterministic read-only SQL function.
    c.create_function('g12_fold',1,lambda v:(v or '').casefold(),deterministic=True);args['needle']=needle
    # Only currently scoped governance actor can search original decision text;
    # ordinary participants can search their explicitly assigned task descriptions.
    gov_scope=scope.split(' OR r.id IN (SELECT value FROM json_each(:participants))')[0]+')' if ':participants' in scope and ' OR r.id IN' in scope else scope if ':participants' not in scope else '0'
    where.append('((' + gov_scope + ") AND instr(g12_fold(r.title||' '||r.body),:needle)>0 OR EXISTS(SELECT 1 FROM business_tasks6 t WHERE t.id=r.task_id AND instr(g12_fold(t.description),:needle)>0))")
   sql=' FROM governance12_task_drafts r WHERE '+' AND '.join('('+x+')' for x in where);total=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
   rows=[dict(x)|{k:json.loads(x[k]) if x[k] else None for k in ('source_ref','owner','issuer','executor','controller')} for x in c.execute('SELECT r.*'+sql+' ORDER BY r.id DESC LIMIT :limit OFFSET :offset',args|{'limit':limit,'offset':offset})]
   context=page_projection_context(c,u,rows) if rows else {}
   return 200,{'items':[projection(c,u,r,page=context[r['id']]) for r in rows],'total':total,'limit':limit,'offset':offset,'local_only':True}
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,18})',path)
  if not m or q:fail(404,'Не найдено')
  return 200,projection(c,u,scoped(c,u,int(m[1])),True)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError):return 400,{'error':'Некорректный запрос или недоступный профиль'}
 finally:c.execute('RELEASE g12_exec_read')
def post(c,u,path,d):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT g12_exec_write')
 try:
  u=actor(c,u)
  if path==BASE+'/orders' or path.startswith(BASE+'/orders/'):
   out=orders_post(c,u,path,d);c.execute('RELEASE g12_exec_write');return out
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,18})/action',path)
  if not m:fail(404,'Не найдено')
  r=perform(c,u,scoped(c,u,int(m[1])),d);out=projection(c,u,r,True);c.execute('RELEASE g12_exec_write');return 200,out
 except Exception as e:
  c.execute('ROLLBACK TO g12_exec_write');c.execute('RELEASE g12_exec_write')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Версия или связь изменилась'}
  if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError)):return 400,{'error':'Некорректный запрос или недоступный профиль'}
  raise

# Independent non-collegiate documentary registration (no votes, no electronic signature).
OFFICER_BASE=10**12
OFFICER_ROLES={('president','owner'):{'president'},('president','secretary'):{'council_secretary'},('director','owner'):{'director'},('director','secretary'):{'exec_secretary'},('director','deputy'):{'first_deputy'}}
def seed_officer(c,login,role,organ,function,start=None,end=None,basis='Учебное подтверждённое назначение'):
 a=access.active_account(c,login)
 if not a or a['role']!=role or role not in OFFICER_ROLES.get((organ,function),set()):fail(403,'Недопустимая функция органа')
 person_key(c,{'login':login,'role':role});st=access.stamp(start) if start else now();en=access.stamp(end) if end else access.future()
 if st>=en:raise ValueError('Период назначения')
 return c.execute('INSERT INTO g12_officer_grants(login,role,organ,function,start,end,basis) VALUES(?,?,?,?,?,?,?)',(login,role,organ,function,st,en,doc.text(basis,'основание',2000))).lastrowid
def officer_can(c,u,organ,functions):
 if not table(c,'g12_officer_grants') or not access.active_account(c,u['login']) or not base_president(c,u):return False
 t=now();return any(x['function'] in functions and u['role'] in OFFICER_ROLES.get((organ,x['function']),set()) for x in c.execute('SELECT function FROM g12_officer_grants WHERE login=? AND role=? AND organ=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],u['role'],organ,t,t)))
def officer_read(c,u,organ):
 if organ not in {'president','director'} or not access.active_account(c,u['login']):return False
 if u['role']=='president':return base_president(c,u)
 return officer_can(c,u,organ,{'owner','secretary','deputy'})
def extra_roles(c,login):
 a=access.active_account(c,login)
 if not enabled() or not a or a['role']=='president':return set()
 u={'login':login,'role':a['role']};return {a['role']} if any(officer_can(c,u,o,{'owner','secretary','deputy'}) for o in ('president','director')) else set()
def order_raw(c,id):
 r=c.execute('SELECT * FROM g12_officer_records WHERE id=?',(id,)).fetchone()
 if not r:fail(404,'Документ недоступен')
 q=dict(r)
 for k in ('points','creator','owner'):q[k]=json.loads(q[k]) if q[k] else None
 return q
def officer_evidence(c,r,phase,u,v,reason):
 import base64
 doc.exact(v,{'name','mime','content_b64'});name=doc.text(v['name'],'файл',120);b=v['content_b64'];mime=v['mime']
 if not isinstance(b,str) or len(b)>(doc.MAX_FILE+2)//3*4:raise ValueError('Размер файла')
 blob=base64.b64decode(b,validate=True)
 if not 0<len(blob)<=doc.MAX_FILE:raise ValueError('Размер файла')
 doc.verify_file(name,mime,blob);c.execute('INSERT INTO g12_officer_evidence(record_id,phase,name,mime,content,size,sha256,actor,person_key,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(r['id'],phase,name,mime,blob,len(blob),hashlib.sha256(blob).hexdigest(),j(u),person_key(c,u),now(),reason))
def officer_manifest(c,r):
 files=[]
 for x in c.execute('SELECT * FROM g12_officer_evidence WHERE record_id=? ORDER BY id',(r['id'],)):
  if len(x['content'])!=x['size'] or hashlib.sha256(x['content']).hexdigest()!=x['sha256']:fail(409,'Нарушена целостность учебного документа')
  files.append({k:x[k] for k in ('id','phase','name','size','sha256','actor','person_key','stamp','reason')})
 return {'id':r['id'],'organ':r['organ'],'number':r['number'],'title':r['title'],'meeting_date':r['meeting_date'],'record_type':r['record_type'],'version':r['version'],'points':r['points'],'creator':r['creator'],'creator_person':r['creator_person'],'owner':r['owner'],'owner_person':r['owner_person'],'registered_at':r['registered_at'],'files':files}
def noncollegiate_snapshot(c,id,version,sha):
 r=order_raw(c,id)
 if r['state']!='registered' or r['version']!=version or r['sha256']!=sha:fail(409,'Не подтверждена версия документа')
 m=officer_manifest(c,r);expected={'external','register'} if r['organ']=='president' else {'external','review','register'}
 if digest(m)!=sha or {x['phase'] for x in m['files']}!=expected or len({x['person_key'] for x in m['files']})!=len(expected):fail(409,'Не подтверждены независимые документарные стадии')
 return {'id':id,'version':version,'organ':r['organ'],'kind':'president_instruction' if r['organ']=='president' else r['record_type'],'number':r['number'],'record_id':id,'meeting_id':None,'sha256':sha,'registered_at':r['registered_at'],'points':r['points'],'owner':r['owner'],'owner_person':r['owner_person']}
def order_view(c,u,r):
 if not officer_read(c,u,r['organ']):fail(404,'Документ недоступен')
 a={k:r[k] for k in ('id','organ','number','title','meeting_date','record_type','points','state','version','created','registered_at','sha256')};a['local_only']=True;a['capabilities']={'review':r['organ']=='director' and r['state']=='draft' and officer_can(c,u,'director',{'deputy'}),'register':r['state']=='draft' and r['organ']=='president' and officer_can(c,u,'president',{'secretary'}) or r['state']=='reviewed' and r['organ']=='director' and officer_can(c,u,'director',{'owner'})};a['evidence']=[{k:x[k] for k in ('id','phase','name','size','sha256','stamp')} for x in officer_manifest(c,r)['files']];return a
def orders_get(c,u,path,q):
 if path==BASE+'/orders':
  doc.exact(q,set(),{'limit','offset','organ'});limit=int(task.param(q,'limit','25'));offset=int(task.param(q,'offset','0'));org=task.param(q,'organ')
  if not 1<=limit<=100 or offset<0:raise ValueError('Страница')
  organs=[o for o in ('president','director') if (not org or o==org) and officer_read(c,u,o)];args=(j(organs),);sql=' FROM g12_officer_records WHERE organ IN (SELECT value FROM json_each(?))';count=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0];return 200,{'items':[order_view(c,u,order_raw(c,x['id'])) for x in c.execute('SELECT id'+sql+' ORDER BY id DESC LIMIT ? OFFSET ?',(*args,limit,offset))],'total':count,'limit':limit,'offset':offset,'local_only':True,'can_create':any(officer_can(c,u,o,{'owner'} if o=='president' else {'secretary'}) for o in organs)}
 m=re.fullmatch(BASE+r'/orders/([1-9][0-9]{0,18})',path)
 if not m or q:fail(404,'Документ недоступен')
 return 200,order_view(c,u,order_raw(c,int(m[1])))
def orders_post(c,u,path,d):
 if path==BASE+'/orders':
  doc.exact(d,{'organ','title','number','meeting_date','points','evidence','reason'},{'record_type'});o=d['organ'];typ=d.get('record_type','instruction' if o=='president' else 'weekly_meeting')
  if typ not in ({'instruction'} if o=='president' else {'weekly_meeting','monthly_meeting','quarterly_report'}):raise ValueError('Вид документа')
  if o not in {'president','director'} or not officer_can(c,u,o,{'owner'} if o=='president' else {'secretary'}):fail(403,'Нет назначения создания документа')
  day=doc.date(d['meeting_date']);reason=doc.text(d['reason'],'основание',2000)
  if day>dt.date.today().isoformat():fail(409,'Документарная запись возможна только после состоявшегося события')
  if not isinstance(d['points'],list) or not 1<=len(d['points'])<=100:raise ValueError('Пункты')
  id=c.execute('SELECT COALESCE(MAX(id),?)+1 FROM g12_officer_records',(OFFICER_BASE,)).fetchone()[0];points=[]
  for n,p in enumerate(d['points'],1):
   doc.exact(p,{'title','body','kind','requires_execution','source_ref','source_version','source_sha256'})
   if p['kind'] not in {'instruction','information'} or type(p['requires_execution']) is not bool or p['requires_execution']!=(p['kind']=='instruction'):fail(403,'Оперативный документ не заменяет профильное решение компетентного органа')
   if p['source_ref'] is not None:
    import governance12_record as rec
    if not rec.native_read(c,u,p['source_ref']):fail(404,'Предметный источник недоступен')
    verify_source(c,p)
   elif p['source_version'] is not None or p['source_sha256'] is not None or p['kind']=='profile_handoff':raise ValueError('Источник')
   points.append({'id':id*100+n,'decision_id':id,'ordinal':n,'title':doc.text(p['title'],'пункт',500),'body':doc.text(p['body'],'решение',8000),'kind':p['kind'],'requires_execution':p['requires_execution'],'source_ref':p['source_ref'],'source_version':p['source_version'],'source_sha256':p['source_sha256']})
  pk=person_key(c,u);stamp=now();c.execute("INSERT INTO g12_officer_records(id,organ,number,title,meeting_date,record_type,points,creator,creator_person,owner,owner_person,state,version,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,'draft',1,?)",(id,o,doc.text(d['number'],'номер',100),doc.text(d['title'],'тема',500),day,typ,j(points),j(u),pk,j(u) if o=='president' else None,pk if o=='president' else None,stamp));r=order_raw(c,id);officer_evidence(c,r,'external',u,d['evidence'],reason);return 201,order_view(c,u,r)
 m=re.fullmatch(BASE+r'/orders/([1-9][0-9]{0,18})/action',path)
 if not m:fail(404,'Документ недоступен')
 doc.exact(d,{'action','version','reason','evidence'});r=order_raw(c,int(m[1]));order_view(c,u,r);reason=doc.text(d['reason'],'основание',2000);a=d['action'];o=r['organ'];pk=person_key(c,u)
 if r['version']!=d['version']:fail(409,'Версия изменилась')
 if a=='review' and o=='director' and r['state']=='draft':
  if not officer_can(c,u,o,{'deputy'}) or pk==r['creator_person']:fail(403,'Нужна независимая сверка первого заместителя')
  officer_evidence(c,r,'review',u,d['evidence'],reason);c.execute("UPDATE g12_officer_records SET state='reviewed',version=version+1 WHERE id=? AND version=?",(r['id'],r['version']));return 200,order_view(c,u,order_raw(c,r['id']))
 if a!='register' or r['state']!=('draft' if o=='president' else 'reviewed'):fail(409,'Неверный этап регистрации')
 if not officer_can(c,u,o,{'secretary'} if o=='president' else {'owner'}) or pk in {x['person_key'] for x in officer_manifest(c,r)['files']}:fail(403,'Нужно независимое компетентное удостоверение')
 for p in r['points']:
  if p['source_ref'] is not None:verify_source(c,p)
 officer_evidence(c,r,'register',u,d['evidence'],reason);c.execute("UPDATE g12_officer_records SET owner=?,owner_person=?,state='registered',version=version+1,registered_at=? WHERE id=? AND version=?",(j(r['owner'] or u),r['owner_person'] or pk,now(),r['id'],r['version']));r=order_raw(c,r['id']);sha=digest(officer_manifest(c,r));c.execute('UPDATE g12_officer_records SET sha256=? WHERE id=?',(sha,r['id']));on_decision_registered(c,r['id'],r['version'],sha);return 200,order_view(c,u,order_raw(c,r['id']))

def seed_training(c,credentials):
 """New synthetic officer accounts, explicit grants and separate documentary samples."""
 import portal,secrets,base64
 prior={x['label']:x for x in credentials};new=[];until=access.future(3650)
 def existing(label):
  x=prior[label];return {k:x[k] for k in ('login','role')}
 def account(label,role):
  login='training-'+role+'-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)));c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?)',(login,label,'Учебный исполнительный орган',label));new.append({'label':label,'role':role,'login':login,'password':password});return {'login':login,'role':role}
 pres=existing('Президент');sec=existing('Секретарь Совета');gd=existing('Генеральный директор — дела членства');dep=account('Первый заместитель ГД — учебные совещания','first_deputy');gs=account('Секретарь исполнительного органа — учебные совещания','exec_secretary');ex=existing('АПУ А');ctl=existing('КАУ А — второй проверяющий')
 for u in (pres,sec,gd,dep,gs,ex,ctl):
  if not c.execute('SELECT 1 FROM g12_people WHERE login=?',(u['login'],)).fetchone():seed_person(c,u['login'],'g12-person-'+u['login'])
 for u,o,f in [(pres,'president','owner'),(sec,'president','secretary'),(gd,'director','owner'),(dep,'director','deputy'),(gs,'director','secretary')]:seed_officer(c,u['login'],u['role'],o,f,end=until)
 authority_r.seed(c,ex['login'],ex['role'],'tasks_issue','process',ex['role'],end=until,basis='Учебное поручение органа управления')
 authority_r.seed(c,ctl['login'],ctl['role'],'regulated_execute','process',ctl['role'],end=until,basis='Учебный независимый контролёр органа управления')
 def evidence(label):return {'name':label+'.txt','mime':'text/plain','content_b64':base64.b64encode(('Синтетическое учебное доказательство '+label).encode()).decode()}
 def create(u,o,title,num):
  body={'organ':o,'title':title,'number':num,'meeting_date':dt.date.today().isoformat(),'points':[{'title':'Учебное поручение — сверка материалов','body':'Проверить вымышленную комплектность и сообщить результат','kind':'instruction','requires_execution':True,'source_ref':None,'source_version':None,'source_sha256':None}],'evidence':evidence(num+'-external'),'reason':'Учебная фиксация внешнего бумажного события; не юридическое решение'}
  st,r=orders_post(c,u,BASE+'/orders',body)
  if st!=201:raise RuntimeError('Не создан учебный документ')
  return r
 def confirm(u,r,a):return orders_post(c,u,BASE+'/orders/'+str(r['id'])+'/action',{'action':a,'version':r['version'],'reason':'Учебная независимая фиксация','evidence':evidence(r['number']+'-'+a)})[1]
 p=confirm(sec,create(pres,'president','Учебное отдельное поручение Президента','P12-PRES-01'),'register')
 g=confirm(gd,confirm(dep,create(gs,'director','Учебное еженедельное совещание ГД','P12-GD-01'),'review'),'register')
 # One draft remains untouched, one is explicitly assigned by its competent owner.
 rid=c.execute('SELECT id FROM governance12_task_drafts WHERE decision_id=?',(p['id'],)).fetchone()[0]
 assign(c,pres,raw(c,rid),{'executor':ex,'controller':ctl,'deadline':(dt.date.today()+dt.timedelta(days=7)).isoformat(),'description':'Сверить учебный комплект'},'Ручное учебное назначение Президентом')
 return new
