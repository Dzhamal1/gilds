import unittest,tempfile,pathlib,app,member_release as r,member_next as n
class ReleaseTest(unittest.TestCase):
 def test_batch_and_document_isolation(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    r.init()
    with app.connect() as c:
     ids=[app.create(c,{'registry':1,'title':x,'source':'demo','data':{'inn':x,'registry_number':x}}) for x in ('A','B')]
     tokens=r.bulk_invite(c,{'role':'uit','login':'uit'},[{'org':i,'login':x} for i,x in zip(ids,('demo-a','demo-b'))])
     for x in tokens:n.activate(c,x['token'],'synthetic-password')
     a={'role':'member','login':'demo-a'};b={'role':'member','login':'demo-b'}
     n.submit(c,a,{'kind':'legal','subject':'test','text':'test'});rid=n.requests(c,a)[0]['id'];n.attach(c,a,{'request':rid,'name':'test.txt','content':'dGVzdA=='})
     self.assertEqual(r.documents(c,a,rid)[0]['content'],'dGVzdA==')
     with self.assertRaises(PermissionError):r.documents(c,b,rid)
     with self.assertRaises(PermissionError):r.bulk_invite(c,a,[])
   finally:app.DB=old
