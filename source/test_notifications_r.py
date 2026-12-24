import os,tempfile,unittest,datetime as dt
from pathlib import Path
from unittest.mock import patch
import app,access,contracts,organization as org

class NotificationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);old=app.DB;app.DB=Path(self.tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART08':'1','GUILD_PART07':'0'});env.start();self.addCleanup(env.stop)
  access.init();contracts.init();__import__("portfolio8").init()
  self.actors={l:{'login':l,'role':r} for l,r in {'p':'president','m':'member','b':'member','a':'apu','k':'kau','u':'uit'}.items()}
  with app.connect() as c:
   for l,u in self.actors.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(l,u['role'],'00','synthetic'))
   self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'R-A','subject_type':'organization','source':'Synthetic'})
   self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'R-B','subject_type':'organization','source':'Synthetic'})
   c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('m',self.a),('b',self.b)])
   for l in ('m','a','k','b'):access.seed_assignment(c,l,self.actors[l]['role'],'organization',self.b if l=='b' else self.a,approve=l=='a')
   for l in ('p','u'):access.seed_assignment(c,l,self.actors[l]['role'],'global',None)
   demo=contracts.seed_demo(c,self.a,self.b,'k','k','m','b');self.contract=demo['contracts'][0];self.foreign=demo['contracts'][2]
 def test_notifications(self):
  try:import notifications_r as n
  except ImportError:self.fail('notification service absent')
  n.init()
  event={'organization':self.a,'kind':'contract_new','contract_id':self.contract,'event_date':'2026-12-18','source_key':'local-1','reason':'Учебное уведомление','details':{'competitive':True,'obligations':'1000.00','coverage_date':'2026-12-18'},'evidence':[{'kind':'contract','name':'proof.txt','content_b64':'YWJj'}]}
  def call(who,path='',body=None):
   with app.connect() as c:return n.get(c,self.actors[who],n.BASE+path,{}) if body is None else n.post(c,self.actors[who],n.BASE+path,body)
  status,d=call('m','',event);self.assertEqual(status,201,d);self.assertEqual(d['due'],'2026-12-23');self.assertEqual(d['state'],'submitted');self.assertEqual(call('m','/'+str(d['id'])+'/evidence/'+str(d['evidence'][0]['id']))[1],b'abc');self.assertIsNone(d['obligations_check']['computed']);self.assertEqual(d['obligations_check']['declared'],'1000.00')
  self.assertEqual(call('m','',event)[0],409)
  self.assertEqual(call('m','',event|{'contract_id':self.foreign,'source_key':'bad'})[0],404)
  self.assertEqual(call('b','/'+str(d['id']))[0],404);self.assertEqual(call('u','/'+str(d['id']))[0],403)
  url='/'+str(d['id'])
  self.assertEqual(call('m',url+'/register',{'version':1,'reason':'bad'})[0],403)
  code,r=call('a',url+'/register',{'version':1,'reason':'local registration'});self.assertEqual(code,200,r);self.assertEqual(r['state'],'registered')
  self.assertEqual(call('a',url+'/register',{'version':1,'reason':'retry'})[0],409)
  self.assertEqual(call('k',url+'/verify',{'version':2,'reason':'PRIVATE reviewer'})[0],200)
  self.assertNotIn('PRIVATE reviewer',str(call('m',url)[1]))
  self.assertEqual(call('u','/quarterly')[0],200)
  self.assertEqual(call('m','',event|{'contract_id':None,'kind':'claim_7','source_key':'claim','details':{},'evidence':[]})[0],400)
 def test_nrs_missing_and_complete(self):
  import notifications_r as n
  n.init()
  def call(who,path='',body=None):
   with app.connect() as c:return n.get(c,self.actors[who],n.BASE+path,{}) if body is None else n.post(c,self.actors[who],n.BASE+path,body)
  ev={'kind':'employment','name':'proof.txt','content_b64':'YWJj'}
  data={'organization':self.a,'kind':'nrs_hire','contract_id':None,'event_date':'2026-12-18','source_key':'nrs','reason':'Учебное уведомление','details':{'specialist':'Synthetic','nrs_number':'NRS-1','basis':'Учебный приказ'},'evidence':[ev]}
  status,r=call('m','',data);self.assertEqual(status,201,r);url='/'+str(r['id'])
  self.assertEqual(call('k',url)[0],404)
  self.assertEqual(call('a',url+'/register',{'version':1,'reason':'register'})[0],200)
  self.assertEqual(call('a',url+'/verify',{'version':2,'reason':'check'})[0],409)
  self.assertIsNone(call('a',url)[1]['complete_received'])
  self.assertEqual(call('m',url+'/evidence',{'version':2,'reason':'additional','evidence':[ev|{'kind':'nrs'}]})[0],200)
  self.assertEqual(call('a',url+'/verify',{'version':3,'reason':'check'})[0],200)
  self.assertEqual(call('b',url+'/evidence',{'version':4,'reason':'bad','evidence':[ev]})[0],404)

 def test_claim_receipt_friday_one_workday_vs_seven_calendar(self):
  import notifications_r as n
  n.init()
  payload={'organization':self.a,'kind':'claim_1','contract_id':self.contract,'event_date':'2026-12-18','source_key':'claim-receipt-Friday','reason':'Учебное получение претензии к члену, не исходящее взыскание','details':{'court':'Учебный суд','case_number':'TRAIN-CLAIM-1','amount':'100.00','basis':'Учебная фиксация получения документов; один рабочий день','hearing':None},'evidence':[{'kind':'claim','name':'proof.txt','content_b64':'YWJj'}]}
  with app.connect() as c:
   a,r=n.post(c,self.actors['m'],n.BASE,payload);self.assertEqual(a,201,r);self.assertEqual(r['due'],'2026-12-21');self.assertEqual(r['event_date'],'2026-12-18')
   a,r=n.post(c,self.actors['m'],n.BASE,payload|{'kind':'claim_7','source_key':'claim-trigger-seven','details':payload['details']|{'basis':'Иное документированное основание: семь календарных дней'}});self.assertEqual(a,201,r);self.assertEqual(r['due'],'2026-12-25')
 def test_scope_and_list_batching(self):
  import notifications_r as n
  n.init()
  with app.connect() as c:
   base=('contract_new',self.a,self.contract,'2026-12-18','2026-12-23','Synthetic','{}','submitted',1,'m',access.now())
   for i in range(120):
    c.execute('INSERT INTO notifications_r(kind,organization,contract_id,event_date,due,source_key,reason,details,state,version,author,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(base[0],base[1] if i%2 else self.b,base[2] if i%2 else self.foreign,base[3],base[4],str(i),*base[5:]))
   trace=[];c.set_trace_callback(trace.append)
   code,data=n.get(c,self.actors['m'],n.BASE,{})
   self.assertEqual(code,200,data);self.assertEqual(data['total'],60)
   self.assertLess(len(trace),30)
 def test_confirmed_aggregate_requires_full_same_date_evidenced_coverage(self):
  import notifications_r as n,json
  n.init()
  with app.connect() as c:
   ids=[r[0] for r in c.execute('SELECT m.entry_id FROM co_meta m JOIN entries e ON e.id=m.entry_id WHERE e.registry=4 AND m.organization=?',(self.a,))]
   for i in ids:
    row=contracts.raw(c,i,4);d=contracts.data(row);d.update(date='2026-12-01',procurement_type='competitive')
    c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(d),i))
    req=c.execute("INSERT INTO p8_requests(entry_id,version,base_version,kind,changes,reason,actor,stamp,state) VALUES(?,1,?,'facts','{}','Synthetic','k',?,'confirmed')",(i,row['version'],access.now())).lastrowid
    c.execute("INSERT INTO p8_facts VALUES(?, 'obligations', ?, 'confirmed','Synthetic','source-key','2026-12-18','Synthetic proof',1,?,?,?)",(i,json.dumps('500.00'),row['version'],access.now(),req))
   r={'organization':self.a,'kind':'contract_new','contract_id':self.contract}
   d={'obligations':format(len(ids)*500,'.2f'),'coverage_date':'2026-12-18'}
   self.assertEqual(n.aggregate(c,self.actors['k'],r,d)['comparison'],'match')
   self.assertEqual(n.aggregate(c,self.actors['p'],r,d)['computed'],d['obligations'])
   self.assertIsNone(n.aggregate(c,self.actors['m'],r,d)['computed'])
   c.execute("UPDATE p8_facts SET observed_at='2026-12-17' WHERE entry_id=?",(ids[0],))
   self.assertIsNone(n.aggregate(c,self.actors['k'],r,d)['computed'])
