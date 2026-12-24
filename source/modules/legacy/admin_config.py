"""Versioned report and checklist configuration; no executable user code."""
from layout import web_file
import app,portal,completion,json,shutil,datetime

def init():
 completion.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS admin_config(name TEXT,version INTEGER,kind TEXT,payload TEXT,actor TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(name,version));''')
def require(u):
 if not u or u['role']!='uit':raise PermissionError()
def save(c,u,d):
 require(u); name=d['name'].strip(); kind=d['kind']; p=d['payload']
 if not 1<=len(name)<=100 or kind not in ('report','checklist'):raise ValueError()
 if kind=='report':
  if set(p)!={'registry','fields'} or p['registry'] not in app.S or not isinstance(p['fields'],list) or not p['fields'] or len(set(p['fields']))!=len(p['fields']) or not set(p['fields'])<= {'id','title','status','deadline','source'}:raise ValueError()
 else:
  if set(p)!={'items'} or not isinstance(p['items'],list) or not 1<=len(p['items'])<=100 or any(not isinstance(x,str) or not 1<=len(x.strip())<=500 for x in p['items']):raise ValueError()
 c.execute('BEGIN IMMEDIATE'); v=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM admin_config WHERE name=?',(name,)).fetchone()[0];c.execute('INSERT INTO admin_config(name,version,kind,payload,actor) VALUES(?,?,?,?,?)',(name,v,kind,json.dumps(p,ensure_ascii=False),u['login']));return {'version':v}
def listing(c,u):
 require(u);return [dict(r) for r in c.execute('SELECT * FROM admin_config ORDER BY name,version DESC')]
def report(c,u,name):
 if not u or portal.ROLES[u['role']]['restricted']:raise PermissionError()
 r=c.execute('SELECT * FROM admin_config WHERE name=? ORDER BY version DESC LIMIT 1',(name,)).fetchone()
 if not r or r['kind']!='report':raise ValueError()
 p=json.loads(r['payload']);reg=p['registry'];
 if reg not in portal.ROLES[u['role']]['read']:raise PermissionError()
 return [{k:x[k] for k in p['fields']} for x in app.records_all(c,reg) if portal.allowed(c,u,reg,x['id'])]
def health(c,u):
 require(u);return {'database_check':c.execute('PRAGMA quick_check').fetchone()[0],'foreign_key_violations':len(c.execute('PRAGMA foreign_key_check').fetchall()),'disk_free_bytes':shutil.disk_usage(app.DB.parent).free,'database_bytes':app.DB.stat().st_size,'records':c.execute('SELECT COUNT(*) FROM entries').fetchone()[0],'active_signals':c.execute('SELECT COUNT(*) FROM auto_queue WHERE active=1').fetchone()[0],'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
class Handler(completion.Handler):
 def do_GET(self):
  if self.path=='/admin-config':return self.send(200,web_file('admin_config.html').read_bytes(),'text/html; charset=utf-8')
  if self.path not in ('/api/admin-config','/api/admin-health'):return super().do_GET()
  try:
   with app.connect() as c:r=listing(c,self.user(c)) if self.path.endswith('config') else health(c,self.user(c))
   return self.send(200,r)
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  if self.path not in ('/api/admin-config','/api/config-report'):return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c);d=self.body();r=save(c,u,d) if self.path.endswith('admin-config') else report(c,u,d['name'])
   return self.send(200,r)
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except Exception:return self.send(400,{'error':'Некорректные данные'})
