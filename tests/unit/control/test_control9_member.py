"""Member request workflow on real synthetic inspection and role fixtures."""
import unittest,datetime as dt,tempfile,os
from pathlib import Path
from unittest.mock import patch
import app,access,organization as org,membership7_access as mem,control9_schedule as schedule
PROOF={'name':'proof.txt','mime':'text/plain','content_b64':'U3ludGhldGljIHByb29m'}
A='КК А — проверяющий'; CH='КК А — председатель'; SEC='КК А — секретарь'; M='Член А'; B='КК Б — проверяющий'; MB='Член Б'
class MemberRequests(unittest.TestCase):
 def setUp(self):
  try:import control9_member as mod
  except ImportError:self.fail('member request module missing')
  self.mod=mod
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
  environment=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART07':'1','GUILD_PART09':'1'});environment.start();self.addCleanup(environment.stop)
  access.init();mem.init();schedule.init();mod.init()
  self.u={label:{'login':login,'role':role} for label,login,role in [(A,'inspector','cc'),(CH,'chair','cc'),(SEC,'secretary','cc'),(M,'membera','member'),(B,'inspectorb','cc'),(MB,'memberb','member'),('committee','committee','cc')]}
  with app.connect() as c:
   for u in self.u.values():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(u['login'],u['role'],'00','synthetic'))
   self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','member_status':'Действующий','member_since':'2020-01-01','level_vv':1})
   self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','member_status':'Действующий','member_since':'2020-01-01','level_vv':1})
   for w,i in [(M,self.a),(MB,self.b)]:
    login=self.u[w]['login'];c.execute('INSERT INTO member_accounts VALUES(?,?,1)',(login,i))
    with patch.dict(os.environ,{'GUILD_PART07':'0'}):access.seed_assignment(c,login,'member','organization',i,end=access.future(3650))
   mem.seed_existing(c)
   for w,fn in [(A,'inspector'),(CH,'chair'),(SEC,'secretary'),('committee','committee')]:
    schedule.seed_mandate(c,self.u[w]['login'],'cc',fn,'organization',self.a,end=access.future(3650))
   schedule.seed_mandate(c,self.u[B]['login'],'cc','inspector','organization',self.b,end=access.future(3650))
   for w in (A,CH,SEC,'committee'):
    schedule.seed_conflict(c,self.u[w]['login'],self.a,'clear',self.u['committee' if w!= 'committee' else CH]['login'],end=access.future(3650))
   # Pre-existing completed local inspection fixture, independent of findings/acts APIs.
   fields={r['name'] for r in c.execute('PRAGMA table_info(control9_inspections)')}
   values={'organization':self.a,'procedure':'camera','state':'completed','version':1,'start':access.now(),'end':access.future(1),'origin':'synthetic','creator':org.j(self.u[CH]),'created':access.now(),'updated':access.now()}
   for k in ('episode','member_episode','membership_episode'):
    if k in fields:values[k]=mem.current(c,self.a)['episode']
   id=c.execute('INSERT INTO control9_inspections('+','.join(values)+') VALUES('+','.join('?' for _ in values)+')',tuple(values.values())).lastrowid
   for w,fn in [(A,'inspector'),(CH,'chair'),(SEC,'secretary'),('committee','committee')]:c.execute('INSERT INTO control9_group(inspection_id,login,role,function) VALUES(?,?,?,?)',(id,self.u[w]['login'],'cc',fn))
   self.i=schedule.row(c,'inspections',id)
 def call(self,w,path='',d=None,status=200,q=None):
  with app.connect() as c:r=self.mod.get(c,self.u[w],self.mod.BASE+path,q or {}) if d is None else self.mod.post(c,self.u[w],self.mod.BASE+path,d)
  self.assertEqual(r[0],status,r[1]);return r[1]
 def create(self,status=201,**kw):
  return self.call(A,d={'inspection_id':self.i['id'],'inspection_version':self.i['version'],'kind':'remediation','recipient_login':self.u[M]['login'],'subject':'Учебная мера','request':'Поясните выполнение','days':5,'reason':'Учебное основание',**kw},status=status)
 def act(self,w,r,a,status=200,**kw):return self.call(w,'/'+str(r['id'])+'/action',{'action':a,'version':r['version'],'reason':'Учебное основание',**kw},status)
 def get(self,w,r,status=200):return self.call(w,'/'+str(r['id']),status=status)
 def delivered(self):
  r=self.create();self.act(A,r,'approve',403);self.get(M,r,404);r=self.act(CH,r,'approve');self.get(M,r,404);r=self.act(SEC,r,'deliver',evidence=PROOF);return r
 def test_scoped_recipient_choices(self):
  path=schedule.BASE+'/inspections/'+str(self.i['id'])+'/candidates'
  with app.connect() as c:
   status,rows=schedule.get(c,self.u[A],path,{'kind':['request']})
   self.assertEqual(status,200);self.assertEqual([x['login'] for x in rows['items']],['membera'])
   self.assertEqual(schedule.get(c,self.u[B],path,{'kind':['request']})[0],404)
   self.assertEqual(schedule.get(c,self.u[CH],path,{'kind':['request']})[0],404)
   c.execute('UPDATE membership_current7 SET episode=episode+1 WHERE org_id=?',(self.a,))
   self.assertEqual(schedule.get(c,self.u[A],path,{'kind':['request']})[0],404)
 def test_deliver_submit_return_and_verify(self):
  r=self.delivered();pub=self.get(M,r);self.assertEqual(pub['version'],1);self.assertNotIn('history',pub);self.assertNotIn('delivery_evidence',pub)
  self.assertEqual(self.call(MB)['total'],0);self.get(B,r,404)
  self.act(M,pub,'submit',409,text='Учебный ответ',evidence=[])
  pub=self.act(M,pub,'submit',text='Учебный ответ',evidence=[PROOF]);r=self.get(CH,r);self.assertEqual(r['state'],'submitted')
  self.act(A,r,'verify',403,comment='Не должно пройти')
  r=self.act(CH,r,'return',comment='Нужно уточнить');pub=self.get(M,r);self.assertEqual(pub['state'],'returned')
  pub=self.act(M,pub,'submit',text='Уточнение',evidence=[PROOF]);r=self.get(CH,r);r=self.act(CH,r,'verify',comment='Комплект проверен');self.assertEqual(r['state'],'verified');self.assertEqual(len(r['responses']),2);self.assertTrue(r['local_only'])
 def test_deadlines_cas_scope_and_tamper(self):
  self.create(status=409,kind='initial',days=4);self.create(status=409,kind='supplementary',days=4);self.create(status=409,kind='explanation_contradiction',days=3)
  self.create(status=404,recipient_login=self.u[MB]['login'])
  r=self.delivered();pub=self.get(M,r);self.act(M,{**pub,'version':0},'submit',409,text='Ответ',evidence=[PROOF])
  with patch.object(self.mod,'today',return_value=dt.date.fromisoformat(r['due'])+dt.timedelta(days=1)):
   pub=self.act(M,pub,'submit',text='Ответ после срока',evidence=[PROOF]);self.assertTrue(pub['responses'][-1]['late'])
  r=self.get(CH,r);eid=r['responses'][-1]['evidence'][0]['id']
  self.call(MB,f'/{r["id"]}/evidence/{eid}',status=404)
  with app.connect() as c:c.execute('UPDATE control9_member_evidence SET content=? WHERE id=?',(b'tamper',eid))
  self.act(CH,r,'verify',409,comment='Не должно пройти')
 def test_old_episode_and_revocation(self):
  r=self.delivered()
  with app.connect() as c:c.execute('UPDATE membership_current7 SET episode=episode+1 WHERE org_id=?',(self.a,))
  self.get(M,r,404)
  with app.connect() as c:c.execute('UPDATE control9_mandates SET revoked_at=? WHERE login=?',(access.now(),self.u[A]['login']))
  self.get(A,r,404)
if __name__=='__main__':unittest.main()
