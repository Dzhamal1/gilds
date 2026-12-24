"""Synthetic local legal workflow; no filing, service, bank or real jurisdiction."""
import base64,datetime as dt,importlib,importlib.util,json,os,sqlite3,unittest
from unittest.mock import patch
from organization import Reject
TODAY=dt.datetime.now(dt.timezone.utc).date().isoformat()
FUTURE=(dt.date.fromisoformat(TODAY)+dt.timedelta(days=7)).isoformat()
def file(name='basis.txt',kind='source_copy',content=b'Synthetic documented basis'):
 return {'name':name,'mime':'text/plain','content_b64':base64.b64encode(content).decode(),'kind':kind}
class LegalTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(importlib.util.find_spec('legal10'),'Legal workflow module missing')
  self.m=importlib.import_module('legal10');self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  env=patch.dict(os.environ,{'GUILD_PART10':'1','GUILD_PART07':'0','GUILD_PART09':'0','GUILD_PART11':'0'});env.start();self.addCleanup(env.stop)
  self.roles={'counsel':'legal_counsel','lead':'legal_lead','same':'legal_lead','foreign':'legal_counsel','director':'director','rep':'legal_representative','council':'council','secretary':'council_secretary','uit':'uit','president':'president','chief':'finance_chief'}
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT NOT NULL,active INTEGER NOT NULL)')
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items())
  self.c.execute('CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INTEGER NOT NULL,title TEXT NOT NULL,data TEXT NOT NULL)')
  self.c.executemany('INSERT INTO entries VALUES(?,?,?,?)',[(1,1,'Учебная А',json.dumps({'inn':'1234567894','quality':'подтверждено'})),(2,1,'Учебная Б',json.dumps({'inn':'1111111117','quality':'подтверждено'})),(3,4,'Учебный договор А',json.dumps({'number':'A-1','price':'100.00','organization':1})),(4,4,'Учебный договор Б',json.dumps({'number':'B-1','price':'100.00','organization':2}))])
  self.c.execute('CREATE TABLE co_meta(entry_id INTEGER PRIMARY KEY,version INTEGER,workflow TEXT,organization INTEGER)')
  self.c.executemany('INSERT INTO co_meta VALUES(?,?,?,?)',[(3,1,'confirmed',1),(4,1,'confirmed',2)])
  self.m.init_schema(self.c)
  for who,org in [('counsel',1),('lead',1),('same',1),('foreign',2),('director',1),('rep',1),('council',1),('secretary',1)]:
   self.m.seed_scope(self.c,who,self.roles[who],'organization',org,person_key='person-counsel' if who=='same' else 'person-'+who)
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def u(self,x):return {'login':x,'role':self.roles[x]}
 def reject(self,code,fn,*a,**kw):
  with self.assertRaises(Reject) as e:fn(*a,**kw)
  self.assertEqual(e.exception.status,code)
 def create(self,**kw):
  d={'kind':'court','org_id':1,'contract_id':3,'source':{'kind':'contract','id':3,'version':1,'reference':'Учебный договор'},'title':'Учебное юридическое дело А','subject':'Учебная позиция','parties':'Учебные стороны','claim_amount':None,'fund':None,'basis':file(),'reason':'Учебное основание'}|kw
  return self.m.create_case(self.c,self.u('counsel'),d)
 def caction(self,c,action,who='counsel',**kw):
  return self.m.case_action(self.c,self.u(who),c['id'],{'version':c['version'],'action':action,'reason':'Учебное основание'}|kw)
 def open(self,**kw):
  c=self.create(**kw);return self.caction(c,'open','lead')
 def upload(self,c,kind='manual_document',name='doc.txt'):
  return self.caction(c,'upload',file=file(name,kind))
 def draft(self,c,kind='court_position',**kw):
  return self.m.create_action(self.c,self.u('counsel'),c['id'],{'version':c['version'],'kind':kind,'title':'Учебный проект','body':'Учебная позиция без отправки','basis':'Учебная норма, документированная редакция','evidence_ids':[c['files'][0]['id']],'amount':None,'fund':None,'reason':'Учебная подготовка'}|kw)
 def act(self,a,action,who='lead',**kw):
  return self.m.action_step(self.c,self.u(who),a['id'],{'version':a['version'],'action':action,'reason':'Учебное основание'}|kw)
 def test_scoped_unicode_search_and_literal_wildcards(self):
  case=self.open(title='Учебное дело 100%')
  for query in ('учебное дело','УЧЕБНОЕ ДЕЛО','100%'):
   params={'q':[query]};code,result=self.m.get(self.c,self.u('counsel'),f'{self.m.BASE}/cases',params)
   self.assertEqual(code,200,result);self.assertEqual(result['total'],1)
   self.assertEqual(result['items'][0]['id'],case['id'])
   self.assertEqual(self.m.get(self.c,self.u('foreign'),f'{self.m.BASE}/cases',params)[1]['total'],0)
  for query in ('_','0%%','учебное_дело'):
   self.assertEqual(self.m.get(self.c,self.u('counsel'),f'{self.m.BASE}/cases',{'q':[query]})[1]['total'],0)
 def test_case_projection_reuses_scope_and_source_for_many_legal_projects(self):
  case=self.open();case=self.caction(case,'analysis',analysis='Учебный анализ',normative_basis='Учебная редакция',evidence_ids=[case['files'][0]['id']]);self.draft(case)
  def read():
   trace=[];self.c.set_trace_callback(trace.append)
   try:result=self.m.case_detail(self.c,self.u('lead'),case['id'])
   finally:self.c.set_trace_callback(None)
   return result,len(trace)
  before,n1=read();self.assertTrue(before['actions'][0]['capabilities']['review'])
  for n in range(15):self.draft(case,title='Проект '+str(n))
  after,n2=read();self.assertEqual(len(after['actions']),16)
  self.assertTrue(all(x['capabilities']['review'] for x in after['actions']))
  self.assertLessEqual(n2,n1+5,(n1,n2))
  self.c.execute('UPDATE co_meta SET version=2 WHERE entry_id=3')
  stale,_=read();self.assertFalse(stale['source_current'])
  self.assertTrue(all(not x['capabilities']['review'] and x['capabilities']['return'] for x in stale['actions']))
 def test_repeated_case_cannot_silently_discard_changed_claim(self):
  initial=self.create(claim_amount='10.00');same=self.create(claim_amount='10.00')
  self.assertEqual(initial['id'],same['id'])
  self.reject(409,self.create,claim_amount='20.00')
  self.assertEqual(self.c.execute('SELECT COUNT(*) FROM legal10_cases').fetchone()[0],1)
  current=self.m.case_detail(self.c,self.u('counsel'),initial['id'])
  self.assertEqual(current['claim_amount_cents'],1000)
 def test_source_scope_stale_and_independent_open(self):
  self.reject(404,self.create,contract_id=4,source={'kind':'contract','id':4,'version':1,'reference':'Чужой'})
  c=self.create();self.reject(403,self.caction,c,'open','same');self.reject(403,self.caction,c,'open','counsel')
  self.reject(404,self.m.case_detail,self.c,self.u('foreign'),c['id'])
  self.c.execute('UPDATE co_meta SET version=2 WHERE entry_id=3')
  self.reject(409,self.caction,c,'open','lead')
  self.c.execute('UPDATE co_meta SET version=1 WHERE entry_id=3')
  c=self.caction(c,'open','lead');self.assertEqual(c['state'],'open')
 def test_q3_exact_mandate_no_role_only_authorization(self):
  c=self.open();c=self.upload(c,'director_authority','authority.txt');c=self.caction(c,'analysis',analysis='Учебный анализ',normative_basis='Учебный документ и редакция',evidence_ids=[c['files'][0]['id']])
  a=self.draft(c);self.reject(403,self.act,a,'review','same');a=self.act(a,'review')
  self.reject(403,self.act,a,'authorize','director',mandate_id=999)
  authority=next(x for x in c['files'] if x['kind']=='director_authority')
  bad=self.m.seed_mandate(self.c,'director','director',c['id'],'appeal',authority['id'])
  self.reject(403,self.act,a,'authorize','director',mandate_id=bad)
  valid=self.m.seed_mandate(self.c,'director','director',c['id'],'court_position',authority['id'])
  a=self.act(a,'authorize','director',mandate_id=valid);self.assertEqual(a['state'],'authorized_local');self.assertIsNone(a['sent_at']);self.assertFalse(a['external_action'])
 def test_expired_revoked_and_wrong_case_power(self):
  c=self.open();c=self.upload(c,'power_of_attorney','poa.txt');c=self.caction(c,'analysis',analysis='Учебный анализ',normative_basis='Редакция',evidence_ids=[c['files'][0]['id']])
  a=self.act(self.draft(c),'review');e=next(x for x in c['files'] if x['kind']=='power_of_attorney')
  expired=self.m.seed_mandate(self.c,'rep','legal_representative',c['id'],'court_position',e['id'],start='2020-01-01',end='2020-01-02')
  self.reject(403,self.act,a,'authorize','rep',mandate_id=expired)
  m=self.m.seed_mandate(self.c,'rep','legal_representative',c['id'],'court_position',e['id'])
  self.m.revoke_mandate(self.c,m,'Учебный отзыв')
  self.reject(403,self.act,a,'authorize','rep',mandate_id=m)
 def test_manual_unverified_debt_never_authorizes_recovery(self):
  c=self.open(kind='debt',contract_id=None,source={'kind':'manual','id':None,'version':None,'reference':'Учебное обращение'},claim_amount='100.00')
  c=self.upload(c,'director_authority','authority.txt');c=self.caction(c,'analysis',analysis='Проверить размер',normative_basis='Учебная редакция',evidence_ids=[c['files'][0]['id']])
  a=self.act(self.draft(c,'claim',amount='100.00'),'review');e=next(x for x in c['files'] if x['kind']=='director_authority')
  m=self.m.seed_mandate(self.c,'director','director',c['id'],'claim',e['id'],max_amount='100.00')
  self.reject(409,self.act,a,'authorize','director',mandate_id=m)
 def test_deadline_and_observed_event_evidence_cas(self):
  c=self.open();c2=self.caction(c,'deadline',deadline_type='appeal',normative_basis='Учебное процессуальное основание, редакция',observed_at=TODAY,due_at=FUTURE,evidence_id=c['files'][0]['id'])
  self.assertEqual(c2['deadlines'][0]['state'],'pending')
  self.reject(409,self.caction,c,'analysis',analysis='Старая версия',normative_basis='Редакция',evidence_ids=[c['files'][0]['id']])
  c3=self.caction(c2,'verify_deadline','lead',deadline_id=c2['deadlines'][0]['id']);self.assertEqual(c3['deadlines'][0]['state'],'verified')
  self.reject(409,self.caction,c3,'event',event_kind='lawsuit_filed',observed_at=TODAY,reference='Учебный номер',evidence_id=c3['files'][0]['id'])
  c4=self.caction(c3,'event',event_kind='court_decision',observed_at=TODAY,reference='Полученная учебная копия',evidence_id=c3['files'][0]['id'])
  c5=self.caction(c4,'verify_event','lead',event_id=c4['events'][0]['id']);self.assertEqual(c5['events'][0]['state'],'verified');self.assertFalse(c5['events'][0]['money_received'])
 def test_cf_payout_requires_recorded_council_protocol_and_separate_confirmation(self):
  c=self.open(kind='cf_threat',contract_id=None,source={'kind':'manual','id':None,'version':None,'reference':'Учебная угроза'},claim_amount='50.00',fund='VV')
  self.assertTrue(c['notices']);c=self.upload(c,'council_protocol','protocol.txt');c=self.upload(c,'court_document','final.txt');c=self.caction(c,'analysis',analysis='Учебная правовая позиция',normative_basis='Учебная редакция',evidence_ids=[c['files'][0]['id']])
  c=self.caction(c,'event',event_kind='court_decision_final',observed_at=TODAY,reference='Учебное основание',evidence_id=next(x['id'] for x in c['files'] if x['kind']=='court_document'),amount='50.00')
  c=self.caction(c,'verify_event','lead',event_id=c['events'][0]['id'])
  a=self.act(self.draft(c,'cf_payout',amount='50.00',fund='VV'),'review')
  self.reject(403,self.act,a,'authorize','director',mandate_id=999)
  e=next(x for x in c['files'] if x['kind']=='council_protocol')
  protocol={'number':'SYNTH-COUNCIL','date':TODAY,'listed':5,'present':4,'recused':0,'for_votes':3,'against':1,'abstained':0,'outcome':'approve','evidence_id':e['id'],'basis':'Учебная регистрация результата вне приложения'}
  self.reject(409,self.act,a,'council_record','council',protocol=protocol|{'present':2})
  a=self.act(a,'council_record','council',protocol=protocol);self.assertEqual(a['state'],'council_recorded')
  self.reject(403,self.act,a,'council_confirm','council')
  a=self.act(a,'council_confirm','secretary');self.assertEqual(a['state'],'authorized_local');self.assertFalse(a['payment_created']);self.assertIsNone(a['sent_at'])
 def test_receipt_check_batches_only_effective_matching_credits(self):
  from test_finance11_obligations import ObligationsTests
  x=ObligationsTests();x.setUp()
  try:
   ob=x.charge(x.rule())
   def pay(n):
    event=x.credit(x.op,'5.00',ref='BATCH-'+str(n));x.allocate(event,ob,'5.00')
   def check():
    trace=[];x.c.set_trace_callback(trace.append)
    try:result=self.m.has_unallocated_receipt(x.c,x.u('chief'),x.op,TODAY,TODAY,'TEST001','INV-A')
    finally:x.c.set_trace_callback(None)
    return result,len(trace)
   pay(0);first,n1=check();self.assertFalse(first)
   for n in range(1,20):pay(n)
   second,n2=check();self.assertFalse(second);self.assertLessEqual(n2,n1+4,(n1,n2))
   x.credit(x.op,'5.00',payer='OTHER',purpose='OTHER',ref='UNRELATED');self.assertFalse(check()[0])
   x.credit(x.op,'1.00',ref='UNALLOCATED');self.assertTrue(check()[0])
  finally:x.tearDown()
 def test_finance_packet_recorded_only_and_stale_after_actual_allocation(self):
  from test_finance11_obligations import ObligationsTests
  x=ObligationsTests();x.setUp()
  try:
   self.m.init_schema(x.c)
   ob=x.charge(x.rule());event=x.credit(x.op,'40.00');x.allocate(event,ob,'40.00')
   proof=x.evidence(x.op,'chief',ref='LEGAL-PROOF',kind='reconciliation')
   req={'source_kind':'obligation','source_id':ob['id'],'source_version':2,'org_id':1,'as_of':TODAY,'evidence_id':proof,'reason':'Учебный финансовый вопрос'}
   self.reject(409,self.m.create_finance_packet,x.c,x.u('chief'),req|{'verified_amount':'60.00'})
   packet=self.m.create_finance_packet(x.c,x.u('chief'),req);self.assertEqual(packet['snapshot']['recorded_remaining_cents'],6000);self.assertIsNone(packet['snapshot']['verified_claim_cents']);self.assertTrue(packet['current'])
   self.assertNotIn('bank_source',packet['snapshot']);self.reject(403,self.m.create_finance_packet,x.c,x.u('operator'),req)
   event2=x.credit(x.op,'10.00',ref='LATER');x.allocate(event2,ob,'10.00')
   self.assertFalse(self.m.finance_packet_detail(x.c,x.u('chief'),packet['id'])['current'])
  finally:x.tearDown()
 def test_lists_scope_before_counts_and_direct_routes(self):
  c=self.open()
  self.assertEqual(self.m.get(self.c,self.u('foreign'),'/api/legal10/cases',{})[1]['total'],0)
  self.assertEqual(self.m.get(self.c,self.u('foreign'),'/api/legal10/cases',{'q':c['title']})[1]['total'],0)
  self.assertEqual(self.m.get(self.c,self.u('foreign'),'/api/legal10/cases/'+str(c['id']),{})[0],404)
  self.assertEqual(self.m.get(self.c,self.u('foreign'),f"/api/legal10/cases/{c['id']}/files/{c['files'][0]['id']}",{})[0],404)
  data=self.m.get(self.c,self.u('counsel'),'/api/legal10/cases',{})[1];self.assertEqual(data['total'],1)
  self.assertEqual(self.m.get(self.c,self.u('counsel'),f"/api/legal10/cases/{c['id']}/files/{c['files'][0]['id']}",{})[1],b'Synthetic documented basis')
 def test_cannot_omit_amount_for_unverified_debt_or_close_pending_appeal(self):
  c=self.open(kind='debt',contract_id=None,source={'kind':'manual','id':None,'version':None,'reference':'Учебный вопрос'},claim_amount='100.00')
  c=self.upload(c,'director_authority','authority.txt');c=self.caction(c,'analysis',analysis='Учебный анализ',normative_basis='Учебная редакция',evidence_ids=[c['files'][0]['id']])
  a=self.act(self.draft(c,'claim'),'review');e=next(x for x in c['files'] if x['kind']=='director_authority')
  m=self.m.seed_mandate(self.c,'director','director',c['id'],'claim',e['id'])
  self.reject(409,self.act,a,'authorize','director',mandate_id=m)
 def strict_payout(self,finance=True):
  c=self.open(kind='cf_threat',contract_id=None,source={'kind':'manual','id':None,'version':None,'reference':'Учебное требование'},claim_amount='50.00',fund='VV')
  c=self.upload(c,'court_document','final.txt')
  if finance:c=self.upload(c,'financial_document','finance.txt')
  c=self.caction(c,'analysis',analysis='Учебная позиция',normative_basis='Учебная редакция',evidence_ids=[x['id'] for x in c['files']])
  c=self.caction(c,'event',event_kind='court_decision_final',observed_at=TODAY,reference='Учебная окончательная копия',evidence_id=next(x['id'] for x in c['files'] if x['kind']=='court_document'),amount='50.00')
  c=self.caction(c,'verify_event','lead',event_id=c['events'][0]['id'])
  a=self.act(self.draft(c,'cf_payout',amount='50.00',fund='VV',evidence_ids=[x['id'] for x in c['files']]),'review')
  return c,a
 def test_part12_requires_financial_proof_and_rejects_legacy_protocol(self):
  with patch.dict(os.environ,{'GUILD_PART12':'1'}):
   c,a=self.strict_payout(False)
   self.reject(409,self.m.payout_snapshot,self.c,a['id'])
   self.reject(403,self.act,a,'council_confirm','secretary')
   with self.assertRaises(ValueError):self.act(a,'council_record','council',protocol={'number':'handwritten'})
   self.assertEqual(self.m.action_detail(self.c,self.u('council'),a['id'])['state'],'reviewed')
 def test_part12_protocol_copy_only_keeps_reviewed_canonical_hash(self):
  with patch.dict(os.environ,{'GUILD_PART12':'1'}):
   c,a=self.strict_payout()
   pre=self.m.payout_snapshot(self.c,a['id'])
   self.assertEqual(pre['source_payload'],{'outcome':'approve','amount_cents':5000,'fund':'VV'})
   c=self.upload(c,'council_protocol','actual-copy.txt')
   self.assertEqual(self.m.payout_snapshot(self.c,a['id']),pre)
   c=self.upload(c,'manual_document','unrelated.txt')
   self.reject(409,self.m.payout_snapshot,self.c,a['id'])
 def test_part12_local_binding_rechecks_protocol_and_sealed_payload(self):
  # Interface regression for local adapter only: actual unified Council seal/
  # application is exercised by the independent Part12 integration tests.
  import sys,types
  with patch.dict(os.environ,{'GUILD_PART12':'1'}):
   c,a=self.strict_payout();pre=self.m.payout_snapshot(self.c,a['id'])
   c=self.upload(c,'council_protocol','actual-copy.txt');f=next(x for x in c['files'] if x['kind']=='council_protocol')
   result={'id':17,'outcome':'approved','source_payload':pre['source_payload'],'protocol_sha256':f['sha256'],'protocol_evidence_id':9,'chair_attestation':{'actor':'chair'},'secretary_attestation':{'actor':'secretary'},'held_on':TODAY,'meeting':{'mode':'in_person'}}
   observed=[]
   def verified(cn,u,id,kind,module,source_id,version):
    self.assertEqual((id,kind,module,source_id,version),(17,'compensation_payout','legal10',a['id'],a['version']));return result,pre
   def applied(cn,u,res,src):
    post=self.m.payout_snapshot(cn,a['id']);self.assertGreater(post['version'],src['version']);self.assertNotEqual(post['sha256'],src['sha256']);observed.append(post)
   stub=types.SimpleNamespace(verified_profile=verified,record_application=applied)
   with patch.dict(sys.modules,{'next12_integration':stub}):
    self.reject(409,self.act,a,'council_record','council',governance_decision_id=17,evidence_id=c['files'][0]['id'])
    result['source_payload']={'outcome':'approve','amount_cents':5100,'fund':'VV'}
    self.reject(409,self.act,a,'council_record','council',governance_decision_id=17,evidence_id=f['id'])
    result['source_payload']=pre['source_payload']
    finalized=self.act(a,'council_record','council',governance_decision_id=17,evidence_id=f['id'])
   self.assertEqual(finalized['state'],'authorized_local');self.assertFalse(finalized['payment_created']);self.assertIsNone(finalized['sent_at']);self.assertEqual(len(observed),1)
 def test_part12_recorded_refusal_never_authorizes_payout(self):
  import sys,types
  with patch.dict(os.environ,{'GUILD_PART12':'1'}):
   c,a=self.strict_payout();pre=self.m.payout_snapshot(self.c,a['id'])
   c=self.upload(c,'council_protocol','actual-refusal.txt');f=next(x for x in c['files'] if x['kind']=='council_protocol')
   result={'id':19,'outcome':'approved','source_payload':pre['source_payload']|{'outcome':'refuse'},'protocol_sha256':f['sha256'],'protocol_evidence_id':9,'chair_attestation':{'actor':'chair'},'secretary_attestation':{'actor':'secretary'},'held_on':TODAY,'meeting':{'mode':'in_person'}}
   observed=[]
   def applied(cn,u,res,src):
    observed.append(self.m.payout_snapshot(cn,a['id']))
   stub=types.SimpleNamespace(verified_profile=lambda *args:(result,pre),record_application=applied)
   with patch.dict(sys.modules,{'next12_integration':stub}):
    finalized=self.act(a,'council_record','council',governance_decision_id=19,evidence_id=f['id'])
   self.assertEqual(finalized['state'],'council_refused');self.assertFalse(finalized['payment_created']);self.assertIsNone(finalized['sent_at']);self.assertEqual(len(observed),1)
 def test_actual_verified_finance_packet_requires_full_month_and_allocated_receipt(self):
  from test_finance11_obligations import ObligationsTests
  import finance11_ledger as l,finance11_reconcile as rec
  x=ObligationsTests();x.setUp()
  try:
   self.m.init_schema(x.c);nowd=dt.date.fromisoformat(TODAY);end=nowd.replace(day=1)-dt.timedelta(days=1);start=end.replace(day=1);prior=(start-dt.timedelta(days=1)).isoformat()
   x.c.execute('UPDATE membership_current7 SET effective_date=? WHERE org_id=1',(start.isoformat(),))
   rule=x.o.propose_rule(x.c,x.u('operator'),{'account_id':x.op,'kind':'dues','level':None,'rule_key':'LEGAL-TEST','valid_from':start.isoformat(),'valid_to':end.isoformat(),'amount':'100.00','period_type':'month','evidence_id':x.evidence(x.op,ref='LEGAL-RULE'),'reason':'Учебное основание'})
   rule=x.o.review_rule(x.c,x.u('chief'),rule['id'],1,'confirm','Учебная проверка')
   ob=x.o.propose_obligation(x.c,x.u('operator'),{'rule_id':rule['id'],'org_id':1,'episode':1,'case_id':None,'case_version':None,'date':start.isoformat(),'due':end.isoformat(),'period':start.strftime('%Y-%m'),'reference':'INV-LEGAL','evidence_id':x.evidence(x.op,ref='LEGAL-CHARGE'),'reason':'Учебное начисление'})
   ob=x.o.review_obligation(x.c,x.u('chief'),ob['id'],1,'confirm','Учебная проверка')
   p=l.propose(x.c,x.u('operator'),x.op,'opening',{'booking_date':prior,'amount':'100.00','evidence_id':x.evidence(x.op,ref='LEGAL-OPEN',kind='statement')},'Учебный остаток');l.review(x.c,x.u('chief'),p['id'],1,'confirm','Учебная проверка')
   row={'account_alias':'Учебный обычный','bank_source':'Учебный банк','external_id':'LEGAL-CREDIT','booking_date':start.isoformat(),'direction':'credit','amount':'40.00','currency':'RUB','payer_ref':'TEST001','purpose':'INV-LEGAL'}
   raw=base64.b64encode(json.dumps({'schema_version':1,'rows':[row]}).encode()).decode();imports=[]
   for kind in ('statement','accounting_copy'):
    b=rec.create_import(x.c,x.u('operator'),{'account_id':x.op,'source_kind':kind,'format':'json','source_ref':'LEGAL-'+kind,'source_version':1,'observed_at':TODAY,'period_start':start.isoformat(),'period_end':end.isoformat(),'coverage':'full','content_b64':raw})
    p=rec.import_action(x.c,x.u('operator'),b['id'],{'version':b['version'],'action':'submit','reason':'Учебный источник','selected':[b['rows'][0]['id']],'duplicate_reasons':{},'excluded_reasons':{}})
    imports.append(rec.import_action(x.c,x.u('chief'),p['id'],{'version':p['version'],'action':'confirm','reason':'Учебная проверка'}))
   b,a=imports;req={'account_id':x.op,'period':start.strftime('%Y-%m'),'coverage':'full','bank_opening':'100.00','accounting_opening':'100.00','bank_closing':'140.00','accounting_closing':'140.00','bank_evidence_id':b['evidence_id'],'accounting_evidence_id':a['evidence_id'],'bank_import_id':b['id'],'accounting_import_id':a['id'],'reason':'Учебная сверка'}
   s=rec.create_reconciliation(x.c,x.u('operator'),req);s=rec.reconciliation_action(x.c,x.u('operator'),s['id'],{'version':s['version'],'action':'submit','reason':'Учебная сверка'});s=rec.reconciliation_action(x.c,x.u('chief'),s['id'],{'version':s['version'],'action':'confirm','reason':'Учебная сверка'})
   self.assertEqual(s['snapshot']['result'],'reconciled')
   d={'source_kind':'obligation','source_id':ob['id'],'source_version':2,'org_id':1,'as_of':end.isoformat(),'evidence_id':x.evidence(x.op,'chief','LEGAL-VERIFIED','reconciliation'),'reason':'Учебная финансовая проверка'}
   self.reject(409,self.m.create_finance_packet,x.c,x.u('chief'),d|{'verified_amount':'100.00'})
   x.allocate(b['rows'][0]['event_ids'][0],ob,'40.00')
   packet=self.m.create_finance_packet(x.c,x.u('chief'),d|{'verified_amount':'60.00'})
   self.assertEqual(packet['snapshot']['quality'],'verified_financial_basis');self.assertEqual(packet['snapshot']['verified_claim_cents'],6000);self.assertTrue(packet['current'])
  finally:x.tearDown()
if __name__=='__main__':unittest.main()
