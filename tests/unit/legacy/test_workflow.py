import tempfile,unittest
from pathlib import Path
import app,portal,workflow
class Test(unittest.TestCase):
 def test_lifecycle(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=Path(t)/'test.db';workflow.init()
   for login,role in [('p','president'),('x','kau'),('z','legal')]:portal.add_user(login,role,'test-password-123')
   p={'login':'p','role':'president'};x={'login':'x','role':'kau'};z={'login':'z','role':'legal'}
   with app.connect() as c:
    i=workflow.create(c,p,dict(kind='task',title='Тест',assignee='x',deadline='2027-01-01'))
    self.assertFalse(workflow.visible(z,c.execute('SELECT * FROM workflow WHERE id=?',(i,)).fetchone()))
    def a(u,action,note=''):return workflow.transition(c,u,dict(id=i,action=action,note=note))
    with self.assertRaises(PermissionError):a(p,'close')
    self.assertEqual(a(p,'issue'),'assigned');self.assertEqual(a(x,'start'),'working')
    with self.assertRaises(PermissionError):a(x,'submit')
    self.assertEqual(a(x,'submit','Тестовый отчет'),'review')
    with self.assertRaises(PermissionError):a(x,'close','нет')
    self.assertEqual(a(p,'return','Доработать'),'working');a(x,'submit','Отчет 2');self.assertEqual(a(p,'close','Проверено'),'closed');self.assertEqual(a(p,'archive'),'archived')
    self.assertEqual(c.execute('SELECT count(*) FROM workflow_history').fetchone()[0],8)
if __name__=='__main__':unittest.main()
