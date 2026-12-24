"""Local rule engine. Draft signals only; no official decisions or external calls."""
from layout import web_file
import app, portal, management, json, datetime, threading, logging
from decimal import Decimal
CLOSED={'Закрыт','Архив','Исполнено','Завершен','Завершён','Завершено','Устранено'}
RUNNERS={'uit','director','first_deputy','president'}
RULES={2:('admission','apu'),11:('remedy','kau'),12:('risk','monitor'),13:('inspection','cc'),14:('discipline','dk'),15:('court','legal'),16:('claim','legal'),18:('loan','accountant'),19:('security','accountant'),21:('council','council_secretary'),22:('president_task','director'),23:('gd_task','director'),24:('appeal','apu'),26:('lab','kau'),31:('household','aho'),42:('assembly','council_secretary')}
def init():
 management.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS auto_queue(entry INTEGER REFERENCES entries(id),rule TEXT,role TEXT,reason TEXT,priority INTEGER,active INTEGER DEFAULT 1,first_seen TEXT,last_seen TEXT,PRIMARY KEY(entry,rule)); CREATE TABLE IF NOT EXISTS auto_runs(id INTEGER PRIMARY KEY,stamp TEXT,signals INTEGER);''')
def scan(c,today=None):
 today=today or datetime.date.today().isoformat(); datetime.date.fromisoformat(today)
 found={}; rows=c.execute('SELECT * FROM entries').fetchall()
 def emit(r,rule,role,reason,priority):found[(r['id'],rule)]=(role,reason,priority)
 for r in rows:
  if r['status'] in CLOSED:continue
  d=json.loads(r['data']); reg=r['registry']
  if reg in RULES:
   rule,role=RULES[reg]; emit(r,rule,role,'Открытая карточка: проверить следующий этап',40)
  if r['deadline'] and r['deadline']<today:emit(r,'deadline',RULES.get(reg,('','uit'))[1],'Срок карточки истёк; проверить исполнение',80)
  if reg==4:
   if d.get('end') and d['end']<today:emit(r,'contract_due','monitor','Проверить срок и фактическое исполнение договора',90)
   if d.get('previous_contract'):emit(r,'repeat','monitor','Проверить связь с предыдущим контрактом',75)
  if reg==20 and 'accrued' in d and 'paid' in d and Decimal(d['accrued'])>Decimal(d['paid']):emit(r,'dues','dues','Сверить задолженность по взносам',70)
  if reg in (19,26,38) and d.get('expiry') and d['expiry']<today:emit(r,'expiry',RULES.get(reg,('','council_secretary'))[1],'Проверить истечение срока документа',80)
 c.execute('UPDATE auto_queue SET active=0')
 for (entry,rule),(role,reason,priority) in found.items():
  c.execute('''INSERT INTO auto_queue VALUES(?,?,?,?,?,1,?,?) ON CONFLICT(entry,rule) DO UPDATE SET role=excluded.role,reason=excluded.reason,priority=excluded.priority,active=1,last_seen=excluded.last_seen''',(entry,rule,role,reason,priority,today,today))
 c.execute('INSERT INTO auto_runs(stamp,signals) VALUES(?,?)',(today,len(found)));return len(found)
def queue(c,u):
 if portal.ROLES[u['role']]['restricted']:raise PermissionError()
 return [dict(r) for r in c.execute('SELECT q.*,e.registry,e.title,e.source FROM auto_queue q JOIN entries e ON e.id=q.entry WHERE q.active=1 ORDER BY priority DESC,entry') if portal.allowed(c,u,r['registry'],r['entry']) and (u['role'] in RUNNERS or u['role']==r['role'])]
def worker(stop,interval=300):
 while not stop.is_set():
  try:
   with app.connect() as c:c.execute('BEGIN IMMEDIATE');scan(c)
  except Exception:logging.exception('Automation scan failed')
  stop.wait(interval)
class Handler(management.Handler):
 def do_GET(self):
  if self.path=='/automation':return self.send(200,web_file('automation.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/automation':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,queue(c,u))
   except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  if self.path!='/api/automation/run':return super().do_POST()
  with app.connect() as c:
   u=self.user(c)
   if not u or u['role'] not in RUNNERS:return self.send(403,{'error':'Нет доступа'})
   c.execute('BEGIN IMMEDIATE'); n=scan(c)
  return self.send(200,{'signals':n})
