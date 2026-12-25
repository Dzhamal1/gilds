"""Part 2 synthetic organization profile. No external I/O or legacy grants."""
import base64, binascii, datetime, hashlib, json, os, re, sqlite3
import app, portal
from domain_text import register_casefold
from domain_evidence import payload_intact

BASE='/api/organizations'
QUALITY={'подтверждено','непроверено','отсутствует','противоречие'}
ORDINARY={'short_name','kpp','address','region','phone','email','director','director_position','director_date','source','external_id','activities','founders'}
IDENTITY={'inn','ogrn','registry_number','subject_type'}
REGISTRY_PROTECTED=IDENTITY|{'source','external_id','quality','acquired_at','verified_at','kpp'}
REGISTRY_BASIS={'registry_record':IDENTITY|{'kpp'},'source_verification':{'source','external_id','quality','acquired_at','verified_at'}}
PROTECTED={'level_vv','level_odo','member_status','member_since','member_decision','responsible','quality','acquired_at','verified_at','dues'}
FIELDS=ORDINARY|IDENTITY|PROTECTED|{'nrs'}
KAU_FIELDS=IDENTITY|{'short_name','region','address','level_vv','level_odo','member_status','member_since','activities','quality','nrs'}
MEMBER_FIELDS=IDENTITY|{'short_name','kpp','address','region','phone','email','director','director_position','director_date','member_status','member_since','member_decision','level_vv','level_odo','dues','nrs','activities','quality'}
SCOPED={'apu','kau','member'}
ROLES=SCOPED|{'president','uit'}
DATES={'director_date','member_since','acquired_at','verified_at'}
PENDING={'correction','status','archive','responsible','levels'}
MAX_FILE=256*1024
class Reject(Exception):
    def __init__(self,status,message): self.status,self.message=status,message

def fail(status,message): raise Reject(status,message)
def part4():return any(os.environ.get(k)=='1' for k in ('GUILD_PART04','GUILD_PART05','GUILD_PART06','GUILD_PART07'))
def policy():
    import access
    return access
def authority():
    import authority_r
    return authority_r
def r_protected():return part4() and authority().enabled()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds')
def stamp(s):
    t=datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('Укажите часовой пояс назначения')
    return t.astimezone(datetime.timezone.utc).isoformat(timespec='microseconds')
def j(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,allow_nan=False)
def init():
    portal.init()
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS member_accounts(login TEXT PRIMARY KEY REFERENCES accounts(login),organization INTEGER NOT NULL REFERENCES entries(id),can_submit INTEGER NOT NULL CHECK(can_submit IN (0,1)));
        CREATE TABLE IF NOT EXISTS org_meta(entry_id INTEGER PRIMARY KEY REFERENCES entries(id),version INTEGER NOT NULL DEFAULT 1,archived INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS org_scope(id INTEGER PRIMARY KEY, login TEXT NOT NULL REFERENCES accounts(login),entry_id INTEGER NOT NULL REFERENCES entries(id),starts_at TEXT NOT NULL,expires_at TEXT NOT NULL,revoked_at TEXT);
        CREATE INDEX IF NOT EXISTS org_scope_lookup ON org_scope(login,entry_id,starts_at,expires_at,revoked_at);
        CREATE TABLE IF NOT EXISTS org_history(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,changes TEXT NOT NULL,UNIQUE(entry_id,version));
        CREATE TABLE IF NOT EXISTS org_files(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS org_requests(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending');
        CREATE INDEX IF NOT EXISTS org_files_card ON org_files(entry_id,id);
        CREATE INDEX IF NOT EXISTS org_requests_card ON org_requests(entry_id,id);
        CREATE TABLE IF NOT EXISTS org_events(id INTEGER PRIMARY KEY,actor TEXT,role TEXT,stamp TEXT NOT NULL,entry_id INTEGER,action TEXT NOT NULL,result TEXT NOT NULL);
        ''')
        if part4():
            cols={r['name'] for r in c.execute('PRAGMA table_info(org_requests)')}
            for k in ('changes','reason','evidence','actor_role','reviewer','review_role','review_reason','review_stamp'):
                if k not in cols:c.execute(f'ALTER TABLE org_requests ADD COLUMN {k} TEXT')
            for k,t in {'basis_type':'TEXT','evidence_id':'INTEGER','evidence_version':'INTEGER','evidence_sha256':'TEXT'}.items():
                if k not in cols:c.execute(f'ALTER TABLE org_requests ADD COLUMN {k} {t}')
        c.execute('INSERT OR IGNORE INTO org_meta(entry_id) SELECT id FROM entries WHERE registry=1')

def grant_scope(c,login,entry_id,starts_at=None,expires_at=None):
    a=c.execute('SELECT role FROM accounts WHERE login=? AND active=1',(login,)).fetchone()
    if not a or a['role'] not in SCOPED or not c.execute('SELECT 1 FROM entries WHERE id=? AND registry=1',(entry_id,)).fetchone():raise ValueError('Недопустимое назначение')
    start=stamp(starts_at) if starts_at else now()
    end=stamp(expires_at) if expires_at else (datetime.datetime.fromisoformat(start)+datetime.timedelta(days=30)).isoformat(timespec='microseconds')
    if start>=end:raise ValueError('Срок назначения')
    if a['role']=='member' and not c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=?',(login,entry_id)).fetchone():raise ValueError('Нет действующего представительства')
    if a['role']=='member' and c.execute('SELECT 1 FROM org_scope WHERE login=? AND entry_id<>? AND revoked_at IS NULL AND expires_at>? AND starts_at<?',(login,entry_id,start,end)).fetchone():raise ValueError('Представитель одной организации')
    if not c.execute('SELECT 1 FROM org_scope WHERE login=? AND entry_id=? AND starts_at=? AND expires_at=? AND revoked_at IS NULL',(login,entry_id,start,end)).fetchone():
        c.execute('INSERT INTO org_scope(login,entry_id,starts_at,expires_at) VALUES(?,?,?,?)',(login,entry_id,start,end))
        event(c,{'login':login,'role':a['role']},entry_id,'grant','seed')
def revoke_scope(c,login,entry_id):
    c.execute('UPDATE org_scope SET revoked_at=? WHERE login=? AND entry_id=? AND revoked_at IS NULL',(now(),login,entry_id))
    event(c,{'login':login,'role':'assignment'},entry_id,'revoke','seed')

def event(c,u,id,action,result):
    if u is not None:c.execute('INSERT INTO org_events(actor,role,stamp,entry_id,action,result) VALUES(?,?,?,?,?,?)',(u['login'],u['role'],now(),id,action,result))
def actor(c,u):
    if part4():return policy().actor(c,u)
    if u is None:fail(401,'Войдите в систему')
    a=c.execute('SELECT login,role FROM accounts WHERE login=? AND active=1',(u['login'],)).fetchone()
    if not a or a['role']!=u['role'] or a['role'] not in ROLES:fail(403,'Нет полномочий')
    return a

def in_scope(c,u,id):
    if part4():
        if policy().part7() and u['role']=='member':return policy().covers(c,u,1,entry_id=id)
        if u['role']=='member' and (not c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=?',(u['login'],id)).fetchone() or c.execute("SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,'$.organization')=?",(id,)).fetchone()):return False
        return policy().covers(c,u,1,entry_id=id)
    if u['role'] not in SCOPED:return u['role'] in {'president','uit'}
    if u['role']=='member':
        if not c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=?',(u['login'],id)).fetchone():return False
        if c.execute("SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,'$.organization')=?",(id,)).fetchone():return False
    t=now()
    return bool(c.execute('SELECT 1 FROM org_scope WHERE login=? AND entry_id=? AND starts_at<=? AND expires_at>? AND revoked_at IS NULL',(u['login'],id,t,t)).fetchone())
def row(c,u,id):
    if not in_scope(c,u,id):fail(404,'Карточка недоступна')
    r=c.execute('SELECT e.*,COALESCE(m.version,1) version,COALESCE(m.archived,0) archived FROM entries e LEFT JOIN org_meta m ON m.entry_id=e.id WHERE e.registry=1 AND e.id=?',(id,)).fetchone()
    if not r:fail(404,'Карточка недоступна')
    return r

def clean_text(v,key,limit=500,required=False):
    if not isinstance(v,str):raise ValueError('Текст: '+key)
    v=v.strip()
    if (required and not v) or len(v)>limit or any(ord(a)<32 and a not in '\n\t' for a in v):raise ValueError('Поле: '+key)
    return v

def normalize(data):
    if not isinstance(data,dict) or set(data)-FIELDS:raise ValueError('Неизвестные поля карточки')
    out={}
    for key,v in data.items():
        if v is None or v=='':out[key]=None;continue
        if key in {'nrs','dues'}:
            if not isinstance(v,list) or len(v)>100 or any(not isinstance(x,dict) for x in v):raise ValueError('Список: '+key)
            out[key]=v;continue
        if key in {'level_vv','level_odo'}:
            if type(v) not in (str,int) or not re.fullmatch('[1-9][0-9]?',str(v)):raise ValueError('Уровень ответственности')
            out[key]=int(v);continue
        v=clean_text(v,key,2000 if key in {'activities','founders','member_decision'} else 500,True)
        if key in DATES:
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата: '+key)
            datetime.date.fromisoformat(v)
        if key=='email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Email')
        if key=='phone' and (not re.fullmatch(r'[+0-9 ()-]{5,32}',v) or sum(ch.isdigit() for ch in v)<5):raise ValueError('Телефон')
        if key=='kpp' and not re.fullmatch(r'\d{9}',v):raise ValueError('КПП')
        if key=='quality' and v not in QUALITY:raise ValueError('Качество сведений')
        out[key]=v
    return out

def identity(data):
    kind=data.get('subject_type'); inn=data.get('inn'); ogrn=data.get('ogrn')
    if kind not in {'organization','ip'}:raise ValueError('Тип субъекта')
    def digit(x,weights):return sum(int(a)*b for a,b in zip(x,weights))%11%10
    if kind=='organization':
        ok=isinstance(inn,str) and re.fullmatch(r'[0-9]{10}',inn) and digit(inn,[2,4,10,3,5,9,4,6,8])==int(inn[-1])
    else:
        ok=isinstance(inn,str) and re.fullmatch(r'[0-9]{12}',inn) and digit(inn,[7,2,4,10,3,5,9,4,6,8])==int(inn[-2]) and digit(inn,[3,7,2,4,10,3,5,9,4,6,8])==int(inn[-1])
    if not ok or not int(inn):raise ValueError('ИНН: длина и контрольный разряд')
    if ogrn:
        n,mod=(13,11) if kind=='organization' else (15,13)
        if not re.fullmatch(r'[0-9]{'+str(n)+'}',ogrn) or int(ogrn[:-1])%mod%10!=int(ogrn[-1]) or not int(ogrn):raise ValueError('ОГРН: длина и контрольный разряд')
    if not data.get('registry_number'):raise ValueError('Реестровый номер обязателен')
    if not data.get('source'):raise ValueError('Источник обязателен')

def duplicate(c,data,exclude=0):
    register_casefold(c)
    for key in ('inn','ogrn','registry_number'):
        if data.get(key) and c.execute('SELECT 1 FROM entries WHERE registry=1 AND id<>? AND guild_text_casefold(trim(CAST(json_extract(data,?) AS TEXT)))=?',(exclude,'$.'+key,str(data[key]).casefold())).fetchone():fail(409,'Дубликат реквизита: '+key)
    # Внешний идентификатор остаётся точным: нормализуем только имя источника.
    if data.get('external_id') and c.execute('SELECT 1 FROM entries WHERE registry=1 AND id<>? AND guild_text_casefold(source)=? AND json_extract(data,\'$.external_id\')=?',(exclude,data.get('source','').casefold(),data['external_id'])).fetchone():fail(409,'Дубликат записи источника')

def record_history(c,id,version,actor,reason,changes):
    c.execute('INSERT INTO org_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,?,?,?,?,?)',(id,version,actor,now(),reason,j(changes)))
def insert(c,title,data,login,reason,extra=None):
    duplicate(c,data)
    rid=c.execute('INSERT INTO entries(registry,title,source,owner,status,data) VALUES(1,?,?,?,?,?)',(title,data['source'],'АПУ/УИТ','Черновик',j(data))).lastrowid
    c.execute('INSERT INTO org_meta(entry_id) VALUES(?)',(rid,))
    record_history(c,rid,1,login,reason,{'title':{'old':None,'new':title}}|{k:{'old':None,'new':v} for k,v in data.items() if k not in {'nrs','dues'}}|(extra or {}))
    c.execute('INSERT INTO audit(entry_id,action) VALUES(?,?)',(rid,'organization:create'))
    return rid

def seed(c,title,data):
    d=normalize(data);identity(d);d.setdefault('quality','непроверено');d.setdefault('acquired_at',datetime.date.today().isoformat());
    return insert(c,clean_text(title,'title',required=True),d,'seed','Учебная исходная запись')

def quality(data):return data.get('quality') if data.get('quality') in QUALITY else 'непроверено'
def fields(role):
    if role=='uit':return set()
    if role=='kau':return KAU_FIELDS
    if role=='member':return MEMBER_FIELDS
    return FIELDS

def fact_item(f,reg,role):
    keys={'nrs_number','specialty','source','verified_at','quality','status'} if reg==9 else {'period','kind','currency','accrued','paid','source','verified_at','quality','status'}
    d=json.loads(f['data']);confirmed=d.get('quality')=='подтверждено' or f['status'].casefold()=='подтверждено'
    if role=='member' and not confirmed:return None
    if reg==20 and not confirmed and role!='president':d={k:v for k,v in d.items() if k not in {'accrued','paid'}}
    item={k:v for k,v in d.items() if k in keys and (v is None or type(v) in (str,int,float))};item.update(id=f['id'],source=f['source'],quality='подтверждено' if confirmed else quality(d))
    if role=='member':item.pop('source',None)
    return item

def facts(c,id,reg,role):
    return [item for f in c.execute("SELECT e.id,e.source,e.status,e.data FROM entries e JOIN links l ON e.id=l.entry_id WHERE e.registry=? AND l.field='organization' AND l.target_id=? ORDER BY e.id",(reg,id)) if (item:=fact_item(f,reg,role)) is not None]

def facts_batch(c,ids,role):
    """Fetch only facts belonging to already authorized organizations."""
    regs=[reg for field,reg in (('nrs',9),('dues',20)) if field in fields(role)]
    if not ids or not regs:return {}
    result={}
    for pos in range(0,len(ids),500):
        chunk=ids[pos:pos+500];ph=','.join('?'*len(chunk));regph=','.join('?'*len(regs))
        sql=f"SELECT l.target_id,e.registry,e.id,e.source,e.status,e.data FROM links l JOIN entries e ON e.id=l.entry_id WHERE l.field='organization' AND l.target_id IN ({ph}) AND e.registry IN ({regph}) ORDER BY e.id"
        for f in c.execute(sql,[*chunk,*regs]):
            item=fact_item(f,f['registry'],role)
            if item is not None:result.setdefault((f['target_id'],f['registry']),[]).append(item)
    return result

def projection(c,u,r,facts_by_id=None,membership_by_id=None):
    d=json.loads(r['data']);role=u['role'];allowed=fields(role)
    out={k:v for k,v in d.items() if k in allowed and k not in {'nrs','dues'} and (v is None or type(v) in (str,int,float))}
    if role=='member' and quality(d)!='подтверждено':
        # Per-field approval is deferred: do not infer consent/verification from a binding.
        # Linked records have their own confirmation and are projected independently.
        out={'quality':quality(d)}
    if role in {'apu','president'}:
        for k in ORDINARY|IDENTITY|PROTECTED-{'dues'}:out.setdefault(k,None)
        out['source']=out.get('source') or r['source']
    if 'nrs' in allowed:out['nrs']=facts(c,r['id'],9,role) if facts_by_id is None else facts_by_id.get((r['id'],9),[])
    if 'dues' in allowed:out['dues']=facts(c,r['id'],20,role) if facts_by_id is None else facts_by_id.get((r['id'],20),[])
    if policy().part7() and role!='uit':
        m=policy().membership_policy().membership_projection(c,r['id']) if membership_by_id is None else membership_by_id.get(r['id'])
        if 'member_status' in allowed:
            out['member_status']='Действующий' if m and m['active'] else 'Исключён' if m and m['kind']=='exclusion' else 'Прекращено' if m else 'Не подтверждено'
            if 'member_decision' in allowed:out['member_decision']=m['decision_number'] if m else None
            for k in ('level_vv','level_odo'):
                if k in allowed:out[k]=m['levels'].get(k) if m else None
    return {'id':r['id'],'title':r['title'] if role!='uit' else f'Карточка №{r["id"]}','version':r['version'],'status':r['status'] if role!='member' else out.get('member_status') or 'не подтверждено','quality':quality(d),'archived':bool(r['archived']),'data':out}

def file_allowed(role,visibility):return role in {'apu','president'} or role=='member' and visibility=='member'
def request_kinds(role):
    base=PENDING-{'status','levels'} if policy().part7() else PENDING
    if role=='apu':return sorted(base|({'registry_correction'} if r_protected() else set()))
    return ['levels'] if role=='kau' and not policy().part7() else ['correction'] if role=='member' else []
def can_request(c,u,r):
    if r['archived'] or not request_kinds(u['role']):return False
    if policy().part7() and u['role']=='member':return policy().membership_policy().member_can(c,u,r['id'],'profile',True)
    return u['role']!='member' or bool(c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=? AND can_submit=1',(u['login'],r['id'])).fetchone())
def registry_authority(c,u,id):
    return authority().allowed(c,u,'registry_id_correct',reg=1,entry_id=id)
def obsolete_registry_request(q):
    return r_protected() and q['kind']=='correction' and q['changes'] is not None and bool(set(json.loads(q['changes']))&REGISTRY_PROTECTED)
def can_disposition(c,u,r,q):
    return part4() and (not policy().part7() or q['kind'] not in {'status','levels'} and not (q['kind']=='archive' and policy().membership_policy().member_active(c,r['id']))) and u['role']=='apu' and not r['archived'] and q['actor']!=u['login'] and q['state']=='pending' and q['version']==r['version'] and policy().covers(c,u,1,entry_id=r['id'],approve=True) and (not r_protected() or q['kind']!='registry_correction' or registry_authority(c,u,r['id']))
def can_review(c,u,r,q):
    if not can_disposition(c,u,r,q) or obsolete_registry_request(q):return False
    if r_protected() and q['kind']=='registry_correction':
        if not q['actor_role'] or not registry_authority(c,{'login':q['actor'],'role':q['actor_role']},r['id']):return False
        try:
            if not q['evidence_sha256']:return False
            registry_evidence(c,r,q['basis_type'],json.loads(q['changes']),q['evidence_id'],q['evidence_version'],q['evidence_sha256'])
        except (Reject,ValueError,TypeError):return False
    return True
def request_visible(u,q):
    role=u['role'];mine=q['actor']==u['login'] and (not q['actor_role'] or q['actor_role']==role)
    return role in {'apu','president'} or role in {'member','kau'} and mine

def project_request(c,u,r,q):
    role=u['role']
    if not request_visible(u,q):return None
    out={k:q[k] for k in ('id','version','kind','text','actor','stamp','state','reason','evidence','actor_role','reviewer','review_reason','review_stamp')}
    changes=json.loads(q['changes']) if q['changes'] is not None else None
    if changes is not None and role not in {'apu','president'}:changes={k:v for k,v in changes.items() if k in fields(role) or k=='title'}
    if r_protected() and q['kind']=='registry_correction' and role in {'apu','president'}:
        out.update({k:q[k] for k in ('basis_type','evidence_id','evidence_version','evidence_sha256')})
    out.update(changes=changes,can_review=can_review(c,u,r,q));
    if r_protected():out['can_disposition']=can_disposition(c,u,r,q)
    return out
def detail(c,u,r):
    d=projection(c,u,r);role=u['role'];id=r['id'];history=[];files=[];requests=[]; allowed=set(d['data'])|({'title','archived'} if part4() and role!='uit' else {'title'} if role!='uit' else set())
    # Members receive no internal history reasons or employee details; metadata-only roles never see content.
    if role!='uit':
        for h in c.execute('SELECT * FROM org_history WHERE entry_id=? ORDER BY version',(id,)):
            raw=json.loads(h['changes']);changes={k:v for k,v in raw.items() if k in allowed and k not in {'dues','nrs'}}
            if role in {'apu','president'} and 'nrs' in raw:changes['nrs']=raw['nrs']
            if 'file' in raw and file_allowed(role,raw['file']['new']['visibility']):changes['file']=raw['file']
            if changes:history.append({'version':h['version'],'actor':h['actor'] if role in {'apu','president'} else 'Сотрудник','stamp':h['stamp'],'reason':h['reason'] if role in {'apu','president'} else '', 'changes':changes})
    for f in c.execute('SELECT id,version,name,size,mime,sha256,visibility FROM org_files WHERE entry_id=? ORDER BY id',(id,)):
        if file_allowed(role,f['visibility']):files.append(dict(f))
    for q in c.execute(('SELECT *' if part4() else 'SELECT id,version,kind,text,actor,stamp,state')+' FROM org_requests WHERE entry_id=? ORDER BY id',(id,)):
        if part4():
            item=project_request(c,u,r,q)
            if item is not None:requests.append(item)
        elif role=='apu' or q['actor']==u['login'] or role=='president':
            requests.append(dict(q) if role in {'apu','president'} or q['actor']==u['login'] else {k:q[k] for k in ('id','version','kind','stamp','state')})
    edit=role=='apu' and not r['archived']
    request=can_request(c,u,r) if part4() else role in SCOPED and not r['archived'] and (role!='member' or bool(c.execute('SELECT can_submit FROM member_accounts WHERE login=?',(u['login'],)).fetchone()[0]))
    caps={'edit':edit,'upload':edit,'request':request}
    if part4():caps['request_kinds']=[k for k in request_kinds(role) if not(policy().part7() and k=='archive' and policy().membership_policy().member_active(c,id)) and (k!='registry_correction' or registry_authority(c,u,id))] if request else []
    if r_protected():
        caps['edit_fields']=sorted((ORDINARY-REGISTRY_PROTECTED)|{'title','nrs'}) if edit else []
        caps['request_fields']={k:sorted((ORG_REQUEST_FIELDS[k]-REGISTRY_PROTECTED) if k=='correction' else ORG_REQUEST_FIELDS[k]) for k in caps.get('request_kinds',[])}
        caps['registry_basis_types']={k:sorted(v) for k,v in REGISTRY_BASIS.items()} if 'registry_correction' in caps.get('request_kinds',[]) else {}
        caps['approval_notice']='Локальная учебная сверка записи; не юридическая подпись.'
    d.update(capabilities=caps,history=history,files=files,requests=requests)
    return d

def summary_counts(c,u,rows):
    """Count visible pending requests/files for already authorized list rows.
    No expensive history or attachment content loading in dashboard summaries.
    """
    ids=[r['id'] for r in rows];pending=files=0
    # Pre-Part4 educational databases may still lack the optional actor_role
    # column before the additive migration; its migrated default is NULL.
    actor_role='actor_role' if 'actor_role' in {r['name'] for r in c.execute('PRAGMA table_info(org_requests)')} else 'NULL AS actor_role'
    for pos in range(0,len(ids),500):
        chunk=ids[pos:pos+500];ph=','.join('?'*len(chunk))
        for q in c.execute(f"SELECT actor,{actor_role} FROM org_requests WHERE state='pending' AND entry_id IN ({ph})",chunk):
            pending+=bool(request_visible(u,q))
        if u['role']=='president':files+=c.execute(f'SELECT count(*) FROM org_files WHERE entry_id IN ({ph})',chunk).fetchone()[0]
    return pending,files if ids and u['role']=='president' else None

def version_check(r,d):
    if type(d.get('version')) is not int:raise ValueError('Укажите версию')
    if r['version']!=d['version']:fail(409,'Версия устарела, обновите карточку')
    if r['archived']:fail(403,'Карточка в архиве')
def bump(c,r,u,reason,changes):
    id=r['id'];v=r['version'];c.execute('INSERT OR IGNORE INTO org_meta(entry_id) VALUES(?)',(id,))
    if c.execute('UPDATE org_meta SET version=version+1 WHERE entry_id=? AND version=?',(id,v)).rowcount!=1:fail(409,'Версия устарела')
    record_history(c,id,v+1,u['login'],reason,changes);c.execute('INSERT INTO audit(entry_id,action) VALUES(?,?)',(id,'organization:version'))

def match_path(path):
    if path==BASE:return ()
    if part4():
        m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})/requests/([1-9][0-9]{0,17})/review',path)
        if m:return int(m.group(1)),'review_request',int(m.group(2))
    m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})(?:/(edit|files|request)(?:/([1-9][0-9]{0,17}))?)?',path)
    if not m:return None
    a,b,c=m.groups();return int(a),b,int(c) if c else None

def list_projected(c,u,include_create=False,fast_page=None):
    """Authorized organization row/projection pairs, batched facts, one read snapshot."""
    c.execute('SAVEPOINT org_list_read')
    try:
        rows=c.execute('SELECT e.*,COALESCE(m.version,1) version,COALESCE(m.archived,0) archived FROM entries e LEFT JOIN org_meta m ON m.entry_id=e.id WHERE e.registry=1 ORDER BY e.id DESC').fetchall()
        scope=policy().ReadScope(c,u) if part4() else None
        allowed=[r for r in rows if (scope.covers_organization(r['id']) if scope else in_scope(c,u,r['id']))]
        if fast_page is not None:
            allowed,total=fast_page.raw(allowed)
        f=facts_batch(c,[r['id'] for r in allowed],u['role'])
        memberships=policy().membership_policy().membership_projection_map(c,[r['id'] for r in allowed]) if policy().part7() and u['role']!='uit' else None
        result=[(r,projection(c,u,r,f,memberships)) for r in allowed]
        can_create=(scope.can_create(1) if scope else u['role']=='apu') if include_create and not policy().part7() else False
        return (result,can_create,total) if fast_page is not None else (result,can_create)
    finally:c.execute('RELEASE org_list_read')

def get(c,u,path,query):
    route=match_path(path)
    if route is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    id=None
    try:
        u=actor(c,u)
        if route==():
            q=query.get('q',['']);q=q[0] if isinstance(q,list) and q else q
            q=clean_text(q,'поиск',500).casefold()
            from registry_paging import parse
            page=parse(query,'organizations')
            if page is not None and page.fast(q):
                pairs,can_create,total=list_projected(c,u,include_create=True,fast_page=page)
                ans=[d for _,d in pairs]
            else:
                pairs,can_create=list_projected(c,u,include_create=True)
                ans=[d for _,d in pairs if not q or q in j(d).casefold()]
                if page is not None:ans,total=page.projected(ans)
                else:total=len(ans)
            event(c,u,None,'list','ok')
            out={'items':ans,'total':total,'can_create':can_create}
            if page is not None:out.update(page.meta(total))
            return 200,out
        id,action,file_id=route;r=row(c,u,id)
        if action is None:
            result=detail(c,u,r);event(c,u,id,'detail','ok');return 200,result
        if action=='files' and file_id:
            f=c.execute('SELECT * FROM org_files WHERE entry_id=? AND id=?',(id,file_id)).fetchone()
            if not f or not file_allowed(u['role'],f['visibility']):fail(404,'Файл недоступен')
            if not payload_intact(f):fail(409,'Нарушена целостность файла')
            event(c,u,id,'download','ok');return 200,f['content'],f['mime'],f['name']
        fail(404,'Не найдено')
    except Reject as e:event(c,u,id,'get',str(e.status));return e.status,{'error':e.message}
    except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}


def add_nrs(c,id,items):
    seen=set()
    for item in items:
        if set(item)-{'nrs_number','specialty','source'}:fail(403,'Подтверждённые сведения НРС изменяются отдельно')
        num=clean_text(item.get('nrs_number',''),'НРС',100,True);src=clean_text(item.get('source',''),'источник НРС',500,True)
        if num in seen or c.execute('SELECT 1 FROM entries e JOIN links l ON l.entry_id=e.id WHERE e.registry=9 AND l.field=\'organization\' AND l.target_id=? AND json_extract(e.data,\'$.nrs_number\')=?',(id,num)).fetchone():fail(409,'Дублирующий номер НРС')
        seen.add(num);sp=clean_text(item.get('specialty',''),'специальность')
        app.create(c,{'registry':9,'title':'Учебная запись НРС','source':src,'data':{'organization':id,'nrs_number':num,'specialty':sp}})

def exact(d,required):
    if not isinstance(d,dict) or set(d)!=set(required):raise ValueError('Неверные поля запроса')
def create(c,u,d):
    if policy().part7():fail(403,'Новая организация оформляется через дело членства')
    if u['role']!='apu' or part4() and not policy().can_create(c,u,1):fail(403,'Создание карточки не разрешено')
    exact(d,{'title','data','reason'});title=clean_text(d['title'],'наименование',required=True);reason=clean_text(d['reason'],'основание',2000,True)
    data=normalize(d['data'])
    if set(data)&PROTECTED:fail(403,'Защищённые сведения требуют отдельного подтверждения')
    identity(data);nrs=data.pop('nrs',[]) or [];data.update(quality='непроверено',acquired_at=datetime.date.today().isoformat(),responsible=u['login'])
    rid=insert(c,title,data,u['login'],reason,{'nrs':{'old':[], 'new':nrs}} if nrs else None)
    if part4():policy().grant_created(c,u,rid)
    else:grant_scope(c,u['login'],rid)
    add_nrs(c,rid,nrs);event(c,u,rid,'create','ok')
    return 201,detail(c,u,row(c,u,rid))

def edit(c,u,r,d):
    if u['role']!='apu':fail(403,'Редактирование не разрешено')
    exact(d,{'version','changes','reason'});version_check(r,d);reason=clean_text(d['reason'],'основание',2000,True)
    changes=d['changes'];id=r['id'];data=json.loads(r['data']);title=r['title']
    if not isinstance(changes,dict) or not changes:raise ValueError('Нет изменений')
    if r_protected() and set(changes)&REGISTRY_PROTECTED:fail(403,'Официальные реквизиты и происхождение сведений оформляются отдельной сверкой реестра')
    if set(changes)-ORDINARY-{'title','nrs'}:fail(403,'Значимое изменение оформляется запросом')
    new=normalize({k:v for k,v in changes.items() if k!='title'});new_title=clean_text(changes.get('title',title),'наименование',required=True);nrs=new.pop('nrs',[]) or []
    if 'source' in new and not new['source']:raise ValueError('Источник обязателен')
    if ('external_id' in new and data.get('external_id') and new['external_id']!=data['external_id']) or ('source' in new and data.get('external_id') and new['source']!=data.get('source',r['source'])):fail(403,'Смена идентификатора источника оформляется запросом')
    diff={k:{'old':data.get(k),'new':v} for k,v in new.items() if data.get(k)!=v};data.update(new)
    if new_title!=title:diff['title']={'old':title,'new':new_title}
    if not diff and not nrs:return 200,detail(c,u,r)
    duplicate(c,data,id);add_nrs(c,id,nrs)
    if nrs:diff['nrs']={'old':[], 'new':nrs}
    c.execute('UPDATE entries SET title=?,source=?,data=? WHERE id=?',(new_title,data.get('source') or r['source'],j(data),id));bump(c,r,u,reason,diff);event(c,u,id,'edit','ok');return 200,detail(c,u,row(c,u,id))

def upload(c,u,r,d):
    if u['role']!='apu':fail(403,'Прикрепление не разрешено')
    exact(d,{'version','name','mime','content_b64','visibility','reason'});version_check(r,d);reason=clean_text(d['reason'],'основание',2000,True);name=clean_text(d['name'],'имя файла',120,True)
    if any(ch in name for ch in '/\\:\r\n\x00') or name in ('.','..'):raise ValueError('Имя файла')
    mime=d['mime'];vis=d['visibility'];b=d['content_b64']
    if vis not in ('internal','member') or not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Файл недопустим или слишком велик')
    try:content=base64.b64decode(b,validate=True)
    except (binascii.Error,ValueError):raise ValueError('Некорректный файл')
    if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
    if mime=='application/pdf' and name.lower().endswith('.pdf'):
        if not content.startswith(b'%PDF-') or b'%%EOF' not in content[-1024:]:raise ValueError('Сигнатура PDF')
    elif mime=='text/plain' and name.lower().endswith('.txt'):
        decoded=content.decode('utf-8')
        if any(ord(x)<32 and x not in '\r\n\t' for x in decoded):raise ValueError('Недопустимый текстовый файл')
    else:raise ValueError('Допустимы только PDF и TXT')
    digest=hashlib.sha256(content).hexdigest();id=r['id']
    if c.execute('SELECT 1 FROM org_files WHERE entry_id=? AND name=? AND sha256=? AND visibility=?',(id,name,digest,vis)).fetchone():fail(409,'Такой файл уже прикреплён')
    c.execute('INSERT INTO org_files(entry_id,version,name,mime,size,sha256,visibility,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(id,r['version']+1,name,mime,len(content),digest,vis,content,u['login'],now(),reason));bump(c,r,u,reason,{'file':{'old':None,'new':{'name':name,'visibility':vis,'size':len(content),'mime':mime}}});event(c,u,id,'upload','ok');return 200,detail(c,u,row(c,u,id))

def request(c,u,r,d):
    if part4():return request04(c,u,r,d)
    exact(d,{'version','kind','text'});version_check(r,d);kind=d['kind'];text=clean_text(d['text'],'запрос',2000,True);role=u['role']
    if not isinstance(kind,str) or kind not in PENDING:raise ValueError('Вид запроса')
    if not (role=='apu' or role=='member' and kind=='correction' or role=='kau' and kind=='levels'):fail(403,'Запрос не разрешён')
    id=r['id']
    if role=='member' and not c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=? AND can_submit=1',(u['login'],id)).fetchone():fail(403,'Подача обращений не разрешена')
    if c.execute('SELECT 1 FROM org_requests WHERE entry_id=? AND version=? AND actor=? AND kind=? AND text=? AND state=\'pending\'',(id,r['version'],u['login'],kind,text)).fetchone():fail(409,'Запрос уже зарегистрирован')
    c.execute('INSERT INTO org_requests(entry_id,version,kind,text,actor,stamp) VALUES(?,?,?,?,?,?)',(id,r['version'],kind,text,u['login'],now()));event(c,u,id,'request','pending');return 200,detail(c,u,r)

# Part 4: a structured, versioned proposal is not an edit until independent approval.
ORG_REQUEST_FIELDS={
    'status':{'member_status','member_since','member_decision'},
    'levels':{'level_vv','level_odo'},
    'responsible':{'responsible'},
    'archive':set(),
    'correction':ORDINARY|IDENTITY|{'title','quality','verified_at'},
    'registry_correction':REGISTRY_PROTECTED,
}
def valid_responsible(c,id,login):
    if not login:return False
    u={'login':login,'role':'apu'}
    return policy().has_role(c,u) and policy().covers(c,u,1,entry_id=id)
def normalize_request(c,r,kind,changes):
    if not isinstance(changes,dict) or set(changes)-ORG_REQUEST_FIELDS[kind] or kind!='archive' and not changes:raise ValueError('Недопустимые поля запроса')
    if r_protected() and kind=='correction' and set(changes)&REGISTRY_PROTECTED:fail(403,'Официальные реквизиты и происхождение сведений требуют типизированной сверки реестра')
    v=normalize({k:x for k,x in changes.items() if k!='title'})
    if 'title' in changes:v['title']=clean_text(changes['title'],'наименование',required=True)
    if kind=='status' and not v.get('member_status'):raise ValueError('Укажите статус членства')
    if kind=='levels' and any(x is None for x in v.values()):raise ValueError('Укажите уровень ответственности')
    if kind=='responsible' and not valid_responsible(c,r['id'],v.get('responsible')):fail(404,'Ответственный недоступен')
    merged=json.loads(r['data'])|{k:x for k,x in v.items() if k!='title'}
    if kind in {'correction','registry_correction'} and (set(v)&REGISTRY_PROTECTED):
        identity(merged);duplicate(c,merged,r['id'])
    return v

def registry_evidence(c,r,kind,changes,id,version,digest=None):
    if kind not in REGISTRY_BASIS or not isinstance(changes,dict) or not changes or set(changes)-REGISTRY_BASIS[kind]:raise ValueError('Поля не соответствуют типу основания')
    if type(id) is not int or type(version) is not int:raise ValueError('Укажите документ и его версию')
    f=c.execute('SELECT * FROM org_files WHERE id=? AND entry_id=?',(id,r['id'])).fetchone()
    if not f:fail(404,'Документ основания недоступен')
    if f['version']!=version or f['version']>r['version'] or not payload_intact(f) or digest is not None and digest!=f['sha256']:fail(409,'Версия или целостность документа основания не подтверждена')
    return f
def request04(c,u,r,d):
    if not isinstance(d,dict):raise ValueError('Неверные поля запроса')
    if not can_request(c,u,r):fail(403,'Запрос не разрешён')
    version_check(r,d);kind=d.get('kind');role=u['role'];id=r['id']
    if not isinstance(kind,str) or kind not in request_kinds(role):fail(403,'Запрос не разрешён')
    if policy().part7() and kind=='archive' and policy().membership_policy().member_active(c,id):fail(403,'Действующего члена нельзя архивировать до решения о прекращении членства')
    proof=None
    if r_protected() and kind=='registry_correction':
        if not registry_authority(c,u,id):fail(403,'Нет отдельной компетенции сверки реестра')
        exact(d,{'version','kind','changes','reason','basis_type','evidence_id','evidence_version'})
        reason=clean_text(d['reason'],'основание',2000,True);v=j(normalize_request(c,r,kind,d['changes']));text=reason
        f=registry_evidence(c,r,d['basis_type'],json.loads(v),d['evidence_id'],d['evidence_version'])
        proof=(d['basis_type'],f['id'],f['version'],f['sha256']);evidence='Учебный документ основания №'+str(f['id'])+'; версия '+str(f['version'])
    elif set(d)=={'version','kind','text'}:
        if kind!='correction':raise ValueError('Значимое изменение оформляется с указанными полями и основанием')
        text=clean_text(d['text'],'запрос',2000,True);v=None;reason=None;evidence=None
    else:
        exact(d,{'version','kind','changes','reason','evidence'})
        if role=='member':fail(403,'Член направляет текстовый запрос на уточнение')
        reason=clean_text(d['reason'],'основание',2000,True);evidence=clean_text(d['evidence'],'учебный источник/доказательство',2000,True)
        v=j(normalize_request(c,r,kind,d['changes']));text=reason
    if c.execute("SELECT 1 FROM org_requests WHERE entry_id=? AND version=? AND actor=? AND kind=? AND text=? AND changes IS ? AND state='pending'",(id,r['version'],u['login'],kind,text,v)).fetchone():fail(409,'Запрос уже зарегистрирован')
    qid=c.execute('INSERT INTO org_requests(entry_id,version,kind,text,actor,stamp,changes,reason,evidence,actor_role) VALUES(?,?,?,?,?,?,?,?,?,?)',(id,r['version'],kind,text,u['login'],now(),v,reason,evidence,role)).lastrowid
    if proof:c.execute('UPDATE org_requests SET basis_type=?,evidence_id=?,evidence_version=?,evidence_sha256=? WHERE id=?',(*proof,qid))
    event(c,u,id,'request','pending');return 200,detail(c,u,r)

def review_request04(c,u,r,qid,d):
    exact(d,{'version','action','reason'});version_check(r,d);reason=clean_text(d['reason'],'основание решения',2000,True);action=d['action']
    if action not in {'confirm','return','reject'}:raise ValueError('Действие')
    q=c.execute('SELECT * FROM org_requests WHERE id=? AND entry_id=?',(qid,r['id'])).fetchone()
    if not q:fail(404,'Запрос недоступен')
    if obsolete_registry_request(q) and action=='confirm':fail(403,'Устаревший запрос не может изменить официальные реквизиты; оформите типизированную сверку')
    if r_protected() and q['kind']=='registry_correction' and not registry_authority(c,u,r['id']):fail(403,'Нет отдельной компетенции сверки реестра')
    if policy().part7() and q['kind'] in {'status','levels'}:fail(403,'Членство и уровни оформляются отдельным делом')
    if policy().part7() and q['kind']=='archive' and policy().membership_policy().member_active(c,r['id']):fail(403,'Действующего члена нельзя архивировать до решения о прекращении членства')
    if u['role']!='apu' or q['actor']==u['login'] or not policy().covers(c,u,1,entry_id=r['id'],approve=True):fail(403,'Самоподтверждение или нет полномочий')
    if q['state']!='pending' or q['version']!=r['version']:fail(409,'Запрос устарел или уже рассмотрен')
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if q['changes'] is None:
            # Text-only migrated/legacy correction is acknowledged, never interpreted as an instruction.
            state='acknowledged'
        else:
            if not q['actor_role'] or not q['evidence']:fail(409,'Нет зафиксированного основания запроса')
            author={'login':q['actor'],'role':q['actor_role']}
            if not policy().has_role(c,author) or not in_scope(c,author,r['id']) or q['kind'] not in request_kinds(author['role']) or not can_request(c,author,r):fail(403,'Полномочия автора истекли')
            v=normalize_request(c,r,q['kind'],json.loads(q['changes']));data=json.loads(r['data']);title=r['title']
            if r_protected() and q['kind']=='registry_correction':
                if not registry_authority(c,author,r['id']):fail(403,'Компетенция автора истекла')
                if not q['evidence_sha256']:fail(409,'Нет зафиксированной контрольной суммы основания')
                registry_evidence(c,r,q['basis_type'],v,q['evidence_id'],q['evidence_version'],q['evidence_sha256'])
            if q['kind']=='archive':
                # Preserve all connected data; no cascade or archival with an active contract.
                if c.execute("SELECT 1 FROM entries e LEFT JOIN co_meta m ON m.entry_id=e.id WHERE e.registry=4 AND (m.organization=? OR json_extract(e.data,'$.organization')=?) AND COALESCE(m.workflow,'draft')<>'archived'",(r['id'],r['id'])).fetchone():fail(409,'Сначала завершите связанные договоры')
                c.execute('INSERT OR IGNORE INTO org_meta(entry_id) VALUES(?)',(r['id'],));c.execute('UPDATE org_meta SET archived=1 WHERE entry_id=?',(r['id'],));diff={'archived':{'old':False,'new':True}}
            else:
                new_title=v.pop('title',title);diff={k:{'old':data.get(k),'new':x} for k,x in v.items() if data.get(k)!=x}
                if new_title!=title:diff['title']={'old':title,'new':new_title}
                if not diff:fail(409,'Изменения отсутствуют')
                data.update(v);c.execute('UPDATE entries SET title=?,source=?,data=? WHERE id=?',(new_title,data.get('source') or r['source'],j(data),r['id']))
            bump(c,r,u,reason,diff)
    c.execute('UPDATE org_requests SET state=?,reviewer=?,review_role=?,review_reason=?,review_stamp=? WHERE id=?',(state,u['login'],u['role'],reason,now(),qid));event(c,u,r['id'],'review_request',state)
    return 200,detail(c,u,row(c,u,r['id']))

def post(c,u,path,d):
    route=match_path(path)
    if route is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    id=None;c.execute('SAVEPOINT org_change')
    try:
        u=actor(c,u)
        if route==():result=create(c,u,d)
        else:
            id,action,file=route;r=row(c,u,id)
            if action=='review_request' and file and part4():result=review_request04(c,u,r,file,d)
            else:
                if file or action not in {'edit','files','request'}:fail(404,'Не найдено')
                result={'edit':edit,'files':upload,'request':request}[action](c,u,r,d)
        c.execute('RELEASE org_change');return result
    except (Reject,ValueError,TypeError,sqlite3.IntegrityError,OverflowError) as e:
        c.execute('ROLLBACK TO org_change');c.execute('RELEASE org_change');status=e.status if isinstance(e,Reject) else 400;event(c,u,id,'change',str(status));return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректные данные'}
