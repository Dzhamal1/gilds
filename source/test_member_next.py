import unittest,tempfile,pathlib,app,member_next as n
class NextTest(unittest.TestCase):
 def test_flow(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    n.init()
    with app.connect() as c:
     org=app.create(c,{'registry':1,'title':'A','source':'demo','data':{'inn':'A','registry_number':'A'}})
     token=n.invite(c,{'role':'uit','login':'uit'},org,'demo-a');n.activate(c,token,'synthetic-password')
     with self.assertRaises(PermissionError):n.activate(c,token,'synthetic-password')
     u={'role':'member','login':'demo-a'};n.submit(c,u,{'kind':'legal','subject':'test','text':'test'});r=n.requests(c,u)[0]
     with self.assertRaises(PermissionError):n.respond(c,{'role':'apu'},{'id':r['id'],'status':'answered','response':'test'})
     n.respond(c,{'role':'legal'},{'id':r['id'],'status':'answered','response':'test'});self.assertEqual(n.requests(c,u)[0]['status'],'answered')
     n.attach(c,u,{'request':r['id'],'name':'test.txt','content':'dGVzdA=='})
     self.assertEqual(n.notices(c,u),[])
   finally:app.DB=old
