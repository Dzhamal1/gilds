"""Part9 local-only planning and exact inspection assignments, not legal authority.
No external I/O, no automatic sanctions or risk-category conversion.
"""
import base64,binascii,calendar,datetime as dt,hashlib,json,os,re,sqlite3
import app,access,documents6 as doc,membership7_access as mem
from organization import Reject,fail,now,j
from control9_schema import init
from control9_calendar import POLICY,plus_month,business_days,timing,add_years,minutes,add_minutes
from control9_inspection import (can_source,inspection_source_snapshot,recheck_inspection_source,
                                 seed_source_ref,inspection_create,need_fn,inspection_file_rows,
                                 inspection_action)
BASE='/api/control9/schedule'
FUNCTIONS={'direction4':'kau','kau_lead':'kau','chair':'cc','secretary':'cc','inspector':'cc','committee':'cc','council':'council','council_reader':'council_secretary','gd':'director'}
PROCEDURES={'camera','on_site'}
ACTS={'act_read','act_create','act_revise','act_kau_review','act_chair','act_delivery','act_object','act_committee_vote','act_committee_review','act_recheck','act_close','act_handoff','finding_act_snapshot'}
MATRIX={'inspector':{'read','finding_read','finding_create','finding_evidence','finding_remediate','finding_act_snapshot','act_read','act_create','act_revise','act_recheck'},'chair':{'read','finding_read','finding_verify','finding_close','finding_act_snapshot','act_read','act_chair','act_committee_vote','act_committee_review','act_close','act_handoff'},'secretary':{'read','act_read','act_delivery','finding_act_snapshot'},'committee':{'read','finding_read','finding_verify','finding_act_snapshot','act_read','act_committee_vote','act_committee_review'},'kau_lead':{'read','act_read','act_kau_review','finding_act_snapshot'},'gd':{'read'}}

def enabled():return os.environ.get('GUILD_PART09')=='1'
def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()
def date(v):return dt.date.fromisoformat(doc.date(v))
def stamp(v):return access.stamp(v)
def text(v,name='поле',limit=2000):return doc.text(v,name,limit,True)
def ident(v):return doc.ident(v)
def table(c,k):return bool(c.execute('SELECT 1 FROM sqlite_master WHERE name=? AND type=\'table\'',(k,)).fetchone())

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
  fn=group_function(c,u,r);chair=function(c,u,'chair',r['organization'],r['id']) and clear(c,u['login'],r['organization']);r['capabilities']={'assign':chair and r['state'] in {'planned','authorized','preparing'},'authorize':function(c,u,'gd',r['organization'],r['id']) and r['state']=='planned','program':fn=='inspector' and r['state'] in {'authorized','preparing'},'attach_source':chair,'notice_prepare':fn=='secretary' and r['state']=='preparing','notice_approve':fn=='chair','notice_queue':fn=='secretary','notice_transmit':fn=='secretary','notice_deliver':fn=='secretary','extend_period':chair and r['state'] in {'notified','in_progress'},'start':fn=='inspector' and r['state']=='notified','answers':fn=='inspector' and r['state']=='in_progress','complete':fn=='inspector' and r['state']=='in_progress','upload_evidence':fn=='inspector' and r['state']=='in_progress','propose_source':fn=='kau_lead','finding_read':can_inspection(c,u,r['id'],'finding_read'),'act_read':can_inspection(c,u,r['id'],'act_read'),'finding_create':can_inspection(c,u,r['id'],'finding_create') and r['state'] not in {'cancelled','closed'},'act_create':can_inspection(c,u,r['id'],'act_create') and r['state']=='completed'};r['evidence']=[dict(x) for x in c.execute('SELECT id,item_id,name,mime,size,sha256,stamp FROM control9_inspection_evidence WHERE inspection_id=?',(r['id'],))];r['source_refs']=[dict(x) for x in c.execute('SELECT kind,source_id,source_version,stamp FROM control9_source_refs WHERE inspection_id=?',(r['id'],))]
 if kind!='profiles':r['history']=[dict(x) for x in c.execute('SELECT version,action,actor,stamp,reason,details FROM control9_events WHERE kind=? AND target_id=? ORDER BY version',(kind,r['id']))]
 return r

def candidate_name(c,login,role):
 # Только имя разрешённого адресата; в учебном режиме есть понятная метка персоны.
 x=c.execute('SELECT name FROM access_people WHERE login=?',(login,)).fetchone()
 if x and x[0] and x[0]!=login:return x[0]
 if table(c,'training_picker_people'):
  x=c.execute('SELECT label FROM training_picker_people WHERE login=? AND role=?',(login,role)).fetchone()
  if x:return x[0]
 return x[0] if x else login

def form_candidates(c,u,kind,id,q):
 # Ровно одна карточка, действие и функция. Не открывает общий справочник сотрудников.
 doc.exact(q,set(),{'kind','row_id','start','end','limit','offset'})
 scalar=lambda k,v='':q.get(k,[v])[0] if isinstance(q.get(k,[v]),list) else q.get(k,v)
 limit=int(scalar('limit',100));offset=int(scalar('offset',0))
 if not 1<=limit<=100 or offset<0:raise ValueError('Страница')
 r=row(c,kind,id)
 if not r or not visible(c,u,kind,r):fail(404,'Карточка недоступна')
 out=[]
 if kind=='plans':
  if not function(c,u,'direction4') or r['state']!='draft' or scalar('kind'):fail(404,'Кандидаты недоступны')
  x=plan_row(c,r,int(scalar('row_id',0)));org_id=x['organization']
  st,en=scalar('start'),scalar('end')
  if bool(st)!=bool(en):raise ValueError('Интервал')
  if st and en:
   st,en=stamp(st),stamp(en)
   if st>=en:raise ValueError('Интервал')
  candidates=c.execute("SELECT DISTINCT login,role,function FROM control9_mandates WHERE function='inspector' AND revoked_at IS NULL").fetchall()
  for a in candidates:
   who={'login':a['login'],'role':a['role']}
   if st and en:
    try:slot_check(c,r,x,a['login'],st,en)
    except Reject:continue
   elif not function(c,who,'inspector',org_id) or not clear(c,a['login'],org_id):continue
   out.append({'login':a['login'],'name':candidate_name(c,a['login'],a['role']),'function':'inspector'})
 else:
  if any(scalar(k) for k in ('row_id','start','end')):raise ValueError('Фильтр')
  action=scalar('kind')
  org_id=r['organization']
  fn=group_function(c,u,r)
  if action=='group':
   if not function(c,u,'chair',org_id,id) or not clear(c,u['login'],org_id) or r['state'] not in {'planned','authorized','preparing'}:fail(404,'Кандидаты недоступны')
   for a in c.execute("SELECT DISTINCT login,role,function FROM control9_mandates WHERE function IN ('inspector','chair','secretary','committee','kau_lead') AND revoked_at IS NULL").fetchall():
    who={'login':a['login'],'role':a['role']};f=a['function']
    if not function(c,who,f,org_id,id) or not clear(c,a['login'],org_id):continue
    if f=='inspector' and (not eligible_slot(c,a['login'],org_id,r['start'],r['end']) or slot_busy(c,a['login'],r['start'],r['end'],id) or not c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<=? AND end>=?',(a['login'],r['start'],r['end'])).fetchone()):continue
    out.append({'login':a['login'],'name':candidate_name(c,a['login'],a['role']),'function':f})
  elif action in {'notice','request'}:
   allowed=(fn=='secretary' and r['state']=='preparing' and r['program_version'] and not r['notice']) if action=='notice' else (fn in {'inspector','kau_lead'} and r['state'] in {'authorized','preparing','notified','in_progress','completed'})
   if not allowed:fail(404,'Кандидаты недоступны')
   current=mem.current(c,org_id)
   if not current or r.get('membership_episode')!=current['episode']:fail(404,'Кандидаты недоступны')
   for a in c.execute("SELECT DISTINCT login FROM membership_representatives7 WHERE org_id=?",(org_id,)).fetchall():
    who={'login':a['login'],'role':'member'}
    if live_account(c,who) and mem.member_can(c,who,org_id,'documents',action=='request'):
     out.append({'login':a['login'],'name':candidate_name(c,a['login'],'member'),'function':'recipient'})
  else:raise ValueError('Действие')
 out.sort(key=lambda x:(x['name'].casefold(),x['login'],x['function']))
 return {'items':out[offset:offset+limit],'limit':limit,'offset':offset,'total':len(out)}

def route(path):
 m=re.fullmatch(BASE+r'/(profiles|plans|checklists|inspections)(?:/([1-9][0-9]{0,17})(/action)?)?',path)
 if not m:return None
 return m[1],int(m[2]) if m[2] else None,bool(m[3])
def get(c,u,path,q):
 c.execute('SAVEPOINT schedule9_read')
 try:
  if not enabled():fail(403,'Режим недоступен')
  u=actor(c,u)
  candidate_route=re.fullmatch(BASE+r'/(plans|inspections)/([1-9][0-9]{0,17})/candidates',path)
  if candidate_route:return 200,form_candidates(c,u,candidate_route[1],int(candidate_route[2]),q)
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
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректные данные или недоступный контур'}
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
