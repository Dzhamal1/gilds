"""Проверка полномочий юристов и точных мандатов на конкретное действие.

Роль сама по себе не даёт прав: проверяются активный аккаунт, назначение,
организация/дело, учебная личность и доказательство конкретного полномочия.
"""
import access
from legal10_common import ACTION_KINDS, AUTHORIZERS, LEGAL, cents, enabled, ident, table, txt
from legal10_evidence import verify_file
from organization import Reject, fail, now

def live(c,u):
 if not isinstance(u,dict) or not isinstance(u.get('login'),str):return False
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(u['login'],)).fetchone()
 return bool(a and a['active'] and a['role']==u.get('role'))
def org_exists(c,id):
 return bool(type(id) is int and c.execute('SELECT 1 FROM entries WHERE id=? AND registry=1',(id,)).fetchone())
def seed_scope(c,login,role,scope_kind,scope_id,start=None,end=None,basis='Учебная компетенция',issuer='Учебное назначение',person_key=None):
 if role not in LEGAL or not live(c,{'login':login,'role':role}):fail(403,'Недопустимая учётная роль')
 if scope_kind=='organization':valid=org_exists(c,scope_id)
 elif scope_kind=='case':valid=type(scope_id) is int and bool(c.execute('SELECT 1 FROM legal10_cases WHERE id=?',(scope_id,)).fetchone())
 else:valid=False
 if not valid:fail(404,'Область назначения недоступна')
 p=txt(person_key if person_key is not None else login,'учебная личность',100)
 old=c.execute('SELECT DISTINCT person_key FROM legal10_scopes WHERE login=?',(login,)).fetchall()
 if any(r['person_key']!=p for r in old):fail(409,'Личность уже зафиксирована')
 st=access.stamp(start) if start else access.now();en=access.stamp(end) if end else access.future(365)
 if st>=en:raise ValueError('Срок назначения')
 return c.execute('INSERT INTO legal10_scopes(login,role,scope_kind,scope_id,start,end,basis,issuer,person_key,created) VALUES(?,?,?,?,?,?,?,?,?,?)',(login,role,scope_kind,scope_id,st,en,txt(basis),txt(issuer),p,now())).lastrowid
def revoke_scope(c,id,reason):
 if not c.execute('UPDATE legal10_scopes SET revoked_at=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now(),txt(reason),ident(id))).rowcount:fail(409,'Назначение недоступно/отозвано')
def scopes(c,u):
 if not live(c,u) or u['role'] not in LEGAL or not table(c,'legal10_scopes'):return []
 t=access.now();return [dict(x) for x in c.execute('SELECT * FROM legal10_scopes WHERE login=? AND role=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],u['role'],t,t))]
def extra_roles(c,login):
 if not enabled() or not table(c,'legal10_scopes'):return set()
 a=c.execute('SELECT role,active FROM accounts WHERE login=?',(login,)).fetchone()
 return {a['role']} if a and a['active'] and a['role'] in LEGAL and scopes(c,{'login':login,'role':a['role']}) else set()
def person(c,u):
 xs=scopes(c,u);keys={x['person_key'] for x in xs}
 if len(keys)!=1:fail(403,'Нет действующего назначения учебной личности')
 return next(iter(keys))
def root_live(c,u):
 return bool(live(c,u) and u['role'] in {'president','uit'} and table(c,'access_appointments') and access.has_role(c,u))
def covers(c,u,org,id=None,roles=None):
 if not live(c,u):return False
 if roles is None and root_live(c,u):return True
 if roles is not None and u['role'] not in roles:return False
 return any(x['scope_kind']=='organization' and x['scope_id']==org or id is not None and x['scope_kind']=='case' and x['scope_id']==id for x in scopes(c,u))
def require_case(c,u,id,roles=None):
 q=c.execute('SELECT org_id FROM legal10_cases WHERE id=?',(ident(id),)).fetchone()
 if not q or not covers(c,u,q['org_id'],id):fail(404,'Дело недоступно')
 if roles is not None and not covers(c,u,q['org_id'],id,roles):fail(403,'Нет процессуальной компетенции')
 return dict(c.execute('SELECT * FROM legal10_cases WHERE id=?',(id,)).fetchone())
def distinct(c,u,*pairs):
 p=person(c,u)
 if any(a==u['login'] or b==p for a,b in pairs if a or b):fail(403,'Требуются независимые личности')
def role_still_live(c,r,login,role,pk):
 who={'login':login,'role':role}
 return bool(covers(c,who,r['org_id'],r['id'],{role}) and person(c,who)==pk)
def seed_mandate(c,login,role,case_id,action_kind,evidence_id,start=None,end=None,basis='Учебное полномочие',issuer='Учебный документ',max_amount=None,fund=None,action_id=None):
 if role not in AUTHORIZERS or action_kind not in ACTION_KINDS-{'cf_payout'}:fail(403,'Недопустимая функция представительства')
 u={'login':login,'role':role};require_case(c,u,case_id,AUTHORIZERS)
 e=verify_file(c,case_id,evidence_id,{'director_authority'} if role=='director' else {'power_of_attorney'})
 if action_id is not None:
  a=c.execute('SELECT kind FROM legal10_actions WHERE id=? AND case_id=?',(ident(action_id),case_id)).fetchone()
  if not a or a['kind']!=action_kind:fail(404,'Проект недоступен')
 if fund not in {None,'VV','ODO'}:raise ValueError('Область фонда')
 st=access.stamp(start) if start else access.now();en=access.stamp(end) if end else access.future(365)
 if st>=en:raise ValueError('Период полномочия')
 return c.execute('INSERT INTO legal10_mandates(login,role,case_id,action_kind,action_id,evidence_id,evidence_sha256,start,end,basis,issuer,max_amount_cents,fund,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(login,role,case_id,action_kind,action_id,evidence_id,e['sha256'],st,en,txt(basis),txt(issuer),cents(max_amount),fund,now())).lastrowid
def revoke_mandate(c,id,reason):
 if not c.execute('UPDATE legal10_mandates SET revoked_at=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now(),txt(reason),ident(id))).rowcount:fail(409,'Полномочие недоступно или отозвано')
def matching_mandates(c,u,a):
 if not live(c,u) or u['role'] not in AUTHORIZERS:return []
 r=require_case(c,u,a['case_id'],AUTHORIZERS);t=access.now()
 items=[]
 for m in c.execute("""SELECT * FROM legal10_mandates WHERE login=? AND role=? AND case_id=? AND action_kind=? AND (action_id IS NULL OR action_id=?) AND start<=? AND end>? AND revoked_at IS NULL""",(u['login'],u['role'],a['case_id'],a['kind'],a['id'],t,t)):
  if a['amount_cents'] is not None and (m['max_amount_cents'] is None or a['amount_cents']>m['max_amount_cents']):continue
  if m['fund']!=a['fund']:continue
  try:e=verify_file(c,r['id'],m['evidence_id'],{'director_authority'} if u['role']=='director' else {'power_of_attorney'})
  except Reject:continue
  if e['sha256']==m['evidence_sha256']:items.append(dict(m))
 return items

def narrow(c,login):
 return bool(table(c,'legal10_narrow_accounts') and c.execute('SELECT 1 FROM legal10_narrow_accounts WHERE login=?',(login,)).fetchone())
