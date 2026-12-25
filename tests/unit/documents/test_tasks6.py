import datetime,json,tempfile,unittest,time,os
from pathlib import Path
from unittest.mock import patch
import app,portal,organization,access,authority_r
try:import tasks6
except ImportError:tasks6=None

class Tasks6Test(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(tasks6,'business tasks backend missing')
        mode=patch.dict(os.environ,{'GUILD_PART06':'1'});mode.start();self.addCleanup(mode.stop)
        self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'test.sqlite'
        self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
        access.init();tasks6.init();authority_r.init()
        for login,role in [('pres','president'),('uit','uit'),('creator','apu'),('exec','kau'),('reviewer','kau'),('next','apu'),('outside','kau'),('member','member')]:portal.add_user(login,role,'synthetic-password-'+login)
        self.u={l:{'login':l,'role':r} for l,r in [('pres','president'),('uit','uit'),('creator','apu'),('exec','kau'),('reviewer','kau'),('next','apu'),('outside','kau'),('member','member')]}
        with app.connect() as c:
            self.a=organization.seed(c,'PRIVATE-ALPHA',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Учебный источник'})
            self.b=organization.seed(c,'PRIVATE-BETA',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Учебный источник'})
            c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('member',self.a))
            self.appointments={}
            for login,id in [('creator',self.a),('exec',self.a),('reviewer',self.a),('next',self.a),('outside',self.b),('member',self.a)]:
                self.appointments[login]=access.seed_assignment(c,login,self.u[login]['role'],'organization',id,approve=login=='reviewer')
            for login in ('pres','uit'):access.seed_assignment(c,login,self.u[login]['role'],'global',None)
            authority_r.seed(c,'creator','apu','tasks_issue','organization',self.a)
            authority_r.seed(c,'pres','president','tasks_issue','organization',self.a)
            authority_r.seed(c,'pres','president','tasks_issue','process','uit')
            authority_r.seed(c,'uit','uit','tasks_issue','process','uit')
        # Document dependency seam: actual scope policy in tests; final integration tests use real docs.
        self.doc=1;self.other=2;self.tech=3
        def context(c,u,doc_id,candidate=False):
            if doc_id not in (1,2,3) or not access.has_role(c,u):return None
            org=self.a if doc_id==1 else self.b
            if doc_id==3:return {'id':doc_id,'state':'registered','service':'uit','kind':'internal','version':1,'technical':True} if u['role'] in ('president','uit') else None
            return {'id':doc_id,'state':'registered','service':'apu','kind':'internal','version':1,'technical':False,'links':[{'registry':1,'entry_id':org}]} if access.covers(c,u,1,org) else None
        self.context=context;self.p=patch.object(tasks6,'doc_context',side_effect=context);self.p.start();self.addCleanup(self.p.stop)
    def call(self,who,path,data=None,q=None,status=200):
        with app.connect() as c:
            code,result=tasks6.get(c,self.u[who],path,q or {}) if data is None else tasks6.post(c,self.u[who],path,data)
        self.assertEqual(code,status,result);return result
    def today(self,d=0):return (datetime.datetime.now(datetime.timezone.utc).date()+datetime.timedelta(days=d)).isoformat()
    def create(self,who='creator',executor='exec',controller='reviewer',doc=None,deadline=None,status=201,**kw):
        data={'doc_id':self.doc if doc is None else doc,'executor':self.u[executor],'coexecutors':[],'controller':self.u[controller],'deadline':deadline or self.today(4),'description':'SECRET-RESULT-DESCRIPTION','reason':'Учебное основание'}|kw
        return self.call(who,'/api/tasks6',data,status=status)
    def action(self,who,t,action,status=200,**kw):return self.call(who,f'/api/tasks6/{t["id"]}/action',{'action':action,'version':t['version'],'reason':'Учебная операция'}|kw,status=status)
    def tasks(self,who,q=None):return self.call(who,'/api/tasks6',q=q)['items']
    def notices(self,who):return self.call(who,'/api/notifications6')
    def test_read_permission_is_not_issue_authority(self):
        # next is an active APU participant with the same readable organization,
        # but has not received a procedural issuance authority.
        opts=self.call('next','/api/tasks6/candidates',q={'doc':[str(self.doc)]})
        self.assertFalse(opts['can_create'])
        self.create(who='next',status=403)
    def test_issue_candidate_matches_specialized_governance_route(self):
        # Документ исполнения решения принадлежит профильному реестру, не общей форме.
        q={'doc':[str(self.doc)]}
        self.assertTrue(self.call('creator','/api/tasks6/candidates',q=q)['can_create'])
        with patch.dict(os.environ,{'GUILD_PART12':'1'}), patch('governance12_execution.is_anchor',return_value=True):
            self.assertFalse(self.call('creator','/api/tasks6/candidates',q=q)['can_create'])
            self.create(status=403)
        self.assertFalse(self.tasks('creator'))
    def test_direct_routes_fail_closed_in_old_mode(self):
        with patch.dict(os.environ,{'GUILD_PART06':'0'}):
            self.call('creator','/api/tasks6',status=403);self.create(status=403);self.call('creator','/api/notifications6',status=403)
    def test_dual_role_same_person_cannot_issue_to_self(self):
        with app.connect() as c:access.seed_assignment(c,'creator','kau','organization',self.a)
        d={'doc_id':self.doc,'executor':{'login':'creator','role':'kau'},'coexecutors':[],'controller':self.u['reviewer'],'deadline':self.today(4),'description':'Учебное поручение','reason':'Учебное основание'}
        self.call('creator','/api/tasks6',d,status=403)
    def test_scoped_create_and_hidden_reads(self):
        self.create(executor='outside',status=403);self.create(executor='creator',status=403);self.create(controller='exec',status=403);self.create(who='member',status=403);self.create(who='uit',status=403)
        t=self.create();self.assertEqual(t['state'],'issued');self.assertEqual(t['version'],1);self.assertEqual(t['executor'],self.u['exec'])
        self.assertEqual(len(self.tasks('exec')),1);self.assertEqual(len(self.tasks('pres')),1);self.assertFalse(self.tasks('outside'));self.assertFalse(self.tasks('member'))
        self.call('outside',f'/api/tasks6/{t["id"]}',status=404);self.call('member',f'/api/tasks6/{t["id"]}',status=404)
        self.assertNotIn('SECRET',json.dumps(self.tasks('uit'),ensure_ascii=False));self.assertFalse(self.tasks('uit')[0]['capabilities'])
        self.assertFalse(self.tasks('uit',{'q':['SECRET']}));self.assertEqual(self.tasks('creator',{'doc':[str(self.doc)]})[0]['id'],t['id'])
        self.call('outside','/api/tasks6',q={'doc':[str(self.doc)]},status=404)
        opts=self.call('creator','/api/tasks6/candidates',q={'doc':[str(self.doc)]});self.assertTrue(opts['can_create']);self.assertIn(self.u['exec'],opts['items']);self.assertNotIn(self.u['outside'],opts['items']);self.assertNotIn(self.u['member'],opts['items'])
    def test_waiting_initiator_not_counted_as_action(self):
        t=self.create();self.assertFalse(t['action_required']);self.assertFalse(self.tasks('creator',{'filter':['action']}));self.assertTrue(self.tasks('exec',{'filter':['action']})[0]['action_required'])
        a=self.action('exec',t,'accept');b=self.action('exec',a,'start');r=self.action('exec',b,'report',report='Учебный результат',evidence='Документ')
        self.assertTrue(self.tasks('creator',{'filter':['action']})[0]['action_required']);self.assertFalse(self.tasks('exec',{'filter':['action']}))
    def test_workflow_independence_version_and_open(self):
        t=self.create();self.action('exec',t,'start',409);self.action('creator',t,'accept',403)
        a=self.action('exec',t,'accept');self.assertEqual(a['state'],'accepted');self.action('exec',t,'start',409)
        b=self.action('exec',a,'start');self.assertEqual(b['state'],'in_progress');self.action('exec',b,'report',400,report='result',evidence=' ')
        r=self.action('exec',b,'report',report='Учебный результат',evidence='Учебное доказательство');self.assertEqual(r['state'],'reported')
        self.action('exec',r,'close',403);self.action('reviewer',r,'close',403);self.action('pres',r,'close',403)
        ret=self.action('creator',r,'return');self.assertEqual(ret['state'],'returned');self.assertEqual(ret['deadline'],t['deadline']);self.assertEqual(ret['report'],'Учебный результат')
        with app.connect() as c:self.assertTrue(tasks6.has_open(c,self.doc))
        again=self.action('exec',ret,'report',report='Исправленный результат',evidence='Новое доказательство');done=self.action('creator',again,'close');self.assertEqual(done['state'],'closed')
        with app.connect() as c:self.assertFalse(tasks6.has_open(c,self.doc))
        self.action('creator',done,'close',409)
    def test_task_only_executor_can_find_transfer_candidates_but_cannot_issue(self):
        t=self.create()
        original=self.context
        def no_document(c,u,id,candidate=False):
            if u['login']=='exec' and not candidate:return None
            return original(c,u,id,candidate)
        self.p.stop();p=patch.object(tasks6,'doc_context',side_effect=no_document);p.start();self.addCleanup(p.stop)
        r=self.call('exec','/api/tasks6/candidates',q={'doc':[str(self.doc)]});self.assertFalse(r['can_create']);self.assertIn(self.u['next'],r['items']);self.assertNotIn(self.u['outside'],r['items'])
        self.create(who='exec',executor='next',status=404)
        self.action('exec',t,'transfer',to=self.u['next'])
    def test_transfer_requires_accept_and_preserves_deadline(self):
        t=self.create();self.action('exec',t,'transfer',403,to=self.u['outside']);self.action('exec',t,'transfer',403,to=self.u['creator'])
        pending=self.action('creator',t,'transfer',to=self.u['next']);self.assertEqual(pending['executor'],self.u['exec']);self.assertEqual(pending['pending_transfer']['to'],self.u['next'])
        self.action('exec',pending,'accept',409);self.action('exec',pending,'accept_transfer',403)
        accepted=self.action('next',pending,'accept_transfer');self.assertEqual(accepted['executor'],self.u['next']);self.assertEqual(accepted['deadline'],t['deadline']);self.assertIsNone(accepted['pending_transfer']);self.assertEqual(accepted['state'],'accepted')
        self.call('exec',f'/api/tasks6/{t["id"]}',status=404);self.assertFalse(self.tasks('exec'));self.assertEqual(len([h for h in accepted['history'] if h['action']=='accept_transfer']),1)
    def test_notifications_dedup_read_and_overdue_controller(self):
        t=self.create(deadline=self.today(2));n=self.notices('exec');self.assertGreaterEqual(n['unread'],2);self.assertEqual(n,self.notices('exec'))
        mid=n['items'][0]['id'];self.call('outside',f'/api/notifications6/{mid}/read',{},status=404);self.call('exec',f'/api/notifications6/{mid}/read',{});n2=self.notices('exec');self.assertEqual(n2['unread'],n['unread']-1);self.assertEqual(n2,self.notices('exec'))
        overdue=self.create(deadline=self.today(-1));n=self.notices('reviewer');self.assertTrue(any(x.get('task_id')==overdue['id'] and x['event']=='overdue' for x in n['items']));self.assertEqual(n,self.notices('reviewer'));self.assertTrue(any(x.get('task_id')==overdue['id'] and x['event']=='overdue' for x in self.notices('exec')['items']))
        self.assertEqual(self.tasks('exec',{'filter':['overdue']})[0]['id'],overdue['id'])
        self.assertEqual(self.call('reviewer',f'/api/tasks6/{overdue["id"]}')['state'],'issued')
    def test_notification_refresh_crosses_due_window_without_duplicate(self):
        task=self.create(deadline=self.today(5))
        events=lambda who: {x['event'] for x in self.notices(who)['items'] if x.get('task_id')==task['id']}
        self.assertNotIn('due-soon',events('exec'))
        origin=tasks6.today()
        with patch.object(tasks6,'today',return_value=origin+datetime.timedelta(days=2)):
            self.assertIn('due-soon',events('exec'))
            first=self.notices('exec')
            self.assertEqual(first,self.notices('exec'))
            self.assertNotIn('overdue',events('reviewer'))
        with patch.object(tasks6,'today',return_value=origin+datetime.timedelta(days=6)):
            self.assertIn('overdue',events('exec'))
            self.assertIn('overdue',events('reviewer'))
            self.assertEqual(self.notices('reviewer'),self.notices('reviewer'))
    def test_revocation_and_role_switch_hide_task_and_notice(self):
        t=self.create();n=self.notices('exec');self.assertTrue(n['unread']);mid=n['items'][0]['id']
        with app.connect() as c:
            access.seed_assignment(c,'exec','apu','organization',self.b);portal.SESSIONS['t']=('exec',time.monotonic()+3600,'kau');new=access.switch(c,'t','apu')['token'];self.assertIsNone(access.resolve(c,'t'));self.assertEqual(access.resolve(c,new)['role'],'apu')
        self.u['exec']['role']='apu';self.assertFalse(self.tasks('exec'));self.assertFalse(self.notices('exec')['items']);self.call('exec',f'/api/notifications6/{mid}/read',{},status=404)
        self.u['exec']['role']='kau'
        with app.connect() as c:c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.appointments['exec']))
        self.call('exec','/api/tasks6',status=403);self.call('exec','/api/notifications6',status=403)
        pending=self.action('creator',t,'transfer',to=self.u['next']);self.action('next',pending,'accept_transfer')
    def test_revoked_target_with_same_role_still_active_and_transfer_decline_response(self):
        t=self.create();pending=self.action('creator',t,'transfer',to=self.u['next']);declined=self.action('next',pending,'decline_transfer')
        self.assertNotIn('description',declined);self.assertEqual(declined['state'],'issued')
        self.call('next',f'/api/tasks6/{t["id"]}',status=404)
        n=self.notices('exec');self.assertTrue(n['unread']);mid=n['items'][0]['id']
        with app.connect() as c:
            access.seed_assignment(c,'exec','kau','organization',self.b);c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.appointments['exec']))
            self.assertTrue(access.has_role(c,self.u['exec']))
        self.assertFalse(self.tasks('exec'));self.call('exec',f'/api/tasks6/{t["id"]}',status=404);self.assertFalse(self.notices('exec')['items']);self.call('exec',f'/api/notifications6/{mid}/read',{},status=404)
    def test_transfer_proposer_loses_scope_blocks_acceptance(self):
        t=self.create();pending=self.action('creator',t,'transfer',to=self.u['next'])
        with app.connect() as c:c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.appointments['creator']))
        current=self.call('next',f'/api/tasks6/{t["id"]}');self.assertNotIn('accept_transfer',current['capabilities']);self.assertIn('decline_transfer',current['capabilities'])
        self.action('next',pending,'accept_transfer',403);self.action('next',pending,'decline_transfer')
    def test_expired_transfer_candidate_no_accept(self):
        t=self.create();pending=self.action('creator',t,'transfer',to=self.u['next'])
        with app.connect() as c:c.execute('UPDATE access_appointments SET end=? WHERE id=?',(access.now(),self.appointments['next']))
        self.action('next',pending,'accept_transfer',403)
        self.assertIsNone(self.action('creator',pending,'cancel_transfer')['pending_transfer'])
    def test_document_event_idempotence_and_scope(self):
        with app.connect() as c:
            for _ in range(2):tasks6.emit_doc(c,self.doc,'registered',[self.u['exec'],self.u['outside'],self.u['member']])
        e=self.notices('exec');self.assertEqual(len(e['items']),1);self.assertEqual(e['items'][0]['event'],'registered');self.assertFalse(self.notices('outside')['items']);self.assertEqual(len(self.notices('member')['items']),1)
    def test_real_document_assignment_does_not_grant_document_and_events_are_safe(self):
        import documents6
        self.p.stop();documents6.init()
        with app.connect() as c:
            code,doc=documents6.post(c,self.u['member'],'/api/documents6',{'kind':'incoming','template':'appeal','service':'apu','title':'PRIVATE-DOC-TITLE','body':'PRIVATE-APPEAL-BODY','deadline':self.today(10),'links':[{'registry':1,'entry_id':self.a}]});self.assertEqual(code,201,doc)
            code,doc=documents6.post(c,self.u['creator'],f'/api/documents6/{doc["id"]}/action',{'action':'register','version':doc['version'],'reason':'Учебное основание'});self.assertEqual(code,200,doc)
        # KAU is scoped to the org but not a participant in an APU document. An explicit task does not unlock the original.
        t=self.create(doc=doc['id']);self.assertEqual(t['doc_id'],doc['id'])
        with app.connect() as c:self.assertEqual(documents6.get(c,self.u['exec'],f'/api/documents6/{doc["id"]}',{})[0],404)
        self.assertEqual(self.tasks('exec')[0]['id'],t['id']);self.assertEqual(self.tasks('exec',{'doc':[str(doc['id'])]})[0]['id'],t['id']);self.assertFalse(self.call('exec','/api/tasks6/candidates',q={'doc':[str(doc['id'])]})['can_create'])
        self.assertNotIn('PRIVATE-DOC-TITLE',json.dumps(self.notices('exec'),ensure_ascii=False));self.assertNotIn('PRIVATE-APPEAL-BODY',json.dumps(self.notices('member'),ensure_ascii=False));self.assertFalse(self.notices('outside')['items'])
        self.assertNotIn('SECRET-RESULT-DESCRIPTION',json.dumps(self.tasks('uit'),ensure_ascii=False));self.assertFalse(self.tasks('member'))
        # The President is a distinct initiator/controller, not a document approver override.
        pt=self.create(who='pres',controller='pres',doc=doc['id']);pa=self.action('exec',pt,'accept');pb=self.action('exec',pa,'start');pr=self.action('exec',pb,'report',report='Учебный результат',evidence='Учебное доказательство');self.action('pres',pr,'close')
        review={'login':'reviewer','role':'apu'}
        with app.connect() as c:
            access.seed_assignment(c,'reviewer','apu','organization',self.a);access.seed_assignment(c,'next','apu','organization',self.a,approve=True)
            authority_r.seed(c,'next','apu','documents_approve','organization',self.a)
        def docact(u,d,a,x=None,status=200):
            with app.connect() as c:code,result=documents6.post(c,u,f'/api/documents6/{d["id"]}/action',{'action':a,'version':d['version'],'reason':'Учебное основание'}|(x or {}))
            self.assertEqual(code,status,result);return result
        doc=docact(self.u['creator'],doc,'resolve',{'executor':self.u['creator'],'coexecutors':[],'reviewers':[review],'approver':self.u['next'],'controller':review,'deadline':self.today(10),'resolution':'Учебная резолюция'})
        for step,x in [('receive',None),('revise',{'title':'Учебный ответ','body':'Учебный текст'}),('submit',None)]:doc=docact(self.u['creator'],doc,step,x)
        doc=docact(review,doc,'review');doc=docact(self.u['next'],doc,'approve')
        for step,x in [('queue',None),('simulate',{'step':'transmit'}),('simulate',{'step':'deliver'}),('execute',{'result':'Учебный результат','evidence':'Учебный документ'})]:doc=docact(self.u['creator'],doc,step,x)
        archive={'case_index':'УЧ-1','retain_until':self.today(365)}
        docact(self.u['creator'],doc,'archive',archive,status=409)
        a=self.action('exec',t,'accept');b=self.action('exec',a,'start');r=self.action('exec',b,'report',report='Учебный результат',evidence='Учебное доказательство');self.action('creator',r,'close')
        with app.connect() as c:self.assertFalse(tasks6.has_open(c,doc['id']))
        self.assertEqual(docact(self.u['creator'],doc,'archive',archive)['state'],'archived')
    def test_technical_task_is_not_business_permission(self):
        portal.add_user('other-uit','uit','synthetic-password-other-uit');self.u['other-uit']={'login':'other-uit','role':'uit'}
        with app.connect() as c:access.seed_assignment(c,'other-uit','uit','global',None)
        t=self.create(who='pres',executor='uit',controller='pres',doc=self.tech)
        self.assertEqual(t['state'],'issued');self.assertEqual(self.tasks('uit')[0]['description'],'SECRET-RESULT-DESCRIPTION');self.assertFalse(self.tasks('exec'));self.assertFalse(self.tasks('other-uit'))
        self.call('other-uit',f'/api/tasks6/{t["id"]}',status=404)
    def test_real_technical_document_uit_can_issue_to_another_uit(self):
        import documents6
        self.p.stop();documents6.init()
        for login in ('uit2','uit3'):
            portal.add_user(login,'uit','synthetic-password-'+login);self.u[login]={'login':login,'role':'uit'}
            with app.connect() as c:access.seed_assignment(c,login,'uit','global',None)
        self.assertFalse(self.call('uit','/api/tasks6')['can_create'])
        with app.connect() as c:
            code,doc=documents6.post(c,self.u['uit'],'/api/documents6',{'kind':'internal','template':'technical','service':'uit','title':'Учебный технический документ','body':'Технический контур; деловые сведения не используются.','deadline':self.today(10),'links':[]});self.assertEqual(code,201,doc)
            code,doc=documents6.post(c,self.u['uit'],f'/api/documents6/{doc["id"]}/action',{'action':'register','version':doc['version'],'reason':'Учебное основание'});self.assertEqual(code,200,doc)
        self.assertTrue(self.call('uit','/api/tasks6')['can_create']);self.assertFalse(self.call('uit3','/api/tasks6')['can_create'])
        self.assertIn(self.u['uit2'],self.call('uit','/api/tasks6/candidates',q={'doc':[str(doc['id'])]})['items'])
        t=self.create(who='uit',executor='uit2',controller='uit',doc=doc['id']);self.assertTrue(t['technical']);self.assertFalse(self.tasks('uit3'));self.call('uit3',f'/api/tasks6/{t["id"]}',status=404)
        a=self.action('uit2',t,'accept');b=self.action('uit2',a,'start');r=self.action('uit2',b,'report',report='Учебный технический результат',evidence='Учебная фиксация');self.assertEqual(self.action('uit',r,'close')['state'],'closed')
