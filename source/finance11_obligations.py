"""Synthetic, independent obligations and allocations. No money movement.
All proposals and approvals are immutable; active credit allocations are computed
from confirmed rows and compensating rows, never by editing amounts.
"""
import datetime as dt, hashlib, json, sqlite3, contextlib, re
import app, finance11_ledger as ledger
from organization import Reject,fail,now,j

BASE='/api/finance11'
KINDS={'entry_fee':'OPERATING','dues':'OPERATING','targeted':'OPERATING','vv':'VV','odo':'ODO','replenish_vv':'VV','replenish_odo':'ODO','loan_principal':'ODO','loan_interest':'ODO'}
CASE_KINDS={'entry_fee','vv','odo'}
RECURRING={'dues','targeted'}
OPERATORS={'finance_operator','finance_deputy'}
READ_ROLES=ledger.FINANCE|{'president'}
MATRIX_VERSION='synthetic-obligations-v1'
def init():
    with app.connect() as c:init_schema(c)
def init_schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS f11_rules(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),kind TEXT NOT NULL,level INTEGER,rule_key TEXT NOT NULL,rule_version INTEGER NOT NULL,valid_from TEXT NOT NULL,valid_to TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),period_type TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(account_id,rule_key,rule_version));
    CREATE TABLE IF NOT EXISTS f11_obligations(
      id INTEGER PRIMARY KEY,rule_id INTEGER NOT NULL REFERENCES f11_rules(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),kind TEXT NOT NULL,level INTEGER,org_id INTEGER,episode INTEGER,case_id INTEGER,case_version INTEGER,decision_hash TEXT,subject_key TEXT NOT NULL,reference TEXT NOT NULL,payer_ref TEXT NOT NULL,charge_date TEXT NOT NULL,due TEXT NOT NULL,period TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_ob_account ON f11_obligations(account_id,id);
    CREATE INDEX IF NOT EXISTS f11_ob_ref ON f11_obligations(account_id,reference);
    CREATE INDEX IF NOT EXISTS f11_ob_subject ON f11_obligations(subject_key);
    CREATE INDEX IF NOT EXISTS f11_ob_case ON f11_obligations(case_id,case_version);
    CREATE INDEX IF NOT EXISTS f11_ob_org ON f11_obligations(org_id,episode);
    CREATE TABLE IF NOT EXISTS f11_allocations(
      id INTEGER PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES f11_events(id),obligation_id INTEGER NOT NULL REFERENCES f11_obligations(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),amount_cents INTEGER NOT NULL CHECK(amount_cents>0),reverses_id INTEGER REFERENCES f11_allocations(id),exception_kind TEXT,evidence_id INTEGER REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_alloc_event ON f11_allocations(event_id,id);
    CREATE INDEX IF NOT EXISTS f11_alloc_ob ON f11_allocations(obligation_id,id);
    CREATE INDEX IF NOT EXISTS f11_alloc_reverse ON f11_allocations(reverses_id);
    CREATE TABLE IF NOT EXISTS f11_charge_corrections(
      id INTEGER PRIMARY KEY,obligation_id INTEGER NOT NULL REFERENCES f11_obligations(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_corr_ob ON f11_charge_corrections(obligation_id);
    CREATE TABLE IF NOT EXISTS f11_markers(
      id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL,case_version INTEGER NOT NULL,decision_hash TEXT NOT NULL,snapshot TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS f11_marker_case ON f11_markers(case_id,case_version,id);
    CREATE TABLE IF NOT EXISTS f11_member_acts(
      id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),org_id INTEGER NOT NULL,episode INTEGER NOT NULL,as_of TEXT NOT NULL,snapshot TEXT NOT NULL,snapshot_sha256 TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f11_member_act_acks(act_id INTEGER NOT NULL REFERENCES f11_member_acts(id),login TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(act_id,login));
    CREATE INDEX IF NOT EXISTS f11_member_act_org ON f11_member_acts(org_id,episode,id);
    CREATE TABLE IF NOT EXISTS f11_ob_reviews(
      entity TEXT NOT NULL,item_id INTEGER NOT NULL,version INTEGER NOT NULL CHECK(version=2),state TEXT NOT NULL CHECK(state IN ('confirmed','returned','rejected')),reviewer TEXT NOT NULL,reviewer_person TEXT NOT NULL,reason TEXT NOT NULL,reviewed_at TEXT NOT NULL,PRIMARY KEY(entity,item_id));
    """)
    rule_cols={x['name'] for x in c.execute('PRAGMA table_info(f11_rules)')}
    if 'basis_method' not in rule_cols:c.execute("ALTER TABLE f11_rules ADD COLUMN basis_method TEXT NOT NULL DEFAULT 'synthetic-full-v1'")
    if 'prior_level' not in rule_cols:c.execute('ALTER TABLE f11_rules ADD COLUMN prior_level INTEGER')
    for name in ('f11_rules','f11_obligations','f11_allocations','f11_charge_corrections','f11_markers','f11_member_acts','f11_member_act_acks','f11_ob_reviews'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"CREATE TRIGGER IF NOT EXISTS {name}_no_{op.lower()} BEFORE {op} ON {name} BEGIN SELECT RAISE(ABORT,'Immutable obligations fact'); END")
def table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def digest(o):return hashlib.sha256(j(o).encode('utf-8')).hexdigest()
def exact(d,required,optional=()):return ledger.exact(d,required,optional)
def reason(v):return ledger.txt(v,'основание',2000)
def day(v):return ledger.day(v)
def ident(v):return ledger.ident(v)
def actor(c,u,account_id,operation):
    return ledger.require_account(c,u,account_id,operation)
def person(c,u):return ledger.person(c,u)
def row(c,t,id):
    r=c.execute(f'SELECT * FROM {t} WHERE id=?',(ident(id),)).fetchone()
    if not r:fail(404,'Карточка недоступна')
    return dict(r)
def rv(c,entity,id):
    r=c.execute('SELECT * FROM f11_ob_reviews WHERE entity=? AND item_id=?',(entity,id)).fetchone()
    return dict(r) if r else None
def projected_review(r,review):
    # Physical identity keys are authority internals, not user-facing data.
    safe={k:v for k,v in dict(r).items() if k!='actor_person'}
    safe_review={k:v for k,v in review.items() if k!='reviewer_person'} if review else None
    return safe|{'state':review['state'] if review else 'pending','version':2 if review else 1,'review':safe_review,'local_only':True}
def review_view(c,entity,r):return projected_review(r,rv(c,entity,r['id']))
def checked_review(c,u,entity,r,version,action,why,operation):
    actor(c,u,r['account_id'],operation)
    if type(version) is not int or version!=1 or rv(c,entity,r['id']):fail(409,'Версия уже рассмотрена')
    if action not in {'confirm','return','reject'}:raise ValueError('Действие')
    if u['role']!='finance_chief' or person(c,u)==r['actor_person']:fail(403,'Требуется независимый главный бухгалтер')
    if action=='confirm' and not ledger.authorize(c,{'login':r['actor'],'role':r['actor_role']},r['account_id'],'allocate' if entity=='allocation' else 'obligations'):fail(403,'Назначение автора истекло')
    return reason(why)
def detail_capabilities(c,u,entity,r,view):
    caps={'confirm':False,'return':False,'reject':False,'reverse':False}
    if not ledger.account(c,u):return caps
    review_op='review_allocation' if entity=='allocation' else 'review_obligations'
    author_op='allocate' if entity=='allocation' else 'obligations'
    account_ids={r['account_id']} if entity!='marker' else {row(c,'f11_obligations',x['id'])['account_id'] for x in json.loads(r['snapshot'])['required_obligations']}
    if view['state']=='pending' and account_ids and u['role']=='finance_chief':
        try:
            independent=person(c,u)!=r['actor_person']
        except Reject:
            independent=False
        if independent and account_ids<=set(ledger.scope_accounts(c,u,review_op)):
            caps['return']=caps['reject']=True
            author={'login':r['actor'],'role':r['actor_role']}
            caps['confirm']=account_ids<=set(ledger.scope_accounts(c,author,author_op))
    if entity=='allocation' and u['role'] in OPERATORS and view['state']=='confirmed' and r['reverses_id'] is None and account_ids<=set(ledger.scope_accounts(c,u,'allocate')):
        # Only an uncompensated canonical receipt may be reversed. Pending
        # compensation already consumes the request, even before approval.
        active=any(x['id']==r['id'] for x in allocations_active(c,'event_id',r['event_id']))
        pending=c.execute("SELECT 1 FROM f11_allocations a LEFT JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.reverses_id=? AND (v.state IS NULL OR v.state='confirmed')",(r['id'],)).fetchone()
        caps['reverse']=bool(active and not pending)
    return caps
def save_review(c,u,entity,r,action,why):
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    c.execute("INSERT INTO f11_ob_reviews VALUES(?,?,2,?,?,?,?,?)",(entity,r['id'],state,u['login'],person(c,u),why,now()))
    return review_view(c,entity,r)
def evidence(c,account,id,kind=None):
    e=ledger.verify_evidence(c,account,ident(id))
    if e is None:e=dict(c.execute("SELECT * FROM f11_evidence WHERE id=? AND account_id=?",(id,account)).fetchone())
    if kind and e['source_kind'] not in kind:fail(409,'Требуется документированное основание')
    return e
def validate_kind(acc,kind):
    if kind not in KINDS or kind in {'loan_principal','loan_interest'} or acc['fund']!=KINDS[kind]:fail(409,'Фонд не соответствует виду обязательства')
def propose_rule(c,u,d):
    exact(d,{'account_id','kind','level','rule_key','valid_from','valid_to','amount','period_type','evidence_id','reason'},{'basis_method','prior_level'})
    with ledger.atomic(c,'ob_rule'):
        account=actor(c,u,d['account_id'],'obligations');validate_kind(account,d['kind'])
        if u['role'] not in OPERATORS:fail(403,'Проект правила оформляет оператор')
        start,end=day(d['valid_from']),day(d['valid_to']);k=d['kind'];level=d['level'];period=d['period_type']
        if start>end or period not in {'once','month','quarter','year'} or (k not in RECURRING and period!='once'):raise ValueError('Период правила')
        if k in {'vv','odo'}:
            if type(level) is not int or not 1<=level<=99:raise ValueError('Учебный уровень')
        elif level is not None:raise ValueError('Уровень не применим')
        proof=evidence(c,account['id'],d['evidence_id'],{'decision','manual_document'})
        amount=ledger.cents(d['amount']);key=ledger.txt(d['rule_key'],'ключ правила',100)
        method=d.get('basis_method','synthetic-full-v1');prior=d.get('prior_level')
        if method=='synthetic-delta-v1':
            if k not in {'vv','odo'} or type(prior) is not int or not (0 if k=='odo' else 1)<=prior<level or amount!=(level-prior)*10000:fail(409,'Учебное правило дополнительного взноса требует точных исходного и нового уровней')
        elif method!='synthetic-full-v1' or prior is not None:fail(409,'Неизвестная версия методики')
        version=c.execute('SELECT COALESCE(max(rule_version),0)+1 FROM f11_rules WHERE account_id=? AND rule_key=?',(account['id'],key)).fetchone()[0]
        id=c.execute('INSERT INTO f11_rules(account_id,kind,level,rule_key,rule_version,valid_from,valid_to,amount_cents,period_type,evidence_id,actor,actor_role,actor_person,reason,created_at,basis_method,prior_level) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(account['id'],k,level,key,version,start,end,amount,period,proof['id'],u['login'],u['role'],person(c,u),reason(d['reason']),now(),method,prior)).lastrowid
        return review_view(c,'rule',row(c,'f11_rules',id))
def review_rule(c,u,id,version,action,why):
    with ledger.atomic(c,'ob_rule_review'):
        r=row(c,'f11_rules',id);why=checked_review(c,u,'rule',r,version,action,why,'review_obligations')
        if action=='confirm':
            evidence(c,r['account_id'],r['evidence_id'],{'decision','manual_document'})
            overlap=c.execute("""SELECT 1 FROM f11_rules x JOIN f11_ob_reviews v ON v.entity='rule' AND v.item_id=x.id AND v.state='confirmed'
              WHERE x.account_id=? AND x.kind=? AND x.level IS ? AND x.basis_method=? AND x.prior_level IS ? AND x.valid_from<=? AND x.valid_to>=?""",(r['account_id'],r['kind'],r['level'],r['basis_method'],r['prior_level'],r['valid_to'],r['valid_from'])).fetchone()
            if overlap:fail(409,'Перекрывающиеся утверждённые версии; задайте непересекающийся период')
        return save_review(c,u,'rule',r,action,why)

def case_current(c,id):
    if not table(c,'membership_cases7'):fail(404,'Дело недоступно')
    r=c.execute("SELECT * FROM membership_cases7 WHERE id=?",(ident(id),)).fetchone()
    if not r:fail(404,'Дело недоступно')
    r=dict(r);r['decision']=json.loads(r['decision']) if r['decision'] else None;r['levels']=json.loads(r['levels'])
    return r
def signed_payment_terms(r):
    decision=r['decision'] or {};values=decision.get('payment_requirements')
    method='synthetic-delta-v1' if r['kind']=='level_change' else 'synthetic-v1'
    if decision.get('payment_methodology')!=method or not isinstance(values,dict) or set(values)!=needed_kinds(r):fail(409,'Нет полной версии утверждённых учебных сумм')
    try:amounts={k:ledger.cents(v) for k,v in values.items()}
    except (ValueError,TypeError):fail(409,'Некорректная утверждённая сумма')
    # R3 synthetic working-day calendar: Monday–Friday only; never claim legal
    # calendar coverage or replace a signed extension with an inferred date.
    received=dt.date.fromisoformat(day(decision.get('received_date')));original=received+dt.timedelta(days=5) if r['kind']=='level_change' else received;remaining=0 if r['kind']=='level_change' else 7
    while remaining:
        original+=dt.timedelta(days=1)
        if original.weekday()<5:remaining-=1
    deadline=original
    ext=decision.get('extension')
    if ext:
        if r['kind']=='level_change':fail(409,'Продление вступительного срока не применяется к изменению уровня')
        deadline=dt.date.fromisoformat(day(ext.get('new_deadline')))
        if not original<deadline<=original+dt.timedelta(days=30):fail(409,'Недопустимый срок продления')
    if r.get('state')=='notified' and r.get('deadline')!=deadline.isoformat():fail(409,'Срок дела не соответствует уведомлению и подтверждённому продлению')
    # The generic case deadline becomes the registration deadline after
    # finance_confirmed. The signed payment deadline stays derived from the
    # immutable notice/extension, independent of subsequent workflow stages.
    return {'amounts':amounts,'original_deadline':original.isoformat(),'deadline':deadline.isoformat(),'methodology':decision['payment_methodology']}|({'level_basis':decision['level_basis']} if r['kind']=='level_change' else {})
def validate_case_amount(case,ob):
    terms=signed_payment_terms(case)
    if terms['amounts'].get(ob['kind'])!=ob['amount_cents'] or ob['due']!=terms['deadline'] or ob['charge_date']!=case['decision']['received_date']:fail(409,'Начисление или срок не соответствуют утверждённому решению')
    return terms
def validate_case_rule(case,rule):
    if case['kind']=='level_change':
        prior=case['decision']['level_basis']['levels']['level_'+rule['kind']] or 0
        if rule.get('basis_method')!='synthetic-delta-v1' or rule.get('prior_level')!=prior or rule['level']!=case['levels']['level_'+rule['kind']]:fail(409,'Нужна утверждённая методика дополнительного взноса для исходного и нового уровней')
    elif rule.get('basis_method','synthetic-full-v1')!='synthetic-full-v1':fail(409,'Дополнительная методика не применяется к вступлению')
def case_binding(r):
    d=r['decision'] or {};sig=d.get('signatures') or {}
    if r['kind'] not in {'accept','reapply','level_change'} or r['state'] not in {'notified','finance_confirmed','applied'} or d.get('outcome')!='approve' or not d.get('received_date') or not r.get('notified_at') or set(sig)!={'president','council_secretary'}:
        fail(409,'Нет подтверждённого действующего решения и уведомления')
    if not d.get('decision_number') or not d.get('evidence_id') or not d.get('sha256') or not all(isinstance(sig[k],dict) and sig[k].get('id') and sig[k].get('sha256') for k in sig):fail(409,'Неполное основание решения')
    terms=signed_payment_terms(r)
    return digest({'case_id':r['id'],'kind':r['kind'],'inn':r['inn'],'levels':r['levels'],'decision_number':d['decision_number'],'decision_date':d.get('decision_date'),'decision_proof':(d['evidence_id'],d['sha256']),'signatures':sig,'received_date':d['received_date'],'notification':r['notified_at'],'extension':d.get('extension'),'signed_payment_terms':terms})
def verified_case_binding(c,r):
    binding=case_binding(r);decision=r['decision']
    if r['kind']=='level_change':
        import membership7
        membership7.validate_signed_level_change(c,r)
    if not table(c,'membership_files7'):fail(409,'Нет хранилища доказательств решения')
    proofs=[(decision['evidence_id'],decision['sha256'])]+[(p['id'],p['sha256']) for p in decision['signatures'].values()]
    if decision.get('extension'):
        ext=decision['extension']
        if set(ext.get('signatures',{}))!={'president','council_secretary'} or not ext.get('proof'):fail(409,'Продление не удостоверено')
        proofs.append((ext['proof']['id'],ext['proof']['sha256']))
        proofs.extend((p['id'],p['sha256']) for p in ext['signatures'].values())
    if len({x[0] for x in proofs})!=len(proofs):fail(409,'Нужны раздельные доказательства')
    for id,sha in proofs:
        f=c.execute('SELECT size,sha256,content FROM membership_files7 WHERE case_id=? AND id=?',(r['id'],id)).fetchone()
        if not f or f['sha256']!=sha or len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=sha:fail(409,'Нарушена целостность доказательства решения')
    return binding
def needed_kinds(r):
    if r['kind']=='level_change':
        import membership7
        d=r['decision'] or {};basis=d.get('level_basis')
        if not basis:fail(409,'Нет подтверждённого исходного уровня')
        expected=membership7.increase_amounts(basis['levels'],r['levels'])
        if d.get('payment_requirements')!=expected:fail(409,'Дополнительные суммы не соответствуют исходному уровню')
        return set(expected)
    needed={'entry_fee','vv'} if r['kind'] in {'accept','reapply'} else {'vv'}
    if r['levels'].get('level_odo') is not None:needed.add('odo')
    return needed
def member_episode(c,org_id,episode,date):
    if not table(c,'membership_current7'):fail(404,'Эпизод недоступен')
    r=c.execute('SELECT * FROM membership_current7 WHERE org_id=?',(ident(org_id),)).fetchone()
    e=c.execute('SELECT data FROM entries WHERE id=? AND registry=1',(org_id,)).fetchone()
    if not r or not e or r['episode']!=episode or not r['active'] or r['effective_date']>date:fail(409,'Нет действующего эпизода на дату начисления')
    if table(c,'membership_exit_orders7') and c.execute('SELECT 1 FROM membership_exit_orders7 WHERE org_id=? AND episode=? AND effective_date<=?',(org_id,episode,date)).fetchone():fail(409,'Эпизод прекращён')
    return json.loads(e['data'])['inn']
def active_correction_sql(alias='o'):
    return f"NOT EXISTS(SELECT 1 FROM f11_charge_corrections q JOIN f11_ob_reviews qr ON qr.entity='correction' AND qr.item_id=q.id AND qr.state='confirmed' WHERE q.obligation_id={alias}.id)"
def approved_charge(c,id):
    return bool(c.execute("SELECT 1 FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.id=? AND "+active_correction_sql(),(id,)).fetchone())
def period_valid(kind,period_type,v,charge_date):
    if period_type=='once':
        if v!='once':raise ValueError('Разовое обязательство')
    elif period_type=='month' and re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',v):pass
    elif period_type=='quarter' and re.fullmatch(r'\d{4}-Q[1-4]',v):pass
    elif period_type=='year' and re.fullmatch(r'\d{4}',v):pass
    else:raise ValueError('Период начисления')
    if period_type!='once':
        d=dt.date.fromisoformat(charge_date)
        expected=d.strftime('%Y-%m') if period_type=='month' else f'{d.year}-Q{(d.month-1)//3+1}' if period_type=='quarter' else str(d.year)
        if expected!=v:fail(409,'Дата начисления вне периода')
def validate_charge(c,r):
    rule=row(c,'f11_rules',r['rule_id']);review=rv(c,'rule',rule['id'])
    if not review or review['state']!='confirmed' or rule['amount_cents']!=r['amount_cents'] or not rule['valid_from']<=r['charge_date']<=rule['valid_to']:fail(409,'Нет действующей утверждённой версии правила')
    evidence(c,rule['account_id'],rule['evidence_id'],{'decision','manual_document'})
    if r['case_id'] is not None:
        case=case_current(c,r['case_id'])
        if case['state']!='notified' or verified_case_binding(c,case)!=r['decision_hash'] or r['kind'] not in needed_kinds(case):fail(409,'Дело или решение изменилось')
        validate_case_amount(case,r);validate_case_rule(case,rule)
    else:
        member_episode(c,r['org_id'],r['episode'],r['charge_date'])
    dup=c.execute("SELECT o.id FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.subject_key=? AND o.id<>? AND "+active_correction_sql(),(r['subject_key'],r['id'])).fetchone()
    if dup:fail(409,'Начисление уже подтверждено')
def propose_obligation(c,u,d):
    exact(d,{'rule_id','org_id','episode','case_id','case_version','date','due','period','reference','evidence_id','reason'})
    with ledger.atomic(c,'ob_new'):
        rule=row(c,'f11_rules',d['rule_id']);account=actor(c,u,rule['account_id'],'obligations')
        if u['role'] not in OPERATORS:fail(403,'Проект начисления оформляет оператор')
        charge,due=day(d['date']),day(d['due']);period=ledger.txt(d['period'],'период',30);period_valid(rule['kind'],rule['period_type'],period,charge)
        if due<charge:raise ValueError('Срок до начала начисления')
        oh,ep,case_id,case_version=d['org_id'],d['episode'],d['case_id'],d['case_version'];binding=None
        if case_id is not None:
            case=case_current(c,case_id);binding=verified_case_binding(c,case)
            if case['state']!='notified' or type(case_version) is not int or case['version']!=case_version or case['org_id']!=oh or ep is not None:fail(409,'Неверная версия дела или область')
            if rule['kind'] not in needed_kinds(case):fail(409,'Взнос не применим')
            if rule['kind'] in {'vv','odo'} and rule['level']!=case['levels']['level_'+rule['kind']]:fail(409,'Уровень не соответствует решению')
            if charge!=case['decision']['received_date'] or due!=case['deadline']:fail(409,'Даты не соответствуют подтверждённому уведомлению')
            payer=case['inn'];key=f'case:{case_id}:{rule["kind"]}'
        else:
            if case_version is not None or rule['kind'] not in RECURRING|{'replenish_vv','replenish_odo'}:fail(409,'Требуется предметное основание')
            if type(ep) is not int or ep<1:raise ValueError('Эпизод')
            payer=member_episode(c,oh,ep,charge);key=f'org:{oh}:{ep}:{rule["kind"]}:{period}'
        proof=evidence(c,account['id'],d['evidence_id'],{'decision','manual_document','loan_document'})
        ref=ledger.txt(d['reference'],'точная ссылка на основание',150)
        payload=dict(rule_id=rule['id'],account_id=account['id'],kind=rule['kind'],level=rule['level'],org_id=oh,episode=ep,case_id=case_id,case_version=case_version,decision_hash=binding,subject_key=key,reference=ref,payer_ref=payer,charge_date=charge,due=due,period=period,amount_cents=rule['amount_cents'],evidence_id=proof['id'],actor=u['login'],actor_role=u['role'],actor_person=person(c,u),reason=reason(d['reason']),created_at=now())
        # exact idempotency: reject duplicate pending or active confirmed subject
        if c.execute("SELECT 1 FROM f11_obligations o LEFT JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id WHERE o.subject_key=? AND (v.state IS NULL OR v.state='confirmed' AND "+active_correction_sql()+")",(key,)).fetchone():fail(409,'Начисление уже существует')
        id=c.execute('INSERT INTO f11_obligations('+','.join(payload)+') VALUES('+','.join('?'*len(payload))+')',tuple(payload.values())).lastrowid
        r=row(c,'f11_obligations',id);validate_charge(c,r)
        return review_view(c,'obligation',r)
def review_obligation(c,u,id,version,action,why):
    with ledger.atomic(c,'ob_review'):
        r=row(c,'f11_obligations',id);why=checked_review(c,u,'obligation',r,version,action,why,'review_obligations')
        if action=='confirm':
            validate_charge(c,r);evidence(c,r['account_id'],r['evidence_id'],{'decision','manual_document','loan_document'})
        return save_review(c,u,'obligation',r,action,why)

ACTIVE_ALLOC=""" JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=a.id AND v.state='confirmed'
 WHERE a.reverses_id IS NULL AND NOT EXISTS(SELECT 1 FROM f11_allocations z JOIN f11_ob_reviews w ON w.entity='allocation' AND w.item_id=z.id AND w.state='confirmed' WHERE z.reverses_id=a.id)
 AND NOT EXISTS(SELECT 1 FROM f11_events e WHERE e.reverses_id=a.event_id)"""
def allocations_active(c,field,id):
    if field not in {'event_id','obligation_id'}:raise ValueError('Тип области')
    return [dict(r) for r in c.execute('SELECT a.* FROM f11_allocations a'+ACTIVE_ALLOC+f' AND a.{field}=? ORDER BY a.id',(ident(id),))]
def active_allocated_cents(c,event_id):
    """T4 conservation adapter; T3 only (no recursion into T4)."""
    return sum(x['amount_cents'] for x in allocations_active(c,'event_id',event_id)) if table(c,'f11_allocations') else 0
def loan_allocated(c,event_id):
    try:
        import finance11_loans
    except ImportError:
        if table(c,'f11_loan_allocations'):fail(409,'Адаптер займов недоступен')
        return 0
    f=getattr(finance11_loans,'active_loan_allocated',None)
    if f:return int(f(c,event_id))
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name LIKE 'f11_loan%' LIMIT 1").fetchone():fail(409,'Адаптер займов недоступен')
    return 0
def loan_debit_reference(c,event_id):
    try:
        import finance11_loans
    except ImportError:
        if table(c,'f11_loans') or table(c,'f11_placements'):fail(409,'Адаптер наблюдений недоступен')
        return False
    f=getattr(finance11_loans,'has_loan_event_reference',None)
    if f:return bool(f(c,event_id))
    if table(c,'f11_loans') or table(c,'f11_placements'):fail(409,'Адаптер наблюдений недоступен')
    return False
def has_active_allocation(c,event_id):
    """Trusted ledger write guard; no exposure of party, sum or private details."""
    if loan_debit_reference(c,event_id):return True
    if not table(c,'f11_allocations'):return bool(loan_allocated(c,event_id))
    # Deliberately ignore ledger reversal when guarding the original (future safe).
    return bool(loan_allocated(c,event_id) or c.execute("""SELECT 1 FROM f11_allocations a JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=a.id AND v.state='confirmed'
    WHERE a.event_id=? AND a.reverses_id IS NULL AND NOT EXISTS(SELECT 1 FROM f11_allocations z JOIN f11_ob_reviews w ON w.entity='allocation' AND w.item_id=z.id AND w.state='confirmed' WHERE z.reverses_id=a.id)""",(ident(event_id),)).fetchone())
def totals_for(c,field,ids):
    if field not in {'event_id','obligation_id'}:raise ValueError('Тип области')
    if not ids:return {}
    return {r['key']:r['amount'] for r in c.execute(f'SELECT a.{field} key,SUM(a.amount_cents) amount FROM f11_allocations a'+ACTIVE_ALLOC+f' AND a.{field} IN (SELECT value FROM json_each(?)) GROUP BY a.{field}',(j(ids),))}
def review_batch(c,entity,ids):
    return {r['item_id']:dict(r) for r in c.execute("SELECT * FROM f11_ob_reviews WHERE entity=? AND item_id IN (SELECT value FROM json_each(?))",(entity,j(ids)))} if ids else {}
def charge_views(c,rows):
    ids=[r['id'] for r in rows];reviews=review_batch(c,'obligation',ids);totals=totals_for(c,'obligation_id',ids)
    corrected={r[0] for r in c.execute("SELECT q.obligation_id FROM f11_charge_corrections q JOIN f11_ob_reviews v ON v.entity='correction' AND v.item_id=q.id AND v.state='confirmed' WHERE q.obligation_id IN (SELECT value FROM json_each(?))",(j(ids),))} if ids else set()
    out=[]
    for r in rows:
        paid=totals.get(r['id'],0);active=r['id'] not in corrected and (reviews.get(r['id']) or {}).get('state')=='confirmed'
        if not active:paid=0
        out.append(projected_review(r,reviews.get(r['id']))|{'paid_cents':paid,'remaining_cents':r['amount_cents']-paid if active else None,'payment_state':'cancelled' if r['id'] in corrected else 'pending_verification' if not active else 'confirmed_full' if paid==r['amount_cents'] else 'partial' if paid else 'unmatched','overdue_signal':active and r['due']<ledger.today() and paid<r['amount_cents'],'debt_confirmed':False,'quality':'allocated_confirmed_bank_facts','corrected':r['id'] in corrected})
    return out
def obligation_detail(c,u,id):
    r=row(c,'f11_obligations',id);actor(c,u,r['account_id'],'business')
    return charge_views(c,[r])[0]
def suggestions(c,u,event_id):
    ev=ledger.allocation_receipt(c,u,event_id);available=ev['amount_cents']-active_allocated_cents(c,event_id)-loan_allocated(c,event_id)
    # Exact reference match only; no fuzzy identifiers or invisible other funds.
    rows=c.execute("SELECT o.* FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.account_id=? AND o.reference=? AND "+active_correction_sql()+" ORDER BY o.id",(ev['account_id'],ev['purpose'])).fetchall()
    result=[];conflict=False;totals=totals_for(c,'obligation_id',[r['id'] for r in rows])
    for o in rows:
        if o['payer_ref']!=ev['payer_ref']:conflict=True;continue
        remainder=o['amount_cents']-totals.get(o['id'],0)
        if remainder>0:result.append({'obligation_id':o['id'],'remaining_cents':remainder,'maximum_cents':min(available,remainder),'reason':'Точное назначение, плательщик и счёт'})
    return {'event_id':event_id,'unallocated_cents':available,'quality':'multiple' if len(result)>1 else 'exact' if result else 'conflict' if conflict else 'none','items':result,'local_only':True}
def check_allocation(c,u,r):
    ob=row(c,'f11_obligations',r['obligation_id']);ev=ledger.allocation_receipt(c,u,r['event_id'])
    if ob['account_id']!=ev['account_id'] or r['account_id']!=ev['account_id']:fail(409,'Счёт и фонд не смешиваются')
    if not approved_charge(c,ob['id']):fail(409,'Нет действующего начисления')
    if r['reverses_id'] is not None:
        orig=next((x for x in allocations_active(c,'event_id',ev['id']) if x['id']==r['reverses_id']),None)
        if not orig or orig['amount_cents']!=r['amount_cents'] or orig['obligation_id']!=ob['id']:fail(409,'Распределение уже исправлено')
        evidence(c,r['account_id'],r['evidence_id'],{'decision','manual_document','reconciliation'});return
    if ev['purpose']!=ob['reference']:fail(409,'Нет точной связи назначения с обязательством')
    if ev['payer_ref']!=ob['payer_ref']:
        typ=r['exception_kind']
        permitted=(typ=='third_party_operating' and ev['fund']=='OPERATING' or typ=='sro_transfer' and ev['fund'] in {'VV','ODO'})
        if not permitted or not r['evidence_id']:fail(409,'Плательщик не совпадает; требуется специальное документированное основание')
        evidence(c,r['account_id'],r['evidence_id'],{'decision'})
    elif r['exception_kind'] is not None:fail(409,'Исключение не требуется')
    if ob['case_id'] is not None:
        case=case_current(c,ob['case_id'])
        validate_case_amount(case,ob)
        if verified_case_binding(c,case)!=ob['decision_hash'] or case['state']!='notified' or not case['decision']['received_date']<=ev['booking_date']<=ob['due']:fail(409,'Поступление не соответствует действующей версии дела или сроку')
    available=ev['amount_cents']-active_allocated_cents(c,ev['id'])-loan_allocated(c,ev['id'])
    remaining=ob['amount_cents']-sum(x['amount_cents'] for x in allocations_active(c,'obligation_id',ob['id']))
    if r['amount_cents']>min(available,remaining):fail(409,'Сумма превышает непогашенное начисление или остаток прихода')
def propose_allocation(c,u,d):
    exact(d,{'event_id','obligation_id','amount','reason'},{'exception_kind','evidence_id'})
    with ledger.atomic(c,'alloc_new'):
        ev=ledger.allocation_receipt(c,u,d['event_id']);actor(c,u,ev['account_id'],'allocate')
        if u['role'] not in OPERATORS:fail(403,'Проект распределения оформляет оператор')
        ob=row(c,'f11_obligations',d['obligation_id']);actor(c,u,ob['account_id'],'business')
        r={'event_id':ev['id'],'obligation_id':ob['id'],'account_id':ev['account_id'],'amount_cents':ledger.cents(d['amount']),'reverses_id':None,'exception_kind':d.get('exception_kind'),'evidence_id':d.get('evidence_id'),'actor':u['login'],'actor_role':u['role'],'actor_person':person(c,u),'reason':reason(d['reason']),'created_at':now()}
        old=c.execute("SELECT a.* FROM f11_allocations a LEFT JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.event_id=? AND a.obligation_id=? AND a.amount_cents=? AND a.actor=? AND a.reason=? AND a.reverses_id IS NULL AND a.exception_kind IS ? AND a.evidence_id IS ? AND (v.state IS NULL OR v.state='confirmed' AND NOT EXISTS(SELECT 1 FROM f11_allocations z JOIN f11_ob_reviews w ON w.entity='allocation' AND w.item_id=z.id AND w.state='confirmed' WHERE z.reverses_id=a.id)) ORDER BY a.id DESC LIMIT 1",(r['event_id'],r['obligation_id'],r['amount_cents'],r['actor'],r['reason'],r['exception_kind'],r['evidence_id'])).fetchone()
        if old:return review_view(c,'allocation',dict(old))
        check_allocation(c,u,r)
        id=c.execute('INSERT INTO f11_allocations('+','.join(r)+') VALUES('+','.join('?'*len(r))+')',tuple(r.values())).lastrowid
        return review_view(c,'allocation',row(c,'f11_allocations',id))
def propose_reversal(c,u,d):
    exact(d,{'allocation_id','evidence_id','reason'})
    with ledger.atomic(c,'alloc_reverse'):
        a=row(c,'f11_allocations',d['allocation_id']);actor(c,u,a['account_id'],'allocate')
        if u['role'] not in OPERATORS:fail(403,'Проект исправления оформляет оператор')
        r={k:a[k] for k in ('event_id','obligation_id','account_id','amount_cents')};r.update(reverses_id=a['id'],exception_kind=None,evidence_id=d['evidence_id'],actor=u['login'],actor_role=u['role'],actor_person=person(c,u),reason=reason(d['reason']),created_at=now())
        check_allocation(c,u,r)
        if c.execute("SELECT 1 FROM f11_allocations a LEFT JOIN f11_ob_reviews v ON v.entity='allocation' AND v.item_id=a.id WHERE a.reverses_id=? AND (v.state IS NULL OR v.state='confirmed')",(a['id'],)).fetchone():fail(409,'Корректировка уже предложена или подтверждена')
        id=c.execute('INSERT INTO f11_allocations('+','.join(r)+') VALUES('+','.join('?'*len(r))+')',tuple(r.values())).lastrowid
        return review_view(c,'allocation',row(c,'f11_allocations',id))
def review_allocation(c,u,id,version,action,why):
    with ledger.atomic(c,'alloc_review'):
        r=row(c,'f11_allocations',id);why=checked_review(c,u,'allocation',r,version,action,why,'review_allocation')
        if action=='confirm':check_allocation(c,u,r)
        return save_review(c,u,'allocation',r,action,why)
def propose_correction(c,u,d):
    exact(d,{'obligation_id','evidence_id','reason'})
    with ledger.atomic(c,'charge_corr'):
        ob=row(c,'f11_obligations',d['obligation_id']);actor(c,u,ob['account_id'],'obligations')
        if not approved_charge(c,ob['id']) or allocations_active(c,'obligation_id',ob['id']):fail(409,'Сначала компенсируйте распределения')
        e=evidence(c,ob['account_id'],d['evidence_id'],{'decision','manual_document'})
        id=c.execute("INSERT INTO f11_charge_corrections(obligation_id,account_id,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?)",(ob['id'],ob['account_id'],e['id'],u['login'],u['role'],person(c,u),reason(d['reason']),now())).lastrowid
        return review_view(c,'correction',row(c,'f11_charge_corrections',id))
def review_correction(c,u,id,version,action,why):
    with ledger.atomic(c,'charge_corr_review'):
        r=row(c,'f11_charge_corrections',id);why=checked_review(c,u,'correction',r,version,action,why,'review_obligations')
        if action=='confirm' and (not approved_charge(c,r['obligation_id']) or allocations_active(c,'obligation_id',r['obligation_id'])):fail(409,'Начисление изменилось или распределено')
        if action=='confirm':evidence(c,r['account_id'],r['evidence_id'],{'decision','manual_document'})
        return save_review(c,u,'correction',r,action,why)

def build_marker(c,u,case_id,case_version,require_current=True):
    """Authenticated scoped proof snapshot: no monthly balance inference."""
    case=case_current(c,case_id);binding=verified_case_binding(c,case);terms=signed_payment_terms(case)
    if type(case_version) is not int or case_version<1 or require_current and (case['state']!='notified' or case['version']!=case_version):fail(409,'Версия дела недействительна')
    rows=[dict(x) for x in c.execute("SELECT o.* FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.case_id=? AND o.decision_hash=? AND "+active_correction_sql()+" ORDER BY o.id",(case_id,binding))]
    needed=needed_kinds(case)
    if len(rows)!=len(needed) or {r['kind'] for r in rows}!=needed:fail(409,'Нет полного состава утверждённых начислений')
    approvals=[];latest=None;event_ids=set()
    import finance11_reconcile as reconciliation
    for ob in rows:
        actor(c,u,ob['account_id'],'business')
        if ob['decision_hash']!=binding:fail(409,'Основание дела изменилось')
        validate_case_amount(case,ob)
        rule=row(c,'f11_rules',ob['rule_id']);rule_review=rv(c,'rule',rule['id'])
        if not rule_review or rule_review['state']!='confirmed' or ob['amount_cents']!=rule['amount_cents']:fail(409,'Нарушена версия правила')
        evidence(c,ob['account_id'],rule['evidence_id'],{'decision','manual_document'});evidence(c,ob['account_id'],ob['evidence_id'],{'decision','manual_document','loan_document'})
        validate_case_rule(case,rule)
        if ob['kind'] in {'vv','odo'} and rule['level']!=case['levels']['level_'+ob['kind']]:fail(409,'Смена уровня требует нового основания')
        active=allocations_active(c,'obligation_id',ob['id'])
        if sum(a['amount_cents'] for a in active)!=ob['amount_cents']:fail(409,'Взнос не уплачен полностью')
        allocations=[]
        for a in active:
            ev=ledger.allocation_receipt(c,u,a['event_id'])
            if ev['account_id']!=ob['account_id'] or not case['decision']['received_date']<=ev['booking_date']<=ob['due']:fail(409,'Дата или счёт поступления не соответствует обязательству')
            rec=getattr(reconciliation,'reconciled_event',lambda *_:None)(c,u,ev['id'])
            if not rec:fail(409,'Подтверждённое поступление не сверено или содержит спорные сведения')
            if a['exception_kind']:
                evidence(c,a['account_id'],a['evidence_id'],{'decision'})
            rr=rv(c,'allocation',a['id']);allocations.append({'id':a['id'],'version':2,'event_id':ev['id'],'event_version':ev['version'],'amount_cents':a['amount_cents'],'booking_date':ev['booking_date'],'receipt_evidence_id':ev['evidence_id'],'reconciliation':rec,'reviewer':rr['reviewer'],'exception_kind':a['exception_kind'],'exception_evidence_id':a['evidence_id']})
            event_ids.add(ev['id']);latest=max(latest or ev['booking_date'],ev['booking_date'])
        approvals.append({'id':ob['id'],'version':2,'kind':ob['kind'],'amount_cents':ob['amount_cents'],'rule_id':rule['id'],'rule_version':rule['rule_version'],'rule_evidence_id':rule['evidence_id'],'charge_evidence_id':ob['evidence_id'],'due':ob['due'],'allocations':allocations})
    return {'case_id':case_id,'case_version':case_version,'decision_number':case['decision']['decision_number'],'decision_hash':binding,'notification_date':case['decision']['received_date'],'notification_recorded_at':case['notified_at'],'required_obligations':approvals,'reconciled_entry_ids':sorted(event_ids),'original_deadline':terms['original_deadline'],'payment_deadline':terms['deadline'],'signed_payment_requirements_cents':terms['amounts'],'payment_methodology':terms['methodology'],'full_payment_date':latest,'methodology':MATRIX_VERSION,'local_only':True}

def propose_marker(c,u,d):
    exact(d,{'case_id','case_version','reason'})
    if u['role'] not in OPERATORS:fail(403,'Проект агрегированного подтверждения оформляет оператор')
    with ledger.atomic(c,'marker_new'):
        snap=build_marker(c,u,d['case_id'],d['case_version'])
        for ob in snap['required_obligations']:actor(c,u,row(c,'f11_obligations',ob['id'])['account_id'],'obligations')
        sha=digest(snap)
        if c.execute("SELECT 1 FROM f11_markers m LEFT JOIN f11_ob_reviews v ON v.entity='marker' AND v.item_id=m.id WHERE case_id=? AND case_version=? AND snapshot_sha256=? AND (v.state IS NULL OR v.state='confirmed')",(d['case_id'],d['case_version'],sha)).fetchone():fail(409,'Такое подтверждение уже подготовлено')
        id=c.execute("INSERT INTO f11_markers(case_id,case_version,decision_hash,snapshot,snapshot_sha256,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(d['case_id'],d['case_version'],snap['decision_hash'],j(snap),sha,u['login'],u['role'],person(c,u),reason(d['reason']),now())).lastrowid
        return review_view(c,'marker',row(c,'f11_markers',id))
def review_marker(c,u,id,version,action,why):
    with ledger.atomic(c,'marker_review'):
        r=row(c,'f11_markers',id)
        if u['role']!='finance_chief' or person(c,u)==r['actor_person']:fail(403,'Требуется независимый главный бухгалтер')
        if type(version) is not int or version!=1 or rv(c,'marker',id):fail(409,'Версия уже рассмотрена')
        if action not in {'confirm','return','reject'}:raise ValueError('Действие')
        snap=json.loads(r['snapshot'])
        for ob in snap['required_obligations']:
            account=row(c,'f11_obligations',ob['id'])['account_id'];actor(c,u,account,'review_obligations')
            if action=='confirm' and not ledger.authorize(c,{'login':r['actor'],'role':r['actor_role']},account,'obligations'):fail(403,'Полномочия автора истекли')
        if action=='confirm':
            current=build_marker(c,u,r['case_id'],r['case_version'])
            if digest(current)!=r['snapshot_sha256'] or current!=snap:fail(409,'Доказательства или распределения изменились')
        return save_review(c,u,'marker',r,action,reason(why))
def marker_snapshot(c,case_id,case_version):
    """Trusted server adapter after membership authorization. Rechecks immutable
    proofs; does not change a membership or refund anything on invalidation."""
    if not table(c,'f11_markers'):return None
    rows=c.execute("SELECT m.*,v.reviewer,v.reviewed_at FROM f11_markers m JOIN f11_ob_reviews v ON v.entity='marker' AND v.item_id=m.id AND v.state='confirmed' WHERE m.case_id=? AND m.case_version=? ORDER BY m.id DESC",(ident(case_id),ident(case_version))).fetchall()
    for r in rows:
        try:
            snap=build_marker(c,{'login':r['reviewer'],'role':'finance_chief'},case_id,case_version,False)
            if digest(snap)!=r['snapshot_sha256'] or j(snap)!=r['snapshot']:continue
            return snap|{'marker_id':r['id'],'version':2,'approved_by':r['reviewer'],'approved_at':r['reviewed_at'],'evidence_snapshot_hash':r['snapshot_sha256']}
        except (Reject,ValueError,TypeError,KeyError):continue
    return None
def marker_for(c,u,case_id,case_version):
    """Safe audience-specific projection; no bank data for applicant/member/APU."""
    case=case_current(c,case_id)
    if u['role'] in READ_ROLES:
        accounts={x[0] for x in c.execute("SELECT DISTINCT account_id FROM f11_obligations WHERE case_id=?",(case_id,))}
        if not accounts or not all(ledger.authorize(c,u,id,'business') for id in accounts):fail(404,'Дело недоступно')
    else:
        import membership7
        if not membership7.can(c,u,case,'read'):fail(404,'Дело недоступно')
    marker=marker_snapshot(c,case_id,case_version)
    if not marker:return None
    if u['role'] in READ_ROLES:
        if not all(ledger.authorize(c,u,row(c,'f11_obligations',x['id'])['account_id'],'business') for x in marker['required_obligations']):fail(404,'Дело недоступно')
        return marker
    return {'case_id':case_id,'case_version':case_version,'marker_id':marker['marker_id'],'version':marker['version'],'full_payment_date':marker['full_payment_date'],'status':'confirmed_full','evidence_snapshot_hash':marker['evidence_snapshot_hash'],'local_only':True}
def safe_charge(c,r,paid=None):
    if paid is None:paid=sum(x['amount_cents'] for x in allocations_active(c,'obligation_id',r['id']))
    return {'id':r['id'],'kind':r['kind'],'period':r['period'],'charge_date':r['charge_date'],'due':r['due'],'amount_cents':r['amount_cents'],'paid_cents':paid,'remaining_cents':r['amount_cents']-paid,'status':'confirmed_full' if paid==r['amount_cents'] else 'partial' if paid else 'pending_verification','overdue_signal':r['due']<ledger.today() and paid<r['amount_cents'],'debt_confirmed':False,'quality':'allocated_confirmed_bank_facts'}
def member_projection(c,u,org_id):
    """Only current-episode approved obligations, never raw ledger entries."""
    import membership7_access as policy, access
    if u['role']!='member' or not policy.member_can(c,u,org_id,'profile'):fail(404,'Организация недоступна')
    current=policy.current(c,org_id)
    if not current or not policy.member_active(c,org_id):fail(404,'Организация недоступна')
    # Admission cases may be bound to the org later. Do not copy financial data:
    # stable episode event carries the original case ID (if available).
    cases=[]
    if table(c,'membership_episode_events7'):
        cases=[x[0] for x in c.execute("SELECT case_id FROM membership_episode_events7 WHERE org_id=? AND episode=? AND active=1 AND case_id IS NOT NULL",(org_id,current['episode']))]
    condition="(o.org_id=? AND o.episode=? OR o.case_id IN (SELECT value FROM json_each(?)))"
    rows=c.execute("SELECT o.* FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE "+condition+" AND "+active_correction_sql()+" ORDER BY o.id",(org_id,current['episode'],j(cases))).fetchall()
    totals=totals_for(c,'obligation_id',[r['id'] for r in rows])
    return {'org_id':org_id,'episode':current['episode'],'items':[safe_charge(c,r,totals.get(r['id'],0)) for r in rows],'acts':[{'id':r['id'],'as_of':r['as_of'],'version':2} for r in c.execute("SELECT a.id,a.as_of FROM f11_member_acts a JOIN f11_ob_reviews v ON v.entity='member-act' AND v.item_id=a.id AND v.state='confirmed' WHERE a.org_id=? AND a.episode=? ORDER BY a.id DESC",(org_id,current['episode']))],'local_only':True}
def case_projection(c,u,case_id):
    import membership7
    case=case_current(c,case_id)
    if not membership7.can(c,u,case,'read'):fail(404,'Дело недоступно')
    if u['role']=='apu':
        # APU sees aggregate readiness only, not bank amounts and counterpart identities.
        rows=c.execute("SELECT DISTINCT case_version FROM f11_markers WHERE case_id=? ORDER BY case_version DESC",(case_id,)).fetchall()
        for r in rows:
            marker=marker_for(c,u,case_id,r['case_version'])
            if marker:return marker
        return {'case_id':case_id,'status':'pending_verification','local_only':True}
    if u['role'] not in {'applicant','member'}:fail(403,'Раздел недоступен')
    rows=c.execute("SELECT o.* FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.case_id=? AND "+active_correction_sql()+" ORDER BY o.id",(case_id,)).fetchall()
    totals=totals_for(c,'obligation_id',[r['id'] for r in rows])
    return {'case_id':case_id,'items':[safe_charge(c,r,totals.get(r['id'],0)) for r in rows],'local_only':True}

def member_act_snapshot(c,u,account_id,org_id,episode,as_of):
    account=actor(c,u,account_id,'business')
    if account['fund']!='OPERATING':fail(409,'Акт обычных взносов не раскрывает фондовые счета')
    member_episode(c,org_id,episode,as_of)
    if as_of>ledger.today():raise ValueError('Дата акта')
    data=[]
    for r in c.execute("SELECT o.* FROM f11_obligations o JOIN f11_ob_reviews v ON v.entity='obligation' AND v.item_id=o.id AND v.state='confirmed' WHERE o.account_id=? AND o.org_id=? AND o.episode=? AND o.charge_date<=? AND "+active_correction_sql()+" ORDER BY o.id",(account_id,org_id,episode,as_of)):
        p=safe_charge(c,r);paid=sum(a['amount_cents'] for a in allocations_active(c,'obligation_id',r['id']) if ledger.confirmed_event(c,u,a['event_id'])['booking_date']<=as_of)
        p.update(paid_cents=paid,remaining_cents=r['amount_cents']-paid,status='confirmed_full' if paid==r['amount_cents'] else 'partial' if paid else 'pending_verification',overdue_signal=r['due']<as_of and paid<r['amount_cents'])
        data.append(p)
    return {'org_id':org_id,'episode':episode,'as_of':as_of,'items':data,'quality':'allocated_facts_only','debt_confirmed':False,'local_only':True}
def propose_member_act(c,u,d):
    exact(d,{'account_id','org_id','episode','as_of','evidence_id','reason'})
    with ledger.atomic(c,'act_new'):
        actor(c,u,d['account_id'],'obligations')
        if u['role'] not in OPERATORS:fail(403,'Проект акта оформляет оператор')
        snap=member_act_snapshot(c,u,d['account_id'],d['org_id'],d['episode'],day(d['as_of']));e=evidence(c,d['account_id'],d['evidence_id'],{'reconciliation','manual_document'})
        sha=digest(snap)
        if c.execute("SELECT 1 FROM f11_member_acts a LEFT JOIN f11_ob_reviews v ON v.entity='member-act' AND v.item_id=a.id WHERE account_id=? AND org_id=? AND episode=? AND snapshot_sha256=? AND (v.state IS NULL OR v.state='confirmed')",(d['account_id'],d['org_id'],d['episode'],sha)).fetchone():fail(409,'Такая версия акта уже существует')
        id=c.execute("INSERT INTO f11_member_acts(account_id,org_id,episode,as_of,snapshot,snapshot_sha256,evidence_id,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(d['account_id'],d['org_id'],d['episode'],snap['as_of'],j(snap),sha,e['id'],u['login'],u['role'],person(c,u),reason(d['reason']),now())).lastrowid
        return review_view(c,'member-act',row(c,'f11_member_acts',id))
def review_member_act(c,u,id,version,action,why):
    with ledger.atomic(c,'act_review'):
        r=row(c,'f11_member_acts',id);why=checked_review(c,u,'member-act',r,version,action,why,'review_obligations')
        if action=='confirm':
            current=member_act_snapshot(c,u,r['account_id'],r['org_id'],r['episode'],r['as_of'])
            if digest(current)!=r['snapshot_sha256'] or j(current)!=r['snapshot']:fail(409,'Расчёты изменились; подготовьте новую версию акта')
            evidence(c,r['account_id'],r['evidence_id'],{'reconciliation','manual_document'})
        return save_review(c,u,'member-act',r,action,why)
def member_act_view(c,u,id):
    import membership7_access as policy
    r=row(c,'f11_member_acts',id);v=rv(c,'member-act',id)
    current=policy.current(c,r['org_id'])
    if u['role']!='member' or not policy.member_can(c,u,r['org_id'],'profile') or not current or current['episode']!=r['episode'] or not v or v['state']!='confirmed':fail(404,'Акт недоступен')
    snap=json.loads(r['snapshot']);fresh=False
    try:
        actual=member_act_snapshot(c,{'login':v['reviewer'],'role':'finance_chief'},r['account_id'],r['org_id'],r['episode'],r['as_of']);fresh=digest(actual)==r['snapshot_sha256']
    except (Reject,ValueError,TypeError,KeyError):pass
    acknowledged=bool(c.execute('SELECT 1 FROM f11_member_act_acks WHERE act_id=? AND login=?',(id,u['login'])).fetchone())
    return snap|{'id':id,'version':2,'current':fresh,'acknowledged':acknowledged,'snapshot_sha256':r['snapshot_sha256'],'local_only':True,'capabilities':{'acknowledge':fresh and not acknowledged}}
def member_act_ack(c,u,id,d):
    exact(d,{'version','snapshot_sha256'})
    with ledger.atomic(c,'act_ack'):
        act=member_act_view(c,u,id)
        if not act['current'] or d['version']!=2 or d['snapshot_sha256']!=act['snapshot_sha256']:fail(409,'Версия акта устарела')
        # Acknowledgement is not approval of debt or payment/settlement.
        c.execute('INSERT OR IGNORE INTO f11_member_act_acks VALUES(?,?,?)',(id,u['login'],now()));return member_act_view(c,u,id)

ENTITIES={'rules':('f11_rules','rule'),'obligations':('f11_obligations','obligation'),'allocations':('f11_allocations','allocation'),'charge-corrections':('f11_charge_corrections','correction'),'markers':('f11_markers','marker'),'member-acts':('f11_member_acts','member-act')}
def list_items(c,u,type_,q):
    if u['role'] not in READ_ROLES or not ledger.account(c,u):fail(403,'Раздел недоступен')
    if set(q)-{'account','after','limit'}:raise ValueError('Фильтр')
    accounts=ledger.scope_accounts(c,u,'business')
    account=ledger.qvalue(q,'account')
    if account is not None:
        if not str(account).isdigit():raise ValueError('Счёт')
        acc=int(account)
        if acc not in accounts:fail(404,'Счёт недоступен')
        accounts=[acc]
    after=ledger.qnumber(q,'after',0,0,2**63-1);limit=ledger.qnumber(q,'limit',50,1,100)
    t,entity=ENTITIES[type_];rows=[]
    if not accounts:return {'items':[],'total':0,'next_after':None,'local_only':True}
    if type_=='markers':
        where="""NOT EXISTS (SELECT 1 FROM json_each(m.snapshot,'$.required_obligations') x JOIN f11_obligations o ON o.id=CAST(json_extract(x.value,'$.id') AS INTEGER) WHERE o.account_id NOT IN (SELECT value FROM json_each(?)))"""
        total=c.execute("SELECT COUNT(*) FROM f11_markers m WHERE "+where,(j(accounts),)).fetchone()[0]
        rows=[dict(r) for r in c.execute("SELECT m.* FROM f11_markers m WHERE "+where+" AND m.id>? ORDER BY m.id LIMIT ?",(j(accounts),after,limit+1))]
    else:
        total=c.execute(f"SELECT COUNT(*) FROM {t} WHERE account_id IN (SELECT value FROM json_each(?))",(j(accounts),)).fetchone()[0]
        rows=[dict(r) for r in c.execute(f"SELECT * FROM {t} WHERE id>? AND account_id IN (SELECT value FROM json_each(?)) ORDER BY id LIMIT ?",(after,j(accounts),limit+1))]
    if entity=='obligation':result=charge_views(c,rows[:limit])
    else:
        reviews=review_batch(c,entity,[r['id'] for r in rows[:limit]])
        result=[projected_review(r,reviews.get(r['id'])) for r in rows[:limit]]
    return {'items':result,'total':total,'next_after':rows[limit-1]['id'] if len(rows)>limit else None,'local_only':True}
def ours(path):
    return any(path==BASE+'/'+k or path.startswith(BASE+'/'+k+'/') for k in ENTITIES) or path.startswith(BASE+'/member-obligations/') or path.startswith(BASE+'/case-obligations/') or path.startswith(BASE+'/allocation-suggestions/')
def route(path):
    m=re.fullmatch(re.escape(BASE)+r'/([a-z-]+)(?:/([1-9][0-9]{0,17})(?:/(review|reverse|acknowledge))?)?',path)
    return (m[1],int(m[2]) if m[2] else None,m[3]) if m else None
def get(c,u,path,q):
    if not ours(path):return None
    try:
        rt=route(path)
        if not rt:fail(404,'Раздел недоступен')
        k,id,a=rt
        if k in {'member-obligations','case-obligations','allocation-suggestions'}:
            if not id or q or a:raise ValueError('Запрос')
            return 200,{'member-obligations':member_projection,'case-obligations':case_projection,'allocation-suggestions':suggestions}[k](c,u,id)
        if k not in ENTITIES or a:fail(404,'Раздел недоступен')
        if id is None:return 200,list_items(c,u,k,q)
        if q:raise ValueError('Запрос')
        if k=='member-acts' and u['role']=='member':return 200,member_act_view(c,u,id)
        if u['role'] not in READ_ROLES:fail(403,'Раздел недоступен')
        t,e=ENTITIES[k];r=row(c,t,id)
        if k=='markers':
            for o in json.loads(r['snapshot'])['required_obligations']:actor(c,u,row(c,'f11_obligations',o['id'])['account_id'],'business')
        else:actor(c,u,r['account_id'],'business')
        view=obligation_detail(c,u,id) if k=='obligations' else review_view(c,e,r)
        return 200,view|{'capabilities':detail_capabilities(c,u,e,r,view)}
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
    if not ours(path):return None
    try:
        rt=route(path)
        if not rt:fail(404,'Раздел недоступен')
        k,id,a=rt
        if k not in ENTITIES:fail(404,'Раздел недоступен')
        if id is None:
            result={'rules':propose_rule,'obligations':propose_obligation,'allocations':propose_allocation,'charge-corrections':propose_correction,'markers':propose_marker,'member-acts':propose_member_act}[k](c,u,d)
            return 201,result
        if k=='allocations' and a=='reverse':return 201,propose_reversal(c,u,d|{'allocation_id':id})
        if k=='member-acts' and a=='acknowledge':return 200,member_act_ack(c,u,id,d)
        if a!='review':fail(404,'Раздел недоступен')
        exact(d,{'version','action','reason'})
        return 200,{'rules':review_rule,'obligations':review_obligation,'allocations':review_allocation,'charge-corrections':review_correction,'markers':review_marker,'member-acts':review_member_act}[k](c,u,id,d['version'],d['action'],d['reason'])
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError):return 400,{'error':'Некорректный запрос'}
