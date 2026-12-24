"""Модель СЭД части 6: таблицы, форматы версий и область видимости файлов.

Модель хранит исходную запись, версии, очередь и опись вложений. Полномочия
пользователя проверяет отдельный policy-модуль, не эта схема хранения.
"""
import datetime,json,re
import app,organization as org

BASE='/api/documents6';STAFF={'apu','kau'};ROOT={'president','uit'}
TEMPLATES={'appeal':('Обращение','incoming'),'reply':('Учебный ответ','outgoing'),'instruction':('Внутреннее поручение','internal'),'letter':('Учебное письмо','outgoing'),'act':('Учебный проект акта (не акт КК/ДК)','internal'),'protocol':('Учебный проект протокола (не решение Совета)','internal'),'technical':('Учебный технический документ','internal')}
SPECIALIZED={'council_protocol':'Членство / решение Совета','cc_act':'Профиль КК (часть 9)','dk_decision':'Профиль ДК (часть 10)','dk_act':'Профиль ДК (часть 10)','cc_protocol':'Профиль КК (часть 9)','president_order':'Профильный процесс распоряжения Президента','chief_accountant_certificate':'Профильный финансовый процесс / справка главбуха'}
REGULATED={'act','protocol'}
TECH_TITLE='Учебный технический документ';TECH_BODY='Технический контур; деловые сведения не используются.'
STATES={'new','registered','assigned','received','draft','review','returned','reviewed','approved','queued','transmitted','delivered','execution_review','executed','archived'}
KINDS={'incoming','outgoing','internal'}
ACTIONS={'register','resolve','receive','revise','submit','review','approve','return','queue','simulate','execute','confirm_execution','return_execution','archive','amend','hold','release_hold'}
INBOX=ACTIONS-{'amend','hold','release_hold'}
MAX_FILE=512*1024;MAX_BODY=20000
MIME_EXT={'text/plain':'.txt','application/pdf':'.pdf','image/png':'.png','image/jpeg':'.jpg','application/vnd.openxmlformats-officedocument.wordprocessingml.document':'.docx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'.xlsx','application/vnd.openxmlformats-officedocument.presentationml.presentation':'.pptx'}
OFFICE={' .docx'.strip():'word/document.xml','.xlsx':'xl/workbook.xml','.pptx':'ppt/presentation.xml'}

def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS documents6(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,template TEXT NOT NULL,service TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,content_version INTEGER NOT NULL,number TEXT UNIQUE,registered_at TEXT,creator TEXT NOT NULL,sender TEXT NOT NULL,recipient TEXT,participants TEXT NOT NULL,links TEXT NOT NULL,deadline TEXT,initial_deadline TEXT,resolution TEXT,review_index INTEGER NOT NULL DEFAULT 0,hold INTEGER NOT NULL DEFAULT 0,case_index TEXT,retain_until TEXT,result TEXT,evidence TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS doc_seq6(year INTEGER PRIMARY KEY,last INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS doc_versions6(doc_id INTEGER NOT NULL REFERENCES documents6(id),version INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL,approved_at TEXT,approved_by TEXT,proof_sha256 TEXT,recipient TEXT,PRIMARY KEY(doc_id,version));
        CREATE TABLE IF NOT EXISTS doc_files6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),content_version INTEGER NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,FOREIGN KEY(doc_id,content_version) REFERENCES doc_versions6(doc_id,version));
        CREATE INDEX IF NOT EXISTS doc_files6_card ON doc_files6(doc_id,id);
        CREATE INDEX IF NOT EXISTS doc_files6_version ON doc_files6(doc_id,content_version,id);
        CREATE INDEX IF NOT EXISTS documents6_state ON documents6(state,id);
        CREATE INDEX IF NOT EXISTS documents6_draft_owner ON documents6(creator,sender,kind,template,service,deadline) WHERE state='new' AND number IS NULL;
        CREATE TABLE IF NOT EXISTS doc_history6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),version INTEGER NOT NULL,content_version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(doc_id,version));
        CREATE TABLE IF NOT EXISTS doc_queues6(id INTEGER PRIMARY KEY,doc_id INTEGER NOT NULL REFERENCES documents6(id),content_version INTEGER NOT NULL,recipient TEXT NOT NULL,state TEXT NOT NULL,created_at TEXT NOT NULL,transmitted_at TEXT,delivered_at TEXT,UNIQUE(doc_id,content_version),FOREIGN KEY(doc_id,content_version) REFERENCES doc_versions6(doc_id,version));
        ''')

def text(v,key,limit=500,required=True):return org.clean_text(v,key,limit,required)

def date(v,required=True):
    if v in (None,'') and not required:return None
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Некорректная дата')
    return datetime.date.fromisoformat(v).isoformat()

def ident(v):
    if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Некорректный ID')
    return v

def exact(d,required,optional=()):
    if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')

def same(a,b):return bool(a and b and a['login']==b['login'] and a['role']==b['role'])

def person(a,b):return bool(a and b and a['login']==b['login'])

def identity(v):
    exact(v,{'login','role'});role=text(v['role'],'роль',40);login=text(v['login'],'логин',48)
    if role not in STAFF|ROOT|{'member'}:raise ValueError('Роль недопустима')
    return {'login':login,'role':role}

def identities(values):
    if not isinstance(values,list) or len(values)>20:raise ValueError('Список участников')
    result=[identity(x) for x in values]
    if len({x['login'] for x in result})!=len(result):raise ValueError('Дубликаты участников')
    return result

def decode_document(r):
    if not r:return None
    d=dict(r)
    for k in ('creator','sender','recipient','participants','links'):d[k]=json.loads(d[k]) if d[k] is not None else None
    d['hold']=bool(d['hold']);return d

def raw(c,id):return decode_document(c.execute('SELECT * FROM documents6 WHERE id=?',(id,)).fetchone())

def doc_revision(c,doc_id):
    r=c.execute('SELECT version FROM documents6 WHERE id=?',(doc_id,)).fetchone();return r['version'] if r else None

def member_original(u,r):return r['kind']=='incoming' and r['sender']['role']=='member' and same(u,r['sender'])

def approved_for(c,u,r):
    if u['role']!='member':return []
    return [dict(v) for v in c.execute("SELECT * FROM doc_versions6 WHERE doc_id=? AND state='approved' ORDER BY version",(r['id'],)) if v['recipient'] and same(u,json.loads(v['recipient']))]

def queue_row(c,r,version=None):
    q=c.execute('SELECT * FROM doc_queues6 WHERE doc_id=? AND content_version=?',(r['id'],version if version is not None else r['content_version'])).fetchone()
    if not q:return None
    return {k:q[k] for k in ('state','created_at','transmitted_at','delivered_at')}|{'recipient':json.loads(q['recipient']),'local_only':True}

def version_rows(c,r):return [dict(x) for x in c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? ORDER BY version',(r['id'],))]

def member_versions(c,u,r):
    versions=[]
    if member_original(u,r):
        v=c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? AND version=1',(r['id'],)).fetchone()
        if v:versions.append(dict(v))
    versions += [v for v in approved_for(c,u,r) if v['version'] not in {x['version'] for x in versions}]
    return versions

def version_view(v,member=False,index=None):
    result={k:v[k] for k in ('version','title','body','sha256','stamp','state','approved_at','proof_sha256')}
    result['actor']='Участник' if member else json.loads(v['actor'])
    if not member and v['approved_by']:result['approved_by']=json.loads(v['approved_by'])
    if member:
        result['version']=index;result['state']='approved' if v['state']=='approved' else 'original'
    return result

def visible_versions(c,u,r):return member_versions(c,u,r) if u['role']=='member' else version_rows(c,r)

def file_visible(c,u,r,f,visible_ids=None):
    if u['role']=='uit':return False
    if u['role']!='member':return True
    if f['visibility']!='member':return False
    if visible_ids is None:visible_ids={v['version'] for v in member_versions(c,u,r)}
    return f['content_version'] in visible_ids

def member_state(c,u,r,vs,scope=None):
    if r['state']=='archived':return 'archived'
    approved=[v for v in vs if v['state']=='approved']
    if approved:
        q=scope.queues.get((r['id'],approved[-1]['version'])) if scope else queue_row(c,r,approved[-1]['version'])
        return 'delivered' if q and q['state']=='delivered' else 'approved'
    return 'new' if r['state']=='new' and member_original(u,r) else 'registered'
