"""New cumulative modes preserve the Part11 historical mode and reject foreign databases."""
import os,pathlib,sqlite3,tempfile,unittest,sys
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).parent/'source'))
import part2_launch as p
class NewModeTests(unittest.TestCase):
 def test_modes_and_markers(self):
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
   for n,flags in [(10,{*range(2,11)}),(11,{*range(2,10),11}),(12,{*range(2,13)})]:
    db=pathlib.Path(t)/f'{n}.sqlite3'
    with sqlite3.connect(db) as c:
     c.execute(f'CREATE TABLE part{n}_training(marker TEXT PRIMARY KEY NOT NULL)')
     c.execute(f'INSERT INTO part{n}_training VALUES(?)',(f'gilds-part{n:02}-synthetic-v1',))
    mode={f'part{n}':True}
    p.validate_database(db,**mode)
    for wrong in (9,10,11,12):
     if wrong!=n:
      with self.assertRaises(RuntimeError):p.validate_database(db,**{f'part{wrong}':True})
    p.configure_offline(db,**mode)
    self.assertEqual({i for i in range(2,13) if os.environ.get(f'GUILD_PART{i:02}')=='1'},flags)
    p.configure_offline(db,part8=True)
    self.assertFalse(any(os.environ.get(f'GUILD_PART{i:02}') for i in (9,10,11,12)))

class FullFixtureTests(unittest.TestCase):
 def test_new_modes_fixtures_and_all_role_http_dashboards(self):
  import wizard as w,app,portal,suite,json,threading,access
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t))
    prior,_=w.init_part10(work);before=prior.read_bytes()
    db,creds=w.init_part12(work)
    self.assertEqual(prior.read_bytes(),before)
    self.assertEqual(len(creds),len({x['login'] for x in creds}))
    self.assertGreaterEqual(len(creds),75)
    with self.assertRaises(RuntimeError):w.bind(db,part11=True)
    with self.assertRaises(RuntimeError):w.bind(prior,part12=True)
    w.bind(db,part12=True)
    self.assertEqual(w.health(db)['integrity'],'OK')
    http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}));base='http://127.0.0.1:'+str(http.server_port)
    def call(path,token='',body=None):
     req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
     try:
      with opener.open(req,timeout=10) as r:return r.status,r.read()
     except HTTPError as e:
      with e:return e.code,e.read()
    try:
     for path in ('/api/discipline10/cases','/api/legal10/cases','/api/governance12/meetings','/api/governance12/decisions','/api/governance12/services/overview'):
      self.assertEqual(call(path)[0],401,path)
     tokens={};sections={}
     for x in creds:
      code,data=call('/api/login',body={'login':x['login'],'password':x['password']})
      self.assertEqual(code,200,(x['label'],data));token=json.loads(data)['token'];tokens[x['label']]=token
      code,data=call('/api/suite/dashboard',token);self.assertEqual(code,200,(x['label'],data))
      d=json.loads(data);self.assertTrue(d['part10']);self.assertTrue(d['part12']);self.assertEqual(d['role_id'],x['role'])
      code,data=call('/api/workspace5/dashboard',token);self.assertEqual(code,200,(x['label'],data))
      sections[x['label']]={a['section'] for a in json.loads(data)['registries']}
      if x['role'] in {'dk','dk_participant','legal_counsel','legal_lead','legal_representative','aho_worker','aho_supervisor','guild_agent','agent_supervisor','committee_expert','committee_chair','assembly_secretary','assembly_commission','first_deputy','exec_secretary'}:
       self.assertEqual(call('/api/organizations',token)[0],403,x['label'])
     for label,section in [('Президент','governance12-decisions'),('Юрист А','legal10-cases'),('Юрист Б','legal10-cases')]:
      self.assertIn(section,sections[label],(label,sections[label]))
     self.assertNotIn('governance12-orders',sections['Член А'])
     self.assertNotIn('governance12-mandates',sections['Член А'])
     self.assertNotIn('legal10-cases',sections['Кандидат А'])
     core_token=tokens['Президент']
     code,data=call('/api/governance12/meetings',core_token);self.assertEqual(code,200,data)
     code,data=call('/api/governance12/decisions?organ=president',core_token);self.assertEqual(code,200,data);orders=json.loads(data)['items'];self.assertTrue(orders);self.assertEqual(orders[0]['outcome'],'recorded');self.assertEqual(call('/api/governance12/decisions/'+str(orders[0]['id'])+'/extract',core_token)[0],200)
     self.assertIn(call('/api/governance12/decisions/'+str(orders[0]['id']),tokens['Член А'])[0],(403,404))
     code,data=call('/api/legal10/cases',tokens['Юрист А']);self.assertEqual(code,200,data)
     for row in json.loads(data)['items']:
      self.assertEqual(call('/api/legal10/cases/'+str(row['id']),tokens['Юрист Б'])[0],404)
     # Revoking global appointment while specialized observer grant remains cannot resurrect President.
     with app.connect() as c:
      pres=next(x for x in creds if x['label']=='Президент')
      c.execute('UPDATE access_appointments SET revoked_at=? WHERE login=? AND role=?',(access.now(),pres['login'],'president'))
      self.assertNotIn('president',access.roles_for(c,pres['login']))
     self.assertEqual(call('/api/governance12/meetings',core_token)[0],403)
    finally:http.shutdown();thread.join();http.server_close()
  finally:app.DB=old;portal.SESSIONS.clear()

 def test_verified_council_record_controls_new_plan(self):
  import wizard as w,app,portal,datetime as dt,base64,control9_schedule as schedule
  import governance12_core as g,governance12_record as rec,governance12_execution as ex,next12_integration as integration
  old=app.DB;today=dt.datetime.now(dt.timezone.utc).date()
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    db,creds=w.init_part12(w.prepare(pathlib.Path(t)))
    by={x['label']:{'login':x['login'],'role':x['role']} for x in creds}
    direction=by['КАУ — направление 4'];chair=by['КК — председатель графика'];council=by['Совет — проверяющий 1'];pres=by['Президент']
    with app.connect() as c:
     sec=dict(c.execute("SELECT login,role FROM g12_grants WHERE organ='council' AND role='council_secretary' LIMIT 1").fetchone())
     code,plan=schedule.post(c,direction,schedule.BASE+'/plans',{'year':today.year+2,'procedure':'camera','reason':'Учебный проект для нового внешнего решения'})
     self.assertIn(code,(200,201),plan)
     route=schedule.BASE+'/plans/'+str(plan['id'])+'/action'
     for row in plan['rows']:
      if row['coverage'] in {'unknown','new'} or row['coverage']=='due' and not row['start']:
       code,plan=schedule.post(c,chair,route,{'action':'resolve_row','version':plan['version'],'reason':'Учебная ручная проверка охвата','row_id':row['id'],'disposition':'manual_review'})
       self.assertEqual(code,200,plan)
     code,plan=schedule.post(c,chair,route,{'action':'consolidate','version':plan['version'],'reason':'Учебный сведённый план'})
     self.assertEqual(code,200,plan)
     for action,extra in [('vote',{'vote':'approve'}),('approve',{'protocol':'Fake singleton'})]:
      code,_=schedule.post(c,council,route,{'action':action,'version':plan['version'],'reason':'Legacy bypass',**extra});self.assertGreaterEqual(code,400)
     self.assertEqual(schedule.row(c,'plans',plan['id'])['state'],'consolidated')
     ref={'module':'control9','id':plan['id']};src=rec.source_projection(c,sec,'control9',plan['id'])
     self.assertEqual(src['version'],plan['version'])
     meeting=g.create(c,sec,{'organ':'council','format':'in_person','title':'Учебный план проверки','scheduled_at':today.isoformat()+'T12:00:00+03:00','convened_on':(today-dt.timedelta(days=10)).isoformat(),'reason':'План','initiative':'president'})
     meeting=g.action(c,sec,meeting['id'],{'version':meeting['version'],'action':'agenda','reason':'Повестка','items':[{'kind':'control_plan','title':'Утверждение учебного плана'}]})
     proofs={}
     for kind in ('roster','notice','pre_materials','materials','protocol','chair_signature','secretary_signature'):
      actor=pres if kind=='chair_signature' else sec
      meeting=g.add_evidence(c,actor,meeting['id'],{'version':meeting['version'],'kind':'signature' if kind.endswith('signature') else kind,'name':kind,'observed_on':(today-dt.timedelta(days=6)).isoformat() if kind in {'roster','notice','pre_materials'} else today.isoformat(),'content_b64':base64.b64encode(('synthetic '+kind).encode()).decode(),'reason':'Учебное доказательство'})
      proofs[kind]=meeting['evidence_id']
     meeting=g.action(c,pres,meeting['id'],{'version':meeting['version'],'action':'convene','reason':'Созыв'})
     roster=g.roster(c,'council',today.isoformat());seat=next(x for x in roster if x['person_key']==pres['login'])
     attendees=[seat]+[x for x in roster if x['id']!=seat['id']][:4]
     d={'meeting_id':meeting['id'],'meeting_version':meeting['version'],'protocol_number':'G12-TRAIN-PLAN','held_on':today.isoformat(),'chair_login':pres['login'],'secretary_login':sec['login'],'chair_mandate_id':seat['id'],'protocol_evidence_id':proofs['protocol'],'materials_evidence_id':proofs['materials'],'notice_evidence_id':proofs['notice'],'pre_materials_evidence_id':proofs['pre_materials'],'roster_evidence_id':proofs['roster'],'attendance':[{'mandate_id':x['id']} for x in attendees],'questions':[{'agenda_id':1,'yes':4,'no':1,'abstain':0,'invalid':0,'not_voted':0,'recused':[],'chair_vote':None,'outcome':'approved','source_ref':ref,'source_version':src['version'],'source_sha256':src['sha256'],'source_payload':{'outcome':'approve','protocol':'G12-TRAIN-PLAN'},'points':[{'kind':'information','title':'Учебный итог','body':'Факт','requires_execution':False}]}],'reason':'Зафиксированный внешний учебный протокол'}
     q=rec.create_record(c,sec,d)
     q=rec.attest(c,pres,q['id'],{'version':1,'action':'attest_chair','reason':'Сверено','evidence_id':proofs['chair_signature']})
     q=rec.attest(c,sec,q['id'],{'version':2,'action':'attest_secretary','reason':'Зарегистрировано','evidence_id':proofs['secretary_signature']})
     self.assertEqual(q['state'],'sealed')
     did=q['decisions'][0]['id'];code,final=schedule.post(c,council,route,{'action':'approve','version':plan['version'],'reason':'Применить точную зарегистрированную запись','governance_decision_id':did})
     self.assertEqual(code,200,final);self.assertEqual(final['state'],'approved')
     applied=integration.profile_application(c,did);self.assertEqual(applied['source_sha256'],src['sha256']);self.assertEqual(applied['result_version'],final['version'])
     code,_=schedule.post(c,council,route,{'action':'approve','version':final['version'],'reason':'Повтор','governance_decision_id':did})
     self.assertGreaterEqual(code,400)
  finally:app.DB=old;portal.SESSIONS.clear()

if __name__=='__main__':unittest.main()
