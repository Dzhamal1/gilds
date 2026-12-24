"""Local pilot extensions. No live integrations or external AI."""
import app, member, portal, security, secrets, hashlib, hmac, time, json, base64, sqlite3, datetime, re
ROUTE={'selfcontrol':'uit','appeal':'apu','contract':'kau','correction':'apu','remedy':'cc','legal':'legal'}
def init():
 member.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS invitations(token_hash TEXT PRIMARY KEY,org INTEGER REFERENCES entries(id),login TEXT UNIQUE,expires INTEGER,used INTEGER DEFAULT 0); CREATE TABLE IF NOT EXISTS member_requests(id INTEGER PRIMARY KEY,entry INTEGER UNIQUE REFERENCES entries(id),org INTEGER REFERENCES entries(id),role TEXT,status TEXT DEFAULT 'new',response TEXT DEFAULT ''); CREATE TABLE IF NOT EXISTS member_documents(id INTEGER PRIMARY KEY,request INTEGER REFERENCES member_requests(id),name TEXT,content BLOB,sha TEXT,UNIQUE(request,sha));''')
def invite(c,u,org,login):
 security.require(u)
 if not re.fullmatch(r'[A-Za-z0-9_.-]{3,80}',login):raise ValueError('login')
 if not c.execute('SELECT 1 FROM entries WHERE id=? AND registry=1',(org,)).fetchone() or c.execute('SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,\'$.organization\')=?',(org,)).fetchone():raise ValueError('organization')
 token=secrets.token_urlsafe(32); c.execute('INSERT INTO invitations VALUES(?,?,?,?,0)',(hashlib.sha256(token.encode()).hexdigest(),org,login,int(time.time())+86400));return token
def activate(c,token,password):
 if not isinstance(password,str) or not 12<=len(password)<=256:raise ValueError('password')
 r=c.execute('SELECT * FROM invitations WHERE token_hash=? AND used=0 AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
 if not r:raise PermissionError()
 salt=secrets.token_hex(16);c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(r['login'],'member',salt,portal.digest(password,salt)));member.bind(c,r['login'],r['org'],True);member.membership(c,{'login':r['login'],'role':'member'});c.execute('UPDATE invitations SET used=1 WHERE token_hash=?',(r['token_hash'],));return True
def submit(c,u,d):
 rid=member.submit(c,u,d);org=member.membership(c,u)['organization'];c.execute('INSERT OR IGNORE INTO member_requests(entry,org,role) VALUES(?,?,?)',(rid,org,ROUTE[d['kind']]));return rid
def requests(c,u):
 if u['role']=='member':return [dict(r) for r in c.execute('SELECT * FROM member_requests WHERE org=?',(member.membership(c,u)['organization'],))]
 if u['role'] not in set(ROUTE.values()):raise PermissionError()
 return [dict(r) for r in c.execute('SELECT * FROM member_requests WHERE role=?',(u['role'],))]
def respond(c,u,d):
 if u['role'] not in set(ROUTE.values()) or d['status'] not in ('working','answered') or not isinstance(d['response'],str) or not 1<=len(d['response'])<=4000:raise ValueError()
 if not c.execute('UPDATE member_requests SET status=?,response=? WHERE id=? AND role=?',(d['status'],d['response'],d['id'],u['role'])).rowcount:raise PermissionError()
 return True
def attach(c,u,d):
 m=member.membership(c,u)
 if not m['can_submit'] or not c.execute('SELECT 1 FROM member_requests WHERE id=? AND org=?',(d['request'],m['organization'])).fetchone():raise PermissionError()
 if not re.fullmatch(r'[\w .-]{1,100}\.txt',d['name']) or '..' in d['name']:raise ValueError('Only text pilot attachments')
 b=base64.b64decode(d['content'],validate=True);b.decode('utf-8')
 if not 0<len(b)<=200000:raise ValueError()
 c.execute('INSERT OR IGNORE INTO member_documents(request,name,content,sha) VALUES(?,?,?,?)',(d['request'],d['name'],b,hashlib.sha256(b).hexdigest()));return True
def notices(c,u):
 dash=member.dashboard(c,u); today=datetime.date.today();out=[]
 from decimal import Decimal
 for s in dash['sections']:
  for r in s['records']:
   d=r['data'];msg=None
   if s['registry']==4 and d.get('end') and (datetime.date.fromisoformat(d['end'])-today).days<=30:msg='Проверьте срок и фактическое исполнение договора'
   if s['registry']==20 and 'accrued' in d and 'paid' in d and Decimal(d['accrued'])>Decimal(d['paid']):msg='Проверьте задолженность с бухгалтерией'
   if s['registry']==11:msg='Проверьте статус устранения несоответствия'
   if msg:out.append({'record':r['id'],'message':msg,'status':'требует проверки'})
 return out
class Handler(member.Handler):
 def do_GET(self):
  if self.path not in ('/api/lk/requests','/api/lk/notices'):return super().do_GET()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    return self.send(200,(requests if self.path.endswith('requests') else notices)(c,u))
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  actions={'/api/lk/invite':lambda c,u,d:invite(c,u,d['org'],d['login']),'/api/lk/respond':respond,'/api/lk/attach':attach,'/api/member/submit':submit}
  if self.path not in actions and self.path!='/api/lk/activate':return super().do_POST()
  try:
   d=self.body()
   with app.connect() as c:
    c.execute('BEGIN IMMEDIATE')
    if self.path=='/api/lk/activate':r=activate(c,d['token'],d['password'])
    else:
     u=self.user(c)
     if not u:return self.send(401,{'error':'Войдите'})
     r=actions[self.path](c,u,d)
   return self.send(200,{'result':r,'id':r})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные'})
