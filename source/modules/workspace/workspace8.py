"""Part8 dashboard summary derived from exact active-role portfolio/risk scopes."""
import os,datetime as dt
from collections import Counter
import risks8,portfolio8,import8,notifications_r

STATE_NAMES={'signal':'Новый сигнал','verified':'Проверен','assessed':'Оценён','confirmed':'Подтверждён','not_confirmed':'Не подтверждён','needs_evidence':'Нужны доказательства','reassessed':'Повторная оценка','close_pending':'Ожидает закрытия','closed':'Закрыт'}
OBS={'signal':'Сигнал','below':'Ниже порога','reconcile':'Требует сверки'}
def enabled():return os.environ.get('GUILD_PART08')=='1'
def internal_rows(c,u,scope,table):
 if scope.role not in {'president','kau'}:return []
 sql=f'SELECT r.*,m.organization current_organization FROM {table} r JOIN co_meta m ON m.entry_id=r.contract_id'
 return [r for r in c.execute(sql) if scope.internal(r)]
def published_rows(c,u,scope):
 if scope.role!='member':return []
 return [p for p in c.execute("SELECT p.*,m.organization current_organization FROM risk_publications8 p JOIN co_meta m ON m.entry_id=p.contract_id WHERE p.state='published'") if scope.published(p)]
def append(c,u,out,at):
 if not enabled():return
 import workspace5 as w
 role=u['role'];out['part08']=True
 def reg(section,title,count):out['registries'].append({'section':section,'title':title,'count':count})
 def metric(label,value,section,flt=None):out['metrics'].append(w.metric(label,value,section,flt))
 if role in {'president','kau','member'} and (role!='member' or __import__('membership7_access').member_any(c,u,'contracts')):
  sc=risks8.Scope(c,u)
  if role=='member':
   rows=published_rows(c,u,sc)
   reg('risks8','Опубликованные результаты рисков',len(rows));metric('Опубликованные результаты',len(rows),'risks8','published')
  else:
   rows=internal_rows(c,u,sc,'risk_cases8');obs=internal_rows(c,u,sc,'risk_observations8')
   states=Counter(r['state'] for r in rows);classification=Counter(r['classification'] for r in obs)
   reg('risks8','Риски КАУ',len(rows));reg('signals8','Сигналы КАУ',len(obs))
   metric('Открытые риски',len(rows)-states['closed'],'risks8','active');metric('Подтверждённые риски',states['confirmed'],'risks8','confirmed');metric('Сигналы для сверки',classification['reconcile'],'signals8','reconcile')
   if states:out['charts'].append({'title':'Риски: стадии оценки','section':'risks8','buckets':[w.bucket(STATE_NAMES.get(k,k),n,k) for k,n in sorted(states.items())]})
   if classification:out['charts'].append({'title':'Сигналы: состояние сверки','section':'signals8','buckets':[w.bucket(OBS.get(k,k),n,k) for k,n in sorted(classification.items())]})
   action=[r for r in rows if risks8.capabilities(c,u,r,sc)]
   out['risk_action_count']=len(action);out['risk_action_items']=[{'id':r['id'],'section':'risks8','title':'Дело риска №'+str(r['id']),'state':r['state']} for r in action[:8]]
   for section,suffix,title in [('portfolio8-contracts','/contracts','Портфель договоров'),('portfolio8-objects','/objects','Портфель объектов'),('portfolio8-parties','/parties','Заказчики и участники')]:
    status,d=portfolio8.get(c,u,portfolio8.BASE+suffix,{'limit':['1']})
    if status==200:reg(section,title,d['total'])
   for section,suffix,title in [('risk-rules8','/rules','Правила сигналов'),('risk-assignments8','/assignments','Назначения КАУ')]:
    status,d=risks8.get(c,u,risks8.BASE+suffix,{})
    if status==200:reg(section,title,len(d['items']))
 if role in {'president','kau','uit'}:
  status,d=import8.get(c,u,import8.BASE,{'limit':['1']})
  if status==200:reg('import8','Импорт и сверка',d['total']);metric('Пакеты сверки',d['total'],'import8')
 if role in {'president','apu','kau','member','uit'}:
  if role=='uit':status,d=notifications_r.get(c,u,notifications_r.BASE+'/quarterly',{})
  else:status,d=notifications_r.get(c,u,notifications_r.BASE,{})
  if status==200:reg('notifications-r','Уведомления членов СРО',d.get('total'))
 out['notes'].append('КАУ: сигнал является поводом для проверки, а не автоматически установленным нарушением. История только подтверждённых действий видимой области.')

def history(c,u,section,start,end):
 if section not in {'risks8','signals8'}:return None
 import analytics
 scope=risks8.Scope(c,u);counts=Counter();observed=None
 def see(stamp,count):
  nonlocal observed
  t=analytics.utc_stamp(stamp)
  if t is None or t.date()>end:return
  d=t.date();observed=d if observed is None else min(observed,d)
  if count and d>=start:counts[d]+=1
 if scope.role=='member':
  if section=='risks8':
   for r in published_rows(c,u,scope):see(r['published_at'],True)
 elif scope.role in {'president','kau'}:
  if section=='signals8':
   for r in internal_rows(c,u,scope,'risk_observations8'):see(r['stamp'],True)
  else:
   ids=[r['id'] for r in internal_rows(c,u,scope,'risk_cases8')]
   for batch in analytics.chunks(ids):
    prev={};ph=','.join('?'*len(batch))
    for r in c.execute(f'SELECT case_id,version,state,stamp FROM risk_history8 WHERE case_id IN ({ph}) ORDER BY case_id,version',batch):
     before=prev.get(r['case_id']);t=analytics.utc_stamp(r['stamp']);valid=t is not None and r['state'] in risks8.STATES
     if valid and (r['version']==1 or before and before[0]+1==r['version'] and before[2]<=t):see(r['stamp'],bool(before and r['state']!=before[1]))
     if valid:prev[r['case_id']]=(r['version'],r['state'],t)
     else:prev.pop(r['case_id'],None)
 points=[{'date':(start+dt.timedelta(days=i)).isoformat(),'value':counts[start+dt.timedelta(days=i)] if observed is not None and start+dt.timedelta(days=i)>=observed else None} for i in range((end-start).days+1)]
 return {'key':section+'_events','section':section,'label':'Публикации результатов' if scope.role=='member' else 'Зафиксированные события КАУ','unit':'events','availability':'available' if observed is not None else 'no_history','points':points,'note':'История только текущей доступной области. Сигналы не являются нарушениями.'}
