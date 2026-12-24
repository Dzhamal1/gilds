import base64,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,access,organization as org,contracts,portfolio8,import8
import exchange13 as x,exchange13_bridge as b
from organization import Reject
class BridgeTests(unittest.TestCase):
 def setUp(self):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);old=app.DB;app.DB=Path(temp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART08':'1','GUILD_PART13':'1'});env.start();self.addCleanup(env.stop)
  access.init();portfolio8.init();import8.init();x.init();b.init()
  self.c=app.connect();self.addCleanup(self.c.close)
  c=self.c;roles={'uit':'uit','ka':'kau','chief':'kau','other':'kau','apu':'apu'}
  self.users={k:{'login':k,'role':v} for k,v in roles.items()}
  for k,v in roles.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(k,v,'00','synthetic'))
  self.a=org.seed(c,'Synthetic Alpha',{'inn':'1234567894','registry_number':'IMP-A','subject_type':'organization','source':'Synthetic'})
  self.other=org.seed(c,'Synthetic Beta',{'inn':'1111111117','registry_number':'IMP-B','subject_type':'organization','source':'Synthetic'})
  for k,o in [('ka',self.a),('chief',self.a),('other',self.other),('apu',self.a)]:access.seed_assignment(c,k,roles[k],'organization',o,approve=k=='chief')
  access.seed_assignment(c,'uit','uit','global',None)
  x.seed(c,'uit','uit','eis',self.a,'stage');x.seed(c,'ka','kau','eis',self.a,'review');x.seed(c,'chief','kau','eis',self.a,'review');x.seed(c,'other','kau','eis',self.other,'review')
  x.seed(c,'uit','uit','fns',self.a,'stage');x.seed(c,'apu','apu','fns',self.a,'review')
  data={'organization':self.a,'source':'ЕИС','external_id':'EIS-SYNTHETIC-1','eis_id':'EIS-SYNTHETIC-1','number':'Study-1','date':'2026-01-01','subject':'Study','customer':'Study','price':'1000.00','currency':'RUB','start':'2026-01-01','end':'2027-01-01'}
  self.contract=contracts.insert(c,4,'Synthetic contract',contracts.normalize(4,data),'ka','Fixture','confirmed')
  c.commit()
 def obs(self,price='1100.00',day='2026-12-24',ext='EIS-SYNTHETIC-1',source='eis',fields=None):
  p={'schema_version':1,'source_id':source,'observed_at':day,'coverage':'partial','rows':[{'external_id':ext,'entity_type':'contract' if source=='eis' else 'organization_observation','owner_scope':self.a,'observed_fields':fields or {'organization_inn':'1234567894','price':price}}]}
  raw=base64.b64encode(json.dumps(p).encode()).decode();r=x.stage(self.c,self.users['uit'],source,{'passport_version':1,'organization_id':self.a,'slot':day,'format':'json','filename':'test.json','content_b64':raw,'reason':'Synthetic'})
  return x.raw_observation(self.c,self.c.execute('SELECT id FROM p13_observations WHERE run_id=?',(r['id'],)).fetchone()[0])
 def body(self,o):return {'version':o['version'],'sha256':o['sha256'],'reason':'Synthetic owner review'}
 def test_native_preview_proposal_confirmation_and_scope(self):
  c=self.c;o=self.obs();u=self.users['ka'];link=b.stage_native(c,u,o['id'],self.body(o))
  self.assertEqual(link['state'],'pending_native');self.assertEqual(b.stage_native(c,u,o['id'],self.body(o))['id'],link['id'])
  self.assertEqual(contracts.data(contracts.raw(c,self.contract,4))['price'],'1000.00')
  with self.assertRaises(Reject):b.link_detail(c,self.users['other'],link['id'])
  with self.assertRaises(Reject):b.link_detail(c,self.users['uit'],link['id'])
  status,r=import8.post(c,u,f"/api/import8/{link['native_batch_id']}/rows/{link['native_row_id']}/review",{'version':1,'action':'confirm','reason':'Synthetic review'})
  self.assertEqual(status,200,r);self.assertEqual(r['state'],'proposal_created')
  d=b.refresh_native_status(c,u,link['id'],{'version':link['version'],'reason':'Read native'})
  self.assertEqual(d['state'],'pending_native');self.assertEqual(d['native_request_id'],r['request_id'])
  status,_=contracts.post(c,u,f"/api/contracts/{self.contract}/changes/{r['request_id']}/review",{'version':1,'action':'confirm','reason':'Bad'})
  self.assertEqual(status,403)
  status,result=contracts.post(c,self.users['chief'],f"/api/contracts/{self.contract}/changes/{r['request_id']}/review",{'version':1,'action':'confirm','reason':'Independent synthetic'})
  self.assertEqual(status,200,result)
  final=b.refresh_native_status(c,u,link['id'],{'version':d['version'],'reason':'Verify confirmed'})
  self.assertEqual(final['state'],'native_applied');self.assertEqual(contracts.data(contracts.raw(c,self.contract,4))['price'],'1100.00')
 def test_conflict_after_preview_blocks_native_review_without_change(self):
  c=self.c;u=self.users['ka'];o=self.obs();l=b.stage_native(c,u,o['id'],self.body(o))
  self.assertEqual(self.obs(price='1200.00')['state'],'conflict')
  path=f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review"
  code,r=import8.post(c,u,path,{'version':1,'action':'confirm','reason':'Synthetic review'})
  self.assertEqual(code,409,r);self.assertEqual(c.execute('SELECT count(*) FROM co_requests').fetchone()[0],0)
  self.assertEqual(contracts.data(contracts.raw(c,self.contract,4))['price'],'1000.00')
  self.assertEqual(b.link_detail(c,u,l['id'])['source_current'],False)
  self.assertEqual(import8.post(c,u,path,{'version':1,'action':'return','reason':'Reconcile conflict'})[0],200)
 def test_conflict_after_proposal_blocks_final_confirm_and_allows_reject(self):
  c=self.c;u=self.users['ka'];o=self.obs();l=b.stage_native(c,u,o['id'],self.body(o));path=f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review"
  code,r=import8.post(c,u,path,{'version':1,'action':'confirm','reason':'Synthetic review'});self.assertEqual(code,200,r)
  self.assertEqual(self.obs(price='1200.00')['state'],'conflict')
  req=f"/api/contracts/{self.contract}/changes/{r['request_id']}/review";chief=self.users['chief']
  code,r=contracts.post(c,chief,req,{'version':1,'action':'confirm','reason':'Independent synthetic'});self.assertEqual(code,409,r)
  self.assertEqual(contracts.data(contracts.raw(c,self.contract,4))['price'],'1000.00')
  self.assertEqual(contracts.post(c,chief,req,{'version':1,'action':'reject','reason':'Source conflict'})[0],200)
 def test_valid_native_application_remains_historical_after_later_conflict(self):
  c=self.c;u=self.users['ka'];o=self.obs();l=b.stage_native(c,u,o['id'],self.body(o))
  code,r=import8.post(c,u,f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review",{'version':1,'action':'confirm','reason':'Synthetic review'});self.assertEqual(code,200,r)
  code,r=contracts.post(c,self.users['chief'],f"/api/contracts/{self.contract}/changes/{r['request_id']}/review",{'version':1,'action':'confirm','reason':'Independent synthetic'});self.assertEqual(code,200,r)
  self.obs(price='1200.00')
  final=b.refresh_native_status(c,u,l['id'],{'version':l['version'],'reason':'Verify historical'})
  self.assertEqual(final['state'],'native_applied');self.assertTrue(final['actual_verified']);self.assertTrue(final['historical']);self.assertFalse(final['source_current'])
  self.assertEqual(contracts.data(contracts.raw(c,self.contract,4))['price'],'1100.00')
 def test_revoked_original_source_grant_blocks_other_native_reviewer(self):
  c=self.c;u=self.users['ka'];o=self.obs();l=b.stage_native(c,u,o['id'],self.body(o))
  c.execute("UPDATE p13_grants SET revoked_at=? WHERE login='ka' AND source_key='eis'",(x.now(),))
  code,r=import8.post(c,self.users['chief'],f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review",{'version':1,'action':'confirm','reason':'Synthetic other review'})
  self.assertIn(code,(403,404,409),r);self.assertEqual(c.execute('SELECT count(*) FROM co_requests').fetchone()[0],0)
 def test_regrant_does_not_resurrect_stale_native_preview(self):
  c=self.c;u=self.users['ka'];o=self.obs();l=b.stage_native(c,u,o['id'],self.body(o))
  c.execute("UPDATE p13_grants SET revoked_at=? WHERE login='ka' AND source_key='eis'",(x.now(),))
  x.seed(c,'ka','kau','eis',self.a,'review')
  self.assertTrue(x.allowed(c,u,'eis',self.a,'review'))
  code,r=import8.post(c,u,f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review",{'version':1,'action':'confirm','reason':'Synthetic review after regrant'})
  self.assertIn(code,(403,404,409),r);self.assertEqual(c.execute('SELECT count(*) FROM co_requests').fetchone()[0],0)
 def test_stale_observation_and_observation_only(self):
  o=self.obs();self.obs(price='1200.00',day='2026-12-25')
  with self.assertRaises(Reject):b.stage_native(self.c,self.users['ka'],o['id'],self.body(o))
  q=self.obs(source='fns',ext='ORG-SYNTHETIC',fields={'organization_inn':'1234567894','name':'Synthetic'})
  l=b.stage_native(self.c,self.users['apu'],q['id'],self.body(q));self.assertEqual(l['state'],'observation_only');self.assertIsNone(l['native_row_id'])
 def test_new_draft_not_applied_and_technical_counts_mask(self):
  fields={'organization_inn':'1234567894','title':'Synthetic new','subject':'Study','number':'Study-2','date':'2026-01-02','customer':'Study','price':'300.00','currency':'RUB','start':'2026-01-02','end':'2027-01-02','eis_id':'EIS-SYNTHETIC-NEW'}
  o=self.obs(ext='EIS-SYNTHETIC-NEW',fields=fields);u=self.users['ka'];l=b.stage_native(self.c,u,o['id'],self.body(o))
  before=self.c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0]
  code,native=import8.post(self.c,u,f"/api/import8/{l['native_batch_id']}/rows/{l['native_row_id']}/review",{'version':1,'action':'confirm','reason':'Synthetic review'})
  self.assertEqual(code,200,native);self.assertEqual(native['state'],'draft_created')
  self.assertEqual(self.c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],before+1)
  d=b.refresh_native_status(self.c,u,l['id'],{'version':l['version'],'reason':'Verify draft'})
  self.assertEqual(d['state'],'pending_native');self.assertFalse(d['actual_verified'])
  tech=b.reconcile_counts(self.c,self.users['uit'],o['run_id']);self.assertIsNone(tech['native_counts'])
 def test_same_day_conflict_and_repeated_payload_no_second_preview(self):
  o=self.obs();u=self.users['ka'];l=b.stage_native(self.c,u,o['id'],self.body(o));again=self.obs(day='2026-12-25')
  second=b.stage_native(self.c,u,again['id'],self.body(again));self.assertEqual(second['state'],'observation_only')
  self.assertEqual(self.c.execute('SELECT count(*) FROM import_batches8').fetchone()[0],1)
  pending=self.obs(price='1300.00',day='2026-12-26');conflict=self.obs(price='1400.00',day='2026-12-26')
  self.assertEqual(conflict['state'],'conflict')
  with self.assertRaises(Reject):b.stage_native(self.c,u,pending['id'],self.body(pending))
 def test_hash_cas_and_scope_report(self):
  o=self.obs();u=self.users['ka'];bad=self.body(o)|{'sha256':'0'*64}
  with self.assertRaises(Reject):b.stage_native(self.c,u,o['id'],bad)
  l=b.stage_native(self.c,u,o['id'],self.body(o))
  with self.assertRaises(Reject):b.refresh_native_status(self.c,u,l['id'],{'version':999,'reason':'Bad version'})
  report=b.reconcile_counts(self.c,u,o['run_id']);self.assertEqual(report['native_counts']['pending_native'],1)
  with self.assertRaises(Reject):b.reconcile_counts(self.c,self.users['other'],o['run_id'])
if __name__=='__main__':unittest.main()
