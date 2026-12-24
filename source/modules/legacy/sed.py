"""Independent document workflow, local pilot; explicit per-document access."""
from layout import web_file
import app, portal, release4, hashlib, base64, sqlite3, datetime
KINDS={'Входящий','Исходящий','Внутренний','Дело члена','Дело контракта','Совет','Общее собрание','КК','ДК','Юридический','Финансовый','Кадровый','Общественный совет'}
def init():
 release4.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS sed_doc(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,author TEXT NOT NULL,reviewer TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'draft',deadline TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS sed_version(doc INTEGER NOT NULL REFERENCES sed_doc(id),version INTEGER NOT NULL,body TEXT NOT NULL,sha TEXT NOT NULL,actor TEXT NOT NULL,PRIMARY KEY(doc,version)); CREATE TABLE IF NOT EXISTS sed_history(id INTEGER PRIMARY KEY,doc INTEGER NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,note TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS sed_attachment(id INTEGER PRIMARY KEY,doc INTEGER NOT NULL,version INTEGER NOT NULL,name TEXT NOT NULL,content BLOB NOT NULL,sha TEXT NOT NULL);''')
def require(u):
 if portal.ROLES[u['role']]['restricted'] or u['role'] in {'member','agent','assembly'}:raise PermissionError()
def get(c,u,i):
 require(u); r=c.execute('SELECT * FROM sed_doc WHERE id=? AND (author=? OR reviewer=?)',(i,u['login'],u['login'])).fetchone()
 if not r:raise PermissionError()
 return r
def history(c,u,i,a,n=''):
 c.execute('INSERT INTO sed_history(doc,actor,action,note) VALUES(?,?,?,?)',(i,u['login'],a,n))
def version(c,u,i,body):
 if not isinstance(body,str) or not 0<len(body)<=100000:raise ValueError()
 v=c.execute('SELECT coalesce(max(version),0)+1 FROM sed_version WHERE doc=?',(i,)).fetchone()[0]
 c.execute('INSERT INTO sed_version VALUES(?,?,?,?,?)',(i,v,body,hashlib.sha256(body.encode()).hexdigest(),u['login']));return v
def create(c,u,d):
 require(u); reviewer=d['reviewer']; title=d['title'].strip(); kind=d['kind']; deadline=app.date(d['deadline'])
 a=c.execute('SELECT role FROM accounts WHERE login=? AND active=1',(reviewer,)).fetchone()
 if not a or reviewer==u['login'] or kind not in KINDS or not 0<len(title)<=500:raise ValueError()
 require(a); i=c.execute('INSERT INTO sed_doc(kind,title,author,reviewer,deadline) VALUES(?,?,?,?,?)',(kind,title,u['login'],reviewer,deadline)).lastrowid
 version(c,u,i,d['body']);history(c,u,i,'create');return i
def revise(c,u,d):
 r=get(c,u,d['id'])
 if r['author']!=u['login'] or r['state']!='draft':raise PermissionError()
 v=version(c,u,r['id'],d['body']);history(c,u,r['id'],'revise');return v
def transition(c,u,d):
 r=get(c,u,d['id']); action=d['action']; note=d.get('note','').strip()
 routes={('draft','submit'):('author','review'),('review','return'):('reviewer','draft'),('review','approve'):('reviewer','approved'),('approved','register'):('author','registered'),('registered','archive'):('author','archived')}
 route=routes.get((r['state'],action))
 if not route or r[route[0]]!=u['login']:raise PermissionError()
 if not 0<len(note)<=2000:raise ValueError()
 c.execute('UPDATE sed_doc SET state=? WHERE id=?',(route[1],r['id']));history(c,u,r['id'],action,note);return route[1]
def attach(c,u,d):
 r=get(c,u,d['id']); name=d['name']; content=base64.b64decode(d['content'],validate=True)
 if r['author']!=u['login'] or r['state']!='draft':raise PermissionError()
 if not 0<len(content)<=500000 or not 0<len(name)<=200 or '/' in name or '\\' in name:raise ValueError()
 v=c.execute('SELECT max(version) FROM sed_version WHERE doc=?',(r['id'],)).fetchone()[0]
 i=c.execute('INSERT INTO sed_attachment(doc,version,name,content,sha) VALUES(?,?,?,?,?)',(r['id'],v,name,content,hashlib.sha256(content).hexdigest())).lastrowid;history(c,u,r['id'],'attach',str(i));return i
def listing(c,u):
 require(u);return [dict(r) for r in c.execute('SELECT * FROM sed_doc WHERE author=? OR reviewer=? ORDER BY id DESC',(u['login'],u['login']))]
def detail(c,u,d):
 r=get(c,u,d['id']);i=r['id'];return {'document':dict(r),'versions':[dict(x) for x in c.execute('SELECT * FROM sed_version WHERE doc=? ORDER BY version',(i,))],'history':[dict(x) for x in c.execute('SELECT * FROM sed_history WHERE doc=? ORDER BY id',(i,))],'attachments':[dict(x) for x in c.execute('SELECT id,version,name,sha FROM sed_attachment WHERE doc=?',(i,))]}
def download(c,u,d):
 get(c,u,d['id']);r=c.execute('SELECT * FROM sed_attachment WHERE doc=? AND id=?',(d['id'],d['attachment'])).fetchone()
 if not r:raise PermissionError()
 if hashlib.sha256(r['content']).hexdigest()!=r['sha']:raise ValueError()
 return {'name':r['name'],'content':base64.b64encode(r['content']).decode()}
class Handler(release4.Handler):
 def do_GET(self):
  if self.path=='/sed':return self.send(200,web_file('sed.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/sed':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,listing(c,u))
   except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  actions={'create':create,'revise':revise,'transition':transition,'attach':attach,'detail':detail,'download':download}; action=self.path.removeprefix('/api/sed/')
  if not self.path.startswith('/api/sed/') or action not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');r=actions[action](c,u,d);c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],self.path))
   return self.send(200,{'result':r})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные'})
