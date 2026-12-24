"""Actual SQLite and findings module, isolated narrow scheduling fixture."""
import os,tempfile,unittest,datetime as dt,base64,json
from pathlib import Path
from unittest.mock import patch
import app,access,organization as org,control9_findings as f
PROOF={'name':'proof.txt','mime':'text/plain','content_b64':'U3ludGhldGljIHByb29m'}
ANALYSIS={k:'Сведения проверены по учебному источнику' for k in ('risks','dynamics','contracts','forecast','recommendations')}
class Policy:
 def __init__(self,a,b):self.rows={10:{'id':10,'org_id':a,'version':1,'program_version':1,'checklist_version':1,'procedure':'field','start':'2026-01-01','end':'2026-01-02','completed_at':'2026-01-02','program':{'id':1,'version':1},'checklist':{'id':1,'version':1},'state':'completed'},20:{'id':20,'org_id':b,'version':1}}
 def can_inspection(self,c,u,i,a):
  if i not in self.rows:return False
  w=u['login']
  if i==20:return w=='foreign'
  if w=='pres':return a in {'act_read','finding_read','read'}
  if w=='member':return a in {'act_read','act_object','objection'}
  if w=='memberb':return False
  roles={'inspector':{'act_create','act_revise','act_delivery','finding_create','finding_evidence','finding_remediate'},'lead':{'act_kau_review'},'chair':{'act_chair','act_committee_vote','act_committee_review','act_handoff','act_close','act_recheck'},'reviewer':{'act_committee_vote','finding_verify','finding_close','act_recheck'}}
  if w in roles:return a in roles[w]|{'act_read','finding_read','finding_act_snapshot','read'}
  return False
 def inspection_context(self,c,u,i):return dict(self.rows[i]) if i in self.rows and self.can_inspection(c,u,i,'act_read') else None
 def readable_inspection_ids(self,c,u):return {i for i in self.rows if self.can_inspection(c,u,i,'act_read')}
 def can_source(self,c,u,inspection_id,source_kind,id,version):return source_kind=='inspection' and id==inspection_id and self.can_inspection(c,u,id,'finding_create') and version==self.rows[id]['version']
class ActsTests(unittest.TestCase):
 def setUp(self):
  try:import control9_acts
  except ImportError:self.fail('act module absent')
  self.n=control9_acts
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART09':'1'});env.start();self.addCleanup(env.stop);access.init();f.init();self.n.init()
  self.u={l:{'login':l,'role':r} for l,r in {'pres':'president','inspector':'cc','reviewer':'cc','chair':'cc','lead':'kau','foreign':'cc','member':'member','memberb':'member'}.items()}
  with app.connect() as c:
   for l,u in self.u.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(l,u['role'],'00','synthetic'))
   self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика'})
   self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика'})
  self.p=Policy(self.a,self.b)
  with app.connect() as c:
   code,d=f.post(c,self.u['inspector'],f.BASE,{'inspection_id':10,'norm':{'document':'Synthetic','clause':'1'},'subject_key':'X','description':'Учебное замечание','source':{'type':'inspection','id':10,'version':1},'deadline':'2027-01-15','measures':['Проверить'],'reason':'Synthetic'},policy=self.p);self.assertEqual(code,201,d)
   self.finding=d['id'];path=f.BASE+'/'+str(self.finding)+'/action';code,d=f.post(c,self.u['inspector'],path,{'action':'add_evidence','version':d['version'],'reason':'Synthetic','purpose':'observation',**PROOF},policy=self.p);self.assertEqual(code,200,d)
   code,d=f.post(c,self.u['reviewer'],path,{'action':'verify','version':d['version'],'reason':'Synthetic','evidence_ids':[d['evidence'][0]['id']]},policy=self.p);self.assertEqual(code,200,d)
 def call(self,who,path='',body=None,status=200):
  with app.connect() as c:r=self.n.get(c,self.u[who],self.n.BASE+path,{},policy=self.p) if body is None else self.n.post(c,self.u[who],self.n.BASE+path,body,policy=self.p)
  self.assertEqual(r[0],status,r[1]);return r[1]
 def create(self,**change):
  return self.call('inspector','',{'inspection_id':10,'inspection_version':1,'finding_ids':[self.finding],'analysis':ANALYSIS,'result':'Учебный результат','place':'Махачкала','reason':'Учебное основание',**change},201)
 def act(self,w,r,a,status=200,**fields):
  return self.call(w,f'/{r["id"]}/action',{'action':a,'version':r['version'],'reason':'Учебное основание',**fields},status)
 def test_issued_public_objection_collective_handoff(self):
  r=self.create();self.call('member','/'+str(r['id']),status=404);self.call('memberb','/'+str(r['id']),status=404)
  self.act('inspector',r,'review_kau',403,outcome='approve',evidence=PROOF)
  r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF)
  r=self.act('chair',r,'chair_approve',evidence=PROOF);self.assertEqual(len(r['copies']),2)
  self.act('inspector',r,'record_delivery',400,outcome='received',received_date=(dt.date.today()-dt.timedelta(days=1)).isoformat(),evidence=PROOF)
  r=self.act('inspector',r,'record_delivery',outcome='received',received_date=dt.date.today().isoformat(),evidence=PROOF)
  pub=self.call('member','/'+str(r['id']));self.assertNotIn('analysis',pub);self.assertNotIn('sources',str(pub));self.assertEqual(pub['state'],'issued')
  pub=self.act('member',pub,'object',text='Возражение члена',finding_ids=[self.finding],evidence=PROOF)
  later=patch.object(self.n,'today',return_value=dt.date.today()+dt.timedelta(days=6));later.start();self.addCleanup(later.stop)
  r=self.call('chair','/'+str(r['id']));self.act('chair',r,'committee_review',409,outcome='handoff',meeting={'number':'K-1','result':'Подтверждено'},evidence=PROOF)
  r=self.act('chair',r,'committee_vote',vote='handoff',evidence=PROOF);r=self.act('reviewer',r,'committee_vote',vote='handoff',evidence=PROOF)
  r=self.act('chair',r,'committee_review',outcome='handoff',meeting={'number':'K-1','result':'Подтверждено'},evidence=PROOF)
  r=self.act('chair',r,'handoff_dk',evidence=PROOF);self.assertEqual(r['handoff']['state'],'ready');self.assertIsNone(r['handoff']['sent_at']);self.act('chair',r,'handoff_dk',409,evidence=PROOF)
  pub=self.call('member','/'+str(r['id']));self.act('member',pub,'object',text='Позднее пояснение',finding_ids=[],evidence=PROOF);r=self.call('chair','/'+str(r['id']));self.assertEqual(r['handoff']['state'],'stale');self.assertEqual(r['state'],'issued')
 def test_stale_snapshot_and_scope(self):
  r=self.create();self.call('foreign','/'+str(r['id']),status=404)
  self.p.rows[10]['version']=2
  self.act('lead',r,'review_kau',409,outcome='approve',evidence=PROOF)

 def test_foreign_or_tampered_finding_prevents_act_approval(self):
  with app.connect() as c:
   c.execute("UPDATE finding_evidence9 SET content=? WHERE finding_id=?",(b'tamper',self.finding))
  self.call('inspector','',{'inspection_id':10,'inspection_version':1,'finding_ids':[self.finding],'analysis':ANALYSIS,'result':'Учебный результат','place':'Махачкала','reason':'Учебное основание'},status=409)
 def test_no_member_copy_without_approval_or_receipt(self):
  r=self.create()
  self.call('member','/'+str(r['id']),status=404)
  r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF)
  r=self.act('chair',r,'chair_approve',evidence=PROOF)
  self.call('member','/'+str(r['id']),status=404)
  r=self.act('inspector',r,'record_delivery',outcome='refused',received_date=None,evidence=PROOF)
  pub=self.call('member','/'+str(r['id']));self.assertIsNone(pub['objection_due'])
  self.act('chair',r,'committee_vote',409,vote='handoff',evidence=PROOF)
 def test_act_copy_hash_is_public_copy_not_internal_note(self):
  r=self.create();r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF);r=self.act('chair',r,'chair_approve',evidence=PROOF)
  self.assertEqual(r['copies'][0]['sha256'],r['copies'][1]['sha256']);self.assertNotEqual(r['sha256'],r['copies'][0]['sha256'])
  r=self.act('inspector',r,'record_delivery',outcome='received',received_date=dt.date.today().isoformat(),evidence=PROOF)
  d=self.call('member','/'+str(r['id']));self.assertEqual(d['sha256'],r['copies'][0]['sha256'])
 def test_close_only_after_verified_remediation_with_actual_evidence(self):
  r=self.create();r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF);r=self.act('chair',r,'chair_approve',evidence=PROOF)
  r=self.act('inspector',r,'record_delivery',outcome='received',received_date=dt.date.today().isoformat(),evidence=PROOF)
  future=patch.object(self.n,'today',return_value=dt.date.today()+dt.timedelta(days=6));future.start();self.addCleanup(future.stop)
  r=self.act('chair',r,'committee_vote',vote='recheck',evidence=PROOF);r=self.act('reviewer',r,'committee_vote',vote='recheck',evidence=PROOF)
  r=self.act('chair',r,'committee_review',outcome='recheck',meeting={'number':'K-2','result':'Повторная сверка'},evidence=PROOF)
  self.act('chair',r,'close',409,evidence=PROOF)
  with app.connect() as c:
   path=f.BASE+'/'+str(self.finding);code,d=f.get(c,self.u['inspector'],path,{},policy=self.p);self.assertEqual(code,200,d)
   def action(w,a,**fields):
    nonlocal d
    code,d=f.post(c,self.u[w],path+'/action',{'action':a,'version':d['version'],'reason':'Synthetic',**fields},policy=self.p);self.assertEqual(code,200,d)
   action('inspector','add_evidence',purpose='remediation',**(PROOF|{'content_b64':'UmVtZWRpYXRpb24='}))
   action('inspector','remediation',measure_id=d['measures'][0]['id'],evidence_ids=[d['evidence'][-1]['id']])
   action('reviewer','verify_remediation',measure_id=d['measures'][0]['id'],outcome='accepted')
   action('reviewer','close')
  self.act('chair',r,'close',400)
  r=self.act('chair',r,'close',evidence=PROOF);self.assertEqual(r['state'],'closed')
  self.assertEqual(r['history'][-1]['details']['closure']['findings'][0]['state'],'closed')

 def test_planned_end_is_not_actual_completion(self):
  self.p.rows[10].pop('completed_at')
  self.call('inspector','',{'inspection_id':10,'inspection_version':1,'finding_ids':[self.finding],'analysis':ANALYSIS,'result':'Учебный результат','place':'Махачкала','reason':'Учебное основание'},status=409)

 def test_agreed_objection_term_requires_live_chair_and_proof(self):
  r=self.create();r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF);r=self.act('chair',r,'chair_approve',evidence=PROOF)
  r=self.act('inspector',r,'record_delivery',outcome='received',received_date=dt.date.today().isoformat(),evidence=PROOF)
  new_due=(dt.date.today()+dt.timedelta(days=10)).isoformat()
  self.act('inspector',r,'extend_objections',403,new_due=new_due,evidence=PROOF)
  r=self.act('chair',r,'extend_objections',new_due=new_due,evidence=PROOF)
  self.assertEqual(self.call('member','/'+str(r['id']))['objection_due'],new_due)
 def test_real_schedule_adapter_role_and_delivery_scope(self):
  import control9_schedule as schedule,membership7_access as mem
  schedule.init();mem.init()
  self.u['secretary']={'login':'secretary','role':'cc'};self.u['gd']={'login':'gd','role':'director'}
  with app.connect() as c:
   for w in ('secretary','gd'):c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(w,self.u[w]['role'],'00','synthetic'))
   for w,fn in [('inspector','inspector'),('reviewer','committee'),('lead','kau_lead'),('chair','chair'),('secretary','secretary'),('gd','gd')]:schedule.seed_mandate(c,w,self.u[w]['role'],fn,'process','control9')
   for w in ('inspector','reviewer','lead','chair','secretary'):schedule.seed_conflict(c,w,self.a,'clear','reviewer' if w=='chair' else 'chair')
   c.execute("INSERT INTO control9_inspections(id,organization,procedure,state,version,start,end,origin,creator,order_ref,program,program_version,checklist_version,checklist,answers,completed_at,created,updated) VALUES(50,?,'camera','completed',1,?,?,'Synthetic',?,'Synthetic order',?,1,1,?,?,?, ?,?)",(self.a,'2026-01-01T09:00:00+00:00','2026-01-02T09:00:00+00:00',org.j(self.u['inspector']),org.j({'text':'Synthetic'}),org.j([{'id':'x','required':True}]),org.j({'x':{'state':'confirmed_compliance','evidence':'Synthetic','reason':'Synthetic'}}),org.now(),org.now(),org.now()))
   for w,fn in [('inspector','inspector'),('reviewer','committee'),('lead','kau_lead'),('chair','chair'),('secretary','secretary')]:c.execute('INSERT INTO control9_group(inspection_id,login,role,function) VALUES(50,?,?,?)',(w,self.u[w]['role'],fn))
   # A clean inspection is not the absence of an entered result; checklist is complete.
   code,r=self.n.post(c,self.u['inspector'],self.n.BASE,{'inspection_id':50,'inspection_version':1,'finding_ids':[],'analysis':ANALYSIS,'result':'Сведения подтверждены','place':'Учебное место','reason':'Synthetic'})
   self.assertEqual(code,201,r)
   path=self.n.BASE+'/'+str(r['id'])
   code,r=self.n.post(c,self.u['lead'],path+'/action',{'action':'review_kau','version':r['version'],'reason':'Synthetic','outcome':'approve','evidence':PROOF});self.assertEqual(code,200,r)
   code,r=self.n.post(c,self.u['chair'],path+'/action',{'action':'chair_approve','version':r['version'],'reason':'Synthetic','evidence':PROOF});self.assertEqual(code,200,r)
   code,r=self.n.post(c,self.u['secretary'],path+'/action',{'action':'record_delivery','version':r['version'],'reason':'Synthetic','outcome':'received','received_date':dt.date.today().isoformat(),'evidence':PROOF});self.assertEqual(code,200,r)
   self.assertEqual(self.n.get(c,self.u['gd'],self.n.BASE,{})[1]['total'],0)
   self.assertEqual(self.n.get(c,self.u['gd'],path,{})[0],404)
 def test_insufficient_checklist_is_not_a_clean_inspection(self):
  self.p.rows[11]=dict(self.p.rows[10],id=11,checklist=[{'id':'x','required':True}],answers={'x':{'state':'insufficient_data','reason':'Нет сведений','evidence':None}})
  r=self.call('inspector','',{'inspection_id':11,'inspection_version':1,'finding_ids':[],'analysis':ANALYSIS,'result':'Недостаток сведений','place':'Учебное место','reason':'Учебно'},201)
  self.assertEqual(r['snapshot']['checklist_status'],'requires_review')
  r=self.act('lead',r,'review_kau',outcome='approve',evidence=PROOF);r=self.act('chair',r,'chair_approve',evidence=PROOF)
  r=self.act('inspector',r,'record_delivery',outcome='received',received_date=dt.date.today().isoformat(),evidence=PROOF)
  later=patch.object(self.n,'today',return_value=dt.date.today()+dt.timedelta(days=6));later.start();self.addCleanup(later.stop)
  r=self.act('chair',r,'committee_vote',vote='no_violation',evidence=PROOF);r=self.act('reviewer',r,'committee_vote',vote='no_violation',evidence=PROOF)
  self.act('chair',r,'committee_review',409,outcome='no_violation',meeting={'number':'K-3','result':'Нет данных'},evidence=PROOF)
