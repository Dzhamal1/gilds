import unittest,tempfile,pathlib,app,management
class ManagementTest(unittest.TestCase):
 def test_scope_and_signals(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    management.init()
    with app.connect() as c:
     c.execute("INSERT INTO entries(registry,title,source,owner,deadline,data) VALUES(4,'Договор','Тест','КАУ','2026-01-01',?)", ('{"end":"2026-01-01","previous_contract":1}',))
     d=management.dashboard(c,{'login':'p','role':'president'},'2026-12-21')
     self.assertEqual(len(d['signals']),3)
     with self.assertRaises(PermissionError):management.dashboard(c,{'login':'m','role':'member'})
     c.execute("UPDATE entries SET status='Закрыт'")
     self.assertEqual(management.dashboard(c,{'login':'p','role':'president'},'2026-12-21')['signals'],[])
   finally:app.DB=old
