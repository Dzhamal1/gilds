import unittest,tempfile,pathlib,app,member,portal
class MemberTest(unittest.TestCase):
 def test_isolation(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    member.init()
    for login in ['a','b','viewer']:portal.add_user(login,'member','synthetic-password')
    with app.connect() as c:
     ids=[app.create(c,{'registry':1,'title':x,'source':'demo','data':{'inn':x,'registry_number':x}}) for x in ['A','B']]
     member.bind(c,'a',ids[0],True);member.bind(c,'b',ids[1],True);member.bind(c,'viewer',ids[0],False)
     a={'login':'a','role':'member'};b={'login':'b','role':'member'};v={'login':'viewer','role':'member'}
     d={'kind':'appeal','subject':'Тест','text':'Секрет A'};rid=member.submit(c,a,d);self.assertEqual(rid,member.submit(c,a,d));self.assertIn('Секрет A',str(member.dashboard(c,a)));self.assertNotIn('Секрет A',str(member.dashboard(c,b)))
     with self.assertRaises(PermissionError):member.submit(c,v,d)
     with self.assertRaises(ValueError):member.submit(c,a,d|{'organization':ids[1]})
     with self.assertRaises(PermissionError):member.dashboard(c,{'login':'a','role':'agent'})
   finally:app.DB=old
