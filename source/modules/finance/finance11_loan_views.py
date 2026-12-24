"""Проекции для карточек и списков учебных исторических займов и размещений.
 Техническая роль получает только явно разрешённые реквизиты; финансовые
 суммы — из проверенной области, подтвержденные и плановые раздельно.
 Страница использует пакетные запросы, а не построение каждой карточки.
 """
import collections,json
import finance11_ledger as l
from finance11_loan_schema import TYPES
from finance11_loan_store import (scoped, rv, review_state, voided, terms_schedule, latest_term, initial_term,
                                 ACTIVE, active_rows, pending_terms, security_links, current_security, linked_security,
                                 review_batch)
from finance11_loan_math import date_calc,loan_summary,placement_summary
from organization import fail,j,now
from domain_text import register_casefold

def review_projection(r,review):
 d={k:v for k,v in r.items() if k!='actor_person'}
 d.update(state=review['state'] if review else 'pending',version=2 if review else 1,local_only=True)
 if review:d['review']={k:v for k,v in review.items() if k!='reviewer_person'}
 return d

def projected(c,entity,r):return review_projection(r,rv(c,entity,r['id']))

def term_detail(c,u,id):
 r=scoped(c,u,'terms',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','loan_id','terms_version','account_id')}|{'state':review_state(c,'terms',id)}
 l.require_account(c,u,r['account_id'],'business')
 return projected(c,'terms',r)|{'schedule':terms_schedule(c,id),'capabilities':caps(c,u,'terms',r)}

def placement_term_detail(c,u,id):
 r=scoped(c,u,'placement_terms',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','placement_id','terms_version','account_id')}|{'state':review_state(c,'placement_terms',id)}
 l.require_account(c,u,r['account_id'],'business');return projected(c,'placement_terms',r)|{'capabilities':caps(c,u,'placement_terms',r)}

def allocation_detail(c,u,id):
 r=scoped(c,u,'allocation',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','loan_id','placement_id','reverses_id')}|{'state':review_state(c,'allocation',id),'version':2 if rv(c,'allocation',id) else 1}
 l.require_account(c,u,r['account_id'],'business')
 d=projected(c,'allocation',r);d['compensated']=bool(c.execute("SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=z.id AND v.state='confirmed' WHERE z.reverses_id=?",(id,)).fetchone())
 d['capabilities']=caps(c,u,'allocation',r)|{'reverse':l.authorize(c,u,r['account_id'],'propose') and d['state']=='confirmed' and r['reverses_id'] is None and not d['compensated'] and not c.execute("SELECT 1 FROM f11_loan_allocations a LEFT JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.reverses_id=? AND v.item_id IS NULL",(id,)).fetchone()}
 return d

def security_detail(c,u,id):
 r=scoped(c,u,'security',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','security_version','previous_id')}|{'state':review_state(c,'security',id)}
 l.require_account(c,u,r['account_id'],'business')
 d=projected(c,'security',r);d['links']=security_links(c,id);d['valuation_status']='unknown' if r['valuation_cents'] is None else 'conflict' if r['quality']=='conflict' else 'expired' if r['valuation_valid_until'] and r['valuation_valid_until']<l.today() else 'unverified' if r['quality']=='unknown' else 'recorded';d['valuation_expired']=bool(r['valuation_valid_until'] and r['valuation_valid_until']<l.today())
 d['term_status']='unknown' if r['expires_at'] is None else 'expired' if r['expires_at']<l.today() else 'recorded'
 d['notice']='Документарный предел и оценка обеспечения не являются денежным остатком или основанием автоматического взыскания.'
 d['capabilities']=caps(c,u,'security',r)|{'revise':l.authorize(c,u,r['account_id'],'propose') and d['state']=='confirmed' and (current_security(c,r['account_id'],r['security_key']) or {}).get('id')==id}
 return d

def caps(c,u,entity,r):
 review=l.authorize(c,u,r['account_id'],'review') and u['role']=='finance_chief' and u['login']!=r['actor'] and l.person(c,u)!=r['actor_person'] and rv(c,entity,r['id']) is None
 # The initial terms are only approved together with the original observation.
 if entity in {'terms','placement_terms'} and r['terms_version']==1:review=False
 author={'login':r['actor'],'role':r['actor_role']}
 confirm=review and l.authorize(c,author,r['account_id'],'propose') and l.person(c,author)==r['actor_person']
 return {'confirm':bool(confirm),'return':bool(review),'reject':bool(review)}

def state_of(c,entity,r):
 state=review_state(c,entity,r['id'])
 return 'voided' if state=='confirmed' and entity in {'loan','placement'} and voided(c,entity,r['id']) else state

def child_allocations(c,entity,id):
 field='loan_id' if entity=='loan' else 'placement_id'
 rows=[dict(x) for x in c.execute('SELECT * FROM f11_loan_allocations WHERE '+field+'=? ORDER BY id',(id,))]
 reviews=review_batch(c,'allocation',[r['id'] for r in rows]);return [review_projection(r,reviews.get(r['id'])) for r in rows]

def term_history(c,entity,id):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 rows=[dict(x) for x in c.execute(f'SELECT * FROM {TYPES[te]} WHERE {field}=? ORDER BY terms_version',(id,))]
 reviews=review_batch(c,te,[r['id'] for r in rows]);return [review_projection(r,reviews.get(r['id'])) for r in rows]

def loan_detail(c,u,id,as_of=None):
 r=scoped(c,u,'loan',id,'read');state=state_of(c,'loan',r)
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','created_at')}|{'state':state,'version':2 if rv(c,'loan',id) else 1}
 l.require_account(c,u,r['account_id'],'business');d=projected(c,'loan',r);d['state']=state
 date=date_calc(as_of);term=latest_term(c,'loan',id,date)
 # Pending initial proposal displays its own proposed terms, not approved facts.
 if term is None and state!='confirmed':term=initial_term(c,'loan',id)
 slots=terms_schedule(c,term['id']) if term else []
 d['terms']=(projected(c,'terms',term)|{'schedule':slots}) if term else None;d['terms_history']=term_history(c,'loan',id)
 ar=active_rows(c,'loan_id',id,date);d['summary']=loan_summary(r,term,slots,ar,state,date)
 d['allocations']=child_allocations(c,'loan',id)
 d['security']=[{k:x[k] for k in ('id','security_key','security_version','kind','limit_cents','linked_limit_cents','valuation_cents','valuation_date','valuation_valid_until','expires_at','quality')} for x in linked_security(c,id)]
 d['handoffs']=[dict(x)|{'sent_at':None} for x in c.execute("SELECT h.id,CASE WHEN v.state='confirmed' THEN 'ready' ELSE COALESCE(v.state,'pending') END state FROM f11_loan_handoffs h LEFT JOIN f11_loan_reviews v ON v.entity='handoff' AND v.item_id=h.id WHERE h.loan_id=? ORDER BY h.id",(id,))]
 vr=[dict(x) for x in c.execute('SELECT * FROM f11_loan_voids WHERE loan_id=? ORDER BY id',(id,))];vmap=review_batch(c,'void',[x['id'] for x in vr]);d['voids']=[review_projection(x,vmap.get(x['id'])) for x in vr]
 op=l.authorize(c,u,r['account_id'],'propose') and state=='confirmed'
 d['capabilities']=caps(c,u,'loan',r)|{'create_terms':bool(op and not pending_terms(c,'loan',id)),'create_allocation':bool(op),'create_handoff':bool(op),'void_observation':bool(op and not active_rows(c,'loan_id',id))}
 d['historical_only']=True
 return d

def placement_detail(c,u,id,as_of=None):
 r=scoped(c,u,'placement',id,'read');state=state_of(c,'placement',r)
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','created_at')}|{'state':state,'version':2 if rv(c,'placement',id) else 1}
 l.require_account(c,u,r['account_id'],'business');d=projected(c,'placement',r);d['state']=state
 date=date_calc(as_of);term=latest_term(c,'placement',id,date)
 if term is None and state!='confirmed':term=initial_term(c,'placement',id)
 d['terms']=projected(c,'placement_terms',term) if term else None;d['terms_history']=term_history(c,'placement',id);ar=active_rows(c,'placement_id',id,date);d['summary']=placement_summary(r,term,ar,state,date)
 d['allocations']=child_allocations(c,'placement',id)
 vr=[dict(x) for x in c.execute('SELECT * FROM f11_loan_voids WHERE placement_id=? ORDER BY id',(id,))];vmap=review_batch(c,'void',[x['id'] for x in vr]);d['voids']=[review_projection(x,vmap.get(x['id'])) for x in vr]
 op=l.authorize(c,u,r['account_id'],'propose') and state=='confirmed'
 d['capabilities']=caps(c,u,'placement',r)|{'create_terms':bool(op and not pending_terms(c,'placement',id)),'create_allocation':bool(op),'void_observation':bool(op and not active_rows(c,'placement_id',id))}
 return d

def handoff_detail(c,u,id):
 r=scoped(c,u,'handoff',id,'read');state=review_state(c,'handoff',id)
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','loan_id')}|{'state':'ready' if state=='confirmed' else state,'sent_at':None}
 l.require_account(c,u,r['account_id'],'business')
 d=projected(c,'handoff',r);d['snapshot']=json.loads(r['snapshot']);d.update(state='ready' if state=='confirmed' else state,sent_at=None,sanction_created=False,external_transfer=False,capabilities=caps(c,u,'handoff',r))
 return d

def void_detail(c,u,id):
 r=scoped(c,u,'void',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','loan_id','placement_id')}|{'state':review_state(c,'void',id)}
 l.require_account(c,u,r['account_id'],'business');return projected(c,'void',r)|{'capabilities':caps(c,u,'void',r),'legal_debt_cancelled':False}

def details(c,u,entity,id,as_of=None):
 return {'loan':lambda:loan_detail(c,u,id,as_of),'placement':lambda:placement_detail(c,u,id,as_of),
 'terms':lambda:term_detail(c,u,id),'placement_terms':lambda:placement_term_detail(c,u,id),
 'allocation':lambda:allocation_detail(c,u,id),'security':lambda:security_detail(c,u,id),
 'handoff':lambda:handoff_detail(c,u,id),'void':lambda:void_detail(c,u,id)}[entity]()

def batch_summaries(c,entity,rows,date):
 if not rows:return {}
 ids=[r['id'] for r in rows];te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 # One batched query per data class, not one query per record.
 candidates=c.execute(f"""SELECT t.*,v.state review_state FROM {TYPES[te]} t LEFT JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=t.id
 WHERE t.{field} IN (SELECT value FROM json_each(?)) AND (t.terms_version=1 OR (v.state='confirmed' AND t.effective_from<=?))
 ORDER BY t.terms_version DESC""",(te,j(ids),date)).fetchall()
 terms={};initial={}
 for r in candidates:
  x=dict(r);target=x[field]
  if x['terms_version']==1:initial[target]=x
  if x['review_state']=='confirmed' and x['effective_from']<=date and target not in terms:terms[target]=x
 # Тот же выбор версии, что и в карточке: проект показывает план,
 # но не превращает плановые суммы в подтверждённый остаток.
 for r in rows:
  if r['id'] not in terms and r['state']!='confirmed' and r['id'] in initial:
   terms[r['id']]=initial[r['id']]
 term_ids=[t['id'] for t in terms.values()];slots=collections.defaultdict(list)
 if entity=='loan' and term_ids:
  for x in c.execute('SELECT * FROM f11_loan_schedule WHERE terms_id IN (SELECT value FROM json_each(?)) ORDER BY due_at,id',(j(term_ids),)):slots[x['terms_id']].append(dict(x))
 alloc=collections.defaultdict(list)
 for r in c.execute('SELECT a.*,e.booking_date,EXISTS(SELECT 1 FROM f11_events z WHERE z.reverses_id=e.id) bank_reversed FROM f11_loan_allocations a JOIN f11_events e ON e.id=a.event_id'+ACTIVE+f' AND a.{field} IN (SELECT value FROM json_each(?)) AND e.booking_date<=?',(j(ids),date)):alloc[r[field]].append(dict(r))
 out={}
 for r in rows:
  t=terms.get(r['id']);state=r['state']
  if entity=='loan':summary=loan_summary(r,t,slots[t['id']] if t else [],alloc[r['id']],state,date)
  else:summary=placement_summary(r,t,alloc[r['id']],state,date)
  out[r['id']]=summary
 return out

def list_items(c,u,entity,query):
 if set(query)-{'limit','cursor','account_id','fund','state','q','org_id','as_of'}:raise ValueError('Неизвестный фильтр')
 ids=l.scope_accounts(c,u,'read');limit=l.qnumber(query,'limit',25,1,100);cursor=l.qnumber(query,'cursor',0,0,2**63-1)
 if not ids:return {'items':[],'total':0,'next_cursor':None,'can_create':False}
 date=date_calc(l.qvalue(query,'as_of',None));where=['x.account_id IN (SELECT value FROM json_each(?))'];args=[j(ids)]
 state="COALESCE(v.state,'pending')"
 if entity in {'loan','placement'}:
  field='loan_id' if entity=='loan' else 'placement_id'
  state=f"""CASE WHEN v.state='confirmed' AND EXISTS(SELECT 1 FROM f11_loan_voids z JOIN f11_loan_reviews w ON w.entity='void' AND w.item_id=z.id AND w.state='confirmed' WHERE z.{field}=x.id) THEN 'voided' ELSE COALESCE(v.state,'pending') END"""
 elif entity=='handoff':state="CASE WHEN v.state='confirmed' THEN 'ready' ELSE COALESCE(v.state,'pending') END"
 if l.qvalue(query,'account_id') is not None:where.append('x.account_id=?');args.append(l.qnumber(query,'account_id',0,1,2**63-1))
 fund=l.qvalue(query,'fund')
 if fund is not None:
  if fund not in l.FUNDS:raise ValueError('Фонд')
  where.append('a.fund=?');args.append(fund)
 org=l.qvalue(query,'org_id')
 if org is not None:
  if entity!='loan' or u['role']=='uit':fail(403,'Фильтр организации недоступен')
  where.append('x.org_id=?');args.append(l.qnumber(query,'org_id',0,1,2**63-1))
 st=l.qvalue(query,'state')
 if st is not None:
  allowed={'pending','confirmed','returned','rejected'}|({'voided'} if entity in {'loan','placement'} else {'ready'} if entity=='handoff' else set())
  if st not in allowed:raise ValueError('Состояние')
  if entity=='handoff' and st=='confirmed':st='ready'
  where.append('('+state+')=?');args.append(st)
 q=l.qvalue(query,'q','')
 if not isinstance(q,str) or len(q)>150:raise ValueError('Поиск')
 if q:
  register_casefold(c);needle=q.casefold()
  cols=['CAST(x.id AS TEXT)','CAST(x.account_id AS TEXT)',state]
  if u['role']!='uit':
   cols+=['a.alias']
   if entity in {'loan','placement'}:cols+=['x.contract_number','x.payer_ref']
   if entity=='loan':cols+=['CAST(x.org_id AS TEXT)']
   if entity=='security':cols+=['x.security_key','x.kind']
   if entity=='allocation':cols+=['x.component','CAST(x.event_id AS TEXT)']
  where.append('('+' OR '.join(f'instr(guild_text_casefold({x}),?)>0' for x in cols)+')');args.extend([needle]*len(cols))
 base=f' FROM {TYPES[entity]} x JOIN f11_accounts a ON a.id=x.account_id LEFT JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=x.id WHERE '+' AND '.join(where);params=[entity,*args]
 total=c.execute('SELECT count(*)'+base,params).fetchone()[0]
 more=' AND x.id<?' if cursor else '';p=params+([cursor] if cursor else [])
 common='x.id,x.account_id,x.created_at,'+state+' state,CASE WHEN v.item_id IS NULL THEN 1 ELSE 2 END version'
 if u['role']=='uit':
  fields=common
  for k in {'terms':['loan_id','terms_version'],'placement_terms':['placement_id','terms_version'],'allocation':['loan_id','placement_id','reverses_id'],'security':['security_version','previous_id'],'handoff':['loan_id'],'void':['loan_id','placement_id']}.get(entity,[]):fields+=',x.'+k
 else:
  # Select projected columns, not raw handoff snapshots or physical person keys.
  business={
   'loan':['org_id','episode','contract_number','contract_date','issued_at','principal_cents','disbursement_event_id','payer_ref','usage_quality'],
   'placement':['contract_number','placed_at','nominal_cents','debit_event_id','payer_ref'],
   'terms':['loan_id','terms_version','previous_terms_id','effective_from','maturity_date','interest_basis'],
   'placement_terms':['placement_id','terms_version','previous_terms_id','effective_from','maturity_date','planned_interest_cents','interest_basis'],
   'allocation':['loan_id','placement_id','terms_id','placement_terms_id','slot_key','component','event_id','amount_cents','reverses_id'],
   'security':['security_key','security_version','previous_id','kind','limit_cents','expires_at','valuation_cents','valuation_date','valuation_valid_until','quality'],
   'handoff':['loan_id','snapshot_hash'],
   'void':['loan_id','placement_id']}
  fields=common+','+','.join('x.'+k for k in business[entity])+',x.actor,x.actor_person,x.reason,v.reviewer,a.alias,a.fund'
  t=now().replace("'","''")
  fields+=",EXISTS(SELECT 1 FROM f11_scopes s JOIN accounts aa ON aa.login=s.login AND aa.role='finance_operator' AND aa.active=1 JOIN f11_people pp ON pp.login=s.login WHERE s.login=x.actor AND x.actor_role='finance_operator' AND pp.person_key=x.actor_person AND s.role='finance_operator' AND s.revoked_at IS NULL AND s.start<='"+t+"' AND s.end>'"+t+"' AND (s.scope_kind='account' AND s.scope_id=CAST(x.account_id AS TEXT) OR s.scope_kind='fund' AND s.scope_id=a.fund)) author_active"

 rows=[dict(x) for x in c.execute('SELECT '+fields+base+more+' ORDER BY x.id DESC LIMIT ?',(*p,limit+1))]
 next_cursor=rows[limit-1]['id'] if len(rows)>limit else None;rows=rows[:limit]
 if u['role']!='uit':
  sums=batch_summaries(c,entity,rows,date) if entity in {'loan','placement'} else {}
  review_ids=set(l.scope_accounts(c,u,'review'));pk=l.person(c,u) if review_ids else None
  for r in rows:
   can=bool(r['account_id'] in review_ids and r['state']=='pending' and r['actor']!=u['login'] and r['actor_person']!=pk and not(entity in {'terms','placement_terms'} and r['terms_version']==1))
   r.pop('actor_person',None);author_active=bool(r.pop('author_active'));r['capabilities']={'confirm':can and author_active,'return':can,'reject':can};r['local_only']=True
   if entity in {'loan','placement'}:r['summary']=sums[r['id']]
   if entity=='handoff':r.update(sent_at=None,sanction_created=False)
   if entity=='void':r['legal_debt_cancelled']=False
 return {'items':rows,'total':total,'next_cursor':next_cursor,'can_create':entity in {'loan','placement','allocation','security'} and bool(l.scope_accounts(c,u,'propose'))}

def member_projection(c,u,org_id):
 """No disclosure without an explicit financial representation grant.

 The present membership matrix does not automatically grant loan visibility from
 a profile role. A later explicitly authorized cabinet may use this limited
 current-episode projection; raw ledger/evidence/other members never included.
 """
 import membership7_access as m
 if u is None or u.get('role')!='member' or not m.member_can(c,u,org_id,'finance'):return []
 current=m.current(c,org_id)
 if not current or not current['active']:return []
 rows=[dict(x) for x in c.execute("""SELECT x.*, 'confirmed' state FROM f11_loans x JOIN f11_loan_reviews v ON v.entity='loan' AND v.item_id=x.id AND v.state='confirmed'
 WHERE x.org_id=? AND x.episode=? AND NOT EXISTS(SELECT 1 FROM f11_loan_voids z JOIN f11_loan_reviews w ON w.entity='void' AND w.item_id=z.id AND w.state='confirmed' WHERE z.loan_id=x.id)""",(org_id,current['episode']))]
 summaries=batch_summaries(c,'loan',rows,l.today())
 return [{'id':r['id'],'contract_number':r['contract_number'],'summary':summaries[r['id']]} for r in rows]
