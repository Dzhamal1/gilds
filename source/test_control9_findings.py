"""Synthetic findings contract: actual SQLite, injected narrow inspection policy."""
import base64,os,tempfile,unittest,hashlib,json
from pathlib import Path
from unittest.mock import patch
import app,portal,access,organization as org
try:import control9_findings as f
except ImportError:f=None

class InspectionFixture:
    def __init__(self,a,b):self.sources=set();self.rows={10:{'id':10,'org_id':a,'version':1},11:{'id':11,'org_id':a,'version':1},20:{'id':20,'org_id':b,'version':1}}
    def inspection_context(self,c,u,i):return dict(self.rows[i]) if i in self.rows and self.can_inspection(c,u,i,'finding_read') else None
    def can_inspection(self,c,u,i,action):
        if i not in self.rows:return False
        who=u['login']
        if who=='pres':return action=='finding_read'
        if i==20:return who=='outside' and action in {'finding_read','finding_create','finding_evidence','finding_remediate'}
        if who=='inspector':return action in {'finding_read','finding_create','finding_evidence','finding_remediate','finding_act_snapshot'}
        if who=='reviewer':return action in {'finding_read','finding_verify','finding_close','finding_act_snapshot'}
        return False
    def readable_inspection_ids(self,c,u):return {i for i in self.rows if self.can_inspection(c,u,i,'finding_read')}
    def can_source(self,c,u,inspection_id,source_kind,id,version):return (source_kind=='inspection' and id==inspection_id and self.can_inspection(c,u,id,'finding_create') and version==self.rows[id]['version']) or (inspection_id,source_kind,id,version) in self.sources and self.can_inspection(c,u,inspection_id,'finding_create')

class FindingsTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(f,'control9_findings module missing');tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);old=app.DB;app.DB=Path(tmp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
        env=patch.dict(os.environ,{'GUILD_PART09':'1'});env.start();self.addCleanup(env.stop)
        access.init();f.init();self.u={x:{'login':x,'role':r} for x,r in [('pres','president'),('inspector','cc'),('reviewer','cc'),('outside','cc'),('kau','kau'),('member','member')]}
        with app.connect() as c:
            for x,v in self.u.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(x,v['role'],'synthetic','synthetic'))
            self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика'})
            self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика'})
        self.policy=InspectionFixture(self.a,self.b)
    def call(self,who,path='',body=None,query=None,status=200):
        with app.connect() as c:
            result=f.get(c,self.u[who],f.BASE+path,query or {},policy=self.policy) if body is None else f.post(c,self.u[who],f.BASE+path,body,policy=self.policy)
        self.assertEqual(result[0],status,result[1]);return result[1]
    def create(self,who='inspector',inspection_id=10,key='CONTRACT-1',status=201):
        return self.call(who,'',{'inspection_id':inspection_id,'norm':{'document':'Учебная норма','clause':'1.2'},'subject_key':key,'description':'Учебное замечание, не санкция','source':{'type':'inspection','id':inspection_id,'version':1},'deadline':'2027-01-15','measures':['Проверить сведения','Представить доказательство'],'reason':'Учебное основание'},status=status)
    def act(self,who,r,action,status=200,**kw):return self.call(who,f'/{r["id"]}/action',{'action':action,'version':r['version'],'reason':'Учебное основание',**kw},status=status)
    def upload(self,who,r,purpose='observation',text='УЧЕБНОЕ ДОКАЗАТЕЛЬСТВО',status=200):
        return self.act(who,r,'add_evidence',status,purpose=purpose,name=purpose+'.txt',mime='text/plain',content_b64=base64.b64encode(text.encode()).decode())
    def test_exact_duplicate_scope_and_immutable_source(self):
        a=self.create();self.create(key='contract-1',status=409);b=self.create('outside',20);self.assertNotEqual(a['id'],b['id'])
        self.call('outside',f'/{a["id"]}',status=404);self.call('inspector',f'/{b["id"]}',status=404);self.assertEqual(self.call('pres')['total'],2);self.call('kau',f'/{a["id"]}',status=404);self.call('member',f'/{a["id"]}',status=404)
        self.act('inspector',a,'attach_source',404,inspection_id=20,source={'type':'inspection','id':20,'version':1})
        a=self.act('inspector',a,'attach_source',inspection_id=11,source={'type':'inspection','id':11,'version':1});self.assertEqual(len(a['sources']),2);self.act('inspector',a,'attach_source',409,inspection_id=11,source={'type':'inspection','id':11,'version':1})
        self.assertEqual(a['version'],2);self.assertTrue(all(len(x['sha256'])==64 for x in a['sources']))
    def test_same_org_distinct_team_cannot_discover_or_read_other_proof(self):
        a=self.upload('inspector',self.create());eid=a['evidence'][0]['id'];orig=self.policy.can_inspection
        self.policy.can_inspection=lambda c,u,i,action: (i==11 and action in {'finding_read','finding_create','finding_evidence','finding_act_snapshot'}) if u['login']=='outside' else orig(c,u,i,action)
        hidden=self.create('outside',11,status=409);self.assertNotIn('существует',hidden['error']);self.call('outside',f'/{a["id"]}',status=404)
        a=self.act('inspector',a,'attach_source',inspection_id=11,source={'type':'inspection','id':11,'version':1});a=self.act('reviewer',a,'verify',evidence_ids=[eid]);part=self.call('outside',f'/{a["id"]}')
        self.assertEqual(part['inspection_ids'],[11]);self.assertEqual([x['inspection_id'] for x in part['sources']],[11]);self.assertEqual(part['evidence'],[]);self.assertEqual(part['history'],[]);self.assertEqual(part['capabilities'],{})
        self.call('outside',f'/{a["id"]}/evidence/{eid}',status=404);self.upload('outside',part,status=404)
        with app.connect() as c:
            with self.assertRaises(org.Reject):f.act_snapshot(c,self.u['outside'],11,[a['id']],policy=self.policy)
            snap=f.act_snapshot(c,self.u['inspector'],10,[a['id']],policy=self.policy);self.assertEqual(len(snap['findings'][0]['sources']),1)
    def test_independent_verification_partial_remediation_and_close(self):
        a=self.create();self.act('reviewer',a,'verify',409,evidence_ids=[])
        a=self.upload('inspector',a);eid=a['evidence'][0]['id'];self.act('inspector',a,'verify',403,evidence_ids=[eid]);a=self.act('reviewer',a,'verify',evidence_ids=[eid]);self.assertEqual(a['state'],'verified')
        a=self.upload('inspector',a,'remediation','Учебное устранение 1');r1=a['evidence'][-1]['id'];m1,m2=[x['id'] for x in a['measures']]
        a=self.act('inspector',a,'remediation',measure_id=m1,evidence_ids=[r1]);a=self.act('reviewer',a,'verify_remediation',measure_id=m1,outcome='accepted');self.act('reviewer',a,'close',409)
        a=self.upload('inspector',a,'remediation','Учебное устранение 2');r2=a['evidence'][-1]['id'];a=self.act('inspector',a,'remediation',measure_id=m2,evidence_ids=[r2]);a=self.act('reviewer',a,'verify_remediation',measure_id=m2,outcome='accepted');self.act('inspector',a,'close',403);a=self.act('reviewer',a,'close');self.assertEqual(a['state'],'closed')
        self.assertEqual([x['state'] for x in a['measures']],['verified','verified']);self.assertTrue(all(x['sha256'] for x in a['evidence']))
        with app.connect() as c:self.assertEqual(len(f.closure_snapshot(c,self.u['reviewer'],10,[a['id']],policy=self.policy)['findings'][0]['measures']),2)
    def test_tampered_foreign_and_stale_evidence_rejected(self):
        a=self.upload('inspector',self.create());b=self.upload('outside',self.create('outside',20));self.act('reviewer',a,'verify',404,evidence_ids=[b['evidence'][0]['id']]);self.act('reviewer',{**a,'version':a['version']-1},'verify',409,evidence_ids=[a['evidence'][0]['id']])
        with app.connect() as c:c.execute('UPDATE finding_evidence9 SET content=? WHERE id=?',(b'tamper',a['evidence'][0]['id']))
        self.act('reviewer',a,'verify',409,evidence_ids=[a['evidence'][0]['id']]);self.assertEqual(self.call('reviewer',f'/{a["id"]}')['state'],'draft')
    def test_act_snapshot_only_explicit_verified_findings(self):
        a=self.upload('inspector',self.create());a=self.act('reviewer',a,'verify',evidence_ids=[a['evidence'][0]['id']]);b=self.create(key='OTHER')
        with app.connect() as c:
            snap=f.act_snapshot(c,self.u['inspector'],10,[a['id']],policy=self.policy);self.assertEqual([x['id'] for x in snap['findings']],[a['id']]);self.assertEqual(snap['sha256'],hashlib.sha256(f.j(snap['findings']).encode()).hexdigest())
            with self.assertRaises(org.Reject):f.act_snapshot(c,self.u['inspector'],10,[a['id'],b['id']],policy=self.policy)
    def test_act_snapshot_narrow_role_grant_not_generic_read(self):
        a=self.upload('inspector',self.create());a=self.act('reviewer',a,'verify',evidence_ids=[a['evidence'][0]['id']]);other=self.upload('outside',self.create('outside',20))
        policy=self.policy;orig=policy.can_inspection;orig_context=policy.inspection_context
        policy.can_inspection=lambda c,u,i,action: bool(u['login']=='kau' and i==10 and action=='finding_act_snapshot') or orig(c,u,i,action)
        policy.inspection_context=lambda c,u,i: dict(policy.rows[i]) if u['login']=='kau' and i==10 else orig_context(c,u,i)
        self.call('kau',f'/{a["id"]}',status=404)
        with app.connect() as c:
            self.assertEqual(f.act_snapshot(c,self.u['kau'],10,[a['id']],policy=policy)['findings'][0]['id'],a['id'])
            with self.assertRaises(org.Reject):f.act_snapshot(c,self.u['kau'],10,[other['id']],policy=policy)
    def test_old_approved_evidence_not_replaced_for_act_or_close(self):
        a=self.upload('inspector',self.create());a=self.act('reviewer',a,'verify',evidence_ids=[a['evidence'][0]['id']]);eid=a['evidence'][0]['id']
        with app.connect() as c:
            blob=b'replacement';c.execute('UPDATE finding_evidence9 SET content=?,size=?,sha256=? WHERE id=?',(blob,len(blob),hashlib.sha256(blob).hexdigest(),eid))
            with self.assertRaises(org.Reject) as err:f.act_snapshot(c,self.u['inspector'],10,[a['id']],policy=self.policy)
            self.assertEqual(err.exception.status,409)
    def test_clean_snapshot_cannot_omit_existing_finding(self):
        with app.connect() as c:self.assertEqual(f.act_snapshot(c,self.u['inspector'],11,[],policy=self.policy)['findings'],[])
        a=self.create()
        with app.connect() as c:
            with self.assertRaises(org.Reject):f.act_snapshot(c,self.u['inspector'],10,[],policy=self.policy)
            with self.assertRaises(org.Reject):f.closure_snapshot(c,self.u['inspector'],10,[a['id']],policy=self.policy)
    def test_closed_recurrence_requires_new_inspection_independent_approval(self):
        a=self.upload('inspector',self.create());a=self.act('reviewer',a,'verify',evidence_ids=[a['evidence'][0]['id']])
        for m in a['measures']:
            a=self.upload('inspector',a,'remediation','Учебное устранение '+str(m['id']));a=self.act('inspector',a,'remediation',measure_id=m['id'],evidence_ids=[a['evidence'][-1]['id']]);a=self.act('reviewer',a,'verify_remediation',measure_id=m['id'],outcome='accepted')
        a=self.act('reviewer',a,'close');self.create(status=409)
        payload={'inspection_id':11,'source':{'type':'inspection','id':11,'version':1},'description':'Новый подтверждённый учебный эпизод','deadline':'2027-02-01','measures':['Проверить новый эпизод']}
        p=self.act('inspector',a,'recur_propose',**payload);pid=p['recurrences'][0]['id'];self.assertEqual(p['state'],'closed');self.assertEqual(self.call('pres')['total'],1)
        self.act('inspector',p,'recur_approve',403,proposal_id=pid)
        next_=self.act('reviewer',p,'recur_approve',proposal_id=pid);self.assertEqual(next_['state'],'draft');self.assertEqual(next_['canonical_id'],a['id']);self.assertEqual(next_['episode'],2);self.assertEqual(next_['previous_id'],a['id']);self.assertEqual(next_['evidence'],[]);self.assertEqual(next_['inspection_ids'],[11]);self.assertEqual(self.call('pres')['total'],2);self.create(status=409)
    def test_scope_count_and_source_snapshot_mutation(self):
        a=self.upload('inspector',self.create());self.create('outside',20);self.assertEqual(self.call('inspector')['total'],1);self.assertEqual(self.call('outside')['total'],1)
        self.call('inspector',query={'inspection_id':'20'},status=404)
        with app.connect() as c:c.execute("UPDATE finding_sources9 SET snapshot='{}' WHERE finding_id=?",(a['id'],))
        self.act('reviewer',a,'verify',409,evidence_ids=[a['evidence'][0]['id']])
    def source_selfcontrol(self,organization):
        import selfcontrol7
        selfcontrol7.init();stamp='2027-01-01T10:00:00+00:00';blob=b'synthetic-selfcontrol-proof';sha=hashlib.sha256(blob).hexdigest();actor=f.j(self.u['inspector'])
        with app.connect() as c:
            cid=c.execute("INSERT INTO selfcontrol_cases7(org_id,period_start,period_end,deadline,template_version,questions,answers,state,version,public_version,creator,created_at,updated_at) VALUES(?,?,?,?,?,?,?,'reviewed',1,1,?,?,?)",(organization,'2027-01-01','2027-01-02','2027-01-03',1,'[]','{}',actor,stamp,stamp)).lastrowid
            fid=c.execute("INSERT INTO selfcontrol_files7(case_id,question_id,name,mime,size,sha256,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?)",(cid,'q','proof.txt','text/plain',len(blob),sha,blob,actor,stamp,'Synthetic')).lastrowid
            ev={'id':fid,'question_id':'q','name':'proof.txt','mime':'text/plain','size':len(blob),'sha256':sha,'stamp':stamp};snap={'files':[ev],'questions':[{'id':'q','title':'Synthetic'}],'answers':{'q':{'answer':'no','evidence_ids':[fid]}}}
            sid=c.execute('INSERT INTO selfcontrol_submissions7(case_id,version,public_version,stamp,actor,snapshot,sha256) VALUES(?,?,?,?,?,?,?)',(cid,1,1,stamp,actor,f.j(snap),f.digest(snap))).lastrowid
            ref=c.execute('INSERT INTO selfcontrol_referrals7(case_id,submission_id,question_id,specialist_login,specialist_role,reason,evidence,creator,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(cid,sid,'q','kau','kau','Synthetic',f.j([ev]),actor,stamp)).lastrowid
        return ref,fid
    def source_risk(self,organization):
        import risks8,tasks6
        tasks6.init();risks8.init();stamp='2027-01-01T10:00:00+00:00';blob=b'synthetic-risk-proof';sha=hashlib.sha256(blob).hexdigest()
        with app.connect() as c:
            contract=c.execute("INSERT INTO entries(registry,title,source,owner,status,data) VALUES(4,'Synthetic','Synthetic','КАУ','Черновик','{}')").lastrowid
            rid=c.execute("INSERT INTO risk_cases8(contract_id,organization,rule_key,state,version,created,updated) VALUES(?,?,?,'confirmed',2,?,?)",(contract,organization,'synthetic',stamp,stamp)).lastrowid
            eid=c.execute('INSERT INTO risk_evidence8(case_id,source,reference,description,actor,stamp,name,mime,sha256,content) VALUES(?,?,?,?,?,?,?,?,?,?)',(rid,'Synthetic','ref','Synthetic','kau',stamp,'proof.txt','text/plain',sha,blob)).lastrowid
            hid=c.execute("INSERT INTO risk_handoffs8(case_id,kind,target,evidence_ids,deadline,actor,stamp,state,case_version) VALUES(?,'handoff','kk',?,?,?,?,'ready',2)",(rid,f.j([eid]),'2027-01-15','kau',stamp)).lastrowid
            c.execute("INSERT INTO risk_history8(case_id,version,action,state,actor,stamp,reason,details) VALUES(?,2,'handoff','confirmed','kau',?,'Synthetic',?)",(rid,stamp,f.j({'handoff_id':hid})))
        return hid,eid
    def test_explicit_selfcontrol_referral_source_and_tamper(self):
        ref,fid=self.source_selfcontrol(self.a);foreign,_=self.source_selfcontrol(self.b);a=self.create()
        claim={'type':'selfcontrol','id':ref,'version':1};self.act('inspector',a,'attach_source',404,inspection_id=10,source=claim)
        self.policy.sources.update({(10,'selfcontrol',ref,1),(10,'selfcontrol',foreign,1)})
        self.act('inspector',a,'attach_source',404,inspection_id=10,source={'type':'selfcontrol','id':foreign,'version':1})
        a=self.act('inspector',a,'attach_source',inspection_id=10,source=claim);self.assertEqual(a['sources'][-1]['snapshot']['evidence'][0]['id'],fid);a=self.upload('inspector',a)
        with app.connect() as c:c.execute('UPDATE selfcontrol_files7 SET content=? WHERE id=?',(b'tamper',fid))
        self.act('reviewer',a,'verify',409,evidence_ids=[a['evidence'][0]['id']])
    def test_ready_risk_packet_and_hash_requires_explicit_scope(self):
        hid,eid=self.source_risk(self.a);other,_=self.source_risk(self.b);a=self.create();claim={'type':'risk','id':hid,'version':2}
        self.act('inspector',a,'attach_source',404,inspection_id=10,source=claim);self.policy.sources.update({(10,'risk',hid,2),(10,'risk',other,2)})
        self.act('inspector',a,'attach_source',404,inspection_id=10,source={'type':'risk','id':other,'version':2});a=self.act('inspector',a,'attach_source',inspection_id=10,source=claim);a=self.upload('inspector',a)
        with app.connect() as c:c.execute('UPDATE risk_evidence8 SET content=? WHERE id=?',(b'tamper',eid))
        self.act('reviewer',a,'verify',409,evidence_ids=[a['evidence'][0]['id']])
    def test_old_mode_fails_closed(self):
        with patch.dict(os.environ,{'GUILD_PART09':'0'}):self.call('inspector',status=403)
