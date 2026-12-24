import datetime,json,tempfile,time,unittest
from pathlib import Path
import app,portal,organization
try:import access as ac
except ImportError:ac=None

class AccessTest(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(ac,'access backend missing')
        self.temp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.temp.name)/'test.sqlite';self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old);self.addCleanup(portal.SESSIONS.clear)
        ac.init()
        for login,role in [('uit','uit'),('pres','president'),('dual','apu'),('kau','kau'),('apu2','apu'),('member','member')]:portal.add_user(login,role,'synthetic-password-'+login)
        with app.connect() as c:
            self.a=organization.seed(c,'PRIVATE-ALPHA',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Учебный источник'})
            self.b=organization.seed(c,'PRIVATE-BETA',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Учебный источник'})
            c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('member',self.a))
            for login,id in [('dual',self.a),('kau',self.a),('apu2',self.a),('member',self.a)]:organization.grant_scope(c,login,id)
            ac.seed_from_legacy(c);self.dual_b=ac.seed_assignment(c,'dual','kau','organization',self.b,approve=True)
            self.apu2=ac.seed_assignment(c,'apu2','apu','organization',self.a,approve=True)
            self.u={l:{'login':l,'role':r} for l,r in [('pres','president'),('uit','uit'),('dual','apu'),('kau','kau'),('apu2','apu'),('member','member')]}
    def calls(self,who,path,d=None):
        with app.connect() as c:return ac.get(c,self.u[who],'/api/access/'+path,{}) if d is None else ac.post(c,self.u[who],'/api/access/'+path,d)
    def ok(self,who,path,d=None,status=200):
        code,result=self.calls(who,path,d);self.assertEqual(code,status,result);return result
    def fields(self,login='kau',role='kau',kind='registry',id=4,approve=False):
        t=datetime.datetime.now(datetime.timezone.utc)
        return {'login':login,'role':role,'scope_kind':kind,'scope_id':id,'start':(t-datetime.timedelta(minutes=1)).isoformat(),'end':(t+datetime.timedelta(days=2)).isoformat(),'approve':approve,'reason':'Учебное основание'}
    def test_scoped_roles_and_switch_token(self):
        with app.connect() as c:
            self.assertEqual(set(ac.roles_for(c,'dual')),{'apu','kau'})
            self.assertTrue(ac.covers(c,self.u['dual'],1,self.a));self.assertFalse(ac.covers(c,self.u['dual'],1,self.b));self.assertFalse(ac.covers(c,self.u['dual'],4,org_id=self.b))
            self.assertTrue(ac.covers(c,{'login':'dual','role':'kau'},4,org_id=self.b));self.assertFalse(ac.covers(c,{'login':'dual','role':'kau'},4,org_id=self.a))
            portal.SESSIONS['old']=('dual',time.monotonic()+3600);self.assertEqual(ac.resolve(c,'old')['role'],'apu')
            n=ac.switch(c,'old','kau')['token'];self.assertNotEqual(n,'old');self.assertIsNone(ac.resolve(c,'old'));self.assertEqual(ac.resolve(c,n)['role'],'kau')
        self.ok('uit','revoke',{'id':self.dual_b,'reason':'Отзыв'})
        with app.connect() as c:
            self.assertIsNone(ac.resolve(c,n));self.assertEqual(ac.identity(c,n)['role'],'kau');self.assertIn('apu',ac.identity(c,n)['roles']);self.assertFalse(ac.identity(c,n)['active_role'])
    def test_wide_registry_preview_and_independent_approval(self):
        request=self.fields();preview=self.ok('uit','preview',request);self.assertTrue(preview['requires_approval']);self.assertNotIn('PRIVATE-ALPHA',json.dumps(preview))
        with app.connect() as c:self.assertFalse(ac.covers(c,self.u['kau'],4,org_id=self.b))
        r=self.ok('uit','grant',request);rid=r['id'];self.assertEqual(r['state'],'pending')
        self.ok('uit','registry/apply',{'id':rid,'reason':'Рано'},409);self.ok('uit','registry/review',{'id':rid,'action':'confirm','reason':'Нет права'},403)
        self.ok('pres','registry/review',{'id':rid,'action':'confirm','reason':'Учебное решение'})
        with app.connect() as c:self.assertFalse(ac.covers(c,self.u['kau'],4,org_id=self.b))
        self.ok('uit','registry/apply',{'id':rid,'reason':'Оформление'})
        with app.connect() as c:
            self.assertTrue(ac.covers(c,self.u['kau'],4,org_id=self.b));self.assertFalse(ac.covers(c,self.u['kau'],1,self.b));self.assertFalse(ac.covers(c,self.u['kau'],5,org_id=self.b));self.assertFalse(ac.covers(c,self.u['kau'],4,org_id=self.b,approve=True))
        self.ok('uit','registry/apply',{'id':rid,'reason':'Повтор'},409)
    def test_preview_actual_scope_fields_and_no_database_change(self):
        with app.connect() as c:
            rid=app.create(c,{'registry':5,'title':'SECRET-OBJECT','source':'Синтетика','data':{'address':'SECRET-ADDRESS'}})
            before=(c.execute('SELECT COUNT(*) FROM access_appointments').fetchone()[0],c.execute('SELECT COUNT(*) FROM access_registry_requests').fetchone()[0],c.execute('SELECT COUNT(*) FROM access_audit').fetchone()[0])
        p=self.ok('uit','preview',self.fields('apu2','apu','registry',5))
        self.assertEqual(p['operations'],['read']);self.assertIn('address',p['fields']);self.assertNotIn('director',p['fields']);self.assertEqual(p['technical_matches'],[{'reg':5,'kind':'object','id':rid}]);self.assertNotIn('SECRET-ADDRESS',json.dumps(p))
        with app.connect() as c:
            self.assertEqual(before,(c.execute('SELECT COUNT(*) FROM access_appointments').fetchone()[0],c.execute('SELECT COUNT(*) FROM access_registry_requests').fetchone()[0],c.execute('SELECT COUNT(*) FROM access_audit').fetchone()[0]))
    def test_registry_and_scope_do_not_combine_for_creation(self):
        with app.connect() as c:
            ac.seed_assignment(c,'kau','kau','registry',1);ac.seed_assignment(c,'kau','kau','registry',4,approve=True)
            self.assertTrue(ac.covers(c,self.u['kau'],1,self.b));self.assertTrue(ac.covers(c,self.u['kau'],4,org_id=self.b,approve=True));self.assertFalse(ac.can_create(c,self.u['kau'],4,self.b));self.assertTrue(ac.can_create(c,self.u['kau'],4,self.a))
            self.assertFalse(ac.covers(c,self.u['kau'],1,self.a,org_id=self.b))
    def test_expiry_session_and_audit(self):
        t=datetime.datetime.now(datetime.timezone.utc)
        with app.connect() as c:
            ac.seed_assignment(c,'dual','kau','organization',self.a,(t-datetime.timedelta(days=2)).isoformat(),(t-datetime.timedelta(days=1)).isoformat(),True)
            portal.SESSIONS['t']=('dual',time.monotonic()+3600,'kau')
            self.assertEqual(ac.resolve(c,'t')['role'],'kau')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM access_audit WHERE action='appointment_expired'").fetchone()[0],1)
            ac.identity(c,'t');self.assertEqual(c.execute("SELECT COUNT(*) FROM access_audit WHERE action='appointment_expired'").fetchone()[0],1)
    def test_account_policy_no_secrets_or_escalation(self):
        data={'login':'new-apu','name':'Учебный сотрудник','department':'АПУ','role':'apu','reason':'Учебный сотрудник'}
        self.ok('pres','accounts',data,403);self.ok('uit','accounts',dict(data,role='president'),403)
        created=self.ok('uit','accounts',data,status=201);self.assertGreaterEqual(len(created['password']),12)
        overview=self.ok('uit','overview');blob=json.dumps(overview,ensure_ascii=False);self.assertNotIn(created['password'],blob);self.assertNotIn('PRIVATE-ALPHA',blob);self.assertNotIn('PRIVATE-BETA',blob)
        self.ok('uit','grant',self.fields('uit','kau','organization',self.a),403);self.ok('uit','grant',self.fields('member','member','registry',1),403)
        self.ok('uit','grant',self.fields('new-apu','apu','organization',self.a))
        with app.connect() as c:self.assertTrue(ac.covers(c,{'login':'new-apu','role':'apu'},1,self.a))
        self.ok('uit','accounts/action',{'login':'new-apu','action':'disable','reason':'Отзыв'})
        with app.connect() as c:self.assertFalse(ac.has_role(c,{'login':'new-apu','role':'apu'}))
    def test_wide_registry_cannot_be_substituted_without_new_decision(self):
        fields=self.fields('dual','kau','registry',4,True);req=self.ok('uit','grant',fields)['id'];self.ok('pres','registry/review',{'id':req,'action':'confirm','reason':'Учебное решение'});parent=self.ok('uit','registry/apply',{'id':req,'reason':'Оформление'})['appointment_id']
        self.ok('uit','substitute',{'id':parent,'login':'apu2','start':datetime.datetime.now(datetime.timezone.utc).isoformat(),'end':fields['end'],'reason':'Не утверждён другой сотрудник'},403)
        with app.connect() as c:self.assertFalse(ac.has_role(c,{'login':'apu2','role':'kau'}))
    def test_employee_position_profile_separate_from_roles_and_assignments(self):
        data={'login':'new-position','name':'Учебное имя','department':'Учебный отдел','role':'apu','position':'Специалист','reason':'Учебная запись'}
        created=self.ok('uit','accounts',data,status=201)
        self.ok('uit','grant',self.fields('new-position','apu','organization',self.a))
        assigned=[x for x in self.ok('uit','overview')['assignments'] if x['login']=='new-position']
        profile={'login':'new-position','name':'Исправленное имя','department':'Учебный отдел 2','position':'Начальник направления','reason':'Изменение должности'}
        self.ok('pres','accounts/profile',profile,403)
        self.ok('uit','accounts/profile',dict(profile,login='uit'),403)
        self.ok('uit','accounts/profile',dict(profile,login='pres'),403)
        self.ok('uit','accounts/profile',profile)
        overview=self.ok('uit','overview');row=next(x for x in overview['accounts'] if x['login']=='new-position')
        self.assertEqual(row['position'],'Начальник направления');self.assertEqual(row['role'],'apu');self.assertEqual(row['name'],'Исправленное имя')
        self.assertEqual(assigned,[x for x in overview['assignments'] if x['login']=='new-position'])
        self.assertNotIn(created['password'],json.dumps(overview));self.assertNotIn('PRIVATE-ALPHA',json.dumps(overview));self.assertTrue(any(x['action']=='account_profile' and x['target']=='new-position' for x in overview['audit']))
    def test_substitute_and_revoke_parent(self):
        fields=self.fields('dual','kau','organization',self.a,True);parent=self.ok('uit','grant',fields)['id']
        d={'id':parent,'login':'apu2','start':fields['start'],'end':fields['end'],'reason':'Замещение'}
        bad=dict(d,end=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=9)).isoformat());self.ok('uit','substitute',bad,400)
        # Source is already active; replacement start must be >= now/source start, never extend.
        d['start']=datetime.datetime.now(datetime.timezone.utc).isoformat();self.ok('uit','substitute',d)
        u={'login':'apu2','role':'kau'}
        with app.connect() as c:self.assertTrue(ac.covers(c,u,4,org_id=self.a,approve=True))
        self.ok('uit','revoke',{'id':parent,'reason':'Отзыв'});
        with app.connect() as c:self.assertFalse(ac.has_role(c,u))
    def test_mixed_role_tasks_require_separate_transfer_and_technical_labels(self):
        import contracts
        with app.connect() as c:
            demo=contracts.seed_demo(c,self.a,self.b,'kau','dual','member','member')
            ac.seed_assignment(c,'apu2','kau','organization',self.b)
            t1=ac.seed_task(c,1,self.a,'dual','PRIVATE-TASK-A','2027-01-03');t2=ac.seed_task(c,4,demo['contracts'][2],'dual','PRIVATE-TASK-B','2027-01-04')
        self.assertNotIn('PRIVATE-TASK',json.dumps(self.ok('uit','overview')))
        self.assertIn('PRIVATE-TASK-A',json.dumps(self.ok('pres','overview')))
        self.assertIn('PRIVATE-TASK-A',json.dumps(self.ok('dual','overview')))
        self.ok('uit','transfers',{'from':'dual','to':'apu2','task_ids':[t1,t2],'reason':'Разные роли'},400)
    def test_handover_approval_and_acceptance(self):
        t=self.ok('uit','tasks',{'reg':1,'entry_id':self.a,'owner':'dual','title':'Учебное дело','due':'2027-01-03','reason':'Учебная задача'},201);tid=t['id']
        self.ok('uit','transfers',{'from':'dual','to':'kau','task_ids':[tid],'reason':'Нет нужного права'},403)
        rid=self.ok('uit','transfers',{'from':'dual','to':'apu2','task_ids':[tid],'reason':'Отпуск'})['id']
        self.ok('apu2','transfers/accept',{'id':rid,'reason':'Рано'},409)
        self.ok('pres','transfers/review',{'id':rid,'action':'confirm','reason':'Учебное решение'})
        self.ok('dual','transfers/accept',{'id':rid,'reason':'Не получатель'},403)
        self.ok('apu2','transfers/accept',{'id':rid,'reason':'Принято'})
        task=next(t for t in self.ok('uit','overview')['tasks'] if t['id']==tid);self.assertEqual(task['owner'],'apu2');self.assertEqual(task['due'],'2027-01-03')
        self.ok('apu2','transfers/accept',{'id':rid,'reason':'Повтор'},409)
    def test_approval_scope_and_notices_and_creation(self):
        with app.connect() as c:
            self.assertTrue(ac.can_approve(c,self.u['apu2'],1,self.a,author='dual'));self.assertFalse(ac.can_approve(c,self.u['apu2'],1,self.a,author='apu2'));self.assertFalse(ac.can_approve(c,self.u['apu2'],1,self.b,author='dual'))
            self.assertTrue(ac.can_create(c,self.u['dual'],1));new=organization.seed(c,'Учебная В',{'inn':'9876543210','registry_number':'DEMO-C','subject_type':'organization','source':'Учебное'});ac.grant_created(c,self.u['dual'],new);self.assertTrue(ac.covers(c,self.u['dual'],1,new));self.assertFalse(ac.covers(c,self.u['dual'],1,new,approve=True))
        self.ok('uit','grant',self.fields('dual','apu','organization',self.a))
        self.assertTrue(self.ok('dual','overview')['notices']);self.assertFalse(self.ok('dual','overview')['scope_options'])

if __name__=='__main__':unittest.main()
