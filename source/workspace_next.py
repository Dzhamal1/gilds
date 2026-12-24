"""Scoped dashboard navigation for Parts 9 and 11. No fabricated numbers."""
import os,access
FINANCE={'finance_operator','finance_chief','finance_deputy'}
def p9():return os.environ.get('GUILD_PART09')=='1'
def p11():return os.environ.get('GUILD_PART11')=='1'
def control_only(c,u):
 return p9() and c.execute("SELECT 1 FROM sqlite_master WHERE name='control9_narrow_accounts' AND type='table'").fetchone() is not None and c.execute('SELECT 1 FROM control9_narrow_accounts WHERE login=?',(u['login'],)).fetchone() is not None
def finance_only(c,u):return p11() and u['role'] in FINANCE
def narrow(c,u):
 import next12_integration
 return control_only(c,u) or finance_only(c,u) or next12_integration.narrow(c,u)
def append(c,u,out,at):
 role=u['role']
 def reg(section,title,count=None):
  out['registries'].append({'section':section,'title':title,'count':count})
 if p9():
  out['part09']=True
  import control9_schedule as schedule,control9_findings as findings,control9_acts as acts,control9_member as requests
  f={x['function'] for x in schedule.mandates(c,u)}
  if role=='president' or f or role=='member':
   permitted=set()
   if role=='president' or f&{'direction4','chair','committee','council','secretary','council_reader'}:permitted.add('plans')
   if role=='president' or f&{'direction4','chair','inspector','kau_lead'}:permitted.add('profiles')
   if role=='president' or f&{'direction4','chair','committee','inspector'}:permitted.add('checklists')
   if role=='president' or f&{'direction4','chair','secretary','committee','inspector','kau_lead','gd'} or role=='member':permitted.add('inspections')
   if role=='president' or f&{'chair','inspector','committee'}:permitted.add('findings')
   if role=='president' or role=='member' or f&{'chair','inspector','secretary','committee','kau_lead'}:permitted.add('acts')
   if role=='president' or f&{'inspector','chair','secretary','committee','kau_lead'}:permitted.add('member-requests')
   if role=='member':permitted={'inspections','acts','member-requests'}
   for name,title in [('profiles','Категории риска контроля'),('plans','График КК'),('checklists','Программы и чек-листы'),('inspections','Проверки'),('findings','Несоответствия'),('acts','Акты КК'),('member-requests','Запросы документов')]:
    if name not in permitted:continue
    mod=schedule if name in {'profiles','plans','checklists','inspections'} else findings if name=='findings' else requests if name=='member-requests' else acts
    path=schedule.BASE+'/'+name if mod is schedule else mod.BASE
    result=mod.get(c,u,path,{'limit':['1']})
    if result and result[0]==200:reg('control9-'+name,title,result[1].get('total'))
   out['notes'].append('Контроль: локальные учебные решения, подтверждённые в доступной области. Сигнал не является санкцией.')
 if p11():
  out['part11']=True
  import finance11_ledger as ledger,finance11_reconcile as reconciliation,finance11_obligations as obligation,finance11_loans as loans
  if role in FINANCE|{'president','uit'} and ledger.scope_accounts(c,u):
   ids=ledger.scope_accounts(c,u,'read');n=len(ids)
   reg('finance11-overview','Финансовый обзор',n)
   for fund,section,title in [('VV','vv','КФ ВВ'),('ODO','odo','КФ ОДО')]:
    cnt=sum(r[0]==fund and r[1] in ids for r in c.execute('SELECT fund,id FROM f11_accounts'))
    if cnt:reg('finance11-'+section,title,cnt)
   def count(mod,key):
    result=mod.get(c,u,'/api/finance11/'+key,{'limit':['1']})
    return result[1].get('total') if result and result[0]==200 else None
   for section,title,mod,key in [('movements','Движения',ledger,'entries'),('imports','Импорт и сверка',reconciliation,'imports'),('reconciliations','Сверка счетов',reconciliation,'reconciliations'),('acts','Акты сверки',reconciliation,'acts')]:
    reg('finance11-'+section,title,count(mod,key))
   if role!='uit':
    reg('finance11-obligations','Начисления и взносы',count(obligation,'obligations'))
    if any(r[0]=='ODO' and r[1] in ids for r in c.execute('SELECT fund,id FROM f11_accounts')):reg('finance11-loans','Исторические займы',count(loans,'loans'));reg('finance11-security','Обеспечение',count(loans,'security'))
    if role=='finance_chief' or role=='president':reg('finance11-review','Очередь рассмотрения')
  if role=='member':reg('finance11-member','Мои взносы')
  if role in {'applicant','member','apu'}:reg('finance11-case','Финансовое основание дела')
  out['notes'].append('Финансы: только факты из проверенных учебных источников. Неизвестный охват не означает нулевой остаток.')

 # New scoped modules have their own authority and query contracts.
 import next12_integration
 next12_integration.append(c,u,out)

 import next13_integration
 next13_integration.append(c,u,out)
