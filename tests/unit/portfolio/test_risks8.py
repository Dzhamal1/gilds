"""Synthetic live Part4 scope / Part6 bridge regression for Part8 risks."""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app, access, contracts, organization as org, documents6, tasks6, portal, portfolio8
try:
    import risks8 as risk
except ImportError:
    risk=None


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(risk,'risks8 module missing')
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        old=app.DB;app.DB=Path(temp.name)/'synthetic.sqlite'
        self.addCleanup(setattr,app,'DB',old)
        env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART06':'1','GUILD_PART08':'1'})
        env.start();self.addCleanup(env.stop)
        access.init();documents6.init();tasks6.init();portfolio8.init();risk.init()
        roles={'pres':'president','monitor':'kau','lead':'kau','chief':'kau','foreign':'kau','member':'member','memberb':'member','uit':'uit','apu':'apu'}
        self.actors={l:{'login':l,'role':r} for l,r in roles.items()}
        with app.connect() as c:
            for login,role in roles.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,'00','synthetic'))
            self.a=org.seed(c,'Synthetic A',{'inn':'1234567894','registry_number':'RISK-A','subject_type':'organization','source':'Synthetic'})
            self.b=org.seed(c,'Synthetic B',{'inn':'1111111117','registry_number':'RISK-B','subject_type':'organization','source':'Synthetic'})
            c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('member',self.a),('memberb',self.b)])
            self.grants={}
            for l in ('monitor','lead','chief','member','apu','foreign','memberb'):
                self.grants[l]=access.seed_assignment(c,l,roles[l],'organization',self.b if l in ('foreign','memberb') else self.a,approve=l=='chief')
            for l in ('pres','uit'):access.seed_assignment(c,l,roles[l],'global',None)
            self.demo=contracts.seed_demo(c,self.a,self.b,'chief','foreign','member','memberb')
            self.contract=self.demo['contracts'][0]
            self.foreign=self.demo['contracts'][2]
            self.end_date=(dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)).isoformat()
            for id in (self.contract,self.foreign):
                d=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(id,)).fetchone()[0]);d.update(end=self.end_date,execution_status='исполняется')
                c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(d),id))
        for l in ('monitor','lead','chief'):
            self.ok('pres','/assignments',{'action':'grant','contract_id':self.contract,'function':l,'login':l,'starts_at':access.now(),'expires_at':access.future(),'reason':'Synthetic authorization'},201)
        self.rule=self.ok('chief','/rules',{'action':'propose','key':'deadline','kind':'deadline','threshold':'7','reason':'Synthetic days'},201)
        self.rule=self.ok('pres','/rules',{'action':'approve','id':self.rule['id'],'version':self.rule['version'],'reason':'Synthetic approval'})
    def call(self,who,path='',body=None,query=None):
        with app.connect() as c:
            return risk.get(c,self.actors[who],'/api/risks8'+path,query or {}) if body is None else risk.post(c,self.actors[who],'/api/risks8'+path,body)
    def ok(self,who,path='',body=None,status=200,query=None):
        code,d=self.call(who,path,body,query)[:2];self.assertEqual(code,status,d);return d
    def evaluate(self,who='monitor',contract=None,version=1,rule=None,status=201):
        return self.ok(who,'',{'contract_id':contract or self.contract,'contract_version':version,'rule_id':(rule or self.rule)['id'],'reason':'Synthetic observation'},status)
    def action(self,who,case,action,status=200,**fields):
        return self.ok(who,f"/{case['id']}/action",{'action':action,'version':case['version'],'reason':'Synthetic action'}|fields,status)
    def assessment(self):
        case=self.evaluate()['case'];case=self.action('monitor',case,'verify')
        case=self.action('lead',case,'assess',outcome='confirmed',priority='high',summary='PRIVATE ASSESSMENT')
        return case
    def test_confirmed_signal_idempotency_unknown_and_due(self):
        a=self.evaluate();self.assertEqual(a['observation']['classification'],'signal');case=a['case']
        b=self.evaluate(status=200);self.assertEqual(a['observation']['id'],b['observation']['id']);self.assertEqual(case['id'],b['case']['id'])
        with app.connect() as c:
            c.execute("UPDATE co_meta SET version=2,quality='непроверено' WHERE entry_id=?",(self.contract,))
        x=self.evaluate(version=2);self.assertEqual(x['observation']['classification'],'reconcile');self.assertIsNone(x['case'])
        self.evaluate(version=1,status=409)
        self.assertEqual(self.ok('pres','/observations')['total'],2)
    def test_three_functions_scope_and_revocation(self):
        case=self.assessment()
        self.action('lead',case,'confirm',403)
        self.action('monitor',case,'confirm',403)
        self.action('chief',dict(case,version=case['version']-1),'confirm',409)
        done=self.action('chief',case,'confirm')
        self.assertEqual(done['state'],'confirmed')
        self.assertEqual(self.call('foreign',f"/{case['id']}")[0],404)
        self.assertEqual(self.ok('foreign')['total'],0)
        self.assertEqual(self.ok('uit')['total'],0)
        self.assertEqual(self.ok('member')['total'],0)
        with app.connect() as c:c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.grants['chief']))
        self.assertEqual(self.call('chief',f"/{case['id']}")[0],403)
    def test_explicit_member_publication_and_pending_handoff(self):
        case=self.action('chief',self.assessment(),'confirm')
        ev=self.action('lead',case,'evidence',source='Synthetic proof',reference='ref-1',description='PRIVATE EVIDENCE')
        eid=ev['evidence'][-1]['id']
        hand=self.action('chief',ev,'handoff',target='legal',evidence_ids=[eid],deadline=self.end_date)
        self.assertEqual(hand['handoffs'][-1]['state'],'ready')
        self.assertIsNone(hand['handoffs'][-1]['sent_at'])
        publication=self.action('lead',hand,'publish_propose',result='Результат учебной проверки',instructions='Предоставить сведения',deadline=self.end_date,materials='Разрешённый текст')
        self.assertEqual(self.ok('member')['total'],0)
        self.action('lead',publication,'publish_approve',403)
        accepted=self.action('chief',publication,'publish_approve')
        m=self.ok('member')['items'][0];self.assertEqual(m['result'],'Результат учебной проверки')
        self.assertNotIn('PRIVATE',json.dumps(self.ok('member'),ensure_ascii=False))
        self.assertEqual(self.ok('memberb')['total'],0)
        self.assertEqual(self.call('memberb',f"/{m['id']}")[0],404)
        self.assertEqual(self.ok('member',f"/{m['id']}"),m)
        self.assertEqual(accepted['publication']['state'],'published')
    def test_rule_revision_and_independent_approval(self):
        original=self.evaluate()
        rule=self.ok('chief','/rules',{'action':'propose','key':'deadline','kind':'deadline','threshold':'10','reason':'Change'},201)
        self.ok('chief','/rules',{'action':'approve','id':rule['id'],'version':rule['version'],'reason':'Bad'},403)
        rule=self.ok('pres','/rules',{'action':'approve','id':rule['id'],'version':rule['version'],'reason':'Independent'})
        self.evaluate(status=409)
        next=self.evaluate(rule=rule)
        self.assertNotEqual(original['observation']['id'],next['observation']['id'])
        self.assertEqual(original['case']['id'],next['case']['id'])
    def test_evidence_and_independent_close(self):
        case=self.action('chief',self.assessment(),'confirm')
        self.action('lead',case,'close_propose',400,evidence_ids=[])
        case=self.action('lead',case,'evidence',source='Proof',reference='source-v1',description='Confirmed result')
        case=self.action('lead',case,'close_propose',evidence_ids=[case['evidence'][-1]['id']])
        self.action('lead',case,'close',403)
        case=self.action('chief',case,'close')
        self.assertEqual(case['state'],'closed')
        self.assertEqual(self.evaluate(status=200)['case']['id'],case['id'])
    def test_portfolio_confirmed_proofs_only_and_decimal_limit(self):
        def newrule(key,kind,threshold):
            rule=self.ok('chief','/rules',{'action':'propose','key':key,'kind':kind,'threshold':threshold,'reason':'Synthetic rule'},201)
            return self.ok('pres','/rules',{'action':'approve','id':rule['id'],'version':rule['version'],'reason':'Synthetic approval'})
        rule=newrule('obligation','obligation_limit','0.01')
        self.assertEqual(self.evaluate(rule=rule)['observation']['classification'],'reconcile')
        rnp=newrule('rnp','rnp','1')
        self.assertEqual(self.evaluate(rule=rnp)['observation']['classification'],'reconcile')
        path=f'/api/portfolio8/contracts/{self.contract}'
        def proof(value,key):
            return {'value':value,'quality':'confirmed','source':'Synthetic source','external_id':key,'observed_at':str(dt.datetime.now(dt.timezone.utc).date()),'evidence':'Synthetic proof'}
        with app.connect() as c:
            code,card=portfolio8.get(c,self.actors['monitor'],path,{})
            self.assertEqual(code,200,card)
            code,proposal=portfolio8.post(c,self.actors['monitor'],path+'/propose',{'version':card['version'],'base_version':card['base_version'],'kind':'facts','changes':{'obligations':proof('100.01','ob'), 'limit':proof('100.00','lim'), 'rnp':proof(True,'rnp')},'reason':'Synthetic'})
            self.assertEqual(code,201,proposal)
        self.assertEqual(self.evaluate(rule=rule,status=200)['observation']['classification'],'reconcile')
        with app.connect() as c:
            code,card=portfolio8.get(c,self.actors['chief'],path,{})
            code,_=portfolio8.post(c,self.actors['chief'],path+f"/requests/{proposal['id']}/review",{'version':card['version'],'base_version':card['base_version'],'action':'confirm','reason':'Synthetic independent'})
            self.assertEqual(code,200,_)
        d=self.evaluate(rule=rule)['observation'];self.assertEqual(d['classification'],'signal');self.assertEqual(d['fact']['difference'],'0.01')
        self.assertEqual(self.evaluate(rule=rnp)['observation']['classification'],'signal')

    def test_real_part6_link_escalation_and_close_block(self):
        case=self.action('chief',self.assessment(),'confirm')
        with app.connect() as c:
            actor=self.actors['lead']
            import authority_r
            authority_r.seed(c,'lead','kau','tasks_issue','organization',self.a)
            code,d=documents6.post(c,actor,'/api/documents6',{'kind':'internal','template':'instruction','service':'kau','title':'Synthetic risk task','body':'Synthetic','deadline':self.end_date,'links':[{'registry':4,'entry_id':self.contract}]})
            self.assertEqual(code,201,d)
            code,d=documents6.post(c,actor,f"/api/documents6/{d['id']}/action",{'action':'register','version':d['version'],'reason':'Synthetic'})
            self.assertEqual(code,200,d)
            code,t=tasks6.post(c,actor,'/api/tasks6',{'doc_id':d['id'],'executor':self.actors['monitor'],'controller':self.actors['chief'],'coexecutors':[],'deadline':self.end_date,'description':'Synthetic task','reason':'Synthetic'})
            self.assertEqual(code,201,t)
        case=self.action('lead',case,'evidence',source='Source',reference='ref-2',description='Proof')
        eid=case['evidence'][-1]['id']
        self.action('chief',case,'escalate',409,target='president',responsible='monitor',evidence_ids=[eid],deadline=self.end_date)
        case=self.action('lead',case,'link_task',task_id=t['id'])
        case=self.action('chief',case,'escalate',target='president',responsible='monitor',evidence_ids=[eid],deadline=self.end_date)
        self.assertEqual(case['handoffs'][-1]['state'],'escalated')
        self.assertIsNone(case['handoffs'][-1]['sent_at'])
        self.action('lead',case,'close_propose',409,evidence_ids=[eid])
        with app.connect() as c:
            for action,who,extra in [('accept','monitor',{}),('start','monitor',{}),('report','monitor',{'report':'Synthetic work','evidence':'Synthetic proof'}),('close','lead',{})]:
                code,t=tasks6.post(c,self.actors[who],f"/api/tasks6/{t['id']}/action",{'action':action,'version':t['version'],'reason':'Synthetic'}|extra)
                self.assertEqual(code,200,t)
        case=self.action('lead',case,'close_propose',evidence_ids=[eid])
        self.assertEqual(self.action('chief',case,'close')['state'],'closed')

    def test_file_scope_and_integrity_and_same_person(self):
        import base64
        case=self.assessment()
        file=base64.b64encode(b'PRIVATE FILE').decode()
        case=self.action('lead',case,'evidence_file',source='File source',reference='file-ref',description='Proof',name='proof.txt',mime='text/plain',content_b64=file)
        eid=case['evidence'][-1]['id'];path=f"/{case['id']}/evidence/{eid}"
        self.assertEqual(self.call('pres',path)[1],b'PRIVATE FILE')
        for who in ('foreign','member','memberb','uit','apu'):self.assertEqual(self.call(who,path)[0],404,who)
        with app.connect() as c:c.execute('UPDATE risk_evidence8 SET content=? WHERE id=?',(b'tamper',eid))
        self.assertEqual(self.call('pres',path)[0],409)
        # Reassignment after assessment cannot make the author their own reviewer.
        aid=next(x['id'] for x in self.ok('pres','/assignments')['items'] if x['function']=='chief')
        self.ok('pres','/assignments',{'action':'revoke','id':aid,'reason':'rotate'})
        aid=next(x['id'] for x in self.ok('pres','/assignments')['items'] if x['function']=='lead')
        self.ok('pres','/assignments',{'action':'revoke','id':aid,'reason':'rotate'})
        self.ok('pres','/assignments',{'action':'grant','contract_id':self.contract,'function':'chief','login':'lead','starts_at':access.now(),'expires_at':access.future(),'reason':'rotate'},201)
        self.action('lead',case,'confirm',403)

    def test_below_threshold_rechecks_open_and_new_after_close(self):
        case=self.action('chief',self.assessment(),'confirm')
        with app.connect() as c:
            data=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(self.contract,)).fetchone()[0]);data['end']=(dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=45)).isoformat()
            c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.contract))
            c.execute('UPDATE co_meta SET version=2 WHERE entry_id=?',(self.contract,))
        updated=self.evaluate(version=2)
        self.assertEqual(updated['observation']['classification'],'below')
        self.assertEqual(updated['case']['id'],case['id'])
        self.assertEqual(updated['case']['state'],'signal')
        self.assertIsNone(updated['case']['summary'])
        case=self.action('monitor',updated['case'],'verify')
        case=self.action('lead',case,'assess',outcome='not_confirmed',priority='low',summary='No current signal')
        case=self.action('chief',case,'confirm')
        case=self.action('lead',case,'evidence',source='Proof',reference='new-ref',description='Changed data')
        case=self.action('lead',case,'close_propose',evidence_ids=[case['evidence'][-1]['id']])
        case=self.action('chief',case,'close')
        with app.connect() as c:
            data['end']=(dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=10)).isoformat()
            c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.contract));c.execute('UPDATE co_meta SET version=3 WHERE entry_id=?',(self.contract,))
        repeated=self.evaluate(version=3)['case'];self.assertNotEqual(case['id'],repeated['id']);self.assertEqual(repeated['previous_id'],case['id'])

    def test_same_evidence_recurrence_a_b_a_after_closed(self):
        first=self.evaluate();case=first['case']
        with app.connect() as c:
            data=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(self.contract,)).fetchone()[0]);a=data['end']
            data['end']=(dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=45)).isoformat()
            c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.contract))
            c.execute('UPDATE co_meta SET version=2 WHERE entry_id=?',(self.contract,))
        case=self.evaluate(version=2)['case']
        case=self.action('monitor',case,'verify')
        case=self.action('lead',case,'assess',outcome='not_confirmed',priority='low',summary='No current signal')
        case=self.action('chief',case,'confirm')
        case=self.action('lead',case,'evidence',source='Proof',reference='ref',description='Changed')
        case=self.action('lead',case,'close_propose',evidence_ids=[case['evidence'][-1]['id']])
        case=self.action('chief',case,'close')
        with app.connect() as c:
            data['end']=a
            c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.contract))
            c.execute('UPDATE co_meta SET version=3 WHERE entry_id=?',(self.contract,))
        recurrence=self.evaluate(version=3)
        self.assertNotEqual(first['observation']['id'],recurrence['observation']['id'])
        self.assertNotEqual(case['id'],recurrence['case']['id'])
        self.assertEqual(recurrence['case']['previous_id'],case['id'])
        repeat=self.evaluate(version=3,status=200)
        self.assertEqual(repeat['observation']['id'],recurrence['observation']['id'])
        self.assertEqual(repeat['case']['id'],recurrence['case']['id'])

    def test_pending_publication_invalidated_after_reassessment(self):
        case=self.action('chief',self.assessment(),'confirm')
        case=self.action('lead',case,'publish_propose',result='Previous conclusion',instructions='Old instruction',deadline=self.end_date,materials='Old text')
        case=self.action('lead',case,'reassess',outcome='not_confirmed',priority='low',summary='No risk now')
        self.assertEqual(case['publication']['state'],'returned')
        case=self.action('chief',case,'confirm')
        self.action('chief',case,'publish_approve',409)
        self.assertEqual(self.ok('member')['total'],0)
        case=self.action('lead',case,'publish_propose',result='Updated result',instructions='New instruction',deadline=self.end_date,materials='New text')
        self.action('chief',case,'publish_approve')
        self.assertEqual(self.ok('member')['items'][0]['result'],'Updated result')

    def test_published_outcome_contract_only_representative(self):
        import membership7_access as membership
        case=self.action('chief',self.assessment(),'confirm')
        case=self.action('lead',case,'publish_propose',result='Published result',instructions='Instructions',deadline=self.end_date,materials='Allowed')
        self.action('chief',case,'publish_approve')
        membership.init()
        with patch.dict(os.environ,{'GUILD_PART07':'1'}):
            with app.connect() as c:
                d=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(self.a,)).fetchone()[0]);d.update(member_status='действующий',member_since=membership.today())
                c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(d),self.a))
                membership.seed_existing(c)
                c.execute("UPDATE membership_representatives7 SET scopes=? WHERE login='member'",(json.dumps(['contracts']),))
            public=self.ok('member')['items'][0];self.assertEqual(public['result'],'Published result')
            self.assertEqual(self.ok('member',f"/{public['id']}"),public)
            with app.connect() as c:c.execute("UPDATE membership_representatives7 SET scopes=? WHERE login='member'",(json.dumps(['profile']),))
            self.assertEqual(self.ok('member')['total'],0);self.assertEqual(self.call('member',f"/{public['id']}")[0],404)
            with app.connect() as c:
                c.execute("UPDATE membership_representatives7 SET scopes=?,revoked_at=? WHERE login='member'",(json.dumps(['contracts']),access.now()))
            self.assertEqual(self.call('member')[0],403)
            with app.connect() as c:
                c.execute("UPDATE membership_representatives7 SET revoked_at=NULL WHERE login='member'")
                c.execute('UPDATE membership_current7 SET active=0 WHERE org_id=?',(self.a,))
            self.assertEqual(self.call('member')[0],403)

    def test_stage_gap_inclusive_dates(self):
        rule=self.ok('chief','/rules',{'action':'propose','key':'gap','kind':'stage_gap','threshold':'1','reason':'Synthetic days'},201)
        rule=self.ok('pres','/rules',{'action':'approve','id':rule['id'],'version':rule['version'],'reason':'Synthetic approval'})
        path=f'/api/portfolio8/contracts/{self.contract}'
        def stage(a,b):
            with app.connect() as c:
                code,card=portfolio8.get(c,self.actors['monitor'],path,{})
                proof={'value':[{'key':'s1','title':'Stage 1','start':'2027-01-01','end':'2027-01-10'},{'key':'s2','title':'Stage 2','start':a,'end':b}],'quality':'confirmed','source':'Synthetic','external_id':'stages','observed_at':'2027-01-01','evidence':'Synthetic'}
                code,proposal=portfolio8.post(c,self.actors['monitor'],path+'/propose',{'version':card['version'],'base_version':card['base_version'],'kind':'facts','changes':{'stages':proof},'reason':'Synthetic'})
                self.assertEqual(code,201,proposal)
                code,card=portfolio8.get(c,self.actors['chief'],path,{})
                code,x=portfolio8.post(c,self.actors['chief'],path+f"/requests/{proposal['id']}/review",{'version':card['version'],'base_version':card['base_version'],'action':'confirm','reason':'Independent'})
                self.assertEqual(code,200,x)
        stage('2027-01-11','2027-01-20')
        obs=self.evaluate(rule=rule)['observation'];self.assertEqual(obs['classification'],'below');self.assertEqual(obs['fact']['gap_days'],0)
        stage('2027-01-12','2027-01-20')
        obs=self.evaluate(rule=rule)['observation'];self.assertEqual(obs['classification'],'signal');self.assertEqual(obs['fact']['gap_days'],1)

    def test_list_query_count_and_read_only(self):
        case=self.evaluate()['case']
        with app.connect() as c:
            c.execute('PRAGMA query_only=ON')
            trace=[];c.set_trace_callback(trace.append)
            code,d=risk.get(c,self.actors['chief'],'/api/risks8',{})
            self.assertEqual(code,200,d);self.assertEqual(d['total'],1)
            self.assertLess(len(trace),30)
        with app.connect() as c:
            c.executemany("INSERT INTO risk_cases8(contract_id,organization,rule_key,state,version,created,updated) VALUES(?,?,?,'closed',1,?,?)",[(owner,org_id,'deadline',access.now(),access.now()) for owner,org_id in ((self.contract,self.a),(self.foreign,self.b)) for _ in range(500)])
            trace=[];c.set_trace_callback(trace.append)
            code,d=risk.get(c,self.actors['chief'],'/api/risks8',{'limit':['20'],'offset':['10']})
            self.assertEqual(code,200,d);self.assertEqual(d['total'],501);self.assertEqual(len(d['items']),20)
            self.assertTrue(all(x['organization']==self.a for x in d['items']))
            self.assertLess(len(trace),30)
        with patch.dict(os.environ,{'GUILD_PART08':'0'}):
            self.assertEqual(self.call('pres')[0],403)

    def test_qualified_indicator_mandatory_local_package(self):
        case=self.action('chief',self.assessment(),'confirm')
        case=self.action('lead',case,'evidence',source='Synthetic documented report',reference='ref-1',description='Qualified delay report')
        evidence=[case['evidence'][0]['id']]
        self.action('lead',case,'qualify',403,indicator='contract_failure',evidence_ids=evidence,deadline='2027-01-01')
        result=self.action('chief',case,'qualify',indicator='contract_failure',evidence_ids=evidence,deadline='2027-01-01')
        self.assertEqual(result['handoffs'][-1]['target'],'kk_gd')
        self.assertEqual(result['handoffs'][-1]['state'],'ready')
        self.assertIsNone(result['handoffs'][-1]['sent_at'])
        self.assertEqual(result['priority_type'],'internal')
        self.action('chief',result,'qualify',409,indicator='contract_failure',evidence_ids=evidence,deadline='2027-01-01')

if __name__=='__main__':unittest.main()
