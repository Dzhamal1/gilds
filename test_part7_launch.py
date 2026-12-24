"""Part 7 exclusive fixture and local wizard isolation."""
import contextlib,os,pathlib,sqlite3,tempfile,unittest,subprocess,sys
from unittest.mock import patch
import wizard as w

class Part7Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.tmp.name)/'work')
  self.env=patch.dict(os.environ,{'GUILD_PART07':'1','GUILD_AI_KEY':'fake','GUILD_TOKEN':'fake'});self.env.start()
  import app
  self.old=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old;self.env.stop();self.tmp.cleanup()
 def test_marker(self):
  db=self.work/'renamed.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c,c:
   c.execute('CREATE TABLE part7_training(marker TEXT PRIMARY KEY NOT NULL)');c.execute("INSERT INTO part7_training VALUES('gilds-part07-synthetic-v1')")
  for kwargs in ({},{'part2':True},{'part3':True},{'part4':True},{'part5':True},{'part6':True}):
   with self.assertRaises(RuntimeError):w.bind(db,**kwargs)
  env=dict(os.environ)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04','GUILD_PART05','GUILD_PART06','GUILD_PART07','GUILD_PART08'):env.pop(key,None)
  proc=subprocess.run([sys.executable,str(w.ROOT/'source/pilot.py'),'backup','--db',str(db),'--destination',str(self.work/'copy.sqlite3')],env=env,capture_output=True,timeout=10)
  self.assertNotEqual(proc.returncode,0);self.assertFalse((self.work/'copy.sqlite3').exists())
  w.bind(db,part7=True)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04','GUILD_PART05','GUILD_PART06','GUILD_PART07','GUILD_PILOT_OFFLINE'):self.assertEqual(os.environ.get(key),'1')
  for key in ('GUILD_TOKEN','GUILD_AI_KEY','GUILD_PART08'):self.assertNotIn(key,os.environ)
  with contextlib.closing(sqlite3.connect(db)) as c,c:c.execute("INSERT INTO part7_training VALUES('bad')")
  with self.assertRaises(RuntimeError):w.bind(db,part7=True)
 def test_seed_and_recovery(self):
  import app,portal,access,membership7,membership7_access as policy,selfcontrol7
  old,_=w.init_part6(self.work);prior=old.read_bytes();self.assertNotIn('GUILD_PART07',os.environ)
  db,creds=w.init_part7(self.work);self.assertEqual(old.read_bytes(),prior);self.assertEqual(db.name,'pilot-part07.sqlite3');self.assertEqual(len(creds),20)
  actor=lambda label:next(x for x in creds if x['label']==label)
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT marker FROM part7_training').fetchone()[0],'gilds-part07-synthetic-v1')
   self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('part2_training','part3_training','part4_training','part5_training','part6_training','part8_training')").fetchone()[0],0)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM membership_current7 WHERE active=1').fetchone()[0],2)
   a,b=actor('Кандидат А'),actor('Кандидат Б');apu=actor('АПУ А');kk=actor('КК — проверка членства');fin=actor('Бухгалтер — подтверждение платежей');council=actor('Совет — учебное решение')
   extra=[actor(x) for x in ('Секретарь Совета','Заместитель председателя Совета','Генеральный директор — дела членства')];
   for who in [a,b,apu,kk,fin,council,*extra]:self.assertTrue(access.has_role(c,who))
   ra=membership7.get(c,a,'/api/membership7/cases',{})[1]['items'];rb=membership7.get(c,b,'/api/membership7/cases',{})[1]['items'];self.assertEqual(len(ra),1);self.assertEqual(len(rb),1);self.assertNotEqual(ra[0]['id'],rb[0]['id']);self.assertEqual(ra[0]['state'],'registered');self.assertEqual(rb[0]['state'],'draft')
   for who in [a,apu,kk,fin,council,*extra]:self.assertEqual(membership7.get(c,who,f"/api/membership7/cases/{rb[0]['id']}",{})[0],404)
   self.assertEqual(c.execute('SELECT count(*) FROM membership_case_assignments7 WHERE case_id=?',(ra[0]['id'],)).fetchone()[0],8)
   self.assertEqual(c.execute('SELECT count(*) FROM selfcontrol_cases7').fetchone()[0],2)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=1').fetchone()[0],2)
   for who in creds:
    account=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone();self.assertEqual(account['hash'],portal.digest(who['password'],account['salt']))
  with self.assertRaises(RuntimeError):w.bind(old,part7=True)
  with self.assertRaises(RuntimeError):w.bind(db,part6=True)
  with self.assertRaises(RuntimeError):w.init_part7(self.work)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part7_password(self.work,db,creds[-1]['login'])
  password=w.reset_part7_password(self.work,db,creds[-1]['login']);restored=w.restore_training_check(self.work,db,part7=True);self.assertEqual(w.health(restored),w.health(db))
  w.bind(restored,part7=True)
  with app.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM membership_cases7').fetchone()[0],2)
  with self.assertRaises(RuntimeError):w.restore_training_check(self.work,db,part6=True)
  diary=(self.work/'journal.jsonl').read_text();self.assertNotIn(password,diary);self.assertFalse(any(x['password'] in diary for x in creds))
 def test_live_part7_boot_case_scope(self):
  import json,threading,suite
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  db,creds=w.init_part7(self.work)
  http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  def call(path,token='',body=None):
   req=Request(f'http://127.0.0.1:{http.server_port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
   try:
    with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,json.loads(res.read())
   except HTTPError as e:
    with e:return e.code,json.loads(e.read())
  def login(label):
   who=next(x for x in creds if x['label']==label);code,data=call('/api/login',body={'login':who['login'],'password':who['password']});self.assertEqual(code,200,label);return data['token']
  try:
   a,b,kk,fin,council,apu=(login(x) for x in ('Кандидат А','Кандидат Б','КК — проверка членства','Бухгалтер — подтверждение платежей','Совет — учебное решение','АПУ А'))
   base='/api/membership7/cases';self.assertEqual(call(base)[0],401)
   ca=call(base,a)[1]['items'];cb=call(base,b)[1]['items'];self.assertEqual(len(ca),1);self.assertEqual(len(cb),1)
   for token in (a,kk,fin,council,apu):self.assertEqual(call(base+'/'+str(cb[0]['id']),token)[0],404)
   for token in (a,b,kk,fin,council,*(login(x) for x in ('Секретарь Совета','Заместитель председателя Совета','Генеральный директор — дела членства'))):
    self.assertTrue(call('/api/suite/dashboard',token)[1]['part07'])
    self.assertIn(call('/api/organizations',token)[0],(403,404));self.assertIn(call('/api/documents6',token)[0],(403,404))
   self.assertEqual(call('/api/logout',a,{})[0],200);self.assertEqual(call(base,a)[0],401)
  finally:http.shutdown();http.server_close();thread.join(timeout=5)
