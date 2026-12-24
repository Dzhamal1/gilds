import base64,json,sqlite3,tempfile,unittest,os
from pathlib import Path
import exchange13 as x
from organization import Reject
class Exchange13Tests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,active INT)')
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',[('tech','uit'),('kau','kau'),('other','kau')]);self.c.execute('CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INTEGER,data TEXT)');self.c.executemany('INSERT INTO entries VALUES(?,1,?)',[(1,json.dumps({'inn':'1234567894','subject_type':'organization','registry_number':'SYN-A','source':'Synthetic'})),(2,json.dumps({'inn':'1111111117','subject_type':'organization','registry_number':'SYN-B','source':'Synthetic'}))]);x.init_schema(self.c)
  x.seed(self.c,'tech','uit','eis',1,'stage');x.seed(self.c,'kau','kau','eis',1,'review')
  x.seed(self.c,'other','kau','eis',2,'review')
  self.u={'login':'tech','role':'uit'};self.k={'login':'kau','role':'kau'};self.other={'login':'other','role':'kau'}
 def payload(self,day='2026-12-24',rows=None):
  if rows is None:rows=[{'external_id':'TEST-1','entity_type':'contract','owner_scope':1,'observed_fields':{'organization_inn':'1234567894','title':'Учебный договор','price':'100.00'}}]
  return {'schema_version':1,'source_id':'eis','observed_at':day,'coverage':'partial','rows':rows}
 def request(self,p=None,day='2026-12-24',raw=None):
  raw=raw or json.dumps(p or self.payload(day)).encode()
  return {'passport_version':1,'organization_id':1,'slot':day,'format':'json','filename':'test.json','content_b64':base64.b64encode(raw).decode(),'reason':'Учебная загрузка'}
 def test_staging_scope_idempotency_change(self):
  r=x.stage(self.c,self.u,'eis',self.request());self.assertEqual(r['state'],'valid');self.assertEqual(r['counts']['new_candidate'],1)
  self.assertEqual(x.stage(self.c,self.u,'eis',self.request())['id'],r['id'])
  o=self.c.execute('SELECT id FROM p13_observations').fetchone()[0]
  self.assertEqual(x.observation(self.c,self.k,o)['payload']['title'],'Учебный договор')
  with self.assertRaises(Reject):x.observation(self.c,self.u,o)
  with self.assertRaises(Reject):x.observation(self.c,self.other,o)
  r2=x.stage(self.c,self.u,'eis',self.request(day='2026-12-25'));self.assertEqual(r2['counts']['unchanged'],1)
  p=self.payload('2026-12-26');p['rows'][0]['observed_fields']['price']='200.00'
  r3=x.stage(self.c,self.u,'eis',self.request(p,day='2026-12-26'));self.assertEqual(r3['counts']['changed_candidate'],1)
 def test_conflict_stale_and_failure_preserve_snapshot(self):
  good=x.stage(self.c,self.u,'eis',self.request())
  p=self.payload();p['rows'][0]['observed_fields']['price']='200.00'
  conflict=x.stage(self.c,self.u,'eis',self.request(p));self.assertEqual(conflict['counts']['conflict'],1)
  old=x.stage(self.c,self.u,'eis',self.request(day='2026-12-23'));self.assertEqual(old['counts']['stale'],1)
  bad=x.stage(self.c,self.u,'eis',self.request(day='2026-12-25',raw=b'{broken'));self.assertEqual(bad['state'],'failed');self.assertEqual(bad['last_success_id'],good['id'])
 def test_duplicate_foreign_formula_unknown_and_disabled(self):
  p=self.payload();r=p['rows'][0];p['rows']=[r,r,dict(r,external_id='FOREIGN',owner_scope=2),dict(r,external_id='FORMULA',observed_fields={'title':'=1+1'}),dict(r,external_id='EXTRA',observed_fields={'hidden':'x'})]
  run=x.stage(self.c,self.u,'eis',self.request(p));self.assertEqual(run['state'],'partial');self.assertEqual(run['counts']['duplicate'],1);self.assertEqual(run['counts']['quarantined'],3)
  with self.assertRaises(Reject):x.stage(self.c,self.other,'eis',self.request())
  self.c.execute("UPDATE accounts SET active=0 WHERE login='kau'")
  with self.assertRaises(Reject):x.observation(self.c,self.k,self.c.execute('SELECT id FROM p13_observations WHERE state=\'new_candidate\'').fetchone()[0])
 def test_scope_list_immutable_proof_and_transport_failure(self):
  from unittest.mock import patch
  good=x.stage(self.c,self.u,'eis',self.request())
  status,rows=x.get(self.c,self.other,x.BASE+'/runs',{})
  self.assertEqual(status,200);self.assertEqual(rows['total'],0)
  status,rows=x.get(self.c,self.u,x.BASE+'/runs',{'source_key':['eis']})
  self.assertEqual(status,200);self.assertEqual(rows['total'],1)
  o=self.c.execute('SELECT id FROM p13_observations').fetchone()[0]
  self.assertEqual(x.observation_proof(self.c,o)['package_sha256'],good['sha256'])
  with self.assertRaises(sqlite3.IntegrityError):self.c.execute('UPDATE p13_observations SET payload=? WHERE id=?',('{}',o))
  with patch.object(x,'read_local',side_effect=FileNotFoundError):
   failure=x.stage_file(self.c,self.u,'eis',1,1,'2026-12-25','missing.json','Проверка')
  self.assertEqual(failure['error_code'],'source_unavailable');self.assertIsNone(failure['sha256']);self.assertEqual(failure['last_success_id'],good['id'])
 def test_exact_native_identity_required_for_every_org_source(self):
  x.seed(self.c,'tech','uit','fns',1,'stage')
  def row(ext,fields):return {'external_id':ext,'entity_type':'organization_observation','owner_scope':1,'observed_fields':fields}
  packet={'schema_version':1,'source_id':'fns','observed_at':'2026-12-24','coverage':'partial','rows':[row('absent',{'ogrn':'1234567890123'}),row('foreign',{'organization_inn':'1111111117','name':'Foreign'}),row('unavailable_ogrn',{'organization_inn':'1234567894','ogrn':'1234567890123'}),row('valid',{'organization_inn':'1234567894','name':'Synthetic'})]}
  r=x.stage(self.c,self.u,'fns',self.request(packet));self.assertEqual(r['counts']['quarantined'],3);self.assertEqual(r['counts']['new_candidate'],1)
  self.assertEqual(self.c.execute("SELECT count(*) FROM p13_observations WHERE state='quarantined' AND (payload IS NOT NULL OR external_id IS NOT NULL)").fetchone()[0],0)
 def test_actual_legal_org_scope_revocation_and_no_legacy_role(self):
  import legal10
  from unittest.mock import patch
  self.c.execute('CREATE TABLE access_appointments(id INTEGER PRIMARY KEY)')
  legal10.init_schema(self.c)
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',[('law_a','legal_counsel'),('law_b','legal_lead'),('legacy','legal')])
  active=legal10.seed_scope(self.c,'law_a','legal_counsel','organization',1)
  legal10.seed_scope(self.c,'law_b','legal_lead','organization',2)
  a={'login':'law_a','role':'legal_counsel'};b={'login':'law_b','role':'legal_lead'}
  x.seed(self.c,a['login'],a['role'],'bankruptcy',1,'review')
  x.seed(self.c,b['login'],b['role'],'bankruptcy',1,'review') # source grant alone cannot expand native scope
  x.seed(self.c,a['login'],a['role'],'law',0,'review')
  with self.assertRaises(ValueError):x.seed(self.c,'legacy','legal','law',0,'review')
  # Isolate access role gate; actual legal10 scope and revocation implementation is exercised.
  with patch.object(x.access,'has_role',side_effect=lambda c,u:bool(legal10.scopes(c,u))):
   self.assertTrue(x.allowed(self.c,a,'bankruptcy',1,'review'))
   self.assertFalse(x.allowed(self.c,b,'bankruptcy',1,'review'))
   self.assertTrue(x.allowed(self.c,a,'law',0,'review'))
   legal10.revoke_scope(self.c,active,'Учебный отзыв')
   self.assertFalse(x.allowed(self.c,a,'bankruptcy',1,'review'))
   self.assertFalse(x.allowed(self.c,a,'law',0,'review'))
 def test_csv_and_path_boundary(self):
  raw=b'external_id,entity_type,owner_scope,organization_inn,title\nT1,contract,1,1234567894,Test\n'
  d=self.request(raw=raw);d.update(format='csv',filename='test.csv')
  self.assertEqual(x.stage(self.c,self.u,'eis',d)['counts']['new_candidate'],1)
  with self.assertRaises((ValueError,Reject)):x.stage_file(self.c,self.u,'eis',1,1,'2026-12-24','../x.csv','Test')
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'test.csv').symlink_to('/etc/passwd')
   with self.assertRaises((ValueError,Reject)):x.read_local(root,'test.csv')
 def test_scoped_run_page_no_row_queries_or_raw_blob(self):
  def listing():
   traces=[];self.c.set_trace_callback(traces.append)
   try:code,result=x.get(self.c,self.u,x.BASE+'/runs',{'limit':'100'})
   finally:self.c.set_trace_callback(None)
   self.assertEqual(code,200)
   self.assertTrue(all('content' not in r and 'observations' not in r for r in result['items']))
   return result,[q for q in traces if q.lstrip().upper().startswith(('SELECT','WITH'))]
  first=x.stage(self.c,self.u,'eis',self.request())
  a,qa=listing()
  for i in range(1,41):
   p=self.payload(f'2026-11-{1+i%29:02d}')
   p['rows'][0]['external_id']='SYNTH-'+str(i)
   x.stage(self.c,self.u,'eis',self.request(p,day='2026-12-24'))
  b,qb=listing()
  self.assertEqual((a['total'],b['total']),(1,41))
  self.assertEqual(len(b['items']),41)
  self.assertTrue(all(r['last_success_id']==first['id'] for r in b['items']))
  print('P13 exchange runs SQL SELECT 1→41',len(qa),len(qb))
  self.assertLessEqual(len(qb),len(qa)+2)
  self.assertFalse(any('SELECT * FROM p13_runs' in q or 'content' in q.split('FROM')[0] for q in qb))
  self.assertEqual(x.get(self.c,self.other,x.BASE+'/runs',{})[1]['total'],0)
 def test_source_page_batch_queries(self):
  def listing():
   traces=[];self.c.set_trace_callback(traces.append)
   try:code,result=x.get(self.c,self.u,x.BASE+'/sources',{'limit':'100'})
   finally:self.c.set_trace_callback(None)
   self.assertEqual(code,200);return len(traces),result
  a,r=listing();self.assertEqual(r['total'],1)
  for n in range(2,32):x.seed(self.c,'tech','uit','eis',n,'stage')
  b,r=listing();self.assertEqual(r['total'],31)
  self.assertEqual(len(r['items']),31)
  self.assertTrue(all(p['capabilities']=={'stage':True,'review':False} for p in r['items']))
  print('P13 exchange sources SQL 1→31',a,b)
  self.assertLessEqual(b,a+3)
if __name__=='__main__':unittest.main()
