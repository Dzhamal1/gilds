import os,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import app,workspace5,analytics,access,suite,part2_launch,part7_launch

class Workspace7Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.addCleanup(setattr,app,'DB',app.DB)
  self.env=patch.dict(os.environ,{},clear=False);self.env.start();self.addCleanup(self.env.stop)
  self.db=Path(self.tmp.name)/part7_launch.DB_NAME;part2_launch.configure_offline(self.db,part6=True);app.DB=self.db;suite.init()
  with app.connect() as c:
   c.execute('BEGIN IMMEDIATE');rows=part7_launch.seed_prior(c)
  part2_launch.configure_offline(self.db,part7=True);suite.init()
  with app.connect() as c:
   c.execute('BEGIN IMMEDIATE');rows=part7_launch.seed(c,rows)
  self.users={r['label']:{'login':r['login'],'role':r['role']} for r in rows}
 def data(self,label,path='/api/workspace5/dashboard',query=None):
  with app.connect() as c:
   f=analytics.get if path.endswith('analytics') else workspace5.get;code,r=f(c,self.users[label],path,query or {});self.assertEqual(code,200,r);return r
 def test_narrow_scope_and_exact_case_count(self):
  for label in ('Кандидат А','Кандидат Б','КК — проверка членства','Бухгалтер — подтверждение платежей','Совет — учебное решение','Секретарь Совета','Заместитель председателя Совета','Генеральный директор — дела членства'):
   d=self.data(label);self.assertEqual({x['section']:x['count'] for x in d['registries']},{'membership7':1});self.assertTrue(d['part07'])
   a=self.data(label,'/api/workspace5/analytics',{'period':['7']});self.assertEqual(a['snapshot']['registries'],d['registries']);self.assertEqual(a['snapshot']['membership_action_count'],d['membership_action_count']);self.assertEqual(len(a['history'][0]['points']),7)
  self.assertEqual(self.data('Президент')['registries'][-3]['count'],2)
 def test_member_cabinet_and_no_other_candidate(self):
  d=self.data('Член А');regs={r['section']:r['count'] for r in d['registries']};self.assertEqual(regs['cabinet7'],1);self.assertEqual(regs['membership7'],0);self.assertEqual(regs['selfcontrol7'],1)
 def test_dashboard_create_capability_matches_authority(self):
  import membership7_access as policy
  for label,u in self.users.items():
   d=self.data(label);a=self.data(label,'/api/workspace5/analytics',{'period':['7']})['snapshot']
   with app.connect() as c: expected=bool(policy.can_create_case(c,u) and any(x['section']=='membership7' for x in d['registries']))
   self.assertEqual(d.get('membership_can_create',False),expected,label)
   self.assertEqual(a.get('membership_can_create',False),expected,label)
  self.assertTrue(self.data('Кандидат А')['membership_can_create'])
  self.assertFalse(self.data('Президент')['membership_can_create'])
 def test_old_mode_not_adding_new_sections(self):
  os.environ.pop('GUILD_PART07');d=self.data('Президент');self.assertNotIn('part07',d);self.assertNotIn('membership7',{r['section'] for r in d['registries']})

if __name__=='__main__':unittest.main()
