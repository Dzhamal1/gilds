"""DOM suites for Part 10 and Part 12; real browser acceptance is separate."""
import subprocess,unittest
from frontend_paths import TEST_FRONTEND
from dev_node import clean_node_env, node_for_test
class SpecialistDOMTests(unittest.TestCase):
 def test_discipline_and_legal(self):
  self.run_script('test_discipline10_ui.js')
 def test_governance_and_services(self):
  self.run_script('test_governance12_ui.js')
 def run_script(self,name):
  node=node_for_test(self)
  p=subprocess.run([node,str(TEST_FRONTEND/name)],capture_output=True,text=True,encoding='utf-8',timeout=60,env=clean_node_env())
  self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
if __name__=='__main__':unittest.main()
