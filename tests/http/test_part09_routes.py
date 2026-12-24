"""Part9 isolated fixture and API route contracts; HTTP wizard integration tested separately."""
import os,tempfile,unittest,datetime as dt
from pathlib import Path
from unittest.mock import patch
import app,access,portal,organization as org,membership7_access as mem
import control9_schedule as schedule,control9_findings as findings,control9_acts as acts,control9_member as requests

class Part09FixtureTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  environment=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART07':'1','GUILD_PART08':'1','GUILD_PART09':'1'});environment.start();self.addCleanup(environment.stop)
  access.init();mem.init();schedule.init();findings.init();acts.init();requests.init()
  self.creds=[]
  with app.connect() as c:
   for label,login,role in [('Президент','pres','president'),('Член А','membera','member'),('Член Б','memberb','member')]:
    c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,'00',portal.digest('Synthetic', '00')))
    self.creds.append({'label':label,'login':login,'role':role,'password':'Synthetic'})
   self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','member_status':'Действующий','member_since':'2020-01-01','level_vv':1})
   self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','member_status':'Действующий','member_since':'2020-01-01','level_vv':1})
   for w,i in [('membera',self.a),('memberb',self.b)]:
    c.execute('INSERT INTO member_accounts VALUES(?,?,1)',(w,i))
    with patch.dict(os.environ,{'GUILD_PART07':'0'}):access.seed_assignment(c,w,'member','organization',i,end=access.future(3650))
   access.seed_assignment(c,'pres','president','global',None);mem.seed_existing(c)
   try:import part9_launch
   except ImportError:self.fail('Part9 fixture absent')
   self.creds=part9_launch.seed(c,self.creds)
  self.u={x['label']:{'login':x['login'],'role':x['role']} for x in self.creds}
 def get(self,m,w,p='',status=200):
  with app.connect() as c:result=m.get(c,self.u[w],m.BASE+p,{})
  self.assertEqual(result[0],status,result[1]);return result[1]
 def test_isolated_route_scope_and_issued_member_copy(self):
  a=self.get(acts,'КК А — проверяющий')['items'];b=self.get(acts,'КК Б — проверяющий')['items']
  self.assertEqual(len(a),1);self.assertEqual(len(b),1);self.assertEqual(a[0]['organization'],self.a);self.assertEqual(b[0]['organization'],self.b)
  self.get(acts,'КК Б — проверяющий','/'+str(a[0]['id']),404)
  self.get(acts,'КК — конфликт интересов','/'+str(a[0]['id']),404)
  self.assertEqual(self.get(acts,'Президент')['total'],2)
  issued=self.get(acts,'Член А')['items'];self.assertEqual(len(issued),1);self.assertEqual(self.get(acts,'Член Б')['total'],0)
  public=self.get(acts,'Член А','/'+str(a[0]['id']));self.assertNotIn('analysis',public);self.assertTrue(public['local_only'])
  self.get(acts,'Член Б','/'+str(a[0]['id']),404)
  self.assertEqual(self.get(acts,'ГД — контрольные мероприятия')['total'],0)
  self.assertEqual(self.get(findings,'КК А — проверяющий')['total'],1)
  self.assertEqual(self.get(findings,'КК Б — проверяющий')['total'],0)
  self.assertEqual(self.get(findings,'Член А')['total'],0)
 def test_schedule_plan_act_history_no_real_delivery(self):
  with app.connect() as c:
   narrow={r['login'] for r in c.execute('SELECT login FROM control9_narrow_accounts')};self.assertEqual(narrow,{x['login'] for x in self.creds if x['label'] not in {'Президент','Член А','Член Б'}})
   p=c.execute('SELECT state FROM control9_plans').fetchall();self.assertEqual([x['state'] for x in p],['approved'])
   ids=[r['id'] for r in c.execute("SELECT id FROM control9_inspections WHERE state='completed'")];self.assertEqual(len(ids),2)
   for id in ids:
    r=schedule.row(c,'inspections',id);self.assertTrue(r['completed_at']);self.assertTrue(r['notice']);self.assertTrue(r['answers'])
   self.assertEqual(c.execute('SELECT count(*) FROM act_handoffs9').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT count(*) FROM act_copies9').fetchone()[0],2)
   with patch.dict(os.environ,{'GUILD_PART09':'0'}):
    for m in (schedule,findings,acts,requests):self.assertEqual(m.get(c,self.u['Президент'],m.BASE,{})[0],403)
 def test_http_gate_and_narrow_scoped_routes_when_integrated(self):
  import suite,json,threading
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  if not hasattr(suite,'part09_enabled'):self.skipTest('Part9 suite integration not yet present in isolated module tree; rerun in integrated tree')
  http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
  thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  self.addCleanup(http.server_close);self.addCleanup(thread.join);self.addCleanup(http.shutdown);self.addCleanup(portal.SESSIONS.clear)
  opener=build_opener(ProxyHandler({}));base='http://127.0.0.1:'+str(http.server_port)
  def call(path,token='',body=None):
   req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
   try:
    with opener.open(req,timeout=10) as r:return r.status,r.read()
   except HTTPError as e:
    with e:return e.code,e.read()
  def login(label):
   x=next(x for x in self.creds if x['label']==label)
   code,data=call('/api/login',body={'login':x['login'],'password':x['password']})
   self.assertEqual(code,200,(label,data));return json.loads(data)['token']
  for m in (schedule,findings,acts,requests):self.assertEqual(call(m.BASE)[0],401)
  a=login('КК А — проверяющий');b=login('КК Б — проверяющий');m=login('Член А')
  code,data=call(acts.BASE,a);self.assertEqual(code,200,data);own=json.loads(data)['items'][0]['id']
  self.assertEqual(call(acts.BASE+'/'+str(own),b)[0],404)
  self.assertEqual(call('/api/organizations',a)[0],403)
  lead=login('КАУ А — руководитель проверки');direction=login('КАУ — направление 4')
  for token in (lead,direction):
   self.assertEqual(call('/api/contracts',token)[0],403)
   self.assertEqual(call(schedule.BASE+'/inspections',token)[0],200)
  code,data=call(acts.BASE+'/'+str(own),m);self.assertEqual(code,200,data);self.assertNotIn('analysis',json.loads(data))
  # Exercise the actual HTTP request workflow on the completed synthetic inspection.
  chair=login('КК А — председатель');secretary=login('КК А — секретарь');member_b=login('Член Б')
  code,data=call(schedule.BASE+'/inspections',a);self.assertEqual(code,200,data);inspection=json.loads(data)['items'][0]
  proof={'name':'training-proof.txt','mime':'text/plain','content_b64':'U3ludGhldGljIHByb29m'}
  def req(path,token,body=None,status=200):
   code,data=call(requests.BASE+path,token,body);self.assertEqual(code,status,data);return json.loads(data)
  request=req('',a,{'inspection_id':inspection['id'],'inspection_version':inspection['version'],'kind':'remediation','recipient_login':self.u['Член А']['login'],'subject':'Учебное устранение','request':'Вымышленный документ об устранении','days':5,'reason':'Учебная проверка API'},201)
  path='/'+str(request['id']);action=path+'/action'
  def transition(token,row,name,**extra):return req(action,token,{'action':name,'version':row['version'],'reason':'Учебная проверка API',**extra})
  req(path,m,status=404);req(path,b,status=404);req(path,member_b,status=404)
  request=transition(chair,request,'approve');request=transition(secretary,request,'deliver',evidence=proof)
  public=req(path,m);self.assertEqual(public['state'],'delivered');self.assertEqual(public['version'],1);self.assertTrue(public['local_only']);self.assertNotIn('history',public);self.assertNotIn('delivery_evidence',public)
  public=transition(m,public,'submit',text='Учебный ответ',evidence=[proof]);self.assertEqual(public['state'],'submitted')
  request=req(path,chair);request=transition(chair,request,'verify',comment='Учебный комплект проверен')
  self.assertEqual(request['state'],'verified');self.assertTrue(request['local_only']);self.assertIsNotNone(request['delivered_at'])
  req(path,b,status=404);req(path,member_b,status=404)
  eid=request['responses'][0]['evidence'][0]['id'];code,data=call(requests.BASE+path+'/evidence/'+str(eid),m);self.assertEqual(code,200);self.assertEqual(data,b'Synthetic proof')
  with app.connect() as c:
   self.assertEqual(c.execute("SELECT count(*) FROM control9_member_events WHERE request_id=? AND action='deliver'",(request['id'],)).fetchone()[0],1)
   c.execute('UPDATE membership_current7 SET episode=episode+1 WHERE org_id=?',(self.a,))
  self.assertIn(call(requests.BASE+path,m)[0],(403,404))
  with patch.dict(os.environ,{'GUILD_PART09':'0'}):
   for mod in (schedule,findings,acts,requests):self.assertEqual(call(mod.BASE,a)[0],404)
