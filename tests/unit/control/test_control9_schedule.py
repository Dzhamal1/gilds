import os,tempfile,unittest,datetime as dt,json
from pathlib import Path
from unittest.mock import patch
import app,access,organization as org,membership7_access as mem
try:import control9_schedule as s
except ImportError:s=None
class ScheduleTests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(s,'Schedule module missing');tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART09':'1'});env.start();self.addCleanup(env.stop);access.init();mem.init();s.init()
  roles={'kau':'kau','lead':'kau','chair':'cc','secretary':'cc','inspector':'cc','other':'cc','committee':'cc','gd':'director','c1':'council','c2':'council','pres':'president'};self.u={x:{'login':x,'role':r} for x,r in roles.items()}
  with app.connect() as c:
   for x,r in roles.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(x,r,'synthetic','synthetic'))
   self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика'});self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика'})
   for i in (self.a,self.b):c.execute('INSERT INTO membership_current7 VALUES(?,1,1,1,?,?,NULL)',(i,'2020-01-01','Synthetic'))
   for login,fn in [('kau','direction4'),('lead','kau_lead'),('chair','chair'),('secretary','secretary'),('inspector','inspector'),('other','inspector'),('committee','committee'),('gd','gd'),('c1','council'),('c2','council')]:s.seed_mandate(c,login,roles[login],fn,'process','control9',end=access.future(3650))
   access.seed_assignment(c,'pres','president','global',None)
   self.year=dt.date.today().year+1;self.start=f'{self.year}-02-01T09:00:00+00:00';self.end=f'{self.year}-02-01T17:00:00+00:00'
   for login in ('inspector','other'):
    s.seed_availability(c,login,self.start,self.end,240)
   for login in ('inspector','other','chair','secretary','lead','committee'):
    s.seed_conflict(c,login,self.a,'declared_conflict' if login=='other' else 'clear','chair' if login!='chair' else 'committee',end=access.future(3650))
 def call(self,who,path='',body=None,status=200,query=None):
  with app.connect() as c:r=s.get(c,self.u[who],s.BASE+path,query or {}) if body is None else s.post(c,self.u[who],s.BASE+path,body)
  self.assertEqual(r[0],status,r[1]);return r[1]
 def profile(self,org_id=None):return self.call('kau','/profiles',{'org_id':org_id or self.a,'category':6,'methodology':'S2-v1','source':'Учебно подтверждённая категория','source_version':'1','last_inspection':'2020-01-01','duration_minutes':120,'reason':'Учебно'},201)
 def plan(self):return self.call('kau','/plans',{'year':self.year,'procedure':'camera','reason':'Учебный проект'},201)
 def action(self,who,kind,x,a,status=200,**kw):return self.call(who,f'/{kind}/{x["id"]}/action',{'action':a,'version':x['version'],'reason':'Учебно',**kw},status)
 def test_scoped_form_candidates(self):
  self.profile();p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.a)
  route=f'/plans/{p["id"]}/candidates'
  result=self.call('kau',route,query={'row_id':[str(slot['id'])], 'limit':['20']})
  self.assertEqual([x['login'] for x in result['items']],['inspector'])
  self.assertEqual(set(result['items'][0]),{'login','name','function'})
  self.call('chair',route,status=404,query={'row_id':[str(slot['id'])]})
  i=self.call('chair','/inspections',{'org_id':self.a,'procedure':'camera','start':self.start,'end':self.end,'basis':'Учебная внеплановая','reason':'Учебно'},201)
  route=f'/inspections/{i["id"]}/candidates'
  got=self.call('chair',route,query={'kind':['group']})
  self.assertEqual({x['login'] for x in got['items']},{'inspector','chair','secretary','lead','committee'})
  self.assertNotIn('other',{x['login'] for x in got['items']})
  self.call('c1',route,status=404,query={'kind':['group']})
 def test_full_coverage_deterministic_unknown_conflict_and_no_permission(self):
  self.profile();p=self.plan();self.assertEqual({r['org_id'] for r in p['rows']},{self.a,self.b});self.assertEqual(next(r for r in p['rows'] if r['org_id']==self.b)['coverage'],'unknown');self.assertEqual(next(r for r in p['rows'] if r['org_id']==self.a)['inspector'],'inspector');same=self.call('kau','/plans',{'year':self.year,'procedure':'camera','reason':'Повтор'},200);self.assertEqual(same['id'],p['id']);self.action('pres','plans',p,'consolidate',403)
 def test_independent_plan_and_checklist_approval(self):
  self.profile();p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.b);p=self.action('chair','plans',p,'resolve_row',row_id=slot['id'],disposition='manual_review');p=self.action('chair','plans',p,'consolidate');self.action('chair','plans',p,'approve',403,protocol='Учебный протокол');p=self.action('c1','plans',p,'vote',vote='approve');self.action('c1','plans',p,'approve',409,protocol='Учебный протокол');p=self.action('c2','plans',p,'vote',vote='approve');p=self.action('c1','plans',p,'approve',protocol='Учебный протокол');self.assertEqual(p['state'],'approved')
  cl=self.call('kau','/checklists',{'procedure':'camera','title':'Учебный чек-лист','items':[{'id':'q1','norm':'Учебная норма, пункт 1','question':'Вопрос','evidence':'Учебное доказательство','required':True}],'reason':'Учебно'},201);cl=self.action('committee','checklists',cl,'vote',vote='approve');cl=self.action('chair','checklists',cl,'vote',vote='approve');cl=self.action('chair','checklists',cl,'approve',protocol='Учебный протокол');self.assertEqual(cl['state'],'approved')
 def test_role_boundaries_no_cross_scope_or_conflict_bypass(self):
  profile=self.profile();p=self.plan();cl=self.call('kau','/checklists',{'procedure':'camera','title':'Учебный чек-лист','items':[{'id':'q1','norm':'Учебная норма','question':'Вопрос','evidence':'Доказательство','required':True}],'reason':'Учебно'},201)
  for who in ('c1','secretary'):
   for kind,record in [('profiles',profile),('checklists',cl)]:
    self.assertEqual(self.call(who,'/'+kind)['total'],0);self.call(who,f'/{kind}/{record["id"]}',status=404)
   self.assertEqual(self.call(who,'/inspections')['total'],0)
  self.assertEqual(self.call('c1','/plans')['total'],1);self.assertEqual(self.call('secretary','/plans')['total'],0);self.assertEqual(self.call('committee','/plans')['total'],0)
  b=self.profile(self.b);self.call('chair',f'/profiles/{b["id"]}',status=404)
  i=self.call('chair','/inspections',{'org_id':self.a,'procedure':'camera','start':self.start,'end':self.end,'basis':'Учебная внеплановая','reason':'Учебно'},201)
  self.call('c1',f'/inspections/{i["id"]}',status=404);self.call('secretary',f'/inspections/{i["id"]}',status=404)
  with app.connect() as c:s.seed_conflict(c,'chair',self.a,'declared_conflict','committee',end=access.future(3650))
  self.call('chair',f'/inspections/{i["id"]}',status=404);self.call('chair',f'/profiles/{profile["id"]}',status=404)
 def test_scoped_pagination_query_count_constant(self):
  # Synthetic rows only; compare 1 vs 100 in one SQLite snapshot, no hidden org B.
  import control9_findings as f
  f.init()
  with app.connect() as c:
   def seed(n):
    for k in range(n):
     for org_id in (self.a,self.b):
      i=c.execute("INSERT INTO control9_inspections(organization,membership_episode,procedure,state,version,start,end,origin,creator,created,updated) VALUES(?,1,'camera','planned',1,?,?, 'fixture','{}',?,?)",(org_id,self.start,self.end,org.now(),org.now())).lastrowid
      if org_id==self.a:c.execute("INSERT INTO control9_group(inspection_id,login,role,function) VALUES(?,'inspector','cc','inspector')",(i,))
      fid=c.execute("INSERT INTO findings9(organization,norm_document,norm_clause,norm_key,subject_key,subject_norm,search_norm,description,deadline,state,version,creator,created,updated) VALUES(?,'Synthetic','1','synthetic',?,?, 'synthetic','Synthetic','2028-01-01','draft',1,'{}',?,?)",(org_id,str(i),str(i),org.now(),org.now())).lastrowid
      c.execute('INSERT INTO finding_inspections9 VALUES(?,?,?,?)',(fid,i,org.now(),'{}'))
   def count(who):
    queries=[];c.set_trace_callback(queries.append)
    try:
     status,data=s.get(c,self.u[who],s.BASE+'/inspections',{'limit':'1'});ids=s.readable_inspection_ids(c,self.u[who]);fstatus,fd=f.get(c,self.u[who],f.BASE,{'limit':'1'});return len(queries),status,data,ids,fstatus,fd
    finally:c.set_trace_callback(None)
   seed(1);p1=count('pres');a1=count('inspector');seed(99);p100=count('pres');a100=count('inspector')
   self.assertEqual(p100[2]['total'],200);self.assertEqual(a100[2]['total'],100);self.assertEqual(len(a100[3]),100);self.assertEqual(a100[2]['items'][0]['org_id'],self.a)
   self.assertEqual(p100[5]['total'],200);self.assertEqual(a100[5]['total'],100);self.assertEqual(a100[5]['items'][0]['organization'],self.a)
   self.assertLessEqual(p100[0],p1[0]+3,(p1[0],p100[0]));self.assertLessEqual(a100[0],a1[0]+3,(a1[0],a100[0]))
   print('P9 scoped list + IDs + findings trace: president',p1[0],p100[0],'inspector',a1[0],a100[0])
   # Compare every returned scope against original per-case policy, including negative roles.
   allids=[x[0] for x in c.execute('SELECT id FROM control9_inspections')]
   for who in ('pres','inspector','other','chair','secretary','committee','gd','c1','kau','lead'):
    u=self.u[who]
    for perms in ({'read','act_read','finding_read'},{'act_read'},{'finding_read'}):
     sql,args=s.inspection_scope_sql(c,u,perms);actual={x['id'] for x in c.execute(sql,args)};expected={i for i in allids if any(s.can_inspection(c,u,i,a) for a in perms)};self.assertEqual(actual,expected,(who,perms))
 def test_exact_inspection_gate_and_revocation(self):
  self.profile();p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.b);p=self.action('chair','plans',p,'resolve_row',row_id=slot['id'],disposition='manual_review');p=self.action('chair','plans',p,'consolidate');p=self.action('c1','plans',p,'vote',vote='approve');p=self.action('c2','plans',p,'vote',vote='approve');p=self.action('c1','plans',p,'approve',protocol='Учебно');slot=next(r for r in p['rows'] if r['org_id']==self.a)
  i=self.call('chair','/inspections',{'plan_id':p['id'],'row_id':slot['id'],'reason':'Учебное мероприятие'},201)
  group=[{'login':'inspector','role':'cc','function':'inspector'},{'login':'chair','role':'cc','function':'chair'},{'login':'secretary','role':'cc','function':'secretary'},{'login':'lead','role':'kau','function':'kau_lead'},{'login':'committee','role':'cc','function':'committee'}]
  self.action('chair','inspections',i,'assign',403,group=group+[{'login':'other','role':'cc','function':'inspector'}]);i=self.action('chair','inspections',i,'assign',group=group)
  with app.connect() as c:
   self.assertTrue(s.can_inspection(c,self.u['inspector'],i['id'],'finding_create'));self.assertFalse(s.can_inspection(c,self.u['other'],i['id'],'finding_read'));self.assertFalse(s.can_inspection(c,self.u['pres'],i['id'],'finding_close'));self.assertTrue(s.can_inspection(c,self.u['lead'],i['id'],'finding_act_snapshot'));self.assertFalse(s.can_inspection(c,self.u['lead'],i['id'],'finding_read'))
   c.execute("UPDATE control9_mandates SET revoked_at=? WHERE login='inspector'",(org.now(),));self.assertFalse(s.can_inspection(c,self.u['inspector'],i['id'],'finding_read'))

 def test_inspection_quick_actions_use_scoped_capabilities(self):
  with app.connect() as c:
   def seed(org_id,state,assigned):
    i=c.execute("INSERT INTO control9_inspections(organization,membership_episode,procedure,state,version,start,end,origin,creator,created,updated) VALUES(?,1,'camera',?,1,?,?, 'fixture','{}',?,?)",(org_id,state,self.start,self.end,org.now(),org.now())).lastrowid
    if assigned:c.execute("INSERT INTO control9_group(inspection_id,login,role,function) VALUES(?,'inspector','cc','inspector')",(i,))
    return i
   done=seed(self.a,'completed',True);running=seed(self.a,'in_progress',True);cancelled=seed(self.a,'cancelled',True);foreign=seed(self.b,'completed',False)
  def caps(who,id):return self.call(who,f'/inspections/{id}')['capabilities']
  a=caps('inspector',done);self.assertTrue(all(a[k] for k in ('finding_read','act_read','finding_create','act_create')))
  a=caps('inspector',running);self.assertTrue(a['finding_create']);self.assertFalse(a['act_create'])
  a=caps('inspector',cancelled);self.assertTrue(a['finding_read']);self.assertFalse(a['finding_create']);self.assertFalse(a['act_create'])
  a=caps('pres',done);self.assertTrue(a['finding_read']);self.assertTrue(a['act_read']);self.assertFalse(a['finding_create']);self.assertFalse(a['act_create'])
  self.call('inspector',f'/inspections/{foreign}',status=404)
  import control9_findings as f
  f.init()
  def submit(id):
   with app.connect() as c:
    return f.post(c,self.u['inspector'],f.BASE,{'inspection_id':id,'norm':{'document':'Норма','clause':'1'},'subject_key':'Пункт','description':'Учебный факт','source':{'type':'inspection','id':id,'version':1,'item_id':'q1'},'deadline':'2028-01-01','measures':['Исправить'],'reason':'Учебно'})
  status,data=submit(cancelled);self.assertEqual(status,409,data);self.assertIn('отменённой',data['error'])
  self.assertEqual(submit(foreign)[0],403)
  with app.connect() as c:c.execute("UPDATE control9_mandates SET revoked_at=? WHERE login='inspector'",(org.now(),))
  self.call('inspector',f'/inspections/{done}',status=404)

 def test_independent_load_exception_and_hard_conflict(self):
  self.profile()
  self.call('kau','/profiles',{'org_id':self.b,'category':6,'methodology':'S2-v1','source':'Учебно подтверждённая категория','source_version':'1','last_inspection':'2020-01-01','duration_minutes':240,'reason':'Учебно'},201)
  with app.connect() as c:s.seed_conflict(c,'inspector',self.b,'clear','chair',end=access.future(3650));s.seed_conflict(c,'other',self.b,'declared_conflict','chair',end=access.future(3650))
  p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.b);a=next(r for r in p['rows'] if r['org_id']==self.a);self.assertIsNone(slot['start']);st=a['end'];en=s.add_minutes(st,240)
  self.action('kau','plans',p,'place_row',403,row_id=slot['id'],inspector='other',start=st,end=en,alternatives='Нет другого совместимого интервала')
  p=self.action('kau','plans',p,'place_row',row_id=slot['id'],inspector='inspector',start=st,end=en,alternatives='Нет другого совместимого интервала');exc=p['load_exceptions'][0];self.assertEqual(exc['excess_minutes'],120);self.action('kau','plans',p,'load_confirm',403,exception_id=exc['id']);self.action('chair','plans',p,'consolidate',409)
  p=self.action('chair','plans',p,'load_confirm',exception_id=exc['id']);self.assertEqual(next(r for r in p['rows'] if r['org_id']==self.b)['start'],st);self.assertEqual(p['load_exceptions'][0]['state'],'confirmed')
 def test_transfer_between_years_requires_council_and_preserves_approved_hash(self):
  self.profile();p=self.plan();b=next(r for r in p['rows'] if r['org_id']==self.b);p=self.action('chair','plans',p,'resolve_row',row_id=b['id'],disposition='manual_review');p=self.action('chair','plans',p,'consolidate');p=self.action('c1','plans',p,'vote',vote='approve');p=self.action('c2','plans',p,'vote',vote='approve');p=self.action('c1','plans',p,'approve',protocol='Учебно');a=next(r for r in p['rows'] if r['org_id']==self.a);old=p['approved_sha'];st=f'{self.year+1}-02-01T09:00:00+00:00';en=f'{self.year+1}-02-01T11:00:00+00:00'
  with app.connect() as c:s.seed_availability(c,'inspector',st,en,120)
  p=self.action('chair','plans',p,'reschedule_propose',row_id=a['id'],start=st,end=en);sid=p['shifts'][0]['id'];self.action('chair','plans',p,'reschedule_approve',403,shift_id=sid,protocol='Учебно');p=self.action('c1','plans',p,'reschedule_vote',shift_id=sid,vote='approve');p=self.action('c2','plans',p,'reschedule_vote',shift_id=sid,vote='approve');p=self.action('c1','plans',p,'reschedule_approve',shift_id=sid,protocol='Учебное решение');self.assertEqual(p['approved_sha'],old);self.assertEqual(next(r for r in p['rows'] if r['org_id']==self.a)['start'],a['start']);i=self.call('chair','/inspections',{'plan_id':p['id'],'row_id':a['id'],'reason':'Учебно'},201);self.assertEqual(i['start'],s.stamp(st))
 def test_planning_revalidates_inner_conflict_and_approval(self):
  self.profile();p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.b);p=self.action('chair','plans',p,'resolve_row',row_id=slot['id'],disposition='manual_review');a=next(r for r in p['rows'] if r['org_id']==self.a)
  with app.connect() as c:
   middle=s.add_minutes(a['start'],15);end=s.add_minutes(middle,10);s.seed_conflict(c,'inspector',self.a,'declared_conflict','chair',start=middle,end=end);s.seed_conflict(c,'inspector',self.a,'clear','chair',start=end,end=access.future(3650));self.assertFalse(s.eligible_slot(c,'inspector',self.a,a['start'],a['end']))
  self.action('chair','plans',p,'consolidate',403)
  with app.connect() as c:s.seed_conflict(c,'inspector',self.a,'clear','chair',end=access.future(3650))
  p=self.action('chair','plans',p,'consolidate');p=self.action('c1','plans',p,'vote',vote='approve');p=self.action('c2','plans',p,'vote',vote='approve')
  with app.connect() as c:c.execute("UPDATE control9_mandates SET revoked_at=? WHERE login='inspector'",(org.now(),))
  self.action('c1','plans',p,'approve',403,protocol='Учебно')
 def test_expired_conflict_never_revives_old_clearance(self):
  with app.connect() as c:
   old=access.now();end=s.add_minutes(old,5);s.seed_conflict(c,'inspector',self.a,'declared_conflict','chair',start=old,end=end)
   self.assertFalse(s.clear(c,'inspector',self.a,s.add_minutes(end,5)))
 def test_actual_notice_program_checklist_evidence_and_findings(self):
  import base64,control9_findings as f
  f.init();self.u['member']={'login':'member','role':'member'}
  with app.connect() as c:
   c.execute("INSERT INTO accounts(login,role,salt,hash) VALUES('member','member','synthetic','synthetic')")
   c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('member',self.a))
   grant=access.seed_assignment(c,'member','member','organization',self.a,end=access.future(3650))
   c.execute('DELETE FROM membership_current7 WHERE org_id=?',(self.a,));data=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(self.a,)).fetchone()[0]);data['member_status']='Действующий';data['member_since']='2020-01-01';c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data,ensure_ascii=False),self.a));mem.seed_existing(c)
  os.environ['GUILD_PART07']='1'
  self.profile();p=self.plan();slot=next(r for r in p['rows'] if r['org_id']==self.b);p=self.action('chair','plans',p,'resolve_row',row_id=slot['id'],disposition='manual_review');p=self.action('chair','plans',p,'consolidate');p=self.action('c1','plans',p,'vote',vote='approve');p=self.action('c2','plans',p,'vote',vote='approve');p=self.action('c1','plans',p,'approve',protocol='Учебный протокол');slot=next(r for r in p['rows'] if r['org_id']==self.a)
  cl=self.call('kau','/checklists',{'procedure':'camera','title':'Учебный чек-лист','items':[{'id':'q1','norm':'Учебная норма, пункт 1','question':'Вопрос','evidence':'Учебное доказательство','required':True}],'reason':'Учебно'},201)
  cl=self.action('committee','checklists',cl,'vote',vote='approve');cl=self.action('chair','checklists',cl,'vote',vote='approve');cl=self.action('chair','checklists',cl,'approve',protocol='Учебный протокол')
  i=self.call('chair','/inspections',{'plan_id':p['id'],'row_id':slot['id'],'reason':'Учебное мероприятие'},201);g=[{'login':'inspector','role':'cc','function':'inspector'},{'login':'chair','role':'cc','function':'chair'},{'login':'secretary','role':'cc','function':'secretary'},{'login':'lead','role':'kau','function':'kau_lead'},{'login':'committee','role':'cc','function':'committee'}];i=self.action('chair','inspections',i,'assign',group=g);i=self.action('gd','inspections',i,'authorize',order_ref='Учебный приказ');i=self.action('inspector','inspections',i,'program',checklist_id=cl['id'],program='Учебная программа');self.assertEqual(self.call('inspector','/checklists')['total'],1)
  self.call('member',f'/inspections/{i["id"]}',status=404)
  i=self.action('secretary','inspections',i,'notice_prepare',reference='Учебное уведомление',recipient_login='member');i=self.action('chair','inspections',i,'notice_approve')
  for a in ('notice_queue','notice_transmit','notice_deliver'):i=self.action('secretary','inspections',i,a)
  m=self.call('member',f'/inspections/{i["id"]}');self.assertNotIn('group',m);self.assertEqual(m['version'],5);self.assertTrue(m['capabilities']['notice_acknowledge']);self.action('member','inspections',m,'notice_acknowledge');
  with app.connect() as c:c.execute('UPDATE membership_current7 SET episode=2 WHERE org_id=?',(self.a,))
  self.call('member',f'/inspections/{i["id"]}',status=404)
  with app.connect() as c:c.execute('UPDATE membership_current7 SET episode=1 WHERE org_id=?',(self.a,))
  i=self.call('inspector',f'/inspections/{i["id"]}');self.action('inspector','inspections',i,'start',409)
  with patch.object(s,'now',return_value=s.add_minutes(i['end'],5)):self.action('inspector','inspections',i,'start',409)
  with patch.object(s,'now',return_value=i['start']):
   i=self.action('inspector','inspections',i,'start');self.action('inspector','inspections',i,'answers',409,answers={'q1':{'state':'confirmed_fact','reason':'Учебно','evidence':'Текст недостаточен'}})
   i=self.action('inspector','inspections',i,'upload_evidence',item_id='q1',name='proof.txt',mime='text/plain',content_b64=base64.b64encode(b'SYNTHETIC').decode());eid=i['evidence'][0]['id'];i=self.action('inspector','inspections',i,'answers',answers={'q1':{'state':'confirmed_fact','reason':'Учебно','evidence_ids':[eid]}});
   with patch.object(s,'now',return_value=s.add_minutes(i['end'],5)):self.action('inspector','inspections',i,'complete',409)
   i=self.action('inspector','inspections',i,'complete');self.assertEqual(i['state'],'completed')
  with app.connect() as c:
   code,a=f.post(c,self.u['inspector'],f.BASE,{'inspection_id':i['id'],'norm':{'document':'Учебная норма','clause':'1'},'subject_key':'q1','description':'Учебное замечание','source':{'type':'inspection','id':i['id'],'version':i['version'],'item_id':'q1'},'deadline':'2028-01-01','measures':['Исправить учебный пункт'],'reason':'Учебно'});self.assertEqual(code,201,a)
   self.assertEqual(f.get(c,self.u['other'],f.BASE,{})[1]['total'],0);self.assertEqual(f.get(c,self.u['pres'],f.BASE,{})[1]['total'],1)
   snapshot=a['sources'][0]['snapshot'];self.assertEqual(snapshot['item_id'],'q1');s.recheck_inspection_source(c,snapshot)
   c.execute('UPDATE control9_inspection_evidence SET content=? WHERE id=?',(b'tamper',snapshot['evidence'][0]['id']))
   with self.assertRaises(org.Reject):s.recheck_inspection_source(c,snapshot)
