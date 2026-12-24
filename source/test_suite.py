import unittest,tempfile,pathlib,threading,urllib.request,urllib.error,json,secrets
import app,suite,portal
from http.server import ThreadingHTTPServer
class SuiteTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=pathlib.Path(self.tmp.name)/'pilot-suite.sqlite3'
  suite.init();self.pw=secrets.token_urlsafe(24)
  for login,role in [('admin','uit'),('boss','president'),('project','project'),('apu','apu')]:portal.add_user(login,role,self.pw)
  with app.connect() as c:
   self.a=app.create(c,{'registry':1,'title':'Организация А','source':'synthetic','data':{'registry_number':'A','inn':'A'}})
   self.b=app.create(c,{'registry':1,'title':'Организация Б','source':'synthetic','data':{'registry_number':'B','inn':'B'}})
  self.s=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);self.th=threading.Thread(target=self.s.serve_forever,daemon=True);self.th.start()
  self.base='http://127.0.0.1:'+str(self.s.server_port)
 def tearDown(self):
  self.s.shutdown();self.s.server_close();self.th.join();portal.SESSIONS.clear();app.DB=self.old;self.tmp.cleanup()
 def call(self,path,t=None,d=None,expected=200,raw=False):
  req=urllib.request.Request(self.base+path,data=None if d is None else json.dumps(d).encode(),headers={'Authorization':'Bearer '+(t or ''),'Content-Type':'application/json'})
  try:
   with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=15) as r:status=r.status;b=r.read()
  except urllib.error.HTTPError as e:status=e.code;b=e.read()
  self.assertEqual(status,expected,(path,b));return b if raw else json.loads(b)
 def login(self,l,p=None):return self.call('/api/login',d={'login':l,'password':p or self.pw})['token']
 def test_shell_assets_and_dashboard(self):
  for p in ['/','/suite.css','/suite.js','/module/sed6','/legacy-portal']:self.assertTrue(self.call(p,raw=True))
  self.call('/api/suite/dashboard',expected=401);boss=self.login('boss');d=self.call('/api/suite/dashboard',boss);self.assertEqual(d['role_id'],'president');self.assertEqual(next(x for x in d['counts'] if x['registry']==1)['count'],2)
  self.call('/api/suite/accounts',boss,expected=403)
  self.call('/api/suite/account',boss,{'action':'create','login':'x','role':'uit'},403)
  self.assertTrue(self.call('/api/suite/assistants',boss));a=self.call('/api/suite/assistant',boss,{'agent':'AI-president'});self.assertIn('Локальный анализ',a['mode'])
  self.call('/api/suite/assistant',boss,{'agent':'AI-council'},403)
 def test_accounts_lifecycle_and_scope(self):
  admin=self.login('admin');project=self.login('project')
  d=self.call('/api/suite/dashboard',project);self.assertEqual(next(x for x in d['counts'] if x['registry']==1)['count'],0)
  self.call('/api/suite/account',admin,{'action':'grant','login':'project','entry':self.a})
  d=self.call('/api/suite/dashboard',project);self.assertEqual(next(x for x in d['counts'] if x['registry']==1)['count'],1)
  self.assertNotIn('Организация Б',json.dumps(d,ensure_ascii=False))
  self.call('/api/suite/account',admin,{'action':'revoke','login':'project','entry':self.a})
  d=self.call('/api/suite/account',admin,{'action':'create','login':'member-a','role':'member','organization':self.a})
  m=self.login('member-a',d['password']);v=self.call('/api/suite/dashboard',m);self.assertEqual(v['member']['organization'],'Организация А');self.assertNotIn('Организация Б',json.dumps(v,ensure_ascii=False))
  self.call('/api/suite/accounts',m,expected=403)
  self.call('/api/suite/account',admin,{'action':'disable','login':'member-a'});self.call('/api/suite/dashboard',m,expected=401)
  self.call('/api/suite/account',admin,{'action':'enable','login':'member-a'});m=self.login('member-a',d['password'])
  reset=self.call('/api/suite/account',admin,{'action':'reset','login':'member-a'});self.call('/api/suite/dashboard',m,expected=401)
  m=self.login('member-a',reset['password']);new=secrets.token_urlsafe(24);self.call('/api/suite/password',m,{'old':reset['password'],'new':new});self.call('/api/suite/dashboard',m,expected=401);self.login('member-a',new)
  self.call('/api/suite/account',admin,{'action':'disable','login':'admin'},400)
  a=self.call('/api/suite/accounts',admin);self.assertNotIn('hash',str(a));self.assertNotIn('password',str(a['accounts']))
  self.assertGreaterEqual(len(a['history']),7)
 def test_import_review_permissions_idempotence(self):
  admin=self.login('admin');apu=self.login('apu');boss=self.login('boss')
  record={'source':'registry','external_id':'synthetic-70','record':{'registry':1,'title':'Организация В','source':'synthetic','data':{'registry_number':'C','inn':'C'}}}
  x=self.call('/api/suite/import-batch',admin,{'rows':[record]})
  y=self.call('/api/suite/import-batch',admin,{'rows':[record]});self.assertEqual(x,y)
  self.call('/api/suite/import-batch',apu,{'rows':[record]},403)
  rid=x['ids'][0]
  self.assertNotIn('record',self.call('/api/suite/imports',admin)[0])
  self.assertEqual(self.call('/api/suite/imports',apu)[0]['record']['title'],'Организация В')
  review={'id':rid,'action':'accept','note':'Проверено на учебных данных'}
  self.call('/api/suite/import-review',boss,review,403)
  self.call('/api/suite/import-review',admin,review,403)
  self.assertEqual(self.call('/api/suite/import-review',apu,review)['state'],'accepted')
  self.call('/api/suite/import-review',apu,review,400)
  d=self.call('/api/records?registry=1',apu);self.assertEqual(len([r for r in d if r['title']=='Организация В']),1)
if __name__=='__main__':unittest.main()
