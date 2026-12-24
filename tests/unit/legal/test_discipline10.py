"""Part10 discipline: real local P9 source and exact case mandates."""
import os,datetime as dt,unittest,json
from unittest.mock import patch
import app,access,organization as org,membership7_access as mem,control9_acts as acts
import test_part09_routes as fixture
PROOF={'name':'training.txt','mime':'text/plain','content_b64':'U3ludGhldGljIHByb29m'}
class DisciplineTests(unittest.TestCase):
 def setUp(self):
  try:import discipline10 as m
  except ImportError:self.fail('discipline10 absent')
  self.m=m;self.f=fixture.Part09FixtureTests();self.addCleanup(self.f.doCleanups);self.f.setUp()
  env=patch.dict(os.environ,{'GUILD_PART10':'1'});env.start();self.addCleanup(env.stop);m.init()
  self.u=dict(self.f.u);self.a=self.f.a;self.b=self.f.b
  with app.connect() as c:
   for label,role,fn,scope in [('sec','dk','dk_secretary',self.a),('chair','dk','dk_chair',self.a),('v1','dk','dk_member',self.a),('v2','dk','dk_member',self.a),('v3','dk','dk_member',self.a),('v4','dk','dk_member',self.a),('other','dk','dk_secretary',self.b),('participant','dk_participant',None,None),('councilsec','council_secretary','dk_council_secretary',self.a),('council','council','dk_council_member',self.a),('council2','council','dk_council_member',self.a)]:
    c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(label,role,'00','synthetic'));self.u[label]={'login':label,'role':role}
    if fn:m.seed_mandate(c,label,role,fn,'organization',scope,end=access.future(365))
   for w in ('chair','v1','v2','v3','v4','council','council2'):m.seed_conflict(c,w,self.a,'clear','sec',end=access.future(365))
 def call(self,w,path='',body=None,status=200,q=None):
  with app.connect() as c:r=self.m.get(c,self.u[w],self.m.BASE+path,q or {}) if body is None else self.m.post(c,self.u[w],self.m.BASE+path,body)
  self.assertEqual(r[0],status,r[1]);return r[1]
 def create(self,**kw):
  return self.call('sec',body={'organization':self.a,'kind':'court','subject':'Учебное дело','reference':'Условное вступившее в силу решение','effective_date':dt.date.today().isoformat(),'evidence':PROOF,'reason':'Учебное основание',**kw},status=201)
 def act(self,w,r,a,status=200,**kw):return self.call(w,f'/{r["id"]}/action',{'action':a,'version':r['version'],'reason':'Учебно',**kw},status)
 def get(self,w,r,status=200):return self.call(w,'/'+str(r['id']),status=status)
 def registered(self):
  r=self.create();self.get('Член А',r,404);self.get('other',r,404)
  return self.act('sec',r,'register',recipient_login=self.u['Член А']['login'],basis_confirmed=True)
 def meeting(self):
  r=self.registered();r=self.act('chair',r,'schedule_meeting',meeting_date=dt.date.today().isoformat(),agenda='Учебная повестка')
  return self.act('sec',r,'record_notice',recipient_login=self.u['Член А']['login'],outcome='received',evidence=PROOF)
 def decision(self,r,**kw):
  roster=[{'login':w,'present':True,'recused':False} for w in ('chair','v1','v2','v3','v4')]
  return self.act('sec',r,'register_external_decision',meeting_date=dt.date.today().isoformat(),roster=roster,votes={'for':4,'against':1,'abstained':0},outcome='apply',measure='warning',terms=[{'requirement':'Учебное требование','due':(dt.date.today()+dt.timedelta(days=10)).isoformat()}],result='Учебный результат',protocol='DK-SYN-1',evidence=PROOF,**kw)
 def test_scoped_cyrillic_subject_search(self):
  case=self.create(subject='Учебное дело 100%')
  for query in ('учебное дело','УЧЕБНОЕ ДЕЛО','100%'):
   ours=self.call('sec',q={'q':[query]})
   self.assertEqual(ours['total'],1);self.assertEqual(ours['items'][0]['id'],case['id'])
   self.assertEqual(self.call('other',q={'q':[query]})['total'],0)
  for query in ('_','0%%','учебное_дело'):
   self.assertEqual(self.call('sec',q={'q':[query]})['total'],0)
 def test_direct_kk_read_rejects_foreign_or_unbound_requested_inspection(self):
  # Существующая разрешённая проверка А не даёт КК права на дело Б.
  a=self.make_ready();inspection=a['source']['inspection_id'];kk='КК А — председатель'
  foreign=self.call('other',body={'organization':self.b,'kind':'court','subject':'Чужая организация Б','reference':'Учебное решение','effective_date':dt.date.today().isoformat(),'evidence':PROOF,'reason':'Учебный ввод'},status=201)
  local=self.create(subject='Ручное дело без источника КК')
  with app.connect() as c:
   for case in (foreign,local):
    c.execute("UPDATE dk10_cases SET kk_request=?,execution_state='checking' WHERE id=?",(org.j({'inspection_id':inspection,'finding_ids':[],'comment':'Повреждённая привязка','stamp':org.now(),'local_only':True}),case['id']))
  for case in (foreign,local):
   self.get(kk,case,404)
   self.act(kk,case,'record_kk_result',404,inspection_id=inspection,finding_ids=[])
  self.assertEqual(self.call(kk)['total'],0)
 def test_manual_process_and_public_scope(self):
  r=self.meeting();p=self.get('Член А',r);self.assertNotIn('source',p);self.assertNotIn('history',p)
  self.get('Член Б',r,404);self.get('other',r,404)
  p=self.act('Член А',p,'submit_material',kind='explanation',text='Условный ответ',evidence=PROOF)
  r=self.get('sec',r);r=self.decision(r);self.act('sec',r,'confirm_record',403,evidence=PROOF)
  r=self.act('chair',r,'confirm_record',evidence=PROOF)
  self.assertEqual(r['decision_state'],'confirmed_local');self.assertEqual(r['execution_state'],'awaiting_delivery')
  r=self.act('sec',r,'record_decision_delivery',outcome='received',evidence=PROOF)
  p=self.get('Член А',r);self.assertTrue(p['local_only']);self.assertEqual(p['decision']['outcome'],'apply')
  p=self.act('Член А',p,'submit_remediation',text='Выполнено, учебно',evidence=PROOF)
  r=self.get('chair',r);self.assertEqual(r['execution_state'],'reported')
  self.act('chair',r,'confirm_execution',409,evidence=PROOF,protocol='DK-SYN-2')
 def test_vote_roster_conflict_no_live_voting_and_episode(self):
  r=self.meeting()
  self.act('v1',r,'vote',400,vote='for')
  with app.connect() as c:self.m.seed_conflict(c,'v4',self.a,'declared_conflict','sec',end=access.future(365))
  # An external record cannot be confirmed with a conflicted participant voting.
  roster=[{'login':w,'present':True,'recused':False} for w in ('chair','v1','v2','v3','v4')]
  self.act('sec',r,'register_external_decision',409,meeting_date=dt.date.today().isoformat(),roster=roster,votes={'for':4,'against':1,'abstained':0},outcome='apply',measure='warning',terms=[{'requirement':'Учебно','due':dt.date.today().isoformat()}],result='Учебно',protocol='P',evidence=PROOF)
  with app.connect() as c:
   self.m.seed_mandate(c,'participant','dk_participant','dk_participant','case',r['id'],end=access.future(5))
  p=self.get('participant',r);self.assertNotIn('history',p)
  with app.connect() as c:c.execute('UPDATE membership_current7 SET episode=episode+1 WHERE org_id=?',(self.a,))
  self.get('Член А',r,403);self.get('participant',r)
 def test_appeal_council_record_independent_no_membership_change(self):
  r=self.decision(self.meeting());r=self.act('chair',r,'confirm_record',evidence=PROOF);r=self.act('sec',r,'record_decision_delivery',outcome='received',evidence=PROOF)
  p=self.get('Член А',r);p=self.act('Член А',p,'submit_appeal',text='Учебная жалоба',evidence=PROOF)
  r=self.get('chair',r);r=self.act('chair',r,'prepare_council_handoff',evidence=PROOF)
  r=self.get('councilsec',r);r=self.act('councilsec',r,'register_council_receipt',evidence=PROOF)
  r=self.act('councilsec',r,'register_council_result',result='Учебное решение',protocol='S-1',meeting_date=dt.date.today().isoformat(),roster=[{'login':'council','present':True,'recused':False},{'login':'council2','present':True,'recused':False}],votes={'for':2,'against':0,'abstained':0},quorum_reference='Учебный протокол внешнего состава',evidence=PROOF)
  self.assertEqual(r['appeal_state'],'received');self.act('councilsec',r,'confirm_council_result',403,evidence=PROOF)
  r=self.get('council',r);r=self.act('council',r,'confirm_council_result',evidence=PROOF)
  self.assertEqual(r['appeal_state'],'reviewed_local')
  with app.connect() as c:self.assertTrue(mem.member_active(c,self.a))
 def test_changed_material_returns_external_record_for_reregistration(self):
  r=self.decision(self.meeting());p=self.get('Член А',r);p=self.act('Член А',p,'submit_material',kind='objection',text='Новая информация',evidence=PROOF)
  r=self.get('chair',r);self.act('chair',r,'confirm_record',409,evidence=PROOF)
  r=self.act('chair',r,'return_record',comment='Требуется новая версия')
  self.assertEqual(r['decision_state'],'meeting')
  r=self.get('sec',r);r=self.decision(r)
  with app.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM dk10_decisions WHERE case_id=?',(r['id'],)).fetchone()[0],2)
 def test_full_kk_remediation_closes_only_after_external_record(self):
  r=self.make_ready();r=self.act('sec',r,'register',recipient_login=self.u['Член А']['login'],basis_confirmed=True);r=self.act('chair',r,'schedule_meeting',meeting_date=dt.date.today().isoformat(),agenda='Учебная повестка');r=self.act('sec',r,'record_notice',recipient_login=self.u['Член А']['login'],outcome='received',evidence=PROOF)
  r=self.decision(r);r=self.act('chair',r,'confirm_record',evidence=PROOF);r=self.act('sec',r,'record_decision_delivery',outcome='received',evidence=PROOF)
  p=self.get('Член А',r);p=self.act('Член А',p,'submit_remediation',text='Учебное устранение',evidence=PROOF)
  r=self.get('chair',r);r=self.act('chair',r,'request_kk_recheck',comment='Проверить по КК');self.assertEqual(r['execution_state'],'checking')
  k=r['kk_request'];f=__import__('control9_findings');ins=self.u['КК А — проверяющий'];chair=self.u['КК А — председатель']
  with app.connect() as c:
   id=k['finding_ids'][0];path=f.BASE+'/'+str(id)+'/action';code,x=f.get(c,ins,f.BASE+'/'+str(id),{});self.assertEqual(code,200,x)
   def step(u,a,**kw):
    nonlocal x
    code,x=f.post(c,u,path,{'action':a,'version':x['version'],'reason':'Учебно',**kw});self.assertEqual(code,200,x)
   step(ins,'add_evidence',purpose='remediation',**PROOF);eid=x['evidence'][-1]['id'];mid=x['measures'][0]['id'];step(ins,'remediation',measure_id=mid,evidence_ids=[eid]);step(chair,'verify_remediation',measure_id=mid,outcome='accepted');step(chair,'close')
  r=self.get('КК А — председатель',r);self.assertNotIn('notice',r);self.assertNotIn('agenda',r);self.assertNotIn('decision',r);r=self.act('КК А — председатель',r,'record_kk_result',inspection_id=k['inspection_id'],finding_ids=k['finding_ids'])
  r=self.get('chair',r);self.act('chair',r,'confirm_execution',409,protocol='DK-SYN-2',evidence=PROOF)
  r=self.get('sec',r);r=self.act('sec',r,'register_execution_result',protocol='DK-SYN-2',evidence=PROOF)
  r=self.get('chair',r);r=self.act('chair',r,'confirm_execution',protocol='DK-SYN-2',evidence=PROOF);self.assertEqual(r['execution_state'],'closed_local')
  with app.connect() as c:self.assertTrue(mem.member_active(c,self.a))
 def make_ready(self):
  # Generate true ready handoff through existing Part9 API, not direct insert.
  c1=self.u['КК А — председатель'];c2=self.u['КК А — член комитета']
  with app.connect() as c:
   r=next(dict(z) for z in c.execute('SELECT * FROM acts9 WHERE organization=?',(self.a,)))
   path=acts.BASE+'/'+str(r['id'])+'/action'
   def a(u,name,**extra):
    nonlocal r
    code,out=acts.post(c,u,path,{'action':name,'version':r['version'],'reason':'Учебно',**extra});self.assertEqual(code,200,out);r=out
   with patch.object(acts,'today',return_value=dt.date.today()+dt.timedelta(days=8)):
    a(c1,'committee_vote',vote='handoff',evidence=PROOF);a(c2,'committee_vote',vote='handoff',evidence=PROOF);a(c1,'committee_review',outcome='handoff',meeting={'number':'K-SYN','result':'Учебно'},evidence=PROOF);a(c1,'handoff_dk',evidence=PROOF)
   self.m.sync_ready(c);self.m.sync_ready(c)
  rows=self.call('sec')['items'];self.assertEqual(len(rows),1);r=self.get('sec',rows[0]);self.assertEqual(r['intake_state'],'draft');self.assertIsNone(r['received_at']);self.get('Член А',r,404)
  return r
 def test_transmission_only_not_sufficient_for_meeting_decision(self):
  r=self.registered();r=self.act('chair',r,'schedule_meeting',meeting_date=dt.date.today().isoformat(),agenda='Учебная повестка')
  r=self.act('sec',r,'record_notice',recipient_login=self.u['Член А']['login'],outcome='transmitted_local',evidence=PROOF)
  roster=[{'login':w,'present':True,'recused':False} for w in ('chair','v1','v2','v3','v4')]
  self.act('sec',r,'register_external_decision',409,meeting_date=dt.date.today().isoformat(),roster=roster,votes={'for':4,'against':1,'abstained':0},outcome='apply',measure='warning',terms=[{'requirement':'Учебно','due':dt.date.today().isoformat()}],result='Учебно',protocol='P',evidence=PROOF)
 def test_temporary_participant_read_only_without_explicit_writes(self):
  r=self.decision(self.meeting());r=self.act('chair',r,'confirm_record',evidence=PROOF);r=self.act('sec',r,'record_decision_delivery',outcome='received',evidence=PROOF)
  with app.connect() as c:self.m.seed_mandate(c,'participant','dk_participant','dk_participant','case',r['id'],end=access.future(5))
  p=self.get('participant',r);self.assertFalse(p['capabilities']['submit_appeal']);self.act('participant',p,'submit_appeal',403,text='Неправомерная жалоба',evidence=PROOF)
  with app.connect() as c:self.m.seed_mandate(c,'participant','dk_participant','dk_participant','case',r['id'],end=access.future(5),participant_actions={'submit_material'})
  p=self.get('participant',r);self.assertTrue(p['capabilities']['submit_material']);self.assertFalse(p['capabilities']['submit_appeal']);self.act('participant',p,'submit_material',kind='explanation',text='Разрешённое пояснение',evidence=PROOF)
 def test_stale_council_package_blocks_result_after_new_objection(self):
  r=self.decision(self.meeting());r=self.act('chair',r,'confirm_record',evidence=PROOF);r=self.act('sec',r,'record_decision_delivery',outcome='received',evidence=PROOF)
  p=self.get('Член А',r);p=self.act('Член А',p,'submit_appeal',text='Первое обращение',evidence=PROOF)
  r=self.get('chair',r);r=self.act('chair',r,'prepare_council_handoff',evidence=PROOF);r=self.get('councilsec',r);r=self.act('councilsec',r,'register_council_receipt',evidence=PROOF)
  p=self.get('Член А',r);self.act('Член А',p,'submit_material',kind='objection',text='Новые сведения',evidence=PROOF)
  r=self.get('councilsec',r);self.act('councilsec',r,'register_council_result',409,result='Учебное решение',protocol='S-1',meeting_date=dt.date.today().isoformat(),roster=[{'login':'council','present':True,'recused':False},{'login':'council2','present':True,'recused':False}],votes={'for':2,'against':0,'abstained':0},quorum_reference='Учебный протокол внешнего состава',evidence=PROOF)
  r=self.get('chair',r);r=self.act('chair',r,'return_council_package',comment='Новые материалы требуют новой описи');self.assertEqual(r['appeal_state'],'submitted');self.assertIsNone(r['council_receipt']);r=self.act('chair',r,'prepare_council_handoff',evidence=PROOF);r=self.get('councilsec',r);r=self.act('councilsec',r,'register_council_receipt',evidence=PROOF);self.assertEqual(r['appeal_state'],'received')
 def test_same_physical_person_cannot_confirm_secretary_record(self):
  r=self.decision(self.meeting())
  with app.connect() as c:
   self.assertTrue(c.execute("SELECT 1 FROM sqlite_master WHERE name='dk10_people'").fetchone(),'explicit person mapping required')
   c.execute("UPDATE dk10_people SET person_key=(SELECT person_key FROM dk10_people WHERE login='sec') WHERE login='chair'")
  self.act('chair',r,'confirm_record',403,evidence=PROOF)
 def test_duplicate_physical_person_roster_rejected(self):
  r=self.meeting()
  with app.connect() as c:c.execute("UPDATE dk10_people SET person_key=(SELECT person_key FROM dk10_people WHERE login='v1') WHERE login='v4'")
  roster=[{'login':w,'present':True,'recused':False} for w in ('chair','v1','v2','v3','v4')]
  self.act('sec',r,'register_external_decision',409,meeting_date=dt.date.today().isoformat(),roster=roster,votes={'for':4,'against':1,'abstained':0},outcome='apply',measure='warning',terms=[{'requirement':'Учебно','due':dt.date.today().isoformat()}],result='Учебно',protocol='P',evidence=PROOF)
 def test_p9_ready_draft_idempotent_and_stale(self):
  r=self.make_ready()
  with app.connect() as c:c.execute("UPDATE act_handoffs9 SET state='stale'")
  self.act('sec',r,'register',409,recipient_login=self.u['Член А']['login'],basis_confirmed=True)
  with app.connect() as c:self.assertIsNone(c.execute('SELECT sent_at FROM act_handoffs9').fetchone()[0])
if __name__=='__main__':unittest.main()
