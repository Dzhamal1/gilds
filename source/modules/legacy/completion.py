"""Draft planning and analytics; no automatic official decisions."""
from layout import web_file
import app,portal,automation,ai_center,datetime,json,decimal,os,urllib.request,urllib.parse,threading,time
D=decimal.Decimal
MANAGERS={'president','director','first_deputy','deputy_council','uit'}
def init():
 automation.init()
 with app.connect() as c:c.executescript('''CREATE TABLE IF NOT EXISTS verified_fund_input(org INTEGER PRIMARY KEY REFERENCES entries(id), payload TEXT NOT NULL, actor TEXT NOT NULL, stamp TEXT DEFAULT CURRENT_TIMESTAMP);''')
def require(u,roles):
 if u['role'] not in roles or portal.ROLES[u['role']]['restricted']:raise PermissionError()
def planning(c,u,start,capacity):
 require(u,MANAGERS|{'cc'}); start=datetime.date.fromisoformat(start); capacity=int(capacity)
 if not 1<=capacity<=100:raise ValueError()
 rows=[]
 for r in c.execute('SELECT * FROM entries WHERE registry=1 ORDER BY id'):
  if c.execute("SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,'$.organization')=?",(r['id'],)).fetchone():continue
  signals=c.execute('''SELECT DISTINCT q.rule,q.priority FROM auto_queue q JOIN entries e ON e.id=q.entry WHERE q.active=1 AND json_extract(e.data,'$.organization')=?''',(r['id'],)).fetchall()
  score=min(100,sum(max(x['priority'] for x in signals if x['rule']==k)//4 for k in {x['rule'] for x in signals}))
  rows.append({'organization':r['id'],'name':r['title'],'score':score,'signals':[dict(x) for x in signals]})
 rows.sort(key=lambda x:(-x['score'],x['organization']))
 day=start; used=0
 for r in rows:
  while day.weekday()>=5 or used>=capacity:day+=datetime.timedelta(days=1);used=0
  r['proposed_date']=day.isoformat();used+=1
 return {'status':'Проект; сверить обязательную периодичность, праздники и действующий график','rows':rows}
def money(x):
 n=D(str(x));
 if not n.is_finite() or n<0:raise ValueError()
 return n
def fund(d):
 # Thresholds supplied and approved by accountant/legal, not hardcoded law.
 out={}
 for k in ('vv','odo'):
  v=d[k]; exposure=money(v['exposure']); paid=money(v['paid']); levels=[(money(x['limit']) if x['limit'] is not None else None,money(x['contribution'])) for x in v['levels']]
  if not levels or any(x[0] is None for x in levels[:-1]) or any(a[0]>=b[0] for a,b in zip(levels,levels[1:]) if b[0] is not None) or any(a[1]>b[1] for a,b in zip(levels,levels[1:])):raise ValueError()
  hit=next(((i+1,con) for i,(lim,con) in enumerate(levels) if lim is None or exposure<=lim),None)
  out[k]={'level':hit[0] if hit else None,'additional':str(max(D(0),hit[1]-paid)) if hit else None}
 return out
def fund_save(c,u,d):
 require(u,{'accountant'}); org=int(d['org']); r=c.execute('SELECT registry FROM entries WHERE id=?',(org,)).fetchone()
 if not r or r[0]!=1 or not str(d['source']).strip() or not str(d['rules_source']).strip():raise ValueError()
 result=fund(d); c.execute('INSERT INTO verified_fund_input(org,payload,actor) VALUES(?,?,?) ON CONFLICT(org) DO UPDATE SET payload=excluded.payload,actor=excluded.actor,stamp=CURRENT_TIMESTAMP',(org,json.dumps(d,ensure_ascii=False),u['login']));return result
def metrics(c,u):
 require(u,MANAGERS); out=[]
 for a in c.execute('SELECT login,role FROM accounts WHERE active=1'):
  if portal.ROLES[a['role']]['restricted'] and a['role']!='agent':continue
  rows=c.execute('SELECT status,deadline FROM workflow WHERE assignee=?',(a['login'],)).fetchall(); today=datetime.date.today().isoformat()
  out.append({'login':a['login'],'role':a['role'],'assigned':len(rows),'closed':sum(r['status'] in ('closed','archived') for r in rows),'overdue_open':sum(bool(r['deadline'] and r['deadline']<today and r['status'] not in ('closed','archived','draft')) for r in rows)})
 return {'rows':out,'warning':'Не оценка качества и не основание для начисления вознаграждения; агентские показатели требуют отдельной сверки'}
def draft(c,u,d):
 require(u,set(portal.ROLES)); i=int(d['entry']); r=c.execute('SELECT * FROM entries WHERE id=?',(i,)).fetchone()
 if not r or not portal.allowed(c,u,r['registry'],i):raise PermissionError()
 kind=d['kind']; allowed={'act':{13},'protocol':{21,33,36},'report':set(app.S),'notice':{4,11,12,20,22,23}}
 if kind not in allowed or r['registry'] not in allowed[kind]:raise ValueError()
 return {'text':f'ПРОЕКТ — {kind}\nКарточка №{i}: {r["title"]}\nИсточник: {r["source"]}\nСтатус: {r["status"]}\nСрок: {r["deadline"] or "не указан"}\nФакты и доказательства: подлежат проверке.\nПредложения: заполнить ответственному.\nПодпись и утверждение: отсутствуют.'}
def assistant(c,u,d):
 require(u,set(portal.ROLES)); p=ai_center.P[d['agent']]
 if p['owner']!=u['role']:raise PermissionError()
 if c.execute('SELECT 1 FROM ai_disabled WHERE agent=?',(p['id'],)).fetchone():raise PermissionError()
 signals=automation.queue(c,u); return {'agent':p['id'],'mode':'rules','function':p['function'],'signals':signals[:50],'warning':'Проект рекомендаций; модель не подключена'}
class Handler(automation.Handler):
 def end_headers(self):
  self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-store');super().end_headers()
 def do_GET(self):
  if self.path=='/completion':return self.send(200,web_file('completion.html').read_bytes(),'text/html; charset=utf-8')
  return super().do_GET()
 def do_POST(self):
  if not self.path.startswith('/api/completion/'):return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:raise PermissionError()
    d=self.body(); action=self.path.rsplit('/',1)[1]
    if action=='plan':result=planning(c,u,d['start'],d['capacity'])
    elif action=='metrics':result=metrics(c,u)
    elif action=='draft':result=draft(c,u,d)
    elif action=='assistant':result=assistant(c,u,d)
    elif action=='fund':c.execute('BEGIN IMMEDIATE');result=fund_save(c,u,d)
    else:raise ValueError()
    c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',(u['login'],self.path))
   return self.send(200,result)
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except Exception:return self.send(400,{'error':'Некорректные данные'})
