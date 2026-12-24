"""Epic R: separately recorded synthetic procedural competence, not an ACL or signature.

The matrix is a versioned *training* policy, not validated staff appointments or
legal delegation. Technical ACL grants, profile labels, role changes and
substitution never create a competence. The actual operation must additionally
check target visibility, workflow and independent-person requirements.
"""
import os,sqlite3
import app,access

VERSION='R-2026-12-24'
# procedure: (roles, allowed scope kinds, appointing organ, position/function)
MATRIX={
 'authority_manage':({'president'},{'process'},'Учебный Совет','Регистрация утверждённых учебных назначений'),
 'tasks_issue':({'apu','kau','president','uit'},{'organization','contract','object','process'},'Учебное руководство','Выдача поручений в назначенной области'),
 'documents_approve':({'apu','kau'},{'organization','contract','object','process'},'Учебное руководство','Локальное согласование документа; не подпись'),
 'regulated_execute':({'apu','kau','president'},{'organization','contract','object','process'},'Учебное руководство','Проверка регламентируемого исполнения'),
 'registry_id_correct':({'apu'},{'organization'},'Учебное руководство','Сверка официальных реквизитов реестра'),
 'membership_expertise':({'cc'},{'case','organization','process'},'Учебный Совет','Экспертная проверка КК'),
 'membership_finance':({'accountant'},{'case','organization','process'},'Учебное руководство','Финансовая сверка и подтверждение учебного основания'),
 'membership_council':({'council'},{'case','organization','process'},'Учебный Совет','Фиксация коллегиального решения Совета'),
 'membership_council_secretary':({'council_secretary'},{'case','organization','process'},'Учебный Совет','Регистрация и проверка протокола'),
 'membership_deputy_review':({'deputy_council'},{'case','organization','process'},'Учебный Совет','Учебная сверка зампредседателя'),
 'membership_director':({'director'},{'case','organization','process'},'Учебный Совет','Учебная процедура генерального директора'),
 'membership_president':({'president'},{'case','organization','process'},'Учебный Совет','Учебная процедура председателя Совета'),
 'membership_registry_apply':({'uit'},{'case','organization','process'},'Учебное руководство','Техническая подготовка и применение согласованной записи'),
 'membership_register':({'apu'},{'case','organization','process'},'Учебное руководство','Регистрация заявления и уведомления'),

}
SERVICES={'apu','kau','uit','authority','membership'}
ENTRY_KIND=access.REG_TARGET

def enabled():
 return any(os.environ.get('GUILD_PART0'+str(n))=='1' for n in range(4,9))

def init():
 with app.connect() as c:
  c.executescript("""
  CREATE TABLE IF NOT EXISTS authority_appointments_r(
    id INTEGER PRIMARY KEY, login TEXT NOT NULL REFERENCES accounts(login),
    role TEXT NOT NULL, procedure TEXT NOT NULL, scope_kind TEXT NOT NULL,
    scope_id NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
    basis TEXT NOT NULL, issuer TEXT NOT NULL, position TEXT NOT NULL,
    matrix_version TEXT NOT NULL, recorder TEXT NOT NULL, created TEXT NOT NULL,
    revoked_at TEXT, revoked_by TEXT, revoke_reason TEXT);
  CREATE INDEX IF NOT EXISTS authority_active_r ON authority_appointments_r(login,role,procedure,start,end,revoked_at);
  CREATE TABLE IF NOT EXISTS authority_history_r(
    id INTEGER PRIMARY KEY, appointment_id INTEGER NOT NULL REFERENCES authority_appointments_r(id),
    action TEXT NOT NULL, actor TEXT NOT NULL, stamp TEXT NOT NULL, reason TEXT NOT NULL);
  CREATE INDEX IF NOT EXISTS authority_history_by_r ON authority_history_r(appointment_id,id);
  """)

def table_exists(c,name):
 return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())

def scope_valid(c,login,role,procedure,kind,id):
 spec=MATRIX.get(procedure)
 if not spec or role not in spec[0] or kind not in spec[1]:access.reject(403,'Компетенция не входит в учебную матрицу')
 a=access.active_account(c,login)
 if not a:access.reject(403,'Учётная запись недоступна')
 # Special membership roles may have a process assignment recorded before their
 # individual case appointment. allowed() always checks the live role as well.
 if not access.has_role(c,{'login':login,'role':role}) and a['role']!=role:access.reject(403,'Роль получателя недоступна')
 if kind=='process':
  if id not in SERVICES or procedure=='authority_manage' and id!='authority':access.reject(403,'Недопустимый процесс')
  if procedure.startswith('membership_') and id!='membership':access.reject(403,'Компетенция ограничена процессом членства')
  if role=='uit' and id!='uit' and procedure!='membership_registry_apply':access.reject(403,'УИТ доступен только технический процесс')
  if procedure in {'tasks_issue','documents_approve','regulated_execute'} and (id not in {'apu','kau','uit'} or role in {'apu','kau'} and id!=role):access.reject(403,'Компетенция ограничена собственным процессом')
 elif kind=='case':
  if type(id) is not int or not table_exists(c,'membership_cases7') or not c.execute('SELECT 1 FROM membership_cases7 WHERE id=?',(id,)).fetchone():access.reject(404,'Дело недоступно')
 elif not access.target_exists(c,kind,id):access.reject(404,'Область недоступна')
 if role=='uit' and procedure=='tasks_issue' and kind!='process':access.reject(403,'УИТ не выдаёт деловые поручения')
 return spec

def seed(c,login,role,procedure,scope_kind,scope_id,start=None,end=None,basis='Учебная матрица компетенций',issuer=None,recorder='seed'):
 """Trusted synthetic fixture or internally authorized record; never direct route."""
 spec=scope_valid(c,login,role,procedure,scope_kind,scope_id)
 basis=access.text(basis,'основание учебного назначения',2000)
 if issuer is not None and issuer!=spec[2]:access.reject(403,'Орган назначения не входит в учебную матрицу')
 start=access.stamp(start) if start else access.now();end=access.stamp(end) if end else access.future()
 if start>=end:raise ValueError('Некорректный период компетенции')
 old=c.execute('SELECT id FROM authority_appointments_r WHERE login=? AND role=? AND procedure=? AND scope_kind=? AND scope_id=? AND start=? AND end=? AND basis=? AND revoked_at IS NULL',(login,role,procedure,scope_kind,scope_id,start,end,basis)).fetchone()
 if old:return old['id']
 id=c.execute('INSERT INTO authority_appointments_r(login,role,procedure,scope_kind,scope_id,start,end,basis,issuer,position,matrix_version,recorder,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(login,role,procedure,scope_kind,scope_id,start,end,basis,spec[2],spec[3],VERSION,recorder,access.now())).lastrowid
 c.execute('INSERT INTO authority_history_r(appointment_id,action,actor,stamp,reason) VALUES(?,?,?,?,?)',(id,'recorded',recorder,access.now(),basis))
 return id

def allowed(c,u,procedure,*,reg=None,entry_id=None,org_id=None,service=None,case_id=None):
 """No inference from role, ACL approval, transfer or position text.

 Case procedure scope is explicit case, organization or membership process;
 caller MUST check case assignment. Linked business procedure requires exact
 registry/entry or its actual owning organization, never unlinked process.
 """
 if not u or procedure not in MATRIX or u.get('role') not in MATRIX[procedure][0] or not access.has_role(c,u):return False
 if not table_exists(c,'authority_appointments_r'):return False
 targets=set()
 if reg is not None:
  valid,owner=access.resolve_owner(c,reg,entry_id,org_id)
  if not valid or (entry_id is None and owner is None) or not access.covers(c,u,reg,entry_id,org_id):return False
  if entry_id is not None:targets.add((ENTRY_KIND[reg],entry_id))
  if owner is not None:targets.add(('organization',owner))
 elif case_id is not None:
  if type(case_id) is not int:return False
  if not table_exists(c,'membership_cases7'):return False
  row=c.execute('SELECT org_id FROM membership_cases7 WHERE id=?',(case_id,)).fetchone()
  if not row or org_id is not None and org_id!=row['org_id']:return False
  targets.add(('case',case_id))
  if row['org_id'] is not None:targets.add(('organization',row['org_id']))
  if service=='membership':targets.add(('process','membership'))
 elif org_id is not None:
  if not access.target_exists(c,'organization',org_id) or not access.covers(c,u,1,entry_id=org_id):return False
  targets.add(('organization',org_id))
 elif service is not None:targets.add(('process',service))
 if not targets:return False
 t=access.now();spec=MATRIX[procedure]
 return any((r['scope_kind'],r['scope_id']) in targets and r['scope_kind'] in spec[1] and r['matrix_version']==VERSION and r['issuer']==spec[2] and r['position']==spec[3]
  for r in c.execute('SELECT scope_kind,scope_id,matrix_version,issuer,position FROM authority_appointments_r WHERE login=? AND role=? AND procedure=? AND start<=? AND end>? AND revoked_at IS NULL',(u['login'],u['role'],procedure,t,t)))

def manager(c,u):
 return bool(u and u.get('role')=='president' and allowed(c,u,'authority_manage',service='authority'))

def record(c,u,d):
 if not manager(c,u):access.reject(403,'Нет отдельной компетенции регистрировать учебное назначение')
 access.exact(d,{'login','role','procedure','scope_kind','scope_id','start','end','basis'})
 if d['procedure']=='authority_manage' or d['login']==u['login']:access.reject(403,'Самоназначение и выдача управляющего мандата запрещены')
 if access.stamp(d['end'])<=access.now():raise ValueError('Срок назначения истёк')
 # Scoped technical permissions and case assignments are NOT created here.
 id=seed(c,**d,recorder=u['login'])
 access.audit(c,u,'competence_recorded',id,'ok','Регистрация учебного основания: '+d['basis'])
 return {'id':id,'state':'recorded'}

def revoke(c,u,d):
 if not manager(c,u):access.reject(403,'Нет отдельной компетенции отзывать учебное назначение')
 access.exact(d,{'id','reason'});id=access.ident(d['id']);reason=access.text(d['reason'],'основание отзыва',2000)
 r=c.execute('SELECT * FROM authority_appointments_r WHERE id=?',(id,)).fetchone()
 if not r:access.reject(404,'Компетенция недоступна')
 if r['login']==u['login'] or r['procedure']=='authority_manage':access.reject(403,'Управляющий мандат защищён')
 if r['revoked_at']:access.reject(409,'Компетенция уже отозвана')
 now=access.now()
 c.execute('UPDATE authority_appointments_r SET revoked_at=?,revoked_by=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL',(now,u['login'],reason,id))
 c.execute('INSERT INTO authority_history_r(appointment_id,action,actor,stamp,reason) VALUES(?,?,?,?,?)',(id,'revoked',u['login'],now,reason))
 access.audit(c,u,'competence_revoked',id,'ok',reason)
 return {'id':id,'state':'revoked'}

def projection(c,u,all_rows=False):
 """Own or oversight projection; UIT sees only technical IDs/status, not basis."""
 if not table_exists(c,'authority_appointments_r'):return {'items':[],'matrix':[],'can_record':False}
 role=u['role'];rows=c.execute('SELECT * FROM authority_appointments_r'+('' if all_rows and role in {'president','uit'} else ' WHERE login=?'),() if all_rows and role in {'president','uit'} else (u['login'],)).fetchall()
 t=access.now();can_record=manager(c,u);items=[]
 for r in rows:
  row=dict(r);row['state']='revoked' if r['revoked_at'] else 'expired' if r['end']<=t else 'future' if r['start']>t else 'active'
  row['can_revoke']=can_record and row['login']!=u['login'] and row['procedure']!='authority_manage' and not r['revoked_at']
  if role=='uit' and r['login']!=u['login']:
   for k in ('basis','revoke_reason','recorder','revoked_by'):row.pop(k,None)
  items.append(row)
 matrix=[{'procedure':p,'roles':sorted(s[0]),'scope_kinds':sorted(s[1]),'issuer':s[2],'position':s[3],'matrix_version':VERSION} for p,s in MATRIX.items()] if all_rows and role in {'president','uit'} else []
 case_options=[{'id':r['id']} for r in c.execute('SELECT id FROM membership_cases7 ORDER BY id')] if can_record and table_exists(c,'membership_cases7') else []
 return {'items':items,'matrix':matrix,'case_options':case_options,'can_record':can_record,'notice':'Учебная компетенция по зафиксированному основанию. Не юридическая подпись, не изменение ACL.'}
