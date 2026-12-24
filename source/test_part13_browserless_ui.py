"""Portable DOM checks; actual browser/Windows acceptance remains separate."""
import pathlib,shutil,subprocess,unittest
class Part13DOMTests(unittest.TestCase):
 def test_monitor_etc(self):self.run_js('test_part13_ui.js')
 def test_reference(self):self.run_js('test_reference13_ui.js')
 def run_js(self,name):
  node=shutil.which('node')
  if not node:self.skipTest('Node runtime unavailable; browser acceptance separately')
  p=subprocess.run([node,str(pathlib.Path(__file__).parent/name)],capture_output=True,encoding='utf-8',text=True,timeout=60)
  self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
