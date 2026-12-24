import base64,datetime,json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import app,portal,organization as org,access
try:import membership7_access as M
except ImportError:M=None

class Membership7AccessTest(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(M,'membership access backend missing');self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'synthetic.sqlite';self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
        env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART07':'0'});env.start();self.addCleanup(env.stop);access.init()
        for login,role in [('apu','apu'),('review','apu'),('foreign','apu'),('uit','uit'),('pres','president'),('m1','member'),('m2','member'),('cc','cc'),('fin','accountant'),('council','council'),('sec','council_secretary')]:portal.add_user(login,role,'synthetic-password-'+login)
        self.u={l:{'login':l,'role':r} for l,r in [('apu','apu'),('review','apu'),('foreign','apu'),('uit','uit'),('pres','president'),('m1','member'),('m2','member'),('cc','cc'),('fin','accountant'),('council','council'),('sec','council_secretary'),('applicant','applicant')]}
        with app.connect() as c:
            self.a=org.seed(c,'PRIVATE-A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено','member_status':'Действующий','member_since':'2026-01-01','member_decision':'Учебное-A','level_vv':1,'level_odo':1})
            self.b=org.seed(c,'PRIVATE-B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','quality':'подтверждено','member_status':'Действующий','member_since':'2026-01-01','member_decision':'Учебное-B','level_vv':1,'level_odo':1})
            for login,id in [('m1',self.a),('m2',self.b)]:c.execute('INSERT INTO member_accounts VALUES(?,?,1)',(login,id))
            for login,id in [('apu',self.a),('review',self.a),('foreign',self.b),('m1',self.a),('m2',self.b)]:access.seed_assignment(c,login,self.u[login]['role'],'organization',id,approve=login=='review')
            for login in ('uit','pres'):access.seed_assignment(c,login,self.u[login]['role'],'global',None)
            c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',('applicant','applicant','0'*32,'synthetic'))
        os.environ['GUILD_PART07']='1';M.init();import authority_r;authority_r.init()
        with app.connect() as c:
            M.seed_existing(c);M.seed_applicant(c,'applicant')
            for who,p in [('apu','membership_register'),('cc','membership_expertise'),('fin','membership_finance'),('council','membership_council'),('sec','membership_council_secretary'),('pres','membership_president'),('uit','membership_registry_apply')]:
                authority_r.seed(c,who,self.u[who]['role'],p,'process','membership')
    def today(self,d=0):return (datetime.datetime.now(datetime.timezone.utc).date()+datetime.timedelta(days=d)).isoformat()
    def case(self,id=1,kind='exit',org_id=None):return {'id':id,'kind':kind,'state':'notified','org_id':org_id or self.a,'created_by':self.u['apu'],'applicant_login':None,'title':'PRIVATE-A','inn':'1234567894','ogrn':None,'subject_type':'organization','source':'Синтетика','levels':{'level_vv':2,'level_odo':1},'responsible':'apu'}
    def decision(self):return {'outcome':'approve','effective_date':self.today(),'decision_number':'DEMO-DECISION','registry_number':'DEMO-A','reason':'Учебное решение','evidence_id':1,'actor':self.u['apu'],'stamp':access.now()}
    def request(self,who='m1',login='newrep',org_id=None,scopes=None,can_submit=True,status=201):
        d={'org_id':org_id or self.a,'login':login,'scopes':scopes or ['contracts'],'start':(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(minutes=1)).isoformat(),'end':access.future(20),'reason':'Учебное основание','can_submit':can_submit}
        return self.call(who,'/api/membership7/representatives',d,status)
    def call(self,who,path,d=None,status=200,q=None):
        with app.connect() as c:code,out=M.get(c,self.u[who],path,q or {}) if d is None else M.post(c,self.u[who],path,d)
        self.assertEqual(code,status,out);return out
    def act(self,who,r,a,status=200):return self.call(who,f'/api/membership7/representatives/{r["id"]}/action',{'action':a,'version':r['version'],'reason':'Учебное основание'},status)
    def test_scoped_representatives_and_old_token(self):
        self.request(org_id=self.b,status=404);r=self.request();self.act('m1',r,'confirm',403);self.act('foreign',r,'confirm',404);self.act('uit',r,'apply',409)
        approved=self.act('review',r,'confirm');self.act('review',r,'confirm',409);result=self.act('uit',approved,'apply');self.assertIn('password',result)
        self.u['newrep']={'login':'newrep','role':'member'}
        with app.connect() as c:
            self.assertTrue(M.member_can(c,self.u['newrep'],self.a,'contracts',True));self.assertFalse(M.member_can(c,self.u['newrep'],self.a,'documents'));self.assertFalse(M.member_can(c,self.u['newrep'],self.b,'contracts'));self.assertTrue(access.covers(c,self.u['newrep'],4,org_id=self.a));self.assertFalse(access.covers(c,self.u['newrep'],1,self.a));self.assertTrue(access.has_role(c,self.u['m1']));portal.SESSIONS['old']=('newrep',time.monotonic()+3600,'member');self.assertIsNotNone(access.resolve(c,'old'))
        self.act('review',result,'revoke')
        self.assertNotIn('newrep',json.dumps(self.call('m1','/api/membership7/representatives',q={'org':[str(self.a)]})));self.assertIn('newrep',json.dumps(self.call('review','/api/membership7/representatives',q={'org':[str(self.a)]})))
        with app.connect() as c:self.assertIsNone(access.resolve(c,'old'));self.assertTrue(access.has_role(c,self.u['m1']));self.assertFalse(access.has_role(c,self.u['newrep']))
    def test_rep_apply_is_third_independent_login_even_after_role_switch(self):
        r=self.request(who='apu',login='thirdrep');approved=self.act('review',r,'confirm')
        with app.connect() as c:
            for who in ('apu','review'):
                # Trusted negative fixture: a person holds both roles, never a public role grant.
                access.insert_assignment(c,who,'uit','global',None,access.now(),access.future(),False,'Учебный тест','seed')
                token='token-'+who;portal.SESSIONS[token]=(who,time.monotonic()+3600,'apu');new=access.switch(c,token,'uit')['token'];self.assertIsNone(access.resolve(c,token));u=access.resolve(c,new);self.assertEqual(u,{'login':who,'role':'uit'})
                code,out=M.get(c,u,'/api/membership7/representatives',{'org':[str(self.a)]});self.assertEqual(code,200,out);self.assertFalse(next(x for x in out['requests'] if x['id']==r['id'])['capabilities']['apply'])
                code,out=M.post(c,u,f'/api/membership7/representatives/{r["id"]}/action',{'action':'apply','version':approved['version'],'reason':'Учебное оформление'});self.assertEqual(code,403,out)
        result=self.act('uit',approved,'apply');self.assertIn('password',result)
    def test_scope_read_only_and_member_document_denial(self):
        r=self.request(login='readonly',scopes=['documents'],can_submit=False);a=self.act('review',r,'confirm');self.act('uit',a,'apply');u={'login':'readonly','role':'member'}
        with app.connect() as c:self.assertTrue(M.member_can(c,u,self.a,'documents'));self.assertFalse(M.member_can(c,u,self.a,'documents',True));self.assertFalse(access.can_create(c,u,4,self.a));self.assertFalse(access.covers(c,u,1,self.a))
    def test_real_document_and_contract_rep_permissions(self):
        import documents6,contracts,tasks6
        mode=patch.dict(os.environ,{'GUILD_PART06':'1'});mode.start();self.addCleanup(mode.stop);documents6.init();tasks6.init()
        for login,scope in [('docrep','documents'),('conrep','contracts')]:
            r=self.request(login=login,scopes=[scope]);a=self.act('review',r,'confirm');self.act('uit',a,'apply');self.u[login]={'login':login,'role':'member'}
        d={'kind':'incoming','template':'appeal','service':'apu','title':'PRIVATE-DOC','body':'Вымышленный текст','deadline':self.today(4),'links':[{'registry':1,'entry_id':self.a}]}
        with app.connect() as c:
            demo=contracts.seed_demo(c,self.a,self.b,'apu','foreign','m1','m2');code,old=documents6.post(c,self.u['m1'],'/api/documents6',d);self.assertEqual(code,201,old)
            code,doc=documents6.post(c,self.u['docrep'],'/api/documents6',d|{'title':'Учебное обращение нового представителя'});self.assertEqual(code,201,doc)
            self.assertEqual(documents6.get(c,self.u['docrep'],f'/api/documents6/{old["id"]}',{})[0],404)
            self.assertEqual(documents6.get(c,self.u['conrep'],'/api/documents6',{})[1]['total'],0);self.assertEqual(documents6.get(c,self.u['conrep'],f'/api/documents6/{old["id"]}',{})[0],404);self.assertEqual(documents6.post(c,self.u['conrep'],'/api/documents6',d)[0],403)
            self.assertEqual(contracts.get(c,self.u['docrep'],'/api/contracts',{})[1]['total'],0);self.assertEqual(contracts.get(c,self.u['docrep'],f'/api/contracts/{demo["contracts"][0]}',{})[0],404)
            self.assertEqual(contracts.get(c,self.u['conrep'],'/api/contracts',{'org':[str(self.a)]})[1]['total'],2);self.assertEqual(contracts.get(c,self.u['conrep'],f'/api/contracts/{demo["contracts"][2]}',{})[0],404)
            self.assertEqual(org.get(c,self.u['conrep'],'/api/organizations',{})[1]['total'],0)
            c.execute("UPDATE membership_representatives7 SET can_submit=0 WHERE login='docrep'")
            own=documents6.get(c,self.u['docrep'],f'/api/documents6/{doc["id"]}',{})[1];self.assertFalse(own['capabilities']['upload'])
            self.assertEqual(documents6.post(c,self.u['docrep'],f'/api/documents6/{doc["id"]}/files',{'version':own['version'],'name':'proof.txt','mime':'text/plain','content_b64':base64.b64encode(b'test').decode(),'reason':'Учебное основание','visibility':'member'})[0],403)
    def test_generic_status_level_create_and_revoke_bypasses_blocked(self):
        with app.connect() as c:
            ver=org.get(c,self.u['apu'],f'/api/organizations/{self.a}',{})[1]['version']
            self.assertFalse(org.get(c,self.u['apu'],'/api/organizations',{})[1]['can_create']);self.assertEqual(org.post(c,self.u['apu'],'/api/organizations',{})[0],403)
            for k,ch in [('status',{'member_status':'Прекращено'}),('levels',{'level_vv':2}),('archive',{})]:
                d={'version':ver,'kind':k,'changes':ch,'reason':'Учебное основание','evidence':'Синтетика'};self.assertEqual(org.post(c,self.u['apu'],f'/api/organizations/{self.a}/request',d)[0],403)
            aid=c.execute("SELECT id FROM access_appointments WHERE login='m1' AND role='member'").fetchone()[0];self.assertEqual(access.post(c,self.u['uit'],'/api/access/revoke',{'id':aid,'reason':'Учебный отзыв'})[0],403)
            self.assertTrue(M.member_active(c,self.a));card=org.get(c,self.u['apu'],f'/api/organizations/{self.a}',{})[1];self.assertEqual(card['version'],ver);self.assertNotIn('archive',card['capabilities']['request_kinds'])
    def test_confirmed_payment_projection_preserves_categories_and_scope(self):
        import membership7 as core
        core.init()
        with app.connect() as c:
            code,case=core.post(c,self.u['applicant'],'/api/membership7/cases',{'kind':'accept','title':'Учебное заявление','inn':'0000000018','ogrn':'1234567890127','subject_type':'organization','representative':'Учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Синтетика'})
            self.assertEqual(code,201,case)
            # Trusted fixture of a sealed case/payment record. No financial operation.
            payments=[{'kind':k,'amount':'100.00','currency':'RUB','date':self.today(),'quality':'confirmed','source':'PRIVATE-SOURCE','evidence_id':91,'actor':'hidden','sha256':'secret'} for k in ('membership_fee','vv','odo')]
            c.execute("UPDATE membership_cases7 SET org_id=?,state='applied',payments=? WHERE id=?",(self.a,json.dumps(payments),case['id']))
            M.event(c,self.a,case['id'],'accept',1,True,2,self.today(),'DEMO','DEMO-A',{'level_vv':1,'level_odo':1},'uit','Учебное решение');c.execute('UPDATE membership_current7 SET version=2 WHERE org_id=?',(self.a,))
            rows=M.confirmed_payments(c,self.u['m1'],self.a);self.assertEqual({r['kind'] for r in rows},{'membership_fee','vv','odo'});self.assertTrue(all(r['amount']=='100.00' for r in rows));self.assertNotIn('secret',json.dumps(rows));self.assertNotIn('evidence_id',json.dumps(rows));self.assertEqual(M.confirmed_payments(c,self.u['apu'],self.a),rows)
            for who in ('m2','foreign','uit'):
                with self.assertRaises(org.Reject) as err:M.confirmed_payments(c,self.u[who],self.a)
                self.assertEqual(err.exception.status,404)
    @patch.object(M,"authority_case",return_value=True)
    def test_future_exit_blocks_at_date_not_before(self,_fixture_authority):
        case=self.case();decision=self.decision()|{'effective_date':self.today(2)}
        with app.connect() as c:
            case=case|{'kind':'exclusion'};decision=decision|{'actor':self.u['sec']};M.seed_case_assignment(c,case['id'],'sec','council_secretary');M.register_decision(c,self.u['sec'],case,decision);portal.SESSIONS['future']=('m1',time.monotonic()+3600,'member');self.assertTrue(M.member_active(c,self.a));self.assertIsNotNone(access.resolve(c,'future'))
            with patch.object(M,'today',return_value=decision['effective_date']):self.assertFalse(M.member_active(c,self.a));self.assertIsNone(access.resolve(c,'future'))
    @patch.object(M,"authority_case",return_value=True)
    def test_exit_effective_without_apply_then_reentry_does_not_restore_old_rep(self,_fixture_authority):
        case=self.case();decision=self.decision()
        with app.connect() as c:
            M.seed_case_assignment(c,case['id'],'apu','apu');M.seed_case_assignment(c,case['id'],'council','council');M.seed_case_assignment(c,case['id'],'uit','uit');portal.SESSIONS['m']=('m1',time.monotonic()+3600,'member');M.register_decision(c,self.u['apu'],case|{'state':'submitted','responsible':None},decision);self.assertFalse(M.member_active(c,self.a));self.assertIsNone(access.resolve(c,'m'));self.assertTrue(M.member_active(c,self.b));self.assertEqual(M.apply_membership(c,self.u['uit'],case,decision),self.a)
            c.execute('UPDATE org_meta SET archived=1 WHERE entry_id=?',(self.a,));re=self.case(2,'reapply');M.seed_case_assignment(c,2,'uit','uit');d=self.decision()|{'decision_number':'NEW-DECISION'};self.assertEqual(M.apply_membership(c,self.u['uit'],re,d),self.a);self.assertTrue(M.member_active(c,self.a));self.assertFalse(c.execute('SELECT archived FROM org_meta WHERE entry_id=?',(self.a,)).fetchone()[0]);self.assertFalse(access.has_role(c,self.u['m1']));self.assertIsNone(access.resolve(c,'m'));self.assertEqual(c.execute('SELECT COUNT(*) FROM entries WHERE registry=1').fetchone()[0],2)
    def test_assisted_case_grant_expiry_not_bypassed_by_creator(self):
        caze=self.case()|{'id':21,'kind':'accept','state':'draft','org_id':None,'created_by':'apu','source':'apu','responsible':'apu'}
        with app.connect() as c:
            self.assertFalse(M.can_case(c,self.u['apu'],caze,'read'))
            M.assign_created_case(c,self.u['apu'],caze);self.assertTrue(M.can_case(c,self.u['apu'],caze,'read'));self.assertTrue(M.can_case(c,self.u['apu'],caze,'revise'))
            c.execute("UPDATE membership_case_assignments7 SET revoked_at=? WHERE case_id=21 AND login='apu'",(access.now(),));self.assertTrue(access.has_role(c,self.u['apu']));self.assertFalse(M.can_case(c,self.u['apu'],caze,'read'));self.assertFalse(M.can_case(c,self.u['apu'],caze,'revise'))
    def test_preassigned_case_role_cannot_read_private_draft_until_submit(self):
        import membership7 as core
        core.init()
        with app.connect() as c:
            code,case=core.post(c,self.u['applicant'],'/api/membership7/cases',{'kind':'accept','title':'PRIVATE-CANDIDATE-DRAFT','inn':'0000000018','ogrn':'1234567890127','subject_type':'organization','representative':'Учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Синтетика'});self.assertEqual(code,201,case)
            id=case['id'];M.seed_case_assignment(c,id,'cc','cc');self.assertTrue(access.has_role(c,self.u['cc']));self.assertEqual(core.get(c,self.u['cc'],f'/api/membership7/cases/{id}',{})[0],404);self.assertEqual(core.get(c,self.u['cc'],'/api/membership7/cases',{})[1]['total'],0)
            self.assertEqual(core.post(c,self.u['applicant'],f'/api/membership7/cases/{id}/action',{'action':'submit','version':case['version'],'reason':'Учебное заявление'})[0],200)
            self.assertEqual(core.get(c,self.u['cc'],f'/api/membership7/cases/{id}',{})[0],200);self.assertEqual(core.get(c,self.u['cc'],'/api/membership7/cases',{})[1]['total'],1)
    @patch.object(M,"authority_case",return_value=True)
    def test_apply_requires_same_persisted_exit_order_and_current_identity(self,_fixture_authority):
        case=self.case();decision=self.decision()
        with app.connect() as c:
            M.seed_case_assignment(c,case['id'],'uit','uit');M.seed_case_assignment(c,case['id'],'apu','apu');M.seed_case_assignment(c,case['id'],'council','council')
            with self.assertRaises(org.Reject):M.apply_membership(c,self.u['uit'],case,decision)
            M.register_decision(c,self.u['apu'],case|{'state':'submitted','responsible':None},decision)
            for badcase,bad in [(case|{'inn':'1111111117'},decision),(case,decision|{'decision_number':'FORGED'}),(case,decision|{'effective_date':self.today(-1)})]:
                with self.assertRaises(org.Reject):M.apply_membership(c,self.u['uit'],badcase,bad)
            self.assertEqual(M.apply_membership(c,self.u['uit'],case,decision),self.a)
    @patch.object(M,"authority_case",return_value=True)
    def test_narrow_case_roles(self,_fixture_authority):
        case=self.case();other=self.case(2,org_id=self.b)
        with app.connect() as c:
            self.assertTrue(access.has_role(c,self.u['applicant']));self.assertFalse(access.covers(c,self.u['applicant'],1,self.a));self.assertFalse(access.has_role(c,self.u['cc']));M.seed_case_assignment(c,case['id'],'apu','apu');self.assertTrue(M.can_case(c,self.u['apu'],case,'assign'));self.assertFalse(M.can_case(c,self.u['foreign'],case,'read'));M.seed_case_assignment(c,1,'cc','cc');self.assertTrue(access.has_role(c,self.u['cc']));self.assertTrue(M.can_case(c,self.u['cc'],case,'kk_confirm'));self.assertFalse(M.can_case(c,self.u['cc'],case,'finance_confirm'));self.assertFalse(M.can_case(c,self.u['cc'],other,'read'));self.assertFalse(access.covers(c,self.u['cc'],1,self.a));self.assertTrue(M.can_case(c,self.u['pres'],other,'read'));self.assertFalse(M.can_case(c,self.u['pres'],case,'council_decide'))
    def test_old_mode_denies_representative_api_and_uses_legacy_scope(self):
        with patch.dict(os.environ,{'GUILD_PART07':'0'}):
            self.call('m1','/api/membership7/representatives',status=403,q={'org':[str(self.a)]});
            with app.connect() as c:self.assertTrue(access.has_role(c,self.u['m1']))
