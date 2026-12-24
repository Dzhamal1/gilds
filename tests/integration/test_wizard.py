import contextlib, io, json, pathlib, sqlite3, tempfile, threading, time, unittest, urllib.request, urllib.error
from unittest.mock import patch
import wizard as w
class TestWizard(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.work=w.prepare(pathlib.Path(self.t.name)/"work")
  self.password="only-for-isolated-test-2027"
  self.db=w.init(self.work,self.password)
 def tearDown(self):
  self.t.cleanup()
 def test_initialization_and_repeat_protection(self):
  self.assertEqual(w.health(self.db),{"integrity":"OK","cards":9,"accounts":1})
  with self.assertRaises(RuntimeError):w.init(self.work,self.password)
  self.assertEqual(w.health(self.db)["cards"],9)
  with w.lock(self.work):
   with self.assertRaises(RuntimeError):
    with w.lock(self.work): pass
  self.assertFalse((self.work/"wizard.lock").exists())
 def test_connection_closed(self):
  app,_,_=w.bind(self.db)
  with app.connect() as c:self.assertEqual(c.execute("SELECT 1").fetchone()[0],1)
  with self.assertRaises(sqlite3.ProgrammingError):c.execute("SELECT 1")
 def test_backup_restore(self):
  p,info=w.backup(self.work,self.db);self.assertEqual(w.health(p),info)
  restored=w.restore_test(self.work,self.db)
  self.assertEqual(w.health(restored),w.health(self.db))
  self.assertNotEqual(restored,self.db)
 def test_training_account(self):
  # Explicitly assign just one synthetic organization.
  app,_,portal=w.bind(self.db)
  with app.connect() as c:org=c.execute("SELECT id FROM entries WHERE registry=1 ORDER BY id").fetchone()[0]
  with patch("builtins.input",side_effect=["member","example",str(org)]), patch("wizard.secrets.token_urlsafe",return_value="test-unique-generated-password"),contextlib.redirect_stdout(io.StringIO()):
   w.new_account(self.work,self.db)
  with app.connect() as c:
   a=c.execute("SELECT * FROM accounts WHERE login='training-example'").fetchone()
   self.assertEqual(a["role"],"member")
   self.assertNotEqual(a["hash"],"test-unique-generated-password")
   self.assertEqual(c.execute("SELECT organization FROM member_accounts WHERE login='training-example'").fetchone()[0],org)
  self.assertNotIn("test-unique-generated-password",(self.work/"journal.jsonl").read_text())
 def test_live_launch(self):
  errors=[]
  def run():
   try:w.serve(self.work,self.db,open_browser=False,stop_after=5)
   except BaseException as e:errors.append(e)
  t=threading.Thread(target=run);t.start()
  try:
   url=None
   for _ in range(50):
    for line in (self.work/"journal.jsonl").read_text().splitlines():
     e=json.loads(line)
     if e["event"]=="start":url=e["detail"]
    if url:break
    time.sleep(.1)
   self.assertTrue(url and url.startswith("http://127.0.0.1:"))
   def call(path,body=None,token=None):
    headers={"Content-Type":"application/json"}
    if token:headers["Authorization"]="Bearer "+token
    req=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
    try:
     with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=15) as r:return r.status,r.read()
    except urllib.error.HTTPError as e:return e.code,e.read()
   self.assertEqual(call("/")[0],200)
   self.assertEqual(call("/admin-config")[0],200)
   self.assertEqual(call("/api/me")[0],401)
   code,data=call("/api/login",{"login":"pilot-uit","password":self.password});self.assertEqual(code,200)
   token=json.loads(data)["token"]
   self.assertEqual(call("/api/me",token=token)[0],200)
   self.assertEqual(call("/api/admin-health",token=token)[0],200)
   self.assertEqual(call("/api/logout",{},token=token)[0],200)
   self.assertEqual(call("/api/me",token=token)[0],401)
  finally:t.join(timeout=15)
  self.assertFalse(t.is_alive());self.assertEqual(errors,[])
if __name__=="__main__":unittest.main(verbosity=2)
