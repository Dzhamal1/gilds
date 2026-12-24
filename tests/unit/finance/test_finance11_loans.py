"""Synthetic historical observations only. No real bank/loan issuance."""
import base64,datetime as dt,importlib,importlib.util,sqlite3,unittest
from organization import Reject
TODAY=dt.datetime.now(dt.timezone.utc).date().isoformat()
ISSUED='2025-01-15'
class LoanTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(importlib.util.find_spec('finance11_loans'),'Historical loans module missing')
  self.m=importlib.import_module('finance11_loans');self.l=importlib.import_module('finance11_ledger');self.o=importlib.import_module('finance11_obligations')
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,active INTEGER NOT NULL)')
  self.roles={'operator':'finance_operator','chief':'finance_chief','same-person':'finance_chief','other':'finance_operator','president':'president','uit':'uit','member':'member'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items())
  self.c.execute('CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INTEGER NOT NULL,title TEXT NOT NULL,data TEXT NOT NULL)')
  self.c.executemany('INSERT INTO entries VALUES(?,?,?,?)',[(1,1,'Учебный член А','{"inn":"1234567894","quality":"подтверждено"}'),(2,1,'Учебный член Б','{"inn":"1111111117","quality":"подтверждено"}')])
  self.c.execute('CREATE TABLE membership_episode_events7(id INTEGER PRIMARY KEY,org_id INTEGER,episode INTEGER,active INTEGER,version INTEGER,effective_date TEXT)')
  self.c.executemany('INSERT INTO membership_episode_events7 VALUES(?,?,?,?,?,?)',[(1,1,1,1,1,'2024-01-01'),(2,2,1,1,1,'2024-01-01')])
  self.c.execute('CREATE TABLE membership_current7(org_id INTEGER PRIMARY KEY,episode INTEGER,active INTEGER,effective_date TEXT)');self.c.execute("INSERT INTO membership_current7 VALUES(1,1,1,'2024-01-01')")
  self.c.execute('CREATE TABLE membership_exit_orders7(org_id INTEGER,episode INTEGER,effective_date TEXT)')
  self.l.init_schema(self.c);self.o.init_schema(self.c);self.m.init_schema(self.c)
  self.odo=self.l.seed_account(self.c,'ODO','Учебный ОДО');self.other=self.l.seed_account(self.c,'ODO','Учебный ОДО Б');self.vv=self.l.seed_account(self.c,'VV','Учебный ВВ')
  for login in ('operator','chief','same-person'):
   for account in (self.odo,self.vv):self.l.seed_scope(self.c,login,self.roles[login],'account',account,person_key='person-operator' if login=='same-person' else 'person-'+login)
  self.l.seed_scope(self.c,'other','finance_operator','account',self.other,person_key='person-other');self.proofs=0
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def u(self,who):return {'login':who,'role':self.roles[who]}
 def reject(self,code,fn,*a,**kw):
  with self.assertRaises(Reject) as e:fn(*a,**kw)
  self.assertEqual(e.exception.status,code)
 def proof(self,kind='loan_document',account=None,who='operator'):
  self.proofs+=1;ref='SYNTH-'+str(self.proofs)
  return self.l.create_evidence(self.c,self.u(who),account or self.odo,{'source_kind':kind,'source_ref':ref,'source_version':1,'observed_at':TODAY,'content_b64':base64.b64encode(('synthetic '+ref).encode()).decode()})['id']
 def movement(self,direction='credit',amount='100.00',date='2026-01-01',account=None,payer='1234567894',who='operator'):
  account=account or self.odo;proof=self.proof('statement',account,who)
  p=self.l.propose(self.c,self.u(who),account,'movement',{'booking_date':date,'direction':direction,'amount':amount,'bank_source':'Учебный банк','external_id':'TX-'+str(self.proofs),'payer_ref':payer,'purpose':'Учебное наблюдение','evidence_id':proof},'Учебный факт')
  return self.l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Учебная проверка')['event_ids'][0]
 def loan(self,**kw):
  proof=self.proof();decision=self.proof('decision');eid=self.movement('debit','100.00',ISSUED)
  payload={'account_id':self.odo,'org_id':1,'episode':1,'contract_number':'SYNTH-LOAN','contract_date':'2025-01-10','issued_at':ISSUED,'principal':'100.00','maturity_date':'2027-01-01','disbursement_event_id':eid,'contract_evidence_id':proof,'decision_evidence_id':decision,'payer_ref':'1234567894','interest_basis':'Учебный договор, версия 1','schedule':[{'slot_key':'S1','due_at':'2025-12-31','principal_due':'60.00','interest_due':'10.00'},{'slot_key':'S2','due_at':'2027-01-01','principal_due':'40.00','interest_due':None}],'reason':'Ранее наблюдённый учебный договор'}|kw
  return self.m.create_loan(self.c,self.u('operator'),payload)
 def confirm(self,entity,row,who='chief',action='confirm'):
  return self.m.review(self.c,self.u(who),entity,row['id'],{'version':row['version'],'action':action,'reason':'Учебное независимое решение'})
 def allocate(self,loan,event,component='principal',slot='S1',amount='40.00',**kw):
  return self.m.create_allocation(self.c,self.u('operator'),{'loan_id':loan['id'],'terms_id':loan['terms']['id'],'slot_key':slot,'event_id':event,'component':component,'amount':amount,'evidence_id':self.proof(),'reason':'Учебное распределение'}|kw)
 def test_loan_search_unicode_literal_and_scope(self):
  matched=self.loan(contract_number='Договор-Учебный %_')
  self.loan(contract_number='Договор-Учебный АБ')
  query={'q':'договор-учебный %_','limit':1}
  result=self.m.list_items(self.c,self.u('operator'),'loan',query)
  self.assertEqual((result['total'],[x['id'] for x in result['items']]),(1,[matched['id']]))
  self.assertEqual(self.m.list_items(self.c,self.u('other'),'loan',query)['total'],0)
  self.assertEqual(self.m.list_items(self.c,self.u('uit'),'loan',query)['total'],0)
 def test_historical_only_and_independent(self):
  q=self.loan();self.assertEqual(q['state'],'pending');self.assertEqual(q['local_only'],True)
  self.reject(403,self.confirm,'loan',q,'same-person');self.reject(403,self.confirm,'loan',q,'operator');self.reject(403,self.confirm,'loan',q,'president')
  r=self.confirm('loan',q);self.assertEqual(r['state'],'confirmed');self.assertTrue(self.m.has_loan_event_reference(self.c,r['disbursement_event_id']))
  self.assertEqual(r['summary']['principal_recorded_outstanding_cents'],10000);self.assertIsNone(r['summary']['interest_due_cents'])
  self.reject(409,self.loan,issued_at='2026-01-01')
  self.reject(409,self.loan,episode=2)
  self.reject(409,self.loan,account_id=self.vv)
 def test_historical_borrower_must_match_canonical_inn_on_create_and_review(self):
  # Both organizations have historical episodes; the debit counterparty is A.
  self.reject(409,self.loan,org_id=2)
  q=self.loan();self.assertEqual(q['payer_ref'],'1234567894')
  # If canonical registry data changes before independent approval, the pending
  # observation cannot silently bind a different borrower.
  self.c.execute("UPDATE entries SET data=? WHERE id=1",('{"inn":"1111111117","quality":"подтверждено"}',))
  self.reject(409,self.confirm,'loan',q)
  self.c.execute("UPDATE entries SET data=? WHERE id=1",('{"inn":"1234567894","quality":"подтверждено"}',))
  self.assertEqual(self.confirm('loan',q)['state'],'confirmed')
 def test_effective_exit_order_denies_historical_issue_even_with_stale_active_episode(self):
  self.c.execute("INSERT INTO membership_exit_orders7 VALUES(1,1,'2024-12-01')")
  self.reject(409,self.loan)
  self.c.execute("DELETE FROM membership_exit_orders7")
  q=self.loan()
  # A newly recorded historical exit must be checked again at approval.
  self.c.execute("INSERT INTO membership_exit_orders7 VALUES(1,1,'2024-12-01')")
  self.reject(409,self.confirm,'loan',q)
  self.assertEqual(self.m.loan_detail(self.c,self.u('chief'),q['id'])['state'],'pending')
 def test_scope_and_technical_projection(self):
  q=self.confirm('loan',self.loan())
  self.reject(404,self.m.loan_detail,self.c,self.u('other'),q['id']);self.reject(404,self.m.loan_detail,self.c,self.u('member'),q['id'])
  tech=self.m.loan_detail(self.c,self.u('uit'),q['id']);self.assertNotIn('terms',tech);self.assertNotIn('principal_cents',tech);self.assertNotIn('org_id',tech)
  self.assertEqual(self.m.loan_detail(self.c,self.u('president'),q['id'])['summary']['principal_recorded_outstanding_cents'],10000)
 def test_explicit_partial_principal_interest_and_limit(self):
  loan=self.confirm('loan',self.loan());e=self.movement(amount='80.00')
  p=self.allocate(loan,e,amount='60.00');self.assertEqual(self.m.active_loan_allocated(self.c,e),0)
  self.confirm('allocation',p);i=self.allocate(loan,e,component='interest',amount='10.00');self.confirm('allocation',i)
  self.assertEqual(self.m.active_loan_allocated(self.c,e),7000)
  self.reject(409,self.allocate,loan,e,slot='S2',amount='11.00')
  self.reject(409,self.allocate,loan,e,component='interest',slot='S2',amount='1.00')
  d=self.m.loan_detail(self.c,self.u('chief'),loan['id']);self.assertEqual(d['summary']['principal_paid_cents'],6000);self.assertEqual(d['summary']['interest_paid_cents'],1000);self.assertEqual(d['summary']['principal_recorded_outstanding_cents'],4000)
  self.assertIsNone(d['summary']['confirmed_overdue_cents'])
 def test_wrong_payer_or_other_account_and_reversal(self):
  loan=self.confirm('loan',self.loan());wrong=self.movement(amount='40.00',payer='1111111117');self.reject(409,self.allocate,loan,wrong)
  vv=self.movement(amount='40.00',account=self.vv);self.reject(409,self.allocate,loan,vv)
  receipt=self.movement(amount='40.00');a=self.confirm('allocation',self.allocate(loan,receipt))
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.odo,'reversal',{'event_id':receipt,'booking_date':TODAY,'evidence_id':self.proof()},'Не отменять распределённое')
  z=self.m.reverse_allocation(self.c,self.u('operator'),a['id'],{'version':a['version'],'evidence_id':self.proof(),'reason':'Учебное исправление распределения'})
  self.confirm('allocation',z);self.assertEqual(self.m.active_loan_allocated(self.c,receipt),0)
 def test_terms_amendment_preserves_paid_slots_and_no_principal_increase(self):
  loan=self.confirm('loan',self.loan());e=self.movement(amount='40.00');self.confirm('allocation',self.allocate(loan,e))
  base={'base_terms_id':loan['terms']['id'],'maturity_date':'2027-01-01','effective_from':'2026-01-01','interest_basis':'Учебное допсоглашение','evidence_id':self.proof(),'reason':'Учебная версия','schedule':[{'slot_key':'S1','due_at':'2025-12-31','principal_due':'30.00','interest_due':'10.00'},{'slot_key':'S2','due_at':'2027-01-01','principal_due':'70.00','interest_due':'5.00'}]}
  self.reject(409,self.m.create_terms,self.c,self.u('operator'),loan['id'],base)
  base['schedule'][0]['principal_due']='60.00';base['schedule'][1]['principal_due']='40.00'
  t=self.m.create_terms(self.c,self.u('operator'),loan['id'],base);self.confirm('terms',t)
  d=self.m.loan_detail(self.c,self.u('chief'),loan['id']);self.assertEqual(d['terms']['terms_version'],2);self.assertEqual(d['summary']['principal_paid_cents'],4000);self.assertEqual(d['summary']['interest_due_cents'],1500)
 def test_security_not_cash_handoff_local(self):
  loan=self.confirm('loan',self.loan())
  req={'account_id':self.odo,'security_key':'SYNTH-COLLATERAL','kind':'pledge','document_evidence_id':self.proof(),'limit':'90.00','expires_at':'2027-01-01','valuation':None,'valuation_date':None,'valuation_valid_until':None,'quality':'unknown','responsible_login':'operator','links':[{'loan_id':loan['id'],'limit':'90.00'}],'reason':'Учебное обеспечение'}
  q=self.m.create_security(self.c,self.u('operator'),req);q=self.confirm('security',q)
  self.assertIsNone(q['valuation_cents']);self.assertNotIn('cash_balance_cents',q)
  self.reject(409,self.m.create_security,self.c,self.u('operator'),req|{'security_key':'OTHER','links':[{'loan_id':loan['id'],'limit':'91.00'}]})
  h=self.m.create_handoff(self.c,self.u('operator'),loan['id'],{'evidence_id':self.proof('decision'),'reason':'Учебное основание передачи юристу'})
  h=self.confirm('handoff',h);self.assertEqual(h['state'],'ready');self.assertIsNone(h['sent_at']);self.assertFalse(h['sanction_created'])
 def test_placement_observation_separate_from_fund_cash(self):
  event=self.movement('debit','100.00','2025-12-01',account=self.vv,payer='BANK-A')
  q=self.m.create_placement(self.c,self.u('operator'),{'account_id':self.vv,'contract_number':'SYNTH-DEPOSIT','placed_at':'2025-12-01','maturity_date':'2027-01-01','nominal':'100.00','planned_interest':'5.00','interest_basis':'Учебный договор','debit_event_id':event,'contract_evidence_id':self.proof(account=self.vv),'decision_evidence_id':self.proof('decision',self.vv),'payer_ref':'BANK-A','reason':'Учебное наблюдение'})
  r=self.confirm('placement',q);self.assertEqual(r['state'],'confirmed');self.assertTrue(self.m.has_loan_event_reference(self.c,event))
  self.assertEqual(r['summary']['nominal_recorded_outstanding_cents'],10000);self.assertNotIn('cash_balance_cents',r['summary'])
  receipt=self.movement(amount='105.00',account=self.vv,payer='BANK-A')
  a=self.m.create_allocation(self.c,self.u('operator'),{'placement_id':r['id'],'event_id':receipt,'component':'principal','amount':'100.00','evidence_id':self.proof(account=self.vv),'reason':'Учебный возврат'})
  self.confirm('allocation',a);i=self.m.create_allocation(self.c,self.u('operator'),{'placement_id':r['id'],'event_id':receipt,'component':'interest','amount':'5.00','evidence_id':self.proof(account=self.vv),'reason':'Учебные проценты'});self.confirm('allocation',i)
  self.assertEqual(self.m.active_loan_allocated(self.c,receipt),10500);self.assertEqual(self.m.placement_detail(self.c,self.u('chief'),r['id'])['summary']['nominal_recorded_outstanding_cents'],0)
 def test_actual_debit_guard_and_documentary_void_not_legal_cancel(self):
  loan=self.confirm('loan',self.loan());event=loan['disbursement_event_id'];p={'event_id':event,'booking_date':TODAY,'evidence_id':self.proof()}
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.odo,'reversal',p,'Учебное исправление')
  q=self.m.create_void(self.c,self.u('operator'),'loan',loan['id'],{'evidence_id':self.proof('decision'),'reason':'Ошибочная карточка наблюдения'})
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.odo,'reversal',p,'Не до утверждения')
  v=self.confirm('void',q);self.assertFalse(v['legal_debt_cancelled']);self.assertFalse(self.m.has_loan_event_reference(self.c,event))
  self.assertEqual(self.m.loan_detail(self.c,self.u('chief'),loan['id'])['state'],'voided')
  self.assertEqual(self.l.propose(self.c,self.u('operator'),self.odo,'reversal',p,'Учебное исправление')['state'],'pending')
 def test_actual_cross_t3_t4_conservation(self):
  loan=self.confirm('loan',self.loan());ev=self.movement(amount='100.00',date=TODAY)
  rule=self.o.propose_rule(self.c,self.u('operator'),{'account_id':self.odo,'kind':'replenish_odo','level':None,'rule_key':'SYNTH-REPLENISH','valid_from':TODAY,'valid_to':TODAY,'amount':'100.00','period_type':'once','evidence_id':self.proof('decision'),'reason':'Учебное основание'})
  rule=self.o.review_rule(self.c,self.u('chief'),rule['id'],1,'confirm','Учебная проверка')
  ob=self.o.propose_obligation(self.c,self.u('operator'),{'rule_id':rule['id'],'org_id':1,'episode':1,'case_id':None,'case_version':None,'date':TODAY,'due':TODAY,'period':'once','reference':'Учебное наблюдение','evidence_id':self.proof('decision'),'reason':'Учебное начисление'})
  ob=self.o.review_obligation(self.c,self.u('chief'),ob['id'],1,'confirm','Учебная проверка')
  q=self.o.propose_allocation(self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'60.00','reason':'Учебная аллокация'})
  self.o.review_allocation(self.c,self.u('chief'),q['id'],1,'confirm','Учебная проверка')
  self.assertEqual(self.o.active_allocated_cents(self.c,ev),6000)
  self.reject(409,self.allocate,loan,ev,amount='50.00')
  self.confirm('allocation',self.allocate(loan,ev,amount='40.00'))
  self.assertEqual(self.m.active_loan_allocated(self.c,ev),4000)
  self.assertEqual(self.o.active_allocated_cents_map(self.c,[ev,987654]),{ev:6000})
  self.assertEqual(self.m.active_loan_allocated_map(self.c,[ev,987654]),{ev:4000})
  self.reject(409,self.o.propose_allocation,self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'1.00','reason':'Не сверх остатка'})
 def test_two_pending_allocations_recheck_same_receipt(self):
  loan=self.confirm('loan',self.loan());ev=self.movement(amount='40.00')
  a=self.allocate(loan,ev,amount='30.00');b=self.allocate(loan,ev,slot='S2',amount='30.00')
  self.confirm('allocation',a);self.reject(409,self.confirm,'allocation',b);self.assertEqual(self.m.active_loan_allocated(self.c,ev),3000)
 def test_loan_list_scoped_and_child_queues(self):
  loan=self.confirm('loan',self.loan());ev=self.movement(amount='40.00');p=self.allocate(loan,ev)
  code,data=self.m.get(self.c,self.u('chief'),'/api/finance11/loan-allocations',{'state':'pending'});self.assertEqual(code,200);self.assertEqual(data['items'][0]['id'],p['id'])
  code,data=self.m.get(self.c,self.u('operator'),'/api/finance11/loans',{});self.assertEqual(code,200);self.assertEqual(data['items'][0]['summary']['principal_recorded_outstanding_cents'],10000)
  code,data=self.m.get(self.c,self.u('uit'),'/api/finance11/loans',{});self.assertEqual(code,200);self.assertNotIn('summary',data['items'][0]);self.assertNotIn('org_id',data['items'][0])
  self.assertEqual(self.m.get(self.c,self.u('other'),'/api/finance11/loans',{})[1]['total'],0)
  self.assertEqual(self.m.get(self.c,self.u('other'),'/api/finance11/loans/'+str(loan['id']),{})[0],404)
  self.assertEqual(self.m.post(self.c,self.u('uit'),'/api/finance11/loan-allocations/'+str(p['id'])+'/action',{'version':1,'action':'confirm','reason':'Нет права'})[0],403)
 def test_revoked_author_capability_not_confirmable(self):
  q=self.loan();self.assertTrue(self.m.loan_detail(self.c,self.u('chief'),q['id'])['capabilities']['confirm'])
  self.c.execute("UPDATE accounts SET active=0 WHERE login='operator'")
  caps=self.m.loan_detail(self.c,self.u('chief'),q['id'])['capabilities'];self.assertFalse(caps['confirm']);self.assertTrue(caps['return'])
  self.reject(409,self.confirm,'loan',q)
 def test_reversed_disbursement_before_approval_and_schedule_insert_guard(self):
  q=self.loan();event=q['disbursement_event_id'];p=self.l.propose(self.c,self.u('operator'),self.odo,'reversal',{'event_id':event,'booking_date':TODAY,'evidence_id':self.proof()},'Учебное исправление')
  self.l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Учебная проверка')
  self.reject(409,self.confirm,'loan',q);self.assertEqual(self.m.loan_detail(self.c,self.u('chief'),q['id'])['state'],'pending')
  r=self.confirm('loan',self.loan(contract_number='OTHER'))
  with self.assertRaises(sqlite3.IntegrityError):
   self.c.execute("INSERT INTO f11_loan_schedule(terms_id,slot_key,due_at,principal_due_cents,interest_due_cents) VALUES(?, 'EXTRA', '2027-01-01', 100, 0)",(r['terms']['id'],))
 def test_handoff_stale_after_receipt_and_distinct_proof_snapshot(self):
  loan=self.confirm('loan',self.loan());h=self.m.create_handoff(self.c,self.u('operator'),loan['id'],{'evidence_id':self.proof('decision'),'reason':'Локальный пакет'})
  self.assertTrue(h['snapshot']['evidence_refs']);self.assertTrue(all('sha256' in e and 'source_version' in e and 'content' not in e for e in h['snapshot']['evidence_refs']))
  e=self.movement(amount='40.00');self.confirm('allocation',self.allocate(loan,e))
  self.reject(409,self.confirm,'handoff',h);self.assertEqual(self.m.handoff_detail(self.c,self.u('chief'),h['id'])['state'],'pending')
 def test_duplicate_collateral_proof_same_limit_not_double_count(self):
  loan=self.confirm('loan',self.loan());doc=self.proof()
  req={'account_id':self.odo,'security_key':'SYNTH-ONE','kind':'pledge','document_evidence_id':doc,'limit':'90.00','expires_at':None,'valuation':None,'valuation_date':None,'valuation_valid_until':None,'quality':'unknown','responsible_login':'operator','links':[{'loan_id':loan['id'],'limit':'90.00'}],'reason':'Учебное обеспечение'}
  q=self.confirm('security',self.m.create_security(self.c,self.u('operator'),req))
  self.reject(409,self.m.create_security,self.c,self.u('operator'),req|{'security_key':'SYNTH-DUPLICATE'})
  with self.assertRaises(sqlite3.IntegrityError):self.c.execute('INSERT INTO f11_loan_security_links VALUES(?,?,?)',(q['id'],loan['id'],100))
 def test_as_of_before_issue_does_not_make_outstanding(self):
  loan=self.confirm('loan',self.loan());r=self.m.loan_detail(self.c,self.u('chief'),loan['id'],'2024-12-31')
  self.assertEqual(r['summary']['status'],'not_yet_observed');self.assertIsNone(r['summary']['principal_recorded_outstanding_cents'])
 def test_pending_plan_summary_same_in_list_and_detail(self):
  q=self.loan(schedule=[{'slot_key':'S1','due_at':'2027-01-01','principal_due':'100.00','interest_due':'5.00'}])
  self.assertEqual(q['summary']['interest_due_cents'],500)
  self.assertIsNone(q['summary']['principal_recorded_outstanding_cents'])
  r=self.m.get(self.c,self.u('chief'),'/api/finance11/loans',{})[1]['items'][0]
  self.assertEqual(r['summary']['interest_due_cents'],500)
  self.assertIsNone(r['summary']['principal_recorded_outstanding_cents'])
  event=self.movement('debit','100.00','2025-12-01',account=self.vv,payer='BANK-A')
  p=self.m.create_placement(self.c,self.u('operator'),{'account_id':self.vv,'contract_number':'SYNTH-DRAFT','placed_at':'2025-12-01','maturity_date':'2027-01-01','nominal':'100.00','planned_interest':'7.00','interest_basis':'Учебный договор','debit_event_id':event,'contract_evidence_id':self.proof(account=self.vv),'decision_evidence_id':self.proof('decision',self.vv),'payer_ref':'BANK-A','reason':'Учебное наблюдение'})
  self.assertEqual(p['summary']['planned_interest_cents'],700)
  r=self.m.get(self.c,self.u('chief'),'/api/finance11/placements',{})[1]['items'][0]
  self.assertEqual(r['summary']['planned_interest_cents'],700)
  self.assertIsNone(r['summary']['nominal_recorded_outstanding_cents'])
if __name__=='__main__':unittest.main()
