"""Local Part13 source passports and immutable staging. No network or domain writes."""
import base64,binascii,contextlib,csv,datetime as dt,hashlib,io,json,os,re,stat
from pathlib import Path
from urllib.parse import urlsplit
import access,app
from layout import SOURCE_ROOT
from organization import Reject,fail,now,j
BASE='/api/exchange13'
MAX_FILE=256*1024;MAX_ROWS=500
LOCAL_ROOT=SOURCE_ROOT/'exchange13_local'
LEGAL_ROLES={'legal_counsel','legal_lead'}
CATALOG=json.loads((Path(__file__).parent/'exchange13_catalog.json').read_text(encoding='utf-8'))
SOURCES={p['key']:p for p in CATALOG}
STATES=('new_candidate','changed_candidate','unchanged','duplicate','conflict','stale','quarantined')
COUNTERS=('received',)+STATES
# Списки показывают метаданные; исходный BLOB читается только для проверки доказательства.
RUN_META='id,source_key,passport_version,organization_id,slot,observed_at,coverage,format,sha256,size,state,error_code,created_at,counts'
def hashbytes(b):return hashlib.sha256(b).hexdigest()
def hashobj(v):return hashbytes(j(v).encode())
def table(c,t):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(t,)).fetchone())
def exactly(d,required,optional=()):
 if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля')
def integer(v,minimum=1):
 if type(v) is not int or not minimum<=v<=2**63-1:raise ValueError('Номер')
 return v
def date(v):
 if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата')
 return dt.date.fromisoformat(v).isoformat()
def text(v,n=2000):
 if not isinstance(v,str) or not v.strip() or len(v)>n or any(ord(a)<32 for a in v):raise ValueError('Текст')
 v=v.strip()
 if v[0] in '=+-@':raise ValueError('Формула или неоднозначное значение')
 return v
def name(v):
 if not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(?:json|csv)',v,re.I) or '..' in v:raise ValueError('Имя локального файла')
 return v
def clean_url(v,source):
 v=text(v,1200);actual=urlsplit(v);expected=urlsplit(source['official_url'])
 if actual.scheme!='https' or actual.hostname!=expected.hostname or actual.username or actual.password or actual.port not in (None,443) or actual.fragment:raise ValueError('URL не соответствует паспорту')
 return v
def account(c,u):
 if not isinstance(u,dict) or not isinstance(u.get('login'),str) or not isinstance(u.get('role'),str):return False
 if not c.execute('SELECT 1 FROM accounts WHERE login=? AND active=1',(u['login'],)).fetchone():return False
 if table(c,'access_appointments'):
  if u['role']=='uit':return any(r['scope_kind']=='global' for r in access.appointment_rows(c,u['login'],u['role']))
  return access.has_role(c,u)
 return bool(c.execute('SELECT 1 FROM accounts WHERE login=? AND role=? AND active=1',(u['login'],u['role'])).fetchone())
def init_schema(c):
 for sql in (
 "CREATE TABLE IF NOT EXISTS p13_sources(source_key TEXT PRIMARY KEY,current_version INTEGER NOT NULL)",
 "CREATE TABLE IF NOT EXISTS p13_source_versions(source_key TEXT NOT NULL REFERENCES p13_sources(source_key),version INTEGER NOT NULL,payload TEXT NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(source_key,version))",
 "CREATE TABLE IF NOT EXISTS p13_grants(id INTEGER PRIMARY KEY,login TEXT NOT NULL,role TEXT NOT NULL,source_key TEXT NOT NULL REFERENCES p13_sources(source_key),organization_id INTEGER NOT NULL,mode TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,basis TEXT NOT NULL,revoked_at TEXT,UNIQUE(login,role,source_key,organization_id,mode,start))",
 "CREATE INDEX IF NOT EXISTS p13_grant_login ON p13_grants(login,role,source_key,organization_id,mode)",
 "CREATE TABLE IF NOT EXISTS p13_runs(id INTEGER PRIMARY KEY,source_key TEXT NOT NULL,passport_version INTEGER NOT NULL,passport_hash TEXT NOT NULL,organization_id INTEGER NOT NULL,slot TEXT NOT NULL,observed_at TEXT,coverage TEXT,format TEXT NOT NULL,filename TEXT NOT NULL,sha256 TEXT NOT NULL,size INTEGER NOT NULL,content BLOB NOT NULL,state TEXT NOT NULL,counts TEXT NOT NULL,reason TEXT NOT NULL,error_code TEXT,actor TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(source_key,passport_version,organization_id,slot,sha256))",
 "CREATE INDEX IF NOT EXISTS p13_runs_scope ON p13_runs(source_key,organization_id,slot,id)",
 "CREATE INDEX IF NOT EXISTS p13_runs_success ON p13_runs(source_key,organization_id,state,observed_at DESC,id DESC)",
 "CREATE TABLE IF NOT EXISTS p13_observations(id INTEGER PRIMARY KEY,run_id INTEGER NOT NULL REFERENCES p13_runs(id),source_key TEXT NOT NULL,organization_id INTEGER NOT NULL,external_id TEXT,entity_type TEXT,observed_at TEXT,line INTEGER NOT NULL,payload TEXT,sha256 TEXT,state TEXT NOT NULL,reason_code TEXT,previous_id INTEGER REFERENCES p13_observations(id),version INTEGER NOT NULL DEFAULT 1,UNIQUE(run_id,line))",
 "CREATE INDEX IF NOT EXISTS p13_observation_key ON p13_observations(source_key,organization_id,external_id,observed_at,id)",
 "CREATE INDEX IF NOT EXISTS p13_observation_run ON p13_observations(run_id,id)",
 ):
  c.execute(sql)
 for p in CATALOG:
  payload=p|{'schema_version':1,'access_method':'local_file','cadence':'daily_msk','local_only':True,'freshness_days':2,'checked_on':'2026-12-24','limits':'Только учебные данные; разрешение на реальный обмен не подтверждено'}
  c.execute('INSERT OR IGNORE INTO p13_sources VALUES(?,1)',(p['key'],))
  prior=c.execute('SELECT v.version,v.sha256 FROM p13_sources s JOIN p13_source_versions v ON v.source_key=s.source_key AND v.version=s.current_version WHERE s.source_key=?',(p['key'],)).fetchone()
  digest=hashobj(payload)
  if prior is None:c.execute('INSERT INTO p13_source_versions VALUES(?,1,?,?,?)',(p['key'],j(payload),digest,now()))
  elif prior['sha256']!=digest:
   version=prior['version']+1
   c.execute('INSERT INTO p13_source_versions VALUES(?,?,?,?,?)',(p['key'],version,j(payload),digest,now()));c.execute('UPDATE p13_sources SET current_version=? WHERE source_key=?',(version,p['key']))
 for t in ('p13_source_versions','p13_runs','p13_observations'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'Immutable source evidence'); END")
def init():
 with app.connect() as c:init_schema(c)
def passport(c,key,version=None):
 r=c.execute('SELECT v.* FROM p13_sources s JOIN p13_source_versions v ON v.source_key=s.source_key AND v.version=COALESCE(?,s.current_version) WHERE s.source_key=?',(version,key)).fetchone()
 if not r:fail(404,'Источник недоступен')
 return passport_projection(r)
def passport_projection(r):
 p=json.loads(r['payload'])
 if hashobj(p)!=r['sha256']:fail(409,'Нарушена целостность паспорта')
 return p|{'version':r['version'],'sha256':r['sha256']}
def passports_many(c,keys):
 """Текущая проверенная версия каждого паспорта, один запрос на страницу."""
 if not keys:return {}
 return {r['source_key']:passport_projection(r) for r in c.execute(
  "SELECT v.* FROM p13_sources s JOIN p13_source_versions v ON v.source_key=s.source_key AND v.version=s.current_version WHERE s.source_key IN (SELECT value FROM json_each(?))",(j(sorted(set(keys))),))}
def seed(c,login,role,source_key,organization_id,mode='review',start=None,end=None,basis='Учебное назначение'):
 p=passport(c,source_key);integer(organization_id,0)
 if p['global']!=(organization_id==0) or mode not in {'stage','review','metadata'} or mode=='stage' and role!='uit' or mode=='review' and role not in p['owner_roles'] or mode=='metadata' and role not in {'uit','president'}:raise ValueError('Область источника')
 if not c.execute('SELECT 1 FROM accounts WHERE login=? AND active=1',(login,)).fetchone():raise ValueError('Учётная запись')
 start=start or now();end=end or (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=3650)).isoformat()
 if start>=end:raise ValueError('Срок назначения')
 return c.execute('INSERT INTO p13_grants(login,role,source_key,organization_id,mode,start,end,basis) VALUES(?,?,?,?,?,?,?,?)',(login,role,source_key,organization_id,mode,start,end,text(basis))).lastrowid
def native_scope(c,u,p,org):
 role=u['role']
 if role in LEGAL_ROLES:
  # Source observations are organization-wide, not a particular legal10 case.
  # A case-only appointment must not be expanded to all observations of its org.
  # Global source 0 contains PUBLIC editorial news only under exact explicit
  # source grants, never legal case data.
  if not table(c,'access_appointments'):return org==0
  import legal10
  scopes=legal10.scopes(c,u)
  if org==0:return p['entity_type']=='news' and bool(scopes)
  return any(a['scope_kind']=='organization' and a['scope_id']==org for a in scopes)
 if org==0 or role in {'uit','president'} or not table(c,'access_appointments'):return True
 return any(r['scope_kind']=='organization' and r['scope_id']==org for r in access.appointment_rows(c,u['login'],role))
def grants(c,u):
 if not account(c,u):return []
 rows=c.execute('SELECT * FROM p13_grants WHERE login=? AND role=? AND revoked_at IS NULL AND start<=? AND end>?',(u['login'],u['role'],now(),now())).fetchall()
 if u['role'] in LEGAL_ROLES:
  if not table(c,'access_appointments'):return [r for r in rows if r['organization_id']==0]
  import legal10
  scopes=legal10.scopes(c,u);orgs={r['scope_id'] for r in scopes if r['scope_kind']=='organization'}
  news_keys={p['key'] for p in CATALOG if p['entity_type']=='news' and p['enabled']}
  return [r for r in rows if r['organization_id'] in orgs or r['organization_id']==0 and scopes and r['source_key'] in news_keys]
 if u['role'] in {'uit','president'} or not table(c,'access_appointments'):return rows
 orgs={a['scope_id'] for a in access.appointment_rows(c,u['login'],u['role']) if a['scope_kind']=='organization'}
 return [r for r in rows if r['organization_id']==0 or r['organization_id'] in orgs]
def allowed(c,u,key,org,mode=None):
 return any(r['source_key']==key and r['organization_id']==org and (mode is None or r['mode']==mode) for r in grants(c,u))
def require(c,u,key,org,mode=None):
 if not allowed(c,u,key,org,mode):fail(404,'Источник или область недоступны')
def seed_training(c,credentials):
 init_schema(c)
 orgs=[r[0] for r in c.execute('SELECT id FROM entries WHERE registry=1')] if table(c,'entries') else []
 ids=set()
 for a in credentials:
  if a['role'] not in {'uit','president','kau','apu','cc','first_deputy'}|LEGAL_ROLES:continue
  for p in CATALOG:
   role=a['role'];mode='stage' if role=='uit' else 'metadata' if role=='president' else 'review'
   if not p['enabled']:
    if role not in {'uit','president'}:continue
    mode='metadata'
   if mode=='review' and role not in p['owner_roles']:continue
   scopes=[0] if p['global'] else orgs
   for org in scopes:
    if mode=='review' and not native_scope(c,a,p,org):continue
    k=(a['login'],role,p['key'],org,mode)
    if k not in ids:seed(c,*k);ids.add(k)
 return credentials
def no_duplicates(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise ValueError('Повторяющийся ключ JSON')
  d[k]=v
 return d
def load(raw,fmt,source,slot):
 s=raw.decode('utf-8-sig')
 if fmt=='json':
  def bad_constant(v):raise ValueError('Неконечное число')
  d=json.loads(s,object_pairs_hook=no_duplicates,parse_constant=bad_constant)
  exactly(d,{'schema_version','source_id','observed_at','coverage','rows'})
  if d['schema_version']!=source['schema_version'] or type(d['schema_version']) is not int or d['source_id']!=source['key'] or d['coverage'] not in {'partial','full'}:raise ValueError('Паспорт пакета')
  observed=date(d['observed_at']);coverage=d['coverage'];rows=d['rows']
 else:
  reader=csv.DictReader(io.StringIO(s,newline=''),strict=True)
  header=reader.fieldnames or []
  required={'external_id','entity_type','owner_scope'}
  if len(header)!=len(set(header)) or not required<=set(header) or set(header)-required-set(source['fields']):raise ValueError('Заголовок CSV')
  rows=[]
  for r in reader:
   if None in r or any(v is None for v in r.values()):raise ValueError('Количество полей CSV')
   owner=r.pop('owner_scope');ext=r.pop('external_id');entity=r.pop('entity_type')
   rows.append({'external_id':ext,'entity_type':entity,'owner_scope':int(owner) if re.fullmatch(r'\d{1,15}',owner) else None,'observed_fields':{k:v for k,v in r.items() if v!=''}})
   if len(rows)>MAX_ROWS:raise ValueError('Слишком много строк')
  observed=slot;coverage='partial'
 if not isinstance(rows,list) or len(rows)>MAX_ROWS or observed>slot:raise ValueError('Неверная дата или размер пакета')
 return observed,coverage,rows
def normalize(r,p,org):
 exactly(r,{'external_id','entity_type','owner_scope','observed_fields'})
 if integer(r['owner_scope'],0)!=org or r['entity_type']!=p['entity_type']:raise ValueError('Чужая область или тип')
 ext=text(r['external_id'],200);fields=r['observed_fields']
 if not isinstance(fields,dict) or not fields or set(fields)-set(p['fields']):raise ValueError('Поля источника')
 clean={k:text(v,4000 if k=='summary' else 500) for k,v in fields.items()}
 for k in ('organization_inn','customer_inn'):
  if k in clean and not re.fullmatch(r'\d{10}|\d{12}',clean[k]):raise ValueError('ИНН')
 if org and 'organization_inn' not in clean:raise ValueError('ИНН организации обязателен')
 if 'ogrn' in clean and not re.fullmatch(r'\d{13}|\d{15}',clean['ogrn']):raise ValueError('ОГРН')
 for k in ('date','start','end','publication_date'):
  if k in clean:date(clean[k])
 if p['entity_type']=='contract':
  import contracts
  canonical=contracts.normalize(4,{k:v for k,v in clean.items() if k not in {'organization_inn','title'}})
  clean={k:v for k,v in clean.items() if k in {'organization_inn','title'}}|canonical
  if 'organization_inn' not in clean:raise ValueError('ИНН')
  if 'start' in clean and 'end' in clean and clean['start']>clean['end']:raise ValueError('Период')
 if p['entity_type']=='news':
  if not {'title','summary','source_url','publication_date','category'}<=set(clean):raise ValueError('Комплект новости')
  clean['source_url']=clean_url(clean['source_url'],p)
  if clean['category'] not in {'news','normative','project','commentary'}:raise ValueError('Категория')
 return ext,clean
def raw_observation(c,id):
 r=c.execute('SELECT * FROM p13_observations WHERE id=?',(integer(id),)).fetchone()
 if not r:fail(404,'Наблюдение недоступно')
 return project_observation(r)
def project_observation(r):
 out=dict(r);out['payload']=json.loads(r['payload']) if r['payload'] else None
 if out['payload'] is not None and hashobj(out['payload'])!=out['sha256']:fail(409,'Нарушена целостность наблюдения')
 return out
def observation_proof(c,id):
 """Trusted adapter proof. Call only after native owner scope."""
 o=raw_observation(c,id)
 r=c.execute('SELECT * FROM p13_runs WHERE id=?',(o['run_id'],)).fetchone()
 if not r or hashbytes(bytes(r['content']))!=r['sha256'] or passport(c,r['source_key'],r['passport_version'])['sha256']!=r['passport_hash'] or r['source_key']!=o['source_key'] or r['organization_id']!=o['organization_id'] or r['observed_at']!=o['observed_at']:fail(409,'Нарушена целостность пакета')
 return {'observation':o,'run_id':r['id'],'passport_version':r['passport_version'],'passport_hash':r['passport_hash'],'package_sha256':r['sha256'],'coverage':r['coverage'],'observed_at':r['observed_at'],'local_only':True}
def observation(c,u,id):
 r=raw_observation(c,id);require(c,u,r['source_key'],r['organization_id'],'review');return r
def last_success(c,key,org):
 r=c.execute("SELECT id,observed_at,created_at FROM p13_runs WHERE source_key=? AND organization_id=? AND state='valid' ORDER BY observed_at DESC,id DESC LIMIT 1",(key,org)).fetchone()
 return dict(r) if r else None
def last_success_many(c,keys):
 """Последний валидный пакет для каждой точной пары источник/организация.
 Один запрос, ограниченный текущей страницей, без чтения содержимого пакетов.
 """
 if not keys:return {}
 rows=c.execute("""WITH scope AS (
 SELECT json_extract(value,'$[0]') source_key,json_extract(value,'$[1]') organization_id FROM json_each(?))
 SELECT r.source_key,r.organization_id,r.id,r.observed_at,r.created_at
 FROM scope s JOIN p13_runs r ON r.id=(
    SELECT p.id FROM p13_runs p WHERE p.source_key=s.source_key AND p.organization_id=s.organization_id
    AND p.state='valid' ORDER BY p.observed_at DESC,p.id DESC LIMIT 1)
 """,(j(sorted(set(keys))),))
 return {(r['source_key'],r['organization_id']):{k:r[k] for k in ('id','observed_at','created_at')} for r in rows}
def run_projection(c,r,last=None):
 d={k:r[k] for k in ('id','source_key','passport_version','organization_id','slot','observed_at','coverage','format','sha256','size','state','error_code','created_at')}
 d['counts']=json.loads(r['counts']);last=last_success(c,r['source_key'],r['organization_id']) if last is None else last.get((r['source_key'],r['organization_id']));d['last_success_id']=last['id'] if last else None;d['last_success']=last
 d['run_fingerprint']=hashobj({'id':d['id'],'key':d['source_key'],'slot':d['slot'],'package':d['sha256'],'passport_version':d['passport_version']})
 if d['error_code']=='source_unavailable':d['sha256']=None
 return d
def stage(c,u,source_key,d,*,_transport_error=None):
 exactly(d,{'passport_version','organization_id','slot','format','filename','content_b64','reason'})
 org=integer(d['organization_id'],0);require(c,u,source_key,org,'stage')
 p=passport(c,source_key);v=integer(d['passport_version']);slot=date(d['slot']);fmt=d['format'];fn=name(d['filename']);reason=text(d['reason'])
 if not p['enabled'] or v!=p['version'] or p['global']!=(org==0) or fmt not in {'json','csv'} or not fn.lower().endswith('.'+fmt):fail(409,'Паспорт, режим или формат недоступен')
 b=d['content_b64']
 if not isinstance(b,str) or len(b)>MAX_FILE*2:raise ValueError('Размер пакета')
 try:raw=base64.b64decode(b,validate=True)
 except (binascii.Error,ValueError):raise ValueError('Неверное кодирование')
 if len(raw)>MAX_FILE:raise ValueError('Размер пакета')
 sha=hashbytes(raw) if _transport_error is None else hashobj({'transport_error':_transport_error,'filename':fn});counts={k:0 for k in COUNTERS};rows=[];observed=None;coverage=None;error=None
 c.execute('SAVEPOINT exchange13_stage')
 try:
  previous=c.execute('SELECT * FROM p13_runs WHERE source_key=? AND passport_version=? AND organization_id=? AND slot=? AND sha256=?',(source_key,v,org,slot,sha)).fetchone()
  if previous:
   c.execute('RELEASE exchange13_stage');return run_projection(c,previous)|{'duplicate_run':True}
  try:
   if _transport_error:raise ValueError('Источник недоступен')
   observed,coverage,incoming=load(raw,fmt,p,slot);counts['received']=len(incoming)
   prepared=[]
   org_identity=None
   if org and table(c,'entries'):
    q=c.execute('SELECT data FROM entries WHERE registry=1 AND id=?',(org,)).fetchone()
    if q:
     native=json.loads(q['data']);archived=table(c,'org_meta') and c.execute('SELECT 1 FROM org_meta WHERE entry_id=? AND archived=1',(org,)).fetchone()
     try:
      import organization
      organization.identity(native)
      if not archived:org_identity=native
     except ValueError:pass
   for line,r in enumerate(incoming,1):
    try:
     ext,payload=normalize(r,p,org)
     if org:
      if not org_identity or org_identity.get('inn')!=payload.get('organization_inn'):raise ValueError('ИНН не соответствует организации')
      if 'ogrn' in payload and org_identity.get('ogrn')!=payload['ogrn']:raise ValueError('ОГРН не соответствует организации')
     prepared.append((line,ext,payload,hashobj(payload)))
    except (ValueError,TypeError,KeyError,Reject):prepared.append((line,None,None,None))
   groups={}
   for _,ext,payload,h in prepared:
    if ext:groups.setdefault(ext,set()).add(h)
   # Fetch the last observation per exact scoped key in bounded batches.
   previous_by={}
   keys=sorted(groups)
   for i in range(0,len(keys),400):
    chunk=keys[i:i+400];ph=','.join('?'*len(chunk))
    sql=f'''SELECT id,external_id,observed_at,sha256 FROM (
     SELECT id,external_id,observed_at,sha256,ROW_NUMBER() OVER(PARTITION BY external_id ORDER BY observed_at DESC,id DESC) AS n
     FROM p13_observations WHERE source_key=? AND organization_id=? AND external_id IN ({ph})
     AND state IN ('new_candidate','changed_candidate','unchanged')) WHERE n=1'''
    previous_by.update({r['external_id']:r for r in c.execute(sql,[source_key,org,*chunk])})
   seen=set()
   for line,ext,payload,h in prepared:
    prior=None
    if ext is None:state='quarantined';code='invalid_row'
    elif len(groups[ext])>1:state='conflict';code='same_id_different_values'
    elif (ext,h) in seen:state='duplicate';code='same_packet'
    else:
     prior=previous_by.get(ext)
     if prior and observed<prior['observed_at']:state='stale';code='older_observation'
     elif prior and observed==prior['observed_at'] and h!=prior['sha256']:state='conflict';code='same_date_different_values'
     elif prior and h==prior['sha256']:state='unchanged';code=None
     else:state='changed_candidate' if prior else 'new_candidate';code=None
    if ext:seen.add((ext,h))
    counts[state]+=1
    # Foreign and malformed rows never persist customer-provided content. Conflict
    # content may be reviewed only by exact subject owner.
    rows.append((line,ext,payload,h,state,code,prior['id'] if prior else None))
   state='partial' if counts['conflict'] or counts['quarantined'] or counts['stale'] else 'valid'
  except (ValueError,UnicodeError,csv.Error,RecursionError):state='failed';error=_transport_error or 'invalid_package';rows=[];counts={k:0 for k in COUNTERS}
  run=c.execute('INSERT INTO p13_runs(source_key,passport_version,passport_hash,organization_id,slot,observed_at,coverage,format,filename,sha256,size,content,state,counts,reason,error_code,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(source_key,v,p['sha256'],org,slot,observed,coverage,fmt,fn,sha,len(raw),raw,state,j(counts),reason,error,u['login'],now())).lastrowid
  for line,ext,payload,h,os_,code,prev in rows:
   c.execute('INSERT INTO p13_observations(run_id,source_key,organization_id,external_id,entity_type,observed_at,line,payload,sha256,state,reason_code,previous_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(run,source_key,org,ext,p['entity_type'] if ext else None,observed,line,j(payload) if payload else None,h,os_,code,prev))
  c.execute('RELEASE exchange13_stage')
  return run_projection(c,c.execute('SELECT * FROM p13_runs WHERE id=?',(run,)).fetchone())
 except BaseException:
  c.execute('ROLLBACK TO exchange13_stage');c.execute('RELEASE exchange13_stage');raise
def read_local(root,filename):
 fn=name(filename);root=Path(root)
 if root.is_symlink():raise ValueError('Символическая ссылка запрещена')
 if not root.is_dir():raise FileNotFoundError('Локальная папка недоступна')
 path=root/fn
 before=path.lstat()
 if path.is_symlink() or getattr(before,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0) or not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:raise ValueError('Внешняя ссылка или тип файла запрещены')
 fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0))
 with os.fdopen(fd,'rb') as f:
  s=os.fstat(f.fileno())
  if not stat.S_ISREG(s.st_mode) or s.st_size>MAX_FILE or s.st_nlink!=1 or (s.st_dev,s.st_ino)!=(before.st_dev,before.st_ino):raise ValueError('Неверный тип или размер файла')
  raw=f.read(MAX_FILE+1)
 if len(raw)>MAX_FILE:raise ValueError('Размер пакета')
 return raw
def stage_file(c,u,source_key,passport_version,organization_id,slot,filename,reason):
 require(c,u,source_key,integer(organization_id,0),'stage');fn=name(filename)
 error=None
 try:raw=read_local(LOCAL_ROOT,fn)
 except OSError:raw=b'';error='source_unavailable'
 return stage(c,u,source_key,{'passport_version':passport_version,'organization_id':organization_id,'slot':slot,'format':fn.rsplit('.',1)[1].lower(),'filename':fn,'content_b64':base64.b64encode(raw).decode(),'reason':reason},_transport_error=error)
def approved_catalog(c):
 return [{'source_key':p['key'],'label':p['label'],'official_url':p['official_url'],'checked_on':'2026-12-24','local_only':True} for p in CATALOG if p['official_url']]
def ours(path):return path==BASE or path.startswith(BASE+'/')
def qvalue(q,key,default=None):
 v=q.get(key,default);return v[0] if isinstance(v,list) and v else v
def get(c,u,path,q):
 try:
  parts=path.removeprefix(BASE).strip('/').split('/')
  gs=grants(c,u)
  if not gs:fail(403,'Нет назначения')
  if parts==['sources']:
   items=[];by={}
   for x in gs:by.setdefault((x['source_key'],x['organization_id']),set()).add(x['mode'])
   keys=sorted(k for k in by if not qvalue(q,'source_key') or k[0]==qvalue(q,'source_key'));total=len(keys);offset=integer(int(qvalue(q,'cursor',0)),0);limit=min(integer(int(qvalue(q,'limit',100))),100)
   page=keys[offset:offset+limit]
   passports=passports_many(c,[key for key,org in page]);success=last_success_many(c,page)
   for key,org in page:
    p=passports.get(key)
    if not p:fail(409,'Текущий паспорт недоступен')
    items.append(p|{'organization_id':org,'last_success':success.get((key,org)),'capabilities':{'stage':'stage' in by[(key,org)],'review':'review' in by[(key,org)]}})
   return 200,{'items':items,'total':total,'next_cursor':offset+limit if offset+limit<total else None}
  if len(parts)==2 and parts[0]=='sources':
   key=parts[1];scope=[x['organization_id'] for x in gs if x['source_key']==key]
   if not scope:fail(404,'Источник недоступен')
   return 200,passport(c,key)|{'scopes':sorted(set(scope))}
  if parts==['runs']:
   keys=sorted({(g['source_key'],g['organization_id']) for g in gs})
   # A single bounded JSON parameter avoids SQLite variable and expression limits.
   where="EXISTS(SELECT 1 FROM json_each(?) j WHERE json_extract(j.value,'$[0]')=source_key AND json_extract(j.value,'$[1]')=organization_id)"
   params=[j(keys)]
   for field in ('source_key','state','organization_id'):
    val=qvalue(q,field)
    if val is not None and val!='':
     where+=f' AND {field}=?';params.append(integer(int(val),0) if field=='organization_id' else val)
   total=c.execute('SELECT count(*) FROM p13_runs WHERE '+where,params).fetchone()[0]
   cursor=qvalue(q,'cursor');limit=min(integer(int(qvalue(q,'limit',100))),100)
   if cursor:where+=' AND id<?';params.append(integer(int(cursor)))
   rows=c.execute('SELECT '+RUN_META+' FROM p13_runs WHERE '+where+' ORDER BY id DESC LIMIT ?',params+[limit+1]).fetchall()
   next_cursor=rows[limit-1]['id'] if len(rows)>limit else None;rows=rows[:limit]
   cache=last_success_many(c,[(a['source_key'],a['organization_id']) for a in rows])
   return 200,{'items':[run_projection(c,r,cache) for r in rows],'total':total,'next_cursor':next_cursor}
  if len(parts)==2 and parts[0]=='runs':
   r=c.execute('SELECT '+RUN_META+' FROM p13_runs WHERE id=?',(integer(int(parts[1])),)).fetchone()
   if not r:fail(404,'Запуск недоступен')
   require(c,u,r['source_key'],r['organization_id'])
   out=run_projection(c,r)
   if allowed(c,u,r['source_key'],r['organization_id'],'review'):out['observations']=[project_observation(x) for x in c.execute('SELECT * FROM p13_observations WHERE run_id=? ORDER BY line',(r['id'],))]
   return 200,out
  if len(parts)==2 and parts[0]=='observations':return 200,observation(c,u,int(parts[1]))
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.args[0],{'error':e.args[1]}
 except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 try:
  parts=path.removeprefix(BASE).strip('/').split('/')
  if len(parts)==3 and parts[0]=='sources' and parts[2]=='stage':
   if date(d.get('slot'))>dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date().isoformat():fail(409,'Будущая дата только в изолированном симуляторе')
   return 200,stage(c,u,parts[1],d)
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.args[0],{'error':e.args[1]}
 except (ValueError,TypeError):return 400,{'error':'Некорректный пакет'}
