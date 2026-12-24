"""Local versioned inspection requests; no real delivery or legal deadline determination."""
import base64,binascii,datetime as dt,hashlib,json,os,re,sqlite3
import app,access,documents6 as doc,membership7_access as mem,control9_schedule as schedule
from organization import Reject,fail,now,j
BASE='/api/control9/member-requests'
CALENDAR='Учебный календарь Пн–Пт без производственных праздников; UTC'
KINDS={'initial','supplementary','explanation_contradiction','explanation_representative','remediation'}
STAFF={'inspector':'act_create','kau_lead':'act_kau_review','chair':'act_chair','committee':'act_committee_vote','secretary':'act_delivery'}
MAX_FILES=10
MAX_FILE=256*1024

def enabled():return os.environ.get('GUILD_PART09')=='1'
def today():return dt.datetime.now(dt.timezone.utc).date()
def digest(s):return hashlib.sha256(j(s).encode('utf-8')).hexdigest()
def txt(x,k='поле',n=2000):return doc.text(x,k,n,True)
def workdays(d,n):
 while n:
  d+=dt.timedelta(days=1)
  if d.weekday()<5:n-=1
 return d.isoformat()
def init():
 with app.connect() as c:c.executescript("""
 CREATE TABLE IF NOT EXISTS control9_member_requests(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL REFERENCES control9_inspections(id),organization INTEGER NOT NULL REFERENCES entries(id),episode INTEGER NOT NULL,recipient TEXT NOT NULL REFERENCES accounts(login),kind TEXT NOT NULL,subject TEXT NOT NULL,body TEXT NOT NULL,days INTEGER NOT NULL,policy TEXT NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,creator TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL DEFAULT 0,created TEXT NOT NULL,updated TEXT NOT NULL,approved_by TEXT,delivered_at TEXT,due TEXT,delivery_evidence INTEGER);
 CREATE INDEX IF NOT EXISTS control9_member_scope ON control9_member_requests(inspection_id,id);
 CREATE INDEX IF NOT EXISTS control9_member_recipient ON control9_member_requests(recipient,organization,episode,public_version,id);
 CREATE TABLE IF NOT EXISTS control9_member_responses(id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES control9_member_requests(id),revision INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,body TEXT NOT NULL,evidence TEXT NOT NULL,sha256 TEXT NOT NULL,late INTEGER NOT NULL,UNIQUE(request_id,revision));
 CREATE TABLE IF NOT EXISTS control9_member_evidence(id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES control9_member_requests(id),purpose TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL);
 CREATE INDEX IF NOT EXISTS control9_member_files ON control9_member_evidence(request_id,purpose,id);
 CREATE TABLE IF NOT EXISTS control9_member_reviews(id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES control9_member_requests(id),response_id INTEGER NOT NULL UNIQUE REFERENCES control9_member_responses(id),actor TEXT NOT NULL,stamp TEXT NOT NULL,outcome TEXT NOT NULL,comment TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS control9_member_events(id INTEGER PRIMARY KEY,request_id INTEGER NOT NULL REFERENCES control9_member_requests(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(request_id,version));
 """)
def raw(c,id):
 r=c.execute('SELECT * FROM control9_member_requests WHERE id=?',(id,)).fetchone()
 return dict(r) if r else None
def current(c,org):
 r=mem.current(c,org)
 return r['episode'] if r and mem.member_active(c,org) else None
def member(c,u,r,write=False):
 return u['role']=='member' and r['recipient']==u['login'] and current(c,r['organization'])==r['episode'] and mem.member_can(c,u,r['organization'],'documents',write)
def staff_fn(c,u,id):
 if u['role'] not in {'cc','kau'}:return None
 return next((fn for fn,perm in STAFF.items() if schedule.can_inspection(c,u,id,perm)),None)
def read(c,u,r):
 if not r:return False
 if u['role']=='member':return bool(r['public_version'] and member(c,u,r))
 if u['role']=='president':return schedule.can_inspection(c,u,r['inspection_id'],'act_read')
 return staff_fn(c,u,r['inspection_id']) is not None
def sealed(r):
 x=json.loads(r['snapshot'])
 if digest(x)!=r['sha256'] or any(x[k]!=r[k] for k in ('inspection_id','organization','episode','recipient','kind','subject','body','days')) or x['policy']!=json.loads(r['policy']):fail(409,'Нарушена целостность запроса')
 return x
def timing(kind,procedure,days):
 if type(days) is not int or not 1<=days<=365:raise ValueError('Учебный срок')
 if kind not in KINDS:raise ValueError('Тип запроса')
 source='Срок назначен уполномоченным в учебном запросе; требуется отдельное основание'
 if kind in {'initial','supplementary'}:
  if procedure!='camera':fail(409,'Для выездной проверки срок комплекта требует отдельной согласованной политики')
  if kind=='initial' and days<5 or kind=='supplementary' and days>3:fail(409,'Нарушение учебного правила срока комплекта')
  source='S2 №411 п.4.4 — минимум 5 рабочих дней' if kind=='initial' else 'S2 №411 п.6.2 — не более 3 рабочих дней'
 elif kind in {'explanation_contradiction','explanation_representative'}:
  expected=5 if kind=='explanation_contradiction' else 3
  if days!=expected:fail(409,'Отдельный учебный срок пояснений')
  source='S1 п.8.6–8.8 — 5 рабочих дней' if expected==5 else 'S1 п.3.7 — 3 рабочих дня'
 return {'kind':kind,'procedure':procedure,'source':source,'calendar':CALENDAR,'trigger':'local_delivery','days':days,'unit':'working_days','warning':'Применимость и коллизии официальных требований подлежат отдельной проверке; просрочка не означает отказ','local_only':True}
def record(c,u,r,a,reason,details):
 c.execute('INSERT INTO control9_member_events(request_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],a,j(u),now(),reason,j(details)))
def create(c,u,d):
 doc.exact(d,{'inspection_id','inspection_version','kind','recipient_login','subject','request','days','reason'})
 i=doc.ident(d['inspection_id']);fn=staff_fn(c,u,i)
 if fn not in {'inspector','kau_lead'}:fail(403,'Только назначенный специалист')
 x=schedule.inspection_context(c,u,i)
 if not x or x['version']!=doc.ident(d['inspection_version']):fail(409,'Версия проверки изменилась')
 kind=d['kind'];policy=timing(kind,x['procedure'],d['days'])
 if x['state'] not in ({'authorized','preparing','notified','in_progress'} if kind in {'initial','supplementary'} else {'notified','in_progress','completed'}):fail(409,'Этап проверки не позволяет такой запрос')
 episode=current(c,x['org_id']);recipient=txt(d['recipient_login'],'получатель',160)
 if episode is None or not mem.member_can(c,{'login':recipient,'role':'member'},x['org_id'],'documents',True):fail(404,'Адресат недоступен')
 # Current inspection episode must match. Older schemas may have only a plan row;
 # otherwise accept only a demonstrably current creation date.
 ir=schedule.row(c,'inspections',i)
 bound=ir.get('membership_episode',ir.get('episode',ir.get('member_episode')))
 if 'membership_episode' in ir and bound is None:fail(409,'Исторический эпизод проверки требует сверки')
 if bound is None and ir.get('row_id'):
  z=c.execute('SELECT episode FROM control9_plan_rows WHERE id=?',(ir['row_id'],)).fetchone();bound=z[0] if z else None
 if bound is None:
  m=mem.current(c,x['org_id'])
  if ir['created'][:10]<m['effective_date']:fail(409,'Исторический эпизод проверки требует сверки')
  bound=episode
 if bound!=episode:fail(409,'Эпизод проверки изменился')
 subject=txt(d['subject'],'тема',300);body=txt(d['request'],'запрос',4000);reason=txt(d['reason'])
 snapshot={'inspection_id':i,'inspection_version':x['version'],'organization':x['org_id'],'episode':episode,'recipient':recipient,'kind':kind,'subject':subject,'body':body,'days':d['days'],'policy':policy}
 at=now();id=c.execute("INSERT INTO control9_member_requests(inspection_id,organization,episode,recipient,kind,subject,body,days,policy,snapshot,sha256,creator,state,version,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'draft',1,?,?)",(i,x['org_id'],episode,recipient,kind,subject,body,d['days'],j(policy),j(snapshot),digest(snapshot),j(u),at,at)).lastrowid
 r=raw(c,id);record(c,u,r,'create',reason,{'sha256':r['sha256']});return 201,detail(c,u,r)
def proof(c,u,r,p,d):
 doc.exact(d,{'name','mime','content_b64'})
 name=txt(d['name'],'файл',120);mime=d['mime'];b=d['content_b64']
 if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
 blob=base64.b64decode(b,validate=True)
 if not 0<len(blob)<=MAX_FILE:raise ValueError('Размер файла')
 doc.verify_file(name,mime,blob);sha=hashlib.sha256(blob).hexdigest();id=c.execute('INSERT INTO control9_member_evidence(request_id,purpose,actor,stamp,name,mime,size,sha256,content) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],p,j(u),now(),name,mime,len(blob),sha,blob)).lastrowid
 return {'id':id,'name':name,'mime':mime,'size':len(blob),'sha256':sha}
def file(c,r,id):
 a=c.execute('SELECT * FROM control9_member_evidence WHERE request_id=? AND id=?',(r['id'],id)).fetchone()
 if not a:fail(404,'Файл недоступен')
 if len(a['content'])!=a['size'] or hashlib.sha256(a['content']).hexdigest()!=a['sha256']:fail(409,'Нарушена целостность файла')
 return a
def manifest(c,r,z):
 e=json.loads(z['evidence']);body={'text':z['body'],'evidence':e,'actor':json.loads(z['actor']),'stamp':z['stamp'],'revision':z['revision'],'late':bool(z['late'])}
 if digest(body)!=z['sha256']:fail(409,'Нарушена целостность ответа')
 for a in e:
  f=file(c,r,a['id'])
  if f['purpose']!='response' or f['actor']!=z['actor'] or any(a[k]!=f[k] for k in ('name','mime','size','sha256')):fail(409,'Нарушена целостность описи')
 return body
def responses(c,r,validate=False):
 q='''SELECT r.*,v.outcome,v.comment,v.actor reviewer FROM control9_member_responses r LEFT JOIN control9_member_reviews v ON v.response_id=r.id WHERE r.request_id=? ORDER BY r.revision'''
 out=[]
 for z in c.execute(q,(r['id'],)):
  if validate:manifest(c,r,z)
  out.append({'id':z['id'],'revision':z['revision'],'text':z['body'],'evidence':json.loads(z['evidence']),'stamp':z['stamp'],'late':bool(z['late']),'outcome':z['outcome'],'comment':z['comment']})
 return out
def caps(c,u,r):
 fn=staff_fn(c,u,r['inspection_id']);active=current(c,r['organization'])==r['episode'];own=member(c,u,r,True) if u['role']=='member' else False
 return {'approve':active and fn=='chair' and r['state']=='draft' and json.loads(r['creator'])['login']!=u['login'],'deliver':active and fn=='secretary' and r['state']=='approved','submit':own and r['state'] in {'delivered','returned'},'verify':active and fn in {'chair','committee','kau_lead'} and r['state']=='submitted' and json.loads(r['creator'])['login']!=u['login'],'return':active and fn in {'chair','committee','kau_lead'} and r['state']=='submitted' and json.loads(r['creator'])['login']!=u['login']}
def detail(c,u,r):
 sealed(r)
 out={k:r[k] for k in ('id','inspection_id','organization','kind','subject','body','state','due','delivered_at')};out['version']=r['public_version'] if u['role']=='member' else r['version'];out['policy']=json.loads(r['policy']);out['local_only']=True
 out['overdue']=bool(r['due'] and today().isoformat()>r['due'] and r['state'] in {'delivered','returned'});out['responses']=responses(c,r);out['capabilities']=caps(c,u,r)
 if u['role']!='member':
  out.update(episode=r['episode'],recipient=r['recipient'],creator=json.loads(r['creator']),approved_by=json.loads(r['approved_by']) if r['approved_by'] else None,delivery_evidence=r['delivery_evidence'],sha256=r['sha256'],history=[dict(z) for z in c.execute('SELECT version,action,actor,stamp,reason,details FROM control9_member_events WHERE request_id=? ORDER BY version',(r['id'],))])
 return out
def action(c,u,r,d):
 common={'action','version','reason'};a=d.get('action');extras={'approve':set(),'deliver':{'evidence'},'submit':{'text','evidence'},'verify':{'comment'},'return':{'comment'}}
 if a not in extras:raise ValueError('Действие')
 doc.exact(d,common|extras[a]);reason=txt(d['reason']);sealed(r)
 expected=r['public_version'] if u['role']=='member' else r['version']
 if type(d['version']) is not int or d['version']!=expected:fail(409,'Версия изменилась')
 if not caps(c,u,r)[a]:fail(403,'Действие недоступно')
 changes={};details={};public=0
 if a=='approve':
  # Verify the exact request snapshot and current inspection procedure.
  x=schedule.inspection_context(c,u,r['inspection_id'])
  if not x or x['org_id']!=r['organization'] or x['procedure']!=json.loads(r['policy'])['procedure']:fail(409,'Контекст проверки изменился')
  changes={'state':'approved','approved_by':j(u)}
 elif a=='deliver':
  if not member(c,{'login':r['recipient'],'role':'member'},r,True):fail(404,'Адресат недоступен')
  f=proof(c,u,r,'delivery',d['evidence']);changes={'state':'delivered','delivered_at':now(),'due':workdays(today(),r['days']),'delivery_evidence':f['id']};details={'evidence':f,'local_only':True};public=1
 elif a=='submit':
  files=d['evidence']
  if not isinstance(files,list) or not 1<=len(files)<=MAX_FILES:fail(409,'Нужен комплект доказательств')
  if not r['delivery_evidence']:fail(409,'Нет подтверждения доставки')
  file(c,r,r['delivery_evidence'])
  body=txt(d['text'],'ответ',6000);ev=[proof(c,u,r,'response',p) for p in files]
  if len({x['sha256'] for x in ev})!=len(ev):fail(409,'Повтор файла')
  rev=c.execute('SELECT coalesce(max(revision),0)+1 FROM control9_member_responses WHERE request_id=?',(r['id'],)).fetchone()[0];stamp=now();late=today().isoformat()>r['due']
  snap={'text':body,'evidence':ev,'actor':u,'stamp':stamp,'revision':rev,'late':late}
  id=c.execute('INSERT INTO control9_member_responses(request_id,revision,actor,stamp,body,evidence,sha256,late) VALUES(?,?,?,?,?,?,?,?)',(r['id'],rev,j(u),stamp,body,j(ev),digest(snap),int(late))).lastrowid;changes={'state':'submitted'};details={'response_id':id,'sha256':digest(snap),'late':late};public=1
 else:
  z=c.execute('SELECT * FROM control9_member_responses WHERE request_id=? ORDER BY revision DESC LIMIT 1',(r['id'],)).fetchone()
  if not z or json.loads(z['actor'])['login']==u['login']:fail(403,'Нужно независимое рассмотрение')
  manifest(c,r,z);file(c,r,r['delivery_evidence'])
  comment=txt(d['comment'],'заключение',3000);c.execute('INSERT INTO control9_member_reviews(request_id,response_id,actor,stamp,outcome,comment) VALUES(?,?,?,?,?,?)',(r['id'],z['id'],j(u),now(),a,comment));changes={'state':'verified' if a=='verify' else 'returned'};details={'response_id':z['id'],'outcome':a};public=1
 changes.update(version=r['version']+1,public_version=r['public_version']+public,updated=now())
 c.execute('UPDATE control9_member_requests SET '+','.join(k+'=?' for k in changes)+' WHERE id=?',(*changes.values(),r['id']))
 out=raw(c,r['id']);record(c,u,out,a,reason,details);return 200,detail(c,u,out)
def listing(c,u,q):
 doc.exact(q,set(),{'inspection_id','state','limit','offset'})
 def val(k,d=''):
  v=q.get(k,[d]);return v[0] if isinstance(v,list) and len(v)==1 else v
 limit=int(val('limit',100));offset=int(val('offset',0));state=val('state');iid=val('inspection_id')
 if not 1<=limit<=100 or not 0<=offset<=100000 or state not in {'','draft','approved','delivered','submitted','returned','verified'}:raise ValueError('Фильтр')
 where=[];args=[]
 if u['role']=='member':
  p=mem.permission_map(c,u['login']);pairs=[[org,current(c,org)] for org,(r,w) in p.items() if 'documents' in r]
  where.append("recipient=? AND public_version>0 AND EXISTS(SELECT 1 FROM json_each(?) s WHERE organization=json_extract(s.value,'$[0]') AND episode=json_extract(s.value,'$[1]'))");args.extend([u['login'],j(pairs)])
 else:
  ids=[i for i in schedule.readable_inspection_ids(c,u) if (schedule.can_inspection(c,u,i,'act_read') if u['role']=='president' else staff_fn(c,u,i))]
  where.append('inspection_id IN (SELECT value FROM json_each(?))');args.append(j(ids))
 if iid:where.append('inspection_id=?');args.append(doc.ident(int(iid)))
 if state:where.append('state=?');args.append(state)
 sql=' FROM control9_member_requests WHERE '+' AND '.join(where);total=c.execute('SELECT count(*)'+sql,args).fetchone()[0]
 rows=[dict(z) for z in c.execute('SELECT *'+sql+' ORDER BY id DESC LIMIT ? OFFSET ?',(*args,limit,offset))]
 # Summary only, avoid per-result proof/history reads.
 items=[{k:r[k] for k in ('id','inspection_id','organization','kind','subject','state','due')}|{'version':r['public_version'] if u['role']=='member' else r['version'],'local_only':True,'overdue':bool(r['due'] and today().isoformat()>r['due'] and r['state'] in {'delivered','returned'})} for r in rows]
 return 200,{'items':items,'total':total,'limit':limit,'offset':offset,'local_only':True,'can_create':u['role'] in {'cc','kau'} and any(x['function'] in {'inspector','kau_lead'} for x in schedule.mandates(c,u))}
def get(c,u,path,q):
 if not enabled():return 403,{'error':'Режим недоступен'}
 try:
  u=schedule.actor(c,u)
  if path==BASE:return listing(c,u,q)
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
  if not m or q:fail(404,'Не найдено')
  r=raw(c,int(m[1]))
  if not read(c,u,r):fail(404,'Запрос недоступен')
  if m[2]:
   if u['role']=='member' and not c.execute("SELECT 1 FROM control9_member_evidence WHERE request_id=? AND id=? AND purpose='response' AND json_extract(actor,'$.login')=?",(r['id'],int(m[2]),u['login'])).fetchone():fail(404,'Файл недоступен')
   f=file(c,r,int(m[2]))
   return 200,f['content'],f['mime'],f['name']
  return 200,detail(c,u,r)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT control9_member_change')
 try:
  u=schedule.actor(c,u)
  if path==BASE:out=create(c,u,d)
  else:
   m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/action',path)
   if not m:fail(404,'Не найдено')
   r=raw(c,int(m[1]))
   if not read(c,u,r):fail(404,'Запрос недоступен')
   out=action(c,u,r,d)
  c.execute('RELEASE control9_member_change');return out
 except Exception as e:
  c.execute('ROLLBACK TO control9_member_change');c.execute('RELEASE control9_member_change')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Конфликт данных'}
  if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,sqlite3.OperationalError,binascii.Error,UnicodeError)):return 400,{'error':'Некорректные данные'}
  raise
