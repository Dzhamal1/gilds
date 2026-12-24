"""Portable DOM checks; actual browser/Windows acceptance remains separate."""
import subprocess,unittest
from frontend_paths import TEST_FRONTEND
from dev_node import clean_node_env, node_for_test
class Part13DOMTests(unittest.TestCase):
 def test_monitor_etc(self):self.run_js('test_part13_ui.js')
 def test_reference(self):self.run_js('test_reference13_ui.js')
 def run_js(self,name):
  node=node_for_test(self)
  p=subprocess.run([node,str(TEST_FRONTEND/name)],capture_output=True,encoding='utf-8',text=True,timeout=60,env=clean_node_env())
  self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
