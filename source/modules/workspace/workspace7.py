"""Role-scoped membership dashboard extension; existing Part6 reads stay intact."""
import os
import membership7 as cases, membership7_access as policy, selfcontrol7

CASE_ROLES={'president','uit','apu','member','applicant','cc','accountant','council','council_secretary','deputy_council','director'}
NARROW={'applicant','cc','accountant','council','council_secretary','deputy_council','director'}
STATE_NAMES={'draft':'Черновики','submitted':'Подано','registered':'Проверка комплектности','returned':'Возвращено','checked':'Проверено АПУ','kk_confirmed':'Заключение КК','finance_confirmed':'Финансовая сверка','council_recorded':'Решение зафиксировано','council_signed':'Председатель подтвердил','council_decided':'Решение оформлено','payment_expired':'Оплата просрочена','payment_extension_recorded':'Продление зафиксировано','payment_extension_signed':'Продление подписано председателем','correction_initiated':'ГД инициировал сверку','correction_registered':'Секретарь зарегистрировал','correction_referred':'Направлено зампредседателю','correction_reviewed':'Расхождение сверено','correction_blocked':'Уровень временно ограничен','correction_certified':'Справка бухгалтерии','correction_ordered':'Распоряжение Президента','correction_prepared':'Реестровое действие подготовлено','notified':'Уведомлено','applied':'Применено','refused':'Отказано'}

def enabled():return os.environ.get('GUILD_PART07')=='1'
def empty(u,at):
 return {'as_of':at.isoformat(),'role':u['role'],'registries':[],'metrics':[],'charts':[],'notes':['Учебная область назначенного дела.'],'part06':True,'unread':0,'action_items':[],'action_count':0}

def append(c,u,out,at):
 if not enabled():return
 import workspace5 as w
 role=u['role'];out['part07']=True
 def reg(section,title,count):out['registries'].append({'section':section,'title':title,'count':count})
 def metric(label,value,section,flt=None):out['metrics'].append(w.metric(label,value,section,flt))
 if role in CASE_ROLES and (role not in NARROW or role in policy.extra_roles(c,u['login'])) and (role!='member' or policy.member_any(c,u,'profile')):
  summary=cases.dashboard_summary(c,u)
  total=summary['total']; count=summary['action_count']
  reg('membership7','Дела членства',total)
  out['membership_can_create']=bool(policy.can_create_case(c,u))
  metric('Дела членства',total,'membership7','all');metric('Членство: требуют действия',count,'membership7','action')
  buckets=[w.bucket(STATE_NAMES.get(k,k),v,k) for k,v in summary['state_counts'].items()]
  if buckets:out['charts'].append({'title':'Членство: этапы дел','section':'membership7','buckets':buckets})
  out['membership_action_count']=count;out['membership_action_items']=[]
  if count:
   status,data=cases.get(c,u,cases.BASE,{'filter':['action'],'limit':['8']})
   if status==200:
    out['membership_action_items'].extend({'section':'membership7','id':r['id'],'title':r.get('title') or 'Дело №'+str(r['id']),'state':r.get('state'),'deadline':r.get('deadline')} for r in data['items'])
   # Action count in part6 registry refers only to the Part6 inbox. Keep exact separate case KPI.
 if role=='member':
  scopes=policy.permission_map(c,u['login']);reg('cabinet7','Личный кабинет',len(scopes))
  if policy.member_any(c,u,'representatives'):reg('representatives7','Представители',sum('representatives' in x[0] for x in scopes.values()))
 elif role in {'apu','uit','president'}:reg('representatives7','Представители',None)
 if role in {'member','apu','kau','president'} and (role!='member' or policy.member_any(c,u,'selfcontrol')):
  if role=='kau':
   status,d=selfcontrol7.get(c,u,selfcontrol7.BASE+'/referrals',{})
   if status==200:
    reg('selfcontrol7','Замечания самоконтроля',len(d.get('items',[])));metric('Переданные замечания',len(d.get('items',[])),'selfcontrol7')
  else:
   status,d=selfcontrol7.get(c,u,selfcontrol7.BASE,{})
   if status==200:
    reg('selfcontrol7','Самоконтроль',d['total']);metric('Чек-листы самоконтроля',d['total'],'selfcontrol7')
 out['notes'].append('Членство и самоконтроль: только учебные подтверждённые действия и доступные сейчас дела; не юридическое решение.')

def history(c,u,section,start,end):
 if section!='membership7':return None
 h=cases.history_points(c,u,start,end)
 return {'key':'membership7_transitions','section':'membership7','label':'Подтверждённые переходы по делам членства','unit':'events',**h}
