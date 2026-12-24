"""Чтение исторических займов, графиков, обеспечений и распределений.
 scoped() обязательно проверяет права на счёт. Остальные низкоуровневые
 функции предназначены для уже проверенных вызывающим кодом идентификаторов.
 Ни одна функция этого модуля не меняет финансовый факт.
 """
import finance11_ledger as l
from finance11_loan_schema import TYPES
from organization import fail,j

def table(c,name):return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())

def row(c,entity,id):
 t=TYPES[entity];r=c.execute(f'SELECT * FROM {t} WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Карточка недоступна')
 return dict(r)

def scoped(c,u,entity,id,operation='business'):
 r=c.execute(f'SELECT account_id FROM {TYPES[entity]} WHERE id=?',(l.ident(id),)).fetchone()
 if not r:fail(404,'Карточка недоступна')
 l.require_account(c,u,r['account_id'],operation);return row(c,entity,id)

def rv(c,entity,id):
 r=c.execute('SELECT * FROM f11_loan_reviews WHERE entity=? AND item_id=?',(entity,id)).fetchone()
 return dict(r) if r else None

def review_state(c,entity,id):
 q=rv(c,entity,id);return q['state'] if q else 'pending'

def voided(c,entity,id):
 field='loan_id' if entity=='loan' else 'placement_id'
 return bool(c.execute("SELECT 1 FROM f11_loan_voids q JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=q.id AND v.state='confirmed' WHERE q."+field+"=?",(id,)).fetchone())

def active_observation(c,entity,r):
 if review_state(c,entity,r['id'])!='confirmed' or voided(c,entity,r['id']):fail(409,'Наблюдение не подтверждено или исправлено')

def terms_schedule(c,id):return [dict(x) for x in c.execute('SELECT * FROM f11_loan_schedule WHERE terms_id=? ORDER BY due_at,id',(id,))]

def latest_term(c,entity,id,as_of=None):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 args=[te,id];extra=''
 if as_of is not None:extra=' AND t.effective_from<=?';args.append(as_of)
 q=c.execute(f"SELECT t.* FROM {TYPES[te]} t JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=t.id AND v.state='confirmed' WHERE t.{field}=?"+extra+' ORDER BY terms_version DESC LIMIT 1',args).fetchone()
 return dict(q) if q else None

def initial_term(c,entity,id):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 q=c.execute(f'SELECT * FROM {TYPES[te]} WHERE {field}=? AND terms_version=1',(id,)).fetchone()
 if not q:fail(409,'Нет первоначального документированного графика')
 return dict(q)

ACTIVE=""" JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=a.id AND v.state='confirmed'
 WHERE a.reverses_id IS NULL AND NOT EXISTS(SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews w ON w.entity='allocation' AND w.item_id=z.id AND w.state='confirmed' WHERE z.reverses_id=a.id)"""

def active_loan_allocated(c,event_id):
 """Trusted adapter: T4 approved active uncompensated credits ONLY; no T3 recursion."""
 if not table(c,'f11_loan_allocations'):return 0
 return int(c.execute('SELECT COALESCE(SUM(a.amount_cents),0) FROM f11_loan_allocations a'+ACTIVE+' AND a.event_id=?',(l.ident(event_id),)).fetchone()[0])

def active_loan_allocated_map(c,event_ids):
 """Пакетная сумма только действующих подтверждённых распределений по уже scoped ID."""
 ids=sorted({l.ident(x) for x in event_ids})
 if not ids or not table(c,'f11_loan_allocations'):return {}
 return {r['event_id']:int(r['total']) for r in c.execute(
  'SELECT a.event_id,SUM(a.amount_cents) total FROM f11_loan_allocations a'+ACTIVE+
  ' AND a.event_id IN (SELECT value FROM json_each(?)) GROUP BY a.event_id',(j(ids),))}

def has_loan_event_reference(c,event_id):
 """Trusted guard for historical debit observation, separate from credit cents."""
 if not table(c,'f11_loans'):return False
 for entity,t,field,link in [('loan','f11_loans','disbursement_event_id','loan_id'),('placement','f11_placements','debit_event_id','placement_id')]:
  if c.execute(f"""SELECT 1 FROM {t} b JOIN f11_loan_reviews r ON r.entity=? AND r.item_id=b.id AND r.state='confirmed'
   WHERE b.{field}=? AND NOT EXISTS(SELECT 1 FROM f11_loan_voids q JOIN f11_loan_reviews v ON v.entity='void' AND v.item_id=q.id AND v.state='confirmed' WHERE q.{link}=b.id)""",(entity,l.ident(event_id))).fetchone():return True
 return False

def active_rows(c,field,id,as_of=None):
 if field not in {'loan_id','placement_id'}:raise ValueError('Тип области')
 sql='SELECT a.*,e.booking_date,e.id ledger_id,EXISTS(SELECT 1 FROM f11_events z WHERE z.reverses_id=e.id) bank_reversed FROM f11_loan_allocations a JOIN f11_events e ON e.id=a.event_id'+ACTIVE+f' AND a.{field}=?'
 args=[id]
 if as_of is not None:sql+=' AND e.booking_date<=?';args.append(as_of)
 return [dict(r) for r in c.execute(sql,args)]

def pending_terms(c,entity,id):
 te='terms' if entity=='loan' else 'placement_terms';field='loan_id' if entity=='loan' else 'placement_id'
 return bool(c.execute(f"SELECT 1 FROM {TYPES[te]} t LEFT JOIN f11_loan_reviews v ON v.entity=? AND v.item_id=t.id WHERE t.{field}=? AND v.item_id IS NULL",(te,id)).fetchone())

def compensated(c,id):
 return bool(c.execute("SELECT 1 FROM f11_loan_allocations z JOIN f11_loan_reviews v ON v.entity='allocation' AND v.item_id=z.id AND v.state='confirmed' WHERE z.reverses_id=?",(id,)).fetchone())

def security_links(c,id):return [dict(x) for x in c.execute('SELECT loan_id,limit_cents FROM f11_loan_security_links WHERE security_id=? ORDER BY loan_id',(id,))]

def current_security(c,account,key):
 q=c.execute("""SELECT x.* FROM f11_loan_security x JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=x.id AND v.state='confirmed'
 WHERE x.account_id=? AND x.security_key=? ORDER BY security_version DESC LIMIT 1""",(account,key)).fetchone()
 return dict(q) if q else None

def linked_security(c,loan_id):
 return [dict(x) for x in c.execute("""SELECT s.*,k.limit_cents linked_limit_cents FROM f11_loan_security_links k JOIN f11_loan_security s ON s.id=k.security_id
 JOIN f11_loan_reviews v ON v.entity='security' AND v.item_id=s.id AND v.state='confirmed' WHERE k.loan_id=?
 AND NOT EXISTS(SELECT 1 FROM f11_loan_security z JOIN f11_loan_reviews w ON w.entity='security' AND w.item_id=z.id AND w.state='confirmed'
 WHERE z.account_id=s.account_id AND z.security_key=s.security_key AND z.security_version>s.security_version) ORDER BY s.id""",(loan_id,))]

def review_batch(c,entity,ids):
 return {r['item_id']:dict(r) for r in c.execute('SELECT * FROM f11_loan_reviews WHERE entity=? AND item_id IN (SELECT value FROM json_each(?))',(entity,j(ids)))} if ids else {}
