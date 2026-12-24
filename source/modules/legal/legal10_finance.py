"""Граница юридического дела с финансами Part11: снимки, но не операции.

Пакет отделяет наблюдаемую сумму от подтверждённого основания. Юрист получает
только разрешённую сводку, а не доступ к банковским данным и платежам.
"""
import datetime as dt
import json
from legal10_common import atomic, cents, day, exact, hashobj, ident, table, today, txt
from legal10_access import covers, live, org_exists, root_live
from organization import Reject, fail, j, now

# Хэш актуальности связывает снимок со всеми неизменяемыми фактами счёта.
# Сырые банковские поля не попадают в юридическую карточку.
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
 # Не додумываем прошлые периоды: останавливаемся при первом пробеле.
 n=0
 while d<=last:
  n+=1
  if n>60 or rec.coverage(c,u,account,d.isoformat())['coverage']!='verified':return False
  d=(d+dt.timedelta(days=32)).replace(day=1)
 return True
def has_unallocated_receipt(c,u,account,start,end,payer,reference=None):
 import finance11_ledger as l,finance11_obligations as ob,finance11_loans as loans
 # Сначала точная профильная выборка. Пакетные адаптеры принимают только
 # ID уже разрешённых активных поступлений; отменённые/переводы не считаем.
 credits=[e for e in l.effective_events_for(c,u,account,start=start,end=end)
          if e['kind']=='movement' and e['direction']=='credit' and e['transfer_id'] is None
          and (e['payer_ref'] in (None,'',payer) or reference is not None and e['purpose']==reference)]
 if not credits:return False
 ids=[e['id'] for e in credits]
 obligations=ob.active_allocated_cents_map(c,ids);loan_amounts=loans.active_loan_allocated_map(c,ids)
 return any(e['amount_cents']>obligations.get(e['id'],0)+loan_amounts.get(e['id'],0) for e in credits)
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
   # Только точные зафиксированные факты, без банковских реквизитов.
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

