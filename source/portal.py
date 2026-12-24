"""Local demonstration only. Run portal.py, not legacy app.py."""
import app, json, secrets, hashlib, hmac, time, threading, getpass, sys, os
from urllib.parse import urlparse,parse_qs
from http.server import ThreadingHTTPServer
ROLES={r['id']:r for r in json.loads((app.ROOT/'roles.json').read_text())}
SESSIONS={}; LOCK=threading.Lock()
def digest(password,salt): return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def init():
 app.init()
 with app.connect() as c:
  c.executescript('CREATE TABLE IF NOT EXISTS accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,salt TEXT NOT NULL,hash TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1); CREATE TABLE IF NOT EXISTS scope(login TEXT REFERENCES accounts(login),entry_id INTEGER REFERENCES entries(id),PRIMARY KEY(login,entry_id)); CREATE TABLE IF NOT EXISTS access_log(id INTEGER PRIMARY KEY,login TEXT,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);')
def add_user(login,role,password):
 if role not in ROLES or len(password)<12 or not login.strip(): raise ValueError('Роль, логин или пароль недопустимы (минимум 12 символов)')
 salt=secrets.token_hex(16)
 with app.connect() as c: c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,digest(password,salt)))
def allowed(c,user,reg,entry=None,write=False):
 r=ROLES[user['role']]
 if reg not in r['write' if write else 'read']: return False
 if r['restricted']:
  if write: return False # deny until organization-scoped creation workflow exists
  return entry is not None and c.execute('SELECT 1 FROM scope WHERE login=? AND entry_id=?',(user['login'],entry)).fetchone() is not None
 return True
class Handler(app.Handler):
 def log_message(self,*args): pass
 def body(self):
  n=int(self.headers.get('Content-Length','0'))
  if not 0<n<=1000000: raise ValueError('Размер запроса')
  return json.loads(self.rfile.read(n))
 def user(self,c):
  token=self.headers.get('Authorization','').removeprefix('Bearer ')
  with LOCK: s=SESSIONS.get(token)
  if not s or s[1]<time.monotonic(): return None
  return c.execute('SELECT login,role FROM accounts WHERE login=? AND active=1',(s[0],)).fetchone()
 def do_GET(self):
  p=urlparse(self.path); q=parse_qs(p.query)
  if p.path=='/': return self.send(200,(app.ROOT/'portal.html').read_bytes(),'text/html; charset=utf-8')
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите в систему'})
   r=ROLES[u['role']]
   if p.path=='/api/me':return self.send(200,{'login':u['login'],'role':r,'modules':[{'id':x['id'],'name':x['name']} for x in ROLES.values()]})
   if p.path=='/api/registries':return self.send(200,[x|{'writable':allowed(c,u,x['id'],write=True)} for x in app.SCHEMA if x['id'] in r['read']])
   if p.path=='/api/records':
    try:
     reg=int(q.get('registry',['0'])[0]); limit=int(q.get('limit',['1000'])[0]); offset=int(q.get('offset',['0'])[0])
     if not 1<=limit<=1000 or not 0<=offset<=10000000:raise ValueError()
    except ValueError:return self.send(400,{'error':'Реестр'})
    if reg not in r['read']:return self.send(403,{'error':'Нет полномочий'})
    rows=app.records(c,reg,q.get('q',[''])[0],limit,offset,u['login'] if r['restricted'] else None)
    # Restricted accounts receive no unscoped reference identifiers or free-text record contents by default.
    if r['restricted']: rows=[{'id':x['id'],'title':x['title'],'registry':reg,'status':x['status'],'data':{}} for x in rows]
    return self.send(200,rows)
  return self.send(404,{'error':'Не найдено'})
 def do_POST(self):
  try:
   with app.connect() as c:
    if self.path=='/api/login':
     d=self.body(); login=str(d['login']); password=str(d['password']); a=c.execute('SELECT * FROM accounts WHERE login=? AND active=1',(login,)).fetchone()
     if not a or not hmac.compare_digest(digest(password,a['salt']),a['hash']):return self.send(401,{'error':'Неверные учетные данные'})
     token=secrets.token_urlsafe(32)
     with LOCK:
      for k,v in list(SESSIONS.items()):
       if v[1]<time.monotonic(): SESSIONS.pop(k,None)
      SESSIONS[token]=(login,time.monotonic()+3600)
     c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(login,'login'));return self.send(200,{'token':token})
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите в систему'})
    if self.path=='/api/logout':
     with LOCK: SESSIONS.pop(self.headers.get('Authorization','').removeprefix('Bearer '),None)
     return self.send(200,{'ok':True})
    if self.path!='/api/records':return self.send(404,{'error':'Не найдено'})
    d=self.body(); reg=int(d['registry'])
    if not allowed(c,u,reg,write=True):return self.send(403,{'error':'Нет полномочий'})
    for f in app.S[reg]['fields']:
     v=d.get('data',{}).get(f['key'])
     if f['type']=='ref' and v not in (None,'') and not allowed(c,u,f['target'],int(v)):return self.send(403,{'error':'Связь недоступна'})
    d['owner']=app.S[reg]['owner']; c.execute('BEGIN IMMEDIATE'); rid=app.create(c,d);c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],f'create:{rid}'))
   return self.send(201,{'ids':[rid]})
  except Exception:return self.send(400,{'error':'Некорректные данные или недоступная операция'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '));print('Создан пользователь')
 elif len(sys.argv)>1 and sys.argv[1]=='grant-record':
  with app.connect() as c:c.execute('INSERT INTO scope VALUES(?,?)',(sys.argv[2],int(sys.argv[3])))
 else: print('Локальный портал http://127.0.0.1:8080',flush=True);ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
