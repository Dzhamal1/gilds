"""Immutable, packaged public-source reference snapshot for the authenticated local pilot only.
No database writes, external calls, identity matching, or operational state derivation.
"""
import datetime,hashlib,json,os,re
from pathlib import Path
from urllib.parse import urlsplit
import access
from layout import DATA_ROOT
BASE='/api/reference13'
DATA=DATA_ROOT/'reference13'
MANIFEST_SHA='c316aa0384fffdccd9cdf48d022baf3663324f72696778389daf2fbc74c3676d'
FILES={'catalog.json','organizations.json','aggregates.json','source_docs/manifest.json','source_docs/regulation-camera.pdf','source_docs/risk-methodology.pdf','source_docs/disclosure-regulation.pdf'}
CATEGORIES={'about','documents','governance','control','finance','membership','registry','disciplinary','news_and_feedback'}
ROLE_CATEGORIES={'president':CATEGORIES,'apu':{'about','documents','membership','registry','news_and_feedback'},'kau':{'control','documents'},'cc':{'control','documents'},'dk':{'disciplinary','documents'},'legal_counsel':{'documents','disciplinary','governance'},'legal_lead':{'documents','disciplinary','governance'},'legal_representative':{'documents','disciplinary','governance'},'council':{'governance','documents'},'council_secretary':{'governance','documents'},'director':{'governance','documents','finance'},'finance_operator':{'finance'},'finance_deputy':{'finance'},'finance_chief':{'finance'},'member':{'membership','registry'},'guild_agent':{'membership','registry','news_and_feedback'},'agent_supervisor':{'membership','registry','news_and_feedback'},'first_deputy':{'governance','documents'},'exec_secretary':{'governance','documents'}}
FINANCE={'finance_operator','finance_deputy','finance_chief'}
METRIC_KEYS={'members_reported','nrs_specialists_reported','kf_vv_reported_size','kf_odo_reported_size'}
DOC_NAMES={'regulation-camera.pdf','risk-methodology.pdf','disclosure-regulation.pdf'}
LABEL='Официальный источник · справочно, не учебные операции'
NOTICE='Фиксированный снимок публичных источников. Не актуальный реестр, не рабочие сведения и не банковские остатки.'
class InvalidSnapshot(ValueError):pass

def enabled():return os.environ.get('GUILD_PART13')=='1'
def _narrow(c,u):
 import workspace_next
 return workspace_next.narrow(c,u)
def sha(b):return hashlib.sha256(b).hexdigest()
def read_local(name):
 base=DATA.resolve();p=DATA/name
 if p.is_symlink() or any(q.is_symlink() for q in p.parents if q!=base and base in q.parents) or base not in p.resolve().parents or not p.is_file() or p.stat().st_size>5_000_000:raise InvalidSnapshot('Недопустимый файл')
 return p.read_bytes()
def official(url):
 if not isinstance(url,str) or len(url)>1000 or any(ord(x)<32 for x in url):return None
 try:p=urlsplit(url)
 except ValueError:return None
 if p.scheme=='https' and p.netloc in {'www.gilds.ru','gilds.ru','reestr.nostroy.ru'} and not p.username and not p.password:return url
 return None
def date(x):
 if x is None:return None
 if not isinstance(x,str) or datetime.date.fromisoformat(x).isoformat()!=x:raise InvalidSnapshot('Дата')
 return x
def inn_ok(inn):
 return isinstance(inn,str) and re.fullmatch(r'\d{10}',inn) and sum(int(a)*b for a,b in zip(inn,[2,4,10,3,5,9,4,6,8]))%11%10==int(inn[-1])
def load_snapshot():
 try:
  raw=read_local('snapshot_manifest.json')
  if sha(raw)!=MANIFEST_SHA:raise InvalidSnapshot('Манифест изменён')
  m=json.loads(raw);files=m['files']
  if set(files)!=FILES or m['reference_only'] is not True:raise InvalidSnapshot('Файлы')
  blobs={name:read_local(name) for name in sorted(FILES)}
  if any(sha(blobs[k])!=files[k] for k in files):raise InvalidSnapshot('Контрольная сумма')
  cat=json.loads(blobs['catalog.json']);org=json.loads(blobs['organizations.json']);agg=json.loads(blobs['aggregates.json']);pdf=json.loads(blobs['source_docs/manifest.json'])
  observed=date(m['retrieved_on']);pdfs={}
  for x in pdf['files']:
   name=x['file'];url=official(x['source_url']);b=blobs['source_docs/'+name]
   if name not in DOC_NAMES or not url or url in pdfs or sha(b)!=x['sha256'] or len(b)!=x['size_bytes'] or not b.startswith(b'%PDF-'):raise InvalidSnapshot('PDF')
   pdfs[url]={'filename':name,'sha256':x['sha256'],'size_bytes':len(b),'triage':x['triage']}
  docs=[];ids=set()
  for x in cat['items']:
   i=x['id'];category=x['category'];url=official(x['url'])
   if not re.fullmatch(r'PUB14-\d{3}',i) or i in ids or category not in CATEGORIES:raise InvalidSnapshot('Документ')
   ids.add(i);docs.append({'id':i,'title':x['title'],'category':category,'kind':x['kind'],'source_url':url,'source_unavailable':not bool(url),'document_date':date(x['document_date']),'publication_date':date(x['publication_date']),'reporting_period':x['reporting_period'],'version':x['version'],'observed_on':date(x['retrieved_on']),'verification_state':x['provenance']['status'],'local_file':pdfs.get(url)})
  rows=[];ids=set();inns=set()
  for x in org['items']:
   i=x['public_reference_id'];inn=x['inn'];url=official(x['source_url'])
   if not re.fullmatch(r'GUILD-PUBLIC-\d{3}',i) or i in ids or not inn_ok(inn) or inn in inns or not url or x['membership_status'] is not None or x['current_status_verified'] is not False or x['local_reference_only'] is not True or x['source_sha256']!=org['source_sha256']:raise InvalidSnapshot('Организация')
   ids.add(i);inns.add(inn);rows.append({'id':i,'legal_entity_name':x['legal_entity_name'],'inn':inn,'inn_as_displayed':x['inn_as_displayed'],'inn_normalization':x['inn_normalization'],'source_url':url,'source_row_number':x['source_row_number'],'source_document_date':date(x['source_document_date']),'source_version':org['source_version'],'observed_on':date(x['retrieved_on']),'membership_status':None,'current_status_verified':False,'verification_state':'historical_reference_current_status_unknown','registry_url':official('https://www.gilds.ru/reestr-sro.html'),'local_reference_only':True})
  metrics=[];keys=set()
  for x in agg['items']:
   k=x['metric'];url=official(x['source_url']);value=x.get('value_minor',x.get('value'))
   if k not in METRIC_KEYS or k in keys or not url or type(value) is not int or value<0:raise InvalidSnapshot('Показатель')
   keys.add(k);metrics.append({'metric':k,'value_minor' if k.startswith('kf_') else 'value':value,'unit':x['unit'],'as_of':date(x['as_of']),'observed_on':date(x['retrieved_on']),'source_url':url,'interpretation':x['interpretation']})
  if len(docs)!=84 or len(rows)!=40 or keys!=METRIC_KEYS or len(pdfs)!=3:raise InvalidSnapshot('Неполный снимок')
  return {'observed_on':observed,'docs':docs,'organizations':rows,'metrics':metrics,'files':blobs,'manifest_sha256':MANIFEST_SHA}
 except (OSError,ValueError,TypeError,KeyError) as e:raise InvalidSnapshot('Справочный пакет не прошёл проверку целостности') from e

def permissions(c,u):
 if not u or not access.has_role(c,u):return None
 role=u['role'];cats=ROLE_CATEGORIES.get(role,set());orgs=(role=='president' or role=='apu' and not _narrow(c,u) and bool(access.appointment_rows(c,u['login'],'apu')))
 return {'categories':cats,'organizations':orgs,'sources':role in {'president','uit'},'metric_keys':METRIC_KEYS if role=='president' else {k for k in METRIC_KEYS if k.startswith('kf_')} if role in FINANCE else set()}
def envelope(s):return {'data_kind':'official_public_reference','observed_on':s['observed_on'],'label':LABEL,'notice':NOTICE}
def _summary(s,p):
 return envelope(s)|{'metrics':[x for x in s['metrics'] if x['metric'] in p['metric_keys']],'documents_total':sum(x['category'] in p['categories'] for x in s['docs']) if p['categories'] else None,'organizations_total':len(s['organizations']) if p['organizations'] else None,'can_sources':p['sources']}
def summary(c,u):
 result=get(c,u,BASE+'/summary',{});return result[1] if result and result[0]==200 else None
def sections(c,u):return sections_from_summary(summary(c,u))
def sections_from_summary(r):
 # Навигация и сводка должны строиться из одного проверенного снимка.
 if not r:return []
 out=[]
 if r['metrics']:out.append({'section':'reference13-summary','title':'Официальные показатели','count':len(r['metrics'])})
 if r['documents_total'] is not None:out.append({'section':'reference13-documents','title':'Официальные документы','count':r['documents_total']})
 if r['organizations_total'] is not None:out.append({'section':'reference13-organizations','title':'Исторический справочник организаций','count':r['organizations_total']})
 if r['can_sources']:out.append({'section':'reference13-sources','title':'Состояние справочного пакета','count':None})
 return out
def qget(q,k,default=''):
 v=q.get(k,default)
 return v[0] if isinstance(v,list) and len(v)==1 else v if isinstance(v,str) else default
def listing(s,rows,q,fields):
 term=qget(q,'q').casefold().strip()
 if len(term)>150:raise ValueError('Длинный запрос')
 if term:rows=[x for x in rows if any(term in str(x.get(k) or '').casefold() for k in fields)]
 cat=qget(q,'category');year=qget(q,'year')
 if cat:rows=[x for x in rows if x.get('category')==cat]
 if year:rows=[x for x in rows if str(x.get('document_date') or x.get('reporting_period') or x.get('source_document_date') or '').startswith(year)]
 offset=int(qget(q,'offset','0'));limit=int(qget(q,'limit','50'))
 if offset<0 or limit<1 or limit>100:raise ValueError('Пагинация')
 return envelope(s)|{'items':rows[offset:offset+limit],'total':len(rows),'next_offset':offset+limit if offset+limit<len(rows) else None}
def error(n,msg):return n,{'error':msg}
def get(c,u,path,q):
 if not enabled() or not path.startswith(BASE+'/'):return error(404,'Раздел недоступен')
 if not u:return error(401,'Войдите в систему')
 p=permissions(c,u)
 if not p:return error(403,'Назначение недоступно')
 if not any(p.values()):return error(404 if len(path[len(BASE)+1:].split('/'))>1 else 403,'Раздел недоступен')
 try:
  s=load_snapshot();parts=path[len(BASE)+1:].split('/')
  if parts==['summary']:return 200,_summary(s,p)
  if parts==['sources']:
   if not p['sources']:return error(403,'Раздел недоступен')
   return 200,envelope(s)|{'state':'verified_local_snapshot','manifest_sha256':s['manifest_sha256'],'files_verified':len(FILES),'last_success_observed_on':s['observed_on'],'network_refresh':False,'current_membership_verified':False,'items':[{'key':'catalog','kind':'metadata','state':'integrity_verified'},{'key':'organizations','kind':'historical_reference','state':'current_status_unknown'},{'key':'aggregates','kind':'published_snapshot','state':'not_live'},{'key':'source_docs','kind':'pdf','state':'integrity_verified_not_exhaustive_privacy_review'}]}
  for name,rows,allowed,fields in [('documents',s['docs'],bool(p['categories']),['title','version','category']),('organizations',s['organizations'],p['organizations'],['legal_entity_name','inn','inn_as_displayed'])]:
   if parts[0]!=name:continue
   if not allowed:return error(403 if len(parts)==1 else 404,'Справочная запись недоступна')
   if name=='documents':rows=[x for x in rows if x['category'] in p['categories']]
   if len(parts)==1:return 200,listing(s,rows,q,fields)
   row=next((x for x in rows if x['id']==parts[1]),None)
   if not row:return error(404,'Справочная запись недоступна')
   if len(parts)==2:return 200,envelope(s)|row
   if len(parts)==3 and name=='documents' and parts[2]=='file' and row['local_file']:
    fn=row['local_file']['filename'];return 200,s['files']['source_docs/'+fn],'application/pdf',fn
   return error(404,'Справочная запись недоступна')
  return error(404,'Раздел недоступен')
 except InvalidSnapshot:return error(503,'Справочный пакет недоступен: нарушена целостность')
 except (ValueError,TypeError):return error(400,'Некорректный фильтр')
def post(c,u,path,d):
 if not enabled():return error(404,'Раздел недоступен')
 if not u:return error(401,'Войдите в систему')
 if not permissions(c,u):return error(403,'Назначение недоступно')
 return error(405,'Справочный пакет только для чтения')
