"""Synthetic-only launcher regression tests; never use the project database."""
import contextlib, io, json, os, pathlib, sqlite3, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from unittest.mock import patch
import wizard as w

class Part2Launch(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.work=w.prepare(pathlib.Path(self.tmp.name)/'part2-work')
  self.env=patch.dict(os.environ,{'GUILD_DB':str(self.work/'untrusted.sqlite3'),'GUILD_AI_ENDPOINT':'http://127.0.0.1:9','GUILD_AI_MODEL':'external-model','GUILD_AI_KEY':'fake-key','GUILD_TOKEN':'fake-legacy-token'},clear=False); self.env.start()
  import app
  self.old_db=app.DB
 def tearDown(self):
  import app,portal
  portal.SESSIONS.clear();app.DB=self.old_db;self.env.stop();self.tmp.cleanup()
 def test_part2_separate_database_seed_and_credentials(self):
  old=self.work/'pilot.sqlite3';old.write_bytes(b'legacy database placeholder: must not touch')
  db,creds=w.init_part2(self.work)
  self.assertEqual(db,self.work/'pilot-part02.sqlite3'); self.assertEqual(old.read_bytes(),b'legacy database placeholder: must not touch')
  self.assertEqual(os.environ['GUILD_PILOT_OFFLINE'],'1');self.assertEqual(os.environ['GUILD_PART02'],'1')
  for key in ('GUILD_AI_ENDPOINT','GUILD_AI_MODEL','GUILD_AI_KEY','GUILD_TOKEN'):self.assertNotIn(key,os.environ)
  self.assertEqual(len(creds),8);self.assertEqual(len({x['login'] for x in creds}),8);self.assertEqual(len({x['password'] for x in creds}),8)
  self.assertTrue(all(len(x['password'])>=12 for x in creds))
  import app,portal
  with app.connect() as c:
   accounts=c.execute('SELECT login,role,salt,hash FROM accounts').fetchall(); self.assertEqual(len(accounts),8)
   self.assertEqual({a['role'] for a in accounts},{'president','apu','kau','uit','member'})
   for a in accounts:
    pwd=next(x['password'] for x in creds if x['login']==a['login']);self.assertNotEqual(a['hash'],pwd);self.assertEqual(a['hash'],portal.digest(pwd,a['salt']))
   cards=c.execute('SELECT data,id FROM entries WHERE registry=1').fetchall();self.assertEqual(len(cards),2)
   for card in cards:
    d=json.loads(card['data']);self.assertTrue(all(d.get(k) is not None for k in ('registry_number','inn','ogrn','director','level_vv','level_odo','address','email','member_status','quality')))
    self.assertTrue(d['email'].endswith('.invalid'))
    for reg in (9,20):self.assertTrue(c.execute("SELECT 1 FROM entries WHERE registry=? AND json_extract(data,'$.organization')=?",(reg,card['id'])).fetchone())
   members=c.execute('SELECT organization FROM member_accounts').fetchall();self.assertEqual({r[0] for r in members},{r['id'] for r in cards})
  self.assertEqual(w.health(db)['integrity'],'OK')
  logs=(self.work/'journal.jsonl').read_text();self.assertFalse(any(x['password'] in logs for x in creds))
  with self.assertRaises(RuntimeError):w.init_part2(self.work)
  self.assertEqual(w.health(db)['accounts'],8)
 def test_separate_mode_rejects_other_database(self):
  legacy=w.init(self.work,'legacy-an-instruction-password');self.assertNotEqual(legacy,self.work/'pilot-part02.sqlite3')
  with self.assertRaises(RuntimeError):w.bind(legacy,part2=True)
  db,_=w.init_part2(self.work)
  with self.assertRaises(RuntimeError):w.bind(db,part2=False)
  self.assertEqual(w.health(legacy)['accounts'],1)
 def test_live_part2_boot_and_backup_include_files(self):
  db,creds=w.init_part2(self.work)
  copy,_=w.backup(self.work,db)
  import app
  with contextlib.closing(sqlite3.connect(copy)) as con, con:self.assertEqual(con.execute('SELECT count(*) FROM org_files').fetchone()[0],4)
  # The Part 2 backup retains the marker; its role and attachment data can be reopened in Part 2.
  w.bind(copy,part2=True);self.assertEqual(w.health(copy),w.health(db))
  errors=[]
  def serve():
   try:w.serve(self.work,db,open_browser=False,stop_after=5,part2=True)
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
   self.assertEqual(call('/api/organizations')[0],401)
   self.assertEqual(call('/legacy-portal')[0],404)
   for who in creds:
    code,out=call('/api/login',{'login':who['login'],'password':who['password']});self.assertEqual(code,200)
    token=json.loads(out)['token'];code,out=call('/api/organizations',token=token);self.assertEqual(code,200)
    listing=json.loads(out);self.assertEqual(listing['total'],2 if who['role'] in {'uit','president'} else 1)
    for path in ('/api/records?registry=1','/api/completion','/api/member','/api/security','/api/registries'):
     self.assertEqual(call(path,token=token)[0],404,path)
    self.assertEqual(call('/api/workspace/ai',{'topic':'risk'},token)[0],404)
    self.assertEqual(call('/api/logout',{},token)[0],200)
    self.assertEqual(call('/api/organizations',token=token)[0],401)
  finally:th.join(timeout=15)
  self.assertFalse(th.is_alive());self.assertEqual(errors,[])
 def test_password_reset_is_locked_marker_checked_and_audited(self):
  db,creds=w.init_part2(self.work);who=creds[0]
  import app,portal
  with app.connect() as c:before=c.execute('SELECT count(*) FROM org_scope').fetchone()[0]
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):w.reset_part2_password(self.work,db,who['login'])
  new=w.reset_part2_password(self.work,db,who['login']);self.assertNotEqual(new,who['password'])
  with app.connect() as c:
   a=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(who['login'],)).fetchone()
   self.assertEqual(portal.digest(new,a['salt']),a['hash']);self.assertNotEqual(portal.digest(who['password'],a['salt']),a['hash'])
   self.assertEqual(c.execute('SELECT count(*) FROM org_scope').fetchone()[0],before)
   self.assertTrue(c.execute("SELECT 1 FROM suite_account_audit WHERE target=? AND action='reset-part2'",(who['login'],)).fetchone())
  logs=(self.work/'journal.jsonl').read_text();self.assertNotIn(new,logs);self.assertNotIn(who['password'],logs)
  with self.assertRaises(ValueError):w.reset_part2_password(self.work,db,'unknown-user')
  legacy=w.init(self.work,'legacy-training-password')
  with self.assertRaises(RuntimeError):w.reset_part2_password(self.work,legacy,'pilot-uit')
 def test_legacy_pilot_disables_inherited_ai_endpoint(self):
  # The configured URL is deliberately local and unused; before the fix the handler
  # attempts a loopback connection and returns an error instead of a disabled result.
  source=pathlib.Path(w.ROOT)/'source'; db=self.work/'pilot-legacy-test.sqlite3'
  env=dict(os.environ);env.pop('GUILD_PART02',None);env.pop('GUILD_PILOT_OFFLINE',None)
  password='an-isolated-password-2027';p=subprocess.run([sys.executable,str(source/'pilot.py'),'init','--db',str(db)],input=password+'\n',text=True,encoding='utf-8',env=env,capture_output=True,timeout=60)
  self.assertEqual(p.returncode,0,p.stderr)
  p=subprocess.Popen([sys.executable,str(source/'pilot.py'),'serve','--db',str(db),'--port','0'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8')
  try:
   line=p.stdout.readline();self.assertIn('127.0.0.1:',line);base=line.strip().split()[-1]
   opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
   def call(path,body,token=''):
    h={'Content-Type':'application/json'}
    if token:h['Authorization']='Bearer '+token
    req=urllib.request.Request(base+path,data=json.dumps(body).encode(),headers=h)
    try:
     with opener.open(req,timeout=15) as r:return r.status,json.loads(r.read())
    except urllib.error.HTTPError as e:
     with e:return e.code,json.loads(e.read())
   code,payload=call('/api/login',{'login':'pilot-uit','password':password});self.assertEqual(code,200)
   code,out=call('/api/workspace/ai',{'topic':'risk'},payload['token']);self.assertEqual(code,200);self.assertEqual(out['result']['mode'],'disabled')
  finally:
   p.terminate();p.wait(timeout=10);p.stdout.close()

if __name__=='__main__':unittest.main(verbosity=2)
