import unittest,tempfile,pathlib,app,ai_center as a
class Test(unittest.TestCase):
 def test_ai(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=pathlib.Path(t)/'test.db';a.init()
   with app.connect() as c:
    u={'role':'uit','login':'u'};v={'role':'kau','login':'v'};d={'agent':'AI-kau','event':'demo1','source':'demo'}
    with self.assertRaises(PermissionError):a.enqueue(c,v,d)
    j=a.enqueue(c,u,d);self.assertTrue(a.enqueue(c,u,d)['duplicate']);i=j['id']
    a.toggle(c,u,{'agent':'AI-kau','enabled':False})
    with self.assertRaises(ValueError):a.action(c,u,{'id':i,'action':'simulate'})
    a.toggle(c,u,{'agent':'AI-kau','enabled':True});self.assertEqual(a.action(c,u,{'id':i,'action':'simulate'}),'review')
    with self.assertRaises(PermissionError):a.action(c,u,{'id':i,'action':'accept'})
    self.assertEqual(a.action(c,v,{'id':i,'action':'accept'}),'reviewed_demo')
    self.assertEqual(len(a.listing(c,v)['jobs']),1)
