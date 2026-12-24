import base64,datetime,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,organization as org
try:import membership7 as m
except ImportError:m=None

class Policy:
    # The core uses the real T2 boundary in production; this fixture isolates lifecycle logic.
    roles={'a':'applicant','b':'applicant','apu':'apu','kk':'cc','fin':'accountant','board':'council','sec':'council_secretary','gd':'director','dep':'deputy_council','uit':'uit','pres':'president','m':'member','dual':'cc'}
    @classmethod
    def actor(cls,c,u):
        if not u or (cls.roles.get(u.get('login'))!=u.get('role') and u.get('login') not in {'dual','kk'}):org.fail(403,'Недоступно')
        return u
    @classmethod
    def can_case(cls,c,u,r,action='read'):
        cls.actor(c,u)
        if u['role']=='applicant':return r.get('applicant_login')==u['login']
        if u['role']=='member':return r.get('applicant_login')==u['login']
        return True
    @staticmethod
    def assign_created_case(c,u,r):return 1
    @staticmethod
    def claim_case(c,u,r):return 1
    @staticmethod
    def assign_case(c,u,r,payload):return 1
    @staticmethod
    def apply_membership(c,u,r,decision):
        return r.get('org_id') or 101

class Membership7Test(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(m,'membership7 core absent');self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.old=app.DB;app.DB=Path(self.tmp.name)/'synthetic.sqlite3';self.addCleanup(setattr,app,'DB',self.old)
        self.env=patch.dict(os.environ,{'GUILD_PART07':'1'});self.env.start();self.addCleanup(self.env.stop);app.init();m.init();
        with app.connect() as c:c.execute("INSERT INTO entries(id,registry,title,source,owner,status,data) VALUES(101,1,'fixture','synthetic','test','draft','{}')")
        self.policy=patch.object(m,'policy',return_value=Policy);self.policy.start();self.addCleanup(self.policy.stop)
    def u(self,login,role=None):return {'login':login,'role':role or Policy.roles[login]}
    def call(self,login,path='',d=None,q=None,role=None):
        with app.connect() as c:return m.get(c,self.u(login,role),m.BASE+path,q or {}) if d is None else m.post(c,self.u(login,role),m.BASE+path,d)
    def ok(self,login,path='',d=None,q=None,status=200,role=None):
        code,result=self.call(login,path,d,q,role)[:2];self.assertEqual(code,status,result);return result
    def create(self,login='a',kind='accept',org_id=None,inn='1234567894'):
        d={'kind':kind,'title':'Учебная организация','inn':inn,'ogrn':'1234567890127','subject_type':'organization','representative':'Учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Учебное заявление'}
        if org_id:d['org_id']=org_id
        return self.ok(login,d=d,status=201)
    def detail(self,login,r):return self.ok(login,f'/{r["id"]}')
    def act(self,login,r,action,expect=200,role=None,**kw):return self.ok(login,f'/{r["id"]}/action',{'action':action,'version':r['version'],'reason':'Учебное основание'}|kw,status=expect,role=role)
    def upload(self,login,r,requirement_id=None,vis='internal',name='evidence.txt',status=200):
        d={'version':r['version'],'name':name,'mime':'text/plain','content_b64':base64.b64encode(name.encode()).decode(),'reason':'Учебное доказательство','visibility':vis}
        if requirement_id:d['requirement_id']=requirement_id
        return self.ok(login,f'/{r["id"]}/files',d,status=status)
    def stage_registered(self):
        r=self.create();self.act('a',r,'submit');r=self.detail('apu',r);return self.act('apu',r,'register')
    def stage_checked(self):
        r=self.stage_registered()
        for p in r['requirements']:
            if not p['applicable']:continue
            r=self.upload('apu',r,p['id'],vis='applicant',name=p['id']+'.txt');fileid=r['files'][-1]['id'];r=self.act('apu',r,'requirement',requirement_id=p['id'],status='verified',file_id=fileid)
        r=self.upload('apu',r,name='check.txt');return self.act('apu',r,'check',result='pass',evidence_id=r['files'][-1]['id'])
    def stage_finance(self):
        r=self.stage_checked();r=self.upload('kk',r,name='kk.txt');return self.act('kk',r,'kk_confirm',result='pass',evidence_id=r['files'][-1]['id'])
    def decide(self,r,outcome='approve',date=None):
        r=self.upload('board',self.detail('board',r),name='protocol.txt')
        meeting={'mode':'in_person','total':7,'present':7,'yes':7,'no':0,'abstain':0,'chair_vote':'yes','chair_login':'pres'}
        required={'entry_fee':'100.00','vv':'100.00'} if outcome=='approve' and r['kind'] in {'accept','reapply'} else r.get('proposed_payment_requirements',{}) if outcome=='approve' and r['kind']=='level_change' else {}
        r=self.act('board',r,'council_decide',outcome=outcome,decision_number='DEMO-C-1',registry_number='DEMO-R-1',evidence_id=r['files'][-1]['id'],meeting=meeting,payment_requirements=required)
        self.act('apu',self.detail('apu',r),'notify',expect=409,received_date=m.today())
        r=self.upload('pres',self.detail('pres',r),name='chair.txt')
        r=self.act('pres',r,'council_sign',evidence_id=r['files'][-1]['id'])
        r=self.upload('sec',self.detail('sec',r),name='secretary.txt')
        return self.act('sec',r,'council_certify',evidence_id=r['files'][-1]['id'])
    def notify_and_pay(self,r):
        r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today())
        if r['state']=='refused':return r
        entries=[]
        for k,amount in r['decision']['payment_requirements'].items():
            r=self.upload('fin',self.detail('fin',r),name=k+'-'+str(r['id'])+'.txt')
            entries.append({'kind':k,'amount':amount,'currency':'RUB','date':m.today(),'source':'Учебный банк','evidence_id':r['files'][-1]['id'],'quality':'confirmed'})
        return self.act('fin',r,'finance_confirm',payments=entries)

    def test_regulation_finance_cannot_precede_council(self):
        r=self.stage_checked()
        r=self.upload('kk',r,name='kk.txt')
        r=self.act('kk',r,'kk_confirm',result='pass',evidence_id=r['files'][-1]['id'])
        self.assertFalse(self.detail('fin',r)['capabilities']['finance_confirm'])
        self.assertTrue(self.detail('board',r)['capabilities']['council_decide'])
        self.act('fin',self.detail('fin',r),'finance_confirm',expect=409,payments=[])

    def test_renamed_identical_payment_proof_rejected(self):
        r=self.decide(self.stage_finance());r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today());r=self.upload('fin',self.detail('fin',r),name='pay.txt');first=r['files'][-1]['id']
        r=self.ok('fin',f'/{r["id"]}/files',{'version':r['version'],'name':'renamed.txt','mime':'text/plain','content_b64':base64.b64encode(b'pay.txt').decode(),'reason':'Повтор файла','visibility':'internal'})
        second=r['files'][-1]['id'];base={'amount':'100.00','currency':'RUB','date':m.today(),'source':'Учебный банк','quality':'confirmed'}
        self.act('fin',r,'finance_confirm',expect=409,payments=[base|{'kind':'entry_fee','evidence_id':first},base|{'kind':'vv','evidence_id':second}])

    def test_extension_requires_signatures_before_new_due(self):
        r=self.decide(self.stage_finance());r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today());old=r['deadline'];new=(datetime.date.fromisoformat(old)+datetime.timedelta(days=20)).isoformat()
        r=self.upload('board',self.detail('board',r),name='extension.txt');meeting={'mode':'in_person','total':7,'present':7,'yes':7,'no':0,'abstain':0,'chair_vote':'yes','chair_login':'pres'}
        r=self.act('board',r,'payment_extend',new_deadline=new,evidence_id=r['files'][-1]['id'],meeting=meeting)
        self.assertEqual(r['deadline'],old);self.assertEqual(self.detail('a',r)['state'],'notified')
        r=self.upload('pres',self.detail('pres',r),name='ext-chair.txt');r=self.act('pres',r,'council_sign',evidence_id=r['files'][-1]['id']);self.assertEqual(r['deadline'],old)
        r=self.upload('sec',self.detail('sec',r),name='ext-sec.txt');r=self.act('sec',r,'council_certify',evidence_id=r['files'][-1]['id']);self.assertEqual(r['deadline'],new)
        self.assertEqual(r['state'],'notified')
    def test_part11_requires_current_finance_marker_and_rechecks_at_apply(self):
        r=self.decide(self.stage_finance());r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today())
        r=self.detail('fin',r);case_version=r['version']
        from finance11_obligations import marker_snapshot
        marker=dict(marker_id=42,case_id=r['id'],case_version=case_version,evidence_snapshot_hash='a'*64,full_payment_date=m.today(),
            required_obligations=[dict(kind=k,amount_cents=int(float(a)*100),allocations=[dict(booking_date=m.today())]) for k,a in r['decision']['payment_requirements'].items()])
        with patch.dict(os.environ,{'GUILD_PART11':'1'}):
            with patch('finance11_obligations.marker_snapshot',return_value=None):
                self.act('fin',r,'finance_confirm',expect=409,marker_id=42)
                self.act('fin',r,'finance_confirm',expect=400,payments=[])
            with patch('finance11_obligations.marker_snapshot',return_value=marker):
                self.act('fin',r,'finance_confirm',expect=409,marker_id=99)
                r=self.act('fin',r,'finance_confirm',marker_id=42)
            self.assertEqual(r['state'],'finance_confirmed')
            self.assertEqual(r['checks']['finance_confirm']['marker']['case_version'],case_version)
            with patch('finance11_obligations.marker_snapshot',return_value=None):
                self.act('uit',self.detail('uit',r),'apply',expect=409)
            with patch('finance11_obligations.marker_snapshot',return_value=marker|{'evidence_snapshot_hash':'b'*64}):
                self.act('uit',self.detail('uit',r),'apply',expect=409)
            with patch('finance11_obligations.marker_snapshot',return_value=marker):
                r=self.act('uit',self.detail('uit',r),'apply')
            self.assertEqual(r['state'],'applied')
    def test_part11_reopen_only_stale_before_apply(self):
        r=self.decide(self.stage_finance());r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today());due=r['deadline']
        r=self.detail('fin',r);marker=dict(marker_id=42,case_id=r['id'],case_version=r['version'],evidence_snapshot_hash='a'*64,full_payment_date=m.today(),required_obligations=[dict(kind=k,amount_cents=int(float(a)*100),allocations=[dict(booking_date=m.today())]) for k,a in r['decision']['payment_requirements'].items()])
        with patch.dict(os.environ,{'GUILD_PART11':'1'}):
            with patch('finance11_obligations.marker_snapshot',return_value=marker):
                r=self.act('fin',r,'finance_confirm',marker_id=42)
                self.act('fin',r,'finance_reopen',expect=409)
            with patch('finance11_obligations.marker_snapshot',return_value=None):
                reopened=self.act('fin',r,'finance_reopen')
                self.assertEqual(reopened['state'],'notified');self.assertEqual(reopened['deadline'],due);self.assertIsNone(reopened['decision']['effective_date']);self.assertFalse(reopened['payments'])
                self.assertEqual(reopened['checks']['finance_reopen']['previous_marker']['marker_id'],42)
            new=marker|{'marker_id':43,'case_version':reopened['version'],'evidence_snapshot_hash':'b'*64}
            with patch('finance11_obligations.marker_snapshot',return_value=new):
                r=self.act('fin',reopened,'finance_confirm',marker_id=43);r=self.act('uit',self.detail('uit',r),'apply')
            with patch('finance11_obligations.marker_snapshot',return_value=None):
                self.act('fin',self.detail('fin',r),'finance_reopen',expect=409)
    def test_submit_register_incomplete_return_and_frozen_versions(self):
        r=self.stage_registered();self.act('apu',r,'check',expect=409,result='pass',evidence_id=1);r=self.act('apu',r,'return');visible=self.detail('a',r);self.assertEqual(visible['state'],'returned');self.assertIn('Учебное основание',json.dumps(visible,ensure_ascii=False));r=self.act('a',visible,'revise',changes={'title':'Исправленный заголовок'});r=self.act('a',r,'submit');self.assertEqual(r['state'],'submitted');self.assertEqual(self.call('b',f'/{r["id"]}')[0],404);self.assertEqual(self.ok('b')['total'],0)
        full=self.detail('apu',r);self.assertTrue(any(v['title']=='Учебная организация' for v in full['versions']));self.assertTrue(any(v['title']=='Исправленный заголовок' for v in full['versions']))
    def test_all_stages_aggregate_finance_and_effective_gate(self):
        r=self.stage_finance();self.assertEqual(r['state'],'kk_confirmed');r=self.decide(r)
        r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today())
        self.act('uit',self.detail('uit',r),'apply',expect=409)
        self.assertEqual(self.detail('apu',r)['state'],'notified')
        self.assertNotIn('Учебная организация',json.dumps(self.detail('uit',r),ensure_ascii=False))
    def test_apply_once_refusal_never_applies(self):
        r=self.stage_finance();r=self.decide(r);r=self.notify_and_pay(r);r=self.act('uit',self.detail('uit',r),'apply');self.assertEqual(r['state'],'applied');self.assertEqual(r['org_id'],101);self.act('uit',r,'apply',expect=409);self.assertEqual(self.detail('apu',r)['org_id'],101)
    def test_refusal_notifies_no_activation(self):
        r=self.stage_finance();r=self.decide(r,'refuse');r=self.notify_and_pay(r);self.assertEqual(r['state'],'refused');self.act('uit',self.detail('uit',r),'apply',expect=409)
    def test_internal_evidence_hidden_and_wrong_version_rejected(self):
        r=self.stage_registered();a=self.detail('a',r);r=self.upload('apu',r,name='secret.txt');fid=r['files'][-1]['id'];actual=self.detail('a',r);self.assertEqual(actual['version'],a['version']);self.assertNotIn('secret',json.dumps(actual));self.assertEqual(self.call('a',f'/{r["id"]}/files/{fid}')[0],404);self.act('apu',r|{'version':r['version']-1},'return',expect=409);self.assertEqual(self.detail('apu',r)['state'],'registered')
    def test_applicant_cannot_approve_and_own_draft_attachments(self):
        r=self.create();self.act('a',r,'register',expect=403);r=self.upload('a',r,'application',vis='applicant');self.assertEqual(r['requirements'][0]['status'],'received');self.assertEqual(self.call('b',f'/{r["id"]}/files/{r["files"][0]["id"]}')[0],404)
        self.assertEqual(self.call('a',m.BASE[0:0]+f'/{r["id"]}/draft-request')[0],403)
    def test_draft_request_read_only_and_keyset(self):
        r=self.stage_registered();before=self.detail('apu',r);draft=self.ok('apu',f'/{r["id"]}/draft-request');self.assertTrue(draft['local_only']);self.assertIn('application',draft['missing']);self.assertEqual(self.detail('apu',r)['version'],before['version']);self.assertEqual(self.call('apu',f'/{r["id"]}/draft-request',q={'wrong':['x']})[0],400)
        self.assertEqual(self.ok('apu',q={'limit':['1']})['total'],1)
    def test_incomplete_payment_and_independent_login(self):
        r=self.decide(self.stage_finance());r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today());r=self.upload('fin',self.detail('fin',r),name='pay.txt');fid=r['files'][-1]['id'];today=m.today()
        one={'kind':'entry_fee','amount':'100.00','currency':'RUB','date':today,'source':'Учебный банк','evidence_id':fid,'quality':'confirmed'}
        self.act('fin',r,'finance_confirm',expect=409,payments=[one]);self.assertEqual(self.detail('fin',r)['version'],r['version'])
        self.act('fin',r,'finance_confirm',expect=400,payments=[one,one]);self.act('fin',r,'finance_confirm',expect=409,payments=[one,one|{'kind':'vv'}])
        self.assertEqual(self.detail('fin',r)['state'],'notified')
    def test_council_not_visible_before_notify(self):
        r=self.stage_finance();a=self.detail('a',r);r=self.decide(r);b=self.detail('a',r);self.assertEqual(a['version'],b['version']);self.assertEqual(b['state'],'kk_confirmed');self.assertIsNone(b['decision']);r=self.act('apu',self.detail('apu',r),'notify',received_date=m.today());b=self.detail('a',r);self.assertEqual(b['decision']['outcome'],'approve');self.assertNotIn('sha256',b['decision']);self.assertEqual(b['state'],'notified');b=self.act('a',b,'acknowledge');self.assertTrue(b['acknowledged'])
    def test_technical_apply_rolls_back_related_mutation(self):
        r=self.stage_finance();r=self.decide(r);r=self.notify_and_pay(r);r=self.detail('uit',r)
        def fail_apply(c,u,case,decision):
            c.execute("UPDATE entries SET title='must rollback' WHERE id=101");org.fail(409,'Учебный отказ')
        with patch.object(Policy,'apply_membership',side_effect=fail_apply):self.act('uit',r,'apply',expect=409)
        with app.connect() as c:self.assertEqual(c.execute('SELECT title FROM entries WHERE id=101').fetchone()[0],'fixture')
        self.assertEqual(self.detail('uit',r)['state'],'finance_confirmed')
    def test_apply_rechecks_immutable_proof_integrity(self):
        r=self.stage_finance();r=self.decide(r);r=self.notify_and_pay(r);e=r['decision']['evidence_id']
        with app.connect() as c:c.execute("UPDATE membership_files7 SET content=? WHERE id=?",(b'corrupt',e))
        u=self.detail('uit',r);self.act('uit',u,'apply',expect=409);self.assertEqual(self.detail('apu',r)['state'],'finance_confirmed')
    def test_technical_version_does_not_count_internal_evidence(self):
        r=self.stage_registered();tech=self.detail('uit',r);r=self.upload('apu',r,name='hidden.txt');self.assertEqual(tech['version'],self.detail('uit',r)['version']);self.assertGreater(r['version'],tech['version']);self.assertNotIn('hidden',json.dumps(self.detail('uit',r)))
    def test_reuse_identical_prior_evidence_without_duplicate_blob(self):
        r=self.create();r=self.upload('a',r,'qualification',vis='applicant',name='qual.txt');fid=r['files'][-1]['id'];r=self.act('a',r,'revise',changes={'levels':{'level_vv':2,'level_odo':None}});r=self.upload('a',r,'qualification',vis='applicant',name='qual.txt');self.assertEqual(len(r['files']),1);self.assertEqual(next(p for p in r['requirements'] if p['id']=='qualification')['file_id'],fid)
    def test_dashboard_current_and_scoped_history_exact(self):
        r=self.stage_registered();r=self.upload('apu',r,name='hidden.txt');a=self.u('a');b=self.u('b');uit=self.u('uit')
        with app.connect() as c:
            summary=m.dashboard_summary(c,a);self.assertEqual(summary['total'],1);self.assertEqual(summary['state_counts']['registered'],1);self.assertEqual(summary['action_count'],m.list_cases(c,a,{'filter':['action']})['total']);self.assertEqual(summary['authorized_ids'],[r['id']]);self.assertEqual(m.dashboard_summary(c,b)['total'],0)
            start=(datetime.date.fromisoformat(m.today())-datetime.timedelta(days=1)).isoformat();end=m.today();h=m.history_points(c,a,start,end);self.assertEqual(h['availability'],'available');self.assertEqual([x['value'] for x in h['points']],[None,2]);self.assertEqual([x['value'] for x in m.history_points(c,uit,start,end)['points']],[None,2]);self.assertEqual(m.history_points(c,b,start,end)['availability'],'no_history')
    def test_applicant_cannot_create_or_extend_official_deadline(self):
        payload={'kind':'accept','title':'Учебная организация','inn':'1234567894','ogrn':'1234567890127','subject_type':'organization','representative':'Учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Заявление','deadline':'2027-01-05'}
        self.assertIn(self.call('a',d=payload)[0],(400,403));r=self.stage_registered();r=self.act('apu',r,'return',deadline='2027-01-05');a=self.detail('a',r);self.assertEqual(a['deadline'],'2027-01-05')
        for v in (None,'2027-02-01'):
            self.act('a',a,'revise',expect=403,changes={'deadline':v});actual=self.detail('a',r);self.assertEqual(actual['deadline'],'2027-01-05');self.assertEqual(actual['version'],a['version'])
    def test_mode_gate(self):
        with patch.dict(os.environ,{'GUILD_PART07':'0'}):self.assertEqual(self.call('a')[0],403)

class CombinedMembership7Test(unittest.TestCase):
    # Real narrow T2 scope and episode adapter; independent from isolated core policy fixture.
    decide=Membership7Test.decide;notify_and_pay=Membership7Test.notify_and_pay;u=Membership7Test.u;call=Membership7Test.call;ok=Membership7Test.ok;create=Membership7Test.create;detail=Membership7Test.detail;act=Membership7Test.act;upload=Membership7Test.upload
    def setUp(self):
        import access,portal,membership7_access as ma
        self.access,self.ma=access,ma;self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.old=app.DB;app.DB=Path(self.tmp.name)/'synthetic.sqlite3';self.addCleanup(setattr,app,'DB',self.old)
        self.env=patch.dict(os.environ,{'GUILD_PART07':'1','GUILD_PART06':'1','GUILD_PART04':'1'});self.env.start();self.addCleanup(self.env.stop)
        access.init();m.init();ma.init();import authority_r;authority_r.init()
        with app.connect() as c:
            # Authentication is exercised by root's HTTP tests; these accounts are synthetic API identities.
            for login,role in Policy.roles.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,'test','test'))
            id=org.seed(c,'Отдельное учeбное назначение',{'inn':'1111111117','registry_number':'DEMO-SCOPE','subject_type':'organization','source':'Синтетика'})
            access.seed_assignment(c,'apu','apu','organization',id,approve=True)
            access.seed_assignment(c,'pres','president','global',None)
            access.seed_assignment(c,'uit','uit','global',None)
            ma.seed_applicant(c,'a');ma.seed_applicant(c,'b');ma.seed_intake(c,'apu')
            for who,procedure in [('apu','membership_register'),('kk','membership_expertise'),('fin','membership_finance'),('board','membership_council'),('sec','membership_council_secretary'),('gd','membership_director'),('dep','membership_deputy_review'),('pres','membership_president'),('uit','membership_registry_apply')]:
                authority_r.seed(c,who,Policy.roles[who],procedure,'process','membership')
    def assign(self,r,who):
        return self.ok('apu',f'/{r["id"]}/action',{'action':'assign','version':r['version'],'reason':'Учебное назначение','login':who,'role':Policy.roles[who],'start':self.access.now(),'end':self.access.future()})
    def register_case(self,login='a',kind='accept',org_id=None):
        r=self.create(login,kind,org_id)
        if login=='a':
            self.assertEqual(self.call('apu',f'/{r["id"]}')[0],404);self.assertNotIn(r['id'],[x['id'] for x in self.ok('apu')['items']])
        r=self.act(login,r,'submit');r=self.detail('apu',r);r=self.act('apu',r,'register')
        for who in ('kk','fin','board','sec','uit'):r=self.assign(r,who)
        return r
    def finish_case(self,r,kind):
        for p in r['requirements']:
            if not p['applicable']:continue
            r=self.upload('apu',r,p['id'],vis='applicant',name=p['id']+'.txt');r=self.act('apu',r,'requirement',requirement_id=p['id'],status='verified',file_id=r['files'][-1]['id'])
        r=self.upload('apu',r,name='check.txt');r=self.act('apu',r,'check',result='pass',evidence_id=r['files'][-1]['id']);r=self.upload('kk',self.detail('kk',r),name='kk.txt');r=self.act('kk',r,'kk_confirm',result='pass',evidence_id=r['files'][-1]['id'])
        return self.decide(r)
    def _case_payload(self,kind,org_id=None):
        d={'kind':kind,'title':'Учебная организация','inn':'1234567894','ogrn':'1234567890127','subject_type':'organization','representative':'Учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Учебное заявление'}
        if org_id:d['org_id']=org_id
        return d
    def _count(self):
        with app.connect() as c:return c.execute('SELECT COUNT(*) FROM membership_cases7').fetchone()[0]
    def test_readonly_member_cannot_create_case(self):
        with app.connect() as c:
            id=c.execute('SELECT id FROM entries WHERE registry=1').fetchone()[0];row=c.execute('SELECT data FROM entries WHERE id=?',(id,)).fetchone();data=json.loads(row['data']);data.update(member_status='Действующий',member_since='2026-01-01',member_decision='Учебная исходная запись');c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data,ensure_ascii=False),id));c.execute('INSERT INTO member_accounts VALUES(?,?,0)',('m',id));self.access.insert_assignment(c,'m','member','organization',id,self.access.now(),self.access.future(),False,'Учебное чтение','seed');self.ma.seed_existing(c)
            self.assertTrue(self.ma.member_can(c,self.u('m'),id,'profile'));self.assertFalse(self.ma.member_can(c,self.u('m'),id,'profile',True))
        self.assertFalse(self.ok('m')['can_create'])
    def test_unrelated_corrupt_private_payload_does_not_break_scoped_list(self):
        own=self.create('a')
        prefix='987654321012';other_ogrn=prefix+str(int(prefix)%11%10)
        private=self.ok('b',d=self._case_payload('accept')|{'inn':'9876543210','ogrn':other_ogrn,'title':'Чужой учебный черновик'},status=201)
        # Повреждение вне области А не должно ни раскрываться, ни срывать её выдачу.
        with app.connect() as c:c.execute("UPDATE membership_cases7 SET requirements='BROKEN' WHERE id=?",(private['id'],))
        result=self.ok('a');self.assertEqual(result['total'],1);self.assertEqual(result['items'][0]['id'],own['id'])
        self.assertEqual(self.call('a',f'/{private["id"]}')[0],404)
        with app.connect() as c:
            self.assertEqual(m.dashboard_summary(c,self.u('a'))['total'],1)
            self.assertEqual(m.history_points(c,self.u('a'),m.today(),m.today())['availability'],'available')
    def test_case_list_dashboard_query_count_batch_scope(self):
        r=self.register_case();u=self.u('apu')
        def measure():
            with app.connect() as c:
                count=[];c.set_trace_callback(lambda s:count.append(s));code,view=m.get(c,u,m.BASE,{'filter':['action'],'limit':['25']});summary=m.dashboard_summary(c,u);c.set_trace_callback(None);self.assertEqual(code,200);return len(count),view['total'],summary['action_count']
        before,total,actions=measure();self.assertEqual((total,actions),(1,1))
        with app.connect() as c:
            row=dict(c.execute('SELECT * FROM membership_cases7 WHERE id=?',(r['id'],)).fetchone());row.pop('id');keys=list(row)
            for i in range(99):
                values=row|{'inn':f'999999{i:04d}','ogrn':f'999999999{i:04d}','title':f'Синтетическое дело {i}'};id=c.execute('INSERT INTO membership_cases7('+','.join(keys)+') VALUES('+','.join('?'*len(keys))+')',tuple(values[k] for k in keys)).lastrowid;self.ma.seed_case_assignment(c,id,'apu','apu')
        after,total,actions=measure();self.assertEqual((total,actions),(100,100));self.assertLessEqual(after,before+12,(before,after))
    def test_real_candidate_approval_exit_reentry_stable_id_and_scopes(self):
        self.assertEqual(self.call('a',d=self._case_payload('reapply'))[0],409);self.assertEqual(self._count(),0)
        r=self.register_case();r=self.finish_case(r,'accept');r=self.notify_and_pay(r);r=self.act('uit',self.detail('uit',r),'apply');id=r['org_id'];before=self._count()
        self.assertEqual(self.call('a',d=self._case_payload('reapply'))[0],409);self.assertEqual(self._count(),before)
        ex=self.create('apu','exit',id);ex=self.upload('apu',ex,'application',vis='applicant',name='exit.txt');fid=ex['files'][-1]['id'];ex=self.act('apu',ex,'submit');ex=self.act('apu',ex,'register',received_date=m.today(),legal_date=m.today(),legal_basis='Учебная сверка',evidence_id=fid);ex=self.assign(ex,'uit')
        with app.connect() as c:self.assertFalse(self.ma.member_active(c,id))
        ex=self.act('uit',self.detail('uit',ex),'apply');self.assertEqual(ex['org_id'],id)
        self.assertEqual(self.call('a',f'/{r["id"]}/reapply-draft')[0],409)
        self.assertEqual(self.call('a',d=self._case_payload('reapply'))[0],409)
        self.assertEqual(self.call('b',d=self._case_payload('reapply'))[0],409)
        self.assertEqual(self.call('apu',d=self._case_payload('level_change',id))[0],409)
        with app.connect() as c:
            old=(datetime.date.fromisoformat(m.today())-datetime.timedelta(days=400)).isoformat()
            c.execute("UPDATE membership_current7 SET effective_date=? WHERE org_id=?",(old,id))
            c.execute("UPDATE membership_episode_events7 SET effective_date=? WHERE org_id=? AND kind='exit'",(old,id))
            c.execute("UPDATE membership_exit_orders7 SET effective_date=? WHERE org_id=?",(old,id))
        prefill=self.ok('a',f'/{r["id"]}/reapply-draft');self.assertEqual(set(prefill['copied_fields']),{'title','inn','ogrn','subject_type'});self.assertNotIn('evidence_id',json.dumps(prefill));self.assertNotIn('representative',prefill['data']);payload=prefill['data']|{'kind':'reapply','previous_case_id':r['id'],'representative':'Новый учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Повторное заявление'};rr=self.ok('a',d=payload,status=201);self.assertEqual(rr['previous_case_id'],r['id']);self.assertFalse(rr['files']);self.assertEqual(self.call('apu',f'/{rr["id"]}')[0],404);rr=self.act('a',rr,'submit');rr=self.act('apu',self.detail('apu',rr),'register');
        for who in ('kk','fin','board','sec','uit'):rr=self.assign(rr,who)
        rr=self.finish_case(rr,'reapply');rr=self.notify_and_pay(rr);rr=self.act('uit',self.detail('uit',rr),'apply');self.assertEqual(rr['org_id'],id)
        with app.connect() as c:
            self.assertTrue(self.ma.member_active(c,id));self.assertEqual(self.ma.membership_projection(c,id)['episode'],2);self.assertEqual(len(self.ma.membership_history(c,id)),3)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM entries WHERE registry=1 AND json_extract(data,'$.inn')=?",('1234567894',)).fetchone()[0],1)
    def test_level_increase_exact_delta_and_calendar_deadline(self):
        r=self.register_case();r=self.finish_case(r,'accept');r=self.notify_and_pay(r);r=self.act('uit',self.detail('uit',r),'apply');id=r['org_id']
        same=self._case_payload('level_change',id);self.assertEqual(self.call('apu',d=same)[0],409)
        q=self.ok('apu',d=same|{'levels':{'level_vv':3,'level_odo':None}},status=201)
        q=self.act('apu',q,'submit');q=self.act('apu',q,'register')
        for who in ('kk','fin','board','sec','uit'):q=self.assign(q,who)
        q=self.finish_case(q,'level_change')
        self.assertEqual(q['decision']['payment_requirements'],{'vv':'200.00'})
        q=self.act('apu',self.detail('apu',q),'notify',received_date=m.today())
        self.assertEqual(q['deadline'],(datetime.date.fromisoformat(m.today())+datetime.timedelta(days=5)).isoformat())
        q=self.notify_and_pay(self.detail('apu',q)) if q['state']!='notified' else self._pay_level(q)
        q=self.act('uit',self.detail('uit',q),'apply')
        self.assertEqual(self.call('apu',d=same|{'levels':{'level_vv':2,'level_odo':None}})[0],409)
        new=self.ok('apu',d=same|{'levels':{'level_vv':3,'level_odo':2}},status=201)
        self.assertEqual(new['proposed_payment_requirements'],{'odo':'200.00'})
    def _pay_level(self,r):
        p=[]
        for k,amount in r['decision']['payment_requirements'].items():
            r=self.upload('fin',self.detail('fin',r),name=k+'-'+str(r['id'])+'.txt');p.append({'kind':k,'amount':amount,'currency':'RUB','date':m.today(),'source':'Учебный банк','evidence_id':r['files'][-1]['id'],'quality':'confirmed'})
        return self.act('fin',r,'finance_confirm',payments=p)
    def test_negative_expert_can_refuse_without_payment(self):
        r=self.register_case()
        r=self.upload('apu',r,name='incomplete.txt');r=self.act('apu',r,'check',result='fail',evidence_id=r['files'][-1]['id'])
        r=self.upload('kk',self.detail('kk',r),name='negative.txt');r=self.act('kk',r,'kk_confirm',result='fail',evidence_id=r['files'][-1]['id'])
        r=self.decide(r,'refuse');r=self.notify_and_pay(r)
        self.assertEqual(r['state'],'refused');self.assertFalse(r['payments'])
    def test_level_correction_requires_sequence_and_certificate(self):
        r=self.register_case();r=self.finish_case(r,'accept');r=self.notify_and_pay(r);r=self.act('uit',self.detail('uit',r),'apply');id=r['org_id']
        r=self.create('apu','level_correction',id);r=self.act('apu',r,'submit')
        for who in ('gd','sec','dep','fin','uit'):r=self.assign(r,who)
        self.act('pres',self.detail('pres',r),'correction_order',expect=409)
        for who,action in [('gd','correction_initiate'),('sec','correction_register'),('pres','correction_refer'),('dep','correction_review'),('pres','correction_block')]:
            r=self.upload(who,self.detail(who,r),name=action+'.txt');r=self.act(who,r,action,evidence_id=r['files'][-1]['id'])
        with app.connect() as c:self.assertTrue(self.ma.membership_projection(c,id)['level_under_review'])
        r=self.upload('fin',self.detail('fin',r),name='certificate.txt');kw={'evidence_id':r['files'][-1]['id'],'paid_levels':{'level_vv':1,'level_odo':None},'payment_amounts':{'vv':'100.00'},'certificate_number':'CERT-1'}
        self.act('fin',r,'correction_certificate',expect=409,**(kw|{'payment_amounts':{'vv':'1.00'}}))
        r=self.act('fin',r,'correction_certificate',**kw)
        r=self.upload('pres',self.detail('pres',r),name='order.txt');r=self.act('pres',r,'correction_order',evidence_id=r['files'][-1]['id'],order_number='ORDER-1')
        r=self.act('uit',self.detail('uit',r),'correction_prepare');r=self.upload('gd',self.detail('gd',r),name='notice.txt');r=self.act('gd',r,'correction_notify',evidence_id=r['files'][-1]['id']);self.assertEqual(r['state'],'applied')

    def test_chair_requires_live_role_and_reopen_retains_history(self):
        r=self.register_case()
        for p in r['requirements']:
            if p['applicable']:r=self.upload('apu',r,p['id'],vis='applicant',name=p['id']+'.txt');r=self.act('apu',r,'requirement',requirement_id=p['id'],status='verified',file_id=r['files'][-1]['id'])
        r=self.upload('apu',r,name='check.txt');r=self.act('apu',r,'check',result='pass',evidence_id=r['files'][-1]['id']);r=self.upload('kk',self.detail('kk',r),name='kk.txt');r=self.act('kk',r,'kk_confirm',result='pass',evidence_id=r['files'][-1]['id'])
        r=self.upload('board',self.detail('board',r),name='protocol.txt');meeting={'mode':'in_person','total':7,'present':7,'yes':7,'no':0,'abstain':0,'chair_vote':'yes','chair_login':'missing'}
        kw={'outcome':'approve','decision_number':'DEMO-C-1','registry_number':'DEMO-R-1','evidence_id':r['files'][-1]['id'],'payment_requirements':{'entry_fee':'100.00','vv':'100.00'}}
        self.act('board',r,'council_decide',expect=403,meeting=meeting,**kw)
        r=self.act('board',r,'council_decide',meeting=meeting|{'chair_login':'pres'},**kw)
        with app.connect() as c:c.execute("UPDATE authority_appointments_r SET revoked_at=? WHERE login='pres' AND procedure='membership_president'",(self.access.now(),))
        self.assertFalse(self.detail('pres',r)['capabilities']['council_sign'])
        r=self.act('board',self.detail('board',r),'council_reopen');self.assertEqual(r['state'],'kk_confirmed');self.assertTrue(any(x.get('decision') for x in r['versions']))
    def test_assigned_council_role_without_procedure_cannot_decide(self):
        r=self.register_case()
        with app.connect() as c:c.execute("UPDATE authority_appointments_r SET revoked_at=? WHERE login='board'",(self.access.now(),))
        for p in r['requirements']:
            if p['applicable']:r=self.upload('apu',r,p['id'],vis='applicant',name=p['id']+'.txt');r=self.act('apu',r,'requirement',requirement_id=p['id'],status='verified',file_id=r['files'][-1]['id'])
        r=self.upload('apu',r,name='check.txt');r=self.act('apu',r,'check',result='pass',evidence_id=r['files'][-1]['id']);r=self.upload('kk',self.detail('kk',r),name='kk.txt');r=self.act('kk',r,'kk_confirm',result='pass',evidence_id=r['files'][-1]['id'])
        self.assertFalse(self.detail('board',r)['capabilities']['council_decide'])
        self.assertEqual(self.ok('board',q={'filter':['action']})['total'],0)
        self.act('board',self.detail('board',r),'council_decide',expect=403)
    def test_real_expired_assignment_no_detail_or_action(self):
        r=self.register_case();self.assertEqual(self.detail('kk',r)['id'],r['id'])
        with app.connect() as c:c.execute("UPDATE membership_case_assignments7 SET revoked_at=? WHERE case_id=? AND login='kk'",(self.access.now(),r['id']))
        self.assertIn(self.call('kk',f'/{r["id"]}')[0],(403,404));self.assertNotIn('cc',self._roles('kk'))
    def _roles(self,login):
        with app.connect() as c:return self.access.roles_for(c,login)

if __name__=='__main__':unittest.main()
