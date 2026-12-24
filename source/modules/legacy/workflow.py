"""Experimental management workflow; no electronic signature or external dispatch."""
from layout import web_file
import portal, app, sys, getpass
from http.server import ThreadingHTTPServer
KINDS={'incoming','outgoing','document','meeting','agenda','minutes','decision','task'}
ISSUERS={'president','director','council_secretary','exec_secretary','apu','edo'}
def init():
 portal.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS workflow(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,author TEXT REFERENCES accounts(login),assignee TEXT REFERENCES accounts(login),deadline TEXT,parent INTEGER REFERENCES workflow(id),status TEXT NOT NULL DEFAULT 'draft',evidence TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS workflow_history(id INTEGER PRIMARY KEY, item INTEGER REFERENCES workflow(id),actor TEXT,action TEXT,old_status TEXT,new_status TEXT,note TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);''')
def visible(u,r): return u['login'] in (r['author'],r['assignee']) or u['role']=='president'
def log(c,u,i,a,old,new,note=''): c.execute('INSERT INTO workflow_history(item,actor,action,old_status,new_status,note) VALUES(?,?,?,?,?,?)',(i,u['login'],a,old,new,note))
def create(c,u,d):
 if u['role'] not in ISSUERS: raise PermissionError()
 kind=d['kind']; title=d['title'].strip(); body=d.get('body','').strip(); assignee=d['assignee']; deadline=app.date(d['deadline']); parent=d.get('parent') or None
 if kind not in KINDS or not title or len(title)>500 or len(body)>20000: raise ValueError()
 if not c.execute('SELECT 1 FROM accounts WHERE login=? AND active=1',(assignee,)).fetchone(): raise ValueError()
 if parent:
  r=c.execute('SELECT * FROM workflow WHERE id=?',(int(parent),)).fetchone()
  if not r or not visible(u,r): raise PermissionError()
 i=c.execute('INSERT INTO workflow(kind,title,body,author,assignee,deadline,parent) VALUES(?,?,?,?,?,?,?)',(kind,title,body,u['login'],assignee,deadline,parent)).lastrowid
 log(c,u,i,'create',None,'draft');return i
def transition(c,u,d):
 i=int(d['id']); r=c.execute('SELECT * FROM workflow WHERE id=?',(i,)).fetchone()
 if not r or not visible(u,r): raise PermissionError()
 a=d['action']; old=r['status']; note=d.get('note','').strip(); author=u['login']==r['author']; executor=u['login']==r['assignee']; evidence=r['evidence']
 if len(note)>20000: raise ValueError()
 if a=='issue' and old=='draft' and author: new='assigned'
 elif a=='start' and old=='assigned' and executor: new='working'
 elif a=='submit' and old=='working' and executor and note: new='review'; evidence=note
 elif a=='return' and old=='review' and author and note: new='working'; evidence=None
 elif a=='close' and old=='review' and author and not executor and evidence and note: new='closed'
 elif a=='archive' and old=='closed' and author: new='archived'
 else: raise PermissionError()
 c.execute('UPDATE workflow SET status=?,evidence=? WHERE id=?',(new,evidence,i));log(c,u,i,a,old,new,note);return new
class Handler(portal.Handler):
 def do_GET(self):
  if self.path=='/workflow':return self.send(200,web_file('workflow.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/workflow':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   rows=[]
   for r in c.execute('SELECT * FROM workflow ORDER BY id DESC'):
    if visible(u,r): rows.append(dict(r)|{'history':[dict(h) for h in c.execute('SELECT * FROM workflow_history WHERE item=? ORDER BY id',(r['id'],))]})
   return self.send(200,rows)
 def do_POST(self):
  if self.path not in ('/api/workflow/create','/api/workflow/action'):return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE'); result=create(c,u,d) if self.path.endswith('/create') else transition(c,u,d)
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Операция запрещена'})
  except Exception:return self.send(400,{'error':'Некорректные данные'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 else: ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
