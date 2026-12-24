import unittest,tempfile,pathlib,app,admin_config as a
class AdminTest(unittest.TestCase):
 def test_config(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'pilot.sqlite3'
   try:
    a.init();u={'role':'uit','login':'test'};d={'name':'test','kind':'report','payload':{'registry':1,'fields':['title']}}
    with app.connect() as c:self.assertEqual(a.save(c,u,d)['version'],1)
    with app.connect() as c:self.assertEqual(a.save(c,u,d)['version'],2)
    with app.connect() as c:
     self.assertEqual(len(a.listing(c,u)),2);self.assertEqual(a.health(c,u)['database_check'],'ok');self.assertEqual(a.report(c,{'role':'president','login':'p'},'test'),[])
     with self.assertRaises(PermissionError):a.listing(c,{'role':'member','login':'x'})
     with self.assertRaises(ValueError):a.save(c,u,d|{'payload':{'registry':1,'fields':['data']}})
   finally:app.DB=old
