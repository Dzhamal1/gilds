"""Local integration boundary. No outbound network, synthetic data only."""
import app, ai_center, portal, sqlite3, json, sys, getpass, hashlib, os
from pathlib import Path
from http.server import ThreadingHTTPServer
SOURCES={'edo','accounting','eis','nostroy'}
EVENTS={'contract_update','payment_update','registry_update'}
ADMIN={'uit','security'}
def init():
 ai_center.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS integration_switch(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER NOT NULL); INSERT OR IGNORE INTO integration_switch VALUES(1,0); CREATE TABLE IF NOT EXISTS integration_inbox(id INTEGER PRIMARY KEY,source TEXT NOT NULL,external_id TEXT NOT NULL,event TEXT NOT NULL,fingerprint TEXT UNIQUE NOT NULL,actor TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS security_log(id INTEGER PRIMARY KEY,actor TEXT NOT NULL,action TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);''')
def require(u):
 if u['role'] not in ADMIN or portal.ROLES[u['role']]['restricted']:raise PermissionError()
def log(c,u,action):c.execute('INSERT INTO security_log(actor,action) VALUES(?,?)',(u['login'],action))
def switch(c,u,d):
 require(u)
 if type(d.get('enabled')) is not bool:raise ValueError()
 c.execute('UPDATE integration_switch SET enabled=? WHERE id=1',(int(d['enabled']),));log(c,u,'inbox_enabled' if d['enabled'] else 'inbox_disabled');return d['enabled']
def ingest(c,u,d):
 require(u)
 if not c.execute('SELECT enabled FROM integration_switch WHERE id=1').fetchone()[0]:raise PermissionError()
 if set(d)!={'source','external_id','event'} or d['source'] not in SOURCES or d['event'] not in EVENTS:raise ValueError()
 import re
 if not isinstance(d['external_id'],str) or not re.fullmatch(r'DEMO-[A-Za-z0-9_-]{1,60}',d['external_id']):raise ValueError('Only synthetic identifiers')
 fp=hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()
 old=c.execute('SELECT id FROM integration_inbox WHERE fingerprint=?',(fp,)).fetchone()
 if old:return {'id':old[0],'duplicate':True}
 i=c.execute('INSERT INTO integration_inbox(source,external_id,event,fingerprint,actor) VALUES(?,?,?,?,?)',(d['source'],d['external_id'],d['event'],fp,u['login'])).lastrowid;log(c,u,'inbox_received');return {'id':i,'duplicate':False}
def backup(dest):
 dest=Path(dest).resolve()
 if dest==app.DB.resolve():raise ValueError('Destination equals source')
 fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 try:
  with sqlite3.connect(app.DB,factory=app.ClosingConnection) as src,sqlite3.connect(dest,factory=app.ClosingConnection) as out:
   src.backup(out)
   if out.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Integrity check failed')
 except Exception:
  dest.unlink(missing_ok=True);raise
 return dest
class Handler(ai_center.Handler):
 def do_GET(self):
  if self.path!='/api/security':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:require(u)
   except PermissionError:return self.send(403,{'error':'Нет полномочий'})
   return self.send(200,{'enabled':bool(c.execute('SELECT enabled FROM integration_switch').fetchone()[0]),'outbound':False,'inbox':[dict(r) for r in c.execute('SELECT * FROM integration_inbox ORDER BY id DESC LIMIT 100')],'log':[dict(r) for r in c.execute('SELECT * FROM security_log ORDER BY id DESC LIMIT 100')]})
 def do_POST(self):
  actions={'/api/security/switch':switch,'/api/security/ingest':ingest}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');r=actions[self.path](c,u,d)
   return self.send(200,{'result':r})
  except PermissionError:return self.send(403,{'error':'Нет полномочий или шлюз отключен'})
  except Exception:return self.send(400,{'error':'Некорректная операция'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 elif len(sys.argv)>1 and sys.argv[1]=='backup':print(backup(sys.argv[2]))
 else:ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
