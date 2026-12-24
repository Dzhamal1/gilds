"""Part 11 historical loan / placement / security observations only.

No loan applications, issuances, investment orders, payments, legal sanctions,
or remote systems. Cash facts are existing canonical ledger rows. Every local
observation, term amendment and explicit allocation requires independent chief
approval. All approved facts and their reviews are append-only.
"""
import collections,datetime as dt,hashlib,json,re,sqlite3
import app,finance11_ledger as l
from organization import Reject,fail,now,j

BASE='/api/finance11'
# A conservative PILOT gate, not a legal conclusion about statutory eligibility.
HISTORICAL_LOAN_BEFORE='2026-01-01'
MAX_SLOTS=200
TYPES={'loan':'f11_loans','terms':'f11_loan_terms','placement':'f11_placements','placement_terms':'f11_placement_terms','allocation':'f11_loan_allocations','security':'f11_loan_security','handoff':'f11_loan_handoffs','void':'f11_loan_voids'}
KINDS={'pledge','surety','guarantee','assignment','other'}

def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS f11_loans(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),org_id INTEGER NOT NULL,episode INTEGER NOT NULL,
 contract_number TEXT NOT NULL,contract_date TEXT NOT NULL,issued_at TEXT NOT NULL,principal_cents INTEGER NOT NULL CHECK(principal_cents>0),
 disbursement_event_id INTEGER NOT NULL REFERENCES f11_events(id),contract_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 decision_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),payer_ref TEXT NOT NULL,usage_evidence_id INTEGER REFERENCES f11_evidence(id),usage_quality TEXT NOT NULL DEFAULT 'unknown',
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_loan_account ON f11_loans(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_org ON f11_loans(org_id,episode,id);
 CREATE INDEX IF NOT EXISTS f11_loan_contract ON f11_loans(account_id,contract_number);
 CREATE INDEX IF NOT EXISTS f11_loan_debit ON f11_loans(disbursement_event_id);
 CREATE TABLE IF NOT EXISTS f11_loan_terms(
 id INTEGER PRIMARY KEY,loan_id INTEGER NOT NULL REFERENCES f11_loans(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 terms_version INTEGER NOT NULL,previous_terms_id INTEGER REFERENCES f11_loan_terms(id),effective_from TEXT NOT NULL,maturity_date TEXT NOT NULL,
 interest_basis TEXT,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,
 actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(loan_id,terms_version));
 CREATE INDEX IF NOT EXISTS f11_loan_terms_by ON f11_loan_terms(loan_id,terms_version);
 CREATE TABLE IF NOT EXISTS f11_loan_schedule(
 id INTEGER PRIMARY KEY,terms_id INTEGER NOT NULL REFERENCES f11_loan_terms(id),slot_key TEXT NOT NULL,due_at TEXT NOT NULL,
 principal_due_cents INTEGER NOT NULL CHECK(principal_due_cents>=0),interest_due_cents INTEGER CHECK(interest_due_cents>=0),
 UNIQUE(terms_id,slot_key));
 CREATE INDEX IF NOT EXISTS f11_loan_schedule_by ON f11_loan_schedule(terms_id,due_at,id);
 CREATE TABLE IF NOT EXISTS f11_placements(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),contract_number TEXT NOT NULL,placed_at TEXT NOT NULL,
 nominal_cents INTEGER NOT NULL CHECK(nominal_cents>0),debit_event_id INTEGER NOT NULL REFERENCES f11_events(id),
 contract_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),decision_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),payer_ref TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_placements_account ON f11_placements(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_placements_debit ON f11_placements(debit_event_id);
 CREATE TABLE IF NOT EXISTS f11_placement_terms(
 id INTEGER PRIMARY KEY,placement_id INTEGER NOT NULL REFERENCES f11_placements(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 terms_version INTEGER NOT NULL,previous_terms_id INTEGER REFERENCES f11_placement_terms(id),effective_from TEXT NOT NULL,maturity_date TEXT NOT NULL,
 planned_interest_cents INTEGER CHECK(planned_interest_cents>=0),interest_basis TEXT,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(placement_id,terms_version));
 CREATE TABLE IF NOT EXISTS f11_loan_allocations(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER REFERENCES f11_loans(id),
 placement_id INTEGER REFERENCES f11_placements(id),terms_id INTEGER REFERENCES f11_loan_terms(id),
 placement_terms_id INTEGER REFERENCES f11_placement_terms(id),slot_key TEXT,component TEXT NOT NULL CHECK(component IN ('principal','interest')),
 event_id INTEGER NOT NULL REFERENCES f11_events(id),amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
 reverses_id INTEGER REFERENCES f11_loan_allocations(id),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 CHECK((loan_id IS NOT NULL AND placement_id IS NULL AND terms_id IS NOT NULL AND placement_terms_id IS NULL AND slot_key IS NOT NULL)
 OR (loan_id IS NULL AND placement_id IS NOT NULL AND terms_id IS NULL AND placement_terms_id IS NOT NULL AND slot_key IS NULL)));
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_event ON f11_loan_allocations(event_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_loan ON f11_loan_allocations(loan_id,slot_key,component);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_placement ON f11_loan_allocations(placement_id,component);
 CREATE INDEX IF NOT EXISTS f11_loan_alloc_reverse ON f11_loan_allocations(reverses_id);
 CREATE TABLE IF NOT EXISTS f11_loan_security(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),security_key TEXT NOT NULL,security_version INTEGER NOT NULL,
 previous_id INTEGER REFERENCES f11_loan_security(id),kind TEXT NOT NULL,document_evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 assessment_evidence_id INTEGER REFERENCES f11_evidence(id),limit_cents INTEGER NOT NULL CHECK(limit_cents>0),expires_at TEXT,
 valuation_cents INTEGER CHECK(valuation_cents>=0),valuation_date TEXT,valuation_valid_until TEXT,quality TEXT NOT NULL,responsible_login TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 UNIQUE(account_id,security_key,security_version));
 CREATE INDEX IF NOT EXISTS f11_loan_security_account ON f11_loan_security(account_id,id);
 CREATE INDEX IF NOT EXISTS f11_loan_security_evidence ON f11_loan_security(account_id,document_evidence_id);
 CREATE TABLE IF NOT EXISTS f11_loan_security_links(
 security_id INTEGER NOT NULL REFERENCES f11_loan_security(id),loan_id INTEGER NOT NULL REFERENCES f11_loans(id),limit_cents INTEGER NOT NULL CHECK(limit_cents>0),PRIMARY KEY(security_id,loan_id));
 CREATE INDEX IF NOT EXISTS f11_loan_security_link ON f11_loan_security_links(loan_id,security_id);
 CREATE TABLE IF NOT EXISTS f11_loan_handoffs(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER NOT NULL REFERENCES f11_loans(id),
 evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS f11_loan_handoff_loan ON f11_loan_handoffs(loan_id,id);
 CREATE TABLE IF NOT EXISTS f11_loan_voids(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),loan_id INTEGER REFERENCES f11_loans(id),placement_id INTEGER REFERENCES f11_placements(id),
 evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 CHECK((loan_id IS NULL)<>(placement_id IS NULL)));
 CREATE INDEX IF NOT EXISTS f11_loan_void_loan ON f11_loan_voids(loan_id);
 CREATE INDEX IF NOT EXISTS f11_loan_void_placement ON f11_loan_voids(placement_id);
 CREATE TABLE IF NOT EXISTS f11_loan_reviews(
 entity TEXT NOT NULL,item_id INTEGER NOT NULL,version INTEGER NOT NULL CHECK(version=2),state TEXT NOT NULL CHECK(state IN ('confirmed','returned','rejected')),
 reviewer TEXT NOT NULL,reviewer_person TEXT NOT NULL,reason TEXT NOT NULL,reviewed_at TEXT NOT NULL,PRIMARY KEY(entity,item_id));
 """)
 for table in set(TYPES.values())|{'f11_loan_schedule','f11_loan_security_links','f11_loan_reviews'}:
  for op in ('UPDATE','DELETE'):
   c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable historical finance observation'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS f11_loan_schedule_final_no_insert BEFORE INSERT ON f11_loan_schedule WHEN EXISTS(SELECT 1 FROM f11_loan_reviews WHERE entity='terms' AND item_id=NEW.terms_id) BEGIN SELECT RAISE(ABORT,'Reviewed schedule is immutable'); END")
 c.execute("CREATE TRIGGER IF NOT EXISTS f11_loan_security_links_final_no_insert BEFORE INSERT ON f11_loan_security_links WHEN EXISTS(SELECT 1 FROM f11_loan_reviews WHERE entity='security' AND item_id=NEW.security_id) BEGIN SELECT RAISE(ABORT,'Reviewed security links are immutable'); END")


def table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def hashobj(v):return hashlib.sha256(j(v).encode()).hexdigest()
def amount(v,zero=False):return l.cents(v,allow_zero=zero)
def optional_amount(v):return None if v is None else amount(v,True)
def proof(c,account,id,kinds,date=None):
 e=l.verify_evidence(c,account,l.ident(id),date)
 if e['source_kind'] not in kinds:fail(409,'Вид документа не соответствует основанию')
 return e
def row(c,entity,id):
 t=TYPES[entity];r=c.execute(f'SELECT * FROM {t} WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Карточка недоступна')
 return dict(r)
def scoped(c,u,entity,id,operation='business'):
 r=c.execute(f'SELECT account_id FROM {TYPES[entity]} WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Карточка недоступна')
 l.require_account(c,u,r['account_id'],operation);return row(c,entity,id)
def rv(c,entity,id):
 r=c.execute('SELECT * FROM f11_loan_reviews WHERE entity=? AND item_id=?',(entity,id)).fetchone()
 return dict(r) if r else None
def review_state(c,entity,id):
 q=rv(c,entity,id);return q['state'] if q else 'pending'
def review_projection(r,review):
 d={k:v for k,v in r.items() if k!='actor_person'}
 d.update(state=review['state'] if review else 'pending',version=2 if review else 1,local_only=True)
 if review:d['review']={k:v for k,v in review.items() if k!='reviewer_person'}
 return d
def projected(c,entity,r):return review_projection(r,rv(c,entity,r['id']))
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
def voided(c,entity,id):
 field='loan_id' if entity=='loan' else 'placement_id'
 return bool(c.execute("SELECT 1 FROM f11_loan_voids q JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=q.id AND v.state='confirmed' WHERE q."+field+"=?",(id,)).fetchone())
def active_observation(c,entity,r):
 if review_state(c,entity,r['id'])!='confirmed' or voided(c,entity,r['id']):fail(409,'Наблюдение не подтверждено или исправлено')
def checked_inn(data):
 inn=data.get('inn') if isinstance(data,dict) else None
 if not isinstance(inn,str) or not re.fullmatch(r'[0-9]{10}|[0-9]{12}',inn) or not int(inn) or data.get('quality')!='подтверждено':fail(409,'Нет подтверждённого канонического ИНН заёмщика')
 def digit(weights):return sum(int(a)*b for a,b in zip(inn,weights))%11%10
 if len(inn)==10:
  good=digit([2,4,10,3,5,9,4,6,8])==int(inn[-1]);kind='organization'
 else:
  good=digit([7,2,4,10,3,5,9,4,6,8])==int(inn[-2]) and digit([3,7,2,4,10,3,5,9,4,6,8])==int(inn[-1]);kind='ip'
 if not good or data.get('subject_type',kind)!=kind:fail(409,'Нет подтверждённого канонического ИНН заёмщика')
 return inn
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
def schedule(raw,principal,issued,maturity,basis):
 if not isinstance(raw,list) or not 1<=len(raw)<=MAX_SLOTS:raise ValueError('График исторического договора')
 slots=[];keys=set()
 for x in raw:
  l.exact(x,{'slot_key','due_at','principal_due','interest_due'})
  key=l.txt(x['slot_key'],'устойчивый ключ строки графика',64);d=l.day(x['due_at']);p=amount(x['principal_due'],True);i=optional_amount(x['interest_due'])
  if key in keys or not issued<=d<=maturity or p==0 and i==0:raise ValueError('Недопустимая строка графика')
  if i is not None and not basis:fail(409,'Для плановых процентов требуется документированная методика')
  keys.add(key);slots.append({'slot_key':key,'due_at':d,'principal_due_cents':p,'interest_due_cents':i})
 if sum(x['principal_due_cents'] for x in slots)!=principal:fail(409,'График должен покрывать ровно наблюдённое тело займа')
 if sum(x['interest_due_cents'] or 0 for x in slots)>l.MAX_CENTS:raise ValueError('Переполнение процентов')
 return slots
def term_basis(d):return l.txt(d,'документированное основание процентов',1000,True)
def insert_terms(c,u,loan,version,previous,effective,maturity,basis,evidence,slots,why):
 id=c.execute('INSERT INTO f11_loan_terms(loan_id,account_id,terms_version,previous_terms_id,effective_from,maturity_date,interest_basis,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(loan['id'],loan['account_id'],version,previous,effective,maturity,basis,evidence,*actor_fields(c,u,why))).lastrowid
 for q in slots:c.execute('INSERT INTO f11_loan_schedule(terms_id,slot_key,due_at,principal_due_cents,interest_due_cents) VALUES(?,?,?,?,?)',(id,q['slot_key'],q['due_at'],q['principal_due_cents'],q['interest_due_cents']))
 return id
def terms_schedule(c,id):return [dict(x) for x in c.execute('SELECT * FROM f11_loan_schedule WHERE terms_id=? ORDER BY due_at,id',(id,))]
def term_detail(c,u,id):
 r=scoped(c,u,'terms',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','loan_id','terms_version','account_id')}|{'state':review_state(c,'terms',id)}
 l.require_account(c,u,r['account_id'],'business')
 return projected(c,'terms',r)|{'schedule':terms_schedule(c,id),'capabilities':caps(c,u,'terms',r)}
def latest_term(c,entity,id,as_of=None):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 args=[te,id];extra=''
 if as_of is not None:extra=' AND t.effective_from<=?';args.append(as_of)
 q=c.execute(f"SELECT t.* FROM {TYPES[te]} t JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=t.id AND v.state='confirmed' WHERE t.{field}=?"+extra+' ORDER BY terms_version DESC LIMIT 1',args).fetchone()
 return dict(q) if q else None
def initial_term(c,entity,id):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 q=c.execute(f'SELECT * FROM {TYPES[te]} WHERE {field}=? AND terms_version=1',(id,)).fetchone()
 if not q:fail(409,'Нет первоначального документированного графика')
 return dict(q)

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

ACTIVE=""" JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=a.id AND v.state='confirmed'
 WHERE a.reverses_id IS NULL AND NOT EXISTS(SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews w ON w.entity='allocation' AND w.item_id=z.id AND w.state='confirmed' WHERE z.reverses_id=a.id)"""
def active_loan_allocated(c,event_id):
 """Trusted adapter: T4 approved active uncompensated credits ONLY; no T3 recursion."""
 if not table(c,'f11_loan_allocations'):return 0
 return int(c.execute('SELECT COALESCE(SUM(a.amount_cents),0) FROM f11_loan_allocations a'+ACTIVE+' AND a.event_id=?',(l.ident(event_id),)).fetchone()[0])
def has_loan_event_reference(c,event_id):
 """Trusted guard for historical debit observation, separate from credit cents."""
 if not table(c,'f11_loans'):return False
 for entity,t,field,link in [('loan','f11_loans','disbursement_event_id','loan_id'),('placement','f11_placements','debit_event_id','placement_id')]:
  if c.execute(f"""SELECT 1 FROM {t} b JOIN f11_loan_reviews r ON r.entity=? AND r.item_id=b.id AND r.state='confirmed'
   WHERE b.{field}=? AND NOT EXISTS(SELECT 1 FROM f11_loan_voids q JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=q.id AND v.state='confirmed' WHERE q.{link}=b.id)""",(entity,l.ident(event_id))).fetchone():return True
 return False
def active_rows(c,field,id,as_of=None):
 if field not in {'loan_id','placement_id'}:raise ValueError('Тип области')
 sql='SELECT a.*,e.booking_date,e.id ledger_id,EXISTS(SELECT 1 FROM f11_events z WHERE z.reverses_id=e.id) bank_reversed FROM f11_loan_allocations a JOIN f11_events e ON e.id=a.event_id'+ACTIVE+f' AND a.{field}=?'
 args=[id]
 if as_of is not None:sql+=' AND e.booking_date<=?';args.append(as_of)
 return [dict(r) for r in c.execute(sql,args)]
def component_totals(rows):
 total=collections.defaultdict(int)
 for r in rows:total[(r['slot_key'],r['component'])]+=r['amount_cents']
 return total
def validate_terms_paid(c,loan,slots):
 total=component_totals(active_rows(c,'loan_id',loan['id']));by={x['slot_key']:x for x in slots}
 for (key,comp),paid in total.items():
  if paid<=0:continue
  if key not in by or by[key][comp+'_due_cents'] is None or by[key][comp+'_due_cents']<paid:fail(409,'Новая версия не может убрать или уменьшить уже распределённую строку графика')
def pending_terms(c,entity,id):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 return bool(c.execute(f"SELECT 1 FROM {TYPES[te]} t LEFT JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=t.id WHERE t.{field}=? AND v.item_id IS NULL",(te,id)).fetchone())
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
def placement_term_detail(c,u,id):
 r=scoped(c,u,'placement_terms',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','placement_id','terms_version','account_id')}|{'state':review_state(c,'placement_terms',id)}
 l.require_account(c,u,r['account_id'],'business');return projected(c,'placement_terms',r)|{'capabilities':caps(c,u,'placement_terms',r)}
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

def allocation_detail(c,u,id):
 r=scoped(c,u,'allocation',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','loan_id','placement_id','reverses_id')}|{'state':review_state(c,'allocation',id),'version':2 if rv(c,'allocation',id) else 1}
 l.require_account(c,u,r['account_id'],'business')
 d=projected(c,'allocation',r);d['compensated']=bool(c.execute("SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=z.id AND v.state='confirmed' WHERE z.reverses_id=?",(id,)).fetchone())
 d['capabilities']=caps(c,u,'allocation',r)|{'reverse':l.authorize(c,u,r['account_id'],'propose') and d['state']=='confirmed' and r['reverses_id'] is None and not d['compensated'] and not c.execute("SELECT 1 FROM f11_loan_allocations a LEFT JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.reverses_id=? AND v.item_id IS NULL",(id,)).fetchone()}
 return d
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
def compensated(c,id):
 return bool(c.execute("SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=z.id AND v.state='confirmed' WHERE z.reverses_id=?",(id,)).fetchone())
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

def security_links(c,id):return [dict(x) for x in c.execute('SELECT loan_id,limit_cents FROM f11_loan_security_links WHERE security_id=? ORDER BY loan_id',(id,))]
def current_security(c,account,key):
 q=c.execute("""SELECT x.* FROM f11_loan_security x JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=x.id AND v.state='confirmed'
 WHERE x.account_id=? AND x.security_key=? ORDER BY security_version DESC LIMIT 1""",(account,key)).fetchone()
 return dict(q) if q else None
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
def security_detail(c,u,id):
 r=scoped(c,u,'security',id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','security_version','previous_id')}|{'state':review_state(c,'security',id)}
 l.require_account(c,u,r['account_id'],'business')
 d=projected(c,'security',r);d['links']=security_links(c,id);d['valuation_status']='unknown' if r['valuation_cents'] is None else 'conflict' if r['quality']=='conflict' else 'expired' if r['valuation_valid_until'] and r['valuation_valid_until']<l.today() else 'unverified' if r['quality']=='unknown' else 'recorded';d['valuation_expired']=bool(r['valuation_valid_until'] and r['valuation_valid_until']<l.today())
 d['term_status']='unknown' if r['expires_at'] is None else 'expired' if r['expires_at']<l.today() else 'recorded'
 d['notice']='Документарный предел и оценка обеспечения не являются денежным остатком или основанием автоматического взыскания.'
 d['capabilities']=caps(c,u,'security',r)|{'revise':l.authorize(c,u,r['account_id'],'propose') and d['state']=='confirmed' and (current_security(c,r['account_id'],r['security_key']) or {}).get('id')==id}
 return d
def linked_security(c,loan_id):
 return [dict(x) for x in c.execute("""SELECT s.*,k.limit_cents linked_limit_cents FROM f11_loan_security_links k JOIN f11_loan_security s ON s.id=k.security_id
 JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=s.id AND v.state='confirmed' WHERE k.loan_id=?
 AND NOT EXISTS(SELECT 1 FROM f11_loan_security z JOIN f11_loan_reviews w ON w.entity='security' AND w.item_id=z.id AND w.state='confirmed'
 WHERE z.account_id=s.account_id AND z.security_key=s.security_key AND z.security_version>s.security_version) ORDER BY s.id""",(loan_id,))]

def caps(c,u,entity,r):
 review=l.authorize(c,u,r['account_id'],'review') and u['role']=='finance_chief' and u['login']!=r['actor'] and l.person(c,u)!=r['actor_person'] and rv(c,entity,r['id']) is None
 # The initial terms are only approved together with the original observation.
 if entity in {'terms','placement_terms'} and r['terms_version']==1:review=False
 author={'login':r['actor'],'role':r['actor_role']}
 confirm=review and l.authorize(c,author,r['account_id'],'propose') and l.person(c,author)==r['actor_person']
 return {'confirm':bool(confirm),'return':bool(review),'reject':bool(review)}

def date_calc(v=None):
 d=l.day(v) if v is not None else l.today()
 if d>l.today():raise ValueError('Дата расчёта не может быть будущей')
 return d
def loan_summary(loan,term,slots,rows,state,as_of):
 # Keep plan and actual allocation separate. Unreconciled coverage is not debt.
 valid=[x for x in rows if not x.get('bank_reversed')];total=component_totals(valid)
 p=sum(x['amount_cents'] for x in valid if x['component']=='principal');i=sum(x['amount_cents'] for x in valid if x['component']=='interest')
 interest=None if not term or any(x['interest_due_cents'] is None for x in slots) else sum(x['interest_due_cents'] for x in slots)
 if as_of<loan['issued_at']:state='not_yet_observed'
 confirmed=state=='confirmed';principal_left=loan['principal_cents']-p if confirmed else None
 past=[x for x in slots if x['due_at']<as_of];past_p=sum(max(0,x['principal_due_cents']-total[(x['slot_key'],'principal')]) for x in past) if confirmed else None
 past_i=None if not confirmed or any(x['interest_due_cents'] is None for x in past) else sum(max(0,x['interest_due_cents']-total[(x['slot_key'],'interest')]) for x in past)
 status='recorded_open'
 if not confirmed:status='voided_observation' if state=='voided' else state
 elif any(x.get('bank_reversed') for x in rows):status='source_conflict'
 elif principal_left==0 and interest is not None and i==interest:status='recorded_paid'
 elif principal_left==0 and interest is None:status='principal_recorded_paid_interest_unknown'
 elif p or i:status='recorded_partial'
 return {'as_of':as_of,'status':status,'principal_paid_cents':p if confirmed else None,'interest_paid_cents':i if confirmed else None,
 'principal_recorded_outstanding_cents':principal_left,'interest_due_cents':interest,'interest_recorded_outstanding_cents':None if not confirmed or interest is None else interest-i,
 'principal_past_due_unallocated_cents':past_p,'planned_overdue_unallocated_cents':None if past_p is None or past_i is None else past_p+past_i,
 'confirmed_overdue_cents':None,'coverage':'unknown','notice':'Расчёт только по подтверждённым распределениям; полнота всех поступлений и юридическая просрочка/прекращение обязательства не установлены.'}
def placement_summary(r,term,rows,state,as_of):
 valid=[x for x in rows if not x.get('bank_reversed')]
 p=sum(x['amount_cents'] for x in valid if x['component']=='principal');i=sum(x['amount_cents'] for x in valid if x['component']=='interest');interest=term['planned_interest_cents'] if term else None
 if as_of<r['placed_at']:state='not_yet_observed'
 ok=state=='confirmed';left=r['nominal_cents']-p if ok else None
 status='recorded_open'
 if not ok:status='voided_observation' if state=='voided' else state
 elif any(x.get('bank_reversed') for x in rows):status='source_conflict'
 elif left==0 and interest is not None and i==interest:status='recorded_paid'
 elif left==0 and interest is None:status='principal_recorded_paid_interest_unknown'
 elif p or i:status='recorded_partial'
 return {'as_of':as_of,'status':status,'nominal_recorded_outstanding_cents':left,'principal_paid_cents':p if ok else None,'interest_paid_cents':i if ok else None,
 'planned_interest_cents':interest,'interest_recorded_outstanding_cents':interest-i if ok and interest is not None else None,
 'planned_maturity_elapsed':bool(term and term['maturity_date']<as_of),'confirmed_overdue_cents':None,'coverage':'unknown',
 'notice':'Наблюдённое размещение и возвраты не являются новым взносом или денежным остатком фонда. Полнота источников не установлена.'}
def state_of(c,entity,r):
 state=review_state(c,entity,r['id'])
 return 'voided' if state=='confirmed' and entity in {'loan','placement'} and voided(c,entity,r['id']) else state
def review_batch(c,entity,ids):
 return {r['item_id']:dict(r) for r in c.execute('SELECT * FROM f11_loan_reviews WHERE entity=? AND item_id IN (SELECT value FROM json_each(?))',(entity,j(ids)))} if ids else {}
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

def details(c,u,entity,id,as_of=None):
 return {'loan':lambda:loan_detail(c,u,id,as_of),'placement':lambda:placement_detail(c,u,id,as_of),
 'terms':lambda:term_detail(c,u,id),'placement_terms':lambda:placement_term_detail(c,u,id),
 'allocation':lambda:allocation_detail(c,u,id),'security':lambda:security_detail(c,u,id),
 'handoff':lambda:handoff_detail(c,u,id),'void':lambda:void_detail(c,u,id)}[entity]()

PATHS={'loans':'loan','loan-terms':'terms','placements':'placement','placement-terms':'placement_terms','loan-allocations':'allocation','security':'security','loan-handoffs':'handoff','loan-voids':'void'}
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
  needle='%'+q.casefold().replace('!','!!').replace('%','!%').replace('_','!_')+'%'
  cols=['CAST(x.id AS TEXT)','CAST(x.account_id AS TEXT)',state]
  if u['role']!='uit':
   cols+=['a.alias']
   if entity in {'loan','placement'}:cols+=['x.contract_number','x.payer_ref']
   if entity=='loan':cols+=['CAST(x.org_id AS TEXT)']
   if entity=='security':cols+=['x.security_key','x.kind']
   if entity=='allocation':cols+=['x.component','CAST(x.event_id AS TEXT)']
  where.append('('+' OR '.join("LOWER("+x+") LIKE ? ESCAPE '!'" for x in cols)+')');args.extend([needle]*len(cols))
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
