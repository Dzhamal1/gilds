"""Базовая SQLite-совместимость: записи, связи и исторический HTTP API."""
import os,json,sqlite3,secrets,hmac,datetime,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse,parse_qs
from decimal import Decimal,InvalidOperation
import core_db, core_http
from layout import SOURCE_ROOT, CONFIG_ROOT, web_file
ROOT=SOURCE_ROOT
DB=Path(os.environ.get('GUILD_DB',str(ROOT/'demo.sqlite3')))
TOKEN=os.environ.get('GUILD_TOKEN') or secrets.token_urlsafe(24)
SCHEMA=json.loads((CONFIG_ROOT/'schema.json').read_text(encoding='utf-8')); S={r['id']:r for r in SCHEMA}
class ClosingConnection(sqlite3.Connection):
 def __exit__(self,typ,value,traceback):
  try:return super().__exit__(typ,value,traceback)
  finally:self.close()
def connect():
 c=sqlite3.connect(DB,factory=ClosingConnection); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
 with connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS entries(id INTEGER PRIMARY KEY,registry INTEGER NOT NULL CHECK(registry BETWEEN 1 AND 55),title TEXT NOT NULL,source TEXT NOT NULL,owner TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'Черновик',deadline TEXT,data TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS links(entry_id INTEGER REFERENCES entries(id),field TEXT,target_id INTEGER REFERENCES entries(id),PRIMARY KEY(entry_id,field)); CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,entry_id INTEGER REFERENCES entries(id),action TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE INDEX IF NOT EXISTS idx_registry ON entries(registry); CREATE INDEX IF NOT EXISTS links_target_field ON links(target_id,field,entry_id);''')
  core_db.protect_append_only(c, 'audit')
def date(v): return datetime.date.fromisoformat(v).isoformat()
def create(c,d):
 reg=int(d['registry']); schema=S[reg]; data=d.get('data',{}); out={}; links=[]
 if not isinstance(data,dict) or set(data)-{f['key'] for f in schema['fields']}: raise ValueError('Неизвестные поля')
 title=str(d['title']).strip(); source=str(d['source']).strip(); owner=str(d.get('owner') or schema['owner']).strip()
 if not all(0<len(x)<=500 for x in (title,source,owner)): raise ValueError('Обязательные общие поля')
 for f in schema['fields']:
  k=f['key']; v=data.get(k); t=f['type']
  if v is None or v=='':
   if f['required']: raise ValueError('Обязательное поле: '+k)
   continue
  if t=='ref':
   v=int(v); row=c.execute('SELECT registry FROM entries WHERE id=?',(v,)).fetchone()
   if not row or row[0]!=f['target']: raise ValueError('Неверная связь: '+k)
   links.append((k,v))
  elif t=='date': v=date(v)
  elif t=='int':
   if not re.fullmatch(r'\d+',str(v)): raise ValueError('Целое неотрицательное: '+k)
   v=int(v)
  elif t=='money':
   n=Decimal(str(v));
   if not n.is_finite() or n<0 or n>Decimal('1000000000000000') or n!=n.quantize(Decimal('.01')): raise ValueError('Сумма: '+k)
   v=str(n.quantize(Decimal('.01')))
  else:
   v=str(v).strip()
   if not v or len(v)>10000: raise ValueError('Текст: '+k)
  out[k]=v
 for k in ('registry_number','eis_id','agent_code','login','inventory_number'):
  if k in out and c.execute('SELECT 1 FROM entries WHERE registry=? AND json_extract(data,?)=?',(reg,'$.'+k,out[k])).fetchone(): raise ValueError('Дубликат: '+k)
 deadline=date(d['deadline']) if d.get('deadline') else None
 rid=c.execute('INSERT INTO entries(registry,title,source,owner,deadline,data) VALUES(?,?,?,?,?,?)',(reg,title,source,owner,deadline,json.dumps(out,ensure_ascii=False))).lastrowid
 c.executemany('INSERT INTO links VALUES(?,?,?)',[(rid,k,v) for k,v in links]); c.execute('INSERT INTO audit(entry_id,action) VALUES(?,?)',(rid,'create')); return rid
def records(c,reg=None,q='',limit=1000,offset=0,scope_login=None):
 if type(limit) is not int or type(offset) is not int or not 1<=limit<=1000 or not 0<=offset<=10000000:raise ValueError('Некорректная страница')
 sql='SELECT * FROM entries WHERE 1=1'; args=[]
 if reg: sql+=' AND registry=?'; args.append(int(reg))
 if scope_login is not None:
  sql+=' AND EXISTS (SELECT 1 FROM scope WHERE login=? AND entry_id=entries.id)';args.append(scope_login)
 if q:
  c.create_function('guild_casefold',1,lambda x: str(x or '').casefold(),deterministic=True)
  sql+=' AND (instr(guild_casefold(title),?)>0 OR instr(guild_casefold(data),?)>0)'; args.extend([str(q).casefold(),str(q).casefold()])
 return [dict(r)|{'data':json.loads(r['data'])} for r in c.execute(sql+' ORDER BY id DESC LIMIT ? OFFSET ?',args+[limit,offset])]
def records_all(c,reg=None,q='',scope_login=None):
 offset=0
 while True:
  batch=records(c,reg,q,1000,offset,scope_login)
  yield from batch
  if len(batch)<1000:return
  offset+=1000
class Handler(BaseHTTPRequestHandler):
 def send(self,status,data,typ='application/json; charset=utf-8'):
  b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode(); self.send_response(status); core_http.error_headers(self,status,data); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(b)
 def auth(self):
  return hmac.compare_digest(core_http.bearer(self.headers).encode(), TOKEN.encode())
 def do_GET(self):
  p=urlparse(self.path); q=parse_qs(p.query)
  if p.path=='/': return self.send(200,web_file('index.html').read_bytes(),'text/html; charset=utf-8')
  if not self.auth(): return self.send(401,{'error':'Нет доступа'})
  try:
   with connect() as c:
    if p.path=='/api/registries': return self.send(200,SCHEMA)
    if p.path=='/api/records': return self.send(200,records(c,q.get('registry',[None])[0],q.get('q',[''])[0]))
    if p.path=='/api/audit': return self.send(200,[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 1000')])
   self.send(404,{'error':'Не найдено'})
  except ValueError: self.send(400,{'error':'Некорректный запрос'})
  except Exception as exc:return core_http.send_failure(self,exc)
 def do_POST(self):
  if not self.auth(): return self.send(401,{'error':'Нет доступа'})
  if self.path not in ('/api/records','/api/import'): return self.send(404,{'error':'Не найдено'})
  try:
   d=core_http.read_json_body(self); batch=d if self.path=='/api/import' else [d]
   if not isinstance(batch,list) or not 1<=len(batch)<=500: raise ValueError('Размер пакета')
   with connect() as c:
    c.execute('BEGIN IMMEDIATE'); ids=[create(c,x) for x in batch]
   self.send(201,{'ids':ids})
  except (ValueError,KeyError,TypeError,OverflowError,InvalidOperation,sqlite3.IntegrityError) as e: self.send(400,{'error':str(e) if isinstance(e,ValueError) else 'Некорректные данные'})
  except Exception as exc:return core_http.send_failure(self,exc)
if __name__=='__main__':
 init(); print('http://127.0.0.1:8080\nТокен: '+TOKEN,flush=True); ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
