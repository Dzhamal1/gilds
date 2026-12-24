"""Synthetic local member cabinet. No public deployment."""
from layout import web_file
import app, portal, security, json, sqlite3, datetime, re, getpass, sys
READ={4:['eis_id','price','advance','start','end'],9:['nrs_number','specialty'],10:['period','answers'],11:['requirement','remedy'],20:['period','accrued','paid'],24:['received','subject']}
def init():
 security.init()
 with app.connect() as c:c.executescript('CREATE TABLE IF NOT EXISTS member_accounts(login TEXT PRIMARY KEY REFERENCES accounts(login),organization INTEGER NOT NULL REFERENCES entries(id),can_submit INTEGER NOT NULL CHECK(can_submit IN (0,1)));')
def bind(c,login,org,submit):
 a=c.execute("SELECT 1 FROM accounts WHERE login=? AND role='member' AND active=1",(login,)).fetchone()
 o=c.execute('SELECT data FROM entries WHERE id=? AND registry=1',(org,)).fetchone()
 if not a or not o or type(submit)!=bool:raise ValueError('Неверная учетная запись или организация')
 c.execute('INSERT INTO member_accounts VALUES(?,?,?)',(login,org,int(submit)))
def membership(c,u):
 if u['role']!='member':raise PermissionError()
 m=c.execute('SELECT * FROM member_accounts WHERE login=?',(u['login'],)).fetchone()
 if not m or c.execute('SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,\'$.organization\')=?',(m['organization'],)).fetchone():raise PermissionError()
 return m
def dashboard(c,u):
 m=membership(c,u); org=m['organization']; o=c.execute('SELECT title,data FROM entries WHERE id=? AND registry=1',(org,)).fetchone(); d=json.loads(o['data']); result={'organization':o['title'],'profile':{k:d[k] for k in ['inn','registry_number','level_vv','level_odo'] if k in d},'can_submit':bool(m['can_submit']),'sections':[]}
 for reg,fields in READ.items():
  rows=[]
  for r in c.execute("SELECT id,title,status,data FROM entries WHERE registry=? AND json_extract(data,'$.organization')=? ORDER BY id DESC LIMIT 200",(reg,org)):
   data=json.loads(r['data']); rows.append({'id':r['id'],'title':r['title'],'status':r['status'],'data':{k:data[k] for k in fields if k in data}})
  result['sections'].append({'registry':reg,'name':app.S[reg]['name'],'records':rows})
 return result
def submit(c,u,d):
 m=membership(c,u)
 if not m['can_submit']:raise PermissionError()
 if set(d)!={'kind','subject','text'} or d['kind'] not in ['selfcontrol','appeal','contract','correction','remedy','legal']:raise ValueError()
 if not all(isinstance(d[k],str) and 0<len(d[k].strip())<=limit for k,limit in [('subject',180),('text',4000)]):raise ValueError()
 org=m['organization']; kind=d['kind']; title=d['subject'].strip(); body=d['text'].strip(); today=datetime.date.today().isoformat()
 reg=10 if kind=='selfcontrol' else 24
 data={'organization':org,'period':title,'answers':body} if reg==10 else {'organization':org,'received':today,'subject':kind+': '+title+'\n'+body}
 # identical submissions are idempotent within the same day
 existing=c.execute('SELECT id FROM entries WHERE registry=? AND source=? AND title=? AND data=?',(reg,'ЛК: '+u['login'],title,json.dumps(data,ensure_ascii=False))).fetchone()
 if existing:return existing[0]
 rid=app.create(c,{'registry':reg,'title':title,'source':'ЛК: '+u['login'],'owner':app.S[reg]['owner'],'data':data});c.execute("UPDATE entries SET status='На рассмотрении' WHERE id=?",(rid,));return rid
class Handler(security.Handler):
 def do_GET(self):
  if self.path=='/member':return self.send(200,web_file('member.html').read_bytes(),'text/html; charset=utf-8')
  if self.path=='/api/me':return super().do_GET()
  if self.path!='/api/member':
   with app.connect() as c:
    u=self.user(c)
    if u and u['role']=='member':return self.send(403,{'error':'Используйте личный кабинет'})
   return super().do_GET()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    return self.send(200,dashboard(c,u))
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  if self.path not in ['/api/member/submit','/api/login','/api/logout']:
   with app.connect() as c:
    u=self.user(c)
    if u and u['role']=='member':return self.send(403,{'error':'Нет доступа'})
  if self.path!='/api/member/submit':return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');rid=submit(c,u,d)
   return self.send(201,{'id':rid})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные'})
if __name__=='__main__':
 init()
 if len(sys.argv)>1 and sys.argv[1]=='bind':
  with app.connect() as c:bind(c,sys.argv[2],int(sys.argv[3]),sys.argv[4]=='submit')
 else:security.ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
