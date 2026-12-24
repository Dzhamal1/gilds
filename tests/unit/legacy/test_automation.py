import unittest,tempfile,pathlib,app,automation
class AutomationTest(unittest.TestCase):
 def test_queue(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    automation.init()
    with app.connect() as c:
     c.execute("INSERT INTO entries(registry,title,source,owner,data) VALUES(4,'Договор','Тест','КАУ',?)", ('{"end":"2026-01-01"}',))
     self.assertEqual(automation.scan(c,'2026-12-21'),1)
     self.assertEqual(automation.scan(c,'2026-12-21'),1)
     self.assertEqual(c.execute('SELECT count(*) FROM auto_queue').fetchone()[0],1)
     self.assertEqual(len(automation.queue(c,{'role':'president','login':'p'})),1)
     with self.assertRaises(PermissionError):automation.queue(c,{'role':'member','login':'m'})
     c.execute("UPDATE entries SET status='Закрыт'")
     self.assertEqual(automation.scan(c,'2026-12-21'),0)
     self.assertEqual(automation.queue(c,{'role':'president','login':'p'}),[])
   finally:app.DB=old
