"""Composition of isolated specialist modules; role names never grant competence."""
import os
ROLE10={'dk':'Дисциплинарная комиссия','dk_participant':'Участник дисциплинарного дела','legal_counsel':'Юрист','legal_lead':'Руководитель юридической работы','legal_representative':'Уполномоченный представитель'}
ROLE12={'assembly_secretary':'Секретарь общего собрания','assembly_commission':'Комиссия общего собрания','aho_worker':'Сотрудник АХО','aho_supervisor':'Руководитель АХО','guild_agent':'Агент Гильдии','agent_supervisor':'Руководитель агентов','committee_expert':'Эксперт комитета','committee_chair':'Председатель комитета'}
def p10():return os.environ.get('GUILD_PART10')=='1'
def p12():return os.environ.get('GUILD_PART12')=='1'
def modules10():
 import discipline10,legal10
 return discipline10,legal10
def modules12():
 import governance12_core,governance12_record,governance12_execution,governance12_services
 return governance12_core,governance12_record,governance12_execution,governance12_services
def extra_roles(c,login):
 roles=set()
 if p10():
  for module in modules10():roles.update(module.extra_roles(c,login))
 if p12():
  core,_,execution,services=modules12()
  roles.update(core.extra_roles(c,login));roles.update(services.extra_roles(c,login));roles.update(execution.extra_roles(c,login))
 return roles
def narrow(c,u):
 if p10() and u['role'] in ROLE10 or p12() and u['role'] in ROLE12:return True
 if p10() and c.execute("SELECT 1 FROM sqlite_master WHERE name='legal10_narrow_accounts' AND type='table'").fetchone() and c.execute('SELECT 1 FROM legal10_narrow_accounts WHERE login=?',(u['login'],)).fetchone():return True
 if p12():
  import governance12_services
  if governance12_services.narrow(c,u) or u['role'] in {'first_deputy','exec_secretary'}:return True
 return False
def configure_roles():
 """Восстанавливает справочник ролей в памяти, не изменяя БД."""
 import portal
 for k,n in (ROLE10|ROLE12).items():
  if k=='dk':continue # existing role is preserved for historical mode
  if k in ROLE10 and p10() or k in ROLE12 and p12():
   portal.ROLES[k]={'id':k,'name':n,'read':[],'write':[],'restricted':True}
  else:portal.ROLES.pop(k,None)
def initialize():
 configure_roles()
 if p10():
  for module in modules10():module.init()
 if p12():
  for module in modules12():module.init()
  init_profile_applications()
def route(path):
 if p10() and path.startswith('/api/discipline10/'):return modules10()[0]
 if p10() and path.startswith('/api/legal10/'):return modules10()[1]
 if p12() and path.startswith('/api/governance12/'):
  core,record,execution,services=modules12()
  key=path.split('/')[3]
  if key=='services':return services
  if key in {'execution','reports','task-drafts','gd'}:return execution
  if key in {'records','decisions','sources'}:return record
  if key in {'meetings','calendar','agendas','mandates','organs'}:return core
 return None
def append(c,u,out):
 # All sections are both scoped and valid in the current mode.
 def regs(module,path,sections,query=None,allow_empty=False):
  try:r=module.get(c,u,path,{'limit':['1']} if query is None else query)
  except (PermissionError,ValueError):return
  except Exception as e:
   from organization import Reject
   if isinstance(e,Reject):return
   raise
  if not r or r[0]!=200:return
  data=r[1]
  if not allow_empty and isinstance(data,dict) and not (data.get('total') or data.get('can_create')):return
  for section,title in sections:
   out['registries'].append({'section':section,'title':title,'count':data.get('total') if isinstance(data,dict) else None})
 if p10():
  out['part10']=True
  dk,legal=modules10()
  regs(dk,'/api/discipline10/cases',[('discipline10-cases','Дисциплинарные дела')],allow_empty=u['role']=='president' or bool(dk.mandates(c,u)))
  regs(legal,'/api/legal10/cases',[('legal10-cases','Юридические дела'),('legal10-actions','Юридические действия')],allow_empty=u['role'] in {'president','legal_counsel','legal_lead','legal_representative'})
  regs(legal,'/api/legal10/finance-packets',[('legal10-finance-packets','Пакеты финансовых оснований')],allow_empty=u['role'] in {'finance_chief','legal_counsel','legal_lead','president'})
 if p12():
  out['part12']=True
  core,record,execution,services=modules12()
  grants=any(core.can(c,u,g['organ'],'read',g['scope_id']) for g in c.execute('SELECT DISTINCT organ,scope_id FROM g12_grants WHERE login=? AND role=?',(u['login'],u['role'])))
  orders=any(execution.officer_read(c,u,o) for o in ('president','director'))
  if grants:
   regs(core,'/api/governance12/meetings',[('governance12-calendar','Календарь'),('governance12-agendas','Повестки'),('governance12-meetings','Заседания и протоколы')],allow_empty=True)
   regs(record,'/api/governance12/records',[('governance12-records','Регистрация протоколов')],allow_empty=True)
  if grants or orders:regs(record,'/api/governance12/decisions',[('governance12-decisions','Реестр решений')],allow_empty=True)
  if orders:regs(execution,'/api/governance12/execution/orders',[('governance12-orders','Распоряжения Президента и ГД')],allow_empty=True)
  regs(execution,'/api/governance12/execution',[('governance12-execution','Исполнение решений'),('governance12-reports','Сводный отчёт')],allow_empty=grants or orders)
  if u['role']=='director' and services.narrow(c,u):regs(services,'/api/governance12/services/mandates',[('governance12-mandates','Назначения агентов')],{},allow_empty=True)
  elif u['role'] in services.ROLE_LABELS or u['role']=='president':regs(services,'/api/governance12/services/overview',[('governance12-services-overview','Нагрузка АХО и агентов'),('governance12-services','АХО, агенты и комитеты')],{},allow_empty=True)

def init_profile_applications():
 import app
 with app.connect() as c:c.execute("""CREATE TABLE IF NOT EXISTS g12_profile_applications(
 decision_id INTEGER PRIMARY KEY, module TEXT NOT NULL, source_id INTEGER NOT NULL,
 source_version INTEGER NOT NULL,source_sha256 TEXT NOT NULL,result_version INTEGER NOT NULL,
 result_sha256 TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL)""")

def profile_application(c,decision_id):
 r=c.execute('SELECT * FROM g12_profile_applications WHERE decision_id=?',(decision_id,)).fetchone()
 return dict(r) if r else None

def verified_profile(c,u,decision_id,kind,module,id,version):
 """One already-recorded external decision, for one exact source snapshot."""
 import documents6 as doc
 from organization import fail
 from governance12_execution import profile_source
 from governance12_record import verified_source
 decision_id=doc.ident(decision_id)
 src=profile_source(c,{'module':module,'id':id})
 if src['version']!=version:fail(409,'Версия источника изменилась')
 if profile_application(c,decision_id):fail(409,'Решение уже использовано профильным процессом')
 result=verified_source(c,u,decision_id,kind,id,src['version'],src['sha256'])
 if not isinstance(result,dict) or result.get('source_ref')!={'module':module,'id':id} or result.get('source_version')!=version or result.get('source_sha256')!=src['sha256']:fail(409,'Нет точной удостоверенной связи с источником')
 return result,src

def record_application(c,u,result,source):
 from organization import now,fail
 from governance12_execution import profile_source
 fresh=profile_source(c,{'module':source['module'],'id':source['id']})
 if fresh['version']<=source['version']:fail(409,'Профильное действие не зафиксировано')
 c.execute('INSERT INTO g12_profile_applications VALUES(?,?,?,?,?,?,?,?,?)',(result['id'],source['module'],source['id'],source['version'],source['sha256'],fresh['version'],fresh['sha256'],u['login'],now()))

def protected_logins(c):
 """Protect current and future procedural mandates from technical impersonation."""
 import datetime
 if not (p10() or p12()):return set()
 day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
 names={'dk10_mandates','legal10_scopes','legal10_mandates'} if p10() else set()
 if p12():names|={'g12_grants','g12_officer_grants','gov12_service_mandates'}
 available={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 protected=set()
 for name in sorted(names&available):
  cols={r[1] for r in c.execute('PRAGMA table_info('+name+')')}
  if {'login','end','revoked_at'}<=cols:
   protected.update(r[0] for r in c.execute('SELECT DISTINCT login FROM '+name+' WHERE revoked_at IS NULL AND substr(end,1,10)>=?',(day,)))
 for name in {'legal10_narrow_accounts'}&available:
  protected.update(r[0] for r in c.execute('SELECT login FROM '+name))
 return protected
