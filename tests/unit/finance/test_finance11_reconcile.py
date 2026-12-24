"""Epic FIN11 T2 tests; all records and sources synthetic, local SQLite only."""
import base64,csv,datetime as dt,importlib,importlib.util,io,json,sqlite3,unittest
from organization import Reject
TODAY=dt.datetime.now(dt.timezone.utc).date()
# Use entirely elapsed calendar month, so account snapshot is date-bounded.
END=TODAY.replace(day=1)-dt.timedelta(days=1);START=END.replace(day=1)
PERIOD=START.strftime('%Y-%m')
COLUMNS=['account_alias','bank_source','external_id','booking_date','direction','amount','currency','payer_ref','purpose']
def row(alias='Учебный ВВ',external='X-1',amount='40.21',**kw):
 return dict(zip(COLUMNS,[alias,'Учебный источник',external,START.isoformat(),'credit',amount,'RUB','Учебный плательщик','Учебное поступление']))|kw
def encoded(rows,fmt='json',bom=False):
 if fmt=='json':raw=json.dumps({'schema_version':1,'rows':rows},ensure_ascii=False).encode()
 else:
  out=io.StringIO();w=csv.DictWriter(out,fieldnames=COLUMNS,delimiter=';');w.writeheader();w.writerows(rows);raw=out.getvalue().encode('utf-8-sig' if bom else 'utf-8')
 return base64.b64encode(raw).decode()
class ReconcileTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(importlib.util.find_spec('finance11_reconcile'),'Reconciliation module missing')
  self.r=importlib.import_module('finance11_reconcile')
  self.assertIsNotNone(importlib.util.find_spec('finance11_ledger'),'Ledger module missing')
  self.l=importlib.import_module('finance11_ledger')
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,active INTEGER NOT NULL)')
  self.roles={'operator':'finance_operator','chief':'finance_chief','same-person':'finance_chief','other':'finance_operator','president':'president','uit':'uit','member':'member'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items())
  self.l.init_schema(self.c);self.r.init_schema(self.c)
  self.vv=self.l.seed_account(self.c,'VV','Учебный ВВ');self.odo=self.l.seed_account(self.c,'ODO','Учебный ОДО')
  for name in ('operator','chief','same-person'):
   self.l.seed_scope(self.c,name,self.roles[name],'fund','VV',person_key='person-operator' if name=='same-person' else 'person-'+name)
  self.l.seed_scope(self.c,'other',self.roles['other'],'fund','ODO',person_key='person-other')
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def u(self,who):return {'login':who,'role':self.roles[who]}
 def reject(self,code,fn,*a,**kw):
  with self.assertRaises(Reject) as e:fn(*a,**kw)
  self.assertEqual(e.exception.status,code)
 def create(self,rows,fmt='json',source='statement',ref='TRAIN-1',who='operator',account=None,**kw):
  d={'account_id':account or self.vv,'source_kind':source,'format':fmt,'source_ref':ref,'source_version':1,'observed_at':TODAY.isoformat(),'period_start':START.isoformat(),'period_end':END.isoformat(),'coverage':'full','content_b64':encoded(rows,fmt,bom=True)}|kw
  if fmt=='csv':d['delimiter']=';'
  return self.r.create_import(self.c,self.u(who),d)
 def action(self,b,action,who='operator',**kw):
  return self.r.import_action(self.c,self.u(who),b['id'],{'version':b['version'],'action':action,'reason':'Учебное основание'}|kw)
 def approve(self,b,selected=None,who='chief'):
  if selected is None:selected=[x['id'] for x in b['rows'] if x['state']=='new']
  p=self.action(b,'submit',selected=selected,duplicate_reasons={},excluded_reasons={str(x['id']):'Исключена учебная строка' for x in b['rows'] if x['id'] not in selected and x['state']!='duplicate'})
  return self.action(p,'confirm',who)
 def events(self):return self.c.execute('SELECT count(*) FROM f11_events').fetchone()[0]
 def test_import_preview_batches_duplicate_reads(self):
  self.approve(self.create([row(external='SYNTH-EXACT')],ref='existing'))
  def preview(n,ref):
   rows=[row(external='SYNTH-EXACT')]+[row(external='SYNTH-'+str(i),purpose='Учебная строка '+str(i)) for i in range(n-1)]
   traces=[];self.c.set_trace_callback(traces.append)
   try:result=self.create(rows,ref=ref)
   finally:self.c.set_trace_callback(None)
   queries=[q for q in traces if q.lstrip().upper().startswith(('SELECT','WITH'))]
   self.assertEqual(len(result['rows']),n)
   self.assertEqual(result['rows'][0]['state'],'duplicate')
   self.assertTrue(all(x['state']=='new' for x in result['rows'][1:]))
   return len(queries)
  # A single-row duplicate with a new hash requires a different exact source;
  # otherwise the idempotent path deliberately does not preview again.
  a=preview(2,'sample-small');b=preview(41,'sample-large')
  print('FIN11 preview SQL SELECT 2→41',a,b)
  self.assertLessEqual(b,a+3)
 def test_normalized_bad_row_keeps_other_preview_rows(self):
  # casefold может увеличить длину допустимого исходного названия.
  # Локальная ошибка одной строки не должна откатывать пригодные строки.
  long_source='Straße Bank '*12+'Straße'
  self.assertEqual(len(long_source),150)
  self.assertGreater(len(long_source.casefold()),150)
  b=self.create([row(external='INVALID-SOURCE',bank_source=long_source),row(external='VALID-SOURCE')])
  invalid,valid=b['rows']
  self.assertEqual((invalid['state'],valid['state']),('invalid','new'))
  self.assertEqual(invalid['diagnostic'],'Укажите банковский источник')
  self.assertIsNone(invalid['normalized'])
  self.assertEqual(valid['normalized']['external_id'],'VALID-SOURCE')
  self.assertEqual(self.events(),0)
  self.assertEqual(self.r.import_detail(self.c,self.u('operator'),b['id'])['rows'],b['rows'])
  self.approve(b)
  self.assertEqual(self.events(),1)
 def test_import_search_unicode_literal_and_scope(self):
  matched=self.create([row(external='SEARCH-1')],ref='Учебная Выписка %_')
  self.create([row(external='SEARCH-2')],ref='Учебная Выписка АБ')
  result=self.r.list_items(self.c,self.u('operator'),'imports',{'q':'учебная выписка %_','limit':'1'})
  self.assertEqual((result['total'],[x['id'] for x in result['items']]),(1,[matched['id']]))
  self.assertEqual(self.r.list_items(self.c,self.u('other'),'imports',{'q':'учебная выписка %_'})['total'],0)
  self.assertEqual(self.r.list_items(self.c,self.u('uit'),'imports',{'q':'учебная выписка %_'})['total'],0)
 def test_bom_preview_and_repeated_hash_no_events(self):
  b=self.create([row()],fmt='csv');self.assertEqual(b['state'],'preview');self.assertEqual(b['rows'][0]['state'],'new');self.assertEqual(b['rows'][0]['normalized']['amount'],'40.21')
  self.assertEqual(self.events(),0);again=self.create([row()],fmt='csv');self.assertEqual(again['id'],b['id'])
  p=self.action(b,'submit',selected=[b['rows'][0]['id']],duplicate_reasons={},excluded_reasons={});self.assertEqual(self.events(),0)
  self.reject(403,self.action,p,'confirm','same-person');self.reject(403,self.action,p,'confirm','operator')
  approved=self.action(p,'confirm','chief');self.assertEqual(approved['state'],'confirmed');self.assertEqual(self.events(),1)
  self.reject(409,self.action,p,'confirm','chief')
 def test_duplicate_and_conflict_quarantine_no_guessing(self):
  self.approve(self.create([row()]))
  b=self.create([row(),row(external='X-1',amount='41.21'),row(external='X-2',amount='1e2'),row(external='X-3',amount='10.00')],ref='TRAIN-2')
  self.assertEqual([x['state'] for x in b['rows']],['conflict','conflict','invalid','new'])
  self.reject(409,self.action,b,'submit',selected=[b['rows'][0]['id']],duplicate_reasons={},excluded_reasons={})
  self.approve(b);self.assertEqual(self.events(),2)
  dup=self.create([row()],ref='TRAIN-3',source_version=2);self.assertEqual(dup['id'],self.create([row()])['id'])
 def test_foreign_account_and_money_strict(self):
  self.reject(404,self.create,[row(alias='Учебный ОДО')])
  self.reject(404,self.create,[row(alias='Учебный ОДО')],account=self.odo)
  b=self.create([row(external='a',amount=1.2),row(external='b',amount='1.001'),row(external='c',currency='USD'),row(external='d',booking_date='2026-02-31')])
  self.assertTrue(all(x['state']=='invalid' for x in b['rows']));self.assertEqual(self.events(),0)
 def test_technical_view_and_source_conflict(self):
  b=self.create([row()]);self.reject(404,self.r.import_detail,self.c,self.u('other'),b['id'])
  tech=self.r.import_detail(self.c,self.u('uit'),b['id']);self.assertNotIn('rows',tech);self.assertNotIn('source_ref',tech)
  self.reject(409,self.create,[row(amount='42.00')])
 def test_candidate_duplicate_requires_documented_distinction(self):
  first=self.approve(self.create([row(external='',amount='13.00')]))
  b=self.create([row(external='',amount='13.00'),row(external='',amount='13.00',purpose='second distinct row')],ref='TRAIN-2')
  self.assertEqual(b['rows'][0]['state'],'candidate');id=b['rows'][0]['id']
  self.reject(409,self.action,b,'submit',selected=[id],duplicate_reasons={},excluded_reasons={str(b['rows'][1]['id']):'Excluded'})
  p=self.action(b,'submit',selected=[id],duplicate_reasons={str(id):'Отдельное документированное поступление'},excluded_reasons={str(b['rows'][1]['id']):'Excluded'})
  self.action(p,'confirm','chief');self.assertEqual(self.events(),2)
 def test_atomic_confirm_late_conflict_does_not_confirm_other_rows(self):
  b=self.create([row(external='R1'),row(external='R2')]);p=self.action(b,'submit',selected=[x['id'] for x in b['rows']],duplicate_reasons={},excluded_reasons={})
  other=self.create([row(external='R2',amount='99.00')],ref='other-source');self.approve(other);before=self.events()
  self.reject(409,self.action,p,'confirm','chief');self.assertEqual(self.events(),before);self.assertEqual(self.r.import_detail(self.c,self.u('operator'),b['id'])['state'],'submitted')
 def test_accounting_copy_never_creates_ledger_event(self):
  b=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'));self.assertEqual(self.events(),0);self.assertEqual(b['state'],'confirmed')
 def test_unknown_coverage_cannot_close_act(self):
  b=self.approve(self.create([row()],coverage='partial'));a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'))
  d=self.r.create_reconciliation(self.c,self.u('operator'),{'account_id':self.vv,'period':PERIOD,'coverage':'full','bank_closing':'40.21','accounting_closing':'40.21','bank_evidence_id':b['evidence_id'],'accounting_evidence_id':a['evidence_id'],'bank_import_id':b['id'],'accounting_import_id':a['id'],'reason':'Учебная сверка','discrepancy_reason':'Не хватает охвата','responsible_login':'operator','due_at':TODAY.isoformat()})
  self.assertEqual(d['snapshot']['coverage'],'unknown');self.assertIsNone(d['snapshot']['ledger_balance_cents'])
  q=self.r.reconciliation_action(self.c,self.u('operator'),d['id'],{'version':d['version'],'action':'submit','reason':'Учебная сверка'})
  q=self.r.reconciliation_action(self.c,self.u('chief'),q['id'],{'version':q['version'],'action':'confirm','reason':'Учебная независимая проверка'})
  self.assertNotEqual(q['snapshot']['result'],'reconciled');self.reject(403,self.r.reconciliation_action,self.c,self.u('president'),q['id'],{'version':q['version'],'action':'approve_act','reason':'Учебная фиксация'})
 def opening(self,amount='100.00'):
  ev=self.l.create_evidence(self.c,self.u('operator'),self.vv,{'source_kind':'statement','source_ref':'OPEN','source_version':1,'observed_at':TODAY.isoformat(),'content_b64':base64.b64encode(b'Synthetic opening').decode()})
  p=self.l.propose(self.c,self.u('operator'),self.vv,'opening',{'booking_date':(START-dt.timedelta(days=1)).isoformat(),'amount':amount,'evidence_id':ev['id']},'Учебный остаток')
  self.l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Учебная проверка')
 def make_rec(self,b,a,opening='100.00',closing='140.21',**kw):
  return self.r.create_reconciliation(self.c,self.u('operator'),{'account_id':self.vv,'period':PERIOD,'coverage':'full','bank_opening':opening,'accounting_opening':opening,'bank_closing':closing,'accounting_closing':closing,'bank_evidence_id':b['evidence_id'],'accounting_evidence_id':a['evidence_id'],'bank_import_id':b['id'],'accounting_import_id':a['id'],'reason':'Учебная сверка'}|kw)
 def rec_action(self,r,action,who='operator'):
  return self.r.reconciliation_action(self.c,self.u(who),r['id'],{'version':r['version'],'action':action,'reason':'Учебное основание'})
 def test_positive_monthly_act_requires_separate_chair_and_late_record_invalidates_current_coverage(self):
  self.opening();b=self.approve(self.create([row()]));a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'))
  d=self.make_rec(b,a);self.assertEqual(d['snapshot']['coverage'],'full');self.assertEqual(d['snapshot']['result'],'reconciled');self.assertEqual(d['snapshot']['ledger_balance_cents'],14021)
  p=self.rec_action(d,'submit');self.reject(403,self.rec_action,p,'confirm','same-person');q=self.rec_action(p,'confirm','chief')
  self.assertEqual(self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat())['balance_cents'],14021)
  self.reject(403,self.rec_action,q,'approve_act','chief');self.reject(403,self.rec_action,q,'approve_act','president')
  self.l.seed_scope(self.c,'president','president','fund','VV',person_key='person-chair')
  closed=self.rec_action(q,'approve_act','president');self.assertEqual(closed['state'],'act_approved');self.assertEqual(closed['snapshot_hash'],d['snapshot_hash'])
  self.reject(409,self.rec_action,q,'approve_act','president')
  self.approve(self.create([row(external='X-LATE',amount='1.00')],ref='LATE'))
  self.assertEqual(self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat())['coverage'],'unknown')
  self.assertEqual(self.r.reconciliation_detail(self.c,self.u('chief'),closed['id'])['snapshot_hash'],closed['snapshot_hash'])
  b2=self.approve(self.create([row(),row(external='X-LATE',amount='1.00')],ref='TRAIN-1',source_version=2))
  a2=self.approve(self.create([row(),row(external='X-LATE',amount='1.00')],source='accounting_copy',ref='BOOK-1',source_version=2))
  corrected=self.make_rec(b2,a2,closing='141.21',corrects_id=closed['id'])
  self.assertEqual(corrected['revision'],2);self.assertEqual(corrected['corrects_id'],closed['id']);self.assertEqual(corrected['snapshot']['result'],'reconciled')
 def test_zero_only_when_full_verified_coverage(self):
  self.opening('0.00');b=self.approve(self.create([]));a=self.approve(self.create([],source='accounting_copy',ref='BOOK-1'))
  d=self.make_rec(b,a,opening='0.00',closing='0.00');self.assertEqual(d['snapshot']['result'],'reconciled')
  q=self.rec_action(self.rec_action(d,'submit'),'confirm','chief')
  cov=self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat());self.assertEqual(cov['coverage'],'verified');self.assertEqual(cov['balance_cents'],0)
 def test_reconciled_event_requires_current_exact_accounting_copy(self):
  b=self.approve(self.create([row()]));eid=b['rows'][0]['event_ids'][0]
  self.assertIsNone(self.r.reconciled_event(self.c,self.u('chief'),eid))
  a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'))
  desc=self.r.reconciled_event(self.c,self.u('chief'),eid);self.assertEqual(desc['event_id'],eid);self.assertEqual(desc['accounting']['batch_id'],a['id']);self.assertNotIn('payer_ref',desc)
  self.reject(404,self.r.reconciled_event,self.c,self.u('other'),eid)
  self.approve(self.create([row(amount='41.21')],source='accounting_copy',ref='BOOK-1',source_version=2))
  self.assertIsNone(self.r.reconciled_event(self.c,self.u('chief'),eid))
 def test_external_key_conflicting_date_in_other_current_book_invalidates_marker_and_month(self):
  self.opening();b=self.approve(self.create([row()]));eid=b['rows'][0]['event_ids'][0]
  a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'))
  self.assertIsNotNone(self.r.reconciled_event(self.c,self.u('chief'),eid))
  confirmed=self.rec_action(self.rec_action(self.make_rec(b,a),'submit'),'confirm','chief')
  self.assertEqual(self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat())['coverage'],'verified')
  # A conflicting same stable key in another currently approved source cannot
  # disappear merely because its observed booking date differs.
  self.approve(self.create([row(booking_date=(START+dt.timedelta(days=1)).isoformat())],source='accounting_copy',ref='BOOK-CONFLICT-OTHER-DATE'))
  self.assertIsNone(self.r.reconciled_event(self.c,self.u('chief'),eid))
  self.assertEqual(self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat())['coverage'],'unknown')
  self.assertEqual(self.r.reconciliation_detail(self.c,self.u('chief'),confirmed['id'])['snapshot_hash'],confirmed['snapshot_hash'])
 def test_external_key_conflicting_amount_invalidates_approved_fund_snapshot_current_validity(self):
  self.opening();b=self.approve(self.create([row()]));eid=b['rows'][0]['event_ids'][0]
  a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'))
  rec=self.rec_action(self.rec_action(self.make_rec(b,a),'submit'),'confirm','chief')
  act=self.r.create_fund_act(self.c,self.u('chief'),{'fund':'VV','period':PERIOD,'reconciliation_ids':[rec['id']],'reason':'Учебный акт'})
  self.l.seed_scope(self.c,'president','president','fund','VV',person_key='chair')
  act=self.r.fund_act_action(self.c,self.u('president'),act['id'],{'version':act['version'],'action':'approve_act','reason':'Учебное подтверждение'})
  self.assertEqual(act['current_validity'],'current')
  # Foreign account's identical stable key is not part of this account.
  self.l.seed_scope(self.c,'chief','finance_chief','fund','ODO',person_key='person-chief')
  foreign=self.create([row(alias='Учебный ОДО',amount='41.21')],account=self.odo,who='other',source='accounting_copy',ref='FOREIGN')
  p=self.action(foreign,'submit','other',selected=[x['id'] for x in foreign['rows']],duplicate_reasons={},excluded_reasons={});self.action(p,'confirm','chief')
  self.assertIsNotNone(self.r.reconciled_event(self.c,self.u('operator'),eid))
  self.assertEqual(self.r.fund_act_detail(self.c,self.u('president'),act['id'])['current_validity'],'current')
  self.approve(self.create([row(amount='41.21')],source='accounting_copy',ref='BOOK-CONFLICT-OTHER-REF'))
  self.assertIsNone(self.r.reconciled_event(self.c,self.u('chief'),eid))
  self.assertEqual(self.r.coverage(self.c,self.u('chief'),self.vv,END.isoformat())['coverage'],'unknown')
  stale=self.r.fund_act_detail(self.c,self.u('president'),act['id'])
  self.assertEqual(stale['state'],'act_approved');self.assertEqual(stale['current_validity'],'stale');self.assertEqual(stale['snapshot_hash'],act['snapshot_hash'])
  self.reject(409,self.r.create_fund_act,self.c,self.u('chief'),{'fund':'VV','period':PERIOD,'reconciliation_ids':[rec['id']],'corrects_id':act['id'],'reason':'Не использовать устаревшие факты'})
 def test_monthly_stale_snapshot_before_chief_confirmation(self):
  self.opening();b=self.approve(self.create([row()]));a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'));p=self.rec_action(self.make_rec(b,a),'submit')
  self.approve(self.create([row(external='LATE',amount='1.00')],ref='LATE'))
  self.reject(409,self.rec_action,p,'confirm','chief');self.assertEqual(self.r.reconciliation_detail(self.c,self.u('chief'),p['id'])['state'],'submitted')
  returned=self.rec_action(p,'return','chief');self.assertEqual(returned['state'],'returned')
 def test_chief_or_chair_can_never_be_same_physical_person(self):
  self.opening();b=self.approve(self.create([row()]));a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'));q=self.rec_action(self.rec_action(self.make_rec(b,a),'submit'),'confirm','chief')
  self.l.seed_scope(self.c,'president','president','fund','VV',person_key='person-chief')
  self.reject(403,self.rec_action,q,'approve_act','president')
 def test_reconciled_month_uses_active_replacement_not_bookkeeping_compensation(self):
  self.opening();b=self.approve(self.create([row()]));old=b['rows'][0]['event_ids'][0]
  ev=self.l.create_evidence(self.c,self.u('operator'),self.vv,{'source_kind':'statement','source_ref':'CORRECTION','source_version':1,'observed_at':TODAY.isoformat(),'content_b64':base64.b64encode(b'Synthetic correction').decode()})
  payload={'event_id':old,'booking_date':START.isoformat(),'evidence_id':ev['id'],'replacement':{'booking_date':START.isoformat(),'direction':'credit','amount':'42.10','bank_source':row()['bank_source'],'external_id':'X-1','payer_ref':row()['payer_ref'],'purpose':row()['purpose'],'evidence_id':ev['id']}}
  p=self.l.propose(self.c,self.u('operator'),self.vv,'reversal',payload,'Учебное исправление');review=self.l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Учебная проверка')
  b2=self.approve(self.create([row(amount='42.10')],ref='TRAIN-1',source_version=2));a=self.approve(self.create([row(amount='42.10')],source='accounting_copy',ref='BOOK-1'))
  d=self.make_rec(b2,a,closing='142.10');self.assertEqual(d['snapshot']['result'],'reconciled')
  self.assertEqual(d['snapshot']['ledger_event_ids'],[review['event_ids'][-1]])
  self.assertIsNone(self.r.reconciled_event(self.c,self.u('chief'),old));self.assertIsNotNone(self.r.reconciled_event(self.c,self.u('chief'),review['event_ids'][-1]))
 def test_manual_identical_data_different_actual_proof_is_candidate_not_silent_merge(self):
  def proof(ref):return self.l.create_evidence(self.c,self.u('operator'),self.vv,{'source_kind':'manual_document','source_ref':ref,'source_version':1,'observed_at':TODAY.isoformat(),'content_b64':base64.b64encode(('synthetic '+ref).encode()).decode()})['id']
  def manual(ref,proofid):
   return self.r.create_import(self.c,self.u('operator'),{'account_id':self.vv,'source_kind':'manual_document','format':'manual','source_ref':ref,'source_version':1,'observed_at':TODAY.isoformat(),'period_start':START.isoformat(),'period_end':END.isoformat(),'coverage':'partial','content_b64':encoded([row(external='',amount='13.00')]),'evidence_id':proofid})
  e1=proof('ONE');e2=proof('TWO');a=manual('MAN-1',e1);self.assertEqual(manual('MAN-1',e1)['id'],a['id']);self.approve(a)
  b=manual('MAN-2',e2);self.assertNotEqual(a['id'],b['id']);self.assertEqual(a['sha256'],b['sha256']);self.assertEqual(b['rows'][0]['state'],'candidate')
  q=b['rows'][0]['id'];p=self.action(b,'submit',selected=[q],duplicate_reasons={str(q):'Отдельное документальное основание'},excluded_reasons={});self.action(p,'confirm','chief');self.assertEqual(self.events(),2)
 def test_fund_act_requires_exact_all_accounts_and_distinct_scoped_chair(self):
  vv2=self.l.seed_account(self.c,'VV','Учебный ВВ 2')
  ids=[]
  for account,alias,ref in [(self.vv,'Учебный ВВ','A'),(vv2,'Учебный ВВ 2','B')]:
   ev=self.l.create_evidence(self.c,self.u('operator'),account,{'source_kind':'statement','source_ref':'OPEN-'+ref,'source_version':1,'observed_at':TODAY.isoformat(),'content_b64':base64.b64encode(('Opening '+ref).encode()).decode()})
   p=self.l.propose(self.c,self.u('operator'),account,'opening',{'booking_date':(START-dt.timedelta(days=1)).isoformat(),'amount':'100.00','evidence_id':ev['id']},'Учебный остаток');self.l.review(self.c,self.u('chief'),p['id'],p['version'],'confirm','Учебная проверка')
   b=self.approve(self.create([],account=account,ref='BANK-'+ref));a=self.approve(self.create([],account=account,source='accounting_copy',ref='BOOK-'+ref))
   q=self.r.create_reconciliation(self.c,self.u('operator'),{'account_id':account,'period':PERIOD,'coverage':'full','bank_opening':'100.00','accounting_opening':'100.00','bank_closing':'100.00','accounting_closing':'100.00','bank_evidence_id':b['evidence_id'],'accounting_evidence_id':a['evidence_id'],'bank_import_id':b['id'],'accounting_import_id':a['id'],'reason':'Учебная сверка'})
   q=self.rec_action(self.rec_action(q,'submit'),'confirm','chief');ids.append(q['id'])
  req={'fund':'VV','period':PERIOD,'reconciliation_ids':ids,'reason':'Учебный сводный акт'}
  self.reject(409,self.r.create_fund_act,self.c,self.u('chief'),req|{'reconciliation_ids':ids[:1]})
  act=self.r.create_fund_act(self.c,self.u('chief'),req);self.assertEqual(act['snapshot']['cash_balance_cents'],20000);self.assertEqual(act['state'],'pending')
  self.l.seed_scope(self.c,'president','president','account',self.vv,person_key='person-chair')
  payload={'version':act['version'],'action':'approve_act','reason':'Учебная фиксация'}
  self.reject(403,self.r.fund_act_action,self.c,self.u('president'),act['id'],payload)
  self.l.seed_scope(self.c,'president','president','account',vv2,person_key='person-chair')
  result=self.r.fund_act_action(self.c,self.u('president'),act['id'],payload);self.assertEqual(result['state'],'act_approved')
  self.assertEqual(result['snapshot_hash'],act['snapshot_hash'])
  self.reject(404,self.r.fund_act_detail,self.c,self.u('other'),act['id'])
  self.assertNotIn('snapshot',self.r.fund_act_detail(self.c,self.u('uit'),act['id']))
 def test_stale_draft_can_be_superseded_without_erasing_snapshot(self):
  self.opening();b=self.approve(self.create([row()]));a=self.approve(self.create([row()],source='accounting_copy',ref='BOOK-1'));draft=self.make_rec(b,a)
  self.approve(self.create([row(external='LATE',amount='1.00')],ref='LATE'))
  self.reject(409,self.rec_action,draft,'submit')
  b2=self.approve(self.create([row(),row(external='LATE',amount='1.00')],ref='TRAIN-1',source_version=2));a2=self.approve(self.create([row(),row(external='LATE',amount='1.00')],source='accounting_copy',ref='BOOK-1',source_version=2))
  new=self.make_rec(b2,a2,closing='141.21',corrects_id=draft['id']);self.assertEqual(new['revision'],2)
  old=self.r.reconciliation_detail(self.c,self.u('operator'),draft['id']);self.assertEqual(old['state'],'superseded');self.assertEqual(old['snapshot_hash'],draft['snapshot_hash'])
  self.assertFalse(old['capabilities']['submit'])
 def test_direct_routes_and_scope_safe_lists(self):
  b=self.create([row()]);code,rows=self.r.get(self.c,self.u('other'),'/api/finance11/imports',{});self.assertEqual(code,200);self.assertEqual(rows['total'],0)
  code,data=self.r.get(self.c,self.u('uit'),'/api/finance11/imports',{'q':'Учебный источник'});self.assertEqual(code,200);self.assertEqual(data['total'],0)
  code,data=self.r.get(self.c,self.u('uit'),'/api/finance11/imports',{});self.assertEqual(code,200);self.assertNotIn('source_ref',data['items'][0])
  self.assertEqual(self.r.post(self.c,self.u('uit'),f"/api/finance11/imports/{b['id']}/action",{'version':b['version'],'action':'confirm','reason':'Нет права'})[0],403)
if __name__=='__main__':unittest.main()
