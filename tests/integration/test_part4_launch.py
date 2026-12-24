"""Launcher isolation and synthetic seed tests for Part 4."""
import contextlib, os, pathlib, sqlite3, subprocess, sys, tempfile, unittest
from unittest.mock import patch
import wizard as w

class Part4Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.work=w.prepare(pathlib.Path(self.tmp.name)/'work')
  self.env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_AI_KEY':'fake','GUILD_TOKEN':'fake'},clear=False)
  self.env.start()
  import app
  self.old_db=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old_db;self.env.stop();self.tmp.cleanup()
 def test_marker_exclusive(self):
  import part2_launch
  path=self.work/'pilot-renamed.sqlite3'
  with contextlib.closing(sqlite3.connect(path)) as c, c:
   c.execute('CREATE TABLE part4_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part4_training VALUES('gilds-part04-synthetic-v1')")
  for kwargs in ({},{'part2':True},{'part3':True}):
   with self.assertRaises(RuntimeError):w.bind(path,**kwargs)
  env=dict(os.environ)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04'):env.pop(key,None)
  result=subprocess.run([sys.executable,str(w.ROOT/'source/pilot.py'),'backup','--db',str(path),'--destination',str(self.work/'copy.sqlite3')],env=env,capture_output=True,timeout=10)
  self.assertNotEqual(result.returncode,0);self.assertFalse((self.work/'copy.sqlite3').exists())
  w.bind(path,part4=True)
  for key in ('GUILD_PART02','GUILD_PART03','GUILD_PART04','GUILD_PILOT_OFFLINE'):
   self.assertEqual(os.environ.get(key),'1')
  for key in ('GUILD_AI_KEY','GUILD_TOKEN'):self.assertNotIn(key,os.environ)
 def test_invalid_or_mixed_marker_is_rejected(self):
  db=self.work/'pilot-part04.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute('CREATE TABLE part4_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part4_training VALUES('wrong-marker')")
  with self.assertRaises(RuntimeError):w.bind(db,part4=True)
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute("INSERT INTO part4_training VALUES('gilds-part04-synthetic-v1')")
  with self.assertRaises(RuntimeError):w.bind(db,part4=True)
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute("DELETE FROM part4_training WHERE marker='wrong-marker'")
   c.execute('CREATE TABLE part3_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part3_training VALUES('gilds-part03-synthetic-v1')")
  with self.assertRaises(RuntimeError):w.bind(db,part4=True)
 def test_legacy_cli_rejects_part4_before_backup(self):
  db=self.work/'pilot.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c, c:
   c.execute('CREATE TABLE part4_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute("INSERT INTO part4_training VALUES('gilds-part04-synthetic-v1')")
  with patch.object(w,'prepare',return_value=self.work),patch.object(w,'manifest_check'),patch.object(w,'verified',return_value=True),patch.object(w,'health') as health,patch.object(w,'backup') as backup,patch.object(sys,'argv',['wizard.py','--prepare-only']):
   with self.assertRaises(RuntimeError):w.main()
   self.assertFalse(health.called);self.assertFalse(backup.called)
 def test_part4_seed_backup_reset_restore(self):
  import app,portal,access
  old,_=w.init_part3(self.work);prior=old.read_bytes()
  self.assertNotIn('GUILD_PART04',os.environ)
  db,creds=w.init_part4(self.work)
  self.assertEqual(db.name,'pilot-part04.sqlite3')
  self.assertEqual(old.read_bytes(),prior)
  self.assertEqual(len(creds),11)
  self.assertEqual(len({x['login'] for x in creds}),11)
  self.assertEqual(len({x['password'] for x in creds}),11)
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT marker FROM part4_training').fetchone()[0],'gilds-part04-synthetic-v1')
   for other in ('part2_training','part3_training'):
    self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name=?",(other,)).fetchone())
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=1').fetchone()[0],2)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],3)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=5').fetchone()[0],2)
   dual=next(x for x in creds if x['label']=='АПУ А / КАУ Б')
   self.assertEqual(set(access.roles_for(c,dual['login'])),{'apu','kau'})
   member_a=next(x for x in creds if x['label']=='Член А')
   member_b=next(x for x in creds if x['label']=='Член Б')
   org_a,org_b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(m['login'],)).fetchone()[0] for m in (member_a,member_b))
   self.assertTrue(access.covers(c,dict(dual,role='apu'),1,entry_id=org_a))
   self.assertFalse(access.covers(c,dict(dual,role='apu'),1,entry_id=org_b))
   self.assertFalse(access.covers(c,dict(dual,role='kau'),1,entry_id=org_a))
   self.assertTrue(access.covers(c,dict(dual,role='kau'),1,entry_id=org_b))
   reviewer=next(x for x in creds if x['label']=='АПУ А — второй проверяющий')
   self.assertTrue(access.covers(c,reviewer,1,entry_id=org_a,approve=True))
   self.assertFalse(access.covers(c,dict(dual,role='apu'),1,entry_id=org_a,approve=True))

   for who in creds:
    a=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone()
    self.assertEqual(a['hash'],portal.digest(who['password'],a['salt']))
  with self.assertRaises(RuntimeError):w.bind(old,part4=True)
  with self.assertRaises(RuntimeError):w.init_part4(self.work)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part4_password(self.work,db,dual['login'])
  pwd=w.reset_part4_password(self.work,db,dual['login']);self.assertNotEqual(pwd,dual['password'])
  restored=w.restore_training_check(self.work,db,part4=True)
  self.assertEqual(w.health(restored),w.health(db))
  with self.assertRaises(RuntimeError):w.restore_training_check(self.work,db,part3=True)
  with self.assertRaises(RuntimeError):w.reset_part3_password(self.work,db,dual['login'])
  self.assertNotIn(pwd,(self.work/'journal.jsonl').read_text())
  self.assertFalse(any(x['password'] in (self.work/'journal.jsonl').read_text() for x in creds))
