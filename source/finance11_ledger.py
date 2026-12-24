"""Part 11 local, synthetic evidence ledger. Never moves money.

Confirmed ledger events, evidence and account identities are append-only.
Proposals are independent, scoped, optimistic approvals. All money is integer
kopecks; the API accepts only exact decimal strings. No role grants fallback.
"""
import base64,contextlib,datetime as dt,hashlib,json,re,sqlite3,unicodedata
import app
from organization import Reject,fail,now,j

BASE='/api/finance11'
FUNDS=('VV','ODO','OPERATING')
FINANCE={'finance_operator','finance_chief','finance_deputy'}
READ_ROLES=FINANCE|{'president','uit'}
MAX_CENTS=99999999999999
MAX_FILE=2*1024*1024
SOURCE_KINDS={'statement','accounting_copy','manual_document','decision','reconciliation','loan_document'}

def init():
    with app.connect() as c:init_schema(c)

def init_schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS f11_accounts(
      id INTEGER PRIMARY KEY,fund TEXT NOT NULL CHECK(fund IN ('VV','ODO','OPERATING')),
      alias TEXT NOT NULL UNIQUE,currency TEXT NOT NULL CHECK(currency='RUB'),
      created_at TEXT NOT NULL,basis TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_people(login TEXT PRIMARY KEY REFERENCES accounts(login),person_key TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_scopes(
      id INTEGER PRIMARY KEY, login TEXT NOT NULL REFERENCES f11_people(login),role TEXT NOT NULL,
      scope_kind TEXT NOT NULL CHECK(scope_kind IN ('fund','account')),scope_id TEXT NOT NULL,
      start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,issuer TEXT NOT NULL,
      revoked_at TEXT, UNIQUE(login,role,scope_kind,scope_id,start,end));
    CREATE INDEX IF NOT EXISTS f11_scope_lookup ON f11_scopes(login,role,start,end,revoked_at);
    CREATE TABLE IF NOT EXISTS f11_evidence(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      source_kind TEXT NOT NULL,source_ref TEXT NOT NULL,source_version INTEGER NOT NULL,
      observed_at TEXT NOT NULL,document_ref TEXT,sha256 TEXT NOT NULL,size INTEGER NOT NULL,
      content BLOB NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL,
      UNIQUE(account_id,source_kind,source_ref,source_version));
    CREATE INDEX IF NOT EXISTS f11_ev_account ON f11_evidence(account_id,id);
    CREATE TABLE IF NOT EXISTS f11_proposals(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      to_account_id INTEGER REFERENCES f11_accounts(id),
      kind TEXT NOT NULL CHECK(kind IN ('opening','movement','reversal','transfer')),
      payload TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,actor_person TEXT NOT NULL,
      actor_role TEXT NOT NULL,created_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,
      state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','confirmed','duplicate','returned','rejected')),
      reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,event_ids TEXT NOT NULL DEFAULT '[]');
    CREATE INDEX IF NOT EXISTS f11_prop_account ON f11_proposals(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_prop_state ON f11_proposals(account_id,state,id);
    CREATE TABLE IF NOT EXISTS f11_events(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
      kind TEXT NOT NULL CHECK(kind IN ('opening','movement','reversal')),
      direction TEXT NOT NULL CHECK(direction IN ('credit','debit')),
      amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>=0 AND amount_cents<=99999999999999),
      booking_date TEXT NOT NULL,bank_source TEXT,external_id TEXT,payer_ref TEXT,purpose TEXT,
      fingerprint TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
      reverses_id INTEGER UNIQUE REFERENCES f11_events(id),replaces_id INTEGER UNIQUE REFERENCES f11_events(id),transfer_id INTEGER,
      proposal_id INTEGER NOT NULL REFERENCES f11_proposals(id), actor TEXT NOT NULL,reviewer TEXT NOT NULL,
      approved_at TEXT NOT NULL,CHECK(amount_cents>0 OR kind IN ('opening','reversal')),
      CHECK((kind='reversal')=(reverses_id IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS f11_event_external ON f11_events(account_id,bank_source,external_id) WHERE external_id IS NOT NULL AND kind='movement' AND replaces_id IS NULL;
    CREATE INDEX IF NOT EXISTS f11_event_external_history ON f11_events(account_id,bank_source,external_id,id) WHERE external_id IS NOT NULL AND kind='movement';
    CREATE INDEX IF NOT EXISTS f11_event_fingerprint ON f11_events(account_id,fingerprint);
    CREATE INDEX IF NOT EXISTS f11_event_dates ON f11_events(account_id,booking_date,id);
    CREATE INDEX IF NOT EXISTS f11_event_account ON f11_events(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_event_proposal ON f11_events(proposal_id);
    CREATE INDEX IF NOT EXISTS f11_event_pair ON f11_events(transfer_id);
    CREATE TABLE IF NOT EXISTS f11_history(
      id INTEGER PRIMARY KEY,proposal_id INTEGER NOT NULL REFERENCES f11_proposals(id),
      version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
      reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(proposal_id,version));
    """)
    # Database-level defense as well as absence of mutation routes.
    for table in ('f11_accounts','f11_people','f11_evidence','f11_events','f11_history'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance fact'); END")
    c.execute("""CREATE TRIGGER IF NOT EXISTS f11_proposals_final BEFORE UPDATE ON f11_proposals
      WHEN OLD.state<>'pending' OR NEW.account_id<>OLD.account_id OR NEW.kind<>OLD.kind
        OR NEW.payload<>OLD.payload OR NEW.actor<>OLD.actor OR NEW.actor_person<>OLD.actor_person
        OR NEW.reason<>OLD.reason OR NEW.version<>OLD.version+1
      BEGIN SELECT RAISE(ABORT,'Immutable proposal version'); END""")
    c.execute("CREATE TRIGGER IF NOT EXISTS f11_proposals_no_delete BEFORE DELETE ON f11_proposals BEGIN SELECT RAISE(ABORT,'Immutable proposal'); END")

def exact(d,required,optional=()):
    if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')

def ident(v):
    if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Некорректный ID')
    return v

def txt(v,label,limit=500,optional=False):
    if optional and v in (None,''):return None
    if not isinstance(v,str) or not v.strip() or len(v.strip())>limit or any(ord(x)<32 and x not in '\n\t' for x in v):raise ValueError('Укажите '+label)
    return unicodedata.normalize('NFC',v.strip())

def day(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата в формате YYYY-MM-DD')
    return dt.date.fromisoformat(v).isoformat()

def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()
def observed_day(v):
    d=day(v)
    if d>today():raise ValueError('Дата факта не может быть будущей')
    return d

def period(v):
    if not isinstance(v,str):raise ValueError('Дата назначения')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):v+='T00:00:00+00:00'
    t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.tzinfo is None:raise ValueError('Дата назначения требует часового пояса')
    return t.astimezone(dt.timezone.utc).isoformat(timespec='microseconds')

def cents(amount,allow_zero=False):
    if not isinstance(amount,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?',amount):raise ValueError('Сумма RUB: точная десятичная строка, не более двух знаков')
    a,_,b=amount.partition('.');v=int(a)*100+int(b.ljust(2,'0') or '0')
    if v>MAX_CENTS or not allow_zero and v==0:raise ValueError('Недопустимая сумма')
    return v

def money(v):
    if type(v) is not int:raise ValueError('Копейки должны быть целыми')
    sign='-' if v<0 else '';v=abs(v);return f'{sign}{v//100}.{v%100:02d}'

def account(c,u):
    if not isinstance(u,dict) or u.get('role') not in READ_ROLES or not isinstance(u.get('login'),str):return None
    r=c.execute('SELECT login,role,active FROM accounts WHERE login=?',(u['login'],)).fetchone()
    return r if r and r['active'] and r['role']==u['role'] else None

def person(c,u):
    if not account(c,u):fail(403,'Учётная запись недоступна')
    r=c.execute('SELECT person_key FROM f11_people WHERE login=?',(u['login'],)).fetchone()
    if not r:fail(403,'Нет подтверждённого учебного назначения личности')
    return r['person_key']

def seed_account(c,fund,alias,currency='RUB',basis='Учебный счёт; не банковские реквизиты'):
    """Trusted fixture/provisioning only, not a public route."""
    if fund not in FUNDS or currency!='RUB':raise ValueError('Фонд или валюта')
    alias=txt(alias,'учебный псевдоним',100);basis=txt(basis,'основание',1000)
    return c.execute('INSERT INTO f11_accounts(fund,alias,currency,created_at,basis) VALUES(?,?,?,?,?)',(fund,alias,currency,now(),basis)).lastrowid

def seed_scope(c,login,role,scope_kind,scope_id,start=None,end=None,person_key=None,reason='Учебное назначение',issuer='fixture'):
    """Trusted, explicit competence provisioning; no permission inferred from viewing."""
    if role not in FINANCE|{'president'} or not account(c,{'login':login,'role':role}):fail(403,'Недопустимое назначение')
    if scope_kind=='fund':
        if scope_id not in FUNDS:raise ValueError('Фонд')
        fund=scope_id
    elif scope_kind=='account':
        r=c.execute('SELECT fund FROM f11_accounts WHERE id=?',(ident(scope_id),)).fetchone()
        if not r:fail(404,'Счёт недоступен')
        fund=r['fund']
    else:raise ValueError('Тип области')
    if role=='finance_deputy' and fund!='OPERATING':fail(403,'Взносы не дают доступа к КФ')
    pk=txt(person_key,'идентификатор учебной личности',100);r=c.execute('SELECT person_key FROM f11_people WHERE login=?',(login,)).fetchone()
    if r and r['person_key']!=pk:fail(409,'Личность уже зафиксирована')
    start=period(start or now());end=period(end or (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=365)).isoformat())
    if end<=start:raise ValueError('Период назначения')
    c.execute('INSERT OR IGNORE INTO f11_people VALUES(?,?)',(login,pk))
    return c.execute('INSERT INTO f11_scopes(login,role,scope_kind,scope_id,start,end,reason,issuer) VALUES(?,?,?,?,?,?,?,?)',(login,role,scope_kind,str(scope_id),start,end,txt(reason,'основание'),txt(issuer,'назначающий'))).lastrowid

def scope_accounts(c,u,operation='read'):
    if not account(c,u):return []
    role=u['role']
    if role in {'president','uit'}:
        if operation=='read' or operation=='business' and role=='president':
            return [r[0] for r in c.execute('SELECT id FROM f11_accounts ORDER BY id')]
        if role!='president' or operation!='approve_act':return []
    # The chair competency is explicitly assigned, not implied by President's view.
    valid={'read','business'}
    if role=='president':valid|={'approve_act'}
    if role=='finance_operator':valid|={'propose','evidence','reconcile','allocate','obligations'}
    if role=='finance_chief':valid|={'review','evidence','review_reconciliation','review_allocation','review_obligations'}
    if role=='finance_deputy':valid|={'evidence','obligations','allocate'}
    if operation not in valid:return []
    t=now()
    return [r[0] for r in c.execute("""SELECT a.id FROM f11_accounts a WHERE EXISTS(
      SELECT 1 FROM f11_scopes s WHERE s.login=? AND s.role=? AND s.start<=? AND s.end>?
      AND s.revoked_at IS NULL AND (s.scope_kind='account' AND s.scope_id=CAST(a.id AS TEXT)
      OR s.scope_kind='fund' AND s.scope_id=a.fund)) AND (?<>'finance_deputy' OR a.fund='OPERATING') ORDER BY a.id""",(u['login'],role,t,t,role))]

def authorize(c,u,account_id,operation='read'):
    return type(account_id) is int and account_id in scope_accounts(c,u,operation)

def require_account(c,u,account_id,operation='read'):
    ident(account_id)
    if not authorize(c,u,account_id,'read'):fail(404,'Счёт недоступен')
    if operation!='read' and not authorize(c,u,account_id,operation):fail(403,'Действие недоступно в назначенной роли')
    return dict(c.execute('SELECT * FROM f11_accounts WHERE id=?',(account_id,)).fetchone())

@contextlib.contextmanager
def atomic(c,name='f11_write'):
    c.execute('SAVEPOINT '+name)
    try:yield
    except BaseException:
        c.execute('ROLLBACK TO '+name);c.execute('RELEASE '+name);raise
    else:c.execute('RELEASE '+name)

def evidence_row(c,id,account_id=None):
    r=c.execute('SELECT id,account_id,source_kind,source_ref,source_version,observed_at,document_ref,sha256,size,actor,created_at FROM f11_evidence WHERE id=?',(ident(id),)).fetchone()
    if not r or account_id is not None and r['account_id']!=account_id:fail(404,'Доказательство недоступно')
    return dict(r)

def create_evidence(c,u,account_id,payload):
    require_account(c,u,account_id,'evidence')
    exact(payload,{'source_kind','source_ref','source_version','observed_at','content_b64'},{'document_ref'})
    k=payload['source_kind']
    if not isinstance(k,str) or k not in SOURCE_KINDS:raise ValueError('Вид источника')
    ref=txt(payload['source_ref'],'ссылка на локальный источник');ver=ident(payload['source_version'])
    d=observed_day(payload['observed_at']);doc=txt(payload.get('document_ref'),'документ',500,True)
    content=payload['content_b64']
    if not isinstance(content,str) or len(content)>(MAX_FILE+2)//3*4:raise ValueError('Размер доказательства')
    try:raw=base64.b64decode(content,validate=True)
    except (ValueError,TypeError):raise ValueError('Формат доказательства') from None
    if not 0<len(raw)<=MAX_FILE:raise ValueError('Размер доказательства')
    sha=hashlib.sha256(raw).hexdigest()
    with atomic(c,'f11_evidence_write'):
        old=c.execute('SELECT id,sha256,observed_at,document_ref FROM f11_evidence WHERE account_id=? AND source_kind=? AND source_ref=? AND source_version=?',(account_id,k,ref,ver)).fetchall()
        if old:
            if len(old)==1 and old[0]['sha256']==sha and old[0]['observed_at']==d and old[0]['document_ref']==doc:return evidence_row(c,old[0]['id'])
            fail(409,'Версия источника уже существует с иными данными')
        id=c.execute('INSERT INTO f11_evidence(account_id,source_kind,source_ref,source_version,observed_at,document_ref,sha256,size,content,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(account_id,k,ref,ver,d,doc,sha,len(raw),raw,u['login'],now())).lastrowid
    return evidence_row(c,id)

def verify_evidence(c,account_id,id,booking_date=None):
    r=evidence_row(c,id,account_id)
    if booking_date and r['observed_at']<booking_date:fail(409,'Доказательство предшествует дате факта')
    p=c.execute('SELECT content FROM f11_evidence WHERE id=?',(id,)).fetchone()[0]
    if len(p)!=r['size'] or hashlib.sha256(p).hexdigest()!=r['sha256']:fail(409,'Нарушена целостность доказательства')
    return r

def normalized_source(value):return txt(value,'банковский источник',150).casefold()

def fp(row):
    # Evidence identity is not a transaction identity.
    keys=('account_id','booking_date','direction','amount_cents','bank_source','payer_ref','purpose')
    return hashlib.sha256(j([row.get(k) for k in keys]).encode()).hexdigest()

def movement(c,account_id,p):
    exact(p,{'booking_date','direction','amount','bank_source','purpose','evidence_id'},{'external_id','payer_ref','duplicate_reason'})
    direction=p['direction']
    if direction not in ('credit','debit'):raise ValueError('Направление движения')
    d=observed_day(p['booking_date']);proof=ident(p['evidence_id'])
    verify_evidence(c,account_id,proof,d)
    row={'account_id':account_id,'kind':'movement','booking_date':d,'direction':direction,'amount_cents':cents(p['amount']),
         'bank_source':normalized_source(p['bank_source']),'external_id':txt(p.get('external_id'),'внешний ключ',150,True),
         'payer_ref':txt(p.get('payer_ref'),'плательщик',200,True),'purpose':txt(p['purpose'],'назначение',1000),
         'evidence_id':proof,'duplicate_reason':txt(p.get('duplicate_reason'),'различающее доказательство',1000,True)}
    row['fingerprint']=fp(row)
    return row

def dup_row(c,row):
    if row.get('external_id') is not None:
        r=c.execute("SELECT id,fingerprint,transfer_id FROM f11_events WHERE account_id=? AND bank_source=? AND external_id=? AND kind='movement' ORDER BY id DESC LIMIT 1",(row['account_id'],row['bank_source'],row['external_id'])).fetchone()
        if r:return {'state':'exact' if r['fingerprint']==row['fingerprint'] else 'conflict','event_id':r['id'],'transfer_id':r['transfer_id']}
    r=c.execute("SELECT id FROM f11_events WHERE account_id=? AND fingerprint=? AND kind='movement' LIMIT 1",(row['account_id'],row['fingerprint'])).fetchone()
    return {'state':'candidate' if r else 'new','event_id':r['id'] if r else None}

def duplicate_status(c,u,account_id,payload):
    require_account(c,u,account_id,'business')
    return dup_row(c,movement(c,account_id,payload))

def check_duplicate(c,row,allow_exact=True):
    d=dup_row(c,row)
    if d['state']=='conflict':fail(409,'Внешний ключ совпадает, факты различны: требуется сверка')
    if d['state']=='exact' and not allow_exact:fail(409,'Повтор или неполная пара движения')
    if d['state']=='candidate':
        uncertain=not row.get('external_id') or not c.execute("SELECT 1 FROM f11_events WHERE account_id=? AND fingerprint=? AND external_id IS NOT NULL",(row['account_id'],row['fingerprint'])).fetchone()
        if uncertain:
            same_proof=c.execute("SELECT 1 FROM f11_events WHERE account_id=? AND fingerprint=? AND evidence_id=? AND kind='movement'",(row['account_id'],row['fingerprint'],row['evidence_id'])).fetchone()
            if not row.get('duplicate_reason') or same_proof:fail(409,'Возможный дубль без устойчивого ключа: требуется отдельное доказательство и обоснование')
    return d

def active_opening(c,account_id):
    return c.execute("""SELECT o.* FROM f11_events o WHERE o.account_id=? AND o.kind='opening'
        AND NOT EXISTS(SELECT 1 FROM f11_events x WHERE x.reverses_id=o.id)""",(account_id,)).fetchone()

def date_after_opening(c,row):
    op=active_opening(c,row['account_id'])
    if op and row['booking_date']<op['booking_date']:fail(409,'Дата движения предшествует подтверждённому начальному остатку')

def opening_row(c,account_id,p):
    exact(p,{'booking_date','amount','evidence_id'})
    d=observed_day(p['booking_date']);proof=ident(p['evidence_id']);verify_evidence(c,account_id,proof,d)
    if active_opening(c,account_id):fail(409,'Начальный остаток уже подтверждён')
    if c.execute("SELECT 1 FROM f11_events WHERE account_id=? AND kind='movement' AND booking_date<? LIMIT 1",(account_id,d)).fetchone():fail(409,'Есть более ранние движения')
    row={'account_id':account_id,'kind':'opening','booking_date':d,'direction':'credit','amount_cents':cents(p['amount'],True),'evidence_id':proof}
    return row|{'fingerprint':fp(row)}

def event_raw(c,event_id):
    r=c.execute('SELECT * FROM f11_events WHERE id=?',(ident(event_id),)).fetchone()
    if not r:fail(404,'Факт недоступен')
    return dict(r)

def confirmed_event(c,u,event_id):
    r=event_raw(c,event_id)
    if not authorize(c,u,r['account_id'],'business'):fail(404,'Факт недоступен')
    # Do not expose a cross-scope counterpart account.
    if r['transfer_id'] and not c.execute("SELECT 1 FROM f11_proposals WHERE id=?",(r['transfer_id'],)).fetchone():fail(409,'Нарушена связь движения')
    rev=c.execute('SELECT id FROM f11_events WHERE reverses_id=?',(r['id'],)).fetchone()
    return r|{'version':1,'fund':c.execute('SELECT fund FROM f11_accounts WHERE id=?',(r['account_id'],)).fetchone()[0],
              'active':rev is None,'reversed_by':rev['id'] if rev else None}

def allocation_receipt(c,u,event_id):
    r=confirmed_event(c,u,event_id)
    if r['kind']!='movement' or r['direction']!='credit' or not r['active'] or r['transfer_id'] is not None:
        fail(409,'Распределять можно только действующее подтверждённое поступление')
    verify_evidence(c,r['account_id'],r['evidence_id'],r['booking_date'])
    return r

def allocation_guard(c,event_id):
    # T3 is separately initialized. Once installed, remove active allocations first.
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f11_allocations'").fetchone():
        import finance11_obligations
        if finance11_obligations.has_active_allocation(c,event_id):fail(409,'Сначала независимо отмените активное распределение поступления')
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f11_loans'").fetchone():
        import finance11_loans
        if finance11_loans.has_loan_event_reference(c,event_id):fail(409,'Сначала независимо исправьте наблюдение исторического договора')

def reversal_row(c,account_id,p,allow_pair=False):
    exact(p,{'event_id','booking_date','evidence_id'})
    original=event_raw(c,p['event_id'])
    if original['account_id']!=account_id:fail(404,'Факт недоступен')
    if original['kind']=='reversal' or original['transfer_id'] is not None and not allow_pair:fail(409,'Нужна отдельная парная корректировка')
    allocation_guard(c,original['id'])
    if c.execute('SELECT 1 FROM f11_events WHERE reverses_id=?',(original['id'],)).fetchone():fail(409,'Факт уже скорректирован')
    d=observed_day(p['booking_date']);proof=ident(p['evidence_id']);verify_evidence(c,account_id,proof,d)
    if d<original['booking_date'] or original['kind']=='opening' and d!=original['booking_date']:fail(409,'Недопустимая дата корректировки')
    if proof==original['evidence_id']:fail(409,'Для корректировки требуется отдельное доказательство')
    row={'account_id':account_id,'kind':'reversal','booking_date':d,'direction':'debit' if original['direction']=='credit' else 'credit',
         'amount_cents':original['amount_cents'],'evidence_id':proof,'reverses_id':original['id']}
    return row|{'fingerprint':fp(row)}

def transfer_rows(c,u,account_id,p,operation):
    exact(p,{'to_account_id','booking_date','amount','bank_source','external_id','to_bank_source','to_external_id','evidence_id','to_evidence_id'})
    target=ident(p['to_account_id'])
    a=c.execute('SELECT fund FROM f11_accounts WHERE id=?',(account_id,)).fetchone()
    # Do NOT disclose an out-of-scope target's fund. A generic conflict covers all invalid pairs.
    if target==account_id or not authorize(c,u,target,operation):fail(409,'Пара счетов недоступна или несовместима')
    b=c.execute('SELECT fund FROM f11_accounts WHERE id=?',(target,)).fetchone()
    if not a or not b or a['fund']!=b['fund']:fail(409,'Межфондовые движения запрещены')
    common={'booking_date':p['booking_date'],'amount':p['amount'],'purpose':'Учебное отражение внутреннего движения'}
    x=movement(c,account_id,common|{'direction':'debit','bank_source':p['bank_source'],'external_id':p['external_id'],'evidence_id':p['evidence_id']})
    y=movement(c,target,common|{'direction':'credit','bank_source':p['to_bank_source'],'external_id':p['to_external_id'],'evidence_id':p['to_evidence_id']})
    if not x['external_id'] or not y['external_id']:raise ValueError('Для пары нужны два устойчивых ключа')
    return [x,y]

def rows_for(c,u,account_id,kind,payload,operation):
    if kind=='movement':return [movement(c,account_id,payload)]
    if kind=='opening':return [opening_row(c,account_id,payload)]
    if kind=='reversal':
        exact(payload,{'event_id','booking_date','evidence_id'},{'to_evidence_id','replacement'})
        initial=event_raw(c,payload['event_id'])
        if initial['account_id']!=account_id:fail(404,'Факт недоступен')
        common={'booking_date':payload['booking_date']}
        if initial['transfer_id'] is None:
            if 'to_evidence_id' in payload:raise ValueError('Одиночная корректировка')
            reverse=reversal_row(c,account_id,common|{'event_id':initial['id'],'evidence_id':payload['evidence_id']})
            if 'replacement' not in payload:return [reverse]
            if initial['kind']!='movement':fail(409,'Начальный остаток исправляется отдельным подтверждённым основанием')
            replacement=movement(c,account_id,payload['replacement'])
            # Same source identity is maintained, even if the corrected amount or
            # purpose differs. A changed external identity is a separate reconciliation.
            if (replacement['bank_source'],replacement['external_id'])!=(initial['bank_source'],initial['external_id']):fail(409,'Изменение устойчивого ключа требует отдельной сверки')
            if replacement['booking_date']<reverse['booking_date'] or replacement['evidence_id']==initial['evidence_id']:fail(409,'Новая запись требует отдельного доказательства и допустимой даты')
            replacement['replaces_id']=initial['id']
            return [reverse,replacement]
        if initial['kind']!='movement' or 'to_evidence_id' not in payload or 'replacement' in payload:fail(409,'Нужна отдельная парная корректировка')
        peers=c.execute("SELECT id,account_id FROM f11_events WHERE transfer_id=? AND kind='movement' AND id<>?",(initial['transfer_id'],initial['id'])).fetchall()
        if len(peers)!=1 or not authorize(c,u,peers[0]['account_id'],operation):fail(409,'Парная корректировка недоступна')
        other=peers[0]
        return [reversal_row(c,account_id,common|{'event_id':initial['id'],'evidence_id':payload['evidence_id']},True),
                reversal_row(c,other['account_id'],common|{'event_id':other['id'],'evidence_id':payload['to_evidence_id']},True)]

    if kind=='transfer':return transfer_rows(c,u,account_id,payload,operation)
    raise ValueError('Недопустимый вид наблюдаемого факта')

def check_rows(c,rows,kind):
    duplicates=[]
    for row in rows:
        if row['kind']=='movement':
            date_after_opening(c,row)
            if row.get('replaces_id') is None:duplicates.append(check_duplicate(c,row))
    if kind=='transfer':
        exacts=[x for x in duplicates if x['state']=='exact']
        if exacts and (len(exacts)!=2 or not exacts[0]['transfer_id'] or exacts[0]['transfer_id']!=exacts[1]['transfer_id']):fail(409,'Повтор или неполная пара движения')
    elif kind=='movement' and duplicates[0]['state']=='exact' and duplicates[0]['transfer_id']:fail(409,'Движение уже относится к подтверждённой паре')
    return duplicates

def proposal_row(c,id):
    r=c.execute('SELECT * FROM f11_proposals WHERE id=?',(ident(id),)).fetchone()
    if not r:fail(404,'Предложение недоступно')
    a=dict(r);a['payload']=json.loads(a['payload']);a['event_ids']=json.loads(a['event_ids']);return a

def proposal_visible(c,u,p,operation='business'):
    return authorize(c,u,p['account_id'],operation) and (p['to_account_id'] is None or authorize(c,u,p['to_account_id'],operation))

def propose(c,u,account_id,kind,payload,reason):
    require_account(c,u,account_id,'propose')
    reason=txt(reason,'основание',2000);pk=person(c,u)
    with atomic(c,'f11_propose'):
        rows=rows_for(c,u,account_id,kind,payload,'propose');check_rows(c,rows,kind)
        target=rows[1]['account_id'] if len(rows)>1 and rows[1]['account_id']!=account_id else None
        id=c.execute('INSERT INTO f11_proposals(account_id,to_account_id,kind,payload,reason,actor,actor_person,actor_role,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(account_id,target,kind,j(payload),reason,u['login'],pk,u['role'],now())).lastrowid
        c.execute('INSERT INTO f11_history(proposal_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(id,1,'propose',u['login'],u['role'],reason,now()))
    return proposal_row(c,id)

def insert_event(c,p,row,reviewer):
    names=('account_id','kind','direction','amount_cents','booking_date','bank_source','external_id','payer_ref','purpose','fingerprint','evidence_id','reverses_id','replaces_id','transfer_id')
    values=[row.get(k) for k in names]
    return c.execute('INSERT INTO f11_events('+','.join(names)+',proposal_id,actor,reviewer,approved_at) VALUES('+','.join('?' for _ in range(len(names)+4))+')',(*values,p['id'],p['actor'],reviewer,now())).lastrowid

def review(c,u,proposal_id,version,action,reason):
    if action not in ('confirm','return','reject'):raise ValueError('Действие проверки')
    ident(version);reason=txt(reason,'основание проверки',2000)
    with atomic(c,'f11_review'):
        p=proposal_row(c,proposal_id)
        if not proposal_visible(c,u,p,'read'):fail(404,'Предложение недоступно')
        if not proposal_visible(c,u,p,'review'):fail(403,'Нет права независимого утверждения')
        pk=person(c,u)
        if pk==p['actor_person'] or u['login']==p['actor']:fail(403,'Нужна независимая личность')
        if p['version']!=version or p['state']!='pending':fail(409,'Версия предложения изменилась')
        event_ids=[];state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
        if action=='confirm':
            actor={'login':p['actor'],'role':p['actor_role']}
            if not proposal_visible(c,actor,p,'propose'):fail(409,'Назначение автора больше не действует')
            rows=rows_for(c,u,p['account_id'],p['kind'],p['payload'],'review')
            duplicates=check_rows(c,rows,p['kind'])
            if duplicates and all(x['state']=='exact' for x in duplicates):
                state='duplicate';event_ids=[x['event_id'] for x in duplicates]
            else:
                for row in rows:
                    if p['to_account_id'] is not None:row['transfer_id']=p['id']
                    event_ids.append(insert_event(c,p,row,u['login']))
        if c.execute("UPDATE f11_proposals SET version=version+1,state=?,reviewer=?,reviewer_person=?,review_reason=?,reviewed_at=?,event_ids=? WHERE id=? AND version=? AND state='pending'",(state,u['login'],pk,reason,now(),j(event_ids),p['id'],version)).rowcount!=1:fail(409,'Версия предложения изменилась')
        c.execute('INSERT INTO f11_history(proposal_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(p['id'],version+1,action,u['login'],u['role'],reason,now()))
    return proposal_row(c,proposal_id)

def account_balance(c,u,account_id,as_of=None):
    require_account(c,u,account_id,'business')
    d=day(as_of) if as_of else today();op=active_opening(c,account_id)
    opening=op if op and op['booking_date']<=d else None
    total=0;count=0
    for r in c.execute("""SELECT e.kind,e.amount_cents,e.direction,prev.kind AS prev_kind FROM f11_events e LEFT JOIN f11_events prev ON prev.id=e.reverses_id
          WHERE e.account_id=? AND e.booking_date<=? ORDER BY e.id""",(account_id,d)):
        if r['kind']=='opening' or r['prev_kind']=='opening':continue
        total+=r['amount_cents'] if r['direction']=='credit' else -r['amount_cents'];count+=1
    return {'account_id':account_id,'as_of':d,'coverage':'partial' if opening or count else 'unknown',
            'opening_cents':opening['amount_cents'] if opening else None,'movement_net_cents':total if count else None,
            'ledger_balance_cents':opening['amount_cents']+total if opening else None,'balance_cents':None,
            'confirmed_movement_count':count}

def events_for(c,u,account_id,start=None,end=None):
    """Scoped, stable batch of immutable facts; query once, no N+1."""
    require_account(c,u,account_id,'business')
    conditions=['account_id=?'];params=[account_id]
    if start:conditions.append('booking_date>=?');params.append(day(start))
    if end:conditions.append('booking_date<=?');params.append(day(end))
    if start and end and start>end:raise ValueError('Некорректный период')
    return [dict(r) for r in c.execute('SELECT * FROM f11_events WHERE '+' AND '.join(conditions)+' ORDER BY booking_date,id',params)]

def effective_events_for(c,u,account_id,start=None,end=None):
    """Active observed bank facts, not accounting compensation events."""
    require_account(c,u,account_id,'business')
    conditions=["e.account_id=?","e.kind IN ('opening','movement')","NOT EXISTS(SELECT 1 FROM f11_events x WHERE x.reverses_id=e.id)"];params=[account_id]
    if start:conditions.append('e.booking_date>=?');params.append(day(start))
    if end:conditions.append('e.booking_date<=?');params.append(day(end))
    if start and end and start>end:raise ValueError('Некорректный период')
    return [dict(r) for r in c.execute('SELECT e.* FROM f11_events e WHERE '+' AND '.join(conditions)+' ORDER BY e.booking_date,e.id',params)]

def qvalue(q,key,default=None):
    v=q.get(key,default)
    if isinstance(v,list):
        if len(v)!=1:raise ValueError('Некорректный фильтр')
        v=v[0]
    return v

def qnumber(q,key,default,low,high):
    v=qvalue(q,key,default)
    if type(v) is int:n=v
    elif isinstance(v,str) and len(v)<=19 and v.isascii() and v.isdigit():n=int(v)
    else:raise ValueError('Некорректный фильтр')
    if not low<=n<=high:raise ValueError('Некорректный фильтр')
    return n

def projection(row,type_,technical):
    r=dict(row)
    if technical:
        fields={'accounts':{'id','fund','currency','created_at'},'entries':{'id','account_id','kind','booking_date','approved_at'},
                'proposals':{'id','account_id','kind','state','version','created_at','reviewed_at'},
                'evidence':{'id','account_id','size','created_at'}}[type_]
        return {k:v for k,v in r.items() if k in fields}
    if type_=='entries' and 'reversed_by' in r:r['active']=r['reversed_by'] is None
    if type_=='proposals':
        r['payload']=json.loads(r['payload']) if isinstance(r['payload'],str) else r['payload']
        r['event_ids']=json.loads(r['event_ids']) if isinstance(r['event_ids'],str) else r['event_ids']
        # person_key is an authority-internal stable identity, not display data.
        r.pop('actor_person',None);r.pop('reviewer_person',None)
    return r

TABLES={'accounts':'f11_accounts','entries':'f11_events','proposals':'f11_proposals','evidence':'f11_evidence'}
EVIDENCE_META='id,account_id,source_kind,source_ref,source_version,observed_at,document_ref,sha256,size,actor,created_at'

def visible_sql(c,u,type_):
    ids=scope_accounts(c,u,'read')
    if not ids:return '0',[]
    # Use one JSON parameter instead of constructing a large IN list.
    field='id' if type_=='accounts' else 'account_id'
    where=f'{field} IN (SELECT value FROM json_each(?))';values=[j(ids)]
    if type_=='proposals':
        where+=' AND (to_account_id IS NULL OR to_account_id IN (SELECT value FROM json_each(?)))';values.append(j(ids))
    return where,values

def listing(c,u,type_,q):
    where,values=visible_sql(c,u,type_);technical=u['role']=='uit'
    cond=[where];params=list(values)
    f=qvalue(q,'fund')
    if f:
        if f not in FUNDS:raise ValueError('Фильтр фонда')
        cond.append('fund=?' if type_=='accounts' else 'account_id IN (SELECT id FROM f11_accounts WHERE fund=?)');params.append(f)
    account_id=qvalue(q,'account_id')
    if account_id is not None:
        i=qnumber(q,'account_id',0,1,2**63-1)
        if not authorize(c,u,i,'read'):fail(404,'Счёт недоступен')
        cond.append(('id' if type_=='accounts' else 'account_id')+'=?');params.append(i)
    state=qvalue(q,'state')
    if state is not None:
        if type_!='proposals' or state not in ('pending','confirmed','duplicate','returned','rejected'):raise ValueError('Фильтр состояния')
        cond.append('state=?');params.append(state)
    for k,op in [('start','>='),('end','<=')]:
        v=qvalue(q,k)
        if v:
            if type_!='entries':raise ValueError('Фильтр периода')
            cond.append('booking_date'+op+'?');params.append(day(v))
    search=qvalue(q,'q')
    if search:
        if technical:fail(403,'Технический поиск финансовых сведений запрещён')
        s=txt(search,'поиск',200);like='%'+s.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        fields={'entries':('purpose','payer_ref','external_id','bank_source'),'accounts':('alias',),'proposals':('reason',),'evidence':('source_ref',)}[type_]
        cond.append('('+' OR '.join(f"{field} LIKE ? ESCAPE '\\'" for field in fields)+')');params.extend([like]*len(fields))
    limit=qnumber(q,'limit',50,1,200);cursor=qnumber(q,'cursor',0,0,2**63-1)
    w=' AND '.join(cond);table=TABLES[type_];cols=EVIDENCE_META if type_=='evidence' else '*'
    total=c.execute('SELECT count(*) FROM '+table+' WHERE '+w,params).fetchone()[0]
    if type_=='entries' and not technical:
        cols+=",(SELECT id FROM f11_events x WHERE x.reverses_id=f11_events.id) AS reversed_by,1 AS version"
    result=c.execute('SELECT '+cols+' FROM '+table+' WHERE '+w+' AND id>? ORDER BY id LIMIT ?',(*params,cursor,limit+1)).fetchall()
    items=[projection(r,type_,technical) for r in result[:limit]]
    if type_=='accounts':
        operations=('propose','evidence','reconcile','review','review_reconciliation','allocate','obligations','review_obligations','review_allocation','approve_act')
        scopes={op:set(scope_accounts(c,u,op)) for op in operations}
        for item in items:item['capabilities']={op:item['id'] in ids for op,ids in scopes.items()}
    return {'items':items,'total':total,
            'next_cursor':result[limit-1]['id'] if len(result)>limit else None,'limit':limit}

def detail(c,u,type_,id,action=None):
    where,values=visible_sql(c,u,type_);tech=u['role']=='uit';cols=EVIDENCE_META if type_=='evidence' else '*'
    r=c.execute('SELECT '+cols+' FROM '+TABLES[type_]+' WHERE '+where+' AND id=?',(*values,id)).fetchone()
    if not r:fail(404,'Запись недоступна')
    if action=='content' and type_=='evidence':
        if tech:fail(404,'Запись недоступна')
        v=verify_evidence(c,r['account_id'],id);raw=c.execute('SELECT content FROM f11_evidence WHERE id=?',(id,)).fetchone()[0]
        return v|{'content_b64':base64.b64encode(raw).decode('ascii')}
    if action=='balance' and type_=='accounts':
        if tech:fail(404,'Запись недоступна')
        return account_balance(c,u,id)
    if action:fail(404,'Запись недоступна')
    a=confirmed_event(c,u,id) if type_=='entries' and not tech else projection(r,type_,tech)
    if type_=='proposals' and not tech:
        a['history']=[dict(x) for x in c.execute('SELECT version,action,actor,role,reason,stamp FROM f11_history WHERE proposal_id=? ORDER BY version',(id,))]
        a['can_review']=bool(a['state']=='pending' and proposal_visible(c,u,a,'review') and person(c,u)!=r['actor_person'])
    if type_=='accounts':
        a['capabilities']={op:authorize(c,u,id,op) for op in ('propose','evidence','reconcile','review','review_reconciliation','allocate','obligations','review_obligations','review_allocation','approve_act')}
    return a

def balances_for(c,u,as_of=None):
    ids=scope_accounts(c,u,'business')
    if not ids:return []
    d=day(as_of) if as_of else today();key=j(ids)
    out={r['id']:{'account_id':r['id'],'fund':r['fund'],'as_of':d,'opening_cents':None,'movement_net_cents':None,'confirmed_movement_count':0,
                  'ledger_balance_cents':None,'balance_cents':None,'coverage':'unknown'}
         for r in c.execute('SELECT id,fund FROM f11_accounts WHERE id IN (SELECT value FROM json_each(?))',(key,))}
    for r in c.execute("""SELECT e.account_id,e.kind,e.amount_cents,e.direction,prev.kind prev_kind,rev.id reversed_by
      FROM f11_events e LEFT JOIN f11_events prev ON prev.id=e.reverses_id LEFT JOIN f11_events rev ON rev.reverses_id=e.id
      WHERE e.account_id IN (SELECT value FROM json_each(?)) AND e.booking_date<=?""",(key,d)):
        a=out[r['account_id']]
        if r['kind']=='opening':
            if r['reversed_by'] is None:a['opening_cents']=r['amount_cents'];a['coverage']='partial'
        elif r['prev_kind']!='opening':
            a['movement_net_cents']=(a['movement_net_cents'] or 0)+(r['amount_cents'] if r['direction']=='credit' else -r['amount_cents'])
            a['confirmed_movement_count']+=1;a['coverage']='partial'
    for a in out.values():
        if a['opening_cents'] is not None:a['ledger_balance_cents']=a['opening_cents']+(a['movement_net_cents'] or 0)
    return list(out.values())

def funds_read(c,u):
    ids=scope_accounts(c,u,'read')
    if not ids:return {'items':[]}
    result=[{'fund':r['fund'],'currency':'RUB','account_count':r['n']} for r in c.execute('SELECT fund,count(*) n FROM f11_accounts WHERE id IN (SELECT value FROM json_each(?)) GROUP BY fund ORDER BY fund',(j(ids),))]
    if u['role']=='uit':return {'items':result}
    balances=balances_for(c,u)
    # Totals are explicitly restricted to scoped accounts, never the hidden fund.
    for row in result:
        known=[b for b in balances if b['fund']==row['fund'] and b['ledger_balance_cents'] is not None]
        complete=len(known)==row['account_count']
        row.update(known_account_count=len(known),ledger_balance_cents=sum(b['ledger_balance_cents'] for b in known) if complete else None,
                   coverage='partial' if any(b['coverage']=='partial' for b in balances if b['fund']==row['fund']) else 'unknown',balance_cents=None,scope='authorized_accounts')
    return {'items':result}

def ours(path):
    return bool(re.fullmatch(BASE+r'/(?:funds|accounts|entries|proposals|evidence)(?:/[1-9][0-9]{0,18}(?:/(?:action|content|balance))?)?',path))

def route(path):
    m=re.fullmatch(BASE+r'/(funds|accounts|entries|proposals|evidence)(?:/([1-9][0-9]{0,18})(?:/(action|content|balance))?)?',path)
    if not m:return None
    typ,id,action=m.groups()
    if id:ident(int(id))
    return typ,int(id) if id else None,action

def get(c,u,path,q):
    try:
        rt=route(path)
        if not rt:return None
        if not account(c,u):fail(403,'Финансовый раздел недоступен')
        typ,id,action=rt
        if typ=='funds':
            if id or action:fail(404,'Запись недоступна')
            return 200,funds_read(c,u)
        if id is not None:return 200,detail(c,u,typ,id,action)
        return 200,listing(c,u,typ,q)
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректный запрос'}

def post(c,u,path,d):
    try:
        rt=route(path)
        if not rt:return None
        if not account(c,u):fail(403,'Финансовый раздел недоступен')
        typ,id,action=rt
        with atomic(c,'f11_route'):
            if typ=='evidence' and id is None:
                exact(d,{'account_id','source_kind','source_ref','source_version','observed_at','content_b64'},{'document_ref'})
                return 201,create_evidence(c,u,d['account_id'],{k:v for k,v in d.items() if k!='account_id'})
            if typ=='proposals' and id is None:
                exact(d,{'account_id','kind','payload','reason'})
                a=propose(c,u,d['account_id'],d['kind'],d['payload'],d['reason'])
                return 201,projection(a,'proposals',False)
            if typ=='proposals' and id and action=='action':
                exact(d,{'version','action','reason'})
                a=review(c,u,id,d['version'],d['action'],d['reason'])
                return 200,projection(a,'proposals',False)
            fail(403,'Прямые изменения подтверждённых фактов запрещены')
    except Reject as e:return e.status,{'error':e.message}
    except sqlite3.IntegrityError:return 409,{'error':'Конфликт неизменяемого факта или ключа'}
    except (ValueError,TypeError,OverflowError):return 400,{'error':'Некорректные данные'}
