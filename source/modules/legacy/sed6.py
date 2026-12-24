"""Local document cases, sequential approval routes and resolutions."""
from layout import web_file
import app, portal, sed, sqlite3, hashlib, json, datetime

def init():
 sed.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS sed_route(doc INTEGER,step INTEGER,login TEXT,approved INTEGER DEFAULT 0,PRIMARY KEY(doc,step)); CREATE TABLE IF NOT EXISTS sed_case(doc INTEGER,entry INTEGER,PRIMARY KEY(doc,entry)); CREATE TABLE IF NOT EXISTS sed_task(id INTEGER PRIMARY KEY,doc INTEGER,author TEXT,executor TEXT,deadline TEXT,description TEXT,state TEXT DEFAULT 'open',evidence TEXT DEFAULT ''); CREATE TABLE IF NOT EXISTS sed_number(doc INTEGER PRIMARY KEY,number TEXT UNIQUE);''')
def account(c,login):
 r=c.execute('SELECT login,role FROM accounts WHERE login=? AND active=1',(login,)).fetchone()
 if not r:raise ValueError('Неактивный исполнитель')
 sed.require(r);return r

def route(c,u,d):
 r=sed.get(c,u,d['id']); users=d['reviewers']
 if r['author']!=u['login'] or r['state']!='draft':raise PermissionError()
 if not isinstance(users,list) or not 1<=len(users)<=10 or len(set(users))!=len(users) or u['login'] in users:raise ValueError()
 for login in users:account(c,login)
 c.execute('DELETE FROM sed_route WHERE doc=?',(r['id'],))
 c.executemany('INSERT INTO sed_route(doc,step,login) VALUES(?,?,?)',[(r['id'],i,login) for i,login in enumerate(users)])
 c.execute('UPDATE sed_doc SET reviewer=? WHERE id=?',(users[0],r['id']));sed.history(c,u,r['id'],'route',json.dumps(users,ensure_ascii=False))
 return users

def transition(c,u,d):
 r=sed.get(c,u,d['id']);i=r['id'];a=d['action'];note=d.get('note','').strip()
 if not 0<len(note)<=2000:raise ValueError()
 steps=c.execute('SELECT * FROM sed_route WHERE doc=? ORDER BY step',(i,)).fetchall()
 if steps and a=='approve':
  if r['state']!='review' or r['reviewer']!=u['login']:raise PermissionError()
  pending=[s for s in steps if not s['approved']]
  if not pending or pending[0]['login']!=u['login']:raise PermissionError()
  c.execute('UPDATE sed_route SET approved=1 WHERE doc=? AND step=?',(i,pending[0]['step']))
  if len(pending)>1:
   account(c,pending[1]['login']);c.execute('UPDATE sed_doc SET reviewer=? WHERE id=?',(pending[1]['login'],i));sed.history(c,u,i,'approve_step',note);return 'review'
 if steps and a=='return':
  result=sed.transition(c,u,d);c.execute('UPDATE sed_route SET approved=0 WHERE doc=?',(i,));c.execute('UPDATE sed_doc SET reviewer=? WHERE id=?',(steps[0]['login'],i));return result
 if a=='archive' and c.execute("SELECT 1 FROM sed_task WHERE doc=? AND state!='closed'",(i,)).fetchone():raise ValueError('Есть открытые поручения')
 result=sed.transition(c,u,d)
 if a=='register':c.execute('INSERT INTO sed_number VALUES(?,?)',(i,f'СЭД-{datetime.date.today().year}-{i:08d}'))
 return result

def link(c,u,d):
 r=sed.get(c,u,d['id']);e=c.execute('SELECT id,registry FROM entries WHERE id=?',(d['entry'],)).fetchone()
 if r['author']!=u['login'] or r['state']=='archived' or not e or e['registry'] not in (1,4,5) or not portal.allowed(c,u,e['registry'],e['id']):raise PermissionError()
 c.execute('INSERT OR IGNORE INTO sed_case VALUES(?,?)',(r['id'],e['id']));sed.history(c,u,r['id'],'link',str(e['id']));return e['id']
def task(c,u,d):
 r=sed.get(c,u,d['id']);executor=d['executor'];description=d['description'].strip();deadline=app.date(d['deadline'])
 if r['author']!=u['login'] or r['state']!='registered' or executor==u['login']:raise PermissionError()
 account(c,executor)
 if not 0<len(description)<=4000:raise ValueError()
 return c.execute('INSERT INTO sed_task(doc,author,executor,deadline,description) VALUES(?,?,?,?,?)',(r['id'],u['login'],executor,deadline,description)).lastrowid
def task_action(c,u,d):
 sed.require(u);r=c.execute('SELECT * FROM sed_task WHERE id=?',(d['task'],)).fetchone();note=d['note'].strip()
 if not r or not 0<len(note)<=4000:raise ValueError()
 if r['executor']==u['login'] and r['state']=='open' and d['action']=='submit':state='review'
 elif r['author']==u['login'] and r['state']=='review' and d['action'] in ('close','return'):state='closed' if d['action']=='close' else 'open'
 else:raise PermissionError()
 c.execute('UPDATE sed_task SET state=?,evidence=? WHERE id=?',(state,note,r['id']));sed.history(c,u,r['doc'],'task_'+d['action'],note);return state
def tasks(c,u,d):
 sed.require(u);return [dict(r) for r in c.execute('SELECT * FROM sed_task WHERE author=? OR executor=?',(u['login'],u['login']))]
def search(c,u,d):
 q=d['query'].strip();sed.require(u)
 if not 1<=len(q)<=200:raise ValueError()
 return [dict(r) for r in c.execute('SELECT DISTINCT d.* FROM sed_doc d JOIN sed_version v ON v.doc=d.id WHERE (d.author=? OR d.reviewer=?) AND (instr(lower(d.title),lower(?))>0 OR instr(lower(v.body),lower(?))>0) LIMIT 200',(u['login'],u['login'],q,q))]
def detail(c,u,d):
 out=sed.detail(c,u,d);i=d['id'];out['route']=[dict(r) for r in c.execute('SELECT * FROM sed_route WHERE doc=? ORDER BY step',(i,))];out['number']=[dict(r) for r in c.execute('SELECT number FROM sed_number WHERE doc=?',(i,))];out['links']=[r['entry'] for r in c.execute('SELECT entry FROM sed_case WHERE doc=?',(i,)) if (e:=c.execute('SELECT registry FROM entries WHERE id=?',(r['entry'],)).fetchone()) and portal.allowed(c,u,e['registry'],r['entry'])];return out
class Handler(sed.Handler):
 def do_GET(self):
  if self.path=='/sed6':return self.send(200,web_file('sed6.html').read_bytes(),'text/html; charset=utf-8')
  return super().do_GET()
 def do_POST(self):
  actions={'route':route,'transition':transition,'link':link,'task':task,'task_action':task_action,'tasks':tasks,'search':search,'detail':detail}
  if self.path=='/api/sed/transition':a='transition'
  elif self.path.startswith('/api/sed6/'):a=self.path.split('/')[-1]
  else:return super().do_POST()
  if a not in actions:return self.send(404,{'error':'Нет операции'})
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');r=actions[a](c,u,d);c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],self.path))
   return self.send(200,{'result':r})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные или состояние'})
