import unittest,tempfile,pathlib,app,portal,staff
class StaffTest(unittest.TestCase):
 def test_isolation_and_profile(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    staff.init()
    for login,role in [('a','kau'),('b','legal'),('u','uit'),('m','member')]:portal.add_user(login,role,'synthetic-password')
    a={'login':'a','role':'kau'};b={'login':'b','role':'legal'};u={'login':'u','role':'uit'};m={'login':'m','role':'member'}
    with app.connect() as c:
     i=staff.plan(c,a,{'day':'2027-01-01','title':'test'});self.assertEqual(len(staff.dashboard(c,a)['plan']),1);self.assertEqual(staff.dashboard(c,b)['plan'],[])
     with self.assertRaises(PermissionError):staff.complete(c,b,{'id':i,'done':True})
     with self.assertRaises(PermissionError):staff.dashboard(c,m)
     with self.assertRaises(PermissionError):staff.profile(c,a,{})
     staff.profile(c,u,{'login':'a','display_name':'Test','order_ref':'DEMO','duties':'Test'});self.assertEqual(staff.dashboard(c,a)['profile']['order_ref'],'DEMO');staff.complete(c,a,{'id':i,'done':True})
   finally:app.DB=old
