"""Живые синтетические сценарии: сводка не расширяет права доменов."""
import json,os,pathlib,tempfile,unittest
from unittest.mock import patch
import wizard as w,app,workspace5,membership7

class EmployeeOrg360Integration(unittest.TestCase):
    def test_native_scope_and_links(self):
        old=app.DB
        self.addCleanup(setattr,app,'DB',old)
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
            db,creds=w.init_part13(w.prepare(pathlib.Path(t)))
            w.bind(db,part13=True)
            user=lambda label:{k:next(x for x in creds if x['label']==label)[k] for k in ('login','role')}
            pres,apu,member,uit=map(user,('Президент','АПУ А','Член А','УИТ'))
            with app.connect() as c:
                a,b,*_=[x[0] for x in c.execute('SELECT id FROM entries WHERE registry=1 ORDER BY id')]
                def summary(u,id):
                    return workspace5.get(c,u,f'/api/workspace5/organization/{id}',{})
                def rows(u,id):
                    code,data=summary(u,id);self.assertEqual(code,200,data)
                    return { (r['section'],r['id']):r for g in data['related'] for r in g['items'] }
                import documents6,tasks6
                with patch.object(documents6,'get',wraps=documents6.get) as document_reads,patch.object(tasks6,'get',wraps=tasks6.get) as task_reads:
                    first=rows(pres,a);second=rows(pres,b)
                    self.assertEqual(document_reads.call_count,0)
                    self.assertEqual(task_reads.call_count,0)
                for section,mod,base in [('documents6',documents6,documents6.BASE),('tasks6',tasks6,tasks6.TASK)]:
                    for (key,id),projection in first.items():
                        if key!=section:continue
                        code,detail=mod.get(c,pres,f'{base}/{id}',{})
                        self.assertEqual(code,200)
                        self.assertEqual(projection['title'],detail['title' if section=='documents6' else 'description'])
                        self.assertEqual(projection['state'],detail['state'])
                        if detail.get('deadline'):self.assertEqual(projection['deadline'],detail['deadline'])
                for section in ('control9-inspections','control9-acts','finance11-obligations','tasks6','documents6','discipline10-cases','legal10-cases'):
                    self.assertTrue(any(x[0]==section for x in first),section)
                self.assertTrue(any(x[0]=='risks8' for x in second))
                m=rows(member,a)
                self.assertFalse(any(x[0] in ('finance11-obligations','tasks6','legal10-cases') for x in m))
                self.assertTrue(any(x[0]=='finance11-member' and r['target_id']==a for x,r in m.items()))
                self.assertEqual(rows(uit,a),{})
                self.assertEqual(summary(member,b)[0],404)
                self.assertEqual(summary(apu,b)[0],404)
                self.assertFalse(set(first)&set(second),'Fixture exact links must not mix separate organization records')
                # A real member's case is visible even though its public view omits org_id.
                org=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(a,)).fetchone()[0])
                payload={'kind':'exit','title':'То же имя','inn':org['inn'],'ogrn':org['ogrn'],'subject_type':org['subject_type'],'representative':'Учебный представитель','levels':{'level_vv':None,'level_odo':None},'reason':'Учебная заявка','org_id':a}
                code,case=membership7.post(c,member,membership7.BASE,payload)
                self.assertEqual(code,201,case)
                self.assertIn(('membership7',case['id']),rows(member,a))
                self.assertIn(('membership7',case['id']),rows(pres,a))
                self.assertNotIn(('membership7',case['id']),rows(pres,b))
                self.assertNotIn(('membership7',case['id']),rows(apu,a),'Member draft is not visible to unrelated APU')
