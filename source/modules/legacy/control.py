"""Local control workflow. Only synthetic data; no external integrations."""
from layout import web_file
import app, portal, workflow, sys, getpass, json, datetime
from http.server import ThreadingHTTPServer
FACTORS={'overdue':20,'termination':25,'unresolved':15,'fund':30,'selfcontrol_missing':10,'financial':15,'repeat':15,'staff':10}
OWNERS={11:{'kau','project'},12:{'kau','project','monitor'},13:{'cc'},14:{'dk'}}
OBSERVERS={'president','deputy_council','council_secretary'}
def init():
 workflow.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS control_history(id INTEGER PRIMARY KEY,entry INTEGER NOT NULL REFERENCES entries(id),actor TEXT NOT NULL,old_status TEXT,new_status TEXT,note TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS risk_assessment(entry INTEGER PRIMARY KEY REFERENCES entries(id),factors TEXT NOT NULL,score INTEGER NOT NULL,source TEXT NOT NULL,actor TEXT NOT NULL,updated TEXT DEFAULT CURRENT_TIMESTAMP);''')
def score(factors):
 if not isinstance(factors,list) or any(x not in FACTORS for x in factors) or len(set(factors))!=len(factors):raise ValueError('Факторы')
 return min(100,sum(FACTORS[x] for x in factors))
def row(c,i):
 r=c.execute('SELECT * FROM entries WHERE id=?',(int(i),)).fetchone()
 if not r:raise ValueError('Запись')
 return r
def assess(c,u,d):
 r=row(c,d['id']); source=str(d['source']).strip(); factors=d['factors']; n=score(factors)
 if r['registry']!=12 or u['role'] not in OWNERS[12] or not portal.allowed(c,u,12,write=True):raise PermissionError()
 if not source or len(source)>2000:raise ValueError()
 c.execute('INSERT INTO risk_assessment(entry,factors,score,source,actor) VALUES(?,?,?,?,?) ON CONFLICT(entry) DO UPDATE SET factors=excluded.factors,score=excluded.score,source=excluded.source,actor=excluded.actor,updated=CURRENT_TIMESTAMP',(r['id'],json.dumps(factors),n,source,u['login']))
 c.execute('INSERT INTO control_history(entry,actor,old_status,new_status,note) VALUES(?,?,?,?,?)',(r['id'],u['login'],r['status'],r['status'],f'Оценка {n}: {source}'))
 return n
ROUTES={11:{'Черновик':['Проверено'],'Проверено':['На устранении'],'На устранении':['На проверке'],'На проверке':['На устранении','Устранено']},12:{'Черновик':['Подтвержден'],'Подтвержден':['Меры приняты'],'Меры приняты':['На проверке'],'На проверке':['Подтвержден','Закрыт']},13:{'Черновик':['Подготовка'],'Подготовка':['Проверка'],'Проверка':['Проект акта'],'Проект акта':['Акт проверен'],'Акт проверен':['Контроль устранения'],'Контроль устранения':['Завершено','Передано в ДК']},14:{'Черновик':['Материалы приняты'],'Материалы приняты':['Уведомление'],'Уведомление':['Рассмотрение'],'Рассмотрение':['Проект решения'],'Проект решения':['Решение зафиксировано'],'Решение зафиксировано':['Контроль исполнения'],'Контроль исполнения':['Завершено']}}
def transition(c,u,d):
 r=row(c,d['id']); reg=r['registry']; new=d['status']; note=str(d['note']).strip()
 if u['role'] not in OWNERS.get(reg,set()) or not portal.allowed(c,u,reg,write=True):raise PermissionError()
 if new not in ROUTES[reg].get(r['status'],[]) or not note or len(note)>20000:raise ValueError('Маршрут или основание')
 if new in {'Устранено','Закрыт','Завершено','Акт проверен','Решение зафиксировано'}:
  last=c.execute('SELECT actor FROM control_history WHERE entry=? AND old_status<>new_status ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
  if not last or last[0]==u['login']:raise PermissionError('Нужен второй специалист')
 c.execute('UPDATE entries SET status=? WHERE id=?',(new,r['id']))
 c.execute('INSERT INTO control_history(entry,actor,old_status,new_status,note) VALUES(?,?,?,?,?)',(r['id'],u['login'],r['status'],new,note));return new
def listing(c,u):
 out=[]
 for reg in (11,12,13,14):
  for r in app.records_all(c,reg):
   if not portal.allowed(c,u,reg,r['id']):continue
   if portal.ROLES[u['role']]['restricted']:continue
   a=c.execute('SELECT * FROM risk_assessment WHERE entry=?',(r['id'],)).fetchone()
   out.append(r|{'assessment':dict(a) if a else None,'next':ROUTES[reg].get(r['status'],[]) if u['role'] in OWNERS[reg] else [],'history':[dict(h) for h in c.execute('SELECT * FROM control_history WHERE entry=? ORDER BY id',(r['id'],))]})
 return out
class Handler(workflow.Handler):
 def do_GET(self):
  if self.path=='/control':return self.send(200,web_file('control.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/control':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   return self.send(200,listing(c,u))
 def do_POST(self):
  if self.path not in ('/api/control/assess','/api/control/action'):return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE'); result=assess(c,u,d) if self.path.endswith('assess') else transition(c,u,d)
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Операция запрещена'})
  except Exception:return self.send(400,{'error':'Некорректные данные или маршрут'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 else:ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
