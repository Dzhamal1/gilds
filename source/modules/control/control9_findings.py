"""Part9 canonical educational findings. No sanctions, external I/O or act approval.
Inspection/authority decisions are delegated to the narrow schedule adapter.
Every write and act snapshot is bound to the explicit inspection and evidence IDs.
"""
import base64,binascii,hashlib,json,os,re,sqlite3,unicodedata
import app,access,documents6 as doc
from organization import Reject,fail,now,j

BASE='/api/control9/findings'
KINDS={'inspection','selfcontrol','risk'}
MAX_SOURCES=60;MAX_EVIDENCE=100;MAX_MEASURES=30;MAX_PAGE=100
ACTIONS={'attach_source','add_evidence','verify','remediation','verify_remediation','close','recur_propose','recur_approve','recur_reject'}

def enabled():return os.environ.get('GUILD_PART09')=='1'
def policy_for(policy=None):
    if policy is not None:return policy
    try:import control9_schedule
    except ImportError:fail(403,'Модуль назначений проверки недоступен')
    return control9_schedule
def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS findings9(id INTEGER PRIMARY KEY,organization INTEGER NOT NULL REFERENCES entries(id),norm_document TEXT NOT NULL,norm_clause TEXT NOT NULL,norm_key TEXT NOT NULL,subject_key TEXT NOT NULL,subject_norm TEXT NOT NULL,search_norm TEXT NOT NULL,episode INTEGER NOT NULL DEFAULT 1,root_id INTEGER REFERENCES findings9(id),previous_id INTEGER REFERENCES findings9(id),description TEXT NOT NULL,deadline TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('draft','verified','closed')),version INTEGER NOT NULL,creator TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,verified_by TEXT,verification_evidence TEXT,closed_by TEXT,closed_at TEXT,UNIQUE(organization,norm_key,subject_norm,episode));
        CREATE UNIQUE INDEX IF NOT EXISTS findings9_current ON findings9(organization,norm_key,subject_norm) WHERE state!='closed';
        CREATE INDEX IF NOT EXISTS findings9_org ON findings9(organization,id);
        CREATE TABLE IF NOT EXISTS finding_inspections9(finding_id INTEGER NOT NULL REFERENCES findings9(id),inspection_id INTEGER NOT NULL,linked_at TEXT NOT NULL,actor TEXT NOT NULL,PRIMARY KEY(finding_id,inspection_id));
        CREATE INDEX IF NOT EXISTS finding_inspection9_lookup ON finding_inspections9(inspection_id,finding_id);
        CREATE TABLE IF NOT EXISTS finding_sources9(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES findings9(id),inspection_id INTEGER NOT NULL,kind TEXT NOT NULL,source_id INTEGER NOT NULL,source_version INTEGER NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(finding_id,kind,source_id,source_version));
        CREATE INDEX IF NOT EXISTS finding_sources9_parent ON finding_sources9(finding_id,id);
        CREATE TABLE IF NOT EXISTS finding_evidence9(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES findings9(id),inspection_id INTEGER,purpose TEXT NOT NULL CHECK(purpose IN ('observation','remediation')),name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,UNIQUE(finding_id,purpose,sha256));
        CREATE INDEX IF NOT EXISTS finding_evidence9_parent ON finding_evidence9(finding_id,id);
        CREATE TABLE IF NOT EXISTS finding_measures9(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES findings9(id),title TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('open','submitted','returned','verified')),submission TEXT,submitted_by TEXT,reviewed_by TEXT,review_reason TEXT,updated TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS finding_measures9_parent ON finding_measures9(finding_id,id);
        CREATE TABLE IF NOT EXISTS finding_recurrences9(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES findings9(id),inspection_id INTEGER NOT NULL,payload TEXT NOT NULL,sha256 TEXT NOT NULL,proposer TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','approved','rejected')),reason TEXT NOT NULL,created TEXT NOT NULL,reviewer TEXT,review_reason TEXT,reviewed_at TEXT,new_finding_id INTEGER REFERENCES findings9(id));
        CREATE UNIQUE INDEX IF NOT EXISTS finding_recurrence9_pending ON finding_recurrences9(finding_id) WHERE state='pending';
        CREATE TABLE IF NOT EXISTS finding_history9(id INTEGER PRIMARY KEY,finding_id INTEGER NOT NULL REFERENCES findings9(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(finding_id,version));
        ''')
        if 'inspection_id' not in {x[1] for x in c.execute('PRAGMA table_info(finding_evidence9)')}:c.execute('ALTER TABLE finding_evidence9 ADD COLUMN inspection_id INTEGER')

def digest(value):return hashlib.sha256(j(value).encode('utf-8')).hexdigest()
def hbytes(value):return hashlib.sha256(value).hexdigest()
def text(v,name='поле',limit=500):return doc.text(v,name,limit,True)
def normalized(v):return ' '.join(unicodedata.normalize('NFKC',v).casefold().split())
def actor(c,u):
    if not u:fail(401,'Войдите')
    if not isinstance(u,dict) or not {'login','role'}<=set(u):fail(403,'Роль недоступна')
    a=access.active_account(c,u['login'])
    if not a or a['role']!=u['role'] and not access.has_role(c,u):fail(403,'Учётная запись или роль недоступна')
    return {'login':u['login'],'role':u['role']}
def inspection(c,u,id,action,p):
    id=doc.ident(id)
    if not p.can_inspection(c,u,id,action):fail(404 if action=='finding_read' else 403,'Назначение проверки недоступно')
    r=p.inspection_context(c,u,id)
    if not isinstance(r,dict) or r.get('id')!=id or type(r.get('org_id')) is not int or type(r.get('version')) is not int:fail(403,'Область проверки недоступна')
    if not access.target_exists(c,'organization',r['org_id']):fail(404,'Организация недоступна')
    return r

def raw(c,id):
    r=c.execute('SELECT * FROM findings9 WHERE id=?',(id,)).fetchone();return dict(r) if r else None
def links(c,r):return [x['inspection_id'] for x in c.execute('SELECT inspection_id FROM finding_inspections9 WHERE finding_id=? ORDER BY inspection_id',(r['id'],))]
def allowed_ids(c,u,p):
    if not hasattr(p,'readable_inspection_ids'):return set()
    ids=p.readable_inspection_ids(c,u)
    if not isinstance(ids,(list,tuple,set,frozenset)):return set()
    return {i for i in ids if type(i) is int and i>0}
def can_finding(c,u,r,action,p):
    if not r:return False
    if action!='finding_read' and u['role']!='cc':return False
    if u['role']=='member':return False # member sees only separately published act/remediation route
    for id in links(c,r):
        if not p.can_inspection(c,u,id,action):continue
        ctx=p.inspection_context(c,u,id)
        if not ctx or ctx.get('org_id')!=r['organization']:continue
        if u['role']=='kau':
            # Never grant a KAU user all findings on a referred inspection.
            if not any(can_source(c,u,id,s['kind'],s['source_id'],s['source_version'],p) for s in c.execute('SELECT kind,source_id,source_version FROM finding_sources9 WHERE finding_id=? AND inspection_id=? AND kind IN (\'risk\',\'selfcontrol\')',(r['id'],id))):continue
        return True
    return False
def row(c,u,id,p):
    r=raw(c,id)
    if not can_finding(c,u,r,'finding_read',p):fail(404,'Замечание недоступно')
    return r
def need(c,u,r,action,p):
    if not can_finding(c,u,r,action,p):fail(403,'Нет полномочий по замечанию')

def can_source(c,u,inspection_id,kind,id,version,p):
    if hasattr(p,'can_source'):return bool(p.can_source(c,u,inspection_id,kind,id,version))
    # With no explicit cross-source adapter, only the actual selected inspection is permitted.
    if kind!='inspection' or id!=inspection_id:return False
    ctx=p.inspection_context(c,u,id)
    return bool(ctx and ctx.get('version')==version and p.can_inspection(c,u,id,'finding_create'))
def source_snapshot(c,u,ctx,source,p):
    doc.exact(source,{'type','id','version'},{'item_id'});kind=source['type'];id=doc.ident(source['id']);version=doc.ident(source['version']);org_id=ctx['org_id']
    if kind not in KINDS:raise ValueError('Тип источника')
    if not can_source(c,u,ctx['id'],kind,id,version,p):fail(404,'Источник недоступен для этой проверки')
    result={'type':kind,'id':id,'version':version,'org_id':org_id}
    if kind=='inspection':
        if id!=ctx['id'] or version!=ctx['version']:fail(409,'Версия мероприятия изменилась')
        if hasattr(p,'inspection_source_snapshot'):
            return result|p.inspection_source_snapshot(c,u,ctx,source.get('item_id'))
        return result|{'inspection_id':id,'state':ctx.get('state'),'checklist_version':ctx.get('checklist_version')}
    if kind=='selfcontrol':
        ref=c.execute('SELECT f.*,k.org_id,s.public_version,s.snapshot,s.sha256 FROM selfcontrol_referrals7 f JOIN selfcontrol_cases7 k ON k.id=f.case_id JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=k.id WHERE f.id=? AND k.org_id=?',(id,org_id)).fetchone()
        if not ref:fail(404,'Источник недоступен')
        if ref['public_version']!=version:fail(409,'Версия источника изменилась')
        snap=json.loads(ref['snapshot']);ev=json.loads(ref['evidence']);qid=ref['question_id']
        if digest(snap)!=ref['sha256'] or not ev or any(x not in snap['files'] or x['question_id']!=qid for x in ev):fail(409,'Нарушена целостность исходного пакета')
        for x in ev:
            r=c.execute('SELECT content,size,sha256 FROM selfcontrol_files7 WHERE case_id=? AND id=? AND question_id=?',(ref['case_id'],x['id'],qid)).fetchone()
            if not r or r['size']!=x['size'] or r['sha256']!=x['sha256'] or len(r['content'])!=r['size'] or hbytes(r['content'])!=r['sha256']:fail(409,'Нарушена целостность исходного файла')
        return result|{'case_id':ref['case_id'],'submission_id':ref['submission_id'],'question_id':qid,'submission_sha256':ref['sha256'],'evidence':ev,'stamp':ref['stamp']}
    ref=c.execute("SELECT h.*,r.organization,r.contract_id FROM risk_handoffs8 h JOIN risk_cases8 r ON r.id=h.case_id WHERE h.id=? AND r.organization=? AND h.target='kk' AND h.kind='handoff' AND h.state='ready'",(id,org_id)).fetchone()
    if not ref:fail(404,'Пакет КАУ недоступен')
    if ref['case_version']!=version:fail(409,'Версия источника изменилась')
    hist=c.execute('SELECT action,details,stamp FROM risk_history8 WHERE case_id=? AND version=?',(ref['case_id'],version)).fetchone();ids=json.loads(ref['evidence_ids'])
    if not hist or hist['action']!='handoff' or json.loads(hist['details']).get('handoff_id')!=id or not ids or len(ids)>MAX_EVIDENCE:fail(409,'Нарушена целостность исходного пакета')
    ev=[]
    for eid in ids:
        x=c.execute('SELECT * FROM risk_evidence8 WHERE case_id=? AND id=?',(ref['case_id'],doc.ident(eid))).fetchone()
        if not x:fail(409,'Исходное доказательство отсутствует')
        if x['content'] is not None and hbytes(x['content'])!=x['sha256']:fail(409,'Нарушена целостность исходного файла')
        meta={k:x[k] for k in ('id','source','reference','description','name','mime','sha256','stamp')};ev.append({'id':eid,'sha256':digest(meta),'file_sha256':x['sha256']})
    return result|{'case_id':ref['case_id'],'contract_id':ref['contract_id'],'evidence':ev,'stamp':ref['stamp'],'history_sha256':digest(dict(hist))}

def append_source(c,u,r,ctx,source,reason,p):
    if ctx['org_id']!=r['organization']:fail(404,'Источник недоступен')
    snap=source_snapshot(c,u,ctx,source,p)
    if c.execute('SELECT count(*) FROM finding_sources9 WHERE finding_id=?',(r['id'],)).fetchone()[0]>=MAX_SOURCES:fail(409,'Достигнут предел источников')
    if c.execute('SELECT 1 FROM finding_sources9 WHERE finding_id=? AND kind=? AND source_id=? AND source_version=?',(r['id'],snap['type'],snap['id'],snap['version'])).fetchone():fail(409,'Точный источник уже связан')
    c.execute('INSERT OR IGNORE INTO finding_inspections9 VALUES(?,?,?,?)',(r['id'],ctx['id'],now(),j(u)))
    return c.execute('INSERT INTO finding_sources9(finding_id,inspection_id,kind,source_id,source_version,snapshot,sha256,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],ctx['id'],snap['type'],snap['id'],snap['version'],j(snap),digest(snap),j(u),now(),reason)).lastrowid

def event(c,u,r,action,reason,details):
    c.execute('INSERT INTO finding_history9(finding_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],action,j(u),now(),reason,j(details)))
def bump(c,u,r,action,reason,changes=None,details=None):
    changes=dict(changes or {});changes.update(version=r['version']+1,updated=now())
    if c.execute('UPDATE findings9 SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия замечания изменилась')
    result=raw(c,r['id']);event(c,u,result,action,reason,details or {});return result

def evidence_rows(c,r,ids,purpose=None):
    if not isinstance(ids,list) or not ids or len(ids)>MAX_EVIDENCE or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):fail(409,'Нужны конкретные доказательства')
    ph=','.join('?'*len(ids));rows={x['id']:x for x in c.execute(f'SELECT * FROM finding_evidence9 WHERE finding_id=? AND id IN ({ph})',(r['id'],*ids))}
    if len(rows)!=len(ids):fail(404,'Доказательство недоступно')
    result=[]
    for id in ids:
        x=rows[id]
        if purpose and x['purpose']!=purpose:fail(409,'Доказательство не относится к необходимому этапу')
        if not x['content'] or len(x['content'])!=x['size'] or hbytes(x['content'])!=x['sha256']:fail(409,'Нарушена целостность доказательства')
        result.append({k:x[k] for k in ('id','inspection_id','purpose','name','mime','size','sha256','actor','stamp')})
    return result

def measure_rows(c,r):
    return [dict(x)|{'submission':json.loads(x['submission']) if x['submission'] else None,'submitted_by':json.loads(x['submitted_by']) if x['submitted_by'] else None,'reviewed_by':json.loads(x['reviewed_by']) if x['reviewed_by'] else None} for x in c.execute('SELECT * FROM finding_measures9 WHERE finding_id=? ORDER BY id',(r['id'],))]
def measure(c,r,id):
    m=next((x for x in measure_rows(c,r) if x['id']==doc.ident(id)),None)
    if not m:fail(404,'Мера недоступна')
    return m
def independent(u,r,extra=()):
    return u['login']!=json.loads(r['creator'])['login'] and all(u['login']!=x['login'] for x in extra if x)
def sealed_evidence(c,r,stored,purpose):
    if not isinstance(stored,list):fail(409,'Нет проверяемого доказательства')
    current=evidence_rows(c,r,[x['id'] for x in stored],purpose)
    if current!=stored:fail(409,'Доказательство изменилось')
    return current

def recheck_source(c,snap):
    """Revalidate immutable referenced objects, not a mutable current case projection."""
    if snap['type']=='inspection':
        if 'item_id' in snap:
            import control9_schedule as schedule
            schedule.recheck_inspection_source(c,snap)
        return
    if snap['type']=='selfcontrol':
        x=c.execute('SELECT f.case_id,f.submission_id,f.question_id,f.evidence,s.snapshot,s.sha256,s.public_version,k.org_id FROM selfcontrol_referrals7 f JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=f.case_id JOIN selfcontrol_cases7 k ON k.id=f.case_id WHERE f.id=?',(snap['id'],)).fetchone()
        if not x or x['org_id']!=snap['org_id'] or x['case_id']!=snap['case_id'] or x['submission_id']!=snap['submission_id'] or x['question_id']!=snap['question_id'] or x['public_version']!=snap['version'] or x['sha256']!=snap['submission_sha256'] or digest(json.loads(x['snapshot']))!=x['sha256'] or json.loads(x['evidence'])!=snap['evidence']:fail(409,'Нарушена целостность исходного пакета самоконтроля')
        for f in snap['evidence']:
            y=c.execute('SELECT content,size,sha256 FROM selfcontrol_files7 WHERE case_id=? AND id=? AND question_id=?',(x['case_id'],f['id'],x['question_id'])).fetchone()
            if not y or y['size']!=f['size'] or y['sha256']!=f['sha256'] or len(y['content'])!=y['size'] or hbytes(y['content'])!=y['sha256']:fail(409,'Исходный файл самоконтроля изменился')
        return
    if snap['type']=='risk':
        x=c.execute("SELECT h.*,r.organization,r.contract_id FROM risk_handoffs8 h JOIN risk_cases8 r ON r.id=h.case_id WHERE h.id=? AND h.target='kk' AND h.kind='handoff' AND h.state='ready'",(snap['id'],)).fetchone()
        if not x or x['organization']!=snap['org_id'] or x['contract_id']!=snap['contract_id'] or x['case_id']!=snap['case_id'] or x['case_version']!=snap['version'] or json.loads(x['evidence_ids'])!=[v['id'] for v in snap['evidence']]:fail(409,'Исходный пакет КАУ изменился')
        hist=c.execute('SELECT action,details,stamp FROM risk_history8 WHERE case_id=? AND version=?',(x['case_id'],x['case_version'])).fetchone()
        if not hist or digest(dict(hist))!=snap['history_sha256']:fail(409,'История пакета КАУ изменилась')
        for f in snap['evidence']:
            y=c.execute('SELECT * FROM risk_evidence8 WHERE case_id=? AND id=?',(x['case_id'],f['id'])).fetchone()
            if not y:fail(409,'Исходное доказательство КАУ отсутствует')
            meta={k:y[k] for k in ('id','source','reference','description','name','mime','sha256','stamp')}
            if digest(meta)!=f['sha256'] or y['sha256']!=f['file_sha256'] or y['content'] is not None and hbytes(y['content'])!=y['sha256']:fail(409,'Доказательство КАУ изменилось')

def source_rows(c,r,verify=False):
    out=[]
    for x in c.execute('SELECT * FROM finding_sources9 WHERE finding_id=? ORDER BY id',(r['id'],)):
        a=dict(x);a['snapshot']=json.loads(a['snapshot']);a['actor']=json.loads(a['actor'])
        if verify:
            if digest(a['snapshot'])!=a['sha256']:fail(409,'Нарушена целостность источника')
            recheck_source(c,a['snapshot'])
        out.append(a)
    return out

def create(c,u,d,p):
    doc.exact(d,{'inspection_id','norm','subject_key','description','source','deadline','measures','reason'});ctx=inspection(c,u,d['inspection_id'],'finding_create',p)
    if u['role']!='cc':fail(403,'Только назначенный проверяющий КК')
    if ctx.get('state') in {'cancelled','closed'}:fail(409,'Нельзя создать замечание для отменённой или закрытой проверки')
    doc.exact(d['norm'],{'document','clause'});nd=text(d['norm']['document'],'документ',500);nc=text(d['norm']['clause'],'пункт',160);nk=j([normalized(nd),normalized(nc)])
    subject=text(d['subject_key'],'устойчивый ключ предмета',300);sn=normalized(subject);description=text(d['description'],'описание',4000);deadline=doc.date(d['deadline']);reason=text(d['reason'],'основание',2000)
    measures=d['measures']
    if not isinstance(measures,list) or not 1<=len(measures)<=MAX_MEASURES:raise ValueError('Перечень мер')
    measures=[text(x,'мера устранения',1000) for x in measures]
    if len({normalized(x) for x in measures})!=len(measures):raise ValueError('Повторяющиеся меры')
    existing=c.execute('SELECT * FROM findings9 WHERE organization=? AND norm_key=? AND subject_norm=? ORDER BY episode DESC LIMIT 1',(ctx['org_id'],nk,sn)).fetchone()
    if existing:
        if can_finding(c,u,dict(existing),'finding_read',p):fail(409,'Точное замечание уже существует; свяжите источник в доступной карточке')
        fail(409,'Не удалось сохранить замечание; требуется независимая проверка КК')
    stamp=now();id=c.execute("INSERT INTO findings9(organization,norm_document,norm_clause,norm_key,subject_key,subject_norm,search_norm,description,deadline,state,version,creator,created,updated) VALUES(?,?,?,?,?,?,?,?,?,'draft',1,?,?,?)",(ctx['org_id'],nd,nc,nk,subject,sn,normalized(' '.join([nd,nc,subject,description])),description,deadline,j(u),stamp,stamp)).lastrowid
    r=raw(c,id);sid=append_source(c,u,r,ctx,d['source'],reason,p)
    c.executemany("INSERT INTO finding_measures9(finding_id,title,state,updated) VALUES(?,?,'open',?)",[(id,x,stamp) for x in measures]);event(c,u,r,'create',reason,{'source_id':sid})
    return 201,detail(c,u,r,p)

def perform(c,u,r,d,p):
    if not isinstance(d,dict):raise ValueError('Действие')
    a=d.get('action');required={'action','version','reason'};extras={'attach_source':{'inspection_id','source'},'add_evidence':{'purpose','name','mime','content_b64'},'verify':{'evidence_ids'},'remediation':{'measure_id','evidence_ids'},'verify_remediation':{'measure_id','outcome'},'close':set(),'recur_propose':{'inspection_id','source','description','deadline','measures'},'recur_approve':{'proposal_id'},'recur_reject':{'proposal_id'}}
    if a not in ACTIONS:raise ValueError('Действие')
    doc.exact(d,required|extras[a],{'inspection_id'} if a=='add_evidence' else set());reason=text(d['reason'],'основание',2000)
    if doc.ident(d['version'])!=r['version']:fail(409,'Версия изменилась')
    if r['state']=='closed' and a not in {'attach_source','recur_propose','recur_approve','recur_reject'}:fail(409,'Замечание закрыто; повторный эпизод требует отдельного решения')
    changes={};details={}
    if not all(p.can_inspection(c,u,i,'finding_read') for i in links(c,r)):fail(404,'Замечание недоступно для изменения')
    if a in {'recur_propose','recur_approve','recur_reject'}:return recurrence(c,u,r,d,reason,p)
    if a=='attach_source':
        need(c,u,r,'finding_create',p);i=doc.ident(d['inspection_id'])
        if not p.can_inspection(c,u,i,'finding_read'):fail(404,'Источник недоступен')
        ctx=inspection(c,u,i,'finding_create',p);sid=append_source(c,u,r,ctx,d['source'],reason,p);details={'source_id':sid}
    elif a=='add_evidence':
        need(c,u,r,'finding_evidence',p);purpose=d['purpose']
        if purpose not in {'observation','remediation'} or purpose=='remediation' and r['state']!='verified':fail(409,'Недоступный этап доказательства')
        name=text(d['name'],'имя файла',120);mime=d['mime'];b=d['content_b64']
        if not isinstance(b,str) or len(b)>(doc.MAX_FILE+2)//3*4:raise ValueError('Размер доказательства')
        bytes_=base64.b64decode(b,validate=True)
        if not 0<len(bytes_)<=doc.MAX_FILE:raise ValueError('Размер доказательства')
        doc.verify_file(name,mime,bytes_)
        if c.execute('SELECT count(*) FROM finding_evidence9 WHERE finding_id=?',(r['id'],)).fetchone()[0]>=MAX_EVIDENCE:fail(409,'Предел доказательств')
        scope_id=doc.ident(d['inspection_id']) if d.get('inspection_id') is not None else next((i for i in links(c,r) if p.can_inspection(c,u,i,'finding_evidence')),None)
        if scope_id not in links(c,r) or not p.can_inspection(c,u,scope_id,'finding_evidence'):fail(404,'Назначение доказательства недоступно')
        sha=hbytes(bytes_);eid=c.execute('INSERT INTO finding_evidence9(finding_id,inspection_id,purpose,name,mime,size,sha256,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(r['id'],scope_id,purpose,name,mime,len(bytes_),sha,bytes_,j(u),now(),reason)).lastrowid;details={'evidence_id':eid,'sha256':sha}
    elif a=='verify':
        need(c,u,r,'finding_verify',p)
        if r['state']!='draft':fail(409,'Неверный этап проверки')
        proof=evidence_rows(c,r,d['evidence_ids'],'observation');source_rows(c,r,True)
        if not independent(u,r,[json.loads(x['actor']) for x in proof]):fail(403,'Нужна независимая проверка доказательств')
        changes={'state':'verified','verified_by':j(u),'verification_evidence':j(proof)};details={'evidence':proof}
    elif a=='remediation':
        need(c,u,r,'finding_remediate',p);m=measure(c,r,d['measure_id'])
        if r['state']!='verified' or m['state'] not in {'open','returned'}:fail(409,'Мера не на этапе устранения')
        proof=evidence_rows(c,r,d['evidence_ids'],'remediation')
        c.execute("UPDATE finding_measures9 SET state='submitted',submission=?,submitted_by=?,reviewed_by=NULL,review_reason=NULL,updated=? WHERE id=?",(j(proof),j(u),now(),m['id']));details={'measure_id':m['id'],'evidence':proof}
    elif a=='verify_remediation':
        need(c,u,r,'finding_verify',p);m=measure(c,r,d['measure_id'])
        if r['state']!='verified' or m['state']!='submitted' or d['outcome'] not in {'accepted','returned'}:fail(409,'Неверный этап проверки меры')
        proof=sealed_evidence(c,r,m['submission'],'remediation')
        if not independent(u,r,[m['submitted_by'],*[json.loads(x['actor']) for x in proof]]):fail(403,'Нужна независимая проверка меры')
        c.execute('UPDATE finding_measures9 SET state=?,reviewed_by=?,review_reason=?,updated=? WHERE id=?',('verified' if d['outcome']=='accepted' else 'returned',j(u),reason,now(),m['id']));details={'measure_id':m['id'],'outcome':d['outcome'],'evidence':proof}
    elif a=='close':
        need(c,u,r,'finding_close',p);measures=measure_rows(c,r)
        if r['state']!='verified' or not measures or any(x['state']!='verified' or not x['reviewed_by'] for x in measures):fail(409,'Не все меры проверены')
        if not independent(u,r,[m['submitted_by'] for m in measures]):fail(403,'Нужно независимое компетентное решение')
        sealed_evidence(c,r,json.loads(r['verification_evidence']),'observation');source_rows(c,r,True)
        for m in measures:sealed_evidence(c,r,m['submission'],'remediation')
        changes={'state':'closed','closed_by':j(u),'closed_at':now()};details={'measure_ids':[x['id'] for x in measures],'nonlegal':True}
    return detail(c,u,bump(c,u,r,a,reason,changes,details),p)

def recurrence_rows(c,r):
    return [dict(x)|{'payload':json.loads(x['payload']),'proposer':json.loads(x['proposer']),'reviewer':json.loads(x['reviewer']) if x['reviewer'] else None} for x in c.execute('SELECT * FROM finding_recurrences9 WHERE finding_id=? ORDER BY id',(r['id'],))]
def recurrence(c,u,r,d,reason,p):
    if r['state']!='closed':fail(409,'Повторный эпизод возможен только после закрытия')
    if c.execute('SELECT 1 FROM findings9 WHERE organization=? AND norm_key=? AND subject_norm=? AND episode>?',(r['organization'],r['norm_key'],r['subject_norm'],r['episode'])).fetchone():fail(409,'Уже существует следующий эпизод')
    a=d['action']
    if a=='recur_propose':
        if u['role']!='cc':fail(403,'Только назначенный проверяющий КК')
        ctx=inspection(c,u,d['inspection_id'],'finding_create',p)
        if ctx['org_id']!=r['organization'] or ctx['id'] in links(c,r):fail(409,'Нужно новое мероприятие той же организации')
        snap=source_snapshot(c,u,ctx,d['source'],p)
        measures=d['measures']
        if not isinstance(measures,list) or not 1<=len(measures)<=MAX_MEASURES:raise ValueError('Перечень мер')
        measures=[text(x,'мера',1000) for x in measures]
        if len(set(map(normalized,measures)))!=len(measures):raise ValueError('Дубли мер')
        payload={'inspection_id':ctx['id'],'source':d['source'],'snapshot':snap,'description':text(d['description'],'описание',4000),'deadline':doc.date(d['deadline']),'measures':measures}
        rid=c.execute("INSERT INTO finding_recurrences9(finding_id,inspection_id,payload,sha256,proposer,state,reason,created) VALUES(?,?,?,?,?,'pending',?,?)",(r['id'],ctx['id'],j(payload),digest(payload),j(u),reason,now())).lastrowid
        return detail(c,u,bump(c,u,r,a,reason,details={'proposal_id':rid}),p)
    q=next((x for x in recurrence_rows(c,r) if x['id']==doc.ident(d['proposal_id'])),None)
    if not q:fail(404,'Предложение недоступно')
    if q['state']!='pending':fail(409,'Предложение уже рассмотрено')
    if u['role']!='cc' or u['login']==q['proposer']['login']:fail(403,'Нужно независимое назначение КК')
    ctx=inspection(c,u,q['inspection_id'],'finding_verify',p)
    if ctx['org_id']!=r['organization']:fail(404,'Предложение недоступно')
    payload=q['payload']
    if digest(payload)!=q['sha256']:fail(409,'Нарушена целостность предложения')
    if a=='recur_reject':
        c.execute("UPDATE finding_recurrences9 SET state='rejected',reviewer=?,review_reason=?,reviewed_at=? WHERE id=?",(j(u),reason,now(),q['id']))
        return detail(c,u,bump(c,u,r,a,reason,details={'proposal_id':q['id']}),p)
    original=actor(c,q['proposer']);original_ctx=inspection(c,original,ctx['id'],'finding_create',p)
    if source_snapshot(c,original,original_ctx,payload['source'],p)!=payload['snapshot']:fail(409,'Исходный факт или версия изменились; подайте новое предложение')
    stamp=now();newid=c.execute("INSERT INTO findings9(organization,norm_document,norm_clause,norm_key,subject_key,subject_norm,search_norm,episode,root_id,previous_id,description,deadline,state,version,creator,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'draft',1,?,?,?)",(r['organization'],r['norm_document'],r['norm_clause'],r['norm_key'],r['subject_key'],r['subject_norm'],normalized(' '.join([r['norm_document'],r['norm_clause'],r['subject_key'],payload['description']])),r['episode']+1,r['root_id'] or r['id'],r['id'],payload['description'],payload['deadline'],j(original),stamp,stamp)).lastrowid
    new=raw(c,newid);sid=append_source(c,original,new,original_ctx,payload['source'],q['reason'],p)
    c.executemany("INSERT INTO finding_measures9(finding_id,title,state,updated) VALUES(?,?,'open',?)",[(newid,x,stamp) for x in payload['measures']]);event(c,u,new,'recurrence_created',reason,{'proposal_id':q['id'],'previous_id':r['id'],'source_id':sid})
    c.execute("UPDATE finding_recurrences9 SET state='approved',reviewer=?,review_reason=?,reviewed_at=?,new_finding_id=? WHERE id=?",(j(u),reason,now(),newid,q['id']));bump(c,u,r,a,reason,details={'proposal_id':q['id'],'new_finding_id':newid})
    return detail(c,u,new,p)

def detail(c,u,r,p):
    a={k:r[k] for k in ('id','organization','subject_key','description','deadline','state','version','created','updated','closed_at')};a['norm']={'document':r['norm_document'],'clause':r['norm_clause']};a['local_only']=True;a['inspection_ids']=[i for i in links(c,r) if p.can_inspection(c,u,i,'finding_read')];a['canonical_id']=r['root_id'] or r['id'];a['episode']=r['episode'];a['previous_id']=r['previous_id']
    if u['role']=='kau' or len(a['inspection_ids'])!=len(links(c,r)):
        a['sources']=[x for x in source_rows(c,r) if x['inspection_id'] in a['inspection_ids']] if u['role']!='kau' else []
        a['evidence']=[];a['history']=[];a['measures']=[];a['recurrences']=[];a['capabilities']={}
        return a # partial scope cannot expose shared verification, evidence, history or mutate canonical finding
    a['sources']=source_rows(c,r);a['evidence']=[dict(x)|{'actor':json.loads(x['actor'])} for x in c.execute('SELECT id,inspection_id,purpose,name,mime,size,sha256,actor,stamp,reason FROM finding_evidence9 WHERE finding_id=? ORDER BY id',(r['id'],))]
    a['recurrences']=[x for x in recurrence_rows(c,r) if p.can_inspection(c,u,x['inspection_id'],'finding_read')];a['measures']=measure_rows(c,r);a['verification_evidence']=json.loads(r['verification_evidence']) if r['verification_evidence'] else None
    a['history']=[dict(x)|{'actor':json.loads(x['actor']),'details':json.loads(x['details'])} for x in c.execute('SELECT version,action,actor,stamp,reason,details FROM finding_history9 WHERE finding_id=? ORDER BY version',(r['id'],))]
    a['capabilities']={action:can_finding(c,u,r,perm,p) and (r['state']!='closed' or action=='attach_source') for action,perm in {'attach_source':'finding_create','add_evidence':'finding_evidence','verify':'finding_verify','remediation':'finding_remediate','verify_remediation':'finding_verify','close':'finding_close'}.items()};a['capabilities']['recur_propose']=r['state']=='closed' and u['role']=='cc' and any(p.can_inspection(c,u,i,'finding_create') for i in allowed_ids(c,u,p) if i not in a['inspection_ids']);a['capabilities']['recur_approve']=a['capabilities']['recur_reject']=r['state']=='closed' and any(x['state']=='pending' and u['login']!=x['proposer']['login'] and p.can_inspection(c,u,x['inspection_id'],'finding_verify') for x in a['recurrences']);a['capabilities']['verify'] &= r['state']=='draft';a['capabilities']['remediation'] &= r['state']=='verified';a['capabilities']['verify_remediation'] &= any(x['state']=='submitted' for x in a['measures']);a['capabilities']['close'] &= r['state']=='verified' and all(x['state']=='verified' for x in a['measures']);return a

def act_snapshot(c,u,inspection_id,finding_ids,policy=None):
    """Immutable manifest only: no approval/signing or automatically selected findings."""
    if not enabled():fail(403,'Режим недоступен')
    p=policy_for(policy);u=actor(c,u);ctx=inspection(c,u,inspection_id,'finding_act_snapshot',p)
    if not isinstance(finding_ids,list) or len(finding_ids)>100 or any(type(i) is not int or i<1 for i in finding_ids) or len(set(finding_ids))!=len(finding_ids):raise ValueError('Явный список замечаний')
    if not finding_ids and c.execute('SELECT 1 FROM finding_inspections9 WHERE inspection_id=? LIMIT 1',(inspection_id,)).fetchone():fail(409,'Нельзя обозначить чистую проверку при наличии связанных замечаний')
    out=[]
    for id in finding_ids:
        # Trusted act adapter: an exact assigned act snapshot grant is separate
        # from generic finding read. Never expose this adapter as a public list.
        r=raw(c,doc.ident(id))
        if not r or ctx['org_id']!=r['organization'] or inspection_id not in links(c,r):fail(404,'Замечание не связано с проверкой')
        if r['state'] not in {'verified','closed'} or not r['verification_evidence']:fail(409,'Замечание не проверено')
        proof=[x for x in sealed_evidence(c,r,json.loads(r['verification_evidence']),'observation') if x['inspection_id']==inspection_id];sources=[x for x in source_rows(c,r,True) if x['inspection_id']==inspection_id]
        if not proof or not sources:fail(409,'Нет проверенного комплекта доказательств именно этой проверки')
        out.append({'id':id,'version':r['version'],'organization':r['organization'],'canonical_id':r['root_id'] or id,'episode':r['episode'],'verified_by':json.loads(r['verified_by']),'norm':{'document':r['norm_document'],'clause':r['norm_clause']},'subject_key':r['subject_key'],'description':r['description'],'deadline':r['deadline'],'state':r['state'],'evidence':[ {k:x[k] for k in ('id','sha256','name','size')} for x in proof],'sources':[{k:x[k] for k in ('id','kind','source_id','source_version','sha256')} for x in sources]})
    return {'inspection_id':inspection_id,'inspection_version':ctx['version'],'findings':out,'sha256':digest(out),'local_only':True}

def closure_snapshot(c,u,inspection_id,finding_ids,policy=None):
    p=policy_for(policy);base=act_snapshot(c,u,inspection_id,finding_ids,p)
    if not finding_ids:fail(409,'Нет выбранных замечаний для проверки устранения')
    for item in base['findings']:
        r=raw(c,item['id']);measures=measure_rows(c,r)
        if r['state']!='closed' or not r['closed_by'] or not measures or any(x['state']!='verified' or not x['reviewed_by'] for x in measures):fail(409,'Устранение не подтверждено')
        item['closed_by']=json.loads(r['closed_by']);item['closed_at']=r['closed_at'];item['measures']=[]
        for m in measures:
            evidence=[x for x in sealed_evidence(c,r,m['submission'],'remediation') if x['inspection_id']==inspection_id]
            if not evidence:fail(409,'Нет подтверждения устранения для этой проверки')
            item['measures'].append({'id':m['id'],'title':m['title'],'state':m['state'],'reviewed_by':m['reviewed_by'],'evidence':[{k:x[k] for k in ('id','sha256','name','size')} for x in evidence]})
    base['sha256']=digest(base['findings']);return base

def listing(c,u,q,p):
    doc.exact(q,set(),{'inspection_id','state','q','limit','offset'})
    def scalar(key,default=''):
        v=q.get(key,default);return v[0] if isinstance(v,list) and len(v)==1 else v
    limit=int(scalar('limit',MAX_PAGE));offset=int(scalar('offset',0));state=scalar('state');needle=scalar('q');iid=scalar('inspection_id')
    if not 1<=limit<=MAX_PAGE or not 0<=offset<=100000 or state not in {'','draft','verified','closed'} or not isinstance(needle,str) or len(needle)>300:raise ValueError('Фильтр')
    if hasattr(p,'finding_scope_sql') and u['role']!='member':
        # Production scheduler supplies exactly the live finding-read scope as SQL. No Python per-inspection context reconstruction.
        scope,params=p.finding_scope_sql(c,u);params=dict(params)
        where=["EXISTS(SELECT 1 FROM finding_inspections9 f JOIN ("+scope+") s ON f.inspection_id=s.id AND s.organization=r.organization WHERE f.finding_id=r.id)"]
        if iid:
            id=int(iid)
            if id not in allowed_ids(c,u,p):fail(404,'Проверка недоступна')
            where.append('EXISTS(SELECT 1 FROM finding_inspections9 fi JOIN ('+scope+') s ON fi.inspection_id=s.id AND s.organization=r.organization WHERE fi.finding_id=r.id AND fi.inspection_id=:f_iid)');params['f_iid']=id
        if u['role']=='kau':
            # Current schedule matrix grants no generic finding_read to KAU; future explicit referral permission must still pass narrow per-source checks.
            where.append('0')
        if state:where.append('r.state=:f_state');params['f_state']=state
        if needle:where.append('instr(r.search_norm,:f_needle)>0');params['f_needle']=normalized(needle)
        sql=' FROM findings9 r WHERE '+' AND '.join('('+x+')' for x in where)
        total=c.execute('SELECT COUNT(*)'+sql,params).fetchone()[0];rows=[dict(r) for r in c.execute('SELECT r.*'+sql+' ORDER BY r.id DESC LIMIT :f_limit OFFSET :f_offset',params|{'f_limit':limit,'f_offset':offset})]
    else:
        ids=allowed_ids(c,u,p)
        if iid:
            id=int(iid)
            if id not in ids:fail(404,'Проверка недоступна')
            ids={id}
        if not ids or u['role']=='member':return {'items':[],'total':0,'limit':limit,'offset':offset}
        # Injectable legacy/test policy seam: exact inspection/owner pairs; production uses SQL above.
        scopes=[]
        for id in sorted(ids):
            ctx=p.inspection_context(c,u,id) if p.can_inspection(c,u,id,'finding_read') else None
            if ctx and ctx.get('id')==id and type(ctx.get('org_id')) is int:scopes.append([id,ctx['org_id']])
        where=["EXISTS(SELECT 1 FROM finding_inspections9 f JOIN json_each(?) s ON f.inspection_id=json_extract(s.value,'$[0]') WHERE f.finding_id=r.id AND r.organization=json_extract(s.value,'$[1]'))"];args=[j(scopes)]
        if state:where.append('r.state=?');args.append(state)
        if needle:where.append('instr(r.search_norm,?)>0');args.append(normalized(needle))
        sql=' FROM findings9 r WHERE '+' AND '.join('('+x+')' for x in where)
        if u['role']=='kau':
            total=0;rows=[]
            cursor=c.execute('SELECT r.*'+sql+' ORDER BY r.id DESC',args)
            while batch:=cursor.fetchmany(MAX_PAGE):
                for row in batch:
                    r=dict(row)
                    if not can_finding(c,u,r,'finding_read',p):continue
                    if offset<=total<offset+limit:rows.append(r)
                    total+=1
        else:
            total=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0];rows=[dict(r) for r in c.execute('SELECT r.*'+sql+' ORDER BY r.id DESC LIMIT ? OFFSET ?',(*args,limit,offset))]
    return {'items':[{k:r[k] for k in ('id','organization','subject_key','description','deadline','state','version')}|{'norm':{'document':r['norm_document'],'clause':r['norm_clause']},'local_only':True,'canonical_id':r['root_id'] or r['id'],'episode':r['episode'],'previous_id':r['previous_id']} for r in rows],'total':total,'limit':limit,'offset':offset}

def get(c,u,path,q,policy=None):
    c.execute('SAVEPOINT finding9_read')
    try:
        if not enabled():fail(403,'Режим недоступен')
        p=policy_for(policy);u=actor(c,u)
        if path==BASE:return 200,listing(c,u,q,p)
        m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
        if not m:fail(404,'Не найдено')
        if q:raise ValueError('Фильтр')
        r=row(c,u,int(m[1]),p)
        if m[2]:
            if u['role']=='kau' or not all(p.can_inspection(c,u,i,'finding_read') for i in links(c,r)):fail(404,'Файл недоступен')
            f=evidence_rows(c,r,[int(m[2])])[0];payload=c.execute('SELECT content FROM finding_evidence9 WHERE finding_id=? AND id=?',(r['id'],f['id'])).fetchone()[0];return 200,payload,f['mime'],f['name']
        return 200,detail(c,u,r,p)
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError,sqlite3.OperationalError):return 400,{'error':'Некорректный запрос или недоступный источник'}
    finally:c.execute('RELEASE finding9_read')

def post(c,u,path,d,policy=None):
    if not enabled():return 403,{'error':'Режим недоступен'}
    c.execute('SAVEPOINT finding9_change')
    try:
        p=policy_for(policy);u=actor(c,u)
        if path==BASE:result=create(c,u,d,p)
        else:
            m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/action',path)
            if not m:fail(404,'Не найдено')
            result=200,perform(c,u,row(c,u,int(m[1]),p),d,p)
        c.execute('RELEASE finding9_change');return result
    except Exception as e:
        c.execute('ROLLBACK TO finding9_change');c.execute('RELEASE finding9_change')
        if isinstance(e,Reject):return e.status,{'error':e.message}
        if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Точный дубликат или конфликт связей'}
        if isinstance(e,sqlite3.OperationalError) and ('locked' in str(e).lower() or 'busy' in str(e).lower()):return 409,{'error':'Запись изменилась; обновите карточку'}
        if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,UnicodeError,binascii.Error,sqlite3.OperationalError)):return 400,{'error':'Некорректные данные или недоступный источник'}
        raise
