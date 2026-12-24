"""Local acceptance prototype: role dashboard, public AI gateway and staged imports."""
from layout import web_file
import app, portal, staff, json, os, urllib.request, urllib.parse, sqlite3, hashlib

def init():
 staff.init()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS staged_import(id INTEGER PRIMARY KEY, source TEXT NOT NULL, external_id TEXT NOT NULL, payload TEXT NOT NULL, fingerprint TEXT NOT NULL, state TEXT DEFAULT 'pending', actor TEXT NOT NULL, UNIQUE(source,external_id));''')

def overview(c,u):
 d=staff.dashboard(c,u)
 for r in d['registries']:
  r['count']=c.execute('SELECT count(*) FROM entries WHERE registry=?',(r['id'],)).fetchone()[0] if not portal.ROLES[u['role']]['restricted'] else None
 return d

def stage(c,u,d):
 if u['role']!='uit': raise PermissionError()
 if set(d)!={'source','external_id','record'} or d['source'] not in {'edo','accounting','eis','nostroy','registry'}: raise ValueError()
 if not isinstance(d['external_id'],str) or not 1<=len(d['external_id'])<=200: raise ValueError()
 r=d['record']; 
 if not isinstance(r,dict): raise ValueError()
 if not set(r)<= {'registry','title','source','data','deadline'} or int(r['registry']) not in app.S: raise ValueError()
 payload=json.dumps(r,sort_keys=True,ensure_ascii=False); fp=hashlib.sha256(payload.encode()).hexdigest()
 old=c.execute('SELECT id,fingerprint FROM staged_import WHERE source=? AND external_id=?',(d['source'],d['external_id'])).fetchone()
 if old:
  if old['fingerprint']!=fp: raise ValueError('Conflict')
  return old['id']
 return c.execute('INSERT INTO staged_import(source,external_id,payload,fingerprint,actor) VALUES(?,?,?,?,?)',(d['source'],d['external_id'],payload,fp,u['login'])).lastrowid

def public_ai(u,d):
 staff.require(u)
 if set(d)!={'topic'} or d['topic'] not in {'planning','quality','risk','reporting'}: raise ValueError()
 # Fixed public prompts only: no user text, database rows, or documents leave the system.
 endpoint=os.getenv('GUILD_AI_ENDPOINT',''); model=os.getenv('GUILD_AI_MODEL',''); key=os.getenv('GUILD_AI_KEY','')
 if os.getenv('GUILD_PILOT_OFFLINE')=='1' or not endpoint or not model: return {'mode':'disabled','answer':'Подключение модели не настроено'}
 parsed=urllib.parse.urlparse(endpoint)
 if parsed.scheme!='https' and not (parsed.scheme=='http' and parsed.hostname in {'127.0.0.1','localhost'}): raise ValueError()
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs): return None
 req=urllib.request.Request(endpoint,data=json.dumps({'model':model,'messages':[{'role':'user','content':'Provide a generic Russian-language construction association checklist: '+d['topic']}],'max_tokens':500}).encode(),headers={'Content-Type':'application/json',**({'Authorization':'Bearer '+key} if key else {})})
 with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res: result=json.loads(res.read(1000000))
 return {'mode':'model','answer':str(result['choices'][0]['message']['content'])[:10000]}
class Handler(staff.Handler):
 def do_GET(self):
  if self.path=='/workspace':return self.send(200,web_file('workspace.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/workspace':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,overview(c,u))
   except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  if self.path not in {'/api/workspace/stage','/api/workspace/ai'}:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body()
    if self.path.endswith('/stage'):
     c.execute('BEGIN IMMEDIATE'); result=stage(c,u,d)
    else:result=public_ai(u,d)
    c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],self.path))
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except Exception:return self.send(400,{'error':'Операция не выполнена'})
