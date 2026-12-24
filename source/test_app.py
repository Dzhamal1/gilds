import tempfile,unittest
from pathlib import Path
import app
class Test(unittest.TestCase):
 def test_all(self):
  with tempfile.TemporaryDirectory() as t:
   app.DB=Path(t)/'test.sqlite'; app.init(); ids={}
   # Resolve required dependencies, then create one entry for every registry.
   pending=list(app.SCHEMA)
   with app.connect() as c:
    while pending:
     ready=[s for s in pending if all(f['target'] in ids for f in s['fields'] if f['type']=='ref' and f['required'])]; self.assertTrue(ready)
     for s in ready:
      data={}
      for f in s['fields']:
       if f['type']=='ref':
        if f['target'] in ids:data[f['key']]=ids[f['target']]
       else:data[f['key']]={'text':'DEMO-'+str(s['id']),'date':'2027-01-01','int':1,'money':'12.34'}[f['type']]
      ids[s['id']]=app.create(c,dict(registry=s['id'],title='Demo',source='test',data=data)); pending.remove(s)
    self.assertEqual(len(app.records(c)),55)
    self.assertEqual(c.execute('SELECT count(*) FROM audit').fetchone()[0],55)
    with self.assertRaises(ValueError):app.create(c,dict(registry=1,title='duplicate',source='test',data={'registry_number':'DEMO-1','inn':'123'}))
    with self.assertRaises(ValueError):app.create(c,dict(registry=11,title='wrong',source='test',data={'organization':ids[5]}))
if __name__=='__main__':unittest.main()
