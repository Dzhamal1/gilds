import datetime as dt,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,access
try:import monitor13 as m
except ImportError:m=None
UTC=dt.timezone.utc
class MonitorTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(m,'monitor13 missing');tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART13':'1','GUILD_PART04':'1'});env.start();self.addCleanup(env.stop);access.init();m.init()
  self.u={'login':'pres','role':'president'};self.other={'login':'other','role':'president'};self.start=dt.datetime(2027,1,25,5,0,tzinfo=UTC)
  with app.connect() as c:
   for u in (self.u,self.other):c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(u['login'],u['role'],'synthetic','synthetic'));access.seed_assignment(c,u['login'],u['role'],'global',None)
   for key in m.DIRECTIONS:m.seed(c,self.u['login'],self.u['role'],key,start=self.start-dt.timedelta(hours=1))
  patcher=patch.object(m,'collect',side_effect=lambda c,u,direction,at: {'coverage':'partial','facts':[{'module':'fixture','entity_id':1,'version':1,'issue':'synthetic_fact','state':'open','due':None,'sha256':'a'*64}], 'counts':{'observed':1}});self.read=patcher.start();self.addCleanup(patcher.stop)
  scope=patch.object(m,'scope_stamp',return_value='b'*64);scope.start();self.addCleanup(scope.stop)
 def test_seven_days_idempotent_slots_and_monthly(self):
  with app.connect() as c:
   for n in range(7):
    at=self.start+dt.timedelta(days=n,hours=9);m.tick(c,at);m.tick(c,at)
   self.assertEqual(c.execute("SELECT count(*) FROM monitor13_runs WHERE state='success'").fetchone()[0],29)
   self.assertEqual(c.execute('SELECT count(*) FROM monitor13_findings').fetchone()[0],5)
   self.assertEqual(c.execute('SELECT count(*) FROM monitor13_runs WHERE direction=\'management\'').fetchone()[0],1)
 def test_error_retry_and_last_success(self):
  with app.connect() as c:
   m.tick(c,self.start+dt.timedelta(hours=1));self.assertGreater(c.execute("SELECT count(*) FROM monitor13_runs WHERE state='success'").fetchone()[0],0)
   self.read.return_value=None;self.read.side_effect=ValueError('bad source')
   t=self.start+dt.timedelta(days=1,hours=1);m.tick(c,t);r=c.execute("SELECT * FROM monitor13_runs WHERE state='retry_wait' LIMIT 1").fetchone();self.assertIsNotNone(r)
   m.tick(c,t+dt.timedelta(minutes=1));self.assertEqual(c.execute('SELECT attempt FROM monitor13_runs WHERE id=?',(r['id'],)).fetchone()[0],1)
   self.read.side_effect=lambda *x:{'coverage':'unknown','facts':[],'counts':{'observed':None}};m.tick(c,t+dt.timedelta(minutes=6));self.assertEqual(c.execute('SELECT state,attempt FROM monitor13_runs WHERE id=?',(r['id'],)).fetchone()['state'],'success')
   code,d=m.get(c,self.other,m.BASE+'/runs',{});self.assertEqual(code,200);self.assertEqual(d['total'],0)
 def test_manual_retry_does_not_duplicate_newly_verified_input(self):
  with app.connect() as c:
   now=m.clock();c.execute('UPDATE monitor13_jobs SET start=?',(m.stamp(now-dt.timedelta(days=1)),));self.read.side_effect=ValueError('bad source')
   code,a=m.run(c,self.u,'contracts',version=1);self.assertEqual(code,200);self.assertEqual(a['state'],'retry_wait');self.assertEqual(m.run(c,self.u,'contracts',version=1)[1]['id'],a['id']);self.assertEqual(a['attempt'],1)
   self.read.side_effect=lambda *x:{'coverage':'partial','facts':[{'module':'fixture','entity_id':1,'version':1,'issue':'synthetic_fact','state':'open','due':None,'sha256':'a'*64}], 'counts':{'observed':1}}
   code,b=m.run(c,self.u,'contracts',version=1);self.assertEqual(code,200);self.assertNotEqual(a['id'],b['id']);self.assertEqual(b['state'],'success')
   code,r=m.post(c,self.u,m.BASE+'/runs/'+str(a['id'])+'/retry',{'version':a['version'],'reason':'Явный учебный повтор'});self.assertEqual(code,200);self.assertEqual(r['state'],'superseded');self.assertEqual(c.execute("SELECT count(*) FROM monitor13_runs WHERE state='success'").fetchone()[0],1);self.assertEqual(c.execute('SELECT count(*) FROM monitor13_run_facts').fetchone()[0],1)
   code,job=m.post(c,self.u,m.BASE+'/jobs/contracts/schedule',{'version':1,'hour':9,'minute':15,'reason':'Новая учебная редакция'});self.assertEqual(code,200);code,d=m.run(c,self.u,'contracts',version=2);self.assertEqual(code,200);self.assertNotEqual(d['id'],b['id']);self.assertEqual(m.run(c,self.u,'contracts',version=2)[1]['id'],d['id'])
 def test_president_own_oversight_not_other_job_and_revocation(self):
  with app.connect() as c:
   now=m.clock();c.execute('UPDATE monitor13_jobs SET start=?',(m.stamp(now-dt.timedelta(days=1)),));other=m.seed(c,self.other['login'],self.other['role'],'contracts',start=now-dt.timedelta(days=1));job=dict(c.execute('SELECT * FROM monitor13_jobs WHERE id=?',(other,)).fetchone());r=m.make_run(c,job,'manual:'+now.astimezone(m.MSK).date().isoformat(),m.stamp(now),True);m.process(c,job,r,now)
   self.assertEqual(m.get(c,self.u,m.BASE+'/jobs',{})[1]['total'],5);self.assertEqual(m.get(c,self.u,m.BASE+'/runs/'+str(r['id']),{})[0],404);self.assertEqual(m.post(c,self.u,m.BASE+'/jobs/'+str(other)+'/schedule',{'version':1,'hour':7,'minute':0,'reason':'Учебно'})[0],404)
   c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='pres'",(m.stamp(),));self.assertEqual(m.get(c,self.u,m.BASE+'/jobs',{})[0],403)
 def test_stale_lease_reclaimed_once(self):
  with app.connect() as c:
   at=self.start+dt.timedelta(hours=1);job=next(x for x in m.jobs(c,at=at) if x['direction']=='contracts');slot=(at.astimezone(m.MSK)).isoformat(timespec='minutes');r=m.make_run(c,job,slot,m.stamp(at));c.execute("UPDATE monitor13_runs SET state='running',attempt=1,started=?,lease_until=?,lease_token='old' WHERE id=?",(m.stamp(at-dt.timedelta(minutes=10)),m.stamp(at-dt.timedelta(minutes=1)),r['id']));m.tick(c,at);m.tick(c,at)
   row=c.execute('SELECT state,attempt FROM monitor13_runs WHERE id=?',(r['id'],)).fetchone();self.assertEqual((row['state'],row['attempt']),('success',2));self.assertEqual([x['error_code'] for x in c.execute('SELECT error_code FROM monitor13_attempts WHERE run_id=? ORDER BY attempt',(r['id'],))],['lease_expired',None])
 def test_scoped_report_counts_and_query_count(self):
  with app.connect() as c:
   # Use actual current date for public API; logical time only for trusted runner.
   now=m.clock();c.execute('UPDATE monitor13_jobs SET start=?',(m.stamp(now-dt.timedelta(days=1)),));j=next(x for x in m.jobs(c,self.u) if x['direction']=='contracts')
   def seed(n):
    for i in range(n):
     r=m.make_run(c,j,'q-test-'+str(i)+'-'+str(n),m.stamp(now),True);m.process(c,j,r,now)
   def count():
    queries=[];c.set_trace_callback(queries.append)
    try:status,data=m.get(c,self.u,m.BASE+'/runs',{'direction':'contracts','limit':'1'});return len(queries),status,data
    finally:c.set_trace_callback(None)
   seed(1);a=count();seed(99);b=count();self.assertEqual(a[2]['total'],1);self.assertEqual(b[2]['total'],100);self.assertLessEqual(b[0],a[0]+2);print('Part13 monitor scoped page query count',a[0],b[0]);self.assertEqual(m.get(c,self.other,m.BASE+'/findings',{})[1]['total'],0)
   with patch.object(m,'scope_stamp',return_value='c'*64):self.assertEqual(m.get(c,self.u,m.BASE+'/findings',{})[1]['total'],0);self.assertIsNone(m.get(c,self.u,m.BASE+'/runs',{'limit':'1'})[1]['items'][0]['counts'])
 def test_old_schedule_revision_cannot_retry_as_new_rule(self):
  with app.connect() as c:
   now=m.clock();c.execute('UPDATE monitor13_jobs SET start=?',(m.stamp(now-dt.timedelta(days=1)),))
   self.read.side_effect=ValueError('bad source')
   code,old=m.run(c,self.u,'contracts',version=1)
   self.assertEqual((code,old['state']),(200,'retry_wait'))
   self.assertTrue(old['capabilities']['retry'])
   code,job=m.post(c,self.u,m.BASE+'/jobs/contracts/schedule',{'version':1,'hour':9,'minute':15,'reason':'Новая учебная редакция'})
   self.assertEqual((code,job['revision']),(200,2))
   self.read.side_effect=lambda *x:{'coverage':'partial','facts':[{'module':'fixture','entity_id':1,'version':1,'issue':'synthetic_fact','state':'open','due':None,'sha256':'a'*64}], 'counts':{'observed':1}}
   historical=m.get(c,self.u,m.BASE+'/runs/'+str(old['id']),{})[1]
   self.assertEqual(historical['state'],'superseded')
   self.assertEqual(historical['error_code'],'schedule_replaced')
   self.assertTrue(historical['history'])
   before=c.execute('SELECT attempt,state FROM monitor13_runs WHERE id=?',(old['id'],)).fetchone()
   code,result=m.post(c,self.u,m.BASE+'/runs/'+str(old['id'])+'/retry',{'version':historical['version'],'reason':'Повтор старой редакции'})
   self.assertEqual(code,409,result)
   self.assertEqual(tuple(c.execute('SELECT attempt,state FROM monitor13_runs WHERE id=?',(old['id'],)).fetchone()),tuple(before))
   self.assertFalse(m.get(c,self.u,m.BASE+'/runs/'+str(old['id']),{})[1]['capabilities']['retry'])
   code,new=m.run(c,self.u,'contracts',version=2);self.assertEqual((code,new['state']),(200,'success'))
   self.assertEqual(c.execute('SELECT COUNT(*) FROM monitor13_findings WHERE rule_version=2 AND run_id=?',(new['id'],)).fetchone()[0],1)
class NativeMonitorTests(unittest.TestCase):
 def test_manual_refresh_changed_real_exchange_packet_same_day(self):
  import exchange13 as ex,base64,json
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART13':'1','GUILD_PART04':'1'});env.start();self.addCleanup(env.stop);access.init();m.init();ex.init()
  u={'login':'tech','role':'uit'};day=m.clock().astimezone(m.MSK).date().isoformat()
  def stage(c,n):
   pkt={'schema_version':1,'source_id':'guild','observed_at':day,'coverage':'partial','rows':[{'external_id':'SYNTHETIC-'+str(n),'entity_type':'news','owner_scope':0,'observed_fields':{'title':'Учебный материал','summary':'Учебный текст','source_url':'https://www.gilds.ru/deep-test','publication_date':day,'category':'news'}}]}
   return ex.stage(c,u,'guild',{'passport_version':1,'organization_id':0,'slot':day,'format':'json','filename':'deep-news.json','content_b64':base64.b64encode(json.dumps(pkt).encode()).decode(),'reason':'Synthetic review'})
  with app.connect() as c:
   c.execute("INSERT INTO accounts(login,role,salt,hash) VALUES('tech','uit','synthetic','synthetic')");access.seed_assignment(c,'tech','uit','global',None);ex.seed(c,'tech','uit','guild',0,'stage');m.seed(c,'tech','uit','bulletin')
   stage(c,1);code,a=m.run(c,u,'bulletin',version=1);self.assertEqual(code,200);self.assertEqual(a['counts']['observed'],1);self.assertEqual(m.run(c,u,'bulletin',version=1)[1]['id'],a['id'])
   stage(c,2);code,b=m.run(c,u,'bulletin',version=1);self.assertEqual(code,200);self.assertNotEqual(b['id'],a['id']);self.assertEqual(b['counts']['observed'],2);self.assertNotEqual(b['input_sha256'],a['input_sha256']);self.assertEqual(m.run(c,u,'bulletin',version=1)[1]['id'],b['id'])
   self.assertEqual(c.execute('SELECT count(*) FROM monitor13_runs').fetchone()[0],2);self.assertEqual(c.execute('SELECT count(*) FROM monitor13_findings').fetchone()[0],2)
 def test_actual_contract_scope_no_foreign_rows(self):
  from test_portfolio8 import Portfolio8Tests
  import risks8
  fixture=Portfolio8Tests();fixture.setUp();self.addCleanup(fixture.doCleanups);risks8.init();m.init()
  with app.connect() as c:
   report=m.collect(c,fixture.users['ka'],'contracts',dt.datetime(2028,1,1,tzinfo=UTC));self.assertGreater(report['counts']['observed'],0)
   # All contract/risk references remain within the actual native actor scope.
   from portfolio8 import facts_for_many
   scoped={x['id'] for x in facts_for_many(c,fixture.users['ka'],4)}
   self.assertTrue(scoped);self.assertTrue(all(f['entity_id'] in scoped for f in report['facts'] if f['module']=='portfolio8'));self.assertFalse(any(f['extra'].get('organization')==fixture.b for f in report['facts']))
if __name__=='__main__':unittest.main()
