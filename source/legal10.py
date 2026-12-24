"""Part 10 synthetic legal dossier: no filing, service, bank or sanctions.

Separate live case scope, independent procedure review and exact authorizing
mandate. A local approved project is never a sent document or payment. The
financial packet is a safe verified snapshot, not borrowed bank access.
"""
import base64,collections,contextlib,datetime as dt,hashlib,json,os,re,secrets,sqlite3
import app,access
from organization import Reject,fail,now,j

BASE='/api/legal10'
LEGAL={'legal_counsel','legal_lead','director','legal_representative','council','council_secretary'}
AUTHORIZERS={'director','legal_representative'}
KINDS={'debt','contract','claim','court','enforcement','bankruptcy','cf_threat'}
ACTION_KINDS={'claim','lawsuit','court_position','appeal','enforcement','bankruptcy_claim','settlement','cf_payout','risk_notice','legal_analysis'}
MONETARY={'claim','lawsuit','enforcement','bankruptcy_claim','settlement'}
OUTGOING={'claim_sent':'claim','lawsuit_filed':'lawsuit','appeal_filed':'appeal','enforcement_application':'enforcement','bankruptcy_claim_filed':'bankruptcy_claim','court_position_filed':'court_position','settlement_recorded':'settlement'}
EVENTS=set(OUTGOING)|{'claim_received','court_registered','court_decision','court_decision_final','appeal_pending','appeal_result','enforcement_open','enforcement_fact','bankruptcy_notice','bankruptcy_register','payment_observed','procedure_terminated','cf_claim_received','cf_entitlement_confirmed','other_documented'}
FILE_KINDS={'source_copy','manual_document','court_document','financial_document','director_authority','power_of_attorney','council_protocol','delivery_proof','external_record'}
MAX_FILE=512*1024
MAX_CENTS=99999999999999
LABELS={
 'Юрист А':'legal_counsel','Юрист А — руководитель':'legal_lead',
 'Юрист Б':'legal_counsel','Юрист Б — руководитель':'legal_lead',
 'ГД — юридические дела А':'director','Представитель по доверенности А':'legal_representative',
 'Совет — юридический акт А':'council','Секретарь Совета — юридический акт А':'council_secretary'}

def p12():return os.environ.get('GUILD_PART12')=='1'
def enabled():return os.environ.get('GUILD_PART10')=='1' or p12()
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
def ident(v):return access.ident(v)
def txt(v,label='значение',length=2000):return access.text(v,label,length)
def exact(d,required,optional=()):
 if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')
def hashobj(v):return hashlib.sha256(j(v).encode()).hexdigest()
def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()
def day(v,future=False):
 if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата YYYY-MM-DD')
 d=dt.date.fromisoformat(v).isoformat()
 if not future and d>today():raise ValueError('Дата наблюдаемого факта не может быть будущей')
 return d
def cents(v):
 if v is None:return None
 if not isinstance(v,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?',v):raise ValueError('Сумма RUB — точная десятичная строка')
 a,_,b=v.partition('.');k=int(a)*100+int(b.ljust(2,'0') or '0')
 if k>MAX_CENTS:raise ValueError('Недопустимая сумма')
 return k
def money(v):return f'{v//100}.{v%100:02d}'
@contextlib.contextmanager
def atomic(c,name):
 c.execute('SAVEPOINT '+name)
 try:yield
 except BaseException:c.execute('ROLLBACK TO '+name);c.execute('RELEASE '+name);raise
 else:c.execute('RELEASE '+name)

def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS legal10_narrow_accounts(login TEXT PRIMARY KEY REFERENCES accounts(login),reason TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS legal10_scopes(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id INTEGER NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,issuer TEXT NOT NULL,person_key TEXT NOT NULL,created TEXT NOT NULL,revoked_at TEXT,revoke_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_scope_lookup ON legal10_scopes(login,role,start,end,revoked_at,scope_kind,scope_id);
 CREATE TABLE IF NOT EXISTS legal10_cases(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),contract_id INTEGER REFERENCES entries(id),kind TEXT NOT NULL,title TEXT NOT NULL,subject TEXT NOT NULL,parties TEXT NOT NULL,claim_amount_cents INTEGER,fund TEXT,source TEXT NOT NULL,source_hash TEXT NOT NULL,source_file_id INTEGER,version INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'draft',analysis TEXT,normative_basis TEXT,analysis_evidence TEXT,close_request TEXT,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS legal10_cases_scope ON legal10_cases(org_id,state,id);
 CREATE TABLE IF NOT EXISTS legal10_files(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),kind TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,UNIQUE(case_id,kind,name,sha256));
 CREATE INDEX IF NOT EXISTS legal10_file_scope ON legal10_files(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_mandates(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),action_kind TEXT NOT NULL,action_id INTEGER,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,issuer TEXT NOT NULL,max_amount_cents INTEGER,fund TEXT,created TEXT NOT NULL,revoked_at TEXT,revoke_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_mandate_lookup ON legal10_mandates(login,role,case_id,action_kind,start,end,revoked_at);
 CREATE TABLE IF NOT EXISTS legal10_actions(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),case_version INTEGER NOT NULL,source_hash TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,basis TEXT NOT NULL,evidence TEXT NOT NULL,amount_cents INTEGER,fund TEXT,state TEXT NOT NULL DEFAULT 'draft',version INTEGER NOT NULL DEFAULT 1,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,authorizer TEXT,authorizer_role TEXT,authorizer_person TEXT,mandate_id INTEGER REFERENCES legal10_mandates(id),authorization_reason TEXT,authorized_at TEXT,protocol TEXT,protocol_actor TEXT,protocol_person TEXT,protocol_hash TEXT,protocol_confirmed_by TEXT);
 CREATE INDEX IF NOT EXISTS legal10_actions_scope ON legal10_actions(case_id,state,id);
 CREATE TABLE IF NOT EXISTS legal10_deadlines(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),deadline_type TEXT NOT NULL,normative_basis TEXT NOT NULL,observed_at TEXT NOT NULL,due_at TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',verified_by TEXT,verified_at TEXT,verify_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_deadlines_scope ON legal10_deadlines(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_events(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),event_kind TEXT NOT NULL,observed_at TEXT NOT NULL,reference TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES legal10_files(id),evidence_sha256 TEXT NOT NULL,action_id INTEGER REFERENCES legal10_actions(id),amount_cents INTEGER,actor TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',verified_by TEXT,verified_at TEXT,verify_reason TEXT);
 CREATE INDEX IF NOT EXISTS legal10_event_scope ON legal10_events(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_history(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),target TEXT NOT NULL,target_id INTEGER,version INTEGER NOT NULL,event TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS legal10_history_scope ON legal10_history(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_notices(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES legal10_cases(id),target_role TEXT NOT NULL,recipient TEXT,state TEXT NOT NULL DEFAULT 'ready',created_at TEXT NOT NULL,sent_at TEXT);
 CREATE INDEX IF NOT EXISTS legal10_notice_scope ON legal10_notices(case_id,id);
 CREATE TABLE IF NOT EXISTS legal10_finance_packets(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),account_id INTEGER NOT NULL,source_kind TEXT NOT NULL,source_id INTEGER NOT NULL,source_version INTEGER NOT NULL,as_of TEXT NOT NULL,source_snapshot TEXT NOT NULL,source_hash TEXT NOT NULL,freshness TEXT NOT NULL,evidence_id INTEGER NOT NULL,evidence_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(account_id,source_kind,source_id,source_hash,freshness,evidence_id));
 CREATE INDEX IF NOT EXISTS legal10_fin_scope ON legal10_finance_packets(org_id,account_id,id);
 """)
 for t in ('legal10_files','legal10_history','legal10_finance_packets'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'Immutable local legal evidence'); END")
 for t in ('legal10_cases','legal10_actions','legal10_deadlines','legal10_events','legal10_mandates','legal10_scopes','legal10_notices'):
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_delete BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT,'Immutable legal history'); END")
 c.executescript("""
 CREATE TRIGGER IF NOT EXISTS legal10_action_immutable BEFORE UPDATE ON legal10_actions WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.case_version IS NOT OLD.case_version OR NEW.source_hash IS NOT OLD.source_hash OR NEW.kind IS NOT OLD.kind
 OR NEW.title IS NOT OLD.title OR NEW.body IS NOT OLD.body OR NEW.basis IS NOT OLD.basis OR NEW.evidence IS NOT OLD.evidence
 OR NEW.amount_cents IS NOT OLD.amount_cents OR NEW.fund IS NOT OLD.fund OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.actor_role IS NOT OLD.actor_role OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at OR NEW.version<>OLD.version+1
 OR OLD.state IN ('authorized_local','returned','rejected','council_refused')
 BEGIN SELECT RAISE(ABORT,'Immutable legal project'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_case_identity BEFORE UPDATE ON legal10_cases WHEN
 NEW.org_id IS NOT OLD.org_id OR NEW.contract_id IS NOT OLD.contract_id OR NEW.kind IS NOT OLD.kind OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.actor_role IS NOT OLD.actor_role OR NEW.created_at IS NOT OLD.created_at OR NEW.reason IS NOT OLD.reason OR NEW.version<>OLD.version+1 OR OLD.state='closed'
 BEGIN SELECT RAISE(ABORT,'Immutable legal case identity'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_deadline_fixed BEFORE UPDATE ON legal10_deadlines WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.deadline_type IS NOT OLD.deadline_type OR NEW.normative_basis IS NOT OLD.normative_basis OR NEW.observed_at IS NOT OLD.observed_at OR NEW.due_at IS NOT OLD.due_at OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR OLD.state<>'pending'
 BEGIN SELECT RAISE(ABORT,'Immutable legal deadline'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_event_fixed BEFORE UPDATE ON legal10_events WHEN
 NEW.case_id IS NOT OLD.case_id OR NEW.event_kind IS NOT OLD.event_kind OR NEW.observed_at IS NOT OLD.observed_at OR NEW.reference IS NOT OLD.reference OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.action_id IS NOT OLD.action_id OR NEW.amount_cents IS NOT OLD.amount_cents OR NEW.actor IS NOT OLD.actor OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR OLD.state<>'pending'
 BEGIN SELECT RAISE(ABORT,'Immutable legal observed event'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_scope_fixed BEFORE UPDATE ON legal10_scopes WHEN
 NEW.login IS NOT OLD.login OR NEW.role IS NOT OLD.role OR NEW.scope_kind IS NOT OLD.scope_kind OR NEW.scope_id IS NOT OLD.scope_id OR NEW.start IS NOT OLD.start OR NEW.end IS NOT OLD.end OR NEW.basis IS NOT OLD.basis OR NEW.issuer IS NOT OLD.issuer OR NEW.person_key IS NOT OLD.person_key OR OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL
 BEGIN SELECT RAISE(ABORT,'Immutable legal appointment'); END;
 CREATE TRIGGER IF NOT EXISTS legal10_mandate_fixed BEFORE UPDATE ON legal10_mandates WHEN
 NEW.login IS NOT OLD.login OR NEW.role IS NOT OLD.role OR NEW.case_id IS NOT OLD.case_id OR NEW.action_kind IS NOT OLD.action_kind OR NEW.action_id IS NOT OLD.action_id OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.evidence_sha256 IS NOT OLD.evidence_sha256 OR NEW.start IS NOT OLD.start OR NEW.end IS NOT OLD.end OR NEW.basis IS NOT OLD.basis OR NEW.issuer IS NOT OLD.issuer OR NEW.max_amount_cents IS NOT OLD.max_amount_cents OR NEW.fund IS NOT OLD.fund OR OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL
 BEGIN SELECT RAISE(ABORT,'Immutable legal mandate'); END;
 
 """)

def live(c,u):
 if not isinstance(u,dict) or not isinstance(u.get('login'),str):return False
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(u['login'],)).fetchone()
 return bool(a and a['active'] and a['role']==u.get('role'))
def org_exists(c,id):
 return bool(type(id) is int and c.execute('SELECT 1 FROM entries WHERE id=? AND registry=1',(id,)).fetchone())
def seed_scope(c,login,role,scope_kind,scope_id,start=None,end=None,basis='Учебная компетенция',issuer='Учебное назначение',person_key=None):
 if role not in LEGAL or not live(c,{'login':login,'role':role}):fail(403,'Недопустимая учётная роль')
 if scope_kind=='organization':valid=org_exists(c,scope_id)
 elif scope_kind=='case':valid=type(scope_id) is int and bool(c.execute('SELECT 1 FROM legal10_cases WHERE id=?',(scope_id,)).fetchone())
 else:valid=False
 if not valid:fail(404,'Область назначения недоступна')
 p=txt(person_key if person_key is not None else login,'учебная личность',100)
 old=c.execute('SELECT DISTINCT person_key FROM legal10_scopes WHERE login=?',(login,)).fetchall()
 if any(r['person_key']!=p for r in old):fail(409,'Личность уже зафиксирована')
 st=access.stamp(start) if start else access.now();en=access.stamp(end) if end else access.future(365)
 if st>=en:raise ValueError('Срок назначения')
 return c.execute('INSERT INTO legal10_scopes(login,role,scope_kind,scope_id,start,end,basis,issuer,person_key,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(login,role,scope_kind,scope_id,st,en,txt(basis),txt(issuer),p,now())).lastrowid
def revoke_scope(c,id,reason):
 if not c.execute('UPDATE legal10_scopes SET revoked_at=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now(),txt(reason),ident(id))).rowcount:fail(409,'Назначение недоступно/отозвано')
def scopes(c,u):
 if not live(c,u) or u['role'] not in LEGAL or not table(c,'legal10_scopes'):return []
 t=access.now();return [dict(x) for x in c.execute('SELECT * FROM legal10_scopes WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],u['role'],t,t))]
def extra_roles(c,login):
 if not enabled() or not table(c,'legal10_scopes'):return set()
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(login,)).fetchone()
 return {a['role']} if a and a['active'] and a['role'] in LEGAL and scopes(c,{'login':login,'role':a['role']}) else set()
def person(c,u):
 xs=scopes(c,u);keys={x['person_key'] for x in xs}
 if len(keys)!=1:fail(403,'Нет действующего назначения учебной личности')
 return next(iter(keys))
def root_live(c,u):
 return bool(live(c,u) and u['role'] in {'president','uit'} and table(c,'access_appointments') and access.has_role(c,u))
def covers(c,u,org,id=None,roles=None):
 if not live(c,u):return False
 if roles is None and root_live(c,u):return True
 if roles is not None and u['role'] not in roles:return False
 return any(x['scope_kind']=='organization' and x['scope_id']==org or id is not None and x['scope_kind']=='case' and x['scope_id']==id for x in scopes(c,u))
def require_case(c,u,id,roles=None):
 q=c.execute('SELECT org_id FROM legal10_cases WHERE id=?',(ident(id),)).fetchone()
 if not q or not covers(c,u,q['org_id'],id):fail(404,'Дело недоступно')
 if roles is not None and not covers(c,u,q['org_id'],id,roles):fail(403,'Нет процессуальной компетенции')
 return dict(c.execute('SELECT * FROM legal10_cases WHERE id=?',(id,)).fetchone())
def distinct(c,u,*pairs):
 p=person(c,u)
 if any(a==u['login'] or b==p for a,b in pairs if a or b):fail(403,'Требуются независимые личности')
def role_still_live(c,r,login,role,pk):
 who={'login':login,'role':role}
 return bool(covers(c,who,r['org_id'],r['id'],{role}) and person(c,who)==pk)
def history(c,r,u,event,reason,target='case',target_id=None,version=None,details=None):
 c.execute('INSERT INTO legal10_history(case_id,target,target_id,version,event,actor,role,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],target,target_id or r['id'],version if version is not None else r['version'],event,u['login'],u['role'],now(),reason,j(details or {})))
def bump(c,r,u,event,reason,changes=None,details=None):
 fields=changes or {};v=r['version']+1
 if c.execute('UPDATE legal10_cases SET version=?,updated_at=?'+(' ,'+','.join(k+'=?' for k in fields) if fields else '')+' WHERE id=? AND version=?',(v,now(),*fields.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия дела изменилась')
 history(c,r,u,event,reason,version=v,details=details)

def file_payload(d):
 exact(d,{'name','mime','content_b64'},{'kind'});name=txt(d['name'],'имя файла',120);kind=d.get('kind','manual_document');mime=d['mime'];b=d['content_b64']
 if kind not in FILE_KINDS or any(ch in name for ch in '/\\:\r\n\x00') or name in {'.','..'} or not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Учебный файл')
 try:raw=base64.b64decode(b,validate=True)
 except (TypeError,ValueError):raise ValueError('Кодировка файла') from None
 if not 0<len(raw)<=MAX_FILE:raise ValueError('Размер учебного файла')
 if mime=='text/plain' and name.lower().endswith('.txt'):
  text=raw.decode('utf-8')
  if any(ord(x)<32 and x not in '\r\n\t' for x in text):raise ValueError('Недопустимый текстовый файл')
 elif mime=='application/pdf' and name.lower().endswith('.pdf') and raw.startswith(b'%PDF-') and b'%%EOF' in raw[-1024:]:pass
 else:raise ValueError('Только TXT/PDF')
 return kind,name,mime,raw
def save_file(c,case,u,d):
 kind,name,mime,raw=file_payload(d);sha=hashlib.sha256(raw).hexdigest()
 old=c.execute('SELECT id FROM legal10_files WHERE case_id=? AND kind=? AND name=? AND sha256=?',(case,kind,name,sha)).fetchone()
 if old:fail(409,'Доказательство уже зарегистрировано')
 return c.execute('INSERT INTO legal10_files(case_id,kind,name,mime,size,sha256,content,actor,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(case,kind,name,mime,len(raw),sha,raw,u['login'],now())).lastrowid
def verify_file(c,case,id,kinds=None):
 r=c.execute('SELECT * FROM legal10_files WHERE id=? AND case_id=?',(ident(id),case)).fetchone()
 if not r:fail(404,'Доказательство недоступно')
 if kinds is not None and r['kind'] not in kinds:fail(409,'Тип документа не соответствует основанию')
 if len(r['content'])!=r['size'] or hashlib.sha256(r['content']).hexdigest()!=r['sha256']:fail(409,'Нарушена целостность доказательства')
 return dict(r)
def evidence_refs(c,case,ids):
 if not isinstance(ids,list) or not 1<=len(ids)<=40 or any(type(x) is not int for x in ids) or len(set(ids))!=len(ids):raise ValueError('Выберите конкретные доказательства')
 return [{k:x[k] for k in ('id','version','sha256','kind')} for x in (verify_file(c,case,id) for id in ids)]
def reverify(c,case,refs):
 for r in refs:
  f=verify_file(c,case,r['id'])
  if f['version']!=r['version'] or f['sha256']!=r['sha256'] or f['kind']!=r['kind']:fail(409,'Версия доказательства изменилась')

def seed_mandate(c,login,role,case_id,action_kind,evidence_id,start=None,end=None,basis='Учебное полномочие',issuer='Учебный документ',max_amount=None,fund=None,action_id=None):
 if role not in AUTHORIZERS or action_kind not in ACTION_KINDS-{'cf_payout'}:fail(403,'Недопустимая функция представительства')
 u={'login':login,'role':role};require_case(c,u,case_id,AUTHORIZERS)
 e=verify_file(c,case_id,evidence_id,{'director_authority'} if role=='director' else {'power_of_attorney'})
 if action_id is not None:
  a=c.execute('SELECT kind FROM legal10_actions WHERE id=? AND case_id=?',(ident(action_id),case_id)).fetchone()
  if not a or a['kind']!=action_kind:fail(404,'Проект недоступен')
 if fund not in {None,'VV','ODO'}:raise ValueError('Область фонда')
 st=access.stamp(start) if start else access.now();en=access.stamp(end) if end else access.future(365)
 if st>=en:raise ValueError('Период полномочия')
 return c.execute('INSERT INTO legal10_mandates(login,role,case_id,action_kind,action_id,evidence_id,evidence_sha256,start,end,basis,issuer,max_amount_cents,fund,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(login,role,case_id,action_kind,action_id,evidence_id,e['sha256'],st,en,txt(basis),txt(issuer),cents(max_amount),fund,now())).lastrowid
def revoke_mandate(c,id,reason):
 if not c.execute('UPDATE legal10_mandates SET revoked_at=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now(),txt(reason),ident(id))).rowcount:fail(409,'Полномочие недоступно или отозвано')
def matching_mandates(c,u,a):
 if not live(c,u) or u['role'] not in AUTHORIZERS:return []
 r=require_case(c,u,a['case_id'],AUTHORIZERS);t=access.now()
 items=[]
 for m in c.execute("""SELECT * FROM legal10_mandates WHERE login=? AND role=? AND case_id=? AND action_kind=? AND (action_id IS NULL OR action_id=?) AND start<=? AND end>? AND revoked_at IS NULL""",(u['login'],u['role'],a['case_id'],a['kind'],a['id'],t,t)):
  if a['amount_cents'] is not None and (m['max_amount_cents'] is None or a['amount_cents']>m['max_amount_cents']):continue
  if m['fund']!=a['fund']:continue
  try:e=verify_file(c,r['id'],m['evidence_id'],{'director_authority'} if u['role']=='director' else {'power_of_attorney'})
  except Reject:continue
  if e['sha256']==m['evidence_sha256']:items.append(dict(m))
 return items

# Safe finance packet freshness: hashes all current immutable facts and source
# versions for this one account, never expose bank fields to legal roles.
def finance_stamp(c,account):
 refs={}
 for t,sql in [
  ('f11_events','SELECT id,kind,account_id,booking_date,amount_cents,evidence_id,reverses_id,replaces_id FROM f11_events WHERE account_id=? ORDER BY id'),
  ('f11_imports',"SELECT id,source_kind,source_ref,source_version,sha256,version,state FROM f11_imports WHERE account_id=? AND state='confirmed' ORDER BY id"),
  ('f11_reconciliations','SELECT id,period,revision,snapshot_hash,state,version FROM f11_reconciliations WHERE account_id=? ORDER BY id'),
  ('f11_obligations',"SELECT x.id,x.amount_cents,x.rule_id,x.evidence_id,v.state FROM f11_obligations x LEFT JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_allocations',"SELECT x.id,x.event_id,x.obligation_id,x.amount_cents,x.reverses_id,v.state FROM f11_allocations x LEFT JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_charge_corrections',"SELECT x.id,x.obligation_id,v.state FROM f11_charge_corrections x LEFT JOIN f11_ob_reviews v ON v.entity='correction' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_loan_allocations',"SELECT x.id,x.event_id,x.loan_id,x.amount_cents,x.reverses_id,v.state FROM f11_loan_allocations x LEFT JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_loan_terms',"SELECT x.id,x.loan_id,x.terms_version,x.evidence_id,v.state FROM f11_loan_terms x LEFT JOIN f11_loan_reviews v ON v.entity='terms' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_loan_security',"SELECT x.id,x.security_version,x.document_evidence_id,x.assessment_evidence_id,v.state FROM f11_loan_security x LEFT JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_loan_handoffs',"SELECT x.id,x.snapshot_hash,v.state FROM f11_loan_handoffs x LEFT JOIN f11_loan_reviews v ON v.entity='handoff' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id"),
  ('f11_loan_voids',"SELECT x.id,x.loan_id,x.placement_id,v.state FROM f11_loan_voids x LEFT JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=x.id WHERE x.account_id=? ORDER BY x.id")]:
  if table(c,t):refs[t]=[dict(r) for r in c.execute(sql,(account,))]
 return hashobj(refs)
def finance_live(c,u,account=None):
 if not live(c,u) or u['role']!='finance_chief' or not table(c,'f11_accounts'):return False
 import finance11_ledger as l
 return bool(l.scope_accounts(c,u,'review_reconciliation')) if account is None else l.authorize(c,u,account,'review_reconciliation')
def full_coverage(c,u,account,start,end):
 import finance11_reconcile as rec
 if not table(c,'f11_reconciliations'):return False
 d=dt.date.fromisoformat(start).replace(day=1);last=dt.date.fromisoformat(end)
 # No guessing of old periods. Bounded, fail-closed, and stop at first missing source.
 n=0
 while d<=last:
  n+=1
  if n>60 or rec.coverage(c,u,account,d.isoformat())['coverage']!='verified':return False
  d=(d+dt.timedelta(days=32)).replace(day=1)
 return True
def has_unallocated_receipt(c,u,account,start,end,payer,reference=None):
 import finance11_ledger as l,finance11_obligations as ob,finance11_loans as loans
 for e in l.effective_events_for(c,u,account,start=start,end=end):
  if e['kind']!='movement' or e['direction']!='credit' or e['transfer_id'] is not None:continue
  if e['payer_ref'] in (None,'',payer) or reference is not None and e['purpose']==reference:
   if e['amount_cents']>ob.active_allocated_cents(c,e['id'])+loans.active_loan_allocated(c,e['id']):return True
 return False
def create_finance_packet(c,u,d):
 exact(d,{'source_kind','source_id','source_version','org_id','as_of','evidence_id','reason'},{'verified_amount'})
 if not finance_live(c,u):fail(403,'Нужно назначение главного бухгалтера')
 import finance11_ledger as l,finance11_obligations as ob,finance11_loans as loans
 kind=d['source_kind'];id=ident(d['source_id']);version=ident(d['source_version']);asof=day(d['as_of']);org=ident(d['org_id']);why=txt(d['reason'])
 if not org_exists(c,org):fail(404,'Организация недоступна')
 with atomic(c,'legal_fin_packet'):
  if kind=='obligation':
   f=ob.obligation_detail(c,u,id);account=f['account_id']
   if f['org_id']!=org or f['state']!='confirmed' or f.get('corrected') or f['version']!=version or f['charge_date']>asof:fail(409,'Финансовое основание не подтверждено/не соответствует делу')
   if not finance_live(c,u,account):fail(404,'Финансовый источник недоступен')
   l.verify_evidence(c,account,f['evidence_id'],f['charge_date'])
   allocated=ob.allocations_active(c,'obligation_id',id)
   paid=sum(x['amount_cents'] for x in allocated if l.confirmed_event(c,u,x['event_id'])['booking_date']<=asof)
   eligible=f['due']<=asof and sum(x['amount_cents'] for x in allocated)==paid and full_coverage(c,u,account,f['charge_date'],asof) and not has_unallocated_receipt(c,u,account,f['charge_date'],today(),f['payer_ref'],f['reference'])
   remaining=f['amount_cents']-paid
   # Only exact current recorded facts, no bank payer or raw entry disclosure.
   summary={'source_kind':kind,'source_id':id,'source_version':version,'org_id':org,'episode':f['episode'],'account_id':account,'fund':l.require_account(c,u,account,'business')['fund'],'as_of':asof,'charge_cents':f['amount_cents'],'paid_cents':paid,'recorded_remaining_cents':remaining,'due_at':f['due'],'allocation_ids':[x['id'] for x in allocated]}
  elif kind=='loan_handoff':
   f=loans.handoff_detail(c,u,id);account=f['account_id']
   if f['state']!='ready' or f['version']!=version or f['snapshot']['org_id']!=org or f['snapshot']['summary']['as_of']!=asof:fail(409,'Финансовый пакет займа не соответствует делу')
   if not finance_live(c,u,account):fail(404,'Финансовый источник недоступен')
   loan=loans.row(c,'loan',f['loan_id'])
   if hashobj(loans.handoff_snapshot(c,u,loan,asof,f['evidence_id']))!=f['snapshot_hash']:fail(409,'Финансовый снимок займа устарел')
   s=f['snapshot']['summary'];remaining=s['planned_overdue_unallocated_cents']
   eligible=remaining is not None and all(x['booking_date']<=asof for x in f['snapshot']['allocations']) and full_coverage(c,u,account,loan['issued_at'],asof) and not has_unallocated_receipt(c,u,account,loan['issued_at'],today(),loan['payer_ref'],loan['contract_number'])
   summary={'source_kind':kind,'source_id':id,'source_version':version,'org_id':org,'episode':f['snapshot']['episode'],'account_id':account,'fund':'ODO','as_of':asof,'recorded_remaining_cents':s['principal_recorded_outstanding_cents'],'planned_overdue_unallocated_cents':remaining,'paid_cents':s['principal_paid_cents'],'loan_snapshot_hash':f['snapshot_hash']}
  else:raise ValueError('Вид финансового источника')
  if not finance_live(c,u,account):fail(404,'Финансовый источник недоступен')
  proof=l.verify_evidence(c,account,ident(d['evidence_id']),asof)
  if proof['source_kind'] not in {'decision','reconciliation','manual_document'}:fail(409,'Нужно документированное финансовое основание')
  requested=cents(d.get('verified_amount'))
  if requested is not None and (not eligible or requested!=remaining):fail(409,'Нет полного покрытия и точного документированного остатка; только вопрос на проверку')
  summary.update(verified_claim_cents=requested if eligible else None,quality='verified_financial_basis' if requested is not None and requested>0 else 'settled_verified' if requested==0 else 'recorded_only',coverage='verified' if eligible else 'unknown',notice='Финансовый снимок, не юридическое признание долга или совершённое взыскание.')
  sha=hashobj(summary);stamp=finance_stamp(c,account)
  old=c.execute('SELECT id FROM legal10_finance_packets WHERE account_id=? AND source_kind=? AND source_id=? AND source_hash=? AND freshness=? AND evidence_id=?',(account,kind,id,sha,stamp,proof['id'])).fetchone()
  if old:return finance_packet_detail(c,u,old['id'])
  packet=c.execute('INSERT INTO legal10_finance_packets(org_id,account_id,source_kind,source_id,source_version,as_of,source_snapshot,source_hash,freshness,evidence_id,evidence_sha256,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(org,account,kind,id,version,asof,j(summary),sha,stamp,proof['id'],proof['sha256'],u['login'],u['role'],l.person(c,u),why,now())).lastrowid
 return finance_packet_detail(c,u,packet)
def packet_raw(c,id):
 r=c.execute('SELECT * FROM legal10_finance_packets WHERE id=?',(ident(id),)).fetchone()
 if not r:fail(404,'Финансовый пакет недоступен')
 return dict(r)
def packet_current(c,r):
 if not table(c,'f11_evidence'):return False
 import finance11_ledger as l
 try:p=l.verify_evidence(c,r['account_id'],r['evidence_id'],r['as_of'])
 except Reject:return False
 return p['sha256']==r['evidence_sha256'] and hashobj(json.loads(r['source_snapshot']))==r['source_hash'] and finance_stamp(c,r['account_id'])==r['freshness']
def finance_packet_detail(c,u,id):
 q=c.execute('SELECT org_id,account_id FROM legal10_finance_packets WHERE id=?',(ident(id),)).fetchone()
 if not q or not (finance_live(c,u,q['account_id']) or covers(c,u,q['org_id'],roles={'legal_counsel','legal_lead'}) or root_live(c,u)):fail(404,'Финансовый пакет недоступен')
 r=packet_raw(c,id)
 if u['role']=='uit':return {'id':r['id'],'version':1,'created_at':r['created_at']}
 return {'id':r['id'],'version':1,'org_id':r['org_id'],'source_kind':r['source_kind'],'source_version':r['source_version'],'source_hash':r['source_hash'],'snapshot':json.loads(r['source_snapshot']),'current':packet_current(c,r),'created_at':r['created_at'],'local_only':True}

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

def case_caps(c,u,r):
 read=covers(c,u,r['org_id'],r['id']);counsel=read and covers(c,u,r['org_id'],r['id'],{'legal_counsel'});lead=read and covers(c,u,r['org_id'],r['id'],{'legal_lead'})
 independent=lead and u['login']!=r['actor'] and person(c,u)!=r['actor_person']
 active=r['state']!='closed';opened=r['state']=='open'
 try:fresh=source_current(c,r)
 except Reject:fresh=False
 close=json.loads(r['close_request']) if r['close_request'] else None
 return {'open':bool(independent and r['state']=='draft' and fresh and role_still_live(c,r,r['actor'],r['actor_role'],r['actor_person'])),'analysis':bool(counsel and active),'upload':bool(counsel and active),'refresh_source':bool(counsel and active),'deadline':bool(counsel and opened),'verify_deadline':bool(lead and opened),
 'event':bool(counsel and opened),'verify_event':bool(lead and opened),'create_action':bool(counsel and opened and fresh and r['analysis']),
 'request_close':bool(counsel and opened),'close':bool(lead and opened and close and close['actor']!=u['login'] and close['person']!=person(c,u) and fresh)}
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
def action_caps(c,u,a,r):
 read=covers(c,u,r['org_id'],r['id']);lead=read and covers(c,u,r['org_id'],r['id'],{'legal_lead'})
 distinctlead=lead and u['login']!=a['actor'] and person(c,u)!=a['actor_person']
 try:fresh=bool(r['state']=='open' and compatible_case_version(c,r,a) and source_current(c,r) and role_still_live(c,r,a['actor'],a['actor_role'],a['actor_person']) and (a['state']=='draft' or a['reviewer'] is not None and role_still_live(c,r,a['reviewer'],'legal_lead',a['reviewer_person'])))
 except Reject:fresh=False
 council=read and covers(c,u,r['org_id'],r['id'],{'council'})
 secretary=read and covers(c,u,r['org_id'],r['id'],{'council_secretary'})
 if council:council=person(c,u) not in {a['actor_person'],a['reviewer_person']} and u['login'] not in {a['actor'],a['reviewer']}
 if secretary:secretary=person(c,u) not in {a['actor_person'],a['reviewer_person'],a['protocol_person']} and u['login'] not in {a['actor'],a['reviewer'],a['protocol_actor']}
 mandates=[]
 if read and fresh and a['state']=='reviewed' and a['kind']!='cf_payout' and covers(c,u,r['org_id'],r['id'],AUTHORIZERS):
  if person(c,u) not in {a['actor_person'],a['reviewer_person']} and u['login'] not in {a['actor'],a['reviewer']}:
   mandates=matching_mandates(c,u,a)
   try:monetary_gate(r,a)
   except Reject:mandates=[]
 if p12() and a['kind']=='cf_payout':
  council=bool(council or secretary)
  secretary=False
  if council and a['state']=='reviewed' and fresh:
   try:payout_snapshot(c,a['id'])
   except Reject:council=False
 return {'review':bool(distinctlead and a['state']=='draft' and fresh),'return':bool(distinctlead and a['state']=='draft'),'reject':bool(distinctlead and a['state']=='draft'),
 'authorize':bool(mandates),'council_record':bool(council and a['state']=='reviewed' and a['kind']=='cf_payout' and fresh),'council_confirm':bool(secretary and a['state']=='council_recorded' and a['kind']=='cf_payout' and fresh)},mandates
def raw_action(c,u,id):
 q=c.execute('SELECT case_id FROM legal10_actions WHERE id=?',(ident(id),)).fetchone()
 if not q:fail(404,'Проект недоступен')
 r=require_case(c,u,q['case_id']);a=dict(c.execute('SELECT * FROM legal10_actions WHERE id=?',(id,)).fetchone());return a,r
def action_view(c,u,a,r):
 if u['role']=='uit':return {k:a[k] for k in ('id','case_id','version','state','created_at')}
 out={k:v for k,v in a.items() if k not in {'actor_person','reviewer_person','authorizer_person','protocol_person'}};out['evidence']=json.loads(a['evidence']);out['protocol']=json.loads(a['protocol']) if a['protocol'] else None
 out['capabilities'],ms=action_caps(c,u,a,r)
 out['mandates']=[{k:m[k] for k in ('id','action_kind','action_id','start','end','basis','issuer','evidence_id','max_amount_cents','fund')} for m in ms]
 out.update(sent_at=None,external_action=False,payment_created=False,legal_signature=False,local_only=True)
 return out
def action_detail(c,u,id):
 a,r=raw_action(c,u,id);return action_view(c,u,a,r)
def case_detail(c,u,id):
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
 out['actions']=[action_view(c,u,dict(x),r) for x in c.execute('SELECT * FROM legal10_actions WHERE case_id=? ORDER BY id',(id,))]
 out['notices']=[dict(x) for x in c.execute('SELECT * FROM legal10_notices WHERE case_id=? ORDER BY id',(id,))]
 try:fresh=source_current(c,r)
 except Reject:fresh=False
 out['source_current']=fresh;out['capabilities']=case_caps(c,u,r)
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
  old=c.execute("SELECT id FROM legal10_cases WHERE org_id=? AND kind=? AND title=? AND source_hash=? AND state<>'closed'",(org,kind,title,sha)).fetchone()
  if old:return case_detail(c,u,old['id'])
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
  needle='%'+q.casefold().replace('!','!!').replace('%','!%').replace('_','!_')+'%'
  cols=['CAST(x.id AS TEXT)']
  if which!='finance-packets':cols+=['x.state']
  if not technical and which in {'cases','actions'}:cols+=['x.title','x.kind']
  filters.append('('+' OR '.join("LOWER("+x+") LIKE ? ESCAPE '!'" for x in cols)+')');args.extend([needle]*len(cols))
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

def narrow(c,login):
 return bool(table(c,'legal10_narrow_accounts') and c.execute('SELECT 1 FROM legal10_narrow_accounts WHERE login=?',(login,)).fetchone())
def seed(c,credentials):
 """Trusted isolated synthetic fixture, no real external action or credential logs."""
 import portal
 if c.execute('SELECT 1 FROM legal10_cases LIMIT 1').fetchone() or any(x['label'] in LABELS for x in credentials):raise RuntimeError('Учебный юридический контур уже заполнен')
 out=list(credentials);prior={x['label']:x for x in credentials}
 owners={}
 for key in ('А','Б'):
  member=prior.get('Член '+key)
  if not member:raise RuntimeError('Нет учебного члена '+key)
  owners[key]=c.execute('SELECT organization FROM member_accounts WHERE login=?',(member['login'],)).fetchone()[0]
 end=access.future(3650)
 def account(label,role,org):
  login='training-p10-legal-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
  c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,'Учебный юридический контур'))
  c.execute('INSERT INTO legal10_narrow_accounts VALUES(?,?)',(login,'Только конкретная учебная юридическая компетенция, не общий доступ'))
  seed_scope(c,login,role,'organization',org,end=end,person_key='legal10-'+login,basis='Вымышленное учебное назначение, не фактическое должностное право')
  out.append({'label':label,'role':role,'login':login,'password':password})
  return {'login':login,'role':role}
 counsel=account('Юрист А','legal_counsel',owners['А']);lead=account('Юрист А — руководитель','legal_lead',owners['А'])
 other=account('Юрист Б','legal_counsel',owners['Б']);other_lead=account('Юрист Б — руководитель','legal_lead',owners['Б'])
 director=account('ГД — юридические дела А','director',owners['А']);rep=account('Представитель по доверенности А','legal_representative',owners['А'])
 if p12():
  for label,role in [('Совет — учебное решение','council'),('Секретарь Совета','council_secretary')]:
   prev=prior.get(label)
   if not prev or prev['role']!=role:raise RuntimeError('Не найдено точное учебное лицо Совета: '+label)
   seed_scope(c,prev['login'],role,'organization',owners['А'],end=end,person_key='legal10-'+prev['login'],basis='Только учебная предметная область А для локальной фиксации удостоверенного решения')
 else:
  council=account('Совет — юридический акт А','council',owners['А']);secretary=account('Секретарь Совета — юридический акт А','council_secretary',owners['А'])
 def sf(name,kind='source_copy',content=None):
  return {'name':name,'mime':'text/plain','kind':kind,'content_b64':base64.b64encode((content or 'Вымышленный учебный документ, не реальное юридическое действие: '+name).encode()).decode()}
 why='Вымышленное учебное основание, внешняя отправка не производится'
 def create(who,org,title,kind='court',amount=None,fund=None,source=None):
  return create_case(c,who,{'kind':kind,'org_id':org,'contract_id':None,'source':source or {'kind':'manual','id':None,'version':None,'reference':'Учебное локальное основание '+title},'title':title,'subject':'Вымышленный учебный вопрос','parties':'Только учебные стороны','claim_amount':amount,'fund':fund,'basis':sf('basis.txt'),'reason':why})
 def change(who,x,event,**kw):return case_action(c,who,x['id'],{'version':x['version'],'action':event,'reason':why}|kw)
 a=create(counsel,owners['А'],'Учебная судебная позиция А');a=change(lead,a,'open')
 a=change(counsel,a,'upload',file=sf('director-authority.txt','director_authority'))
 a=change(counsel,a,'upload',file=sf('power-of-attorney.txt','power_of_attorney'))
 a=change(counsel,a,'analysis',analysis='Учебный анализ представленной копии; отправка не выполняется',normative_basis='Учебно зафиксированная редакция основания; не юридическое заключение',evidence_ids=[a['files'][0]['id']])
 da=next(x for x in a['files'] if x['kind']=='director_authority');pa=next(x for x in a['files'] if x['kind']=='power_of_attorney')
 for k in ('court_position','lawsuit','appeal'):
  seed_mandate(c,director['login'],'director',a['id'],k,da['id'],end=end,basis='Вымышленное точное основание процедуры')
  seed_mandate(c,rep['login'],'legal_representative',a['id'],k,pa['id'],end=end,basis='Учебная доверенность только на указанное локальное действие')
 draft=create_action(c,counsel,a['id'],{'version':a['version'],'kind':'court_position','title':'Учебный проект правовой позиции А','body':'Вымышленный проект без подачи и отправки','basis':'Учебное основание и редакция','evidence_ids':[a['files'][0]['id']],'amount':None,'fund':None,'reason':why})
 action_step(c,lead,draft['id'],{'version':draft['version'],'action':'review','reason':why})
 b=create(other,owners['Б'],'Учебное юридическое дело Б');change(other_lead,b,'open')
 cf=create(counsel,owners['А'],'Учебная угроза КФ ВВ А','cf_threat','50.00','VV');cf=change(lead,cf,'open')
 cf=change(counsel,cf,'upload',file=sf('council-protocol.txt','council_protocol'))
 cf=change(counsel,cf,'upload',file=sf('court-basis.txt','court_document','Учебная копия окончательного основания КФ ВВ: 50,00 RUB; вымышленное событие.'))
 if p12():cf=change(counsel,cf,'upload',file=sf('financial-basis.txt','financial_document','Учебная документированная сверка объёма требования КФ ВВ: 50,00 RUB. Не банковская операция; вымышленное основание для рассмотрения.'))
 cf=change(counsel,cf,'analysis',analysis='Учебная проверка обстоятельств требования',normative_basis='Вымышленное документированное основание',evidence_ids=[cf['files'][0]['id']])
 cf=change(counsel,cf,'event',event_kind='court_decision_final',observed_at=today(),reference='Учебная полученная копия с отметкой основания',evidence_id=next(x['id'] for x in cf['files'] if x['kind']=='court_document'),amount='50.00')
 cf=change(lead,cf,'verify_event',event_id=cf['events'][0]['id'])
 if p12():
  payout=create_action(c,counsel,cf['id'],{'version':cf['version'],'kind':'cf_payout','title':'Учебный проект решения Совета по КФ ВВ А','body':'Вымышленное рассмотрение документированного требования; не платёж','basis':'Учебно проверенная копия окончательного основания и финансового документа','evidence_ids':[x['id'] for x in cf['files'] if x['kind'] in {'court_document','financial_document','source_copy'}],'amount':'50.00','fund':'VV','reason':why})
  payout=action_step(c,lead,payout['id'],{'version':payout['version'],'action':'review','reason':why})
  payout_snapshot(c,payout['id'])

 # If a verified Part11 baseline is present, bridge a real local loan handoff.
 # The recorded-only amount must not be promoted to confirmed legal recovery.
 if table(c,'f11_loans') and table(c,'f11_loan_reviews') and 'Главный бухгалтер' in prior and 'Бухгалтер-оператор А' in prior:
  import finance11_ledger as l,finance11_loans as loans
  loan=c.execute("SELECT x.* FROM f11_loans x JOIN f11_loan_reviews v ON v.entity='loan' AND v.item_id=x.id AND v.state='confirmed' ORDER BY x.id LIMIT 1").fetchone()
  if loan:
   chief={k:prior['Главный бухгалтер'][k] for k in ('login','role')};operator={k:prior['Бухгалтер-оператор А'][k] for k in ('login','role')}
   account_id=loan['account_id']
   if not l.authorize(c,operator,account_id,'propose'):
    for cr in prior.values():
     u={k:cr[k] for k in ('login','role')}
     if l.authorize(c,u,account_id,'propose'):operator=u;break
   ev=l.create_evidence(c,operator,account_id,{'source_kind':'decision','source_ref':'P10-HISTORICAL-LOCAL-AUTH','source_version':1,'observed_at':today(),'content_b64':base64.b64encode('Учебное основание локального юридического пакета'.encode()).decode()})
   h=loans.create_handoff(c,operator,loan['id'],{'evidence_id':ev['id'],'reason':why});h=loans.review(c,chief,'handoff',h['id'],{'version':h['version'],'action':'confirm','reason':why})
   ev2=l.create_evidence(c,chief,account_id,{'source_kind':'reconciliation','source_ref':'P10-HISTORICAL-PACKET','source_version':1,'observed_at':today(),'content_b64':base64.b64encode('Учебная сверка исходных наблюдений, покрытие неизвестно'.encode()).decode()})
   packet=create_finance_packet(c,chief,{'source_kind':'loan_handoff','source_id':h['id'],'source_version':h['version'],'org_id':loan['org_id'],'as_of':h['snapshot']['summary']['as_of'],'evidence_id':ev2['id'],'reason':why})
   for u in (counsel,lead):seed_scope(c,u['login'],u['role'],'organization',loan['org_id'],end=end,person_key='legal10-'+u['login'],basis='Отдельная учебная область исторического юридического вопроса')
   recorded=packet['snapshot']['recorded_remaining_cents']
   create(counsel,loan['org_id'],'Учебный исторический финансовый вопрос','debt',None if recorded is None else money(recorded),'ODO',{'kind':'finance_packet','id':packet['id'],'version':packet['version'],'reference':'Учебный локальный финансовый пакет'})
 return out
