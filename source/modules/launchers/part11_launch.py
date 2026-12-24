"""Fresh cumulative Part11 synthetic fixtures. No bank or external service.

Called by the wizard only after all finance schemas are initialized and the
exclusive Part11 marker has been installed in a new unpublished temporary DB.
Every financial fact is produced by public module workflow helpers with distinct
operators/reviewer identities and local synthetic evidence, never SQL shortcuts.
"""
import base64,datetime as dt,json,secrets

DB_NAME='pilot-part11.sqlite3'
MARKER='gilds-part11-synthetic-v1'
LABELS={
 'Бухгалтер-оператор А':'finance_operator',
 'Бухгалтер-оператор Б':'finance_operator',
 'Бухгалтер-оператор — дела членства':'finance_operator',
 'Главный бухгалтер':'finance_chief',
 'Заместитель главного бухгалтера':'finance_deputy',
}
VV='Учебный счёт КФ ВВ'
ODO='Учебный счёт КФ ОДО'
OP_A='Учебный счёт взносов А'
OP_B='Учебный счёт взносов Б'
BORROWER='УЧЕБНЫЙ ИСТОРИЧЕСКИЙ ЗАЁМЩИК В'
REASON='Вымышленное учебное наблюдение части 11; не реальный факт или платёж'

def has_table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def encoded(value):return base64.b64encode(value if isinstance(value,bytes) else value.encode('utf-8')).decode('ascii')

def seed(c,credentials):
    import portal,finance11_ledger as l,finance11_reconcile as r,finance11_obligations as o
    if not has_table(c,'part11_training') or {x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'part%_training'")}!={'part11_training'} or [x[0] for x in c.execute('SELECT marker FROM part11_training')]!=[MARKER]:
        raise RuntimeError('Требуется отдельная новая учебная база части 11')
    if not all(has_table(c,t) for t in ('f11_accounts','f11_imports','f11_obligations')):raise RuntimeError('Схемы финансов предварительно не инициализированы')
    if c.execute('SELECT 1 FROM f11_accounts LIMIT 1').fetchone() or set(LABELS)&{x['label'] for x in credentials}:
        raise RuntimeError('Повторная инициализация учебных финансов запрещена')
    prior={x['label']:x for x in credentials}
    for name in ('Президент','УИТ','Член А','Член Б','Кандидат А','Кандидат Б'):
        if name not in prior:raise RuntimeError('Не найдена учебная основа предыдущих частей')
    new=[];date=dt.datetime.now(dt.timezone.utc).date();today=date.isoformat()
    end_prev=date.replace(day=1)-dt.timedelta(days=1);start_prev=end_prev.replace(day=1)
    period_prev=start_prev.strftime('%Y-%m')
    scope_end=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=3650)).isoformat()

    def known(label):
        who=prior[label];return {'login':who['login'],'role':who['role']}
    def account(label,role):
        login=f'training-{role}-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
        c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?)',(login,label,'Учебная бухгалтерия',label))
        new.append({'role':role,'label':label,'login':login,'password':password})
        return {'login':login,'role':role}

    def scope(who,ids,person):
        for account_id in ids:l.seed_scope(c,who['login'],who['role'],'account',account_id,end=scope_end,person_key=person,issuer='Учебное назначение части 11',reason='Явная учебная область финансов; не реальная компетенция')

    def evidence(who,account_id,ref,kind='manual_document',content=None):
        data=content or 'Вымышленное учебное доказательство '+ref+'. Никаких реальных данных.'
        return l.create_evidence(c,who,account_id,{'source_kind':kind,'source_ref':ref,'source_version':1,'observed_at':today,'content_b64':encoded(data)})['id']
    def confirmed(who,account_id,kind,payload):
        p=l.propose(c,who,account_id,kind,payload,REASON)
        result=l.review(c,chief,p['id'],p['version'],'confirm','Учебная независимая проверка документа')
        if result['state']!='confirmed':raise RuntimeError('Не подтверждён учебный факт')
        return result['event_ids'][0]
    def opening(who,account_id,booking_date,amount,ref):
        return confirmed(who,account_id,'opening',{'booking_date':booking_date,'amount':amount,'evidence_id':evidence(who,account_id,ref,'statement')})

    def import_one(who,account_id,rows,kind,ref,start,end,coverage):
        data={'schema_version':1,'rows':rows}
        # Explicit UTF-8 bytes and local synthetic input, no remote account identifiers.
        batch=r.create_import(c,who,{'account_id':account_id,'source_kind':kind,'format':'json','source_ref':ref,'source_version':1,'observed_at':today,'period_start':start,'period_end':end,'coverage':coverage,'content_b64':encoded(json.dumps(data,ensure_ascii=False))})
        if any(x['state']!='new' for x in batch['rows']):raise RuntimeError('Учебный импорт должен быть новым')
        selected=[x['id'] for x in batch['rows']]
        batch=r.import_action(c,who,batch['id'],{'version':batch['version'],'action':'submit','reason':REASON,'selected':selected,'duplicate_reasons':{},'excluded_reasons':{}})
        result=r.import_action(c,chief,batch['id'],{'version':batch['version'],'action':'confirm','reason':'Учебная независимая сверка'})
        if result['state']!='confirmed':raise RuntimeError('Не подтверждён локальный импорт')
        return result
    def bank_and_book(who,account_id,alias,key,booking_date,amount,direction,payer,purpose,start=None,end=None,coverage='partial'):
        row={'account_alias':alias,'bank_source':'Вымышленный локальный источник '+alias,'external_id':key,'booking_date':booking_date,'direction':direction,'amount':amount,'currency':'RUB','payer_ref':payer,'purpose':purpose}
        start=start or booking_date;end=end or booking_date
        b=import_one(who,account_id,[row],'statement',key+'-BANK',start,end,coverage)
        a=import_one(who,account_id,[row],'accounting_copy',key+'-BOOK',start,end,coverage)
        eid=b['rows'][0]['event_ids'][0]
        if direction=='credit' and not r.reconciled_event(c,chief,eid):raise RuntimeError('Нет точного учебного соответствия выписки и копии учёта')
        return eid,b,a
    def make_rule(who,account_id,kind,amount,level,ref,period_type):
        start=date.replace(day=1).isoformat();end=(date+dt.timedelta(days=365)).isoformat()
        draft=o.propose_rule(c,who,{'account_id':account_id,'kind':kind,'level':level,'rule_key':ref,'valid_from':start,'valid_to':end,'amount':amount,'period_type':period_type,'evidence_id':evidence(who,account_id,'RULE-'+ref,'decision'),'reason':'Только синтетическая методика v1, не нормативный тариф'})
        return o.review_rule(c,chief,draft['id'],draft['version'],'confirm','Учебное независимое утверждение методики')
    def charge(who,account_id,rule,org_id,ep,ref):
        return o.review_obligation(c,chief,o.propose_obligation(c,who,{'rule_id':rule['id'],'org_id':org_id,'episode':ep,'case_id':None,'case_version':None,'date':today,'due':(date+dt.timedelta(days=7)).isoformat(),'period':date.strftime('%Y-%m'),'reference':ref,'evidence_id':evidence(who,account_id,'CHARGE-'+ref,'decision'),'reason':'Учебное начисление на действующий эпизод'})['id'],1,'confirm','Учебное независимое утверждение начисления')
    def org_member(label):
        login=known(label)['login']
        row=c.execute('SELECT organization FROM member_accounts WHERE login=?',(login,)).fetchone()
        if not row:raise RuntimeError('Учебная организация отсутствует')
        id=row[0]
        ep=c.execute('SELECT episode,active FROM membership_current7 WHERE org_id=?',(id,)).fetchone()
        if not ep or not ep['active']:raise RuntimeError('Нет учебного действующего членства')
        payer=json.loads(c.execute('SELECT data FROM entries WHERE id=? AND registry=1',(id,)).fetchone()[0])['inn']
        return id,ep['episode'],payer

    with l.atomic(c,'part11_seed'):
        operator,other,case_operator,chief,deputy=(account(name,role) for name,role in LABELS.items())
        president=known('Президент')
        vv=l.seed_account(c,'VV',VV);odo=l.seed_account(c,'ODO',ODO)
        op_a=l.seed_account(c,'OPERATING',OP_A);op_b=l.seed_account(c,'OPERATING',OP_B)
        scope(operator,(vv,op_a),'f11-person-operator-a')
        scope(other,(odo,op_b),'f11-person-operator-b')
        scope(case_operator,(vv,odo,op_a),'f11-person-case-operator')
        scope(chief,(vv,odo,op_a,op_b),'f11-person-chief')
        scope(deputy,(op_a,op_b),'f11-person-deputy')
        for fund in ('VV','ODO'):
            l.seed_scope(c,president['login'],president['role'],'fund',fund,end=scope_end,person_key='f11-person-chair',issuer='Учебный отдельный мандат председателя',reason='Только учебное утверждение итогового ежемесячного акта; не право изменять банковские факты')
        # Opening balance is a separate approved opening; period bank facts are
        # imported independently from accounting copies. One pending fund act
        # is deliberately left for the chair's interactive exercise.
        opening(operator,vv,(start_prev-dt.timedelta(days=1)).isoformat(),'1000.00','VV-OPEN-TRAINING')
        _,bank,book=bank_and_book(operator,vv,VV,'FIN11-VV-RECEIPT',start_prev.isoformat(),'125.50','credit',None,'Учебное поступление ВВ, не распределено',start_prev.isoformat(),end_prev.isoformat(),'full')
        rec=r.create_reconciliation(c,operator,{'account_id':vv,'period':period_prev,'coverage':'full','bank_opening':'1000.00','accounting_opening':'1000.00','bank_closing':'1125.50','accounting_closing':'1125.50','bank_evidence_id':bank['evidence_id'],'accounting_evidence_id':book['evidence_id'],'bank_import_id':bank['id'],'accounting_import_id':book['id'],'reason':'Учебный месячный акт по ВВ'})
        rec=r.reconciliation_action(c,operator,rec['id'],{'version':rec['version'],'action':'submit','reason':REASON})
        rec=r.reconciliation_action(c,chief,rec['id'],{'version':rec['version'],'action':'confirm','reason':'Операционная независимая учебная проверка'})
        act=r.create_fund_act(c,chief,{'fund':'VV','period':period_prev,'reconciliation_ids':[rec['id']],'reason':'Учебный сводный акт; ожидает отдельной отметки председателя'})
        if act['state']!='pending' or act['snapshot']['cash_balance_cents']!=112550:raise RuntimeError('Неверный учебный сводный акт ВВ')
        # Start of past synthetic period, not an instruction to place or issue money.
        opening(other,odo,'2025-01-01','1000.00','ODO-OPEN-HISTORICAL')
        for who,id,ref in ((operator,op_a,'OP-A-OPEN'),(other,op_b,'OP-B-OPEN')):
            opening(who,id,(date.replace(day=1)-dt.timedelta(days=1)).isoformat(),'0.00',ref)
        # Separate current contributions for two existing member organizations.
        a,ae,ain=org_member('Член А');b,be,bin=org_member('Член Б')
        ra=make_rule(deputy,op_a,'dues','100.00',None,'TRAIN-DUES-A','month')
        rb=make_rule(deputy,op_b,'dues','160.00',None,'TRAIN-DUES-B','month')
        oa=charge(deputy,op_a,ra,a,ae,'FIN11-DUES-A')
        charge(deputy,op_b,rb,b,be,'FIN11-DUES-B')
        ev,_,_=bank_and_book(operator,op_a,OP_A,'FIN11-OPERATING-A',today,'70.00','credit',ain,'FIN11-DUES-A')
        p=o.propose_allocation(c,deputy,{'event_id':ev,'obligation_id':oa['id'],'amount':'40.00','reason':'Учебное ручное распределение части поступления'})
        o.review_allocation(c,chief,p['id'],p['version'],'confirm','Учебная независимая проверка распределения')
        ma=o.propose_member_act(c,deputy,{'account_id':op_a,'org_id':a,'episode':ae,'as_of':today,'evidence_id':evidence(deputy,op_a,'MEMBER-A-ACT','reconciliation'),'reason':'Учебная сверка собственного расчёта'})
        o.review_member_act(c,chief,ma['id'],ma['version'],'confirm','Учебное независимое подтверждение акта, не признание долга')
        # Ready-to-use synthetic method for future actual admission workflow;
        # no case payment, charge, decision or aggregate marker fabricated here.
        make_rule(case_operator,op_a,'entry_fee','100.00',None,'TRAIN-ENTRY','once')
        for level in (1,2):
            make_rule(case_operator,vv,'vv',f'{level*100}.00',level,'TRAIN-VV-'+str(level),'once')
            make_rule(case_operator,odo,'odo',f'{level*100}.00',level,'TRAIN-ODO-'+str(level),'once')
        if has_table(c,'f11_loans'):
            seed_history(c,other,chief,odo,bank_and_book,evidence,end_prev, date)
    return list(credentials)+new

def seed_history(c,operator,chief,odo,bank_and_book,evidence,receipt_date,date):
    """Only historical synthetic loan and evidence, no issuing workflow."""
    import finance11_loans as loans,organization,membership7_access,part2_launch
    # A and B started membership 2026-01-01; altering them to justify a
    # historical loan would falsify their history. Use a distinct synthetic
    # legacy organization with no member account or cross-assignment.
    inn=part2_launch.checksum_inn('000000009');ogrn=part2_launch.checksum_ogrn('000000000009')
    org=organization.seed(c,BORROWER,{'registry_number':'DEMO-FIN11-HIST-C','inn':inn,'ogrn':ogrn,'subject_type':'organization','short_name':'Учебный исторический заёмщик В','member_status':'Действующий','member_since':'2024-01-01','member_decision':'УЧЕБНОЕ-ИСТОРИЧЕСКОЕ-ОСНОВАНИЕ-В','level_vv':1,'level_odo':1,'source':'Вымышленная локальная исходная историческая карточка части 11','external_id':'FIN11-HIST-BORROWER-C','quality':'подтверждено'})
    # This trusted prior-episode seed is the same bootstrap used by Part7 for
    # known fictitious profiles; it creates explicit dated membership history.
    membership7_access.seed_existing(c)
    ep=membership7_access.current(c,org)
    if not ep or ep['effective_date']!='2024-01-01':raise RuntimeError('Нет исходного исторического учебного эпизода')
    historical='2025-01-15';maturity=(date+dt.timedelta(days=365)).isoformat()
    debit,_,_=bank_and_book(operator,odo,ODO,'FIN11-HIST-LOAN-DEBIT',historical,'100.00','debit',inn,'Вымышленное отражение ранее выданного займа, не выдача')
    credit,_,_=bank_and_book(operator,odo,ODO,'FIN11-HIST-LOAN-REPAY',receipt_date.isoformat(),'40.00','credit',inn,'Учебное подтверждённое историческое погашение тела')
    contract=evidence(operator,odo,'HIST-LOAN-CONTRACT','loan_document')
    decision=evidence(operator,odo,'HIST-LOAN-DECISION','decision')
    q=loans.create_loan(c,operator,{'account_id':odo,'org_id':org,'episode':ep['episode'],'contract_number':'SYNTH-FIN11-HIST-LOAN','contract_date':'2025-01-10','issued_at':historical,'principal':'100.00','maturity_date':maturity,'disbursement_event_id':debit,'contract_evidence_id':contract,'decision_evidence_id':decision,'payer_ref':inn,'interest_basis':'Вымышленный исторический договор, учебная версия 1','schedule':[{'slot_key':'S1','due_at':'2025-12-31','principal_due':'60.00','interest_due':'10.00'},{'slot_key':'S2','due_at':maturity,'principal_due':'40.00','interest_due':None}],'reason':'Историческое учебное наблюдение; не новая выдача'})
    q=loans.review(c,chief,'loan',q['id'],{'version':q['version'],'action':'confirm','reason':'Учебная независимая проверка исторических документов'})
    p=loans.create_allocation(c,operator,{'loan_id':q['id'],'terms_id':q['terms']['id'],'slot_key':'S1','event_id':credit,'component':'principal','amount':'40.00','evidence_id':evidence(operator,odo,'HIST-LOAN-REPAY-PROOF','loan_document'),'reason':'Учебное ручное распределение погашения тела'})
    loans.review(c,chief,'allocation',p['id'],{'version':p['version'],'action':'confirm','reason':'Учебная независимая проверка исторического погашения'})
    s=loans.create_security(c,operator,{'account_id':odo,'security_key':'SYNTH-FIN11-PLEDGE','kind':'pledge','document_evidence_id':evidence(operator,odo,'HIST-LOAN-PLEDGE','loan_document'),'limit':'90.00','expires_at':maturity,'valuation':None,'valuation_date':None,'valuation_valid_until':None,'quality':'unknown','responsible_login':operator['login'],'links':[{'loan_id':q['id'],'limit':'90.00'}],'reason':'Учебная карточка документированного залога; оценка неизвестна'})
    loans.review(c,chief,'security',s['id'],{'version':s['version'],'action':'confirm','reason':'Учебная независимая проверка обеспечения'})
