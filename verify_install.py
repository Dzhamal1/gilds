"""Isolated end-to-end installation, HTTP and recovery smoke test."""
import tempfile, shutil, pathlib, subprocess, sys, os, time, urllib.request, urllib.error, json, sqlite3, secrets
root=pathlib.Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='guild-verify-') as tmp:
 p=pathlib.Path(tmp); shutil.copytree(root/'source',p/'source',ignore=shutil.ignore_patterns('pilot-data','__pycache__')); shutil.copy(root/'install.py',p); shutil.copy(root/'wizard.py',p)
 if (root/'data/reference13').is_dir():shutil.copytree(root/'data/reference13',p/'data/reference13')
 password=secrets.token_urlsafe(24)
 env=dict(os.environ); env.pop('GUILD_DB',None); env['PYTHONWARNINGS']='ignore::ResourceWarning'
 result=subprocess.run([sys.executable,'install.py'],cwd=p,input=password+'\n',text=True,encoding="utf-8",stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env); print(result.stdout,flush=True); result.check_returncode()
 db=p/'source/pilot-data/pilot.sqlite3'; assert db.is_file()
 def call(path,body=None,token=None,expected=200):
  headers={'Content-Type':'application/json'}
  if token:headers['Authorization']='Bearer '+token
  req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
  try:
   with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=10) as r: status=r.status; data=r.read()
  except urllib.error.HTTPError as e:status=e.code;data=e.read()
  assert status==expected,(path,status,expected);return data
 def exercise(database):
  global base
  proc=subprocess.Popen([sys.executable,'source/pilot.py','serve','--db',str(database),'--port','0'],cwd=p,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8")
  try:
   line=proc.stdout.readline(); assert '127.0.0.1:' in line,line; base=line.strip().split()[-1]
   time.sleep(.5); assert proc.poll() is None,proc.stdout.read()
   for path in ['/','/sed6','/workspace','/automation','/completion','/member']:call(path)
   call('/api/me',expected=401);call('/api/login',{'login':'pilot-uit','password':'wrong'},expected=401)
   token=json.loads(call('/api/login',{'login':'pilot-uit','password':password}))['token'];call('/api/me',token=token);call('/api/automation',token=token);call('/api/logout',{},token);call('/api/me',token=token,expected=401)
  finally:proc.terminate();proc.wait(timeout=10);proc.stdout.close()
 exercise(db); print('PASS: HTTP pages, login, authorization, logout')
 restored=p/'pilot-restored.sqlite3'; subprocess.run([sys.executable,'source/pilot.py','backup','--destination',str(restored)],cwd=p,env=env,check=True)
 c=sqlite3.connect(restored)
 try:assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 finally:c.close()
 exercise(restored);print('PASS: backup, integrity, restored database login and HTTP')
