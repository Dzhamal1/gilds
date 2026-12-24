"""Local Part8 source staging. Scoped preflight, never a direct business update."""
import base64
import binascii
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
from collections import Counter
from decimal import Decimal, InvalidOperation

import access, app, contracts, organization as org, portfolio8

BASE='/api/import8'
MAX_FILE=256*1024
MAX_ROWS=500
FIELDS={'organization_inn','external_id','title','subject','number','date','customer','price',
        'currency','start','end','advance','execution_status','customer_inn','eis_id','procurement_type'}
REQUIRED={'organization_inn','external_id'}
NEW_REQUIRED={'title','subject','number','date','customer','price','currency','start','end'}
STATES={'staged','unchanged','duplicate','quarantined','returned','proposal_created','draft_created','reconcile'}

def enabled():return os.environ.get('GUILD_PART08')=='1' and org.part4()
def fail(status,message):raise org.Reject(status,message)
def exact(d,fields):access.exact(d,fields)
def text(v,field='значение',length=500):return access.text(v,field,length)
def ident(v):return access.ident(v)
def j(v):return access.j(v)
def now():return access.now()
def sha(content):return hashlib.sha256(content).hexdigest()
def chunks(items):
    items=list(items)
    for i in range(0,len(items),400):yield items[i:i+400]

BATCH_SCHEMA="""CREATE TABLE IF NOT EXISTS import_batches8(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),source TEXT NOT NULL,source_key TEXT NOT NULL,coverage TEXT NOT NULL,observed_at TEXT NOT NULL,format TEXT NOT NULL,name TEXT NOT NULL,sha256 TEXT NOT NULL,size INTEGER NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,created TEXT NOT NULL,UNIQUE(organization,source_key,observed_at,sha256))"""

def ensure(c):
    for sql in (
      BATCH_SCHEMA,
      "CREATE INDEX IF NOT EXISTS import_batches8_scope ON import_batches8(organization,id)",
      """CREATE TABLE IF NOT EXISTS import_rows8(id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES import_batches8(id),line INTEGER NOT NULL,version INTEGER NOT NULL,state TEXT NOT NULL,organization INTEGER NOT NULL REFERENCES entries(id),source_key TEXT NOT NULL,external_id TEXT,payload_hash TEXT,payload TEXT,record_id INTEGER REFERENCES entries(id),base_version INTEGER,changes TEXT,candidates TEXT NOT NULL,reason TEXT,reviewer TEXT,review_stamp TEXT,request_id INTEGER REFERENCES co_requests(id),duplicate_of INTEGER REFERENCES import_rows8(id),UNIQUE(batch_id,line))""",
      "CREATE INDEX IF NOT EXISTS import_rows8_batch ON import_rows8(batch_id,id)",
      "CREATE INDEX IF NOT EXISTS import_rows8_key ON import_rows8(organization,source_key,external_id,payload_hash)",
      "CREATE INDEX IF NOT EXISTS import_rows8_state ON import_rows8(batch_id,state)",
      """CREATE TABLE IF NOT EXISTS import_history8(id INTEGER PRIMARY KEY,row_id INTEGER NOT NULL REFERENCES import_rows8(id),version INTEGER NOT NULL,state TEXT NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(row_id,version))"""
    ):c.execute(sql)

def migrate_dated_batches(c):
    # Early Part8 pilot builds used a global file-hash unique key. Preserve
    # original bytes, IDs and child rows, while allowing a later dated source
    # observation of the same bytes. This is a one-time transaction, not a
    # migration of any pre-Part8 registry.
    legacy=False
    for ix in c.execute("PRAGMA index_list('import_batches8')"):
        if not ix['unique']:continue
        cols=[r['name'] for r in c.execute("SELECT name FROM pragma_index_info(?) ORDER BY seqno",(ix['name'],))]
        if cols==['organization','source_key','sha256']:legacy=True
    if not legacy:return
    if c.in_transaction:raise RuntimeError('Миграция пакетов требует отдельной транзакции')
    c.execute('PRAGMA foreign_keys=OFF')
    try:
        c.execute('BEGIN IMMEDIATE')
        c.execute(BATCH_SCHEMA.replace('IF NOT EXISTS import_batches8','import_batches8_dated'))
        cols='id,organization,source,source_key,coverage,observed_at,format,name,sha256,size,content,actor,actor_role,created'
        c.execute(f'INSERT INTO import_batches8_dated({cols}) SELECT {cols} FROM import_batches8')
        c.execute('DROP TABLE import_batches8')
        c.execute('ALTER TABLE import_batches8_dated RENAME TO import_batches8')
        c.execute('CREATE INDEX import_batches8_scope ON import_batches8(organization,id)')
        if c.execute('PRAGMA foreign_key_check').fetchone():raise RuntimeError('Конфликт связей при миграции пакетов')
        c.commit()
    except Exception:
        c.rollback();raise
    finally:c.execute('PRAGMA foreign_keys=ON')

def init():
    with app.connect() as c:
        migrate_dated_batches(c)
        ensure(c)

def org_identity(c,id):
    r=c.execute("""SELECT e.data,COALESCE(m.archived,0) archived FROM entries e LEFT JOIN org_meta m ON m.entry_id=e.id WHERE registry=1 AND e.id=?""",(ident(id),)).fetchone()
    if not r or r['archived']:fail(404,'Организация недоступна')
    inn=json.loads(r['data']).get('inn')
    if not isinstance(inn,str) or not re.fullmatch(r'\d{10}|\d{12}',inn):fail(409,'Не указан проверяемый ИНН организации')
    return inn

def scope(c,u):return access.ReadScope(c,u)
def business_area(policy,owner):
    # An organization-register-only appointment doesn't grant reading staged
    # contracts. Batch access requires full organization/contract coverage.
    return policy.covers_organization(owner) and (('organization',owner) in policy.grants or ('registry',4) in policy.grants)

def can_batch(u,policy,owner):
    return u['role'] in {'president','uit'} or u['role']=='kau' and business_area(policy,owner)
def review_scope(c,u,owner):
    if u['role']!='kau':fail(403,'Сверка доступна только КАУ')
    policy=scope(c,u)
    if not business_area(policy,owner):fail(404,'Организация недоступна')
    return policy

def no_duplicates(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('Повторяющийся ключ JSON')
        out[k]=v
    return out

def decode_content(d):
    format=d['format'];name=text(d['name'],'имя файла',120)
    if format not in {'csv','json'} or not re.fullmatch(r'[\w .()-]+',name,re.UNICODE) or '..' in name or not name.lower().endswith('.'+format):raise ValueError('Формат файла')
    token=d['content_b64']
    if not isinstance(token,str) or len(token)>((MAX_FILE+2)//3)*4:raise ValueError('Размер файла')
    try:content=base64.b64decode(token,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Файл')
    if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
    s=content.decode('utf-8-sig')
    if '\x00' in s:raise ValueError('Файл содержит недопустимые символы')
    if format=='json':
        rows=json.loads(s,object_pairs_hook=no_duplicates,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('Число')))
        if not isinstance(rows,list):raise ValueError('JSON должен быть массивом строк')
    else:
        reader=csv.reader(io.StringIO(s,newline=''),strict=True)
        headers=next(reader,None)
        if not headers or len(headers)!=len(set(headers)) or not REQUIRED<=set(headers) or set(headers)-FIELDS:raise ValueError('Заголовки CSV')
        rows=[]
        for values in reader:
            if len(values)!=len(headers):raise ValueError('Число колонок CSV')
            rows.append(dict(zip(headers,values)))
            if len(rows)>MAX_ROWS:raise ValueError('Слишком много строк')
    if not 1<=len(rows)<=MAX_ROWS:raise ValueError('Количество строк')
    return name,format,content,rows

def normalize_row(row,inn,source,owner):
    """Only explicit scalar fields. Blank means not supplied, NEVER a deletion."""
    if not isinstance(row,dict) or not REQUIRED<=set(row) or set(row)-FIELDS:raise ValueError('Неверные поля строки')
    cleaned={}
    for k,v in row.items():
        if v is None or v=='':continue
        if not isinstance(v,str):raise ValueError('Все значения должны быть строками')
        v=v.strip()
        if not v:continue
        if v[0] in '=+-@' or any(ord(a)<32 for a in v):raise ValueError('Недопустимое значение')
        cleaned[k]=v
    if cleaned.get('organization_inn')!=inn:raise ValueError('ИНН строки не соответствует области')
    ext=text(cleaned.get('external_id'),'внешний ключ',200)
    title=cleaned.get('title')
    values=contracts.normalize(4,{k:v for k,v in cleaned.items() if k not in {'organization_inn','title'}})
    result={'organization_inn':inn,'external_id':ext,**values}
    if title:result['title']=text(title,'название',500)
    # Validate obviously inconsistent local terms without exposing the global
    # canonical uniqueness index or doing any actual registry write.
    if result.get('start') and result.get('end') and result['start']>result['end']:raise ValueError('Некорректные даты')
    if 'price' in result and 'advance' in result and Decimal(result['advance'])>Decimal(result['price']):raise ValueError('Некорректная сумма')
    return result

def match_source(c,source_key,keys,owner):
    """Batch stable source match. Never load a foreign contract's data/title."""
    out={}
    for group in chunks(keys):
        ph=','.join('?'*len(group))
        sql=f"""SELECT x.k2,x.entry_id id,m.organization,m.version,m.workflow,m.quality,
                       CASE WHEN m.organization=? THEN e.data ELSE NULL END data,
                       CASE WHEN m.organization=? THEN e.title ELSE NULL END title,
                       CASE WHEN m.organization=? THEN e.source ELSE NULL END source,e.registry
                FROM co_unique_keys x JOIN entries e ON e.id=x.entry_id AND e.registry=4
                JOIN co_meta m ON m.entry_id=e.id
                WHERE x.registry=4 AND x.kind='external' AND x.k1=? AND x.k2 IN ({ph})"""
        for r in c.execute(sql,[owner,owner,owner,source_key,*group]):out[r['k2']]=r
    return out

def candidate_map(c,owner):
    by={}
    for r in c.execute("SELECT e.id,e.title FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.registry=4 AND m.organization=? ORDER BY e.id",(owner,)):
        by.setdefault(portfolio8.name_key(r['title']),[]).append({'id':r['id'],'title':r['title']})
    return by

def changes_for(record,payload):
    data=contracts.data(record)
    diffs={}
    for k,v in payload.items():
        if k in {'organization_inn','external_id'}:continue
        old=record['title'] if k=='title' else data.get(k)
        if old!=v:diffs[k]={'old':old,'new':v}
    return diffs

def technical_row(r):
    return {'id':r['id'],'line':r['line'],'version':r['version'],'state':r['state']}
def batch_metadata(b,counts):
    return {k:b[k] for k in ('id','organization','source','coverage','observed_at','format','name','sha256','size','created')}|{'row_count':sum(counts.values()),'counts':dict(counts)}
def metadata(c,b):
    return batch_metadata(b,{r['state']:r['n'] for r in c.execute('SELECT state,count(*) n FROM import_rows8 WHERE batch_id=? GROUP BY state',(b['id'],))})
def upload_result(c,b,duplicate=False):
    return metadata(c,b)|{'duplicate':duplicate}

def stage(c,u,d,manual=False):
    common={'organization','source','observed_at','coverage'}
    exact(d,common|({'rows'} if manual else {'format','name','content_b64'}))
    owner=ident(d['organization'])
    if manual:review_scope(c,u,owner)
    elif u['role']!='uit':fail(403,'Техническая загрузка доступна УИТ')
    inn=org_identity(c,owner);source=text(d['source'],'источник');key=portfolio8.source_key(source)
    coverage=text(d['coverage'],'охват',1000);observed=contracts.clean_date(d['observed_at'],'дата источника')
    if manual:
        rows=d['rows']
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:raise ValueError('Количество строк')
        payload=j(rows).encode('utf-8');name='manual.json';fmt='manual'
        if len(payload)>MAX_FILE:raise ValueError('Размер ввода')
    else:name,fmt,payload,rows=decode_content(d)
    checksum=sha(payload)
    previous=c.execute('SELECT id,organization,source,coverage,observed_at,format,name,sha256,size,created FROM import_batches8 WHERE organization=? AND source_key=? AND observed_at=? AND sha256=?',(owner,key,observed,checksum)).fetchone()
    if previous:return 200,upload_result(c,previous,True)
    # Parse independently; a malformed row is quarantined without ever returning
    # its foreign or unverified payload through scoped review.
    normal=[];key_counts=Counter()
    for raw in rows:
        try:
            item=normalize_row(raw,inn,source,owner);normal.append(item);key_counts[item['external_id']]+=1
        except (ValueError,TypeError,KeyError,InvalidOperation):normal.append(None)
    # Duplicate keys even if one of the source rows is invalid must be quarantined.
    raw_keys=Counter()
    for raw in rows:
        if isinstance(raw,dict) and isinstance(raw.get('external_id'),str) and raw['external_id'].strip():raw_keys[raw['external_id'].strip()]+=1
    matches=match_source(c,key,key_counts,owner);candidates=candidate_map(c,owner)
    previous_payloads={}
    for group in chunks(key_counts):
        ph=','.join('?'*len(group))
        for r in c.execute(f"""SELECT i.id,i.external_id,i.payload_hash,i.state,i.record_id,i.base_version,q.state request_state
                              FROM import_rows8 i LEFT JOIN co_requests q ON q.id=i.request_id
                              WHERE i.organization=? AND i.source_key=? AND i.external_id IN ({ph})
                              AND i.payload_hash IS NOT NULL AND i.state NOT IN ('quarantined','returned','duplicate')
                              ORDER BY i.id DESC""",[owner,key,*group]):
            # Only the latest relevant preview is a possible semantic replay.
            # An identical historical A must not suppress a new A after B.
            previous_payloads.setdefault(r['external_id'],r)
    bid=c.execute("""INSERT INTO import_batches8(organization,source,source_key,coverage,observed_at,format,name,sha256,size,content,actor,actor_role,created)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(owner,source,key,coverage,observed,fmt,name,checksum,len(payload),payload,u['login'],u['role'],now())).lastrowid
    for line,item in enumerate(normal,1):
        state='staged';reason=None;ext=fp=stored=record_id=base_version=diff=None;cand=[];duplicate_of=None
        if item is None:
            state='quarantined';reason='Строка не прошла проверку структуры или области'
        else:
            ext=item['external_id'];record=matches.get(ext)
            if raw_keys[ext]>1:
                state='quarantined';reason='Повторяющийся ключ в файле'
            elif record is not None and record['organization']!=owner:
                state='quarantined';reason='Ключ не может быть сопоставлен в данной области'
            else:
                fp=sha(j(item).encode());stored=j(item)
                prior=previous_payloads.get(ext)
                if record is not None:
                    record_id=record['id'];base_version=record['version']
                same_preview=bool(prior and prior['payload_hash']==fp and prior['record_id']==record_id and prior['base_version']==base_version
                                  and (prior['state']!='proposal_created' or prior['request_state']=='pending'))
                if same_preview:
                    state='duplicate';reason='То же содержание при неизменной предварительной сверке';duplicate_of=prior['id']
                elif record is not None:
                    if record['workflow']!='confirmed' or record['quality']!='подтверждено':
                        state='reconcile';reason='Существующая карточка не подтверждена; нужна отдельная сверка'
                    else:
                        diff=j(changes_for(record,item))
                        if not json.loads(diff):state='unchanged';reason='Нет изменений подтверждённой карточки'
                elif not NEW_REQUIRED<=set(item):
                    state='quarantined';reason='Недостаточно данных для учебного черновика'
                else:
                    cand=candidates.get(portfolio8.name_key(item['title']),[])[:10]
        if state=='quarantined':
            ext=fp=stored=record_id=base_version=diff=None;cand=[];duplicate_of=None
        rid=c.execute("""INSERT INTO import_rows8(batch_id,line,version,state,organization,source_key,external_id,payload_hash,payload,record_id,base_version,changes,candidates,reason,duplicate_of)
                         VALUES(?,?,1,?,?,?,?,?,?,?,?,?,?,?,?)""",(bid,line,state,owner,key,ext,fp,stored,record_id,base_version,diff,j(cand),reason,duplicate_of)).lastrowid
        c.execute('INSERT INTO import_history8(row_id,version,state,action,actor,stamp,reason) VALUES(?,1,?,?,?,?,?)',(rid,state,'stage',u['login'],now(),reason or 'Локальная предварительная проверка'))
    b=c.execute('SELECT id,organization,source,coverage,observed_at,format,name,sha256,size,created FROM import_batches8 WHERE id=?',(bid,)).fetchone()
    return 201,upload_result(c,b)

def batch(c,u,id,policy):
    b=c.execute('SELECT id,organization,source,source_key,coverage,observed_at,format,name,sha256,size,created FROM import_batches8 WHERE id=?',(id,)).fetchone()
    if not b or not can_batch(u,policy,b['organization']):fail(404,'Пакет недоступен')
    return b

def row_map(c,rows):
    ids=set();keys={}
    for r in rows:
        if r['record_id']:ids.add(r['record_id'])
        ids.update(x['id'] for x in json.loads(r['candidates']))
        if r['external_id']:keys.setdefault((r['organization'],r['source_key']),set()).add(r['external_id'])
    out={}
    for group in chunks(ids):
        ph=','.join('?'*len(group))
        for r in c.execute(f'SELECT entry_id,organization FROM co_meta WHERE entry_id IN ({ph})',group):out[r['entry_id']]=r['organization']
    # Also detect source keys transferred after a staging/duplicate row was
    # created with no direct record_id; one batched lookup per source/owner.
    for (owner,source_key),values in keys.items():
        for key,r in match_source(c,source_key,values,owner).items():out[(owner,source_key,key)]=r['organization']
    return out

def row_in_scope(u,policy,r,owners):
    owner=r['organization'];rid=r['record_id']
    if rid and (owners.get(rid)!=owner or (u['role']!='president' and not policy.covers_key(4,rid,owner))):return False
    key=(owner,r['source_key'],r['external_id'])
    if key in owners and owners[key]!=owner:return False
    return True

def row_project(u,policy,r,owners):
    out=technical_row(r)
    if u['role']=='uit':return out
    # Even a previously visible match/candidate may be transferred after staging.
    owner=r['organization'];rid=r['record_id']
    if not row_in_scope(u,policy,r,owners):
        return out|{'state':'quarantined','reason':'Карточка вышла из области; требуется новая сверка'}
    if r['state']=='quarantined':return out|{'reason':r['reason']}
    return out|{'external_id':r['external_id'],'payload':json.loads(r['payload']) if r['payload'] else None,
                'record_id':rid,'base_version':r['base_version'],'changes':json.loads(r['changes']) if r['changes'] else {},
                'candidates':[x for x in json.loads(r['candidates']) if owners.get(x['id'])==owner and (u['role']=='president' or policy.covers_key(4,x['id'],owner))],
                'reason':r['reason'],'request_id':r['request_id'],'duplicate_of':r['duplicate_of'],
                'reviewer':r['reviewer'],'review_stamp':r['review_stamp']}

def list_batches(c,u,q,policy):
    if not isinstance(q,dict) or set(q)-{'limit','offset'}:raise ValueError('Параметры')
    def number(key,default):
        v=q.get(key,[str(default)])
        if not isinstance(v,list) or len(v)!=1 or not isinstance(v[0],str) or not re.fullmatch(r'[0-9]{1,8}',v[0]):raise ValueError('Параметр')
        return int(v[0])
    limit=number('limit',100);offset=number('offset',0)
    if not 1<=limit<=200:raise ValueError('Страница')
    rows=[];sql='SELECT id,organization,source,coverage,observed_at,format,name,sha256,size,created FROM import_batches8'
    for b in c.execute(sql+' ORDER BY id DESC'):
        if can_batch(u,policy,b['organization']):rows.append(b)
    selected=rows[offset:offset+limit];counts={}
    for group in chunks([b['id'] for b in selected]):
        ph=','.join('?'*len(group))
        for r in c.execute(f'SELECT batch_id,state,count(*) n FROM import_rows8 WHERE batch_id IN ({ph}) GROUP BY batch_id,state',group):counts.setdefault(r['batch_id'],{})[r['state']]=r['n']
    return {'items':[batch_metadata(b,counts.get(b['id'],{})) for b in selected],'total':len(rows),'can_upload':u['role']=='uit','can_review':u['role']=='kau' and any(business_area(policy,o) for o in policy.org_ids),'can_manual':u['role']=='kau' and bool(policy.organizations)}

def reason_with_proof(b,r,reason):
    return text(f"Проверка локального источника {b['id']}, строка {r['line']}, SHA256 {b['sha256']}, дата {b['observed_at']}. {reason}",'основание',2000)

def checked_payload(c,b,r):
    incoming=json.loads(r['payload'])
    if incoming.get('organization_inn')!=org_identity(c,b['organization']):fail(409,'Область источника изменилась')
    proof=c.execute('SELECT content,sha256 FROM import_batches8 WHERE id=?',(b['id'],)).fetchone()
    if sha(proof['content'])!=proof['sha256'] or sha(j(incoming).encode())!=r['payload_hash']:fail(409,'Нарушена целостность источника')
    return incoming

def refresh_preview(c,u,b,r,d,policy,reason):
    """Explicit recheck after stale/returned preview; retain original evidence."""
    incoming=checked_payload(c,b,r);owner=b['organization']
    match=match_source(c,b['source_key'],[incoming['external_id']],owner).get(incoming['external_id'])
    cand=[];rid=version=diff=None
    if match is not None:
        if match['organization']!=owner or not policy.covers_key(4,match['id'],owner):fail(404,'Карточка недоступна')
        rid=match['id'];version=match['version']
        if match['workflow']!='confirmed' or match['quality']!='подтверждено':state='reconcile'
        else:
            changes=changes_for(match,incoming);diff=j(changes);state='staged' if changes else 'unchanged'
    elif NEW_REQUIRED<=set(incoming):
        state='staged';cand=candidate_map(c,owner).get(portfolio8.name_key(incoming['title']),[])[:10]
    else:state='reconcile'
    if c.execute("""UPDATE import_rows8 SET state=?,version=version+1,record_id=?,base_version=?,changes=?,candidates=?,reason=?,reviewer=?,review_stamp=?
                    WHERE id=? AND version=?""",(state,rid,version,diff,j(cand),reason,u['login'],now(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
    c.execute('INSERT INTO import_history8(row_id,version,state,action,actor,stamp,reason) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version']+1,state,'refresh',u['login'],now(),reason))
    changed=c.execute('SELECT * FROM import_rows8 WHERE id=?',(r['id'],)).fetchone()
    return 200,row_project(u,policy,changed,row_map(c,[changed]))

def review(c,u,b,r,d):
    exact(d,{'action','version','reason'})
    owner=b['organization'];policy=review_scope(c,u,owner)
    action=d['action'];reason=text(d['reason'],'основание',1500)
    if type(d['version']) is not int or d['version']!=r['version']:fail(409,'Строка уже рассмотрена или версия изменилась')
    if not row_in_scope(u,policy,r,row_map(c,[r])):fail(404,'Строка недоступна')
    if action=='refresh' and r['state'] in {'staged','reconcile','returned'}:return refresh_preview(c,u,b,r,d,policy,reason)
    if r['state'] not in {'staged','reconcile'}:fail(409,'Строка уже рассмотрена или версия изменилась')
    request_id=None;record_id=r['record_id'];base_version=r['base_version']
    if action=='confirm':
        if os.environ.get('GUILD_PART13')=='1':
            import exchange13_bridge
            exchange13_bridge.guard_preview(c,u,b,r)
        if r['state']!='staged':fail(409,'Нужна отдельная сверка неподтверждённой карточки')
        incoming=checked_payload(c,b,r)
        current=match_source(c,b['source_key'],[incoming['external_id']],owner).get(incoming['external_id'])
        if current and current['organization']!=owner:fail(409,'Ключ больше не доступен для сопоставления')
        if (current['id'] if current else None)!=record_id:fail(409,'Сопоставление изменилось; требуется новая сверка')
        proof_reason=reason_with_proof(b,r,reason)
        if record_id:
            if not current or current['version']!=base_version or current['workflow']!='confirmed' or current['quality']!='подтверждено' or not policy.covers_key(4,record_id,owner):fail(409,'Карточка изменилась; требуется новая сверка')
            diffs=changes_for(current,incoming)
            if diffs!=json.loads(r['changes'] or '{}'):fail(409,'Изменения не совпадают с предварительной сверкой')
            changes={k:v['new'] for k,v in diffs.items()}
            if not changes:state='unchanged'
            else:
                kind='terms' if set(changes)<=contracts.TERMS[4] else 'status' if set(changes)=={'execution_status'} else 'correction'
                status,result=contracts.post(c,u,f'/api/contracts/{record_id}/changes',{'version':base_version,'kind':kind,'changes':changes,'reason':proof_reason})
                if status!=200:fail(status,'Канонический запрос не создан; данные не изменены')
                req=c.execute("SELECT id FROM co_requests WHERE entry_id=? AND version=? AND kind=? AND actor=? AND state='pending' ORDER BY id DESC LIMIT 1",(record_id,base_version,kind,u['login'])).fetchone()
                if not req:fail(409,'Канонический запрос не найден')
                request_id=req['id'];state='proposal_created'
        else:
            data={k:v for k,v in incoming.items() if k not in {'organization_inn','title'}}
            data.update(organization=owner,source=b['source'])
            status,result=contracts.post(c,u,'/api/contracts',{'title':incoming['title'],'data':data,'reason':proof_reason})
            if status!=201:fail(status,'Канонический черновик не создан; данные не изменены')
            record_id=result['id']
            safe_evidence=j({'source':b['source'],'observed_at':b['observed_at'],'coverage':b['coverage'],'sha256':b['sha256'],'row':r['line'],'normalized':incoming}).encode('utf-8')
            status,result=contracts.post(c,u,f'/api/contracts/{record_id}/files',{'version':result['version'],'name':f'import8-{b["id"]}-{r["line"]}.txt','mime':'text/plain','content_b64':base64.b64encode(safe_evidence).decode(),'visibility':'internal','reason':proof_reason})
            if status!=200:fail(status,'Не приложено доказательство; черновик не создан')
            base_version=result['version'];state='draft_created'
    elif action in {'return','quarantine'}:state='returned' if action=='return' else 'quarantined'
    else:raise ValueError('Действие')
    if c.execute("""UPDATE import_rows8 SET state=?,version=version+1,record_id=?,base_version=?,request_id=?,reviewer=?,review_stamp=?,reason=?
                    WHERE id=? AND version=?""",(state,record_id,base_version,request_id,u['login'],now(),reason,r['id'],r['version'])).rowcount!=1:fail(409,'Версия изменилась')
    c.execute('INSERT INTO import_history8(row_id,version,state,action,actor,stamp,reason) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version']+1,state,action,u['login'],now(),reason))
    changed=c.execute('SELECT * FROM import_rows8 WHERE id=?',(r['id'],)).fetchone()
    return 200,row_project(u,policy,changed,row_map(c,[changed]))

def get(c,u,path,q):
    if not enabled():return 403,{'error':'Раздел недоступен'}
    c.execute('SAVEPOINT import8_read')
    try:
        u=access.actor(c,u)
        if u['role'] not in {'president','uit','kau'}:fail(403,'Раздел недоступен')
        policy=scope(c,u)
        if path==BASE:return 200,list_batches(c,u,q,policy)
        m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/rows/([1-9][0-9]{0,17}))?',path)
        if not m:fail(404,'Не найдено')
        if q:raise ValueError('Параметры')
        b=batch(c,u,int(m[1]),policy)
        if m[2]:
            r=c.execute('SELECT * FROM import_rows8 WHERE batch_id=? AND id=?',(b['id'],int(m[2]))).fetchone()
            if not r:fail(404,'Строка недоступна')
            owners={} if u['role']=='uit' else row_map(c,[r]);out=row_project(u,policy,r,owners)
            if u['role']!='uit' and row_in_scope(u,policy,r,owners):out['history']=[dict(x) for x in c.execute('SELECT version,state,action,actor,stamp,reason FROM import_history8 WHERE row_id=? ORDER BY version',(r['id'],))]
            return 200,out
        rows=list(c.execute('SELECT * FROM import_rows8 WHERE batch_id=? ORDER BY line',(b['id'],)))
        owners={} if u['role']=='uit' else row_map(c,rows)
        counts=Counter(r['state'] for r in rows)
        return 200,batch_metadata(b,counts)|{'rows':[row_project(u,policy,r,owners) for r in rows]}
    except org.Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError,InvalidOperation):return 400,{'error':'Некорректные данные'}
    finally:c.execute('RELEASE import8_read')

def post(c,u,path,d):
    if not enabled():return 403,{'error':'Раздел недоступен'}
    c.execute('SAVEPOINT import8_write')
    try:
        u=access.actor(c,u)
        if not isinstance(d,dict):raise ValueError('Запрос')
        if path==BASE+'/upload':result=stage(c,u,d)
        elif path==BASE+'/manual':result=stage(c,u,d,True)
        else:
            m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/rows/([1-9][0-9]{0,17})/review',path)
            if not m:fail(404,'Не найдено')
            b=batch(c,u,int(m[1]),scope(c,u))
            if u['role']!='kau':fail(403,'Сверка доступна только КАУ')
            r=c.execute('SELECT * FROM import_rows8 WHERE batch_id=? AND id=?',(b['id'],int(m[2]))).fetchone()
            if not r:fail(404,'Строка недоступна')
            result=review(c,u,b,r,d)
        c.execute('RELEASE import8_write');return result
    except Exception as e:
        c.execute('ROLLBACK TO import8_write');c.execute('RELEASE import8_write')
        if isinstance(e,org.Reject):return e.status,{'error':e.message}
        if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Конфликт данных, требуется сверка'}
        if isinstance(e,sqlite3.OperationalError) and ('locked' in str(e).lower() or 'busy' in str(e).lower()):return 409,{'error':'Данные изменились, повторите запрос'}
        if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,InvalidOperation,UnicodeError,csv.Error,RecursionError)):return 400,{'error':'Некорректный файл или данные'}
        raise
