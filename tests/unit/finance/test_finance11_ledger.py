"""Synthetic isolated ledger acceptance; no real banking or existing DB."""
import base64,datetime as dt,importlib,sqlite3,unittest

TODAY=dt.datetime.now(dt.timezone.utc).date().isoformat()
YESTERDAY=(dt.date.fromisoformat(TODAY)-dt.timedelta(days=1)).isoformat()

class LedgerTests(unittest.TestCase):
 def setUp(self):
  self.l=importlib.util.find_spec('finance11_ledger')
  self.assertIsNotNone(self.l,'Finance ledger module is not implemented')
  self.l=importlib.import_module('finance11_ledger')
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
  self.c.execute('PRAGMA foreign_keys=ON')
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,active INTEGER NOT NULL)')
  roles={'operator':'finance_operator','chief':'finance_chief','same-person':'finance_chief','deputy':'finance_deputy','other':'finance_operator','expired':'finance_operator','president':'president','uit':'uit','member':'member','unassigned':'finance_chief'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',roles.items());self.roles=roles
  self.l.init_schema(self.c)
  self.vv=self.l.seed_account(self.c,'VV','Учебный ВВ')
  self.vv2=self.l.seed_account(self.c,'VV','Учебный ВВ 2')
  self.odo=self.l.seed_account(self.c,'ODO','Учебный ОДО')
  self.oper=self.l.seed_account(self.c,'OPERATING','Учебный обычный')
  for login in ('operator','chief','same-person'):
   self.l.seed_scope(self.c,login,roles[login],'fund','VV',person_key='person-operator' if login=='same-person' else 'person-'+login)
  self.l.seed_scope(self.c,'other',roles['other'],'account',self.odo,person_key='person-other')
  self.l.seed_scope(self.c,'chief',roles['chief'],'fund','ODO',person_key='person-chief')
  self.l.seed_scope(self.c,'deputy',roles['deputy'],'fund','OPERATING',person_key='person-deputy')
  self.l.seed_scope(self.c,'expired',roles['expired'],'fund','VV',start='2000-01-01',end='2001-01-01',person_key='person-expired')
  self.c.commit()
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def u(self,login):return {'login':login,'role':self.roles[login]}
 def evidence(self,account=None,who='operator',ref='proof'):
  return self.l.create_evidence(self.c,self.u(who),account or self.vv,{'source_kind':'statement','source_ref':ref,'source_version':1,'observed_at':TODAY,'content_b64':base64.b64encode(('synthetic '+ref).encode()).decode()})
 def move(self,account=None,who='operator',ident='X-1',amount='40.21',proof=None,**kw):
  account=account or self.vv;proof=proof or self.evidence(account,who)['id']
  payload={'booking_date':TODAY,'direction':'credit','amount':amount,'bank_source':'demo statement','external_id':ident,'payer_ref':'candidate A','purpose':'synthetic receipt','evidence_id':proof}|kw
  return self.l.propose(self.c,self.u(who),account,'movement',payload,'synthetic observation')
 def review(self,p,who='chief',action='confirm',version=None):
  return self.l.review(self.c,self.u(who),p['id'],p['version'] if version is None else version,action,'independent check')
 def reject(self,code,fn,*args,**kw):
  from organization import Reject
  with self.assertRaises(Reject) as e:fn(*args,**kw)
  self.assertEqual(e.exception.status,code)
 def test_entry_search_unicode_literal_and_scope(self):
  self.review(self.move(ident='SEARCH-1',purpose='Учебное поступление АБ'))
  matched=self.review(self.move(ident='SEARCH-2',purpose='Учебное поступление %_'))['event_ids'][0]
  query={'q':'учебное поступление %_','limit':1}
  code,result=self.l.get(self.c,self.u('operator'),'/api/finance11/entries',query)
  self.assertEqual(code,200)
  self.assertEqual((result['total'],[x['id'] for x in result['items']]),(1,[matched]))
  code,result=self.l.get(self.c,self.u('other'),'/api/finance11/entries',query)
  self.assertEqual((code,result['total']),(200,0))
  self.assertEqual(self.l.get(self.c,self.u('uit'),'/api/finance11/entries',query)[0],403)
 def test_exact_cents_rejects_float_exponent_overflow(self):
  self.assertEqual(self.l.cents('001.05'),105)
  self.assertEqual(self.l.cents('0.00',allow_zero=True),0)
  for v in (1,1.05,True,'NaN','1e2','-1','1.001','0','1,50','999999999999999999999999999999',' 1'):
   with self.subTest(v=v), self.assertRaises(ValueError):self.l.cents(v)
 def test_pending_independence_and_immutable_event(self):
  p=self.move();self.assertEqual(p['state'],'pending')
  self.assertEqual(self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0],0)
  self.reject(403,self.review,p,'same-person')
  self.reject(403,self.review,p,'operator')
  self.reject(403,self.review,p,'president')
  r=self.review(p);self.assertEqual(r['state'],'confirmed');e=self.l.confirmed_event(self.c,self.u('chief'),r['event_ids'][0])
  self.assertEqual(e['amount_cents'],4021);self.assertEqual(e['reviewer'],'chief')
  self.assertEqual(e['actor'],'operator');self.assertEqual(e['booking_date'],TODAY)
  for sql in ('UPDATE f11_events SET amount_cents=1','DELETE FROM f11_events'):
   with self.assertRaises(sqlite3.IntegrityError):self.c.execute(sql)
  self.reject(409,self.review,p)
 def test_no_scope_and_metadata_only(self):
  for who in ('expired','unassigned','member','other','uit'):
   self.reject(404,self.l.confirmed_event,self.c,self.u(who),999)
  p=self.move();r=self.review(p);eid=r['event_ids'][0]
  for who in ('other','expired','unassigned','member','uit'):
   self.reject(404,self.l.confirmed_event,self.c,self.u(who),eid)
  self.assertEqual(self.l.confirmed_event(self.c,self.u('president'),eid)['amount_cents'],4021)
  self.assertEqual(set(self.l.scope_accounts(self.c,self.u('operator'))),{self.vv,self.vv2})
  self.assertEqual(self.l.scope_accounts(self.c,self.u('deputy')),[self.oper])
  self.assertEqual(set(self.l.scope_accounts(self.c,self.u('uit'))),{self.vv,self.vv2,self.odo,self.oper})
  code,result=self.l.get(self.c,self.u('uit'),'/api/finance11/entries',{})
  self.assertEqual(code,200);self.assertEqual(len(result['items']),1)
  self.assertFalse({'amount_cents','payer_ref','purpose','external_id','evidence_id','bank_source'}&set(result['items'][0]))
  self.reject(403,self.l.create_evidence,self.c,self.u('president'),self.vv,{})
  self.reject(404,self.l.create_evidence,self.c,self.u('operator'),self.odo,{})
  self.c.execute("UPDATE accounts SET active=0 WHERE login='operator'")
  self.assertEqual(self.l.scope_accounts(self.c,self.u('operator')),[])
 def test_duplicate_external_id_is_idempotent_conflict_is_atomic(self):
  e=self.evidence();p=self.move(proof=e['id']);r=self.review(p);eid=r['event_ids'][0]
  duplicate=self.move(proof=e['id']);result=self.review(duplicate)
  self.assertEqual(result['event_ids'],[eid]);self.assertEqual(result['state'],'duplicate')
  self.reject(409,self.move,proof=e['id'],amount='41.21')
  self.assertEqual(self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0],1)
 def test_no_external_id_is_candidate_not_silent_merge(self):
  p=self.move(ident=None);self.review(p)
  self.reject(409,self.move,ident=None)
  self.reject(409,self.move,ident=None,duplicate_reason='same proof not enough')
  q=self.move(ident=None,proof=self.evidence(ref='another receipt')['id'],duplicate_reason='two separately evidenced training receipts')
  self.assertEqual(self.review(q)['state'],'confirmed')
  self.assertEqual(self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0],2)
 def test_opening_balance_and_reversal_are_distinct(self):
  self.assertIsNone(self.l.account_balance(self.c,self.u('chief'),self.vv)['ledger_balance_cents'])
  e=self.evidence()
  p=self.l.propose(self.c,self.u('operator'),self.vv,'opening',{'booking_date':YESTERDAY,'amount':'100.00','evidence_id':e['id']},'verified opening')
  self.review(p)
  p=self.move();r=self.review(p);eid=r['event_ids'][0]
  bal=self.l.account_balance(self.c,self.u('chief'),self.vv);self.assertEqual(bal['ledger_balance_cents'],14021);self.assertEqual(bal['coverage'],'partial')
  e=self.evidence(ref='reversal proof')
  p=self.l.propose(self.c,self.u('operator'),self.vv,'reversal',{'event_id':eid,'booking_date':TODAY,'evidence_id':e['id']},'correct erroneous observation')
  rev=self.review(p);row=self.l.confirmed_event(self.c,self.u('chief'),rev['event_ids'][0]);self.assertEqual(row['reverses_id'],eid);self.assertEqual(row['direction'],'debit')
  self.assertEqual(self.l.account_balance(self.c,self.u('chief'),self.vv)['ledger_balance_cents'],10000)
  self.assertEqual(self.l.confirmed_event(self.c,self.u('chief'),eid)['amount_cents'],4021)
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.vv,'reversal',{'event_id':eid,'booking_date':TODAY,'evidence_id':e['id']},'duplicate correction')
 def test_cross_scope_and_wrong_evidence(self):
  other=self.evidence(self.odo,'other')
  self.reject(404,self.move,proof=other['id'])
  p=self.move();self.reject(404,self.review,p,'other')
  self.reject(403,self.l.propose,self.c,self.u('chief'),self.vv,'opening',{},'no self input')
 def test_return_and_stale_review_do_not_commit(self):
  p=self.move();self.reject(409,self.review,p,version=2)
  r=self.review(p,action='return');self.assertEqual(r['state'],'returned')
  self.reject(409,self.review,p)
  self.assertEqual(self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0],0)
 def test_transfer_pair_same_fund_atomic_and_cross_fund_blocked(self):
  debit=self.evidence(ref='transfer debit');credit=self.evidence(self.vv2,ref='transfer credit')
  payload={'to_account_id':self.vv2,'booking_date':TODAY,'amount':'25.00','bank_source':'training bank','external_id':'D1','to_bank_source':'training bank2','to_external_id':'C1','evidence_id':debit['id'],'to_evidence_id':credit['id']}
  p=self.l.propose(self.c,self.u('operator'),self.vv,'transfer',payload,'observed historical two legs')
  r=self.review(p);self.assertEqual(len(r['event_ids']),2)
  legs=[self.l.confirmed_event(self.c,self.u('chief'),i) for i in r['event_ids']]
  self.assertEqual({(x['account_id'],x['direction']) for x in legs},{(self.vv,'debit'),(self.vv2,'credit')})
  self.assertEqual(len({x['transfer_id'] for x in legs}),1)
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.vv,'transfer',payload|{'to_account_id':self.odo},'cross fund')
  self.assertEqual(self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0],2)
 def test_chair_scope_only_for_monthly_act(self):
  self.assertFalse(self.l.authorize(self.c,self.u('president'),self.vv,'approve_act'))
  self.l.seed_scope(self.c,'president','president','fund','VV',person_key='chair-fixture')
  self.assertTrue(self.l.authorize(self.c,self.u('president'),self.vv,'approve_act'))
  self.assertFalse(self.l.authorize(self.c,self.u('president'),self.odo,'approve_act'))
  self.assertFalse(self.l.authorize(self.c,self.u('president'),self.vv,'review'))
  self.assertFalse(self.l.authorize(self.c,self.u('president'),self.vv,'propose'))
  self.assertEqual(self.l.person(self.c,self.u('president')),'chair-fixture')
 def test_opening_with_zero_and_fund_partial_coverage(self):
  e=self.evidence()
  p=self.l.propose(self.c,self.u('operator'),self.vv,'opening',{'booking_date':YESTERDAY,'amount':'0.00','evidence_id':e['id']},'verified zero opening')
  self.review(p)
  self.assertEqual(self.l.account_balance(self.c,self.u('chief'),self.vv)['ledger_balance_cents'],0)
  code,f=self.l.get(self.c,self.u('chief'),'/api/finance11/funds',{})
  self.assertEqual(code,200)
  vv=next(x for x in f['items'] if x['fund']=='VV')
  self.assertEqual(vv['known_account_count'],1);self.assertIsNone(vv['ledger_balance_cents'])
  self.assertEqual(vv['coverage'],'partial')
 def test_pair_reversal_requires_both_evidence_and_scopes(self):
  a=self.evidence(ref='pair debit');b=self.evidence(self.vv2,ref='pair credit')
  payload={'to_account_id':self.vv2,'booking_date':TODAY,'amount':'25.00','bank_source':'training bank','external_id':'D1','to_bank_source':'bank2','to_external_id':'C1','evidence_id':a['id'],'to_evidence_id':b['id']}
  pair=self.review(self.l.propose(self.c,self.u('operator'),self.vv,'transfer',payload,'observed historical two legs'))
  a=self.evidence(ref='reverse debit');b=self.evidence(self.vv2,ref='reverse credit')
  reverse={'event_id':pair['event_ids'][0],'booking_date':TODAY,'evidence_id':a['id']}
  self.reject(409,self.l.propose,self.c,self.u('operator'),self.vv,'reversal',reverse,'cannot remove only one leg')
  p=self.l.propose(self.c,self.u('operator'),self.vv,'reversal',reverse|{'to_evidence_id':b['id']},'documented reversal of both observed entries')
  r=self.review(p);self.assertEqual(len(r['event_ids']),2)
  legs=[self.l.confirmed_event(self.c,self.u('chief'),x) for x in r['event_ids']]
  self.assertEqual({x['reverses_id'] for x in legs},set(pair['event_ids']))
  self.assertEqual({(x['account_id'],x['direction']) for x in legs},{(self.vv,'credit'),(self.vv2,'debit')})
  self.assertTrue(all(not self.l.confirmed_event(self.c,self.u('chief'),x)['active'] for x in pair['event_ids']))
 def test_allocation_receipt_rejects_reversed_movement_and_transfer(self):
  p=self.move();e=self.review(p)['event_ids'][0]
  r=self.l.allocation_receipt(self.c,self.u('chief'),e)
  self.assertEqual(r['version'],1);self.assertEqual(r['fund'],'VV');self.assertTrue(r['active'])
  proof=self.evidence(ref='r-proof')
  self.review(self.l.propose(self.c,self.u('operator'),self.vv,'reversal',{'event_id':e,'booking_date':TODAY,'evidence_id':proof['id']},'correct'))
  self.reject(409,self.l.allocation_receipt,self.c,self.u('chief'),e)
 def test_reversal_replacement_link_same_external_id_reimport(self):
  p=self.move();old=self.review(p)['event_ids'][0]
  proof=self.evidence(ref='verified correction')
  replacement={'booking_date':TODAY,'direction':'credit','amount':'42.10','bank_source':'demo statement','external_id':'X-1','payer_ref':'candidate A','purpose':'synthetic receipt','evidence_id':proof['id']}
  payload={'event_id':old,'booking_date':TODAY,'evidence_id':proof['id'],'replacement':replacement}
  p=self.l.propose(self.c,self.u('operator'),self.vv,'reversal',payload,'verified mismatch correction')
  r=self.review(p);self.assertEqual(len(r['event_ids']),2)
  reverse,new=[self.l.confirmed_event(self.c,self.u('chief'),x) for x in r['event_ids']]
  self.assertEqual(reverse['reverses_id'],old);self.assertEqual(new['replaces_id'],old);self.assertEqual(new['amount_cents'],4210)
  self.assertIsNone(new['transfer_id'])
  self.assertEqual(self.l.confirmed_event(self.c,self.u('chief'),old)['amount_cents'],4021)
  self.assertEqual(self.l.duplicate_status(self.c,self.u('operator'),self.vv,replacement)['event_id'],new['id'])
  p=self.l.propose(self.c,self.u('operator'),self.vv,'movement',replacement,'same corrected transaction reimport')
  self.assertEqual(self.review(p)['state'],'duplicate')
  self.reject(409,self.move,amount='40.21')
  self.assertEqual(self.l.account_balance(self.c,self.u('chief'),self.vv)['movement_net_cents'],4210)
 def test_partial_movements_not_unknown_or_bank_balance(self):
  p=self.move();self.review(p)
  info=self.l.account_balance(self.c,self.u('chief'),self.vv)
  self.assertEqual(info['coverage'],'partial');self.assertEqual(info['movement_net_cents'],4021)
  self.assertIsNone(info['ledger_balance_cents']);self.assertIsNone(info['balance_cents'])
 def test_effective_events_exclude_compensated_bank_observation(self):
  old=self.review(self.move())['event_ids'][0]
  proof=self.evidence(ref='reversal proof')
  self.review(self.l.propose(self.c,self.u('operator'),self.vv,'reversal',{'event_id':old,'booking_date':TODAY,'evidence_id':proof['id']},'correct'))
  self.assertEqual(len(self.l.events_for(self.c,self.u('chief'),self.vv)),2)
  self.assertEqual(self.l.effective_events_for(self.c,self.u('chief'),self.vv),[])
  self.reject(404,self.l.effective_events_for,self.c,self.u('other'),self.vv)
 def test_rest_evidence_scope_and_read_only(self):
  code,e=self.l.post(self.c,self.u('operator'),'/api/finance11/evidence',{'account_id':self.vv,'source_kind':'statement','source_ref':'rest-evidence','source_version':1,'observed_at':TODAY,'content_b64':'dGVzdA=='})
  self.assertEqual(code,201)
  self.assertEqual(self.l.get(self.c,self.u('other'),'/api/finance11/evidence/'+str(e['id'])+'/content',{})[0],404)
  self.assertEqual(self.l.get(self.c,self.u('uit'),'/api/finance11/evidence/'+str(e['id'])+'/content',{})[0],404)
  self.assertEqual(self.l.get(self.c,self.u('chief'),'/api/finance11/evidence/'+str(e['id'])+'/content',{})[1]['content_b64'],'dGVzdA==')
  p={'account_id':self.vv,'kind':'movement','payload':{'booking_date':TODAY,'direction':'credit','amount':'10.03','bank_source':'demo','purpose':'synthetic','evidence_id':e['id']},'reason':'observation'}
  self.assertEqual(self.l.post(self.c,self.u('president'),'/api/finance11/proposals',p)[0],403)
  code,r=self.l.post(self.c,self.u('operator'),'/api/finance11/proposals',p);self.assertEqual(code,201)
  path='/api/finance11/proposals/'+str(r['id'])+'/action'
  self.assertEqual(self.l.post(self.c,self.u('same-person'),path,{'version':1,'action':'confirm','reason':'review'})[0],403)
  code,r=self.l.post(self.c,self.u('chief'),path,{'version':1,'action':'confirm','reason':'review'});self.assertEqual(code,200)
  self.assertEqual(self.l.post(self.c,self.u('chief'),'/api/finance11/entries/'+str(r['event_ids'][0]),{})[0],403)
  self.assertNotIn('actor_person',r)
 def test_pagination_query_count_and_no_leaks(self):
  for i in range(25):self.review(self.move(ident=str(i)))
  self.review(self.move(account=self.odo,who='other',ident='foreign'))
  traces=[];self.c.set_trace_callback(traces.append)
  code,data=self.l.get(self.c,self.u('operator'),'/api/finance11/entries',{'limit':'10'})
  self.c.set_trace_callback(None)
  self.assertEqual(code,200);self.assertEqual(len(data['items']),10);self.assertEqual(data['total'],25)
  self.assertTrue(all(x['account_id']==self.vv for x in data['items']));self.assertLess(len(traces),12)
  code,second=self.l.get(self.c,self.u('operator'),'/api/finance11/entries',{'limit':'10','cursor':str(data['next_cursor'])})
  self.assertEqual(code,200);self.assertTrue(set(x['id'] for x in second['items']).isdisjoint(x['id'] for x in data['items']))

class NativeRootFinanceTests(unittest.TestCase):
 def test_revoked_root_appointment_cannot_use_native_finance_adapter(self):
  import app,access,tempfile
  from pathlib import Path
  from unittest.mock import patch
  import finance11_ledger as ledger
  with tempfile.TemporaryDirectory() as td,patch.object(app,'DB',Path(td)/'test.sqlite'):
   access.init();ledger.init()
   with app.connect() as c:
    for login,role in [('chief','finance_chief'),('pres','president'),('uit','uit')]:
     c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,'synthetic','synthetic'))
    pres={'login':'pres','role':'president'};uit={'login':'uit','role':'uit'}
    access.seed_assignment(c,'pres','president','global',None);access.seed_assignment(c,'uit','uit','global',None)
    account=ledger.seed_account(c,'VV','Синтетический счёт')
    ledger.seed_scope(c,'pres','president','fund','VV',person_key='synthetic-chair')
    self.assertTrue(ledger.authorize(c,pres,account,'business'))
    self.assertTrue(ledger.authorize(c,pres,account,'approve_act'))
    self.assertTrue(ledger.authorize(c,uit,account,'read'))
    c.execute("UPDATE access_appointments SET revoked_at=? WHERE login IN ('pres','uit')",(access.now(),))
    self.assertFalse(ledger.authorize(c,pres,account,'business'))
    self.assertFalse(ledger.authorize(c,pres,account,'approve_act'))
    self.assertFalse(ledger.authorize(c,uit,account,'read'))
    self.assertEqual(ledger.get(c,pres,ledger.BASE+'/accounts',{})[0],403)
    self.assertEqual(ledger.get(c,uit,ledger.BASE+'/accounts',{})[0],403)
if __name__=='__main__':unittest.main()
