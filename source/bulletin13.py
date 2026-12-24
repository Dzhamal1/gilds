"""Part13 internal editorial drafts. No external fetch, send, public publication."""
import base64,contextlib,datetime as dt,json,re
import app,exchange13 as x
from organization import Reject,fail,now,j
BASE='/api/bulletin13'
ROLE_MODES={'contributor':{'kau','legal_counsel'},'subject':{'kau','legal_lead'},'editor':{'first_deputy'},'metadata':{'uit'},'oversight':{'president'}}
STATES={'draft','subject_reviewed','approved_internal','returned','withdrawn'}
def init_schema(c):
 for sql in (
 "CREATE TABLE IF NOT EXISTS b13_people(login TEXT PRIMARY KEY,person_key TEXT NOT NULL)",
 "CREATE TABLE IF NOT EXISTS b13_grants(id INTEGER PRIMARY KEY,login TEXT NOT NULL,role TEXT NOT NULL,source_key TEXT NOT NULL,mode TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,revoked_at TEXT,UNIQUE(login,role,source_key,mode,start))",
 "CREATE INDEX IF NOT EXISTS b13_grants_login ON b13_grants(login,role,source_key,mode)",
 "CREATE TABLE IF NOT EXISTS b13_articles(id INTEGER PRIMARY KEY,source_key TEXT NOT NULL,external_id TEXT NOT NULL,source_url TEXT NOT NULL,observation_id INTEGER NOT NULL UNIQUE REFERENCES p13_observations(id),observation_version INTEGER NOT NULL,observation_hash TEXT NOT NULL,package_hash TEXT NOT NULL,passport_hash TEXT NOT NULL,observed_at TEXT NOT NULL,article_revision INTEGER NOT NULL,supersedes_id INTEGER REFERENCES b13_articles(id),snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(source_key,external_id,article_revision))",
 "CREATE INDEX IF NOT EXISTS b13_articles_source ON b13_articles(source_key,external_id,article_revision DESC)",
 "CREATE INDEX IF NOT EXISTS b13_articles_url ON b13_articles(source_url)",
 "CREATE TABLE IF NOT EXISTS b13_article_events(id INTEGER PRIMARY KEY,article_id INTEGER NOT NULL REFERENCES b13_articles(id),version INTEGER NOT NULL,state TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(article_id,version))",
 "CREATE TABLE IF NOT EXISTS b13_issues(id INTEGER PRIMARY KEY,issue_date TEXT NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(issue_date,sha256))",
 "CREATE TABLE IF NOT EXISTS b13_issue_events(id INTEGER PRIMARY KEY,issue_id INTEGER NOT NULL REFERENCES b13_issues(id),version INTEGER NOT NULL,state TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(issue_id,version))",
 ):
  c.execute(sql)
 for t in ('b13_articles','b13_article_events','b13_issues','b13_issue_events'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'Immutable editorial evidence'); END")
def init():
 with app.connect() as c:init_schema(c)
def seed(c,login,role,source_key,mode,person_key=None,start=None,end=None,basis='Учебное редакторское назначение'):
 if role not in ROLE_MODES.get(mode,set()):raise ValueError('Редакторская роль')
 p=x.passport(c,source_key)
 if not p['enabled'] or p['entity_type']!='news':raise ValueError('Источник не предназначен для вестника')
 if not c.execute('SELECT 1 FROM accounts WHERE login=? AND active=1',(login,)).fetchone():raise ValueError('Учётная запись')
 person_key=x.text(person_key or login,120)
 prior=c.execute('SELECT person_key FROM b13_people WHERE login=?',(login,)).fetchone()
 if prior and prior[0]!=person_key:fail(409,'Физическое лицо уже связано')
 c.execute('INSERT OR IGNORE INTO b13_people VALUES(?,?)',(login,person_key))
 start=start or now();end=end or (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=3650)).isoformat()
 if start>=end:raise ValueError('Срок назначения')
 return c.execute('INSERT INTO b13_grants(login,role,source_key,mode,start,end,basis) VALUES(?,?,?,?,?,?,?)',(login,role,source_key,mode,start,end,x.text(basis))).lastrowid
def person(c,u):
 if not x.account(c,u):fail(403,'Учётная запись недоступна')
 row=c.execute('SELECT person_key FROM b13_people WHERE login=?',(u['login'],)).fetchone()
 if not row:fail(403,'Нет учебного назначения физического лица')
 return row[0]
def grants(c,u):
 if not x.account(c,u):return {}
 xg={(g['source_key'],g['organization_id'],g['mode']) for g in x.grants(c,u)}
 out={}
 for r in c.execute('SELECT source_key,mode FROM b13_grants WHERE login=? AND role=? AND revoked_at IS NULL AND start<=? AND end>?',(u['login'],u['role'],now(),now())):
  mode=r['mode'];key=r['source_key']
  allowed=(key,0,'review') in xg if mode in {'contributor','subject','editor'} else any((key,0,m) in xg for m in ('stage','metadata'))
  if allowed:out.setdefault(key,set()).add(mode)
 return out
def require(c,u,key,mode=None):
 modes=grants(c,u).get(key,set())
 if not modes or mode is not None and mode not in modes:fail(404,'Материал или полномочия недоступны')
 return modes
def actor_current(c,actor,role,key,mode):
 return mode in grants(c,{'login':actor,'role':role}).get(key,set())
def seed_training(c,credentials):
 init_schema(c);by={}
 for a in credentials:
  role=a['role'];modes=[m for m,rs in ROLE_MODES.items() if role in rs]
  if not modes:continue
  # Reuse known physical person key in current governance fixture when present.
  key=a['login']
  if role in x.LEGAL_ROLES and x.table(c,'legal10_scopes'):
   import legal10
   if not legal10.scopes(c,a):continue
   key=legal10.person(c,a)
  elif x.table(c,'g12_people'):
   r=c.execute('SELECT person_key FROM g12_people WHERE login=?',(key,)).fetchone()
   if r:key=r[0]
  for source in x.CATALOG:
   if not source['enabled'] or source['entity_type']!='news':continue
   sk=source['key']
   for mode in modes:
    scope='review' if mode in {'contributor','subject','editor'} else 'stage' if mode=='metadata' else 'metadata'
    if not x.allowed(c,a,sk,0,scope):continue
    if not c.execute('SELECT 1 FROM b13_grants WHERE login=? AND role=? AND source_key=? AND mode=?',(a['login'],role,sk,mode)).fetchone():seed(c,a['login'],role,sk,mode,person_key=key)
    by.setdefault((sk,mode),a)
 # One clearly labelled synthetic reference example; no fabricated actual event.
 tech=by.get(('guild','metadata'));writer=by.get(('guild','contributor'))
 if tech and writer and not c.execute('SELECT 1 FROM b13_articles LIMIT 1').fetchone():
  day=dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isoformat()
  packet={'schema_version':1,'source_id':'guild','observed_at':day,'coverage':'partial','rows':[{'external_id':'SYNTHETIC-CATALOG-1','entity_type':'news','owner_scope':0,'observed_fields':{'title':'Учебная справка: официальный сайт Ассоциации','summary':'Ссылка на официальный ресурс для учебной сверки. Это не новость о реальных событиях.','source_url':'https://www.gilds.ru/','publication_date':day,'category':'commentary'}}]}
  run=x.stage(c,tech,'guild',{'passport_version':1,'organization_id':0,'slot':day,'format':'json','filename':'bulletin-demo.json','content_b64':base64.b64encode(j(packet).encode()).decode(),'reason':'Учебная ссылка каталога'})
  row=c.execute('SELECT id FROM p13_observations WHERE run_id=? AND state IN (\'new_candidate\',\'changed_candidate\',\'unchanged\')',(run['id'],)).fetchone()
  if row:
   o=x.raw_observation(c,row[0]);create_article(c,writer,{'observation_id':o['id'],'observation_version':o['version'],'source_sha256':o['sha256'],'reason':'Учебный материал каталога'})
 return credentials
@contextlib.contextmanager
def atomic(c):
 c.execute('SAVEPOINT bulletin13_write')
 try:yield
 except BaseException:c.execute('ROLLBACK TO bulletin13_write');c.execute('RELEASE bulletin13_write');raise
 else:c.execute('RELEASE bulletin13_write')
def event(c,u,t,id,version,state,action,reason):
 if t not in {'article','issue'}:raise ValueError('Тип')
 c.execute(f'INSERT INTO b13_{t}_events({t}_id,version,state,action,actor,actor_role,actor_person,reason,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(id,version,state,action,u['login'],u['role'],person(c,u),reason,now()))
def history(c,t,id):
 if t not in {'article','issue'}:raise ValueError('Тип')
 return [dict(r) for r in c.execute(f'SELECT * FROM b13_{t}_events WHERE {t}_id=? ORDER BY version',(id,))]
def current(c,t,id):
 rows=history(c,t,id)
 if not rows or [r['version'] for r in rows]!=list(range(1,len(rows)+1)):fail(409,'История материала повреждена')
 return rows[-1]
def row(c,t,id):
 if t not in {'articles','issues'}:raise ValueError('Тип')
 a=c.execute(f'SELECT * FROM b13_{t} WHERE id=?',(x.integer(id),)).fetchone()
 if not a:fail(404,'Запись недоступна')
 return dict(a)
def verify_article(c,a):
 s=json.loads(a['snapshot'])
 if x.hashobj(s)!=a['sha256']:fail(409,'Материал изменился')
 p=x.observation_proof(c,a['observation_id']);o=p['observation']
 if o['source_key']!=a['source_key'] or o['external_id']!=a['external_id'] or o['organization_id']!=0 or o['entity_type']!='news' or o['version']!=a['observation_version'] or o['sha256']!=a['observation_hash'] or p['package_sha256']!=a['package_hash'] or p['passport_hash']!=a['passport_hash'] or o['observed_at']!=a['observed_at'] or o['payload']!=s or s['source_url']!=a['source_url']:fail(409,'Источник материала изменился')
 x.clean_url(s['source_url'],x.passport(c,a['source_key'],p['passport_version']))
 return s
def fresh(c,a):
 newer=c.execute("""SELECT 1 FROM p13_observations WHERE source_key=? AND organization_id=0 AND external_id=? AND observed_at>=? AND id<>? AND
  (state='conflict' OR (observed_at>? AND state IN ('new_candidate','changed_candidate','unchanged') AND sha256<>?)) LIMIT 1""",(a['source_key'],a['external_id'],a['observed_at'],a['observation_id'],a['observed_at'],a['observation_hash'])).fetchone()
 revision=c.execute('SELECT 1 FROM b13_articles WHERE source_key=? AND external_id=? AND article_revision>? LIMIT 1',(a['source_key'],a['external_id'],a['article_revision'])).fetchone()
 return not newer and not revision
def subject_mode(s,role):
 return role=='legal_lead' if s['category'] in {'normative','project'} else role in {'kau','legal_lead'}
def article_caps(c,u,a,e,s,modes):
 me=person(c,u);state=e['state'];f=fresh(c,a)
 if 'metadata' in modes or 'oversight' in modes:return {}
 hs=history(c,'article',a['id']);used={h['actor_person'] for h in hs}
 return {'subject_accept':f and state=='draft' and 'subject' in modes and subject_mode(s,u['role']) and me!=a['actor_person'],
 'editor_approve':f and state=='subject_reviewed' and 'editor' in modes and me not in used,
 'return':(state=='draft' and 'subject' in modes and subject_mode(s,u['role']) and me!=a['actor_person']) or (state=='subject_reviewed' and 'editor' in modes and me not in used),
 'withdraw':state in {'draft','subject_reviewed','returned'} and 'contributor' in modes and a['actor']==u['login'] and me==a['actor_person']}
def article_detail(c,u,id):
 a=row(c,'articles',id);modes=require(c,u,a['source_key']);e=current(c,'article',id)
 base={k:a[k] for k in ('id','article_revision','supersedes_id','source_key','observed_at','created_at')};base.update(version=e['version'],state=e['state'],local_only=True,public=False)
 if modes=={'metadata'}:return base|{'capabilities':{}}
 s=verify_article(c,a)
 return base|s|{'observation_id':a['observation_id'],'observation_version':a['observation_version'],'source_sha256':a['observation_hash'],'package_sha256':a['package_hash'],'passport_hash':a['passport_hash'],'sha256':a['sha256'],'superseded':not fresh(c,a),'capabilities':article_caps(c,u,a,e,s,modes),'history':[{k:h[k] for k in ('version','state','action','actor','actor_role','reason','stamp')} for h in history(c,'article',id)]}
def create_article(c,u,d):
 x.exactly(d,{'observation_id','observation_version','source_sha256','reason'});reason=x.text(d['reason'])
 with atomic(c):
  id=x.integer(d['observation_id']);o=x.observation(c,u,id);require(c,u,o['source_key'],'contributor')
  p=x.observation_proof(c,id)
  if o['entity_type']!='news' or o['organization_id']!=0 or o['state'] not in {'new_candidate','changed_candidate','unchanged'} or x.integer(d['observation_version'])!=o['version'] or d['source_sha256']!=o['sha256']:fail(409,'Материал не подтверждён как учебное наблюдение')
  s=o['payload'];x.clean_url(s['source_url'],x.passport(c,o['source_key'],p['passport_version']))
  if s['publication_date']>o['observed_at']:fail(409,'Дата материала позже наблюдения')
  exact=c.execute('SELECT id FROM b13_articles WHERE observation_id=?',(id,)).fetchone()
  if exact:return article_detail(c,u,exact[0])
  old=c.execute('SELECT * FROM b13_articles WHERE source_key=? AND external_id=? ORDER BY article_revision DESC LIMIT 1',(o['source_key'],o['external_id'])).fetchone()
  if old and old['observation_hash']==o['sha256']:return article_detail(c,u,old['id'])
  if old and o['observed_at']<=old['observed_at']:fail(409,'Нужна новая версия источника')
  if c.execute('SELECT 1 FROM b13_articles WHERE source_url=? AND (source_key<>? OR external_id<>?) LIMIT 1',(s['source_url'],o['source_key'],o['external_id'])).fetchone():fail(409,'Ссылка уже привязана к другому материалу')
  revision=(old['article_revision']+1) if old else 1
  data=(o['source_key'],o['external_id'],s['source_url'],id,o['version'],o['sha256'],p['package_sha256'],p['passport_hash'],o['observed_at'],revision,old['id'] if old else None,j(s),x.hashobj(s),u['login'],u['role'],person(c,u),now())
  aid=c.execute('INSERT INTO b13_articles(source_key,external_id,source_url,observation_id,observation_version,observation_hash,package_hash,passport_hash,observed_at,article_revision,supersedes_id,snapshot,sha256,actor,actor_role,actor_person,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',data).lastrowid
  a=row(c,'articles',aid)
  if not fresh(c,a):fail(409,'Наблюдение устарело или конфликтует')
  event(c,u,'article',aid,1,'draft','create',reason)
  return article_detail(c,u,aid)
def article_action(c,u,id,d):
 x.exactly(d,{'version','action','reason'});reason=x.text(d['reason']);act=d['action']
 with atomic(c):
  a=row(c,'articles',id);modes=require(c,u,a['source_key']);e=current(c,'article',id);s=verify_article(c,a)
  if x.integer(d['version'])!=e['version']:fail(409,'Версия материала изменилась')
  if not article_caps(c,u,a,e,s,modes).get(act):fail(403,'Действие недоступно')
  if act in {'subject_accept','editor_approve'}:
   if not actor_current(c,a['actor'],a['actor_role'],a['source_key'],'contributor'):fail(409,'Назначение автора истекло')
   if act=='editor_approve':
    reviewer=e
    if not actor_current(c,reviewer['actor'],reviewer['actor_role'],a['source_key'],'subject'):fail(409,'Назначение проверяющего истекло')
  state={'subject_accept':'subject_reviewed','editor_approve':'approved_internal','return':'returned','withdraw':'withdrawn'}[act]
  event(c,u,'article',id,e['version']+1,state,act,reason)
  return article_detail(c,u,id)
def issue_snapshot(c,i):
 s=json.loads(i['snapshot'])
 if x.hashobj(s)!=i['sha256'] or s['issue_date']!=i['issue_date']:fail(409,'Выпуск изменился')
 return s
def issue_modes(c,u,s):
 g=grants(c,u);keys={r['source_key'] for r in s['articles']}
 if not keys or not keys<=g.keys():fail(404,'Выпуск недоступен')
 common=set.intersection(*(g[k] for k in keys))
 if not common:fail(404,'Выпуск недоступен')
 return common
def exact_article_ref(c,ref,live=True):
 x.exactly(ref,{'id','version','sha256','source_key'});a=row(c,'articles',x.integer(ref['id']))
 verify_article(c,a);e=current(c,'article',a['id'])
 if e['version']!=ref['version'] or e['state']!='approved_internal' or a['sha256']!=ref['sha256'] or a['source_key']!=ref['source_key'] or live and not fresh(c,a):fail(409,'Нужна актуальная утверждённая редакция')
 return a,e
def issue_caps(c,u,i,s,e,modes):
 if 'editor' not in modes or e['state']!='draft' or person(c,u)==i['actor_person']:return {}
 try:
  for ref in s['articles']:exact_article_ref(c,ref)
 except Reject:return {'approve':False,'return':True}
 return {'approve':True,'return':True}
def issue_detail(c,u,id):
 i=row(c,'issues',id);s=issue_snapshot(c,i);modes=issue_modes(c,u,s);e=current(c,'issue',id)
 b={k:i[k] for k in ('id','issue_date','created_at')};b.update(state=e['state'],version=e['version'],article_count=len(s['articles']),local_only=True,public=False)
 if modes=={'metadata'}:return b|{'capabilities':{}}
 # Old issue retains exact approved material revisions even after supersession.
 for r in s['articles']:exact_article_ref(c,r,False)
 return b|{'sha256':i['sha256'],'articles':[article_detail(c,u,r['id']) for r in s['articles']],'capabilities':issue_caps(c,u,i,s,e,modes),'history':[{k:h[k] for k in ('version','state','action','actor','actor_role','reason','stamp')} for h in history(c,'issue',id)]}
def create_issue(c,u,d):
 x.exactly(d,{'issue_date','article_ids','reason'});reason=x.text(d['reason']);day=x.date(d['issue_date']);refs=d['article_ids']
 if not isinstance(refs,list) or not 1<=len(refs)<=100:raise ValueError('Материалы выпуска')
 with atomic(c):
  seen=set();articles=[]
  for ref in refs:
   x.exactly(ref,{'id','version','sha256'});a=row(c,'articles',x.integer(ref['id']));require(c,u,a['source_key'],'contributor')
   if a['id'] in seen:raise ValueError('Повтор материала')
   seen.add(a['id']);r=ref|{'source_key':a['source_key']};exact_article_ref(c,r)
   if a['observed_at']>day:fail(409,'Материал позже даты выпуска')
   articles.append(r)
  articles.sort(key=lambda r:r['id']);s={'issue_date':day,'articles':articles};sha=x.hashobj(s)
  existing=c.execute('SELECT id FROM b13_issues WHERE issue_date=? AND sha256=?',(day,sha)).fetchone()
  if existing:return issue_detail(c,u,existing[0])
  id=c.execute('INSERT INTO b13_issues(issue_date,snapshot,sha256,actor,actor_role,actor_person,created_at) VALUES(?,?,?,?,?,?,?)',(day,j(s),sha,u['login'],u['role'],person(c,u),now())).lastrowid
  event(c,u,'issue',id,1,'draft','create',reason)
  return issue_detail(c,u,id)
def issue_action(c,u,id,d):
 x.exactly(d,{'version','action','reason'});reason=x.text(d['reason']);act=d['action']
 with atomic(c):
  i=row(c,'issues',id);s=issue_snapshot(c,i);modes=issue_modes(c,u,s);e=current(c,'issue',id)
  if x.integer(d['version'])!=e['version']:fail(409,'Версия выпуска изменилась')
  if not issue_caps(c,u,i,s,e,modes).get(act):fail(403,'Действие недоступно')
  if act=='approve':
   for ref in s['articles']:
    exact_article_ref(c,ref)
    if not actor_current(c,i['actor'],i['actor_role'],ref['source_key'],'contributor'):fail(409,'Назначение автора выпуска истекло')
  event(c,u,'issue',id,e['version']+1,'approved_internal' if act=='approve' else 'returned',act,reason)
  return issue_detail(c,u,id)
def future_reference(c,u,id,version,sha256):
 """Internal typed reference only; never a publication permission or route."""
 i=issue_detail(c,u,id)
 if 'sha256' not in i or i['state']!='approved_internal' or i['version']!=version or i['sha256']!=sha256:fail(409,'Нет утверждённой учебной редакции')
 if any(a.get('superseded') for a in i['articles']):fail(409,'В выпуске есть устаревшие редакции')
 return {'module':'bulletin13','id':id,'version':version,'sha256':sha256,'local_only':True,'public':False}
def list_articles(c,u,q):
 g=grants(c,u)
 if not g:fail(403,'Нет редакторского назначения')
 params=[j(list(g))];where="a.source_key IN (SELECT value FROM json_each(?))"
 state=x.qvalue(q,'state');key=x.qvalue(q,'source_key')
 if state:
  if state not in STATES:raise ValueError('Состояние')
  where+=' AND e.state=?';params.append(state)
 if key:where+=' AND a.source_key=?';params.append(key)
 base=' FROM b13_articles a JOIN b13_article_events e ON e.article_id=a.id AND e.version=(SELECT max(version) FROM b13_article_events WHERE article_id=a.id) WHERE '+where
 total=c.execute('SELECT count(*)'+base,params).fetchone()[0];cursor=x.qvalue(q,'cursor');limit=min(x.integer(int(x.qvalue(q,'limit',50))),100)
 if cursor:base+=' AND a.id<?';params.append(x.integer(int(cursor)))
 rows=c.execute('SELECT a.*,e.state,e.version'+base+' ORDER BY a.id DESC LIMIT ?',params+[limit+1]).fetchall()
 items=[]
 for a in rows[:limit]:
  out={k:a[k] for k in ('id','source_key','observed_at','created_at','article_revision','supersedes_id','state','version')};out.update(local_only=True,public=False)
  if g[a['source_key']]!={'metadata'}:
   snap=json.loads(a['snapshot'])
   if x.hashobj(snap)!=a['sha256']:fail(409,'Материал изменился')
   out.update(title=snap['title'],category=snap['category'],publication_date=snap['publication_date'],sha256=a['sha256'])
  items.append(out)
 sources=sorted(k for k,m in g.items() if 'contributor' in m)
 return {'items':items,'total':total,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'can_create':bool(sources),'contributor_sources':sources}
def list_issues(c,u,q):
 g=grants(c,u)
 if not g:fail(403,'Нет редакторского назначения')
 # SQL scope before count/page; one common authorized editorial mode is
 # required for every source in the issue, avoiding per-row authorization.
 clauses=[];params=[]
 for mode in ROLE_MODES:
  keys=[k for k,m in g.items() if mode in m]
  if keys:
   clauses.append("NOT EXISTS (SELECT 1 FROM json_each(i.snapshot,'$.articles') a WHERE json_extract(a.value,'$.source_key') NOT IN (SELECT value FROM json_each(?)))");params.append(j(keys))
 where='('+' OR '.join(clauses)+')'
 state=x.qvalue(q,'state')
 if state:
  if state not in {'draft','approved_internal','returned'}:raise ValueError('Состояние')
  where+=' AND e.state=?';params.append(state)
 base=' FROM b13_issues i JOIN b13_issue_events e ON e.issue_id=i.id AND e.version=(SELECT max(version) FROM b13_issue_events WHERE issue_id=i.id) WHERE '+where
 total=c.execute('SELECT count(*)'+base,params).fetchone()[0];cursor=x.qvalue(q,'cursor');limit=min(x.integer(int(x.qvalue(q,'limit',50))),100)
 if cursor:base+=' AND i.id<?';params.append(x.integer(int(cursor)))
 rows=c.execute('SELECT i.*,e.state,e.version'+base+' ORDER BY i.id DESC LIMIT ?',params+[limit+1]).fetchall()
 items=[]
 for i in rows[:limit]:
  s=issue_snapshot(c,i);keys={r['source_key'] for r in s['articles']};common=set.intersection(*(g[k] for k in keys))
  out={k:i[k] for k in ('id','issue_date','created_at','state','version')};out.update(local_only=True,public=False,article_count=len(s['articles']))
  if common!={'metadata'}:out['sha256']=i['sha256']
  items.append(out)
 return {'items':items,'total':total,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'can_create':any('contributor' in m for m in g.values())}
def ours(path):return path==BASE or path.startswith(BASE+'/')
def get(c,u,path,q):
 try:
  if path==BASE+'/articles':return 200,list_articles(c,u,q)
  if path==BASE+'/issues':return 200,list_issues(c,u,q)
  m=re.fullmatch(BASE+r'/(articles|issues)/(\d+)',path)
  if m:return 200,(article_detail if m[1]=='articles' else issue_detail)(c,u,int(m[2]))
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 try:
  if path==BASE+'/articles':return 201,create_article(c,u,d)
  if path==BASE+'/issues':return 201,create_issue(c,u,d)
  m=re.fullmatch(BASE+r'/(articles|issues)/(\d+)/action',path)
  if m:return 200,(article_action if m[1]=='articles' else issue_action)(c,u,int(m[2]),d)
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
