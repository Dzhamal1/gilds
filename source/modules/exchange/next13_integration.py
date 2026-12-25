"""Composition for the isolated local exchange/monitor/reference mode."""
import os
def enabled():return os.environ.get('GUILD_PART13')=='1'
def modules():
 import exchange13,exchange13_bridge,monitor13,assistants13,bulletin13,reference13
 return exchange13,exchange13_bridge,monitor13,assistants13,bulletin13,reference13
def initialize():
 if enabled():
  for module in modules():
   if hasattr(module,'init'):module.init()
def route(path):
 if not enabled():return None
 keys=('/api/exchange13','/api/exchange13-bridge','/api/monitor13','/api/assistants13','/api/bulletin13','/api/reference13')
 for key,module in zip(keys,modules()):
  if path==key or path.startswith(key+'/'):return module
 return None
def append(c,u,out):
 if not enabled():return
 out['part13']=True
 exchange,bridge,monitor,assistants,bulletin,ref=modules()
 def add(section,title,count=None):
  out['registries'].append({'section':section,'title':title,'count':count})
 def listing(module,path,q=None):
  from organization import Reject
  try:r=module.get(c,u,path,q or {})
  except (Reject,PermissionError,ValueError):return None
  return r[1] if r and r[0]==200 and isinstance(r[1],dict) else None
 source=listing(exchange,'/api/exchange13/sources',{'limit':['1']})
 if source and (source.get('total') or source.get('items')):
  add('exchange13-sources','Источники обмена',source.get('total'))
  add('exchange13-runs','Пакеты и сверка')
 mon=listing(monitor,'/api/monitor13/jobs')
 if mon and (mon.get('items') or mon.get('jobs') or mon.get('total')):
  add('monitor13-overview','Мониторинг')
  add('monitor13-runs','История мониторинга')
  add('monitor13-findings','Наблюдения')
 ass=listing(assistants,'/api/assistants13/passports')
 if ass and ass.get('items'):
  # Управление доступно на самих паспортах через can_toggle, отдельного реестра нет.
  add('assistants13-passports','Помощники')
  add('assistants13-jobs','Черновики помощников')
 news=listing(bulletin,'/api/bulletin13/articles',{'limit':['1']})
 if news and (news.get('total') or news.get('items') or news.get('can_create')):
  add('bulletin13-articles','Материалы вестника',news.get('total'))
  add('bulletin13-issues','Выпуски вестника')
 # Reference module owns category-specific permission and immutable source verification.
 summary=ref.summary(c,u)
 for section in ref.sections_from_summary(summary):
  out['registries'].append(section)
 if summary:out['reference13']=summary
 out['notes'].append('Справочная информация официального сайта отделена от синтетических рабочих дел. Даты источников не означают текущие факты.')

def protected_logins(c):
 if not enabled():return set()
 available={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 target={'p13_grants','monitor13_grants','b13_grants'}
 protected=set()
 for name in sorted(target&available):
  cols={r[1] for r in c.execute('PRAGMA table_info('+name+')')}
  if 'login' in cols:protected.update(r[0] for r in c.execute('SELECT DISTINCT login FROM '+name))
 # Technical recovery never permits impersonating a scheduler or verified editor.
 if 'monitor13_jobs' in available:
  cols={r[1] for r in c.execute('PRAGMA table_info(monitor13_jobs)')}
  if 'login' in cols:protected.update(r[0] for r in c.execute('SELECT DISTINCT login FROM monitor13_jobs'))
 return protected
