"""Local prototype: manual meeting tallies, not legally valid electronic voting."""
from layout import web_file
import app, portal, finance, control, json, sys, getpass
from http.server import ThreadingHTTPServer
REGS={21,27,28,29,33,36,37,38,39,40,41,42}
OWNERS={21:'council_secretary',27:'technical',28:'development',29:'inspection',33:'council_secretary',36:'council_secretary',39:'council_secretary',41:'council_secretary',42:'council_secretary'}
ROUTE=['Черновик','На рассмотрении','Результат зафиксирован','Контроль исполнения','Закрыт']
def init():
 finance.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS governance_history(id INTEGER PRIMARY KEY,entry INTEGER REFERENCES entries(id),actor TEXT NOT NULL,status TEXT NOT NULL,source TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS assembly_tally(vote INTEGER PRIMARY KEY REFERENCES entries(id),eligible INTEGER NOT NULL,present INTEGER NOT NULL,yes INTEGER NOT NULL,no INTEGER NOT NULL,abstain INTEGER NOT NULL,quorum_num INTEGER NOT NULL,quorum_den INTEGER NOT NULL,pass_num INTEGER NOT NULL,pass_den INTEGER NOT NULL,source TEXT NOT NULL,actor TEXT NOT NULL);''')
def integer(v):
 if isinstance(v,bool) or not str(v).isdigit() or int(v)>10000000:raise ValueError('Число')
 return int(v)
def calculate(d):
 e,p,y,n,a,qn,qd,pn,pd=[integer(d[k]) for k in ('eligible','present','yes','no','abstain','quorum_num','quorum_den','pass_num','pass_den')]
 if not (0<e and 0<=p<=e and y+n+a==p and 0<qn<=qd and 0<pn<=pd):raise ValueError('Некорректный подсчет')
 # Strictly greater than selected fraction; demonstration only.
 quorum=p*qd>e*qn
 return {'quorum':quorum,'passed':quorum and y*pd>p*pn,'rule':'Строго больше выбранной доли; предварительный расчет'}
def tally(c,u,d):
 if u['role']!='council_secretary' or not portal.allowed(c,u,40,write=True):raise PermissionError()
 r=control.row(c,d['id']);
 if r['registry']!=40:raise ValueError()
 result=calculate(d);source=finance.note(d)
 keys=('eligible','present','yes','no','abstain','quorum_num','quorum_den','pass_num','pass_den')
 c.execute('INSERT INTO assembly_tally VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],*[integer(d[k]) for k in keys],source,u['login']))
 c.execute('INSERT INTO governance_history(entry,actor,status,source) VALUES(?,?,?,?)',(r['id'],u['login'],'Предварительный подсчет',source));return result
def transition(c,u,d):
 r=control.row(c,d['id']); reg=r['registry']; new=d['status'];source=finance.note(d)
 if OWNERS.get(reg)!=u['role'] or not portal.allowed(c,u,reg,write=True):raise PermissionError()
 if r['status'] not in ROUTE or ROUTE.index(r['status'])+1>=len(ROUTE) or ROUTE[ROUTE.index(r['status'])+1]!=new:raise ValueError('Маршрут')
 if new=='Закрыт':
  last=c.execute('SELECT actor FROM governance_history WHERE entry=? ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
  if not last or last[0]==u['login']:raise PermissionError('Второй специалист')
 c.execute('UPDATE entries SET status=? WHERE id=?',(new,r['id']));c.execute('INSERT INTO governance_history(entry,actor,status,source) VALUES(?,?,?,?)',(r['id'],u['login'],new,source));return new
def listing(c,u):
 if portal.ROLES[u['role']]['restricted']:return []
 out=[]
 for reg in sorted(REGS):
  if not portal.allowed(c,u,reg):continue
  for r in app.records_all(c,reg):
   t=c.execute('SELECT * FROM assembly_tally WHERE vote=?',(r['id'],)).fetchone(); idx=ROUTE.index(r['status']) if r['status'] in ROUTE else -1
   out.append(r|{'next':ROUTE[idx+1:idx+2] if idx>=0 and OWNERS.get(reg)==u['role'] else [],'tally':dict(t)|calculate(dict(t)) if t else None,'history':[dict(x) for x in c.execute('SELECT * FROM governance_history WHERE entry=? ORDER BY id',(r['id'],))]})
 return out
class Handler(finance.Handler):
 def do_GET(self):
  if self.path=='/governance':return self.send(200,web_file('governance.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/governance':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   return self.send(200,listing(c,u))
 def do_POST(self):
  actions={'/api/governance/tally':tally,'/api/governance/action':transition}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');result=actions[self.path](c,u,d)
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Нет полномочий'})
  except Exception:return self.send(400,{'error':'Некорректные данные, повторный подсчет или маршрут'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 else:ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
