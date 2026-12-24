"""Part 11: local immutable source staging and monthly reconciliation.

No remote bank/accounting calls, no payments or allocation. All writes are
scoped and versioned; only independent chief confirmation can create ledger
events, in a single transaction through the canonical ledger adapter.
"""
import base64,calendar,collections,csv,datetime as dt,hashlib,io,json,re,sqlite3
import app
from organization import Reject,fail,now,j
import finance11_ledger as l

BASE='/api/finance11'
MAX_ROWS=200
MAPPING_VERSION=1
COLS={'account_alias','bank_source','external_id','booking_date','direction','amount','currency','payer_ref','purpose','evidence_ref'}
REQUIRED={'account_alias','bank_source','booking_date','direction','amount','currency','purpose'}
ALIASES={k:k for k in COLS}|{'Счёт':'account_alias','Источник':'bank_source','Внешний ID':'external_id','Дата':'booking_date','Направление':'direction','Сумма':'amount','Валюта':'currency','Плательщик':'payer_ref','Назначение':'purpose','Основание':'evidence_ref'}
SOURCE_KINDS={'statement','accounting_copy','manual_document'}
IMPORT_STATES={'preview','submitted','returned','confirmed','rejected'}
REC_STATES={'draft','submitted','returned','operational','rejected','act_approved','superseded'}

def init():
 with app.connect() as c:init_schema(c)

def init_schema(c):
 c.executescript("""
 CREATE TABLE IF NOT EXISTS f11_imports(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 source_kind TEXT NOT NULL,format TEXT NOT NULL,source_ref TEXT NOT NULL,source_version INTEGER NOT NULL,
 observed_at TEXT NOT NULL,period_start TEXT NOT NULL,period_end TEXT NOT NULL,coverage TEXT NOT NULL,
 sha256 TEXT NOT NULL,dedupe_key TEXT NOT NULL,manual_raw BLOB,evidence_id INTEGER NOT NULL REFERENCES f11_evidence(id),
 mapping TEXT NOT NULL,mapping_version INTEGER NOT NULL,delimiter TEXT,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'preview',version INTEGER NOT NULL DEFAULT 1,
 reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,
 UNIQUE(account_id,source_kind,source_ref,source_version),UNIQUE(account_id,source_kind,dedupe_key));
 CREATE INDEX IF NOT EXISTS f11_import_account ON f11_imports(account_id,state,id);
 CREATE TABLE IF NOT EXISTS f11_import_rows(
 id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES f11_imports(id),
 line INTEGER NOT NULL,raw TEXT NOT NULL,normalized TEXT,state TEXT NOT NULL,diagnostic TEXT,
 duplicate_event_id INTEGER REFERENCES f11_events(id),duplicate_line INTEGER,
 selected INTEGER NOT NULL DEFAULT 0,exclusion_reason TEXT,duplicate_reason TEXT,
 result TEXT,proposal_id INTEGER REFERENCES f11_proposals(id),event_ids TEXT NOT NULL DEFAULT '[]',
 UNIQUE(batch_id,line));
 CREATE INDEX IF NOT EXISTS f11_import_row_batch ON f11_import_rows(batch_id,id);
 CREATE INDEX IF NOT EXISTS f11_import_book_identity ON f11_import_rows(json_extract(normalized,'$.bank_source'),json_extract(normalized,'$.external_id'),batch_id)
 WHERE result IN ('confirmed','duplicate') AND duplicate_line IS NULL;

 CREATE TABLE IF NOT EXISTS f11_import_history(
 id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES f11_imports(id),
 version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
 reason TEXT NOT NULL,stamp TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(batch_id,version));
 CREATE TABLE IF NOT EXISTS f11_reconciliations(
 id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 period TEXT NOT NULL,revision INTEGER NOT NULL,corrects_id INTEGER REFERENCES f11_reconciliations(id),
 snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,inputs TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'draft',version INTEGER NOT NULL DEFAULT 1,
 reviewer TEXT,reviewer_person TEXT,review_reason TEXT,reviewed_at TEXT,
 chair TEXT,chair_person TEXT,chair_reason TEXT,chair_at TEXT,
 UNIQUE(account_id,period,revision));
 CREATE INDEX IF NOT EXISTS f11_rec_account ON f11_reconciliations(account_id,state,id);
 CREATE INDEX IF NOT EXISTS f11_rec_period ON f11_reconciliations(account_id,period,revision);
 CREATE TABLE IF NOT EXISTS f11_reconciliation_history(
 id INTEGER PRIMARY KEY,reconciliation_id INTEGER NOT NULL REFERENCES f11_reconciliations(id),
 version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,
 reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(reconciliation_id,version));
 CREATE TABLE IF NOT EXISTS f11_fund_acts(
 id INTEGER PRIMARY KEY,fund TEXT NOT NULL CHECK(fund IN ('VV','ODO')),period TEXT NOT NULL,revision INTEGER NOT NULL,
 corrects_id INTEGER REFERENCES f11_fund_acts(id),snapshot TEXT NOT NULL,snapshot_hash TEXT NOT NULL,
 actor TEXT NOT NULL,actor_role TEXT NOT NULL,actor_person TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'pending',version INTEGER NOT NULL DEFAULT 1,
 chair TEXT,chair_person TEXT,chair_reason TEXT,chair_at TEXT,UNIQUE(fund,period,revision));
 CREATE INDEX IF NOT EXISTS f11_fund_act_period ON f11_fund_acts(fund,period,revision);
 CREATE TABLE IF NOT EXISTS f11_fund_act_accounts(
 act_id INTEGER NOT NULL REFERENCES f11_fund_acts(id),account_id INTEGER NOT NULL REFERENCES f11_accounts(id),
 reconciliation_id INTEGER NOT NULL REFERENCES f11_reconciliations(id),snapshot_hash TEXT NOT NULL,
 PRIMARY KEY(act_id,account_id),UNIQUE(act_id,reconciliation_id));
 CREATE INDEX IF NOT EXISTS f11_fund_act_account_lookup ON f11_fund_act_accounts(account_id,act_id);
 CREATE TABLE IF NOT EXISTS f11_fund_act_history(
 id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES f11_fund_acts(id),version INTEGER NOT NULL,
 action TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(act_id,version));

 """)
 for table in ('f11_import_history','f11_reconciliation_history','f11_fund_act_accounts','f11_fund_act_history'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance history'); END")
 for table in ('f11_imports','f11_import_rows','f11_reconciliations','f11_fund_acts'):
  c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT,'Immutable finance source'); END")
 c.executescript("""
 CREATE TRIGGER IF NOT EXISTS f11_import_metadata_fixed BEFORE UPDATE ON f11_imports
 WHEN NEW.account_id IS NOT OLD.account_id OR NEW.source_kind IS NOT OLD.source_kind OR NEW.format IS NOT OLD.format
 OR NEW.source_ref IS NOT OLD.source_ref OR NEW.source_version IS NOT OLD.source_version
 OR NEW.observed_at IS NOT OLD.observed_at OR NEW.period_start IS NOT OLD.period_start OR NEW.period_end IS NOT OLD.period_end
 OR NEW.coverage IS NOT OLD.coverage OR NEW.sha256 IS NOT OLD.sha256 OR NEW.dedupe_key IS NOT OLD.dedupe_key OR NEW.manual_raw IS NOT OLD.manual_raw OR NEW.evidence_id IS NOT OLD.evidence_id
 OR NEW.mapping IS NOT OLD.mapping OR NEW.mapping_version IS NOT OLD.mapping_version OR NEW.delimiter IS NOT OLD.delimiter
 OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.created_at IS NOT OLD.created_at OR OLD.state IN ('confirmed','rejected') OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable finance import'); END;
 CREATE TRIGGER IF NOT EXISTS f11_import_rows_fixed BEFORE UPDATE ON f11_import_rows
 WHEN NEW.batch_id IS NOT OLD.batch_id OR NEW.line IS NOT OLD.line OR NEW.raw IS NOT OLD.raw
 OR NEW.normalized IS NOT OLD.normalized OR NEW.state IS NOT OLD.state OR NEW.diagnostic IS NOT OLD.diagnostic
 OR NEW.duplicate_event_id IS NOT OLD.duplicate_event_id OR NEW.duplicate_line IS NOT OLD.duplicate_line
 OR EXISTS(SELECT 1 FROM f11_imports WHERE id=OLD.batch_id AND state IN ('confirmed','rejected'))
 BEGIN SELECT RAISE(ABORT,'Immutable finance source row'); END;
 CREATE TRIGGER IF NOT EXISTS f11_rec_snapshot_fixed BEFORE UPDATE ON f11_reconciliations
 WHEN NEW.account_id IS NOT OLD.account_id OR NEW.period IS NOT OLD.period OR NEW.revision IS NOT OLD.revision
 OR NEW.corrects_id IS NOT OLD.corrects_id OR NEW.snapshot IS NOT OLD.snapshot OR NEW.snapshot_hash IS NOT OLD.snapshot_hash
 OR NEW.inputs IS NOT OLD.inputs OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role
 OR NEW.actor_person IS NOT OLD.actor_person OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at
 OR OLD.state IN ('act_approved','returned','rejected','superseded') OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable reconciliation snapshot'); END;
 CREATE TRIGGER IF NOT EXISTS f11_fund_act_snapshot_fixed BEFORE UPDATE ON f11_fund_acts
 WHEN NEW.fund IS NOT OLD.fund OR NEW.period IS NOT OLD.period OR NEW.revision IS NOT OLD.revision
 OR NEW.corrects_id IS NOT OLD.corrects_id OR NEW.snapshot IS NOT OLD.snapshot OR NEW.snapshot_hash IS NOT OLD.snapshot_hash
 OR NEW.actor IS NOT OLD.actor OR NEW.actor_role IS NOT OLD.actor_role OR NEW.actor_person IS NOT OLD.actor_person
 OR NEW.reason IS NOT OLD.reason OR NEW.created_at IS NOT OLD.created_at OR OLD.state<>'pending' OR NEW.version<>OLD.version+1
 BEGIN SELECT RAISE(ABORT,'Immutable fund act snapshot'); END;

 """)

def decode_content(value):
 if not isinstance(value,str) or len(value)>(l.MAX_FILE+2)//3*4:raise ValueError('Размер локального файла')
 try:raw=base64.b64decode(value,validate=True)
 except (ValueError,TypeError):raise ValueError('Формат локального файла') from None
 if not raw or len(raw)>l.MAX_FILE:raise ValueError('Размер локального файла')
 return raw

def strict_object(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise ValueError('Повторяющийся ключ JSON')
  d[k]=v
 return d

def parse_upload(fmt,raw,delimiter=None,mapping=None):
 """No guesses: only canonical columns or explicitly chosen known aliases."""
 if fmt not in {'csv','json','manual'}:raise ValueError('Формат источника')
 try:text=raw.decode('utf-8-sig')
 except UnicodeDecodeError:raise ValueError('Только UTF-8/UTF-8 BOM') from None
 if '\x00' in text:raise ValueError('Недопустимый символ файла')
 if mapping is not None and (not isinstance(mapping,dict) or any(k not in ALIASES or ALIASES[k]!=v for k,v in mapping.items()) or len(set(mapping.values()))!=len(mapping)):raise ValueError('Недопустимое сопоставление колонок')
 def transform(d):
  if not isinstance(d,dict):return None
  use=mapping or {k:k for k in d}
  if set(d)-set(use) or set(use.values())-COLS:raise ValueError('Неизвестный заголовок; укажите версию сопоставления')
  return {use[k]:v for k,v in d.items()}
 if fmt=='csv':
  if delimiter not in {',',';','\t'}:raise ValueError('Выберите разделитель CSV')
  try:
   reader=csv.reader(io.StringIO(text,newline=''),delimiter=delimiter,strict=True);head=next(reader,None)
   if not head or len(head)!=len(set(head)) or not REQUIRED<=set(transform(dict.fromkeys(head)).keys()):raise ValueError('Некорректный набор заголовков CSV')
   out=[]
   for line,values in enumerate(reader,2):
    if len(out)>=MAX_ROWS:raise ValueError('Слишком много строк файла')
    if not values:continue
    if len(values)!=len(head):out.append((line,{'_invalid':'Число колонок не соответствует заголовку'}));continue
    out.append((line,transform(dict(zip(head,values)))))
  except csv.Error:raise ValueError('Некорректный CSV') from None
 else:
  if delimiter is not None:raise ValueError('Разделитель допустим только для CSV')
  try:doc=json.loads(text,object_pairs_hook=strict_object,parse_float=lambda token:{'_invalid_decimal_token':token},parse_constant=lambda v:(_ for _ in ()).throw(ValueError('Недопустимая константа JSON')))
  except (json.JSONDecodeError,RecursionError):raise ValueError('Некорректный JSON') from None
  if not isinstance(doc,dict) or set(doc)!={'schema_version','rows'} or type(doc['schema_version']) is not int or doc['schema_version']!=1 or not isinstance(doc['rows'],list):raise ValueError('JSON schema_version=1 и список rows')
  if len(doc['rows'])>MAX_ROWS or fmt=='manual' and len(doc['rows'])!=1:raise ValueError('Недопустимое число строк файла')
  out=[(i,transform(r) if isinstance(r,dict) else {'_invalid':'Строка не является объектом'}) for i,r in enumerate(doc['rows'],1)]
 return out

def norm_row(raw,alias,start,end):
 if '_invalid' in raw:raise ValueError(raw['_invalid'])
 if not REQUIRED<=set(raw):raise ValueError('Нет обязательных полей')
 if raw['account_alias']!=alias:fail(404,'Счёт источника недоступен')
 d=l.observed_day(raw['booking_date'])
 if not start<=d<=end:raise ValueError('Дата вне периода источника')
 if raw['direction'] not in {'credit','debit'} or raw['currency']!='RUB':raise ValueError('Допустимы credit/debit и RUB')
 return {'booking_date':d,'direction':raw['direction'],'amount':l.money(l.cents(raw['amount'])),'bank_source':l.normalized_source(raw['bank_source']),
  'external_id':l.txt(raw.get('external_id'),'внешний ключ',150,True),'payer_ref':l.txt(raw.get('payer_ref'),'плательщик',200,True),'purpose':l.txt(raw['purpose'],'назначение',1000)}

def signature(p):
 return tuple(p.get(k) for k in ('booking_date','direction','amount','bank_source','payer_ref','purpose'))
def business_key(p):
 return ('external',p['bank_source'],p['external_id']) if p.get('external_id') else ('fingerprint',)+signature(p)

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
    p=norm_row(r,account['alias'],start,end);q['normalized']=p;groups[business_key(p)].append(q)
    if kind=='accounting_copy':q['state']='new'
    else:
     duplicate=l.duplicate_status(c,u,id,p|{'evidence_id':proof['id']});q['state']={'exact':'duplicate','new':'new','candidate':'candidate','conflict':'conflict'}[duplicate['state']];q['duplicate_event_id']=duplicate.get('event_id')
     if q['state']!='new':q['diagnostic']={'duplicate':'Точное совпадение подтверждённого факта','candidate':'Возможный дубль без достаточного устойчивого ключа','conflict':'Ключ совпадает, факты различаются'}[q['state']]
   except (ValueError,TypeError) as e:q['diagnostic']=str(e);q['normalized']=None
   prepared.append(q)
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

def month(period):
 if not isinstance(period,str) or not re.fullmatch(r'\d{4}-\d{2}',period):raise ValueError('Период YYYY-MM')
 first=dt.date.fromisoformat(period+'-01');last=first.replace(day=calendar.monthrange(first.year,first.month)[1])
 if first.isoformat()>l.today():raise ValueError('Будущий период')
 return first.isoformat(),last.isoformat()

def cents_or_none(v):
 return None if v is None or v=='' else l.cents(v,allow_zero=True)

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

def source_match(bank,book):
 b=collections.defaultdict(list);a=collections.defaultdict(list)
 for r in bank:b[business_key(r['normalized'])].append(r)
 for r in book:a[business_key(r['normalized'])].append(r)
 matches=[];differences=[]
 for key in sorted(set(b)|set(a),key=repr):
  x=b.get(key,[]);y=a.get(key,[])
  rec={'bank_rows':[r['id'] for r in x],'accounting_rows':[r['id'] for r in y]}
  if not x:differences.append({'type':'missing_bank'}|rec)
  elif not y:differences.append({'type':'missing_accounting'}|rec)
  elif len(x)!=1 or len(y)!=1:differences.append({'type':'ambiguous'}|rec)
  elif signature(x[0]['normalized'])!=signature(y[0]['normalized']):differences.append({'type':'fact_conflict'}|rec)
  else:matches.append(rec)
 return matches,differences

def book_key_conflicts(c,account,bank_rows):
 # Stable source identity is account + bank_source + external_id, irrespective
 # of a contradictory copy's booking date or declared period. For records
 # without a key, match only the exact date/fingerprint. Query once for the
 # bounded source batch rather than one query per row.
 if not bank_rows:return []
 wanted=[{'row_id':r['id'],**r['normalized']} for r in bank_rows]
 sql="""WITH w AS (SELECT value p FROM json_each(?))
 SELECT json_extract(w.p,'$.row_id') row_id,COUNT(q.id) copies FROM w
 JOIN f11_import_rows q ON json_extract(q.normalized,'$.bank_source')=json_extract(w.p,'$.bank_source')
 AND ((json_extract(w.p,'$.external_id') IS NOT NULL AND json_extract(q.normalized,'$.external_id')=json_extract(w.p,'$.external_id'))
 OR (json_extract(w.p,'$.external_id') IS NULL AND json_extract(q.normalized,'$.external_id') IS NULL
 AND json_extract(q.normalized,'$.booking_date')=json_extract(w.p,'$.booking_date')
 AND json_extract(q.normalized,'$.direction')=json_extract(w.p,'$.direction')
 AND json_extract(q.normalized,'$.amount')=json_extract(w.p,'$.amount')
 AND json_extract(q.normalized,'$.payer_ref') IS json_extract(w.p,'$.payer_ref')
 AND json_extract(q.normalized,'$.purpose')=json_extract(w.p,'$.purpose')))
 JOIN f11_imports b ON b.id=q.batch_id
 WHERE b.account_id=? AND b.source_kind='accounting_copy' AND b.state='confirmed'
 AND q.result IN ('confirmed','duplicate') AND q.duplicate_line IS NULL
 AND NOT EXISTS(SELECT 1 FROM f11_imports n WHERE n.account_id=b.account_id AND n.source_kind=b.source_kind AND n.source_ref=b.source_ref AND n.source_version>b.source_version AND n.state='confirmed')
 GROUP BY json_extract(w.p,'$.row_id') HAVING COUNT(q.id)>1 ORDER BY row_id"""
 return [r['row_id'] for r in c.execute(sql,(j(wanted),account))]

def proof_for(c,account,id,kind,end):
 if id is None:return None
 p=l.verify_evidence(c,account,id,end)
 if p['source_kind']!=kind:fail(409,'Тип доказательства баланса не соответствует стороне сверки')
 return {k:p[k] for k in ('id','source_kind','source_version','observed_at','sha256')}

def snapshot(c,u,inputs):
 account=inputs['account_id'];l.require_account(c,u,account,'business')
 start,end=month(inputs['period'])
 bank,bank_rows=source_for(c,u,account,inputs.get('bank_import_id'),'statement',start,end)
 book,book_rows=source_for(c,u,account,inputs.get('accounting_import_id'),'accounting_copy',start,end)
 bank_proof=proof_for(c,account,inputs.get('bank_evidence_id'),'statement',end)
 book_proof=proof_for(c,account,inputs.get('accounting_evidence_id'),'accounting_copy',end)
 prior=(dt.date.fromisoformat(start)-dt.timedelta(days=1)).isoformat()
 before=l.account_balance(c,u,account,prior);after=l.account_balance(c,u,account,end)
 ledger_open=before['ledger_balance_cents'];ledger_close=after['ledger_balance_cents']
 # Query one date-bounded immutable event set. Include history before the
 # period in the digest so a late/reversed opening invalidates a proposed act.
 events=l.events_for(c,u,account,end=end)
 facts=[{k:e.get(k) for k in ('id','kind','account_id','booking_date','direction','amount_cents','fingerprint','evidence_id','reverses_id','replaces_id','transfer_id')} for e in events]
 within=[e for e in l.effective_events_for(c,u,account,start=start,end=end) if e['kind']=='movement']
 actual={e['id'] for e in within};claimed={id for q in bank_rows for id in q['event_ids']}
 matched,diff=source_match(bank_rows,book_rows)
 conflicting=book_key_conflicts(c,account,bank_rows)
 if conflicting:diff.append({'type':'accounting_key_conflict','bank_rows':conflicting})
 if bank is not None:
  if actual-claimed:diff.append({'type':'ledger_without_bank_row','event_ids':sorted(actual-claimed)})
  if claimed-actual:diff.append({'type':'bank_without_current_ledger_row','event_ids':sorted(claimed-actual)})
 bo=cents_or_none(inputs.get('bank_opening'));ao=cents_or_none(inputs.get('accounting_opening'));bc=cents_or_none(inputs.get('bank_closing'));ac=cents_or_none(inputs.get('accounting_closing'))
 known=all(x is not None for x in (bo,ao,bc,ac,ledger_open,ledger_close,bank,book,bank_proof,book_proof))
 coverage='unknown' if not known or inputs['coverage']=='unknown' else 'full' if inputs['coverage']=='full' and bank['coverage']==book['coverage']=='full' else 'partial'
 for key,vals in [('opening_balance_mismatch',(ledger_open,bo,ao)),('closing_balance_mismatch',(ledger_close,bc,ac))]:
  if all(v is not None for v in vals) and len(set(vals))!=1:diff.append({'type':key})
 if bo is not None and bc is not None and bank is not None:
  net=sum(l.cents(q['normalized']['amount'])*(1 if q['normalized']['direction']=='credit' else -1) for q in bank_rows)
  if bo+net!=bc:diff.append({'type':'bank_opening_movements_closing_mismatch'})
 if ao is not None and ac is not None and book is not None:
  net=sum(l.cents(q['normalized']['amount'])*(1 if q['normalized']['direction']=='credit' else -1) for q in book_rows)
  if ao+net!=ac:diff.append({'type':'accounting_opening_movements_closing_mismatch'})
 if coverage!='full':diff.append({'type':'coverage_'+coverage})
 result='discrepancy' if any(not x['type'].startswith('coverage_') for x in diff) else 'unknown' if coverage!='full' else 'reconciled'
 return {'period':inputs['period'],'period_start':start,'period_end':end,'coverage':coverage,'result':result,'bank_source':bank,'accounting_source':book,'bank_balance_proof':bank_proof,'accounting_balance_proof':book_proof,
  'ledger_opening_cents':ledger_open,'ledger_balance_cents':ledger_close,'bank_opening_cents':bo,'accounting_opening_cents':ao,'bank_closing_cents':bc,'accounting_closing_cents':ac,
  'matches':matched,'differences':diff,'ledger_event_ids':sorted(actual),'ledger_snapshot_hash':hashlib.sha256(j(facts).encode()).hexdigest(),
  'resolution':{'reason':inputs.get('discrepancy_reason'),'responsible_login':inputs.get('responsible_login'),'due_at':inputs.get('due_at')}}

def raw_rec(c,id):
 r=c.execute('SELECT * FROM f11_reconciliations WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Протокол недоступен')
 r=dict(r);r['snapshot']=json.loads(r['snapshot']);r['inputs']=json.loads(r['inputs']);return r

def latest_rec(c,r):
 return not c.execute('SELECT 1 FROM f11_reconciliations WHERE account_id=? AND period=? AND revision>?',(r['account_id'],r['period'],r['revision'])).fetchone()
def scoped_rec(c,u,id,operation='business'):
 owner=c.execute('SELECT account_id FROM f11_reconciliations WHERE id=?',(l.ident(id),)).fetchone()
 if not owner:fail(404,'Протокол недоступен')
 l.require_account(c,u,owner['account_id'],operation);return raw_rec(c,id)
def rec_caps(c,u,r):
 id=r['account_id'];author=u['login']==r['actor'] and u['role']==r['actor_role'] and l.authorize(c,u,id,'reconcile') and same_author(c,u,r)
 review=l.authorize(c,u,id,'review_reconciliation') and independent(c,u,r)
 chair=l.authorize(c,u,id,'approve_act') and independent(c,u,r) and u['login']!=r['reviewer'] and l.person(c,u)!=r['reviewer_person']
 fund=l.require_account(c,u,id,'read')['fund']
 return {'submit':author and r['state']=='draft','confirm':review and r['state']=='submitted','return':review and r['state']=='submitted','reject':review and r['state']=='submitted',
  'approve_act':chair and fund in {'VV','ODO'} and r['state']=='operational' and r['snapshot']['result']=='reconciled' and latest_rec(c,r)}

def reconciliation_detail(c,u,id):
 r=scoped_rec(c,u,id,'read')
 if u['role']=='uit':return {k:r[k] for k in ('id','account_id','period','revision','version','state','created_at')}
 l.require_account(c,u,r['account_id'],'business')
 out={k:v for k,v in r.items() if k not in {'actor_person','reviewer_person','chair_person'}}
 out['history']=[dict(x) for x in c.execute('SELECT * FROM f11_reconciliation_history WHERE reconciliation_id=? ORDER BY version',(id,))]
 out['is_current_revision']=latest_rec(c,r);out['capabilities']=rec_caps(c,u,r);out['act_eligible']=r['snapshot']['result']=='reconciled' and l.require_account(c,u,r['account_id'])['fund'] in {'VV','ODO'}
 return out

def rec_history(c,id,version,u,action,reason):
 c.execute('INSERT INTO f11_reconciliation_history(reconciliation_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(id,version,action,u['login'],u['role'],reason,now()))

def create_reconciliation(c,u,d):
 l.exact(d,{'account_id','period','coverage','bank_closing','accounting_closing','bank_evidence_id','accounting_evidence_id','bank_import_id','accounting_import_id','reason'},
  {'bank_opening','accounting_opening','corrects_id','discrepancy_reason','responsible_login','due_at'})
 account=l.require_account(c,u,d['account_id'],'reconcile');id=account['id'];pk=l.person(c,u)
 start,end=month(d['period'])
 if end>l.today():fail(409,'Месячный протокол формируется за завершённый период')
 if d['coverage'] not in {'full','partial','unknown'}:raise ValueError('Охват сверки')
 reason=l.txt(d['reason'],'основание',2000);inputs={k:v for k,v in d.items() if k not in {'reason','corrects_id'}}
 for k in ('bank_opening','accounting_opening','bank_closing','accounting_closing'):
  v=cents_or_none(d.get(k));inputs[k]=l.money(v) if v is not None else None
 for k in ('bank_import_id','accounting_import_id','bank_evidence_id','accounting_evidence_id'):
  if inputs[k] is not None:l.ident(inputs[k])
 if d.get('discrepancy_reason') is not None:inputs['discrepancy_reason']=l.txt(d['discrepancy_reason'],'причина расхождения',2000)
 if d.get('responsible_login') is not None:
  responsible=l.txt(d['responsible_login'],'ответственный',100)
  if not l.authorize(c,{'login':responsible,'role':'finance_operator'},id,'reconcile'):fail(404,'Ответственный недоступен')
  inputs['responsible_login']=responsible
 if d.get('due_at') is not None:inputs['due_at']=l.day(d['due_at'])
 with l.atomic(c,'f11_reconciliation_create'):
  old=c.execute('SELECT id,state,revision FROM f11_reconciliations WHERE account_id=? AND period=? ORDER BY revision DESC LIMIT 1',(id,d['period'])).fetchone()
  corrects=d.get('corrects_id')
  if old:
   if type(corrects) is not int or old['id']!=corrects or old['state'] not in {'draft','operational','act_approved','returned','rejected'}:fail(409,'Нужна новая версия с явной ссылкой на предыдущий протокол')
   if old['state']=='draft':
    prev=scoped_rec(c,u,corrects,'reconcile')
    if not same_author(c,u,prev):fail(403,'Только автор может заменить свой черновик')
    if c.execute("UPDATE f11_reconciliations SET state='superseded',version=version+1 WHERE id=? AND version=? AND state='draft'",(corrects,prev['version'])).rowcount!=1:fail(409,'Версия черновика изменилась')
    rec_history(c,corrects,prev['version']+1,u,'supersede',reason)
   revision=old['revision']+1
  else:
   if corrects is not None:fail(404,'Предыдущий протокол недоступен')
   revision=1
  snap=snapshot(c,u,inputs);digest=hashlib.sha256(j(snap).encode()).hexdigest()
  aid=c.execute('INSERT INTO f11_reconciliations(account_id,period,revision,corrects_id,snapshot,snapshot_hash,inputs,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(id,d['period'],revision,corrects,j(snap),digest,j(inputs),u['login'],u['role'],pk,reason,now())).lastrowid
  rec_history(c,aid,1,u,'create',reason)
 return reconciliation_detail(c,u,aid)

def fresh_snapshot(c,u,r):
 snap=snapshot(c,u,r['inputs'])
 return hashlib.sha256(j(snap).encode()).hexdigest()==r['snapshot_hash']

def reconciliation_action(c,u,id,d):
 l.exact(d,{'version','action','reason'});version=l.ident(d['version']);action=d['action'];reason=l.txt(d['reason'],'основание',2000)
 if action not in {'submit','confirm','return','reject','approve_act'}:raise ValueError('Действие протокола')
 with l.atomic(c,'f11_reconciliation_action'):
  op={'submit':'reconcile','approve_act':'approve_act'}.get(action,'review_reconciliation');r=scoped_rec(c,u,id,op);account=r['account_id'];a=l.require_account(c,u,account,op)
  if r['version']!=version:fail(409,'Версия протокола изменилась')
  if action=='submit':
   if not same_author(c,u,r):fail(403,'Только автор с действующим назначением')
   if r['state']!='draft':fail(409,'Протокол уже представлен')
   if r['snapshot']['result']!='reconciled':
    res=r['snapshot']['resolution']
    if not all(res.values()):fail(409,'Для расхождений укажите причину, ответственного и срок')
    if not l.authorize(c,{'login':res['responsible_login'],'role':'finance_operator'},account,'reconcile'):fail(409,'Назначение ответственного больше не действует')
   if not fresh_snapshot(c,u,r):fail(409,'Исходные подтверждённые факты изменились; нужна новая версия сверки')
   state='submitted';sql='state=?,version=version+1';args=[state]
  elif action=='approve_act':
   if not independent(c,u,r) or u['login']==r['reviewer'] or l.person(c,u)==r['reviewer_person']:fail(403,'Требуется отдельная личность председателя')
   if a['fund'] not in {'VV','ODO'} or r['state']!='operational' or r['snapshot']['result']!='reconciled' or not latest_rec(c,r):fail(409,'Нет полного согласованного протокола фонда для утверждения акта')
   reviewer={'login':r['reviewer'],'role':'finance_chief'}
   if not l.authorize(c,reviewer,account,'review_reconciliation') or l.person(c,reviewer)!=r['reviewer_person']:fail(409,'Назначение независимого проверяющего больше не действует')
   if not fresh_snapshot(c,u,r):fail(409,'Исходные факты изменились; создайте корректирующий протокол')
   state='act_approved';sql='state=?,version=version+1,chair=?,chair_person=?,chair_reason=?,chair_at=?';args=[state,u['login'],l.person(c,u),reason,now()]
  else:
   if not independent(c,u,r):fail(403,'Нужна независимая личность')
   if r['state']!='submitted':fail(409,'Протокол уже рассмотрен')
   if action=='confirm':
    author={'login':r['actor'],'role':r['actor_role']}
    if not l.authorize(c,author,account,'reconcile') or l.person(c,author)!=r['actor_person']:fail(409,'Назначение автора больше не действует')
    if r['snapshot']['result']!='reconciled' and not l.authorize(c,{'login':r['snapshot']['resolution']['responsible_login'],'role':'finance_operator'},account,'reconcile'):fail(409,'Назначение ответственного больше не действует')
    if not fresh_snapshot(c,u,r):fail(409,'Исходные факты изменились; верните протокол на новую версию')
   state={'confirm':'operational','return':'returned','reject':'rejected'}[action];sql='state=?,version=version+1,reviewer=?,reviewer_person=?,review_reason=?,reviewed_at=?';args=[state,u['login'],l.person(c,u),reason,now()]
  if c.execute('UPDATE f11_reconciliations SET '+sql+' WHERE id=? AND version=?',(*args,id,version)).rowcount!=1:fail(409,'Версия протокола изменилась')
  rec_history(c,id,version+1,u,action,reason)
 return reconciliation_detail(c,u,id)


def fund_accounts(c,fund):
 if fund not in {'VV','ODO'}:raise ValueError('Сводный месячный акт только по отдельному КФ')
 ids={r['id'] for r in c.execute('SELECT id FROM f11_accounts WHERE fund=?',(fund,))}
 if not ids:fail(404,'Фонд недоступен')
 if len(ids)>100:fail(409,'Слишком много счетов для одного учебного акта')
 return ids

def fund_snapshot(c,u,fund,period,reconciliation_ids,operation,require_live_review=True):
 expected=fund_accounts(c,fund)
 if not expected<=set(l.scope_accounts(c,u,'read')):fail(404,'Фонд недоступен в полном объёме')
 if not expected<=set(l.scope_accounts(c,u,operation)):fail(403,'Нет полномочий по всем счетам фонда')
 if not isinstance(reconciliation_ids,list) or len(reconciliation_ids)>100 or any(type(v) is not int for v in reconciliation_ids) or len(set(reconciliation_ids))!=len(reconciliation_ids):raise ValueError('Список протоколов')
 seen=set();sides=[];sums=[];identities=[]
 for id in reconciliation_ids:
  r=scoped_rec(c,u,id,'business')
  if r['account_id'] not in expected:fail(404,'Протокол фонда недоступен')
  if r['account_id'] in seen or r['period']!=period or r['state'] not in {'operational','act_approved'} or r['snapshot']['coverage']!='full' or r['snapshot']['result']!='reconciled' or not latest_rec(c,r):fail(409,'Требуются актуальные полные независимые сверки одного периода')
  reviewer={'login':r['reviewer'],'role':'finance_chief'}
  if require_live_review and (not l.authorize(c,reviewer,r['account_id'],'review_reconciliation') or l.person(c,reviewer)!=r['reviewer_person']):fail(409,'Назначение операционного проверяющего больше не действует')
  if not fresh_snapshot(c,u,r):fail(409,'Исходные подтверждённые факты изменились; нужна корректирующая сверка')
  cents=r['snapshot']['ledger_balance_cents']
  if type(cents) is not int:fail(409,'Нет подтверждённого остатка')
  seen.add(r['account_id']);sums.append(cents);identities.append((r['actor'],r['actor_person'],r['reviewer'],r['reviewer_person']))
  sides.append({'account_id':r['account_id'],'reconciliation_id':r['id'],'reconciliation_revision':r['revision'],'snapshot_hash':r['snapshot_hash'],'cash_balance_cents':cents})
 if seen!=expected:fail(409,'Не представлены все актуальные сверки фонда')
 total=sum(sums)
 if abs(total)>2**53-1:fail(409,'Сумма превышает допустимую точность представления')
 return {'fund':fund,'period':period,'coverage':'full','accounts':sorted(sides,key=lambda x:x['account_id']),'cash_balance_cents':total,'measure':'Подтверждённый денежный остаток счетов фонда, не нормативный размер КФ'},identities

def raw_fund_act(c,id):
 r=c.execute('SELECT * FROM f11_fund_acts WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Сводный акт недоступен')
 r=dict(r);r['snapshot']=json.loads(r['snapshot']);return r

def linked_accounts(c,id):
 return {r['account_id'] for r in c.execute('SELECT account_id FROM f11_fund_act_accounts WHERE act_id=?',(id,))}

def fund_act_detail(c,u,id):
 ids=linked_accounts(c,l.ident(id))
 if not ids or not ids<=set(l.scope_accounts(c,u,'read')):fail(404,'Сводный акт недоступен')
 r=raw_fund_act(c,id)
 if u['role']=='uit':return {k:r[k] for k in ('id','period','revision','version','state','created_at')}
 if not ids<=set(l.scope_accounts(c,u,'business')):fail(404,'Сводный акт недоступен')
 out={k:v for k,v in r.items() if k not in {'actor_person','chair_person'}}
 out['history']=[dict(x) for x in c.execute('SELECT * FROM f11_fund_act_history WHERE act_id=? ORDER BY version',(id,))]
 chair=ids<=set(l.scope_accounts(c,u,'approve_act')) and u['login']!=r['actor'] and l.person(c,u)!=r['actor_person']
 if chair:
  pk=l.person(c,u)
  chair=not c.execute("""SELECT 1 FROM f11_fund_act_accounts a JOIN f11_reconciliations r ON r.id=a.reconciliation_id
   WHERE a.act_id=? AND (r.actor=? OR r.reviewer=? OR r.actor_person=? OR r.reviewer_person=?)""",(id,u['login'],u['login'],pk,pk)).fetchone()
 # The approved historical act remains immutable. Show separately whether
 # all constituent account snapshots are still current, including new copies
 # under other source references. Prior approval is never rewritten.
 newer=c.execute('SELECT 1 FROM f11_fund_acts WHERE fund=? AND period=? AND revision>?',(r['fund'],r['period'],r['revision'])).fetchone()
 validity='superseded' if newer else 'historical' if r['state'] in {'returned','rejected'} else 'unknown'
 if not newer and r['state'] in {'pending','act_approved'}:
  try:
   snap,_=fund_snapshot(c,u,r['fund'],r['period'],[a['reconciliation_id'] for a in r['snapshot']['accounts']],'business',require_live_review=False)
   validity='current' if hashlib.sha256(j(snap).encode()).hexdigest()==r['snapshot_hash'] else 'stale'
  except Reject as e:validity='unknown' if e.status in {403,404} else 'stale'
 out['current_validity']=validity
 out['capabilities']={k:bool(chair and r['state']=='pending' and (k!='approve_act' or validity=='current')) for k in ('approve_act','return','reject')};out['act_kind']='fund'
 return out

def create_fund_act(c,u,d):
 l.exact(d,{'fund','period','reconciliation_ids','reason'},{'corrects_id'});fund=d['fund'];period=d['period'];start,end=month(period);reason=l.txt(d['reason'],'основание',2000)
 if end>l.today():fail(409,'Сводный акт только за завершённый период')
 with l.atomic(c,'f11_fund_act_create'):
  snap,_=fund_snapshot(c,u,fund,period,d['reconciliation_ids'],'review_reconciliation')
  pk=l.person(c,u);old=c.execute('SELECT id,state,revision FROM f11_fund_acts WHERE fund=? AND period=? ORDER BY revision DESC LIMIT 1',(fund,period)).fetchone();corrects=d.get('corrects_id')
  if old:
   if type(corrects) is not int or old['id']!=corrects or old['state'] not in {'act_approved','returned','rejected'}:fail(409,'Нужна новая версия со ссылкой на предыдущий акт')
   revision=old['revision']+1
  else:
   if corrects is not None:fail(404,'Предыдущий акт недоступен')
   revision=1
  sha=hashlib.sha256(j(snap).encode()).hexdigest()
  id=c.execute('INSERT INTO f11_fund_acts(fund,period,revision,corrects_id,snapshot,snapshot_hash,actor,actor_role,actor_person,reason,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(fund,period,revision,corrects,j(snap),sha,u['login'],u['role'],pk,reason,now())).lastrowid
  for a in snap['accounts']:c.execute('INSERT INTO f11_fund_act_accounts(act_id,account_id,reconciliation_id,snapshot_hash) VALUES(?,?,?,?)',(id,a['account_id'],a['reconciliation_id'],a['snapshot_hash']))
  c.execute('INSERT INTO f11_fund_act_history(act_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(id,1,'create',u['login'],u['role'],reason,now()))
 return fund_act_detail(c,u,id)

def fund_act_action(c,u,id,d):
 l.exact(d,{'version','action','reason'});version=l.ident(d['version']);action=d['action'];reason=l.txt(d['reason'],'основание',2000)
 if action not in {'approve_act','return','reject'}:raise ValueError('Действие сводного акта')
 with l.atomic(c,'f11_fund_act_action'):
  ids=linked_accounts(c,l.ident(id))
  if not ids or not ids<=set(l.scope_accounts(c,u,'read')):fail(404,'Сводный акт недоступен')
  r=raw_fund_act(c,id)
  if not ids<=set(l.scope_accounts(c,u,'approve_act')):fail(403,'Нет отдельной компетенции председателя по всем счетам')
  pk=l.person(c,u)
  if u['login']==r['actor'] or pk==r['actor_person'] or c.execute("""SELECT 1 FROM f11_fund_act_accounts a JOIN f11_reconciliations r ON r.id=a.reconciliation_id
    WHERE a.act_id=? AND (r.actor=? OR r.reviewer=? OR r.actor_person=? OR r.reviewer_person=?)""",(id,u['login'],u['login'],pk,pk)).fetchone():fail(403,'Требуется независимая личность председателя')
  if r['state']!='pending' or r['version']!=version:fail(409,'Версия сводного акта изменилась')
  if action=='approve_act':
   author={'login':r['actor'],'role':r['actor_role']}
   if not ids<=set(l.scope_accounts(c,author,'review_reconciliation')) or l.person(c,author)!=r['actor_person']:fail(409,'Назначение составителя больше не действует')
   snap,_=fund_snapshot(c,u,r['fund'],r['period'],[a['reconciliation_id'] for a in r['snapshot']['accounts']],'approve_act')
   if hashlib.sha256(j(snap).encode()).hexdigest()!=r['snapshot_hash']:fail(409,'Состав/факты фонда изменились; нужен новый акт')
  state={'approve_act':'act_approved','return':'returned','reject':'rejected'}[action]
  if c.execute('UPDATE f11_fund_acts SET state=?,version=version+1,chair=?,chair_person=?,chair_reason=?,chair_at=? WHERE id=? AND version=?',(state,u['login'],pk,reason,now(),id,version)).rowcount!=1:fail(409,'Версия сводного акта изменилась')
  c.execute('INSERT INTO f11_fund_act_history(act_id,version,action,actor,role,reason,stamp) VALUES(?,?,?,?,?,?,?)',(id,version+1,action,u['login'],u['role'],reason,now()))
 return fund_act_detail(c,u,id)

def fund_act_list(c,u,query):
 if set(query)-{'limit','cursor','fund','state','period'}:raise ValueError('Неизвестный фильтр')
 ids=l.scope_accounts(c,u,'read');limit=integer_query(query,'limit',25,1,100);cursor=integer_query(query,'cursor',0,0,2**63-1)
 if not ids:return {'items':[],'total':0,'next_cursor':None,'can_create':False}
 cond=['EXISTS(SELECT 1 FROM f11_fund_act_accounts a WHERE a.act_id=b.id)','NOT EXISTS(SELECT 1 FROM f11_fund_act_accounts a WHERE a.act_id=b.id AND a.account_id NOT IN ('+','.join('?'*len(ids))+'))'];args=list(ids)
 for k,options in [('fund',{'VV','ODO'}),('state',{'pending','act_approved','returned','rejected'}),('period',None)]:
  val=value(query,k)
  if val is None:continue
  if k=='fund' and u['role']=='uit':fail(403,'Технический фильтр недоступен')
  if options is not None and val not in options:raise ValueError('Фильтр сводного акта')
  if k=='period':month(val)
  cond.append('b.'+k+'=?');args.append(val)
 where=' AND '.join(cond);base=' FROM f11_fund_acts b WHERE '+where;total=c.execute('SELECT count(*)'+base,args).fetchone()[0]
 fields='b.id,b.period,b.revision,b.version,b.state,b.created_at'
 if u['role']!='uit':fields+=",b.fund,b.actor,b.chair,b.corrects_id,b.snapshot_hash,json_extract(b.snapshot,'$.cash_balance_cents') cash_balance_cents"
 rows=[dict(x) for x in c.execute('SELECT '+fields+base+(' AND b.id<?' if cursor else '')+' ORDER BY b.id DESC LIMIT ?',(*args,*([cursor] if cursor else []),limit+1))]
 return {'items':rows[:limit],'total':total,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None,'can_create':bool(l.scope_accounts(c,u,'review_reconciliation'))}
def coverage(c,u,account_id,date):
 l.require_account(c,u,account_id,'business');d=l.day(date)
 r=c.execute('SELECT id FROM f11_reconciliations WHERE account_id=? AND period=? ORDER BY revision DESC LIMIT 1',(account_id,d[:7])).fetchone()
 unknown={'coverage':'unknown','balance_cents':None,'reconciliation_id':None,'snapshot_hash':None}
 if not r:return unknown
 q=raw_rec(c,r['id']);out=unknown|{'reconciliation_id':q['id'],'snapshot_hash':q['snapshot_hash']}
 if q['state'] not in {'operational','act_approved'} or q['snapshot']['result']!='reconciled':return out
 try:
  if not fresh_snapshot(c,u,q):return out
 except Reject:return out
 return out|{'coverage':'verified','balance_cents':l.account_balance(c,u,account_id,d)['ledger_balance_cents']}

def reconciled_event(c,u,event_id):
 """Exact, independent source match; not a monthly balance or allocation.

 Return only the versioned source/row references and their digests. Both copies
 must be confirmed, current and uniquely match actual canonical movement.
 A future correction/ambiguity/reversal invalidates a pending marker.
 """
 event=l.confirmed_event(c,u,event_id);account=event['account_id']
 if event['kind']!='movement' or c.execute('SELECT 1 FROM f11_events WHERE reverses_id=?',(event_id,)).fetchone():return None
 p={k:event.get(k) for k in ('booking_date','direction','bank_source','external_id','payer_ref','purpose')}|{'amount':l.money(event['amount_cents'])}
 if not p['external_id'] and c.execute("SELECT count(*) FROM f11_events WHERE account_id=? AND kind='movement' AND fingerprint=?",(account,event['fingerprint'])).fetchone()[0]!=1:return None
 # Scope first; inspect latest source revisions across the account. A stable
 # external ID supersedes the booking-date filter, otherwise a date conflict
 # in another accounting copy would escape the financial marker.
 sql="""SELECT b.id batch_id,b.version,b.sha256,b.evidence_id,b.source_ref,b.source_version,b.source_kind,b.period_start,b.period_end,
 q.id row_id,q.normalized FROM f11_imports b JOIN f11_import_rows q ON q.batch_id=b.id
 WHERE b.account_id=? AND b.state='confirmed'
 AND q.result IN ('confirmed','duplicate') AND q.duplicate_line IS NULL
 AND NOT EXISTS(SELECT 1 FROM f11_imports n WHERE n.account_id=b.account_id AND n.source_kind=b.source_kind AND n.source_ref=b.source_ref AND n.source_version>b.source_version AND n.state='confirmed')"""
 bank=[dict(r) for r in c.execute(sql+" AND b.period_start<=? AND b.period_end>=? AND b.source_kind IN ('statement','manual_document') AND EXISTS(SELECT 1 FROM json_each(q.event_ids) WHERE value=?) LIMIT 2",(account,p['booking_date'],p['booking_date'],event_id))]
 qs=sql+" AND b.source_kind='accounting_copy' AND json_extract(q.normalized,'$.bank_source')=?"
 if p['external_id'] is not None:
  qs+=" AND json_extract(q.normalized,'$.external_id')=? LIMIT 2";args=(account,p['bank_source'],p['external_id'])
 else:
  qs+=" AND b.period_start<=? AND b.period_end>=? AND json_extract(q.normalized,'$.external_id') IS NULL AND json_extract(q.normalized,'$.booking_date')=? AND json_extract(q.normalized,'$.direction')=? AND json_extract(q.normalized,'$.amount')=? AND json_extract(q.normalized,'$.payer_ref') IS ? AND json_extract(q.normalized,'$.purpose')=? LIMIT 2"
  args=(account,p['bank_source'],p['booking_date'],p['booking_date'],p['booking_date'],p['direction'],p['amount'],p['payer_ref'],p['purpose'])
 candidates=[dict(r) for r in c.execute(qs,args)]
 if len(bank)!=1 or len(candidates)!=1 or signature(json.loads(bank[0]['normalized']))!=signature(p) or signature(json.loads(candidates[0]['normalized']))!=signature(p):return None
 sides=[]
 for r in (bank[0],candidates[0]):
  proof=l.verify_evidence(c,account,r['evidence_id'],p['booking_date'])
  sides.append({k:r[k] for k in ('batch_id','version','sha256','row_id','evidence_id','source_version')}|{'evidence_sha256':proof['sha256']})
 return {'event_id':event_id,'account_id':account,'event_version':1,'match':'exact','bank':sides[0],'accounting':sides[1],
  'snapshot_hash':hashlib.sha256(j([event_id,sides]).encode()).hexdigest()}

def value(query,key,default=None):
 v=query.get(key,default)
 return v[0] if isinstance(v,list) and len(v)==1 else v
def integer_query(query,key,default,low,high):
 v=value(query,key,str(default))
 if not isinstance(v,str) or not re.fullmatch(r'[0-9]{1,18}',v) or not low<=int(v)<=high:raise ValueError('Параметр страницы')
 return int(v)
def list_items(c,u,which,query):
 if set(query)-{'limit','cursor','account_id','fund','state','period','q'}:raise ValueError('Неизвестный фильтр')
 ids=l.scope_accounts(c,u,'read');limit=integer_query(query,'limit',25,1,100);cursor=integer_query(query,'cursor',0,0,2**63-1)
 if not ids:return {'items':[],'total':0,'next_cursor':None,'can_create':False}
 table='f11_imports' if which=='imports' else 'f11_reconciliations'
 states=IMPORT_STATES if which=='imports' else REC_STATES
 filters=['b.account_id IN ('+','.join('?'*len(ids))+')'];args=list(ids)
 if value(query,'account_id') is not None:
  filters.append('b.account_id=?');args.append(integer_query(query,'account_id',0,1,2**63-1))
 fund=value(query,'fund')
 if fund is not None:
  if fund not in l.FUNDS:raise ValueError('Фонд')
  filters.append('a.fund=?');args.append(fund)
 if which=='acts':filters.append("a.fund IN ('VV','ODO') AND b.state IN ('operational','act_approved') AND json_extract(b.snapshot,'$.result')='reconciled'")
 state=value(query,'state')
 if state is not None:
  if state not in states:raise ValueError('Состояние')
  filters.append('b.state=?');args.append(state)
 period=value(query,'period')
 if period is not None:
  start,end=month(period);filters.append('b.period_start<=? AND b.period_end>=?' if which=='imports' else 'b.period=?');args.extend([end,start] if which=='imports' else [period])
 q=value(query,'q','')
 if not isinstance(q,str) or len(q)>150:raise ValueError('Поиск')
 if q:
  q=q.casefold();needle='%'+q.replace('!','!!').replace('%','!%').replace('_','!_')+'%'
  # Technical search only over IDs/state; never use hidden business fields.
  cols=["CAST(b.id AS TEXT)","CAST(b.account_id AS TEXT)","b.state"]
  if u['role']!='uit':cols+=['a.alias','b.source_ref'] if which=='imports' else ['a.alias','b.period']
  filters.append('('+' OR '.join("LOWER("+x+") LIKE ? ESCAPE '!'" for x in cols)+')');args.extend([needle]*len(cols))
 where=' AND '.join(filters);base=f' FROM {table} b JOIN f11_accounts a ON a.id=b.account_id WHERE '+where
 total=c.execute('SELECT count(*)'+base,args).fetchone()[0]
 more=' AND b.id<?' if cursor else '';p=args+([cursor] if cursor else [])
 fields='b.id,b.account_id,b.state,b.version,b.created_at'
 if which=='imports':fields+=',b.format' + (',b.source_kind,b.source_ref,b.period_start,b.period_end,b.coverage,b.source_version,b.reviewer' if u['role']!='uit' else '')
 else:fields+=',b.period,b.revision' + (",json_extract(b.snapshot,'$.result') result,json_extract(b.snapshot,'$.coverage') coverage,b.reviewer,b.chair,b.corrects_id" if u['role']!='uit' else '')
 if u['role']!='uit':fields+=',a.alias,a.fund'
 rows=[dict(x) for x in c.execute('SELECT '+fields+base+more+' ORDER BY b.id DESC LIMIT ?',(*p,limit+1))]
 next_cursor=rows[limit-1]['id'] if len(rows)>limit else None
 return {'items':rows[:limit],'total':total,'next_cursor':next_cursor,'can_create':which!='acts' and bool(l.scope_accounts(c,u,'reconcile'))}

def route(path):
 m=re.fullmatch(re.escape(BASE)+r'/(imports|reconciliations|acts|fund-acts)(?:/([1-9][0-9]{0,17})(/action)?)?',path)
 return (m.group(1),int(m.group(2)) if m.group(2) else None,bool(m.group(3))) if m else None
def get(c,u,path,query):
 r=route(path)
 if not r:return None
 which,id,action=r
 try:
  if action:fail(404,'Не найдено')
  if id is None:return 200,(fund_act_list(c,u,query) if which=='fund-acts' else list_items(c,u,which,query))
  if which=='fund-acts':return 200,fund_act_detail(c,u,id)
  if which=='imports':return 200,import_detail(c,u,id)
  d=reconciliation_detail(c,u,id)
  if which=='acts':
   account=l.require_account(c,u,d['account_id'],'read')
   rec=raw_rec(c,id)
   if account['fund'] not in {'VV','ODO'} or rec['state'] not in {'operational','act_approved'} or rec['snapshot']['result']!='reconciled':fail(404,'Акт недоступен')
  if which=='acts':d['act_kind']='account'
  return 200,d
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 r=route(path)
 if not r:return None
 which,id,action=r
 try:
  if id is None:
   if which=='acts':fail(404,'Акт создаётся из операционной сверки')
   if which=='fund-acts':return 201,create_fund_act(c,u,d)
   return 201,(create_import(c,u,d) if which=='imports' else create_reconciliation(c,u,d))
  if not action:fail(404,'Не найдено')
  if which=='fund-acts':return 200,fund_act_action(c,u,id,d)
  if which=='acts' and (not isinstance(d,dict) or d.get('action')!='approve_act'):fail(404,'Акт недоступен')
  return 200,(import_action(c,u,id,d) if which=='imports' else reconciliation_action(c,u,id,d))
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
 except sqlite3.IntegrityError:return 409,{'error':'Конфликт версии/источника'}
 except sqlite3.OperationalError as e:
  if 'locked' in str(e).lower() or 'busy' in str(e).lower():return 409,{'error':'Конфликт параллельной операции, обновите версию'}
  raise
