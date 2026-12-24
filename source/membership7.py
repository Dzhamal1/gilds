"""Local-only membership case lifecycle. All authority is delegated to the narrow T2 policy."""
import base64,binascii,datetime,hashlib,json,os,re,sqlite3
from collections import Counter
from decimal import Decimal,InvalidOperation
import app,organization as org,documents6 as doc
from organization import Reject,fail,now,j

BASE='/api/membership7/cases'
KINDS={'accept','reapply','level_change','exit','exclusion','level_correction'}
STATES={'draft','submitted','registered','returned','checked','kk_confirmed','finance_confirmed','council_recorded','council_signed','council_decided','notified','payment_expired','payment_extension_recorded','payment_extension_signed','correction_initiated','correction_registered','correction_referred','correction_reviewed','correction_blocked','correction_certified','correction_ordered','correction_prepared','applied','refused'}
TERMINAL={'applied','refused','payment_expired'}
ACTIONS={'revise','submit','register','return','requirement','check','kk_confirm','finance_confirm','finance_reopen','council_decide','council_sign','council_certify','council_reopen','payment_extend','payment_expire','notify','apply','assign','acknowledge'}
CORRECTION_STEPS={
 'correction_initiate':('submitted','director','correction_initiated'),
 'correction_register':('correction_initiated','council_secretary','correction_registered'),
 'correction_refer':('correction_registered','president','correction_referred'),
 'correction_review':('correction_referred','deputy_council','correction_reviewed'),
 'correction_block':('correction_reviewed','president','correction_blocked'),
 'correction_certificate':('correction_blocked','accountant','correction_certified'),
 'correction_order':('correction_certified','president','correction_ordered'),
 'correction_prepare':('correction_ordered','uit','correction_prepared'),
 'correction_notify':('correction_prepared','director','applied')}
ACTIONS|=set(CORRECTION_STEPS)
INBOX=ACTIONS-{'revise','assign','acknowledge','requirement'}
APPLICANTS={'applicant','member'}
ACTION_ROLES={'revise':APPLICANTS|{'apu'},'submit':APPLICANTS|{'apu'},'register':{'apu'},'return':{'apu','cc','accountant','council'},'requirement':{'apu'},'check':{'apu'},'kk_confirm':{'cc'},'finance_confirm':{'accountant'},'finance_reopen':{'accountant'},'council_decide':{'council'},'council_sign':{'president'},'council_certify':{'council_secretary'},'council_reopen':{'council'},'payment_extend':{'council'},'payment_expire':{'accountant'},'notify':{'apu'},'apply':{'uit'},'assign':{'apu','president'},'acknowledge':APPLICANTS}
ACTION_ROLES.update({a:{v[1]} for a,v in CORRECTION_STEPS.items()})
REVIEW_ROLES={'apu','cc','accountant','council'}
TEMPLATE_VERSION=1
NEXT={'draft':'applicant','submitted':'apu','registered':'apu','returned':'applicant','checked':'cc','kk_confirmed':'council','finance_confirmed':'uit','council_recorded':'president','council_signed':'council_secretary','council_decided':'apu','notified':'accountant','payment_expired':None,'payment_extension_recorded':'president','payment_extension_signed':'council_secretary','applied':None,'refused':None}
JSON_FIELDS={'levels','requirements','checks','payments','decision','actors','acknowledgments','copied_fields'}
FIELDS={'state','org_id','title','representative','levels','deadline','responsible','registered_at','requirements','checks','payments','decision','actors','acknowledgments','notified_at','applied_at'}
MAX_FILE=doc.MAX_FILE

def policy():
    import membership7_access
    return membership7_access

def enabled():return os.environ.get('GUILD_PART07')=='1'
def today():return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
def text(v,name='поле',limit=500,required=True):return None if v is None and not required else org.clean_text(v,name,limit,required)
def exact(d,required,optional=()):return doc.exact(d,required,optional)
def ident(v):return doc.ident(v)
def date(v,required=True):return doc.date(v,required)
def actor(c,u):return policy().actor(c,u)
def can(c,u,r,action):return bool(policy().can_case(c,u,r,action))

def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS membership_cases7(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL,technical_version INTEGER NOT NULL DEFAULT 1,previous_case_id INTEGER REFERENCES membership_cases7(id),copied_fields TEXT NOT NULL DEFAULT '[]',org_id INTEGER REFERENCES entries(id),applicant_login TEXT,created_by TEXT NOT NULL,source TEXT NOT NULL,title TEXT NOT NULL,inn TEXT NOT NULL,ogrn TEXT NOT NULL,subject_type TEXT NOT NULL,representative TEXT NOT NULL,levels TEXT NOT NULL,responsible TEXT,deadline TEXT,registered_at TEXT,template_version INTEGER NOT NULL,requirements TEXT NOT NULL,checks TEXT NOT NULL,payments TEXT NOT NULL,decision TEXT,actors TEXT NOT NULL,acknowledgments TEXT NOT NULL,notified_at TEXT,applied_at TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS membership_cases7_state ON membership_cases7(state,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_inn ON membership_cases7(inn,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_ogrn ON membership_cases7(ogrn,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_org ON membership_cases7(org_id,id);
        CREATE INDEX IF NOT EXISTS membership_cases7_applicant ON membership_cases7(applicant_login,id);
        CREATE UNIQUE INDEX IF NOT EXISTS membership_cases7_open_inn ON membership_cases7(inn) WHERE state NOT IN ('applied','refused','payment_expired');
        CREATE UNIQUE INDEX IF NOT EXISTS membership_cases7_open_ogrn ON membership_cases7(ogrn) WHERE state NOT IN ('applied','refused','payment_expired');
        CREATE TABLE IF NOT EXISTS membership_events7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES membership_cases7(id),version INTEGER NOT NULL,public_version INTEGER,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,state TEXT NOT NULL,recipient_role TEXT,details TEXT NOT NULL,snapshot TEXT NOT NULL,public INTEGER NOT NULL,UNIQUE(case_id,version));
        CREATE INDEX IF NOT EXISTS membership_events7_public ON membership_events7(case_id,public,version);
        CREATE TABLE IF NOT EXISTS membership_files7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES membership_cases7(id),case_version INTEGER NOT NULL,requirement_id TEXT,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,visibility TEXT NOT NULL,content BLOB NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS membership_files7_card ON membership_files7(case_id,id);
        CREATE INDEX IF NOT EXISTS membership_files7_req ON membership_files7(case_id,requirement_id,id);
        ''')
        c.execute('DROP INDEX IF EXISTS membership_cases7_open_inn')
        c.execute('DROP INDEX IF EXISTS membership_cases7_open_ogrn')
        c.execute("CREATE UNIQUE INDEX membership_cases7_open_inn ON membership_cases7(inn) WHERE state NOT IN ('applied','refused','payment_expired')")
        c.execute("CREATE UNIQUE INDEX membership_cases7_open_ogrn ON membership_cases7(ogrn) WHERE state NOT IN ('applied','refused','payment_expired')")
        columns={r['name'] for r in c.execute('PRAGMA table_info(membership_cases7)')}
        for key,definition in [('technical_version','INTEGER NOT NULL DEFAULT 1'),('previous_case_id','INTEGER REFERENCES membership_cases7(id)'),('copied_fields',"TEXT NOT NULL DEFAULT '[]'")]:
            if key not in columns:c.execute('ALTER TABLE membership_cases7 ADD COLUMN '+key+' '+definition)

def decode(r):
    if not r:return None
    a=dict(r)
    for key in JSON_FIELDS:
        a[key]=json.loads(a[key]) if a[key] is not None else None
    return a

def raw(c,id):return decode(c.execute('SELECT * FROM membership_cases7 WHERE id=?',(id,)).fetchone())
def row(c,u,id,action='read'):
    r=raw(c,id)
    if not r or not can(c,u,r,'read'):fail(404,'Дело недоступно')
    if action!='read' and not can(c,u,r,action):fail(403,'Действие недоступно')
    return r

def level_values(value,kind):
    exact(value,{'level_vv','level_odo'});out={}
    for key,v in value.items():
        if v is None:
            if key=='level_vv' and kind not in {'exit','exclusion'}:raise ValueError('Укажите заявленный уровень ВВ')
            out[key]=None
        elif type(v) is int and 1<=v<=99:out[key]=v
        else:raise ValueError('Учебный уровень ответственности')
    return out

def template(kind,levels):
    # Illustrative versioned checklist, not asserted statutory requirements/tariffs.
    rows=[('application','Учебное заявление/основание',True),('identity','Учебное подтверждение реквизитов',True)]
    if kind in {'accept','reapply','level_change'}:
        rows.extend([('qualification','Учебное подтверждение заявленного уровня ВВ',True),('odo','Учебное подтверждение заявленного уровня ОДО',levels.get('level_odo') is not None)])
    if kind in {'exit','exclusion'}:rows.append(('grounds','Учебное основание прекращения членства',True))
    return [{'id':k,'title':t,'applicable':a,'conditional':k=='odo','status':'missing' if a else 'not_applicable','file_id':None,'sha256':None,'reason':None,'stamp':None,'actor':None,'revision':1} for k,t,a in rows]

def templates():return {'version':TEMPLATE_VERSION,'local_only':True,'note':'Учебные перечни и отметки, не нормативные требования.', 'items':[{'kind':k,'requirements':template(k,{'level_odo':None})} for k in sorted(KINDS)]}

def filemeta(c,r,u):
    if u['role']=='uit':return []
    query='SELECT id,case_version,requirement_id,name,mime,size,sha256,visibility,actor,role,stamp,reason FROM membership_files7 WHERE case_id=?'
    if u['role'] in APPLICANTS:query+=" AND visibility='applicant'"
    out=[]
    for f in c.execute(query+' ORDER BY id',(r['id'],)):
        a=dict(f)
        if u['role'] in APPLICANTS:
            for k in ('actor','role','reason','case_version'):a.pop(k,None)
        out.append(a)
    return out

def file_row(c,u,r,id):
    f=c.execute('SELECT * FROM membership_files7 WHERE case_id=? AND id=?',(r['id'],ident(id))).fetchone()
    if not f or u['role']=='uit' or u['role'] in APPLICANTS and f['visibility']!='applicant':fail(404,'Файл недоступен')
    if not f['content'] or len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность доказательства')
    return f

def evidence(c,u,r,id,requirement=None,own=False):
    f=file_row(c,u,r,id)
    if requirement is not None and f['requirement_id']!=requirement:fail(409,'Доказательство не относится к позиции')
    if own and f['actor']!=u['login']:fail(409,'Загрузите доказательство вашей проверки')
    return {'id':f['id'],'sha256':f['sha256'],'stamp':f['stamp']}

def verify_stored_proof(c,r,id,digest):
    if type(id) is not int or not isinstance(digest,str):fail(409,'Доказательство не подтверждено')
    f=c.execute('SELECT size,sha256,content FROM membership_files7 WHERE case_id=? AND id=?',(r['id'],id)).fetchone()
    if not f or f['sha256']!=digest or len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=digest:fail(409,'Нарушена целостность доказательства')

def verify_requirements(c,r):
    for p in r['requirements']:
        if p['applicable']:
            if p['status']!='verified':fail(409,'Комплект не проверен')
            verify_stored_proof(c,r,p['file_id'],p.get('sha256'))

def finance11_enabled():return os.environ.get('GUILD_PART11')=='1'
def finance11_marker(c,r,record=None):
    if not finance11_enabled():return None
    import finance11_obligations as f
    version=record.get('case_version') if record else r['version']
    if type(version) is not int:return None
    marker=f.marker_snapshot(c,r['id'],version)
    if not marker or marker.get('case_id')!=r['id'] or marker.get('case_version')!=version:return None
    safe={k:marker.get(k) for k in ('marker_id','case_version','evidence_snapshot_hash','full_payment_date')}
    if type(safe['marker_id']) is not int or not safe['evidence_snapshot_hash'] or record and safe!=record:return None
    # Guard the approved decision amount even if an adapter bug or obsolete
    # rule version tries to pass a smaller fully allocated obligation.
    expected=r['decision'].get('payment_requirements',{})
    amounts={ob.get('kind'):ob.get('amount_cents') for ob in marker.get('required_obligations',[])}
    if len(amounts)!=len(marker.get('required_obligations',[])) or amounts!={k:int(Decimal(v)*100) for k,v in expected.items()}:return None
    paid=date(safe['full_payment_date'])
    if paid<r['decision']['received_date'] or paid>today():return None
    if not record and (not r['deadline'] or paid>r['deadline']):return None
    return marker,safe
def verified_governance_origin(c,r,record):
    origin=record.get('governance_origin')
    if not origin:return None
    import next12_integration as newer,governance12_record as registry
    row=newer.profile_application(c,origin['decision_id'])
    if not row or row['module']!='membership7' or row['source_id']!=r['id'] or row['source_version']!=origin['source_version'] or row['source_sha256']!=origin['source_sha256']:fail(409,'Связь с исходным решением не подтверждена')
    return registry.execution_snapshot(c,origin['decision_id'],1,origin['sha256'])

def verify_apply(c,r):
    validate_signed_level_change(c,r)
    if r['kind']=='exit':
        d=r['decision'];verify_stored_proof(c,r,d['evidence_id'],d['sha256']);return
    verify_requirements(c,r)
    for key in (('check','kk_confirm') if r['kind']=='exclusion' else ('check','kk_confirm','finance_confirm')):
        v=r['checks'].get(key)
        if not v or v['result']!='pass':fail(409,'Не выполнены условия решения')
        if key!='finance_confirm':verify_stored_proof(c,r,v['proof']['id'],v['proof']['sha256'])
    if finance11_enabled() and r['kind'] not in {'exit','exclusion'}:
        record=r['checks'].get('finance_confirm',{}).get('marker')
        if not record or not finance11_marker(c,r,record):fail(409,'Финансовое подтверждение отсутствует, изменилось или отозвано; требуется новая сверка')
    else:
        for p in r['payments']:verify_stored_proof(c,r,p['evidence_id'],p['sha256'])
    decision=r['decision'];verify_stored_proof(c,r,decision['evidence_id'],decision['sha256'])
    if set(decision.get('signatures',{}))!={'president','council_secretary'}:fail(409,'Нет двух подписантов протокола')
    for p in decision['signatures'].values():verify_stored_proof(c,r,p['id'],p['sha256'])
    if os.environ.get('GUILD_PART12')=='1' and decision.get('governance_origin'):
        actual=verified_governance_origin(c,r,decision)
        if actual['protocol_sha256']!=decision['sha256'] or actual['chair_attestation']['evidence_sha256']!=decision['signatures']['president']['sha256'] or actual['secretary_attestation']['evidence_sha256']!=decision['signatures']['council_secretary']['sha256']:fail(409,'Доказательства не совпадают с удостоверенной внешней записью')
    if decision.get('extension'):
        ext=decision['extension'];verify_stored_proof(c,r,ext['proof']['id'],ext['proof']['sha256'])
        if set(ext['signatures'])!={'president','council_secretary'}:fail(409,'Продление не удостоверено')
        for p in ext['signatures'].values():verify_stored_proof(c,r,p['id'],p['sha256'])
        if os.environ.get('GUILD_PART12')=='1' and ext.get('governance_origin'):
            actual=verified_governance_origin(c,r,ext)
            if actual['protocol_sha256']!=ext['proof']['sha256'] or actual['chair_attestation']['evidence_sha256']!=ext['signatures']['president']['sha256'] or actual['secretary_attestation']['evidence_sha256']!=ext['signatures']['council_secretary']['sha256']:fail(409,'Доказательства продления не совпадают с внешней записью')

def snapshot(r):return {k:r.get(k) for k in ('title','inn','ogrn','subject_type','representative','levels','kind','state','requirements','checks','payments','decision','deadline','org_id','template_version','previous_case_id','copied_fields')}
def public_snapshot(r):
    s={k:r.get(k) for k in ('title','inn','ogrn','subject_type','representative','levels','kind','state','template_version')}
    s['requirements']=[{k:p[k] for k in ('id','title','applicable','conditional','status')} for p in r['requirements']]
    return s

def next_role(r,state=None):
    s=state or r['state']
    if r['kind']=='level_correction':
        for a,(state,role,nxt) in CORRECTION_STEPS.items():
            if state==s:return role
    if r['kind'] in {'exit','exclusion'} and s=='notified':return 'uit'
    return 'apu' if s in {'draft','returned'} and r['source']=='apu' and not r['applicant_login'] else NEXT[s]

def event(c,u,r,action,reason,details,public=True):
    c.execute('INSERT INTO membership_events7(case_id,version,public_version,action,actor,role,stamp,reason,state,recipient_role,details,snapshot,public) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['version'],r['public_version'] if public else None,action,u['login'],u['role'],now(),reason,r['state'],next_role(r),j(details or {}),j(snapshot(r)),int(public)))

def bump(c,u,r,action,reason,updates=None,details=None,public=True):
    upd=updates or {}
    if set(upd)-FIELDS:raise ValueError('Недопустимые поля версии')
    vals={k:(j(v) if k in JSON_FIELDS and v is not None else v) for k,v in upd.items()}
    technical_change=any(k in upd and upd[k]!=r.get(k) for k in ('state','deadline','org_id'))
    vals.update(version=r['version']+1,public_version=r['public_version']+int(public),technical_version=r['technical_version']+int(technical_change),updated_at=now())
    if c.execute('UPDATE membership_cases7 SET '+','.join(k+'=?' for k in vals)+' WHERE id=? AND version=?',(*vals.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия дела изменилась')
    result=raw(c,r['id']);event(c,u,result,action,reason,details,public);return result

def action_stage(r,u,a):
    s=r['state'];role=u['role'];draft=s in {'draft','returned'}
    if r['kind']=='level_correction':
        if a in CORRECTION_STEPS:return (s,role)==CORRECTION_STEPS[a][:2]
        if a=='upload':return (role=='apu' and draft) or any((s,role)==v[:2] and role!='uit' for v in CORRECTION_STEPS.values())
        if a not in {'assign','revise','submit'}:return False
    if a=='assign':return role in {'apu','president'} and s not in TERMINAL
    if a=='acknowledge':return role in APPLICANTS and s in {'notified','refused','applied'} and u['login'] not in r['acknowledgments']
    if a in {'revise','submit'}:return (role in APPLICANTS|{'apu'}) and draft
    if a=='register':return role=='apu' and s=='submitted'
    if a=='requirement':return role=='apu' and s=='registered'
    if a=='check':return role=='apu' and s=='registered'
    if a=='return':return (role,s) in {('apu','registered'),('cc','checked'),('council','kk_confirmed')}
    if a=='kk_confirm':return role=='cc' and s=='checked'
    if a=='finance_confirm':return role=='accountant' and s=='notified' and r['kind'] not in {'exit','exclusion'}
    if a=='finance_reopen':return finance11_enabled() and role=='accountant' and s=='finance_confirmed' and r['kind'] in {'accept','reapply','level_change'}
    if a=='payment_expire':return role=='accountant' and s=='notified' and r['kind'] not in {'exit','exclusion'} and r['deadline'] and r['deadline']<today()
    if a=='payment_extend':return role=='council' and s=='notified' and r['kind'] in {'accept','reapply'}
    if a=='council_decide':return role=='council' and s=='kk_confirmed' and r['kind']!='exit'
    if a=='council_reopen':return role=='council' and s in {'council_recorded','council_signed','payment_extension_recorded','payment_extension_signed'}
    if a=='council_sign':return role=='president' and s in {'council_recorded','payment_extension_recorded'}
    if a=='council_certify':return role=='council_secretary' and s in {'council_signed','payment_extension_signed'}
    if a=='notify':return role=='apu' and s=='council_decided'
    if a=='apply':return role=='uit' and (s=='finance_confirmed' or s=='notified' and r['kind'] in {'exit','exclusion'})
    if a=='upload':return role in APPLICANTS and draft or (role,s) in {('apu','draft'),('apu','returned'),('apu','registered'),('cc','checked'),('accountant','notified'),('council','kk_confirmed'),('president','council_recorded'),('council_secretary','council_signed'),('council','notified'),('president','payment_extension_recorded'),('council_secretary','payment_extension_signed')}
    return False

def caps(c,u,r,authority=None):return {a:bool(action_stage(r,u,a) and (authority(r,a) if authority is not None else can(c,u,r,a)) and (a!='apply' or r['decision'] and r['decision'].get('effective_date') and r['decision']['effective_date']<=today())) for a in sorted(ACTIONS|{'upload'})}
def current_version(u,r):return r['public_version'] if u['role'] in APPLICANTS else r['technical_version'] if u['role']=='uit' else r['version']
def check_version(u,r,d):
    if type(d.get('version')) is not int or d['version']!=current_version(u,r):fail(409,'Версия дела изменилась; обновите запись')

def visible_state(u,r):
    # Council refusal is visible only after the actual local notification.
    if u['role'] in APPLICANTS and r['state'] in {'payment_extension_recorded','payment_extension_signed'}:return 'notified'
    return 'kk_confirmed' if u['role'] in APPLICANTS and r['state'] in {'council_recorded','council_signed','council_decided'} else r['state']

def basic(c,u,r,cap=True,authority=None):
    role=u['role'];a={'id':r['id'],'kind':r['kind'],'state':visible_state(u,r),'version':current_version(u,r),'deadline':r['deadline'] if role not in APPLICANTS or r['state'] in {'returned','notified','finance_confirmed','payment_expired','payment_extension_recorded','payment_extension_signed'} else None,'next_role':next_role(r,visible_state(u,r)),'template_version':r['template_version'],'created_at':r['created_at']}
    a['overdue']=bool(a.get('deadline') and a['deadline']<today() and r['state'] not in TERMINAL)
    if cap:a['capabilities']=caps(c,u,r,authority)
    if role=='uit':a.update(title=f'Дело №{r["id"]}',org_id=r['org_id'] if r['state'] in {'notified','finance_confirmed','applied'} else None);return a
    a.update(title=r['title'],inn=r['inn'],ogrn=r['ogrn'],subject_type=r['subject_type'],registered_at=r['registered_at'])
    if role not in APPLICANTS:a.update(org_id=r['org_id'],source=r['source'],responsible=r['responsible'],applicant_login=r['applicant_login'],updated_at=r['updated_at'])
    return a

def public_requirements(r,files):
    ids={f['id'] for f in files};out=[]
    for p in r['requirements']:
        a={k:p[k] for k in ('id','title','applicable','conditional','status')}
        if p['file_id'] in ids:a['file_id']=p['file_id']
        out.append(a)
    return out

def detail(c,u,r):
    a=basic(c,u,r);role=u['role']
    if role=='uit':
        a.update(requirements=[],files=[],checks={},payments=[],history=[],versions=[],decision=None)
        if r['state'] in {'notified','finance_confirmed','applied'} and r['decision']:
            a['decision']={k:r['decision'][k] for k in ('outcome','effective_date','decision_number','registry_number')}
        return a
    if r['kind']=='level_change':
        try:
            b=r['decision'].get('level_basis') if r['decision'] else level_payment_basis(c,r)
            if b:a.update(prior_levels=b['levels'],proposed_payment_requirements=increase_amounts(b['levels'],r['levels']))
        except (Reject,ValueError,TypeError,KeyError):a['level_payment_basis_unavailable']=True
    fs=filemeta(c,r,u);a.update(representative=r['representative'],levels=r['levels'],copied_fields=r['copied_fields'],files=fs,requirements=public_requirements(r,fs) if role in APPLICANTS else r['requirements'])
    if role in APPLICANTS:
        a.update(checks={},payments=[],decision=None,history=[],versions=[])
        if r['state'] in {'notified','finance_confirmed','refused','applied','payment_expired','payment_extension_recorded','payment_extension_signed'} and r['decision']:
            a['decision']={k:r['decision'][k] for k in ('outcome','effective_date','decision_number','reason')}
        for h in c.execute('SELECT public_version,action,stamp,reason,state,snapshot FROM membership_events7 WHERE case_id=? AND public=1 ORDER BY version',(r['id'],)):
            state=h['state'];act=h['action'];s=json.loads(h['snapshot']);p={'version':h['public_version'],'action':act,'state':state,'stamp':h['stamp']}
            if act=='return':p['reason']=h['reason']
            a['history'].append(p);a['versions'].append({'version':h['public_version'],'title':s['title'],'representative':s['representative'],'levels':s['levels'],'state':state})
        a['acknowledged']=u['login'] in r['acknowledgments'];prior=raw(c,r['previous_case_id']) if r['previous_case_id'] else None
        if prior and prior['applicant_login']==u['login']:a['previous_case_id']=prior['id']
        return a
    a.update(previous_case_id=r['previous_case_id'],checks=r['checks'],payments=r['payments'],decision=r['decision'],history=[],versions=[],acknowledgments=r['acknowledgments'])
    if finance11_enabled() and role=='accountant' and r['state']=='finance_confirmed':
        old=r['checks'].get('finance_confirm',{}).get('marker');a['capabilities']['finance_reopen']=bool(a['capabilities'].get('finance_reopen') and old and not finance11_marker(c,r,old))
    if finance11_enabled() and role=='accountant' and r['state']=='notified' and r['kind'] not in {'exit','exclusion'}:
        a['finance11_required']=True;marker=finance11_marker(c,r);a['finance11_marker']=marker[1] if marker else None
        if not marker:a['capabilities']['finance_confirm']=False
    for h in c.execute('SELECT * FROM membership_events7 WHERE case_id=? ORDER BY version',(r['id'],)):
        a['history'].append({k:h[k] for k in ('version','action','actor','role','stamp','reason','state','recipient_role')}|{'details':json.loads(h['details'])});a['versions'].append({'version':h['version']}|json.loads(h['snapshot']))
    return a

STABLE_COPY=('title','inn','ogrn','subject_type')
def ended_membership(c,id):
    current=policy().current(c,id);projected=policy().membership_projection(c,id)
    return bool(current and not current['active'] and projected and not projected['active'] and projected.get('kind') in {'exit','exclusion'} and due_months(projected['effective_date'],12)<=today())

def reapply_draft(c,u,r):
    if u['role'] not in {'applicant','apu'}:fail(403,'Повторное заявление недоступно')
    if r['state']!='applied' or not r['org_id']:fail(409,'Нет завершённого дела для повторной подачи')
    if not ended_membership(c,r['org_id']):fail(409,'Повторное заявление недоступно для текущего состояния членства')
    return {'previous_case_id':r['id'],'kind':'reapply','copied_fields':list(STABLE_COPY),'data':{k:r[k] for k in STABLE_COPY},'local_only':True}

def create(c,u,d):
    exact(d,{'kind','title','inn','ogrn','subject_type','representative','levels','reason'},{'org_id','applicant_login','deadline','previous_case_id'})
    kind=d['kind'];role=u['role']
    if kind not in KINDS:raise ValueError('Вид дела')
    if role not in APPLICANTS|{'apu'} or role=='applicant' and kind not in {'accept','reapply'} or role=='member' and kind not in {'level_change','exit'}:fail(403,'Создание дела недоступно')
    title=text(d['title'],'наименование');inn=text(d['inn'],'ИНН',12);ogrn=text(d['ogrn'],'ОГРН',15);subject_type=d['subject_type'];representative=text(d['representative'],'представитель');levels=level_values(d['levels'],kind);reason=text(d['reason'],'основание',2000)
    if d.get('deadline') is not None:fail(403,'Официальный срок назначается при регистрации или возврате дела')
    deadline=None
    # Use existing arithmetic identifier validation, not a synthetic registry lookup.
    org.identity({'subject_type':subject_type,'inn':inn,'ogrn':ogrn,'registry_number':'учебная проверка','source':'Учебное дело'})
    org_id=ident(d['org_id']) if d.get('org_id') is not None else None
    previous_case_id=None;copied=[]
    if d.get('previous_case_id') is not None:
        if kind!='reapply':raise ValueError('Связь с прежним делом допустима только при повторной подаче')
        previous=raw(c,ident(d['previous_case_id']))
        if not previous or not can(c,u,previous,'read') or previous['state']!='applied' or not previous['org_id'] or not ended_membership(c,previous['org_id']):fail(409,'Реквизиты дела требуют проверки')
        prefill=reapply_draft(c,u,previous)
        if org_id is not None and org_id!=previous['org_id'] or any(prefill['data'][k]!=v for k,v in {'inn':inn,'ogrn':ogrn,'subject_type':subject_type}.items()):fail(409,'Реквизиты дела требуют проверки')
        previous_case_id=previous['id'];org_id=previous['org_id'];copied=[k for k in STABLE_COPY if prefill['data'][k]=={'title':title,'inn':inn,'ogrn':ogrn,'subject_type':subject_type}[k]]
    if kind=='reapply':
        # An application must not reserve an open-case key for a nonexistent, active,
        # or unrelated organization. All such outcomes share the same neutral response.
        existing=c.execute("SELECT id FROM entries WHERE registry=1 AND json_extract(data,'$.inn')=? AND json_extract(data,'$.ogrn')=? AND json_extract(data,'$.subject_type')=?",(inn,ogrn,subject_type)).fetchall()
        if len(existing)!=1 or org_id is not None and org_id!=existing[0]['id'] or not ended_membership(c,existing[0]['id']):fail(409,'Реквизиты дела требуют проверки')
        org_id=existing[0]['id']
        if role=='applicant' and previous_case_id is None:
            own_prior=c.execute("SELECT id FROM membership_cases7 WHERE org_id=? AND applicant_login=? AND state='applied' ORDER BY id DESC LIMIT 1",(org_id,u['login'])).fetchone()
            if not own_prior:fail(409,'Реквизиты дела требуют проверки')
            previous_case_id=own_prior['id']  # association only; no inferred/copied data from a manual submission.
    if kind in {'level_change','level_correction','exit','exclusion'} and not org_id:raise ValueError('Выберите организацию')
    if kind=='accept' and org_id:raise ValueError('Приём создаёт новое дело')
    if role in APPLICANTS and d.get('applicant_login') not in (None,u['login']):fail(403,'Недопустимый заявитель')
    applicant=u['login'] if role in APPLICANTS else text(d.get('applicant_login'),'заявитель',48,False) or None
    if kind=='level_correction' and (role!='apu' or applicant):fail(403,'Подготовка только уполномоченным АПУ без заявителя')
    prospective={'id':None,'kind':kind,'state':'draft','org_id':org_id,'applicant_login':applicant,'created_by':u['login'],'source':'candidate' if role=='applicant' else 'member' if role=='member' else 'apu','inn':inn,'ogrn':ogrn,'subject_type':subject_type,'title':title,'levels':levels}
    if not can(c,u,prospective,'create'):
        if kind=='reapply':fail(409,'Реквизиты дела требуют проверки')
        fail(403,'Создание дела недоступно')
    if org_id:
        old=c.execute('SELECT data FROM entries WHERE id=? AND registry=1',(org_id,)).fetchone()
        if not old:fail(409,'Реквизиты дела требуют проверки')
        old=json.loads(old['data'])
        if old.get('inn')!=inn or old.get('ogrn')!=ogrn or old.get('subject_type')!=subject_type:fail(409,'Реквизиты дела требуют проверки')
        if kind in {'level_change','level_correction','exit','exclusion'} and not policy().member_active(c,org_id):fail(409,'Реквизиты дела требуют проверки')
    if kind=='level_change':increase_amounts(level_payment_basis(c,prospective)['levels'],levels)
    if c.execute('SELECT 1 FROM membership_cases7 WHERE (inn=? OR ogrn=?) AND state NOT IN (\'applied\',\'refused\',\'payment_expired\')',(inn,ogrn)).fetchone():fail(409,'Реквизиты дела требуют проверки')
    # Never reveal whether a different applicant has an existing organization.
    if kind=='accept' and c.execute("SELECT 1 FROM entries WHERE registry=1 AND (json_extract(data,'$.inn')=? OR json_extract(data,'$.ogrn')=?)",(inn,ogrn)).fetchone():fail(409,'Реквизиты дела требуют проверки')
    stamp=now();req=template(kind,levels);record=prospective|{'version':1,'public_version':1,'technical_version':1,'previous_case_id':previous_case_id,'copied_fields':copied,'representative':representative,'responsible':u['login'] if role=='apu' else None,'deadline':deadline,'registered_at':None,'template_version':TEMPLATE_VERSION,'requirements':req,'checks':{},'payments':[],'decision':None,'actors':{'created':u['login']},'acknowledgments':{},'notified_at':None,'applied_at':None,'created_at':stamp,'updated_at':stamp}
    record.pop('id');vals={k:(j(v) if k in JSON_FIELDS and v is not None else v) for k,v in record.items()};id=c.execute('INSERT INTO membership_cases7('+','.join(vals)+') VALUES('+','.join('?' for _ in vals)+')',tuple(vals.values())).lastrowid
    r=raw(c,id)
    if role=='apu':policy().assign_created_case(c,u,r)
    event(c,u,r,'create',reason,{'source':r['source']});return 201,detail(c,u,r)

def upload(c,u,r,d):
    exact(d,{'version','name','mime','content_b64','reason'},{'requirement_id','visibility'});check_version(u,r,d)
    if not action_stage(r,u,'upload') or not can(c,u,r,'upload'):fail(403,'Прикрепление недоступно')
    name=text(d['name'],'имя файла',120);mime=d['mime'];reason=text(d['reason'],'основание',2000);vis=d.get('visibility','applicant' if u['role'] in APPLICANTS else 'internal');req_id=d.get('requirement_id');req=None
    if vis not in {'applicant','internal'} or u['role'] in APPLICANTS and vis!='applicant':fail(403,'Недопустимая область вложения')
    if req_id is not None:
        req=next((x for x in r['requirements'] if x['id']==req_id and x['applicable']),None)
        if not req or u['role'] not in APPLICANTS|{'apu'}:fail(409,'Позиция перечня недоступна')
        if vis!='applicant':raise ValueError('Доказательство позиции должно быть доступно заявителю')
    if u['role'] in APPLICANTS and req is None:raise ValueError('Выберите позицию перечня')
    if vis=='applicant' and req is None:fail(403,'Публичное вложение требует позиции перечня')
    b=d['content_b64']
    if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
    binary=base64.b64decode(b,validate=True)
    if not 0<len(binary)<=MAX_FILE:raise ValueError('Размер файла')
    doc.verify_file(name,mime,binary);digest=hashlib.sha256(binary).hexdigest()
    old=c.execute('SELECT id FROM membership_files7 WHERE case_id=? AND requirement_id IS ? AND name=? AND sha256=? AND visibility=?',(r['id'],req_id,name,digest,vis)).fetchone()
    if old:
        if not req or req['file_id']==old['id']:fail(409,'Файл уже прикреплён')
        file_row(c,u,r,old['id']);id=old['id']  # explicit reattachment to the new requirement revision; preserve one immutable BLOB.
    else:id=c.execute('INSERT INTO membership_files7(case_id,case_version,requirement_id,name,mime,size,sha256,visibility,content,actor,role,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['version']+1,req_id,name,mime,len(binary),digest,vis,binary,u['login'],u['role'],now(),reason)).lastrowid
    upd={}
    if req:
        new=req|{'status':'received','file_id':id,'sha256':digest,'reason':reason,'stamp':now(),'actor':u['login'],'revision':req['revision']+1}
        upd['requirements']=[new if x['id']==req_id else x for x in r['requirements']]
    return detail(c,u,bump(c,u,r,'upload',reason,upd,{'file_id':id,'sha256':digest,'requirement_id':req_id,'reused':bool(old)},vis=='applicant'))

def independent(r,u,step):
    # Across roles same login is still the same approving person.
    previous={'kk_confirm':{'created','submit','register','check'},'finance_confirm':{'created','submit','register','check','kk_confirm','council_decide','council_sign','council_certify'},'council_decide':{'created','submit','register','check','kk_confirm'},'apply':{'created','submit','register','check','kk_confirm','finance_confirm','council_decide','council_sign','council_certify'}}[step]
    if any(r['actors'].get(k)==u['login'] for k in previous):fail(403,'Требуется независимый участник')

def workdays(start,n):
    # Local illustrative Mon–Fri calendar, holidays not represented.
    d=datetime.date.fromisoformat(start)
    while n:
        d+=datetime.timedelta(days=1)
        if d.weekday()<5:n-=1
    return d.isoformat()

def due_months(start,n):
    import calendar
    d=datetime.date.fromisoformat(start);m=d.month-1+n;y=d.year+m//12;m=m%12+1
    return datetime.date(y,m,min(d.day,calendar.monthrange(y,m)[1])).isoformat()

def increase_amounts(prior,requested):
    old=level_values(prior,'level_change');new=level_values(requested,'level_change')
    changes={k:(new['level_'+k] or 0)-(old['level_'+k] or 0) for k in ('vv','odo')}
    if any(n<0 for n in changes.values()) or not any(changes.values()):fail(409,'Обычное заявление допускает только повышение хотя бы одного уровня; исправление или снижение — отдельная процедура')
    return {k:str((Decimal(100)*n).quantize(Decimal('.01'))) for k,n in changes.items() if n>0}
def level_payment_basis(c,r,record=None):
    # Synthetic verified membership history; an imported/technical seed without
    # proven payments is NOT an assumed zero or a verified fund contribution.
    org_id=r.get('org_id')
    if not org_id:fail(409,'Нет подтверждённого действующего эпизода')
    current=policy().current(c,org_id)
    if not current:fail(409,'Нет подтверждённого действующего эпизода')
    ep=record.get('episode') if record else current['episode'];ver=record.get('version') if record else current['version']
    if type(ep) is not int or type(ver) is not int:fail(409,'Некорректная версия исходного уровня')
    if r['state']!='applied':
        if not policy().member_active(c,org_id) or current['episode']!=ep or current['version']!=ver:fail(409,'Исходный уровень или членство изменились')
    rows=c.execute("SELECT * FROM membership_episode_events7 WHERE org_id=? AND episode=? AND active=1 AND version<=? ORDER BY version",(org_id,ep,ver)).fetchall()
    if not rows or rows[-1]['version']!=ver or rows[0]['kind'] not in {'accept','reapply'}:fail(409,'Нет подтверждённого исторического основания внесения взносов; требуется документированная сверка')
    prior=level_values(json.loads(rows[-1]['levels']),'level_change');totals={'vv':Decimal(0),'odo':Decimal(0)};history=[]
    for h in rows:
        if h['kind'] not in {'accept','reapply','level_change'} or not h['case_id']:fail(409,'Исходное основание требует дополнительной документированной сверки')
        p=raw(c,h['case_id'])
        if not p or p['state']!='applied' or p['org_id']!=org_id or p['levels']!=json.loads(h['levels']) or p['decision']['decision_number']!=h['decision_number']:fail(409,'История уровня не подтверждена')
        d=p['decision'];verify_stored_proof(c,p,d['evidence_id'],d['sha256'])
        if set(d.get('signatures',{}))!={'president','council_secretary'}:fail(409,'Нет подтверждённого протокола')
        for x in d['signatures'].values():verify_stored_proof(c,p,x['id'],x['sha256'])
        wanted=d.get('payment_requirements') or {};payments=p['payments'];paid={x['kind']:x['amount'] for x in payments if x.get('quality')=='confirmed' and x.get('currency')=='RUB'}
        if paid!=wanted or len(paid)!=len(payments):fail(409,'Исходные суммы не подтверждены')
        marker=p.get('checks',{}).get('finance_confirm',{}).get('marker')
        if marker:
            if not finance11_enabled() or not finance11_marker(c,p,marker):fail(409,'Исходное финансовое подтверждение требует сверки')
        else:
            for x in payments:verify_stored_proof(c,p,x['evidence_id'],x['sha256'])
        for k in totals:
            if k in paid:totals[k]+=Decimal(paid[k])
        history.append({'case_id':p['id'],'event_version':h['version'],'decision_number':h['decision_number'],'decision_sha256':d['sha256'],'payment_marker':marker,'payments':{x['kind']:{'amount':x['amount'],'sha256':x.get('sha256')} for x in payments}})
    if any(totals[k]!=Decimal(100)*(prior['level_'+k] or 0) for k in totals):fail(409,'Исходные подтверждённые суммы не соответствуют учебному уровню; требуется документированная сверка')
    if r['state']!='applied':
        e=c.execute('SELECT data FROM entries WHERE registry=1 AND id=?',(org_id,)).fetchone();data=json.loads(e['data']) if e else {}
        if any(data.get(k)!=prior[k] for k in prior):fail(409,'Реестр и подтверждённая история уровня расходятся')
    return {'org_id':org_id,'episode':ep,'version':ver,'levels':prior,'paid':{k:str(v.quantize(Decimal('.01'))) for k,v in totals.items()},'history':history}
def validate_signed_level_change(c,r):
    if r['kind']!='level_change':return None
    d=r['decision'] or {};basis=d.get('level_basis')
    if not basis or d.get('payment_methodology')!='synthetic-delta-v1':fail(409,'Нет подписанной версии исходных уровней и дополнительных сумм')
    actual=level_payment_basis(c,r,basis)
    expected=increase_amounts(actual['levels'],r['levels'])
    if actual!=basis or d.get('payment_requirements')!=expected:fail(409,'Изменилось исходное подтверждение уровня или дополнительные суммы')
    return actual
def payment_deadline(kind,received):
    return (datetime.date.fromisoformat(received)+datetime.timedelta(days=5)).isoformat() if kind=='level_change' else workdays(received,7)
def payment_requirements(r,values,basis=None):
    if r['kind']=='level_change':
        if basis is None:fail(409,'Нет подтверждённого исходного уровня')
        expected=increase_amounts(basis['levels'],r['levels'])
    else:
        needed={'entry_fee','vv'} if r['kind'] in {'accept','reapply'} else set()
        if r['levels']['level_odo'] is not None and r['kind'] not in {'exit','exclusion'}:needed.add('odo')
        expected={k:'100.00' if k=='entry_fee' else str((Decimal(100)*r['levels']['level_'+k]).quantize(Decimal('.01'))) for k in needed}
    if not isinstance(values,dict) or values!=expected:fail(409,'Суммы не соответствуют подтверждённой учебной методике')
    return expected

def meeting_record(v):
    exact(v,{'mode','total','present','yes','no','abstain','chair_vote','chair_login'})
    if v['mode'] not in {'in_person','remote','absentee'} or v['chair_vote'] not in {'yes','no','abstain'}:raise ValueError('Вид заседания')
    if any(type(v[k]) is not int or v[k]<0 for k in ('total','present','yes','no','abstain')):raise ValueError('Голоса')
    total,present,yes,no,abstain=(v[k] for k in ('total','present','yes','no','abstain'))
    if total<7 or present>total or (present*2<=total if v['mode']=='absentee' else present*2<total) or yes+no+abstain!=present:fail(409,'Нет кворума или несогласованные итоги')
    if not (yes*2>present or v['mode']!='absentee' and yes==no and abstain==0 and v['chair_vote']=='yes'):fail(409,'Решение не принято')
    return dict(v)|{'chair_login':text(v['chair_login'],'председатель заседания',48)}

def valid_payments(c,u,r,values):
    wanted=r['decision']['payment_requirements']
    if not isinstance(values,list) or len(values)>3:raise ValueError('Раздельные подтверждения платежей')
    out=[];seen=set();proofs=set()
    for p in values:
        exact(p,{'kind','amount','currency','date','source','evidence_id','quality'})
        k=p['kind'];s=p['amount']
        if k not in wanted or k in seen or p['currency']!='RUB' or p['quality']!='confirmed' or type(s) not in (str,int) or not re.fullmatch(r'\d{1,12}(?:\.\d{1,2})?',str(s)):raise ValueError('Некорректное подтверждение платежа')
        amount=Decimal(str(s));paid=date(p['date']);source=text(p['source'],'источник')
        if amount!=Decimal(wanted[k]) or paid>today() or paid>r['deadline'] or paid<r['decision']['received_date']:fail(409,'Неполная оплата или истекший срок')
        proof=evidence(c,u,r,p['evidence_id'],own=True)
        if proof['sha256'] in proofs:fail(409,'Каждый компонент требует отдельного доказательства')
        if c.execute("SELECT 1 FROM membership_cases7 b JOIN json_each(b.payments) x WHERE b.id<>? AND (b.inn=? OR b.ogrn=?) AND json_extract(x.value,'$.sha256')=? AND b.state IN ('finance_confirmed','applied')",(r['id'],r['inn'],r['ogrn'],proof['sha256'])).fetchone():fail(409,'Доказательство уже использовано в другом подтверждённом деле; требуется новая сверка')
        seen.add(k);proofs.add(proof['sha256']);out.append({'kind':k,'amount':str(amount.quantize(Decimal('.01'))),'currency':'RUB','date':paid,'source':source,'evidence_id':proof['id'],'sha256':proof['sha256'],'quality':'confirmed','actor':u['login'],'stamp':now()})
    if seen!=set(wanted):fail(409,'Не все применимые учебные платежи подтверждены')
    return out

def perform(c,u,r,d):
    if not isinstance(d,dict):raise ValueError('Данные действия')
    action=d.get('action');required={'action','version','reason'};extras={'revise':{'changes'},'requirement':{'requirement_id','status','file_id'},'check':{'result','evidence_id'},'kk_confirm':{'result','evidence_id'},'finance_confirm':{'payments'},'council_decide':{'outcome','decision_number','registry_number','evidence_id','meeting','payment_requirements'},'council_sign':{'evidence_id'},'council_certify':{'evidence_id'},'notify':{'received_date'},'payment_extend':{'new_deadline','evidence_id','meeting'},'payment_expire':{'evidence_id'},'register':{'deadline','received_date','legal_date','legal_basis','evidence_id'},'assign':{'login','role','start','end'},'return':{'deadline'}}
    bound=None
    if os.environ.get('GUILD_PART12')=='1' and action in {'council_decide','payment_extend'}:
        # Legacy form cannot originate a new Council decision in cumulative mode.
        # Only the already-recorded exact external decision can populate the profile.
        exact(d,required|{'governance_decision_id','evidence_id'})
        check_version(u,r,d)
        if u['role']!='council' or not can(c,u,r,action):fail(403,'Нет полномочий исполнения решения')
        if not action_stage(r,u,action):fail(409,'Действие не соответствует текущему этапу')
        import next12_integration as newer
        kind='membership_payment_extension' if action=='payment_extend' else 'membership_'+r['kind']
        result,source=newer.verified_profile(c,u,d['governance_decision_id'],kind,'membership7',r['id'],r['version'])
        payload=result.get('source_payload')
        if not isinstance(payload,dict) or not isinstance(result.get('meeting'),dict):fail(409,'Нет подтверждённых реквизитов внешнего решения')
        proof=evidence(c,u,r,d['evidence_id'],own=True)
        if proof['sha256']!=result.get('protocol_sha256'):fail(409,'Файл дела не совпадает с зарегистрированным протоколом')
        base={k:d[k] for k in ('action','version','reason','evidence_id')}
        if action=='payment_extend':
            if payload.get('outcome')!='approve':fail(409,'Совет не утвердил продление срока оплаты')
            d=base|{'meeting':result['meeting'],'new_deadline':payload.get('new_deadline')}
        else:
            d=base|{'meeting':result['meeting'],'outcome':payload.get('outcome'),'decision_number':payload.get('decision_number'),'registry_number':payload.get('registry_number'),'payment_requirements':payload.get('payment_requirements')}
        bound=(result,source)
    if finance11_enabled():extras['finance_confirm']={'marker_id'}
    for a in CORRECTION_STEPS:extras[a]={'evidence_id'} if a!='correction_prepare' else set()
    extras['correction_certificate']|={'paid_levels','payment_amounts','certificate_number'}
    extras['correction_order']|={'order_number'}
    if action not in ACTIONS:raise ValueError('Действие неизвестно')
    exact(d,required,extras.get(action,set()));
    if u['role'] not in ACTION_ROLES[action]:fail(403,'Действие недоступно для роли')
    check_version(u,r,d);reason=text(d['reason'],'основание',2000)
    if not action_stage(r,u,action):fail(409,'Действие не соответствует текущему этапу')
    if not can(c,u,r,action):fail(403,'Действие недоступно')
    s=r['state'];actors=r['actors']|{action:u['login']};upd={};details={};public=True
    if action in CORRECTION_STEPS:
        _,_,nxt=CORRECTION_STEPS[action]
        if r['kind']!='level_correction':fail(403,'Отдельное дело исправления уровня')
        if action in {'correction_prepare'}:
            # technical execution only after signed, evidence-bound resolution
            decision=r['decision'];verify_stored_proof(c,r,decision['evidence_id'],decision['sha256'])
            cert=r['checks']['correction_certificate'];verify_stored_proof(c,r,cert['proof']['id'],cert['proof']['sha256'])
            if u['login'] in {decision['actor'],cert['actor']}:fail(403,'Независимый администратор реестра')
            policy().apply_membership(c,u,r,decision)
            proof=None
        else:proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        record={'actor':u['login'],'stamp':now(),'reason':reason,'proof':proof,'nonlegal':True}
        if action=='correction_certificate':
            levels=level_values(d.get('paid_levels'),'level_correction');amounts=d.get('payment_amounts');expected={'vv':str((Decimal(100)*levels['level_vv']).quantize(Decimal('.01')))}
            if levels['level_odo'] is not None:expected['odo']=str((Decimal(100)*levels['level_odo']).quantize(Decimal('.01')))
            if amounts!=expected:fail(409,'Учебная справка не соответствует синтетической методике v1')
            if any((levels[k] or 0)>(r['levels'][k] or 0) for k in levels):fail(409,'Исправление выше заявленного уровня')
            record.update(paid_levels=levels,payment_amounts=amounts,certificate_number=text(d.get('certificate_number'),'справка'))
        if action=='correction_order':
            cert=r['checks'].get('correction_certificate')
            if not cert:fail(409,'Нет справки главного бухгалтера')
            verify_stored_proof(c,r,cert['proof']['id'],cert['proof']['sha256'])
            if u['login']==cert['actor']:fail(403,'Независимый подписант')
            decision={'outcome':'approve','effective_date':today(),'decision_number':text(d.get('order_number'),'распоряжение'),'reason':reason,'registry_number':None,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now(),'certificate_number':cert['certificate_number']}
            upd.update(levels=cert['paid_levels'],decision=decision)
        upd.update(state=nxt,checks=r['checks']|{action:record},actors=actors)
        return detail(c,u,bump(c,u,r,action,reason,upd,record,public=False))
    if action=='assign':
        payload={k:d[k] for k in ('login','role','start','end') if k in d}|{'reason':reason};policy().assign_case(c,u,r,payload);details={'role':payload['role']};public=False
    elif action=='revise':
        changes=d.get('changes');exact(changes,set(),{'title','representative','levels','deadline'})
        if 'deadline' in changes:fail(403,'Изменение официального срока доступно при регистрации или возврате дела')
        if not changes:raise ValueError('Изменения отсутствуют')
        for k,v in changes.items():
            if k in {'title','representative'}:upd[k]=text(v,k)
            else:
                levels=level_values(v,r['kind']);
                if r['kind']=='level_change':increase_amounts(level_payment_basis(c,r)['levels'],levels)
                upd['levels']=levels
                old={x['id']:x for x in r['requirements']};new=template(r['kind'],levels)
                for i,p in enumerate(new):
                    if p['id'] in old and old[p['id']]['applicable']==p['applicable'] and levels==r['levels']:new[i]=old[p['id']]
                    else:p['revision']=old.get(p['id'],{}).get('revision',0)+1
                upd['requirements']=new
        details={'fields':sorted(changes)}
    elif action=='submit':
        if r['kind']=='level_change':increase_amounts(level_payment_basis(c,r)['levels'],r['levels'])
        upd.update(state='submitted',actors=actors)
    elif action=='register':
        policy().claim_case(c,u,r)
        if r['kind']=='exit':
            received=date(d.get('received_date'));legal=date(d.get('legal_date'));basis=text(d.get('legal_basis'),'основание юридической даты',2000)
            if received>today() or legal<received:fail(409,'Дата поступления или подтверждённая юридическая дата недопустима')
            proof=evidence(c,u,r,d.get('evidence_id'),'application');decision={'outcome':'approve','effective_date':legal,'received_date':received,'recorded_at':now(),'legal_basis':basis,'decision_number':'EXIT-'+str(r['id']),'registry_number':None,'reason':reason,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now()}
            policy().register_decision(c,u,r,decision)
            upd.update(state='notified',registered_at=now(),responsible=u['login'],actors=actors,decision=decision,notified_at=now())
            details={'receipt':'local_only','legal_basis':basis}
            return detail(c,u,bump(c,u,r,action,reason,upd,details))
        upd.update(state='registered',registered_at=r['registered_at'] or now(),responsible=u['login'],actors=actors)
        if r['kind'] in {'accept','reapply'}:
            first=c.execute("SELECT MIN(stamp) stamp FROM membership_events7 WHERE case_id=? AND action='submit'",(r['id'],)).fetchone()['stamp']
            upd['deadline']=due_months((first or r['created_at'])[:10],2)
        elif 'deadline' in d:upd['deadline']=date(d['deadline'],False)
    elif action=='return':
        # Freeze the earlier versions; old evidence remains, but verification must be renewed.
        req=[]
        for p in r['requirements']:
            q=p|{'status':('received' if p['file_id'] else 'missing') if p['applicable'] else 'not_applicable','reason':None,'actor':None,'stamp':None,'revision':p['revision']+1};req.append(q)
        upd.update(state='returned',requirements=req,checks={},payments=[],decision=None,actors={'created':r['created_by'],'return':u['login']})
        if 'deadline' in d:
            new=date(d['deadline'],False)
            if r['kind'] in {'accept','reapply'} and (not new or new>r['deadline']):fail(409,'Срок вне учебного предела двух месяцев')
            upd['deadline']=new
    elif action=='requirement':
        k=d.get('requirement_id');status=d.get('status');p=next((x for x in r['requirements'] if x['id']==k),None)
        if not p or status not in {'verified','missing','conflict','returned','not_applicable'}:raise ValueError('Позиция или состояние перечня')
        if status=='not_applicable' and p['applicable'] or not p['applicable'] and status!='not_applicable':fail(409,'Применимость определяется версией шаблона и заявленными уровнями')
        fid=d.get('file_id');proof=None
        if status=='verified':
            if fid is None or fid!=p['file_id'] or p['status'] not in {'received','conflict','returned','verified'}:fail(409,'Необходимо актуальное полученное доказательство')
            proof=evidence(c,u,r,fid,k)
        elif fid is not None:proof=evidence(c,u,r,fid,k)
        q=p|{'status':status,'reason':reason,'stamp':now(),'actor':u['login'],'revision':p['revision']+1}
        if proof:q.update(file_id=proof['id'],sha256=proof['sha256'])
        upd['requirements']=[q if x['id']==k else x for x in r['requirements']];details={'requirement_id':k,'status':status,'proof':proof}
    elif action in {'check','kk_confirm'}:
        if d.get('result') not in {'pass','fail'}:raise ValueError('Результат проверки')
        if action=='check' and d['result']=='pass':verify_requirements(c,r)
        if action=='kk_confirm' and d['result']=='pass':
            verify_requirements(c,r)
            if r['checks'].get('check',{}).get('result')!='pass':fail(409,'Отрицательная комплектность')
        if action=='kk_confirm':independent(r,u,action)
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='checked' if action=='check' else 'kk_confirmed',checks=r['checks']|{action:{'result':d['result'],'proof':proof,'actor':u['login'],'stamp':now(),'reason':reason}},actors=actors)
    elif action=='finance_reopen':
        independent(r,u,'finance_confirm')
        previous=r['checks'].get('finance_confirm',{});record=previous.get('marker')
        if not record or finance11_marker(c,r,record):fail(409,'Финансовая отметка действительна или не была подтверждена частью 11')
        d=r['decision'];deadline=payment_deadline(r['kind'],d['received_date'])
        if d.get('extension'):
            if r['kind']=='level_change' or set(d['extension'].get('signatures',{}))!={'president','council_secretary'}:fail(409,'Нет подтверждённого продления')
            deadline=date(d['extension']['new_deadline'])
        history={'previous_marker':record,'previous_finance_check':previous,'previous_payments':r['payments'],'previous_effective_date':d.get('effective_date'),'reason':reason,'actor':u['login'],'stamp':now()}
        checks={k:v for k,v in r['checks'].items() if k!='finance_confirm'}|{'finance_reopen':history}
        upd.update(state='notified',deadline=deadline,decision=d|{'effective_date':None},payments=[],checks=checks,actors=actors)
        details={'previous_marker':record,'requires_independent_finance_review':True}
    elif action=='finance_confirm':
        independent(r,u,action);record=None
        validate_signed_level_change(c,r)
        if finance11_enabled():
            confirmed=finance11_marker(c,r)
            if not confirmed or d.get('marker_id')!=confirmed[1]['marker_id']:fail(409,'Нет актуальной независимой финансовой отметки части 11')
            marker,record=confirmed
            payments=[{'kind':o['kind'],'amount':str((Decimal(o['amount_cents'])/100).quantize(Decimal('.01'))),'currency':'RUB','date':max(a['booking_date'] for a in o['allocations']),'source':'Подтверждённая учебная сверка части 11','quality':'confirmed'} for o in marker['required_obligations']]
        else:payments=valid_payments(c,u,r,d.get('payments'))
        effective=max([r['decision']['decision_date'],*(p['date'] for p in payments)])
        decision=r['decision']|{'effective_date':effective}
        check={'result':'pass','actor':u['login'],'stamp':now(),'reason':reason,'applicable':sorted(p['kind'] for p in payments)}
        if record:check['marker']=record
        upd.update(state='finance_confirmed',payments=payments,decision=decision,deadline=workdays(effective,5),checks=r['checks']|{action:check},actors=actors)
    elif action=='council_decide':
        independent(r,u,action);outcome=d.get('outcome')
        if outcome not in {'approve','refuse'}:raise ValueError('Решение Совета')
        if outcome=='approve' and r['checks'].get('kk_confirm',{}).get('result')!='pass':fail(409,'Нет положительного заключения')
        number=text(d.get('decision_number'),'номер решения');reg=text(d.get('registry_number'),'реестровый номер',100,False) or None
        if outcome=='approve' and r['kind'] in {'accept','reapply'} and not reg:raise ValueError('Реестровый номер')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True);meeting=bound[0]['meeting'] if bound else meeting_record(d.get('meeting'))
        held=date(bound[0]['held_on']) if bound else today()
        chair={'login':meeting['chair_login'],'role':'president'}
        if (not bound and not can(c,chair,r,'council_sign')) or chair['login'] in {u['login'],r['created_by'],r['applicant_login']}:fail(403,'Нет действующей компетенции независимого председательствующего')
        if outcome=='approve' and r['kind'] in {'accept','reapply'} and r['deadline'] and r['deadline']<held:fail(409,'Истёк срок проверки; требуется документированное рассмотрение просрочки')
        basis=level_payment_basis(c,r) if outcome=='approve' and r['kind']=='level_change' else None
        requirements=payment_requirements(r,d.get('payment_requirements'),basis) if outcome=='approve' else {}
        decision={'outcome':outcome,'effective_date':None,'decision_date':held,'decision_number':number,'registry_number':reg,'reason':reason,'evidence_id':proof['id'],'sha256':proof['sha256'],'actor':u['login'],'stamp':now(),'meeting':meeting,'payment_requirements':requirements,'payment_methodology':'synthetic-delta-v1' if basis else 'synthetic-v1','signatures':{}}
        if basis:decision['level_basis']=basis
        upd.update(state='council_recorded',decision=decision,actors=actors);public=False
    elif action=='council_reopen':
        if os.environ.get('GUILD_PART12')=='1' and (r['decision'].get('governance_origin') or r['decision'].get('pending_extension',{}).get('governance_origin')):fail(409,'Удостоверенное внешнее решение не отменяется локальной правкой')
        if s in {'payment_extension_recorded','payment_extension_signed'}:
            upd.update(state='notified',decision={k:v for k,v in r['decision'].items() if k!='pending_extension'})
        else:upd.update(state='kk_confirmed',decision=None)
        details={'withdrawn_unsigned_protocol':True,'previous_version':r['version']};public=False
    elif action in {'council_sign','council_certify'}:
        decision=r['decision']
        if r['kind']=='level_change' and decision.get('outcome')=='approve':validate_signed_level_change(c,r)
        if s in {'payment_extension_recorded','payment_extension_signed'}:
            ext=decision['pending_extension'];signatures=ext['signatures']
            actual=verified_governance_origin(c,r,ext) if os.environ.get('GUILD_PART12')=='1' else None
            if action=='council_sign' and not actual and u['login']!=ext['meeting']['chair_login']:fail(403,'Подписывает председательствующий')
            if u['login'] in {ext['actor'],*[v['login'] for v in signatures.values()]}:fail(403,'Нужен независимый подписант')
            proof=evidence(c,u,r,d.get('evidence_id'),own=True)
            if actual and proof['sha256']!=actual['chair_attestation' if action=='council_sign' else 'secretary_attestation']['evidence_sha256']:fail(409,'Нужна точная копия удостоверения из единого реестра')
            ext=ext|{'signatures':signatures|{u['role']:proof|{'login':u['login'],'nonlegal':True}}}
            if action=='council_certify':
                updated={k:v for k,v in decision.items() if k!='pending_extension'}|{'extension':ext}
                upd.update(state='notified',deadline=ext['new_deadline'],decision=updated,actors=actors)
                return detail(c,u,bump(c,u,r,action,reason,upd,{'approved_extension':True}))
            upd.update(state='payment_extension_signed',decision=decision|{'pending_extension':ext},actors=actors)
            return detail(c,u,bump(c,u,r,action,reason,upd,{},public=False))
        signatures=decision['signatures']
        actual=verified_governance_origin(c,r,decision) if os.environ.get('GUILD_PART12')=='1' else None
        if action=='council_sign' and not actual and u['login']!=decision['meeting']['chair_login']:fail(403,'Подписывает председательствующий')
        if u['login'] in {decision['actor'],r['created_by'],r['applicant_login'],* [x['login'] for x in signatures.values()]}:fail(403,'Нужен независимый подписант')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        if actual and proof['sha256']!=actual['chair_attestation' if action=='council_sign' else 'secretary_attestation']['evidence_sha256']:fail(409,'Нужна точная копия удостоверения из единого реестра')
        decision=decision|{'signatures':signatures|{u['role']:proof|{'login':u['login'],'nonlegal':True}}}
        if action=='council_certify' and decision['outcome']=='approve' and r['kind']=='exclusion':
            decision=decision|{'effective_date':date(actual['source_payload']['effective_date']) if actual else today(),'actor':u['login']}
            if actual:decision['legal_basis']=text(actual['source_payload']['effective_basis'],'основание даты',2000)
            policy().register_decision(c,u,r,decision)
        upd.update(state='council_signed' if action=='council_sign' else 'council_decided',decision=decision,actors=actors);public=False
    elif action=='notify':
        if not r['decision']:fail(409,'Отсутствует решение')
        received=date(d.get('received_date'))
        if received<r['decision']['decision_date'] or received>today():raise ValueError('Дата получения уведомления')
        approved=r['decision']['outcome']=='approve'
        if approved:validate_signed_level_change(c,r)
        upd.update(state='notified' if approved else 'refused',notified_at=now(),actors=actors,deadline=payment_deadline(r['kind'],received) if approved and r['kind'] not in {'exit','exclusion'} else None)
        upd['decision']=r['decision']|{'received_date':received,'notice_due':(datetime.date.fromisoformat(r['decision']['decision_date'])+datetime.timedelta(days=3)).isoformat()}
        details={'delivery':'local_only','outcome':r['decision']['outcome']}
    elif action=='payment_extend':
        decision=r['decision']
        if decision.get('extension') or decision.get('pending_extension'):fail(409,'Продление уже оформлено')
        new=date(d.get('new_deadline'));meeting=bound[0]['meeting'] if bound else meeting_record(d.get('meeting'))
        chair={'login':meeting['chair_login'],'role':'president'}
        if (not bound and not can(c,chair,r,'council_sign')) or chair['login']==u['login']:fail(403,'Нет действующего председательствующего')
        if not r['deadline'] or new<=r['deadline'] or new>(datetime.date.fromisoformat(r['deadline'])+datetime.timedelta(days=30)).isoformat():fail(409,'Превышен предельный срок')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='payment_extension_recorded',decision=decision|{'pending_extension':{'new_deadline':new,'meeting':meeting,'proof':proof,'reason':reason,'stamp':now(),'actor':u['login'],'signatures':{}}});public=False
    elif action=='payment_expire':
        if finance11_enabled() and finance11_marker(c,r):fail(409,'Есть своевременное подтверждение полной оплаты')
        proof=evidence(c,u,r,d.get('evidence_id'),own=True)
        upd.update(state='payment_expired',actors=actors,checks=r['checks']|{'payment_expire':{'proof':proof,'reason':reason,'actor':u['login'],'stamp':now()}})
    elif action=='acknowledge':
        upd['acknowledgments']=r['acknowledgments']|{u['login']:now()};details={'read':True}
    elif action=='apply':
        independent(r,u,action);decision=r['decision']
        if not decision or decision['outcome']!='approve' or not r['notified_at'] or not decision.get('effective_date'):fail(409,'Не выполнены условия реестрового действия')
        if decision['effective_date']>today():fail(409,'Дата вступления решения в силу ещё не наступила')
        verify_apply(c,r);org_id=ident(policy().apply_membership(c,u,r,decision));upd.update(state='applied',org_id=org_id,applied_at=now(),actors=actors);details={'org_id':org_id,'effective_date':decision['effective_date']}
    if bound:
        origin={'decision_id':bound[0]['id'],'sha256':bound[0]['sha256'],'source_version':bound[1]['version'],'source_sha256':bound[1]['sha256']}
        if action=='payment_extend':upd['decision']['pending_extension']['governance_origin']=origin
        else:upd['decision']['governance_origin']=origin
        details['governance_origin']=origin
    if action in {'register','check','kk_confirm','finance_confirm','council_decide','notify','apply'}:details['receipt']={'login':u['login'],'role':u['role'],'stamp':now(),'received_state':s}
    updated=bump(c,u,r,action,reason,upd,details,public)
    if bound:newer.record_application(c,u,*bound)
    return detail(c,u,updated)

def parse_list(query):
    if not isinstance(query,dict) or set(query)-{'state','kind','q','filter','cursor','limit'}:raise ValueError('Некорректный фильтр')
    def one(k,default=''):
        v=query.get(k,[default])
        if not isinstance(v,list) or len(v)!=1 or not isinstance(v[0],str):raise ValueError('Некорректный фильтр')
        return v[0]
    state,kind,q,flt=one('state'),one('kind'),one('q').strip().casefold(),one('filter','all');cursor=one('cursor','0');limit=one('limit','50')
    if state and state not in STATES or kind and kind not in KINDS or flt not in {'all','action'} or len(q)>500 or not cursor.isdigit() or not limit.isdigit() or len(cursor)>18 or not 1<=int(limit)<=100:raise ValueError('Некорректный фильтр')
    return state,kind,q,flt,int(cursor),int(limit)

def read_authority(c,u):
    factory=getattr(policy(),'case_policy_snapshot',None)
    return factory(c,u) if factory else None

def authorized_cases(c,u,authority=None):
    # The T2 batch helper is the exact read projection. Fail closed if a non-root helper returns global scope.
    scope=getattr(policy(),'readable_case_ids',None) if authority is None else None;ids=scope(c,u) if scope else None
    for rr in c.execute('SELECT * FROM membership_cases7 ORDER BY id'):
        if ids is not None and rr['id'] not in ids:continue
        r=decode(rr)
        if authority is not None:
            if not authority(r,'read'):continue
        elif (not scope or ids is None and u['role'] not in {'president','uit'}) and not can(c,u,r,'read'):continue
        yield r

def actionable(c,u,r,authority=None):return any(action_stage(r,u,a) and (authority(r,a) if authority is not None else can(c,u,r,a)) and (a!='apply' or r['decision'] and r['decision'].get('effective_date') and r['decision']['effective_date']<=today()) for a in INBOX)

def list_cases(c,u,query):
    state,kind,q,flt,cursor,limit=parse_list(query);after_cursor=0;total=0;limit_rows=[];authority=read_authority(c,u)
    for r in authorized_cases(c,u,authority):
        if state and state!=visible_state(u,r) or kind and kind!=r['kind']:continue
        a=basic(c,u,r,cap=flt=='action' or r['id']>cursor and len(limit_rows)<limit,authority=authority)
        if flt=='action' and not any(a['capabilities'].get(k) for k in INBOX):continue
        # Search only projected scalar fields, not private reasons or hidden attached filenames.
        if q and not any(q in str(a.get(k,'')).casefold() for k in ('id','title','inn','ogrn','kind','state')):continue
        total+=1
        if r['id']>cursor:
            after_cursor+=1
            if len(limit_rows)<limit:limit_rows.append(a)
    return {'items':limit_rows,'total':total,'next_cursor':limit_rows[-1]['id'] if after_cursor>limit else None,'can_create':policy().can_create_case(c,u) if hasattr(policy(),'can_create_case') else u['role'] in APPLICANTS|{'apu'}}

def dashboard_summary(c,u):
    """Trusted role-projected current dashboard; IDs are internal drill/filter metadata only."""
    u=actor(c,u);states=Counter();ids=[];inbox=[];authority=read_authority(c,u)
    for r in authorized_cases(c,u,authority):
        ids.append(r['id']);states[visible_state(u,r)]+=1
        if actionable(c,u,r,authority):inbox.append(r['id'])
    return {'total':len(ids),'state_counts':dict(states),'action_count':len(inbox),'authorized_ids':ids,'action_ids':inbox}

def history_points(c,u,start,end):
    """Read only real state transitions, using the current authorized case set.
    A first observed case creation starts the observation window but is not a transition.
    Applicant public events are filtered BEFORE comparison; UIT sees only state changes.
    """
    u=actor(c,u)
    def day(v):return v if type(v) is datetime.date else datetime.date.fromisoformat(date(v))
    start,end=day(start),day(end)
    if start>end or (end-start).days>366:raise ValueError('Интервал истории')
    ids=[r['id'] for r in authorized_cases(c,u,read_authority(c,u))];counts=Counter();observed=None
    for i in range(0,len(ids),500):
        batch=ids[i:i+500];sql='SELECT case_id,state,stamp FROM membership_events7 WHERE case_id IN ('+','.join('?' for _ in batch)+')'
        if u['role'] in APPLICANTS:sql+=' AND public=1'
        last={}
        for h in c.execute(sql+' ORDER BY case_id,version',batch):
            try:d=datetime.datetime.fromisoformat(h['stamp']).astimezone(datetime.timezone.utc).date()
            except (ValueError,TypeError):continue
            if d>end:continue
            if observed is None or d<observed:observed=d
            if h['case_id'] in last and last[h['case_id']]!=h['state'] and start<=d<=end:counts[d]+=1
            last[h['case_id']]=h['state']
    days=[start+datetime.timedelta(days=i) for i in range((end-start).days+1)]
    return {'availability':'available' if observed is not None else 'no_history','points':[{'date':d.isoformat(),'value':counts[d] if observed is not None and d>=observed else None} for d in days],'note':'Реальные переходы состояния дел, доступных активной роли сейчас. Даты до первого наблюдения неизвестны.'}

def draft_request(c,u,r):
    if u['role']!='apu' or r['state']!='registered' or not can(c,u,r,'requirement'):fail(403,'Дозапрос недоступен')
    missing=[p for p in r['requirements'] if p['applicable'] and p['status']!='verified']
    lines=['Учебный дозапрос по делу №'+str(r['id'])+'.','Для продолжения проверки просим предоставить или уточнить следующие позиции:']
    lines.extend('• '+p['title'] for p in missing)
    if not missing:lines=['Учебный перечень проверен; дозапрос не требуется.']
    return {'case_id':r['id'],'version':r['version'],'local_only':True,'missing':[p['id'] for p in missing],'draft':'\n'.join(lines)}

def route(path):
    if path==BASE:return ()
    if path==BASE+'/templates':return ('templates',)
    m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})(?:/(action|files|draft-request|reapply-draft)(?:/([1-9][0-9]{0,17}))?)?',path)
    if not m:return None
    id,a,n=m.groups();return int(id),a,int(n) if n else None

def get(c,u,path,query):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    try:
        if not enabled():fail(403,'Режим недоступен')
        u=actor(c,u)
        if rt==():return 200,list_cases(c,u,query)
        if query:raise ValueError('Некорректный запрос')
        if rt==('templates',):return 200,templates()
        id,a,n=rt;r=row(c,u,id)
        if a is None:return 200,detail(c,u,r)
        if a=='draft-request' and n is None:return 200,draft_request(c,u,r)
        if a=='reapply-draft' and n is None:return 200,reapply_draft(c,u,r)
        if a=='files' and n:
            if not can(c,u,r,'file'):fail(404,'Файл недоступен')
            f=file_row(c,u,r,n);return 200,f['content'],f['mime'],f['name']
        fail(404,'Не найдено')
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}

def post(c,u,path,d):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    if not enabled():return 403,{'error':'Режим недоступен'}
    c.execute('SAVEPOINT membership7_change')
    try:
        u=actor(c,u)
        if rt==():result=create(c,u,d)
        elif len(rt)!=3:fail(404,'Не найдено')
        else:
            id,a,n=rt;r=row(c,u,id)
            if n or a not in {'action','files'}:fail(404,'Не найдено')
            result=(200,(perform if a=='action' else upload)(c,u,r,d))
        c.execute('RELEASE membership7_change');return result
    except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError,binascii.Error,UnicodeError,InvalidOperation) as e:
        c.execute('ROLLBACK TO membership7_change');c.execute('RELEASE membership7_change');status=e.status if isinstance(e,Reject) else 400
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректные данные'}
