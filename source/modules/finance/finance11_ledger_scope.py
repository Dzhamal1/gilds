"""Точные назначения финансовых ролей и проверка доступа к счетам.
 Доступ к фонду не даёт разрешения изменить денежный факт; полномочия
 на независимое утверждение проверяются отдельно. Функции seed_* —
 только доверенное создание учебной конфигурации, не HTTP-маршруты.
 """
import datetime as dt
from organization import fail,now
from finance11_ledger_values import ident,txt,period

FUNDS=('VV','ODO','OPERATING')

FINANCE={'finance_operator','finance_chief','finance_deputy'}

READ_ROLES=FINANCE|{'president','uit'}

def account(c,u):
    if not isinstance(u,dict) or u.get('role') not in READ_ROLES or not isinstance(u.get('login'),str):return None
    r=c.execute('SELECT login,role,active FROM accounts WHERE login=?',(u['login'],)).fetchone()
    if not r or not r['active'] or r['role']!=u['role']:return None
    # В составном стенде локальная финансовая роль не восстанавливает
    # отозванное глобальное назначение Президента или УИТ. Изолированные
    # модульные фикстуры без центральной таблицы проверяют свои полномочия.
    if u['role'] in {'president','uit'} and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='access_appointments'").fetchone():
        import access
        if not any(a['scope_kind']=='global' and a['scope_id'] is None for a in access.appointment_rows(c,u['login'],u['role'])):return None
    return r

def person(c,u):
    if not account(c,u):fail(403,'Учётная запись недоступна')
    r=c.execute('SELECT person_key FROM f11_people WHERE login=?',(u['login'],)).fetchone()
    if not r:fail(403,'Нет подтверждённого учебного назначения личности')
    return r['person_key']

def seed_account(c,fund,alias,currency='RUB',basis='Учебный счёт; не банковские реквизиты'):
    """Trusted fixture/provisioning only, not a public route."""
    if fund not in FUNDS or currency!='RUB':raise ValueError('Фонд или валюта')
    alias=txt(alias,'учебный псевдоним',100);basis=txt(basis,'основание',1000)
    return c.execute('INSERT INTO f11_accounts(fund,alias,currency,created_at,basis) VALUES(?,?,?,?,?)',(fund,alias,currency,now(),basis)).lastrowid

def seed_scope(c,login,role,scope_kind,scope_id,start=None,end=None,person_key=None,reason='Учебное назначение',issuer='fixture'):
    """Trusted, explicit competence provisioning; no permission inferred from viewing."""
    if role not in FINANCE|{'president'} or not account(c,{'login':login,'role':role}):fail(403,'Недопустимое назначение')
    if scope_kind=='fund':
        if scope_id not in FUNDS:raise ValueError('Фонд')
        fund=scope_id
    elif scope_kind=='account':
        r=c.execute('SELECT fund FROM f11_accounts WHERE id=?',(ident(scope_id),)).fetchone()
        if not r:fail(404,'Счёт недоступен')
        fund=r['fund']
    else:raise ValueError('Тип области')
    if role=='finance_deputy' and fund!='OPERATING':fail(403,'Взносы не дают доступа к КФ')
    pk=txt(person_key,'идентификатор учебной личности',100);r=c.execute('SELECT person_key FROM f11_people WHERE login=?',(login,)).fetchone()
    if r and r['person_key']!=pk:fail(409,'Личность уже зафиксирована')
    start=period(start or now());end=period(end or (dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=365)).isoformat())
    if end<=start:raise ValueError('Период назначения')
    c.execute('INSERT OR IGNORE INTO f11_people VALUES(?,?)',(login,pk))
    return c.execute('INSERT INTO f11_scopes(login,role,scope_kind,scope_id,start,end,reason,issuer) VALUES(?,?,?,?,?,?,?,?)',(login,role,scope_kind,str(scope_id),start,end,txt(reason,'основание'),txt(issuer,'назначающий'))).lastrowid

def scope_accounts(c,u,operation='read'):
    if not account(c,u):return []
    role=u['role']
    if role in {'president','uit'}:
        if operation=='read' or operation=='business' and role=='president':
            return [r[0] for r in c.execute('SELECT id FROM f11_accounts ORDER BY id')]
        if role!='president' or operation!='approve_act':return []
    # The chair competency is explicitly assigned, not implied by President's view.
    valid={'read','business'}
    if role=='president':valid|={'approve_act'}
    if role=='finance_operator':valid|={'propose','evidence','reconcile','allocate','obligations'}
    if role=='finance_chief':valid|={'review','evidence','review_reconciliation','review_allocation','review_obligations'}
    if role=='finance_deputy':valid|={'evidence','obligations','allocate'}
    if operation not in valid:return []
    t=now()
    return [r[0] for r in c.execute("""SELECT a.id FROM f11_accounts a WHERE EXISTS(
      SELECT 1 FROM f11_scopes s WHERE s.login=? AND s.role=? AND s.start<=? AND s.end>?
      AND s.revoked_at IS NULL AND (s.scope_kind='account' AND s.scope_id=CAST(a.id AS TEXT)
      OR s.scope_kind='fund' AND s.scope_id=a.fund)) AND (?<>'finance_deputy' OR a.fund='OPERATING') ORDER BY a.id""",(u['login'],role,t,t,role))]

def authorize(c,u,account_id,operation='read'):
    return type(account_id) is int and account_id in scope_accounts(c,u,operation)

def require_account(c,u,account_id,operation='read'):
    ident(account_id)
    if not authorize(c,u,account_id,'read'):fail(404,'Счёт недоступен')
    if operation!='read' and not authorize(c,u,account_id,operation):fail(403,'Действие недоступно в назначенной роли')
    return dict(c.execute('SELECT * FROM f11_accounts WHERE id=?',(account_id,)).fetchone())
