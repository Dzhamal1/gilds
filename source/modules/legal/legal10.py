"""Часть 10: жизненный цикл локального юридического дела и HTTP API.

Остальные обязанности вынесены в legal10_common/schema, legal10_access,
legal10_evidence и legal10_finance; публичные имена сохранены для старых
интеграций, тестов и предыдущих режимов. Нет внешней подачи, подписи или оплаты.
"""
import hashlib,json,re,sqlite3
import access
from organization import Reject,fail,now,j
from domain_text import register_casefold
from legal10_common import (BASE,LEGAL,AUTHORIZERS,KINDS,ACTION_KINDS,MONETARY,OUTGOING,EVENTS,
                           FILE_KINDS,MAX_FILE,MAX_CENTS,LABELS,p12,enabled,table,ident,txt,exact,
                           hashobj,today,day,cents,money,atomic)
from legal10_schema import init,init_schema
from legal10_access import (live,org_exists,seed_scope,revoke_scope,scopes,extra_roles,person,root_live,
                           covers,require_case,distinct,role_still_live,seed_mandate,revoke_mandate,
                           matching_mandates,narrow)
from legal10_evidence import file_payload,save_file,verify_file,evidence_refs,reverify
from legal10_finance import (finance_stamp,finance_live,full_coverage,has_unallocated_receipt,
                            create_finance_packet,packet_raw,packet_current,finance_packet_detail)

def history(c,r,u,event,reason,target='case',target_id=None,version=None,details=None):
 c.execute('INSERT INTO legal10_history(case_id,target,target_id,version,event,actor,role,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],target,target_id or r['id'],version if version is not None else r['version'],event,u['login'],u['role'],now(),reason,j(details or {})))
def bump(c,r,u,event,reason,changes=None,details=None):
 fields=changes or {};v=r['version']+1
 if c.execute('UPDATE legal10_cases SET version=?,updated_at=?'+(' ,'+','.join(k+'=?' for k in fields) if fields else '')+' WHERE id=? AND version=?',(v,now(),*fields.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия дела изменилась')
 history(c,r,u,event,reason,version=v,details=details)

def make_source(c,org,contract,spec,case=None,file_id=None):
 exact(spec,{'kind','id','version','reference'});kind=spec['kind'];reference=txt(spec['reference'],'ссылка на учебный источник',500)
 if kind=='manual':
  if spec['id'] is not None or spec['version'] is not None:raise ValueError('Ручное основание не имеет внешнего ID')
  return {'kind':kind,'id':None,'version':None,'reference':reference,'quality':'recorded_only','contract_id':contract}
 if kind=='contract':
  id=ident(spec['id']);version=ident(spec['version'])
  if id!=contract:fail(404,'Договор недоступен')
  q=c.execute('SELECT e.id,e.title,e.data,m.version,m.workflow,m.organization FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.registry=4 AND e.id=? AND m.organization=?',(id,org)).fetchone()
  if not q:fail(404,'Договор недоступен')
  if q['version']!=version or q['workflow']!='confirmed':fail(409,'Договор не подтверждён или версия изменилась')
  d=json.loads(q['data']);return {'kind':kind,'id':id,'version':version,'reference':reference,'quality':'confirmed_record','contract_id':id,'title':q['title'],'number':d.get('number'),'data_sha256':hashobj(d)}
 if kind=='risk_handoff':
  if not table(c,'risk_handoffs8'):fail(404,'Пакет недоступен')
  id=ident(spec['id']);version=ident(spec['version'])
  q=c.execute("""SELECT h.*,r.organization,r.contract_id,r.version current_version,r.state risk_state FROM risk_handoffs8 h JOIN risk_cases8 r ON r.id=h.case_id WHERE h.id=? AND r.organization=? AND h.target='legal'""",(id,org)).fetchone()
  if not q or q['contract_id']!=contract:fail(404,'Пакет недоступен')
  if q['state']!='ready' or q['case_version']!=version or q['current_version']!=version or q['risk_state']!='confirmed':fail(409,'Пакет риска не подтверждён или устарел')
  ev=[]
  for x in json.loads(q['evidence_ids']):
   f=c.execute('SELECT id,sha256,content,source,reference,description FROM risk_evidence8 WHERE id=? AND case_id=?',(x,q['case_id'])).fetchone()
   if not f:fail(409,'Доказательство пакета недоступно')
   if f['content'] is not None and hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность пакета')
   ev.append({'id':f['id'],'sha256':f['sha256'] or hashobj([f['source'],f['reference'],f['description']])})
  if not ev:fail(409,'Нужна опись доказательств пакета')
  return {'kind':kind,'id':id,'version':version,'reference':reference,'quality':'risk_signal','contract_id':contract,'risk_case_id':q['case_id'],'evidence':ev}
 if kind=='finance_packet':
  id=ident(spec['id']);version=ident(spec['version']);p=packet_raw(c,id)
  if p['org_id']!=org:fail(404,'Финансовый пакет недоступен')
  if version!=1 or not packet_current(c,p):fail(409,'Финансовый пакет устарел')
  return {'kind':kind,'id':id,'version':1,'reference':reference,'quality':json.loads(p['source_snapshot'])['quality'],'contract_id':contract,'packet_sha256':p['source_hash'],'snapshot':json.loads(p['source_snapshot'])}
 raise ValueError('Вид источника')
def source_current(c,r):
 f=verify_file(c,r['id'],r['source_file_id']);old=json.loads(r['source']);s=make_source(c,r['org_id'],r['contract_id'],{k:old[k] for k in ('kind','id','version','reference')})
 s['basis_sha256']=f['sha256']
 return hashobj(s)==r['source_hash']

class CaseReadContext:
 """Проверки одного дела в рамках одного ответа, без глобального кэша прав.

 Доступ, назначение участников и актуальность основания зависят от БД.
 Повтор одного расчёта для каждого проекта из этого дела — лишний SQL;
 новое чтение или любое действие создаёт собственный контекст.
 """
 def __init__(self,c,u,r):
  self.c=c;self.u=u;self.r=r;self._roles={};self._live_people={};self._versions={};self._person=None;self._fresh=None
  self.read=covers(c,u,r['org_id'],r['id'])
 def covered(self,roles):
  key=frozenset(roles)
  if key not in self._roles:self._roles[key]=bool(self.read and covers(self.c,self.u,self.r['org_id'],self.r['id'],roles))
  return self._roles[key]
 def user_person(self):
  if self._person is None:self._person=person(self.c,self.u)
  return self._person
 def fresh(self):
  if self._fresh is None:
   try:self._fresh=bool(source_current(self.c,self.r))
   except Reject:self._fresh=False
  return self._fresh
 def still_live(self,login,role,key):
  args=(login,role,key)
  if args not in self._live_people:self._live_people[args]=role_still_live(self.c,self.r,*args)
  return self._live_people[args]
 def compatible_version(self,a):
  key=(a['case_version'],a['kind'],a['state'])
  if key not in self._versions:self._versions[key]=compatible_case_version(self.c,self.r,a)
  return self._versions[key]

def case_caps(c,u,r,context=None):
 ctx=context or CaseReadContext(c,u,r)
 counsel=ctx.covered({'legal_counsel'});lead=ctx.covered({'legal_lead'})
 independent=lead and u['login']!=r['actor'] and ctx.user_person()!=r['actor_person']
 active=r['state']!='closed';opened=r['state']=='open';fresh=ctx.fresh()
 close=json.loads(r['close_request']) if r['close_request'] else None
 return {'open':bool(independent and r['state']=='draft' and fresh and ctx.still_live(r['actor'],r['actor_role'],r['actor_person'])),'analysis':bool(counsel and active),'upload':bool(counsel and active),'refresh_source':bool(counsel and active),'deadline':bool(counsel and opened),'verify_deadline':bool(lead and opened),
 'event':bool(counsel and opened),'verify_event':bool(lead and opened),'create_action':bool(counsel and opened and fresh and r['analysis']),
 'request_close':bool(counsel and opened),'close':bool(lead and opened and close and close['actor']!=u['login'] and close['person']!=ctx.user_person() and fresh)}
def compatible_case_version(c,r,a):
 if r['version']==a['case_version']:return True
 if not p12() or a['kind']!='cf_payout' or a['state'] not in {'reviewed','authorized_local','council_refused'} or r['version']<a['case_version']:return False
 rows=c.execute("SELECT version,event,details FROM legal10_history WHERE case_id=? AND target='case' AND version>? AND version<=? ORDER BY version",(r['id'],a['case_version'],r['version'])).fetchall()
 if [x['version'] for x in rows]!=list(range(a['case_version']+1,r['version']+1)):return False
 for event in rows:
  if event['event']!='upload':return False
  try:
   details=json.loads(event['details'])
   if set(details)!={'file_id'}:return False
   verify_file(c,r['id'],details['file_id'],{'council_protocol'})
  except (Reject,ValueError,TypeError):return False
 return True
def action_caps(c,u,a,r,context=None):
 out={k:False for k in ('review','return','reject','authorize','council_record','council_confirm')}
 if a['state'] not in {'draft','reviewed','council_recorded'} or u['role'] not in {'legal_lead','council','council_secretary'}|AUTHORIZERS:
  return out,[]
 ctx=context or CaseReadContext(c,u,r)
 lead=ctx.covered({'legal_lead'})
 distinctlead=lead and u['login']!=a['actor'] and ctx.user_person()!=a['actor_person']
 try:
  fresh=bool(r['state']=='open' and ctx.compatible_version(a) and ctx.fresh() and ctx.still_live(a['actor'],a['actor_role'],a['actor_person']) and (a['state']=='draft' or a['reviewer'] is not None and ctx.still_live(a['reviewer'],'legal_lead',a['reviewer_person'])))
 except Reject:fresh=False
 council=ctx.covered({'council'});secretary=ctx.covered({'council_secretary'})
 if council:council=ctx.user_person() not in {a['actor_person'],a['reviewer_person']} and u['login'] not in {a['actor'],a['reviewer']}
 if secretary:secretary=ctx.user_person() not in {a['actor_person'],a['reviewer_person'],a['protocol_person']} and u['login'] not in {a['actor'],a['reviewer'],a['protocol_actor']}
 mandates=[]
 if fresh and a['state']=='reviewed' and a['kind']!='cf_payout' and ctx.covered(AUTHORIZERS):
  if ctx.user_person() not in {a['actor_person'],a['reviewer_person']} and u['login'] not in {a['actor'],a['reviewer']}:
   mandates=matching_mandates(c,u,a)
   try:monetary_gate(r,a)
   except Reject:mandates=[]
 if p12() and a['kind']=='cf_payout':
  council=bool(council or secretary);secretary=False
  if council and a['state']=='reviewed' and fresh:
   try:payout_snapshot(c,a['id'])
   except Reject:council=False
 return {'review':bool(distinctlead and a['state']=='draft' and fresh),'return':bool(distinctlead and a['state']=='draft'),'reject':bool(distinctlead and a['state']=='draft'),
 'authorize':bool(mandates),'council_record':bool(council and a['state']=='reviewed' and a['kind']=='cf_payout' and fresh),'council_confirm':bool(secretary and a['state']=='council_recorded' and a['kind']=='cf_payout' and fresh)},mandates
def raw_action(c,u,id):
 q=c.execute('SELECT case_id FROM legal10_actions WHERE id=?',(ident(id),)).fetchone()
 if not q:fail(404,'Проект недоступен')
 r=require_case(c,u,q['case_id']);a=dict(c.execute('SELECT * FROM legal10_actions WHERE id=?',(id,)).fetchone());return a,r
def action_view(c,u,a,r,context=None):
 if u['role']=='uit':return {k:a[k] for k in ('id','case_id','version','state','created_at')}
 out={k:v for k,v in a.items() if k not in {'actor_person','reviewer_person','authorizer_person','protocol_person'}};out['evidence']=json.loads(a['evidence']);out['protocol']=json.loads(a['protocol']) if a['protocol'] else None
 out['capabilities'],ms=action_caps(c,u,a,r,context)
 out['mandates']=[{k:m[k] for k in ('id','action_kind','action_id','start','end','basis','issuer','evidence_id','max_amount_cents','fund')} for m in ms]
 out.update(sent_at=None,external_action=False,payment_created=False,legal_signature=False,local_only=True)
 return out
def action_detail(c,u,id):
 a,r=raw_action(c,u,id);return action_view(c,u,a,r)
def case_detail(c,u,id):
 # Права и версии источника фиксируются на время одного снимка чтения.
 with atomic(c,'legal_case_detail'):
  return _case_detail(c,u,id)

def _case_detail(c,u,id):
 r=require_case(c,u,id)
 if u['role']=='uit':return {k:r[k] for k in ('id','version','state','created_at','updated_at')}
 out={k:v for k,v in r.items() if k!='actor_person'}
 out['source']=json.loads(r['source']);out['analysis_evidence']=json.loads(r['analysis_evidence']) if r['analysis_evidence'] else []
 out['close_request']=json.loads(r['close_request']) if r['close_request'] else None
 if out['close_request']:out['close_request'].pop('person',None)
 out['files']=[]
 for x in c.execute('SELECT id,kind,name,mime,size,sha256,actor,stamp,version,content FROM legal10_files WHERE case_id=? ORDER BY id',(id,)):
  p=dict(x);raw=p.pop('content')
  if len(raw)!=p['size'] or hashlib.sha256(raw).hexdigest()!=p['sha256']:fail(409,'Нарушена целостность доказательства')
  out['files'].append(p)
 out['deadlines']=[]
 for x in c.execute('SELECT * FROM legal10_deadlines WHERE case_id=? ORDER BY due_at,id',(id,)):
  p={k:v for k,v in dict(x).items() if k!='actor_person'};p['overdue_signal']=p['state']=='verified' and p['due_at']<today();out['deadlines'].append(p)
 out['events']=[{k:v for k,v in dict(x).items() if k!='actor_person'}|{'money_received':False} for x in c.execute('SELECT * FROM legal10_events WHERE case_id=? ORDER BY observed_at,id',(id,))]
 out['history']=[dict(x)|{'details':json.loads(x['details'])} for x in c.execute('SELECT * FROM legal10_history WHERE case_id=? ORDER BY id',(id,))]
 context=CaseReadContext(c,u,r)
 out['actions']=[action_view(c,u,dict(x),r,context) for x in c.execute('SELECT * FROM legal10_actions WHERE case_id=? ORDER BY id',(id,))]
 out['notices']=[dict(x) for x in c.execute('SELECT * FROM legal10_notices WHERE case_id=? ORDER BY id',(id,))]
 fresh=context.fresh()
 out['source_current']=fresh;out['capabilities']=case_caps(c,u,r,context)
 out['readiness']=[{'key':'source','label':'Актуальный документированный источник','status':'ready' if fresh else 'missing'},
  {'key':'analysis','label':'Правовой анализ и редакция нормы','status':'ready' if r['analysis'] and r['normative_basis'] else 'missing'},
  {'key':'deadlines','label':'Проверка внесённых сроков','status':'ready' if all(d['state']=='verified' for d in out['deadlines']) and out['deadlines'] else 'missing' if out['deadlines'] else 'unknown'},
  {'key':'events','label':'Наблюдаемые события и доказательства','status':'ready' if out['events'] and all(e['state']=='verified' for e in out['events']) else 'missing' if out['events'] else 'unknown'}]
 out.update(local_only=True,claim_quality=out['source'].get('quality','recorded_only'),payment_created=False,sent_at=None)
 return out

def create_case(c,u,d):
 exact(d,{'kind','org_id','contract_id','source','title','subject','parties','claim_amount','fund','basis','reason'})
 org=ident(d['org_id']);contract=d['contract_id'];kind=d['kind'];fund=d['fund'];amount=cents(d['claim_amount']);why=txt(d['reason'])
 if not org_exists(c,org) or not covers(c,u,org,roles={'legal_counsel'}):fail(404,'Организация недоступна')
 if kind not in KINDS or fund not in {None,'VV','ODO'}:raise ValueError('Вид дела/фонда')
 if contract is not None:
  ident(contract)
  if not table(c,'co_meta') or not c.execute('SELECT 1 FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.id=? AND e.registry=4 AND m.organization=?',(contract,org)).fetchone():fail(404,'Договор недоступен')
 title=txt(d['title'],'наименование дела',250);subject=txt(d['subject'],'предмет',1000);parties=txt(d['parties'],'учебные стороны',1000)
 with atomic(c,'legal_create'):
  source=make_source(c,org,contract,d['source'])
  if source['kind']=='finance_packet':
   s=source['snapshot']
   if fund!=s['fund'] and not(s['fund']=='OPERATING' and fund is None):fail(409,'Фонд не соответствует финансовому основанию')
   if amount is not None and (s['recorded_remaining_cents'] is None or amount>s['recorded_remaining_cents']):fail(409,'Требование не соответствует наблюдённому финансовому основанию')
  # Validate raw evidence before inserting the case.
  _,_,_,raw=file_payload(d['basis']);source['basis_sha256']=hashlib.sha256(raw).hexdigest();sha=hashobj(source)
  old=c.execute("SELECT id,contract_id,subject,parties,claim_amount_cents,fund FROM legal10_cases WHERE org_id=? AND kind=? AND title=? AND source_hash=? AND state<>'closed'",(org,kind,title,sha)).fetchone()
  if old:
   # Повтор того же основания идемпотентен, но нельзя молча потерять
   # изменённые сумму, фонд или предмет. Нужна явная сверка существующего дела.
   if tuple(old[k] for k in ('contract_id','subject','parties','claim_amount_cents','fund'))!=(contract,subject,parties,amount,fund):
    fail(409,'Дело по этому основанию существует с другими реквизитами; требуется сверка')
   return case_detail(c,u,old['id'])
  id=c.execute('INSERT INTO legal10_cases(org_id,contract_id,kind,title,subject,parties,claim_amount_cents,fund,source,source_hash,actor,actor_role,actor_person,reason,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(org,contract,kind,title,subject,parties,amount,fund,j(source),sha,u['login'],u['role'],person(c,u),why,now(),now())).lastrowid
  f=save_file(c,id,u,d['basis'])
  # Source file pointer is immutable after creation; the INSERT has no circular
  # FK because a file belongs to its already-created case. Advance CAS once.
  r=dict(c.execute('SELECT * FROM legal10_cases WHERE id=?',(id,)).fetchone())
  bump(c,r,u,'create',why,{'source_file_id':f},{'source_hash':sha,'basis_id':f})
  if kind=='cf_threat':
   recipients=set()
   for role in ('director','legal_lead'):
    for q in c.execute('SELECT DISTINCT login FROM legal10_scopes WHERE role=? AND scope_kind=\'organization\' AND scope_id=?',(role,org)):
     if covers(c,{'login':q['login'],'role':role},org,id,{role}):recipients.add((role,q['login']))
    if not any(x[0]==role for x in recipients):recipients.add((role,None))
   for role,login in sorted(recipients,key=lambda x:(x[0],x[1] or '')):c.execute('INSERT INTO legal10_notices(case_id,target_role,recipient,created_at) VALUES(?,?,?,?)',(id,role,login,now()))
 return case_detail(c,u,id)

def case_action(c,u,id,d):
 if not isinstance(d,dict):raise ValueError('Поля действия')
 action=d.get('action');required={'version','action','reason'}
 fields={'open':set(),'analysis':{'analysis','normative_basis','evidence_ids'},'upload':{'file'},'refresh_source':{'source','basis'},'deadline':{'deadline_type','normative_basis','observed_at','due_at','evidence_id'},'verify_deadline':{'deadline_id'},'event':{'event_kind','observed_at','reference','evidence_id'},'verify_event':{'event_id'},'request_close':{'resolution_kind','evidence_id'},'close':set()}
 if action not in fields:raise ValueError('Действие дела')
 exact(d,required|fields[action],{'action_id','amount'} if action=='event' else set())
 version=ident(d['version']);why=txt(d['reason'],'основание',2000)
 lead=action in {'open','verify_deadline','verify_event','close'};roles={'legal_lead'} if lead else {'legal_counsel'}
 with atomic(c,'legal_case_action'):
  r=require_case(c,u,id,roles)
  if r['version']!=version or r['state']=='closed':fail(409,'Версия дела изменилась или дело завершено')
  changes={};details={}
  if action=='open':
   distinct(c,u,(r['actor'],r['actor_person']))
   if not role_still_live(c,r,r['actor'],r['actor_role'],r['actor_person']):fail(409,'Назначение регистратора больше не действует')
   if r['state']!='draft' or not source_current(c,r):fail(409,'Материал не актуален или уже открыт')
   changes={'state':'open'}
  elif action=='analysis':
   refs=evidence_refs(c,id,d['evidence_ids']);changes={'analysis':txt(d['analysis'],'правовой анализ',4000),'normative_basis':txt(d['normative_basis'],'применимая норма и редакция',2000),'analysis_evidence':j(refs)}
   details={'evidence':refs}
  elif action=='upload':
   f=save_file(c,id,u,d['file']);details={'file_id':f}
  elif action=='refresh_source':
   s=make_source(c,r['org_id'],r['contract_id'],d['source']);old=json.loads(r['source'])
   if s['kind']!=old['kind'] or s['kind'] in {'contract','risk_handoff'} and s['id']!=old['id']:fail(409,'Нельзя сменить предмет дела через обновление источника')
   if s['kind']=='finance_packet' and (s['snapshot']['source_kind'],s['snapshot']['source_id'])!=(old['snapshot']['source_kind'],old['snapshot']['source_id']):fail(409,'Нельзя сменить финансовое требование')
   f=save_file(c,id,u,d['basis']);s['basis_sha256']=verify_file(c,id,f)['sha256'];sha=hashobj(s)
   if sha==r['source_hash']:fail(409,'Источник не изменился')
   details={'previous_source':old,'previous_hash':r['source_hash'],'new_hash':sha};changes={'source':j(s),'source_hash':sha,'source_file_id':f,'close_request':None}
  else:
   if r['state']!='open':fail(409,'Сначала независимая проверка и открытие дела')
   if action=='deadline':
    f=verify_file(c,id,d['evidence_id']);obs=day(d['observed_at']);due=day(d['due_at'],True)
    if due<obs:raise ValueError('Срок предшествует подтверждённому событию')
    typ=txt(d['deadline_type'],'вид срока',100);norm=txt(d['normative_basis'],'процессуальное основание и редакция')
    q=c.execute('INSERT INTO legal10_deadlines(case_id,deadline_type,normative_basis,observed_at,due_at,evidence_id,evidence_sha256,actor,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(id,typ,norm,obs,due,f['id'],f['sha256'],u['login'],person(c,u),why,now())).lastrowid;details={'deadline_id':q}
   elif action in {'verify_deadline','verify_event'}:
    t='legal10_deadlines' if action=='verify_deadline' else 'legal10_events';key='deadline_id' if action=='verify_deadline' else 'event_id'
    q=c.execute(f'SELECT * FROM {t} WHERE id=? AND case_id=?',(ident(d[key]),id)).fetchone()
    if not q:fail(404,'Запись недоступна')
    distinct(c,u,(q['actor'],q['actor_person']));f=verify_file(c,id,q['evidence_id'])
    if q['state']!='pending' or f['sha256']!=q['evidence_sha256']:fail(409,'Запись или доказательство изменились')
    if action=='verify_event' and q['event_kind'] in OUTGOING:check_observed_action(c,r,q['event_kind'],q['action_id'],q['observed_at'])
    c.execute(f"UPDATE {t} SET state='verified',verified_by=?,verified_at=?,verify_reason=? WHERE id=?",(u['login'],now(),why,q['id']));details={key:q['id']}
   elif action=='event':
    kind=d['event_kind']
    if kind not in EVENTS:raise ValueError('Тип наблюдаемого события')
    f=verify_file(c,id,d['evidence_id'],{'court_document','external_record','financial_document'} if kind in {'court_decision_final','cf_entitlement_confirmed'} else {'delivery_proof','external_record'} if kind in OUTGOING else None);obs=day(d['observed_at']);ref=txt(d['reference'],'номер/источник наблюдения',500);aid=d.get('action_id');val=cents(d.get('amount'))
    if kind in OUTGOING:check_observed_action(c,r,kind,aid,obs)
    elif aid is not None:fail(409,'Связь проекта допустима только для соответствующего наблюдаемого действия')
    q=c.execute('INSERT INTO legal10_events(case_id,event_kind,observed_at,reference,evidence_id,evidence_sha256,action_id,amount_cents,actor,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(id,kind,obs,ref,f['id'],f['sha256'],aid,val,u['login'],person(c,u),why,now())).lastrowid;details={'event_id':q,'money_received':False}
   elif action=='request_close':
    if d['resolution_kind'] not in {'paid_verified','procedure_completed_unpaid','other_documented'}:raise ValueError('Основание завершения')
    f=verify_file(c,id,d['evidence_id']);p={'kind':d['resolution_kind'],'evidence_id':f['id'],'sha256':f['sha256'],'actor':u['login'],'person':person(c,u),'reason':why}
    changes={'close_request':j(p)}
   elif action=='close':
    p=json.loads(r['close_request']) if r['close_request'] else None
    if not p:fail(409,'Нет мотивированного проекта завершения')
    distinct(c,u,(p['actor'],p['person']));f=verify_file(c,id,p['evidence_id'])
    if f['sha256']!=p['sha256'] or not source_current(c,r):fail(409,'Основание завершения устарело')
    if c.execute("SELECT 1 FROM legal10_deadlines WHERE case_id=? AND state='pending' UNION ALL SELECT 1 FROM legal10_events WHERE case_id=? AND state='pending' UNION ALL SELECT 1 FROM legal10_actions WHERE case_id=? AND state IN ('draft','reviewed','council_recorded')",(id,id,id)).fetchone():fail(409,'Сохраняются непроверенные материалы или проекты')
    s=json.loads(r['source'])
    if p['kind']=='paid_verified' and not(s['kind']=='finance_packet' and s['snapshot']['quality']=='settled_verified'):fail(409,'Нет подтверждённой финансовой сверки полного получения')
    if p['kind']!='paid_verified' and not c.execute("SELECT 1 FROM legal10_events WHERE case_id=? AND state='verified' AND event_kind IN ('procedure_terminated','court_decision_final','appeal_result','other_documented')",(id,)).fetchone():fail(409,'Нет проверенного окончательного процессуального результата')
    for start,terminal in [('appeal_pending',('appeal_result','procedure_terminated')),('enforcement_open',('procedure_terminated',))]:
     pending=c.execute("SELECT observed_at,id FROM legal10_events WHERE case_id=? AND state='verified' AND event_kind=? ORDER BY observed_at DESC,id DESC LIMIT 1",(id,start)).fetchone()
     if pending and not c.execute("SELECT 1 FROM legal10_events WHERE case_id=? AND state='verified' AND event_kind IN ("+','.join('?'*len(terminal))+") AND (observed_at>? OR observed_at=? AND id>?)",(id,*terminal,pending['observed_at'],pending['observed_at'],pending['id'])).fetchone():fail(409,'Процессуальная стадия остаётся открытой')
    changes={'state':'closed'};details={'resolution_kind':p['kind'],'money_received':p['kind']=='paid_verified'}
  bump(c,r,u,action,why,changes,details)
 return case_detail(c,u,id)

def monetary_gate(r,a):
 s=json.loads(r['source'])
 if a['amount_cents'] is None:
  if a['kind'] in MONETARY and (r['kind']=='debt' or r['claim_amount_cents'] is not None or s['kind']=='finance_packet'):fail(409,'Нужен проверенный конкретный размер денежного требования')
  return
 if r['claim_amount_cents'] is None or a['amount_cents']>r['claim_amount_cents']:fail(409,'Размер проекта не соответствует документированному вопросу')
 if a['fund']!=r['fund']:fail(409,'Фонд проекта не соответствует делу')
 if a['kind'] in MONETARY:
  s=json.loads(r['source'])
  if s['kind']!='finance_packet' or s['snapshot'].get('quality')!='verified_financial_basis' or s['snapshot'].get('verified_claim_cents') is None or a['amount_cents']>s['snapshot']['verified_claim_cents']:fail(409,'Нет проверенного финансового основания взыскания; допускается только проект вопроса')
def create_action(c,u,id,d):
 exact(d,{'version','kind','title','body','basis','evidence_ids','amount','fund','reason'});kind=d['kind'];why=txt(d['reason'])
 if kind not in ACTION_KINDS or d['fund'] not in {None,'VV','ODO'}:raise ValueError('Вид проекта/фонда')
 with atomic(c,'legal_action_create'):
  r=require_case(c,u,id,{'legal_counsel'})
  if r['version']!=ident(d['version']) or r['state']!='open' or not source_current(c,r):fail(409,'Дело не открыто или версия/источник изменились')
  if not r['analysis'] or not r['normative_basis']:fail(409,'Нужен правовой анализ и редакция нормы')
  reverify(c,id,json.loads(r['analysis_evidence']));refs=evidence_refs(c,id,d['evidence_ids']);amount=cents(d['amount'])
  if kind=='cf_payout' and (r['kind']!='cf_threat' or d['fund'] not in {'VV','ODO'} or amount is None or amount<=0):fail(409,'Проект решения Совета только по конкретному КФ и сумме')
  aid=c.execute('INSERT INTO legal10_actions(case_id,case_version,source_hash,kind,title,body,basis,evidence,amount_cents,fund,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(id,r['version'],r['source_hash'],kind,txt(d['title'],'наименование',250),txt(d['body'],'проект',4000),txt(d['basis'],'правовое основание',2000),j(refs),amount,d['fund'],u['login'],u['role'],person(c,u),why,now())).lastrowid
  history(c,r,u,'draft_action',why,'action',aid,1,{'kind':kind,'local_only':True})
 return action_detail(c,u,aid)

def check_observed_action(c,r,kind,aid,obs):
 if aid is None:fail(409,'Нужно отдельное подтверждение конкретного проекта')
 a=c.execute('SELECT * FROM legal10_actions WHERE id=? AND case_id=?',(ident(aid),r['id'])).fetchone()
 if not a or a['kind']!=OUTGOING[kind] or a['state']!='authorized_local' or not a['authorized_at'] or obs<a['authorized_at'][:10] or a['source_hash']!=r['source_hash']:fail(409,'Нет соответствующего актуального локального подтверждения')
 # The observation is documentary, not an actual send. If the underlying
 # authority has been revoked/expired before registration, do not manufacture
 # a verified outgoing fact; it remains a question for independent review.
 if a['mandate_id'] is not None:
  who={'login':a['authorizer'],'role':a['authorizer_role']}
  if not any(m['id']==a['mandate_id'] for m in matching_mandates(c,who,dict(a))):fail(409,'Полномочие подтверждения больше не действует')
def council_protocol(c,r,a,p):
 exact(p,{'number','date','listed','present','recused','for_votes','against','abstained','outcome','evidence_id','basis'})
 vals=[p[k] for k in ('listed','present','recused','for_votes','against','abstained')]
 if any(type(n) is not int or n<0 or n>1000 for n in vals):raise ValueError('Фактические итоги внешнего заседания')
 listed,present,recused,y,n,ab=vals;counted=present-recused
 if listed<1 or present>listed or present*2<=listed or recused>present or counted<=0 or y+n+ab!=counted or p['outcome'] not in {'approve','refuse'} or p['outcome']=='approve' and y*2<=counted:fail(409,'Нет согласованной описи состава, кворума и результата внешнего протокола')
 f=verify_file(c,r['id'],p['evidence_id'],{'council_protocol'})
 return {'number':txt(p['number'],'номер протокола',150),'date':day(p['date']),'listed':listed,'present':present,'recused':recused,'for_votes':y,'against':n,'abstained':ab,'outcome':p['outcome'],'basis':txt(p['basis'],'внешнее основание'), 'evidence_id':f['id'],'evidence_sha256':f['sha256'],'local_only':True,'voting_in_system':False}
def payout_gate(c,r,a):
 if a['kind']!='cf_payout' or r['kind']!='cf_threat' or a['fund'] not in {'VV','ODO'} or a['amount_cents'] is None or a['amount_cents']<=0:fail(409,'Нет конкретного проекта решения по КФ')
 monetary_gate(r,a)
 if not c.execute("SELECT 1 FROM legal10_events WHERE case_id=? AND state='verified' AND event_kind IN ('court_decision_final','cf_entitlement_confirmed') AND amount_cents=?",(r['id'],a['amount_cents'])).fetchone():fail(409,'Нет проверенного документированного факта требования на указанную сумму')
def payout_native_read(c,u,id):
 try:
  a,r=raw_action(c,u,id)
  return bool(u['role']!='uit' and a['kind']=='cf_payout')
 except (Reject,ValueError,TypeError,KeyError):return False

def payout_snapshot(c,action_id):
 """Trusted exact Council source adapter: reviewed proposal or sealed local binding.

 No member debt is a compensation liability. The strict cumulative source
 requires separately reviewed typed financial documentary proof and verified
 entitlement, exact amount/fund, and does not create any movement.
 """
 q=c.execute('SELECT * FROM legal10_actions WHERE id=?',(ident(action_id),)).fetchone()
 if not q:fail(404,'Проект выплаты недоступен')
 a=dict(q);raw=c.execute('SELECT * FROM legal10_cases WHERE id=?',(a['case_id'],)).fetchone()
 if not raw:fail(404,'Дело недоступно')
 r=dict(raw)
 if a['state'] not in {'reviewed','authorized_local','council_refused'} or r['state']!='open' or not compatible_case_version(c,r,a) or r['source_hash']!=a['source_hash'] or not source_current(c,r):fail(409,'Нет актуального независимо проверенного проекта выплаты')
 if not a['reviewer'] or not role_still_live(c,r,a['actor'],a['actor_role'],a['actor_person']) or not role_still_live(c,r,a['reviewer'],'legal_lead',a['reviewer_person']) or a['actor']==a['reviewer'] or a['actor_person']==a['reviewer_person']:fail(409,'Нет действительной независимой юридической проверки')
 refs=json.loads(a['evidence']);reverify(c,r['id'],refs)
 if not any(x['kind']=='financial_document' for x in refs):fail(409,'Нет проверенного финансового документа в составе проекта выплаты')
 analysis_refs=json.loads(r['analysis_evidence']);reverify(c,r['id'],analysis_refs)
 payout_gate(c,r,a)
 entitlement=[]
 for ev in c.execute("SELECT * FROM legal10_events WHERE case_id=? AND state='verified' AND event_kind IN ('court_decision_final','cf_entitlement_confirmed') AND amount_cents=? ORDER BY id",(r['id'],a['amount_cents'])):
  f=verify_file(c,r['id'],ev['evidence_id'],{'court_document','external_record','financial_document'})
  if f['sha256']!=ev['evidence_sha256']:fail(409,'Доказательство размера требования изменилось')
  entitlement.append({k:ev[k] for k in ('id','event_kind','observed_at','amount_cents','evidence_id','evidence_sha256','verified_by','verified_at')})
 if not entitlement:fail(409,'Нет документированного подтверждённого основания требования')
 protocol=None
 if a['state'] in {'authorized_local','council_refused'}:
  protocol=json.loads(a['protocol']) if a['protocol'] else None
  if not protocol or not protocol.get('governance_decision_id') or protocol.get('outcome')!=('approved' if a['state']=='authorized_local' else 'refused') or hashobj(protocol)!=a['protocol_hash']:fail(409,'Нет удостоверенного решения Совета')
  f=verify_file(c,r['id'],protocol['evidence_id'],{'council_protocol'})
  if f['sha256']!=protocol['protocol_sha256']:fail(409,'Копия протокола изменилась')
 payload={'outcome':'approve','amount_cents':a['amount_cents'],'fund':a['fund']}
 digest={'action':{k:a[k] for k in ('id','case_id','case_version','source_hash','kind','title','body','basis','amount_cents','fund','state','version','actor','reviewer','reviewed_at','review_reason')},
  'source':json.loads(r['source']),'source_hash':r['source_hash'],'case_id':r['id'],'org_id':r['org_id'],'contract_id':r['contract_id'],'analysis':r['analysis'],'normative_basis':r['normative_basis'],'analysis_evidence':analysis_refs,'reviewed_evidence':refs,'entitlement':entitlement,'source_payload':payload,'sealed_protocol':protocol}
 links=[{'registry':1,'entry_id':r['org_id']}]
 if r['contract_id'] is not None:links.append({'registry':4,'entry_id':r['contract_id']})
 return {'module':'legal10','id':a['id'],'version':a['version'],'sha256':hashobj(digest),'links':links,'source_payload':payload,'local_only':True}

def action_step(c,u,id,d):
 if not isinstance(d,dict):raise ValueError('Действие проекта')
 action=d.get('action')
 if action not in {'review','return','reject','authorize','council_record','council_confirm'}:raise ValueError('Действие')
 if p12() and action=='council_confirm':fail(403,'Только единое удостоверенное решение Совета в части 12')
 exact(d,{'version','action','reason'}|({'mandate_id'} if action=='authorize' else {'governance_decision_id','evidence_id'} if p12() and action=='council_record' else {'protocol'} if action=='council_record' else set()));version=ident(d['version']);why=txt(d['reason'])
 with atomic(c,'legal_action_step'):
  a,r=raw_action(c,u,id)
  role={'review':{'legal_lead'},'return':{'legal_lead'},'reject':{'legal_lead'},'authorize':AUTHORIZERS,'council_record':({'council','council_secretary'} if p12() else {'council'}),'council_confirm':{'council_secretary'}}[action]
  require_case(c,u,r['id'],role)
  if a['version']!=version or r['state']!='open':fail(409,'Версия проекта изменилась или дело завершено')
  distinct(c,u,(a['actor'],a['actor_person']),*(([(a['reviewer'],a['reviewer_person'])] if action not in {'review','return','reject'} else [])),*(([(a['protocol_actor'],a['protocol_person'])] if action=='council_confirm' else [])))
  if action not in {'return','reject'}:
   if not role_still_live(c,r,a['actor'],a['actor_role'],a['actor_person']):fail(409,'Назначение автора проекта больше не действует')
   if action in {'authorize','council_record','council_confirm'} and not role_still_live(c,r,a['reviewer'],'legal_lead',a['reviewer_person']):fail(409,'Назначение независимого проверяющего больше не действует')
   if not compatible_case_version(c,r,a) or r['source_hash']!=a['source_hash'] or not source_current(c,r):fail(409,'Дело, источник или доказательства изменились; требуется новый проект')
   reverify(c,r['id'],json.loads(a['evidence']));reverify(c,r['id'],json.loads(r['analysis_evidence']))
  changes={};governance=None
  if action in {'review','return','reject'}:
   if a['state']!='draft':fail(409,'Проект уже рассмотрен')
   changes={'state':{'review':'reviewed','return':'returned','reject':'rejected'}[action],'reviewer':u['login'],'reviewer_person':person(c,u),'review_reason':why,'reviewed_at':now()}
  elif action=='authorize':
   if a['kind']=='cf_payout':fail(403,'Выплату КФ рассматривает только Совет по документированному протоколу')
   if a['state']!='reviewed':fail(409,'Нет независимой проверки проекта')
   mid=ident(d['mandate_id'])
   if not any(m['id']==mid for m in matching_mandates(c,u,a)):fail(403,'Нет действующего полномочия на конкретное дело и действие')
   monetary_gate(r,a)
   changes={'state':'authorized_local','authorizer':u['login'],'authorizer_role':u['role'],'authorizer_person':person(c,u),'mandate_id':mid,'authorization_reason':why,'authorized_at':now()}
  elif action=='council_record':
   if a['state']!='reviewed':fail(409,'Нет независимой юридической проверки')
   payout_gate(c,r,a)
   if p12():
    current=payout_snapshot(c,a['id'])
    try:import next12_integration as integration
    except ImportError:fail(409,'Единый удостоверенный протокол Совета недоступен')
    result,src=integration.verified_profile(c,u,ident(d['governance_decision_id']),'compensation_payout','legal10',a['id'],a['version'])
    payload=result.get('source_payload') or {};resolution=payload.get('outcome')
    if src['sha256']!=current['sha256'] or src['version']!=a['version'] or result.get('outcome')!='approved' or resolution not in {'approve','refuse'} or payload|{'outcome':'approve'}!=current['source_payload']:fail(409,'Сумма, фонд или результат Совета не соответствуют точному проекту')
    f=verify_file(c,r['id'],d['evidence_id'],{'council_protocol'})
    if f['sha256']!=result.get('protocol_sha256'):fail(409,'Локальная копия протокола не соответствует удостоверенному доказательству')
    p={'governance_decision_id':result['id'],'source_version':a['version'],'source_sha256':src['sha256'],'outcome':'approved' if resolution=='approve' else 'refused','source_payload':result['source_payload'],'protocol_sha256':f['sha256'],'evidence_id':f['id'],'governance_protocol_evidence_id':result.get('protocol_evidence_id'),'held_on':result.get('held_on'),'chair_attestation':result.get('chair_attestation'),'secretary_attestation':result.get('secretary_attestation'),'meeting':result.get('meeting'),'local_only':True,'voting_in_system':False,'payment_created':False}
    governance=(integration,result,src)
    changes={'state':'authorized_local' if resolution=='approve' else 'council_refused','protocol':j(p),'protocol_hash':hashobj(p),'protocol_actor':u['login'],'protocol_person':person(c,u),'protocol_confirmed_by':(result.get('secretary_attestation') or {}).get('actor'),'authorizer':u['login'],'authorizer_role':u['role'],'authorizer_person':person(c,u),'authorization_reason':why,'authorized_at':now()}
   else:
    p=council_protocol(c,r,a,d['protocol'])
    changes={'state':'council_recorded','protocol':j(p),'protocol_hash':hashobj(p),'protocol_actor':u['login'],'protocol_person':person(c,u)}
  else:
   if a['state']!='council_recorded':fail(409,'Нет зарегистрированного внешнего протокола')
   payout_gate(c,r,a);p=json.loads(a['protocol'])
   if hashobj(p)!=a['protocol_hash'] or verify_file(c,r['id'],p['evidence_id'],{'council_protocol'})['sha256']!=p['evidence_sha256']:fail(409,'Протокол/доказательство изменились')
   if not covers(c,{'login':a['protocol_actor'],'role':'council'},r['org_id'],r['id'],{'council'}):fail(409,'Назначение регистратора протокола больше не действует')
   changes={'state':'authorized_local' if p['outcome']=='approve' else 'council_refused','protocol_confirmed_by':u['login'],'authorizer':u['login'],'authorizer_role':u['role'],'authorizer_person':person(c,u),'authorization_reason':why,'authorized_at':now()}
  if c.execute('UPDATE legal10_actions SET version=version+1,'+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),id,version)).rowcount!=1:fail(409,'Версия проекта изменилась')
  if governance is not None:
   integration,result,src=governance;integration.record_application(c,u,result,src)
  history(c,r,u,action,why,'action',id,version+1,{'state':changes['state'],'local_only':True,'sent_at':None,'payment_created':False})
 return action_detail(c,u,id)

def scope_filter(c,u,org_col,case_col=None):
 if root_live(c,u):return '1=1',[]
 ss=scopes(c,u);orgs=sorted({x['scope_id'] for x in ss if x['scope_kind']=='organization'});cases=sorted({x['scope_id'] for x in ss if x['scope_kind']=='case'})
 cond=org_col+' IN (SELECT value FROM json_each(?))';args=[j(orgs)]
 if case_col is not None:cond+=' OR '+case_col+' IN (SELECT value FROM json_each(?))';args.append(j(cases))
 return '('+cond+')',args
def qv(q,k,default=None):
 v=q.get(k,default)
 if isinstance(v,list):
  if len(v)!=1:raise ValueError('Фильтр')
  v=v[0]
 return v
def qnum(q,k,default,low,high):
 v=qv(q,k,str(default))
 if type(v) is int:n=v
 elif isinstance(v,str) and v.isascii() and v.isdigit() and len(v)<=19:n=int(v)
 else:raise ValueError('Параметр страницы')
 if not low<=n<=high:raise ValueError('Параметр страницы')
 return n
def list_results(c,u,which,query):
 if set(query)-{'limit','cursor','state','kind','q','org_id'}:raise ValueError('Неизвестный фильтр')
 limit=qnum(query,'limit',25,1,100);cursor=qnum(query,'cursor',0,0,2**63-1)
 # Bound all counts/search/pagination by live scope before reading business fields.
 if which=='finance-packets':
  if finance_live(c,u):
   import finance11_ledger as l
   ids=l.scope_accounts(c,u,'review_reconciliation');wf='x.account_id IN (SELECT value FROM json_each(?))';args=[j(ids)]
  elif root_live(c,u):wf='1=1';args=[]
  elif u and u.get('role') in {'legal_counsel','legal_lead'}:wf,args=scope_filter(c,u,'x.org_id')
  else:wf='0=1';args=[]
  base=' FROM legal10_finance_packets x';states=None;kcol='x.source_kind';orgcol='x.org_id'
 elif which=='cases':
  wf,args=scope_filter(c,u,'x.org_id','x.id');base=' FROM legal10_cases x';states={'draft','open','closed'};kcol='x.kind';orgcol='x.org_id'
 else:
  wf,args=scope_filter(c,u,'r.org_id','r.id');base=' FROM legal10_actions x JOIN legal10_cases r ON r.id=x.case_id';states={'draft','reviewed','returned','rejected','council_recorded','council_refused','authorized_local'};kcol='x.kind';orgcol='r.org_id'
 filters=[wf];state=qv(query,'state')
 if state is not None:
  if states is None or state not in states:raise ValueError('Состояние')
  filters.append('x.state=?');args.append(state)
 kind=qv(query,'kind')
 if kind is not None:
  choices=KINDS if which=='cases' else ACTION_KINDS if which=='actions' else {'obligation','loan_handoff'}
  if kind not in choices:raise ValueError('Вид записи')
  if u and u.get('role')=='uit':fail(403,'Технический фильтр недоступен')
  filters.append(kcol+'=?');args.append(kind)
 org=qv(query,'org_id')
 if org is not None:
  if u and u.get('role')=='uit':fail(403,'Технический фильтр недоступен')
  filters.append(orgcol+'=?');args.append(qnum(query,'org_id',0,1,2**63-1))
 q=qv(query,'q','')
 if not isinstance(q,str) or len(q)>150:raise ValueError('Поиск')
 technical=bool(u and u.get('role')=='uit')
 if q:
  register_casefold(c);needle=q.casefold()
  cols=['CAST(x.id AS TEXT)']
  if which!='finance-packets':cols+=['x.state']
  if not technical and which in {'cases','actions'}:cols+=['x.title','x.kind']
  # instr — буквальный поиск: % и _ в запросе не становятся шаблоном.
  filters.append('('+' OR '.join("instr(guild_text_casefold("+x+"),?)>0" for x in cols)+')');args.extend([needle]*len(cols))
 base+=' WHERE '+' AND '.join(filters);total=c.execute('SELECT count(*)'+base,args).fetchone()[0]
 fields='x.id,x.created_at'
 if which=='cases':
  fields+=',x.version,x.state' + (',x.org_id,x.contract_id,x.kind,x.title,x.claim_amount_cents,x.fund,x.updated_at,x.actor' if not technical else '')
 elif which=='actions':
  fields+=',x.case_id,x.version,x.state' + (',x.kind,x.title,x.actor,x.amount_cents,x.fund,x.reviewer,r.org_id' if not technical else '')
 else:fields+=',1 version'+(',x.org_id,x.source_kind,x.as_of,x.source_hash,json_extract(x.source_snapshot,\'$.quality\') quality,json_extract(x.source_snapshot,\'$.recorded_remaining_cents\') recorded_remaining_cents' if not technical else '')
 rows=[dict(x) for x in c.execute('SELECT '+fields+base+(' AND x.id<?' if cursor else '')+' ORDER BY x.id DESC LIMIT ?',(*args,*([cursor] if cursor else []),limit+1))]
 if which=='actions':
  for x in rows:x.update(sent_at=None,external_action=False,payment_created=False)
 if which=='finance-packets':can_create=finance_live(c,u)
 elif which=='cases':can_create=bool(u and u.get('role')=='legal_counsel' and any(x['scope_kind']=='organization' for x in scopes(c,u)))
 else:can_create=False
 return {'items':rows[:limit],'total':total,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'can_create':can_create}
def route(path):
 m=re.fullmatch(re.escape(BASE)+r'/(cases|actions|finance-packets)(?:/([1-9][0-9]{0,17})(?:/(action|actions|files/([1-9][0-9]{0,17})))?)?',path)
 return (m.group(1),int(m.group(2)) if m.group(2) else None,m.group(3),int(m.group(4)) if m.group(4) else None) if m else None
def get(c,u,path,query):
 r=route(path)
 if not r:return None
 which,id,action,file_id=r
 try:
  if not u:fail(401,'Войдите')
  if not live(c,u):fail(403,'Учётная запись недоступна')
  if id is None:return 200,list_results(c,u,which,query)
  if action:
   if which!='cases' or file_id is None:fail(404,'Не найдено')
   q=require_case(c,u,id)
   if u['role']=='uit':fail(404,'Доказательство недоступно')
   f=verify_file(c,q['id'],file_id);return 200,f['content'],f['mime'],f['name']
  return 200,{'cases':case_detail,'actions':action_detail,'finance-packets':finance_packet_detail}[which](c,u,id)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 r=route(path)
 if not r:return None
 which,id,action,file_id=r
 try:
  if not u:fail(401,'Войдите')
  if not live(c,u):fail(403,'Учётная запись недоступна')
  if id is None:
   create={'cases':create_case,'finance-packets':create_finance_packet}.get(which)
   if not create:fail(404,'Проект создаётся в конкретном деле')
   return 201,create(c,u,d)
  if which=='cases' and action=='action':return 200,case_action(c,u,id,d)
  if which=='cases' and action=='actions':return 201,create_action(c,u,id,d)
  if which=='actions' and action=='action':return 200,action_step(c,u,id,d)
  fail(404,'Не найдено')
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}
 except sqlite3.IntegrityError:return 409,{'error':'Конфликт версии закрытого документа'}
 except sqlite3.OperationalError as e:
  if 'locked' in str(e).lower() or 'busy' in str(e).lower():return 409,{'error':'Конфликт параллельной операции'}
  raise

def seed(c,credentials):
 """Совместимая точка входа для мастера учебного запуска."""
 from legal10_seed import seed as seed_training
 return seed_training(c,credentials)
