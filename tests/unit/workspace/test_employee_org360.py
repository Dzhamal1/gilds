"""E1.2: каждая связанная карточка проходит исходную проверку области."""
import unittest
from unittest.mock import patch
import os,json
import test_workspace5 as fixtures
import membership7,workspace5 as w,app

class EmployeeOrg360Tests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.Workspace5Tests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.a,self.b=self.fixture.a,self.fixture.b
        self.result,self.get=self.fixture.result,self.fixture.get
    def test_exact_membership_link_and_technical_scope(self):
        # API выдаёт только разрешённую карточку, даже если наименование одинаково.
        os.environ['GUILD_PART07']='1'
        self.addCleanup(os.environ.pop,'GUILD_PART07',None)
        with app.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS membership_cases7(id INTEGER PRIMARY KEY,org_id INTEGER,title TEXT)')
            c.executemany('INSERT INTO membership_cases7 VALUES(?,?,?)', [(101,self.a,'Общее имя'),(102,self.b,'Общее имя'),(103,self.a,'Скрытая запись')])
        def get(c,u,path,q):
            id=int(path.rsplit('/',1)[1])
            if id==103 or u['role']=='uit':return 404,{'error':'Недоступно'}
            return 200,{'id':id,'org_id':self.a if id==101 else self.b,'title':'Общее имя','state':'submitted'}
        with patch.object(membership7,'get',get):
            data=self.result('pres',f'organization/{self.a}')
            rows=[r for group in data['related'] for r in group['items']]
            self.assertEqual([(r['section'],r['id']) for r in rows],[('membership7',101)])
            self.assertNotIn('Скрытая запись',json.dumps(data,ensure_ascii=False))
            self.assertFalse(self.result('uit',f'organization/{self.a}')['related'])
            self.assertIn(self.get('m1',f'organization/{self.b}')[0],{403,404})

    def test_decisions_require_visible_native_source_and_visible_decision(self):
        import governance12_record as gov
        with patch.dict(os.environ,{'GUILD_PART07':'1','GUILD_PART12':'1'}):
            with app.connect() as c:
                c.execute('CREATE TABLE membership_cases7(id INTEGER PRIMARY KEY,org_id INTEGER,title TEXT)')
                c.executemany('INSERT INTO membership_cases7 VALUES(?,?,?)', [(101,self.a,'Общее имя'),(102,self.b,'Общее имя'),(103,self.a,'Закрытая запись')])
                c.execute('CREATE TABLE g12_decisions(id INTEGER PRIMARY KEY,source_ref TEXT)')
                c.execute('CREATE TABLE g12_decision_points(decision_id INTEGER,source_ref TEXT)')
                def ref(id):return json.dumps({'module':'membership7','id':id})
                c.executemany('INSERT INTO g12_decisions VALUES(?,?)',[(1,ref(101)),(2,ref(102)),(3,ref(103)),(4,ref(101)),(5,None),(6,ref(101))])
                c.execute('INSERT INTO g12_decision_points VALUES(5,?)',(ref(101),))
            def membership_get(c,u,path,q):
                id=int(path.rsplit('/',1)[1])
                return (404,{}) if id==103 else (200,{'id':id,'org_id':self.a if id==101 else self.b,'title':'Общее имя'})
            def decision_get(c,u,path,q):
                id=int(path.rsplit('/',1)[1])
                variant={1:101,2:102,3:103,4:101,5:101,6:102}
                seen={'module':'membership7','id':variant[id]}
                if id==4:return 404,{}
                return 200,{'id':id,'title':'Общее имя','source_ref':None if id==5 else seen,'points':[{'source_ref':seen}] if id==5 else []}
            with patch.object(membership7,'get',membership_get),patch.object(gov,'get',decision_get):
                groups=self.result('pres',f'organization/{self.a}')['related']
                self.assertEqual({r['id'] for g in groups for r in g['items'] if r['section']=='governance12-decisions'},{1,5})
