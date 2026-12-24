"""Offline AI coordination prototype. No model or external network access."""
from layout import CONFIG_ROOT, web_file
import app, portal, governance, json, sys, getpass, hashlib
from http.server import ThreadingHTTPServer
PASSPORTS=json.loads((CONFIG_ROOT/'ai_passports.json').read_text(encoding='utf-8')); P={x['id']:x for x in PASSPORTS}
ADMIN={'uit','ai'}
def init():
 governance.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS ai_jobs(id INTEGER PRIMARY KEY, agent TEXT NOT NULL, event TEXT NOT NULL, source TEXT NOT NULL, fingerprint TEXT UNIQUE NOT NULL, creator TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', result TEXT, reviewer TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS ai_history(id INTEGER PRIMARY KEY, job INTEGER REFERENCES ai_jobs(id), actor TEXT NOT NULL, action TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS ai_disabled(agent TEXT PRIMARY KEY);''')
def require(u,roles):
 if u['role'] not in roles:raise PermissionError()
def enqueue(c,u,d):
 require(u,ADMIN); agent=d['agent']; p=P[agent]
 if c.execute('SELECT 1 FROM ai_disabled WHERE agent=?',(agent,)).fetchone():raise ValueError('Агент отключен')
 event=str(d['event']).strip(); source=str(d['source']).strip()
 if not event or not source or max(len(event),len(source))>200:raise ValueError('Только условные идентификаторы')
 fp=hashlib.sha256(json.dumps([agent,event,source],ensure_ascii=False).encode()).hexdigest()
 old=c.execute('SELECT id FROM ai_jobs WHERE fingerprint=?',(fp,)).fetchone()
 if old:return {'id':old[0],'duplicate':True}
 i=c.execute('INSERT INTO ai_jobs(agent,event,source,fingerprint,creator) VALUES(?,?,?,?,?)',(agent,event,source,fp,u['login'])).lastrowid
 c.execute('INSERT INTO ai_history(job,actor,action) VALUES(?,?,?)',(i,u['login'],'queued'));return {'id':i,'duplicate':False}
def action(c,u,d):
 r=c.execute('SELECT * FROM ai_jobs WHERE id=?',(int(d['id']),)).fetchone()
 if not r:raise ValueError('Задание')
 a=d['action']; p=P[r['agent']]
 if a=='simulate':
  require(u,ADMIN)
  if r['status']!='queued' or c.execute('SELECT 1 FROM ai_disabled WHERE agent=?',(r['agent'],)).fetchone():raise ValueError('Недоступно')
  result='Локальная имитация: '+p['function']+'. Факты не проверены, модель не подключена.'; status='review'; reviewer=None
 elif a in ('accept','reject'):
  require(u,{p['owner']})
  if r['status']!='review' or r['creator']==u['login']:raise PermissionError()
  result=r['result'];status='reviewed_demo' if a=='accept' else 'rejected';reviewer=u['login']
 else:raise ValueError('Действие')
 c.execute('UPDATE ai_jobs SET status=?,result=?,reviewer=? WHERE id=?',(status,result,reviewer,r['id']));c.execute('INSERT INTO ai_history(job,actor,action) VALUES(?,?,?)',(r['id'],u['login'],a));return status
def toggle(c,u,d):
 require(u,ADMIN);agent=d['agent'];P[agent]
 if d['enabled'] is True:c.execute('DELETE FROM ai_disabled WHERE agent=?',(agent,))
 elif d['enabled'] is False:c.execute('INSERT OR IGNORE INTO ai_disabled VALUES(?)',(agent,))
 else:raise ValueError()
 return True
def listing(c,u):
 require(u,ADMIN|{p['owner'] for p in PASSPORTS}|{'president','director'})
 if portal.ROLES[u['role']]['restricted']:raise PermissionError()
 ids={p['id'] for p in PASSPORTS if u['role'] in ADMIN|{'president','director',p['owner']}}
 return {'passports':[p|{'enabled':not bool(c.execute('SELECT 1 FROM ai_disabled WHERE agent=?',(p['id'],)).fetchone())} for p in PASSPORTS if p['id'] in ids],'jobs':[dict(r) for r in c.execute('SELECT * FROM ai_jobs ORDER BY id DESC') if r['agent'] in ids]}
class Handler(governance.Handler):
 def do_GET(self):
  if self.path=='/ai':return self.send(200,web_file('ai.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/ai':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,listing(c,u))
   except PermissionError:return self.send(403,{'error':'Нет полномочий'})
 def do_POST(self):
  actions={'/api/ai/enqueue':enqueue,'/api/ai/action':action,'/api/ai/toggle':toggle}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    if portal.ROLES[u['role']]['restricted']:raise PermissionError()
    d=self.body();c.execute('BEGIN IMMEDIATE');r=actions[self.path](c,u,d)
   return self.send(200,{'result':r})
  except PermissionError:return self.send(403,{'error':'Нет полномочий'})
  except Exception:return self.send(400,{'error':'Некорректная операция'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 else:ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
