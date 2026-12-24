import base64,datetime as dt,sqlite3,unittest
try:import governance12_services as s
except ImportError:s=None

class ServicesTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(s,'governance12_services module is not implemented')
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
  self.c.executescript("CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,active INT DEFAULT 1); CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INT,title TEXT); CREATE TABLE access_people(login TEXT PRIMARY KEY,name TEXT); INSERT INTO entries VALUES(1,1,'ООО Учебная А'),(2,1,'ООО Учебная Б'),(3,4,'Договор');")
  roles={'worker':'aho_worker','super':'aho_supervisor','other_worker':'aho_worker','agentA':'guild_agent','agentB':'guild_agent','agentMgr':'agent_supervisor','expert':'committee_expert','chair':'committee_chair','foreign_expert':'committee_expert','director':'director','president':'president','uit':'uit','stranger':'guild_agent'}
  self.users={k:{'login':k,'role':v} for k,v in roles.items()}
  self.c.executemany('INSERT INTO accounts(login,role) VALUES(?,?)',roles.items());self.c.executemany('INSERT INTO access_people VALUES(?,?)',[(k,k) for k in roles])
  s.init_schema(self.c)
  self.now=dt.datetime.now(dt.timezone.utc);self.today=self.now.date().isoformat()
  self.start=(self.now-dt.timedelta(days=2)).isoformat();self.end=(self.now+dt.timedelta(days=30)).isoformat()
  self.root_appointment(self.c,'president')
  for name,kind,scope in [('worker','aho','aho'),('super','aho','aho'),('other_worker','aho','aho'),('agentA','agent',1),('agentB','agent',2),('agentMgr','agent',1),('expert','committee','technical'),('chair','committee','technical'),('foreign_expert','committee','development'),('director','agent','issuer'),('president','aho','all')]:
   self.mandate(name,kind,scope)
 def root_appointment(self,c,login):
  c.execute("CREATE TABLE IF NOT EXISTS access_appointments(id INTEGER PRIMARY KEY,login TEXT,role TEXT,scope_kind TEXT,scope_id INTEGER,start TEXT,end TEXT,parent_id INTEGER,revoked_at TEXT)")
  c.execute("INSERT INTO access_appointments(login,role,scope_kind,start,end) VALUES(?,'president','global',?,?)",(login,self.start,self.end))
 def tearDown(self):
  if hasattr(self,'c'):self.c.close()
 def mandate(self,name,kind,scope,**kw):
  return s.seed_mandate(self.c,name,self.users[name]['role'],kind,scope,start=self.start,end=self.end,basis='Учебный приказ',**kw)
 def get(self,name,path='',**q):return s.get(self.c,self.users[name],s.BASE+path,{k:[str(v)] for k,v in q.items()})
 def post(self,name,path,data):return s.post(self.c,self.users[name],s.BASE+path,data)
 def ok(self,name,path,data,status=200):
  code,r=self.post(name,path,data);self.assertEqual(code,status,r);return r
 def create(self,name='worker',kind='aho',request_type='repair',**kw):
  return self.ok(name,'/requests',dict(kind=kind,request_type=request_type,title='Учебная заявка',description='Документированная потребность',reason='Учебный источник',**kw),201)
 def act(self,name,r,action,**kw):return self.ok(name,'/requests/%s/action'%r['id'],dict(action=action,version=r['version'],reason='Учебное основание',**kw))
 def proof(self,name,r,content=b'proof'):
  return self.ok(name,'/requests/%s/files'%r['id'],dict(version=r['version'],name='report.txt',content_b64=base64.b64encode(content).decode(),reason='Учебное доказательство'),201)
 def test_aho_end_to_end_and_independent_close(self):
  r=self.create();self.assertEqual(r['state'],'new');self.assertFalse(r['capabilities']['assign'])
  r=self.act('super',r,'assign',executor='worker',due=self.today)
  self.assertEqual(self.get('other_worker','/requests/'+str(r['id']))[0],404)
  self.assertEqual(self.post('worker','/requests/%s/action'%r['id'],dict(version=r['version'],action='report',reason='test',result='done',evidence_id=999))[0],409)
  p=self.proof('worker',r);r=self.act('worker',p,'report',result='Ремонт завершён',evidence_id=p['files'][0]['id'])
  self.assertEqual(r['state'],'reported');self.assertFalse(r['capabilities']['close'])
  self.assertEqual(self.post('worker','/requests/%s/action'%r['id'],dict(version=r['version'],action='close',reason='test'))[0],403)
  r=self.act('super',r,'close');self.assertEqual(r['state'],'closed')
  self.assertEqual([x['action'] for x in r['history']],['create','assign','upload','report','close'])
  self.assertEqual(self.get('worker','/requests/%s/files/%s'%(r['id'],p['files'][0]['id']))[1]['content_b64'],base64.b64encode(b'proof').decode())
 def test_agents_exact_org_scope_and_expiry(self):
  a=self.create('agentA','agent','contact',org_id=1);b=self.create('agentB','agent','followup',org_id=2)
  self.assertEqual(self.get('agentA','/requests/'+str(b['id']))[0],404)
  self.assertEqual(self.get('agentMgr','/requests/'+str(b['id']))[0],404)
  self.assertEqual(self.get('agentA','/organizations')[1]['items'],[{'id':1,'title':'ООО Учебная А'}])
  self.assertEqual(self.get('agentA','/requests')[1]['total'],1)
  self.assertEqual(self.post('agentMgr','/requests/%s/action'%a['id'],dict(action='assign',version=a['version'],reason='test',executor='agentB',due=self.today))[0],403)
  self.assertEqual(self.post('agentA','/requests',dict(kind='agent',request_type='contact',title='bad',description='bad',reason='bad',org_id=2))[0],403)
  mid=self.c.execute("SELECT id FROM gov12_service_mandates WHERE login='agentA'").fetchone()[0]
  self.ok('director','/mandates/%s/revoke'%mid,{'reason':'Учебное прекращение приказа'})
  self.assertEqual(s.extra_roles(self.c,'agentA'),[])
  self.assertEqual(self.get('agentA','/requests/'+str(a['id']))[0],403)
 def test_committee_recommendation_only_and_no_cross_scope(self):
  r=self.create('chair','committee','recommendation',committee='technical');r=self.act('chair',r,'assign',executor='expert',due=self.today)
  self.assertEqual(self.get('foreign_expert','/requests/'+str(r['id']))[0],404)
  p=self.proof('expert',r);r=self.act('expert',p,'report',result='Рекомендация Совету',evidence_id=p['files'][0]['id']);r=self.act('chair',r,'close')
  self.assertEqual(r['outcome'],'recommendation_ready')
  self.assertTrue(r['local_only'])
  self.assertEqual(self.post('chair','/requests/%s/action'%r['id'],dict(version=r['version'],action='sanction',reason='test'))[0],400)
 def test_real_metrics_unknown_then_observed(self):
  self.assertEqual(self.get('worker','/overview',period=7)[1]['metrics']['completed'],None)
  r=self.create();r=self.act('super',r,'assign',executor='worker',due=self.today)
  d=self.get('worker','/overview',period=7)[1];self.assertEqual(d['metrics']['today'],1);self.assertEqual(d['metrics']['overdue'],0)
  p=self.proof('worker',r);r=self.act('worker',p,'report',result='done',evidence_id=p['files'][0]['id'])
  d=self.get('super','/overview',period=30)[1];self.assertEqual(d['metrics']['pending_approval'],1)
  r=self.act('super',r,'close')
  d=self.get('worker','/overview',period=90)[1];self.assertEqual(d['metrics']['completed'],1);self.assertEqual(len(d['history']),90);self.assertEqual(d['history'][-1]['value'],1);self.assertIsNone(d['history'][0]['value'])
  self.assertEqual(self.get('worker','/requests',filter='completed',days=7)[1]['total'],1)
 def test_stale_and_proof_integrity(self):
  r=self.create();r=self.act('super',r,'assign',executor='worker',due=self.today);p=self.proof('worker',r)
  self.assertEqual(self.post('worker','/requests/%s/action'%r['id'],dict(version=r['version'],action='report',reason='x',result='x',evidence_id=p['files'][0]['id']))[0],409)
  r=self.act('worker',p,'report',result='done',evidence_id=p['files'][0]['id']);r=self.act('super',r,'return')
  self.assertEqual(self.post('worker','/requests/%s/action'%r['id'],dict(version=r['version'],action='report',reason='x',result='x',evidence_id=p['files'][0]['id']))[0],409)
  r=self.proof('worker',r,b'new evidence');r=self.act('worker',r,'report',result='corrected',evidence_id=r['files'][-1]['id']);self.assertEqual(r['state'],'reported')
 def test_mandate_authority_and_role(self):
  self.assertEqual(s.extra_roles(self.c,'stranger'),[])
  self.assertEqual(self.get('stranger','/requests')[0],403)
  data=dict(login='stranger',role='guild_agent',org_id=2,start=self.start,end=self.end,basis='Учебный приказ ГД',reason='Назначить')
  self.assertEqual(self.post('agentMgr','/mandates',data)[0],403)
  self.ok('director','/mandates',data,201)
  self.assertEqual(s.extra_roles(self.c,'stranger'),['guild_agent'])
  self.assertEqual(self.get('stranger','/organizations')[1]['items'][0]['id'],2)
  self.c.execute("UPDATE accounts SET active=0 WHERE login='stranger'")
  self.assertEqual(self.get('stranger','/requests')[0],403)
 def test_read_only_president_and_uit(self):
  r=self.create()
  self.assertEqual(self.get('president','/requests/'+str(r['id']))[0],200)
  self.assertNotIn('president',s.extra_roles(self.c,'president'))
  self.c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='president'",(s.now(),))
  self.assertEqual(self.get('president','/requests/'+str(r['id']))[0],403)
  self.assertEqual(self.get('president','/overview')[0],403)
  self.assertEqual(self.get('uit','/requests')[0],403)
  self.assertEqual(self.post('president','/requests/%s/action'%r['id'],dict(version=r['version'],action='assign',executor='worker',due=self.today,reason='test'))[0],403)

 def test_independent_physical_identity_and_report_transfer(self):
  # Shared physical identity is not made independent by a second login.
  self.c.execute("UPDATE gov12_service_people SET person_key='super' WHERE login='other_worker'")
  r=self.create()
  self.assertNotIn('other_worker',[x['login'] for x in self.get('super','/candidates',request_id=r['id'])[1]['items']])
  self.assertEqual(self.post('super','/requests/%s/action'%r['id'],dict(action='assign',version=r['version'],reason='test',executor='other_worker',due=self.today))[0],403)
  self.c.execute("UPDATE gov12_service_people SET person_key='other_worker' WHERE login='other_worker'")
  r=self.act('super',r,'assign',executor='worker',due=self.today)
  p=self.proof('worker',r);r=self.act('worker',p,'report',result='private workforce report',evidence_id=p['files'][0]['id'])
  r=self.act('super',r,'return')
  # A separate new assignment is required for a different worker after evidence.
  self.assertEqual(self.post('super','/requests/%s/action'%r['id'],dict(action='assign',version=r['version'],reason='test',executor='other_worker',due=self.today))[0],409)
  self.assertEqual(self.get('other_worker','/requests/'+str(r['id']))[0],404)
 def test_expired_mandate_denies_existing_session(self):
  self.c.execute("UPDATE gov12_service_mandates SET end=? WHERE login='agentA'",((self.now-dt.timedelta(seconds=1)).isoformat(),))
  self.assertEqual(s.extra_roles(self.c,'agentA'),[])
  self.assertEqual(self.get('agentA','/overview')[0],403)
 def test_mandate_options_only_explicit_director(self):
  self.assertEqual(self.get('agentMgr','/mandate-options')[0],403)
  r=self.get('director','/mandate-options')
  self.assertEqual(r[0],200);self.assertEqual({x['id'] for x in r[1]['organizations']},{1,2})
  self.assertEqual({x['login'] for x in r[1]['agents']},{'agentA','agentB','stranger'})

 def test_seed_creates_only_synthetic_workflows(self):
  with sqlite3.connect(':memory:') as c:
   c.row_factory=sqlite3.Row
   c.executescript("""CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,salt TEXT,hash TEXT,active INT DEFAULT 1);
    CREATE TABLE entries(id INTEGER PRIMARY KEY,registry INT,title TEXT); CREATE TABLE access_people(login TEXT PRIMARY KEY,name TEXT,department TEXT,position TEXT);
    CREATE TABLE member_accounts(login TEXT,organization INT); INSERT INTO entries VALUES(1,1,'Учебная А'),(2,1,'Учебная Б');
    INSERT INTO member_accounts VALUES('member-a',1),('member-b',2); CREATE TABLE part12_training(marker TEXT); INSERT INTO part12_training VALUES('gilds-part12-synthetic-v1');""")
   credentials=[{'login':'pres','role':'president','label':'Президент'},{'login':'member-a','role':'member','label':'Член А'},{'login':'member-b','role':'member','label':'Член Б'}]
   c.executemany('INSERT INTO accounts(login,role) VALUES(?,?)',[(x['login'],x['role']) for x in credentials])
   s.init_schema(c);self.root_appointment(c,'pres')
   full=s.seed(c,credentials);self.assertEqual(len(full),len(credentials)+12)
   by={x['label']:x for x in full}
   for label,key in [('Агент Гильдии А',1),('Агент Гильдии Б',2)]:
    u=by[label];self.assertEqual(s.get(c,u,s.BASE+'/organizations',{})[1]['items'][0]['id'],key)
    self.assertEqual(s.get(c,u,s.BASE+'/requests',{})[1]['total'],1)
   aho=s.dashboard(c,by['АХО — специалист'],7)
   self.assertEqual(aho['metrics'],{'today':1,'overdue':1,'pending_approval':0,'completed':1})
   manager=s.dashboard(c,by['Руководитель агентов'],7)
   self.assertEqual(manager['metrics']['pending_approval'],1)
   self.assertEqual(len(manager['workers']),2)
   u=by['ГД — агентские назначения'];self.assertTrue(s.narrow(c,u));self.assertTrue(s.get(c,u,s.BASE+'/mandates',{})[1]['can_issue'])
   with self.assertRaises(RuntimeError):s.seed(c,credentials)

 def test_agent_revocation_regrant_requires_explicit_reassignment(self):
  r=self.create('agentA','agent','contact',org_id=1);r=self.act('agentMgr',r,'assign',executor='agentA',due=self.today)
  mid=self.c.execute("SELECT id FROM gov12_service_mandates WHERE login='agentA'").fetchone()[0]
  self.ok('director','/mandates/%s/revoke'%mid,{'reason':'Прекращение'})
  self.ok('director','/mandates',dict(login='agentA',role='guild_agent',org_id=1,start=self.start,end=self.end,basis='Принят новый приказ',reason='Новая область'),201)
  self.assertEqual(self.get('agentA','/requests/'+str(r['id']))[0],404)
  self.assertEqual(self.get('agentA','/requests')[1]['total'],0)
  self.assertEqual(self.get('agentMgr','/requests/'+str(r['id']))[0],200)
  r=self.act('agentMgr',r,'assign',executor='agentA',due=self.today)
  self.assertEqual(self.get('agentA','/requests/'+str(r['id']))[0],200)
 def test_unsafe_attachments_rejected_without_version_or_history(self):
  r=self.create();r=self.act('super',r,'assign',executor='worker',due=self.today)
  for name,raw in [('run.cmd',b'echo hello'),('run.exe',b'MZ'),('bad.pdf',b'not a PDF'),('bad.txt',b'\xff'),('file.txt:evil.txt',b'abc'),('bad\x01.txt',b'abc')]:
   status,_=self.post('worker','/requests/%s/files'%r['id'],dict(version=r['version'],name=name,content_b64=base64.b64encode(raw).decode(),reason='test'))
   self.assertEqual(status,400,name)
  after=self.get('worker','/requests/'+str(r['id']))[1];self.assertEqual(after['version'],r['version']);self.assertEqual(after['files'],[])

if __name__=='__main__':unittest.main()
