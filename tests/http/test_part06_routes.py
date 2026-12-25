"""Loopback tests for the isolated Part6 HTTP surface; synthetic data only."""
import json,os,pathlib,tempfile,threading,unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
import app,portal,suite

class Part06Routes(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old_db=app.DB;self.keys=tuple('GUILD_PART0'+str(n) for n in range(2,7));self.env={k:os.environ.get(k) for k in self.keys}
  for k in self.keys:os.environ.pop(k,None)
  os.environ['GUILD_PART06']='1';app.DB=pathlib.Path(self.tmp.name)/'synthetic.sqlite3';suite.init()
  self.http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.http.server_port)
 def tearDown(self):
  self.http.shutdown();self.http.server_close();self.thread.join();portal.SESSIONS.clear();app.DB=self.old_db
  for k,v in self.env.items():
   if v is None:os.environ.pop(k,None)
   else:os.environ[k]=v
  self.tmp.cleanup()
 def call(self,path,t='',body=None):
  req=Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
  try:
   with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,res.read()
  except HTTPError as e:
   with e:return e.code,e.read()
 def ok(self,path,t='',body=None):
  code,data=self.call(path,t,body);self.assertEqual(code,200,(path,code,data));return json.loads(data)
 def test_gate_requires_session_and_part6_implies_prior_modes(self):
  self.assertTrue(suite.part05_enabled());self.assertTrue(suite.part04_enabled());self.assertTrue(suite.part03_enabled());self.assertTrue(suite.part02_enabled())
  for p in ('/api/documents6','/api/documents6/templates','/api/documents6/1','/api/tasks6','/api/tasks6/1','/api/notifications6'):
   self.assertEqual(self.call(p)[0],401,p)
  for p in ('/api/sed','/api/sed6/detail','/api/workflow','/api/records?registry=1','/api/documents6/1/unknown'):
   self.assertEqual(self.call(p)[0],404,p)
  self.assertEqual(self.call('/api/documents6/templates',body={})[0],404)
 def test_task_read_temporary_error_reports_service_busy(self):
  import sqlite3,tasks6
  from unittest.mock import patch
  import part6_launch
  for k in self.keys:os.environ[k]='1'
  with app.connect() as c:rows={x['label']:x for x in part6_launch.seed(c)}
  x=rows['Президент']
  token=self.ok('/api/login',body={'login':x['login'],'password':x['password']})['token']
  with patch.object(tasks6,'get_list',side_effect=sqlite3.OperationalError('database is locked')):
   code,raw=self.call('/api/tasks6',token)
  self.assertEqual(code,503,raw)
  self.assertIn('request_id',json.loads(raw))
  self.assertEqual(self.call('/api/tasks6',token)[0],200)

 def test_previous_mode_does_not_open_part6(self):
  os.environ.pop('GUILD_PART06');os.environ['GUILD_PART05']='1'
  for p in ('/api/documents6','/api/documents6/1','/api/tasks6','/api/notifications6'):
   self.assertEqual(self.call(p)[0],404,p)
  self.assertEqual(self.call('/api/tasks6',body={})[0],404)
 def test_seeded_role_counts_search_files_and_actions(self):
  import part6_launch
  from urllib.parse import quote
  for k in self.keys:os.environ[k]='1'
  with app.connect() as c:rows={x['label']:x for x in part6_launch.seed(c)}
  def login(label):
   x=rows[label];return self.ok('/api/login',body={'login':x['login'],'password':x['password']})['token']
  pres=login('Президент');apu=login('АПУ А');member=login('Член А');uit=login('УИТ');kau=login('КАУ А')
  dr=self.ok('/api/documents6',pres)['items'];other=next(x for x in dr if 'обращение Б' in x['title']);own=next(x for x in dr if 'в работе' in x['title'])
  for token in (apu,member,kau):
   self.assertEqual(self.call('/api/documents6/'+str(other['id']),token)[0],404)
   self.assertEqual(self.call('/api/documents6/'+str(other['id'])+'/export',token)[0],404)
   self.assertNotIn(other['id'],[x['id'] for x in self.ok('/api/workspace5/search?q='+quote(other['title']),token)['items'] if x['section']=='documents6'])
  self.assertIn(other['id'],[x['id'] for x in self.ok('/api/workspace5/search?q='+quote(other['title']),pres)['items'] if x['section']=='documents6'])
  self.assertNotIn(other['title'],json.dumps(self.ok('/api/documents6',uit),ensure_ascii=False))
  d=self.ok('/api/documents6/'+str(own['id']),member);self.assertNotIn('Учебная резолюция',json.dumps(d,ensure_ascii=False))
  for token in (pres,apu,member,uit,kau):
   dash=self.ok('/api/workspace5/dashboard',token); counts={x['section']:x['count'] for x in dash['registries']}
   for section,route in [('documents6','/api/documents6'),('tasks6','/api/tasks6')]:
    if section in counts:self.assertEqual(counts[section],self.ok(route,token)['total'])
   self.assertEqual(dash['unread'],self.ok('/api/notifications6',token)['unread'])
   da=self.ok('/api/documents6?filter=action',token)['total'];ta=self.ok('/api/tasks6?filter=action',token)['total'] if 'tasks6' in counts else 0
   self.assertEqual(dash['action_count'],da+ta,(dash['role'],dash['action_items']))

 def test_roles_visible_dashboard_and_session_rotation(self):
  import part5_launch
  # Seed known prior data independent of Part6 synthetic cases, then inspect new empty registers.
  os.environ.pop('GUILD_PART06');os.environ['GUILD_PART05']='1';os.environ['GUILD_PART04']='1'
  try:
   with app.connect() as c: rows={x['label']:x for x in part5_launch.seed(c)}
  finally:
   os.environ.pop('GUILD_PART05',None);os.environ.pop('GUILD_PART04',None);os.environ['GUILD_PART06']='1'
  for label in ('Президент','УИТ','АПУ А','КАУ А','Член А'):
   row=rows[label];t=self.ok('/api/login',body={'login':row['login'],'password':row['password']})['token'];self.assertTrue(self.ok('/api/suite/dashboard',t)['part06']);d=self.ok('/api/workspace5/dashboard',t);self.assertIn('documents6',[x['section'] for x in d['registries']]);self.assertIn('notifications6',[x['section'] for x in d['registries']]);self.assertEqual(self.ok('/api/documents6',t)['total'],0);self.assertEqual(self.ok('/api/notifications6',t)['unread'],0);self.ok('/api/logout',t,{})
  row=rows['АПУ А / КАУ Б'];t=self.ok('/api/login',body={'login':row['login'],'password':row['password']})['token'];new=self.ok('/api/access/switch',t,{'role':'kau'})['token'];self.assertEqual(self.call('/api/documents6',t)[0],401);self.assertEqual(self.call('/api/tasks6',t)[0],401);self.assertEqual(self.call('/api/notifications6',t)[0],401);self.assertEqual(self.call('/api/documents6',new)[0],200)

if __name__=='__main__':unittest.main()
