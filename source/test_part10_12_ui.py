"""DOM suites for Part 10 and Part 12; real browser acceptance is separate."""
import pathlib,shutil,subprocess,unittest
class SpecialistDOMTests(unittest.TestCase):
 def test_discipline_and_legal(self):
  self.run_script('test_discipline10_ui.js')
 def test_governance_and_services(self):
  self.run_script('test_governance12_ui.js')
 def run_script(self,name):
  node=shutil.which('node')
  if not node:self.skipTest('Node runtime unavailable; browser acceptance separately')
  p=subprocess.run([node,str(pathlib.Path(__file__).parent/name)],capture_output=True,text=True,encoding='utf-8',timeout=60)
  self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
if __name__=='__main__':unittest.main()
