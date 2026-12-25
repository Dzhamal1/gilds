"""Local synthetic contract/object workflow; no external I/O."""
import base64,binascii,datetime,hashlib,json,os,re,sqlite3
from decimal import Decimal,InvalidOperation
import app,organization as org
from organization import Reject,fail,now,j,clean_text
from domain_evidence import payload_intact

REG={'contracts':4,'objects':5}
C_FIELDS={'organization','number','date','subject','customer','customer_inn','procurement_type','source','external_id','eis_id','price','currency','start','end','advance','execution_status','responsible','previous_contract'}
O_FIELDS={'organization','address','region','work_type','object_type','object_code','technical_customer','contractor','start','end','source','external_id','status','responsible'}
FIELDS={4:C_FIELDS,5:O_FIELDS}
ORDINARY={4:{'title','subject','procurement_type'},5:{'title','address','region','work_type','object_type','technical_customer','contractor'}}
TERMS={4:{'price','currency','start','end','advance'},5:{'start','end'}}
STATUS={4:'execution_status',5:'status'}
OBJECT_COMMON={'address','region','work_type','object_type','object_code','technical_customer','contractor','start','end','status'}
APU_FIELDS={4:{'organization','number','date','subject','customer','execution_status'},5:{'organization','address','region','work_type','object_type','status'}}
DRAFT={'draft','returned'}
MATERIAL={'terms','status','amendment','correction','archive','responsible'}
MAX_FILE=256*1024

def init():
    org.init()
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS co_meta(entry_id INTEGER PRIMARY KEY REFERENCES entries(id),version INTEGER NOT NULL DEFAULT 1,workflow TEXT NOT NULL DEFAULT 'draft',quality TEXT NOT NULL DEFAULT 'непроверено',organization INTEGER REFERENCES entries(id),author TEXT NOT NULL,editor TEXT NOT NULL,original TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS co_links(id INTEGER PRIMARY KEY,contract_id INTEGER NOT NULL REFERENCES entries(id),object_id INTEGER NOT NULL REFERENCES entries(id),started TEXT NOT NULL,ended TEXT,author TEXT NOT NULL,reason TEXT NOT NULL,end_reason TEXT,end_author TEXT,confirmed INTEGER NOT NULL DEFAULT 0,relation_type TEXT NOT NULL DEFAULT 'contract_object',version INTEGER NOT NULL DEFAULT 1,confirmed_at TEXT,confirmed_by TEXT,confirm_reason TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS co_active_pair ON co_links(contract_id,object_id) WHERE ended IS NULL;
        CREATE INDEX IF NOT EXISTS co_object_link ON co_links(object_id,ended);
        CREATE INDEX IF NOT EXISTS co_link_contract ON co_links(contract_id,id);
        CREATE TABLE IF NOT EXISTS co_link_history(id INTEGER PRIMARY KEY,link_id INTEGER NOT NULL REFERENCES co_links(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(link_id,version));
        CREATE TABLE IF NOT EXISTS co_history(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,changes TEXT NOT NULL,UNIQUE(entry_id,version));
        CREATE TABLE IF NOT EXISTS co_requests(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,kind TEXT NOT NULL,changes TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,review_stamp TEXT);
        CREATE TABLE IF NOT EXISTS co_files(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,member_org INTEGER REFERENCES entries(id));
        CREATE INDEX IF NOT EXISTS co_files_card ON co_files(entry_id,id);
        CREATE INDEX IF NOT EXISTS co_requests_card ON co_requests(entry_id,id);
        CREATE TABLE IF NOT EXISTS co_events(id INTEGER PRIMARY KEY,actor TEXT,role TEXT,stamp TEXT NOT NULL,entry_id INTEGER,action TEXT NOT NULL,result TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS co_object_scope(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),entry_id INTEGER NOT NULL REFERENCES entries(id),starts_at TEXT NOT NULL,expires_at TEXT NOT NULL,revoked_at TEXT);
        ''')
        # Additive upgrades for any existing isolated part3 DB; unknown file provenance fails closed.
        for table,cols in {'co_links':{'relation_type':"TEXT NOT NULL DEFAULT 'contract_object'",'version':'INTEGER NOT NULL DEFAULT 1','confirmed_at':'TEXT','confirmed_by':'TEXT','confirm_reason':'TEXT'},'co_files':{'member_org':'INTEGER REFERENCES entries(id)'}}.items():
            existing={r['name'] for r in c.execute('PRAGMA table_info('+table+')')}
            for key,decl in cols.items():
                if key not in existing:c.execute(f'ALTER TABLE {table} ADD COLUMN {key} {decl}')
        if org.part4() and 'actor_role' not in {r['name'] for r in c.execute('PRAGMA table_info(co_requests)')}:c.execute('ALTER TABLE co_requests ADD COLUMN actor_role TEXT')
        # Copy old single-ref links into an independent draft relationship only once; never infer confirmation.
        for r in c.execute('SELECT id,registry,title,data,source FROM entries WHERE registry IN (4,5) AND NOT EXISTS(SELECT 1 FROM co_meta WHERE entry_id=entries.id)').fetchall():
            d=json.loads(r['data']);owner=d.get('organization')
            if not isinstance(owner,int) or not valid_org(c,owner):owner=None
            if r['registry']==5 and owner is None:
                owners={json.loads(x['data']).get('organization') for x in c.execute("SELECT e.data FROM entries e JOIN links l ON e.id=l.entry_id WHERE e.registry=4 AND l.field='object' AND l.target_id=?",(r['id'],))};owners={o for o in owners if type(o)==int and valid_org(c,o)}
                if len(owners)==1:owner=owners.pop()
            c.execute('INSERT INTO co_meta(entry_id,organization,author,editor) VALUES(?,?,?,?)',(r['id'],owner,'legacy','legacy'))
            history(c,r['id'],1,'legacy','Исходная запись; требуется сверка',{})
        # NOT EXISTS across all historical pairs prevents resurrecting a removed legacy link.
        c.execute('''INSERT OR IGNORE INTO co_links(contract_id,object_id,started,author,reason)
          SELECT l.entry_id,l.target_id,?,'legacy','Перенесена исходная связь; требуется проверка'
          FROM links l JOIN entries a ON a.id=l.entry_id JOIN entries b ON b.id=l.target_id
          WHERE l.field='object' AND a.registry=4 AND b.registry=5
            AND NOT EXISTS(SELECT 1 FROM co_links k WHERE k.contract_id=l.entry_id AND k.object_id=l.target_id)''',(now(),))
        c.execute("INSERT OR IGNORE INTO co_link_history(link_id,version,action,actor,stamp,reason) SELECT id,1,'add',author,started,reason FROM co_links")

def valid_org(c,id):return bool(type(id)==int and c.execute('SELECT 1 FROM entries WHERE id=? AND registry=1',(id,)).fetchone())
def intid(v):
    if type(v) is not int or v<=0 or v>2**63-1:raise ValueError('Некорректный ID')
    return v
def event(c,u,id,action,result):
    if u is not None:c.execute('INSERT INTO co_events(actor,role,stamp,entry_id,action,result) VALUES(?,?,?,?,?,?)',(u['login'],u['role'],now(),id,action,result))
def actor(c,u):return org.actor(c,u)
def data(r):
    d=json.loads(r['data']);d={k:v for k,v in d.items() if k in FIELDS[r['registry']] and (v is None or type(v) in (str,int,float))};d['organization']=r['organization'];d['source']=d.get('source') or r['source'];return d
def raw(c,id,reg):return c.execute('SELECT e.*,m.version,m.workflow,m.quality,m.organization,m.author,m.editor,m.original FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.id=? AND e.registry=?',(id,reg)).fetchone()
def own(c,u,r):
    if org.part4():return org.policy().covers(c,u,r['registry'],entry_id=r['id'],org_id=r['organization'])
    return r['organization'] is not None and org.in_scope(c,u,r['organization'])
def may_approve(c,u,r,author=None):
    return (not org.part4() or org.policy().can_approve(c,u,r['registry'],entry_id=r['id'],org_id=r['organization'],author=author))
def full_scope(c,u,r):
    # Preserve the prior restricted audience of non-owner object appointments.
    # A dedicated object-approval grant is an explicit additional scope, never an org grant.
    if org.part4() and r['registry']==5 and u['role']=='kau':
        return own(c,u,r) and (bool(r['organization'] and org.policy().can_create(c,u,5,org_id=r['organization'])) or may_approve(c,u,r))
    return own(c,u,r)
def recipient_ok(c,r,login):
    if not login:return False
    if org.part4():
        u={'login':login,'role':'kau'}
        return org.policy().has_role(c,u) and full_scope(c,u,r)
    a=c.execute("SELECT login,role FROM accounts WHERE login=? AND role='kau' AND active=1",(login,)).fetchone()
    return bool(a and r['organization'] and org.in_scope(c,a,r['organization']))
def related_allowed(c,u,reg,v):
    if org.part4() and reg==4 and v.get('previous_contract') and not read(c,u,raw(c,v['previous_contract'],4)):fail(404,'Предыдущий договор недоступен')
def member_submit(c,u):
    if org.policy().part7():return org.policy().membership_policy().member_any(c,u,'contracts',True)
    return bool(c.execute('SELECT 1 FROM member_accounts WHERE login=? AND can_submit=1',(u['login'],)).fetchone())
def explicit_object(c,u,id):
    if org.part4():return org.policy().covers(c,u,5,entry_id=id)
    t=now();return bool(c.execute('SELECT 1 FROM co_object_scope WHERE login=? AND entry_id=? AND starts_at<=? AND expires_at>? AND revoked_at IS NULL',(u['login'],id,t,t)).fetchone())
def grant_object_scope(c,login,id,starts_at=None,expires_at=None):
    if not c.execute("SELECT 1 FROM accounts WHERE login=? AND role='kau' AND active=1",(login,)).fetchone() or not raw(c,id,5):raise ValueError('Назначение объекта')
    start=org.stamp(starts_at) if starts_at else now();end=org.stamp(expires_at) if expires_at else (datetime.datetime.fromisoformat(start)+datetime.timedelta(days=30)).isoformat(timespec='microseconds')
    if start>=end:raise ValueError('Срок назначения')
    c.execute('INSERT INTO co_object_scope(login,entry_id,starts_at,expires_at) VALUES(?,?,?,?)',(login,id,start,end))
def read(c,u,r):
    if not r:return False
    if org.part4():
        if own(c,u,r):return True
        if u['role'] not in {'member','kau','apu'} or r['registry']!=5 or r['workflow']!='confirmed':return False
        # An organization appointment may cover a confirmed shared object through its confirmed contract.
        # A registry-4 or explicit-contract grant alone must not expand the object registry.
        for x in c.execute("SELECT m.organization FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id WHERE l.object_id=? AND l.ended IS NULL AND l.confirmed=1 AND m.workflow='confirmed'",(r['id'],)):
            if x['organization'] and org.policy().covers(c,u,5,org_id=x['organization']):return True
        return False
    if u['role'] in {'president','uit'}:return True
    if own(c,u,r):return True
    if r['registry']==4:return False
    if u['role']=='kau' and explicit_object(c,u,r['id']):return True
    if r['workflow']!='confirmed':return False
    # Access derived specifically from a confirmed link to a scoped confirmed contract; never grants the other contract.
    for x in c.execute('SELECT m.organization FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id WHERE l.object_id=? AND l.ended IS NULL AND l.confirmed=1 AND m.workflow=\'confirmed\'',(r['id'],)):
        if x['organization'] and org.in_scope(c,u,x['organization']):return True
    return False
def row(c,u,id,reg):
    r=raw(c,id,reg)
    if not read(c,u,r):fail(404,'Карточка недоступна')
    return r
def writable(c,u,r):
    if org.part4():
        if org.policy().part7() and u['role']=='member':return own(c,u,r) and org.policy().membership_policy().member_can(c,u,r['organization'],'contracts',True)
        return u['role']=='kau' and own(c,u,r) or u['role']=='member' and own(c,u,r) and member_submit(c,u)
    if u['role']=='kau':return own(c,u,r) or r['registry']==5 and explicit_object(c,u,r['id'])
    return u['role']=='member' and own(c,u,r) and member_submit(c,u)
def creator_orgs(c,u,reg=4):
    if u['role'] not in {'kau','member'} or u['role']=='member' and not member_submit(c,u):return []
    return [dict(x) for x in c.execute('SELECT id,title FROM entries WHERE registry=1 ORDER BY id') if (org.policy().can_create(c,u,reg,org_id=x['id']) if org.part4() else org.in_scope(c,u,x['id']))]
def view_fields(c,u,r,scope=None):
    role=u['role'];f=FIELDS[r['registry']]
    if role=='uit':return set()
    if role=='apu':return APU_FIELDS[r['registry']] if (scope.own(r) if scope else own(c,u,r)) else OBJECT_COMMON&APU_FIELDS[5]
    if r['registry']==5 and role in {'member','kau'} and not (scope.full_scope(r) if scope else full_scope(c,u,r)):return OBJECT_COMMON
    if role=='member':return f-{'responsible'}
    return f

def projection(c,u,r,scope=None):
    permitted=view_fields(c,u,r,scope);d=data(r);out={k:d.get(k) for k in permitted};role=u['role']
    if org.part4():
        if 'organization' in out and r['organization'] and not (scope.policy.covers_organization(r['organization']) if scope else org.in_scope(c,u,r['organization'])):out.pop('organization')
        ref=d.get('previous_contract')
        if ref and not (scope.previous_allowed(ref) if scope else read(c,u,raw(c,ref,4))):out.pop('previous_contract',None)
    if r['registry']==4 and role in {'kau','member','president'}:
        for k,v in json.loads(r['original']).items():
            if k in {'price','start','end'}:out['original_'+k]=v
    visible_version=None if r['registry']==5 and role in {'member','kau','apu'} and not (scope.own(r) if scope else own(c,u,r)) and not (role=='kau' and (scope.own(r) if scope else explicit_object(c,u,r['id']))) else r['version']
    return {'id':r['id'],'title':r['title'] if role!='uit' else f'Карточка №{r["id"]}','version':visible_version,'workflow':r['workflow'],'quality':r['quality'],'data':out}
def link_rows(c,r):
    key='contract_id' if r['registry']==4 else 'object_id'
    return c.execute(f'SELECT * FROM co_links WHERE {key}=? AND ended IS NULL ORDER BY id',(r['id'],)).fetchall()
def linked(c,u,r):
    if os.environ.get('GUILD_PART08')=='1' and org.part4():
        from portfolio8 import co_linked
        return co_linked(c,u,r)
    result=[]
    if u['role']=='uit':return result
    reg=5 if r['registry']==4 else 4;key='object_id' if reg==5 else 'contract_id'
    for l in link_rows(c,r):
        x=raw(c,l[key],reg)
        if read(c,u,x):result.append({'id':x['id'],'title':x['title'],'workflow':x['workflow'],'version':projection(c,u,x)['version'],'link_id':l['id'],'link_version':l['version'],'relation_type':l['relation_type']})
    return result

def link_event(c,lid,v,action,actor,reason):
    c.execute('INSERT INTO co_link_history(link_id,version,action,actor,stamp,reason) VALUES(?,?,?,?,?,?)',(lid,v,action,actor,now(),reason))

def relation_history(c,u,r):
    if os.environ.get('GUILD_PART08')=='1' and org.part4():
        from portfolio8 import co_relation_history
        return co_relation_history(c,u,r)
    if u['role']=='uit':return []
    key='contract_id' if r['registry']==4 else 'object_id'
    result=[]
    for l in c.execute(f'SELECT * FROM co_links WHERE {key}=? ORDER BY id',(r['id'],)):
        other=raw(c,l['object_id'] if r['registry']==4 else l['contract_id'],5 if r['registry']==4 else 4)
        if not read(c,u,other):continue
        # Member only sees its own contract relation events, including its own pending drafts.
        contract=raw(c,l['contract_id'],4)
        if u['role'] in {'member','apu'} and not own(c,u,contract):continue
        for h in c.execute('SELECT * FROM co_link_history WHERE link_id=? ORDER BY version',(l['id'],)):
            result.append({'link_id':l['id'],'contract_id':l['contract_id'],'object_id':l['object_id'],'relation_type':l['relation_type'],'link_version':h['version'],'action':h['action'],'actor':h['actor'] if u['role'] in {'president','kau'} else 'Участник','stamp':h['stamp'],'reason':h['reason'] if u['role'] in {'president','kau'} or h['actor']==u['login'] else ''})
    return result

def participants(c,u,r):
    if os.environ.get('GUILD_PART08')=='1' and org.part4():
        from portfolio8 import co_participants
        return co_participants(c,u,r)
    if u['role']=='uit' or r['workflow']!='confirmed':return []
    result=[];seen=set()
    for l in link_rows(c,r):
        if not l['confirmed']:continue
        x=raw(c,l['contract_id'],4)
        if not x or x['workflow']!='confirmed' or x['organization'] in seen:continue
        if u['role']=='apu' and not own(c,u,x):continue
        o=c.execute('SELECT title FROM entries WHERE id=? AND registry=1',(x['organization'],)).fetchone()
        if o:seen.add(x['organization']);result.append({'title':o['title'],'role':'Подрядчик'})
    return result

def file_allowed(c,u,r,v,member_org=None):
    if u['role']=='president':return True
    if u['role']=='kau':return full_scope(c,u,r)
    return u['role']=='member' and own(c,u,r) and v=='member' and member_org==r['organization']
def request_visible(c,u,r,q,scope=None):
    return u['role']=='president' or u['role']=='kau' and ((scope.full_scope(r) if scope else full_scope(c,u,r)) or not org.part4() and q['actor']==u['login'] and writable(c,u,r)) or u['role']=='member' and (scope.own(r) if scope else own(c,u,r)) and q['actor']==u['login']
def request_can_review(c,u,r,q):return u['role']=='kau' and full_scope(c,u,r) and q['actor']!=u['login'] and q['state']=='pending' and q['version']==r['version'] and may_approve(c,u,r,q['actor'])
def capability(c,u,r):
    w=writable(c,u,r);role=u['role'];draft=r['workflow'] in DRAFT;owner=full_scope(c,u,r)
    return {'edit':w and (draft and owner or role=='kau' and r['workflow']=='confirmed'),'submit':w and owner and draft,'review':w and owner and role=='kau' and r['workflow']=='submitted' and u['login'] not in {r['author'],r['editor']} and may_approve(c,u,r,r['author']),'link':w and r['registry']==4 and (draft or role=='kau' and r['workflow'] in {'submitted','confirmed'}),'request':w and owner and r['workflow']=='confirmed','upload':w and owner and (draft or role=='kau' and r['workflow']=='confirmed')}
def detail(c,u,r):
    d=projection(c,u,r);role=u['role'];reg=r['registry'];id=r['id'];files=[];requests=[];hist=[]
    for f in c.execute('SELECT id,name,size,mime,visibility,sha256,member_org FROM co_files WHERE entry_id=? ORDER BY id',(id,)):
        if file_allowed(c,u,r,f['visibility'],f['member_org']):files.append({k:f[k] for k in ('id','name','size','mime','visibility','sha256')})
    for q in c.execute('SELECT * FROM co_requests WHERE entry_id=? ORDER BY id',(id,)):
        if request_visible(c,u,r,q):
            item={k:q[k] for k in ('id','kind','reason','state','actor','version','reviewer','review_reason','review_stamp')};changes=json.loads(q['changes'])
            if org.part4() and changes.get('previous_contract') and not read(c,u,raw(c,changes['previous_contract'],4)):changes.pop('previous_contract')
            item.update(changes=changes,can_review=request_can_review(c,u,r,q));requests.append(item)
    # Shared object history is never revealed to a participant through the shared link.
    if role=='president' or role in {'kau','member'} and full_scope(c,u,r):
        permitted=view_fields(c,u,r)|{'title','workflow','quality'}
        for h in c.execute('SELECT * FROM co_history WHERE entry_id=? ORDER BY version',(id,)):
            raw_changes=json.loads(h['changes'])
            if role=='member' and reg==5 and h['actor']!=u['login'] and raw_changes.get('workflow')!={'old':'submitted','new':'returned'}:continue
            changes={k:v for k,v in raw_changes.items() if k in permitted}
            if org.part4():
                if 'organization' in changes and 'organization' not in d['data']:changes.pop('organization')
                if 'previous_contract' in changes and any(x and not read(c,u,raw(c,x,4)) for x in changes['previous_contract'].values()):changes.pop('previous_contract')
            if 'file' in raw_changes:
                info=raw_changes['file']['new']
                if file_allowed(c,u,r,info['visibility'],info.get('member_org')):changes['file']={'old':None,'new':{k:v for k,v in info.items() if k!='member_org'}}
            if (role in {'president','kau'} or role=='member' and reg==4 and own(c,u,r)) and 'link' in raw_changes:
                l=raw_changes['link']['new'];other=raw(c,l['object_id'] if reg==4 else l['contract_id'],5 if reg==4 else 4)
                if read(c,u,other):changes['link']=raw_changes['link']
            if changes or role=='president':hist.append({'version':h['version'],'actor':h['actor'] if role!='member' else 'Участник','stamp':h['stamp'],'reason':h['reason'] if role!='member' or h['actor']==u['login'] or raw_changes.get('workflow')=={'old':'submitted','new':'returned'} else '', 'changes':changes})
    d.update(capabilities=capability(c,u,r),history=hist,relation_history=relation_history(c,u,r),files=files,requests=requests)
    if reg==4:d['objects']=linked(c,u,r)
    else:d.update(contracts=linked(c,u,r),participants=participants(c,u,r))
    return d

def clean_date(v,k):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата: '+k)
    return datetime.date.fromisoformat(v).isoformat()
def money(v,k):
    if type(v) not in (str,int,float):raise ValueError('Сумма: '+k)
    n=Decimal(str(v));
    if not n.is_finite() or n<0 or n>Decimal('1000000000000000') or n!=n.quantize(Decimal('.01')):raise ValueError('Сумма: '+k)
    return str(n.quantize(Decimal('.01')))
def normalize(reg,d):
    if not isinstance(d,dict) or set(d)-FIELDS[reg]-{'title'}:raise ValueError('Неизвестные поля')
    out={}
    for k,v in d.items():
        if v is None or v=='':out[k]=None;continue
        if k in {'organization','previous_contract'}:out[k]=intid(v)
        elif k in {'price','advance'}:out[k]=money(v,k)
        elif k in {'date','start','end'}:out[k]=clean_date(v,k)
        else:
            out[k]=clean_text(v,k,2000 if k in {'subject','address','work_type'} else 500,True)
            if k=='currency' and out[k]!='RUB':raise ValueError('Учебная валюта RUB')
            if k=='customer_inn' and not re.fullmatch(r'[0-9]{10}|[0-9]{12}',out[k]):raise ValueError('ИНН заказчика')
    return out

def validate(c,reg,d,exclude=0,confirm=False):
    if not valid_org(c,d.get('organization')):raise ValueError('Организация')
    if not d.get('source'):raise ValueError('Укажите источник')
    if reg==4 and not d.get('subject'):raise ValueError('Укажите предмет')
    if d.get('start') and d.get('end') and d['start']>d['end']:raise ValueError('Начало позже окончания')
    if d.get('price') is not None and d.get('advance') is not None and Decimal(d['advance'])>Decimal(d['price']):raise ValueError('Аванс превышает цену')
    if reg==4 and d.get('previous_contract'):
        p=raw(c,d['previous_contract'],4)
        if not p:raise ValueError('Предыдущий договор недоступен')
        seen={exclude}
        while p:
            if p['organization']!=d['organization'] or p['id'] in seen:raise ValueError('Недопустимая цепочка предыдущих договоров')
            seen.add(p['id']);prev=data(p).get('previous_contract')
            if not prev:break
            p=raw(c,prev,4)
            if not p:raise ValueError('Предыдущий договор недоступен')
    if reg==4 and 'еис' in d['source'].casefold() and not d.get('eis_id'):raise ValueError('ЕИС ID обязателен для источника ЕИС')
    if confirm:
        needed=('number','date','subject','customer','price','currency','start','end') if reg==4 else ('address','region','work_type')
        missing=[x for x in needed if d.get(x) in (None,'')]
        if missing:fail(409,'Для подтверждения нужны поля: '+', '.join(missing))
    if os.environ.get('GUILD_PART08')=='1':
        from portfolio8 import index_validate
        return index_validate(c,reg,d,exclude)
    for x in c.execute('SELECT e.id,e.source,e.data,m.organization FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.registry=? AND e.id<>?',(reg,exclude)):
        other=json.loads(x['data']);same_source=(other.get('source') or x['source']).strip().casefold()==d['source'].strip().casefold()
        if any(d.get(k) and d[k]==other.get(k) and (same_source or k=='eis_id') for k in (('external_id','eis_id') if reg==4 else ('external_id',))):fail(409,'Дубликат записи источника')
        if reg==4 and x['organization']==d['organization'] and d.get('number') and d.get('date') and all(str(d.get(k)).strip().casefold()==str(other.get(k)).strip().casefold() for k in ('number','date')):fail(409,'Дубликат договора')
        if reg==5 and same_source and d.get('object_code') and d.get('object_code')==other.get('object_code'):fail(409,'Возможный дубль объекта; необходима сверка')

def history(c,id,v,actor,reason,changes):c.execute('INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,?,?,?,?,?)',(id,v,actor,now(),reason,j(changes)))
def insert(c,reg,title,d,actor,reason,workflow='draft'):
    id=c.execute('INSERT INTO entries(registry,title,source,owner,status,data) VALUES(?,?,?,?,?,?)',(reg,title,d['source'],'КАУ','Черновик',j(d))).lastrowid
    original={k:d.get(k) for k in ('price','start','end')} if reg==4 and workflow=='confirmed' else {}
    c.execute('INSERT INTO co_meta(entry_id,organization,author,editor,workflow,quality,original) VALUES(?,?,?,?,?,?,?)',(id,d['organization'],actor,actor,workflow,'подтверждено' if workflow=='confirmed' else 'непроверено',j(original)))
    if os.environ.get('GUILD_PART08')=='1':
        from portfolio8 import index_write
        index_write(c,id,reg,d)
    history(c,id,1,actor,reason,{'title':{'old':None,'new':title}}|{k:{'old':None,'new':v} for k,v in d.items()});c.execute('INSERT INTO audit(entry_id,action) VALUES(?,?)',(id,'contract:create'))
    return id

def exact(d,keys):
    if not isinstance(d,dict) or set(d)!=set(keys):raise ValueError('Некорректные поля запроса')
def version(r,d):
    if type(d.get('version')) is not int:raise ValueError('Укажите версию')
    if r['version']!=d['version']:fail(409,'Устаревшая версия')
    if r['workflow']=='archived':fail(403,'Карточка в архиве')
def change(c,r,u,reason,changes,workflow=None,quality=None,editor=True,original=None):
    v=r['version'];id=r['id'];wf=workflow or r['workflow'];ql=quality or r['quality'];edit=u['login'] if editor else r['editor']
    if c.execute('UPDATE co_meta SET version=version+1,workflow=?,quality=?,editor=?,original=? WHERE entry_id=? AND version=?',(wf,ql,edit,j(original) if original is not None else r['original'],id,v)).rowcount!=1:fail(409,'Устаревшая версия')
    if wf!=r['workflow']:changes['workflow']={'old':r['workflow'],'new':wf}
    if ql!=r['quality']:changes['quality']={'old':r['quality'],'new':ql}
    history(c,id,v+1,u['login'],reason,changes);c.execute('INSERT INTO audit(entry_id,action) VALUES(?,?)',(id,'contract:version'))
    return raw(c,id,r['registry'])
def save_fields(c,r,changes):
    # Preserve legacy keys but do not return them; new fields live in the existing entries JSON.
    old=json.loads(r['data']);title=r['title'];d=data(r);updated=d|{k:v for k,v in changes.items() if k!='title'};new_title=changes.get('title',title)
    diff={k:{'old':d.get(k),'new':v} for k,v in changes.items() if k!='title' and d.get(k)!=v}
    if new_title!=title:diff['title']={'old':title,'new':new_title}
    validate(c,r['registry'],updated,r['id']);old.update(updated)
    c.execute('UPDATE entries SET title=?,source=?,data=? WHERE id=?',(new_title,updated['source'],j(old),r['id']))
    if os.environ.get('GUILD_PART08')=='1':
        from portfolio8 import index_write
        index_write(c,r['id'],r['registry'],updated)
    return diff,updated

def create(c,u,reg,d):
    if u['role'] not in {'member','kau'} or org.part4() and not org.policy().can_create(c,u,reg):fail(403,'Создание не разрешено')
    exact(d,{'title','data','reason'});title=clean_text(d['title'],'наименование',required=True);reason=clean_text(d['reason'],'основание',2000,True);v=normalize(reg,d['data'])
    if 'title' in v or 'responsible' in v:fail(403,'Служебное поле')
    options=creator_orgs(c,u,reg)
    if v.get('organization') is None and u['role']=='member' and len(options)==1:v['organization']=options[0]['id']
    if v.get('organization') not in {x['id'] for x in options}:fail(404,'Организация недоступна')
    related_allowed(c,u,reg,v);validate(c,reg,v);
    if u['role']=='kau':v['responsible']=u['login']
    id=insert(c,reg,title,v,u['login'],reason);event(c,u,id,'create','ok');return 201,detail(c,u,raw(c,id,reg))

def edit(c,u,r,d):
    if not capability(c,u,r)['edit']:fail(403,'Редактирование недоступно')
    exact(d,{'version','changes','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);v=normalize(r['registry'],d['changes'])
    if not v:raise ValueError('Нет изменений')
    if v.get('title','x') is None:raise ValueError('Укажите наименование')
    if {'organization','responsible'}&set(v) or r['workflow']=='confirmed' and set(v)-ORDINARY[r['registry']]:fail(403,'Значимое изменение оформляется запросом')
    related_allowed(c,u,r['registry'],v);diff,_=save_fields(c,r,v)
    if not diff:return detail(c,u,r)
    return detail(c,u,change(c,r,u,reason,diff))
def submit(c,u,r,d):
    if not capability(c,u,r)['submit']:fail(403,'Отправка недоступна')
    exact(d,{'version','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);validate(c,r['registry'],data(r),r['id'])
    return detail(c,u,change(c,r,u,reason,{},'submitted'))
def approved_links(c,r):
    # Выборка подтверждённых объектов сразу по связи, без двойного SELECT на объект.
    return c.execute("SELECT l.* FROM co_links l JOIN entries e ON e.id=l.object_id AND e.registry=5 JOIN co_meta m ON m.entry_id=e.id AND m.workflow='confirmed' WHERE l.contract_id=? AND l.ended IS NULL ORDER BY l.id",(r['id'],)).fetchall()
def review(c,u,r,d):
    if not capability(c,u,r)['review']:fail(403,'Подтверждение недоступно или собственная заявка')
    exact(d,{'version','action','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);action=d['action']
    if action=='return':return detail(c,u,change(c,r,u,reason,{},'returned',editor=False))
    if action!='confirm':raise ValueError('Действие')
    if os.environ.get('GUILD_PART13')=='1':
        import exchange13_bridge
        exchange13_bridge.guard_canonical(c,u,r)
    fields=data(r);validate(c,r['registry'],fields,r['id'],True)
    # Подтверждение факта требует неизменной описи, а не только наличия строки.
    has_file=False
    for evidence in c.execute('SELECT size,sha256,content FROM co_files WHERE entry_id=?',(r['id'],)):
        has_file=True
        if not payload_intact(evidence):fail(409,'Нарушена целостность учебного доказательства')
    if not has_file:fail(409,'Не приложено учебное доказательство')
    original=None
    if r['registry']==4:
        links=approved_links(c,r)
        if not links:fail(409,'Нужен подтверждённый объект')
        if any(not read(c,u,raw(c,l['object_id'],5)) for l in links):fail(404,'Объект вне области доступа')
        for l in links:
            if not l['confirmed']:
                c.execute('UPDATE co_links SET confirmed=1,version=version+1,confirmed_at=?,confirmed_by=?,confirm_reason=? WHERE id=?',(now(),u['login'],reason,l['id']))
                link_event(c,l['id'],l['version']+1,'confirm',u['login'],reason)
        original={k:fields.get(k) for k in ('price','start','end')}
    return detail(c,u,change(c,r,u,reason,{},'confirmed','подтверждено',editor=False,original=original))
def links(c,u,r,d):
    if not capability(c,u,r)['link']:fail(403,'Связь недоступна')
    exact(d,{'version','action','object_id','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);oid=intid(d['object_id']);obj=row(c,u,oid,5);action=d['action']
    link=c.execute('SELECT * FROM co_links WHERE contract_id=? AND object_id=? AND ended IS NULL',(r['id'],oid)).fetchone()
    if action=='add':
        if link:fail(409,'Связь уже существует')
        if obj['workflow']=='archived' or r['workflow']=='confirmed' and obj['workflow']!='confirmed':fail(409,'Объект должен быть подтверждён')
        confirmed=int(r['workflow']=='confirmed' and obj['workflow']=='confirmed');lid=c.execute('INSERT INTO co_links(contract_id,object_id,started,author,reason,confirmed,confirmed_at,confirmed_by,confirm_reason) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],oid,now(),u['login'],reason,confirmed,now() if confirmed else None,u['login'] if confirmed else None,reason if confirmed else None)).lastrowid
    elif action=='remove':
        if not link:fail(409,'Активной связи нет')
        if r['workflow']=='confirmed' and link['confirmed'] and not any(l['id']!=link['id'] and l['confirmed'] for l in approved_links(c,r)):fail(409,'Нельзя оставить подтверждённый договор без объекта')
        lid=link['id'];c.execute('UPDATE co_links SET ended=?,end_reason=?,end_author=?,version=version+1 WHERE id=?',(now(),reason,u['login'],lid))
    else:raise ValueError('Действие')
    diff={'link':{'old':None,'new':{'id':lid,'action':action,'contract_id':r['id'],'object_id':oid,'relation_type':'contract_object','link_version':link['version']+1 if link else 1}}}
    r=change(c,r,u,reason,diff,editor=r['workflow'] in DRAFT)
    # KAU's administrative link match on a submitted member draft does not replace the submitting author/editor.
    # Association revisions are independent; hidden foreign pending links never change an object's public version.
    link_event(c,lid,link['version']+1 if link else 1,'remove' if action=='remove' else ('confirm' if confirmed else 'add'),u['login'],reason)
    return detail(c,u,r)

def propose(c,u,r,d):
    if not capability(c,u,r)['request']:fail(403,'Запрос недоступен')
    exact(d,{'version','kind','changes','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);kind=d['kind'];reg=r['registry'];v=d['changes']
    if not isinstance(kind,str) or kind not in MATERIAL or not isinstance(v,dict):raise ValueError('Вид запроса')
    extra={}
    if kind=='amendment':
        if reg!=4 or not {'amendment_number','amendment_date','source'}<=set(v):raise ValueError('Номер, дата и источник допсоглашения')
        extra={'amendment_number':clean_text(v['amendment_number'],'номер',100,True),'amendment_date':clean_date(v['amendment_date'],'дата'),'source':clean_text(v['source'],'источник',500,True)};v={k:x for k,x in v.items() if k not in extra};allowed=TERMS[reg]
    elif kind=='terms':allowed=TERMS[reg]
    elif kind=='status':allowed={STATUS[reg]}
    elif kind=='responsible':allowed={'responsible'}
    elif kind=='archive':allowed=set()
    else:allowed=FIELDS[reg]-{'organization','responsible'}|{'title'}
    if set(v)-allowed or (kind!='archive' and not v):raise ValueError('Поля запроса')
    v=normalize(reg,v)
    if v.get('title','x') is None:raise ValueError('Наименование')
    if kind=='responsible' and not recipient_ok(c,r,v.get('responsible')):fail(404,'Ответственный недоступен')
    related_allowed(c,u,reg,v);validate(c,reg,data(r)|{k:x for k,x in v.items() if k!='title'},r['id'],True)
    allv=v|extra
    if kind=='amendment' and c.execute("SELECT 1 FROM co_requests WHERE entry_id=? AND kind='amendment' AND state IN ('pending','confirmed') AND json_extract(changes,'$.amendment_number')=?",(r['id'],extra['amendment_number'])).fetchone():fail(409,'Дубликат допсоглашения')
    if c.execute("SELECT 1 FROM co_requests WHERE entry_id=? AND kind=? AND changes=? AND state='pending'",(r['id'],kind,j(allv))).fetchone():fail(409,'Такой запрос уже ожидает рассмотрения')
    if org.part4():c.execute('INSERT INTO co_requests(entry_id,version,kind,changes,reason,actor,stamp,actor_role) VALUES(?,?,?,?,?,?,?,?)',(r['id'],r['version'],kind,j(allv),reason,u['login'],now(),u['role']))
    else:c.execute('INSERT INTO co_requests(entry_id,version,kind,changes,reason,actor,stamp) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],kind,j(allv),reason,u['login'],now()))
    return detail(c,u,r)
def review_request(c,u,r,rid,d):
    exact(d,{'version','action','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);q=c.execute('SELECT * FROM co_requests WHERE id=? AND entry_id=?',(rid,r['id'])).fetchone()
    if not q:fail(404,'Запрос недоступен')
    if u['role']!='kau' or not full_scope(c,u,r) or q['actor']==u['login'] or not may_approve(c,u,r,q['actor']):fail(403,'Самоподтверждение или нет полномочий')
    if q['state']!='pending' or q['version']!=r['version']:fail(409,'Запрос устарел или уже рассмотрен')
    action=d['action']
    if action not in {'confirm','return','reject'}:raise ValueError('Действие')
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if os.environ.get('GUILD_PART13')=='1':
            import exchange13_bridge
            exchange13_bridge.guard_canonical(c,u,r,q)
        v=json.loads(q['changes']);kind=q['kind'];diff={};wf=None
        # Revalidate proposer scope and current revision; only scoped existing active KAU assignments can be accepted.
        a=c.execute('SELECT login,role FROM accounts WHERE login=? AND active=1',(q['actor'],)).fetchone()
        if org.part4() and a:
            a={'login':a['login'],'role':q['actor_role'] or a['role']}
            if not org.policy().has_role(c,a):fail(403,'Полномочия автора истекли')
        if not a or not (capability(c,a,r)['request'] if org.part4() else writable(c,a,r)):fail(403,'Полномочия автора истекли')
        if kind=='archive':
            if r['registry']==5 and link_rows(c,r):fail(409,'Сначала завершите связи с объектом')
            if r['registry']==4:
                for l in link_rows(c,r):
                    obj=raw(c,l['object_id'],5)
                    if not read(c,u,obj):fail(404,'Связанный объект недоступен')
                    c.execute('UPDATE co_links SET ended=?,end_reason=?,end_author=?,version=version+1 WHERE id=?',(now(),reason,u['login'],l['id']))
                    link_event(c,l['id'],l['version']+1,'remove',u['login'],reason)
            wf='archived'
        else:
            if kind=='amendment':v={k:x for k,x in v.items() if k not in {'amendment_number','amendment_date','source'}}
            if kind=='responsible' and not recipient_ok(c,r,v.get('responsible')):fail(403,'Назначение недействительно')
            related_allowed(c,u,r['registry'],v);related_allowed(c,a,r['registry'],v);diff,_=save_fields(c,r,v)
        r=change(c,r,u,reason,diff,wf,editor=False)
    c.execute('UPDATE co_requests SET state=?,reviewer=?,review_reason=?,review_stamp=? WHERE id=?',(state,u['login'],reason,now(),rid));return detail(c,u,r)

def upload(c,u,r,d):
    if not capability(c,u,r)['upload']:fail(403,'Прикрепление недоступно')
    exact(d,{'version','name','mime','content_b64','visibility','reason'});version(r,d);reason=clean_text(d['reason'],'основание',2000,True);name=clean_text(d['name'],'имя файла',120,True);vis=d['visibility'];mime=d['mime'];b=d['content_b64']
    if any(ch in name for ch in '/\\:\r\n\x00') or name in ('.','..'):raise ValueError('Имя файла')
    if vis not in ('internal','member') or u['role']=='member' and vis!='member':fail(403,'Недопустимая область файла')
    if org.part4() and r['registry']==5 and u['role']=='kau' and vis=='member' and not (r['organization'] and org.policy().can_create(c,u,5,org_id=r['organization'])):fail(403,'Нет полномочий выдачи файла члену')
    if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
    content=base64.b64decode(b,validate=True)
    if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
    if mime=='application/pdf' and name.lower().endswith('.pdf'):
        if not content.startswith(b'%PDF-') or b'%%EOF' not in content[-1024:]:raise ValueError('Сигнатура PDF')
    elif mime=='text/plain' and name.lower().endswith('.txt'):
        if any(ord(x)<32 and x not in '\r\n\t' for x in content.decode('utf-8')):raise ValueError('Недопустимый текстовый файл')
    else:raise ValueError('Только TXT/PDF')
    digest=hashlib.sha256(content).hexdigest()
    if c.execute('SELECT 1 FROM co_files WHERE entry_id=? AND name=? AND sha256=? AND visibility=?',(r['id'],name,digest,vis)).fetchone():fail(409,'Файл уже прикреплён')
    member_org=r['organization'] if own(c,u,r) else None
    c.execute('INSERT INTO co_files(entry_id,version,name,mime,size,sha256,visibility,content,actor,stamp,reason,member_org) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['version']+1,name,mime,len(content),digest,vis,content,u['login'],now(),reason,member_org))
    r=change(c,r,u,reason,{'file':{'old':None,'new':{'name':name,'mime':mime,'size':len(content),'visibility':vis,'member_org':member_org}}},editor=r['workflow']!='confirmed');return detail(c,u,r)


def route(path):
    m=re.fullmatch(r'/api/(contracts|objects)(?:/([1-9][0-9]{0,17})(?:/(edit|submit|review|links|changes|files)(?:/([1-9][0-9]{0,17})(/review)?)?)?)?',path)
    if not m:return None
    a,b,k,n,rv=m.groups();return REG[a],int(b) if b else None,k,int(n) if n else None,bool(rv)
def ours(path):return any(path==f'/api/{key}' or path.startswith(f'/api/{key}/') for key in REG)
class ContractListScope:
    """Policy snapshot for trusted list rows inside one read transaction."""
    def __init__(self,c,u,reg,rows):
        self.policy=org.policy().ReadScope(c,u);self.role=u['role']
        self.previous={};self.links={}
        if reg==4:
            self.previous={r['id']:r['organization'] for r in rows}
        else:
            for r in c.execute("SELECT l.object_id,l.contract_id,l.confirmed,m.organization,m.workflow FROM co_links l JOIN entries e ON e.id=l.contract_id AND e.registry=4 JOIN co_meta m ON m.entry_id=l.contract_id WHERE l.ended IS NULL"):
                self.links.setdefault(r['object_id'],[]).append(r)
    def own(self,r):return self.policy.covers_key(r['registry'],r['id'],r['organization'])
    def full_scope(self,r):
        if r['registry']==5 and self.role=='kau':
            return self.own(r) and (bool(r['organization'] and self.policy.can_create(5,r['organization'])) or self.policy.covers_key(5,r['id'],r['organization'],True))
        return self.own(r)
    def previous_allowed(self,id):return id in self.previous and self.policy.covers_key(4,id,self.previous[id])
    def read(self,r):
        if self.own(r):return True
        if self.role not in {'member','kau','apu'} or r['registry']!=5 or r['workflow']!='confirmed':return False
        return any(l['organization'] and l['confirmed'] and l['workflow']=='confirmed' and self.policy.covers_key(5,None,l['organization']) for l in self.links.get(r['id'],()))
    def org_filter(self,r,o):
        if not (self.policy.covers_key(4,None,o) if org.policy().part7() and self.role=='member' else self.policy.covers_organization(o)):return False
        return r['organization']==o or r['registry']==5 and any(l['organization']==o and self.policy.covers_key(4,l['contract_id'],o) for l in self.links.get(r['id'],()))

def list_scope_rows(c,u,reg,org_id=None):
    """Native authorized rows and their policy; caller holds one read snapshot."""
    rows=c.execute('SELECT e.*,m.version,m.workflow,m.quality,m.organization,m.author,m.editor,m.original FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.registry=? ORDER BY e.id',(reg,)).fetchall()
    scope=ContractListScope(c,u,reg,rows) if org.part4() else None
    allowed=[]
    for r in rows:
        if not (scope.read(r) if scope else read(c,u,r)):continue
        if org_id:
            if scope:
                if not scope.org_filter(r,org_id):continue
            elif not org.in_scope(c,u,org_id) or r['organization']!=org_id and (reg==4 or not any(y['organization']==org_id and read(c,u,y) for l in link_rows(c,r) if (y:=raw(c,l['contract_id'],4)))):continue
        allowed.append(r)
    return allowed,scope

def list_projected(c,u,reg,org_id=None,include_options=False,fast_page=None,entry_ids=None):
    """Read and project a registry, reusing one policy snapshot in Part4+.

    The SAVEPOINT pins the SQLite read snapshot until all projections are built.
    Explicit subset projection retains the full policy for previous-contract
    visibility; it never broadens the registry's authorized rows.
    """
    c.execute('SAVEPOINT co_list_read')
    try:
        allowed,scope=list_scope_rows(c,u,reg,org_id)
        if entry_ids is not None:
            wanted=set(entry_ids);allowed=[r for r in allowed if r['id'] in wanted]
        if fast_page is not None:allowed,total=fast_page.raw(allowed)
        result=[(r,projection(c,u,r,scope)) for r in allowed]
        opts=[]
        if include_options:
            if not scope:opts=creator_orgs(c,u,reg)
            elif u['role'] in {'kau','member'}:
                opts=[dict(r) for r in c.execute('SELECT id,title FROM entries WHERE registry=1 ORDER BY id') if scope.policy.can_create(reg,r['id'])]
        return (result,opts,total) if fast_page is not None else (result,opts)
    finally:c.execute('RELEASE co_list_read')

def summary_pending(c,u,rows,reg):
    """Only pending request metadata, same visibility rule as detail().

    Callers provide rows from list_projected in the same read snapshot; no
    history, file metadata, actor text or extra relation data is disclosed.
    """
    by_id={r['id']:r for r in rows};ids=list(by_id);result=[]
    if not ids:return result
    scope=ContractListScope(c,u,reg,rows) if org.part4() else None
    for pos in range(0,len(ids),500):
        chunk=ids[pos:pos+500];ph=','.join('?'*len(chunk))
        for q in c.execute(f"SELECT id,entry_id,kind,actor FROM co_requests WHERE state='pending' AND entry_id IN ({ph}) ORDER BY entry_id,id",chunk):
            if request_visible(c,u,by_id[q['entry_id']],q,scope):
                result.append({'section':'contracts' if reg==4 else 'objects','id':q['id'],'kind':q['kind'],'state':'pending','entry_id':q['entry_id']})
    return result

def summary_linked_object_ids(c,contract_rows):
    """Candidate links for already visible contracts; caller intersects with visible objects."""
    ids=[r['id'] for r in contract_rows];result=set()
    for pos in range(0,len(ids),500):
        chunk=ids[pos:pos+500];ph=','.join('?'*len(chunk))
        result.update(r[0] for r in c.execute(f'SELECT DISTINCT object_id FROM co_links WHERE ended IS NULL AND contract_id IN ({ph})',chunk))
    return result

def summary_counts(c,u,rows,reg):
    """Pending/file counts for authorized rows using the same request policy."""
    by_id={r['id']:r for r in rows};ids=list(by_id);pending=files=0
    scope=ContractListScope(c,u,reg,rows) if rows and org.part4() and u['role'] in {'kau','member'} else None
    for pos in range(0,len(ids),500):
        chunk=ids[pos:pos+500];ph=','.join('?'*len(chunk))
        for q in c.execute(f"SELECT entry_id,actor FROM co_requests WHERE state='pending' AND entry_id IN ({ph})",chunk):
            pending+=bool(request_visible(c,u,by_id[q['entry_id']],q,scope))
        if u['role']=='president':files+=c.execute(f'SELECT count(*) FROM co_files WHERE entry_id IN ({ph})',chunk).fetchone()[0]
    return pending,files if ids and u['role']=='president' else None

def get(c,u,path,query):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    reg,id,action,n,rv=rt
    try:
        u=actor(c,u)
        if id is None:
            q=query.get('q',['']);q=q[0] if isinstance(q,list) and q else q;q=clean_text(q,'поиск').casefold()
            o=query.get('org',['']);o=o[0] if isinstance(o,list) and o else o
            if o: o=intid(int(o))
            from registry_paging import parse
            page=parse(query,'contracts' if reg==4 else 'objects')
            if page is not None and page.fast(q):
                pairs,opts,total=list_projected(c,u,reg,o,include_options=True,fast_page=page)
                result=[d for _,d in pairs]
            else:
                pairs,opts=list_projected(c,u,reg,o,include_options=True)
                result=[d for _,d in pairs if not q or q in j(d).casefold()]
                if page is not None:result,total=page.projected(result)
                else:total=len(result)
            event(c,u,None,'list','ok')
            out={'items':result,'total':total,'can_create':bool(opts),'organizations':opts}
            if page is not None:out.update(page.meta(total))
            return 200,out
        r=row(c,u,id,reg)
        if action is None:event(c,u,id,'detail','ok');return 200,detail(c,u,r)
        if action=='files' and n and not rv:
            f=c.execute('SELECT * FROM co_files WHERE id=? AND entry_id=?',(n,id)).fetchone()
            if not f or not file_allowed(c,u,r,f['visibility'],f['member_org']):fail(404,'Файл недоступен')
            if not payload_intact(f):fail(409,'Нарушена целостность')
            event(c,u,id,'download','ok');return 200,f['content'],f['mime'],f['name']
        fail(404,'Не найдено')
    except Reject as e:event(c,u,id,'get',str(e.status));return e.status,{'error':e.message}
    except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    reg,id,action,n,rv=rt;c.execute('SAVEPOINT co_change')
    try:
        u=actor(c,u)
        if id is None:status,result=create(c,u,reg,d)
        else:
            r=row(c,u,id,reg);status=200
            if action=='changes' and n and rv:result=review_request(c,u,r,n,d)
            elif n or rv or action not in {'edit','submit','review','links','changes','files'}:fail(404,'Не найдено')
            else:result={'edit':edit,'submit':submit,'review':review,'links':links,'changes':propose,'files':upload}[action](c,u,r,d)
        event(c,u,id,action or 'create','ok');c.execute('RELEASE co_change');return status,result
    except (Reject,ValueError,TypeError,sqlite3.IntegrityError,OverflowError,InvalidOperation,binascii.Error) as e:
        c.execute('ROLLBACK TO co_change');c.execute('RELEASE co_change');status=e.status if isinstance(e,Reject) else 400;event(c,u,id,action or 'create',str(status));return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректные данные'}

def seed_demo(c,org_a,org_b,actor_a,actor_b,member_a,member_b):
    """Trusted synthetic fixture: three confirmed contracts, two confirmed objects, shared M:N."""
    def make(reg,title,d,actor):
        old=c.execute("SELECT id FROM entries WHERE registry=? AND json_extract(data,'$.external_id')=?",(reg,d['external_id'])).fetchone()
        if old:return old[0]
        d=normalize(reg,d);validate(c,reg,d,confirm=True);id=insert(c,reg,title,d,actor,'Подготовленная учебная запись','confirmed');content='Вымышленное учебное доказательство'.encode()
        c.execute('INSERT INTO co_files(entry_id,version,name,mime,size,sha256,visibility,content,actor,stamp,reason,member_org) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(id,1,'учебный документ.txt','text/plain',len(content),hashlib.sha256(content).hexdigest(),'member',content,actor,now(),'Учебное подтверждение',d['organization']));return id
    for id in (org_a,org_b):
        if not valid_org(c,id):raise ValueError('Учебная организация')
    objects=[make(5,'Учебный общий объект',{'organization':org_a,'source':'Учебный источник','external_id':'PART3-DEMO-O1','address':'Учебный адрес 1','region':'Учебный регион','work_type':'Ремонт'},actor_a),make(5,'Учебный второй объект',{'organization':org_a,'source':'Учебный источник','external_id':'PART3-DEMO-O2','address':'Учебный адрес 2','region':'Учебный регион','work_type':'Строительство'},actor_a)]
    contracts=[]
    for i,(id,a) in enumerate(((org_a,actor_a),(org_a,actor_a),(org_b,actor_b)),1):
        contracts.append(make(4,f'Учебный договор {i}',{'organization':id,'source':'Учебный источник','external_id':f'PART3-DEMO-C{i}','number':f'Учебный-{i}','date':'2027-01-01','subject':f'Учебные работы {i}','customer':'Учебный заказчик','price':str(1000*i),'currency':'RUB','start':'2027-01-01','end':'2027-06-01'},a))
    for ci,oi in ((0,0),(1,0),(0,1),(2,0)):
        c.execute('INSERT OR IGNORE INTO co_links(contract_id,object_id,started,author,reason,confirmed) SELECT ?,?,?,?,?,1 WHERE NOT EXISTS(SELECT 1 FROM co_links WHERE contract_id=? AND object_id=?)',(contracts[ci],objects[oi],now(),actor_a if ci<2 else actor_b,'Подготовленная учебная связь',contracts[ci],objects[oi]))
    c.execute("INSERT OR IGNORE INTO co_link_history(link_id,version,action,actor,stamp,reason) SELECT id,1,'confirm',author,started,reason FROM co_links WHERE confirmed=1")
    return {'contracts':contracts,'objects':objects}
