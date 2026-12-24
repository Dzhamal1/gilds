"""Local synthetic-data financial and legal workflow; not accounting software."""
from layout import web_file
import app, portal, control, json, sys, getpass, datetime
from decimal import Decimal
from http.server import ThreadingHTTPServer
OWNERS={15:{'legal'},16:{'legal'},17:{'accountant'},18:{'accountant'},19:{'accountant','legal'},20:{'dues'}}
ROUTES={15:['Черновик','Анализ','Судебное рассмотрение','Исполнение','Закрыт'],16:['Черновик','Подготовка','Направлена','Результат проверяется','Закрыт'],18:['Черновик','Действует','Контроль возврата','Результат проверяется','Закрыт'],19:['Черновик','Проверено','Контроль обеспечения','Результат проверяется','Закрыт'],20:['Черновик','Сверено','Работа с задолженностью','Результат проверяется','Закрыт']}
def init():
 control.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS finance_history(id INTEGER PRIMARY KEY,entry INTEGER REFERENCES entries(id),actor TEXT NOT NULL,old_status TEXT,new_status TEXT,note TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS fund_reconciliation(entry INTEGER PRIMARY KEY REFERENCES entries(id),bank TEXT NOT NULL,ledger TEXT NOT NULL,source TEXT NOT NULL,actor TEXT NOT NULL,updated TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS loan_schedule(id INTEGER PRIMARY KEY,entry INTEGER REFERENCES entries(id),due TEXT NOT NULL,amount TEXT NOT NULL,paid TEXT NOT NULL,source TEXT NOT NULL,actor TEXT NOT NULL,UNIQUE(entry,due));''')
def money(v):
 n=Decimal(str(v));
 if not n.is_finite() or n<0 or n>Decimal('1000000000000000') or n!=n.quantize(Decimal('.01')):raise ValueError('Сумма')
 return n.quantize(Decimal('.01'))
def permitted(c,u,i):
 r=control.row(c,i); reg=r['registry']
 if u['role'] not in OWNERS.get(reg,set()) or not portal.allowed(c,u,reg,write=True):raise PermissionError()
 return r
def note(d):
 s=str(d['source']).strip()
 if not s or len(s)>2000:raise ValueError('Источник')
 return s
def reconcile(c,u,d):
 r=permitted(c,u,d['id']);
 if r['registry']!=17:raise ValueError()
 b,l=money(d['bank']),money(d['ledger']);s=note(d)
 c.execute('INSERT INTO fund_reconciliation(entry,bank,ledger,source,actor) VALUES(?,?,?,?,?) ON CONFLICT(entry) DO UPDATE SET bank=excluded.bank,ledger=excluded.ledger,source=excluded.source,actor=excluded.actor,updated=CURRENT_TIMESTAMP',(r['id'],str(b),str(l),s,u['login']))
 log(c,r,u,r['status'],f'Сверка: банк {b}; учет {l}; {s}')
 return str(b-l)
def installment(c,u,d):
 r=permitted(c,u,d['id']);
 if r['registry']!=18:raise ValueError()
 due=app.date(d['due']); a,p=money(d['amount']),money(d['paid']);s=note(d)
 if p>a or a==0:raise ValueError()
 c.execute('INSERT INTO loan_schedule(entry,due,amount,paid,source,actor) VALUES(?,?,?,?,?,?) ON CONFLICT(entry,due) DO UPDATE SET amount=excluded.amount,paid=excluded.paid,source=excluded.source,actor=excluded.actor',(r['id'],due,str(a),str(p),s,u['login']))
 log(c,r,u,r['status'],f'График {due}: {a}, оплачено {p}; {s}')
 return str(a-p)
def log(c,r,u,new,s):c.execute('INSERT INTO finance_history(entry,actor,old_status,new_status,note) VALUES(?,?,?,?,?)',(r['id'],u['login'],r['status'],new,s))
def transition(c,u,d):
 r=permitted(c,u,d['id']); route=ROUTES.get(r['registry'],[]);new=d['status'];s=note(d)
 if r['status'] not in route or route.index(r['status'])+1>=len(route) or route[route.index(r['status'])+1]!=new:raise ValueError('Маршрут')
 if new=='Закрыт':
  last=c.execute('SELECT actor FROM finance_history WHERE entry=? AND old_status<>new_status ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone()
  if not last or last[0]==u['login']:raise PermissionError()
  if r['registry']==18 and (json.loads(r['data']).get('remaining') is None or money(json.loads(r['data'])['remaining'])!=0 or c.execute('SELECT 1 FROM loan_schedule WHERE entry=? AND amount<>paid',(r['id'],)).fetchone()):raise ValueError('Остаток займа')
  if r['registry']==20:
   data=json.loads(r['data']);
   if 'accrued' not in data or 'paid' not in data or money(data['paid'])<money(data['accrued']):raise ValueError('Задолженность')
 c.execute('UPDATE entries SET status=? WHERE id=?',(new,r['id']));log(c,r,u,new,s);return new
def listing(c,u):
 out=[];today=datetime.date.today().isoformat()
 if portal.ROLES[u['role']]['restricted']:return out
 for reg in OWNERS:
  if not portal.allowed(c,u,reg):continue
  for r in app.records_all(c,reg):
   d=r['data']; extra={}; route=ROUTES.get(reg,[])
   if reg==17:
    a=c.execute('SELECT * FROM fund_reconciliation WHERE entry=?',(r['id'],)).fetchone();extra['reconciliation']=dict(a)|{'difference':str(money(a['bank'])-money(a['ledger']))} if a else None
    extra['shortfall']=str(max(Decimal(0),money(d['required_amount'])-money(d['balance']))) if 'required_amount' in d and 'balance' in d else None
   if reg==18:
    rows=[dict(x) for x in c.execute('SELECT * FROM loan_schedule WHERE entry=? ORDER BY due',(r['id'],))];extra['schedule']=rows;extra['overdue']=str(sum((money(x['amount'])-money(x['paid']) for x in rows if x['due']<today),Decimal(0))) if rows else None
   if reg==20:extra['debt']=str(max(Decimal(0),money(d['accrued'])-money(d['paid']))) if 'accrued' in d and 'paid' in d else None
   if reg==15:extra['hearing_past']=bool(d.get('hearing') and d['hearing']<today and r['status']!='Закрыт')
   if reg==19:extra['expired']=bool(d.get('expiry') and d['expiry']<today and r['status']!='Закрыт')
   idx=route.index(r['status']) if r['status'] in route else -1
   out.append(r|extra|{'next':route[idx+1:idx+2] if idx>=0 and u['role'] in OWNERS[reg] else [],'history':[dict(x) for x in c.execute('SELECT * FROM finance_history WHERE entry=? ORDER BY id',(r['id'],))]})
 return out
class Handler(control.Handler):
 def do_GET(self):
  if self.path=='/finance':return self.send(200,web_file('finance.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/finance':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   return self.send(200,listing(c,u))
 def do_POST(self):
  actions={'/api/finance/reconcile':reconcile,'/api/finance/installment':installment,'/api/finance/action':transition}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');result=actions[self.path](c,u,d)
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Нет полномочий'})
  except Exception:return self.send(400,{'error':'Некорректные данные или маршрут'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='add-user':portal.add_user(sys.argv[2],sys.argv[3],getpass.getpass('Пароль: '))
 else:ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
