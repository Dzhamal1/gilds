import base64,json,sqlite3,unittest
import exchange13 as x,bulletin13 as b
from organization import Reject
class BulletinTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,active INT)')
  self.roles={'tech':'uit','writer':'kau','legal':'legal_lead','editor':'first_deputy','other':'kau','alias':'legal_lead'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items());x.init_schema(self.c);b.init_schema(self.c)
  x.seed(self.c,'tech','uit','guild',0,'stage')
  for name in ('writer','legal','editor','alias'):x.seed(self.c,name,self.roles[name],'guild',0,'review')
  b.seed(self.c,'tech','uit','guild','metadata');b.seed(self.c,'writer','kau','guild','contributor',person_key='person-w')
  b.seed(self.c,'legal','legal_lead','guild','subject',person_key='person-l')
  b.seed(self.c,'alias','legal_lead','guild','subject',person_key='person-w')
  b.seed(self.c,'editor','first_deputy','guild','editor',person_key='person-e')
 def u(self,name):return {'login':name,'role':self.roles[name]}
 def observation(self,day='2026-12-24',summary='Учебная справка, не реальная новость.',ext='news-demo',url='https://www.gilds.ru/'):
  p={'schema_version':1,'source_id':'guild','observed_at':day,'coverage':'partial','rows':[{'external_id':ext,'entity_type':'news','owner_scope':0,'observed_fields':{'title':'Учебная справка','summary':summary,'source_url':url,'publication_date':day,'category':'normative'}}]}
  raw=base64.b64encode(json.dumps(p).encode()).decode();r=x.stage(self.c,self.u('tech'),'guild',{'passport_version':1,'organization_id':0,'slot':day,'format':'json','filename':'test.json','content_b64':raw,'reason':'Учебная загрузка'})
  id=self.c.execute('SELECT id FROM p13_observations WHERE run_id=?',(r['id'],)).fetchone()[0];return x.raw_observation(self.c,id)
 def article(self,o=None):
  o=o or self.observation();return b.create_article(self.c,self.u('writer'),{'observation_id':o['id'],'observation_version':o['version'],'source_sha256':o['sha256'],'reason':'Учебный материал'})
 def act(self,a,who,action):return b.article_action(self.c,self.u(who),a['id'],{'version':a['version'],'action':action,'reason':'Учебная проверка'})
 def approved(self):
  a=self.article();a=self.act(a,'legal','subject_accept');return self.act(a,'editor','editor_approve')
 def test_independent_review_and_technical_scope(self):
  a=self.article();self.assertEqual(a['state'],'draft');self.assertEqual(self.article(self.observation())['id'],a['id'])
  with self.assertRaises(Reject):self.act(a,'alias','subject_accept')
  with self.assertRaises(Reject):self.act(a,'editor','editor_approve')
  detail=b.article_detail(self.c,self.u('tech'),a['id']);self.assertNotIn('summary',detail);self.assertNotIn('title',detail)
  with self.assertRaises(Reject):b.article_detail(self.c,self.u('other'),a['id'])
  a=self.act(a,'legal','subject_accept');a=self.act(a,'editor','editor_approve');self.assertEqual(a['state'],'approved_internal')
 def test_issue_exact_approved_revisions_and_correction(self):
  a=self.approved();d={'issue_date':'2026-12-24','article_ids':[{'id':a['id'],'version':a['version'],'sha256':a['sha256']}],'reason':'Учебный выпуск'}
  i=b.create_issue(self.c,self.u('writer'),d);self.assertEqual(i['state'],'draft')
  same=b.create_issue(self.c,self.u('writer'),d);self.assertEqual(i['id'],same['id'])
  approved=b.issue_action(self.c,self.u('editor'),i['id'],{'version':i['version'],'action':'approve','reason':'Учебный выпуск'})
  self.assertEqual(approved['state'],'approved_internal');self.assertFalse(approved['public'])
  revised=self.article(self.observation('2026-12-25','Исправленная учебная справка.'));self.assertEqual(revised['supersedes_id'],a['id'])
  with self.assertRaises(Reject):b.create_issue(self.c,self.u('writer'),d|{'issue_date':'2026-12-25'})
  self.assertEqual(b.issue_detail(self.c,self.u('writer'),i['id'])['state'],'approved_internal')
 def test_scope_lists_and_no_publication_endpoint(self):
  a=self.approved()
  status,tech=b.get(self.c,self.u('tech'),b.BASE+'/articles',{})
  self.assertEqual(status,200);self.assertEqual(tech['total'],1);self.assertFalse(tech['can_create']);self.assertNotIn('title',tech['items'][0])
  status,writer=b.get(self.c,self.u('writer'),b.BASE+'/articles',{})
  self.assertEqual(status,200);self.assertTrue(writer['can_create']);self.assertEqual(writer['items'][0]['title'],'Учебная справка')
  i=b.create_issue(self.c,self.u('writer'),{'issue_date':'2026-12-24','article_ids':[{'id':a['id'],'version':a['version'],'sha256':a['sha256']}],'reason':'Учебный выпуск'})
  i=b.issue_action(self.c,self.u('editor'),i['id'],{'version':i['version'],'action':'approve','reason':'Учебный выпуск'})
  status,tech=b.get(self.c,self.u('tech'),b.BASE+'/issues',{})
  self.assertEqual(status,200);self.assertEqual(tech['total'],1);self.assertNotIn('sha256',tech['items'][0])
  self.assertEqual(b.post(self.c,self.u('editor'),b.BASE+'/publish',{})[0],404)
  self.assertFalse(b.future_reference(self.c,self.u('writer'),i['id'],i['version'],i['sha256'])['public'])
  self.observation('2026-12-25','Исправлено.')
  with self.assertRaises(Reject):b.future_reference(self.c,self.u('writer'),i['id'],i['version'],i['sha256'])
 def test_return_revocation_and_invalid_source(self):
  a=self.article();self.c.execute("UPDATE accounts SET active=0 WHERE login='legal'")
  with self.assertRaises(Reject):self.act(a,'legal','subject_accept')
  self.c.execute("UPDATE accounts SET active=1 WHERE login='legal'")
  a=self.act(a,'legal','return');self.assertEqual(a['state'],'returned')
  with self.assertRaises(Reject):self.act(a,'editor','editor_approve')
  bad=self.observation('2026-12-25',url='https://evil.example/')
  with self.assertRaises(Reject):self.article(bad)
if __name__=='__main__':unittest.main()
