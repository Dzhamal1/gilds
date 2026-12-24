"""Contract tests for synthetic obligations, allocation and membership marker."""
import hashlib,base64,datetime as dt,importlib,sqlite3,unittest,json
from unittest.mock import patch
import finance11_ledger as l
from organization import Reject

TODAY=dt.datetime.now(dt.timezone.utc).date().isoformat()
FUTURE=(dt.date.fromisoformat(TODAY)+dt.timedelta(days=30)).isoformat()
def seven_weekdays(day):
 d=dt.date.fromisoformat(day);left=7
 while left:
  d+=dt.timedelta(days=1)
  if d.weekday()<5:left-=1
 return d.isoformat()
CASE_DUE=seven_weekdays(TODAY)

class ObligationsTests(unittest.TestCase):
 def setUp(self):
  self.o=importlib.import_module('finance11_obligations')
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  self.roles={'operator':'finance_operator','chief':'finance_chief','same':'finance_chief','deputy':'finance_deputy','other':'finance_operator','president':'president','uit':'uit'}
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,active INTEGER NOT NULL)')
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items());l.init_schema(self.c)
  self.c.execute('CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INTEGER,data TEXT)')
  self.c.execute('CREATE TABLE membership_current7(org_id INTEGER PRIMARY KEY,episode INTEGER,active INTEGER,effective_date TEXT)')
  self.c.execute('CREATE TABLE membership_exit_orders7(org_id INTEGER,episode INTEGER,effective_date TEXT)')
  self.c.execute('INSERT INTO entries VALUES(1,1,?)',(json.dumps({'inn':'TEST001'}),))
  self.c.execute('INSERT INTO membership_current7 VALUES(1,1,1,?)',(TODAY,))
  self.c.execute('CREATE TABLE membership_files7(id INTEGER PRIMARY KEY,case_id INTEGER,size INTEGER,sha256 TEXT,content BLOB)')
  self.c.execute('CREATE TABLE membership_cases7(id INTEGER PRIMARY KEY,version INTEGER,org_id INTEGER,kind TEXT,state TEXT,inn TEXT,levels TEXT,decision TEXT,deadline TEXT,notified_at TEXT,applicant_login TEXT)')
  self.vv=l.seed_account(self.c,'VV','Учебный ВВ');self.odo=l.seed_account(self.c,'ODO','Учебный ОДО');self.op=l.seed_account(self.c,'OPERATING','Учебный обычный')
  for who in ('operator','chief','same'):
   for fund in ('VV','ODO','OPERATING'):l.seed_scope(self.c,who,self.roles[who],'fund',fund,person_key='operator' if who=='same' else who)
  l.seed_scope(self.c,'deputy','finance_deputy','fund','OPERATING',person_key='deputy')
  l.seed_scope(self.c,'other','finance_operator','fund','ODO',person_key='other')
  self.o.init_schema(self.c)
  import finance11_reconcile as rec;rec.init_schema(self.c)
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def u(self,who):return {'login':who,'role':self.roles[who]}
 def evidence(self,acc,who='operator',ref='proof',kind='decision'):
  return l.create_evidence(self.c,self.u(who),acc,{'source_kind':kind,'source_ref':ref,'source_version':1,'observed_at':TODAY,'content_b64':base64.b64encode(('synthetic '+ref).encode()).decode()})['id']
 def reject(self,status,fn,*args,**kw):
  with self.assertRaises(Reject) as e:fn(*args,**kw)
  self.assertEqual(e.exception.status,status)
 def rule(self,kind='dues',acc=None,amount='100.00',who='operator',level=None):
  acc=acc or self.op
  row=self.o.propose_rule(self.c,self.u(who),{'account_id':acc,'kind':kind,'level':level,'rule_key':kind+str(level),'valid_from':TODAY,'valid_to':FUTURE,'amount':amount,'period_type':'month' if kind=='dues' else 'once','evidence_id':self.evidence(acc,who,ref='rule-'+kind),'reason':'Учебная методика'})
  return self.o.review_rule(self.c,self.u('chief'),row['id'],1,'confirm','Учебное подтверждение')
 def charge(self,rule,ref='INV-A',who='operator',case=None):
  d={'rule_id':rule['id'],'org_id':1 if case is None else None,'episode':1 if case is None else None,'case_id':case,'case_version':1 if case else None,'date':TODAY,'due':FUTURE if case is None else self.c.execute('SELECT deadline FROM membership_cases7 WHERE id=?',(case,)).fetchone()[0],'period':TODAY[:7] if case is None else 'once','reference':ref,'evidence_id':self.evidence(rule['account_id'],who,'charge-'+ref+'-'+str(rule['id'])),'reason':'Учебное начисление'}
  r=self.o.propose_obligation(self.c,self.u(who),d);return self.o.review_obligation(self.c,self.u('chief'),r['id'],1,'confirm','Проверено')
 def credit(self,acc,amount='100.00',payer='TEST001',purpose='INV-A',ref='BANK1'):
  proof=self.evidence(acc,ref=ref,kind='statement')
  p=l.propose(self.c,self.u('operator'),acc,'movement',{'booking_date':TODAY,'direction':'credit','amount':amount,'bank_source':'synthetic','external_id':ref,'payer_ref':payer,'purpose':purpose,'evidence_id':proof},'Учебный факт')
  return l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Проверено')['event_ids'][0]
 def allocate(self,event,ob,amount='100.00',who='operator'):
  p=self.o.propose_allocation(self.c,self.u(who),{'event_id':event,'obligation_id':ob['id'],'amount':amount,'reason':'Ручное распределение'})
  return self.o.review_allocation(self.c,self.u('chief'),p['id'],1,'confirm','Проверено')
 def test_partial_excess_and_exact_match(self):
  ob=self.charge(self.rule());ev=self.credit(self.op,'120.00')
  self.assertEqual(self.o.suggestions(self.c,self.u('operator'),ev)['quality'],'exact')
  self.allocate(ev,ob,'40.00');v=self.o.obligation_detail(self.c,self.u('chief'),ob['id'])
  self.assertEqual(v['paid_cents'],4000);self.assertEqual(v['remaining_cents'],6000)
  self.allocate(ev,ob,'60.00');v=self.o.obligation_detail(self.c,self.u('chief'),ob['id']);self.assertEqual(v['remaining_cents'],0)
  self.assertEqual(self.o.suggestions(self.c,self.u('operator'),ev)['unallocated_cents'],2000)
  self.reject(409,self.allocate,ev,ob,'0.01')
 def test_scope_and_wrong_fund_payer(self):
  ob=self.charge(self.rule());ev=self.credit(self.vv,'100.00')
  self.reject(409,self.o.propose_allocation,self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'100.00','reason':'bad'})
  ev2=self.credit(self.op,payer='OTHER',ref='BANK2');self.assertEqual(self.o.suggestions(self.c,self.u('operator'),ev2)['quality'],'conflict')
  self.reject(409,self.allocate,ev2,ob)
  self.reject(404,self.o.obligation_detail,self.c,self.u('other'),ob['id'])
 def test_independent_and_compensation(self):
  ob=self.charge(self.rule());ev=self.credit(self.op)
  p=self.o.propose_allocation(self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'100.00','reason':'manual'})
  self.reject(403,self.o.review_allocation,self.c,self.u('same'),p['id'],1,'confirm','bad')
  a=self.o.review_allocation(self.c,self.u('chief'),p['id'],1,'confirm','ok')
  self.assertTrue(self.o.has_active_allocation(self.c,ev))
  r=self.o.propose_reversal(self.c,self.u('operator'),{'allocation_id':a['id'],'evidence_id':self.evidence(self.op,ref='reversal'),'reason':'Учебная корректировка'})
  self.o.review_allocation(self.c,self.u('chief'),r['id'],1,'confirm','ok')
  self.assertFalse(self.o.has_active_allocation(self.c,ev))
  self.assertEqual(self.o.obligation_detail(self.c,self.u('chief'),ob['id'])['paid_cents'],0)

 def test_guard_separates_historical_debit_reference_from_credit_amount(self):
  import finance11_loans as loans
  with patch.object(loans,'active_loan_allocated',return_value=0),patch.object(loans,'has_loan_event_reference',return_value=True):
   self.assertEqual(self.o.loan_allocated(self.c,1),0)
   self.assertTrue(self.o.has_active_allocation(self.c,1))
 def test_ui_capabilities_are_live_scoped_and_independent(self):
  ob=self.charge(self.rule());ev=self.credit(self.op)
  p=self.o.propose_allocation(self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'100.00','reason':'manual'})
  path='/api/finance11/allocations/'+str(p['id'])
  def get(who):
   status,d=self.o.get(self.c,self.u(who),path,{})
   self.assertEqual(status,200)
   self.assertNotIn('actor_person',d)
   return d['capabilities']
  self.assertTrue(get('chief')['confirm']);self.assertTrue(get('chief')['return'])
  self.assertFalse(get('same')['confirm']);self.assertFalse(get('operator')['confirm'])
  self.c.execute("UPDATE accounts SET active=0 WHERE login='operator'")
  self.assertFalse(get('chief')['confirm']);self.assertTrue(get('chief')['return'])
  self.c.execute("UPDATE accounts SET active=1 WHERE login='operator'")
  self.o.review_allocation(self.c,self.u('chief'),p['id'],1,'confirm','ok')
  self.assertFalse(get('chief')['confirm']);self.assertTrue(get('operator')['reverse'])
  r=self.o.propose_reversal(self.c,self.u('operator'),{'allocation_id':p['id'],'evidence_id':self.evidence(self.op,ref='cap-reversal'),'reason':'correct'})
  self.assertFalse(get('operator')['reverse'])
  self.o.review_allocation(self.c,self.u('chief'),r['id'],1,'confirm','ok')
  self.assertFalse(get('operator')['reverse'])
  status,d=self.o.get(self.c,self.u('other'),path,{})
  self.assertEqual(status,404)
  self.assertNotIn('capabilities',d)
 def seed_case(self,level_odo=None):
  hashes={}
  for n,b in ((1,b'case proof'),(2,b'chair proof'),(3,b'secretary proof')):
   sha=hashlib.sha256(b).hexdigest();self.c.execute('INSERT INTO membership_files7 VALUES(?,?,?,?,?)',(n,1,len(b),sha,b));hashes[n]=sha
  decision={'outcome':'approve','decision_number':'CASE-1','decision_date':TODAY,'received_date':TODAY,'evidence_id':1,'sha256':hashes[1],'payment_requirements':{'entry_fee':'100.00','vv':'100.00'}|({'odo':'100.00'} if level_odo is not None else {}),'payment_methodology':'synthetic-v1','signatures':{'president':{'id':2,'sha256':hashes[2]},'council_secretary':{'id':3,'sha256':hashes[3]}}}
  self.c.execute("INSERT INTO membership_cases7 VALUES(1,1,NULL,'accept','notified','TEST001',?,?,?,?,'candidate')",(json.dumps({'level_vv':1,'level_odo':level_odo}),json.dumps(decision),CASE_DUE,TODAY))
 def test_level_delta_rule_and_marker_requires_only_changed_fund(self):
  self.seed_case();d=self.o.case_current(self.c,1)['decision'];d.update(payment_methodology='synthetic-delta-v1',payment_requirements={'odo':'200.00'},level_basis={'levels':{'level_vv':1,'level_odo':None}})
  due=(dt.date.fromisoformat(TODAY)+dt.timedelta(days=5)).isoformat()
  self.c.execute("UPDATE membership_cases7 SET kind='level_change',org_id=1,levels=?,decision=?,deadline=? WHERE id=1",(json.dumps({'level_vv':1,'level_odo':2}),json.dumps(d),due))
  ordinary=self.rule('odo',self.odo,amount='200.00',level=2)
  body={'account_id':self.odo,'kind':'odo','level':2,'prior_level':0,'basis_method':'synthetic-delta-v1','rule_key':'odo-delta-0-2','valid_from':TODAY,'valid_to':FUTURE,'amount':'200.00','period_type':'once','evidence_id':self.evidence(self.odo,ref='delta-rule'),'reason':'Учебное повышение'}
  self.reject(409,self.o.propose_rule,self.c,self.u('operator'),body|{'amount':'100.00'})
  q=self.o.propose_rule(self.c,self.u('operator'),body);delta=self.o.review_rule(self.c,self.u('chief'),q['id'],1,'confirm','ok')
  payload={'org_id':1,'episode':None,'case_id':1,'case_version':1,'date':TODAY,'due':due,'period':'once','reference':'CASE-1','evidence_id':self.evidence(self.odo,ref='delta-charge'),'reason':'Дополнительный взнос'}
  # The cross-module live history gate is tested in real CombinedMembership7Test.
  with patch('membership7.validate_signed_level_change',return_value=d['level_basis']):
   self.reject(409,self.o.propose_obligation,self.c,self.u('operator'),payload|{'rule_id':ordinary['id']})
   p=self.o.propose_obligation(self.c,self.u('operator'),payload|{'rule_id':delta['id']})
   ob=self.o.review_obligation(self.c,self.u('chief'),p['id'],1,'confirm','ok')
   ev=self.credit(self.odo,'200.00',purpose='CASE-1',ref='DELTA-PAY');self.allocate(ev,ob,'200.00')
   import finance11_reconcile as rec
   with patch.object(rec,'reconciled_event',lambda c,u,id:{'event_id':id,'match_id':id},create=True):
    p=self.o.propose_marker(self.c,self.u('operator'),{'case_id':1,'case_version':1,'reason':'Учебно'})
    self.o.review_marker(self.c,self.u('chief'),p['id'],1,'confirm','ok')
    m=self.o.marker_snapshot(self.c,1,1);self.assertEqual(m['signed_payment_requirements_cents'],{'odo':20000});self.assertEqual(m['payment_deadline'],due)
 def test_marker_rejects_smaller_rule_than_signed_decision(self):
  self.seed_case()
  fee=self.rule('entry_fee',self.op,amount='1.00')
  vv=self.rule('vv',self.vv,amount='100.00',level=1)
  # An approved internal method is not the signed decision's amount.
  # Until the marker gate was fixed these fully allocated but insufficient
  # charges were erroneously enough.
  self.reject(409,self.charge,fee,'CASE-1',case=1)
  with patch.object(self.o,'validate_case_amount',lambda *args:None):
   obs=[self.charge(fee,'CASE-1',case=1),self.charge(vv,'CASE-1',case=1)]
   evs=[self.credit(self.op,'1.00',purpose='CASE-1',ref='SMALL-FEE'),self.credit(self.vv,'100.00',purpose='CASE-1',ref='FULL-VV')]
   for e,o,amount in zip(evs,obs,['1.00','100.00']):self.allocate(e,o,amount)
  import finance11_reconcile as rec
  with patch.object(rec,'reconciled_event',lambda c,u,id:{'event_id':id,'match_id':id},create=True):
   self.reject(409,self.o.propose_marker,self.c,self.u('operator'),{'case_id':1,'case_version':1,'reason':'Подтверждение'})
 def test_deadline_is_original_or_documented_signed_extension(self):
  self.seed_case()
  case=self.o.case_current(self.c,1)
  self.assertEqual(self.o.signed_payment_terms(case)['original_deadline'],CASE_DUE)
  self.c.execute("UPDATE membership_cases7 SET deadline=? WHERE id=1",(FUTURE,))
  self.reject(409,self.o.verified_case_binding,self.c,self.o.case_current(self.c,1))
  extension=case['decision']|{'extension':{'new_deadline':FUTURE,'proof':case['decision']['signatures']['president'],'signatures':{}}}
  self.c.execute("UPDATE membership_cases7 SET decision=? WHERE id=1",(json.dumps(extension),))
  self.reject(409,self.o.verified_case_binding,self.c,self.o.case_current(self.c,1))
  newproof={}
  for n,b in ((4,b'extension proof'),(5,b'extension chair'),(6,b'extension secretary')):
   sha=hashlib.sha256(b).hexdigest();self.c.execute('INSERT INTO membership_files7 VALUES(?,?,?,?,?)',(n,1,len(b),sha,b));newproof[n]={'id':n,'sha256':sha}
  extension['extension'].update(proof=newproof[4],signatures={'president':newproof[5],'council_secretary':newproof[6]})
  self.c.execute("UPDATE membership_cases7 SET decision=?,version=2 WHERE id=1",(json.dumps(extension),))
  actual=self.o.case_current(self.c,1);self.assertEqual(self.o.signed_payment_terms(actual)['deadline'],FUTURE)
  self.assertNotEqual(self.o.verified_case_binding(self.c,actual),self.o.verified_case_binding(self.c,case))
 def test_marker_blocks_incomplete_unreconciled_and_invalid_after_compensation(self):
  self.seed_case(level_odo=1)
  rules=[self.rule('entry_fee',self.op),self.rule('vv',self.vv,level=1),self.rule('odo',self.odo,level=1)]
  obs=[self.charge(r,'CASE-1',case=1) for r in rules]
  events=[self.credit(a,'100.00',purpose='CASE-1',ref='BANK-'+str(a)) for a in (self.op,self.vv,self.odo)]
  for ev,ob in zip(events[:2],obs[:2]):self.allocate(ev,ob)
  body={'case_id':1,'case_version':1,'reason':'Учебное подтверждение'}
  self.reject(409,self.o.propose_marker,self.c,self.u('operator'),body)
  a=self.allocate(events[2],obs[2])
  import finance11_reconcile as rec
  self.reject(409,self.o.propose_marker,self.c,self.u('operator'),body)
  def proof(c,u,id):return {'event_id':id,'match_id':100+id,'snapshot_sha256':'proof-'+str(id)}
  with patch.object(rec,'reconciled_event',proof,create=True):
   p=self.o.propose_marker(self.c,self.u('operator'),body)
   self.reject(403,self.o.review_marker,self.c,self.u('same'),p['id'],1,'confirm','same person')
   marker=self.o.review_marker(self.c,self.u('chief'),p['id'],1,'confirm','ok')
   current=self.o.marker_snapshot(self.c,1,1)
   self.assertEqual(current['marker_id'],marker['id']);self.assertEqual(current['full_payment_date'],TODAY);self.assertEqual(len(current['required_obligations']),3)
   # R3 moves the generic deadline to the next procedural stage after the
   # aggregate marker is applied. The immutable payment deadline survives.
   self.c.execute("UPDATE membership_cases7 SET state='finance_confirmed',version=2,deadline=? WHERE id=1",(FUTURE,))
   self.assertEqual(self.o.marker_snapshot(self.c,1,1)['marker_id'],marker['id'])
   self.c.execute("UPDATE membership_cases7 SET state='applied',version=3,org_id=1 WHERE id=1")
   self.assertEqual(self.o.marker_snapshot(self.c,1,1)['payment_deadline'],CASE_DUE)
   old_decision=self.c.execute('SELECT decision FROM membership_cases7 WHERE id=1').fetchone()[0];tamper=json.loads(old_decision);tamper['payment_requirements']['entry_fee']='1.00';self.c.execute('UPDATE membership_cases7 SET decision=? WHERE id=1',(json.dumps(tamper),));self.assertIsNone(self.o.marker_snapshot(self.c,1,1));self.c.execute('UPDATE membership_cases7 SET decision=? WHERE id=1',(old_decision,))
   self.c.execute("UPDATE membership_cases7 SET state='notified',version=1,org_id=NULL,deadline=? WHERE id=1",(CASE_DUE,))

   self.assertIsNone(self.o.marker_snapshot(self.c,1,2))
   self.reject(404,self.o.marker_for,self.c,self.u('other'),1,1)
   self.reject(409,self.o.propose_marker,self.c,self.u('operator'),body)
   rev=self.o.propose_reversal(self.c,self.u('operator'),{'allocation_id':a['id'],'evidence_id':self.evidence(self.odo,ref='correct'),'reason':'correct'})
   self.o.review_allocation(self.c,self.u('chief'),rev['id'],1,'confirm','ok')
   self.assertIsNone(self.o.marker_snapshot(self.c,1,1))
 def test_real_t2_receipt_match_marker_without_month_close(self):
  import finance11_reconcile as rec
  self.seed_case()
  rules=[self.rule('entry_fee',self.op),self.rule('vv',self.vv,level=1)]
  obs=[self.charge(r,'CASE-1',case=1) for r in rules]
  events=[]
  for account,ob in zip((self.op,self.vv),obs):
   alias=self.c.execute('SELECT alias FROM f11_accounts WHERE id=?',(account,)).fetchone()[0]
   item={'account_alias':alias,'bank_source':'synthetic','external_id':'CASE-PAY-'+str(account),'booking_date':TODAY,'direction':'credit','amount':'100.00','currency':'RUB','payer_ref':'TEST001','purpose':'CASE-1'}
   encoded=base64.b64encode(json.dumps({'schema_version':1,'rows':[item]},ensure_ascii=False).encode()).decode()
   for source in ('statement','accounting_copy'):
    batch=rec.create_import(self.c,self.u('operator'),{'account_id':account,'source_kind':source,'format':'json','source_ref':'CASE-'+source+'-'+str(account),'source_version':1,'observed_at':TODAY,'period_start':TODAY,'period_end':TODAY,'coverage':'partial','content_b64':encoded})
    b=rec.import_action(self.c,self.u('operator'),batch['id'],{'version':batch['version'],'action':'submit','reason':'Учебно','selected':[batch['rows'][0]['id']],'duplicate_reasons':{},'excluded_reasons':{}})
    confirmed=rec.import_action(self.c,self.u('chief'),b['id'],{'version':b['version'],'action':'confirm','reason':'Проверено'})
   ev=self.c.execute("SELECT id FROM f11_events WHERE account_id=? AND external_id=?",(account,item['external_id'])).fetchone()[0]
   self.assertIsNotNone(rec.reconciled_event(self.c,self.u('chief'),ev));self.allocate(ev,ob);events.append(ev)
  self.c.execute('UPDATE membership_cases7 SET version=2 WHERE id=1')
  p=self.o.propose_marker(self.c,self.u('operator'),{'case_id':1,'case_version':2,'reason':'Учебно'})
  self.o.review_marker(self.c,self.u('chief'),p['id'],1,'confirm','Проверено')
  self.assertEqual(self.o.marker_snapshot(self.c,1,2)['reconciled_entry_ids'],sorted(events))

 def test_ledger_reversal_requires_compensating_allocation(self):
  ob=self.charge(self.rule());ev=self.credit(self.op);a=self.allocate(ev,ob)
  proof=self.evidence(self.op,ref='bank-reverse')
  data={'event_id':ev,'booking_date':TODAY,'evidence_id':proof}
  self.reject(409,l.propose,self.c,self.u('operator'),self.op,'reversal',data,'bank correction')
  r=self.o.propose_reversal(self.c,self.u('operator'),{'allocation_id':a['id'],'evidence_id':self.evidence(self.op,ref='allocation-reverse'),'reason':'correct'})
  self.o.review_allocation(self.c,self.u('chief'),r['id'],1,'confirm','ok')
  p=l.propose(self.c,self.u('operator'),self.op,'reversal',data,'bank correction')
  rv=l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','ok')
  self.assertEqual(rv['state'],'confirmed');self.reject(409,self.o.suggestions,self.c,self.u('operator'),ev)
 def test_charge_correction_and_rule_overlap_preserve_history(self):
  rule=self.rule();self.reject(409,self.rule)
  ob=self.charge(rule)
  self.reject(409,self.charge,rule)
  ev=self.credit(self.op);a=self.allocate(ev,ob)
  self.reject(409,self.o.propose_correction,self.c,self.u('operator'),{'obligation_id':ob['id'],'evidence_id':self.evidence(self.op,ref='cancel'),'reason':'correct'})
  ar=self.o.propose_reversal(self.c,self.u('operator'),{'allocation_id':a['id'],'evidence_id':self.evidence(self.op,ref='allocation-correct'),'reason':'correct'});self.o.review_allocation(self.c,self.u('chief'),ar['id'],1,'confirm','ok')
  cr=self.o.propose_correction(self.c,self.u('operator'),{'obligation_id':ob['id'],'evidence_id':self.evidence(self.op,ref='cancel-2'),'reason':'correct'});self.o.review_correction(self.c,self.u('chief'),cr['id'],1,'confirm','ok')
  self.assertTrue(self.o.obligation_detail(self.c,self.u('chief'),ob['id'])['corrected'])
  new=self.charge(rule);self.assertNotEqual(new['id'],ob['id'])
  with self.assertRaises(sqlite3.IntegrityError):self.c.execute("UPDATE f11_obligations SET amount_cents=1")
 def test_proposal_race_cannot_double_allocate(self):
  ob=self.charge(self.rule());ev=self.credit(self.op)
  p1=self.o.propose_allocation(self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'80.00','reason':'first'})
  p2=self.o.propose_allocation(self.c,self.u('operator'),{'event_id':ev,'obligation_id':ob['id'],'amount':'80.00','reason':'second'})
  self.o.review_allocation(self.c,self.u('chief'),p1['id'],1,'confirm','ok')
  self.reject(409,self.o.review_allocation,self.c,self.u('chief'),p2['id'],1,'confirm','ok')
  self.assertEqual(self.o.obligation_detail(self.c,self.u('chief'),ob['id'])['paid_cents'],8000)
 def test_batch_list_query_count(self):
  ob=self.charge(self.rule())
  def measured():
   events=[];self.c.set_trace_callback(lambda s:events.append(s))
   try:data=self.o.get(self.c,self.u('chief'),'/api/finance11/obligations',{'limit':'100'})
   finally:self.c.set_trace_callback(None)
   return len(events),data
  before,result=measured();self.assertEqual(result[1]['total'],1)
  row=dict(self.c.execute("SELECT * FROM f11_obligations WHERE id=?",(ob['id'],)).fetchone());row.pop('id')
  for n in range(99):
   values=row|{'subject_key':f'FIXTURE-{n}','reference':f'FIXTURE-{n}'}
   self.c.execute("INSERT INTO f11_obligations("+','.join(values)+") VALUES("+','.join('?'*len(values))+")",tuple(values.values()))
  after,result=measured();self.assertEqual(result[1]['total'],100);self.assertLessEqual(after,before+3,(before,after))
 def test_member_act_independent_and_stale(self):
  ob=self.charge(self.rule());ev=self.credit(self.op);self.allocate(ev,ob,'40.00')
  proof=self.evidence(self.op,ref='member-act',kind='reconciliation')
  p=self.o.propose_member_act(self.c,self.u('operator'),{'account_id':self.op,'org_id':1,'episode':1,'as_of':TODAY,'evidence_id':proof,'reason':'Учебный акт'})
  self.reject(403,self.o.review_member_act,self.c,self.u('same'),p['id'],1,'confirm','same')
  self.allocate(ev,ob,'60.00')
  self.reject(409,self.o.review_member_act,self.c,self.u('chief'),p['id'],1,'confirm','stale')
  p=self.o.propose_member_act(self.c,self.u('operator'),{'account_id':self.op,'org_id':1,'episode':1,'as_of':TODAY,'evidence_id':proof,'reason':'Новая версия'})
  accepted=self.o.review_member_act(self.c,self.u('chief'),p['id'],1,'confirm','ok')
  self.assertEqual(accepted['state'],'confirmed')
  import membership7_access as policy
  member={'login':'demo_member','role':'member'}
  with patch.object(policy,'current',return_value={'episode':1}),patch.object(policy,'member_can',return_value=True):
   safe=self.o.member_act_view(self.c,member,p['id']);self.assertTrue(safe['current'])
   self.assertNotIn('bank_source',json.dumps(safe));self.assertNotIn('evidence_id',json.dumps(safe));self.assertFalse(safe['debt_confirmed'])
   ack=self.o.member_act_ack(self.c,member,p['id'],{'version':2,'snapshot_sha256':safe['snapshot_sha256']});self.assertTrue(ack['acknowledged'])
  with patch.object(policy,'current',return_value={'episode':2}),patch.object(policy,'member_can',return_value=True):
   self.reject(404,self.o.member_act_view,self.c,member,p['id'])
 def test_http_shapes_readonly_scoped_and_repeat_safe(self):
  ob=self.charge(self.rule());ev=self.credit(self.op)
  url='/api/finance11/allocations';body={'event_id':ev,'obligation_id':ob['id'],'amount':'40.00','reason':'same intent'}
  code,p=self.o.post(self.c,self.u('operator'),url,body);self.assertEqual(code,201)
  code,p2=self.o.post(self.c,self.u('operator'),url,body);self.assertEqual(p['id'],p2['id'])
  self.assertEqual(self.o.get(self.c,self.u('other'),url,{})[1]['items'],[])
  self.assertEqual(self.o.get(self.c,self.u('uit'),url,{})[0],403)
  self.assertEqual(self.o.get(self.c,self.u('chief'),'/api/finance11/obligations',{})[0],200)
  self.assertEqual(self.o.get(self.c,self.u('other'),'/api/finance11/obligations/'+str(ob['id']),{})[0],404)
 def test_third_party_fund_requires_explicit_sro_basis(self):
  self.seed_case();ob=self.charge(self.rule('vv',self.vv,level=1),'CASE-1',case=1)
  ev=self.credit(self.vv,payer='THIRD',purpose='CASE-1')
  payload={'event_id':ev,'obligation_id':ob['id'],'amount':'100.00','reason':'third-party'}
  self.reject(409,self.o.propose_allocation,self.c,self.u('operator'),payload)
  self.reject(409,self.o.propose_allocation,self.c,self.u('operator'),payload|{'exception_kind':'third_party_operating','evidence_id':self.evidence(self.vv,ref='exception')})
  p=self.o.propose_allocation(self.c,self.u('operator'),payload|{'exception_kind':'sro_transfer','evidence_id':self.evidence(self.vv,ref='sro-transfer')})
  self.assertEqual(self.o.review_allocation(self.c,self.u('chief'),p['id'],1,'confirm','verified exception')['state'],'confirmed')

if __name__=='__main__':unittest.main()
