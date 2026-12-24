import base64,datetime as dt,sqlite3,unittest
import governance12_core as g
from organization import Reject
TODAY=dt.date.today()
class CoreTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,active INT)')
  self.roles={'sec':'council_secretary','chair':'president','outsider':'council_secretary','tech':'uit','deputy':'deputy_council','asec':'assembly_secretary'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items());g.init_schema(self.c)
  for login,organ in [('sec','council'),('chair','council'),('tech','council'),('asec','assembly')]:g.seed(self.c,login,self.roles[login],organ,person_key=login)
 def tearDown(self):self.c.close()
 def u(self,who):return {'login':who,'role':self.roles[who]}
 def code(self,who,path,d=None,q=None):
  return g.get(self.c,self.u(who),g.BASE+path,q or {}) if d is None else g.post(self.c,self.u(who),g.BASE+path,d)
 def meet(self):
  code,r=self.code('sec','/meetings',{'organ':'council','format':'in_person','title':'Учебное заседание','scheduled_at':TODAY.isoformat()+'T12:00:00+03:00','convened_on':(TODAY-dt.timedelta(days=8)).isoformat(),'reason':'План','initiative':'president'})
  self.assertEqual(code,201,r);return r
 def ev(self,r,kind='notice'):
  code,d=self.code('sec','/meetings/'+str(r['id'])+'/evidence',{'version':r['version'],'kind':kind,'name':'Учебное доказательство','observed_on':(TODAY-dt.timedelta(days=6)).isoformat(),'content_b64':base64.b64encode(kind.encode()).decode(),'reason':'Учебный источник'})
  self.assertEqual(code,201,d);return d
 def test_scope_and_competence(self):
  r=self.meet();self.assertEqual(self.code('outsider','/meetings/'+str(r['id']))[0],404)
  self.assertEqual(self.code('sec','/meetings/'+str(r['id'])+'/action',{'version':r['version'],'action':'agenda','reason':'bad','items':[{'kind':'assembly_charter','title':'Устав'}]})[0],409)
  self.assertEqual(self.code('tech','/meetings/'+str(r['id']))[0],200)
  self.assertNotIn('title',self.code('tech','/meetings/'+str(r['id']))[1])
 def test_evidence_is_separate_and_versioned(self):
  r=self.meet();e=self.ev(r,'materials')
  self.assertEqual(self.code('sec','/meetings/'+str(r['id']))[1]['readiness']['premeeting_materials'],False)
  self.assertEqual(self.code('sec','/meetings/'+str(r['id'])+'/action',{'version':r['version'],'action':'agenda','reason':'stale','items':[{'kind':'council_policy','title':'Учебное'}]})[0],409)
  self.assertNotIn('content_b64',e)
 def test_root_revocation_and_expiry_even_with_governance_grant(self):
  self.c.execute("CREATE TABLE access_appointments(id INTEGER PRIMARY KEY,login TEXT,role TEXT,scope_kind TEXT,scope_id INTEGER,start TEXT,end TEXT,parent_id INTEGER,revoked_at TEXT)")
  self.c.execute("INSERT INTO access_appointments VALUES(1,'chair','president','global',NULL,'2000-01-01','2099-12-31',NULL,NULL)")
  self.assertTrue(g.can(self.c,self.u('chair'),'council','read'))
  self.c.execute("UPDATE access_appointments SET revoked_at='2020-01-01' WHERE id=1")
  self.assertFalse(g.can(self.c,self.u('chair'),'council','read'))
  self.assertEqual(self.code('chair','/meetings')[0],403)
  self.c.execute("UPDATE access_appointments SET revoked_at=NULL,end='2020-01-01' WHERE id=1")
  self.assertFalse(g.can(self.c,self.u('chair'),'council','read'))
if __name__=='__main__':unittest.main()
