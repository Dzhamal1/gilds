"""E3: local explicitly enabled synthetic persona selection via actual HTTP."""
import json, os, pathlib, tempfile, threading, unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

class TrainingPickerHTTP(unittest.TestCase):
 def test_seeded_choices_scope_and_request_boundaries(self):
  import wizard as w, app, portal, suite, access
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t));db,creds=w.init_part13(work);w.bind(db,part13=True)
    by_label={x['label']:x for x in creds}
    http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    base='http://127.0.0.1:'+str(http.server_port)
    opener=build_opener(ProxyHandler({}))
    path='/api/training-role-picker'
    def call(p=path, token=None, body=None, headers=None):
     h={'X-Guild-Training':'1','Content-Type':'application/json','Origin':base}
     if token is not None:h['Authorization']='Bearer '+token
     if headers:h.update(headers)
     req=Request(base+p,data=None if body is None else json.dumps(body).encode(),headers=h)
     try:
      with opener.open(req,timeout=20) as r:return r.status,r.read()
     except HTTPError as e:
      with e:return e.code,e.read()
    def obj(*args,**kw):
     status,raw=call(*args,**kw);return status,json.loads(raw)
    try:
     # Even a Part13-marked DB must not open the picker in an ordinary handler.
     self.assertEqual(call()[0],404)
     self.assertNotIn(b'data-training-picker="true"',call('/')[1])
     import training_picker
     training_picker.enable(http,db)
     html=call('/')[1]
     self.assertIn(b'data-training-picker="true"',html)
     self.assertIn(b'<form hidden id="loginForm"',html)
     self.assertIn(b'<form id="trainingPickerForm" method="post"',html)
     status,data=obj();self.assertEqual(status,200)
     choices=data['choices']
     with app.connect() as c:
      expected={(x['label'],r) for x in creds for r in access.roles_for(c,x['login'])}
     self.assertEqual({(x['label'],x['role']) for x in choices},expected)
     self.assertEqual(len(choices),len({x['id'] for x in choices}))
     self.assertEqual(len({x['label'] for x in choices}),79)
     for x in choices:self.assertEqual(set(x),{'id','label','role','group'})
     raw=call()[1]
     for x in creds:
      self.assertNotIn(x['login'].encode(),raw);self.assertNotIn(x['password'].encode(),raw)
     def choice(label,role=None):return next(x for x in choices if x['label']==label and (role is None or x['role']==role))
     def select(ch,token=None):
      code,out=obj(token=token,body={'id':ch['id']});self.assertEqual(code,200,out);return out['token']
     for h in ({'Host':'attacker.invalid'},{'Origin':'https://attacker.invalid'},{'Sec-Fetch-Site':'cross-site'},{'X-Guild-Training':'0'}):
      self.assertEqual(call(headers=h)[0],403,h)
      self.assertEqual(call(body={'id':choice('Президент')['id']},headers=h)[0],403,h)
     self.assertEqual(call(body={'id':choice('Президент')['id']},headers={'Origin':''})[0],403)
     self.assertEqual(call(body={'id':by_label['Президент']['login']})[0],404)
     self.assertEqual(call(body={'id':choice('Президент')['id'],'role':'president'})[0],400)
     self.assertEqual(call(body={'id':choice('Президент')['id']},token='expired-token')[0],401)
     pres=select(choice('Президент'))
     status,dash=obj('/api/suite/dashboard',pres);self.assertEqual(status,200);self.assertEqual(dash['role_id'],'president')
     passes=obj('/api/assistants13/passports',pres)[1]
     restricted={'version':passes['global']['version'],'passport_id':'all','enabled':False,'reason':'Учебная проверка'}
     a=select(choice('АПУ А / КАУ Б','apu'),pres)
     self.assertEqual(call('/api/suite/dashboard',pres)[0],401)
     status,dash=obj('/api/suite/dashboard',a);self.assertEqual(status,200);self.assertEqual(dash['role_id'],'apu')
     a_orgs=obj('/api/organizations',a)[1]['items']
     b=select(choice('АПУ А / КАУ Б','kau'),a)
     self.assertEqual(call('/api/suite/dashboard',a)[0],401)
     self.assertEqual(obj('/api/suite/dashboard',b)[1]['role_id'],'kau')
     b_orgs=obj('/api/organizations',b)[1]['items']
     self.assertTrue(a_orgs and b_orgs);self.assertFalse({x['id'] for x in a_orgs}&{x['id'] for x in b_orgs})
     member=select(choice('Член А'),b)
     self.assertEqual(call('/api/assistants13/settings',member,restricted)[0],403)
     self.assertEqual(call('/api/suite/dashboard',b)[0],401)
     x=by_label['АПУ А']
     with app.connect() as c:
      c.execute('UPDATE accounts SET active=0 WHERE login=?',(x['login'],))
     self.assertNotIn(choice('АПУ А')['id'],{x['id'] for x in obj()[1]['choices']})
     self.assertEqual(call(body={'id':choice('АПУ А')['id']})[0],404)
     with app.connect() as c:
      c.execute('UPDATE accounts SET active=1 WHERE login=?',(x['login'],))
      c.execute('UPDATE access_appointments SET revoked_at=? WHERE login=? AND role=?',(access.now(),x['login'],'apu'))
      audit=c.execute("SELECT actor,role,action FROM access_audit WHERE action IN ('training_login','training_switch')").fetchall()
      self.assertEqual(len(audit),4)
     self.assertNotIn(choice('АПУ А')['id'],{x['id'] for x in obj()[1]['choices']})
     self.assertEqual(call(body={'id':choice('АПУ А')['id']})[0],404)
     portal.add_user('arbitrary-local-test','president','synthetic-password')
     with app.connect() as c:
      access.seed_assignment(c,'arbitrary-local-test','president','global',None,end=access.future(365))
      self.assertEqual(access.roles_for(c,'arbitrary-local-test'),['president'])
     self.assertNotIn('arbitrary-local-test',json.dumps(obj()[1]))
     self.assertEqual(call(body={'id':'arbitrary-local-test'})[0],404)
     # Simultaneous switches using the same previous token cannot both succeed.
     from concurrent.futures import ThreadPoolExecutor
     with ThreadPoolExecutor(max_workers=2) as pool:
      futures=[pool.submit(obj,token=member,body={'id':choice(label)['id']}) for label in ('Президент','КАУ А')]
      results=[f.result() for f in futures]
     self.assertEqual(sorted(status for status,_ in results),[200,401])
     current=next(out['token'] for status,out in results if status==200)
     # Every currently active seeded persona+role enters its exact server-side role.
     available=obj()[1]['choices']
     for x in available:
      now=select(x,current)
      self.assertEqual(call('/api/suite/dashboard',current)[0],401)
      code,dash=obj('/api/suite/dashboard',now)
      self.assertEqual((code,dash.get('role_id')),(200,x['role']),x)
      current=now
     self.assertEqual(call('/api/logout',current,{})[0],200)
     self.assertEqual(call('/api/suite/dashboard',current)[0],401)
     # Password auth is still protected and functional outside the demo selection.
     self.assertEqual(call('/api/login',body={'login':by_label['Президент']['login'],'password':'wrong'})[0],401)
     self.assertEqual(call('/api/login',body={'login':by_label['Президент']['login'],'password':by_label['Президент']['password']})[0],200)
     # Changing marker after enable closes the selection endpoint.
     with app.connect() as c:c.execute("UPDATE part13_training SET marker='bad'")
     self.assertEqual(call()[0],404)
     self.assertEqual(call(body={'id':choice('Президент')['id']})[0],404)
    finally:http.shutdown();thread.join();http.server_close()
  finally:app.DB=old;portal.SESSIONS.clear()

 def test_restart_in_fresh_process_keeps_all_roles(self):
  import subprocess,sys,wizard as w,app,portal
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t));db,creds=w.init_part13(work)
    code="""import json, pathlib, sys, wizard as w
from worker_verify import live_http
with live_http(w, pathlib.Path(sys.argv[1])) as call:
 status,raw=call('/api/training-role-picker')
 assert status==200, (status,raw.decode())
 choices=json.loads(raw)['choices']
 assert len(choices)==80, len(choices)
 for item in choices:
  role=item['role']
  status,raw=call('/api/training-role-picker',body={'id':item['id']})
  assert status==200, (role,status)
  token=json.loads(raw)['token']
  status,raw=call('/api/suite/dashboard',token)
  assert status==200 and json.loads(raw)['role_id']==role, (role,status)
  assert call('/api/logout',token,{})[0]==200
"""
    # Новый интерпретатор: инициализация БД не вызывается, как при повторном запуске.
    result=subprocess.run([sys.executable,'-B','-c',code,str(db)],cwd=w.ROOT,
     env={**os.environ,'PYTHONPATH':str(w.ROOT/'tools'),'PYTHONIOENCODING':'utf-8'},capture_output=True,encoding='utf-8',timeout=120)
    self.assertEqual(result.returncode,0,result.stderr)
  finally:app.DB=old;portal.SESSIONS.clear()

 def test_wizard_work_choice_preserves_legacy_and_rejects_bad_demo(self):
  import wizard as w,sqlite3
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);legacy=root/'pilot-work-part13';legacy.mkdir()
   db=legacy/'pilot-part13.sqlite3'
   with sqlite3.connect(db) as c:
    c.execute('CREATE TABLE part13_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part13_training VALUES(?)',('gilds-part13-synthetic-v1',))
   previous=db.read_bytes()
   target=w.part13_work(root)
   self.assertEqual(target,root/'pilot-work-part13-demo')
   self.assertEqual(db.read_bytes(),previous)
   self.assertEqual(w.part13_work(root,maintenance=True),legacy)
   self.assertFalse(target.exists())
   target.mkdir()
   with sqlite3.connect(target/'pilot-part13.sqlite3') as c:
    c.execute('CREATE TABLE part13_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part13_training VALUES(?)',('gilds-part13-synthetic-v1',))
   with self.assertRaises(RuntimeError):w.part13_work(root)
   self.assertEqual(db.read_bytes(),previous)

 def test_wizard_prepare_and_live_server(self):
  import wizard as w, app,portal,queue,io,contextlib
  before=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    root=pathlib.Path(t)
    output=io.StringIO()
    # Real main initialization; only package-manifest and long unrelated verification
    # are stubbed here (the full suite independently validates them).
    with patch.object(w,'ROOT',root),patch.object(w,'manifest_check',return_value=1),patch.object(w,'package_profile',return_value='developer'),patch.object(w,'verified',return_value=True),patch.object(w.sys,'argv',['wizard.py','--part13','--prepare-only']),contextlib.redirect_stdout(output):
     w.main()
    work=root/'pilot-work-part13';db=work/'pilot-part13.sqlite3'
    self.assertTrue(db.is_file())
    self.assertNotIn('пароль:',output.getvalue().lower())
    self.assertNotIn('training-president-',output.getvalue())
    launch=queue.Queue();failures=[]
    def serve():
     try:w.serve(work,db,stop_after=4,part13=True)
     except BaseException as e:failures.append(e)
    with patch.object(w.webbrowser,'open',side_effect=launch.put):
     thread=threading.Thread(target=serve,daemon=True);thread.start()
     try:
      base=launch.get(timeout=15)
      opener=build_opener(ProxyHandler({}))
      with opener.open(base,timeout=10) as r:self.assertIn(b'data-training-picker="true"',r.read())
      request=Request(base+'/api/training-role-picker',headers={'X-Guild-Training':'1'})
      with opener.open(request,timeout=10) as r:
       data=json.loads(r.read())
       self.assertGreaterEqual(len(data['choices']),79)
     finally:thread.join(timeout=20)
    self.assertFalse(thread.is_alive())
    self.assertFalse(failures,failures)
    # An existing initialized old copy with exact valid marker is never overwritten.
    demo=root/'pilot-work-part13-demo';demo.mkdir()
    self.assertEqual(w.part13_work(root),work)
    self.assertEqual(w.part13_work(root,demo_profile=True),demo)
    with self.assertRaises(RuntimeError):w.part13_work(root,maintenance=True,demo_profile=True)
  finally:app.DB=before;portal.SESSIONS.clear()
