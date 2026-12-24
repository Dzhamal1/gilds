import unittest,tempfile,pathlib,app,portal,sed,sed6
class Sed6Test(unittest.TestCase):
 def test_route_task(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.sqlite3'
   try:
    sed6.init()
    for x in 'abcd':portal.add_user(x,'uit','test-password-123')
    a,b,c,d=[{'login':x,'role':'uit'} for x in 'abcd']
    with app.connect() as db:
     i=sed.create(db,a,dict(kind='Входящий',title='Тест',reviewer='b',deadline='2027-01-01',body='Документ'))
     sed6.route(db,a,dict(id=i,reviewers=['b','c']))
     def move(u,action):return sed6.transition(db,u,dict(id=i,action=action,note='Тест'))
     move(a,'submit')
     with self.assertRaises(PermissionError):move(c,'approve')
     self.assertEqual(move(b,'approve'),'review');move(c,'return');move(a,'submit');move(b,'approve');move(c,'approve');move(a,'register')
     j=sed6.task(db,a,dict(id=i,executor='d',deadline='2027-01-01',description='Ответ'))
     with self.assertRaises(ValueError):move(a,'archive')
     with self.assertRaises(PermissionError):sed6.task_action(db,d,dict(task=j,action='close',note='Ответ'))
     sed6.task_action(db,d,dict(task=j,action='submit',note='Ответ'));sed6.task_action(db,a,dict(task=j,action='close',note='Проверено'));move(a,'archive')
     self.assertEqual(len(sed6.search(db,a,dict(query='Документ'))),1);self.assertEqual(sed6.search(db,d,dict(query='Документ')),[])
   finally:app.DB=old
