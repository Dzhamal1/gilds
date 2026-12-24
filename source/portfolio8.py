"""Part 8 verified portfolio extensions. No external I/O, no legal determinations.

Canonical contract/object IDs and workflows remain in contracts.py. The independent
portfolio revision is a CAS over proposals and proof, anchored to co_meta.version.
Only full scoped KAU or President can read the new business facts; derived shared
object access never expands to its private documents, checklist, or procurement.
"""
import datetime,json,os,re,sqlite3,unicodedata
from decimal import Decimal,InvalidOperation
import app,contracts as co,organization as org
from organization import Reject,fail,now,j,clean_text

BASE='/api/portfolio8'
REG={'contracts':4,'objects':5}
COMMON={'source','external_id','observed_at','evidence'}
QUALITY={'confirmed','unknown','missing','conflict'}
BOOL_FIELDS={'claims','lawsuits','rnp','bankruptcy','kf_threat','kf_odo'}
MONEY_FIELDS={'obligations','limit'}
CONTRACT_FIELDS={'procurement_number','ikz','regime','volume','original_volume','stages','treasury','security','acceptance','execution','termination'}|BOOL_FIELDS|MONEY_FIELDS
OBJECT_FIELDS={'schedule','psd','estimate','pos','ppr','technical','journal','monthly_report'}
FIELD_NAMES={4:CONTRACT_FIELDS,5:OBJECT_FIELDS}
CHECK_ITEMS=('psd','estimate','pos','ppr','schedule','technical','nrs','laboratory','journal','monthly_report')
CHECK_STATES={'available','missing','unknown','conflict','not_applicable'}
LINK_TYPES={4:{'customer','technical_customer','contractor','subcontractor','nrs','laboratory'},5:{'customer','technical_customer','developer','contractor','subcontractor','nrs','laboratory'}}
PARTY_TYPES={'organization','specialist','laboratory'}
SINGLE={'customer','technical_customer','developer'}
CHUNK=500


def init():
    """Idempotent additive migration; conflicting legacy identity keys stop migration."""
    co.init()
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS co_unique_keys(registry INTEGER NOT NULL,kind TEXT NOT NULL,k1 TEXT NOT NULL,k2 TEXT NOT NULL,entry_id INTEGER NOT NULL REFERENCES entries(id),PRIMARY KEY(registry,kind,k1,k2));
        CREATE INDEX IF NOT EXISTS co_unique_entry ON co_unique_keys(entry_id);
        CREATE TABLE IF NOT EXISTS p8_cards(entry_id INTEGER PRIMARY KEY REFERENCES entries(id),version INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS p8_requests(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,base_version INTEGER NOT NULL,kind TEXT NOT NULL,changes TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,review_stamp TEXT,applied_version INTEGER);
        CREATE INDEX IF NOT EXISTS p8_requests_card ON p8_requests(entry_id,id);
        CREATE UNIQUE INDEX IF NOT EXISTS p8_request_dup ON p8_requests(entry_id,version,base_version,kind,changes) WHERE state='pending';
        CREATE TABLE IF NOT EXISTS p8_facts(entry_id INTEGER NOT NULL REFERENCES entries(id),field TEXT NOT NULL,value TEXT NOT NULL,quality TEXT NOT NULL,source TEXT,external_id TEXT,observed_at TEXT,evidence TEXT,version INTEGER NOT NULL,base_version INTEGER NOT NULL,confirmed_at TEXT NOT NULL,request_id INTEGER NOT NULL REFERENCES p8_requests(id),PRIMARY KEY(entry_id,field));
        CREATE TABLE IF NOT EXISTS p8_fact_history(entry_id INTEGER NOT NULL REFERENCES entries(id),field TEXT NOT NULL,version INTEGER NOT NULL,base_version INTEGER NOT NULL,value TEXT NOT NULL,quality TEXT NOT NULL,source TEXT,external_id TEXT,observed_at TEXT,evidence TEXT,confirmed_at TEXT NOT NULL,request_id INTEGER NOT NULL REFERENCES p8_requests(id),PRIMARY KEY(entry_id,field,version));
        CREATE TABLE IF NOT EXISTS p8_parties(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),registry INTEGER NOT NULL,title TEXT NOT NULL,name_key TEXT NOT NULL,kind TEXT NOT NULL,inn TEXT,registry_number TEXT,source TEXT NOT NULL,source_key TEXT NOT NULL,external_id TEXT NOT NULL,reason TEXT NOT NULL,evidence TEXT NOT NULL,actor TEXT NOT NULL,created_at TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,verified_at TEXT,UNIQUE(source_key,external_id));
        CREATE INDEX IF NOT EXISTS p8_party_name ON p8_parties(name_key);
        CREATE INDEX IF NOT EXISTS p8_party_anchor ON p8_parties(entry_id);
        CREATE TABLE IF NOT EXISTS p8_party_requests(id INTEGER PRIMARY KEY,party_id INTEGER NOT NULL REFERENCES p8_parties(id),version INTEGER NOT NULL,changes TEXT NOT NULL,reason TEXT NOT NULL,evidence TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,review_stamp TEXT);
        CREATE INDEX IF NOT EXISTS p8_party_requests_card ON p8_party_requests(party_id,id);
        CREATE UNIQUE INDEX IF NOT EXISTS p8_party_request_dup ON p8_party_requests(party_id,version,changes) WHERE state='pending';
        CREATE TABLE IF NOT EXISTS p8_party_events(id INTEGER PRIMARY KEY,party_id INTEGER NOT NULL REFERENCES p8_parties(id),version INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,action TEXT NOT NULL,reason TEXT NOT NULL,changes TEXT NOT NULL DEFAULT '{}',UNIQUE(party_id,version));
        CREATE TABLE IF NOT EXISTS p8_party_links(id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES entries(id),party_id INTEGER NOT NULL REFERENCES p8_parties(id),relation_type TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,card_version INTEGER NOT NULL,started TEXT NOT NULL,ended TEXT,source TEXT NOT NULL,external_id TEXT NOT NULL,observed_at TEXT NOT NULL,evidence TEXT NOT NULL,request_id INTEGER NOT NULL REFERENCES p8_requests(id),end_request_id INTEGER REFERENCES p8_requests(id));
        CREATE UNIQUE INDEX IF NOT EXISTS p8_party_live ON p8_party_links(entry_id,party_id,relation_type) WHERE ended IS NULL;
        CREATE INDEX IF NOT EXISTS p8_party_link_card ON p8_party_links(entry_id,id);
        CREATE INDEX IF NOT EXISTS p8_party_link_party ON p8_party_links(party_id,entry_id);
        CREATE TABLE IF NOT EXISTS p8_repeats(entry_id INTEGER PRIMARY KEY REFERENCES entries(id),previous_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,current_procurement TEXT NOT NULL,previous_procurement TEXT NOT NULL,source TEXT NOT NULL,external_id TEXT NOT NULL,observed_at TEXT NOT NULL,evidence TEXT NOT NULL,confirmed_at TEXT NOT NULL,request_id INTEGER NOT NULL REFERENCES p8_requests(id));
        CREATE TABLE IF NOT EXISTS p8_checklists(entry_id INTEGER NOT NULL REFERENCES entries(id),version INTEGER NOT NULL,template_version INTEGER NOT NULL,items TEXT NOT NULL,stamp TEXT NOT NULL,request_id INTEGER NOT NULL REFERENCES p8_requests(id),PRIMARY KEY(entry_id,version));
        CREATE TABLE IF NOT EXISTS p8_events(id INTEGER PRIMARY KEY,entry_id INTEGER,actor TEXT NOT NULL,role TEXT NOT NULL,action TEXT NOT NULL,stamp TEXT NOT NULL,result TEXT NOT NULL);
        ''')
        if 'changes' not in {x['name'] for x in c.execute('PRAGMA table_info(p8_party_events)')}:c.execute("ALTER TABLE p8_party_events ADD COLUMN changes TEXT NOT NULL DEFAULT '{}'")
        # Rebuild from every existing record at start: migrating duplicate historical
        # identity keys is a visible consistency error, not a silent arbitrary merge.
        rows=c.execute('SELECT e.*,m.version,m.workflow,m.quality,m.organization,m.author,m.editor,m.original FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.registry IN (4,5) ORDER BY e.id').fetchall()
        c.execute('DELETE FROM co_unique_keys')
        try:
            for r in rows:index_write(c,r['id'],r['registry'],co.data(r))
        except sqlite3.IntegrityError:
            fail(409,'Конфликт устойчивых ключей исходного реестра; требуется ручная сверка')


def source_key(v):return v.strip().casefold()
def name_key(v):return ' '.join(unicodedata.normalize('NFKC',v).casefold().split())
def keys(reg,d):
    s=source_key(d.get('source') or '')
    if d.get('external_id'):yield (reg,'external',s,str(d['external_id']))
    if reg==4:
        if d.get('eis_id'):yield (reg,'eis','',str(d['eis_id']))
        if d.get('organization') is not None and d.get('number') and d.get('date'):
            yield (reg,'contract',str(d['organization']),j([str(d[k]).strip().casefold() for k in ('number','date')]))
    elif d.get('object_code'):yield (reg,'object',s,str(d['object_code']))

def index_validate(c,reg,d,exclude=0):
    for key in keys(reg,d):
        if c.execute('SELECT 1 FROM co_unique_keys WHERE registry=? AND kind=? AND k1=? AND k2=? AND entry_id<>?',(*key,exclude)).fetchone():
            fail(409,'Дубликат договора' if key[1]=='contract' else 'Возможный дубль объекта; необходима сверка' if key[1]=='object' else 'Дубликат записи источника')

def index_write(c,id,reg,d):
    c.execute('DELETE FROM co_unique_keys WHERE entry_id=?',(id,))
    c.executemany('INSERT INTO co_unique_keys(registry,kind,k1,k2,entry_id) VALUES(?,?,?,?,?)',[(*key,id) for key in keys(reg,d)])


def exact(d,k):co.exact(d,k)
def ident(v):return co.intid(v)
def text(v,k,limit=500):return clean_text(v,k,limit,True)
def enum(v,allowed):
    if not isinstance(v,str) or v not in allowed:raise ValueError('Недопустимое значение')
    return v

def decimal_amount(value,places=6):
    if type(value) not in (str,int):raise ValueError('Точное число передаётся строкой или целым')
    try:
        n=Decimal(str(value));unit=Decimal(1).scaleb(-places)
        if not n.is_finite() or n<0 or n>Decimal('1000000000000000') or n!=n.quantize(unit):raise ValueError('Некорректное число')
    except InvalidOperation:raise ValueError('Некорректное число') from None
    if not n:return '0'
    return format(n.normalize(),'f')

def volume(value):
    exact(value,{'amount','unit'});return {'amount':decimal_amount(value['amount']),'unit':unicodedata.normalize('NFC',text(value['unit'],'единица',40))}

def stage_list(value):
    if not isinstance(value,list) or not 1<=len(value)<=100:raise ValueError('Проверяемый график: 1–100 этапов')
    out=[];seen=set()
    for item in value:
        if not isinstance(item,dict) or not {'key','title','start','end'}<=set(item) or set(item)-{'key','title','start','end','volume'}:raise ValueError('Поля этапа')
        v={'key':text(item['key'],'ключ этапа',100),'title':text(item['title'],'название этапа'),'start':co.clean_date(item['start'],'начало'),'end':co.clean_date(item['end'],'окончание')}
        if v['key'] in seen or v['start']>v['end']:raise ValueError('Повтор или даты этапа')
        seen.add(v['key']);
        if 'volume' in item:v['volume']=volume(item['volume'])
        out.append(v)
    return out

def value_for(field,v):
    if field in BOOL_FIELDS:
        if type(v) is not bool:raise ValueError('Требуется подтверждённое Да/Нет')
        return v
    if field in MONEY_FIELDS:
        if type(v) not in (str,int):raise ValueError('Точная сумма передаётся строкой или целым')
        return co.money(v,field)
    if field in {'volume','original_volume'}:return volume(v)
    if field in {'stages','schedule'}:return stage_list(v)
    if field=='regime':return enum(v,{'44fz','223fz','mkd','other'})
    if field=='ikz':
        v=text(v,'ИКЗ',64)
        if not re.fullmatch(r'[0-9]+',v):raise ValueError('ИКЗ: цифры')
        return v
    return text(v,field,2000)

def proof(d,optional=False):
    if optional and all(d.get(k) in (None,'') for k in COMMON):return {k:None for k in COMMON}
    return {'source':text(d['source'],'источник'),'external_id':text(d['external_id'],'ключ источника',200),'observed_at':co.clean_date(d['observed_at'],'дата проверки'),'evidence':text(d['evidence'],'доказательство',2000)}

def fact(field,d):
    exact(d,COMMON|{'value','quality'});q=enum(d['quality'],QUALITY);v=d['value'];p=proof(d,q=='unknown')
    if q=='confirmed':v=value_for(field,v)
    elif v is not None:raise ValueError('Непроверенное значение не считается фактом; укажите null')
    return p|{'quality':q,'value':v}

def checklist(changes):
    exact(changes,{'template_version','items'})
    if type(changes['template_version']) is not int or changes['template_version']!=1:raise ValueError('Неизвестная версия чек-листа')
    items=changes['items']
    if not isinstance(items,dict) or not items or set(items)-set(CHECK_ITEMS):raise ValueError('Пункты чек-листа')
    out={k:{'state':'unknown',**{x:None for x in COMMON}} for k in CHECK_ITEMS}
    for k,item in items.items():
        exact(item,COMMON|{'state'});state=enum(item['state'],CHECK_STATES);out[k]=proof(item,state=='unknown')|{'state':state}
    return {'template_version':1,'items':out}

def business_actor(c,u):
    u=org.actor(c,u)
    if u['role'] not in {'president','kau'}:fail(403,'Портфель КАУ недоступен')
    return u

def permitted(c,u,r,scope=None):
    return bool(r and u['role'] in {'president','kau'} and (scope.read(r) and scope.full_scope(r) if scope else co.read(c,u,r) and co.full_scope(c,u,r)))

def card(c,u,id,reg=None):
    if reg is None:
        x=c.execute('SELECT registry FROM entries WHERE id=? AND registry IN (4,5)',(id,)).fetchone();reg=x['registry'] if x else None
    r=co.raw(c,id,reg) if reg in (4,5) else None
    if not permitted(c,u,r):fail(404,'Карточка недоступна')
    return r

def can_propose(c,u,r):return u['role']=='kau' and r['workflow']=='confirmed' and r['quality']=='подтверждено' and permitted(c,u,r) and co.capability(c,u,r)['request']
def can_review(c,u,r,author):return can_propose(c,u,r) and co.may_approve(c,u,r,author)
def version(c,id):
    x=c.execute('SELECT version FROM p8_cards WHERE entry_id=?',(id,)).fetchone();return x['version'] if x else 0

def check_version(c,r,d):
    if type(d.get('version')) is not int or type(d.get('base_version')) is not int:raise ValueError('Укажите версии карточек')
    if d['version']!=version(c,r['id']) or d['base_version']!=r['version']:fail(409,'Устаревшая версия; обновите карточку')

def bump(c,r,v):
    c.execute('INSERT OR IGNORE INTO p8_cards(entry_id,version) VALUES(?,0)',(r['id'],))
    if c.execute('UPDATE p8_cards SET version=version+1 WHERE entry_id=? AND version=?',(r['id'],v)).rowcount!=1:fail(409,'Устаревшая версия')
    return v+1

def event(c,u,id,action,result):
    if u is not None:c.execute('INSERT INTO p8_events(entry_id,actor,role,action,stamp,result) VALUES(?,?,?,?,?,?)',(id,u['login'],u['role'],action,now(),str(result)))

def batches(items):
    items=list(items)
    for i in range(0,len(items),CHUNK):yield items[i:i+CHUNK]

def placeholders(items):return ','.join('?'*len(items))
def fact_row(r):
    return {k:r[k] for k in ('quality','source','external_id','observed_at','evidence','version','base_version','confirmed_at','request_id')}|{'value':json.loads(r['value'])}

def is_confirmed(item):return bool(item and item.get('quality')=='confirmed')

def _scoped_rows(c,u,reg,org_id=None):
    pairs,_=co.list_projected(c,u,reg,org_id);rows=[r for r,d in pairs];scope=co.ContractListScope(c,u,reg,rows) if org.part4() else None
    return [(r,d) for r,d in pairs if permitted(c,u,r,scope)]

def _facts_for_many(c,u,reg,entry_ids=None):
    if u['role'] not in {'president','kau'} or reg not in (4,5):return []
    rows=_scoped_rows(c,u,reg);all_by_id={r['id']:(r,d) for r,d in rows}
    wanted=set(entry_ids) if entry_ids is not None else set(all_by_id);ids=set(all_by_id)&wanted
    prev_ids={d['data'].get('previous_contract') for r,d in rows if r['id'] in ids and reg==4};fetch_ids=ids|(set(all_by_id)&prev_ids)
    facts={};versions={};repeats={}
    for group in batches(fetch_ids):
        ph=placeholders(group)
        for r in c.execute(f'SELECT * FROM p8_facts WHERE entry_id IN ({ph})',group):facts.setdefault(r['entry_id'],{})[r['field']]=fact_row(r)
        versions.update({r['entry_id']:r['version'] for r in c.execute(f'SELECT * FROM p8_cards WHERE entry_id IN ({ph})',group)})
        if reg==4:repeats.update({r['entry_id']:r for r in c.execute(f'SELECT * FROM p8_repeats WHERE entry_id IN ({ph})',group)})
    out=[]
    for r,d in rows:
        id=r['id']
        if id not in ids:continue
        core=d['data'] if r['workflow'] in {'confirmed','archived'} and r['quality']=='подтверждено' else {}
        fs=facts.get(id,{}) if core else {};repeat=None;q=repeats.get(id)
        if q and core and q['previous_id']==core.get('previous_contract') and q['previous_id'] in all_by_id:
            prev=all_by_id[q['previous_id']][0];a=fs.get('procurement_number');b=facts.get(q['previous_id'],{}).get('procurement_number')
            if prev['workflow'] in {'confirmed','archived'} and prev['quality']=='подтверждено' and is_confirmed(a) and is_confirmed(b) and a['value']==q['current_procurement'] and b['value']==q['previous_procurement']:
                repeat={k:q[k] for k in ('previous_id','version','source','external_id','observed_at','evidence','confirmed_at','request_id')}|{'quality':'confirmed'}
        out.append({'id':id,'registry':reg,'title':d['title'],'organization':d['data'].get('organization'),'workflow':r['workflow'],'quality':r['quality'],'base_version':r['version'],'version':versions.get(id,0),'core':core,'facts':fs,'repeat':repeat})
    return out

def facts_for_many(c,u,reg,entry_ids=None):
    """Trusted risk/UI adapter, scoped snapshot and fixed batched queries, no hidden raw JSON."""
    try:u=business_actor(c,u)
    except Reject:return []
    c.execute('SAVEPOINT p8_read')
    try:return _facts_for_many(c,u,reg,entry_ids)
    finally:c.execute('RELEASE p8_read')

def facts_for(c,u,reg,entry_id):
    try:u=business_actor(c,u)
    except Reject:return None
    if reg not in (4,5):return None
    c.execute('SAVEPOINT p8_single')
    try:
        r=co.raw(c,entry_id,reg)
        if not permitted(c,u,r):return None
        d=co.projection(c,u,r);core=d['data'] if r['workflow'] in {'confirmed','archived'} and r['quality']=='подтверждено' else {}
        fs={x['field']:fact_row(x) for x in c.execute('SELECT * FROM p8_facts WHERE entry_id=?',(entry_id,))} if core else {};repeat=None
        if reg==4 and core:
            q=c.execute('SELECT * FROM p8_repeats WHERE entry_id=?',(entry_id,)).fetchone()
            if q and core.get('previous_contract')==q['previous_id']:
                prev=co.raw(c,q['previous_id'],4);a=fs.get('procurement_number')
                b=c.execute("SELECT * FROM p8_facts WHERE entry_id=? AND field='procurement_number'",(q['previous_id'],)).fetchone() if permitted(c,u,prev) else None
                if b and prev['workflow'] in {'confirmed','archived'} and prev['quality']=='подтверждено' and is_confirmed(a) and b['quality']=='confirmed' and a['value']==q['current_procurement'] and json.loads(b['value'])==q['previous_procurement']:
                    repeat={k:q[k] for k in ('previous_id','version','source','external_id','observed_at','evidence','confirmed_at','request_id')}|{'quality':'confirmed'}
        return {'id':entry_id,'registry':reg,'title':d['title'],'organization':d['data'].get('organization'),'workflow':r['workflow'],'quality':r['quality'],'base_version':r['version'],'version':version(c,entry_id),'core':core,'facts':fs,'repeat':repeat}
    finally:c.execute('RELEASE p8_single')


def party_raw(c,id):return c.execute('SELECT * FROM p8_parties WHERE id=?',(id,)).fetchone()
def party_access(c,u,p,anchored=False):
    if not p:return False
    if permitted(c,u,co.raw(c,p['entry_id'],p['registry'])):return True
    if anchored or p['state']!='confirmed':return False
    for a in c.execute('SELECT l.entry_id,e.registry FROM p8_party_links l JOIN entries e ON e.id=l.entry_id WHERE l.party_id=? AND l.ended IS NULL',(p['id'],)):
        if permitted(c,u,co.raw(c,a['entry_id'],a['registry'])):return True
    return False

def party_projection(c,u,p,full=None):
    full=party_access(c,u,p,True) if full is None else full
    d={k:p[k] for k in ('id','title','kind','inn','registry_number','state','version','verified_at')}
    if full:d.update({k:p[k] for k in ('entry_id','source','external_id','reason','evidence','actor','created_at','reviewer','review_reason')})
    d['can_review']=bool(full and p['state']=='pending' and can_review(c,u,co.raw(c,p['entry_id'],p['registry']),p['actor']))
    return d

def party_get(c,u,id):
    p=party_raw(c,id)
    if not party_access(c,u,p):fail(404,'Сторона недоступна')
    out=party_projection(c,u,p)
    if party_access(c,u,p,True):
        r=card(c,u,p['entry_id'],p['registry']);out['history']=[dict(x)|{'changes':json.loads(x['changes'])} for x in c.execute('SELECT * FROM p8_party_events WHERE party_id=? ORDER BY version',(id,))]
        out['requests']=[party_request(c,u,p,r,x) for x in c.execute('SELECT * FROM p8_party_requests WHERE party_id=? ORDER BY id DESC',(id,))]
        out['can_propose']=bool(p['state']=='confirmed' and can_propose(c,u,r));out['can_revise']=bool(p['state']=='returned' and can_propose(c,u,r) and p['actor']==u['login'])
        candidates=_party_list(c,u,p['name_key'],200,0)['items'];out['name_candidates']=[{k:x[k] for k in ('id','title','inn','state')} for x in candidates if x['id']!=id and name_key(x['title'])==p['name_key']][:20]
    return out

def party_create(c,u,d):
    required={'entry_id','title','inn','source','external_id','reason','evidence'}
    if not isinstance(d,dict) or not required<=set(d) or set(d)-required-{'kind','registry_number'}:raise ValueError('Поля стороны')
    r=card(c,u,ident(d['entry_id']))
    if not can_propose(c,u,r):fail(403,'Создание стороны недоступно')
    kind=enum(d.get('kind','organization'),PARTY_TYPES);title=text(d['title'],'наименование');inn=d['inn'];rn=d.get('registry_number')
    if inn is not None:
        inn=text(inn,'ИНН',12)
        if not re.fullmatch(r'[0-9]{10}|[0-9]{12}',inn):raise ValueError('ИНН: 10 или 12 цифр')
    if kind=='organization' and not inn:raise ValueError('ИНН организации обязателен')
    if rn is not None:rn=text(rn,'реестровый номер',200)
    if kind in {'specialist','laboratory'} and not rn:raise ValueError('Реестровый номер обязателен')
    source=text(d['source'],'источник');ext=text(d['external_id'],'устойчивый ключ',200);reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000)
    if c.execute('SELECT 1 FROM p8_parties WHERE source_key=? AND external_id=?',(source_key(source),ext)).fetchone():fail(409,'Такой ключ источника уже существует; необходима сверка')
    pid=c.execute('INSERT INTO p8_parties(entry_id,registry,title,name_key,kind,inn,registry_number,source,source_key,external_id,reason,evidence,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['registry'],title,name_key(title),kind,inn,rn,source,source_key(source),ext,reason,evidence,u['login'],now())).lastrowid
    initial={'title':title,'kind':kind,'inn':inn,'registry_number':rn,'source':source,'external_id':ext,'evidence':evidence,'reason':reason};c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,1,?,?,?,?,?)',(pid,u['login'],now(),'create',reason,j({k:{'old':None,'new':x} for k,x in initial.items()})));return party_get(c,u,pid)

def party_review(c,u,id,d):
    exact(d,{'version','action','reason'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry']);reason=text(d['reason'],'основание',2000);action=enum(d['action'],{'confirm','return','reject'})
    if not can_review(c,u,r,p['actor']):fail(403,'Нет независимого полномочия')
    if type(d['version']) is not int or d['version']!=p['version'] or p['state']!='pending':fail(409,'Устаревшая сторона')
    author={'login':p['actor'],'role':'kau'}
    if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action];stamp=now()
    if c.execute('UPDATE p8_parties SET state=?,version=version+1,reviewer=?,review_reason=?,verified_at=? WHERE id=? AND version=?',(state,u['login'],reason,stamp if action=='confirm' else None,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
    c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason) VALUES(?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,action,reason));return party_get(c,u,id)

def party_changes(p,d):
    if not isinstance(d,dict) or not d or set(d)-{'title','inn','registry_number'}:raise ValueError('Допустимы только название и реквизиты; устойчивый ключ не заменяется')
    changes={}
    if 'title' in d:changes['title']=text(d['title'],'наименование')
    if 'inn' in d:
        v=d['inn'];v=text(v,'ИНН',12) if v is not None else None
        if p['kind']=='organization' and not v or v is not None and not re.fullmatch(r'[0-9]{10}|[0-9]{12}',v):raise ValueError('ИНН: 10 или 12 цифр')
        changes['inn']=v
    if 'registry_number' in d:
        v=text(d['registry_number'],'реестровый номер',200) if d['registry_number'] is not None else None
        if p['kind'] in {'specialist','laboratory'} and not v:raise ValueError('Реестровый номер обязателен')
        changes['registry_number']=v
    return {k:v for k,v in changes.items() if p[k]!=v}

def party_request(c,u,p,r,q):
    return {k:q[k] for k in ('id','version','reason','evidence','actor','stamp','state','reviewer','review_reason','review_stamp')}|{'changes':json.loads(q['changes']),'can_review':q['state']=='pending' and p['version']==q['version'] and can_review(c,u,r,q['actor'])}

def party_propose(c,u,id,d):
    exact(d,{'version','changes','reason','evidence'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry'])
    if not can_propose(c,u,r) or p['state']!='confirmed':fail(403,'Изменения стороны недоступны')
    if type(d['version']) is not int or d['version']!=p['version']:fail(409,'Устаревшая версия стороны')
    changes=party_changes(p,d['changes']);reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000)
    if not changes:raise ValueError('Нет изменений')
    rid=c.execute('INSERT INTO p8_party_requests(party_id,version,changes,reason,evidence,actor,stamp) VALUES(?,?,?,?,?,?,?)',(id,p['version'],j(changes),reason,evidence,u['login'],now())).lastrowid
    return party_request(c,u,p,r,c.execute('SELECT * FROM p8_party_requests WHERE id=?',(rid,)).fetchone())

def party_revision(c,u,id,d):
    exact(d,{'version','changes','reason','evidence'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry'])
    if not can_propose(c,u,r) or p['state']!='returned' or p['actor']!=u['login']:fail(403,'Доработка стороны недоступна')
    if type(d['version']) is not int or d['version']!=p['version']:fail(409,'Устаревшая версия стороны')
    changes=party_changes(p,d['changes']) if d['changes']!={} else {};reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000);stamp=now()
    v=dict(p)|changes
    if c.execute("UPDATE p8_parties SET title=?,name_key=?,inn=?,registry_number=?,reason=?,evidence=?,state='pending',version=version+1,reviewer=NULL,review_reason=NULL WHERE id=? AND version=?",(v['title'],name_key(v['title']),v['inn'],v['registry_number'],reason,evidence,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
    c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,'revise',reason,j({k:{'old':p[k],'new':x} for k,x in (changes|{'evidence':evidence,'reason':reason}).items()})));return party_get(c,u,id)

def party_review_change(c,u,id,rid,d):
    exact(d,{'version','action','reason'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry']);q=c.execute('SELECT * FROM p8_party_requests WHERE id=? AND party_id=?',(rid,id)).fetchone()
    if not q:fail(404,'Предложение недоступно')
    if not can_review(c,u,r,q['actor']):fail(403,'Нет независимого полномочия')
    if type(d['version']) is not int or d['version']!=p['version'] or q['state']!='pending' or p['state']!='confirmed':fail(409,'Устаревшая версия')
    action=enum(d['action'],{'confirm','return','reject'});reason=text(d['reason'],'основание',2000);stamp=now();state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if q['version']!=p['version']:fail(409,'Предложение устарело')
        author={'login':q['actor'],'role':'kau'}
        if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
        changes=party_changes(p,json.loads(q['changes']));v=dict(p)|changes
        if not changes:fail(409,'Изменения уже применены')
        if c.execute('UPDATE p8_parties SET title=?,name_key=?,inn=?,registry_number=?,evidence=?,reason=?,version=version+1,reviewer=?,review_reason=?,verified_at=? WHERE id=? AND version=?',(v['title'],name_key(v['title']),v['inn'],v['registry_number'],q['evidence'],q['reason'],u['login'],reason,stamp,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
        c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,'confirm_change',reason,j({k:{'old':p[k],'new':x} for k,x in (changes|{'evidence':q['evidence'],'reason':q['reason']}).items()})))
    if c.execute("UPDATE p8_party_requests SET state=?,reviewer=?,review_reason=?,review_stamp=? WHERE id=? AND state='pending'",(state,u['login'],reason,stamp,rid)).rowcount!=1:fail(409,'Предложение устарело')
    return party_get(c,u,id)

def _party_list(c,u,q,limit,offset):
    # Batch authorization on source cards and active links. Do not query each party's anchor separately.
    full={r['id']:r for reg in (4,5) for r,_ in _scoped_rows(c,u,reg)};via=set()
    for group in batches(full):
        via.update(r['party_id'] for r in c.execute(f'SELECT DISTINCT party_id FROM p8_party_links WHERE ended IS NULL AND entry_id IN ({placeholders(group)})',group))
    result=[]
    for p in c.execute('SELECT * FROM p8_parties ORDER BY name_key,id'):
        owned=p['entry_id'] in full
        if not owned and (p['state']!='confirmed' or p['id'] not in via):continue
        fields=[p['title'],p['inn'],p['registry_number']]+([p['source'],p['external_id']] if owned else [])
        if q and not any(q in name_key(str(x)) for x in fields if x is not None):continue
        d={k:p[k] for k in ('id','title','kind','inn','registry_number','state','version','verified_at')}
        if owned:d.update({k:p[k] for k in ('entry_id','source','external_id')})
        result.append(d)
    return {'items':result[offset:offset+limit],'total':len(result),'limit':limit,'offset':offset}


def repeat_validate(c,u,r,prev_id):
    if r['registry']!=4:raise ValueError('Повторная закупка относится к договору')
    p=card(c,u,ident(prev_id),4)
    if p['id']==r['id'] or p['workflow'] not in {'confirmed','archived'} or p['quality']!='подтверждено' or p['organization']!=r['organization']:fail(409,'Недопустимая цепочка повторной закупки')
    vals={x['entry_id']:fact_row(x) for x in c.execute("SELECT * FROM p8_facts WHERE entry_id IN (?,?) AND field='procurement_number'",(r['id'],p['id']))}
    a,b=vals.get(r['id']),vals.get(p['id'])
    if not is_confirmed(a) or not is_confirmed(b) or a['value']==b['value']:fail(409,'Нужны разные подтверждённые номера закупок')
    try:co.validate(c,4,co.data(r)|{'previous_contract':p['id']},r['id'],True)
    except ValueError:fail(409,'Недопустимая цепочка повторной закупки')
    return a['value'],b['value']

def link_validate(c,u,r,changes):
    relation=enum(changes['relation_type'],LINK_TYPES[r['registry']]);action=enum(changes['action'],{'link','unlink'});pid=ident(changes['party_id']);p=party_raw(c,pid)
    if not party_access(c,u,p):fail(404,'Сторона недоступна')
    if p['state']!='confirmed':fail(409,'Сторона не подтверждена')
    if relation=='nrs' and p['kind']!='specialist' or relation=='laboratory' and p['kind']!='laboratory' or relation not in {'nrs','laboratory'} and p['kind']!='organization':raise ValueError('Тип стороны не соответствует связи')
    old=c.execute('SELECT * FROM p8_party_links WHERE entry_id=? AND party_id=? AND relation_type=? AND ended IS NULL',(r['id'],pid,relation)).fetchone()
    if action=='link':
        if old or relation in SINGLE and c.execute('SELECT 1 FROM p8_party_links WHERE entry_id=? AND relation_type=? AND ended IS NULL',(r['id'],relation)).fetchone():fail(409,'Активная связь уже существует')
    elif not old:fail(409,'Активная связь отсутствует')
    return old

def normalized_changes(c,u,r,kind,d):
    if kind=='facts':
        if not isinstance(d,dict) or not d or set(d)-FIELD_NAMES[r['registry']]:raise ValueError('Неизвестные поля факта')
        return {k:fact(k,v) for k,v in d.items()}
    if kind=='checklist':
        if r['registry']!=5:raise ValueError('Чек-лист относится к объекту')
        return checklist(d)
    if kind=='party_link':
        exact(d,COMMON|{'party_id','relation_type','action'});link_validate(c,u,r,d);return proof(d)|{k:d[k] for k in ('party_id','relation_type','action')}
    if kind=='repeat':
        exact(d,COMMON|{'previous_id'});repeat_validate(c,u,r,d['previous_id']);return proof(d)|{'previous_id':ident(d['previous_id'])}
    raise ValueError('Вид предложения')

def propose(c,u,r,d):
    if not can_propose(c,u,r):fail(403,'Изменения доступны только в подтверждённой карточке КАУ')
    exact(d,{'version','base_version','kind','changes','reason'});check_version(c,r,d);reason=text(d['reason'],'основание',2000);kind=enum(d['kind'],{'facts','party_link','repeat','checklist'});changes=normalized_changes(c,u,r,kind,d['changes']);blob=j(changes)
    if c.execute("SELECT 1 FROM p8_requests WHERE entry_id=? AND version=? AND base_version=? AND kind=? AND changes=? AND state='pending'",(r['id'],d['version'],d['base_version'],kind,blob)).fetchone():fail(409,'Предложение уже ожидает рассмотрения')
    rid=c.execute('INSERT INTO p8_requests(entry_id,version,base_version,kind,changes,reason,actor,stamp) VALUES(?,?,?,?,?,?,?,?)',(r['id'],d['version'],d['base_version'],kind,blob,reason,u['login'],now())).lastrowid
    return request_projection(c,u,r,c.execute('SELECT * FROM p8_requests WHERE id=?',(rid,)).fetchone())

def request_projection(c,u,r,q):
    changes=json.loads(q['changes'])
    if q['kind']=='repeat' and not permitted(c,u,co.raw(c,changes['previous_id'],4)):return None
    if q['kind']=='party_link' and not party_access(c,u,party_raw(c,changes['party_id'])):return None
    return {k:q[k] for k in ('id','version','base_version','kind','reason','actor','stamp','state','reviewer','review_reason','review_stamp','applied_version')}|{'changes':changes,'can_review':q['state']=='pending' and q['version']==version(c,r['id']) and q['base_version']==r['version'] and can_review(c,u,r,q['actor'])}

def apply_facts(c,r,q,changes,v,stamp):
    for field,d in changes.items():
        values=(r['id'],field,j(d['value']),d['quality'],d['source'],d['external_id'],d['observed_at'],d['evidence'],v,r['version'],stamp,q['id'])
        c.execute('INSERT INTO p8_fact_history(entry_id,field,value,quality,source,external_id,observed_at,evidence,version,base_version,confirmed_at,request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',values)
        c.execute('INSERT INTO p8_facts(entry_id,field,value,quality,source,external_id,observed_at,evidence,version,base_version,confirmed_at,request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(entry_id,field) DO UPDATE SET value=excluded.value,quality=excluded.quality,source=excluded.source,external_id=excluded.external_id,observed_at=excluded.observed_at,evidence=excluded.evidence,version=excluded.version,base_version=excluded.base_version,confirmed_at=excluded.confirmed_at,request_id=excluded.request_id',values)

def review(c,u,r,rid,d):
    exact(d,{'version','base_version','action','reason'});check_version(c,r,d);action=enum(d['action'],{'confirm','return','reject'});reason=text(d['reason'],'основание',2000)
    q=c.execute('SELECT * FROM p8_requests WHERE id=? AND entry_id=?',(rid,r['id'])).fetchone()
    if not q or request_projection(c,u,r,q) is None:fail(404,'Предложение недоступно')
    if not can_review(c,u,r,q['actor']):fail(403,'Нет независимого полномочия')
    if q['state']!='pending':fail(409,'Предложение уже рассмотрено')
    v=None;stamp=now();kind=q['kind'];state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if q['version']!=d['version'] or q['base_version']!=d['base_version']:fail(409,'Предложение устарело; создайте новое')
        author={'login':q['actor'],'role':'kau'}
        if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
        changes=json.loads(q['changes']);normalized_changes(c,u,r,kind,changes);normalized_changes(c,author,r,kind,changes)
        v=bump(c,r,d['version'])
        if kind=='facts':apply_facts(c,r,q,changes,v,stamp)
        elif kind=='checklist':c.execute('INSERT INTO p8_checklists VALUES(?,?,?,?,?,?)',(r['id'],v,changes['template_version'],j(changes['items']),stamp,q['id']))
        elif kind=='party_link':
            old=link_validate(c,u,r,changes)
            if changes['action']=='link':c.execute('INSERT INTO p8_party_links(entry_id,party_id,relation_type,card_version,started,source,external_id,observed_at,evidence,request_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],changes['party_id'],changes['relation_type'],v,stamp,changes['source'],changes['external_id'],changes['observed_at'],changes['evidence'],q['id']))
            else:c.execute('UPDATE p8_party_links SET ended=?,version=version+1,card_version=?,end_request_id=? WHERE id=?',(stamp,v,q['id'],old['id']))
        else:
            a,b=repeat_validate(c,u,r,changes['previous_id']);diff,_=co.save_fields(c,r,{'previous_contract':changes['previous_id']})
            if diff:r=co.change(c,r,u,reason,diff,editor=False)
            c.execute('INSERT INTO p8_repeats VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(entry_id) DO UPDATE SET previous_id=excluded.previous_id,version=excluded.version,current_procurement=excluded.current_procurement,previous_procurement=excluded.previous_procurement,source=excluded.source,external_id=excluded.external_id,observed_at=excluded.observed_at,evidence=excluded.evidence,confirmed_at=excluded.confirmed_at,request_id=excluded.request_id',(r['id'],changes['previous_id'],v,a,b,changes['source'],changes['external_id'],changes['observed_at'],changes['evidence'],stamp,q['id']))
    if c.execute("UPDATE p8_requests SET state=?,reviewer=?,review_reason=?,review_stamp=?,applied_version=? WHERE id=? AND state='pending'",(state,u['login'],reason,stamp,v,rid)).rowcount!=1:fail(409,'Предложение уже рассмотрено')
    return detail(c,u,r)


def checklist_row(r):
    items=json.loads(r['items']);counts={k:0 for k in CHECK_STATES}
    for value in items.values():counts[value['state']]+=1
    return {'version':r['version'],'template_version':r['template_version'],'items':items,'counts':counts,'stamp':r['stamp'],'request_id':r['request_id']}

def detail(c,u,r):
    a=facts_for(c,u,r['registry'],r['id'])
    if a is None:fail(404,'Карточка недоступна')
    links=[]
    for l in c.execute('SELECT * FROM p8_party_links WHERE entry_id=? ORDER BY id',(r['id'],)):
        p=party_raw(c,l['party_id'])
        if not party_access(c,u,p):continue
        links.append({k:l[k] for k in ('id','party_id','relation_type','version','card_version','started','ended','source','external_id','observed_at','evidence','request_id','end_request_id')}|{'party':party_projection(c,u,p)})
    checks=[checklist_row(x) for x in c.execute('SELECT * FROM p8_checklists WHERE entry_id=? ORDER BY version',(r['id'],))]
    requests=[]
    for q in c.execute('SELECT * FROM p8_requests WHERE entry_id=? ORDER BY id DESC',(r['id'],)):
        p=request_projection(c,u,r,q)
        if p is not None:requests.append(p)
    history=[dict(x)|{'value':json.loads(x['value'])} for x in c.execute('SELECT * FROM p8_fact_history WHERE entry_id=? ORDER BY version,field',(r['id'],))]
    return a|{'parties':[l for l in links if l['ended'] is None],'party_history':links,'requests':requests,'fact_history':history,'checklist':checks[-1] if checks else None,'checklist_history':checks,'capabilities':{'propose':can_propose(c,u,r),'review':can_propose(c,u,r) and co.may_approve(c,u,r)}}

def comparison_values(a,original=False):
    core=a['core'];facts=a['facts'];prefix='original_' if original else ''
    out={k:core.get(prefix+k) for k in ('price','start','end')};out['currency']=core.get('currency');out['source']=None if original else core.get('source');out['external_id']=None if original else core.get('external_id')
    for key in ('procurement_number','ikz','regime'):
        out[key]=facts[key]['value'] if not original and is_confirmed(facts.get(key)) else None
    f=facts.get(prefix+'volume');out['volume']=f['value'] if is_confirmed(f) else None
    return out

def numeric_diff(a,b,unit=None):
    if a is None or b is None:return None
    try:
        x,y=Decimal(str(a)),Decimal(str(b))
        if not x.is_finite() or not y.is_finite():return None
        result=x-y
        return format(result.quantize(Decimal('.01')),'f') if unit=='RUB' else format(result.normalize(),'f')
    except (InvalidOperation,ValueError,TypeError):return None

def differences(current,old):
    d={'price':numeric_diff(current['price'],old['price'],'RUB') if current['currency']==old['currency']=='RUB' else None}
    for k in ('start','end'):
        try:d[k]=(datetime.date.fromisoformat(current[k])-datetime.date.fromisoformat(old[k])).days
        except (ValueError,TypeError):d[k]=None
    a,b=current.get('volume'),old.get('volume');d['volume']=numeric_diff(a['amount'],b['amount']) if a and b and a['unit']==b['unit'] else None
    d['source']=None if not current.get('source') or not old.get('source') else 'same' if source_key(current['source'])==source_key(old['source']) else 'different'
    return d

def compare(c,u,r):
    a=facts_for(c,u,4,r['id']);original=comparison_values(a,True);current=comparison_values(a);previous=None
    if a['repeat']:
        b=facts_for(c,u,4,a['repeat']['previous_id'])
        if b:
            prev=comparison_values(b);previous={'id':b['id'],'title':b['title'],'current':prev,'difference':differences(current,prev),'relation':a['repeat']}
    return {'id':r['id'],'title':r['title'],'original':original,'current':current,'difference':differences(current,original),'previous':previous,'notes':['Разница рассчитана только по двум подтверждённым значениям одинаковой единицы; отсутствие сведений не равно нулю.']}


def queryval(q,name,default=''):
    x=q.get(name,default);return x[0] if isinstance(x,list) and x else x

def paging(q):
    limit=int(queryval(q,'limit',50));offset=int(queryval(q,'offset',0))
    if not 1<=limit<=200 or not 0<=offset<=1000000:raise ValueError('Границы страницы')
    return limit,offset

def list_cards(c,u,reg,q):
    limit,offset=paging(q);s=name_key(clean_text(queryval(q,'q'),'поиск'));o=queryval(q,'org');org_id=ident(int(o)) if o else None
    workflow=queryval(q,'workflow','all');regime=queryval(q,'regime','all');sort=queryval(q,'sort','id');order=queryval(q,'order','asc')
    enum(workflow,{'all','draft','submitted','returned','confirmed','archived'});enum(regime,{'all','44fz','223fz','mkd','other','unknown'});enum(sort,{'id','title','number','procurement_number'});enum(order,{'asc','desc'})
    allowed={r['id'] for r,d in _scoped_rows(c,u,reg,org_id)} if org_id else None
    rows=_facts_for_many(c,u,reg,allowed);result=[];customers={}
    for group in batches(a['id'] for a in rows):
        for p in c.execute(f"SELECT l.entry_id,p.id,p.title,p.inn FROM p8_party_links l JOIN p8_parties p ON p.id=l.party_id WHERE l.ended IS NULL AND l.relation_type='customer' AND p.state='confirmed' AND l.entry_id IN ({placeholders(group)}) ORDER BY l.id",group):customers[p['entry_id']]={'id':p['id'],'title':p['title'],'inn':p['inn']}
    for a in rows:
        d=a['core'];f=a['facts'];customer=customers.get(a['id']);rv=f['regime']['value'] if is_confirmed(f.get('regime')) else None
        if workflow!='all' and a['workflow']!=workflow or regime!='all' and (rv or 'unknown')!=regime:continue
        fields=[a['title'],d.get('number'),d.get('customer'),d.get('customer_inn'),d.get('address'),d.get('object_code'),d.get('external_id'),d.get('eis_id'),d.get('source')]+[f[k]['value'] for k in ('procurement_number','ikz') if is_confirmed(f.get(k))]
        if customer:fields.extend((customer['title'],customer['inn']))
        if s and not any(s in name_key(str(x)) for x in fields if x is not None):continue
        result.append({k:a[k] for k in ('id','title','version','base_version','workflow','quality','organization')}|{'number':d.get('number'),'customer':d.get('customer'),'typed_customer':customer,'address':d.get('address'),'regime':rv,'procurement_number':f['procurement_number']['value'] if is_confirmed(f.get('procurement_number')) else None,'ikz':f['ikz']['value'] if is_confirmed(f.get('ikz')) else None})
    if sort=='id':result.sort(key=lambda x:x['id'],reverse=order=='desc')
    else:
        known=[x for x in result if x.get(sort)];unknown=[x for x in result if not x.get(sort)];known.sort(key=lambda x:x['id']);known.sort(key=lambda x:name_key(str(x[sort])),reverse=order=='desc');result=known+sorted(unknown,key=lambda x:x['id'])
    return {'items':result[offset:offset+limit],'total':len(result),'offset':offset,'limit':limit,'sort':sort,'order':order}

def ours(path):return path==BASE or path.startswith(BASE+'/')
def route(path):
    m=re.fullmatch(BASE+r'/(contracts|objects|parties)(?:/([1-9][0-9]{0,17})(?:/(compare|propose|review|revise|requests/([1-9][0-9]{0,17})/review))?)?',path)
    if not m:return None
    typ,id,action,rid=m.groups();return typ,int(id) if id else None,action,int(rid) if rid else None

def get(c,u,path,q):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    typ,id,action,rid=rt
    c.execute('SAVEPOINT p8_get')
    try:
        u=business_actor(c,u)
        if typ=='parties':
            if action is not None:fail(404,'Не найдено')
            if id is not None:return 200,party_get(c,u,id)
            limit,offset=paging(q);return 200,_party_list(c,u,name_key(clean_text(queryval(q,'q'),'поиск')),limit,offset)
        reg=REG[typ]
        if id is None:return 200,list_cards(c,u,reg,q)
        r=card(c,u,id,reg)
        if action=='compare' and reg==4:return 200,compare(c,u,r)
        if action is None:return 200,detail(c,u,r)
        fail(404,'Не найдено')
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError,InvalidOperation):return 400,{'error':'Некорректный запрос'}
    finally:c.execute('RELEASE p8_get')

def post(c,u,path,d):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    typ,id,action,rid=rt;c.execute('SAVEPOINT p8_change')
    try:
        u=business_actor(c,u)
        if typ=='parties':
            if id is None and action is None:result=party_create(c,u,d);status=201
            elif id and action=='review':result=party_review(c,u,id,d);status=200
            elif id and action=='propose':result=party_propose(c,u,id,d);status=201
            elif id and action=='revise':result=party_revision(c,u,id,d);status=200
            elif id and rid and action.startswith('requests/'):result=party_review_change(c,u,id,rid,d);status=200
            else:fail(404,'Не найдено')
        else:
            if id is None:fail(404,'Не найдено')
            r=card(c,u,id,REG[typ]);status=200
            if action=='propose':result=propose(c,u,r,d);status=201
            elif rid and action.startswith('requests/'):result=review(c,u,r,rid,d)
            else:fail(404,'Не найдено')
        event(c,u,id,action or 'create','ok');c.execute('RELEASE p8_change');return status,result
    except (Reject,ValueError,TypeError,OverflowError,InvalidOperation,sqlite3.IntegrityError) as e:
        c.execute('ROLLBACK TO p8_change');c.execute('RELEASE p8_change');status=e.status if isinstance(e,Reject) else 409 if isinstance(e,sqlite3.IntegrityError) else 400
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректные данные или конфликт ключа'}

# Narrow Part8-only delegates for existing canonical Part3 projections.  They
# deliberately return the same fields, order, author masking and derived scope.
def _co_rows(c,ids):
    out={}
    for group in batches(set(ids)):
        for r in c.execute(f'SELECT e.*,m.version,m.workflow,m.quality,m.organization,m.author,m.editor,m.original FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.id IN ({placeholders(group)}) AND e.registry IN (4,5)',group):out[r['id']]=r
    return out

class _LinkScope:
    def __init__(self,c,u,rows):
        self.role=u['role'];self.policy=org.policy().ReadScope(c,u);self.derived={}
        objects=[x['id'] for x in rows.values() if x['registry']==5 and x['workflow']=='confirmed']
        if self.role in {'member','kau','apu'}:
            for group in batches(objects):
                for l in c.execute(f"SELECT l.object_id,m.organization FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id WHERE l.object_id IN ({placeholders(group)}) AND l.ended IS NULL AND l.confirmed=1 AND m.workflow='confirmed'",group):
                    if l['organization'] and self.policy.covers_key(5,None,l['organization']):self.derived[l['object_id']]=True
    def own(self,r):return bool(r and self.policy.covers_key(r['registry'],r['id'],r['organization']))
    def read(self,r):return bool(r and (self.own(r) or r['registry']==5 and self.role in {'member','kau','apu'} and r['workflow']=='confirmed' and self.derived.get(r['id'])))
    def full(self,r):
        if not self.own(r):return False
        return r['registry']!=5 or self.role!='kau' or bool(r['organization'] and self.policy.can_create(5,r['organization'])) or self.policy.covers_key(5,r['id'],r['organization'],True)

def co_linked(c,u,r):
    if u['role']=='uit':return []
    ls=co.link_rows(c,r);key='object_id' if r['registry']==4 else 'contract_id';rows=_co_rows(c,(l[key] for l in ls));scope=_LinkScope(c,u,rows);out=[]
    for l in ls:
        x=rows.get(l[key])
        if not x or x['registry']!=(5 if r['registry']==4 else 4) or not scope.read(x):continue
        version=x['version'] if x['registry']!=5 or u['role'] not in {'member','kau','apu'} or scope.own(x) else None
        out.append({'id':x['id'],'title':x['title'],'workflow':x['workflow'],'version':version,'link_id':l['id'],'link_version':l['version'],'relation_type':l['relation_type']})
    return out

def co_relation_history(c,u,r):
    if u['role']=='uit':return []
    key='contract_id' if r['registry']==4 else 'object_id';other_key='object_id' if r['registry']==4 else 'contract_id'
    ls=c.execute(f'SELECT * FROM co_links WHERE {key}=? ORDER BY id',(r['id'],)).fetchall();rows=_co_rows(c,(l[other_key] for l in ls));rows[r['id']]=r;scope=_LinkScope(c,u,rows)
    selected=[l for l in ls if rows.get(l[other_key]) and rows[l[other_key]]['registry']==(5 if r['registry']==4 else 4) and scope.read(rows[l[other_key]]) and (u['role'] not in {'member','apu'} or scope.own(rows.get(l['contract_id'])))]
    hs={}
    for group in batches(l['id'] for l in selected):
        for h in c.execute(f'SELECT * FROM co_link_history WHERE link_id IN ({placeholders(group)}) ORDER BY link_id,version',group):hs.setdefault(h['link_id'],[]).append(h)
    out=[]
    for l in selected:
        for h in hs.get(l['id'],()):
            out.append({'link_id':l['id'],'contract_id':l['contract_id'],'object_id':l['object_id'],'relation_type':l['relation_type'],'link_version':h['version'],'action':h['action'],'actor':h['actor'] if u['role'] in {'president','kau'} else 'Участник','stamp':h['stamp'],'reason':h['reason'] if u['role'] in {'president','kau'} or h['actor']==u['login'] else ''})
    return out

def co_participants(c,u,r):
    if u['role']=='uit' or r['workflow']!='confirmed':return []
    policy=org.policy().ReadScope(c,u) if u['role']=='apu' else None;seen=set();out=[];key='contract_id' if r['registry']==4 else 'object_id'
    for x in c.execute(f"SELECT l.contract_id,m.organization,o.title FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id JOIN entries e ON e.id=l.contract_id AND e.registry=4 JOIN entries o ON o.id=m.organization AND o.registry=1 WHERE l.{key}=? AND l.ended IS NULL AND l.confirmed=1 AND m.workflow='confirmed' ORDER BY l.id",(r['id'],)):
        if x['organization'] in seen or policy and not policy.covers_key(4,x['contract_id'],x['organization']):continue
        seen.add(x['organization']);out.append({'title':x['title'],'role':'Подрядчик'})
    return out
