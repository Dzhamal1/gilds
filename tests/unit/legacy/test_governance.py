import unittest,tempfile,pathlib,app,governance,sqlite3
class Test(unittest.TestCase):
 def test_governance(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.db';governance.init()
   with app.connect() as c:
    def add(reg,data):return app.create(c,{'registry':reg,'title':'Тест','source':'demo','data':data})
    a=add(36,{});v=add(40,{'assembly':a});issue=add(28,{})
    s={'role':'council_secretary','login':'s'};p={'role':'president','login':'p'};d={'role':'development','login':'d'}
    data=dict(id=v,eligible=600,present=420,yes=380,no=25,abstain=15,quorum_num=1,quorum_den=2,pass_num=2,pass_den=3,source='demo')
    self.assertTrue(governance.tally(c,s,data)['passed'])
    with self.assertRaises(PermissionError):governance.tally(c,p,data)
    with self.assertRaises(sqlite3.IntegrityError):governance.tally(c,s,data)
    with self.assertRaises(ValueError):governance.calculate(data|{'yes':500})
    self.assertFalse(governance.calculate(data|{'quorum_num':3,'quorum_den':4})['passed'])
    for status in governance.ROUTE[1:-1]:governance.transition(c,d,dict(id=issue,status=status,source='demo'))
    with self.assertRaises(PermissionError):governance.transition(c,d,dict(id=issue,status='Закрыт',source='demo'))
    self.assertEqual(governance.transition(c,d|{'login':'d2'},dict(id=issue,status='Закрыт',source='demo')),'Закрыт')
    self.assertEqual(governance.listing(c,{'role':'member','login':'m'}),[])
