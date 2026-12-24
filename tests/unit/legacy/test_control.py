import tempfile, pathlib, app, control, unittest
class Test(unittest.TestCase):
 def test_route(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.db';control.init()
   with app.connect() as c:
    org=app.create(c,{'registry':1,'title':'Тест','source':'demo','data':{'registry_number':'T1','inn':'000'}})
    i=app.create(c,{'registry':12,'title':'Риск','source':'demo','data':{'organization':org}})
    u={'login':'a','role':'kau'};v={'login':'b','role':'kau'}
    self.assertEqual(control.assess(c,u,{'id':i,'source':'demo','factors':['fund','termination']}),55)
    with self.assertRaises(PermissionError):control.assess(c,{'login':'x','role':'agent'},{'id':i,'source':'demo','factors':[]})
    for status in ['Подтвержден','Меры приняты','На проверке']:control.transition(c,u,{'id':i,'status':status,'note':'demo'})
    with self.assertRaises(PermissionError):control.transition(c,u,{'id':i,'status':'Закрыт','note':'demo'})
    self.assertEqual(control.transition(c,v,{'id':i,'status':'Закрыт','note':'demo'}),'Закрыт')
    self.assertEqual(len(control.listing(c,{'login':'p','role':'president'})),1)
    self.assertEqual(control.listing(c,{'login':'x','role':'agent'}),[])
if __name__=='__main__':unittest.main()
