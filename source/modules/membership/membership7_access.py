"""Part 7 only: case-local identities, authoritative educational membership and representatives."""
import datetime,json,os,re,secrets,sqlite3
import app,access,portal,organization as org

BASE='/api/membership7/representatives'
CASE_ROLES={'cc','accountant','council','council_secretary','deputy_council','director'}
CASE_ASSIGN_ROLES=CASE_ROLES|{'apu','uit'}
SCOPES={'profile','contracts','documents','selfcontrol','representatives'}
CASE_ACTIONS={'read','create','submit','register','revise','return','check','kk_confirm','finance_confirm','finance_reopen','council_decide','notify','apply','assign','upload','file','export','receive'}

def enabled():return os.environ.get('GUILD_PART07')=='1'
def fail(code,message):raise org.Reject(code,message)
def today():return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
def date(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Некорректная дата')
    return datetime.date.fromisoformat(v).isoformat()
def table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())
def actor(c,u):
    if not enabled():fail(403,'Раздел недоступен в этом режиме')
    return access.actor(c,u)
def login_of(v):
    if isinstance(v,dict):return v.get('login')
    if isinstance(v,str):
        if v.startswith('{'):
            try:return json.loads(v).get('login')
            except (ValueError,TypeError,AttributeError):return None
        return v
    return None

def init():
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS membership_current7(org_id INTEGER PRIMARY KEY REFERENCES entries(id),active INTEGER NOT NULL CHECK(active IN(0,1)),episode INTEGER NOT NULL,version INTEGER NOT NULL,effective_date TEXT NOT NULL,decision_number TEXT NOT NULL,case_id INTEGER);
        CREATE TABLE IF NOT EXISTS membership_episode_events7(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),case_id INTEGER UNIQUE,kind TEXT NOT NULL,episode INTEGER NOT NULL,active INTEGER NOT NULL,version INTEGER NOT NULL,effective_date TEXT NOT NULL,decision_number TEXT NOT NULL,registry_number TEXT NOT NULL,levels TEXT NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(org_id,version));
        CREATE TABLE IF NOT EXISTS membership_exit_orders7(case_id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),episode INTEGER NOT NULL,effective_date TEXT NOT NULL,decision_number TEXT NOT NULL,kind TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS membership_exit_due7 ON membership_exit_orders7(org_id,episode,effective_date);
        CREATE TABLE IF NOT EXISTS membership_case_assignments7(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,reason TEXT NOT NULL,issuer TEXT NOT NULL,created TEXT NOT NULL,revoked_at TEXT,UNIQUE(case_id,login,role,start,end));
        CREATE INDEX IF NOT EXISTS membership_case_lookup7 ON membership_case_assignments7(login,role,case_id,start,end,revoked_at);
        CREATE INDEX IF NOT EXISTS membership_case_target7 ON membership_case_assignments7(case_id,role,login);
        CREATE TABLE IF NOT EXISTS membership_applicants7(login TEXT PRIMARY KEY REFERENCES accounts(login),start TEXT NOT NULL,end TEXT NOT NULL,revoked_at TEXT);
        CREATE TABLE IF NOT EXISTS membership_intake7(login TEXT PRIMARY KEY REFERENCES accounts(login),start TEXT NOT NULL,end TEXT NOT NULL,revoked_at TEXT);
        CREATE TABLE IF NOT EXISTS membership_representatives7(id INTEGER PRIMARY KEY,org_id INTEGER NOT NULL REFERENCES entries(id),episode INTEGER NOT NULL,login TEXT NOT NULL,scopes TEXT NOT NULL,can_submit INTEGER NOT NULL CHECK(can_submit IN(0,1)),start TEXT NOT NULL,end TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,reason TEXT NOT NULL,requester TEXT NOT NULL,requester_role TEXT NOT NULL,created TEXT NOT NULL,reviewer TEXT,review_reason TEXT,reviewed_at TEXT,applier TEXT,applied_at TEXT,appointment_id INTEGER REFERENCES access_appointments(id),revoked_by TEXT,revoked_at TEXT,revoke_reason TEXT);
        CREATE INDEX IF NOT EXISTS membership_representative_scope7 ON membership_representatives7(login,org_id,episode,state,start,end);
        CREATE INDEX IF NOT EXISTS membership_representative_org7 ON membership_representatives7(org_id,episode,state,id);
        CREATE TABLE IF NOT EXISTS membership_rep_history7(id INTEGER PRIMARY KEY,rep_id INTEGER NOT NULL REFERENCES membership_representatives7(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(rep_id,version));
        ''')

def current(c,id):return c.execute('SELECT * FROM membership_current7 WHERE org_id=?',(id,)).fetchone() if table(c,'membership_current7') else None
def member_active(c,id):
    r=current(c,id)
    return bool(r and r['active'] and r['effective_date']<=today() and not c.execute('SELECT 1 FROM membership_exit_orders7 WHERE org_id=? AND episode=? AND effective_date<=?',(id,r['episode'],today())).fetchone())
def permission_map(c,login):
    """One read snapshot, not a process cache. Current episode and active appointment required."""
    if not enabled() or not table(c,'membership_representatives7'):return {}
    t=access.now();d=today();result={}
    for r in c.execute('''SELECT r.org_id,r.scopes,r.can_submit FROM membership_representatives7 r
      JOIN membership_current7 m ON m.org_id=r.org_id AND m.episode=r.episode AND m.active=1 AND m.effective_date<=?
      JOIN accounts a ON a.login=r.login AND a.active=1 AND a.role='member'
      JOIN member_accounts b ON b.login=r.login AND b.organization=r.org_id
      JOIN access_appointments p ON p.id=r.appointment_id AND p.login=r.login AND p.role='member' AND p.scope_kind='organization' AND p.scope_id=r.org_id AND p.revoked_at IS NULL AND p.start<=? AND p.end>?
      WHERE r.login=? AND r.state='applied' AND r.start<=? AND r.end>? AND r.revoked_at IS NULL
      AND NOT EXISTS(SELECT 1 FROM membership_exit_orders7 x WHERE x.org_id=r.org_id AND x.episode=r.episode AND x.effective_date<=?)''',(d,t,t,login,t,t,d)):
        read,write=result.setdefault(r['org_id'],(set(),set()));scopes=set(json.loads(r['scopes']))&SCOPES;read.update(scopes)
        if r['can_submit']:write.update(scopes)
    return result

def member_org(c,login,id):return bool(permission_map(c,login).get(id, (set(),set()))[0])
def member_can(c,u,id,scope,write=False):
    if not u or u.get('role')!='member' or scope not in SCOPES or not enabled():return False
    p=permission_map(c,u['login']);return bool(id in p and scope in p[id][1 if write else 0])
def member_any(c,u,scope,write=False):return bool(u and u.get('role')=='member' and any(scope in x[1 if write else 0] for x in permission_map(c,u['login']).values()))
def membership_projection_map(c,ids):
    if not ids or not table(c,'membership_current7'):return {}
    result={};d=today();ids=list(set(ids))
    for i in range(0,len(ids),500):
        chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
        sql=f"""SELECT m.*,h.kind,h.levels,x.effective_date exit_date,x.decision_number exit_decision,x.kind exit_kind FROM membership_current7 m
          LEFT JOIN membership_episode_events7 h ON h.org_id=m.org_id AND h.version=m.version
          LEFT JOIN membership_exit_orders7 x ON x.org_id=m.org_id AND x.episode=m.episode AND x.effective_date<=?
          WHERE m.org_id IN ({ph})"""
        for r in c.execute(sql,[d,*chunk]):
            active=bool(r['active'] and r['effective_date']<=d and not r['exit_date']);kind=r['exit_kind'] or r['kind'];result[r['org_id']]={'org_id':r['org_id'],'active':active,'episode':r['episode'],'effective_date':r['exit_date'] or r['effective_date'],'decision_number':r['exit_decision'] or r['decision_number'],'kind':kind,'levels':json.loads(r['levels']) if r['levels'] else {},'version':r['version']}
    if table(c,'membership_cases7'):
        for i in range(0,len(ids),500):
            chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
            for r in c.execute("SELECT org_id FROM membership_cases7 WHERE org_id IN ("+ph+") AND kind='level_correction' AND state IN ('correction_blocked','correction_certified','correction_ordered')",chunk):
                if r['org_id'] in result:result[r['org_id']]['level_under_review']=True
    return result
def membership_projection(c,id):return membership_projection_map(c,[id]).get(id)
def confirmed_payments(c,u,id):
    """Current episode's verified educational payment evidence, never financial totals or private proof."""
    id=access.ident(id)
    if not enabled() or not access.has_role(c,u):fail(403,'Раздел недоступен')
    if not (u['role']=='president' or u['role']=='apu' and access.covers(c,u,1,entry_id=id) or member_can(c,u,id,'profile')):fail(404,'Организация недоступна')
    r=current(c,id)
    if not r or not table(c,'membership_cases7'):return []
    result=[]
    for row in c.execute("""SELECT h.decision_number,h.effective_date,b.payments FROM membership_episode_events7 h JOIN membership_cases7 b ON b.id=h.case_id AND b.state='applied' WHERE h.org_id=? AND h.episode=? AND h.active=1 AND h.kind IN ('accept','reapply','level_change') ORDER BY h.version""",(id,r['episode'])):
        for p in json.loads(row['payments']):
            if p.get('quality')=='confirmed' and p.get('kind') in {'entry_fee','membership_fee','vv','odo'} and p.get('currency')=='RUB' and isinstance(p.get('amount'),(int,str)):
                result.append({k:p[k] for k in ('kind','amount','currency','date','quality')}|{'decision_number':row['decision_number'],'effective_date':row['effective_date']})
    return result

def active_appointment_ids(c):
    if not table(c,'membership_representatives7'):return set()
    t=access.now();d=today();return {r['id'] for r in c.execute("""SELECT DISTINCT a.id FROM membership_representatives7 r JOIN membership_current7 m ON m.org_id=r.org_id AND m.episode=r.episode AND m.active=1 AND m.effective_date<=? JOIN accounts b ON b.login=r.login AND b.role='member' AND b.active=1 JOIN member_accounts mb ON mb.login=r.login AND mb.organization=r.org_id JOIN access_appointments a ON a.id=r.appointment_id AND a.revoked_at IS NULL AND a.start<=? AND a.end>? WHERE r.state='applied' AND r.revoked_at IS NULL AND r.start<=? AND r.end>? AND NOT EXISTS(SELECT 1 FROM membership_exit_orders7 x WHERE x.org_id=r.org_id AND x.episode=r.episode AND x.effective_date<=?)""",(d,t,t,t,t,d))}

def membership_history(c,id):
    return [{**dict(r),'levels':json.loads(r['levels'])} for r in c.execute('SELECT * FROM membership_episode_events7 WHERE org_id=? ORDER BY version',(id,))]

def seed_existing(c):
    """Trusted Part7 bootstrap from known synthetic Part6 rows and live explicit grants only."""
    for r in c.execute('SELECT * FROM entries WHERE registry=1').fetchall():
        data=json.loads(r['data']);status=str(data.get('member_status','')).casefold()
        if status not in {'действующий','действует','активный'}:continue
        id=r['id'];d=data.get('member_since') or today();decision=data.get('member_decision') or 'Учебная исходная запись';registry=data.get('registry_number') or ''
        if not c.execute('INSERT OR IGNORE INTO membership_current7 VALUES(?,1,1,1,?,?,NULL)',(id,d,decision)).rowcount:continue
        event(c,id,None,'seed',1,True,1,d,decision,registry,{k:data.get(k) for k in ('level_vv','level_odo')},'seed','Начальная синтетическая конфигурация')
        for p in c.execute('''SELECT p.*,b.can_submit FROM access_appointments p JOIN member_accounts b ON b.login=p.login AND b.organization=p.scope_id JOIN accounts a ON a.login=p.login AND a.role='member' AND a.active=1 WHERE p.role='member' AND p.scope_kind='organization' AND p.scope_id=? AND p.revoked_at IS NULL AND p.end>?''',(id,access.now())).fetchall():
            rid=c.execute('''INSERT INTO membership_representatives7(org_id,episode,login,scopes,can_submit,start,end,state,version,reason,requester,requester_role,created,reviewer,review_reason,reviewed_at,applier,applied_at,appointment_id) VALUES(?,1,?,?,?,?,?,'applied',1,?,'seed','system',?,'seed',?,?,'seed',?,?)''',(id,p['login'],access.j(sorted(SCOPES)),p['can_submit'],p['start'],p['end'],'Начальное учебное представительство',access.now(),'Учебное основание',access.now(),access.now(),p['id'])).lastrowid
            rep_event(c,rid,1,'seed',{'login':'seed','role':'system'},'Начальная синтетическая конфигурация')

def _period(start,end):
    start=access.stamp(start) if start else access.now();end=access.stamp(end) if end else access.future()
    if start>=end or end<=access.now():raise ValueError('Некорректный период назначения')
    return start,end
def seed_applicant(c,login,start=None,end=None):
    a=access.active_account(c,login)
    if not a or a['role']!='applicant':fail(403,'Недопустимый кандидат')
    start,end=_period(start,end);c.execute('INSERT INTO membership_applicants7 VALUES(?,?,?,NULL) ON CONFLICT(login) DO NOTHING',(login,start,end))
def seed_intake(c,login,start=None,end=None):
    if not access.has_role(c,{'login':login,'role':'apu'}):fail(403,'Недопустимый сотрудник АПУ')
    start,end=_period(start,end);c.execute('INSERT INTO membership_intake7 VALUES(?,?,?,NULL) ON CONFLICT(login) DO NOTHING',(login,start,end))
def timed(c,table_name,login):
    if not table(c,table_name):return False
    return bool(c.execute(f'SELECT 1 FROM {table_name} WHERE login=? AND start<=? AND end>? AND revoked_at IS NULL',(login,access.now(),access.now())).fetchone())
def case_assignments(c,login,role):
    if not table(c,'membership_case_assignments7'):return set()
    t=access.now();return {r['case_id'] for r in c.execute('SELECT case_id FROM membership_case_assignments7 WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(login,role,t,t))}
def extra_roles(c,login):
    if not enabled():return set()
    a=access.active_account(c,login)
    if not a:return set()
    role=a['role']
    if role=='applicant' and timed(c,'membership_applicants7',login):return {role}
    if role in CASE_ROLES and case_assignments(c,login,role):return {role}
    return set()
def seed_case_assignment(c,case_id,login,role,start=None,end=None,reason='Учебное назначение',issuer='seed'):
    id=access.ident(case_id);a=access.active_account(c,login)
    if role not in CASE_ASSIGN_ROLES or not a or (role in CASE_ROLES and a['role']!=role or role in {'apu','uit'} and not access.has_role(c,{'login':login,'role':role})):fail(403,'Недопустимая роль или получатель')
    start,end=_period(start,end);reason=access.text(reason,'основание',2000)
    rid=c.execute('INSERT OR IGNORE INTO membership_case_assignments7(case_id,login,role,start,end,reason,issuer,created) VALUES(?,?,?,?,?,?,?,?)',(id,login,role,start,end,reason,issuer,access.now())).lastrowid
    return rid

def _case_gate(u,case,action,assigned,owner_ok,member_permissions,intake,create_ok=False):
    """Pure policy decision shared by direct checks and per-read snapshot."""
    role=u['role'];login=u['login'];id=case.get('id');owner=case.get('org_id');created=login_of(case.get('created_by'));applicant=case.get('applicant_login')
    if role=='president':return action in {'read','assign','file','export','council_sign','upload','correction_refer','correction_block','correction_order'} and id is not None
    if role=='applicant':return applicant==login and action in {'read','create','submit','revise','upload','file','export','acknowledge'}
    if role=='member':return bool(owner and (action=='create' or applicant==login or created==login) and 'profile' in member_permissions.get(owner,(set(),set()))[0 if action in {'read','file','export'} else 1] and action in {'create','read','submit','revise','upload','file','export','acknowledge'})
    if role=='uit':return action=='read' or assigned and action in {'apply','receive','correction_prepare'}
    if role in CASE_ROLES:
        if not assigned or case.get('state')=='draft':return False
        return action in {'read','file','export','receive','return','upload'} or action in {'cc':{'kk_confirm'},'accountant':{'finance_confirm','finance_reopen','payment_expire','correction_certificate'},'council':{'council_decide','council_reopen','payment_extend'},'council_secretary':{'council_certify','correction_register'},'deputy_council':{'correction_review'},'director':{'correction_initiate','correction_notify'}}[role] and login not in {created,applicant}
    if role!='apu':return False
    if case.get('source') in {'candidate','member'} and case.get('state')=='draft' and created!=login:return False
    if owner and not owner_ok:return False
    if action=='create':return bool(create_ok)
    intake_case=not owner and case.get('state')=='submitted' and not case.get('responsible') and intake
    if action in {'read','file','export'}:return bool(assigned or owner_ok or intake_case)
    if action in {'register','assign'} and case.get('state')=='submitted' and not case.get('responsible'):return bool(assigned or owner_ok or intake_case)
    return bool(assigned and action in {'submit','register','revise','return','check','requirement','notify','assign','upload','receive'})

CASE_PROCEDURES={'register':'membership_register','notify':'membership_register','check':'membership_register','requirement':'membership_register','kk_confirm':'membership_expertise','finance_confirm':'membership_finance','finance_reopen':'membership_finance','payment_expire':'membership_finance','correction_certificate':'membership_finance','council_decide':'membership_council','council_reopen':'membership_council','payment_extend':'membership_council','council_certify':'membership_council_secretary','correction_register':'membership_council_secretary','correction_review':'membership_deputy_review','correction_initiate':'membership_director','correction_notify':'membership_director','council_sign':'membership_president','correction_refer':'membership_president','correction_block':'membership_president','correction_order':'membership_president','apply':'membership_registry_apply','correction_prepare':'membership_registry_apply'}
def authority_case(c,u,case,action):
    procedure=({'apu':'membership_register','cc':'membership_expertise','accountant':'membership_finance','council':'membership_council'}.get(u['role']) if action=='return' else CASE_PROCEDURES.get(action))
    if procedure is None:return True
    import authority_r
    return authority_r.allowed(c,u,procedure,case_id=case.get('id'),org_id=case.get('org_id'),service='membership')

def can_case(c,u,case,action='read'):
    if not enabled() or not isinstance(case,dict) or not u or not access.has_role(c,u):return False
    role=u['role'];login=u['login'];id=case.get('id');owner=case.get('org_id');applicant=case.get('applicant_login')
    assigned=bool(id and id in case_assignments(c,login,role));owner_ok=bool(role=='apu' and owner and access.covers(c,u,1,entry_id=owner));member_permissions=permission_map(c,login) if role=='member' else {};intake=role=='apu' and timed(c,'membership_intake7',login);create_ok=False
    if role=='apu' and action=='create':
        if applicant:
            candidate={'login':applicant,'role':'applicant'};member={'login':applicant,'role':'member'}
            if case.get('kind') in {'accept','reapply'} and not access.has_role(c,candidate) or case.get('kind') not in {'accept','reapply'} and not (owner and member_can(c,member,owner,'profile')):return False
        create_ok=bool(access.can_create(c,u,1) and (not owner or owner_ok))
    return _case_gate(u,case,action,assigned,owner_ok,member_permissions,intake,create_ok) and authority_case(c,u,case,action)

class CasePolicySnapshot:
    def __init__(self,c,u):
        self.c=c;self.u=u;self.active=enabled() and access.has_role(c,u);role=u['role'];login=u['login'];self.ids=case_assignments(c,login,role) if self.active else set();self.scope=access.ReadScope(c,u) if self.active and role=='apu' else None;self.perms=permission_map(c,login) if self.active and role=='member' else {};self.intake=bool(self.active and role=='apu' and timed(c,'membership_intake7',login))
        self.authorities=set()
        import authority_r
        if self.active and table(c,'authority_appointments_r'):
            t=access.now()
            self.authorities={(r['procedure'],r['scope_kind'],r['scope_id']) for r in c.execute("SELECT procedure,scope_kind,scope_id,issuer,position FROM authority_appointments_r WHERE login=? AND role=? AND matrix_version=? AND revoked_at IS NULL AND start<=? AND end>?",(login,role,authority_r.VERSION,t,t)) if r['procedure'] in authority_r.MATRIX and role in authority_r.MATRIX[r['procedure']][0] and r['scope_kind'] in authority_r.MATRIX[r['procedure']][1] and r['issuer']==authority_r.MATRIX[r['procedure']][2] and r['position']==authority_r.MATRIX[r['procedure']][3]}
    def can_case(self,case,action='read'):
        if not self.active:return False
        if action=='create':return can_case(self.c,self.u,case,action)
        id=case.get('id');owner=case.get('org_id');covered=bool(self.scope and owner and self.scope.covers_organization(owner))
        procedure=({'apu':'membership_register','cc':'membership_expertise','accountant':'membership_finance','council':'membership_council'}.get(self.u['role']) if action=='return' else CASE_PROCEDURES.get(action))
        typed=procedure is None or any((procedure,k,v) in self.authorities for k,v in (('case',id),('organization',owner),('process','membership')))
        return _case_gate(self.u,case,action,id in self.ids,covered,self.perms,self.intake) and typed
    def readable_ids(self):
        """Минимальные реквизиты до чтения полного бизнес-содержимого."""
        if not self.active:return set()
        if self.u['role'] in {'president','uit'}:return None
        if not table(self.c,'membership_cases7'):return set()
        return {r['id'] for r in self.c.execute('SELECT id,org_id,applicant_login,created_by,state,responsible,source FROM membership_cases7') if self.can_case(dict(r),'read')}
    __call__=can_case

def case_policy_snapshot(c,u):return CasePolicySnapshot(c,u)
def can_create_case(c,u):
    if not enabled() or not access.has_role(c,u):return False
    return u['role']=='applicant' or u['role']=='apu' and access.can_create(c,u,1) or u['role']=='member' and member_any(c,u,'profile',True)
def readable_case_ids(c,u):return case_policy_snapshot(c,u).readable_ids()

def assign_created_case(c,u,case):
    if u['role']!='apu' or login_of(case.get('created_by'))!=u['login'] or case.get('state')!='draft' or not can_case(c,u,case,'create'):fail(403,'Создание дела недоступно')
    owner=case.get('org_id');eligible=[r['end'] for r in access.appointment_rows(c,u['login'],'apu') if r['scope_kind']=='organization' and (not owner or r['scope_id']==owner) or r['scope_kind']=='registry' and r['scope_id']==1];intake=c.execute('SELECT end FROM membership_intake7 WHERE login=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],access.now(),access.now())).fetchone()
    if intake:eligible.append(intake['end'])
    if not eligible:fail(403,'Нет действующего назначения')
    seed_case_assignment(c,case['id'],u['login'],'apu',end=min(eligible),reason='Первоначальное учебное назначение на дело',issuer=u['login'])

def claim_case(c,u,case):
    if u['role']!='apu' or not can_case(c,u,case,'register'):fail(403,'Регистрация недоступна')
    id=access.ident(case['id'])
    if id in case_assignments(c,u['login'],'apu'):return
    ends=[r['end'] for r in access.appointment_rows(c,u['login'],'apu')]
    intake=c.execute('SELECT end FROM membership_intake7 WHERE login=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],access.now(),access.now())).fetchone()
    if intake:ends.append(intake['end'])
    if not ends:fail(403,'Нет действующего назначения')
    seed_case_assignment(c,id,u['login'],'apu',end=min(ends),reason='Учебная регистрация дела',issuer=u['login'])

def assign_case(c,u,case,payload):
    if not can_case(c,u,case,'assign'):fail(403,'Нет полномочий назначения')
    if not isinstance(payload,dict) or not {'login','role','reason'}<=set(payload) or set(payload)-{'login','role','start','end','reason'}:raise ValueError('Поля назначения')
    login=access.text(payload['login'],'логин',48);role=payload['role'];id=access.ident(case['id'])
    if role in CASE_ROLES and login in {u['login'],login_of(case.get('created_by')),case.get('applicant_login')}:fail(403,'Независимое назначение обязательно')
    if role=='apu' and case.get('org_id') and not access.covers(c,{'login':login,'role':'apu'},1,entry_id=case['org_id']):fail(403,'Получатель вне организации')
    if c.execute('SELECT 1 FROM membership_case_assignments7 WHERE case_id=? AND login=? AND role<>? AND role IN (\'cc\',\'accountant\',\'council\') AND revoked_at IS NULL AND end>?',(id,login,role,access.now())).fetchone():fail(403,'Несовместимые полномочия')
    rid=seed_case_assignment(c,id,login,role,payload.get('start'),payload.get('end'),payload['reason'],u['login']);access.audit(c,u,'membership_case_assign',rid,'ok','Учебное назначение');return rid


def event(c,id,case_id,kind,episode,active,version,effective,number,registry,levels,login,reason):
    c.execute('INSERT INTO membership_episode_events7(org_id,case_id,kind,episode,active,version,effective_date,decision_number,registry_number,levels,actor,reason,stamp) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(id,case_id,kind,episode,int(active),version,effective,number,registry,access.j(levels),login,reason,access.now()))
def register_decision(c,u,case,decision):
    if case['kind'] not in {'exit','exclusion'} or decision['outcome']!='approve':return
    if not can_case(c,u,case,'council_certify' if case['kind']=='exclusion' else 'register'):fail(403,'Нет полномочий решения')
    id=access.ident(case['org_id']);r=current(c,id)
    if not r or not r['active']:fail(409,'Членство не действует')
    effective=date(decision['effective_date']);number=access.text(decision['decision_number'],'решение',200)
    if c.execute('SELECT 1 FROM membership_exit_orders7 WHERE org_id=? AND episode=? AND case_id<>?',(id,r['episode'],case['id'])).fetchone():fail(409,'Уже принято решение о прекращении')
    c.execute('INSERT OR IGNORE INTO membership_exit_orders7 VALUES(?,?,?,?,?,?,?,?)',(case['id'],id,r['episode'],effective,number,case['kind'],u['login'],access.now()))
    if case['kind']=='exit':revoke_episode(c,id,r['episode'],u['login'],'Учебная фиксация поступившего заявления о выходе')
def revoke_episode(c,id,episode,login,reason):
    rows=c.execute("SELECT * FROM membership_representatives7 WHERE org_id=? AND episode=? AND state IN ('applied','pending','confirmed')",(id,episode)).fetchall();stamp=access.now()
    for r in rows:
        c.execute("UPDATE membership_representatives7 SET state='revoked',version=version+1,revoked_at=?,revoked_by=?,revoke_reason=? WHERE id=?",(stamp,login,reason,r['id']));rep_event(c,r['id'],r['version']+1,'membership_exit',{'login':login,'role':'uit'},reason)
        if r['appointment_id']:c.execute('UPDATE access_appointments SET revoked_at=?,revoked_by=? WHERE id=? AND revoked_at IS NULL',(stamp,login,r['appointment_id']))
        access.revoke_sessions(r['login'])
    # Defensive revoke old migrated grants even if no corresponding representation.
    for r in c.execute("SELECT DISTINCT login FROM access_appointments WHERE role='member' AND scope_kind='organization' AND scope_id=? AND revoked_at IS NULL",(id,)).fetchall():access.revoke_sessions(r['login'])
    c.execute("UPDATE access_appointments SET revoked_at=?,revoked_by=? WHERE role='member' AND scope_kind='organization' AND scope_id=? AND revoked_at IS NULL",(stamp,login,id));c.execute('UPDATE member_accounts SET can_submit=0 WHERE organization=?',(id,))

def apply_membership(c,u,case,decision):
    """Trusted lifecycle adapter; called only inside the validated core technical transition."""
    if not can_case(c,u,case,'correction_prepare' if case['kind']=='level_correction' else 'apply') or case.get('state') not in {'notified','finance_confirmed','correction_ordered'} or decision.get('outcome')!='approve':fail(403,'Техническое оформление не разрешено')
    effective=date(decision['effective_date']);number=access.text(decision['decision_number'],'решение',200);reason=access.text(decision['reason'],'основание',2000)
    if effective>today():fail(409,'Дата вступления решения ещё не наступила')
    case_id=access.ident(case['id']);kind=case['kind'];existing=c.execute('SELECT org_id,kind,decision_number FROM membership_episode_events7 WHERE case_id=?',(case_id,)).fetchone()
    if existing:
        if existing['kind']!=kind or existing['decision_number']!=number:fail(409,'Решение уже оформлено')
        return existing['org_id']
    id=case.get('org_id');row=c.execute('SELECT e.*,m.version,m.archived FROM entries e JOIN org_meta m ON m.entry_id=e.id WHERE e.registry=1 AND e.id=?',(id,)).fetchone() if id else None
    if not row and kind in {'accept','reapply'}:
        row=c.execute("SELECT e.*,m.version,m.archived FROM entries e JOIN org_meta m ON m.entry_id=e.id WHERE e.registry=1 AND json_extract(e.data,'$.inn')=?",(case['inn'],)).fetchone();id=row['id'] if row else None
    if kind not in {'accept','reapply','level_change','level_correction','exit','exclusion'}:raise ValueError('Вид дела')
    if not row and kind not in {'accept','reapply'}:fail(409,'Организация отсутствует')
    if kind=='accept' and row:fail(409,'Реквизиты дела требуют проверки')
    if kind=='reapply' and not row:fail(409,'Реквизиты дела требуют проверки')
    r=current(c,id) if id else None;old=json.loads(row['data']) if row else {};active=kind not in {'exit','exclusion'};episode=r['episode'] if r else 0;version=(r['version'] if r else 0)+1
    if kind in {'accept','reapply'}:
        if kind=='reapply' and (not r or old.get('inn')!=case.get('inn') or old.get('ogrn')!=case.get('ogrn') or old.get('subject_type')!=case.get('subject_type')):fail(409,'Реквизиты дела требуют проверки')
        if r and r['active']:fail(409,'Членство уже действует')
        episode+=1
        if row and r:revoke_episode(c,id,r['episode'],u['login'],'Новое учебное вступление; старые права не переносятся')
    elif not r or not r['active']:fail(409,'Нет действующего членства для решения')
    elif any(old.get(k)!=case.get(k) for k in ('inn','ogrn','subject_type')):fail(409,'Реквизиты организации изменились; требуется ручная сверка')
    if kind in {'exit','exclusion'}:
        order=c.execute('SELECT * FROM membership_exit_orders7 WHERE case_id=? AND org_id=? AND episode=? AND effective_date=? AND decision_number=? AND kind=?',(case_id,id,r['episode'],effective,number,kind)).fetchone()
        if not order or order['actor']!=login_of(decision.get('actor')):fail(409,'Нет совпадающего зарегистрированного решения о прекращении')
    elif kind in {'level_change','level_correction'} and not member_active(c,id):fail(409,'Членство прекращено')
    if kind=='level_change':
        import membership7
        membership7.validate_signed_level_change(c,case)
    levels=org.normalize(case['levels']) if kind in {'accept','reapply','level_change','level_correction'} else {k:old.get(k) for k in ('level_vv','level_odo')}
    if set(levels)-{'level_vv','level_odo'}:raise ValueError('Уровни ответственности')
    registry=decision.get('registry_number') or old.get('registry_number')
    if kind in {'accept','reapply'}:
        fields=org.normalize({'inn':case['inn'],'ogrn':case.get('ogrn'),'subject_type':case['subject_type'],'registry_number':registry,'source':case['source'],'member_status':'Действующий','member_since':effective,'member_decision':number,'quality':'подтверждено',**levels});org.identity(fields)
        if row:
            if old.get('inn')!=fields['inn']:fail(409,'Организация не совпадает с решением')
            org.duplicate(c,{**old,**fields},id)
        else:
            id=org.insert(c,org.clean_text(case['title'],'наименование',required=True),fields,u['login'],'Учебное реестровое действие');row=None
            responsible=case.get('responsible')
            if responsible and access.has_role(c,{'login':responsible,'role':'apu'}):
                assignment=c.execute("SELECT min(end) end FROM membership_case_assignments7 WHERE case_id=? AND login=? AND role='apu' AND start<=? AND end>? AND revoked_at IS NULL",(case_id,responsible,access.now(),access.now())).fetchone()
                if assignment and assignment['end']:access.insert_assignment(c,responsible,'apu','organization',id,access.now(),assignment['end'],False,'Учебное членство: ответственное АПУ',u['login'])
    elif kind in {'level_change','level_correction'}:fields=org.normalize({'member_decision':number,**levels})
    else:fields=org.normalize({'member_status':'Прекращено' if kind=='exit' else 'Исключён','member_decision':number})
    if row:
        data={**old,**fields};changes={k:{'old':old.get(k),'new':v} for k,v in fields.items() if old.get(k)!=v};changes['membership_event']={'old':None,'new':{'case_id':case_id,'kind':kind,'effective_date':effective,'decision_number':number}}
        if kind=='reapply' and row['archived']:
            c.execute('UPDATE org_meta SET archived=0 WHERE entry_id=?',(id,));changes['archived']={'old':True,'new':False}
        c.execute('UPDATE entries SET data=?,source=? WHERE id=?',(org.j(data),data.get('source') or row['source'],id));org.bump(c,row,u,'Учебное реестровое действие',changes)
    if kind in {'exit','exclusion'}:
        app.create(c,{'registry':3,'title':'Учебное выбытие','source':'Учебное решение '+number,'data':{'organization':id,'exit_date':effective,'reason':reason}});revoke_episode(c,id,episode,u['login'],'Прекращение учебного членства')
    if r:
        if c.execute('UPDATE membership_current7 SET active=?,episode=?,version=?,effective_date=?,decision_number=?,case_id=? WHERE org_id=? AND version=?',(int(active),episode,version,effective,number,case_id,id,r['version'])).rowcount!=1:fail(409,'Версия членства изменилась')
    else:c.execute('INSERT INTO membership_current7 VALUES(?,?,?,?,?,?,?)',(id,int(active),episode,version,effective,number,case_id))
    event(c,id,case_id,kind,episode,active,version,effective,number,registry or '',levels,u['login'],reason);access.audit(c,u,'membership_apply',case_id,'ok','Учебная реестровая операция');return id


def rep_event(c,id,version,action,u,reason):
    c.execute('INSERT INTO membership_rep_history7(rep_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(id,version,action,u['login'],u['role'],reason,access.now()))
def rep_org_read(c,u,id):
    if u['role'] in {'president','uit'}:return bool(current(c,id))
    if u['role']=='apu':return access.covers(c,u,1,entry_id=id)
    return member_can(c,u,id,'representatives')
def rep_can_request(c,u,id):return member_active(c,id) and (u['role']=='apu' and access.covers(c,u,1,entry_id=id) or member_can(c,u,id,'representatives',True))
def rep_view(c,u,r):
    out=dict(r);out['scopes']=json.loads(out['scopes']);out['can_submit']=bool(out['can_submit'])
    if out['state']=='applied':
        if not member_active(c,r['org_id']) or not c.execute('SELECT 1 FROM access_appointments WHERE id=? AND revoked_at IS NULL',(r['appointment_id'],)).fetchone():out['state']='revoked'
        elif r['end']<=access.now():out['state']='expired'
        elif r['start']>access.now():out['state']='future'
    if u['role']=='member':
        for k in ('requester','requester_role','reviewer','review_reason','applier','appointment_id','revoked_by','revoke_reason'):out.pop(k,None)
    if u['role']=='uit':
        for k in ('reason','review_reason','revoke_reason'):out.pop(k,None)
    out['capabilities']={'confirm':u['role']=='apu' and r['state']=='pending' and r['requester']!=u['login'] and access.can_approve(c,u,1,entry_id=r['org_id'],author=r['requester']),'apply':u['role']=='uit' and u['login'] not in {r['requester'],r['reviewer']} and r['state']=='confirmed' and member_active(c,r['org_id']),'revoke':u['role']=='apu' and r['state']=='applied' and access.can_approve(c,u,1,entry_id=r['org_id'])}
    return out

def rep_request(c,u,d):
    access.exact(d,{'org_id','login','scopes','start','end','reason','can_submit'});id=access.ident(d['org_id'])
    if not rep_org_read(c,u,id):fail(404,'Организация недоступна')
    if not rep_can_request(c,u,id):fail(403,'Подача заявки не разрешена')
    login=access.text(d['login'],'логин',48)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',login):raise ValueError('Логин')
    scopes=d['scopes'];submit=d['can_submit']
    if not isinstance(scopes,list) or not scopes or any(not isinstance(s,str) or s not in SCOPES for s in scopes) or len(scopes)!=len(set(scopes)) or type(submit)!=bool:raise ValueError('Область представителя')
    a=access.account(c,login);bound=c.execute('SELECT organization FROM member_accounts WHERE login=?',(login,)).fetchone()
    if a and (a['role']!='member' or not a['active'] or bound and bound['organization']!=id):fail(409,'Логин недоступен для представительства')
    if u['role']=='member' and login==u['login']:fail(403,'Нельзя самостоятельно расширять полномочия')
    start,end=_period(d['start'],d['end']);reason=access.text(d['reason'],'основание',2000);r=current(c,id)
    if c.execute("SELECT 1 FROM membership_representatives7 WHERE org_id=? AND login=? AND episode=? AND scopes=? AND start<? AND end>? AND state IN ('pending','confirmed','applied')",(id,login,r['episode'],access.j(sorted(scopes)),end,start)).fetchone():fail(409,'Назначение или заявка уже существует')
    rid=c.execute("INSERT INTO membership_representatives7(org_id,episode,login,scopes,can_submit,start,end,state,version,reason,requester,requester_role,created) VALUES(?,?,?,?,?,?,?,'pending',1,?,?,?,?)",(id,r['episode'],login,access.j(sorted(scopes)),int(submit),start,end,reason,u['login'],u['role'],access.now())).lastrowid
    rep_event(c,rid,1,'request',u,reason);return 201,rep_view(c,u,c.execute('SELECT * FROM membership_representatives7 WHERE id=?',(rid,)).fetchone())

def rep_action(c,u,id,d):
    access.exact(d,{'action','version','reason'})
    if u['role'] not in {'apu','uit'}:fail(403,'Рассмотрение представительства недоступно')
    r=c.execute('SELECT * FROM membership_representatives7 WHERE id=?',(id,)).fetchone()
    if not r or not rep_org_read(c,u,r['org_id']):fail(404,'Заявка недоступна')
    action=d['action'];v=access.ident(d['version']);reason=access.text(d['reason'],'основание',2000);org_id=r['org_id'];role=u['role'];login=u['login'];password=None
    if action not in {'confirm','return','reject','apply','revoke'}:raise ValueError('Действие')
    if action in {'confirm','return','reject','revoke'} and (role!='apu' or not access.can_approve(c,u,1,entry_id=org_id) or action!='revoke' and r['requester']==login):fail(403,'Необходим независимый сотрудник АПУ')
    if action=='apply' and (role!='uit' or login in {r['requester'],r['reviewer']}):fail(403,'Техническое оформление выполняет независимый сотрудник УИТ')
    if r['version']!=v:fail(409,'Версия заявки изменилась')
    stamp=access.now();fields={}
    if action in {'confirm','return','reject'}:
        if r['state']!='pending' or not member_active(c,org_id) or r['episode']!=current(c,org_id)['episode']:fail(409,'Заявка недоступна для рассмотрения')
        proposer={'login':r['requester'],'role':r['requester_role']}
        if not rep_can_request(c,proposer,org_id):fail(403,'Полномочия автора истекли')
        fields=dict(state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action],reviewer=login,review_reason=reason,reviewed_at=stamp)
    elif action=='apply':
        if r['state']!='confirmed' or not member_active(c,org_id) or r['episode']!=current(c,org_id)['episode'] or r['end']<=stamp:fail(409,'Нет действующего основания')
        if not access.can_approve(c,{'login':r['reviewer'],'role':'apu'},1,entry_id=org_id,author=r['requester']) or not rep_can_request(c,{'login':r['requester'],'role':r['requester_role']},org_id):fail(403,'Полномочия подтверждающих истекли')
        target=r['login'];a=access.account(c,target);bound=c.execute('SELECT organization FROM member_accounts WHERE login=?',(target,)).fetchone()
        if a and (a['role']!='member' or not a['active'] or bound and bound['organization']!=org_id):fail(409,'Логин недоступен для представительства')
        if not a:
            password=secrets.token_urlsafe(24);salt=secrets.token_hex(16);c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(target,'member',salt,portal.digest(password,salt)));c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(target,'Учебный представитель','Представитель члена'))
        c.execute('INSERT INTO member_accounts VALUES(?,?,?) ON CONFLICT(login) DO UPDATE SET can_submit=max(member_accounts.can_submit,excluded.can_submit)',(target,org_id,r['can_submit']))
        aid=access.insert_assignment(c,target,'member','organization',org_id,r['start'],r['end'],False,'Учебное представительство',login)
        fields=dict(state='applied',applier=login,applied_at=stamp,appointment_id=aid);access.revoke_sessions(target)
    else:
        if r['state']!='applied':fail(409,'Назначение уже не действует')
        fields=dict(state='revoked',revoked_by=login,revoked_at=stamp,revoke_reason=reason)
        # Distinct grant IDs; an equivalent grant may share exact appointment, so preserve it if still needed.
        if not c.execute("SELECT 1 FROM membership_representatives7 WHERE appointment_id=? AND id<>? AND state='applied' AND revoked_at IS NULL AND end>?",(r['appointment_id'],id,stamp)).fetchone():c.execute('UPDATE access_appointments SET revoked_at=?,revoked_by=? WHERE id=? AND revoked_at IS NULL',(stamp,login,r['appointment_id']))
        access.revoke_sessions(r['login'])
    if c.execute('UPDATE membership_representatives7 SET '+','.join(k+'=?' for k in fields)+',version=version+1 WHERE id=? AND version=?',(*fields.values(),id,v)).rowcount!=1:fail(409,'Версия заявки изменилась')
    rep_event(c,id,v+1,action,u,reason);access.audit(c,u,'membership_rep_'+action,id,'ok','Учебное представительство');out=rep_view(c,u,c.execute('SELECT * FROM membership_representatives7 WHERE id=?',(id,)).fetchone());return 200,out|({'password':password} if password else {})

def get(c,u,path,q):
    try:
        u=actor(c,u)
        if path!=BASE:fail(404,'Не найдено')
        val=q.get('org',q.get('org_id'))
        if isinstance(val,list):val=val[0] if len(val)==1 else None
        if val is None and u['role']=='member':
            ids=[id for id,(r,w) in permission_map(c,u['login']).items() if 'representatives' in r];val=str(ids[0]) if len(ids)==1 else None
        id=access.ident(int(val))
        if not rep_org_read(c,u,id):fail(404,'Организация недоступна')
        if u['role']=='member':
            epoch=current(c,id)['episode'];raws=c.execute('SELECT * FROM membership_representatives7 WHERE org_id=? AND episode=? ORDER BY id DESC',(id,epoch));rows=[]
            for r in raws:
                x=rep_view(c,u,r)
                if x['state'] in {'applied','future','pending','confirmed'} or x['state'] in {'returned','rejected'} and r['requester']==u['login']:rows.append(x)
        else:rows=[rep_view(c,u,r) for r in c.execute('SELECT * FROM membership_representatives7 WHERE org_id=? ORDER BY id DESC',(id,))]
        return 200,{'items':[r for r in rows if r['state'] in {'applied','future','expired','revoked'}],'requests':[r for r in rows if r['state'] not in {'applied','future','expired','revoked'}],'can_request':rep_can_request(c,u,id),'org_id':id}
    except (org.Reject,ValueError,TypeError,OverflowError) as e:return (e.status,{'error':e.message}) if isinstance(e,org.Reject) else (400,{'error':'Некорректные данные'})
def post(c,u,path,d):
    if not enabled():return 403,{'error':'Раздел недоступен в этом режиме'}
    c.execute('SAVEPOINT membership_rep_change')
    try:
        u=actor(c,u)
        if path==BASE:result=rep_request(c,u,d)
        else:
            m=re.fullmatch(BASE+r'/([1-9][0-9]{0,15})/action',path)
            if not m:fail(404,'Не найдено')
            result=rep_action(c,u,int(m[1]),d)
        c.execute('RELEASE membership_rep_change');return result
    except (org.Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError) as e:
        c.execute('ROLLBACK TO membership_rep_change');c.execute('RELEASE membership_rep_change');return (e.status,{'error':e.message}) if isinstance(e,org.Reject) else (400,{'error':'Некорректные данные'})
