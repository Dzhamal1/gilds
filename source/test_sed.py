import unittest,tempfile,pathlib,app,portal,sed,base64
class SedTest(unittest.TestCase):
 def test_lifecycle(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    sed.init()
    for login in ('a','b','c'):portal.add_user(login,'uit','test-password-123')
    a,b,c=[{'login':x,'role':'uit'} for x in ('a','b','c')]
    with app.connect() as db:
     i=sed.create(db,a,{'kind':'Входящий','title':'Тест','reviewer':'b','deadline':'2027-01-01','body':'Текст'})
     with self.assertRaises(PermissionError):sed.detail(db,c,{'id':i})
     self.assertEqual(sed.revise(db,a,{'id':i,'body':'Редакция'}),2)
     j=sed.attach(db,a,{'id':i,'name':'test.txt','content':base64.b64encode(b'test').decode()})
     self.assertEqual(sed.download(db,b,{'id':i,'attachment':j})['content'],'dGVzdA==')
     for u,action in [(a,'submit'),(b,'return'),(a,'submit'),(b,'approve'),(a,'register'),(a,'archive')]:sed.transition(db,u,{'id':i,'action':action,'note':'Тест'})
     with self.assertRaises(PermissionError):sed.revise(db,a,{'id':i,'body':'Нет'})
     self.assertEqual(sed.detail(db,b,{'id':i})['document']['state'],'archived')
     with self.assertRaises(PermissionError):sed.listing(db,{'login':'m','role':'member'})
   finally:app.DB=old
