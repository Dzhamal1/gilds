"""Part13 documentary observations -> scoped Part8 native preview, never direct edits."""
import contextlib,json,re
import app,exchange13 as x,import8 as imp,contracts,portfolio8
from organization import Reject,fail,now,j
BASE='/api/exchange13-bridge'
NATIVE_STATES={'pending_native','native_applied','native_rejected','native_returned','native_unchanged','native_quarantined','native_duplicate','native_conflict','observation_only'}
def init_schema(c):
 for sql in (
 "CREATE TABLE IF NOT EXISTS p13_native_links(id INTEGER PRIMARY KEY,observation_id INTEGER NOT NULL UNIQUE REFERENCES p13_observations(id),source_key TEXT NOT NULL,organization_id INTEGER NOT NULL,observation_version INTEGER NOT NULL,observation_sha256 TEXT NOT NULL,package_sha256 TEXT NOT NULL,passport_hash TEXT NOT NULL,native_batch_id INTEGER,native_row_id INTEGER,actor TEXT NOT NULL,actor_role TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,link_hash TEXT NOT NULL)",
 "CREATE INDEX IF NOT EXISTS p13_native_links_source ON p13_native_links(source_key,organization_id,observation_id)",
 "CREATE TABLE IF NOT EXISTS p13_native_history(id INTEGER PRIMARY KEY,link_id INTEGER NOT NULL REFERENCES p13_native_links(id),version INTEGER NOT NULL,state TEXT NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_role TEXT NOT NULL,reason TEXT NOT NULL,checked_at TEXT NOT NULL,UNIQUE(link_id,version))",
 "CREATE INDEX IF NOT EXISTS p13_native_history_link ON p13_native_history(link_id,version DESC)",
 ):
  c.execute(sql)
 for t in ('p13_native_links','p13_native_history'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'Immutable documentary link'); END")
def init():
 with app.connect() as c:init_schema(c)
@contextlib.contextmanager
def atomic(c):
 c.execute('SAVEPOINT exchange13_bridge')
 try:yield
 except BaseException:
  c.execute('ROLLBACK TO exchange13_bridge');c.execute('RELEASE exchange13_bridge');raise
 else:c.execute('RELEASE exchange13_bridge')
def source_is_current(c,o,at=None):
 # An as-of check distinguishes a genuine historical application from a stale
 # native confirmation after a conflicting source had already arrived.
 sql="""SELECT 1 FROM p13_observations z JOIN p13_runs p ON p.id=z.run_id WHERE z.source_key=? AND z.organization_id=? AND z.external_id=? AND z.id<>? AND z.observed_at>=?
       AND (z.state='conflict' OR (z.state IN ('new_candidate','changed_candidate','unchanged') AND z.observed_at>? AND z.sha256<>?))"""
 args=[o['source_key'],o['organization_id'],o['external_id'],o['id'],o['observed_at'],o['observed_at'],o['sha256']]
 if at is not None:sql+=' AND p.created_at<=?';args.append(at)
 return not bool(c.execute(sql+' LIMIT 1',args).fetchone())
def current_source(c,o):
 if not source_is_current(c,o):fail(409,'Наблюдение изменилось или конфликтует; нужна новая сверка')
def raw_link(c,id):
 r=c.execute('SELECT * FROM p13_native_links WHERE id=?',(x.integer(id),)).fetchone()
 if not r:fail(404,'Связь недоступна')
 d=dict(r)
 if x.hashobj({k:v for k,v in d.items() if k not in {'id','link_hash'}})!=d['link_hash']:fail(409,'Нарушена целостность связи')
 return d
def proof_for(c,u,o_id):
 # Native owner scope first, then access original proofs.
 o=x.observation(c,u,o_id);proof=x.observation_proof(c,o_id)
 if proof['observation']!=o:fail(409,'Наблюдение изменилось')
 return o,proof
def latest(c,link):
 r=c.execute('SELECT * FROM p13_native_history WHERE link_id=? ORDER BY version DESC LIMIT 1',(link['id'],)).fetchone()
 if not r:fail(409,'Нет подтверждённой истории связи')
 snapshot=json.loads(r['snapshot'])
 if x.hashobj(snapshot)!=r['sha256'] or snapshot.get('state')!=r['state']:fail(409,'История связи изменена')
 return dict(r),snapshot
def linked_proof(c,u,l):
 o,p=proof_for(c,u,l['observation_id'])
 if o['version']!=l['observation_version'] or o['sha256']!=l['observation_sha256'] or p['package_sha256']!=l['package_sha256'] or p['passport_hash']!=l['passport_hash'] or o['source_key']!=l['source_key'] or o['organization_id']!=l['organization_id']:fail(409,'Связь не соответствует наблюдению')
 return o,p
def save_history(c,u,l,state,reason,prior_version=0):
 old=c.execute('SELECT max(version) FROM p13_native_history WHERE link_id=?',(l['id'],)).fetchone()[0] or 0
 if old!=prior_version:fail(409,'Версия сверки изменилась')
 if old:
  h,snapshot=latest(c,l)
  if snapshot==state:return h['version']
 v=old+1
 c.execute('INSERT INTO p13_native_history(link_id,version,state,snapshot,sha256,actor,actor_role,reason,checked_at) VALUES(?,?,?,?,?,?,?,?,?)',(l['id'],v,state['state'],j(state),x.hashobj(state),u['login'],u['role'],reason,now()))
 return v
def native_source(c,o):
 # Resolve only known exact source aliases. Never match names or rewrite the
 # external ID. Foreign or incompatible IDs fail closed without naming them.
 ext=o['external_id'];pl=o['payload'];org=o['organization_id']
 rows=c.execute("""SELECT k.k1,k.k2,k.entry_id,e.source,m.organization FROM co_unique_keys k
 JOIN entries e ON e.id=k.entry_id JOIN co_meta m ON m.entry_id=k.entry_id
 WHERE k.registry=4 AND ((k.kind='external' AND k.k2=?) OR (k.kind='eis' AND k.k2=?))""",(ext,pl.get('eis_id') or ext)).fetchall()
 aliases={'еис','eis','zakupki.gov.ru','https://zakupki.gov.ru/','https://zakupki.gov.ru'}
 if not rows:return 'ЕИС'
 ids={r['entry_id'] for r in rows}
 if len(ids)!=1 or any(r['organization']!=org for r in rows):fail(409,'Устойчивый ключ требует ручной сверки')
 chosen=next((r for r in rows if r['k2']==ext and r['k1'] in aliases),None)
 if not chosen:fail(409,'Устойчивый ключ относится к другому источнику; нужна ручная сверка')
 return chosen['source']
def native_row(c,u,l,o):
 code,row=imp.get(c,u,f"{imp.BASE}/{l['native_batch_id']}/rows/{l['native_row_id']}",{})
 if code!=200:fail(404,'Предварительная сверка недоступна')
 actual=c.execute('SELECT * FROM import_rows8 WHERE batch_id=? AND id=?',(l['native_batch_id'],l['native_row_id'])).fetchone()
 batch=c.execute('SELECT * FROM import_batches8 WHERE id=?',(l['native_batch_id'],)).fetchone()
 if not actual or not batch or actual['organization']!=o['organization_id'] or batch['organization']!=o['organization_id'] or batch['observed_at']!=o['observed_at'] or l['package_sha256'] not in batch['coverage']:fail(409,'Нативная связь не соответствует доказательству')
 if row.get('state')=='quarantined':
  if actual['state']!='quarantined':fail(404,'Предметная карточка вышла из области')
  return row,actual,batch
 expected=o['payload']|{'external_id':o['external_id']}
 proof=imp.checked_payload(c,batch,actual)
 if proof!=imp.normalize_row(expected,expected['organization_inn'],batch['source_key'],o['organization_id']):fail(409,'Предварительная сверка изменила исходные сведения')
 return row,actual,batch
def still_original_grant(c,u,o,when):
 # Current reappointment does not revive a preview prepared under a revoked
 # grant. Require a live grant whose validity already covered that action.
 import access
 if not when or not any(g['source_key']==o['source_key'] and g['organization_id']==o['organization_id'] and g['mode']=='review' and g['start']<=when<g['end'] for g in x.grants(c,u)):fail(409,'Исходное назначение источника утратило силу; нужна новая сверка')
 if not any(g['scope_kind']=='organization' and g['scope_id']==o['organization_id'] and g['start']<=when<g['end'] for g in access.appointment_rows(c,u['login'],u['role'])):fail(409,'Исходное назначение организации утратило силу; нужна новая сверка')
def live_link_for_mutation(c,u,l):
 # The immutable bridge author, native reviewer and confirmer each keep
 # their own current source grant + exact organization access.
 original={'login':l['actor'],'role':l['actor_role']}
 o,p=linked_proof(c,original,l)
 imp.review_scope(c,original,o['organization_id']);still_original_grant(c,original,o,l['created_at'])
 x.require(c,u,o['source_key'],o['organization_id'],'review');imp.review_scope(c,u,o['organization_id'])
 current_source(c,o)
 passport=x.passport(c,o['source_key'])
 if passport['version']!=p['passport_version'] or passport['sha256']!=p['passport_hash']:fail(409,'Паспорт источника изменился; нужна новая сверка')
 row,actual,batch=native_row(c,u,l,o)
 if actual['reviewer'] and actual['state'] in {'proposal_created','draft_created'}:
  proposer={'login':actual['reviewer'],'role':'kau'}
  x.require(c,proposer,o['source_key'],o['organization_id'],'review');imp.review_scope(c,proposer,o['organization_id']);still_original_grant(c,proposer,o,actual['review_stamp'])
 return o,row,actual,batch

def guard_preview(c,u,b,row):
 if not x.table(c,'p13_native_links'):return
 for a in c.execute('SELECT id FROM p13_native_links WHERE native_batch_id=? AND native_row_id=?',(b['id'],row['id'])).fetchall():
  _,_,actual,_=live_link_for_mutation(c,u,raw_link(c,a['id']))
  if actual['id']!=row['id'] or actual['version']!=row['version']:fail(409,'Версия предварительной сверки изменилась')

def guard_canonical(c,u,r,request=None):
 if r['registry']!=4 or not x.table(c,'p13_native_links'):return
 sql="""SELECT l.id FROM p13_native_links l JOIN import_rows8 i ON i.id=l.native_row_id AND i.batch_id=l.native_batch_id WHERE i.record_id=? AND """
 args=[r['id']]
 if request is None:sql+="i.state='draft_created'"
 else:sql+="i.state='proposal_created' AND i.request_id=?";args.append(request['id'])
 for a in c.execute(sql,args).fetchall():
  o,row,actual,batch=live_link_for_mutation(c,u,raw_link(c,a['id']))
  if actual['record_id']!=r['id'] or r['organization']!=o['organization_id']:fail(409,'Изменилась предметная область')
  if request is not None:
   expected={k:v['new'] for k,v in json.loads(actual['changes'] or '{}').items()}
   if not expected or actual['request_id']!=request['id'] or actual['base_version']!=request['version'] or json.loads(request['changes'])!=expected or actual['reviewer']!=request['actor']:fail(409,'Нативный запрос не соответствует точному наблюдению')
  else:
   expected=imp.checked_payload(c,batch,actual)
   current=contracts.data(r)|{'title':r['title']}
   if any(current.get(k)!=v for k,v in expected.items() if k!='organization_inn'):fail(409,'Черновик не соответствует точному наблюдению')

def native_snapshot(c,u,l,o):
 fresh=source_is_current(c,o)
 if not l['native_batch_id']:return {'state':'observation_only','native_state':None,'native_request_id':None,'native_record_id':None,'native_record_version':None,'actual_verified':False,'source_current':fresh}
 row,actual,batch=native_row(c,u,l,o)
 rs=row['state'];rid=row.get('record_id');req=row.get('request_id')
 out={'state':'pending_native','native_state':rs,'native_row_version':row['version'],'native_request_id':req,'native_record_id':rid,'native_record_version':None,'actual_verified':False,'source_current':fresh}
 if rs in {'quarantined','duplicate','returned'}:
  out['state']={'quarantined':'native_quarantined','duplicate':'native_duplicate','returned':'native_returned'}[rs];return out
 if rs=='unchanged':out['state']='native_unchanged'
 if rid is None:
  if not fresh and out['state'] in {'pending_native','native_unchanged'}:out['state']='native_conflict'
  return out
 record=contracts.raw(c,rid,4)
 if not record or record['organization']!=o['organization_id'] or not contracts.read(c,u,record):fail(404,'Предметная карточка недоступна')
 out['native_record_version']=record['version']
 if rs=='proposal_created':
  q=c.execute('SELECT * FROM co_requests WHERE id=? AND entry_id=?',(req,rid)).fetchone()
  if not q:fail(409,'Нативный запрос отсутствует')
  out['native_request_state']=q['state']
  if q['state']=='confirmed':
   h=c.execute('SELECT * FROM co_history WHERE entry_id=? AND version=?',(rid,q['version']+1)).fetchone()
   expected=json.loads(q['changes']);preview={k:v['new'] for k,v in json.loads(actual['changes'] or '{}').items()}
   actual_diff=json.loads(h['changes']) if h else {}
   if not h or h['actor']!=q['reviewer'] or q['actor']==q['reviewer'] or expected!=preview or not expected or any(actual_diff.get(k,{}).get('new')!=v for k,v in expected.items()):fail(409,'Нет точного доказательства подтверждения')
   if not source_is_current(c,o,h['stamp']):out['state']='native_conflict'
   else:out.update(state='native_applied',actual_verified=True,applied_version=q['version']+1,historical=not fresh or record['version']!=q['version']+1)
  elif q['state'] in {'returned','rejected'}:out['state']='native_returned' if q['state']=='returned' else 'native_rejected'
  elif q['state']=='pending' and q['version']!=record['version']:out['state']='native_conflict'
 elif rs=='draft_created':
  if record['workflow']=='confirmed' and record['quality']=='подтверждено':
   current=contracts.data(record)|{'title':record['title']}
   observed={k:v for k,v in o['payload'].items() if k!='organization_inn'}
   if any(current.get(k)!=v for k,v in observed.items()):out['state']='native_conflict'
   else:
    # Confirmation must be a native history event, not just a state label.
    h=c.execute("SELECT * FROM co_history WHERE entry_id=? AND json_extract(changes,'$.workflow.new')='confirmed' ORDER BY version DESC LIMIT 1",(rid,)).fetchone()
    if not h or h['actor']==record['author']:fail(409,'Нет независимого подтверждения карточки')
    if not source_is_current(c,o,h['stamp']):out['state']='native_conflict'
    else:out.update(state='native_applied',actual_verified=True,applied_version=h['version'],historical=not fresh or record['version']!=h['version'])
  elif record['workflow']=='returned':out['state']='native_returned'
  elif record['workflow']=='archived':out['state']='native_conflict'
 elif rs=='unchanged':
  if record['version']!=row.get('base_version') or record['workflow']!='confirmed':out['state']='native_conflict'
  else:out['actual_verified']=False
 if not fresh and out['state'] in {'pending_native','native_unchanged'}:out['state']='native_conflict'
 return out
def projection(c,u,l,o):
 h,state=latest(c,l);fresh=source_is_current(c,o);state=state|{'source_current':fresh}
 if not fresh:
  if state['state']=='native_applied' and state.get('actual_verified'):state['historical']=True
  elif state['state'] in {'pending_native','native_unchanged'}:state['state']='native_conflict'
 return {k:l[k] for k in ('id','observation_id','source_key','organization_id','observation_sha256','native_batch_id','native_row_id','created_at')}|state|{'version':h['version'],'checked_at':h['checked_at'],'local_only':True,'capabilities':{'refresh':True}}
def link_detail(c,u,id):
 l=raw_link(c,id);o,p=linked_proof(c,u,l)
 # Verify live native read as well, even when showing recorded history.
 if l['native_batch_id']:native_row(c,u,l,o)
 return projection(c,u,l,o)
def stage_native(c,u,id,d):
 x.exactly(d,{'version','sha256','reason'});reason=x.text(d['reason'])
 with atomic(c):
  o,p=proof_for(c,u,id)
  if x.integer(d['version'])!=o['version'] or d['sha256']!=o['sha256']:fail(409,'Версия или доказательство наблюдения изменилось')
  if o['state'] not in {'new_candidate','changed_candidate','unchanged'}:fail(409,'Наблюдение не готово к сверке')
  old=c.execute('SELECT id FROM p13_native_links WHERE observation_id=?',(id,)).fetchone()
  if old:return link_detail(c,u,old['id'])
  current_source(c,o)
  # Same evidence from a later observation is linked as information only rather
  # than another native proposal, but exact existing proposal remains visible.
  bid=rid=None
  if o['entity_type']=='contract' and o['source_key']=='eis':
   if u['role']!='kau':fail(403,'Нужен назначенный владелец КАУ')
   imp.review_scope(c,u,o['organization_id'])
   prior=c.execute("""SELECT l.id FROM p13_native_links l JOIN p13_observations z ON z.id=l.observation_id
       WHERE z.source_key=? AND z.organization_id=? AND z.external_id=? AND z.sha256=? AND z.observed_at<=? AND l.native_row_id IS NOT NULL
       ORDER BY z.observed_at DESC,l.id DESC LIMIT 1""",(o['source_key'],o['organization_id'],o['external_id'],o['sha256'],o['observed_at'])).fetchone()
   if o['state']!='unchanged' or not prior:
    source=native_source(c,o)
    payload=o['payload']|{'external_id':o['external_id']}
    coverage=f"Учебное наблюдение Part13 #{id}; {p['coverage']}; SHA-256 {p['package_sha256']}; паспорт {p['passport_hash']}; {reason[:300]}"
    code,res=imp.post(c,u,imp.BASE+'/manual',{'organization':o['organization_id'],'source':source,'observed_at':o['observed_at'],'coverage':coverage,'rows':[payload]})
    if code not in {200,201}:fail(code,'Нативная предварительная сверка не создана')
    bid=res['id']
    match=c.execute('SELECT id FROM import_rows8 WHERE batch_id=? AND line=1',(bid,)).fetchone()
    if not match:fail(409,'Нет нативной строки')
    rid=match['id']
    # Native staging may deduplicate old file content, but never silently attach
    # a package with a different source proof.
    br=c.execute('SELECT coverage FROM import_batches8 WHERE id=?',(bid,)).fetchone()
    if p['package_sha256'] not in br['coverage']:fail(409,'Существующая сверка имеет другое основание')
  data={'observation_id':id,'source_key':o['source_key'],'organization_id':o['organization_id'],'observation_version':o['version'],'observation_sha256':o['sha256'],'package_sha256':p['package_sha256'],'passport_hash':p['passport_hash'],'native_batch_id':bid,'native_row_id':rid,'actor':u['login'],'actor_role':u['role'],'reason':reason,'created_at':now()}
  fields=list(data);lid=c.execute('INSERT INTO p13_native_links('+','.join(fields)+',link_hash) VALUES('+','.join('?' for _ in range(len(fields)+1))+')',[*data.values(),x.hashobj(data)]).lastrowid
  l=raw_link(c,lid);save_history(c,u,l,native_snapshot(c,u,l,o),reason)
  return projection(c,u,l,o)
def refresh_native_status(c,u,id,d):
 x.exactly(d,{'version','reason'});reason=x.text(d['reason'])
 with atomic(c):
  l=raw_link(c,id);o,p=linked_proof(c,u,l);h,s=latest(c,l)
  if x.integer(d['version'])!=h['version']:fail(409,'Версия сверки изменилась')
  save_history(c,u,l,native_snapshot(c,u,l,o),reason,h['version'])
  return projection(c,u,l,o)
def observation_detail(c,u,id):
 o=x.observation(c,u,id)
 l=c.execute('SELECT id FROM p13_native_links WHERE observation_id=?',(id,)).fetchone()
 can_stage=not l and o['state'] in {'new_candidate','changed_candidate','unchanged'}
 if can_stage:
  try:
   current_source(c,o)
   if o['entity_type']=='contract':imp.review_scope(c,u,o['organization_id'])
  except Reject:can_stage=False
 return {'observation':o,'link':link_detail(c,u,l['id']) if l else None,'capabilities':{'stage':can_stage},'local_only':True}
def reconcile_counts(c,u,run_id):
 r=c.execute('SELECT * FROM p13_runs WHERE id=?',(x.integer(run_id),)).fetchone()
 if not r:fail(404,'Запуск недоступен')
 x.require(c,u,r['source_key'],r['organization_id'])
 # Technical-only users do not learn business record status by aggregate.
 if not x.allowed(c,u,r['source_key'],r['organization_id'],'review'):
  return {'run_id':run_id,'observation_counts':json.loads(r['counts']),'native_counts':None,'local_only':True}
 counts={k:0 for k in NATIVE_STATES};counts['not_linked']=0;counts['native_unavailable']=0
 for row in c.execute("""SELECT CASE WHEN ir.record_id IS NOT NULL AND (cm.organization IS NULL OR cm.organization<>o.organization_id) THEN 'native_unavailable' ELSE h.state END AS state,count(*) AS n FROM p13_observations o LEFT JOIN p13_native_links l ON l.observation_id=o.id
   LEFT JOIN p13_native_history h ON h.link_id=l.id AND h.version=(SELECT max(version) FROM p13_native_history WHERE link_id=l.id)
   LEFT JOIN import_rows8 ir ON ir.id=l.native_row_id AND ir.batch_id=l.native_batch_id LEFT JOIN co_meta cm ON cm.entry_id=ir.record_id
   WHERE o.run_id=? GROUP BY 1""",(run_id,)):
  counts[row['state'] or 'not_linked']=row['n']
 return {'run_id':run_id,'observation_counts':json.loads(r['counts']),'native_counts':counts,'native_counts_as':'last_verified_link_state','coverage':r['coverage'],'local_only':True}
def ours(path):return path==BASE or path.startswith(BASE+'/')
def get(c,u,path,q):
 try:
  m=re.fullmatch(BASE+r'/observations/(\d+)',path)
  if m:return 200,observation_detail(c,u,int(m[1]))
  m=re.fullmatch(BASE+r'/links/(\d+)',path)
  if m:return 200,link_detail(c,u,int(m[1]))
  m=re.fullmatch(BASE+r'/runs/(\d+)/reconcile',path)
  if m:return 200,reconcile_counts(c,u,int(m[1]))
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 try:
  m=re.fullmatch(BASE+r'/observations/(\d+)/stage',path)
  if m:return 200,stage_native(c,u,int(m[1]),d)
  m=re.fullmatch(BASE+r'/links/(\d+)/refresh',path)
  if m:return 200,refresh_native_status(c,u,int(m[1]),d)
  return 404,{'error':'Маршрут недоступен'}
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError):return 400,{'error':'Некорректный запрос'}
