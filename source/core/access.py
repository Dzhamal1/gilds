"""Центральная политика доступа: назначения, компетенции и журнал решений."""
import datetime,json,re,secrets,time,sqlite3,os
import app,portal
import core_db, core_access_state,read_context

BASE='/api/access/'
STAFF={'apu','kau'}; ORDINARY=STAFF|{'member'}; ROOT={'president','uit'}; ROLES=ORDINARY|ROOT
TARGET_REG={'organization':1,'contract':4,'object':5}
REG_TARGET={v:k for k,v in TARGET_REG.items()}
READ={r:{1,4,5} for r in ROLES}
WRITE={'apu':{1},'kau':{4,5},'member':{4,5},'president':set(),'uit':set()}
APPROVE={'apu':{1},'kau':{4,5}}
REG_NAMES={1:'Организации',4:'Договоры',5:'Объекты'}
FIELD_RULES={'apu':['профиль организации','НРС','учебные документы своей области','минимальные реквизиты договоров и объектов'],'kau':['договоры','объекты','связи','разрешённые реквизиты организации'],'member':['своя организация','свои договоры','разрешённые сведения и документы объектов'],'president':['все содержательные поля, файлы и деловая история'],'uit':['технические идентификаторы','назначения','технический журнал']}
OPS={'apu':['read','edit_organization','create_organization','request','approve_if_granted'],'kau':['read','create_contract_object','edit_contract_object','link','request','approve_if_granted'],'member':['read_own','draft','submit','request'],'president':['read_all_business','review_access_requests','review_handover'],'uit':['read_technical','manage_accounts','manage_scoped_appointments','apply_approved_registry','handover_request']}

def part7():return os.environ.get('GUILD_PART07')=='1'
def membership_policy():
    import membership7_access
    return membership7_access

def reject(status,msg):
    from organization import Reject
    raise Reject(status,msg)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds')
def stamp(v):
    if not isinstance(v,str):raise ValueError('Укажите дату')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):v+='T00:00:00+00:00'
    t=datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.tzinfo is None:raise ValueError('Укажите часовой пояс')
    return t.astimezone(datetime.timezone.utc).isoformat(timespec='microseconds')
def future(days=30):return (datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=days)).isoformat(timespec='microseconds')
def text(v,field='значение',maxlen=500):
    if not isinstance(v,str) or not v.strip() or len(v.strip())>maxlen or any(ord(a)<32 and a not in '\n\t' for a in v):raise ValueError('Укажите '+field)
    return v.strip()
def ident(v):
    if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Недопустимый ID')
    return v
def exact(d,fields):
    if not isinstance(d,dict) or set(d)!=set(fields):raise ValueError('Некорректные поля запроса')
def j(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,allow_nan=False)

def init():
    # The previously implemented tables must exist; imports are lazy to avoid policy cycles.
    import contracts
    contracts.init()
    with app.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS access_people(login TEXT PRIMARY KEY REFERENCES accounts(login),name TEXT NOT NULL,department TEXT NOT NULL,position TEXT NOT NULL DEFAULT 'Не указана');
        CREATE TABLE IF NOT EXISTS access_appointments(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id INTEGER,start TEXT NOT NULL,end TEXT NOT NULL,approve INTEGER NOT NULL CHECK(approve IN (0,1)),reason TEXT NOT NULL,issuer TEXT NOT NULL,created TEXT NOT NULL,revoked_at TEXT,revoked_by TEXT,parent_id INTEGER REFERENCES access_appointments(id));
        CREATE INDEX IF NOT EXISTS access_appointment_lookup ON access_appointments(login,role,start,end,revoked_at);
        CREATE TABLE IF NOT EXISTS access_registry_requests(id INTEGER PRIMARY KEY,login TEXT NOT NULL REFERENCES accounts(login),role TEXT NOT NULL,scope_kind TEXT NOT NULL,scope_id INTEGER NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,approve INTEGER NOT NULL CHECK(approve IN (0,1)),reason TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,review_stamp TEXT,apply_actor TEXT,apply_reason TEXT,apply_stamp TEXT,appointment_id INTEGER REFERENCES access_appointments(id));
        CREATE TABLE IF NOT EXISTS access_tasks(id INTEGER PRIMARY KEY,reg INTEGER NOT NULL,entry_id INTEGER NOT NULL REFERENCES entries(id),owner TEXT NOT NULL REFERENCES accounts(login),title TEXT NOT NULL,due TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'open',created TEXT NOT NULL,reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS access_transfers(id INTEGER PRIMARY KEY,old_owner TEXT NOT NULL REFERENCES accounts(login),new_owner TEXT NOT NULL REFERENCES accounts(login),task_ids TEXT NOT NULL,reason TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',reviewer TEXT,review_reason TEXT,review_stamp TEXT,accepted_at TEXT,accept_reason TEXT);
        CREATE TABLE IF NOT EXISTS access_task_history(id INTEGER PRIMARY KEY,task_id INTEGER NOT NULL REFERENCES access_tasks(id),transfer_id INTEGER NOT NULL REFERENCES access_transfers(id),old_owner TEXT NOT NULL,new_owner TEXT NOT NULL,due TEXT NOT NULL,stamp TEXT NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS access_audit(id INTEGER PRIMARY KEY,actor TEXT NOT NULL,role TEXT NOT NULL,action TEXT NOT NULL,target TEXT NOT NULL,result TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS access_expiry_logged(appointment_id INTEGER PRIMARY KEY REFERENCES access_appointments(id));
        ''')
        if 'position' not in {r['name'] for r in c.execute('PRAGMA table_info(access_people)')}:
            c.execute("ALTER TABLE access_people ADD COLUMN position TEXT NOT NULL DEFAULT 'Не указана'")
        core_db.protect_append_only(c,'access_audit','access_task_history')
        seed_from_legacy(c)
    import authority_r
    authority_r.init()

def audit(c,u,action,target,result='ok',reason=''):
    if u is None:return
    c.execute('INSERT INTO access_audit(actor,role,action,target,result,reason,stamp) VALUES(?,?,?,?,?,?,?)',(str(u['login']),str(u['role']),action,str(target or ''),str(result),reason,now()))
def account(c,login):return read_context.memo(c,('account',login),lambda:c.execute('SELECT login,role,active FROM accounts WHERE login=?',(login,)).fetchone())
def active_account(c,login):
    a=account(c,login);return a if a and a['active'] else None
def target_exists(c,kind,id):return bool(type(id)==int and kind in TARGET_REG and read_context.memo(c,('target',kind,id),lambda:c.execute('SELECT 1 FROM entries WHERE id=? AND registry=?',(id,TARGET_REG[kind])).fetchone() is not None))
def member_org(c,login,id):
    if part7():return membership_policy().member_org(c,login,id)
    return bool(target_exists(c,'organization',id) and c.execute('SELECT 1 FROM member_accounts WHERE login=? AND organization=?',(login,id)).fetchone() and not c.execute("SELECT 1 FROM entries WHERE registry=3 AND json_extract(data,'$.organization')=?",(id,)).fetchone())
def scope_valid(c,a,role,kind,id,approve,allow_root=False):
    if not a or not a['active']:reject(403,'Учётная запись недоступна')
    if role not in ROLES or type(approve) is not bool:reject(403,'Роль или разрешение недопустимы')
    if a['role'] in ROOT or role in ROOT:
        if not allow_root or a['role']!=role or kind!='global' or id is not None or approve:reject(403,'Административные полномочия не выдаются этим маршрутом')
        return
    if a['role']=='member' or role=='member':
        if a['role']!=role or kind!='organization' or approve or not member_org(c,a['login'],id):reject(403,'Члену доступна только собственная организация')
        return
    if role not in STAFF or a['role'] not in STAFF:reject(403,'Роль не входит в допустимую матрицу')
    if kind=='registry':
        if type(id) is not int or id not in READ[role]:reject(403,'Недопустимый реестр')
        reg=id
    elif kind in TARGET_REG:
        if not target_exists(c,kind,id):reject(404,'Назначаемая карточка недоступна')
        reg=TARGET_REG[kind]
    else:reject(403,'Недопустимая область назначения')
    if approve and reg not in APPROVE[role] and kind!='organization':reject(403,'Утверждение не входит в компетенцию роли')
    # Organization assignment covers its registry 1 and own 4/5 where role allows.

def state(c,r,t=None,seen=None):
    return core_access_state.evaluate(c, [r], t or now(), seen or ())[r['id']]

def appointment_states(c,rows,t=None):
    """Состояния вычисляются на одну дату; данные не кэшируются между запросами."""
    return core_access_state.evaluate(c, rows, t or now())

def appointment_rows(c,login,role=None,active=True):
    return list(read_context.memo(c,('appointments',login,role,active),lambda:tuple(_appointment_rows(c,login,role,active))))
def _appointment_rows(c,login,role=None,active=True):
    sql='SELECT * FROM access_appointments WHERE login=?';params=[login]
    if role is not None:sql+=' AND role=?';params.append(role)
    rows=c.execute(sql+' ORDER BY id',params).fetchall()
    if active:
        states=appointment_states(c,rows);members={}
        allowed=[]
        for r in rows:
            if states[r['id']]!='active':continue
            if r['role']=='member':
                id=r['scope_id']
                if id not in members:members[id]=member_org(c,login,id)
                if not members[id]:continue
            allowed.append(r)
        return allowed
    return rows

def insert_assignment(c,login,role,scope_kind,scope_id,start,end,approve,reason,issuer,parent_id=None):
    old=c.execute('SELECT id FROM access_appointments WHERE login=? AND role=? AND scope_kind=? AND scope_id IS ? AND start=? AND end=? AND approve=? AND revoked_at IS NULL AND parent_id IS ?',(login,role,scope_kind,scope_id,start,end,int(approve),parent_id)).fetchone()
    if old:return old['id']
    return c.execute('INSERT INTO access_appointments(login,role,scope_kind,scope_id,start,end,approve,reason,issuer,created,parent_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(login,role,scope_kind,scope_id,start,end,int(approve),reason,issuer,now(),parent_id)).lastrowid

def seed_assignment(c,login,role,scope_kind,scope_id,start=None,end=None,approve=False,reason='Учебное назначение'):
    """Trusted fixture only: never exposed as a network route."""
    scope_valid(c,active_account(c,login),role,scope_kind,scope_id,approve,allow_root=True)
    start=stamp(start) if start else now();end=stamp(end) if end else future()
    if start>=end:raise ValueError('Недопустимый срок')
    return insert_assignment(c,login,role,scope_kind,scope_id,start,end,approve,text(reason,'основание',2000),'seed')

def seed_from_legacy(c):
    # Never infer grants from the permissive legacy portal.scope or role code alone.
    if c.execute('SELECT 1 FROM access_appointments LIMIT 1').fetchone():return False
    rows=c.execute('SELECT login,role,active FROM accounts').fetchall()
    for a in rows:
        c.execute('INSERT OR IGNORE INTO access_people(login,name,department) VALUES(?,?,?)',(a['login'],a['login'],portal.ROLES.get(a['role'],{}).get('name','Учебное подразделение')))
        if not a['active']:continue
        role=a['role'];login=a['login']
        if role in ROOT:
            seed_assignment(c,login,role,'global',None,end=future(3650),reason='Начальная учебная конфигурация')
        elif role in ORDINARY:
            for s in c.execute('SELECT * FROM org_scope WHERE login=? AND revoked_at IS NULL',(login,)).fetchall():
                if target_exists(c,'organization',s['entry_id']) and (role!='member' or member_org(c,login,s['entry_id'])):
                    seed_assignment(c,login,role,'organization',s['entry_id'],s['starts_at'],s['expires_at'],approve=role=='kau',reason='Миграция действовавшего назначения')
            if role=='kau':
                for s in c.execute('SELECT * FROM co_object_scope WHERE login=? AND revoked_at IS NULL',(login,)).fetchall():
                    if target_exists(c,'object',s['entry_id']):seed_assignment(c,login,role,'object',s['entry_id'],s['starts_at'],s['expires_at'],approve=False,reason='Миграция объектного назначения')
    return True

def roles_for(c,login):
    return list(read_context.memo(c,('roles',login),lambda:tuple(_roles_for(c,login))))
def _roles_for(c,login):
    if not active_account(c,login):return []
    result={r['role'] for r in appointment_rows(c,login) if r['role'] in ROLES}
    base_roots=result&ROOT
    if part7():result.update(membership_policy().extra_roles(c,login))
    if os.environ.get('GUILD_PART09')=='1':
        import control9_schedule
        result.update(control9_schedule.extra_roles(c,login))
    if os.environ.get('GUILD_PART11')=='1':
        import finance11_ledger as ledger
        a=active_account(c,login)
        if a['role'] in ledger.FINANCE and ledger.scope_accounts(c,{'login':login,'role':a['role']}):result.add(a['role'])

    if os.environ.get("GUILD_PART10")=="1" or os.environ.get("GUILD_PART12")=="1":
        import next12_integration as newer
        result.update(newer.extra_roles(c,login))
    return sorted((result-ROOT)|base_roots)
def has_role(c,u):
    if not u:return False
    return u['role'] in roles_for(c,u['login'])
def expiry_log(c,login):
    # Даже INSERT OR IGNORE открывает write-транзакцию. Сначала выбираем
    # только ещё не зарегистрированные истечения; обычные GET не пишут в БД.
    rows=c.execute("""SELECT a.id,a.role FROM access_appointments a
        WHERE a.login=? AND a.end<=? AND a.revoked_at IS NULL
        AND NOT EXISTS (SELECT 1 FROM access_expiry_logged e WHERE e.appointment_id=a.id)
        ORDER BY a.id""",(login,now())).fetchall()
    for r in rows:
        if c.execute('INSERT OR IGNORE INTO access_expiry_logged VALUES(?)',(r['id'],)).rowcount:
            audit(c,{'login':login,'role':r['role']},'appointment_expired',r['id'],'expired','Окончание срока')

def actor(c,u):
    if u is None:reject(401,'Войдите в систему')
    if not has_role(c,u):reject(403,'Роль неактивна или назначение истекло')
    return {'login':u['login'],'role':u['role']}
def resolve_owner(c,reg,entry_id,org_id):
    return read_context.memo(c,('owner',reg,entry_id,org_id),lambda:_resolve_owner(c,reg,entry_id,org_id))
def _resolve_owner(c,reg,entry_id,org_id):
    if reg not in REG_TARGET:return False,None
    if entry_id is None:
        if org_id is None:return True,None
        return target_exists(c,'organization',org_id),org_id
    if not target_exists(c,REG_TARGET[reg],entry_id):return False,None
    if reg==1:owner=entry_id
    else:
        r=c.execute('SELECT organization FROM co_meta WHERE entry_id=?',(entry_id,)).fetchone();owner=r['organization'] if r else None
    if org_id is not None and owner!=org_id:return False,None
    return True,owner

def covers(c,u,reg,entry_id=None,org_id=None,approve=False):
    if not u or u['role'] not in READ or reg not in READ[u['role']] or type(approve) is not bool:return False
    role=u['role'];valid,owner=resolve_owner(c,reg,entry_id,org_id)
    if not valid or approve and reg not in APPROVE.get(role,set()):return False
    if not active_account(c,u['login']):return False
    if part7() and role=='member' and not membership_policy().member_can(c,u,owner,'profile' if reg==1 else 'contracts'):return False
    for a in appointment_rows(c,u['login'],role):
        if approve and not a['approve']:continue
        kind=a['scope_kind'];sid=a['scope_id']
        if role=='member' and (kind!='organization' or owner is None or not member_org(c,u['login'],owner)):continue
        if kind=='global' and role in ROOT:return True
        if kind=='registry' and sid==reg and role in STAFF:return True
        if kind=='organization' and owner is not None and sid==owner:return True
        if kind==REG_TARGET[reg] and entry_id is not None and sid==entry_id:return True
    return False

class ReadScope:
    """One read operation's policy inputs; never reused across requests or writes.

    Callers must supply IDs and owners taken from actual registry rows in the
    same SQLite transaction, not untrusted request fields. This avoids repeating
    record/appointment/account queries for every record in a list.
    """
    def __init__(self,c,u):
        self.role=u['role'];appointments=appointment_rows(c,u['login'],self.role)
        self.grants={(r['scope_kind'],r['scope_id']) for r in appointments}
        self.approvals={(r['scope_kind'],r['scope_id']) for r in appointments if r['approve']}
        self.organizations={id for kind,id in self.grants if kind=='organization'}
        self._connection=c;self._org_ids=None
        self.member_submit=self.role=='member' and bool(c.execute('SELECT 1 FROM member_accounts WHERE login=? AND can_submit=1',(u['login'],)).fetchone())
        self.member_permissions=membership_policy().permission_map(c,u['login']) if part7() and self.role=='member' else None
    @property
    def org_ids(self):
        # Для просмотра собственных поручений хватает назначений и owner ID;
        # список всех организаций нужен только отдельным проекциям/кандидатам.
        if self._org_ids is None:
            self._org_ids={r['id'] for r in self._connection.execute('SELECT id FROM entries WHERE registry=1')}
        return self._org_ids
    def covers_key(self,reg,id,owner,approve=False):
        role=self.role
        if reg not in READ.get(role,set()) or approve and reg not in APPROVE.get(role,set()):return False
        grants=self.approvals if approve else self.grants
        if role=='member':return owner is not None and ('organization',owner) in grants and (self.member_permissions is None or ('profile' if reg==1 else 'contracts') in self.member_permissions.get(owner,(set(),set()))[0])
        return (role in ROOT and any(k=='global' for k,_ in grants) or
                role in STAFF and ('registry',reg) in grants or
                owner is not None and ('organization',owner) in grants or
                id is not None and (REG_TARGET[reg],id) in grants)
    def covers_organization(self,id):
        return id in self.org_ids and self.covers_key(1,id,id)
    def can_create(self,reg,org_id=None):
        role=self.role
        if reg not in WRITE.get(role,set()) or role=='member' and not self.member_submit:return False
        if role=='member' and self.member_permissions is not None:return any('contracts' in v[1] and id in self.organizations and (org_id is None or id==org_id) for id,v in self.member_permissions.items())
        return bool(self.organizations if org_id is None else org_id in self.organizations) or reg==1 and role=='apu' and org_id is None and ('registry',1) in self.grants

def can_approve(c,u,reg,entry_id=None,org_id=None,author=None):
    return bool(u and (author is None or u['login']!=author) and covers(c,u,reg,entry_id,org_id,approve=True))
def can_create(c,u,reg,org_id=None):
    if not u or reg not in WRITE.get(u['role'],set()) or not has_role(c,u):return False
    if u['role']=='member' and part7():return membership_policy().member_any(c,u,'contracts',True) if org_id is None else membership_policy().member_can(c,u,org_id,'contracts',True)
    if u['role']=='member' and not c.execute('SELECT 1 FROM member_accounts WHERE login=? AND can_submit=1',(u['login'],)).fetchone():return False
    for a in appointment_rows(c,u['login'],u['role']):
        if a['scope_kind']=='organization' and (org_id is None or a['scope_id']==org_id):return True
        if reg==1 and u['role']=='apu' and org_id is None and a['scope_kind']=='registry' and a['scope_id']==1:return True
    return False

def grant_created(c,u,id):
    if not target_exists(c,'organization',id) or u['role']!='apu' or not can_create(c,u,1):reject(403,'Нет полномочий создания')
    parents=[a for a in appointment_rows(c,u['login'],'apu') if a['scope_kind']=='organization' or a['scope_kind']=='registry' and a['scope_id']==1]
    p=min(parents,key=lambda a:a['end']);rid=insert_assignment(c,u['login'],'apu','organization',id,now(),p['end'],False,'Первоначальное назначение при создании своей карточки','system',p['id']);audit(c,u,'grant_created',rid,'ok','Первоначальное назначение');return rid


def identity(c,token):
    if not isinstance(token,str) or not token:return None
    s=portal.live_session(token)
    if not s:return None
    a=active_account(c,s[0])
    if not a:return None
    expiry_log(c,a['login']);available=roles_for(c,a['login'])
    role=s[2] if len(s)>2 else (a['role'] if a['role'] in available else available[0] if available else a['role'])
    # Pin initial role once; do not silently select another after expiry/revoke.
    with portal.LOCK:
        current=portal.SESSIONS.get(token)
        pinned=(s[0],s[1],role)
        # Два первых чтения могут одновременно закрепить одну и ту же роль.
        # Совпадающее закрепление допустимо, отзыв или смена токена — нет.
        if current!=s and not (len(s)==2 and current==pinned):return None
        if current==s and len(s)==2:portal.SESSIONS[token]=pinned
    return {'login':a['login'],'role':role,'roles':available,'active_role':role in available}
def resolve(c,token):
    info=identity(c,token)
    return {'login':info['login'],'role':info['role']} if info and info['active_role'] else None
def switch(c,token,role,*,commit=False):
    """Смена роли; HTTP-граница фиксирует журнал до выдачи нового сеанса."""
    info=identity(c,token)
    if not info:reject(401,'Сеанс завершён')
    if not isinstance(role,str) or role not in info['roles']:reject(403,'Роль недоступна')
    new=secrets.token_urlsafe(32)
    with portal.LOCK:
        old=portal.SESSIONS.get(token)
        if not old or old[0]!=info['login'] or old[1]<=time.monotonic():reject(401,'Сеанс завершён')
        audit(c,{'login':info['login'],'role':info['role']},'switch_role',role,'ok','Смена рабочей роли')
        # HTTP уже держит транзакцию записи. Если commit не удался, старый
        # token остаётся действующим, а журнал откатывает владелец транзакции.
        # Внутренние вызовы по умолчанию сохраняют прежний внешний transaction.
        if commit:c.commit()
        portal.SESSIONS.pop(token,None);portal.SESSIONS[new]=(old[0],old[1],role)
    return {'token':new,'role':role}
def revoke_sessions(login):
    with portal.LOCK:
        for token,s in list(portal.SESSIONS.items()):
            if s[0]==login:portal.SESSIONS.pop(token,None)


def require(u,role):
    if u['role']!=role:reject(403,'Нет полномочий')
def safe_assignment(c,r,computed_state=None):
    out={k:r[k] for k in ('id','login','role','scope_kind','scope_id','start','end','reason','issuer','parent_id','revoked_at')};out['approve']=bool(r['approve']);out['state']=computed_state if computed_state is not None else state(c,r);return out
def registry_view(r):
    out=dict(r);out['approve']=bool(out['approve']);return out
def transfer_view(r):
    out=dict(r);out['from']=out.pop('old_owner');out['to']=out.pop('new_owner');out['task_ids']=json.loads(out['task_ids']);return out
def notices(c,login=None):
    t=now();limit=future(3);rows=c.execute('SELECT * FROM access_appointments WHERE revoked_at IS NULL AND end>? AND end<=?'+(' AND login=?' if login else ''),(t,limit,login) if login else (t,limit)).fetchall()
    states=appointment_states(c,rows,t)
    return [{'id':r['id'],'login':r['login'],'role':r['role'],'end':r['end'],'message':'Срок назначения истекает в течение трёх дней'} for r in rows if states[r['id']]=='active']
def assigned_tasks(c,login,role):
    """Учитываем текущую роль и фактического владельца карточки одним чтением."""
    registries={'apu':(1,), 'kau':(4,5)}.get(role)
    if registries is None:return []
    scope=ReadScope(c,{'login':login,'role':role})
    markers=','.join('?' for _ in registries)
    rows=c.execute(f"""SELECT t.*,CASE WHEN t.reg=1 THEN e.id ELSE m.organization END AS scope_owner
        FROM access_tasks t JOIN entries e ON e.id=t.entry_id AND e.registry=t.reg
        LEFT JOIN co_meta m ON m.entry_id=e.id
        WHERE t.owner=? AND t.reg IN ({markers}) ORDER BY t.id""",(login,*registries))
    result=[]
    for row in rows:
        if scope.covers_key(row['reg'],row['entry_id'],row['scope_owner']):
            item=dict(row);item.pop('scope_owner');result.append(item)
    return result

def projection(c,login,role,admin=False):
    all_rows=admin and role in ROOT
    assignments=c.execute('SELECT * FROM access_appointments'+('' if all_rows else ' WHERE login=?')+' ORDER BY id',( ) if all_rows else (login,)).fetchall()
    if all_rows:
        accounts=[dict(x) for x in c.execute('SELECT a.login,a.role,a.active,COALESCE(p.name,a.login) name,COALESCE(p.department,\'Учебное подразделение\') department,COALESCE(p.position,\'Не указана\') position FROM accounts a LEFT JOIN access_people p ON p.login=a.login ORDER BY a.login')]
        import authority_r
        protected=set()
        if authority_r.enabled() and authority_r.table_exists(c,'authority_appointments_r'):
            protected={r[0] for r in c.execute('SELECT DISTINCT login FROM authority_appointments_r WHERE revoked_at IS NULL AND end>?',(now(),))}
        if os.environ.get('GUILD_PART09')=='1':
            if authority_r.table_exists(c,'control9_mandates'):protected.update(r[0] for r in c.execute('SELECT DISTINCT login FROM control9_mandates WHERE revoked_at IS NULL AND end>?',(now(),)))
            if authority_r.table_exists(c,'control9_narrow_accounts'):protected.update(r[0] for r in c.execute('SELECT login FROM control9_narrow_accounts'))
        if os.environ.get('GUILD_PART10')=='1' or os.environ.get('GUILD_PART12')=='1':
            import next12_integration as newer
            protected.update(newer.protected_logins(c))
        if os.environ.get('GUILD_PART13')=='1':
            import next13_integration
            protected.update(next13_integration.protected_logins(c))
        for account_row in accounts:
            account_row['credential_protected']=account_row['role'] not in ORDINARY or part7() and account_row['role']=='member' or account_row['login'] in protected
        scope_options=[{'kind':REG_TARGET[x['registry']],'id':x['id'],'label':REG_NAMES[x['registry']]+' №'+str(x['id'])} for x in c.execute('SELECT id,registry FROM entries WHERE registry IN (1,4,5) ORDER BY registry,id')]
        scope_options += [{'kind':'registry','id':reg,'label':label+' (весь реестр)'} for reg,label in REG_NAMES.items()]
        requests=[registry_view(r) for r in c.execute('SELECT * FROM access_registry_requests ORDER BY id')]
        tasks=[dict(r) if role=='president' else {k:r[k] for k in ('id','reg','entry_id','owner','due','state')}|{'title':f'Поручение №{r["id"]}'} for r in c.execute('SELECT * FROM access_tasks ORDER BY id')]
        transfers=[transfer_view(r) for r in c.execute('SELECT * FROM access_transfers ORDER BY id')]
        audit_rows=[dict(r) for r in c.execute('SELECT * FROM access_audit ORDER BY id DESC LIMIT 1000')]
        if role=='uit':
            for row in audit_rows:
                if row['action'] in {'competence_recorded','competence_revoked'}:row['reason']='Технический факт изменения; основание доступно уполномоченному лицу'
    else:
        accounts=[];scope_options=[]
        requests=[registry_view(r) for r in c.execute('SELECT * FROM access_registry_requests WHERE login=? ORDER BY id',(login,))]
        tasks=assigned_tasks(c,login,role)
        transfers=[transfer_view(r) for r in c.execute('SELECT * FROM access_transfers WHERE old_owner=? OR new_owner=? ORDER BY id',(login,login))]
        audit_rows=[]
    # Registry or handover reviewers receive independent decision controls only; no business content in this module.
    assignment_states=appointment_states(c,assignments)
    if part7():
        live=membership_policy().active_appointment_ids(c)
        for a in assignments:
            if a['role']=='member' and assignment_states[a['id']]=='active' and a['id'] not in live:assignment_states[a['id']]='revoked'
    result={'login':login,'role':role,'roles':roles_for(c,login),'accounts':accounts,'matrix':[{'role':r,'operations':OPS[r],'fields':FIELD_RULES[r],'registries':sorted(READ[r])} for r in (['apu','kau','member','president','uit'] if all_rows else [role] if role in ROLES else [])],'assignments':[safe_assignment(c,r,assignment_states[r['id']]) for r in assignments], 'scope_options':scope_options,'requests':requests,'notices':notices(c,None if all_rows else login),'tasks':tasks,'transfers':transfers,'audit':audit_rows,'capabilities':{'manage':all_rows and role=='uit','review':all_rows and role=='president','accept':role in STAFF and has_role(c,{'login':login,'role':role})}}
    import authority_r
    if authority_r.enabled():result['competencies']=authority_r.projection(c,{'login':login,'role':role},all_rows)
    return result
def my_view(c,login,role):return projection(c,login,role,False)


def grant_payload(c,u,d,allow_past=False):
    exact(d,{'login','role','scope_kind','scope_id','start','end','approve','reason'});login=text(d['login'],'логин',48)
    if login==u['login']:reject(403,'Нельзя выдавать себе назначение')
    role=d['role'];kind=d['scope_kind'];sid=d['scope_id'];approve=d['approve'];a=active_account(c,login)
    if part7() and role=='member':reject(403,'Представительство оформляется отдельной заявкой')
    scope_valid(c,a,role,kind,sid,approve)
    start=stamp(d['start']);end=stamp(d['end'])
    if start>=end or end<=now() and not allow_past:raise ValueError('Некорректный период назначения')
    return {'login':login,'role':role,'scope_kind':kind,'scope_id':sid,'start':start,'end':end,'approve':approve,'reason':text(d['reason'],'основание',2000)}
def preview_fields(role,reg,kind):
    import organization,contracts
    if reg==1:
        return organization.FIELDS if role=='apu' else organization.KAU_FIELDS if role=='kau' else organization.MEMBER_FIELDS
    if role=='apu':return contracts.APU_FIELDS[reg]
    if reg==5 and role=='kau' and kind!='organization':return contracts.OBJECT_COMMON
    return contracts.FIELDS[reg]-({'responsible'} if role=='member' else set())

def preview(c,u,p):
    # IDs only: no titles, records, search over business content, or mutations.
    role=p['role'];kind=p['scope_kind'];sid=p['scope_id'];matches=[]
    if kind=='registry':matches=[{'reg':sid,'kind':REG_TARGET[sid],'id':r['id']} for r in c.execute('SELECT id FROM entries WHERE registry=? ORDER BY id',(sid,))]
    elif kind=='organization':
        matches=[{'reg':1,'kind':'organization','id':sid}]
        matches += [{'reg':r['registry'],'kind':REG_TARGET[r['registry']],'id':r['id']} for r in c.execute('SELECT e.id,e.registry FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE m.organization=? AND e.registry IN (4,5) ORDER BY e.id',(sid,))]
        known={x['id'] for x in matches}
        for r in c.execute("SELECT DISTINCT l.object_id id FROM co_links l JOIN co_meta cm ON cm.entry_id=l.contract_id JOIN co_meta om ON om.entry_id=l.object_id WHERE cm.organization=? AND cm.workflow='confirmed' AND om.workflow='confirmed' AND l.confirmed=1 AND l.ended IS NULL",(sid,)):
            if r['id'] not in known:matches.append({'reg':5,'kind':'object','id':r['id']});known.add(r['id'])
    else:matches=[{'reg':TARGET_REG[kind],'kind':kind,'id':sid}]
    overlaps=[r['id'] for r in appointment_rows(c,p['login'],role,False) if not r['revoked_at'] and r['end']>p['start'] and r['start']<p['end'] and (r['scope_kind']==kind and r['scope_id']==sid or r['scope_kind']=='registry')]
    operations=['read'];reg=TARGET_REG.get(kind,sid)
    if role in STAFF and (kind=='organization' or reg in WRITE[role]):operations+=['edit_permitted','request']
    if kind=='organization' and role in ORDINARY:operations+=['create_permitted']
    if p['approve']:operations+=['approve_if_distinct_actor']
    return {'valid':True,'requires_approval':kind=='registry','role':role,'scope':{'kind':kind,'id':sid},'operations':operations,'fields':sorted(set().union(*(preview_fields(role,x,kind) for x in ([1,4,5] if kind=='organization' else [reg])))),'details':['Пересечения: '+(', '.join(map(str,overlaps)) if overlaps else 'нет')],'overlapping_appointment_ids':overlaps,'expiry':p['end'],'technical_matches':matches}
def grant(c,u,p):
    if p['scope_kind']=='registry':
        if c.execute("SELECT 1 FROM access_registry_requests WHERE login=? AND role=? AND scope_id=? AND start=? AND end=? AND approve=? AND state IN ('pending','confirmed')",(p['login'],p['role'],p['scope_id'],p['start'],p['end'],int(p['approve']))).fetchone():reject(409,'Запрос уже зарегистрирован')
        rid=c.execute('INSERT INTO access_registry_requests(login,role,scope_kind,scope_id,start,end,approve,reason,actor,stamp) VALUES(?,?,?,?,?,?,?,?,?,?)',(p['login'],p['role'],p['scope_kind'],p['scope_id'],p['start'],p['end'],int(p['approve']),p['reason'],u['login'],now())).lastrowid
        audit(c,u,'registry_request',rid,'pending',p['reason']);return {'id':rid,'state':'pending'}
    rid=insert_assignment(c,**p,issuer=u['login']);r=c.execute('SELECT * FROM access_appointments WHERE id=?',(rid,)).fetchone();audit(c,u,'grant',rid,'ok',p['reason']);return {'id':rid,'state':state(c,r)}
def registry_review(c,u,d):
    require(u,'president');exact(d,{'id','action','reason'});id=ident(d['id']);reason=text(d['reason'],'основание',2000);r=c.execute('SELECT * FROM access_registry_requests WHERE id=?',(id,)).fetchone()
    if not r:reject(404,'Запрос не найден')
    if r['actor']==u['login'] or r['login']==u['login']:reject(403,'Самоподтверждение запрещено')
    if r['state']!='pending' or r['end']<=now():reject(409,'Запрос устарел или уже рассмотрен')
    scope_valid(c,active_account(c,r['login']),r['role'],r['scope_kind'],r['scope_id'],bool(r['approve']))
    if d['action'] not in {'confirm','return','reject'}:raise ValueError('Недопустимое решение')
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[d['action']]
    c.execute('UPDATE access_registry_requests SET state=?,reviewer=?,review_reason=?,review_stamp=? WHERE id=?',(state,u['login'],reason,now(),id));audit(c,u,'registry_review',id,state,reason);return {'id':id,'state':state}
def registry_apply(c,u,d):
    require(u,'uit');exact(d,{'id','reason'});id=ident(d['id']);reason=text(d['reason'],'основание',2000);r=c.execute('SELECT * FROM access_registry_requests WHERE id=?',(id,)).fetchone()
    if not r:reject(404,'Запрос не найден')
    if r['state']!='confirmed' or r['end']<=now():reject(409,'Нет актуального подтверждения')
    reviewer=active_account(c,r['reviewer'])
    if not reviewer or r['reviewer']==u['login'] or not has_role(c,{'login':r['reviewer'],'role':'president'}) or r['login']==u['login']:reject(403,'Независимое подтверждение недействительно')
    scope_valid(c,active_account(c,r['login']),r['role'],r['scope_kind'],r['scope_id'],bool(r['approve']))
    aid=insert_assignment(c,r['login'],r['role'],r['scope_kind'],r['scope_id'],r['start'],r['end'],bool(r['approve']),r['reason'],u['login']);c.execute('UPDATE access_registry_requests SET state=\'applied\',apply_actor=?,apply_reason=?,apply_stamp=?,appointment_id=? WHERE id=?',(u['login'],reason,now(),aid,id));audit(c,u,'registry_apply',id,'applied',reason);return {'id':id,'state':'applied','appointment_id':aid}
def account_create(c,u,d):
    require(u,'uit')
    if not isinstance(d,dict) or set(d)-{'login','name','department','position','role','organization','reason'} or not {'login','name','department','role','reason'}<=set(d):raise ValueError('Поля аккаунта')
    login=text(d['login'],'логин',48);role=d['role'];reason=text(d['reason'],'основание',2000)
    if not re.fullmatch('[A-Za-z0-9_-]{1,48}',login):raise ValueError('Логин: латиница, цифры и дефис')
    if role not in ORDINARY or login==u['login']:reject(403,'Административная роль недопустима')
    if part7() and role=='member':reject(403,'Учётная запись представителя оформляется отдельной заявкой')
    if account(c,login):reject(409,'Логин уже существует')
    name=text(d['name'],'ФИО',200);dep=text(d['department'],'подразделение',200);pos=text(d.get('position') or 'Не указана','должность',200)
    if role=='member' and not target_exists(c,'organization',d.get('organization')):reject(404,'Организация недоступна')
    if role!='member' and d.get('organization') is not None:raise ValueError('Назначение сотрудника оформляется отдельно')
    password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
    c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)));c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?)',(login,name,dep,pos))
    if role=='member':
        id=d['organization'];c.execute('INSERT INTO member_accounts VALUES(?,?,1)',(login,id));scope_valid(c,active_account(c,login),role,'organization',id,False);aid=insert_assignment(c,login,role,'organization',id,now(),future(),False,reason,u['login']);audit(c,u,'member_assignment',aid,'ok',reason)
    audit(c,u,'account_create',login,'ok',reason);return {'login':login,'role':role,'password':password}
def account_profile(c,u,d):
    require(u,'uit');exact(d,{'login','name','department','position','reason'});login=text(d['login'],'логин',48);reason=text(d['reason'],'основание',2000);a=account(c,login)
    if not a:reject(404,'Учётная запись не найдена')
    if login==u['login'] or a['role'] in ROOT:reject(403,'Изменение своего или административного профиля запрещено')
    name=text(d['name'],'ФИО',200);dep=text(d['department'],'подразделение',200);pos=text(d['position'],'должность',200)
    c.execute('INSERT INTO access_people(login,name,department,position) VALUES(?,?,?,?) ON CONFLICT(login) DO UPDATE SET name=excluded.name,department=excluded.department,position=excluded.position',(login,name,dep,pos))
    audit(c,u,'account_profile',login,'ok',reason);return {'login':login,'name':name,'department':dep,'position':pos,'role':a['role']}
def credential_protected(c,a):
    # A technical administrator must not acquire the password of an actor
    # who has a current or future procedural mandate, or of a narrowly
    # scoped candidate/official/member representative. Recovery is an
    # independent local-training-master workflow, not a UИT API operation.
    if a['role'] not in ORDINARY or part7() and a['role']=='member':return True
    import authority_r
    if os.environ.get('GUILD_PART09')=='1':
        if authority_r.table_exists(c,'control9_narrow_accounts') and c.execute('SELECT 1 FROM control9_narrow_accounts WHERE login=?',(a['login'],)).fetchone():return True
        if authority_r.table_exists(c,'control9_mandates') and c.execute('SELECT 1 FROM control9_mandates WHERE login=? AND revoked_at IS NULL AND end>? LIMIT 1',(a['login'],now())).fetchone():return True
    if os.environ.get('GUILD_PART10')=='1' or os.environ.get('GUILD_PART12')=='1':
        import next12_integration as newer
        if a['login'] in newer.protected_logins(c):return True
    if os.environ.get('GUILD_PART13')=='1':
        import next13_integration
        if a['login'] in next13_integration.protected_logins(c):return True
    if not authority_r.enabled() or not authority_r.table_exists(c,'authority_appointments_r'):return False
    return bool(c.execute('SELECT 1 FROM authority_appointments_r WHERE login=? AND revoked_at IS NULL AND end>? LIMIT 1',(a['login'],now())).fetchone())
def account_action(c,u,d):
    require(u,'uit');exact(d,{'login','action','reason'});login=text(d['login'],'логин',48);reason=text(d['reason'],'основание',2000);a=account(c,login)
    if not a:reject(404,'Учётная запись не найдена')
    if login==u['login'] or credential_protected(c,a):reject(403,'Учётная запись защищена: требуется отдельное восстановление у учебного мастера')
    action=d['action'];out={'login':login,'action':action}
    if action=='reset':
        password=secrets.token_urlsafe(24);salt=secrets.token_hex(16);c.execute('UPDATE accounts SET salt=?,hash=? WHERE login=?',(salt,portal.digest(password,salt),login));out['password']=password
    elif action in {'disable','enable'}:c.execute('UPDATE accounts SET active=? WHERE login=?',(int(action=='enable'),login))
    else:raise ValueError('Недопустимое действие')
    revoke_sessions(login);audit(c,u,'account_'+action,login,'ok',reason);return out
def revoke(c,u,d):
    require(u,'uit');exact(d,{'id','reason'});id=ident(d['id']);reason=text(d['reason'],'основание',2000);r=c.execute('SELECT * FROM access_appointments WHERE id=?',(id,)).fetchone()
    if not r:reject(404,'Назначение не найдено')
    if part7() and r['role']=='member':reject(403,'Отзыв представительства оформляется отдельно')
    if r['login']==u['login'] or r['role'] in ROOT:reject(403,'Административное назначение защищено')
    if r['revoked_at']:reject(409,'Назначение уже отозвано')
    c.execute('UPDATE access_appointments SET revoked_at=?,revoked_by=? WHERE id=?',(now(),u['login'],id));audit(c,u,'revoke',id,'revoked',reason);return {'id':id,'state':'revoked'}
def substitute(c,u,d):
    require(u,'uit');exact(d,{'id','login','start','end','reason'});id=ident(d['id']);login=text(d['login'],'логин',48);reason=text(d['reason'],'основание',2000);r=c.execute('SELECT * FROM access_appointments WHERE id=?',(id,)).fetchone()
    if not r:reject(404,'Назначение не найдено')
    if state(c,r)!='active' or r['role'] not in STAFF or login in {r['login'],u['login']}:reject(403,'Замещение недопустимо')
    if r['scope_kind']=='registry':reject(403,'Для другого сотрудника нужен отдельный запрос доступа ко всему реестру')
    scope_valid(c,active_account(c,login),r['role'],r['scope_kind'],r['scope_id'],bool(r['approve']))
    start=stamp(d['start']);end=stamp(d['end'])
    if start>=end or start<r['start'] or end>r['end'] or end<=now():raise ValueError('Срок замещения вне исходного назначения')
    aid=insert_assignment(c,login,r['role'],r['scope_kind'],r['scope_id'],start,end,bool(r['approve']),reason,u['login'],id);audit(c,u,'substitute',aid,'ok',reason);return {'id':aid,'state':state(c,c.execute('SELECT * FROM access_appointments WHERE id=?',(aid,)).fetchone())}


def task_scope(c,login,reg,id,role=None):
    role_needed='apu' if reg==1 else 'kau' if reg in {4,5} else None
    return bool(role_needed and (role is None or role==role_needed) and covers(c,{'login':login,'role':role_needed},reg,entry_id=id))
def seed_task(c,reg,entry_id,owner,title,due,reason='Учебное поручение'):
    if not task_scope(c,owner,reg,entry_id):reject(403,'Ответственный не имеет необходимого назначения')
    title=text(title,'название задачи',500);due=datetime.date.fromisoformat(due).isoformat();reason=text(reason,'основание',2000)
    return c.execute('INSERT INTO access_tasks(reg,entry_id,owner,title,due,created,reason) VALUES(?,?,?,?,?,?,?)',(reg,entry_id,owner,title,due,now(),reason)).lastrowid
def task_create(c,u,d):
    require(u,'uit');exact(d,{'reg','entry_id','owner','title','due','reason'});id=seed_task(c,ident(d['reg']),ident(d['entry_id']),d['owner'],d['title'],d['due'],d['reason']);audit(c,u,'task_create',id,'ok',d['reason']);return {'id':id,'state':'open'}
def transfer_tasks(c,ids,old,new,role=None):
    if not active_account(c,new):reject(403,'Получатель недоступен')
    result=[]
    for id in ids:
        r=c.execute('SELECT * FROM access_tasks WHERE id=?',(id,)).fetchone()
        if not r:reject(404,'Поручение недоступно')
        if r['owner']!=old or r['state']!='open':reject(409,'Поручение закрыто или ответственный изменился')
        if not task_scope(c,new,r['reg'],r['entry_id'],role):reject(403,'У получателя нет необходимого назначения')
        result.append(r)
    if len({'apu' if task['reg']==1 else 'kau' for task in result})>1:raise ValueError('Разделите передачу по ролям АПУ и КАУ')
    return result

def transfers(c,u,d):
    require(u,'uit');exact(d,{'from','to','task_ids','reason'});old=text(d['from'],'прежний ответственный',48);new=text(d['to'],'новый ответственный',48);reason=text(d['reason'],'основание',2000);ids=d['task_ids']
    if old==new or new==u['login'] or not isinstance(ids,list) or not 1<=len(ids)<=100:raise ValueError('Выберите другого ответственного и поручения')
    ids=sorted(ident(x) for x in ids)
    if len(ids)!=len(set(ids)):raise ValueError('Дублирующиеся поручения')
    transfer_tasks(c,ids,old,new)
    if c.execute("SELECT 1 FROM access_transfers WHERE old_owner=? AND new_owner=? AND task_ids=? AND state IN ('pending','confirmed')",(old,new,j(ids))).fetchone():reject(409,'Передача уже зарегистрирована')
    id=c.execute('INSERT INTO access_transfers(old_owner,new_owner,task_ids,reason,actor,stamp) VALUES(?,?,?,?,?,?)',(old,new,j(ids),reason,u['login'],now())).lastrowid;audit(c,u,'transfer_request',id,'pending',reason);return {'id':id,'state':'pending'}
def transfer_row(c,id):
    r=c.execute('SELECT * FROM access_transfers WHERE id=?',(id,)).fetchone()
    if not r:reject(404,'Передача не найдена')
    return r
def transfer_review(c,u,d):
    require(u,'president');exact(d,{'id','action','reason'});id=ident(d['id']);reason=text(d['reason'],'основание',2000);r=transfer_row(c,id)
    if u['login'] in {r['actor'],r['old_owner'],r['new_owner']}:reject(403,'Самоподтверждение запрещено')
    if r['state']!='pending':reject(409,'Передача уже рассмотрена')
    action=d['action']
    if action not in {'confirm','return','reject'}:raise ValueError('Недопустимое решение')
    if action=='confirm':transfer_tasks(c,json.loads(r['task_ids']),r['old_owner'],r['new_owner'])
    result={'confirm':'confirmed','return':'returned','reject':'rejected'}[action];c.execute('UPDATE access_transfers SET state=?,reviewer=?,review_reason=?,review_stamp=? WHERE id=?',(result,u['login'],reason,now(),id));audit(c,u,'transfer_review',id,result,reason);return {'id':id,'state':result}
def transfer_accept(c,u,d):
    exact(d,{'id','reason'});id=ident(d['id']);reason=text(d['reason'],'основание',2000);r=transfer_row(c,id)
    if u['login']!=r['new_owner']:reject(403,'Принять может только получатель')
    if r['state']!='confirmed':reject(409,'Нет актуального решения')
    if not has_role(c,{'login':r['reviewer'],'role':'president'}):reject(403,'Подтверждение недействительно')
    tasks=transfer_tasks(c,json.loads(r['task_ids']),r['old_owner'],r['new_owner'],u['role']);t=now()
    for task in tasks:
        if c.execute("UPDATE access_tasks SET owner=? WHERE id=? AND owner=? AND state='open'",(u['login'],task['id'],r['old_owner'])).rowcount!=1:reject(409,'Поручение изменилось')
        c.execute('INSERT INTO access_task_history(task_id,transfer_id,old_owner,new_owner,due,stamp,actor,reason) VALUES(?,?,?,?,?,?,?,?)',(task['id'],id,r['old_owner'],u['login'],task['due'],t,u['login'],reason))
    c.execute("UPDATE access_transfers SET state='accepted',accepted_at=?,accept_reason=? WHERE id=?",(t,reason,id));audit(c,u,'transfer_accept',id,'accepted',reason);return {'id':id,'state':'accepted'}


def get(c,u,path,query):
    if not path.startswith(BASE):return None
    if path!=BASE+'overview':return None
    from organization import Reject
    try:u=actor(c,u);return 200,projection(c,u['login'],u['role'],True)
    except Reject as e:return e.status,{'error':e.message}
def post(c,u,path,d):
    if not path.startswith(BASE):return None
    route=path[len(BASE):]
    handlers={'accounts':account_create,'accounts/action':account_action,'accounts/profile':account_profile,'registry/review':registry_review,'registry/apply':registry_apply,'revoke':revoke,'substitute':substitute,'tasks':task_create,'transfers':transfers,'transfers/review':transfer_review,'transfers/accept':transfer_accept}
    import authority_r
    if authority_r.enabled():handlers.update({'competencies/record':authority_r.record,'competencies/revoke':authority_r.revoke})
    if route not in handlers and route not in {'preview','grant'}:return None
    from organization import Reject
    c.execute('SAVEPOINT access_change')
    try:
        u=actor(c,u)
        if route in {'preview','grant'}:
            require(u,'uit');p=grant_payload(c,u,d);out=preview(c,u,p) if route=='preview' else grant(c,u,p)
        else:out=handlers[route](c,u,d)
        c.execute('RELEASE access_change');return (201 if route in {'accounts','tasks'} else 200),out
    except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError) as e:
        c.execute('ROLLBACK TO access_change');c.execute('RELEASE access_change');status=e.status if isinstance(e,Reject) else 400
        if route!='preview':audit(c,u,route,'',str(status),'Операция отклонена')
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректный запрос'}
