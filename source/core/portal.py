"""Локальные учётные записи, сеансы и совместимый учебный портал."""
import app, json, secrets, hashlib, hmac, time, threading, getpass, sys, os, sqlite3
from urllib.parse import urlparse,parse_qs
from http.server import ThreadingHTTPServer
import core_db, core_http
from layout import CONFIG_ROOT, web_file
ROLES={r['id']:r for r in json.loads((CONFIG_ROOT/'roles.json').read_text(encoding='utf-8'))}
SESSIONS={}; LOCK=threading.Lock()
def digest(password,salt): return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def init():
 app.init()
 with app.connect() as c:
  c.executescript('CREATE TABLE IF NOT EXISTS accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,salt TEXT NOT NULL,hash TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1); CREATE TABLE IF NOT EXISTS scope(login TEXT REFERENCES accounts(login),entry_id INTEGER REFERENCES entries(id),PRIMARY KEY(login,entry_id)); CREATE TABLE IF NOT EXISTS access_log(id INTEGER PRIMARY KEY,login TEXT,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);')
  core_db.protect_append_only(c, 'access_log')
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
def live_session(token):
 """Срок сеанса проверяется под той же блокировкой, что и отзыв."""
 if not token:return None
 with LOCK:
  session=SESSIONS.get(token)
  if session and session[1]<=time.monotonic():
   SESSIONS.pop(token,None)
   return None
  return session

def authenticate(c,login,password):
 """Вход не может восстановить отозванный пароль при параллельном сбросе."""
 row=c.execute('SELECT salt,hash FROM accounts WHERE login=? AND active=1',(login,)).fetchone()
 if not row or not hmac.compare_digest(digest(password,row['salt']),row['hash']):return None
 # Медленный scrypt выполнен до блокировки записи. После него под write-lock
 # повторно читаем хэш: администратор мог успеть изменить пароль/активность.
 c.execute('BEGIN IMMEDIATE')
 current=c.execute('SELECT salt,hash FROM accounts WHERE login=? AND active=1',(login,)).fetchone()
 if current is None or tuple(current)!=tuple(row):return None
 token=secrets.token_urlsafe(32)
 c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(login,'login'))
 with LOCK:
  # Сеанс становится видим только после успешной записи факта входа. Сброс
  # пароля берёт запись БД и затем LOCK в том же порядке и не пропустит токен.
  c.commit()
  now=time.monotonic()
  for key,session in list(SESSIONS.items()):
   if session[1]<=now:SESSIONS.pop(key,None)
  SESSIONS[token]=(login,now+3600)
 return token

class Handler(app.Handler):
 def log_message(self,*args): pass
 def body(self):return core_http.read_json_body(self)
 def user(self,c):
  token=core_http.bearer(self.headers)
  session=live_session(token)
  if not session:return None
  user=c.execute('SELECT login,role FROM accounts WHERE login=? AND active=1',(session[0],)).fetchone()
  with LOCK:
   return user if SESSIONS.get(token)==session else None
 def do_GET(self):
  try:return self.portal_get()
  except (ValueError,TypeError,KeyError):return self.send(400,{'error':'Некорректный запрос'})
  except Exception as exc:return core_http.send_failure(self,exc)
 def portal_get(self):
  p=urlparse(self.path); q=parse_qs(p.query)
  if p.path=='/': return self.send(200,web_file('portal.html').read_bytes(),'text/html; charset=utf-8')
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
     d=self.body()
     if not isinstance(d,dict) or not isinstance(d.get('login'),str) or not isinstance(d.get('password'),str):
      return self.send(400,{'error':'Некорректные учетные данные'})
     login=d['login'];password=d['password']
     token=authenticate(c,login,password)
     if token is None:return self.send(401,{'error':'Неверные учетные данные'})
     return self.send(200,{'token':token})
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите в систему'})
    if self.path=='/api/logout':
     with LOCK: SESSIONS.pop(core_http.bearer(self.headers),None)
     return self.send(200,{'ok':True})
    if self.path!='/api/records':return self.send(404,{'error':'Не найдено'})
    d=self.body()
    if not isinstance(d,dict) or not isinstance(d.get('data',{}),dict):raise ValueError()
    reg=int(d['registry'])
    if not allowed(c,u,reg,write=True):return self.send(403,{'error':'Нет полномочий'})
    for f in app.S[reg]['fields']:
     v=d.get('data',{}).get(f['key'])
     if f['type']=='ref' and v not in (None,'') and not allowed(c,u,f['target'],int(v)):return self.send(403,{'error':'Связь недоступна'})
    d['owner']=app.S[reg]['owner']; c.execute('BEGIN IMMEDIATE'); rid=app.create(c,d);c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],f'create:{rid}'))
   return self.send(201,{'ids':[rid]})
  except (ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError):
   return self.send(400,{'error':'Некорректные данные или недоступная операция'})
  except PermissionError:return self.send(403,{'error':'Нет полномочий'})
  except Exception as exc:return core_http.send_failure(self,exc)
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '));print('Создан пользователь')
 elif len(sys.argv)>1 and sys.argv[1]=='grant-record':
  with app.connect() as c:c.execute('INSERT INTO scope VALUES(?,?)',(sys.argv[2],int(sys.argv[3])))
 else: print('Локальный портал http://127.0.0.1:8080',flush=True);ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
