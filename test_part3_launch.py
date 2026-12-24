"""Launcher regression tests for the separate synthetic Part 3 database."""
import contextlib, json, os, pathlib, sqlite3, subprocess, sys, tempfile, time, threading, unittest, urllib.error, urllib.request
from unittest.mock import patch
import wizard as w

class Part3Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.tmp.name)/'part3-work')
  self.env=patch.dict(os.environ,{'GUILD_DB':str(self.work/'untrusted.sqlite3'),'GUILD_AI_ENDPOINT':'http://127.0.0.1:9','GUILD_AI_MODEL':'external-model','GUILD_AI_KEY':'fake-key','GUILD_TOKEN':'fake-legacy-token','GUILD_PART03':'1'},clear=False);self.env.start()
  import app
  self.old_db=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old_db;self.env.stop();self.tmp.cleanup()
 def test_part3_marker_denies_legacy_and_part2_before_imports(self):
  # Deliberately renamed to a legacy pilot name: marker, not name, determines mode.
  db=self.work/'pilot-renamed.sqlite3'
  with contextlib.closing(sqlite3.connect(db)) as c:
   c.execute('CREATE TABLE part3_training(marker TEXT PRIMARY KEY NOT NULL)');c.execute("INSERT INTO part3_training VALUES('gilds-part03-synthetic-v1')");c.commit()
  for part2 in (False,True):
   with self.assertRaises(RuntimeError):w.bind(db,part2=part2)
  env=dict(os.environ);env.pop('GUILD_PART02',None);env.pop('GUILD_PART03',None)
  p=subprocess.run([sys.executable,str(w.ROOT/'source/pilot.py'),'backup','--db',str(db),'--destination',str(self.work/'copy.sqlite3')],env=env,capture_output=True,text=True,encoding='utf-8',timeout=15)
  self.assertNotEqual(p.returncode,0);self.assertFalse((self.work/'copy.sqlite3').exists())
 def test_old_modes_clear_stale_part3_env(self):
  legacy=w.init(self.work,'legacy-training-password');w.bind(legacy)
  self.assertFalse('GUILD_PART03' in os.environ);self.assertFalse('GUILD_PART02' in os.environ)
  os.environ['GUILD_PART03']='1';part2,_=w.init_part2(self.work)
  self.assertFalse('GUILD_PART03' in os.environ);self.assertEqual(os.environ['GUILD_PART02'],'1')
 def test_training_restore_check_rejects_wrong_marker_and_locked_stand(self):
  part2,_=w.init_part2(self.work)
  prior=part2.read_bytes()
  with self.assertRaises(RuntimeError):w.restore_training_check(self.work,part2,part3=True)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.restore_training_check(self.work,part2)
  restored=w.restore_training_check(self.work,part2)
  self.assertNotEqual(part2,restored);self.assertEqual(part2.read_bytes(),prior);w.bind(restored,part2=True)
  self.assertEqual(w.health(restored),w.health(part2))
 def test_part3_seed_separation_credentials_and_relations(self):
  legacy=w.init(self.work,'legacy-training-password');part2,_=w.init_part2(self.work)
  old_part2=part2.read_bytes();old_legacy=legacy.read_bytes()
  db,creds=w.init_part3(self.work)
  self.assertEqual(db,self.work/'pilot-part03.sqlite3');self.assertEqual(part2.read_bytes(),old_part2);self.assertEqual(legacy.read_bytes(),old_legacy)
  self.assertEqual(os.environ['GUILD_PART03'],'1');self.assertEqual(os.environ['GUILD_PART02'],'1');self.assertEqual(os.environ['GUILD_PILOT_OFFLINE'],'1')
  for k in ('GUILD_AI_ENDPOINT','GUILD_AI_MODEL','GUILD_AI_KEY','GUILD_TOKEN'):self.assertFalse(k in os.environ)
  self.assertEqual(len(creds),9);self.assertEqual(len({x['login'] for x in creds}),9);self.assertEqual(len({x['password'] for x in creds}),9)
  import app,portal,organization,contracts
  with app.connect() as c:
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=1').fetchone()[0],2)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],3)
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=5').fetchone()[0],2)
   self.assertEqual(c.execute('SELECT count(*) FROM org_files').fetchone()[0],4)
   self.assertEqual(c.execute('SELECT count(*) FROM co_links WHERE confirmed=1 AND ended IS NULL').fetchone()[0],4)
   self.assertEqual(c.execute('SELECT count(*) FROM co_files').fetchone()[0],5)
   self.assertEqual(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='part2_training'").fetchone(),None)
   self.assertEqual(c.execute('SELECT marker FROM part3_training').fetchone()[0],'gilds-part03-synthetic-v1')
   for who in creds:
    a=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone();self.assertEqual(a['hash'],portal.digest(who['password'],a['salt']));self.assertNotEqual(a['hash'],who['password'])
   a=c.execute("SELECT id FROM entries WHERE registry=1 AND title LIKE '% А' ").fetchone()[0]
   kau_a=[x for x in creds if x['role']=='kau' and organization.in_scope(c,x,a)];self.assertEqual(len(kau_a),2)
   president=next(x for x in creds if x['role']=='president')
   st,data=contracts.get(c,president,'/api/objects',{});self.assertEqual(st,200);self.assertEqual(data['total'],2)
   links=[]
   for obj in data['items']:
    st,out=contracts.get(c,president,f"/api/objects/{obj['id']}",{});self.assertEqual(st,200);links.append(len(out['contracts']))
   self.assertEqual(sorted(links),[1,3])
   for who in [x for x in creds if x['role']=='member']:
    st,out=contracts.get(c,who,'/api/contracts',{});self.assertEqual(st,200);self.assertEqual(out['total'],2 if who['label']=='Член А' else 1)
  logs=(self.work/'journal.jsonl').read_text();self.assertFalse(any(x['password'] in logs for x in creds))
  for other in (legacy,part2):
   with self.assertRaises(RuntimeError):w.bind(other,part3=True)
  for mode in (False,True):
   with self.assertRaises(RuntimeError):w.bind(db,part2=mode)
  with self.assertRaises(RuntimeError):w.init_part3(self.work)
  self.assertEqual(w.health(db)['accounts'],9)
 def test_live_part3_boot_contract_routes_and_isolation(self):
  db,creds=w.init_part3(self.work);errors=[]
  def serve():
   try:w.serve(self.work,db,open_browser=False,stop_after=5,part3=True)
   except BaseException as e:errors.append(e)
  th=threading.Thread(target=serve);th.start()
  try:
   url=None
   for _ in range(60):
    for line in (self.work/'journal.jsonl').read_text().splitlines():
     e=json.loads(line)
     if e['event']=='start':url=e['detail']
    if url:break
    time.sleep(.1)
   self.assertTrue(url and url.startswith('http://127.0.0.1:'))
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
   def call(path,body=None,token=''):
    h={'Content-Type':'application/json'}
    if token:h['Authorization']='Bearer '+token
    req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers=h)
    try:
     with opener.open(req,timeout=10) as r:return r.status,r.read()
    except urllib.error.HTTPError as e:
     with e:return e.code,e.read()
   self.assertEqual(call('/')[0],200)
   self.assertEqual(call('/legacy-portal')[0],404)
   self.assertEqual(call('/api/contracts')[0],401)
   self.assertEqual(call('/api/objects')[0],401)
   for who in creds:
    code,out=call('/api/login',{'login':who['login'],'password':who['password']});self.assertEqual(code,200)
    token=json.loads(out)['token'];code,out=call('/api/suite/dashboard',token=token);self.assertEqual(code,200);self.assertTrue(json.loads(out)['part03'])
    for path in ('/api/organizations','/api/contracts','/api/objects'):
     self.assertEqual(call(path,token=token)[0],200,path)
    for path in ('/api/records?registry=1','/api/completion','/api/member','/api/security','/api/registries'):
     self.assertEqual(call(path,token=token)[0],404,path)
    self.assertEqual(call('/api/workspace/ai',{'topic':'risk'},token)[0],404)
    self.assertEqual(call('/api/logout',{},token)[0],200)
    self.assertEqual(call('/api/contracts',token=token)[0],401)
  finally:th.join(timeout=15)
  self.assertFalse(th.is_alive());self.assertEqual(errors,[])
 def test_part3_password_reset_lock_and_backup_marker(self):
  db,creds=w.init_part3(self.work);who=creds[0]
  import app,portal
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part3_password(self.work,db,who['login'])
  new=w.reset_part3_password(self.work,db,who['login']);self.assertNotEqual(new,who['password'])
  restored=w.restore_training_check(self.work,db,part3=True)
  w.bind(restored,part3=True);self.assertEqual(w.health(db),w.health(restored))
  with app.connect() as c:
   a=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone();self.assertEqual(a['hash'],portal.digest(new,a['salt']));self.assertNotEqual(a['hash'],portal.digest(who['password'],a['salt']))
   self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],3)
   self.assertEqual(c.execute('SELECT count(*) FROM co_links WHERE confirmed=1 AND ended IS NULL').fetchone()[0],4)
   self.assertEqual(c.execute('SELECT count(*) FROM co_files').fetchone()[0],5)
   self.assertTrue(c.execute("SELECT 1 FROM suite_account_audit WHERE target=? AND action='reset-part3'",(who['login'],)).fetchone())
  self.assertNotIn(new,(self.work/'journal.jsonl').read_text())
  with self.assertRaises(RuntimeError):w.reset_part2_password(self.work,db,who['login'])
  with self.assertRaises(ValueError):w.reset_part3_password(self.work,db,'unknown-user')

if __name__=='__main__':unittest.main(verbosity=2)
