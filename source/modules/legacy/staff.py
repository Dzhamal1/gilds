"""Local staff dashboard; existing workflow and registry permissions remain authoritative."""
from layout import web_file
import app, portal, workflow, member_release, sqlite3, datetime
EXTERNAL={'member','agent','assembly'}
def init():
 member_release.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS staff_plan(id INTEGER PRIMARY KEY, login TEXT NOT NULL REFERENCES accounts(login), day TEXT NOT NULL, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0); CREATE TABLE IF NOT EXISTS staff_profile(login TEXT PRIMARY KEY REFERENCES accounts(login), display_name TEXT NOT NULL, order_ref TEXT NOT NULL, duties TEXT NOT NULL);''')
def require(u):
 if u['role'] in EXTERNAL: raise PermissionError()
def dashboard(c,u):
 require(u); login=u['login']; role=portal.ROLES[u['role']]; today=datetime.date.today().isoformat()
 tasks=[dict(r) for r in c.execute('SELECT * FROM workflow WHERE author=? OR assignee=? ORDER BY deadline,id',(login,login))]
 overdue=[r['id'] for r in tasks if r['assignee']==login and r['deadline']<today and r['status'] not in ('closed','archived','draft')]
 profile=c.execute('SELECT * FROM staff_profile WHERE login=?',(login,)).fetchone()
 return {'login':login,'role':role['name'],'profile':dict(profile) if profile else None,'registries':[{'id':s['id'],'name':s.get('name',s.get('title',str(s['id']))),'writable':portal.allowed(c,u,s['id'],write=True)} for s in app.SCHEMA if s['id'] in role['read']], 'tasks':tasks,'plan':[dict(r) for r in c.execute('SELECT * FROM staff_plan WHERE login=? ORDER BY day,id',(login,))], 'overdue':overdue,'assistant':{'mode':'rules','recommendations':[f'Проверить просроченное поручение №{i}' for i in overdue]}}
def plan(c,u,d):
 require(u); title=d['title'].strip(); day=app.date(d['day'])
 if not 0<len(title)<=500: raise ValueError()
 return c.execute('INSERT INTO staff_plan(login,day,title) VALUES(?,?,?)',(u['login'],day,title)).lastrowid
def complete(c,u,d):
 require(u)
 if type(d['done']) is not bool: raise ValueError()
 if not c.execute('UPDATE staff_plan SET done=? WHERE id=? AND login=?',(int(d['done']),int(d['id']),u['login'])).rowcount: raise PermissionError()
 return True
def profile(c,u,d):
 if u['role']!='uit': raise PermissionError()
 target=c.execute('SELECT role FROM accounts WHERE login=? AND active=1',(d['login'],)).fetchone()
 if not target or target['role'] in EXTERNAL: raise ValueError()
 vals=[d[k].strip() for k in ('display_name','order_ref','duties')]
 if not all(0<len(x)<=5000 for x in vals): raise ValueError()
 c.execute('INSERT INTO staff_profile VALUES(?,?,?,?) ON CONFLICT(login) DO UPDATE SET display_name=excluded.display_name,order_ref=excluded.order_ref,duties=excluded.duties',(d['login'],*vals));return True
class Handler(member_release.Handler):
 def do_GET(self):
  if self.path=='/staff':return self.send(200,web_file('staff.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/staff':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,dashboard(c,u))
   except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  actions={'/api/staff/plan':plan,'/api/staff/complete':complete,'/api/staff/profile':profile}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');r=actions[self.path](c,u,d);c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],self.path))
   return self.send(200,{'result':r})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные'})
