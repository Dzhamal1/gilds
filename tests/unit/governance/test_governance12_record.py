import base64,datetime as dt,sqlite3,unittest
import governance12_core as g,governance12_record as r
from organization import Reject
TODAY=dt.date.today()
class RecordTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row;self.c.execute('PRAGMA foreign_keys=ON')
  self.c.execute('CREATE TABLE accounts(login TEXT PRIMARY KEY,role TEXT,active INT)')
  self.roles={'sec':'council_secretary','chair':'president','outsider':'council_secretary','tech':'uit','deputy':'deputy_council','asec':'assembly_secretary','same':'president'}
  self.c.executemany('INSERT INTO accounts VALUES(?,?,1)',self.roles.items());g.init_schema(self.c);r.init_schema(self.c)
  for login in ('sec','chair','tech','same'):g.seed(self.c,login,self.roles[login],'council',person_key='sec' if login=='same' else login)
  self.seats=[g.seed_mandate(self.c,'council','chair' if i==0 else 'p'+str(i),'member'+str(i),independent=i>=4) for i in range(7)]
 def tearDown(self):self.c.close()
 def u(self,who):return {'login':who,'role':self.roles[who]}
 def meeting(self,format='in_person',kind='council_policy'):
  x=g.create(self.c,self.u('sec'),{'organ':'council','format':format,'title':'Учебное','scheduled_at':TODAY.isoformat()+'T12:00:00+03:00','convened_on':(TODAY-dt.timedelta(days=10)).isoformat(),'reason':'План','initiative':'president'})
  x=g.action(self.c,self.u('sec'),x['id'],{'version':x['version'],'action':'agenda','reason':'Повестка','items':[{'kind':kind,'title':'Учебный вопрос'}]})
  proofs={}
  for k in ('roster','notice','pre_materials','materials','protocol','ballot','chair_signature','secretary_signature'):
   actor='chair' if k=='chair_signature' else 'sec';kind='signature' if k.endswith('signature') else k
   x=g.add_evidence(self.c,self.u(actor),x['id'],{'version':x['version'],'kind':kind,'name':k,'observed_on':(TODAY-dt.timedelta(days=6)).isoformat() if k in ('notice','pre_materials','roster') else TODAY.isoformat(),'content_b64':base64.b64encode(k.encode()).decode(),'reason':'Учебное доказательство'});proofs[k]=x['evidence_id']
  x=g.action(self.c,self.u('chair'),x['id'],{'version':x['version'],'action':'convene','reason':'Созыв'})
  return x,proofs
 def payload(self,x,p):
  return {'meeting_id':x['id'],'meeting_version':x['version'],'protocol_number':'P-1','held_on':TODAY.isoformat(),'chair_login':'chair','secretary_login':'sec','chair_mandate_id':self.seats[0],'protocol_evidence_id':p['protocol'],'materials_evidence_id':p['materials'],'notice_evidence_id':p['notice'],'pre_materials_evidence_id':p['pre_materials'],'roster_evidence_id':p['roster'],'attendance':[{'mandate_id':i} for i in self.seats[:5]],'questions':[{'agenda_id':1,'yes':3,'no':2,'abstain':0,'invalid':0,'not_voted':0,'recused':[],'chair_vote':None,'outcome':'approved','points':[{'kind':'information','title':'Учебный итог','body':'Факт','requires_execution':False}]}],'reason':'Документарный учёт'}
 def test_scoped_record_participants(self):
  x,_=self.meeting();path=g.BASE+'/meetings/'+str(x['id'])+'/candidates'
  status,rows=g.get(self.c,self.u('sec'),path,{})
  self.assertEqual(status,200)
  self.assertEqual({(p['login'],p['function']) for p in rows['items']},{('sec','secretary'),('chair','chair')})
  self.assertEqual(g.get(self.c,self.u('outsider'),path,{})[0],404)
  self.assertIn(g.get(self.c,self.u('tech'),path,{})[0],{403,404})
 def test_aggregate_and_two_attestations(self):
  x,p=self.meeting();d=self.payload(x,p);q=r.create_record(self.c,self.u('sec'),d)
  self.assertEqual(q['state'],'pending_chair')
  with self.assertRaises(Reject):r.attest(self.c,self.u('same'),q['id'],{'version':1,'action':'attest_chair','reason':'bad','evidence_id':p['chair_signature']})
  q=r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'ok','evidence_id':p['chair_signature']})
  self.assertEqual(q['state'],'pending_secretary')
  q=r.attest(self.c,self.u('sec'),q['id'],{'version':2,'action':'attest_secretary','reason':'ok','evidence_id':p['secretary_signature']})
  self.assertEqual(q['state'],'sealed');decision=q['decisions'][0]
  s=r.execution_snapshot(self.c,decision['id'],decision['version'],decision['sha256'])
  self.assertEqual(s['kind'],'council_policy');self.assertEqual(len(s['points']),1)
  self.assertEqual(r.get(self.c,self.u('outsider'),r.BASE+'/decisions/'+str(decision['id']),{})[0],404)
 def test_compensation_exact_documentary_source(self):
  from unittest.mock import patch
  import governance12_execution as ex
  import legal10
  x,p=self.meeting(kind='compensation_payout');d=self.payload(x,p)
  question=d['questions'][0];question.update(yes=3,no=0,invalid=1,not_voted=1,source_ref={'module':'legal10','id':42},source_version=7,source_sha256='1'*64,source_payload={'outcome':'approve','amount_cents':500,'fund':'VV'})
  source={'module':'legal10','id':42,'version':7,'sha256':'1'*64,'local_only':True,'source_payload':{'amount_cents':500,'fund':'VV'}}
  with patch.object(ex,'profile_source',return_value=source),patch.object(legal10,'payout_native_read',return_value=False,create=True):
   with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
  with patch.object(ex,'profile_source',return_value=source),patch.object(legal10,'payout_native_read',return_value=True,create=True):
   for invalid in ({'outcome':'approve','amount_cents':True,'fund':'VV'},{'outcome':'approve','amount_cents':500,'fund':'OPERATING'},{'outcome':'approve','amount_cents':0,'fund':'VV'}):
    with self.assertRaises((Reject,ValueError)):r.payload('compensation_payout',{'source_ref':question['source_ref'],'source_payload':invalid})
   question['source_payload']['amount_cents']=499
   with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
   question['source_payload']['amount_cents']=500
   q=r.create_record(self.c,self.u('sec'),d);q=r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'ok','evidence_id':p['chair_signature']});q=r.attest(self.c,self.u('sec'),q['id'],{'version':2,'action':'attest_secretary','reason':'ok','evidence_id':p['secretary_signature']});decision=q['decisions'][0]
   snapshot=r.verified_source(self.c,self.u('sec'),decision['id'],'compensation_payout',42,7,'1'*64)
   self.assertEqual(snapshot['held_on'],TODAY.isoformat());self.assertEqual(snapshot['meeting']['invalid'],1);self.assertEqual(snapshot['meeting']['not_voted'],1)
   with self.assertRaises(Reject):r.verified_source(self.c,self.u('sec'),decision['id'],'compensation_payout',43,7,'1'*64)
 def test_invalid_quorum_and_revoked_attendance(self):
  x,p=self.meeting();d=self.payload(x,p);d['questions'][0].update(yes=2,no=3)
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
  d=self.payload(x,p);q=r.create_record(self.c,self.u('sec'),d)
  self.c.execute('UPDATE g12_mandates SET revoked_at=? WHERE id=?',(TODAY.isoformat(),self.seats[1]))
  with self.assertRaises(Reject):r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'bad','evidence_id':p['chair_signature']})
 def test_equal_quorum_and_secret_ballot_no_individual_vote(self):
  x,p=self.meeting();d=self.payload(x,p)
  d['questions'][0].update(secret_ballot=True,chair_vote='yes')
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
  d=self.payload(x,p);d['attendance']=d['attendance'][:3];d['questions'][0].update(yes=3,no=0)
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
 def test_assembly_exclusive_and_duplicate_aggregate(self):
  g.seed(self.c,'asec','assembly_secretary','assembly',person_key='asec')
  g.seed(self.c,'chair','president','assembly',person_key='chair')
  x=g.create(self.c,self.u('asec'),{'organ':'assembly','format':'absentee','title':'Учебное ОС','scheduled_at':TODAY.isoformat()+'T12:00:00+03:00','convened_on':(TODAY-dt.timedelta(days=40)).isoformat(),'reason':'План','initiative':'president'})
  with self.assertRaises(Reject):g.action(self.c,self.u('asec'),x['id'],{'version':x['version'],'action':'agenda','reason':'bad','items':[{'kind':'assembly_elect_president','title':'Выборы'}]})
  x,p=self.meeting();d=self.payload(x,p);d['attendance'][1]=d['attendance'][0]
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
 def test_exact_hash_and_scope_extract(self):
  x,p=self.meeting();q=r.create_record(self.c,self.u('sec'),self.payload(x,p));q=r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'ok','evidence_id':p['chair_signature']});q=r.attest(self.c,self.u('sec'),q['id'],{'version':2,'action':'attest_secretary','reason':'ok','evidence_id':p['secretary_signature']});d=q['decisions'][0]
  with self.assertRaises(Reject):r.execution_snapshot(self.c,d['id'],1,'0'*64)
  self.assertEqual(r.get(self.c,self.u('tech'),r.BASE+'/decisions/'+str(d['id'])+'/extract',{})[0],404)
  code,v=r.get(self.c,self.u('sec'),r.BASE+'/decisions/'+str(d['id'])+'/extract',{})
  self.assertEqual(code,200);self.assertNotIn('owner_person',v);self.assertTrue(v['local_only'])
  code,v=r.get(self.c,self.u('outsider'),r.BASE+'/decisions',{});self.assertEqual(code,403);self.assertNotIn('total',v)
 def test_auto_draft_atomic_idempotent(self):
  import os
  from unittest.mock import patch
  import governance12_execution as ex
  ex.init_schema(self.c)
  x,p=self.meeting();d=self.payload(x,p);d['questions'][0]['points']=[{'kind':'instruction','title':'Учебное поручение','body':'Исполнить','requires_execution':True}]
  q=r.create_record(self.c,self.u('sec'),d);q=r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'ok','evidence_id':p['chair_signature']})
  with patch.dict(os.environ,{'GUILD_PART12':'1'}):
   q=r.attest(self.c,self.u('sec'),q['id'],{'version':2,'action':'attest_secretary','reason':'ok','evidence_id':p['secretary_signature']});d=q['decisions'][0]
   rows=self.c.execute('SELECT id,state,task_id,deadline FROM governance12_task_drafts').fetchall();self.assertEqual(len(rows),1);self.assertEqual(rows[0]['state'],'draft');self.assertIsNone(rows[0]['task_id']);self.assertIsNone(rows[0]['deadline'])
   ex.on_decision_registered(self.c,d['id'],1,d['sha256']);self.assertEqual(self.c.execute('SELECT count(*) FROM governance12_task_drafts').fetchone()[0],1)
   code,page=r.get(self.c,self.u('sec'),r.BASE+'/decisions',{'execution_state':['draft']});self.assertEqual(code,200);self.assertEqual(page['total'],1);self.assertEqual(page['items'][0]['execution_state'],'draft');self.assertIsNone(page['items'][0]['due'])
   code,page=r.get(self.c,self.u('sec'),r.BASE+'/decisions',{'execution_state':['closed']});self.assertEqual(code,200);self.assertEqual(page['total'],0)
   code,page=r.get(self.c,self.u('sec'),r.BASE+'/decisions',{'due_before':[TODAY.isoformat()]});self.assertEqual(code,200);self.assertEqual(page['total'],0)
 def test_withdraw_pending_allows_exact_replacement_only(self):
  x,p=self.meeting();d=self.payload(x,p);q=r.create_record(self.c,self.u('sec'),d)
  q=r.attest(self.c,self.u('chair'),q['id'],{'version':1,'action':'attest_chair','reason':'ok','evidence_id':p['chair_signature']})
  x=g.detail(self.c,self.u('sec'),x['id']);e=g.add_evidence(self.c,self.u('sec'),x['id'],{'version':x['version'],'kind':'withdrawal','name':'Основание отзыва','observed_on':TODAY.isoformat(),'content_b64':base64.b64encode(b'withdraw').decode(),'reason':'Ошибка'})
  q=r.attest(self.c,self.u('sec'),q['id'],{'version':2,'action':'withdraw_pending','reason':'Ошибка','evidence_id':e['evidence_id']})
  self.assertEqual(q['state'],'withdrawn');self.assertEqual(len(q['attestations']),1);self.assertEqual(q['withdrawal']['reason'],'Ошибка')
  d['meeting_version']=e['version']
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
  d['supersedes_id']=q['id'];new=r.create_record(self.c,self.u('sec'),d);self.assertEqual(new['supersedes_id'],q['id'])
  with self.assertRaises(Reject):r.create_record(self.c,self.u('sec'),d)
if __name__=='__main__':unittest.main()
