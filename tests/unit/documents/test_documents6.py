import base64,datetime,hashlib,io,json,os,tempfile,unittest,zipfile
from pathlib import Path
import app,portal,organization as org,contracts,access,authority_r
try:import documents6 as doc
except ImportError:doc=None

class Documents6Test(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(doc,'documents6 backend missing');self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'synthetic.sqlite';self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old)
        self.env={k:os.environ.get(k) for k in ('GUILD_PART04','GUILD_PART05','GUILD_PART06')};self.addCleanup(self.restore_env)
        for k in self.env:os.environ.pop(k,None)
        access.init();doc.init();authority_r.init()
        for login,role in [('m1','member'),('m2','member'),('apu','apu'),('reviewer','apu'),('approver','apu'),('foreign','apu'),('kau','kau'),('pres','president'),('uit','uit')]:portal.add_user(login,role,'synthetic-password-'+login)
        with app.connect() as c:
            self.a=org.seed(c,'Учебная Альфа',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено'});self.b=org.seed(c,'Учебная Бета',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('m1',self.a),('m2',self.b)])
            for login,id in [('m1',self.a),('m2',self.b),('apu',self.a),('reviewer',self.a),('approver',self.a),('foreign',self.b),('kau',self.a)]:org.grant_scope(c,login,id)
            access.seed_from_legacy(c);self.approval=access.seed_assignment(c,'approver','apu','organization',self.a,approve=True)
            authority_r.seed(c,'approver','apu','documents_approve','organization',self.a)
            authority_r.seed(c,'pres','president','tasks_issue','organization',self.a)
            authority_r.seed(c,'apu','apu','tasks_issue','organization',self.a)
            authority_r.seed(c,'reviewer','apu','regulated_execute','organization',self.a)
        os.environ['GUILD_PART04']='1';os.environ['GUILD_PART06']='1'
        self.roles={'m1':'member','m2':'member','apu':'apu','reviewer':'apu','approver':'apu','foreign':'apu','kau':'kau','pres':'president','uit':'uit'}
        self.due=(datetime.date.today()+datetime.timedelta(days=9)).isoformat()
        try:import tasks6;tasks6.init()
        except ImportError:pass
    def restore_env(self):
        for k,v in self.env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
    def actor(self,login):return {'login':login,'role':self.roles[login]}
    def call(self,login,path='',d=None,q=None):
        with app.connect() as c:
            return doc.get(c,self.actor(login),'/api/documents6'+path,q or {}) if d is None else doc.post(c,self.actor(login),'/api/documents6'+path,d)
    def ok(self,login,path='',d=None,q=None,status=200):
        code,result=self.call(login,path,d,q)[:2];self.assertEqual(code,status,result);return result
    def make(self,login='m1',id=None,title='Учебное обращение',body='Изначальный текст'):
        return self.ok(login,'',{'kind':'incoming','template':'appeal','service':'apu','title':title,'body':body,'deadline':self.due,'links':[{'registry':1,'entry_id':id or self.a}]},status=201)
    def act(self,login,r,action,data=None,status=200):return self.ok(login,f'/{r["id"]}/action',{'action':action,'version':r['version'],'reason':'Учебное основание'}|(data or {}),status=status)
    def attach(self,login,r,name='file.txt',body=b'TEXT-PROOF',vis='member',mime='text/plain',status=200):return self.ok(login,f'/{r["id"]}/files',{'version':r['version'],'name':name,'mime':mime,'content_b64':base64.b64encode(body).decode(),'reason':'Учебное доказательство','visibility':vis},status=status)
    def resolve(self,r,approver='approver'):
        return self.act('apu',r,'resolve',{'executor':self.actor('apu'),'coexecutors':[],'reviewers':[self.actor('reviewer')],'approver':self.actor(approver),'controller':self.actor('reviewer'),'deadline':self.due,'resolution':'PRIVATE-RESOLUTION'})
    def to_review(self):
        d=self.make();d=self.attach('m1',d);d=self.act('apu',d,'register');d=self.resolve(d);d=self.act('apu',d,'receive');d=self.act('apu',d,'revise',{'title':'Проект ответа','body':'PRIVATE-DRAFT'});d=self.attach('apu',d,'internal.txt',b'PRIVATE-ATTACHMENT','internal');d=self.act('apu',d,'submit');return d
    def test_part12_document_list_batches_anchor_checks(self):
        import governance12_execution as g12
        from unittest.mock import patch
        first=self.make()
        with app.connect() as c:
            g12.init_schema(c)
            c.execute("INSERT INTO governance12_task_drafts(decision_id,decision_version,decision_sha256,point_id,organ,kind,title,body,point_sha256,doc_id,created,updated) VALUES(1,1,'synthetic',1,'council','instruction','Test','Test','synthetic',?,?,?)",(first['id'],org.now(),org.now()))
        def measure():
            with patch.dict(os.environ,{'GUILD_PART12':'1'}):
                with app.connect() as c:
                    trace=[];c.set_trace_callback(trace.append)
                    status,res=doc.get(c,self.actor('apu'),doc.BASE,{})
                    c.set_trace_callback(None);self.assertEqual(status,200,res)
                    return res,len(trace)
        before,before_n=measure();self.assertFalse(before['items'][0]['capabilities']['register'])
        for n in range(25):self.make(title='Учебный документ '+str(n))
        after,after_n=measure();self.assertEqual(after['total'],26)
        self.assertLessEqual(after_n,before_n+4,(before_n,after_n))
        self.assertFalse(next(x for x in after['items'] if x['id']==first['id'])['capabilities']['register'])
        self.assertTrue(all(x['capabilities']['register'] for x in after['items'] if x['id']!=first['id']))
    def test_many_member_attachments_reuse_visible_versions_and_proofs(self):
        d=self.make();d=self.attach('m1',d,'first.txt',b'MARK-FIRST');doc_id=d['id']
        def measure(path,q=None):
            with app.connect() as c:
                trace=[];c.set_trace_callback(trace.append)
                result=doc.get(c,self.actor('m1'),'/api/documents6'+path,q or {})
                c.set_trace_callback(None)
                return result,len(trace)
        before,before_n=measure(f'/{doc_id}');self.assertEqual(before[0],200)
        before_export,export_n=measure(f'/{doc_id}/export');self.assertEqual(before_export[0],200)
        before_search,search_n=measure('',{'q':['MARK-FIRST']});self.assertEqual(before_search[1]['total'],1)
        for n in range(12):d=self.attach('m1',d,f'file-{n}.txt',f'MARK-{n}'.encode())
        after,after_n=measure(f'/{doc_id}');self.assertEqual(after[0],200)
        self.assertEqual(len(after[1]['attachments']),13)
        self.assertLessEqual(after_n,before_n+2,(before_n,after_n))
        after_export,after_export_n=measure(f'/{doc_id}/export');self.assertEqual(after_export[0],200)
        self.assertLessEqual(after_export_n,export_n+2,(export_n,after_export_n))
        with zipfile.ZipFile(io.BytesIO(after_export[1])) as z:
            self.assertEqual(len([x for x in z.namelist() if x.startswith('attachments/')]),13)
        after_search,after_search_n=measure('',{'q':['MARK-11']});self.assertEqual(after_search[1]['total'],1)
        self.assertLessEqual(after_search_n,search_n+2,(search_n,after_search_n))
    def test_member_outgoing_response_does_not_expose_staff_deadline(self):
        d=self.ok('apu','',{'kind':'outgoing','template':'reply','service':'apu','title':'Ответ','body':'Внутренний проект','deadline':self.due,'links':[{'registry':1,'entry_id':self.a}],'recipient':self.actor('m1')},status=201)
        id=d['id'];self.assertEqual(self.call('m1',f'/{id}')[0],404)
        d=self.act('apu',d,'register');d=self.resolve(d);d=self.act('apu',d,'receive');d=self.act('apu',d,'revise',{'title':'Учебный ответ','body':'Разрешённый ответ'});d=self.act('apu',d,'submit');d=self.act('reviewer',d,'review');d=self.act('approver',d,'approve')
        m=self.ok('m1',f'/{id}');self.assertIsNone(m['deadline']);self.assertNotIn(self.due,json.dumps(m,ensure_ascii=False));self.assertIn('Разрешённый ответ',json.dumps(m,ensure_ascii=False))
    def test_reviewer_and_approver_independent_across_roles(self):
        with app.connect() as c:
            access.seed_assignment(c,'reviewer','apu','organization',self.a,approve=True)
            access.seed_assignment(c,'reviewer','kau','organization',self.a)
        d=self.make();d=self.act('apu',d,'register');payload={'executor':self.actor('apu'),'coexecutors':[],'reviewers':[{'login':'reviewer','role':'kau'}],'approver':self.actor('reviewer'),'controller':self.actor('reviewer'),'deadline':self.due,'resolution':'Учебная резолюция'}
        self.act('apu',d,'resolve',payload,status=403)
        self.assertEqual(self.ok('apu',f'/{d["id"]}')['version'],d['version'])
    def test_scoped_original_and_technical_no_hidden_search(self):
        a=self.make();b=self.make('m2',self.b,'Учебная чужая','PRIVATE-BETA-DOC')
        self.assertEqual(self.call('m1',f'/{b["id"]}')[0],404);self.assertEqual(self.call('apu',f'/{b["id"]}')[0],404)
        self.assertEqual(self.ok('kau')['total'],0);self.assertEqual(self.ok('pres')['total'],2)
        self.assertEqual(self.ok('uit',q={'q':['Учебное обращение']})['total'],0)
        t=self.ok('uit',f'/{a["id"]}');self.assertNotIn('Учебное обращение',json.dumps(t,ensure_ascii=False));self.assertNotIn('Изначальный текст',json.dumps(t,ensure_ascii=False));self.assertFalse(t.get('attachments'))
        self.assertEqual(self.ok('m1',q={'q':['PRIVATE-BETA-DOC']})['total'],0)
        self.assertEqual(self.call('m1','',{'kind':'incoming','template':'appeal','service':'apu','title':'Чужая','body':'X','deadline':self.due,'links':[{'registry':1,'entry_id':self.b}]})[0],404)
    def test_review_return_independent_approval_and_member_visibility(self):
        d=self.to_review();id=d['id'];member=self.ok('m1',f'/{id}');self.assertNotIn('PRIVATE-DRAFT',json.dumps(member,ensure_ascii=False));self.assertNotIn('PRIVATE-RESOLUTION',json.dumps(member,ensure_ascii=False));self.assertEqual(self.ok('m1',q={'q':['PRIVATE-ATTACHMENT']})['total'],0)
        fid=d['attachments'][-1]['id'];self.assertEqual(self.call('m1',f'/{id}/files/{fid}')[0],404)
        d=self.act('reviewer',d,'return');self.assertEqual(d['state'],'returned');self.assertEqual(d['deadline'],self.due)
        d=self.act('apu',d,'revise',{'title':'Ответ','body':'Утверждаемый учебный ответ'});d=self.attach('apu',d,'answer.txt',b'APPROVED-FILE','member');d=self.act('apu',d,'submit');d=self.act('reviewer',d,'review')
        self.act('apu',d,'approve',status=403);d=self.act('approver',d,'approve');self.assertEqual(d['state'],'approved');self.assertEqual(d['versions'][-1]['state'],'approved');self.assertEqual(self.ok('m1',q={'q':['Утверждаемый учебный ответ']})['total'],1)
        member=self.ok('m1',f'/{id}');self.assertIn('Утверждаемый учебный ответ',json.dumps(member,ensure_ascii=False));self.assertNotIn('PRIVATE-DRAFT',json.dumps(member,ensure_ascii=False));self.assertNotIn('PRIVATE-RESOLUTION',json.dumps(member,ensure_ascii=False));self.assertNotIn('internal.txt',json.dumps(member,ensure_ascii=False))
        self.assertEqual(self.ok('m1',q={'q':['APPROVED-FILE']})['total'],1)
        self.assertEqual(self.call('m1',f'/{id}/files/{d["attachments"][-1]["id"]}')[1],b'APPROVED-FILE')
        old_hash=d['versions'][-1]['sha256'];d=self.act('apu',d,'amend',{'title':'Исправление','body':'PRIVATE-NEW'});self.assertEqual(d['versions'][-2]['sha256'],old_hash);self.assertNotIn('PRIVATE-NEW',json.dumps(self.ok('m1',f'/{id}'),ensure_ascii=False))
    def test_member_original_attachment_sealed_after_registration(self):
        d=self.make();d=self.attach('m1',d,'member-original.txt',b'MEMBER-ORIGINAL');d=self.act('apu',d,'register');d=self.resolve(d);d=self.act('apu',d,'receive');version=d['version'];id=d['id']
        self.attach('apu',d,'injected.txt',b'HIDDEN-INJECTION','member',status=403)
        self.assertEqual(self.ok('apu',f'/{id}')['version'],version);self.assertEqual([x['name'] for x in self.ok('m1',f'/{id}')['attachments']],['member-original.txt'])
        d=self.act('apu',d,'revise',{'title':'Ответ','body':'Учебный ответ'});d=self.attach('apu',d,'answer.txt',b'APPROVED-PROOF','member')
        self.assertEqual([x['name'] for x in self.ok('m1',f'/{id}')['attachments']],['member-original.txt']);self.assertEqual(self.ok('m1',q={'q':['APPROVED-PROOF']})['total'],0)
        d=self.act('apu',d,'submit');d=self.act('reviewer',d,'review');d=self.act('approver',d,'approve');self.assertEqual({x['name'] for x in self.ok('m1',f'/{id}')['attachments']},{'member-original.txt','answer.txt'})
    def test_version_registration_and_file_validation(self):
        d=self.make();v=d['version'];self.attach('m1',d,name='../bad.txt',status=400);self.attach('m1',d,name='bad.pdf',mime='application/pdf',status=400)
        d=self.attach('m1',d);self.act('apu',{'id':d['id'],'version':v},'register',status=409);d=self.act('apu',d,'register');self.assertTrue(d['number']);self.act('apu',d,'register',status=409)
        e=self.act('foreign',d,'resolve',{'executor':self.actor('foreign'),'coexecutors':[],'reviewers':[self.actor('foreign')],'approver':self.actor('foreign'),'controller':self.actor('foreign'),'deadline':self.due,'resolution':'X'},status=404)
        self.resolve(d,approver='apu') if False else None
        self.act('apu',d,'resolve',{'executor':self.actor('apu'),'coexecutors':[],'reviewers':[self.actor('reviewer')],'approver':self.actor('apu'),'controller':self.actor('reviewer'),'deadline':self.due,'resolution':'X'},status=403)
    def test_local_queue_export_and_member_archive_scope(self):
        d=self.to_review();d=self.act('reviewer',d,'review');d=self.act('approver',d,'approve');d=self.act('apu',d,'queue');self.assertEqual(d['queue']['state'],'created');d=self.act('apu',d,'simulate',{'step':'transmit'});self.assertEqual(d['queue']['state'],'transmitted');d=self.act('apu',d,'simulate',{'step':'deliver'});self.assertEqual(d['queue']['state'],'delivered')
        self.act('apu',d,'simulate',{'step':'deliver'},status=409);d=self.act('apu',d,'execute',{'result':'Учебный результат','evidence':'Учебное доказательство'});self.assertEqual(d['state'],'executed')
        data=self.call('m1',f'/{d["id"]}/export');self.assertEqual(data[0],200)
        with zipfile.ZipFile(io.BytesIO(data[1])) as z:
            self.assertNotIn('internal.txt',' '.join(z.namelist()));manifest=json.loads(z.read('inventory.json'));self.assertTrue(manifest['items']);self.assertTrue(all(hashlib.sha256(z.read(x['name'])).hexdigest()==x['sha256'] for x in manifest['items']));self.assertFalse(any(b'PRIVATE-RESOLUTION' in z.read(n) for n in z.namelist()))
        self.assertEqual(self.call('uit',f'/{d["id"]}/export')[0],403)
    def test_technical_internal_anchor_separate_from_business(self):
        data={'kind':'internal','template':'technical','service':'uit','title':'Учебный технический документ','body':'Технический контур; деловые сведения не используются.','deadline':self.due,'links':[]}
        self.ok('uit','',dict(data,links=[{'registry':1,'entry_id':self.a}]),status=403)
        self.ok('uit','',dict(data,body='PRIVATE-BUSINESS'),status=403)
        d=self.ok('uit','',data,status=201);self.assertNotIn('Технический контур',json.dumps(d,ensure_ascii=False));d=self.act('uit',d,'register');self.assertEqual(d['state'],'registered')
        self.act('uit',d,'approve',status=403);self.assertEqual(self.call('apu',f'/{d["id"]}')[0],404)
        with app.connect() as c:
            self.assertTrue(doc.task_context(c,self.actor('uit'),d['id'])['technical']);self.assertTrue(doc.task_candidate(c,self.actor('pres'),d['id'])['technical'])
    def test_approved_file_seal_and_archive_open_task(self):
        d=self.to_review();d=self.act('reviewer',d,'review');d=self.act('approver',d,'approve');id=d['id'];d=self.act('apu',d,'queue');d=self.act('apu',d,'simulate',{'step':'transmit'});d=self.act('apu',d,'simulate',{'step':'deliver'});d=self.act('apu',d,'execute',{'result':'Выполнено','evidence':'Учебный отчёт'})
        import tasks6
        with app.connect() as c:
            code,t=tasks6.post(c,self.actor('pres'),'/api/tasks6',{'doc_id':id,'executor':self.actor('reviewer'),'coexecutors':[],'controller':self.actor('apu'),'deadline':self.due,'description':'Поручение','reason':'Учебный контроль'});self.assertEqual(code,201,t)
        self.act('apu',d,'archive',{'case_index':'ДЕЛО-01','retain_until':'2030-01-01'},status=409)
        # Approved content hash itself could still match altered bytes if someone attempted to replace the digest; sealed inventory catches this.
        with app.connect() as c:
            f=c.execute('SELECT id FROM doc_files6 WHERE doc_id=? AND content_version=? LIMIT 1',(id,d['content_version'])).fetchone()
            if not f:
                c.execute("INSERT INTO doc_files6(doc_id,content_version,name,mime,size,sha256,visibility,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(id,d['content_version'],'tampered.txt','text/plain',3,hashlib.sha256(b'bad').hexdigest(),'member',b'bad',json.dumps(self.actor('apu')),org.now(),'Имитация нарушения'))
                f=c.execute('SELECT id FROM doc_files6 WHERE doc_id=? AND name=?',(id,'tampered.txt')).fetchone()
            else:c.execute('UPDATE doc_files6 SET content=?,size=?,sha256=? WHERE id=?',(b'bad',3,hashlib.sha256(b'bad').hexdigest(),f[0]))
        self.assertEqual(self.call('pres',f'/{id}/files/{f[0]}')[0],409)
    def test_expired_role_revokes_scope_and_part5_gate(self):
        d=self.make();self.assertEqual(self.ok('apu')['total'],1)
        with app.connect() as c:c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='apu'",(access.now(),))
        self.assertEqual(self.call('apu',f'/{d["id"]}')[0],403)
        os.environ.pop('GUILD_PART06',None);self.assertEqual(self.call('pres')[0],403)

    # Explicit role compliance checks run against the actual document workflow.
    def test_unlinked_approval_needs_process_not_org_grant(self):
        d=self.ok('apu','',{'kind':'internal','template':'act','service':'apu','title':'Учебный проект','body':'Учебный текст','deadline':self.due,'links':[]},status=201)
        d=self.act('apu',d,'register')
        self.act('apu',d,'resolve',{'executor':self.actor('apu'),'coexecutors':[],'reviewers':[self.actor('reviewer')],'approver':self.actor('approver'),'controller':self.actor('reviewer'),'deadline':self.due,'resolution':'Учебная резолюция'},status=403)
    def test_specialized_templates_not_generic(self):
        for template in ('council_protocol','cc_act','dk_decision','president_order','chief_accountant_certificate'):
            self.ok('apu','',{'kind':'internal','template':template,'service':'apu','title':'Проект','body':'Учебный текст','deadline':self.due,'links':[{'registry':1,'entry_id':self.a}]},status=403)

    def regulated_document(self):
        d=self.ok('apu','',{'kind':'internal','template':'act','service':'apu','title':'Учебный проект акта','body':'Учебный текст','deadline':self.due,'links':[{'registry':1,'entry_id':self.a}]},status=201)
        d=self.act('apu',d,'register');d=self.resolve(d);d=self.act('apu',d,'receive');d=self.act('apu',d,'revise',{'title':'Учебный проект акта','body':'Учебное доказательство'});d=self.attach('apu',d,'proof.txt',b'PROOF','internal');d=self.act('apu',d,'submit');d=self.act('reviewer',d,'review');d=self.act('approver',d,'approve');return d
    def test_regulated_execution_requires_sealed_proof_and_independent_controller(self):
        d=self.regulated_document();self.assertTrue(d['nonlegal']);self.assertTrue(d['regulated']);proof=d['proof_options'][0];claim={k:proof[k] for k in ('doc_id','content_version','file_id')}
        self.act('apu',d,'execute',{'result':'Учебный результат','evidence':'Текст'},status=400)
        self.act('apu',d,'execute',{'result':'Учебный результат','proof':claim|{'doc_id':d['id']+99}},status=404)
        self.act('apu',d,'execute',{'result':'Учебный результат','proof':claim|{'content_version':1}},status=409)
        d=self.act('apu',d,'execute',{'result':'Учебный результат','proof':claim});self.assertEqual(d['state'],'execution_review');self.assertEqual(d['execution_proof']['sha256'],proof['sha256'])
        self.act('apu',d,'confirm_execution',status=403)
        d=self.act('reviewer',d,'confirm_execution');self.assertEqual(d['state'],'executed')
    def test_regulated_task_requires_live_proof_and_controller(self):
        import tasks6
        d=self.regulated_document();proof=d['proof_options'][0];claim={k:proof[k] for k in ('doc_id','content_version','file_id')}
        def task(who,path,body,status=200):
            with app.connect() as c:code,result=tasks6.post(c,self.actor(who),path,body)
            self.assertEqual(code,status,result);return result
        t=task('pres','/api/tasks6',{'doc_id':d['id'],'executor':self.actor('apu'),'coexecutors':[],'controller':self.actor('reviewer'),'deadline':self.due,'description':'Учебно','reason':'Учебно'},201);self.assertTrue(t['regulated']);path=f'/api/tasks6/{t["id"]}/action'
        def step(who,t,a,status=200,**kw):return task(who,path,{'version':t['version'],'action':a,'reason':'Учебно',**kw},status)
        t=step('apu',t,'accept');t=step('apu',t,'start');step('apu',t,'report',400,report='Текст',evidence='Текст');step('apu',t,'report',404,report='Текст',proof=claim|{'file_id':9999})
        t=step('apu',t,'report',report='Учебный результат',proof=claim);step('pres',t,'close',403)
        with app.connect() as c:c.execute('UPDATE doc_files6 SET content=? WHERE id=?',(b'TAMPERED',claim['file_id']))
        step('reviewer',t,'close',409)
        with app.connect() as c:c.execute('UPDATE doc_files6 SET content=? WHERE id=?',(b'PROOF',claim['file_id']))
        t=step('reviewer',t,'close');self.assertEqual(t['state'],'closed')

if __name__=='__main__':unittest.main()
