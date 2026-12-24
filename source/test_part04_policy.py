"""Part 4 centralized policy regressions over the real organization/contract APIs."""
import base64, datetime, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import app,portal,organization as org,contracts as ct

class LegacyFallback(unittest.TestCase):
 def test_part4_does_not_read_from_legacy_scope(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
   app.DB=Path(t)/'fixture.sqlite'
   try:
    os.environ.pop('GUILD_PART04',None);ct.init();portal.add_user('old-apu','apu','synthetic-password')
    with app.connect() as c:
     a=org.seed(c,'PRIVATE-ALPHA',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Учебное','quality':'подтверждено'});org.grant_scope(c,'old-apu',a)
    import access
    access.init()
    # Revoke migrated appointment rather than legacy scope; old policy would still read the row.
    with app.connect() as c:
     access.seed_from_legacy(c)
     os.environ['GUILD_PART04']='1'
     # source scope remains in legacy table after centralized revoke.
     u={'login':'old-apu','role':'apu'}
     self.assertTrue(access.covers(c,u,1,a))
     with app.connect() as read: self.assertEqual(org.get(read,u,f'/api/organizations/{a}',{})[0],200)
     # Use the independent API with a trusted fixture administrator.
     portal.add_user('uit','uit','synthetic-password-admin')
    with app.connect() as c:
     access.seed_assignment(c,'uit','uit','global',None)
     overview=access.get(c,{'login':'uit','role':'uit'},'/api/access/overview',{})[1]
     ids=[x['id'] for x in overview['assignments'] if x['login']=='old-apu'];self.assertTrue(ids)
     for aid in ids:self.assertEqual(access.post(c,{'login':'uit','role':'uit'},'/api/access/revoke',{'id':aid,'reason':'Учебный отзыв'})[0],200)
     self.assertTrue(c.execute('SELECT 1 FROM org_scope WHERE login=? AND entry_id=? AND revoked_at IS NULL',('old-apu',a)).fetchone())
     self.assertIn(org.get(c,u,f'/api/organizations/{a}',{})[0],(403,404))
   finally:app.DB=old

class Part04Policy(unittest.TestCase):
 def setUp(self):
  import access
  self.ac=access;self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'test.sqlite'
  self.mode=patch.dict(os.environ,{'GUILD_PART04':'1'},clear=False);self.mode.start()
  self.addCleanup(self.mode.stop);self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
  ct.init();access.init()
  base=[('uit','uit'),('pres','president'),('dual','apu'),('apu2','apu'),('apu_no','apu'),('ka','kau'),('ka2','kau'),('ka_no','kau'),('kb','kau'),('m1','member'),('m2','member'),('directc','kau'),('directo','kau'),('limited','kau'),('wide','kau'),('dualreview','kau')]
  for login,role in base:portal.add_user(login,role,'synthetic-password-'+login)
  with app.connect() as c:
   self.a=org.seed(c,'PRIVATE-ALPHA',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Учебный источник','quality':'подтверждено','level_vv':1,'member_status':'Действующий'})
   self.b=org.seed(c,'PRIVATE-BETA',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Учебный источник','quality':'подтверждено','level_vv':2,'member_status':'Действующий'})
   c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('m1',self.a),('m2',self.b)])
   for login,role,id,approve in [('dual','apu',self.a,True),('dual','kau',self.b,True),('apu2','apu',self.a,True),('apu_no','apu',self.a,False),('ka','kau',self.a,True),('ka2','kau',self.a,True),('ka_no','kau',self.a,False),('kb','kau',self.b,True),('m1','member',self.a,False),('m2','member',self.b,False),('dualreview','kau',self.a,False),('dualreview','apu',self.a,True)]:
    access.seed_assignment(c,login,role,'organization',id,approve=approve)
   access.seed_assignment(c,'uit','uit','global',None);access.seed_assignment(c,'pres','president','global',None)
   self.demo=ct.seed_demo(c,self.a,self.b,'ka','kb','m1','m2');self.a1,self.a2,self.b1=self.demo['contracts'];self.shared,self.second=self.demo['objects']
   self.direct=access.seed_assignment(c,'directc','kau','contract',self.b1,approve=True)
   access.seed_assignment(c,'directo','kau','object',self.shared,approve=True)
   access.seed_assignment(c,'limited','kau','object',self.shared,approve=False)
   access.seed_assignment(c,'wide','kau','registry',4,approve=False)
  self.users={k:{'login':k,'role':r} for k,r in base}
 def u(self,who,role=None):return self.users[who] if role is None else {'login':who,'role':role}
 def call(self,who,path,d=None,role=None,query=None):
  module=org if path.startswith('/api/organizations') else ct if path.startswith(('/api/contracts','/api/objects')) else self.ac
  with app.connect() as c:return module.get(c,self.u(who,role),path,query or {}) if d is None else module.post(c,self.u(who,role),path,d)
 def ok(self,who,path,d=None,role=None,status=200,query=None):
  out=self.call(who,path,d,role,query);self.assertEqual(out[0],status,out);return out[1]
 def path(self,id):return f'/api/organizations/{id}'
 def approval(self,v):return {'version':v,'action':'confirm','reason':'Учебное решение'}
 def ask(self,who,id,kind,changes,role=None):
  r=self.ok(who,self.path(id),role=role)
  return self.ok(who,self.path(id)+'/request',{'version':r['version'],'kind':kind,'changes':changes,'reason':'Учебное основание','evidence':'Вымышленная справка № 1'},role=role)
 def test_role_scope_no_composition_or_legacy_escape(self):
  self.assertEqual(self.ok('dual','/api/organizations')['total'],1)
  self.assertEqual(self.ok('dual','/api/contracts')['total'],2)
  self.assertEqual(self.ok('dual','/api/organizations',role='kau')['total'],1)
  self.assertEqual(self.ok('dual','/api/contracts',role='kau')['total'],1)
  self.ok('dual',self.path(self.b),status=404)
  r=self.ok('dual',self.path(self.b),role='kau')
  self.ok('dual',self.path(self.b)+'/edit',{'version':r['version'],'changes':{'title':'Denied'},'reason':'Denied'},role='kau',status=403)
  self.assertEqual(self.ok('dual','/api/organizations',query={'q':['PRIVATE-BETA']})['total'],0)
  self.ok('dual','/api/contracts/'+str(self.a1),role='kau',status=404)
 def test_direct_and_registry_scopes_do_not_expand_other_registries(self):
  self.assertEqual(self.ok('directc','/api/contracts')['total'],1)
  self.assertEqual(self.ok('directc','/api/organizations')['total'],0)
  self.assertEqual(self.ok('directc','/api/objects')['total'],0)
  direct=self.ok('directc',f'/api/contracts/{self.b1}');self.assertEqual(direct['objects'],[])
  self.assertTrue(direct['files']);fid=direct['files'][0]['id'];self.assertEqual(self.call('directc',f'/api/contracts/{self.b1}/files/{fid}')[0],200)
  self.assertEqual(self.ok('directo','/api/contracts')['total'],0)
  self.assertEqual(self.ok('directo','/api/organizations')['total'],0)
  self.assertEqual(self.ok('directo','/api/objects')['total'],1)
  self.assertEqual(self.ok('wide','/api/contracts')['total'],3)
  self.assertEqual(self.ok('wide','/api/objects')['total'],0)
  self.assertEqual(self.ok('wide','/api/organizations')['total'],0)
  self.assertFalse(self.ok('wide','/api/contracts')['can_create'])
  self.ok('wide','/api/contracts',{'title':'No','data':{'source':'X','subject':'X','organization':self.b},'reason':'X'},status=403)
  self.ok('uit','/api/access/revoke',{'id':self.direct,'reason':'Отзыв'})
  self.assertIn(self.call('directc',f'/api/contracts/{self.b1}/files/{fid}')[0],(403,404))
 def test_nonowner_object_appointment_does_not_expand_prior_private_access(self):
  # A non-approving object appointment has the conservative legacy scope:
  # common confirmed object data and ordinary editing but no private evidence/history.
  r=self.ok('limited',f'/api/objects/{self.shared}')
  self.assertNotIn('responsible',r['data']);self.assertFalse(r['files']);self.assertFalse(r['history'])
  self.assertTrue(r['capabilities']['edit']);self.assertFalse(r['capabilities']['request']);self.assertFalse(r['capabilities']['upload'])
  fid=self.ok('pres',f'/api/objects/{self.shared}')['files'][0]['id'];self.ok('limited',f'/api/objects/{self.shared}/files/{fid}',status=404)
  r=self.ok('limited',f'/api/objects/{self.shared}/edit',{'version':r['version'],'changes':{'work_type':'Учебное уточнение'},'reason':'Уточнение общих сведений'});self.assertEqual(r['data']['work_type'],'Учебное уточнение');self.assertFalse(r['history'])
 def test_member_binding_and_shared_object_isolation(self):
  obj=self.ok('m2',f'/api/objects/{self.shared}');self.assertEqual({x['title'] for x in obj['participants']},{'PRIVATE-ALPHA','PRIVATE-BETA'});self.assertEqual([x['id'] for x in obj['contracts']],[self.b1]);self.assertFalse(obj['files']);self.assertFalse(obj['history'])
  self.ok('m2',f'/api/contracts/{self.a1}',status=404)
  with app.connect() as c:c.execute('UPDATE member_accounts SET organization=? WHERE login=?',(self.a,'m2'))
  self.assertIn(self.call('m2',self.path(self.b))[0],(403,404));self.assertIn(self.call('m2',self.path(self.a))[0],(403,404))
 def test_org_structured_confirmation_independent_role_and_scope(self):
  before=self.ok('dual',self.path(self.a));r=self.ask('dual',self.a,'levels',{'level_vv':3})
  q=r['requests'][-1];self.assertEqual(r['data']['level_vv'],1);self.assertEqual(q['state'],'pending');self.assertEqual(q['changes'],{'level_vv':3});self.assertFalse(q['can_review'])
  route=self.path(self.a)+f'/requests/{q["id"]}/review';self.ok('dual',route,self.approval(r['version']),status=403)
  self.ok('apu_no',route,self.approval(r['version']),status=403)
  result=self.ok('apu2',route,self.approval(r['version']));self.assertEqual(result['data']['level_vv'],3);self.assertEqual(result['version'],before['version']+1);self.assertEqual(result['requests'][-1]['state'],'confirmed')
  self.ok('apu2',route,self.approval(result['version']),status=409)
  r=self.ask('dualreview',self.a,'levels',{'level_vv':4},role='kau');q=r['requests'][-1]
  self.ok('dualreview',self.path(self.a)+f'/requests/{q["id"]}/review',self.approval(r['version']),role='apu',status=403)
 def test_org_text_acknowledgement_and_responsibility(self):
  m=self.ok('m1',self.path(self.a));old=m['version'];p=self.ok('m1',self.path(self.a)+'/request',{'version':old,'kind':'correction','text':'Учебное обращение: сменить любые данные'})
  q=p['requests'][-1];r=self.ok('apu2',self.path(self.a)+f'/requests/{q["id"]}/review',self.approval(old));self.assertEqual(r['version'],old);self.assertEqual(r['requests'][-1]['state'],'acknowledged');self.assertEqual(r['data']['level_vv'],1)
  self.ok('dual',self.path(self.a)+'/request',{'version':old,'kind':'responsible','changes':{'responsible':'kb'},'reason':'Отпуск','evidence':'Учебное поручение'},status=404)
  r=self.ask('dual',self.a,'responsible',{'responsible':'apu2'});q=r['requests'][-1]
  r=self.ok('apu2',self.path(self.a)+f'/requests/{q["id"]}/review',self.approval(r['version']));self.assertEqual(r['data']['responsible'],'apu2')
 def test_expired_assignment_and_revoked_proposer_block_next_request(self):
  # The same selected KAU role remains active through B; expired A cannot be composed with it.
  with app.connect() as c:
   t=datetime.datetime.now(datetime.timezone.utc)
   self.ac.seed_assignment(c,'wide','kau','organization',self.a,start=(t-datetime.timedelta(days=2)).isoformat(),end=(t-datetime.timedelta(days=1)).isoformat())
   self.ac.seed_assignment(c,'wide','kau','organization',self.b)
  self.assertEqual(self.ok('wide','/api/organizations')['total'],1)
  self.ok('wide',self.path(self.a),status=404)
  p=self.ask('dual',self.a,'status',{'member_status':'Приостановлен'});qid=p['requests'][-1]['id']
  overview=self.ok('uit','/api/access/overview');aid=next(x['id'] for x in overview['assignments'] if x['login']=='dual' and x['role']=='apu')
  self.ok('uit','/api/access/revoke',{'id':aid,'reason':'Учебный отзыв'})
  self.ok('apu2',self.path(self.a)+f'/requests/{qid}/review',self.approval(p['version']),status=403)
  self.assertEqual(self.ok('apu2',self.path(self.a))['data']['member_status'],'Действующий')
 def test_object_request_author_cannot_approve_through_downgraded_grant(self):
  with app.connect() as c:approver=self.ac.seed_assignment(c,'limited','kau','object',self.shared,approve=True)
  route=f'/api/objects/{self.shared}';r=self.ok('limited',route)
  p=self.ok('limited',route+'/changes',{'version':r['version'],'kind':'status','changes':{'status':'Учебное изменение'},'reason':'Учебный запрос'});q=p['requests'][-1]
  self.ok('uit','/api/access/revoke',{'id':approver,'reason':'Учебный отзыв расширенного назначения'})
  self.assertTrue(self.ok('limited',route)['capabilities']['edit']);self.assertFalse(self.ok('limited',route)['capabilities']['request'])
  self.ok('ka2',route+f'/changes/{q["id"]}/review',self.approval(r['version']),status=403)
  self.assertNotEqual(self.ok('ka2',route)['data']['status'],'Учебное изменение')
 def test_org_request_rejects_missing_evidence_and_unapproved_fields(self):
  r=self.ok('dual',self.path(self.a));base={'version':r['version'],'kind':'levels','changes':{'level_vv':5},'reason':'Учебное изменение'}
  self.ok('dual',self.path(self.a)+'/request',base,status=400)
  self.ok('dual',self.path(self.a)+'/request',dict(base,evidence=''),status=400)
  self.ok('dual',self.path(self.a)+'/request',dict(base,evidence='Учебный источник',changes={'dues':[]}),status=400)
  self.ok('dual',self.path(self.a)+'/request',[],status=400)
  self.assertEqual(self.ok('dual',self.path(self.a))['requests'],[])
 def test_contract_approval_requires_dedicated_grant_and_actor(self):
  r=self.ok('ka',f'/api/contracts/{self.a1}');p=self.ok('ka',f'/api/contracts/{self.a1}/changes',{'version':r['version'],'kind':'terms','changes':{'price':'777.00'},'reason':'Учебное изменение'});q=p['requests'][-1];route=f'/api/contracts/{self.a1}/changes/{q["id"]}/review'
  self.ok('ka_no',route,self.approval(r['version']),status=403);self.ok('ka',route,self.approval(r['version']),status=403)
  self.assertEqual(self.ok('ka2',route,self.approval(r['version']))['data']['price'],'777.00')
  d=self.ok('m1','/api/contracts',{'title':'Учебный черновик','data':{'source':'Учебный ввод','organization':self.a,'number':'DEMO-NEW','date':'2027-01-01','subject':'Работы','customer':'Заказчик','price':'50.00','currency':'RUB','start':'2027-01-01','end':'2027-05-01'},'reason':'Учебный черновик'},status=201)
  route=f'/api/contracts/{d["id"]}';d=self.ok('m1',route+'/files',{'version':d['version'],'name':'evidence.txt','mime':'text/plain','content_b64':'YWJj','visibility':'member','reason':'Учебный файл'});d=self.ok('m1',route+'/links',{'version':d['version'],'action':'add','object_id':self.shared,'reason':'Учебная связь'});d=self.ok('m1',route+'/submit',{'version':d['version'],'reason':'На проверку'})
  self.ok('ka_no',route+'/review',self.approval(d['version']),status=403);self.assertEqual(self.ok('ka2',route+'/review',self.approval(d['version']))['workflow'],'confirmed')
if __name__=='__main__':unittest.main()
