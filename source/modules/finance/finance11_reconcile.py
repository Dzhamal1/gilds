"""Учебные месячные сверки и сводные акты.
Формат источника и независимый импорт отделены от расчётов месячного акта.
Нет сетевых обращений, платежей и автоматического распределения.
"""
import calendar,collections,datetime as dt,hashlib,json,re,sqlite3
import app
from organization import Reject,fail,now,j
from domain_text import register_casefold
import finance11_ledger as l
# Совместимые импорты API: вызывающие модули продолжают использовать прежние имена.
from finance11_import_format import (MAX_ROWS, MAPPING_VERSION, COLS, REQUIRED, ALIASES, decode_content,
                                     strict_object, parse_upload, norm_row, signature, business_key, source_match)
from finance11_reconcile_imports import SOURCE_KINDS
from finance11_reconcile_schema import init_schema
from finance11_reconcile_imports import (raw_import, import_rows, scoped_import, independent, same_author,
                                         import_caps, import_detail, history_import, create_import, dict_reasons,
                                         coverage_for, import_action, latest_source, source_for)

BASE='/api/finance11'

IMPORT_STATES={'preview','submitted','returned','confirmed','rejected'}
REC_STATES={'draft','submitted','returned','operational','rejected','act_approved','superseded'}

def init():
 with app.connect() as c:init_schema(c)


def month(period):
 if not isinstance(period,str) or not re.fullmatch(r'\d{4}-\d{2}',period):raise ValueError('Период YYYY-MM')
 first=dt.date.fromisoformat(period+'-01');last=first.replace(day=calendar.monthrange(first.year,first.month)[1])
 if first.isoformat()>l.today():raise ValueError('Будущий период')
 return first.isoformat(),last.isoformat()

def cents_or_none(v):
 return None if v is None or v=='' else l.cents(v,allow_zero=True)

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
  register_casefold(c);needle=q.casefold()
  # Technical search only over IDs/state; never use hidden business fields.
  cols=["CAST(b.id AS TEXT)","CAST(b.account_id AS TEXT)","b.state"]
  if u['role']!='uit':cols+=['a.alias','b.source_ref'] if which=='imports' else ['a.alias','b.period']
  filters.append('('+' OR '.join(f'instr(guild_text_casefold({x}),?)>0' for x in cols)+')');args.extend([needle]*len(cols))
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
