import os,sqlite3,tempfile,shutil,unittest
from pathlib import Path
from unittest.mock import patch
import reference13 as ref
class ReferenceTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
  self.env=patch.dict(os.environ,{'GUILD_PART13':'1'});self.env.start()
  self.roles=patch('reference13.access.has_role',side_effect=lambda c,u:bool(u and u['login']!='revoked'));self.roles.start()
  self.appts=patch('reference13.access.appointment_rows',return_value=[{'scope_kind':'organization'}]);self.app_mock=self.appts.start()
  self.narrow=patch('reference13._narrow',return_value=False);self.narrow_mock=self.narrow.start()
 def tearDown(self):
  self.narrow.stop();self.appts.stop();self.roles.stop();self.env.stop();self.c.close()
 def get(self,role,path,q=None,login='user'):
  return ref.get(self.c,{'role':role,'login':login},ref.BASE+'/'+path,q or {})
 def test_counts_real_historical_and_immutable(self):
  self.c.execute('CREATE TABLE entries(id INTEGER, data TEXT)');self.c.execute("INSERT INTO entries VALUES(1,'synthetic')")
  r=self.get('president','summary');self.assertEqual(r[0],200);self.assertEqual(len(r[1]['metrics']),4);self.assertEqual(r[1]['organizations_total'],40)
  self.assertEqual(self.get('president','documents')[1]['total'],84)
  rows=self.get('apu','organizations',{'limit':['1']})[1];self.assertEqual(rows['total'],40);self.assertIsNone(rows['items'][0]['membership_status']);self.assertFalse(rows['items'][0]['current_status_verified']);self.assertEqual(self.c.execute('SELECT * FROM entries').fetchone()[1],'synthetic')
  r=self.get('apu','organizations',{'q':[rows['items'][0]['inn']]})[1];self.assertEqual(r['total'],1)
 def test_scope_and_current_role(self):
  for role in ('member','kau','uit','finance_chief','legal_counsel','dk_participant','guild_agent'):
   self.assertEqual(self.get(role,'organizations')[0],403);self.assertEqual(self.get(role,'organizations/GUILD-PUBLIC-001')[0],404)
  self.assertEqual(self.get('president','summary',login='revoked')[0],403);self.assertEqual(ref.get(self.c,None,ref.BASE+'/summary',{})[0],401)
  self.app_mock.return_value=[];self.assertEqual(self.get('apu','organizations')[0],403)
  self.app_mock.return_value=[{}];self.narrow_mock.return_value=True;self.assertEqual(self.get('apu','organizations')[0],403)
 def test_categories_docs_file_and_tech(self):
  self.assertEqual(self.get('uit','documents')[0],403);self.assertEqual(self.get('uit','sources')[0],200)
  self.assertEqual(len(self.get('finance_chief','summary')[1]['metrics']),2)
  docs=self.get('kau','documents',{'limit':['100']})[1]['items'];self.assertTrue(all(x['category'] in ('control','documents') for x in docs))
  p=next(x for x in docs if x.get('local_file'));self.assertEqual(self.get('kau','documents/'+p['id']+'/file')[2],'application/pdf');self.assertEqual(self.get('member','documents/'+p['id']+'/file')[0],404)
 def test_navigation_uses_single_verified_reference_snapshot(self):
  import next13_integration as integration
  from contextlib import ExitStack
  u={'role':'president','login':'user'}
  out={'registries':[],'notes':[]}
  # Other module views are not part of this test; the real reference files and
  # their hashes are checked by load_snapshot(), as in the actual dashboard.
  with ExitStack() as stack:
   for module in integration.modules()[:-1]:
    if hasattr(module,'get'):stack.enter_context(patch.object(module,'get',return_value=(403,{})))
   load=stack.enter_context(patch.object(ref,'load_snapshot',wraps=ref.load_snapshot))
   integration.append(self.c,u,out)
  self.assertEqual(out['reference13']['organizations_total'],40)
  self.assertEqual({x['section'] for x in out['registries']},{'reference13-summary','reference13-documents','reference13-organizations','reference13-sources'})
  self.assertEqual(load.call_count,1)
 def test_tamper_no_writes_legacy(self):
  with tempfile.TemporaryDirectory() as tmp:
   base=Path(tmp)/'reference13';shutil.copytree(ref.DATA,base);(base/'catalog.json').write_text('{}')
   with patch.object(ref,'DATA',base):self.assertEqual(self.get('president','summary')[0],503)
  self.assertEqual(ref.post(self.c,{'role':'president','login':'user'},ref.BASE+'/organizations',{})[0],405)
  with patch.dict(os.environ,{'GUILD_PART13':'0'}):self.assertEqual(self.get('president','summary')[0],404)
