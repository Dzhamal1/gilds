"""Рабочий маршрут локального финансового импорта.
 Предпросмотр, выбор строк, независимое подтверждение. Только этот путь
 вызывает канонические предложения журнала; учётная копия не создаёт
 банковское движение. Весь пакет рассматривается атомарно.
 """
import collections,hashlib,json,re
import finance11_ledger as l
from finance11_import_format import MAX_ROWS,MAPPING_VERSION,decode_content,parse_upload,norm_row,signature,business_key
from organization import fail,j,now
SOURCE_KINDS={'statement','accounting_copy','manual_document'}

def raw_import(c,id):
 r=c.execute('SELECT * FROM f11_imports WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Пакет недоступен')
 return dict(r)

def import_rows(c,id):
 rows=[]
 for q in c.execute('SELECT * FROM f11_import_rows WHERE batch_id=? ORDER BY line',(id,)):
  r=dict(q);r['raw']=json.loads(r['raw']);r['normalized']=json.loads(r['normalized']) if r['normalized'] else None;r['event_ids']=json.loads(r['event_ids']);r['selected']=bool(r['selected']);rows.append(r)
 return rows

def scoped_import(c,u,id,operation='business'):
 owner=c.execute('SELECT account_id FROM f11_imports WHERE id=?',(l.ident(id),)).fetchone()
 if not owner:fail(404,'Пакет недоступен')
 l.require_account(c,u,owner['account_id'],operation);return raw_import(c,id)

def independent(c,u,r):
 return l.person(c,u)!=r['actor_person'] and u['login']!=r['actor']

def same_author(c,u,r):
 return u['login']==r['actor'] and u['role']==r['actor_role'] and l.person(c,u)==r['actor_person']

def import_caps(c,u,r):
 account=r['account_id'];actor=same_author(c,u,r) if u['login']==r['actor'] and u['role']==r['actor_role'] and l.authorize(c,u,account,'reconcile') else False
 review=l.authorize(c,u,account,'review_reconciliation') and independent(c,u,r)
 return {'submit':actor and r['state'] in {'preview','returned'},'confirm':review and r['state']=='submitted','return':review and r['state']=='submitted','reject':review and r['state']=='submitted'}

def import_detail(c,u,id):
 r=scoped_import(c,u,id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','format','state','version','created_at')}
 l.require_account(c,u,r['account_id'],'business')
 out={k:v for k,v in r.items() if k not in {'actor_person','reviewer_person','dedupe_key','manual_raw'}};out['mapping']=json.loads(r['mapping'])
 out['rows']=import_rows(c,id);out['history']=[dict(x)|{'details':json.loads(x['details'])} for x in c.execute('SELECT * FROM f11_import_history WHERE batch_id=? ORDER BY version',(id,))]
 out['counts']=dict(collections.Counter(q['state'] for q in out['rows']));out['capabilities']=import_caps(c,u,r);out['effective_coverage']=coverage_for(r,out['rows'])
 return out

def history_import(c,r,version,u,action,reason,detail):
 c.execute('INSERT INTO f11_import_history(batch_id,version,action,actor,role,reason,stamp,details) VALUES(?,?,?,?,?,?,?,?)',(r['id'],version,action,u['login'],u['role'],reason,now(),j(detail)))

def create_import(c,u,d):
 l.exact(d,{'account_id','source_kind','format','source_ref','source_version','observed_at','period_start','period_end','coverage','content_b64'},{'delimiter','mapping','evidence_id'})
 account=l.require_account(c,u,d['account_id'],'reconcile');id=account['id'];pk=l.person(c,u)
 kind=d['source_kind'];fmt=d['format'];coverage=d['coverage']
 if kind not in SOURCE_KINDS or coverage not in {'full','partial','unknown'} or (fmt=='manual')!=(kind=='manual_document'):raise ValueError('Вид источника/охват')
 if fmt=='manual' and (coverage=='full' or not d.get('evidence_id')):raise ValueError('Ручная строка требует отдельного доказательства; не подтверждает полный охват')
 if fmt!='manual' and 'evidence_id' in d:raise ValueError('Импорт использует исходный загруженный файл')
 ref=l.txt(d['source_ref'],'ссылка на локальный источник');ver=l.ident(d['source_version']);observed=l.observed_day(d['observed_at']);start=l.observed_day(d['period_start']);end=l.observed_day(d['period_end'])
 if start>end or end>observed:raise ValueError('Период источника')
 raw=decode_content(d['content_b64']);sha=hashlib.sha256(raw).hexdigest();mapping=d.get('mapping') or {};delimiter=d.get('delimiter')
 entries=parse_upload(fmt,raw,delimiter,d.get('mapping'))
 # Reject the entire source BEFORE evidence persists if any row belongs to another account.
 for _,q in entries:
  if 'account_alias' in q and q['account_alias'] not in (None,'',account['alias']):fail(404,'Счёт источника недоступен')
 with l.atomic(c,'f11_import_create'):
  manual_proof=l.verify_evidence(c,id,d['evidence_id'],end) if fmt=='manual' else None
  dedupe=hashlib.sha256(j([sha,manual_proof['sha256']]).encode()).hexdigest() if manual_proof else sha
  old=c.execute('SELECT * FROM f11_imports WHERE account_id=? AND source_kind=? AND (dedupe_key=? OR (source_ref=? AND source_version=?)) ORDER BY id',(id,kind,dedupe,ref,ver)).fetchall()
  if old:
   r=old[0]
   if len(old)!=1 or r['sha256']!=sha or r['format']!=fmt or r['coverage']!=coverage or r['period_start']!=start or r['period_end']!=end or r['observed_at']!=observed or r['mapping']!=j(mapping) or r['delimiter']!=delimiter or fmt=='manual' and r['dedupe_key']!=dedupe:fail(409,'Источник уже зарегистрирован с иными данными/параметрами')
   return import_detail(c,u,r['id'])
  proof=manual_proof if fmt=='manual' else l.create_evidence(c,u,id,{'source_kind':kind,'source_ref':ref,'source_version':ver,'observed_at':observed,'content_b64':d['content_b64']})
  if fmt=='manual' and proof['source_kind'] not in {'statement','manual_document'}:fail(409,'Не банковское доказательство ручной строки')
  batch=c.execute('INSERT INTO f11_imports(account_id,source_kind,format,source_ref,source_version,observed_at,period_start,period_end,coverage,sha256,dedupe_key,manual_raw,evidence_id,mapping,mapping_version,delimiter,actor,actor_role,actor_person,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(id,kind,fmt,ref,ver,observed,start,end,coverage,sha,dedupe,raw if fmt=='manual' else None,proof['id'],j(mapping),MAPPING_VERSION,delimiter,u['login'],u['role'],pk,now())).lastrowid
  prepared=[];groups=collections.defaultdict(list)
  for line,r in entries:
   q={'line':line,'raw':r,'normalized':None,'state':'invalid','diagnostic':None,'duplicate_event_id':None,'duplicate_line':None}
   try:
    p=norm_row(r,account['alias'],start,end)
    # Проверяем каждую нормализованную строку до пакетного поиска: ошибка
    # ограничений журнала (например, расширение Unicode casefold) относится
    # к строке, а не ко всему пригодному пакету. Запросов к БД здесь нет.
    if kind!='accounting_copy':l.movement_fields(id,p|{'evidence_id':proof['id']})
    q['normalized']=p;groups[business_key(p)].append(q)
    if kind=='accounting_copy':q['state']='new'
   except (ValueError,TypeError) as e:q['diagnostic']=str(e);q['normalized']=None
   prepared.append(q)
  if kind!='accounting_copy':
   # Предпросмотр — чтение одним пакетом, не ослабляющее поштучную
   # независимую проверку при финальном подтверждении.
   valid=[q for q in prepared if q['normalized'] is not None]
   statuses=l.duplicate_status_many(c,u,id,[q['normalized']|{'evidence_id':proof['id']} for q in valid])
   for q,duplicate in zip(valid,statuses):
    q['state']={'exact':'duplicate','new':'new','candidate':'candidate','conflict':'conflict'}[duplicate['state']]
    q['duplicate_event_id']=duplicate.get('event_id')
    if q['state']!='new':q['diagnostic']={'duplicate':'Точное совпадение подтверждённого факта','candidate':'Возможный дубль без достаточного устойчивого ключа','conflict':'Ключ совпадает, факты различаются'}[q['state']]
  for key,rs in groups.items():
   if len(rs)<2:continue
   if key[0]=='external':
    if len({signature(q['normalized']) for q in rs})>1 or any(q['state']=='conflict' for q in rs):
     for q in rs:q.update(state='conflict',diagnostic='Одинаковый внешний ключ, разные факты в пакете/реестре')
    else:
     for q in rs[1:]:q.update(state='duplicate',diagnostic='Повтор строки в этом пакете',duplicate_line=rs[0]['line'])
   else:
    for q in rs:
     if q['state']=='new':q.update(state='candidate',diagnostic='Несколько одинаковых строк без устойчивого ключа')
  for q in prepared:
   c.execute('INSERT INTO f11_import_rows(batch_id,line,raw,normalized,state,diagnostic,duplicate_event_id,duplicate_line) VALUES(?,?,?,?,?,?,?,?)',(batch,q['line'],j(q['raw']),j(q['normalized']) if q['normalized'] is not None else None,q['state'],q['diagnostic'],q['duplicate_event_id'],q['duplicate_line']))
  r=raw_import(c,batch);history_import(c,r,1,u,'preview','Фиксация локального источника',{'sha256':sha,'mapping_version':MAPPING_VERSION,'rows':len(prepared)})
 return import_detail(c,u,batch)

def dict_reasons(raw,label):
 if not isinstance(raw,dict) or any(not isinstance(k,str) or not re.fullmatch('[1-9][0-9]{0,17}',k) for k in raw):raise ValueError('Некорректные основания строк')
 return {int(k):l.txt(v,label,1000) for k,v in raw.items()}

def coverage_for(r,rows):
 if r['state']!='confirmed' or r['coverage']=='unknown':return 'unknown'
 if r['coverage']=='partial' or any(q['result'] not in {'confirmed','duplicate'} for q in rows):return 'partial'
 return 'full'

def import_action(c,u,id,d):
 if not isinstance(d,dict):raise ValueError('Поля действия')
 action=d.get('action')
 l.exact(d,{'version','action','reason','selected','duplicate_reasons','excluded_reasons'} if action=='submit' else {'version','action','reason'})
 version=l.ident(d['version']);reason=l.txt(d['reason'],'основание',2000)
 if action not in {'submit','confirm','return','reject'}:raise ValueError('Действие пакета')
 with l.atomic(c,'f11_import_action'):
  r=scoped_import(c,u,id,'reconcile' if action=='submit' else 'review_reconciliation');account=r['account_id'];rows=import_rows(c,id)
  if action=='submit':
   if not same_author(c,u,r):fail(403,'Только автор с действующим назначением может представить пакет')
   if r['state'] not in {'preview','returned'} or version!=r['version']:fail(409,'Версия пакета изменилась')
   selected=d['selected']
   if not isinstance(selected,list) or len(selected)>MAX_ROWS or any(type(v) is not int for v in selected) or len(set(selected))!=len(selected):raise ValueError('Выбор строк')
   selected=set(selected);valid={q['id'] for q in rows if q['state'] in {'new','candidate'}}
   if selected-valid:fail(409,'Выбрана конфликтная, недопустимая или повторная строка')
   dr=dict_reasons(d['duplicate_reasons'],'различающее доказательство');er=dict_reasons(d['excluded_reasons'],'основание исключения')
   candidates={q['id'] for q in rows if q['id'] in selected and q['state']=='candidate'}
   excluded={q['id'] for q in rows if q['id'] not in selected and q['state']!='duplicate'}
   if set(dr)!=candidates or set(er)!=excluded:fail(409,'Для кандидатов и исключений нужны отдельные основания')
   for q in rows:
    qid=q['id'];c.execute('UPDATE f11_import_rows SET selected=?,exclusion_reason=?,duplicate_reason=?,result=NULL,proposal_id=NULL,event_ids=\'[]\' WHERE id=?',(int(qid in selected),er.get(qid),dr.get(qid),qid))
   state='submitted';details={'selected':sorted(selected),'duplicate_reasons':dr,'excluded_reasons':er}
  else:
   if not independent(c,u,r):fail(403,'Нужна независимая личность')
   if r['state']!='submitted' or version!=r['version']:fail(409,'Версия пакета изменилась')
   state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action];details={}
   if action=='confirm':
    if not latest_source(c,r):fail(409,'Источник заменён новой подтверждённой версией')
    author={'login':r['actor'],'role':r['actor_role']}
    if not l.authorize(c,author,account,'reconcile') or l.person(c,author)!=r['actor_person']:fail(409,'Назначение автора больше не действует')
    proof=l.verify_evidence(c,account,r['evidence_id'],r['period_end'])
    if r['format']=='manual':
     if not isinstance(r['manual_raw'],bytes) or hashlib.sha256(r['manual_raw']).hexdigest()!=r['sha256'] or hashlib.sha256(j([r['sha256'],proof['sha256']]).encode()).hexdigest()!=r['dedupe_key']:fail(409,'Нарушена целостность ручного источника')
    elif proof['sha256']!=r['sha256']:fail(409,'Нарушена целостность источника')
    result_by_line={}
    # Preflight and apply inside one SAVEPOINT. No exposed per-row ledger
    # proposals exist before batch confirmation; independent review is canonical.
    for q in rows:
     result='excluded';proposal=None;event_ids=[]
     if q['selected']:
      p=q['normalized']|{'evidence_id':r['evidence_id']}
      if q['duplicate_reason']:p['duplicate_reason']=q['duplicate_reason']
      if r['source_kind']=='accounting_copy':result='confirmed'
      else:
       dup=l.duplicate_status(c,author,account,p)
       if dup['state']=='conflict' or dup['state']=='candidate' and not q['duplicate_reason']:fail(409,'Состояние возможного дубля изменилось; верните пакет на новую сверку')
       proposal=l.propose(c,author,account,'movement',p,reason);approved=l.review(c,u,proposal['id'],proposal['version'],'confirm',reason)
       proposal=proposal['id'];event_ids=approved['event_ids'];result='duplicate' if approved['state']=='duplicate' else 'confirmed'
     elif q['state']=='duplicate':
      if q['duplicate_line'] is not None:
       prev=result_by_line.get(q['duplicate_line'])
       if prev and prev[0] in {'confirmed','duplicate'}:result='duplicate';event_ids=prev[1]
      elif r['source_kind']=='accounting_copy':result='duplicate'
      else:
       dup=l.duplicate_status(c,author,account,q['normalized']|{'evidence_id':r['evidence_id']})
       if dup['state']!='exact' or dup['event_id']!=q['duplicate_event_id']:fail(409,'Состояние точного дубля изменилось')
       result='duplicate';event_ids=[dup['event_id']]
     result_by_line[q['line']]=(result,event_ids)
     c.execute('UPDATE f11_import_rows SET result=?,proposal_id=?,event_ids=? WHERE id=?',(result,proposal,j(event_ids),q['id']))
    details={'results':dict(collections.Counter(v[0] for v in result_by_line.values()))}
  updated=version+1
  if c.execute('UPDATE f11_imports SET state=?,version=?,reviewer=?,reviewer_person=?,review_reason=?,reviewed_at=? WHERE id=? AND version=?',(state,updated,u['login'] if action!='submit' else None,l.person(c,u) if action!='submit' else None,reason if action!='submit' else None,now() if action!='submit' else None,id,version)).rowcount!=1:fail(409,'Версия пакета изменилась')
  history_import(c,r,updated,u,action,reason,details)
 return import_detail(c,u,id)

def latest_source(c,r):
 return not c.execute("SELECT 1 FROM f11_imports WHERE account_id=? AND source_kind=? AND source_ref=? AND source_version>? AND state='confirmed'",(r['account_id'],r['source_kind'],r['source_ref'],r['source_version'])).fetchone()

def source_for(c,u,account,id,kind,start,end):
 if id is None:return None,[]
 r=scoped_import(c,u,id,'business')
 if r['account_id']!=account or r['source_kind']!=kind:fail(404,'Источник сверки недоступен')
 if r['state']!='confirmed' or not latest_source(c,r):fail(409,'Источник сверки не подтверждён или заменён новой версией')
 if r['period_start']!=start or r['period_end']!=end:fail(409,'Период источника не соответствует протоколу')
 l.verify_evidence(c,account,r['evidence_id'],end)
 rows=import_rows(c,id)
 # Duplicate lines in one source are reported once; independently confirmed
 # exact canonical duplicates still contribute their original event once.
 clean=[q for q in rows if q['result'] in {'confirmed','duplicate'} and q['duplicate_line'] is None]
 return {k:r[k] for k in ('id','version','sha256','evidence_id','source_kind','source_ref','source_version')}|{'coverage':coverage_for(r,rows),'confirmed_rows':len(clean)},clean
