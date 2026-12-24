"""Part 6 isolated fixture and marker regression tests."""
import contextlib, datetime as dt,os,pathlib,sqlite3,tempfile,unittest,subprocess,sys
from unittest.mock import patch
import wizard as w
class Part6Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.tmp.name)/'work')
  self.env=patch.dict(os.environ,{'GUILD_PART06':'1','GUILD_AI_KEY':'fake','GUILD_TOKEN':'fake'});self.env.start()
  import app
  self.old=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old;self.env.stop();self.tmp.cleanup()
 def test_marker(self):
  db=self.work/'pilot-renamed.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute('CREATE TABLE part6_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part6_training VALUES('gilds-part06-synthetic-v1')")
  for kwargs in ({},{'part2':True},{'part3':True},{'part4':True},{'part5':True}):
   with self.assertRaises(RuntimeError):w.bind(db,**kwargs)
  env=dict(os.environ)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04','GUILD_PART05','GUILD_PART06'):env.pop(key,None)
  proc=subprocess.run([sys.executable,str(w.ROOT/'source/pilot.py'),'backup','--db',str(db),'--destination',str(self.work/'copy.sqlite3')],env=env,capture_output=True,timeout=10)
  self.assertNotEqual(proc.returncode,0);self.assertFalse((self.work/'copy.sqlite3').exists())
  w.bind(db,part6=True)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04','GUILD_PART05','GUILD_PART06','GUILD_PILOT_OFFLINE'):
   self.assertEqual(os.environ.get(key),'1')
  for key in ('GUILD_TOKEN','GUILD_AI_KEY'):self.assertNotIn(key,os.environ)
  with contextlib.closing(sqlite3.connect(db)) as c, c:c.execute("INSERT INTO part6_training VALUES('invalid')")
  with self.assertRaises(RuntimeError):w.bind(db,part6=True)
 def test_legacy_cli_rejects_part6_before_backup(self):
  db=self.work/'pilot.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute('CREATE TABLE part6_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part6_training VALUES('gilds-part06-synthetic-v1')")
  with patch.object(w,'prepare',return_value=self.work),patch.object(w,'manifest_check'),patch.object(w,'verified',return_value=True),patch.object(w,'health') as health,patch.object(w,'backup') as backup,patch.object(sys,'argv',['wizard.py','--prepare-only']):
   with self.assertRaises(RuntimeError):w.main()
   self.assertFalse(health.called);self.assertFalse(backup.called)
 def test_seed(self):
  import app,portal
  old,_=w.init_part5(self.work);prior=old.read_bytes();self.assertNotIn('GUILD_PART06',os.environ)
  db,creds=w.init_part6(self.work)
  self.assertEqual(old.read_bytes(),prior);self.assertEqual(db.name,'pilot-part06.sqlite3')
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT marker FROM part6_training').fetchone()[0],'gilds-part06-synthetic-v1')
   self.assertEqual(c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name IN ('part2_training','part3_training','part4_training','part5_training')").fetchone()[0],0)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=1').fetchone()[0],2)
   today=dt.datetime.now(dt.timezone.utc).date().isoformat()
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],8)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=5').fetchone()[0],2)
   self.assertGreaterEqual(c.execute("SELECT COUNT(*) FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE m.workflow='confirmed' AND json_extract(e.data,'$.end')<?",(today,)).fetchone()[0],1)
   self.assertGreaterEqual(c.execute("SELECT COUNT(*) FROM access_tasks WHERE state='open' AND due<?",(today,)).fetchone()[0],1)
   self.assertEqual(c.execute("SELECT COUNT(*) FROM org_requests WHERE state='pending'").fetchone()[0],1)
   import documents6,tasks6
   president=next(x for x in creds if x['role']=='president')
   code,data=documents6.get(c,president,'/api/documents6',{});self.assertEqual(code,200)
   self.assertEqual(len(data['items']),4)
   self.assertTrue({'new','registered','received','approved'} <= {x['state'] for x in data['items']})
   code,data=tasks6.get(c,president,'/api/tasks6',{});self.assertEqual(code,200)
   self.assertEqual(len(data['items']),3)
   self.assertTrue({'issued','reported'} <= {x['state'] for x in data['items']})
   self.assertEqual(len(creds),12)
   self.assertEqual(c.execute('SELECT count(*) FROM business_tasks6 WHERE technical=1').fetchone()[0],1)
   states={x[0] for x in c.execute('SELECT workflow FROM co_meta')}
   self.assertTrue({'draft','submitted','returned','confirmed'}<=states)
   for who in creds:
    a=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone()
    self.assertEqual(a['hash'],portal.digest(who['password'],a['salt']))
  with self.assertRaises(RuntimeError):w.bind(old,part6=True)
  with self.assertRaises(RuntimeError):w.init_part6(self.work)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part6_password(self.work,db,creds[0]['login'])
  pwd=w.reset_part6_password(self.work,db,creds[0]['login'])
  restored=w.restore_training_check(self.work,db,part6=True);self.assertEqual(w.health(restored),w.health(db))
  w.bind(restored,part6=True)
  with app.connect() as c:
   self.assertEqual(len(documents6.get(c,president,'/api/documents6',{})[1]['items']),4)
   self.assertEqual(len(tasks6.get(c,president,'/api/tasks6',{})[1]['items']),3)
  with self.assertRaises(RuntimeError):w.bind(restored,part5=True)
  with self.assertRaises(RuntimeError):w.restore_training_check(self.work,db,part5=True)
  with self.assertRaises(RuntimeError):w.reset_part5_password(self.work,db,creds[0]['login'])

  self.assertNotIn(pwd,(self.work/'journal.jsonl').read_text())
  self.assertFalse(any(x['password'] in (self.work/'journal.jsonl').read_text() for x in creds))
