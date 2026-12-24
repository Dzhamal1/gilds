import unittest,tempfile,pathlib,app,security as s,sqlite3
class Test(unittest.TestCase):
 def test_boundary(self):
  with tempfile.TemporaryDirectory() as t:
   old=app.DB;app.DB=pathlib.Path(t)/'test.db'
   try:
    s.init();u={'role':'uit','login':'u'};v={'role':'kau','login':'v'};d={'source':'edo','external_id':'DEMO-1','event':'contract_update'}
    with app.connect() as c:
     with self.assertRaises(PermissionError):s.ingest(c,u,d)
     with self.assertRaises(PermissionError):s.switch(c,v,{'enabled':True})
     s.switch(c,u,{'enabled':True})
     with self.assertRaises(ValueError):s.ingest(c,u,d|{'secret':'x'})
     self.assertFalse(s.ingest(c,u,d)['duplicate']);self.assertTrue(s.ingest(c,u,d)['duplicate'])
     s.switch(c,u,{'enabled':False})
     with self.assertRaises(PermissionError):s.ingest(c,u,d)
    p=s.backup(pathlib.Path(t)/'copy.db')
    with sqlite3.connect(p,factory=app.ClosingConnection) as c:self.assertEqual(c.execute('SELECT count(*) FROM integration_inbox').fetchone()[0],1)
    with self.assertRaises(FileExistsError):s.backup(p)
   finally:app.DB=old
