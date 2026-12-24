"""Fresh cumulative Part11 synthetic fixture + actual loopback HTTP gates.

Preflight also runs on the isolated pre-integration Part8 source, on a fresh
temporary copy only. Integrated wizard is tested once available; no existing
user database, browser or external network is touched.
"""
import contextlib,datetime as dt,importlib.util,json,os,pathlib,shutil,sqlite3,tempfile,threading,unittest
from unittest.mock import patch
import wizard as w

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
MARKER='gilds-part11-synthetic-v1'

class Part11Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.tmp.name)/'work')
  self.env=patch.dict(os.environ,{'GUILD_TOKEN':'fake-training-token','GUILD_AI_KEY':'fake'},clear=False);self.env.start()
  self.app_old=None
 def tearDown(self):
  try:
   import app,portal
   portal.SESSIONS.clear()
   if self.app_old is not None:app.DB=self.app_old
  finally:
   self.env.stop();self.tmp.cleanup()
 def init(self):
  self.assertIsNotNone(importlib.util.find_spec('part11_launch'),'Part11 fixture is not implemented')
  import app
  self.app_old=app.DB
  if hasattr(w,'init_part11'):
   return w.init_part11(self.work)
  # Development preflight only. Generate a clean previous synthetic fixture,
  # copy to a new temporary DB and initialize independent finance schemas.
  old,creds=w.init_part8(self.work);prior=old.read_bytes()
  db=self.work/'pilot-part11.sqlite3';shutil.copyfile(old,db);app.DB=db
  import finance11_ledger as l,finance11_reconcile as r,finance11_obligations as o
  import part11_launch
  with app.connect() as c:
   c.execute('DROP TABLE part8_training')
   c.execute('CREATE TABLE part11_training(marker TEXT PRIMARY KEY NOT NULL)');c.execute('INSERT INTO part11_training VALUES(?)',(MARKER,))
   l.init_schema(c);r.init_schema(c);o.init_schema(c)
   # Core-only preflight is allowed in the pre-integration copy while T4 is
   # being written; integrated wizard never accepts this developer switch.
   if os.environ.get('FIN11_PREFLIGHT_CORE_ONLY')!='1':
    try:import finance11_loans as loans
    except ModuleNotFoundError as e:
     if e.name!='finance11_loans':raise
    else:loans.init_schema(c)
   c.execute('BEGIN IMMEDIATE');before=list(creds);result=part11_launch.seed(c,creds)
   self.assertEqual(result[:len(before)],before);self.assertEqual(len(result),len(before)+len(LABELS))
  self.assertEqual(old.read_bytes(),prior)
  return db,result
 def actor(self,creds,label):
  x=next(x for x in creds if x['label']==label)
  return {'login':x['login'],'role':x['role']}
 def find(self,c,creds):
  accs={x['alias']:x['id'] for x in c.execute('SELECT alias,id FROM f11_accounts')}
  actors={label:self.actor(creds,label) for label in LABELS|{'Президент':'president','УИТ':'uit','Член А':'member','Член Б':'member','АПУ А':'apu','Кандидат А':'applicant','Кандидат Б':'applicant'}}
  org={label:c.execute('SELECT organization FROM member_accounts WHERE login=?',(actors[label]['login'],)).fetchone()[0] for label in ('Член А','Член Б')}
  return accs,actors,org
 def test_seed_marker_roles_financial_facts_and_scopes(self):
  db,creds=self.init();import app,portal,finance11_ledger as l,finance11_reconcile as r,finance11_obligations as o
  self.assertEqual(db.name,'pilot-part11.sqlite3')
  self.assertTrue(set(LABELS)<=set(x['label'] for x in creds))
  self.assertEqual(len({x['label'] for x in creds}),len(creds))
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT marker FROM part11_training').fetchone()[0],MARKER)
   self.assertEqual({x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE name LIKE 'part%_training'")},{'part11_training'})
   self.assertEqual(c.execute('SELECT count(*) FROM membership_cases7').fetchone()[0],2)
   acc,a,org=self.find(c,creds);self.assertEqual(set(acc),{VV,ODO,OP_A,OP_B})
   for who in creds:
    account=c.execute('SELECT role,salt,hash,active FROM accounts WHERE login=?',(who['login'],)).fetchone()
    self.assertEqual(account['role'],who['role']);self.assertEqual(account['hash'],portal.digest(who['password'],account['salt']));self.assertTrue(account['active'])
   for label,role in LABELS.items():self.assertEqual(a[label]['role'],role)
   operator=a['Бухгалтер-оператор А'];other=a['Бухгалтер-оператор Б'];chief=a['Главный бухгалтер'];deputy=a['Заместитель главного бухгалтера'];membership=a['Бухгалтер-оператор — дела членства'];president=a['Президент'];uit=a['УИТ']
   self.assertEqual(set(l.scope_accounts(c,operator)),{acc[VV],acc[OP_A]})
   self.assertEqual(set(l.scope_accounts(c,other)),{acc[ODO],acc[OP_B]})
   self.assertEqual(set(l.scope_accounts(c,membership)),{acc[VV],acc[ODO],acc[OP_A]})
   self.assertEqual(set(l.scope_accounts(c,chief)),set(acc.values()))
   self.assertEqual(set(l.scope_accounts(c,deputy)),{acc[OP_A],acc[OP_B]})
   self.assertEqual(len({l.person(c,a[k]) for k in LABELS}),len(LABELS))
   self.assertEqual(set(l.scope_accounts(c,president,'approve_act')),{acc[VV],acc[ODO]})
   self.assertEqual(l.scope_accounts(c,president,'review'),[]);self.assertEqual(l.scope_accounts(c,uit,'business'),[])
   self.assertEqual(l.account_balance(c,chief,acc[VV])['ledger_balance_cents'],112550)
   act=c.execute("SELECT id,state FROM f11_fund_acts WHERE fund='VV'").fetchone();self.assertEqual(act['state'],'pending')
   self.assertEqual(r.fund_act_detail(c,president,act['id'])['snapshot']['cash_balance_cents'],112550)
   self.assertEqual(r.get(c,other,r.BASE+'/fund-acts/'+str(act['id']),{})[0],404)
   self.assertNotIn('snapshot',r.fund_act_detail(c,uit,act['id']))
   for label,expected in [('Член А',(10000,4000,6000)),('Член Б',(16000,0,16000))]:
    view=o.member_projection(c,a[label],org[label]);self.assertEqual(len(view['items']),1)
    item=view['items'][0];self.assertEqual(tuple(item[k] for k in ('amount_cents','paid_cents','remaining_cents')),expected)
    self.assertFalse({'bank_source','evidence_id','account_id'}&set(item))
   self.assertEqual(o.get(c,a['Член А'],o.BASE+'/member-obligations/'+str(org['Член Б']),{})[0],404)
   self.assertEqual(c.execute('SELECT count(*) FROM f11_markers').fetchone()[0],0)
   self.assertTrue(c.execute('SELECT count(*) FROM f11_events WHERE actor=reviewer').fetchone()[0]==0)
   self.assertEqual(c.execute("SELECT count(*) FROM f11_imports WHERE state='confirmed'").fetchone()[0]>=4,True)
   tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
   if hasattr(w,'init_part11'):self.assertIn('f11_loans',tables)
   if 'f11_loans' in tables:
    loan=c.execute('SELECT * FROM f11_loans').fetchall();self.assertEqual(len(loan),1);loan=loan[0]
    self.assertEqual(loan['account_id'],acc[ODO]);self.assertEqual(loan['issued_at'],'2025-01-15');self.assertEqual(loan['principal_cents'],10000)
    self.assertNotIn(loan['org_id'],org.values())
    episode=c.execute('SELECT effective_date,episode FROM membership_current7 WHERE org_id=?',(loan['org_id'],)).fetchone()
    self.assertEqual(episode['effective_date'],'2024-01-01');self.assertEqual(episode['episode'],loan['episode'])
    self.assertIsNone(c.execute('SELECT 1 FROM member_accounts WHERE organization=?',(loan['org_id'],)).fetchone())
    self.assertEqual(c.execute("SELECT state FROM f11_loan_reviews WHERE entity='loan' AND item_id=?",(loan['id'],)).fetchone()[0],'confirmed')
    self.assertEqual(c.execute("SELECT sum(amount_cents) FROM f11_loan_allocations WHERE loan_id=? AND component='principal'",(loan['id'],)).fetchone()[0],4000)
    sec=c.execute('SELECT quality,valuation_cents FROM f11_loan_security').fetchone()
    self.assertEqual(sec['quality'],'unknown');self.assertIsNone(sec['valuation_cents'])
   import part11_launch
   with self.assertRaises(RuntimeError):part11_launch.seed(c,creds)
   c.execute('SELECT 1')
 @unittest.skipUnless(hasattr(w,'init_part11'),'Integrated cumulative wizard pending; pure data preflight still runs')
 def test_actual_http_and_exclusive_marker(self):
  import app,suite
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  db,creds=self.init()
  with app.connect() as c:
   accounts,actors,org=self.find(c,creds)
   foreign=c.execute('SELECT id FROM f11_events WHERE account_id=? LIMIT 1',(accounts[ODO],)).fetchone()[0]
   act=c.execute("SELECT id,version FROM f11_fund_acts WHERE fund='VV'").fetchone()
   eid=c.execute('SELECT id FROM f11_events WHERE account_id=? AND kind=?',(accounts[VV],'movement')).fetchone()[0]
   case=c.execute("SELECT id,version,state,technical_version FROM membership_cases7 WHERE title='Учебный кандидат А — неполный пакет'").fetchone()
   self.assertEqual(case['state'],'registered')
  http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  def call(path,token='',body=None):
   req=Request(f'http://127.0.0.1:{http.server_port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
   try:
    with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,json.loads(res.read())
   except HTTPError as e:
    with e:return e.code,json.loads(e.read())
  def ok(path,token='',body=None,expected=200):
   status,d=call(path,token,body);self.assertEqual(status,expected,path);return d
  def login(label):
   x=next(x for x in creds if x['label']==label)
   return ok('/api/login',body={'login':x['login'],'password':x['password']})['token']
  base='/api/finance11'
  try:
   self.assertEqual(call(base+'/accounts')[0],401)
   operator,other,chief,deputy,member_a,member_b,president,uit=(login(k) for k in ('Бухгалтер-оператор А','Бухгалтер-оператор Б','Главный бухгалтер','Заместитель главного бухгалтера','Член А','Член Б','Президент','УИТ'))
   self.assertTrue(ok('/api/suite/dashboard',operator)['part11'])
   self.assertEqual({x['id'] for x in ok(base+'/accounts',operator)['items']},{accounts[VV],accounts[OP_A]})
   self.assertEqual(call(base+'/entries/'+str(foreign),operator)[0],404)
   self.assertEqual(call(base+'/entries/'+str(eid),other)[0],404)
   self.assertEqual(ok(base+'/entries/'+str(eid),chief)['amount_cents'],12550)
   self.assertEqual(ok(base+'/entries/'+str(eid),president)['amount_cents'],12550)
   tech=ok(base+'/entries/'+str(eid),uit);self.assertNotIn('amount_cents',tech);self.assertNotIn('evidence_id',tech)
   b=ok(base+'/member-obligations/'+str(org['Член А']),member_a);self.assertEqual(b['items'][0]['remaining_cents'],6000)
   self.assertEqual(call(base+'/member-obligations/'+str(org['Член Б']),member_a)[0],404)
   self.assertEqual(ok(base+'/member-obligations/'+str(org['Член Б']),member_b)['items'][0]['remaining_cents'],16000)
   self.assertEqual(call(base+'/entries',member_a)[0],403)
   caseop=login('Бухгалтер-оператор — дела членства');apu=login('АПУ А');candidate_b=login('Кандидат Б')
   self.assertEqual(call(base+'/markers',caseop,{'case_id':case['id'],'case_version':case['version'],'reason':'Учебная попытка до решения Совета'})[0],409)
   self.assertEqual(ok(base+'/case-obligations/'+str(case['id']),apu)['status'],'pending_verification')
   self.assertEqual(call(base+'/case-obligations/'+str(case['id']),candidate_b)[0],404)
   premature={'version':case['technical_version'],'action':'apply','reason':'Учебная попытка до финансового подтверждения'}
   self.assertIn(call('/api/membership7/cases/'+str(case['id'])+'/action',uit,premature)[0],{403,409})
   with app.connect() as c:
    self.assertEqual(c.execute('SELECT count(*) FROM f11_markers').fetchone()[0],0)
    self.assertEqual(c.execute('SELECT state FROM membership_cases7 WHERE id=?',(case['id'],)).fetchone()[0],'registered')
   self.assertEqual(call(base+'/accounts/'+str(accounts[VV]),deputy)[0],404)
   action={'version':act['version'],'action':'approve_act','reason':'Учебная фиксация председателем'}
   path=base+'/fund-acts/'+str(act['id'])+'/action'
   self.assertEqual(call(path,chief,action)[0],403)
   self.assertEqual(call(path,other,action)[0],404)
   self.assertEqual(ok(path,president,action)['state'],'act_approved')
   self.assertEqual(call(path,president,action)[0],409)
   self.assertEqual(call(base+'/entries/'+str(eid),chief,{})[0],403)
   ok('/api/logout',operator,{})
   self.assertEqual(call(base+'/entries',operator)[0],401)
  finally:http.shutdown();http.server_close();thread.join(timeout=5)
  with self.assertRaises(RuntimeError):w.bind(db,part9=True)
  with self.assertRaises(RuntimeError):w.bind(db,part8=True)
  with self.assertRaises(RuntimeError):w.init_part11(self.work)

 @unittest.skipUnless(hasattr(w,'init_part11'),'Integrated cumulative wizard pending')
 def test_actual_complete_membership_finance_marker_http(self):
  """All workflow transitions via the real loopback API, with distinct synthetic
  account tokens; SQLite is read only here for fixture IDs and final assertions."""
  import app,suite,base64
  import finance11_obligations as ob
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  db,creds=self.init()
  today=dt.datetime.now(dt.timezone.utc).date().isoformat()
  with app.connect() as c:
   accounts,actors,_=self.find(c,creds)
   case=c.execute("SELECT id,inn,state FROM membership_cases7 WHERE title='Учебный кандидат А — неполный пакет'").fetchone()
   self.assertEqual(case['state'],'registered')
   cid,inn=case['id'],case['inn']
   rules={r['kind']:r['id'] for r in c.execute("SELECT id,kind FROM f11_rules WHERE rule_key IN ('TRAIN-ENTRY','TRAIN-VV-2','TRAIN-ODO-1')")}
   self.assertEqual(set(rules),{'entry_fee','vv','odo'})
  server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  opener=build_opener(ProxyHandler({}))
  def call(path,token='',body=None):
   q=Request(f'http://127.0.0.1:{server.server_port}'+path,data=None if body is None else json.dumps(body).encode('utf-8'),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
   try:
    with opener.open(q,timeout=10) as res:return res.status,json.loads(res.read())
   except HTTPError as e:
    with e:return e.code,json.loads(e.read())
  def ok(path,token='',body=None,status=200):
   actual,result=call(path,token,body);self.assertEqual(actual,status,(path,result.get('error')));return result
  def login(label):
   user=next(x for x in creds if x['label']==label)
   return ok('/api/login',body={'login':user['login'],'password':user['password']})['token']
  def enc(s):return base64.b64encode(s.encode('utf-8')).decode()
  base='/api/finance11';path='/api/membership7/cases/'+str(cid)
  def action(token,name,expect=None,**extra):
   row=ok(path,token)
   d={'action':name,'version':row['version'],'reason':'Учебная интегрированная проверка Части 11'}|extra
   result=ok(path+'/action',token,d)
   if expect:self.assertEqual(result['state'],expect)
   return result
  def upload(token,key,requirement=None):
   row=ok(path,token)
   content={'version':row['version'],'name':'fin11-e2e-'+key+'.txt','mime':'text/plain','content_b64':enc('Вымышленное доказательство '+key),'reason':'Учебный локальный файл','visibility':'applicant' if requirement else 'internal'}
   if requirement:content['requirement_id']=requirement
   result=ok(path+'/files',token,content)
   return next(f['id'] for f in result['files'] if f['name']==content['name'])
  def evidence(token,aid,key,kind='decision'):
   result=ok(base+'/evidence',token,{'account_id':aid,'source_kind':kind,'source_ref':'E2E-'+key,'source_version':1,'observed_at':today,'content_b64':enc('Вымышленный локальный источник '+key)},201)
   return result['id']
  def approve(path,token,row,action='confirm'):
   return ok(path+'/'+str(row['id'])+'/review',token,{'version':row['version'],'action':action,'reason':'Учебная независимая проверка'})
  try:
   candidate,foreign,apu,kk,council,chair,secretary,accountant,uit,operator,chief=(login(name) for name in ('Кандидат А','Кандидат Б','АПУ А','КК — проверка членства','Совет — учебное решение','Президент','Секретарь Совета','Бухгалтер — подтверждение платежей','УИТ','Бухгалтер-оператор — дела членства','Главный бухгалтер'))
   action(apu,'return','returned')
   action(candidate,'revise','returned',changes={'levels':{'level_vv':2,'level_odo':1}})
   requirements={r['id'] for r in ok(path,candidate)['requirements'] if r['applicable']}
   self.assertEqual(requirements,{'application','identity','qualification','odo'})
   proof_ids={req:upload(candidate,'candidate-'+req,req) for req in sorted(requirements)}
   action(candidate,'submit','submitted');action(apu,'register','registered')
   for req,id in proof_ids.items():action(apu,'requirement','registered',requirement_id=req,status='verified',file_id=id)
   action(apu,'check','checked',result='pass',evidence_id=upload(apu,'apu-check'))
   action(kk,'kk_confirm','kk_confirmed',result='pass',evidence_id=upload(kk,'kk-check'))
   chair_login=self.actor(creds,'Президент')['login']
   signed_amounts={'entry_fee':'100.00','vv':'200.00','odo':'100.00'}
   action(council,'council_decide','council_recorded',outcome='approve',decision_number='SYNTH-FIN11-E2E-DECISION',registry_number='SYNTH-FIN11-E2E-REGISTRY',evidence_id=upload(council,'council-protocol'),meeting={'mode':'in_person','total':7,'present':4,'yes':3,'no':1,'abstain':0,'chair_login':chair_login,'chair_vote':'yes'},payment_requirements=signed_amounts)
   action(chair,'council_sign','council_signed',evidence_id=upload(chair,'chair-sign'))
   action(secretary,'council_certify','council_decided',evidence_id=upload(secretary,'secretary-sign'))
   self.assertEqual(ok(path,candidate)['state'],'kk_confirmed');self.assertIsNone(ok(path,candidate)['decision'])
   action(apu,'notify','notified',received_date=today)
   # Acknowledgment is not payment evidence; complete that public event before
   # taking the business case version for the independently approved charges.
   action(candidate,'acknowledge','notified')
   notified=ok(path,apu);version=notified['version'];deadline=notified['deadline']
   self.assertIsNone(ok(path,accountant)['finance11_marker'])
   self.assertFalse(ok(path,uit)['capabilities']['apply'])
   self.assertEqual(call(base+'/case-obligations/'+str(cid),foreign)[0],404)
   self.assertEqual(ok(base+'/case-obligations/'+str(cid),apu)['status'],'pending_verification')
   marker_body={'case_id':cid,'case_version':version,'reason':'Учебная итоговая финансовая отметка'}
   self.assertEqual(call(base+'/markers',operator,marker_body)[0],409)
   reference='SYNTH-FIN11-E2E-DECISION'
   obligations={};events={}
   for kind,alias in (('entry_fee',OP_A),('vv',VV),('odo',ODO)):
    aid=accounts[alias];eid=evidence(operator,aid,'charge-'+kind)
    body={'rule_id':rules[kind],'org_id':None,'episode':None,'case_id':cid,'case_version':version,'date':today,'due':deadline,'period':'once','reference':reference,'evidence_id':eid,'reason':'Учебное начисление на версию решения'}
    if kind=='entry_fee':
     wrong=body|{'due':(dt.date.fromisoformat(deadline)+dt.timedelta(days=1)).isoformat()}
     self.assertEqual(call(base+'/obligations',operator,wrong)[0],409)
    charge=ok(base+'/obligations',operator,body,201)
    self.assertEqual(call(base+'/obligations/'+str(charge['id'])+'/review',operator,{'version':charge['version'],'action':'confirm','reason':'Не утверждать себя'})[0],403)
    obligations[kind]=approve(base+'/obligations',chief,charge)
   def allocate_component(kind,amount,key):
    aid=accounts[{'entry_fee':OP_A,'vv':VV,'odo':ODO}[kind]]
    alias={'entry_fee':OP_A,'vv':VV,'odo':ODO}[kind]
    local={'account_alias':alias,'bank_source':'Вымышленный банк E2E','external_id':'E2E-'+key,'booking_date':today,'direction':'credit','amount':amount,'currency':'RUB','payer_ref':inn,'purpose':reference}
    b64=enc(json.dumps({'schema_version':1,'rows':[local]},ensure_ascii=False))
    result={}
    for source in ('statement','accounting_copy'):
     batch=ok(base+'/imports',operator,{'account_id':aid,'source_kind':source,'format':'json','source_ref':'E2E-'+key+'-'+source,'source_version':1,'observed_at':today,'period_start':today,'period_end':today,'coverage':'partial','content_b64':b64},201)
     submitted=ok(base+'/imports/'+str(batch['id'])+'/action',operator,{'version':batch['version'],'action':'submit','reason':'Учебная загрузка','selected':[batch['rows'][0]['id']],'duplicate_reasons':{},'excluded_reasons':{}})
     result[source]=ok(base+'/imports/'+str(batch['id'])+'/action',chief,{'version':submitted['version'],'action':'confirm','reason':'Учебная независимая сверка'})
    event=result['statement']['rows'][0]['event_ids'][0]
    proposed=ok(base+'/allocations',operator,{'event_id':event,'obligation_id':obligations[kind]['id'],'amount':amount,'reason':'Учебное явное распределение '+key},201)
    approved=approve(base+'/allocations',chief,proposed)
    self.assertEqual(approved['state'],'confirmed');events.setdefault(kind,[]).append(event)
   allocate_component('entry_fee','100.00','entry')
   allocate_component('vv','200.00','vv')
   allocate_component('odo','40.00','odo-partial')
   self.assertEqual(call(base+'/markers',operator,marker_body)[0],409)
   self.assertFalse(ok(path,accountant)['capabilities']['finance_confirm'])
   self.assertFalse(ok(path,uit)['capabilities']['apply'])
   partial=ok(base+'/case-obligations/'+str(cid),candidate)['items']
   self.assertEqual(next(x for x in partial if x['kind']=='odo')['remaining_cents'],6000)
   allocate_component('odo','60.00','odo-complete')
   self.assertEqual(call(base+'/markers',operator,marker_body|{'case_version':version+1})[0],409)
   marker=ok(base+'/markers',operator,marker_body,201)
   self.assertEqual(call(base+'/markers/'+str(marker['id'])+'/review',chief,{'version':marker['version']+1,'action':'confirm','reason':'Устаревшая версия'})[0],409)
   marker=approve(base+'/markers',chief,marker);self.assertEqual(marker['state'],'confirmed')
   self.assertEqual(ok(path,accountant)['finance11_marker']['marker_id'],marker['id'])
   safe=ok(base+'/case-obligations/'+str(cid),apu);self.assertEqual(safe['status'],'confirmed_full')
   self.assertEqual(safe['full_payment_date'],today);self.assertNotIn('required_obligations',safe);self.assertNotIn('reconciled_entry_ids',safe)
   old=ok(path,accountant)
   wrong={'version':old['version'],'action':'finance_confirm','marker_id':marker['id']+1,'reason':'Учебная неверная отметка'}
   self.assertEqual(call(path+'/action',accountant,wrong)[0],409)
   self.assertFalse(ok(path,uit)['capabilities']['apply'])
   accepted=action(accountant,'finance_confirm','finance_confirmed',marker_id=marker['id'])
   self.assertEqual(accepted['decision']['effective_date'],today)
   self.assertTrue(ok(path,uit)['capabilities']['apply'])
   applied=action(uit,'apply','applied');orgid=applied['org_id'];self.assertIsNotNone(orgid)
   with app.connect() as c:
    stored=c.execute('SELECT state,org_id,checks FROM membership_cases7 WHERE id=?',(cid,)).fetchone()
    self.assertEqual((stored['state'],stored['org_id']),('applied',orgid))
    record=json.loads(stored['checks'])['finance_confirm']['marker']
    self.assertEqual(record['marker_id'],marker['id'])
    valid=ob.marker_snapshot(c,cid,version);self.assertIsNotNone(valid,'Marker must remain valid after successful apply')
    self.assertEqual(valid['marker_id'],marker['id']);self.assertEqual(len(valid['required_obligations']),3)
    self.assertEqual(set(valid['reconciled_entry_ids']),{eid for v in events.values() for eid in v})
    self.assertEqual(valid['full_payment_date'],today)
    self.assertEqual(c.execute('SELECT count(*) FROM membership_episode_events7 WHERE case_id=?',(cid,)).fetchone()[0],1)
   still=ok(base+'/case-obligations/'+str(cid),apu);self.assertEqual(still['status'],'confirmed_full')
   projection=ok(base+'/case-obligations/'+str(cid),candidate)
   self.assertEqual({x['kind']:x['remaining_cents'] for x in projection['items']},{k:0 for k in signed_amounts})
   self.assertNotIn('evidence_id',json.dumps(projection));self.assertNotIn('bank_source',json.dumps(projection));self.assertNotIn('payer_ref',json.dumps(projection))
   self.assertEqual(call(base+'/case-obligations/'+str(cid),foreign)[0],404)
  finally:server.shutdown();server.server_close();thread.join(timeout=5)

if __name__=='__main__':unittest.main()
