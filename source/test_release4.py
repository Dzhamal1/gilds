import unittest,tempfile,pathlib,app,portal,release4,os
from unittest.mock import patch
class ReleaseTest(unittest.TestCase):
 def test_stage_and_roles(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    release4.init(); u={'login':'u','role':'uit'}; m={'login':'m','role':'member'}
    d={'source':'registry','external_id':'demo','record':{'registry':1,'title':'Demo','source':'test','data':{}}}
    with app.connect() as c:
     i=release4.stage(c,u,d);self.assertEqual(i,release4.stage(c,u,d));self.assertEqual(c.execute('SELECT count(*) FROM entries').fetchone()[0],0)
     with self.assertRaises(PermissionError):release4.stage(c,m,d)
     with self.assertRaises(PermissionError):release4.overview(c,m)
     d['record']['title']='changed'
     with self.assertRaises(ValueError):release4.stage(c,u,d)
     with patch.dict(os.environ,{'GUILD_AI_ENDPOINT':''}):self.assertEqual(release4.public_ai(u,{'topic':'risk'})['mode'],'disabled')
     with self.assertRaises(ValueError):release4.public_ai(u,{'topic':'private text'})
   finally:app.DB=old
