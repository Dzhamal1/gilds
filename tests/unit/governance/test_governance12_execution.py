import datetime as dt,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,access,authority_r,documents6,tasks6
try:import governance12_execution as g
except ImportError:g=None

class ExecutionTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(g,'Governance execution adapter missing')
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);old=app.DB;app.DB=Path(temp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART06':'1','GUILD_PART12':'1'});env.start();self.addCleanup(env.stop)
  # Prior-mode ACL stays real while parallel modules are not yet assembled.
  import next12_integration
  role_hook=patch.object(next12_integration,'extra_roles',return_value=set());role_hook.start();self.addCleanup(role_hook.stop)
  import governance12_core as core
  access.init();authority_r.init();documents6.init();tasks6.init();core.init();g.init()
  self.u={x:{'login':x,'role':r} for x,r in [('pres','president'),('exec','apu'),('ctl','kau'),('other','apu'),('gd','director'),('sec','council_secretary'),('gdsec','exec_secretary'),('dep','first_deputy')]}
  with app.connect() as c:
   for x,u in self.u.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(x,u['role'],'synthetic','synthetic'))
   access.seed_assignment(c,'pres','president','global',None)
   # Explicit synthetic employee appointments for process competence.
   for x in ('exec','ctl','other'):
    r=self.u[x]['role'];access.seed_assignment(c,x,r,'registry',1);authority_r.seed(c,x,r,'tasks_issue','process',r)
   authority_r.seed(c,'ctl','kau','regulated_execute','process','kau')
   g.seed_person(c,'pres','person-president');g.seed_officer(c,'pres','president','president','owner');g.seed_person(c,'sec','person-secretary');g.seed_officer(c,'sec','council_secretary','president','secretary')
  self.snap={'id':1,'version':2,'organ':'president','kind':'instruction','number':'УЧ-1','record_id':1,'meeting_id':1,'sha256':'a'*64,'registered_at':g.now(),'points':[{'id':11,'decision_id':1,'ordinal':1,'title':'Учебная работа','body':'Сверить учебный комплект','kind':'instruction','requires_execution':True,'source_ref':None,'source_version':None,'source_sha256':None},{'id':12,'decision_id':1,'ordinal':2,'title':'Информация','body':'К сведению','kind':'information','requires_execution':False,'source_ref':None,'source_version':None,'source_sha256':None}]}
  p=patch.object(g,'decision_snapshot',side_effect=lambda c,id,version,sha:self.snap if (id,version,sha)==(1,2,'a'*64) else g.fail(409,'Версия'));p.start();self.addCleanup(p.stop)
  p=patch.object(g,'governance_can',side_effect=lambda c,u,r,action:u['login'] in {'pres','gd'});p.start();self.addCleanup(p.stop)
  p=patch.object(g,'person_key',side_effect=lambda c,u:u['login']);p.start();self.addCleanup(p.stop)
 def draft(self):
  with app.connect() as c:
   ids=g.on_decision_registered(c,1,2,'a'*64);self.assertEqual(ids,g.on_decision_registered(c,1,2,'a'*64));self.assertEqual(len(ids),1);self.assertEqual(c.execute('SELECT count(*) FROM business_tasks6').fetchone()[0],0);return ids[0]
 def call(self,who,path='',body=None,status=200,query=None):
  with app.connect() as c:r=g.get(c,self.u[who],g.BASE+path,query or {}) if body is None else g.post(c,self.u[who],g.BASE+path,body)
  self.assertEqual(r[0],status,r[1]);return r[1]
 def act(self,who,r,action,status=200,**extra):return self.call(who,f'/{r["id"]}/action',{'action':action,'version':r['version'],'reason':'Учебное основание',**extra},status)
 def assign(self,id):
  r=self.call('pres',f'/{id}');return self.act('pres',r,'assign',executor=self.u['exec'],controller=self.u['ctl'],deadline=(dt.date.today()+dt.timedelta(days=2)).isoformat(),description='Учебная проверка комплекта')
 def test_scoped_assignment_and_transfer_candidates(self):
  id=self.draft();path=f'/{id}/candidates'
  rows=self.call('pres',path,query={'kind':['assign']})['items']
  self.assertEqual({(x['login'],x['function']) for x in rows},{('exec','executor'),('ctl','executor'),('other','executor'),('ctl','controller')})
  self.call('other',path,status=404,query={'kind':['assign']})
  r=self.assign(id)
  rows=self.call('exec',path,query={'kind':['transfer']})['items']
  self.assertEqual([(x['login'],x['role'],x['function']) for x in rows],[('other','apu','executor')])
  self.call('ctl',path,status=404,query={'kind':['transfer']})
 def test_draft_idempotent_no_task_until_explicit_assignment(self):
  id=self.draft();self.call('other',f'/{id}',status=404);r=self.assign(id)
  self.assertEqual(r['state'],'issued');self.assertTrue(r['task_id']);self.assertTrue(r['doc_id']);self.assertEqual(r['initial_deadline'],r['deadline']);self.assertEqual(r['executor'],self.u['exec']);self.act('pres',r,'assign',409,executor=self.u['exec'],controller=self.u['ctl'],deadline=r['deadline'],description='Повтор')
  with app.connect() as c:
   t=tasks6.task_row(c,r['task_id']);self.assertEqual(t['state'],'issued');self.assertTrue(g.is_anchor(c,r['doc_id']));self.assertEqual(g.anchor_ids(c,[r['doc_id'],987654]),{r['doc_id']});self.assertFalse(g.generic_task_action_allowed(c,self.u['exec'],t,'accept'));self.assertEqual(c.execute('SELECT count(*) FROM business_tasks6').fetchone()[0],1)
 def test_lifecycle_and_president_closure_only(self):
  r=self.assign(self.draft());r=self.act('exec',r,'task_action',task_action='accept',task_version=r['task']['version']);r=self.act('exec',r,'task_action',task_action='start',task_version=r['task']['version']);r=self.act('exec',r,'task_action',task_action='report',task_version=r['task']['version'],report='Учебный отчёт',evidence='Учебные сведения');self.act('ctl',r,'close',403,task_version=r['task']['version']);r=self.act('ctl',r,'task_action',task_action='return',task_version=r['task']['version']);r=self.act('exec',r,'task_action',task_action='report',task_version=r['task']['version'],report='Исправленный учебный отчёт',evidence='Проверено');r=self.act('pres',r,'close',task_version=r['task']['version']);self.assertEqual(r['state'],'closed');self.assertEqual(self.call('pres','/performance',query={'period':'7'})['current']['closed'],1)
 def test_missing_data_and_stale_assignment(self):
  self.assertIsNone(self.call('pres','/performance',query={'period':'7'})['current']['closed']);r=self.call('pres',f'/{self.draft()}');self.act('pres',r,'assign',403,executor=self.u['exec'],controller=self.u['exec'],deadline='2028-01-01',description='Независимость');r=self.assign(r['id']);self.act('pres',{**r,'version':r['version']-1},'move_deadline',409,deadline='2028-01-01');r2=self.act('pres',r,'move_deadline',deadline='2028-01-01');self.assertEqual(r2['initial_deadline'],r['initial_deadline']);self.assertEqual(r2['deadline'],'2028-01-01')
 def test_scoped_pagination_query_count_and_no_hidden_count(self):
  id=self.draft()
  with app.connect() as c:
   def run():
    queries=[];c.set_trace_callback(queries.append)
    try:status,data=g.get(c,self.u['sec'],g.BASE,{'limit':'1'});return len(queries),status,data
    finally:c.set_trace_callback(None)
   a=run()
   for n in range(99):
    for organ in ('president','director'):
     c.execute("INSERT INTO governance12_task_drafts(decision_id,decision_version,decision_sha256,point_id,organ,kind,title,body,point_sha256,created,updated) VALUES(?,2,?,1,?,'instruction','Synthetic','Synthetic',?,?,?)",(100+n*2+(organ=='director'),'a'*64,organ,'b'*64,g.now(),g.now()))
   b=run();self.assertEqual(a[2]['total'],1);self.assertEqual(b[2]['total'],100);self.assertEqual(b[2]['items'][0]['organ'],'president');self.assertLessEqual(b[0],a[0]+3,(a[0],b[0]));print('P12 execution SQL trace 1→100',a[0],b[0])
   self.assertEqual(g.get(c,self.u['other'],g.BASE,{'limit':'1'})[1]['total'],0)
   self.assertEqual(g.get(c,self.u['pres'],g.BASE,{'limit':'1'})[1]['total'],199);self.assertTrue(g.officer_read(c,self.u['pres'],'director'));self.assertFalse(g.officer_can(c,self.u['pres'],'director',{'owner','deputy'}))
 def test_legal_payout_exact_profile_source_and_stale_packet(self):
  # Actual legal workflow (not an invented payout packet). A reviewed project is not a payment.
  from test_legal10 import LegalTests,TODAY
  legal=LegalTests();legal.setUp();self.addCleanup(legal.doCleanups);self.addCleanup(legal.tearDown)
  case=legal.open(kind='cf_threat',contract_id=None,source={'kind':'manual','id':None,'version':None,'reference':'Учебная угроза'},claim_amount='50.00',fund='VV')
  from test_legal10 import file
  case=legal.upload(case,'financial_document','finance.txt');case=legal.upload(case,'court_document','final.txt');case=legal.caction(case,'upload',file=file('exact-protocol.txt','council_protocol',b'protocol'));ids=[f['id'] for f in case['files']];final=next(f['id'] for f in case['files'] if f['kind']=='court_document');protocol=next(f['id'] for f in case['files'] if f['kind']=='council_protocol')
  case=legal.caction(case,'analysis',analysis='Учебная правовая позиция',normative_basis='Учебная редакция',evidence_ids=ids);case=legal.caction(case,'event',event_kind='court_decision_final',observed_at=TODAY,reference='Учебное основание',evidence_id=final,amount='50.00');case=legal.caction(case,'verify_event','lead',event_id=case['events'][0]['id'])
  a=legal.act(legal.draft(case,'cf_payout',amount='50.00',fund='VV',evidence_ids=ids),'review')
  ref={'module':'legal10','id':a['id']};src=g.profile_source(legal.c,ref);self.assertEqual(src,legal.m.payout_snapshot(legal.c,a['id']));self.assertEqual(src['version'],a['version']);self.assertEqual(len(src['sha256']),64);self.assertEqual(src['module'],'legal10');self.assertEqual(src['links'],[{'registry':1,'entry_id':1}]);self.assertFalse(a['payment_created']);self.assertIsNone(a['sent_at'])
  record={'source_ref':ref,'source_version':src['version'],'source_sha256':src['sha256'],'decision_id':9};self.assertEqual(g.verify_source(legal.c,record),src)
  # Record an actual distinct external Council protocol through the real governance module, not a mock decision.
  import governance12_core as core,governance12_record as rec
  from test_governance12_record import RecordTests
  actual=patch.object(g,'decision_snapshot',side_effect=rec.execution_snapshot);actual.start();self.addCleanup(actual.stop)
  core.init_schema(legal.c);rec.init_schema(legal.c);g.init_schema(legal.c)
  legal.c.execute('CREATE TABLE g12_profile_applications(decision_id INTEGER PRIMARY KEY,module TEXT,source_id INTEGER,source_version INTEGER,source_sha256 TEXT,result_version INTEGER,result_sha256 TEXT,actor TEXT,stamp TEXT)')
  core.seed(legal.c,'secretary','council_secretary','council',person_key='person-secretary');core.seed(legal.c,'president','president','council',person_key='person-president')
  f=RecordTests();f.c=legal.c;f.u=lambda who:legal.u({'sec':'secretary','chair':'president'}[who]);f.seats=[core.seed_mandate(legal.c,'council','person-president' if i==0 else 'synthetic-person-'+str(i),'member'+str(i),independent=i>=4) for i in range(7)]
  m,proofs=f.meeting(kind='compensation_payout');d=f.payload(m,proofs);d.update(chair_login='president',secretary_login='secretary')
  d['questions'][0].update(source_ref=ref,source_version=src['version'],source_sha256=src['sha256'],source_payload=src['source_payload'],points=[{'kind':'profile_handoff','title':'Учебное исполнение','body':'Проверить локальное основание','requires_execution':True}])
  q=rec.create_record(legal.c,legal.u('secretary'),d);q=rec.attest(legal.c,legal.u('president'),q['id'],{'version':1,'action':'attest_chair','reason':'Учебно','evidence_id':proofs['chair_signature']});q=rec.attest(legal.c,legal.u('secretary'),q['id'],{'version':2,'action':'attest_secretary','reason':'Учебно','evidence_id':proofs['secretary_signature']});decision=q['decisions'][0]
  self.assertEqual(legal.c.execute('SELECT count(*) FROM governance12_task_drafts WHERE decision_id=?',(decision['id'],)).fetchone()[0],1)
  # Legally non-effective local application must bind exact protocol bytes; no payment/dispatch created.
  result=legal.act(a,'council_record','secretary',governance_decision_id=decision['id'],evidence_id=protocol)
  self.assertEqual(result['state'],'authorized_local');self.assertFalse(result['payment_created']);self.assertIsNone(result['sent_at'])
  applied=g.profile_source(legal.c,ref);self.assertGreater(applied['version'],src['version']);self.assertNotEqual(applied['sha256'],src['sha256'])
  record['decision_id']=decision['id'];self.assertEqual(g.verify_source(legal.c,record)['confirmed_application']['result_sha256'],applied['sha256'])
  # Existing action source version must not survive any subsequent unrelated case mutation.
  legal.c.execute('UPDATE legal10_cases SET version=version+1 WHERE id=?',(case['id'],))
  with self.assertRaises(g.Reject):g.verify_source(legal.c,record)
 def test_revoked_global_president_not_restored_by_officer_grant(self):
  with app.connect() as c:
   self.assertTrue(g.officer_can(c,self.u['pres'],'president',{'owner'}));self.assertEqual(g.extra_roles(c,'pres'),set())
   c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='pres' AND role='president'",(g.now(),));self.assertFalse(g.officer_can(c,self.u['pres'],'president',{'owner'}));self.assertFalse(g.officer_read(c,self.u['pres'],'director'));self.assertEqual(g.extra_roles(c,'pres'),set());self.assertEqual(g.execution_scope(c,self.u['pres']),('0',{}))
 def test_president_documentary_record_drafts_only_after_independent_registration(self):
  import base64,governance12_core as core
  core.init()
  # Remove only decision/core seams for this real non-collegiate documentary lifecycle.
  self.snap['owner']=self.u['pres']
  with app.connect() as c:
   g.seed_person(c,'pres','person-president');g.seed_person(c,'sec','person-secretary');g.seed_officer(c,'pres','president','president','owner');g.seed_officer(c,'sec','council_secretary','president','secretary')
   body={'organ':'president','title':'Учебное поручение Президента','number':'P-001','meeting_date':dt.date.today().isoformat(),'points':[{'title':'Учебный пункт','body':'Учебная работа','kind':'instruction','requires_execution':True,'source_ref':None,'source_version':None,'source_sha256':None}],'evidence':{'name':'external.txt','mime':'text/plain','content_b64':base64.b64encode(b'Synthetic external record').decode()},'reason':'Учебное основание'}
   with patch.object(g,'decision_snapshot',side_effect=g.noncollegiate_snapshot):
    status,r=g.post(c,self.u['pres'],g.BASE+'/orders',body);self.assertEqual(status,201,r);self.assertEqual(c.execute('SELECT count(*) FROM governance12_task_drafts').fetchone()[0],0)
    payload={'action':'register','version':r['version'],'reason':'Учебная регистрация','evidence':{'name':'attest.txt','mime':'text/plain','content_b64':base64.b64encode(b'Synthetic independent attestation').decode()}}
    self.assertEqual(g.post(c,self.u['pres'],g.BASE+'/orders/'+str(r['id'])+'/action',payload)[0],403)
    status,r=g.post(c,self.u['sec'],g.BASE+'/orders/'+str(r['id'])+'/action',payload);self.assertEqual(status,200,r);self.assertEqual(r['state'],'registered');self.assertEqual(c.execute('SELECT count(*) FROM governance12_task_drafts').fetchone()[0],1);self.assertEqual(c.execute('SELECT count(*) FROM business_tasks6').fetchone()[0],0)
 def test_officer_list_loads_evidence_and_permissions_in_bounded_queries(self):
  import base64
  with app.connect() as c:
   def make(i):
    payload={'organ':'president','title':'Учебное поручение','number':'BATCH-'+str(i),'meeting_date':dt.date.today().isoformat(),'points':[{'title':'Учебный пункт','body':'Учебная работа','kind':'instruction','requires_execution':True,'source_ref':None,'source_version':None,'source_sha256':None}],'evidence':{'name':'synthetic.txt','mime':'text/plain','content_b64':base64.b64encode(b'Synthetic test document').decode()},'reason':'Учебное основание'}
    code,result=g.post(c,self.u['pres'],g.BASE+'/orders',payload)
    self.assertEqual(code,201,result)
   def listing():
    traces=[];c.set_trace_callback(traces.append)
    try:code,result=g.get(c,self.u['sec'],g.BASE+'/orders',{'limit':'100'})
    finally:c.set_trace_callback(None)
    self.assertEqual(code,200,result)
    return len([q for q in traces if q.lstrip().upper().startswith(('SELECT','WITH'))]),result
   make(0);a,first=listing()
   for n in range(1,21):make(n)
   b,rows=listing();self.assertEqual((first['total'],rows['total']),(1,21))
   self.assertTrue(all(x['organ']=='president' and x['capabilities']['register'] and len(x['evidence'])==1 for x in rows['items']))
   self.assertTrue(all('content' not in x['evidence'][0] and 'person_key' not in x['evidence'][0] for x in rows['items']))
   print('P12 officer list SQL SELECT 1→21',a,b)
   self.assertLessEqual(b,a+3)
   self.assertEqual(g.get(c,self.u['other'],g.BASE+'/orders',{})[1]['total'],0)
if __name__=='__main__':unittest.main()
