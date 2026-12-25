import datetime,json,os,tempfile,unittest
from pathlib import Path
import app,portal,organization as org,contracts,access
try:import workspace5 as w
except ImportError:w=None

class Workspace5Tests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(w,'workspace5 backend missing')
        self.tmp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.tmp.name)/'synthetic.sqlite';self.addCleanup(self.tmp.cleanup);self.addCleanup(setattr,app,'DB',self.old)
        self.env={k:os.environ.get(k) for k in ('GUILD_PART04','GUILD_PART05')}
        for k in self.env:os.environ.pop(k,None)
        self.addCleanup(self.restore_env);access.init()
        for login,role in [('m1','member'),('m2','member'),('ka','kau'),('kb','kau'),('apu','apu'),('pres','president'),('uit','uit'),('direct','kau'),('dual','apu')]:portal.add_user(login,role,'synthetic-password-'+login)
        with app.connect() as c:
            self.a=org.seed(c,'Учебная Альфа',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено','founders':'HIDDEN-FOUNDER-A'})
            self.b=org.seed(c,'Учебная Бета',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','quality':'непроверено','founders':'HIDDEN-FOUNDER-B'})
            c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('m1',self.a),('m2',self.b)])
            for login,id in [('m1',self.a),('m2',self.b),('ka',self.a),('kb',self.b),('apu',self.a),('dual',self.a)]:org.grant_scope(c,login,id)
            self.demo=contracts.seed_demo(c,self.a,self.b,'ka','kb','m1','m2');access.seed_from_legacy(c)
            access.seed_assignment(c,'dual','kau','organization',self.b)
            access.seed_assignment(c,'direct','kau','object',self.demo['objects'][0])
            self.ka_scope=c.execute("SELECT id FROM access_appointments WHERE login='ka'").fetchone()[0]
            # Different calendar states in explicitly synthetic fixtures.
            today=datetime.datetime.now(datetime.timezone.utc).date();a,b,other=self.demo['contracts']
            for id,end,status in [(a,(today-datetime.timedelta(days=1)).isoformat(),'исполняется'),(b,(today+datetime.timedelta(days=7)).isoformat(),'исполняется'),(other,None,'исполняется')]:
                d=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(id,)).fetchone()[0]);d.update(end=end,execution_status=status);c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(d),id))
            for id,registry,d in [(self.a,9,{'organization':self.a,'nrs_number':'NRS-A','specialty':'Учебная'}),(self.a,20,{'organization':self.a,'period':'2027','accrued':'10','paid':'5'}),(self.b,20,{'organization':self.b,'period':'2027','accrued':'9999','paid':'0'})]:
                rid=app.create(c,{'registry':registry,'title':'Учебная запись','source':'Учебный источник','data':d});c.execute("UPDATE entries SET status='Подтверждено' WHERE id=?",(rid,))
        os.environ['GUILD_PART04']='1';os.environ['GUILD_PART05']='1'
        self.roles={'m1':'member','m2':'member','ka':'kau','kb':'kau','apu':'apu','pres':'president','uit':'uit','direct':'kau','dual':'apu'}
    def restore_env(self):
        for k,v in self.env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
    def get(self,login,path='dashboard',query=None,role=None):
        with app.connect() as c:return w.get(c,{'login':login,'role':role or self.roles[login]},'/api/workspace5/'+path,query or {})
    def result(self,login,path='dashboard',query=None,role=None):
        code,d=self.get(login,path,query,role);self.assertEqual(code,200,d);return d
    def counts(self,login,role=None):return {x['section']:x['count'] for x in self.result(login,role=role)['registries']}
    def search(self,login,query,role=None):return self.result(login,'search',{'q':[query]},role)
    def test_old_part4_mode_cannot_open_workspace_module(self):
        os.environ.pop('GUILD_PART05',None)
        os.environ['GUILD_PART04']='1'
        self.assertEqual(self.get('pres','dashboard')[0],403)
        self.assertEqual(self.get('pres','search',{'q':['Учебная']})[0],403)
        self.assertEqual(self.get('pres',f'organization/{self.a}')[0],403)
    def test_scoped_counts_shared_object_and_direct_only(self):
        a=self.counts('m1');self.assertEqual(a['organizations'],1);self.assertEqual(a['contracts'],2);self.assertEqual(a['objects'],2)
        b=self.counts('m2');self.assertEqual(b['contracts'],1);self.assertEqual(b['objects'],1)
        self.assertEqual(self.counts('pres')['contracts'],3)
        d=self.counts('direct');self.assertEqual(d['objects'],1);self.assertNotIn('organizations',d);self.assertNotIn('contracts',d)
        self.assertEqual(self.get('direct',f'organization/{self.a}')[0],404)
    def test_root_navigation_and_exact_workflow_buckets(self):
        d=self.result('pres');counts={x['section']:x['count'] for x in d['registries']};self.assertIn('access',counts);self.assertEqual(counts.get('my-access'),1)
        for chart in d['charts']:
            if chart['section'] in {'organizations','contracts','objects'}:self.assertEqual(sum(b['value'] for b in chart['buckets']),counts[chart['section']])
        self.assertIn('my-access',self.counts('uit'));self.assertNotIn('access',self.counts('m1'))
    def test_search_only_explicit_visible_fields(self):
        self.assertEqual(self.search('m1','Учебная Бета')['total'],0)
        self.assertEqual(self.search('m2','1111111117')['total'],0) # unconfirmed member requisites hidden
        self.assertEqual(self.search('m1','1234567894')['total'],1)
        self.assertEqual(self.search('m1','Учебный-3')['total'],0)
        self.assertEqual(self.search('pres','Учебный-3')['total'],1)
        self.assertEqual(self.search('direct','Учебная Альфа')['total'],0)
        self.assertEqual(self.search('pres','HIDDEN-FOUNDER-A')['total'],0)
        self.assertEqual(self.search('uit','Учебный адрес')['total'],0)
        self.assertEqual(self.search('m1','')['total'],0)
        self.assertEqual(self.get('m1','search',{'q':['a','b']})[0],400)
    def test_org_summary_only_visible_facts_and_relations(self):
        d=self.result('m1',f'organization/{self.a}');a,b,other=self.demo['contracts'];self.assertEqual({x['id'] for x in d['contracts']},{a,b});self.assertEqual({x['id'] for x in d['objects']},set(self.demo['objects']));self.assertEqual(d['facts']['dues'][0]['paid'],'5.00');self.assertNotIn('9999',json.dumps(d));self.assertEqual(d['facts']['nrs'][0]['nrs_number'],'NRS-A')
        self.assertEqual(self.get('m1',f'organization/{self.b}')[0],404)
        self.assertIsNone(self.result('ka',f'organization/{self.a}')['facts']['dues'])
        t=self.result('uit',f'organization/{self.a}');self.assertNotIn('Учебная Альфа',json.dumps(t,ensure_ascii=False));self.assertIsNone(t['facts']['dues']);self.assertIsNone(t['facts']['documents']);self.assertFalse(t['contracts'])
    def test_dates_are_visible_calendar_states_not_inferred_breaches(self):
        dash=self.result('ka');entries={x.get('filter'):x['value'] for x in dash['metrics'] if x['section']=='contracts'}
        self.assertEqual(entries['overdue'],1);self.assertEqual(entries['due-soon'],1);self.assertEqual(entries['unknown-date'],0)
        dash=self.result('kb');entries={x.get('filter'):x['value'] for x in dash['metrics'] if x['section']=='contracts'};self.assertEqual(entries['unknown-date'],1);self.assertIsNone(entries['overdue']);self.assertIsNone(entries['due-soon'])
        self.assertFalse(any(x.get('filter') in {'overdue','due-soon','unknown-date'} for x in self.result('apu')['metrics']))
        with app.connect() as c:
            id=self.demo['contracts'][0];d=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(id,)).fetchone()[0]);d['execution_status']='исполнен';c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(d),id))
        entries={x.get('filter'):x['value'] for x in self.result('ka')['metrics'] if x['section']=='contracts'};self.assertEqual(entries['overdue'],0)
    def test_active_role_and_expiry_and_read_only(self):
        self.assertEqual(self.counts('dual','apu')['contracts'],2);self.assertEqual(self.counts('dual','kau')['contracts'],1)
        with app.connect() as c:
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.ka_scope))
        self.assertEqual(self.get('ka')[0],403);self.assertEqual(self.get('ka','search',{'q':['Учебная']})[0],403)
        with app.connect() as c:
            c.execute('PRAGMA query_only=ON')
            for path,q in [('dashboard',{}),('search',{'q':['Учебная']}),(f'organization/{self.a}',{})]:self.assertEqual(w.get(c,{'login':'pres','role':'president'},'/api/workspace5/'+path,q)[0],200)
    def test_control_notes_match_enabled_part(self):
        from unittest.mock import patch
        with app.connect() as c:
            user={'login':'pres','role':'president'}
            with patch.dict(os.environ,{'GUILD_PART08':'1','GUILD_PART09':'0'}):
                notes=w._base_dashboard(c,user)['notes']
                self.assertTrue(any('Несоответствия КК — следующая часть' in n for n in notes))
            with patch.dict(os.environ,{'GUILD_PART08':'1','GUILD_PART09':'1'}):
                notes=w._base_dashboard(c,user)['notes']
                self.assertFalse(any('Несоответствия КК — следующая часть' in n for n in notes))
                self.assertTrue(any('Несоответствия КК доступны' in n for n in notes))
    def test_unknown_facts_are_not_zero_or_missing_documents(self):
        d=self.result('m2',f'organization/{self.b}');self.assertEqual(d['missing_fields'],[]);self.assertNotIn('Нарушение',json.dumps(d,ensure_ascii=False));self.assertEqual(d['facts']['nrs'],[])
        self.assertTrue(any('документ' in n.lower() for n in d['notes']))
        dash=self.result('pres');self.assertTrue(any('риск' in n.lower() for n in dash['notes']))
        for chart in dash['charts']:
            for bucket in chart['buckets']:self.assertGreaterEqual(bucket['value'],0)

if __name__=='__main__':unittest.main()
