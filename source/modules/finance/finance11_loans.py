"""Команды исторических учебных займов, размещений и обеспечения.
Не создаёт реальную выдачу, перечисление, санкцию или платёж.
Наблюдения, изменения условий и распределения проходят независимое утверждение.
Расчёты, схема, запросы и проекции вынесены в отдельные модули.
"""
import hashlib,json,re,sqlite3
import app,finance11_ledger as l
from organization import Reject,fail,now,j
# Совместимые импорты API: вызывающие модули продолжают использовать прежние имена.
from finance11_loan_math import (MAX_SLOTS, amount, optional_amount, checked_inn, schedule,
                                 term_basis, component_totals, date_calc, loan_summary, placement_summary)
from finance11_loan_schema import TYPES, init_schema
from finance11_loan_store import (table, row, scoped, rv, review_state, voided, active_observation,
                                 terms_schedule, latest_term, initial_term, ACTIVE, active_loan_allocated,
                                 active_loan_allocated_map, has_loan_event_reference, active_rows, pending_terms,
                                 compensated, security_links, current_security, linked_security, review_batch)
from finance11_loan_views import (review_projection, projected, term_detail, placement_term_detail,
                                 allocation_detail, security_detail, caps, state_of, child_allocations, term_history,
                                 loan_detail, placement_detail, handoff_detail, void_detail, details, batch_summaries,
                                 list_items, member_projection)

BASE='/api/finance11'
# A conservative PILOT gate, not a legal conclusion about statutory eligibility.
HISTORICAL_LOAN_BEFORE='2026-01-01'


KINDS={'pledge','surety','guarantee','assignment','other'}

def init():
 with app.connect() as c:init_schema(c)

def hashobj(v):return hashlib.sha256(j(v).encode()).hexdigest()
def proof(c,account,id,kinds,date=None):
 e=l.verify_evidence(c,account,l.ident(id),date)
 if e['source_kind'] not in kinds:fail(409,'Вид документа не соответствует основанию')
 return e

def actor_fields(c,u,why):return u['login'],u['role'],l.person(c,u),l.txt(why,'основание',2000),now()
def operator(c,u,account):
 a=l.require_account(c,u,account,'propose')
 if u['role']!='finance_operator':fail(403,'Наблюдение оформляет назначенный оператор')
 return a
def independent(c,u,r):
 l.require_account(c,u,r['account_id'],'review')
 if u['role']!='finance_chief' or u['login']==r['actor'] or l.person(c,u)==r['actor_person']:fail(403,'Требуется независимый главный бухгалтер')
def save_review(c,u,entity,r,action,why):
 state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
 c.execute('INSERT INTO f11_loan_reviews VALUES(?,?,2,?,?,?,?,?)',(entity,r['id'],state,u['login'],l.person(c,u),why,now()))
def membership_at(c,org,episode,issued,payer):
 if not table(c,'entries'):fail(404,'Организация недоступна')
 e=c.execute('SELECT data FROM entries WHERE id=? AND registry=1',(l.ident(org),)).fetchone()
 if not e:fail(404,'Организация недоступна')
 inn=checked_inn(json.loads(e['data']))
 if payer!=inn:fail(409,'Контрагент расхода не соответствует подтверждённому заёмщику; иное основание в пилоте не применяется')
 if not table(c,'membership_episode_events7') or not table(c,'membership_exit_orders7'):fail(409,'История эпизодов и прекращения членства недоступна')
 q=c.execute('SELECT * FROM membership_episode_events7 WHERE org_id=? AND effective_date<=? ORDER BY effective_date DESC,version DESC LIMIT 1',(org,issued)).fetchone()
 if not q or not q['active'] or q['episode']!=l.ident(episode):fail(409,'Эпизод членства не подтверждён на дату исторической выдачи')
 # Effective exit order overrides a membership card not yet technically updated.
 if c.execute('SELECT 1 FROM membership_exit_orders7 WHERE org_id=? AND episode=? AND effective_date<=?',(org,episode,issued)).fetchone():fail(409,'Эпизод уже прекращён на дату исторической выдачи')
 # When the historical event has an actual applied source case, its identity
 # must agree too. A changed legal identifier needs a separate verified binding;
 # the pilot never infers it from a similar name, account or payment reference.
 if 'case_id' in q.keys() and q['case_id'] is not None:
  if not table(c,'membership_cases7'):fail(409,'Историческое дело недоступно')
  source=c.execute('SELECT org_id,inn,state FROM membership_cases7 WHERE id=?',(q['case_id'],)).fetchone()
  if not source or source['org_id']!=org or source['state']!='applied' or source['inn']!=inn:fail(409,'Исторический ИНН дела не соответствует канонической записи')
 return inn
def debit(c,u,account,event,expected,date,payer):
 r=l.confirmed_event(c,u,event)
 if r['account_id']!=account:fail(404,'Факт недоступен')
 if r['kind']!='movement' or r['direction']!='debit' or not r['active'] or r['transfer_id'] is not None or r['amount_cents']!=expected or r['booking_date']!=date or r['payer_ref']!=payer:fail(409,'Нет точного действующего подтверждённого исторического расхода')
 l.verify_evidence(c,account,r['evidence_id'],date)
 return r
def collision(c,entity,account,number,event,exclude=None):
 for e,t,field in [('loan','f11_loans','disbursement_event_id'),('placement','f11_placements','debit_event_id')]:
  col='loan_id' if e=='loan' else 'placement_id'
  for q in c.execute(f"""SELECT x.id FROM {t} x LEFT JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=x.id
   WHERE (x.{field}=? OR (?=? AND x.account_id=? AND x.contract_number=? COLLATE NOCASE)) AND COALESCE(v.state,'pending') IN ('pending','confirmed')
   AND NOT EXISTS(SELECT 1 FROM f11_loan_voids z JOIN f11_loan_reviews w ON w.entity='void' AND w.item_id=z.id AND w.state='confirmed' WHERE z.{col}=x.id)""",(e,event,e,entity,account,number)):
   if e!=entity or q['id']!=exclude:fail(409,'Исторический факт или договор уже зарегистрирован')
def insert_terms(c,u,loan,version,previous,effective,maturity,basis,evidence,slots,why):
 id=c.execute('INSERT INTO f11_loan_terms(loan_id,account_id,terms_version,previous_terms_id,effective_from,maturity_date,interest_basis,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(loan['id'],loan['account_id'],version,previous,effective,maturity,basis,evidence,*actor_fields(c,u,why))).lastrowid
 for q in slots:c.execute('INSERT INTO f11_loan_schedule(terms_id,slot_key,due_at,principal_due_cents,interest_due_cents) VALUES(?,?,?,?,?)',(id,q['slot_key'],q['due_at'],q['principal_due_cents'],q['interest_due_cents']))
 return id
def create_loan(c,u,d):
 l.exact(d,{'account_id','org_id','episode','contract_number','contract_date','issued_at','principal','maturity_date','disbursement_event_id','contract_evidence_id','decision_evidence_id','payer_ref','interest_basis','schedule','reason'},{'usage_evidence_id','usage_quality'})
 with l.atomic(c,'loan_create'):
  a=operator(c,u,d['account_id']);account=a['id']
  if a['fund']!='ODO':fail(409,'Исторический займ только в КФ ОДО')
  issued=l.observed_day(d['issued_at']);contract=l.observed_day(d['contract_date']);maturity=l.day(d['maturity_date']);principal=amount(d['principal'])
  if issued>=HISTORICAL_LOAN_BEFORE or contract>issued or maturity<issued:fail(409,'Только документированное историческое наблюдение до учебной даты отсечения; новой выдачи нет')
  number=l.txt(d['contract_number'],'номер исторического договора',150);payer=l.txt(d['payer_ref'],'подтверждённый идентификатор заёмщика',200)
  membership_at(c,d['org_id'],d['episode'],issued,payer)
  event=debit(c,u,account,d['disbursement_event_id'],principal,issued,payer);collision(c,'loan',account,number,event['id'])
  p=proof(c,account,d['contract_evidence_id'],{'loan_document'},issued);dec=proof(c,account,d['decision_evidence_id'],{'decision'},issued)
  basis=term_basis(d['interest_basis']);slots=schedule(d['schedule'],principal,issued,maturity,basis)
  usage=d.get('usage_evidence_id');quality=d.get('usage_quality','unknown')
  if quality not in {'unknown','confirmed','conflict'} or quality!='unknown' and usage is None:raise ValueError('Качество документарного контроля использования')
  if usage is not None:proof(c,account,usage,{'loan_document','manual_document'},issued)
  id=c.execute('INSERT INTO f11_loans(account_id,org_id,episode,contract_number,contract_date,issued_at,principal_cents,disbursement_event_id,contract_evidence_id,decision_evidence_id,payer_ref,usage_evidence_id,usage_quality,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(account,d['org_id'],d['episode'],number,contract,issued,principal,event['id'],p['id'],dec['id'],payer,usage,quality,*actor_fields(c,u,d['reason']))).lastrowid
  insert_terms(c,u,row(c,'loan',id),1,None,issued,maturity,basis,p['id'],slots,d['reason'])
 return loan_detail(c,u,id)

def validate_terms_paid(c,loan,slots):
 total=component_totals(active_rows(c,'loan_id',loan['id']));by={x['slot_key']:x for x in slots}
 for (key,comp),paid in total.items():
  if paid<=0:continue
  if key not in by or by[key][comp+'_due_cents'] is None or by[key][comp+'_due_cents']<paid:fail(409,'Новая версия не может убрать или уменьшить уже распределённую строку графика')
def create_terms(c,u,loan_id,d):
 l.exact(d,{'base_terms_id','maturity_date','effective_from','interest_basis','evidence_id','reason','schedule'})
 with l.atomic(c,'loan_terms_create'):
  loan=scoped(c,u,'loan',loan_id,'propose');operator(c,u,loan['account_id']);active_observation(c,'loan',loan)
  base=latest_term(c,'loan',loan_id)
  if not base or base['id']!=l.ident(d['base_terms_id']) or pending_terms(c,'loan',loan_id):fail(409,'Базовая версия графика изменилась или уже есть проект')
  effective=l.observed_day(d['effective_from']);maturity=l.day(d['maturity_date'])
  if effective<base['effective_from'] or effective<loan['issued_at'] or maturity<effective:fail(409,'Даты новой версии графика')
  p=proof(c,loan['account_id'],d['evidence_id'],{'loan_document'},effective)
  if p['id']==base['evidence_id']:fail(409,'Нужно новое документированное основание версии')
  basis=term_basis(d['interest_basis']);slots=schedule(d['schedule'],loan['principal_cents'],loan['issued_at'],maturity,basis);validate_terms_paid(c,loan,slots)
  version=c.execute('SELECT max(terms_version)+1 FROM f11_loan_terms WHERE loan_id=?',(loan_id,)).fetchone()[0]
  id=insert_terms(c,u,loan,version,base['id'],effective,maturity,basis,p['id'],slots,d['reason'])
 return term_detail(c,u,id)
def insert_placement_terms(c,u,r,version,previous,effective,maturity,interest,basis,evidence,why):
 return c.execute('INSERT INTO f11_placement_terms(placement_id,account_id,terms_version,previous_terms_id,effective_from,maturity_date,planned_interest_cents,interest_basis,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['account_id'],version,previous,effective,maturity,interest,basis,evidence,*actor_fields(c,u,why))).lastrowid
def create_placement(c,u,d):
 l.exact(d,{'account_id','contract_number','placed_at','maturity_date','nominal','planned_interest','interest_basis','debit_event_id','contract_evidence_id','decision_evidence_id','payer_ref','reason'})
 with l.atomic(c,'placement_create'):
  a=operator(c,u,d['account_id']);account=a['id']
  if a['fund'] not in {'VV','ODO'}:fail(409,'Размещение относится к отдельному КФ')
  placed=l.observed_day(d['placed_at']);maturity=l.day(d['maturity_date']);nominal=amount(d['nominal'])
  if maturity<placed:raise ValueError('Срок наблюдённого размещения')
  number=l.txt(d['contract_number'],'номер наблюдённого договора размещения',150);payer=l.txt(d['payer_ref'],'подтверждённый идентификатор банка',200)
  event=debit(c,u,account,d['debit_event_id'],nominal,placed,payer);collision(c,'placement',account,number,event['id'])
  p=proof(c,account,d['contract_evidence_id'],{'loan_document','manual_document'},placed);dec=proof(c,account,d['decision_evidence_id'],{'decision'},placed)
  planned=optional_amount(d['planned_interest']);basis=term_basis(d['interest_basis'])
  if planned is not None and not basis:fail(409,'Нет договорного основания планового процента')
  id=c.execute('INSERT INTO f11_placements(account_id,contract_number,placed_at,nominal_cents,debit_event_id,contract_evidence_id,decision_evidence_id,payer_ref,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(account,number,placed,nominal,event['id'],p['id'],dec['id'],payer,*actor_fields(c,u,d['reason']))).lastrowid
  insert_placement_terms(c,u,row(c,'placement',id),1,None,placed,maturity,planned,basis,p['id'],d['reason'])
 return placement_detail(c,u,id)
def create_placement_terms(c,u,id,d):
 l.exact(d,{'base_terms_id','maturity_date','effective_from','planned_interest','interest_basis','evidence_id','reason'})
 with l.atomic(c,'placement_terms_create'):
  r=scoped(c,u,'placement',id,'propose');operator(c,u,r['account_id']);active_observation(c,'placement',r)
  base=latest_term(c,'placement',id)
  if not base or base['id']!=l.ident(d['base_terms_id']) or pending_terms(c,'placement',id):fail(409,'Базовая версия размещения изменилась')
  effective=l.observed_day(d['effective_from']);maturity=l.day(d['maturity_date'])
  if effective<base['effective_from'] or maturity<effective:raise ValueError('Даты версии размещения')
  p=proof(c,r['account_id'],d['evidence_id'],{'loan_document','manual_document'},effective)
  if p['id']==base['evidence_id']:fail(409,'Нужно новое документированное основание версии')
  interest=optional_amount(d['planned_interest']);basis=term_basis(d['interest_basis'])
  paid=component_totals(active_rows(c,'placement_id',id))[(None,'interest')]
  if interest is not None and not basis or paid and (interest is None or interest<paid):fail(409,'Нельзя убрать основание или уже учтённые проценты')
  version=c.execute('SELECT max(terms_version)+1 FROM f11_placement_terms WHERE placement_id=?',(id,)).fetchone()[0]
  tid=insert_placement_terms(c,u,r,version,base['id'],effective,maturity,interest,basis,p['id'],d['reason'])
 return placement_term_detail(c,u,tid)

def other_allocated(c,event):
 import finance11_obligations as ob
 return ob.active_allocated_cents(c,event)

def allocation_target(c,u,r,op='business'):
 entity='loan' if r.get('loan_id') is not None else 'placement'
 id=r['loan_id'] if entity=='loan' else r['placement_id']
 target=scoped(c,u,entity,id,op);active_observation(c,entity,target)
 if r.get('account_id') is not None and r['account_id']!=target['account_id']:fail(404,'Карточка недоступна')
 return entity,target
def allocation_check(c,u,r):
 entity,target=allocation_target(c,u,r);account=target['account_id'];event=l.allocation_receipt(c,u,r['event_id'])
 if event['account_id']!=account:fail(409,'Распределение только на том же счёте фонда')
 if event['payer_ref']!=target['payer_ref']:fail(409,'Не подтверждён точный контрагент исторического договора')
 if event['booking_date']<target['issued_at' if entity=='loan' else 'placed_at']:fail(409,'Поступление предшествует историческому факту')
 proof(c,account,r['evidence_id'],{'loan_document','manual_document','decision','reconciliation'},event['booking_date'])
 if type(r['amount_cents']) is not int or r['amount_cents']<=0:raise ValueError('Сумма распределения')
 if active_loan_allocated(c,event['id'])+other_allocated(c,event['id'])+r['amount_cents']>event['amount_cents']:fail(409,'Превышен нераспределённый остаток подтверждённого поступления')
 comp=r['component']
 if comp not in {'principal','interest'}:raise ValueError('Компонент распределения')
 term=latest_term(c,entity,target['id'],event['booking_date']);current=latest_term(c,entity,target['id'])
 if not term or not current:fail(409,'Нет подтверждённой версии условий на дату поступления')
 if entity=='loan':
  if term['id']!=r['terms_id']:fail(409,'Версия графика на дату поступления изменилась')
  slot=r['slot_key'];f=comp+'_due_cents'
  old=next((x for x in terms_schedule(c,term['id']) if x['slot_key']==slot),None)
  new=next((x for x in terms_schedule(c,current['id']) if x['slot_key']==slot),None)
  if not old or not new or old[f] is None or new[f] is None:fail(409,'Неизвестны документированные условия выбранной строки/компонента')
  # Current schedule may move due dates, but already allocated slots remain stable.
  cap=min(old[f],new[f]);paid=component_totals(active_rows(c,'loan_id',target['id']))[(slot,comp)]
 else:
  if term['id']!=r['placement_terms_id']:fail(409,'Версия условий размещения изменилась')
  cap=target['nominal_cents'] if comp=='principal' else term['planned_interest_cents']
  current_cap=target['nominal_cents'] if comp=='principal' else current['planned_interest_cents']
  if cap is None or current_cap is None:fail(409,'Неизвестны документированные плановые проценты')
  cap=min(cap,current_cap);paid=component_totals(active_rows(c,'placement_id',target['id']))[(None,comp)]
 if paid+r['amount_cents']>cap:fail(409,'Превышен документированный непогашенный компонент; остаток поступления не распределяется автоматически')
 return event

def create_allocation(c,u,d):
 isloan=isinstance(d,dict) and 'loan_id' in d
 l.exact(d,{'loan_id','terms_id','slot_key','event_id','component','amount','evidence_id','reason'} if isloan else {'placement_id','event_id','component','amount','evidence_id','reason'},() if isloan else {'terms_id'})
 with l.atomic(c,'loan_allocation_create'):
  entity='loan' if isloan else 'placement';target=scoped(c,u,entity,d['loan_id'] if isloan else d['placement_id'],'propose');operator(c,u,target['account_id']);active_observation(c,entity,target)
  event=l.allocation_receipt(c,u,l.ident(d['event_id']));term=latest_term(c,entity,target['id'],event['booking_date'])
  if not term:fail(409,'Нет подтверждённых условий на дату поступления')
  if 'terms_id' in d and l.ident(d['terms_id'])!=term['id']:fail(409,'Версия условий на дату поступления изменилась')
  fields={'account_id':target['account_id'],'loan_id':target['id'] if isloan else None,'placement_id':None if isloan else target['id'],'terms_id':term['id'] if isloan else None,'placement_terms_id':None if isloan else term['id'],'slot_key':l.txt(d['slot_key'],'строка графика',64) if isloan else None,'component':d['component'],'event_id':event['id'],'amount_cents':amount(d['amount']),'reverses_id':None,'evidence_id':l.ident(d['evidence_id'])}
  allocation_check(c,u,fields)
  names=list(fields);id=c.execute('INSERT INTO f11_loan_allocations('+','.join(names)+',actor,actor_role,actor_person,reason,created_at) VALUES('+','.join('?' for _ in range(len(names)+5))+')',(*fields.values(),*actor_fields(c,u,d['reason']))).lastrowid
 return allocation_detail(c,u,id)
def validate_compensation(c,u,r):
 orig=scoped(c,u,'allocation',r['reverses_id'],'business')
 if orig['reverses_id'] is not None or review_state(c,'allocation',orig['id'])!='confirmed' or compensated(c,orig['id']):fail(409,'Распределение уже исправлено или недоступно')
 keys=('account_id','loan_id','placement_id','terms_id','placement_terms_id','slot_key','component','event_id','amount_cents')
 if any(r[k]!=orig[k] for k in keys):fail(409,'Исправление должно компенсировать исходное распределение целиком')
 proof(c,r['account_id'],r['evidence_id'],{'loan_document','manual_document','decision','reconciliation'})
 return orig
def reverse_allocation(c,u,id,d):
 l.exact(d,{'version','evidence_id','reason'})
 with l.atomic(c,'loan_allocation_reverse'):
  orig=scoped(c,u,'allocation',id,'propose');operator(c,u,orig['account_id'])
  if l.ident(d['version'])!=2:fail(409,'Версия распределения изменилась')
  names=('account_id','loan_id','placement_id','terms_id','placement_terms_id','slot_key','component','event_id','amount_cents')
  fields={k:orig[k] for k in names}|{'reverses_id':id,'evidence_id':l.ident(d['evidence_id'])}
  validate_compensation(c,u,fields)
  if c.execute("SELECT 1 FROM f11_loan_allocations a LEFT JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.reverses_id=? AND v.item_id IS NULL",(id,)).fetchone():fail(409,'Уже есть проект исправления')
  id2=c.execute('INSERT INTO f11_loan_allocations('+','.join(fields)+',actor,actor_role,actor_person,reason,created_at) VALUES('+','.join('?' for _ in range(len(fields)+5))+')',(*fields.values(),*actor_fields(c,u,d['reason']))).lastrowid
 return allocation_detail(c,u,id2)

def check_security(c,u,r,links):
 account=r['account_id']
 if not l.authorize(c,{'login':r['responsible_login'],'role':'finance_operator'},account,'propose'):fail(404,'Ответственный недоступен')
 proof(c,account,r['document_evidence_id'],{'loan_document','manual_document','decision'})
 if r['assessment_evidence_id'] is not None:proof(c,account,r['assessment_evidence_id'],{'loan_document','manual_document'})
 if not links or len(links)>MAX_SLOTS or len({x['loan_id'] for x in links})!=len(links) or sum(x['limit_cents'] for x in links)>r['limit_cents']:fail(409,'Предел обеспечения нельзя учитывать повторно или превышать')
 for x in links:
  loan=scoped(c,u,'loan',x['loan_id'],'business')
  if loan['account_id']!=account:fail(404,'Связанный договор недоступен')
  active_observation(c,'loan',loan)
  if x['limit_cents']<=0:raise ValueError('Лимит связи')
 # Do not let one immutable document (or identical hash under another source
 # ref) be registered twice as distinct collateral. Versions of one key allowed.
 dup=c.execute("""SELECT 1 FROM f11_loan_security s JOIN f11_evidence e ON e.id=s.document_evidence_id
 JOIN f11_evidence p ON p.id=? LEFT JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=s.id
 WHERE (s.account_id<>? OR s.security_key<>?) AND e.sha256=p.sha256 AND COALESCE(v.state,'pending') IN ('pending','confirmed')""",(r['document_evidence_id'],account,r['security_key'])).fetchone()
 if dup:fail(409,'Нельзя повторно регистрировать документ как самостоятельный предел обеспечения; требуется сверка основания')
 base=current_security(c,account,r['security_key'])
 if (base['id'] if base else None)!=r.get('previous_id'):fail(409,'Базовая версия обеспечения изменилась')
def create_security(c,u,d):
 l.exact(d,{'account_id','security_key','kind','document_evidence_id','limit','expires_at','valuation','valuation_date','valuation_valid_until','quality','responsible_login','links','reason'},{'assessment_evidence_id','previous_id'})
 with l.atomic(c,'loan_security_create'):
  a=operator(c,u,d['account_id']);account=a['id']
  if a['fund']!='ODO':fail(409,'Обеспечение исторического займа только в ОДО')
  key=l.txt(d['security_key'],'ключ обеспечения',100);kind=d['kind'];quality=d['quality']
  if kind not in KINDS or quality not in {'confirmed','unknown','conflict'}:raise ValueError('Вид/качество обеспечения')
  valuation=optional_amount(d['valuation']);vd=l.observed_day(d['valuation_date']) if d['valuation_date'] is not None else None;vu=l.day(d['valuation_valid_until']) if d['valuation_valid_until'] is not None else None
  expiry=l.day(d['expires_at']) if d['expires_at'] is not None else None
  if valuation is None and (vd is not None or vu is not None or quality=='confirmed') or valuation is not None and (vd is None or vu is not None and vu<vd):raise ValueError('Оценка, её дата и качество')
  if not isinstance(d['links'],list) or not 1<=len(d['links'])<=MAX_SLOTS:raise ValueError('Явные связи обеспечения')
  links=[]
  for x in d['links']:
   l.exact(x,{'loan_id','limit'});links.append({'loan_id':l.ident(x['loan_id']),'limit_cents':amount(x['limit'])})
  previous=d.get('previous_id')
  if previous is not None:l.ident(previous)
  fields={'account_id':account,'security_key':key,'previous_id':previous,'kind':kind,'document_evidence_id':l.ident(d['document_evidence_id']),'assessment_evidence_id':l.ident(d['assessment_evidence_id']) if d.get('assessment_evidence_id') is not None else None,'limit_cents':amount(d['limit']),'expires_at':expiry,'valuation_cents':valuation,'valuation_date':vd,'valuation_valid_until':vu,'quality':quality,'responsible_login':l.txt(d['responsible_login'],'ответственный',100)}
  check_security(c,u,fields,links)
  if c.execute("""SELECT 1 FROM f11_loan_security s LEFT JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=s.id
   WHERE s.account_id=? AND s.security_key=? AND v.item_id IS NULL""",(account,key)).fetchone():fail(409,'Уже есть проект версии обеспечения')
  fields['security_version']=c.execute('SELECT COALESCE(max(security_version),0)+1 FROM f11_loan_security WHERE account_id=? AND security_key=?',(account,key)).fetchone()[0]
  id=c.execute('INSERT INTO f11_loan_security('+','.join(fields)+',actor,actor_role,actor_person,reason,created_at) VALUES('+','.join('?' for _ in range(len(fields)+5))+')',(*fields.values(),*actor_fields(c,u,d['reason']))).lastrowid
  for x in links:c.execute('INSERT INTO f11_loan_security_links VALUES(?,?,?)',(id,x['loan_id'],x['limit_cents']))
 return security_detail(c,u,id)
def evidence_refs(c,account,ids):
 ids=sorted({x for x in ids if x is not None})
 rows=[dict(x) for x in c.execute('SELECT id,source_kind,source_version,sha256,size,content FROM f11_evidence WHERE account_id=? AND id IN (SELECT value FROM json_each(?)) ORDER BY id',(account,j(ids)))]
 if len(rows)!=len(ids):fail(409,'Доказательство пакета недоступно')
 for r in rows:
  content=r.pop('content')
  if len(content)!=r.pop('size') or hashlib.sha256(content).hexdigest()!=r['sha256']:fail(409,'Нарушена целостность доказательства пакета')
 return rows
def handoff_snapshot(c,u,loan,as_of,authorization_id):
 active_observation(c,'loan',loan)
 term=latest_term(c,'loan',loan['id'],as_of)
 if not term:fail(409,'Нет подтверждённого графика')
 slots=terms_schedule(c,term['id']);rows=active_rows(c,'loan_id',loan['id']);security=linked_security(c,loan['id'])
 ids=[loan['contract_evidence_id'],loan['decision_evidence_id'],loan.get('usage_evidence_id'),term['evidence_id'],authorization_id]+[x['evidence_id'] for x in rows]+[v for x in security for v in (x['document_evidence_id'],x['assessment_evidence_id'])]
 event_ids=[loan['disbursement_event_id']]+[x['event_id'] for x in rows]
 ids.extend(x['evidence_id'] for x in c.execute('SELECT evidence_id FROM f11_events WHERE account_id=? AND id IN (SELECT value FROM json_each(?))',(loan['account_id'],j(event_ids))))
 refs=evidence_refs(c,loan['account_id'],ids)
 return {'loan_id':loan['id'],'org_id':loan['org_id'],'episode':loan['episode'],'account_id':loan['account_id'],'contract_number':loan['contract_number'],'contract_evidence_id':loan['contract_evidence_id'],'decision_evidence_id':loan['decision_evidence_id'],
 'terms_id':term['id'],'terms_version':term['terms_version'],'terms_evidence_id':term['evidence_id'],'authorization_evidence_id':authorization_id,'evidence_refs':refs,'schedule':[{k:x[k] for k in ('slot_key','due_at','principal_due_cents','interest_due_cents')} for x in slots],
 'allocations':[{k:x[k] for k in ('id','event_id','slot_key','component','amount_cents','booking_date','evidence_id','bank_reversed')} for x in rows],
 'security':[{k:x[k] for k in ('id','security_version','kind','linked_limit_cents','valuation_cents','valuation_date','valuation_valid_until','expires_at','quality','document_evidence_id')} for x in security],
 'summary':loan_summary(loan,term,slots,[x for x in rows if x['booking_date']<=as_of],'confirmed',as_of),'recipient':'legal','external_transfer':False,'sanction_created':False}
def create_handoff(c,u,loan_id,d):
 l.exact(d,{'evidence_id','reason'})
 with l.atomic(c,'loan_handoff_create'):
  loan=scoped(c,u,'loan',loan_id,'propose');operator(c,u,loan['account_id'])
  p=proof(c,loan['account_id'],d['evidence_id'],{'decision','manual_document'})
  snap=handoff_snapshot(c,u,loan,l.today(),p['id']);sha=hashobj(snap)
  if c.execute("""SELECT 1 FROM f11_loan_handoffs h LEFT JOIN f11_loan_reviews v ON v.entity='handoff' AND v.item_id=h.id
   WHERE h.loan_id=? AND h.snapshot_hash=? AND COALESCE(v.state,'pending') IN ('pending','confirmed')""",(loan_id,sha)).fetchone():fail(409,'Такой локальный пакет уже существует')
  id=c.execute('INSERT INTO f11_loan_handoffs(account_id,loan_id,evidence_id,snapshot,snapshot_hash,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(loan['account_id'],loan_id,p['id'],j(snap),sha,*actor_fields(c,u,d['reason']))).lastrowid
 return handoff_detail(c,u,id)
def create_void(c,u,entity,id,d):
 if entity not in {'loan','placement'}:raise ValueError('Тип наблюдения')
 l.exact(d,{'evidence_id','reason'})
 with l.atomic(c,'loan_void_create'):
  r=scoped(c,u,entity,id,'propose');operator(c,u,r['account_id']);active_observation(c,entity,r)
  field='loan_id' if entity=='loan' else 'placement_id'
  if active_rows(c,field,id):fail(409,'Сначала независимо исправьте все активные распределения')
  if c.execute(f"SELECT 1 FROM f11_loan_voids q LEFT JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=q.id WHERE q.{field}=? AND v.item_id IS NULL",(id,)).fetchone():fail(409,'Уже есть проект исправления наблюдения')
  e=proof(c,r['account_id'],d['evidence_id'],{'decision','loan_document','manual_document'})
  z=c.execute('INSERT INTO f11_loan_voids(account_id,loan_id,placement_id,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(r['account_id'],id if entity=='loan' else None,id if entity=='placement' else None,e['id'],*actor_fields(c,u,d['reason']))).lastrowid
 return void_detail(c,u,z)

def validate_schedule_structure(c,loan,term):
 return schedule([{'slot_key':x['slot_key'],'due_at':x['due_at'],'principal_due':l.money(x['principal_due_cents']),'interest_due':None if x['interest_due_cents'] is None else l.money(x['interest_due_cents'])} for x in terms_schedule(c,term['id'])],loan['principal_cents'],loan['issued_at'],term['maturity_date'],term['interest_basis'])
def validate_loan(c,u,r):
 if r['issued_at']>=HISTORICAL_LOAN_BEFORE or r['contract_date']>r['issued_at']:fail(409,'Только историческое наблюдение')
 a=l.require_account(c,u,r['account_id'],'business')
 if a['fund']!='ODO':fail(409,'Исторический займ только в ОДО')
 membership_at(c,r['org_id'],r['episode'],r['issued_at'],r['payer_ref'])
 debit(c,u,r['account_id'],r['disbursement_event_id'],r['principal_cents'],r['issued_at'],r['payer_ref'])
 collision(c,'loan',r['account_id'],r['contract_number'],r['disbursement_event_id'],r['id'])
 proof(c,r['account_id'],r['contract_evidence_id'],{'loan_document'},r['issued_at']);proof(c,r['account_id'],r['decision_evidence_id'],{'decision'},r['issued_at'])
 if r['usage_evidence_id'] is not None:proof(c,r['account_id'],r['usage_evidence_id'],{'loan_document','manual_document'},r['issued_at'])
 t=initial_term(c,'loan',r['id']);validate_schedule_structure(c,r,t)
def validate_placement(c,u,r):
 a=l.require_account(c,u,r['account_id'],'business')
 if a['fund'] not in {'VV','ODO'}:fail(409,'Размещение только в отдельном КФ')
 debit(c,u,r['account_id'],r['debit_event_id'],r['nominal_cents'],r['placed_at'],r['payer_ref'])
 collision(c,'placement',r['account_id'],r['contract_number'],r['debit_event_id'],r['id'])
 proof(c,r['account_id'],r['contract_evidence_id'],{'loan_document','manual_document'},r['placed_at']);proof(c,r['account_id'],r['decision_evidence_id'],{'decision'},r['placed_at'])
 initial_term(c,'placement',r['id'])
def review(c,u,entity,id,d):
 if entity not in TYPES:raise ValueError('Вид предложения')
 l.exact(d,{'version','action','reason'});version=l.ident(d['version']);action=d['action'];why=l.txt(d['reason'],'основание решения',2000)
 if action not in {'confirm','return','reject'}:raise ValueError('Действие')
 with l.atomic(c,'loan_review'):
  r=scoped(c,u,entity,id,'review');independent(c,u,r)
  if version!=1 or rv(c,entity,id):fail(409,'Версия уже рассмотрена')
  if entity in {'terms','placement_terms'} and r['terms_version']==1:fail(409,'Первоначальные условия рассматриваются вместе с наблюдением')
  if action=='confirm':
   author={'login':r['actor'],'role':r['actor_role']}
   if not l.authorize(c,author,r['account_id'],'propose') or l.person(c,author)!=r['actor_person']:fail(409,'Назначение автора больше не действует')
   if entity=='loan':validate_loan(c,u,r)
   elif entity=='placement':validate_placement(c,u,r)
   elif entity=='terms':
    loan=scoped(c,u,'loan',r['loan_id'],'business');active_observation(c,'loan',loan);base=latest_term(c,'loan',loan['id'])
    if not base or base['id']!=r['previous_terms_id']:fail(409,'Базовая версия графика изменилась')
    proof(c,r['account_id'],r['evidence_id'],{'loan_document'},r['effective_from']);validate_terms_paid(c,loan,validate_schedule_structure(c,loan,r))
   elif entity=='placement_terms':
    target=scoped(c,u,'placement',r['placement_id'],'business');active_observation(c,'placement',target);base=latest_term(c,'placement',target['id'])
    if not base or base['id']!=r['previous_terms_id']:fail(409,'Базовая версия размещения изменилась')
    proof(c,r['account_id'],r['evidence_id'],{'loan_document','manual_document'},r['effective_from'])
    paid=component_totals(active_rows(c,'placement_id',target['id']))[(None,'interest')]
    if paid and (r['planned_interest_cents'] is None or r['planned_interest_cents']<paid):fail(409,'Нельзя убрать уже учтённые проценты')
   elif entity=='allocation':
    if r['reverses_id'] is not None:validate_compensation(c,u,r)
    else:allocation_check(c,u,r)
   elif entity=='security':check_security(c,u,r,security_links(c,id))
   elif entity=='handoff':
    loan=scoped(c,u,'loan',r['loan_id'],'business');proof(c,r['account_id'],r['evidence_id'],{'decision','manual_document'})
    old=json.loads(r['snapshot'])
    if hashobj(handoff_snapshot(c,u,loan,old['summary']['as_of'],r['evidence_id']))!=r['snapshot_hash']:fail(409,'Факты пакета изменились; требуется новый локальный снимок')
   elif entity=='void':
    ent='loan' if r['loan_id'] is not None else 'placement';target=scoped(c,u,ent,r['loan_id'] if ent=='loan' else r['placement_id'],'business');active_observation(c,ent,target)
    if active_rows(c,'loan_id' if ent=='loan' else 'placement_id',target['id']):fail(409,'Сначала исправьте все активные распределения')
    proof(c,r['account_id'],r['evidence_id'],{'decision','loan_document','manual_document'})
  save_review(c,u,entity,r,action,why)
  if entity in {'loan','placement'}:
   initial=initial_term(c,entity,id);save_review(c,u,'terms' if entity=='loan' else 'placement_terms',initial,action,why)
 return details(c,u,entity,id)

PATHS={'loans':'loan','loan-terms':'terms','placements':'placement','placement-terms':'placement_terms','loan-allocations':'allocation','security':'security','loan-handoffs':'handoff','loan-voids':'void'}
def route(path):
 m=re.fullmatch(re.escape(BASE)+r'/(loans|loan-terms|placements|placement-terms|loan-allocations|security|loan-handoffs|loan-voids)(?:/([1-9][0-9]{0,17})(?:/(action|terms|reverse|handoff|void))?)?',path)
 return (PATHS[m.group(1)],int(m.group(2)) if m.group(2) else None,m.group(3)) if m else None
def get(c,u,path,query):
 r=route(path)
 if not r:return None
 entity,id,action=r
 try:
  if action:fail(404,'Не найдено')
  if id is None:return 200,list_items(c,u,entity,query)
  if set(query)-{'as_of'}:raise ValueError('Фильтр карточки')
  return 200,details(c,u,entity,id,l.qvalue(query,'as_of'))
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 r=route(path)
 if not r:return None
 entity,id,action=r
 try:
  if id is None:
   create={'loan':create_loan,'placement':create_placement,'allocation':create_allocation,'security':create_security}.get(entity)
   if not create:fail(404,'Проект оформляется через связанную карточку')
   return 201,create(c,u,d)
  if action=='action':return 200,review(c,u,entity,id,d)
  if action=='terms' and entity in {'loan','placement'}:return 201,(create_terms(c,u,id,d) if entity=='loan' else create_placement_terms(c,u,id,d))
  if action=='reverse' and entity=='allocation':return 201,reverse_allocation(c,u,id,d)
  if action=='handoff' and entity=='loan':return 201,create_handoff(c,u,id,d)
  if action=='void' and entity in {'loan','placement'}:return 201,create_void(c,u,entity,id,d)
  fail(404,'Не найдено')
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
 except sqlite3.IntegrityError:return 409,{'error':'Конфликт версии/исторического факта'}
 except sqlite3.OperationalError as e:
  if 'locked' in str(e).lower() or 'busy' in str(e).lower():return 409,{'error':'Конфликт параллельной операции, обновите версию'}
  raise

