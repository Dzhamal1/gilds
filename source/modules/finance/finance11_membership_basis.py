"""Документированное основание учебных взносов в деле членства.
Привязка к точному решению, сроку, методике и комплекту доказательств.
Здесь только проверка, без утверждения заявления и без начисления средств.
"""
import datetime as dt,hashlib,json
import finance11_ledger as ledger
from organization import fail,j

# Целостность решения вычисляется из его версии, а не изменяемой подписи UI.
def digest(o):return hashlib.sha256(j(o).encode('utf-8')).hexdigest()
def table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def day(v):return ledger.day(v)
def ident(v):return ledger.ident(v)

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
    # Учебный календарь Пн–Пт не заменяет юридически утверждённый календарь
    # и не подменяет документированное продление срока.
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
    # После финансового подтверждения срок дела относится к регистрации.
    # Подписанный срок оплаты по-прежнему определяется уведомлением и продлением.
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
