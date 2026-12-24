"""Part10 local disciplinary register. No voting, sanctions, external communications or register mutation."""
import os,datetime as dt,calendar,hashlib,json,re,base64,binascii,sqlite3
import app,access,documents6 as doc,membership7_access as mem,control9_acts as acts,control9_schedule as schedule,control9_findings as findings
from organization import Reject,fail,now,j
from domain_text import register_casefold
BASE='/api/discipline10/cases'
FUNCTIONS={'dk_chair':'dk','dk_secretary':'dk','dk_member':'dk','dk_participant':'dk_participant','dk_council_member':'council','dk_council_secretary':'council_secretary'}
KINDS={'court','government','complaint','finance','kk'}
OUTCOMES={'apply','refuse','extend','remove','terminate','recommend_exclusion'}
MEASURES={'prescription','warning','fine','suspension','recommend_exclusion'}
CALENDAR='Учебный календарь Пн–Пт без праздников, UTC; источники/коллизии подлежат правовой сверке'
MAX_FILE=256*1024

def enabled():return os.environ.get('GUILD_PART10')=='1'
def today():return dt.datetime.now(dt.timezone.utc).date()
def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()
def txt(x,k='поле',n=3000):return doc.text(x,k,n,True)
def date(x):return dt.date.fromisoformat(doc.date(x))
def day(x):return date(x).isoformat()
def workdays(d,n):
 while n:
  d+=dt.timedelta(days=1)
  if d.weekday()<5:n-=1
 return d.isoformat()
def month(d):
 y=d.year+(d.month==12);m=d.month%12+1;return d.replace(year=y,month=m,day=min(calendar.monthrange(y,m)[1],d.day)).isoformat()
def current(c,org):
 r=mem.current(c,org);return r['episode'] if r and mem.member_active(c,org) else None

def init():
 with app.connect() as c:c.executescript("""
 CREATE TABLE IF NOT EXISTS dk10_people(login TEXT PRIMARY KEY REFERENCES accounts(login),person_key TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS dk10_participant_rights(mandate_id INTEGER NOT NULL REFERENCES dk10_mandates(id),action TEXT NOT NULL,PRIMARY KEY(mandate_id,action));
 CREATE TABLE IF NOT EXISTS dk10_mandates(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,function TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,stamp TEXT NOT NULL,revoked_at TEXT);
 CREATE INDEX IF NOT EXISTS dk10_mandates_lookup ON dk10_mandates(login,role,start,end,revoked_at);
 CREATE TABLE IF NOT EXISTS dk10_conflicts(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),organization INTEGER NOT NULL REFERENCES entries(id),status TEXT NOT NULL,reviewer TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS dk10_conflict_lookup ON dk10_conflicts(login,organization,start,id);
 CREATE TABLE IF NOT EXISTS dk10_cases(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),episode INTEGER,kind TEXT NOT NULL,subject TEXT NOT NULL,source TEXT NOT NULL,source_sha256 TEXT NOT NULL,handoff_id INTEGER UNIQUE,creator TEXT NOT NULL,recipient TEXT,created TEXT NOT NULL,updated TEXT NOT NULL,received_at TEXT,receipt_ref TEXT,intake_state TEXT NOT NULL,decision_state TEXT NOT NULL,execution_state TEXT NOT NULL,appeal_state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL DEFAULT 0,meeting_date TEXT,agenda TEXT,notice TEXT,decision_id INTEGER,decision_delivery TEXT,kk_request TEXT,kk_result TEXT,execution_record TEXT,council_package TEXT,council_receipt TEXT,council_result TEXT);
 CREATE INDEX IF NOT EXISTS dk10_cases_org ON dk10_cases(organization,episode,id);
 CREATE INDEX IF NOT EXISTS dk10_cases_recipient ON dk10_cases(recipient,organization,episode,id);
 CREATE TABLE IF NOT EXISTS dk10_evidence(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES dk10_cases(id),purpose TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL);
 CREATE INDEX IF NOT EXISTS dk10_evidence_scope ON dk10_evidence(case_id,id);
 CREATE TABLE IF NOT EXISTS dk10_materials(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES dk10_cases(id),kind TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,body TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES dk10_evidence(id),snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,late INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS dk10_materials_case ON dk10_materials(case_id,id);
 CREATE TABLE IF NOT EXISTS dk10_decisions(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES dk10_cases(id),revision INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,confirmed_by TEXT,confirmed_at TEXT,confirm_evidence INTEGER REFERENCES dk10_evidence(id),UNIQUE(case_id,revision));
 CREATE INDEX IF NOT EXISTS dk10_decisions_case ON dk10_decisions(case_id,id);
 CREATE TABLE IF NOT EXISTS dk10_events(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES dk10_cases(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(case_id,version));
 """)
def raw(c,id):
 r=c.execute('SELECT * FROM dk10_cases WHERE id=?',(id,)).fetchone();return dict(r) if r else None
def active(c,u):
 a=access.active_account(c,u.get('login','')) if u else None
 return bool(a and a['role']==u.get('role'))
def person(c,u):
 z=c.execute('SELECT person_key FROM dk10_people WHERE login=?',(u['login'],)).fetchone()
 if not z:fail(403,'Учебная личность не подтверждена')
 return z['person_key']
PARTICIPANT_ACTIONS={'submit_material','submit_remediation','submit_extension','submit_appeal'}
def seed_mandate(c,login,role,function,scope_kind,scope_id,start=None,end=None,basis='Учебное назначение ДК',person_key=None,participant_actions=None):
 if FUNCTIONS.get(function)!=role or not active(c,{'login':login,'role':role}):fail(403,'Недопустимое назначение')
 if scope_kind=='organization':ok=access.target_exists(c,'organization',scope_id) and function!='dk_participant'
 elif scope_kind=='case':ok=type(scope_id) is int and raw(c,scope_id) is not None
 elif scope_kind=='process':ok=scope_id=='discipline10' and function in {'dk_chair','dk_secretary','dk_member'}
 else:ok=False
 if not ok:fail(403,'Область назначения')
 st=access.stamp(start) if start else now();en=access.stamp(end) if end else access.future()
 if st>=en:raise ValueError('Срок назначения')
 rights=set(participant_actions or [])
 if rights-PARTICIPANT_ACTIONS or rights and function!='dk_participant':fail(403,'Недопустимый набор действий участника')
 old=c.execute('SELECT person_key FROM dk10_people WHERE login=?',(login,)).fetchone()
 key=txt(person_key or (old['person_key'] if old else login),'учебная личность',200)
 if old and old['person_key']!=key:fail(409,'Учебная личность уже определена')
 c.execute('INSERT OR IGNORE INTO dk10_people(login,person_key) VALUES(?,?)',(login,key))
 id=c.execute('INSERT INTO dk10_mandates(login,role,function,scope_kind,scope_id,start,end,basis,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(login,role,function,scope_kind,scope_id,st,en,txt(basis),now())).lastrowid
 c.executemany('INSERT INTO dk10_participant_rights(mandate_id,action) VALUES(?,?)',[(id,a) for a in sorted(rights)])
 return id
def mandates(c,u,at=None):
 if not active(c,u):return []
 t=at or now()
 return [dict(z) for z in c.execute('SELECT * FROM dk10_mandates WHERE login=? AND role=? AND start<=? AND end>? AND (revoked_at IS NULL OR revoked_at>?)',(u['login'],u['role'],t,t,t))]
def extra_roles(c,login):
 if not enabled():return set()
 a=access.active_account(c,login)
 return {a['role']} if a and a['role'] in set(FUNCTIONS.values()) and mandates(c,dict(a)) else set()
def scope(c,u,fn,org=None,id=None,at=None):
 return FUNCTIONS.get(fn)==u.get('role') and any(z['function']==fn and (z['scope_kind']=='process' and z['scope_id']=='discipline10' or z['scope_kind']=='organization' and z['scope_id']==org or z['scope_kind']=='case' and z['scope_id']==id) for z in mandates(c,u,at))
def seed_conflict(c,login,organization,status,reviewer,start=None,end=None,reason='Учебная проверка независимости'):
 if login==reviewer or status not in {'clear','declared_conflict','unknown','revoked'} or not access.active_account(c,login) or not access.active_account(c,reviewer) or not access.target_exists(c,'organization',organization):fail(403,'Проверка независимости')
 if c.execute('SELECT 1 FROM dk10_people a JOIN dk10_people b ON a.person_key=b.person_key WHERE a.login=? AND b.login=?',(login,reviewer)).fetchone():fail(403,'Нужна независимая проверка личности')
 st=access.stamp(start) if start else now();en=access.stamp(end) if end else access.future()
 if st>=en:raise ValueError('Срок')
 return c.execute('INSERT INTO dk10_conflicts(login,organization,status,reviewer,start,end,reason,stamp) VALUES(?,?,?,?,?,?,?,?)',(login,organization,status,reviewer,st,en,txt(reason),now())).lastrowid
def clear(c,u,org,at=None):
 t=at or now();z=c.execute('SELECT status,end FROM dk10_conflicts WHERE login=? AND organization=? AND start<=? ORDER BY id DESC LIMIT 1',(u['login'],org,t)).fetchone()
 return bool(z and z['status']=='clear' and z['end']>t)
def actor(c,u):
 if not u:fail(401,'Войдите')
 if not active(c,u) or not (u['role'] in {'member','president','cc'} and access.has_role(c,u) or u['role']=='cc' and schedule.live_account(c,u) or mandates(c,u)):fail(403,'Роль недоступна')
 return {'login':u['login'],'role':u['role']}
def participant(c,u,r,write=False,action=None):
 if u['role']=='member':return r['recipient']==u['login'] and current(c,r['organization'])==r['episode'] and mem.member_can(c,u,r['organization'],'documents',write)
 if u['role']!='dk_participant' or not scope(c,u,'dk_participant',r['organization'],r['id']):return False
 if not write:return True
 if action not in PARTICIPANT_ACTIONS:return False
 ids=[z['id'] for z in mandates(c,u) if z['function']=='dk_participant' and z['scope_kind']=='case' and z['scope_id']==r['id']]
 return bool(c.execute('SELECT 1 FROM dk10_participant_rights WHERE mandate_id IN (SELECT value FROM json_each(?)) AND action=?',(j(ids),action)).fetchone())
def fn(c,u,r,kind):
 return scope(c,u,kind,r['organization'],r['id']) and (kind not in {'dk_chair','dk_member','dk_council_member'} or clear(c,u,r['organization']))
def _kk_source_id(source_text,source_sha,request_text,handoff_id):
 """Точная привязка поручения КК к исходной описи; при повреждении — отказ."""
 try:
  origin=json.loads(source_text);link=json.loads(request_text)
  inspection=origin['inspection_id']
  if digest(origin)!=source_sha or type(inspection) is not int or inspection<1 or type(handoff_id) is not int or origin['handoff_id']!=handoff_id:return None
  original_ids=[f['id'] for f in origin['packet']['current_findings']['findings']]
  if not original_ids or link['inspection_id']!=inspection or link['finding_ids']!=original_ids:return None
  return inspection
 except (ValueError,TypeError,KeyError,AttributeError):return None

def kk_allowed(c,u,r):
 if u['role']!='cc' or r.get('kind')!='kk' or not r.get('kk_request'):return False
 inspection=_kk_source_id(r['source'],r['source_sha256'],r['kk_request'],r['handoff_id'])
 if inspection is None:return False
 # Связь подтверждается также реальным актом и эпизодом, а не произвольным
 # ID доступной проверки из JSON. Тот же барьер используется в списке ниже.
 bound=c.execute("SELECT 1 FROM act_handoffs9 h JOIN acts9 a ON a.id=h.act_id JOIN control9_inspections i ON i.id=a.inspection_id WHERE h.id=? AND a.inspection_id=? AND a.organization=? AND i.organization=a.organization AND i.membership_episode IS ?",(r['handoff_id'],inspection,r['organization'],r['episode'])).fetchone()
 return bool(bound and schedule.can_inspection(c,u,inspection,'finding_close'))
def read(c,u,r):
 if not r:return False
 if u['role']=='president':return access.has_role(c,u)
 if u['role'] in {'member','dk_participant'}:return bool(r['public_version'] and participant(c,u,r))
 if u['role']=='cc':return kk_allowed(c,u,r)
 if u['role'] in {'council','council_secretary'} and not r['council_package']:return False
 return any(fn(c,u,r,x) for x in FUNCTIONS if x!='dk_participant')
def source(r):
 s=json.loads(r['source'])
 if digest(s)!=r['source_sha256']:fail(409,'Нарушена целостность основания')
 return s
def packet(c,id,verify=True):
 row=c.execute('SELECT h.*,a.organization,a.inspection_id,a.revision act_revision,a.committee_outcome,a.committee_record,a.objection_version,i.membership_episode FROM act_handoffs9 h JOIN acts9 a ON a.id=h.act_id JOIN control9_inspections i ON i.id=a.inspection_id WHERE h.id=?',(id,)).fetchone()
 if not row or row['state']!='ready' or row['revision']!=row['act_revision'] or row['review_round']!=row['objection_version'] or row['committee_outcome']!='handoff':fail(409,'Пакет КК не готов или устарел')
 p=json.loads(row['payload'])
 if digest(p)!=row['sha256'] or p['destination']!='dk' or p['local_only'] is not True or p['act_id']!=row['act_id'] or p['revision']!=row['revision']:fail(409,'Нарушена целостность пакета КК')
 if verify:
  a=acts.raw(c,row['act_id']);snap,sha=acts.version_row(c,a)
  if p['act']!=snap or p['act_sha256']!=sha or p['committee']!=json.loads(row['committee_record']) or p['inventory']!=acts.proof_rows(c,a):fail(409,'Версия акта/описи изменилась')
  if not p['current_findings']['findings'] or p['current_findings']['sha256']!=digest(p['current_findings']['findings']):fail(409,'Некорректные замечания пакета')
  for f in p['current_findings']['findings']:
   live=findings.raw(c,f['id'])
   if not live or live['organization']!=row['organization'] or live['version']!=f['version']:fail(409,'Версия замечания изменилась')
   pp=findings.sealed_evidence(c,live,json.loads(live['verification_evidence']),'observation')
   if not all(any(z['id']==x['id'] and z['sha256']==x['sha256'] for z in pp) for x in f['evidence']):fail(409,'Доказательство замечания изменилось')
   findings.source_rows(c,live,True)
 return dict(row),p
def record(c,u,r,a,reason,details):
 c.execute('INSERT INTO dk10_events(case_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],a,j(u),now(),reason,j(details)))
def new_case(c,u,org,episode,kind,subject,s,handoff=None):
 at=now();id=c.execute("INSERT INTO dk10_cases(organization,episode,kind,subject,source,source_sha256,handoff_id,creator,created,updated,intake_state,decision_state,execution_state,appeal_state,version) VALUES(?,?,?,?,?,?,?,?,?,?,'draft','none','none','none',1)",(org,episode,kind,subject,j(s),digest(s),handoff,j(u),at,at)).lastrowid
 return raw(c,id)
def sync_ready(c):
 """Trusted hook only, no receipt, no external/send state mutation."""
 if not enabled():return 0
 count=0
 for z in c.execute("SELECT h.id FROM act_handoffs9 h WHERE h.state='ready' AND NOT EXISTS(SELECT 1 FROM dk10_cases d WHERE d.handoff_id=h.id) ORDER BY h.id").fetchall():
  try:row,p=packet(c,z['id'],False)
  except (Reject,ValueError,TypeError,KeyError):continue
  u={'login':'system-local','role':'system'};r=new_case(c,u,row['organization'],row['membership_episode'],'kk','Материалы КК · акт №'+str(row['act_id']),{'handoff_id':row['id'],'handoff_sha256':row['sha256'],'packet':p,'inspection_id':row['inspection_id']},row['id'])
  record(c,u,r,'draft_from_kk','Автоматический учебный черновик, не получение',{'handoff_id':row['id']});count+=1
 return count
def file(c,r,id):
 z=c.execute('SELECT * FROM dk10_evidence WHERE case_id=? AND id=?',(r['id'],id)).fetchone()
 if not z:fail(404,'Файл недоступен')
 if len(z['content'])!=z['size'] or hashlib.sha256(z['content']).hexdigest()!=z['sha256']:fail(409,'Нарушена целостность файла')
 return z
def proof(c,u,r,p,d):
 doc.exact(d,{'name','mime','content_b64'});name=txt(d['name'],'файл',120);mime=d['mime'];b=d['content_b64']
 if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
 data=base64.b64decode(b,validate=True)
 if not 0<len(data)<=MAX_FILE or mime not in {'text/plain','application/pdf'}:raise ValueError('Учебный TXT/PDF')
 doc.verify_file(name,mime,data);sha=hashlib.sha256(data).hexdigest();id=c.execute('INSERT INTO dk10_evidence(case_id,purpose,actor,stamp,name,mime,size,sha256,content) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],p,j(u),now(),name,mime,len(data),sha,data)).lastrowid
 return {k:v for k,v in [('id',id),('name',name),('size',len(data)),('sha256',sha)]}
def verify_proof(c,r,meta):
 z=file(c,r,meta['id'])
 if any(z[k]!=meta[k] for k in ('sha256','size','name')):fail(409,'Опись файла изменилась')
 return z
def finance_source(c,id,org,episode):
 import finance11_obligations as ob
 z=c.execute("SELECT a.*,v.reviewer,v.reviewed_at FROM f11_member_acts a JOIN f11_ob_reviews v ON v.entity='member-act' AND v.item_id=a.id AND v.state='confirmed' WHERE a.id=? AND a.org_id=? AND a.episode=?",(id,org,episode)).fetchone()
 if not z:fail(404,'Финансовый акт недоступен')
 actual=ob.member_act_snapshot(c,{'login':z['reviewer'],'role':'finance_chief'},z['account_id'],org,episode,z['as_of'])
 if digest(actual)!=z['snapshot_sha256'] or j(actual)!=z['snapshot'] or not any(x['overdue_signal'] for x in actual['items']):fail(409,'Нет актуального подтверждения расчётов')
 ob.evidence(c,z['account_id'],z['evidence_id'],{'reconciliation','manual_document'})
 return {'finance_act_id':id,'snapshot_sha256':z['snapshot_sha256'],'snapshot':actual,'debt_confirmed':False,'reviewer':z['reviewer'],'as_of':z['as_of']}
def create(c,u,d):
 doc.exact(d,{'organization','kind','subject','reference','effective_date','evidence','reason'},{'finance_act_id'})
 org=doc.ident(d['organization']);kind=d['kind'];episode=current(c,org)
 if not scope(c,u,'dk_secretary',org) or not access.target_exists(c,'organization',org):fail(404,'Область недоступна')
 if kind not in KINDS-{'kk'} or date(d['effective_date'])>today():raise ValueError('Основание')
 s={'kind':kind,'reference':txt(d['reference']),'effective_date':day(d['effective_date']),'legal_fact_verified':False}
 if kind=='finance':
  if episode is None or 'finance_act_id' not in d:fail(409,'Нужен подтверждённый финансовый акт')
  s.update(finance_source(c,doc.ident(d['finance_act_id']),org,episode))
 elif 'finance_act_id' in d:raise ValueError('Основание')
 r=new_case(c,u,org,episode,kind,txt(d['subject'],'тема',500),s);s['evidence']=proof(c,u,r,'intake',d['evidence'])
 c.execute('UPDATE dk10_cases SET source=?,source_sha256=? WHERE id=?',(j(s),digest(s),r['id']));r=raw(c,r['id']);record(c,u,r,'manual_draft',txt(d['reason']),{'source_sha256':r['source_sha256']});return 201,detail(c,u,r)
def current_source(c,r):
 s=source(r)
 if r['kind']=='kk':
  row,p=packet(c,r['handoff_id'])
  if row['organization']!=r['organization'] or row['sha256']!=s['handoff_sha256'] or p!=s['packet']:fail(409,'Пакет изменился')
 else:
  verify_proof(c,r,s['evidence'])
  if r['kind']=='finance' and finance_source(c,s['finance_act_id'],r['organization'],r['episode'])!= {k:s[k] for k in ('finance_act_id','snapshot_sha256','snapshot','debt_confirmed','reviewer','as_of')}:fail(409,'Финансовый источник изменился')
 return s
def deadlines(r):
 if not r['received_at']:return {}
 d=date(r['received_at'][:10]);out={'chair_schedule_due':workdays(d,3),'decision_due':month(d),'kpi_30_days':(d+dt.timedelta(days=30)).isoformat()}
 if r['decision_delivery']:
  n=json.loads(r['decision_delivery']);out['appeal_due']=workdays(date(n['stamp'][:10]),5) if n['outcome']=='received' else None
 return out
def materials(c,r,u=None):
 out=[]
 for z in c.execute('SELECT * FROM dk10_materials WHERE case_id=? ORDER BY id',(r['id'],)):
  if u and u['role'] in {'member','dk_participant'} and json.loads(z['actor'])['login']!=u['login']:continue
  if u and u['role']=='cc' and z['kind']!='remediation':continue
  x=json.loads(z['snapshot'])
  if digest(x)!=z['sha256'] or x['kind']!=z['kind'] or x['text']!=z['body'] or x['actor']!=json.loads(z['actor']) or x['evidence']['id']!=z['evidence_id'] or bool(x['late'])!=bool(z['late']):fail(409,'Материал повреждён')
  out.append({'id':z['id'],'kind':z['kind'],'text':z['body'],'stamp':z['stamp'],'evidence':x['evidence'],'late':bool(z['late']),'term_index':x.get('term_index')})
 return out
def material(c,u,r,kind,body,e,late=False,term_index=None):
 p=proof(c,u,r,'material',e);snap={'kind':kind,'text':body,'actor':u,'evidence':p,'late':late,'term_index':term_index};id=c.execute('INSERT INTO dk10_materials(case_id,kind,actor,stamp,body,evidence_id,snapshot,sha256,late) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],kind,j(u),now(),body,p['id'],j(snap),digest(snap),int(late))).lastrowid;return {'material_id':id,'sha256':digest(snap),'late':late}
def decision(c,r,confirmed=False):
 if not r['decision_id']:return None
 z=c.execute('SELECT * FROM dk10_decisions WHERE case_id=? AND id=?',(r['id'],r['decision_id'])).fetchone()
 if not z:fail(409,'Версия решения отсутствует')
 s=json.loads(z['snapshot'])
 if digest(s)!=z['sha256']:fail(409,'Версия решения повреждена')
 if confirmed and not z['confirmed_by']:fail(409,'Нет независимого подтверждения записи')
 return dict(z),s
def public_decision(c,r):
 d=decision(c,r)
 if not d or r['decision_state']!='confirmed_local' or not r['decision_delivery'] or json.loads(r['decision_delivery'])['outcome']=='transmitted_local':return None
 z,s=d;return {k:s[k] for k in ('outcome','measure','terms','result','meeting_date','protocol')}|{'revision':z['revision'],'local_only':True}
def case_caps(c,u,r):
 sec=fn(c,u,r,'dk_secretary');chair=fn(c,u,r,'dk_chair');part=lambda a:participant(c,u,r,True,a) if u['role'] in {'member','dk_participant'} else False
 d=r['intake_state'];state=r['decision_state'];e=r['execution_state'];a=r['appeal_state']
 return {'register':sec and d=='draft','return_intake':sec and d=='draft','schedule_meeting':chair and d=='registered' and state in {'none','meeting'},'record_notice':sec and state=='meeting','submit_material':part('submit_material') and r['public_version']>0 and state in {'meeting','registered_external','confirmed_local'},'register_external_decision':sec and state=='meeting','confirm_record':chair and state=='registered_external','return_record':chair and state=='registered_external','record_decision_delivery':sec and state=='confirmed_local' and (not r['decision_delivery'] or json.loads(r['decision_delivery'])['outcome']=='transmitted_local'),'submit_remediation':part('submit_remediation') and e in {'open','reported','checking'},'submit_extension':part('submit_extension') and e in {'open','reported','checking'},'submit_appeal':part('submit_appeal') and bool(r['decision_delivery'] and json.loads(r['decision_delivery'])['outcome'] in {'received','refused'}) and a in {'none','returned'},'request_kk_recheck':chair and e=='reported' and r['kind']=='kk','record_kk_result':kk_allowed(c,u,r) and e=='checking','register_execution_result':sec and e=='verified','confirm_execution':chair and e in {'reported','checking','verified','recorded_external'},'prepare_council_handoff':chair and state=='confirmed_local' and not r['council_package'],'return_council_package':chair and bool(r['council_package']) and (not r['council_result'] or json.loads(r['council_result']).get('state')!='confirmed_local'),'register_council_receipt':fn(c,u,r,'dk_council_secretary') and bool(r['council_package']) and not r['council_receipt'],'register_council_result':fn(c,u,r,'dk_council_secretary') and bool(r['council_receipt']) and not r['council_result'],'confirm_council_result':os.environ.get('GUILD_PART12')!='1' and fn(c,u,r,'dk_council_member') and bool(r['council_result']) and json.loads(r['council_result']).get('state')=='recorded'}
def readiness(c,r):
 d=deadlines(r);return [{'item':'Основание и опись','state':'ready' if r['source_sha256'] else 'missing','owner':'Секретарь ДК','due':None},{'item':'Регистрация поступления','state':'ready' if r['received_at'] else 'missing','owner':'Секретарь ДК','due':None},{'item':'Повестка','state':'ready' if r['meeting_date'] else 'missing','owner':'Председатель ДК','due':d.get('chair_schedule_due')},{'item':'Подтверждённое уведомление','state':'ready' if r['notice'] and json.loads(r['notice'])['outcome'] in {'received','refused','absent'} else 'missing','owner':'Секретарь ДК','due':r['meeting_date']},{'item':'Запись внешнего решения','state':'ready' if r['decision_state']=='confirmed_local' else 'missing','owner':'Председатель и секретарь','due':d.get('decision_due')},{'item':'Вручение решения','state':'ready' if r['decision_delivery'] else 'missing','owner':'Секретарь ДК','due':None}]
def detail(c,u,r):
 source(r);public=u['role'] in {'member','dk_participant'};cc=u['role']=='cc'
 out={k:r[k] for k in ('id','organization','subject','kind','intake_state','decision_state','execution_state','appeal_state','received_at','meeting_date','agenda')}
 out['version']=r['public_version'] if public else r['version'];out['local_only']=True;out['calendar']=CALENDAR;out['due']=deadlines(r).get('decision_due');out['materials']=materials(c,r,u);out['capabilities']=case_caps(c,u,r)
 d=decision(c,r);out['decision']=public_decision(c,r) if public or cc else (d[1]|{'revision':d[0]['revision'],'sha256':d[0]['sha256'],'local_only':True} if d else None)
 notice=json.loads(r['notice']) if r['notice'] else None;out['notice']={k:notice[k] for k in ('outcome','stamp')} if public and notice else notice
 if public:
  out['decision_state']='delivered' if out['decision'] else 'awaiting_public_decision'
  if not r['notice']:out['meeting_date']=None;out['agenda']=None
  if not out['decision']:out['execution_state']='none';out['appeal_state']='none'
 out['requirements']=[{**x,'member_response':[m for m in out['materials'] if m['kind']=='remediation' and m.get('term_index')==n],'kk_result':json.loads(r['kk_result'])['state'] if r['kk_result'] else None} for n,x in enumerate((out['decision'] or {}).get('terms',[]))]
 if cc:
  k=json.loads(r['kk_request']);allowed_keys={'id','organization','subject','kind','execution_state','version','local_only','materials','requirements','capabilities'}
  return {x:out[x] for x in allowed_keys}|{'kk_request':{x:k[x] for x in ('inspection_id','finding_ids','comment','stamp')},'kk_result':{'state':json.loads(r['kk_result'])['state']} if r['kk_result'] else None}
 if public:out['timeline']=[{'action':'notice','stamp':notice['stamp']}] if notice else [];out['timeline'] += [{'action':m['kind'],'stamp':m['stamp']} for m in out['materials']]
 if not public and not cc:
  out.update(source=source(r),source_sha256=r['source_sha256'],readiness=readiness(c,r),timeline=[dict(z) for z in c.execute('SELECT version,action,stamp,actor,reason,details FROM dk10_events WHERE case_id=? ORDER BY version',(r['id'],))],history=[],deadlines=deadlines(r),council_package=json.loads(r['council_package']) if r['council_package'] else None,council_receipt=json.loads(r['council_receipt']) if r['council_receipt'] else None,council_result=json.loads(r['council_result']) if r['council_result'] else None,kk_request=json.loads(r['kk_request']) if r['kk_request'] else None,kk_result=json.loads(r['kk_result']) if r['kk_result'] else None,execution_record=json.loads(r['execution_record']) if r['execution_record'] else None)
 return out
def eligible_roster(c,r,at):
 # Entire local commission scope, distinct identities; secretary excluded.
 rows=c.execute("SELECT DISTINCT login FROM dk10_mandates WHERE role='dk' AND function IN ('dk_chair','dk_member') AND start<=? AND end>? AND (revoked_at IS NULL OR revoked_at>?) AND (scope_kind='process' AND scope_id='discipline10' OR scope_kind='organization' AND scope_id=? OR scope_kind='case' AND scope_id=?)",(at,at,at,r['organization'],r['id']))
 return {x['login'] for x in rows if active(c,{'login':x['login'],'role':'dk'})}
def verify_roster(c,r,s):
 date_=s['meeting_date'];at=access.stamp(date_+'T23:59:59+00:00') if date_<today().isoformat() else now();roster=s['roster'];expected=eligible_roster(c,r,at)
 if not isinstance(roster,list) or len(roster)<5 or len(roster)>100:fail(409,'Неполный состав ДК')
 seen=set();people=set();present=0;eligible=0
 for x in roster:
  doc.exact(x,{'login','present','recused'})
  login=x['login'];who={'login':login,'role':'dk'}
  if login in seen or login not in expected or type(x['present']) is not bool or type(x['recused']) is not bool:fail(409,'Состав не соответствует назначениям')
  key=person(c,who)
  if key in people:fail(409,'Одна физическая личность в нескольких местах комиссии')
  people.add(key);seen.add(login);independent=clear(c,who,r['organization'],at) and clear(c,who,r['organization'])
  if not independent and not x['recused']:fail(409,'Конфликт интересов не отражён')
  if x['present']:present+=1
  if x['present'] and not x['recused'] and independent:eligible+=1
 if seen!=expected or eligible<=len(seen)//2:fail(409,'Нет подтверждённого кворума независимых участников')
 v=s['votes'];doc.exact(v,{'for','against','abstained'})
 if any(type(n) is not int or n<0 for n in v.values()) or sum(v.values())!=eligible or v['for']<=len(seen)//2:fail(409,'Итоги внешнего голосования не согласованы с составом')
 if s['outcome'] in {'terminate','recommend_exclusion'} and (v['for']*4<len(seen)*3 or not s.get('policy_review')):fail(409,'Спорный порог; нужна отдельная правовая сверка и подтверждённый результат')
 return {'roster_count':len(seen),'present':present,'eligible_present':eligible,'recorded_only':True}
def verify_council_record(c,r,s):
 t=date(s['meeting_date'])
 if t>today():fail(409,'Заседание Совета ещё не состоялось')
 at=access.stamp(t.isoformat()+'T23:59:59+00:00') if t<today() else now()
 roster=s['roster']
 if not isinstance(roster,list) or not 2<=len(roster)<=100:fail(409,'Нужен подтверждённый состав заседания')
 eligible=0;seen=set();people=set()
 for x in roster:
  doc.exact(x,{'login','present','recused'})
  u={'login':x['login'],'role':'council'}
  if u['login'] in seen or type(x['present']) is not bool or type(x['recused']) is not bool or not scope(c,u,'dk_council_member',r['organization'],r['id'],at):fail(409,'Недостоверный состав Совета')
  key=person(c,u)
  if key in people:fail(409,'Одна физическая личность в нескольких местах Совета')
  people.add(key);seen.add(u['login'])
  independent=clear(c,u,r['organization'],at) and clear(c,u,r['organization'])
  if not independent and not x['recused']:fail(409,'Не указан отвод')
  if x['present'] and not x['recused'] and independent:eligible+=1
 v=s['votes'];doc.exact(v,{'for','against','abstained'})
 if eligible<2 or any(type(n) is not int or n<0 for n in v.values()) or sum(v.values())!=eligible:fail(409,'Несогласованные итоги внешнего заседания')
 txt(s['quorum_reference'],'основание кворума',500)
 return {'recorded_participants':len(seen),'eligible_present':eligible,'recorded_only':True,'legal_quorum_verified':False}
def verified_notice(c,r):
 if not r['notice']:fail(409,'Нет подтверждённого уведомления')
 n=json.loads(r['notice'])
 if n['recipient']!=r['recipient'] or n['outcome'] not in {'received','refused','absent'}:fail(409,'Нет подтверждённого получения, отказа или документированной неявки')
 verify_proof(c,r,n['evidence'])
 if n['outcome']=='absent':
  prior=n.get('prior_notice')
  if not prior or prior['outcome'] not in {'received','refused'} or prior['recipient']!=r['recipient']:fail(409,'Нет доказательства надлежащего извещения до неявки')
  verify_proof(c,r,prior['evidence'])
  if prior['evidence']['sha256']==n['evidence']['sha256']:fail(409,'Извещение и факт неявки требуют разных доказательств')
 return n
def confirmed_decision_proofs(c,r):
 z,s=decision(c,r,True);verify_proof(c,r,s['evidence']);file(c,r,z['confirm_evidence'])
 if s.get('policy_review'):verify_proof(c,r,s['policy_review'])
 n=verified_notice(c,r)
 if digest(n)!=s['notice_sha256'] or s['source_sha256']!=r['source_sha256']:fail(409,'Основание или извещение изменилось')
 source(r)
 if r['decision_delivery']:
  delivery=json.loads(r['decision_delivery']);verify_proof(c,r,delivery['evidence'])
  if delivery['decision_sha256']!=z['sha256']:fail(409,'Вручение относится к другой версии')
 return z,s
def council_packet(c,r,receipt=False):
 current_source(c,r);z,s=confirmed_decision_proofs(c,r);pkg=json.loads(r['council_package']) if r['council_package'] else None
 if not pkg or pkg['case_id']!=r['id'] or pkg['decision_id']!=z['id'] or pkg['decision_sha256']!=z['sha256'] or pkg['materials_sha256']!=digest(materials(c,r)):fail(409,'Пакет Совета устарел; требуется новая версия')
 verify_proof(c,r,pkg['evidence'])
 for m in materials(c,r):verify_proof(c,r,m['evidence'])
 if receipt:
  recv=json.loads(r['council_receipt']) if r['council_receipt'] else None
  if not recv or recv['package_sha256']!=digest(pkg):fail(409,'Подтверждение получения относится к другой версии')
  verify_proof(c,r,recv['evidence'])
 return pkg
def action(c,u,r,d):
 a=d.get('action');required={'action','version','reason'}
 extras={'register':{'recipient_login','basis_confirmed'},'return_intake':{'comment'},'schedule_meeting':{'meeting_date','agenda'},'record_notice':{'recipient_login','outcome','evidence'},'submit_material':{'kind','text','evidence'},'register_external_decision':{'meeting_date','roster','votes','outcome','measure','terms','result','protocol','evidence'},'confirm_record':{'evidence'},'return_record':{'comment'},'record_decision_delivery':{'outcome','evidence'},'submit_remediation':{'text','evidence'},'submit_extension':{'text','evidence'},'submit_appeal':{'text','evidence'},'request_kk_recheck':{'comment'},'record_kk_result':{'inspection_id','finding_ids'},'register_execution_result':{'protocol','evidence'},'confirm_execution':{'protocol','evidence'},'prepare_council_handoff':{'evidence'},'return_council_package':{'comment'},'register_council_receipt':{'evidence'},'register_council_result':{'result','protocol','evidence','meeting_date','roster','votes','quorum_reference'},'confirm_council_result':{'evidence'}}
 if a not in extras:raise ValueError('Действие')
 linked=os.environ.get('GUILD_PART12')=='1';bound=None
 if linked and a=='register_council_result':extras[a]={'governance_decision_id','evidence'}
 if linked and a=='confirm_council_result':fail(403,'Решение Совета уже удостоверено в едином реестре')
 doc.exact(d,required|extras[a],{'policy_review'} if a=='register_external_decision' else {'term_index'} if a=='submit_remediation' else set());reason=txt(d['reason'])
 expected=r['public_version'] if u['role'] in {'member','dk_participant'} else r['version']
 if type(d['version']) is not int or d['version']!=expected:fail(409,'Версия изменилась')
 if not case_caps(c,u,r)[a]:fail(403,'Действие недоступно')
 changes={};details={};public=False
 if a=='register':
  if d['basis_confirmed'] is not True or r['kind']=='complaint':fail(409,'Нет проверенного основания производства; жалобу направьте КК')
  s=current_source(c,r);rec=txt(d['recipient_login'],'получатель',160)
  if not participant(c,{'login':rec,'role':'member'},r|{'recipient':rec},False) and not scope(c,{'login':rec,'role':'dk_participant'},'dk_participant',r['organization'],r['id']):fail(404,'Адресат недоступен')
  changes={'intake_state':'registered','received_at':now(),'receipt_ref':'DK-LOCAL-'+str(r['id']),'recipient':rec};details={'source_sha256':r['source_sha256'],'receipt':'received_local','local_only':True}
 elif a=='return_intake':
  changes={'intake_state':'returned'};details={'comment':txt(d['comment']),'local_only':True}
 elif a=='schedule_meeting':
  t=date(d['meeting_date'])
  if t<today() or t>today()+dt.timedelta(days=10):fail(409,'Дата заседания вне учебного срока')
  changes={'meeting_date':t.isoformat(),'agenda':txt(d['agenda']),'decision_state':'meeting','notice':None};details={'source':'D2 4.6–4.8','local_only':True}
 elif a=='record_notice':
  if d['recipient_login']!=r['recipient'] or d['outcome'] not in {'received','refused','absent','transmitted_local'}:fail(409,'Адресат или исход')
  p=proof(c,u,r,'notice',d['evidence']);n={'outcome':d['outcome'],'stamp':now(),'evidence':p,'recipient':r['recipient'],'local_only':True}
  if d['outcome']=='absent':
   prior=verified_notice(c,r)
   if prior['outcome'] not in {'received','refused'} or date(r['meeting_date'])>today() or prior['evidence']['sha256']==p['sha256']:fail(409,'Неявка требует отдельного доказательства после надлежащего извещения')
   n['prior_notice']=prior
  changes={'notice':j(n)};details=n;public=True
 elif a=='submit_material':
  if d['kind'] not in {'explanation','objection','motion','evidence'}:raise ValueError('Тип материала')
  details=material(c,u,r,d['kind'],txt(d['text']),d['evidence']);public=True
 elif a=='register_external_decision':
  current_source(c,r)
  verified_notice(c,r);t=day(d['meeting_date'])
  if t!=r['meeting_date'] or date(t)>today():fail(409,'Регистрация только состоявшегося заседания')
  outcome=d['outcome'];measure=d['measure'];terms=d['terms']
  if outcome not in OUTCOMES or outcome=='apply' and measure not in MEASURES-{'recommend_exclusion'} or outcome=='recommend_exclusion' and measure!='recommend_exclusion' or outcome not in {'apply','recommend_exclusion'} and measure is not None:fail(409,'Недопустимый результат/мера')
  if not isinstance(terms,list) or len(terms)>100 or outcome=='apply' and not terms:fail(409,'Не указан объём исполнения')
  for x in terms:
   doc.exact(x,{'requirement','due'});txt(x['requirement']);date(x['due'])
  s={k:d[k] for k in ('roster','votes','outcome','measure','terms','result','protocol')};s.update(meeting_date=t,source_sha256=r['source_sha256'],notice_sha256=digest(json.loads(r['notice'])),local_only=True,legal_effect=False)
  s['result']=txt(s['result']);s['protocol']=txt(s['protocol'],'протокол',200);s['evidence']=proof(c,u,r,'external_protocol',d['evidence'])
  if d.get('policy_review'):s['policy_review']=proof(c,u,r,'policy_review',d['policy_review'])
  s['quorum']=verify_roster(c,r,s)
  for m in materials(c,r):verify_proof(c,r,m['evidence'])
  s['materials_sha256']=digest(materials(c,r));rev=c.execute('SELECT coalesce(max(revision),0)+1 FROM dk10_decisions WHERE case_id=?',(r['id'],)).fetchone()[0]
  id=c.execute('INSERT INTO dk10_decisions(case_id,revision,actor,stamp,snapshot,sha256) VALUES(?,?,?,?,?,?)',(r['id'],rev,j(u),now(),j(s),digest(s))).lastrowid
  changes={'decision_state':'registered_external','decision_id':id};details={'decision_id':id,'sha256':digest(s),'local_only':True}
 elif a=='return_record':
  z,s=decision(c,r);changes={'decision_state':'meeting','decision_id':None};details={'prior_decision_id':z['id'],'prior_sha256':z['sha256'],'comment':txt(d['comment'])}
 elif a=='confirm_record':
  current_source(c,r)
  z,s=decision(c,r)
  if person(c,json.loads(z['actor']))==person(c,u) or not any(x['login']==u['login'] and x['present'] and not x['recused'] for x in s['roster']):fail(403,'Нужно независимое подтверждение председателя')
  verify_roster(c,r,s);verify_proof(c,r,s['evidence']);verified_notice(c,r)
  if s.get('policy_review'):verify_proof(c,r,s['policy_review'])
  if digest(materials(c,r))!=s['materials_sha256'] or digest(json.loads(r['notice']))!=s['notice_sha256']:fail(409,'Комплект изменился; нужна новая регистрация')
  p=proof(c,u,r,'record_confirmation',d['evidence']);c.execute('UPDATE dk10_decisions SET confirmed_by=?,confirmed_at=?,confirm_evidence=? WHERE id=?',(j(u),now(),p['id'],z['id']))
  changes={'decision_state':'confirmed_local','execution_state':'awaiting_delivery' if s['outcome']=='apply' else 'none'};details={'decision_id':z['id'],'proof':p,'legal_effect':False}
 elif a=='record_decision_delivery':
  z,s=confirmed_decision_proofs(c,r)
  if d['outcome'] not in {'received','refused','transmitted_local'}:raise ValueError('Исход вручения')
  p=proof(c,u,r,'decision_delivery',d['evidence']);n={'outcome':d['outcome'],'stamp':now(),'evidence':p,'decision_sha256':z['sha256'],'local_only':True}
  changes={'decision_delivery':j(n),'execution_state':'open' if r['execution_state']=='awaiting_delivery' and d['outcome'] in {'received','refused'} else r['execution_state']};details=n;public=True
 elif a in {'submit_remediation','submit_extension','submit_appeal'}:
  z,s=decision(c,r,True);kind={'submit_remediation':'remediation','submit_extension':'extension','submit_appeal':'appeal'}[a]
  due=deadlines(r).get('appeal_due') if kind=='appeal' else min((t['due'] for t in s['terms']),default=None)
  term=None
  if kind=='remediation':
   term=d.get('term_index',0 if len(s['terms'])==1 else None)
   if type(term) is not int or not 0<=term<len(s['terms']):fail(409,'Выберите конкретное требование')
   due=s['terms'][term]['due']
  details=material(c,u,r,kind,txt(d['text']),d['evidence'],bool(due and today().isoformat()>due),term)
  if kind=='remediation':changes={'execution_state':'reported','kk_request':None,'kk_result':None}
  if kind=='appeal':changes={'appeal_state':'submitted'}
  public=True
 elif a=='request_kk_recheck':
  z,dec=decision(c,r,True)
  submitted=[m for m in materials(c,r) if m['kind']=='remediation']
  if {m['term_index'] for m in submitted}!=set(range(len(dec['terms']))):fail(409,'Нет отчёта по каждому требованию')
  for m in submitted:verify_proof(c,r,m['evidence'])
  s=source(r);i=s['inspection_id'];p=s['packet'];ids=[x['id'] for x in p['current_findings']['findings']];changes={'kk_request':j({'inspection_id':i,'finding_ids':ids,'comment':txt(d['comment']),'stamp':now(),'local_only':True}),'execution_state':'checking'};details={'inspection_id':i,'finding_ids':ids}
 elif a=='record_kk_result':
  k=json.loads(r['kk_request'])
  if d['inspection_id']!=k['inspection_id'] or sorted(d['finding_ids'])!=sorted(k['finding_ids']):fail(409,'Не совпадает поручение КК')
  snap=findings.closure_snapshot(c,u,k['inspection_id'],k['finding_ids']);out={'state':'verified','snapshot':snap,'sha256':digest(snap),'actor':u,'local_only':True}
  changes={'kk_result':j(out),'execution_state':'verified'};details={'sha256':out['sha256']}
 elif a in {'register_execution_result','confirm_execution'}:
  if r['kind']!='kk' or not r['kk_result'] or r['execution_state'] not in {'verified','recorded_external'}:fail(409,'Нет подтверждённой проверки КК/финансов')
  k=json.loads(r['kk_result'])
  if digest(k['snapshot'])!=k['sha256'] or k['actor']['login']==u['login']:fail(409,'Результат проверки недоступен')
  req=json.loads(r['kk_request']);fresh=findings.closure_snapshot(c,k['actor'],req['inspection_id'],req['finding_ids'])
  if fresh!=k['snapshot']:fail(409,'Результат проверки изменился')
  for m in materials(c,r):
   if m['kind']=='remediation':verify_proof(c,r,m['evidence'])
  if a=='register_execution_result':
   p=proof(c,u,r,'execution_external_protocol',d['evidence']);details={'protocol':txt(d['protocol']),'evidence':p,'actor':u,'kk_sha256':k['sha256'],'recorded_only':True,'legal_effect':False}
   changes={'execution_record':j(details),'execution_state':'recorded_external'}
  else:
   if not r['execution_record']:fail(409,'Секретарь должен зарегистрировать внешнее решение об исполнении')
   res=json.loads(r['execution_record']);verify_proof(c,r,res['evidence'])
   if person(c,res['actor'])==person(c,u) or res['kk_sha256']!=k['sha256'] or res['protocol']!=txt(d['protocol']):fail(409,'Нужно независимое подтверждение точного протокола')
   p=proof(c,u,r,'execution_confirmation',d['evidence']);details={'protocol':res['protocol'],'evidence':p,'prior_sha256':digest(res),'recorded_only':True,'legal_effect':False};changes={'execution_state':'closed_local'};public=True
 elif a=='return_council_package':
  pkg=json.loads(r['council_package'])
  details={'previous_package':pkg,'previous_receipt':json.loads(r['council_receipt']) if r['council_receipt'] else None,'previous_result':json.loads(r['council_result']) if r['council_result'] else None,'comment':txt(d['comment']),'local_only':True}
  changes={'council_package':None,'council_receipt':None,'council_result':None,'appeal_state':'submitted' if pkg['type']=='appeal' else r['appeal_state']}
 elif a=='prepare_council_handoff':
  z,s=confirmed_decision_proofs(c,r)
  for m in materials(c,r):verify_proof(c,r,m['evidence'])
  if s['outcome']!='recommend_exclusion' and r['appeal_state']!='submitted':fail(409,'Нет основания передачи Совету')
  p=proof(c,u,r,'council_package',d['evidence']);pkg={'case_id':r['id'],'decision_id':z['id'],'decision_sha256':z['sha256'],'type':'appeal' if r['appeal_state']=='submitted' else 'recommend_exclusion','materials_sha256':digest(materials(c,r)),'evidence':p,'state':'ready','received_at':None,'local_only':True}
  changes={'council_package':j(pkg),'appeal_state':'ready' if pkg['type']=='appeal' else r['appeal_state']};details={'sha256':digest(pkg),'local_only':True}
 elif a=='register_council_receipt':
  pkg=council_packet(c,r);p=proof(c,u,r,'council_receipt',d['evidence'])
  changes={'council_receipt':j({'stamp':now(),'package_sha256':digest(pkg),'evidence':p,'local_only':True}),'appeal_state':'received' if pkg['type']=='appeal' else r['appeal_state']};details={'local_only':True}
 elif a=='register_council_result':
  pkg=council_packet(c,r,True)
  if linked:
   import next12_integration as newer
   kind='disciplinary_appeal' if pkg['type']=='appeal' else 'disciplinary_recommendation'
   result,src=newer.verified_profile(c,u,d['governance_decision_id'],kind,'disciplinary10',r['id'],r['version'])
   p=proof(c,u,r,'council_external_protocol',d['evidence'])
   if p['sha256']!=result.get('protocol_sha256'):fail(409,'Файл не совпадает с зарегистрированным протоколом')
   payload=result.get('source_payload',{});res={'result':txt(payload.get('result')),'protocol':txt(payload.get('protocol')),'evidence':p,'stamp':now(),'actor':u,'state':'confirmed_local','package_sha256':digest(pkg),'governance_decision_id':result['id'],'governance_sha256':result['sha256'],'local_only':True,'legal_effect':False}
   changes={'council_result':j(res),'appeal_state':'reviewed_local' if pkg['type']=='appeal' else r['appeal_state']};details=res;public=True;bound=(result,src)
  else:
   p=proof(c,u,r,'council_external_protocol',d['evidence']);res={'result':txt(d['result']),'protocol':txt(d['protocol']),'evidence':p,'stamp':now(),'actor':u,'state':'recorded','package_sha256':digest(pkg),'local_only':True,'legal_effect':False,**{k:d[k] for k in ('meeting_date','roster','votes','quorum_reference')}};res['quorum']=verify_council_record(c,r,res)
   changes={'council_result':j(res)};details=res
 elif a=='confirm_council_result':
  res=json.loads(r['council_result']);pkg=council_packet(c,r,True);verify_proof(c,r,res['evidence'])
  if person(c,res['actor'])==person(c,u) or res['package_sha256']!=digest(pkg) or not any(x['login']==u['login'] and x['present'] and not x['recused'] for x in res['roster']):fail(409,'Нужно независимое подтверждение точной записи Совета')
  verify_council_record(c,r,res)
  p=proof(c,u,r,'council_record_confirmation',d['evidence']);prior=digest(res);res.update(state='confirmed_local',confirmed_by=u,confirmation_evidence=p,previous_sha256=prior)
  changes={'council_result':j(res),'appeal_state':'reviewed_local' if pkg['type']=='appeal' else r['appeal_state']};details={'record_sha256':prior,'confirmation':p,'local_only':True};public=True
 changes.update(version=r['version']+1,public_version=r['public_version']+int(public),updated=now())
 if c.execute('UPDATE dk10_cases SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 n=raw(c,r['id']);record(c,u,n,a,reason,details)
 if bound:newer.record_application(c,u,*bound)
 return 200,detail(c,u,n)
def listing(c,u,q):
 doc.exact(q,set(),{'limit','offset','state','organization','q'})
 def val(k,d=''):
  v=q.get(k,[d]);return v[0] if isinstance(v,list) and len(v)==1 else v
 limit=int(val('limit',100));offset=int(val('offset',0));state=val('state');org=val('organization')
 if not 1<=limit<=100 or not 0<=offset<=100000:raise ValueError('Страница')
 where=[];args={};public=u['role'] in {'member','dk_participant'}
 if u['role']=='president':where.append('1=1')
 elif u['role']=='member':
  pairs=[[i,current(c,i)] for i,(r,w) in mem.permission_map(c,u['login']).items() if 'documents' in r]
  where.append("recipient=:login AND public_version>0 AND EXISTS(SELECT 1 FROM json_each(:pairs) x WHERE d.organization=json_extract(x.value,'$[0]') AND d.episode=json_extract(x.value,'$[1]'))");args.update(login=u['login'],pairs=j(pairs))
 elif u['role']=='cc':
  sql,p=schedule.inspection_scope_sql(c,u,{'finding_close'});args.update(p)
  c.create_function('guild_dk10_source_id',4,_kk_source_id,deterministic=True)
  where.append("d.kind='kk' AND EXISTS(SELECT 1 FROM ("+sql+") i JOIN acts9 a ON a.inspection_id=i.id JOIN act_handoffs9 h ON h.act_id=a.id JOIN control9_inspections ci ON ci.id=i.id WHERE h.id=d.handoff_id AND i.organization=d.organization AND a.organization=d.organization AND ci.membership_episode IS d.episode AND i.id=guild_dk10_source_id(d.source,d.source_sha256,d.kk_request,d.handoff_id))")
 else:
  args.update(mandates=j(mandates(c,u)),login=u['login'],stamp=now())
  relevant={'dk_participant'} if u['role']=='dk_participant' else set(FUNCTIONS)-{'dk_participant'}
  args['functions']=j(sorted(relevant))
  where.append("""EXISTS(SELECT 1 FROM json_each(:mandates) m WHERE json_extract(m.value,'$.function') IN (SELECT value FROM json_each(:functions))
   AND ((json_extract(m.value,'$.scope_kind')='process' AND json_extract(m.value,'$.scope_id')='discipline10')
    OR (json_extract(m.value,'$.scope_kind')='organization' AND json_extract(m.value,'$.scope_id')=d.organization)
    OR (json_extract(m.value,'$.scope_kind')='case' AND json_extract(m.value,'$.scope_id')=d.id))
   AND (json_extract(m.value,'$.function') NOT IN ('dk_chair','dk_member','dk_council_member') OR EXISTS(
    SELECT 1 FROM dk10_conflicts cf WHERE cf.id=(SELECT x.id FROM dk10_conflicts x WHERE x.login=:login AND x.organization=d.organization AND x.start<=:stamp ORDER BY x.id DESC LIMIT 1) AND cf.status='clear' AND cf.end>:stamp)))""")
  if u['role']=='dk_participant':where.append('public_version>0')
  if u['role'] in {'council','council_secretary'}:where.append('council_package IS NOT NULL')
 if org:where.append('organization=:org');args['org']=doc.ident(int(org))
 search=val('q')
 if search:
  register_casefold(c);where.append('instr(guild_text_casefold(d.subject),:search)>0');args['search']=txt(search,'поиск',200).casefold()
 if state:
  args['state']=state
  if public:where.append("(intake_state=:state OR CASE WHEN decision_delivery IS NULL OR json_extract(decision_delivery,'$.outcome')='transmitted_local' THEN 'awaiting_public_decision' ELSE 'delivered' END=:state OR CASE WHEN decision_delivery IS NULL OR json_extract(decision_delivery,'$.outcome')='transmitted_local' THEN 'none' ELSE execution_state END=:state OR CASE WHEN decision_delivery IS NULL OR json_extract(decision_delivery,'$.outcome')='transmitted_local' THEN 'none' ELSE appeal_state END=:state)")
  else:where.append('(intake_state=:state OR decision_state=:state OR execution_state=:state OR appeal_state=:state)')
 sql=' FROM dk10_cases d WHERE '+' AND '.join(where);total=c.execute('SELECT count(*)'+sql,args).fetchone()[0];items=[]
 for x in c.execute('SELECT d.*'+sql+' ORDER BY id DESC LIMIT :limit OFFSET :offset',args|{'limit':limit,'offset':offset}):
  r=dict(x);o={k:r[k] for k in ('id','organization','subject','kind','intake_state','decision_state','execution_state','appeal_state','received_at')};o['version']=r['public_version'] if public else r['version'];o['due']=deadlines(r).get('decision_due');o['local_only']=True
  if public:
   o['decision_state']='delivered' if r['decision_delivery'] and json.loads(r['decision_delivery'])['outcome']!='transmitted_local' else 'awaiting_public_decision'
   if not r['decision_delivery'] or json.loads(r['decision_delivery'])['outcome']=='transmitted_local':o['execution_state']='none';o['appeal_state']='none'
  if u['role']=='cc':o={k:o[k] for k in ('id','organization','subject','kind','execution_state','version','local_only')}
  items.append(o)
 return 200,{'items':items,'total':total,'limit':limit,'offset':offset,'can_create':any(z['function']=='dk_secretary' for z in mandates(c,u)),'local_only':True}
def get(c,u,path,q):
 if not enabled():return 403,{'error':'Режим недоступен'}
 try:
  u=actor(c,u)
  if path==BASE:return listing(c,u,q)
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
  if not m or q:fail(404,'Не найдено')
  r=raw(c,int(m[1]))
  if not read(c,u,r):fail(404,'Дело недоступно')
  if m[2]:
   if u['role']=='cc' and not c.execute("SELECT 1 FROM dk10_materials WHERE case_id=? AND evidence_id=? AND kind='remediation'",(r['id'],int(m[2]))).fetchone():fail(404,'Файл недоступен')
   if u['role'] in {'member','dk_participant'} and not c.execute("SELECT 1 FROM dk10_evidence WHERE case_id=? AND id=? AND purpose='material' AND json_extract(actor,'$.login')=?",(r['id'],int(m[2]),u['login'])).fetchone():fail(404,'Файл недоступен')
   z=file(c,r,int(m[2]));return 200,z['content'],z['mime'],z['name']
  return 200,detail(c,u,r)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT dk10_change')
 try:
  u=actor(c,u)
  if path==BASE:out=create(c,u,d)
  else:
   m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/action',path)
   if not m:fail(404,'Не найдено')
   r=raw(c,int(m[1]))
   if not read(c,u,r):fail(404,'Дело недоступно')
   out=action(c,u,r,d)
  c.execute('RELEASE dk10_change');return out
 except Exception as e:
  c.execute('ROLLBACK TO dk10_change');c.execute('RELEASE dk10_change')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Конфликт записи'}
  if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError,binascii.Error,UnicodeError)):return 400,{'error':'Некорректные данные'}
  raise

def seed(c,credentials):
 """Trusted isolated fixture: accounts, independent mandates and draft(s) only."""
 import secrets,portal
 at=dt.datetime.now(dt.timezone.utc);st=(at-dt.timedelta(days=90)).isoformat();en=(at+dt.timedelta(days=3650)).isoformat()
 def account(label,role):
  login='training-p10-'+secrets.token_hex(4);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
  c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,'Дисциплинарная учебная область'))
  credentials.append({'login':login,'role':role,'label':label,'password':password})
  return {'login':login,'role':role}
 sync_ready(c)
 for key in ('А','Б'):
  member=next(x for x in credentials if x['label']=='Член '+key)
  org=c.execute('SELECT organization FROM member_accounts WHERE login=?',(member['login'],)).fetchone()[0]
  sec=account('ДК '+key+' — секретарь','dk');chair=account('ДК '+key+' — председатель','dk')
  roster=[chair]+[account('ДК '+key+' — член '+str(i),'dk') for i in range(1,5)]
  seed_mandate(c,sec['login'],'dk','dk_secretary','organization',org,st,en)
  for n,u in enumerate(roster):
   seed_mandate(c,u['login'],'dk','dk_chair' if n==0 else 'dk_member','organization',org,st,en)
   seed_conflict(c,u['login'],org,'clear',sec['login'],st,en,'Учебная проверка независимости')
  # A separate synthetic complaint/draft; no purported external decision.
  proof_={'name':'training-complaint.txt','mime':'text/plain','content_b64':base64.b64encode('Синтетическое обращение, не фактическая жалоба'.encode()).decode()}
  res=create(c,sec,{'organization':org,'kind':'complaint','subject':'Учебное поступление '+key,'reference':'Вымышленное обращение, требует проверки КК','effective_date':today().isoformat(),'evidence':proof_,'reason':'Учебный проект входящего материала'})
  id=res[1]['id']
  if key=='А':
   participant_=account('ДК А — временный участник','dk_participant')
   seed_mandate(c,participant_['login'],'dk_participant','dk_participant','case',id,st,(at+dt.timedelta(days=14)).isoformat())
  # Reuse actual existing Council actors with narrow additional DK scope, not a new role.
  for x in credentials:
   if x['label'] in {'Совет — проверяющий 1','Совет — проверяющий 2'} and x['role']=='council':
    seed_mandate(c,x['login'],'council','dk_council_member','organization',org,st,en)
    seed_conflict(c,x['login'],org,'clear',sec['login'],st,en,'Учебная проверка независимости')
   elif x['role']=='council_secretary':
    seed_mandate(c,x['login'],'council_secretary','dk_council_secretary','organization',org,st,en)
 return credentials
