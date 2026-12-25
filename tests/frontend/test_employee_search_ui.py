"""E1.3: работа поиска с разрешённым маршрутом и неполной выборкой."""
import subprocess,unittest
from frontend_paths import TEST_FRONTEND
from dev_node import clean_node_env,node_for_test

class EmployeeSearchDOMTests(unittest.TestCase):
 def test_search_navigation(self):
  p=subprocess.run([node_for_test(self),str(TEST_FRONTEND/'test_employee_search_ui.js')],capture_output=True,encoding='utf-8',timeout=30,env=clean_node_env())
  self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
