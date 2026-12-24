"""Part 8 isolated launcher, fixture, access, recovery and legacy-mode validation."""
import contextlib,os,pathlib,sqlite3,tempfile,unittest,subprocess,sys,json,threading
from unittest.mock import patch
import wizard as w
class Part8Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.tmp.name)/'work')
  self.env=patch.dict(os.environ,{'GUILD_PART08':'1','GUILD_AI_KEY':'fake','GUILD_TOKEN':'fake'});self.env.start()
  import app
  self.old=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old;self.env.stop();self.tmp.cleanup()
 def test_marker(self):
  db=self.work/'renamed.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c,c:
   c.execute('CREATE TABLE part8_training(marker TEXT PRIMARY KEY NOT NULL)');c.execute("INSERT INTO part8_training VALUES('gilds-part08-synthetic-v1')")
  for kwargs in ({},{'part2':True},{'part3':True},{'part4':True},{'part5':True},{'part6':True},{'part7':True}):
   with self.assertRaises(RuntimeError):w.bind(db,**kwargs)
  env=dict(os.environ)
  for i in range(2,9):env.pop('GUILD_PART0'+str(i),None)
  proc=subprocess.run([sys.executable,str(w.ROOT/'source/pilot.py'),'backup','--db',str(db),'--destination',str(self.work/'copy.sqlite3')],env=env,capture_output=True,timeout=10)
  self.assertNotEqual(proc.returncode,0);self.assertFalse((self.work/'copy.sqlite3').exists())
  w.bind(db,part8=True)
  for key in ['GUILD_PART0'+str(i) for i in range(2,9)]+['GUILD_PILOT_OFFLINE']:self.assertEqual(os.environ.get(key),'1')
  for key in ('GUILD_TOKEN','GUILD_AI_KEY'):self.assertNotIn(key,os.environ)
  with contextlib.closing(sqlite3.connect(db)) as c,c:c.execute("INSERT INTO part8_training VALUES('bad')")
  with self.assertRaises(RuntimeError):w.bind(db,part8=True)
 def test_seed_and_recovery(self):
  import app,portal,risks8,portfolio8,import8
  old,_=w.init_part7(self.work);prior=old.read_bytes();self.assertNotIn('GUILD_PART08',os.environ)
  db,creds=w.init_part8(self.work);self.assertEqual(old.read_bytes(),prior);self.assertEqual(db.name,'pilot-part08.sqlite3');self.assertEqual(len(creds),22)
  actor=lambda label:next(x for x in creds if x['label']==label)
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT marker FROM part8_training').fetchone()[0],'gilds-part08-synthetic-v1')
   self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('part2_training','part3_training','part4_training','part5_training','part6_training','part7_training')").fetchone()[0],0)
   self.assertEqual(c.execute('SELECT count(*) FROM membership_cases7').fetchone()[0],2)
   self.assertGreaterEqual(c.execute('SELECT count(*) FROM co_unique_keys').fetchone()[0],10)
   a=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART5-DEMO-C4'").fetchone()[0];b=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART3-DEMO-C3'").fetchone()[0]
   assignments=c.execute('SELECT function,login FROM risk_assignments8 WHERE contract_id=?',(a,)).fetchall();self.assertEqual({x['function'] for x in assignments},{'monitor','lead','chief'});self.assertEqual(len({x['login'] for x in assignments}),3)
   self.assertEqual(c.execute('SELECT count(*) FROM risk_cases8 WHERE contract_id=?',(a,)).fetchone()[0],0)
   br=c.execute('SELECT id FROM risk_cases8 WHERE contract_id=?',(b,)).fetchone()[0];self.assertEqual(risks8.get(c,actor('КАУ А'),f'/api/risks8/{br}',{})[0],404)
   self.assertEqual(risks8.get(c,actor('КАУ Б'),f'/api/risks8/{br}',{})[0],200)
   self.assertEqual(c.execute("SELECT count(*) FROM risk_rules8 WHERE state='active'").fetchone()[0],2)
   for who in creds:
    account=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone();self.assertEqual(account['hash'],portal.digest(who['password'],account['salt']))
  with self.assertRaises(RuntimeError):w.bind(old,part8=True)
  with self.assertRaises(RuntimeError):w.bind(db,part7=True)
  with self.assertRaises(RuntimeError):w.init_part8(self.work)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part8_password(self.work,db,creds[-1]['login'])
  password=w.reset_part8_password(self.work,db,creds[-1]['login']);restored=w.restore_training_check(self.work,db,part8=True);self.assertEqual(w.health(restored),w.health(db))
  w.bind(restored,part8=True)
  with app.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM risk_cases8').fetchone()[0],1)
  with self.assertRaises(RuntimeError):w.restore_training_check(self.work,db,part7=True)
  diary=(self.work/'journal.jsonl').read_text();self.assertNotIn(password,diary);self.assertFalse(any(x['password'] in diary for x in creds))
 def test_live_routes_risk_and_import_scope(self):
  import app,suite,contracts
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  db,creds=w.init_part8(self.work)
  with app.connect() as c:
   a=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART5-DEMO-C4'").fetchone()[0]
   b=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART3-DEMO-C3'").fetchone()[0]
   c1=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART3-DEMO-C1'").fetchone()[0]
   c2=c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART3-DEMO-C2'").fetchone()[0]
   rule=c.execute("SELECT id FROM risk_rules8 WHERE key='deadline' AND state='active'").fetchone()[0];version=contracts.raw(c,a,4)['version'];br=c.execute('SELECT id FROM risk_cases8 WHERE contract_id=?',(b,)).fetchone()[0];bid=c.execute('SELECT id FROM import_batches8').fetchone()[0]
  http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  def call(path,token='',body=None):
   req=Request(f'http://127.0.0.1:{http.server_port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
   try:
    with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,json.loads(res.read())
   except HTTPError as e:
    with e:return e.code,json.loads(e.read())
  def ok(path,token='',body=None,expected=200):
   code,data=call(path,token,body);self.assertEqual(code,expected,path);return data
  def login(label):
   who=next(x for x in creds if x['label']==label);return ok('/api/login',body={'login':who['login'],'password':who['password']})['token']
  try:
   monitor,lead,chief,foreign,uit,member=(login(x) for x in ('КАУ А','КАУ А — ведущий специалист','КАУ А — второй проверяющий','КАУ Б','УИТ','Член А'))
   base='/api/risks8';self.assertEqual(call('/api/notifications-r')[0],401);self.assertEqual(call('/api/notifications-r',member)[0],200);self.assertEqual(call(base)[0],401);self.assertTrue(ok('/api/suite/dashboard',monitor)['part08'])
   self.assertEqual(call(base+'/'+str(br),monitor)[0],404);self.assertEqual(call(base+'/'+str(br),foreign)[0],200)
   res=ok(base,monitor,{'contract_id':a,'contract_version':version,'rule_id':rule,'reason':'Учебный сигнал на текущем стенде'},201);self.assertEqual(res['observation']['classification'],'signal');case=res['case'];path=f'{base}/{case["id"]}/action'
   case=ok(path,monitor,{'action':'verify','version':case['version'],'reason':'Учебная сверка'})
   case=ok(path,lead,{'action':'assess','version':case['version'],'reason':'Учебная оценка','outcome':'confirmed','priority':'high','summary':'Учебное ручное заключение'})
   self.assertEqual(call(path,lead,{'action':'confirm','version':case['version'],'reason':'Попытка самоподтверждения'})[0],403)
   case=ok(path,chief,{'action':'confirm','version':case['version'],'reason':'Учебное независимое подтверждение'});self.assertEqual(case['state'],'confirmed');self.assertEqual(ok(base,member)['total'],0)
   comp=ok(f'/api/portfolio8/contracts/{c2}/compare',monitor);self.assertEqual(comp['previous']['id'],c1);self.assertEqual(comp['previous']['difference']['price'],'1000.00')
   imp=ok(f'/api/import8/{bid}',monitor);row=imp['rows'][0];self.assertEqual(row['changes']['price'],{'old':'1000.00','new':'1100.00'});self.assertEqual(row['state'],'staged')
   self.assertEqual(call(f'/api/import8/{bid}',foreign)[0],404);self.assertNotIn('1100.00',json.dumps(ok(f'/api/import8/{bid}',uit)))
   ok('/api/logout',monitor,{});self.assertEqual(call(base,monitor)[0],401)
  finally:http.shutdown();http.server_close();thread.join(timeout=5)
