import os, sqlite3, json, secrets, hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from layout import SOURCE_ROOT, web_file
ROOT=SOURCE_ROOT
DB=ROOT/'demo.sqlite3'
TOKEN=os.environ.get('GUILD_TOKEN') or secrets.token_urlsafe(24)
REG='Члены Ассоциации|Кандидаты|Выбывшие члены|Контракты|Объекты|Заказчики|Технические заказчики|Субподрядчики|НРС|Самоконтроль|Несоответствия|Риски|Проверки КК|Производства ДК|Судебные дела|Претензии|Компенсационные фонды|Займы|Обеспечение займов|Взносы|Решения Совета|Поручения Президента|Поручения ГД|Обращения|Агенты|Лаборатории|Технические проблемы|Отраслевые проблемы|Проблемы закупок|Внутренние документы|Хозяйственные договоры|Имущество|Совещания|Публикации|Нормативные изменения|Общие собрания|Участники|Доверенности|Предложения членов|Голосования|Решения собраний|Исполнение решений собраний|Пользователи|Права доступа|ИИ-агенты|Паспорта ИИ|Задания ИИ|Результаты ИИ|События безопасности|Журнал действий|Резервирование|Источники|Интеграции|Ошибки ИИ|Затраты цифровизации'.split('|')
ACTIVE={1,4,5,11,12,22}
def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
 with connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, registry INTEGER NOT NULL, title TEXT NOT NULL, org_id INTEGER REFERENCES records(id), source TEXT NOT NULL, owner TEXT NOT NULL, deadline TEXT, status TEXT NOT NULL DEFAULT 'Черновик', created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, record_id INTEGER, action TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);''')
class Handler(BaseHTTPRequestHandler):
 def send(self,status,data,typ='application/json; charset=utf-8'):
  b=json.dumps(data,ensure_ascii=False).encode() if not isinstance(data,bytes) else data; self.send_response(status); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(b)
 def auth(self): return hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+TOKEN)
 def do_GET(self):
  if self.path=='/': return self.send(200,web_file('index.html').read_bytes(),'text/html; charset=utf-8')
  if not self.auth(): return self.send(401,{'error':'Нет доступа'})
  if self.path=='/api/registries': return self.send(200,[{'id':i,'name':n,'active':i in ACTIVE} for i,n in enumerate(REG,1)])
  if self.path=='/api/records':
   with connect() as c: return self.send(200,[dict(r) for r in c.execute('SELECT * FROM records ORDER BY id DESC')])
  self.send(404,{'error':'Не найдено'})
 def do_POST(self):
  if not self.auth(): return self.send(401,{'error':'Нет доступа'})
  if self.path!='/api/records': return self.send(404,{'error':'Не найдено'})
  try:
   size=int(self.headers.get('Content-Length','0')); assert 0<size<=16000
   d=json.loads(self.rfile.read(size)); reg=int(d['registry']); assert reg in ACTIVE
   fields=[str(d[k]).strip() for k in ('title','source','owner')]; assert all(0<len(x)<=500 for x in fields)
   org=int(d['org_id']) if d.get('org_id') else None
   with connect() as c:
    if reg!=1: assert org and c.execute('SELECT id FROM records WHERE id=? AND registry=1',(org,)).fetchone()
    else: assert org is None
    cur=c.execute('INSERT INTO records(registry,title,org_id,source,owner,deadline) VALUES(?,?,?,?,?,?)',(reg,fields[0],org,fields[1],fields[2],str(d.get('deadline',''))[:10])); rid=cur.lastrowid
    c.execute('INSERT INTO audit(record_id,action) VALUES(?,?)',(rid,'create'))
   self.send(201,{'id':rid})
  except (ValueError,KeyError,TypeError,AssertionError,sqlite3.Error): self.send(400,{'error':'Проверьте поля и связь с организацией'})
if __name__=='__main__':
 init(); print('http://127.0.0.1:8080\nТокен: '+TOKEN,flush=True); ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
