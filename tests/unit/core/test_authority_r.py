"""Synthetic Epic R regression tests, no network/real appointments."""
import base64,datetime as dt,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,portal,organization as org,access

class AuthorityRTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'test.sqlite'
  self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
  env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART07':'0','GUILD_PART08':'0'});env.start();self.addCleanup(env.stop)
  access.init()
  self.u={login:{'login':login,'role':role} for login,role in [('pres','president'),('uit','uit'),('author','apu'),('reviewer','apu'),('foreign','apu')]}
  for login,u in self.u.items():portal.add_user(login,u['role'],'synthetic-password-'+login)
  with app.connect() as c:
   self.a=org.seed(c,'Учебная А',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'непроверено'})
   self.b=org.seed(c,'Учебная Б',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика'})
   for login,id in [('author',self.a),('reviewer',self.a),('foreign',self.b)]:access.seed_assignment(c,login,'apu','organization',id,approve=True)
   for login in ('pres','uit'):access.seed_assignment(c,login,self.u[login]['role'],'global',None)
 def call(self,login,suffix='',data=None):
  path=org.BASE+'/'+str(self.a)+suffix
  with app.connect() as c:return org.get(c,self.u[login],path,{}) if data is None else org.post(c,self.u[login],path,data)
 def access_call(self,login,suffix,data):
  with app.connect() as c:return access.post(c,self.u[login],access.BASE+suffix,data)
 def test_generic_identity_correction_is_denied(self):
  status,d=self.call('author','/request',{'version':1,'kind':'correction','changes':{'registry_number':'FORGED'},'reason':'Generic','evidence':'Free text'})
  self.assertEqual(status,403,d)
 def test_generic_provenance_direct_edit_and_correction_are_denied(self):
  status,d=self.call('author','/edit',{'version':1,'changes':{'source':'REWRITTEN'},'reason':'Generic'})
  self.assertEqual(status,403,d)
  status,d=self.call('author','/request',{'version':1,'kind':'correction','changes':{'quality':'подтверждено'},'reason':'Generic','evidence':'Free text'})
  self.assertEqual(status,403,d)
 def test_existing_pending_legacy_id_request_cannot_be_applied(self):
  with app.connect() as c:
   q=c.execute("INSERT INTO org_requests(entry_id,version,kind,text,actor,stamp,state,changes,reason,evidence,actor_role) VALUES(?,1,'correction','Legacy','author',?,'pending',?,'Legacy','Legacy','apu')",(self.a,access.now(),json.dumps({'registry_number':'FORGED'}))).lastrowid
  self.assertEqual(self.call('reviewer')[1]['requests'][0]['can_review'],False)
  status,d=self.call('reviewer',f'/requests/{q}/review',{'version':1,'action':'confirm','reason':'Legacy'})
  self.assertEqual(status,403,d)
 def test_contact_update_still_ordinary_versioned(self):
  status,d=self.call('author','/edit',{'version':1,'changes':{'phone':'+71234567890'},'reason':'Сверка контакта'})
  self.assertEqual(status,200,d);self.assertEqual(d['data']['phone'],'+71234567890');self.assertEqual(d['version'],2)
  self.assertEqual(d['history'][-1]['changes']['phone']['new'],'+71234567890')
 def test_acl_does_not_confer_competence_and_revocation_immediate(self):
  import authority_r as a
  with app.connect() as c:
   self.assertTrue(access.covers(c,self.u['author'],1,self.a,approve=True))
   self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
   p=a.seed(c,'author','apu','registry_id_correct','organization',self.a,basis='Учебное решение о компетенции')
   self.assertTrue(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
   self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.b))
   self.assertFalse(a.allowed(c,{'login':'author','role':'kau'},'registry_id_correct',reg=1,entry_id=self.a))
   c.execute("UPDATE authority_appointments_r SET revoked_at=? WHERE id=?",(access.now(),p))
   self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
   a.seed(c,'author','apu','registry_id_correct','organization',self.a,start='2020-01-01',end='2020-01-02',basis='Истёкшее учебное основание')
   self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
 def test_competence_cannot_extend_read_scope_even_with_live_other_role_scope(self):
  import authority_r as a
  with app.connect() as c:
   a.seed(c,'author','apu','registry_id_correct','organization',self.b,basis='Отдельная компетенция без ACL')
   self.assertTrue(access.has_role(c,self.u['author']))
   self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.b))
 def test_technical_reset_cannot_impersonate_mandated_account(self):
  import authority_r as a
  for login,role in [('council-x','council'),('deputy-x','deputy_council'),('finance-x','accountant')]:
   portal.add_user(login,role,'synthetic-password-'+login)
  with app.connect() as c:
   a.seed(c,'author','apu','registry_id_correct','organization',self.a,basis='Отдельная компетенция')
   a.seed(c,'reviewer','apu','registry_id_correct','organization',self.a,start=access.future(1),end=access.future(2),basis='Будущая компетенция')
   before={r['login']:(r['hash'],r['salt'],r['active']) for r in c.execute('SELECT login,hash,salt,active FROM accounts')}
  for login in ('council-x','deputy-x','finance-x','author','reviewer'):
   for action in ('reset','enable','disable'):
    self.assertEqual(self.access_call('uit','accounts/action',{'login':login,'action':action,'reason':'Попытка захвата'} )[0],403,(login,action))
  with app.connect() as c:
   after={r['login']:(r['hash'],r['salt'],r['active']) for r in c.execute('SELECT login,hash,salt,active FROM accounts')}
   self.assertEqual(before,after)
  self.assertEqual(self.access_call('uit','accounts/action',{'login':'foreign','action':'reset','reason':'Учебный обычный аккаунт'})[0],200)
 def test_technical_audit_does_not_leak_competence_basis_or_revocation(self):
  import authority_r as a
  with app.connect() as c:a.seed(c,'pres','president','authority_manage','process','authority',basis='Учебный мандат')
  req={'login':'author','role':'apu','procedure':'registry_id_correct','scope_kind':'organization','scope_id':self.a,'start':access.now(),'end':access.future(),'basis':'SECRET_BASIS_R'}
  code,out=self.access_call('pres','competencies/record',req);self.assertEqual(code,200,out)
  self.assertEqual(self.access_call('pres','competencies/revoke',{'id':out['id'],'reason':'SECRET_REVOKE_R'})[0],200)
  with app.connect() as c:
   tech=json.dumps(access.projection(c,'uit','uit',True),ensure_ascii=False)
   pres=json.dumps(access.projection(c,'pres','president',True),ensure_ascii=False)
  for secret in ('SECRET_BASIS_R','SECRET_REVOKE_R'):
   self.assertNotIn(secret,tech);self.assertIn(secret,pres)
 def test_canonical_membership_role_matrix(self):
  import authority_r as a
  self.assertEqual(a.MATRIX['membership_council_secretary'][0],{'council_secretary'})
  self.assertEqual(a.MATRIX['membership_deputy_review'][0],{'deputy_council'})
 def test_typed_registry_correction_evidence_and_independent_approval(self):
  import authority_r as a
  with app.connect() as c:
   for login in ('author','reviewer'):a.seed(c,login,'apu','registry_id_correct','organization',self.a,basis='Учебное решение')
  status,d=self.call('author','/files',{'version':1,'name':'basis.txt','mime':'text/plain','content_b64':base64.b64encode(b'Synthetic basis').decode(),'visibility':'internal','reason':'Документ основания'})
  self.assertEqual(status,200,d);f=d['files'][0]
  req={'version':d['version'],'kind':'registry_correction','changes':{'registry_number':'CORRECTED'},'reason':'Исправление реквизита','basis_type':'registry_record','evidence_id':f['id'],'evidence_version':f['version']}
  status,d=self.call('author','/request',dict(req,evidence_version=f['version']+1));self.assertEqual(status,409,d)
  status,d=self.call('author','/request',req);self.assertEqual(status,200,d);q=d['requests'][-1]
  path=f"/requests/{q['id']}/review";approve={'version':d['version'],'action':'confirm','reason':'Независимая сверка'}
  self.assertEqual(self.call('author',path,approve)[0],403)
  self.assertEqual(self.call('foreign',path,approve)[0],404)
  status,d=self.call('reviewer',path,approve);self.assertEqual(status,200,d);self.assertEqual(d['data']['registry_number'],'CORRECTED')
  self.assertEqual(d['requests'][-1]['state'],'confirmed');self.assertEqual(d['requests'][-1]['evidence_id'],f['id'])
 def test_expired_author_cannot_be_confirmed_and_file_tampering_is_denied(self):
  import authority_r as a
  with app.connect() as c:
   aid=a.seed(c,'author','apu','registry_id_correct','organization',self.a,basis='Учебное решение')
   a.seed(c,'reviewer','apu','registry_id_correct','organization',self.a,basis='Учебное решение')
  status,d=self.call('author','/files',{'version':1,'name':'basis.txt','mime':'text/plain','content_b64':base64.b64encode(b'Synthetic basis').decode(),'visibility':'internal','reason':'Учебное основание'})
  f=d['files'][0];req={'version':d['version'],'kind':'registry_correction','changes':{'registry_number':'CORRECTED'},'reason':'Исправление реквизита','basis_type':'registry_record','evidence_id':f['id'],'evidence_version':f['version']}
  status,d=self.call('author','/request',req);self.assertEqual(status,200,d);q=d['requests'][-1]
  path=f"/requests/{q['id']}/review";approve={'version':d['version'],'action':'confirm','reason':'Независимая сверка'}
  with app.connect() as c:c.execute('UPDATE org_files SET content=? WHERE id=?',(b'Changed',f['id']))
  self.assertEqual(self.call('reviewer',path,approve)[0],409)
  with app.connect() as c:
   c.execute('UPDATE org_files SET content=? WHERE id=?',(b'Synthetic basis',f['id']))
   c.execute('UPDATE authority_appointments_r SET revoked_at=? WHERE id=?',(access.now(),aid))
  self.assertFalse(self.call('reviewer')[1]['requests'][-1]['can_review'])
  self.assertEqual(self.call('reviewer',path,approve)[0],403)
 def test_uit_cannot_grant_competence_even_with_global_technical_scope(self):
  import authority_r as a
  with app.connect() as c:a.seed(c,'pres','president','authority_manage','process','authority',basis='Учебный мандат')
  req={'login':'author','role':'apu','procedure':'registry_id_correct','scope_kind':'organization','scope_id':self.a,'start':access.now(),'end':access.future(),'basis':'Учебное основание'}
  self.assertEqual(self.access_call('uit','competencies/record',req)[0],403)
  status,d=self.access_call('pres','competencies/record',req);self.assertEqual(status,200,d)
  with app.connect() as c:self.assertTrue(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
  self.assertEqual(self.access_call('uit','competencies/revoke',{'id':d['id'],'reason':'Отзыв'})[0],403)
  self.assertEqual(self.access_call('pres','competencies/revoke',{'id':d['id'],'reason':'Отзыв'})[0],200)
  with app.connect() as c:self.assertFalse(a.allowed(c,self.u['author'],'registry_id_correct',reg=1,entry_id=self.a))
if __name__=='__main__':unittest.main()
