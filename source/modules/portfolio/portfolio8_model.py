"""Портфель КАУ: структура БД, устойчивые ключи и версии.

Сохраняется единый канонический ID договора/объекта; коллизия ключа требует
сверки, а не неявного объединения карточек по похожему названию.
"""
import json,sqlite3,unicodedata
import app,contracts as co
from organization import fail,now,j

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
        # При миграции коллизии старых ключей видимы и требуют сверки;
        # нельзя произвольно выбирать одну из исторических карточек.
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
