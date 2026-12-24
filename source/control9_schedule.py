"""Part9 local-only planning and exact inspection assignments, not legal authority.
No external I/O, no automatic sanctions or risk-category conversion.
"""
import base64,binascii,calendar,datetime as dt,hashlib,json,os,re,sqlite3
import app,access,documents6 as doc,membership7_access as mem
from organization import Reject,fail,now,j
BASE='/api/control9/schedule'
FUNCTIONS={'direction4':'kau','kau_lead':'kau','chair':'cc','secretary':'cc','inspector':'cc','committee':'cc','council':'council','council_reader':'council_secretary','gd':'director'}
PROCEDURES={'camera','on_site'}
POLICY={'id':'S2-v1','source':'Регламент №411 от 20.10.2026, п.3.3–3.4','interval_years':{1:3,2:3,3:2,4:2,5:1,6:1},'local_only':True,'calendar':'Учебный календарь Пн–Пт без производственных праздников; отдельные источники/коллизии сохраняются'}
ACTS={'act_read','act_create','act_revise','act_kau_review','act_chair','act_delivery','act_object','act_committee_vote','act_committee_review','act_recheck','act_close','act_handoff','finding_act_snapshot'}
MATRIX={'inspector':{'read','finding_read','finding_create','finding_evidence','finding_remediate','finding_act_snapshot','act_read','act_create','act_revise','act_recheck'},'chair':{'read','finding_read','finding_verify','finding_close','finding_act_snapshot','act_read','act_chair','act_committee_vote','act_committee_review','act_close','act_handoff'},'secretary':{'read','act_read','act_delivery','finding_act_snapshot'},'committee':{'read','finding_read','finding_verify','finding_act_snapshot','act_read','act_committee_vote','act_committee_review'},'kau_lead':{'read','act_read','act_kau_review','finding_act_snapshot'},'gd':{'read'}}

def enabled():return os.environ.get('GUILD_PART09')=='1'
def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()
def date(v):return dt.date.fromisoformat(doc.date(v))
def stamp(v):return access.stamp(v)
def text(v,name='поле',limit=2000):return doc.text(v,name,limit,True)
def ident(v):return doc.ident(v)
def table(c,k):return bool(c.execute('SELECT 1 FROM sqlite_master WHERE name=? AND type=\'table\'',(k,)).fetchone())
def init():
 with app.connect() as c:c.executescript('''
 CREATE TABLE IF NOT EXISTS control9_mandates(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,function TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,stamp TEXT NOT NULL,revoked_at TEXT);
 CREATE INDEX IF NOT EXISTS control9_mandates_lookup ON control9_mandates(login,role,function,start,end,revoked_at);
 CREATE TABLE IF NOT EXISTS control9_availability(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),start TEXT NOT NULL,end TEXT NOT NULL,capacity_minutes INTEGER NOT NULL,reason TEXT NOT NULL,UNIQUE(login,start,end));
 CREATE INDEX IF NOT EXISTS control9_avail_lookup ON control9_availability(login,start,end);
 CREATE TABLE IF NOT EXISTS control9_conflicts(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),organization INTEGER NOT NULL REFERENCES entries(id),status TEXT NOT NULL,reviewer TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS control9_conflict_lookup ON control9_conflicts(login,organization,start,end,id);
 CREATE INDEX IF NOT EXISTS control9_conflict_latest ON control9_conflicts(login,organization,id DESC,start);
 CREATE TABLE IF NOT EXISTS control9_profiles(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),episode INTEGER NOT NULL,version INTEGER NOT NULL,category INTEGER,methodology TEXT NOT NULL,source TEXT NOT NULL,source_version TEXT NOT NULL,last_inspection TEXT,duration_minutes INTEGER NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(organization,episode,version));
 CREATE INDEX IF NOT EXISTS control9_profiles_org ON control9_profiles(organization,episode,version);
 CREATE TABLE IF NOT EXISTS control9_plans(id INTEGER PRIMARY KEY,year INTEGER NOT NULL,procedure TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,fingerprint TEXT NOT NULL UNIQUE,snapshot TEXT NOT NULL,creator TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,protocol TEXT,approved_sha TEXT);
 CREATE TABLE IF NOT EXISTS control9_plan_rows(id INTEGER PRIMARY KEY,plan_id INTEGER NOT NULL REFERENCES control9_plans(id),organization INTEGER NOT NULL REFERENCES entries(id),episode INTEGER NOT NULL,coverage TEXT NOT NULL,category INTEGER,profile_id INTEGER,due TEXT,duration_minutes INTEGER,inspector TEXT,start TEXT,end TEXT,reason TEXT NOT NULL,disposition TEXT,disposition_reason TEXT,UNIQUE(plan_id,organization,episode));
 CREATE INDEX IF NOT EXISTS control9_plan_rows_scope ON control9_plan_rows(plan_id,organization);
 CREATE TABLE IF NOT EXISTS control9_votes(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,target_id INTEGER NOT NULL,revision INTEGER NOT NULL,login TEXT NOT NULL,role TEXT NOT NULL,vote TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(kind,target_id,revision,login));
 CREATE TABLE IF NOT EXISTS control9_checklists(id INTEGER PRIMARY KEY,procedure TEXT NOT NULL,title TEXT NOT NULL,items TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,creator TEXT NOT NULL,created TEXT NOT NULL,protocol TEXT,sha256 TEXT);
 CREATE TABLE IF NOT EXISTS control9_inspections(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),membership_episode INTEGER,plan_id INTEGER REFERENCES control9_plans(id),row_id INTEGER UNIQUE REFERENCES control9_plan_rows(id),procedure TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,start TEXT,end TEXT,origin TEXT NOT NULL,parent_id INTEGER REFERENCES control9_inspections(id),creator TEXT NOT NULL,group_json TEXT NOT NULL DEFAULT '[]',order_ref TEXT,program TEXT,program_version INTEGER,checklist_id INTEGER REFERENCES control9_checklists(id),checklist_version INTEGER,checklist TEXT,answers TEXT NOT NULL DEFAULT '{}',notice TEXT,completed_at TEXT,created TEXT NOT NULL,updated TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS control9_inspections_org ON control9_inspections(organization,id);
 CREATE TABLE IF NOT EXISTS control9_group(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL REFERENCES control9_inspections(id),login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,function TEXT NOT NULL,UNIQUE(inspection_id,login));
 CREATE INDEX IF NOT EXISTS control9_group_login ON control9_group(login,role,inspection_id);
 CREATE TABLE IF NOT EXISTS control9_inspection_evidence(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL REFERENCES control9_inspections(id),item_id TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(inspection_id,item_id,sha256));
 CREATE INDEX IF NOT EXISTS control9_inspection_evidence_scope ON control9_inspection_evidence(inspection_id,item_id,id);
 CREATE TABLE IF NOT EXISTS control9_source_requests(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL REFERENCES control9_inspections(id),kind TEXT NOT NULL,source_id INTEGER NOT NULL,source_version INTEGER NOT NULL,actor TEXT NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(inspection_id,kind,source_id,source_version));
 CREATE TABLE IF NOT EXISTS control9_source_refs(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL REFERENCES control9_inspections(id),kind TEXT NOT NULL,source_id INTEGER NOT NULL,source_version INTEGER NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(inspection_id,kind,source_id,source_version));
 CREATE TABLE IF NOT EXISTS control9_events(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,target_id INTEGER NOT NULL,version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(kind,target_id,version));
 CREATE TABLE IF NOT EXISTS control9_shifts(id INTEGER PRIMARY KEY,plan_id INTEGER NOT NULL REFERENCES control9_plans(id),row_id INTEGER NOT NULL REFERENCES control9_plan_rows(id),old_start TEXT NOT NULL,old_end TEXT NOT NULL,new_start TEXT NOT NULL,new_end TEXT NOT NULL,creator TEXT NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,approver TEXT,protocol TEXT);
 CREATE TABLE IF NOT EXISTS control9_load_exceptions(id INTEGER PRIMARY KEY,plan_id INTEGER NOT NULL REFERENCES control9_plans(id),row_id INTEGER NOT NULL REFERENCES control9_plan_rows(id),inspector TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,capacity_minutes INTEGER NOT NULL,excess_minutes INTEGER NOT NULL,base_version INTEGER NOT NULL,creator TEXT NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,alternatives TEXT NOT NULL,stamp TEXT NOT NULL,approver TEXT);
 ''')
 with app.connect() as c:
  if 'membership_episode' not in {x[1] for x in c.execute('PRAGMA table_info(control9_inspections)')}:c.execute('ALTER TABLE control9_inspections ADD COLUMN membership_episode INTEGER')

def live_account(c,u):
 if not u:return False
 a=access.active_account(c,u.get('login'))
 return bool(a and (a['role']==u.get('role') or access.has_role(c,u)))
def actor(c,u):
 if not u:fail(401,'Войдите')
 if not live_account(c,u):fail(403,'Учётная запись недоступна')
 return {'login':u['login'],'role':u['role']}
def seed_mandate(c,login,role,function,scope_kind,scope_id,start=None,end=None,basis='Учебное назначение КК'):
 if FUNCTIONS.get(function)!=role or not live_account(c,{'login':login,'role':role}):fail(403,'Недопустимая учебная функция')
 if scope_kind=='process' and scope_id!='control9' or scope_kind=='organization' and not access.target_exists(c,'organization',scope_id) or scope_kind=='inspection' and not c.execute('SELECT 1 FROM control9_inspections WHERE id=?',(scope_id,)).fetchone() or scope_kind not in {'process','organization','inspection'}:fail(403,'Область назначения')
 st=stamp(start) if start else now();en=stamp(end) if end else access.future();basis=text(basis)
 if st>=en:raise ValueError('Период назначения')
 return c.execute('INSERT INTO control9_mandates(login,role,function,scope_kind,scope_id,start,end,basis,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(login,role,function,scope_kind,scope_id,st,en,basis,now())).lastrowid
def mandates(c,u,at=None):
 if not live_account(c,u) or not table(c,'control9_mandates'):return []
 t=at or now();return [dict(x) for x in c.execute('SELECT * FROM control9_mandates WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],u['role'],t,t))]
def extra_roles(c,login):
 a=access.active_account(c,login)
 if not a or not enabled():return set()
 return {a['role']} if mandates(c,{'login':login,'role':a['role']}) else set()
def function(c,u,fn,org_id=None,inspection_id=None,at=None):
 return FUNCTIONS.get(fn)==u['role'] and any(x['function']==fn and (x['scope_kind']=='process' and x['scope_id']=='control9' or x['scope_kind']=='organization' and x['scope_id']==org_id or x['scope_kind']=='inspection' and x['scope_id']==inspection_id) for x in mandates(c,u,at))
def president(c,u):return u['role']=='president' and access.has_role(c,u)
def seed_availability(c,login,start,end,capacity_minutes,reason='Учебная ёмкость'):
 st,en=stamp(start),stamp(end)
 if not access.active_account(c,login) or st>=en or type(capacity_minutes) is not int or not 1<=capacity_minutes<=1440:raise ValueError('Календарь')
 if c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<? AND end>?',(login,en,st)).fetchone():fail(409,'Пересечение интервалов')
 return c.execute('INSERT INTO control9_availability(login,start,end,capacity_minutes,reason) VALUES(?,?,?,?,?)',(login,st,en,capacity_minutes,text(reason))).lastrowid
def seed_conflict(c,login,organization,status,reviewer,start=None,end=None,reason='Учебная проверка независимости'):
 if status not in {'clear','declared_conflict','unknown','revoked'} or login==reviewer or not access.active_account(c,login) or not access.target_exists(c,'organization',organization):fail(403,'Независимая проверка обязательна')
 reviewer_account=access.active_account(c,reviewer)
 if not reviewer_account or not any(function(c,{'login':reviewer,'role':reviewer_account['role']},fn,organization) for fn in ('chair','committee')):fail(403,'Нет полномочий проверки независимости')
 st=stamp(start) if start else now();en=stamp(end) if end else access.future()
 if st>=en:raise ValueError('Период проверки')
 return c.execute('INSERT INTO control9_conflicts(login,organization,status,reviewer,start,end,reason,stamp) VALUES(?,?,?,?,?,?,?,?)',(login,organization,status,reviewer,st,en,text(reason),now())).lastrowid
def clear(c,login,org,at=None):
 t=at or now();r=c.execute('SELECT status,end FROM control9_conflicts WHERE login=? AND organization=? AND start<=? ORDER BY id DESC LIMIT 1',(login,org,t)).fetchone();return bool(r and r['status']=='clear' and r['end']>t)
def row(c,kind,id):
 tables={'plans':'control9_plans','inspections':'control9_inspections','checklists':'control9_checklists','profiles':'control9_profiles'}
 r=c.execute('SELECT * FROM '+tables[kind]+' WHERE id=?',(id,)).fetchone();return dict(r) if r else None
def group(c,i):return [dict(x) for x in c.execute('SELECT login,role,function FROM control9_group WHERE inspection_id=? ORDER BY id',(i,))]
def group_function(c,u,r):
 a=c.execute('SELECT function FROM control9_group WHERE inspection_id=? AND login=? AND role=?',(r['id'],u['login'],u['role'])).fetchone()
 if not a:return None
 fn=a['function'];return fn if function(c,u,fn,r['organization'],r['id']) and clear(c,u['login'],r['organization']) else None
def member_scope(c,u,r):
 if u['role']!='member' or not mem.member_can(c,u,r['organization'],'documents'):return False
 current=mem.current(c,r['organization']);return bool(current and r.get('membership_episode') is not None and current['episode']==r['membership_episode'])
def notice_recipient(u,r):return bool(r.get('notice') and json.loads(r['notice']).get('recipient_login')==u['login'])
def can_inspection(c,u,i,action):
 if not enabled() or not live_account(c,u):return False
 r=row(c,'inspections',i)
 if not r:return False
 if president(c,u):return action in {'read','finding_read','act_read'}
 if member_scope(c,u,r):return action=='act_read' or action=='act_object' and mem.member_can(c,u,r['organization'],'documents',True) or action=='read' and notice_recipient(u,r) and bool(r['notice'] and json.loads(r['notice'])['state'] in {'delivered_local','acknowledged'})
 fn=group_function(c,u,r)
 if action=='read' and (function(c,u,'chair',r['organization'],i) and clear(c,u['login'],r['organization']) or function(c,u,'gd',r['organization'],i)):return True
 if action in MATRIX.get(fn,set()):return True
 return False
def inspection_context(c,u,i):
 r=row(c,'inspections',i)
 if not r or not any(can_inspection(c,u,i,a) for a in ('read','act_read','finding_act_snapshot','finding_read')):return None
 r.update(org_id=r['organization'],group=group(c,i),program=json.loads(r['program']) if r['program'] else None,checklist=json.loads(r['checklist']) if r['checklist'] else None,answers=json.loads(r['answers']),notice=json.loads(r['notice']) if r['notice'] else None)
 return {k:r[k] for k in ('id','org_id','version','state','procedure','start','end','completed_at','program_version','checklist_version','program','checklist','group','answers','notice','order_ref','origin')}
def inspection_scope_sql(c,u,actions,group_only=None):
 """SQL mirror of can_inspection for a single read snapshot. No cached grants.
 Return exact inspection ID + owner, not a role-derived broad registry set.
 """
 base='SELECT i.id,i.organization,i.procedure FROM control9_inspections i WHERE ';args={}
 if not enabled() or not live_account(c,u):return base+'0',args
 if group_only is None and president(c,u):return base+('1' if set(actions)&{'read','act_read','finding_read'} else '0'),args
 if u['role']=='member':
  orgs=[k for k,v in mem.permission_map(c,u['login']).items() if 'documents' in v[0]]
  if group_only is not None or not set(actions)&{'read','act_read'}:return base+'0',args
  args={'s_orgs':j(orgs),'s_login':u['login']}
  cond="i.organization IN (SELECT value FROM json_each(:s_orgs)) AND EXISTS(SELECT 1 FROM membership_current7 mc WHERE mc.org_id=i.organization AND mc.episode=i.membership_episode)"
  if 'act_read' not in actions:cond+=" AND json_extract(i.notice,'$.recipient_login')=:s_login AND json_extract(i.notice,'$.state') IN ('delivered_local','acknowledged')"
  return base+cond,args
 ms=mandates(c,u);args={'s_mandates':j(ms),'s_login':u['login'],'s_role':u['role'],'s_now':now()}
 # Each exact grant must match the group function and the case's organization/inspection; process remains scoped by explicit function.
 def grant(fn):
  return "EXISTS(SELECT 1 FROM json_each(:s_mandates) m WHERE json_extract(m.value,'$.function')="+fn+" AND ((json_extract(m.value,'$.scope_kind')='process' AND json_extract(m.value,'$.scope_id')='control9') OR (json_extract(m.value,'$.scope_kind')='organization' AND json_extract(m.value,'$.scope_id')=i.organization) OR (json_extract(m.value,'$.scope_kind')='inspection' AND json_extract(m.value,'$.scope_id')=i.id)))"
 clearance="EXISTS(SELECT 1 FROM control9_conflicts cf WHERE cf.id=(SELECT x.id FROM control9_conflicts x WHERE x.login=:s_login AND x.organization=i.organization AND x.start<=:s_now ORDER BY x.id DESC LIMIT 1) AND cf.status='clear' AND cf.end>:s_now)"
 fns=set(group_only) if group_only is not None else {fn for fn,perms in MATRIX.items() if set(actions)&perms}
 args['s_fns']=j(sorted(fn for fn in fns if FUNCTIONS.get(fn)==u['role']))
 conds=["("+clearance+" AND EXISTS(SELECT 1 FROM control9_group g WHERE g.inspection_id=i.id AND g.login=:s_login AND g.role=:s_role AND g.function IN (SELECT value FROM json_each(:s_fns)) AND "+grant('g.function')+"))"]
 if group_only is None and 'read' in actions:
  if u['role']=='cc':conds.append('('+clearance+' AND '+grant("'chair'")+")")
  if u['role']=='director':conds.append(grant("'gd'"))
 return base+'('+' OR '.join(conds)+')',args

def readable_inspection_ids(c,u):
 sql,args=inspection_scope_sql(c,u,{'read','act_read','finding_read'});return {x['id'] for x in c.execute(sql,args)}
def act_readable_inspection_ids(c,u):
 sql,args=inspection_scope_sql(c,u,{'act_read'});return {x['id'] for x in c.execute(sql,args)}
def finding_scope_sql(c,u):return inspection_scope_sql(c,u,{'finding_read'})
def committee_members(c,u,i):
 if not can_inspection(c,u,i,'act_read'):return []
 return [x for x in group(c,i) if can_inspection(c,x,i,'act_committee_vote')]
def can_source(c,u,inspection_id,source_kind,source_id,source_version):
 r=row(c,'inspections',inspection_id)
 if not r or not can_inspection(c,u,inspection_id,'finding_create'):return False
 if source_kind=='inspection':return source_id==inspection_id and source_version==r['version'] and r['state'] in {'in_progress','completed'}
 return bool(c.execute('SELECT 1 FROM control9_source_refs WHERE inspection_id=? AND kind=? AND source_id=? AND source_version=?',(inspection_id,source_kind,source_id,source_version)).fetchone())
def inspection_source_snapshot(c,u,ctx,item_id):
 if not isinstance(item_id,str) or not item_id:fail(409,'Выберите точный пункт утверждённого чек-листа')
 r=row(c,'inspections',ctx['id']);cl=json.loads(r['checklist'] or '[]');answers=json.loads(r['answers']);item=next((x for x in cl if x['id']==item_id),None);answer=answers.get(item_id)
 if not item or not answer or answer['state']!='confirmed_fact' or not answer['evidence']:fail(409,'Нет подтверждённого факта и файла этого пункта')
 evidence=inspection_file_rows(c,r,[x['id'] for x in answer['evidence']],item_id)
 if evidence!=answer['evidence']:fail(409,'Доказательство пункта изменилось')
 return {'inspection_id':r['id'],'state':r['state'],'program_version':r['program_version'],'checklist_version':r['checklist_version'],'item_id':item_id,'item_sha256':digest(item),'answer_sha256':digest(answer),'evidence':evidence}
def recheck_inspection_source(c,snap):
 r=row(c,'inspections',snap['id'])
 if not r or r['organization']!=snap['org_id'] or r['program_version']!=snap['program_version'] or r['checklist_version']!=snap['checklist_version']:fail(409,'Исходная программа изменилась')
 item=next((x for x in json.loads(r['checklist'] or '[]') if x['id']==snap['item_id']),None);answer=json.loads(r['answers']).get(snap['item_id'])
 if not item or not answer or digest(item)!=snap['item_sha256'] or digest(answer)!=snap['answer_sha256'] or inspection_file_rows(c,r,[x['id'] for x in snap['evidence']],snap['item_id'])!=snap['evidence']:fail(409,'Исходный пункт или доказательство изменились')
def seed_source_ref(c,inspection_id,kind,source_id,source_version,actor,reason='Учебный принятый пакет'):
 r=row(c,'inspections',ident(inspection_id));source_id=ident(source_id);source_version=ident(source_version)
 if not r or kind not in {'selfcontrol','risk'}:fail(404,'Источник недоступен')
 if kind=='risk':x=c.execute("SELECT r.organization,h.case_version FROM risk_handoffs8 h JOIN risk_cases8 r ON r.id=h.case_id WHERE h.id=? AND h.target='kk' AND h.kind='handoff' AND h.state='ready'",(source_id,)).fetchone()
 else:x=c.execute('SELECT k.org_id AS organization,s.public_version AS case_version FROM selfcontrol_referrals7 f JOIN selfcontrol_cases7 k ON k.id=f.case_id JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=k.id WHERE f.id=?',(source_id,)).fetchone()
 if not x or x['organization']!=r['organization'] or x['case_version']!=source_version:fail(404,'Источник недоступен')
 return c.execute('INSERT INTO control9_source_refs(inspection_id,kind,source_id,source_version,actor,reason,stamp) VALUES(?,?,?,?,?,?,?)',(inspection_id,kind,source_id,source_version,j(actor),text(reason),now())).lastrowid

def member_map(c):
 if not table(c,'membership_current7'):return []
 return [dict(x) for x in c.execute('SELECT org_id,episode,effective_date FROM membership_current7 WHERE active=1 AND effective_date<=? AND NOT EXISTS(SELECT 1 FROM membership_exit_orders7 y WHERE y.org_id=membership_current7.org_id AND y.episode=membership_current7.episode AND y.effective_date<=?) ORDER BY org_id',(dt.date.today().isoformat(),dt.date.today().isoformat()))]
def event(c,u,kind,r,a,reason,details=None):c.execute('INSERT INTO control9_events(kind,target_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?)',(kind,r['id'],r['version'],a,j(u),now(),reason,j(details or {})))
def bump(c,u,kind,r,a,reason,changes=None,details=None):
 t={'plans':'control9_plans','checklists':'control9_checklists','inspections':'control9_inspections'}[kind];changes=dict(changes or {});changes['version']=r['version']+1
 if kind!='checklists':changes['updated']=now()
 if c.execute('UPDATE '+t+' SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
 r=row(c,kind,r['id']);event(c,u,kind,r,a,reason,details);return r
def profile(c,u,d):
 doc.exact(d,{'org_id','category','methodology','source','source_version','last_inspection','duration_minutes','reason'});i=ident(d['org_id'])
 if not function(c,u,'direction4',i):fail(403,'Нет назначения КАУ №4')
 m=next((x for x in member_map(c) if x['org_id']==i),None)
 if not m:fail(404,'Действующий эпизод не найден')
 if d['category'] is not None and (type(d['category']) is not int or not 1<=d['category']<=6) or d['methodology']!='S2-v1' or type(d['duration_minutes']) is not int or not 1<=d['duration_minutes']<=1440:raise ValueError('Учебный профиль')
 if d['last_inspection'] is not None and date(d['last_inspection'])>dt.date.today():raise ValueError('Будущая дата проверки')
 version=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM control9_profiles WHERE organization=? AND episode=?',(i,m['episode'])).fetchone()[0]
 id=c.execute('INSERT INTO control9_profiles(organization,episode,version,category,methodology,source,source_version,last_inspection,duration_minutes,reason,actor,stamp) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(i,m['episode'],version,d['category'],d['methodology'],text(d['source']),text(d['source_version']),d['last_inspection'],d['duration_minutes'],text(d['reason']),j(u),now())).lastrowid
 return 201,row(c,'profiles',id)
def plus_month(day):
 y=day.year+(day.month==12);m=1 if day.month==12 else day.month+1
 return dt.date(y,m,min(day.day,calendar.monthrange(y,m)[1]))
def business_days(a,b):
 if b<a:return 0
 total=(b-a).days;weeks,rest=divmod(total,7);return weeks*5+sum((a+dt.timedelta(days=i)).weekday()<5 for i in range(1,rest+1))
def timing(r):
 if r['procedure']=='camera':return {'source':'S2 №411 п.4.3','required':10 if r['origin']=='planned' else 3,'unit':'working_days','calendar':POLICY['calendar'],'other_sources':['S1 п.6.1/6.5','S3 №406 п.9.2.2.3'], 'urgent_exception':'Не моделируется без отдельного основания'}
 return {'source':'S1 п.6.1/6.5','required':10 if r['origin']=='planned' else 24,'unit':'working_days' if r['origin']=='planned' else 'hours','calendar':POLICY['calendar'],'other_sources':['S3 №406 п.9.2.2.3'],'note':'Для плановой S1 вид дней не уточнён; консервативная учебная политика, не правовой вывод'}
def add_years(day,n):
 try:return day.replace(year=day.year+n)
 except ValueError:return day.replace(year=day.year+n,day=28)
def minutes(a,b):return int((dt.datetime.fromisoformat(b)-dt.datetime.fromisoformat(a)).total_seconds()//60)
def add_minutes(a,n):return stamp((dt.datetime.fromisoformat(a)+dt.timedelta(minutes=n)).isoformat())
def eligible_slot(c,login,org,st,en):
 u={'login':login,'role':'cc'}
 return interval_eligible(c,u,'inspector',org,st,en)
def interval_eligible(c,u,fn,org,st,en,i=None):
 # Re-evaluate every boundary inside the interval, not merely endpoints.
 boundaries={st,en}
 for x in c.execute('SELECT start,end FROM control9_mandates WHERE login=? AND role=? AND function=? AND start<=? AND end>=?',(u['login'],u['role'],fn,en,st)):
  boundaries.update(t for t in x if st<t<en)
 for x in c.execute('SELECT start,end FROM control9_conflicts WHERE login=? AND organization=? AND start<=? AND end>=?',(u['login'],org,en,st)):
  boundaries.update(t for t in x if st<t<en)
 return all(function(c,u,fn,org,i,at=t) and clear(c,u['login'],org,t) for t in boundaries)
def coverage(c,m,year,procedure):
 p=c.execute('SELECT * FROM control9_profiles WHERE organization=? AND episode=? ORDER BY version DESC LIMIT 1',(m['org_id'],m['episode'])).fetchone()
 d={'org_id':m['org_id'],'episode':m['episode'],'coverage':'unknown','category':None,'profile_id':None,'due':None,'duration_minutes':None,'reason':'Нет подтверждённого профиля'}
 if not p:return d
 d.update(category=p['category'],profile_id=p['id'],duration_minutes=p['duration_minutes'])
 if procedure!='camera' or p['category'] is None:return d|{'reason':'Методика не применяется или категория не подтверждена'}
 if not p['last_inspection']:return d|{'coverage':'new','reason':'Нет согласованной исходной даты; требуется ручное решение'}
 due=add_years(date(p['last_inspection']),POLICY['interval_years'][p['category']]);return d|{'coverage':'due' if due.year<=year else 'within_cycle','due':due.isoformat(),'reason':'Периодичность '+POLICY['source']}
def plan(c,u,d):
 doc.exact(d,{'year','procedure','reason'});year=d['year'];proc=d['procedure'];reason=text(d['reason'])
 if not function(c,u,'direction4'):fail(403,'Нет назначения КАУ №4 на план')
 if type(year) is not int or not dt.date.today().year<=year<=dt.date.today().year+5 or proc not in PROCEDURES:raise ValueError('Год или процедура')
 members=member_map(c);rows=[coverage(c,m,year,proc) for m in members];avail=[dict(x) for x in c.execute('SELECT * FROM control9_availability WHERE start<? AND end>? ORDER BY start,login,id',(f'{year+1}-01-01',f'{year}-01-01'))]
 # Include exact mandates, conflicts, calendar and already allocated intervals in reproducible input fingerprint.
 availability=[{k:x[k] for k in ('id','login','start','end','capacity_minutes')} for x in avail]
 snapshot={'year':year,'procedure':proc,'rows':rows,'calendar':availability,'policy':POLICY,'algorithm':'training-earliest-available-v1','mandates':[dict(x) for x in c.execute('SELECT * FROM control9_mandates ORDER BY id')],'conflicts':[dict(x) for x in c.execute('SELECT * FROM control9_conflicts ORDER BY id')],'existing':[dict(x) for x in c.execute("SELECT id,organization,start,end,group_json FROM control9_inspections WHERE state!='cancelled' ORDER BY id")]}
 fp=digest(snapshot);old=c.execute('SELECT id FROM control9_plans WHERE fingerprint=?',(fp,)).fetchone()
 if old:return 200,detail(c,u,'plans',row(c,'plans',old['id']))
 pid=c.execute("INSERT INTO control9_plans(year,procedure,state,version,fingerprint,snapshot,creator,created,updated) VALUES(?,?,'draft',1,?,?,?,?,?)",(year,proc,fp,j(snapshot),j(u),now(),now())).lastrowid
 usage={x['id']:0 for x in avail};next_slot={x['id']:x['start'] for x in avail}
 for r in sorted(rows,key=lambda x:(x['coverage']!='due',x['due'] or '9999',-(x['category'] or 0),x['org_id'])):
  who=st=en=None;why=r['reason']
  if r['coverage']=='due':
   for x in avail:
    begin=next_slot[x['id']];end=add_minutes(begin,r['duration_minutes']);used=usage[x['id']]
    if end>x['end'] or used+r['duration_minutes']>x['capacity_minutes'] or not eligible_slot(c,x['login'],r['org_id'],begin,end):continue
    if slot_busy(c,x['login'],begin,end):continue
    who,st,en=x['login'],begin,end;usage[x['id']]+=r['duration_minutes'];next_slot[x['id']]=end;break
   if not who:why+='; нет совместимой подтверждённой ёмкости'
  c.execute('INSERT INTO control9_plan_rows(plan_id,organization,episode,coverage,category,profile_id,due,duration_minutes,inspector,start,end,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(pid,r['org_id'],r['episode'],r['coverage'],r['category'],r['profile_id'],r['due'],r['duration_minutes'],who,st,en,why))
 p=row(c,'plans',pid);event(c,u,'plans',p,'create',reason,{'fingerprint':fp});return 201,detail(c,u,'plans',p)
def slot_busy(c,login,st,en,exclude=None):
 return bool(c.execute("SELECT 1 FROM control9_inspections i JOIN control9_group g ON g.inspection_id=i.id WHERE g.login=? AND i.start<? AND i.end>? AND i.state NOT IN ('cancelled','completed') AND i.id<>?",(login,en,st,exclude or 0)).fetchone())
def plan_rows(c,id):return [dict(x)|{'org_id':x['organization']} for x in c.execute('SELECT * FROM control9_plan_rows WHERE plan_id=? ORDER BY organization',(id,))]
def votes(c,kind,id):return [dict(x) for x in c.execute('SELECT * FROM control9_votes WHERE kind=? AND target_id=? ORDER BY id',(kind,id))]
def valid_votes(c,kind,id,fn):return [x for x in votes(c,kind,id) if x['vote']=='approve' and function(c,{'login':x['login'],'role':x['role']},fn if fn!='committee' else ('chair' if function(c,{'login':x['login'],'role':x['role']},'chair') else 'committee'))]
def vote(c,u,kind,r,value,reason):
 if value not in {'approve','reject'}:raise ValueError('Голос')
 c.execute('INSERT INTO control9_votes(kind,target_id,revision,login,role,vote,stamp,reason) VALUES(?,?,1,?,?,?,?,?)',(kind,r['id'],u['login'],u['role'],value,now(),reason))
def checklist(c,u,d):
 doc.exact(d,{'procedure','title','items','reason'});p=d['procedure'];reason=text(d['reason'])
 if not function(c,u,'direction4'):fail(403,'Нет полномочий проекта чек-листа')
 if p not in PROCEDURES or not isinstance(d['items'],list) or not 1<=len(d['items'])<=100:raise ValueError('Чек-лист')
 items=[]
 for x in d['items']:
  doc.exact(x,{'id','norm','question','evidence','required'});k=text(x['id'],'код',80)
  if any(y['id']==k for y in items) or type(x['required']) is not bool:raise ValueError('Пункт')
  items.append({'id':k,'norm':text(x['norm']),'question':text(x['question']),'evidence':text(x['evidence']),'required':x['required']})
 id=c.execute("INSERT INTO control9_checklists(procedure,title,items,state,version,creator,created) VALUES(?,?,?,'draft',1,?,?)",(p,text(d['title']),j(items),j(u),now())).lastrowid;r=row(c,'checklists',id);event(c,u,'checklists',r,'create',reason);return 201,detail(c,u,'checklists',r)
def plan_action(c,u,r,d):
 a=d.get('action');reason=text(d['reason']);common={'action','version','reason'}
 if a=='consolidate':
  doc.exact(d,common)
  if not function(c,u,'chair'):fail(403,'Только председатель КК')
  if r['state']!='draft' or json.loads(r['creator'])['login']==u['login']:fail(409,'Этап или независимость')
  if c.execute("SELECT 1 FROM control9_plan_rows WHERE plan_id=? AND ((coverage='due' AND start IS NULL) OR coverage IN ('unknown','new')) AND disposition IS NULL LIMIT 1",(r['id'],)).fetchone() or c.execute("SELECT 1 FROM control9_load_exceptions WHERE plan_id=? AND state='pending'",(r['id'],)).fetchone():fail(409,'Не все строки охвата разрешены; зафиксируйте основание ручного рассмотрения')
  validate_placed(c,r)
  return bump(c,u,'plans',r,a,reason,{'state':'consolidated'})
 if a=='vote':
  if os.environ.get('GUILD_PART12')=='1':fail(403,'Голосование Совета вне системы; зарегистрируйте решение')
  doc.exact(d,common|{'vote'})
  if not function(c,u,'council'):fail(403,'Только назначенный участник Совета')
  if r['state']!='consolidated':fail(409,'План не сведен')
  vote(c,u,'plans',r,d['vote'],reason);return bump(c,u,'plans',r,a,reason)
 if a=='approve':
  linked=os.environ.get('GUILD_PART12')=='1';bound=None
  doc.exact(d,common|({'governance_decision_id'} if linked else {'protocol'}))
  if not function(c,u,'council'):fail(403,'Совет фиксирует учебное коллегиальное решение')
  if r['state']!='consolidated':fail(409,'План не сведен')
  if linked:
   import next12_integration as newer
   result,source=newer.verified_profile(c,u,d['governance_decision_id'],'control_plan','control9',r['id'],r['version'])
   payload=result.get('source_payload',{})
   if payload.get('outcome')!='approve':fail(409,'Нет утвержденного решения по точному плану')
   protocol=text(payload.get('protocol') or result['number']);bound=(result,source)
  else:
   if len(valid_votes(c,'plans',r['id'],'council'))<2 or any(x['vote']=='reject' for x in votes(c,'plans',r['id'])):fail(409,'Нет двух независимых учебных подтверждений; официальный кворум не моделируется')
   protocol=text(d['protocol'])
  validate_placed(c,r)
  rows=plan_rows(c,r['id']);first=min((x['start'] for x in rows if x['start']),default=None)
  if first and date(first[:10])<plus_month(dt.datetime.fromisoformat(now()).date()):fail(409,'Учебный план нельзя утверждать менее чем за календарный месяц до первой проверки (S1 п.4.6)')
  updated=bump(c,u,'plans',r,a,reason,{'state':'approved','protocol':protocol,'approved_sha':digest(rows)},details={'governance_decision_id':bound[0]['id']} if bound else None)
  if bound:newer.record_application(c,u,*bound)
  return updated
 if a=='resolve_row':
  doc.exact(d,common|{'row_id','disposition'});x=plan_row(c,r,d['row_id'])
  if r['state']!='draft' or not function(c,u,'chair'):fail(403,'Только председатель фиксирует нерешённую строку')
  if d['disposition'] not in {'manual_review','excluded_with_reason'} or x['start'] or x['coverage']=='within_cycle':fail(409,'Недоступная строка')
  c.execute('UPDATE control9_plan_rows SET disposition=?,disposition_reason=? WHERE id=?',(d['disposition'],reason,x['id']));return bump(c,u,'plans',r,a,reason,details={'row_id':x['id'],'disposition':d['disposition']})
 if a=='place_row':return place_row(c,u,r,d,reason)
 if a in {'load_confirm','load_return'}:return load_confirm(c,u,r,d,reason)
 if a in {'reschedule_propose','reschedule_vote','reschedule_approve'}:return shift(c,u,r,d,reason)
 raise ValueError('Действие')
def checklist_action(c,u,r,d):
 a=d.get('action');reason=text(d['reason']);common={'action','version','reason'}
 if not any(function(c,u,k) for k in ('committee','chair')):fail(403,'Только коллегиальный КК')
 if r['state']!='draft' or u['login']==json.loads(r['creator'])['login']:fail(409,'Этап или независимость')
 if a=='vote':doc.exact(d,common|{'vote'});vote(c,u,'checklists',r,d['vote'],reason);return bump(c,u,'checklists',r,a,reason)
 if a=='approve':
  doc.exact(d,common|{'protocol'})
  if not function(c,u,'chair'):fail(403,'Только председатель фиксирует учебное решение')
  if len(valid_votes(c,'checklists',r['id'],'committee'))<2 or any(x['vote']=='reject' for x in votes(c,'checklists',r['id'])):fail(409,'Нет двух независимых учебных подтверждений')
  return bump(c,u,'checklists',r,a,reason,{'state':'approved','protocol':text(d['protocol']),'sha256':digest(json.loads(r['items']))})
 raise ValueError('Действие')

def plan_row(c,r,id):
 x=c.execute('SELECT * FROM control9_plan_rows WHERE plan_id=? AND id=?',(r['id'],ident(id))).fetchone()
 if not x:fail(404,'Строка недоступна')
 return dict(x)
def slot_check(c,r,x,login,st,en):
 st,en=stamp(st),stamp(en)
 if st>=en or x.get('duration_minutes') is None or minutes(st,en)<x['duration_minutes'] or not eligible_slot(c,login,x['organization'],st,en) or slot_busy(c,login,st,en):fail(403,'Конфликт, отсутствие назначения или несовместимый интервал')
 a=c.execute('SELECT * FROM control9_availability WHERE login=? AND start<=? AND end>=?', (login,st,en)).fetchone()
 if not a:fail(409,'Нет доступного интервала')
 others=[effective_row(c,v) for v in c.execute('SELECT * FROM control9_plan_rows WHERE plan_id=? AND inspector=? AND id<>? AND start IS NOT NULL',(r['id'],login,x['id']))]
 if any(v['start']<en and v['end']>st for v in others):fail(409,'Пересечение назначений')
 used=sum(minutes(v['start'],v['end']) for v in others if v['start']>=a['start'] and v['end']<=a['end'])
 return st,en,a['capacity_minutes'],max(0,used+minutes(st,en)-a['capacity_minutes'])
def effective_row(c,x):
 x=dict(x);q=c.execute("SELECT new_start,new_end FROM control9_shifts WHERE row_id=? AND state='approved' ORDER BY id DESC LIMIT 1",(x['id'],)).fetchone()
 if q:x.update(start=q[0],end=q[1])
 return x
def validate_placed(c,r):
 for x in plan_rows(c,r['id']):
  if not x['start']:continue
  st,en,cap,ex=slot_check(c,r,x,x['inspector'],x['start'],x['end'])
  if ex and not c.execute("SELECT 1 FROM control9_load_exceptions WHERE row_id=? AND inspector=? AND start=? AND end=? AND capacity_minutes=? AND excess_minutes>=? AND state='confirmed'",(x['id'],x['inspector'],st,en,cap,ex)).fetchone():
   # An explicit confirmed load exception can cover the same available interval's excess, but never a changed mandate, COI or actual overlap.
   a=c.execute('SELECT start,end FROM control9_availability WHERE login=? AND start<=? AND end>=?',(x['inspector'],st,en)).fetchone()
   if not a or not c.execute("SELECT 1 FROM control9_load_exceptions WHERE plan_id=? AND inspector=? AND start>=? AND end<=? AND capacity_minutes=? AND excess_minutes>=? AND state='confirmed'",(r['id'],x['inspector'],a[0],a[1],cap,ex)).fetchone():fail(409,'Ёмкость проекта изменилась; требуется актуальное подтверждение')
def place_row(c,u,r,d,reason):
 doc.exact(d,{'action','version','reason','row_id','inspector','start','end','alternatives'})
 if not function(c,u,'direction4') or r['state']!='draft':fail(403,'Нет полномочий изменения проекта')
 x=plan_row(c,r,d['row_id']);login=text(d['inspector'],'логин',160);st,en,capacity,excess=slot_check(c,r,x,login,d['start'],d['end'])
 if st[:4]!=str(r['year']) or en[:4]!=str(r['year']):raise ValueError('Год плана')
 if excess:
  eid=c.execute("INSERT INTO control9_load_exceptions(plan_id,row_id,inspector,start,end,capacity_minutes,excess_minutes,base_version,creator,state,reason,alternatives,stamp) VALUES(?,?,?,?,?,?,?,?,?,'pending',?,?,?)",(r['id'],x['id'],login,st,en,capacity,excess,r['version']+1,j(u),reason,text(d['alternatives']),now())).lastrowid
  return bump(c,u,'plans',r,'load_proposed',reason,details={'exception_id':eid})
 c.execute('UPDATE control9_plan_rows SET inspector=?,start=?,end=?,reason=? WHERE id=?',(login,st,en,reason,x['id']));return bump(c,u,'plans',r,'place_row',reason,details={'row_id':x['id']})
def load_confirm(c,u,r,d,reason):
 doc.exact(d,{'action','version','reason','exception_id'})
 if not function(c,u,'chair') or r['state']!='draft':fail(403,'Только председатель подтверждает исключение')
 x=c.execute('SELECT * FROM control9_load_exceptions WHERE id=? AND plan_id=? AND state=\'pending\'',(ident(d['exception_id']),r['id'])).fetchone()
 if not x or u['login']==json.loads(x['creator'])['login']:fail(403,'Нужна независимая проверка исключения')
 if d['action']=='load_confirm':
  if x['base_version']!=r['version']:fail(409,'Версия проекта после заявки изменилась')
  rr=plan_row(c,r,x['row_id']);st,en,cap,ex=slot_check(c,r,rr,x['inspector'],x['start'],x['end'])
  if cap!=x['capacity_minutes'] or ex!=x['excess_minutes']:fail(409,'Ёмкость изменилась')
  c.execute('UPDATE control9_plan_rows SET inspector=?,start=?,end=?,reason=? WHERE id=?',(x['inspector'],st,en,reason,rr['id']))
 c.execute('UPDATE control9_load_exceptions SET state=?,approver=? WHERE id=?',('confirmed' if d['action']=='load_confirm' else 'returned',j(u),x['id']));return bump(c,u,'plans',r,d['action'],reason)
def shift(c,u,r,d,reason):
 a=d['action'];common={'action','version','reason'}
 if r['state']!='approved':fail(409,'План не утверждён')
 if a=='reschedule_propose':
  doc.exact(d,common|{'row_id','start','end'})
  if not function(c,u,'chair'):fail(403,'Только председатель предлагает перенос')
  x=effective_row(c,plan_row(c,r,d['row_id']));st,en=stamp(d['start']),stamp(d['end'])
  if not x['start'] or not x['inspector'] or st>=en:raise ValueError('Перенос')
  if (date(x['start'][:10])-dt.datetime.fromisoformat(now()).date()).days<15:fail(409,'Срок изменения плановой даты менее 15 календарных дней (S1 п.4.9)')
  if slot_check(c,r,x,x['inspector'],st,en)[3]:fail(409,'Перенос превышает доступную ёмкость')
  id=c.execute("INSERT INTO control9_shifts(plan_id,row_id,old_start,old_end,new_start,new_end,creator,state,reason,stamp) VALUES(?,?,?,?,?,?,?,'pending',?,?)",(r['id'],x['id'],x['start'],x['end'],st,en,j(u),reason,now())).lastrowid;return bump(c,u,'plans',r,a,reason,details={'shift_id':id})
 linked=os.environ.get('GUILD_PART12')=='1';bound=None
 if linked and a=='reschedule_vote':fail(403,'Голосование Совета вне системы; зарегистрируйте решение')
 doc.exact(d,common|{'shift_id'}|({'vote'} if a=='reschedule_vote' else set() if linked else {'protocol'}),{'governance_decision_id','protocol'} if linked else set());q=c.execute("SELECT * FROM control9_shifts WHERE id=? AND plan_id=? AND state='pending'",(ident(d['shift_id']),r['id'])).fetchone()
 if not q:fail(404,'Перенос недоступен')
 if a=='reschedule_vote':
  if not function(c,u,'council'):fail(403,'Совет')
  vote(c,u,'shift',dict(q),d['vote'],reason);return bump(c,u,'plans',r,a,reason)
 next_year=q['new_start'][:4]!=q['old_start'][:4]
 if next_year:
  if not function(c,u,'council'):fail(403,'Перенос за год — Совет')
  if linked:
   if set(d)!=common|{'shift_id','governance_decision_id'}:fail(400,'Укажите точное удостоверенное решение Совета')
   import next12_integration as newer
   result,source=newer.verified_profile(c,u,d['governance_decision_id'],'control_plan_next_year','control9',r['id'],r['version'])
   payload=result.get('source_payload',{})
   if payload.get('outcome')!='approve' or payload.get('shift_id')!=q['id'] or payload.get('new_start')!=q['new_start'] or payload.get('new_end')!=q['new_end']:fail(409,'Решение не соответствует точному переносу')
   d=d|{'protocol':text(payload.get('protocol') or result['number'])};bound=(result,source)
  elif len(valid_votes(c,'shift',q['id'],'council'))<2 or any(x['vote']=='reject' for x in votes(c,'shift',q['id'])):fail(409,'Нет коллегиального учебного решения')
 elif not function(c,u,'chair'):fail(403,'Перенос внутри года — председатель')
 x=effective_row(c,plan_row(c,r,q['row_id']))
 if (x['start'],x['end'])!=(q['old_start'],q['old_end']) or (date(x['start'][:10])-dt.datetime.fromisoformat(now()).date()).days<15:fail(409,'Исходный интервал изменился или срок переноса истёк')
 if slot_check(c,r,x,x['inspector'],q['new_start'],q['new_end'])[3]:fail(409,'Перенос превышает доступную ёмкость')
 if c.execute('SELECT 1 FROM control9_inspections WHERE row_id=?',(x['id'],)).fetchone():fail(409,'Есть мероприятие; нужен отдельный перенос с уведомлением')
 # Original approved row and hash never overwritten. The latest approved shift is projected on creation.
 c.execute("UPDATE control9_shifts SET state='approved',approver=?,protocol=? WHERE id=?",(j(u),text(d['protocol']),q['id']))
 updated=bump(c,u,'plans',r,a,reason,details={'governance_decision_id':bound[0]['id']} if bound else None)
 if bound:newer.record_application(c,u,*bound)
 return updated

def inspection_create(c,u,d):
 doc.exact(d,{'reason'},{'plan_id','row_id','org_id','procedure','start','end','basis','parent_id'});reason=text(d['reason'])
 if d.get('plan_id') is not None:
  p=row(c,'plans',ident(d['plan_id']));x=plan_row(c,p,d['row_id']) if p else None
  if not p or p['state']!='approved' or digest(plan_rows(c,p['id']))!=p['approved_sha']:fail(409,'Нет утверждённого снимка плана')
  org=x['organization'];proc=p['procedure'];st,en=x['start'],x['end'];current=mem.current(c,org)
  if not mem.member_active(c,org) or not current or current['episode']!=x['episode']:fail(409,'Эпизод членства изменился')
  shift_=c.execute("SELECT new_start,new_end FROM control9_shifts WHERE row_id=? AND state='approved' ORDER BY id DESC LIMIT 1",(x['id'],)).fetchone()
  if shift_:st,en=shift_[0],shift_[1]
  if not st or not en:fail(409,'Строка не имеет назначенной даты')
  if not function(c,u,'chair',org) or not clear(c,u['login'],org):fail(403,'Нет назначения или независимости председателя')
  plan_id,row_id,origin,parent=p['id'],x['id'],'planned',None
 else:
  org=ident(d['org_id']);proc=d['procedure'];st,en=stamp(d['start']),stamp(d['end']);origin=text(d['basis']);parent=d.get('parent_id')
  if not function(c,u,'chair',org) or not clear(c,u['login'],org) or not mem.member_active(c,org):fail(403,'Нет полномочий, независимости или активного членства')
  if proc not in PROCEDURES or st>=en:raise ValueError('Внеплановая проверка')
  if parent:
   pp=row(c,'inspections',ident(parent))
   if not pp or pp['organization']!=org:fail(404,'Предыдущая проверка недоступна')
  plan_id=row_id=None
 current=mem.current(c,org)
 if not current:fail(409,'Эпизод членства недоступен')
 id=c.execute("INSERT INTO control9_inspections(organization,membership_episode,plan_id,row_id,procedure,state,version,start,end,origin,parent_id,creator,created,updated) VALUES(?,?,?,?,?,'planned',1,?,?,?,?,?,?,?)",(org,current['episode'],plan_id,row_id,proc,st,en,origin,parent,j(u),now(),now())).lastrowid;r=row(c,'inspections',id);event(c,u,'inspections',r,'create',reason);return 201,detail(c,u,'inspections',r)
def need_fn(c,u,r,fn):
 if not function(c,u,fn,r['organization'],r['id']) or fn!='gd' and not clear(c,u['login'],r['organization']):fail(403,'Назначение или независимость недоступны')
def inspection_file_rows(c,r,ids,item_id):
 if not isinstance(ids,list) or len(ids)>20 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Список доказательств')
 out=[]
 for id in ids:
  x=c.execute('SELECT * FROM control9_inspection_evidence WHERE inspection_id=? AND item_id=? AND id=?',(r['id'],item_id,id)).fetchone()
  if not x:fail(404,'Доказательство недоступно')
  if len(x['content'])!=x['size'] or hashlib.sha256(x['content']).hexdigest()!=x['sha256']:fail(409,'Нарушена целостность доказательства')
  out.append({k:x[k] for k in ('id','item_id','name','mime','size','sha256','stamp')})
 return out
def inspection_action(c,u,r,d):
 a=d['action'];reason=text(d['reason']);common={'action','version','reason'};changes={};details={}
 if a=='assign':
  doc.exact(d,common|{'group'});need_fn(c,u,r,'chair')
  if r['state'] not in {'planned','authorized','preparing'}:fail(409,'Изменение группы на этом этапе недоступно')
  g=d['group']
  if not isinstance(g,list) or not 1<=len(g)<=20:raise ValueError('Группа')
  used=set();out=[]
  for x in g:
   doc.exact(x,{'login','role','function'});fn=x['function']
   if fn not in {'inspector','chair','secretary','committee','kau_lead'} or x['login'] in used or not function(c,x,fn,r['organization'],r['id']) or not clear(c,x['login'],r['organization']):fail(403,'Конфликт или нет назначения')
   if fn=='inspector' and (not eligible_slot(c,x['login'],r['organization'],r['start'],r['end']) or slot_busy(c,x['login'],r['start'],r['end'],r['id']) or not c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<=? AND end>=?',(x['login'],r['start'],r['end'])).fetchone()):fail(403,'Несовместимый интервал проверяющего')
   used.add(x['login']);out.append(x)
  if not {'inspector','chair','secretary','kau_lead'}<={x['function'] for x in out}:raise ValueError('Неполная группа')
  c.execute('DELETE FROM control9_group WHERE inspection_id=?',(r['id'],));c.executemany('INSERT INTO control9_group(inspection_id,login,role,function) VALUES(?,?,?,?)',[(r['id'],x['login'],x['role'],x['function']) for x in out]);changes['group_json']=j(out);details={'group':out}
 elif a=='authorize':
  doc.exact(d,common|{'order_ref'})
  if not function(c,u,'gd',r['organization'],r['id']):fail(403,'Приказ ГД')
  if r['state']!='planned' or not group(c,r['id']):fail(409,'Нет группы')
  changes={'state':'authorized','order_ref':text(d['order_ref'])};details={'source':'S3 №406 п.9.2.2.1 / S2 №411 п.4.2','working_days_since_case':business_days(dt.datetime.fromisoformat(r['created']).date(),dt.datetime.fromisoformat(now()).date()),'local_only':True}
 elif a=='program':
  doc.exact(d,common|{'checklist_id','program'});need_fn(c,u,r,'inspector')
  if group_function(c,u,r)!='inspector' or r['state'] not in {'authorized','preparing'}:fail(403,'Нет назначения на подготовку')
  if r['notice']:fail(409,'Нельзя менять программу после подготовки уведомления без отдельного согласованного изменения')
  cl=row(c,'checklists',ident(d['checklist_id']))
  if not cl or cl['state']!='approved' or cl['procedure']!=r['procedure'] or digest(json.loads(cl['items']))!=cl['sha256']:fail(409,'Нужен утверждённый применимый чек-лист')
  changes={'state':'preparing','program':j({'text':text(d['program'],'программа',8000)}),'program_version':(r['program_version'] or 0)+1,'checklist_id':cl['id'],'checklist_version':cl['version'],'checklist':cl['items'],'answers':'{}'};details={'program':json.loads(changes['program']),'program_version':changes['program_version'],'checklist_id':cl['id'],'checklist_version':cl['version'],'checklist_sha256':cl['sha256']}
 elif a=='propose_source':
  doc.exact(d,common|{'source'});doc.exact(d['source'],{'type','id','version'});s=d['source']
  if s['type']!='selfcontrol' or group_function(c,u,r)!='kau_lead':fail(403,'Передача только назначенным получателем самоконтроля')
  f=c.execute('SELECT f.specialist_login,f.specialist_role,k.org_id,s.public_version FROM selfcontrol_referrals7 f JOIN selfcontrol_cases7 k ON k.id=f.case_id JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=k.id WHERE f.id=?',(ident(s['id']),)).fetchone()
  if not f or f['org_id']!=r['organization'] or f['public_version']!=ident(s['version']) or f['specialist_login']!=u['login'] or f['specialist_role']!=u['role']:fail(404,'Передача самоконтроля недоступна')
  id=c.execute("INSERT INTO control9_source_requests(inspection_id,kind,source_id,source_version,actor,state,reason,stamp) VALUES(?,?,?,?,?,'pending',?,?)",(r['id'],s['type'],s['id'],s['version'],j(u),reason,now())).lastrowid;details={'source_request':id}
 elif a=='attach_source':
  doc.exact(d,common|{'source'});need_fn(c,u,r,'chair');doc.exact(d['source'],{'type','id','version'});s=d['source']
  if s['type']=='selfcontrol':
   q=c.execute("SELECT * FROM control9_source_requests WHERE inspection_id=? AND kind=? AND source_id=? AND source_version=? AND state='pending'",(r['id'],s['type'],s['id'],s['version'])).fetchone()
   if not q or json.loads(q['actor'])['login']==u['login'] or group_function(c,json.loads(q['actor']),r)!='kau_lead':fail(403,'Нужна явная разрешённая передача самоконтроля')
   c.execute("UPDATE control9_source_requests SET state='accepted' WHERE id=?",(q['id'],))
  sid=seed_source_ref(c,r['id'],s['type'],s['id'],s['version'],u,reason);details={'source_ref':sid}
 elif a.startswith('notice_'):
  doc.exact(d,common|({'reference','recipient_login'} if a=='notice_prepare' else set()));n=json.loads(r['notice']) if r['notice'] else None
  stages={'notice_prepare':('preparing','draft','secretary'),'notice_approve':('draft','approved_for_local_delivery','chair'),'notice_queue':('approved_for_local_delivery','queued','secretary'),'notice_transmit':('queued','transmitted_local','secretary'),'notice_deliver':('transmitted_local','delivered_local','secretary'),'notice_acknowledge':('delivered_local','acknowledged','member')}
  if a not in stages:raise ValueError('Уведомление')
  old,new,fn=stages[a]
  if fn=='member':
   if not member_scope(c,u,r) or not notice_recipient(u,r) or not mem.member_can(c,u,r['organization'],'documents',True):fail(403,'Адресат недоступен')
  elif group_function(c,u,r)!=fn:fail(403,'Нет назначения уведомления')
  if a=='notice_prepare':
   if r['state']!='preparing' or not r['program_version'] or n:fail(409,'Программа или очередь недоступна')
   recipient={'login':text(d['recipient_login'],'получатель',160),'role':'member'}
   if not live_account(c,recipient) or not mem.member_can(c,recipient,r['organization'],'documents'):fail(404,'Адресат недоступен')
   n={'state':'draft','reference':text(d['reference']),'recipient_login':recipient['login'],'events':[],'local_only':True,'program_version':r['program_version']}
  elif not n or n['state']!=old:fail(409,'Неверный этап учебной доставки')
  if n['program_version']!=r['program_version']:fail(409,'Программа изменилась')
  n['state']=new;n['events'].append({'state':new,'actor':u,'stamp':now()});changes={'notice':j(n)}
  details={'notice_event':n['events'][-1],'program_version':n['program_version'],'local_only':True}
  if new=='delivered_local':changes['state']='notified'
 elif a=='extend_period':
  doc.exact(d,common|{'new_end','decision_ref'});need_fn(c,u,r,'chair')
  if r['state'] not in {'notified','in_progress'}:fail(409,'Продление недоступно на этом этапе')
  en=stamp(d['new_end']);st=max(r['end'],stamp(now()))
  if en<=st:fail(409,'Новый срок должен быть будущим')
  for x in group(c,r['id']):
   if not interval_eligible(c,x,x['function'],r['organization'],st,en,r['id']):fail(403,'Группа утратила назначение или независимость')
   if x['function']=='inspector' and (slot_busy(c,x['login'],st,en,r['id']) or not c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<=? AND end>=?',(x['login'],st,en)).fetchone()):fail(409,'Нет совместимой ёмкости продления')
  changes={'end':en};details={'old_end':r['end'],'new_end':en,'decision_ref':text(d['decision_ref']),'local_only':True,'procedure':r['procedure'],'legal_effect':False}
 elif a=='start':
  doc.exact(d,common)
  if group_function(c,u,r)!='inspector':fail(403,'Только проверяющий')
  if r['state']!='notified' or not r['order_ref'] or not r['program_version'] or not r['notice']:fail(409,'Нет решения, программы или доставки')
  n=json.loads(r['notice']);delivered=next(x['stamp'] for x in n['events'] if x['state']=='delivered_local');start=dt.datetime.fromisoformat(r['start']);sent=dt.datetime.fromisoformat(delivered);days=business_days(sent.date(),start.date())
  rule=timing(r)
  valid_notice=(start-sent)>=dt.timedelta(hours=rule['required']) if rule['unit']=='hours' else days>=rule['required']
  if not valid_notice or not r['start']<=stamp(now())<r['end']:fail(409,'Не соблюдён отдельный учебный срок уведомления или начала; применимость источников требует проверки')
  if any(not clear(c,x['login'],r['organization']) or not function(c,x,x['function'],r['organization'],r['id']) for x in group(c,r['id'])):fail(403,'Группа утратила назначение или независимость')
  changes={'state':'in_progress'};details={'notice_days':days,'policy':rule}
 elif a=='upload_evidence':
  doc.exact(d,common|{'item_id','name','mime','content_b64'})
  if group_function(c,u,r)!='inspector' or r['state']!='in_progress':fail(403,'Нет назначения на доказательства')
  if d['item_id'] not in {x['id'] for x in json.loads(r['checklist'])}:fail(404,'Пункт недоступен')
  name=text(d['name'],'файл',120);b=d['content_b64'];mime=d['mime']
  if not isinstance(b,str) or len(b)>(doc.MAX_FILE+2)//3*4:raise ValueError('Размер файла')
  blob=base64.b64decode(b,validate=True)
  if not 0<len(blob)<=doc.MAX_FILE:raise ValueError('Размер файла')
  doc.verify_file(name,mime,blob);sha=hashlib.sha256(blob).hexdigest();id=c.execute('INSERT INTO control9_inspection_evidence(inspection_id,item_id,name,mime,size,sha256,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],d['item_id'],name,mime,len(blob),sha,blob,j(u),now(),reason)).lastrowid;details={'evidence_id':id,'sha256':sha}
 elif a=='answers':
  doc.exact(d,common|{'answers'})
  if group_function(c,u,r)!='inspector' or r['state']!='in_progress':fail(403,'Нет назначения на проведение')
  if not isinstance(d['answers'],dict):raise ValueError('Ответы')
  approved=json.loads(r['checklist']);keys={x['id'] for x in approved};answers=json.loads(r['answers'])
  for k,v in d['answers'].items():
   doc.exact(v,{'state','reason'},{'evidence_ids','evidence'});state=v['state']
   if k not in keys or state not in {'confirmed_compliance','potentially_inconsistent','confirmed_fact','insufficient_data','not_applicable','not_assessed'}:raise ValueError('Пункт')
   ev=inspection_file_rows(c,r,v.get('evidence_ids',[]),k)
   if state in {'confirmed_compliance','confirmed_fact'} and not ev:fail(409,'Нужен существующий файл доказательства этого пункта')
   answers[k]={'state':state,'reason':text(v['reason']),'evidence':ev,'evidence_note':doc.text(v.get('evidence',''),'пояснение',2000,False)}
  changes={'answers':j(answers)}
 elif a=='complete':
  doc.exact(d,common)
  if group_function(c,u,r)!='inspector':fail(403,'Только проверяющий')
  if r['state']!='in_progress':fail(409,'Проверка не ведётся')
  if not r['start']<=stamp(now())<=r['end']:fail(409,'Фактическое окончание вне утверждённого учебного интервала; требуется отдельное решение о продлении')
  ans=json.loads(r['answers']);cl=json.loads(r['checklist'])
  if any(x['required'] and (x['id'] not in ans or ans[x['id']]['state']=='not_assessed') for x in cl):fail(409,'Неполный чек-лист')
  for k,v in ans.items():
   if inspection_file_rows(c,r,[x['id'] for x in v['evidence']],k)!=v['evidence']:fail(409,'Доказательство изменилось')
  changes={'state':'completed','completed_at':now()}
 else:raise ValueError('Действие')
 return bump(c,u,'inspections',r,a,reason,changes,details)

def visible(c,u,kind,r):
 if not r:return False
 if president(c,u):return True
 if kind=='inspections':return can_inspection(c,u,r['id'],'read') or u['role']!='member' and can_inspection(c,u,r['id'],'act_read')
 if kind=='profiles':
  if function(c,u,'direction4',r['organization']) or function(c,u,'chair',r['organization']) and clear(c,u['login'],r['organization']):return True
  return any(group_function(c,u,rr) in {'inspector','kau_lead'} for i in c.execute('SELECT DISTINCT i.id FROM control9_inspections i JOIN control9_group g ON i.id=g.inspection_id WHERE i.organization=? AND g.login=? AND g.role=?',(r['organization'],u['login'],u['role'])) if (rr:=row(c,'inspections',i[0])))
 if kind=='plans':return any(function(c,u,x) for x in ('direction4','chair','council')) or os.environ.get('GUILD_PART12')=='1' and function(c,u,'council_reader')
 if kind=='checklists' and any(function(c,u,x) for x in ('direction4','chair','committee')):return True
 if kind=='checklists' and r['state']=='approved':
  return any(group_function(c,u,rr)=='inspector' for i in c.execute('SELECT i.id FROM control9_inspections i JOIN control9_group g ON i.id=g.inspection_id WHERE i.procedure=? AND g.login=? AND g.role=?',(r['procedure'],u['login'],u['role'])) if (rr:=row(c,'inspections',i[0])))
 return False
def detail(c,u,kind,r):
 if not visible(c,u,kind,r):fail(404,'Карточка недоступна')
 r=dict(r);r['local_only']=True
 if kind=='plans':
  r['rows']=plan_rows(c,r['id']);r['policy']=POLICY;r['votes']=votes(c,'plans',r['id']);r['shifts']=[dict(x) for x in c.execute('SELECT * FROM control9_shifts WHERE plan_id=? ORDER BY id',(r['id'],))];r['load_exceptions']=[dict(x) for x in c.execute('SELECT * FROM control9_load_exceptions WHERE plan_id=? ORDER BY id',(r['id'],))];r.pop('snapshot',None)
  r['capabilities']={'consolidate':function(c,u,'chair') and r['state']=='draft','vote':function(c,u,'council') and r['state']=='consolidated','approve':function(c,u,'council') and r['state']=='consolidated','place_row':function(c,u,'direction4') and r['state']=='draft','resolve_row':function(c,u,'chair') and r['state']=='draft','load_confirm':function(c,u,'chair') and r['state']=='draft','load_return':function(c,u,'chair') and r['state']=='draft','reschedule_propose':function(c,u,'chair') and r['state']=='approved','reschedule_vote':function(c,u,'council') and r['state']=='approved','reschedule_approve':any(function(c,u,x) for x in ('chair','council')) and r['state']=='approved'}
  if os.environ.get('GUILD_PART12')=='1':
   r['capabilities']['vote']=False;r['capabilities']['reschedule_vote']=False;r['governance_required']=True
 elif kind=='checklists':
  r['items']=json.loads(r['items']);r['votes']=votes(c,'checklists',r['id']);r['capabilities']={'vote':r['state']=='draft' and any(function(c,u,x) for x in ('committee','chair')),'approve':r['state']=='draft' and function(c,u,'chair')}
 elif kind=='inspections':
  ctx=inspection_context(c,u,r['id']);r.update(ctx or {});r.pop('group_json',None);r['timing']=timing(r)
  if u['role']=='member':
   n=r.get('notice');current=bool(n and n.get('recipient_login')==u['login'] and n['state'] in {'delivered_local','acknowledged'})
   if not current:fail(404,'Уведомление недоступно')
   return {k:r[k] for k in ('id','org_id','procedure','start','end','local_only')}|{'state':n['state'],'version':len(n['events']),'notice':{'state':n['state'],'reference':n['reference'],'local_only':True},'capabilities':{'notice_acknowledge':n['state']=='delivered_local' and mem.member_can(c,u,r['organization'],'documents',True)}}
  if u['role']=='director':
   return {k:r[k] for k in ('id','org_id','version','procedure','start','end','origin','state','order_ref','group','local_only','timing')}|{'capabilities':{'authorize':function(c,u,'gd',r['organization'],r['id']) and r['state']=='planned'}}
  fn=group_function(c,u,r);chair=function(c,u,'chair',r['organization'],r['id']) and clear(c,u['login'],r['organization']);r['capabilities']={'assign':chair and r['state'] in {'planned','authorized','preparing'},'authorize':function(c,u,'gd',r['organization'],r['id']) and r['state']=='planned','program':fn=='inspector' and r['state'] in {'authorized','preparing'},'attach_source':chair,'notice_prepare':fn=='secretary' and r['state']=='preparing','notice_approve':fn=='chair','notice_queue':fn=='secretary','notice_transmit':fn=='secretary','notice_deliver':fn=='secretary','extend_period':chair and r['state'] in {'notified','in_progress'},'start':fn=='inspector' and r['state']=='notified','answers':fn=='inspector' and r['state']=='in_progress','complete':fn=='inspector' and r['state']=='in_progress','upload_evidence':fn=='inspector' and r['state']=='in_progress','propose_source':fn=='kau_lead','finding_create':can_inspection(c,u,r['id'],'finding_create'),'act_create':can_inspection(c,u,r['id'],'act_create') and r['state']=='completed'};r['evidence']=[dict(x) for x in c.execute('SELECT id,item_id,name,mime,size,sha256,stamp FROM control9_inspection_evidence WHERE inspection_id=?',(r['id'],))];r['source_refs']=[dict(x) for x in c.execute('SELECT kind,source_id,source_version,stamp FROM control9_source_refs WHERE inspection_id=?',(r['id'],))]
 if kind!='profiles':r['history']=[dict(x) for x in c.execute('SELECT version,action,actor,stamp,reason,details FROM control9_events WHERE kind=? AND target_id=? ORDER BY version',(kind,r['id']))]
 return r

def route(path):
 m=re.fullmatch(BASE+r'/(profiles|plans|checklists|inspections)(?:/([1-9][0-9]{0,17})(/action)?)?',path)
 if not m:return None
 return m[1],int(m[2]) if m[2] else None,bool(m[3])
def get(c,u,path,q):
 c.execute('SAVEPOINT schedule9_read')
 try:
  if not enabled():fail(403,'Режим недоступен')
  u=actor(c,u)
  mf=re.fullmatch(BASE+r'/inspections/([1-9][0-9]{0,17})/evidence/([1-9][0-9]{0,17})',path)
  if mf:
   if q:raise ValueError('Фильтр')
   id=int(mf[1]);r=row(c,'inspections',id)
   if not r or u['role']=='member' or not (president(c,u) or group_function(c,u,r) in {'inspector','chair','committee','kau_lead'}):fail(404,'Файл недоступен')
   f=c.execute('SELECT * FROM control9_inspection_evidence WHERE inspection_id=? AND id=?',(id,int(mf[2]))).fetchone()
   if not f:fail(404,'Файл недоступен')
   inspection_file_rows(c,r,[f['id']],f['item_id']);return 200,f['content'],f['mime'],f['name']
  rt=route(path)
  if not rt or rt[2]:fail(404,'Не найдено')
  kind,id,_=rt
  if id:return 200,detail(c,u,kind,row(c,kind,id))
  doc.exact(q,set(),{'state','limit','offset','year','procedure'});scalar=lambda k,v='':q.get(k,[v])[0] if isinstance(q.get(k,[v]),list) else q.get(k,v);limit=int(scalar('limit',100));offset=int(scalar('offset',0))
  if not 1<=limit<=100 or offset<0:raise ValueError('Страница')
  tables={'plans':'control9_plans','profiles':'control9_profiles','checklists':'control9_checklists','inspections':'control9_inspections'}
  where=[];params={};ms=mandates(c,u)
  process=lambda names:any(x['function'] in names and x['scope_kind']=='process' and x['scope_id']=='control9' for x in ms)
  if not president(c,u):
   if kind=='inspections':
    # Member list includes only addressed delivered notices, not merely their separate act access.
    scope,params=inspection_scope_sql(c,u,{'read'} if u['role']=='member' else {'read','act_read'});where.append('r.id IN (SELECT id FROM ('+scope+'))')
   elif kind=='plans':where.append('1' if process({'direction4','chair','council'}|({'council_reader'} if os.environ.get('GUILD_PART12')=='1' else set())) else '0')
   elif kind=='checklists':
    if not process({'direction4','chair','committee'}):
     scope,params=inspection_scope_sql(c,u,set(),{'inspector'});where.append("r.state='approved' AND r.procedure IN (SELECT procedure FROM ("+scope+'))')
   elif kind=='profiles':
    scope,params=inspection_scope_sql(c,u,set(),{'inspector','kau_lead'});params.update(p_mandates=j(ms),p_login=u['login'],p_now=now());grant="(json_extract(m.value,'$.scope_kind')='process' AND json_extract(m.value,'$.scope_id')='control9' OR json_extract(m.value,'$.scope_kind')='organization' AND json_extract(m.value,'$.scope_id')=r.organization)"
    clear_sql="EXISTS(SELECT 1 FROM control9_conflicts cf WHERE cf.id=(SELECT id FROM control9_conflicts x WHERE x.login=:p_login AND x.organization=r.organization AND x.start<=:p_now ORDER BY id DESC LIMIT 1) AND cf.status='clear' AND cf.end>:p_now)"
    where.append("(EXISTS(SELECT 1 FROM json_each(:p_mandates) m WHERE "+grant+" AND (json_extract(m.value,'$.function')='direction4' OR json_extract(m.value,'$.function')='chair' AND "+clear_sql+")) OR r.organization IN (SELECT organization FROM ("+scope+")))")
  # A resource lacking one of these columns has the same no-match behavior as the old Python selector.
  valid={'plans':{'state','year','procedure'},'profiles':set(),'checklists':{'state','procedure'},'inspections':{'state','procedure'}}[kind]
  for key in ('state','year','procedure'):
   v=scalar(key)
   if v:
    if key not in valid:where.append('0')
    else:where.append('CAST(r.'+key+' AS TEXT)=:'+key);params[key]=str(v)
  sql=' FROM '+tables[kind]+' r WHERE '+' AND '.join('('+x+')' for x in where or ['1'])
  total=c.execute('SELECT COUNT(*)'+sql,params).fetchone()[0]
  items=[detail(c,u,kind,dict(x)) for x in c.execute('SELECT r.*'+sql+' ORDER BY r.id DESC LIMIT :limit OFFSET :offset',params|{'limit':limit,'offset':offset})]
  return 200,{'items':items,'total':total,'limit':limit,'offset':offset,'local_only':True,'can_create':any(x['function']=='direction4' for x in mandates(c,u)) if kind=='profiles' else function(c,u,'direction4') if kind in {'plans','checklists'} else any(x['function']=='chair' for x in mandates(c,u))}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError):return 400,{'error':'Некорректные данные или недоступный контур'}
 finally:c.execute('RELEASE schedule9_read')
def post(c,u,path,d):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT schedule9_change')
 try:
  u=actor(c,u);rt=route(path)
  if not rt:fail(404,'Не найдено')
  kind,id,a=rt
  if id is None:res={'profiles':profile,'plans':plan,'checklists':checklist,'inspections':inspection_create}[kind](c,u,d)
  else:
   if not a or kind=='profiles':fail(404,'Не найдено')
   r=row(c,kind,id)
   if not visible(c,u,kind,r) and not (kind=='inspections' and r and function(c,u,'gd',r['organization'],id)):fail(404,'Карточка недоступна')
   expected=len(json.loads(r['notice'])['events']) if kind=='inspections' and u['role']=='member' and r.get('notice') else r['version']
   if ident(d['version'])!=expected:fail(409,'Версия изменилась')
   new={'plans':plan_action,'checklists':checklist_action,'inspections':inspection_action}[kind](c,u,r,d);res=200,detail(c,u,kind,new)
  c.execute('RELEASE schedule9_change');return res
 except Exception as e:
  c.execute('ROLLBACK TO schedule9_change');c.execute('RELEASE schedule9_change')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Дубликат или конфликт'}
  if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError,binascii.Error,UnicodeError)):return 400,{'error':'Некорректные данные или недоступный контур'}
  raise
