"""Role-scoped analytics contract; real synthetic Part6 workflows only."""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app, access, part6_launch, suite, workspace5
try:
    import analytics
except ImportError:
    analytics = None


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(analytics, 'analytics backend missing')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        old = app.DB
        app.DB = Path(temp.name) / 'analytics.sqlite'
        self.addCleanup(setattr, app, 'DB', old)
        env = patch.dict(os.environ, {'GUILD_PART06': '1'})
        env.start()
        self.addCleanup(env.stop)
        suite.init()
        with app.connect() as c:
            self.users = {x['label']: {'login': x['login'], 'role': x['role']} for x in part6_launch.seed(c)}
            self.orgs = {label: c.execute('SELECT organization FROM member_accounts WHERE login=?', (self.users[label]['login'],)).fetchone()[0] for label in ('Член А', 'Член Б')}
            self.docs = {r['title']: r['doc_id'] for r in c.execute('SELECT doc_id,title FROM doc_versions6 WHERE version=1')}
        self.at = dt.datetime.now(dt.timezone.utc).date()

    def stamp(self, offset):
        return f'{self.at + dt.timedelta(days=offset)}T00:01:00.000000+00:00'

    def get(self, label='Президент', period='7', direction='all', query=None, connection=None):
        params = query if query is not None else {'period': [period], 'direction': [direction]}
        if connection is not None:
            return analytics.get(connection, self.users[label], '/api/workspace5/analytics', params)
        with app.connect() as c:
            return analytics.get(c, self.users[label], '/api/workspace5/analytics', params)

    def ok(self, *args, **kw):
        code, result = self.get(*args, **kw)
        self.assertEqual(code, 200, result)
        return result

    def series(self, result, section):
        return next(x for x in result['history'] if x['section'] == section)

    def test_api_query_bounds_and_current_parity(self):
        for query in ({'role':['president']}, {'period':['5']}, {'period':['7','30']},
                      {'direction':['all','all']}, {'direction':['secret']}, {'period':['']},
                      {'direction':['']}, {'login':['x']}, {'period':7}):
            self.assertEqual(self.get(query=query)[0], 400, query)
        self.assertEqual(self.get('Член А', direction='tasks6')[0], 403)
        d = self.ok(period='current')
        self.assertEqual(d['history'], [])
        self.assertIsNone(d['from'])
        self.assertIsNone(d['to'])
        with app.connect() as c:
            original = workspace5.get(c, self.users['Президент'], '/api/workspace5/dashboard', {})[1]
        self.assertEqual(d['current'], {k: original[k] for k in ('metrics','charts')})
        self.assertEqual(d['snapshot'],{k:original[k] for k in ('as_of','role','registries','part06','unread','action_items','action_count','notes')})
        self.assertEqual(d['role'], 'president')
        for n in ('7','30','90'):
            d = self.ok(period=n)
            self.assertEqual(d['from'], str(self.at-dt.timedelta(days=int(n)-1)))
            self.assertEqual(d['to'], str(self.at))
            self.assertTrue(d['history'])
            self.assertTrue(all(len(x['points']) == int(n) for x in d['history']))
        with patch.dict(os.environ, {'GUILD_PART06':'0','GUILD_PART05':'1'}):
            self.assertEqual(self.get()[0],403)

    def test_document_event_days_no_internal_history_leak(self):
        title = 'Учебное обращение А — в работе'
        doc = self.docs[title]
        with app.connect() as c:
            # First actual state is baseline; two real state changes plus
            # one same-state edit are at the inclusive start and yesterday.
            rows = list(c.execute('SELECT version,state FROM doc_history6 WHERE doc_id=? ORDER BY version',(doc,)))
            for row,offset in zip(rows,(-7,-6,-6,-1,-1)):
                c.execute('UPDATE doc_history6 SET stamp=? WHERE doc_id=? AND version=?',(self.stamp(offset),doc,row['version']))
            # Other fixtures remain today; isolate this assertion on APU's relevant cohort.
        member = self.series(self.ok('Член А',direction='documents6'),'documents6')
        self.assertEqual(member['availability'],'not_applicable')
        self.assertTrue(all(x['value'] is None for x in member['points']))
        uit = self.series(self.ok('УИТ',direction='documents6'),'documents6')
        self.assertEqual(uit['availability'],'not_applicable')
        d = self.series(self.ok('Президент',direction='documents6'),'documents6')
        self.assertEqual(d['points'][0]['date'],str(self.at-dt.timedelta(days=6)))
        self.assertEqual(d['points'][0]['value'],1)
        self.assertEqual(d['points'][-2]['value'],2)
        self.assertNotIn('Учебное обращение',json.dumps(d,ensure_ascii=False))
        self.assertNotIn('actor',json.dumps(d))

    def test_does_not_refresh_notifications_or_write_on_period_switch(self):
        with app.connect() as c:
            c.execute('DELETE FROM notifications6')
        with app.connect() as c:
            c.execute('PRAGMA query_only=ON')
            for label in ('Президент','АПУ А','КАУ А','УИТ','Член А'):
                self.ok(label,period='90',connection=c)
            self.assertEqual(c.execute('SELECT count(*) FROM notifications6').fetchone()[0],0)

    def test_scoped_history_and_revocation(self):
        target = self.docs['Учебное обращение Б — новое']
        before = self.ok('АПУ А',direction='documents6')
        with app.connect() as c:
            c.execute("INSERT INTO doc_history6(doc_id,version,content_version,action,actor,stamp,reason,state,details) VALUES(?,2,1,'register','{}',?,'SECRET-HIDDEN','registered','{}')",(target,self.stamp(-1)))
        after = self.ok('АПУ А',direction='documents6')
        self.assertEqual(before,after)
        with app.connect() as c:
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE login=?',(access.now(),self.users['АПУ А']['login']))
        self.assertEqual(self.get('АПУ А')[0],403)

    def test_contract_history_excludes_shared_object_and_legacy(self):
        with app.connect() as c:
            obj = c.execute('SELECT entry_id FROM co_meta WHERE entry_id IN (SELECT id FROM entries WHERE registry=5) ORDER BY entry_id LIMIT 1').fetchone()[0]
            c.execute("INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,2,'worker',?,'SECRET',?)",(obj,self.stamp(-1),json.dumps({'workflow':{'old':'draft','new':'confirmed'}})))
        pres=self.series(self.ok(direction='objects'),'objects')
        b=self.series(self.ok('Член Б',direction='objects'),'objects')
        self.assertEqual(pres['points'][-2]['value'],1)
        self.assertTrue(all(x['value'] is None for x in b['points']))
        self.assertNotIn('SECRET',json.dumps(pres))

    def test_uit_only_technical_task_history(self):
        before=self.series(self.ok('УИТ',direction='tasks6'),'tasks6')
        with app.connect() as c:
            t=c.execute('SELECT id FROM business_tasks6 WHERE technical=0 ORDER BY id LIMIT 1').fetchone()[0]
            c.execute("INSERT INTO business_task_history6(task_id,version,action,actor,state,deadline,stamp,reason,details) VALUES(?,999,'accept','{}','accepted','2030-01-01',?,'SECRET','{}')",(t,self.stamp(-1)))
        after=self.series(self.ok('УИТ',direction='tasks6'),'tasks6')
        self.assertEqual(before,after)

    def test_document_task_history_query_count_scales_by_batches_not_cards(self):
        def measured(label):
            with app.connect() as c:
                trace=[]
                c.set_trace_callback(trace.append)
                result=self.ok(label,period='90',connection=c)
                c.set_trace_callback(None)
                return result,len(trace)
        labels=('Президент','АПУ А','УИТ','Член А')
        before={label:measured(label)[1] for label in labels}
        with app.connect() as c:
            doc=dict(c.execute("SELECT * FROM documents6 WHERE state='received' LIMIT 1").fetchone())
            did=doc.pop('id')
            versions=[dict(r) for r in c.execute('SELECT * FROM doc_versions6 WHERE doc_id=?',(did,))]
            task=dict(c.execute('SELECT * FROM business_tasks6 WHERE doc_id=? AND technical=0 ORDER BY id LIMIT 1',(did,)).fetchone())
            task.pop('id')
            def insert(table,row):
                keys=list(row)
                return c.execute(f"INSERT INTO {table}({','.join(keys)}) VALUES({','.join('?'*len(keys))})",[row[k] for k in keys]).lastrowid
            for i in range(500):
                new=insert('documents6',dict(doc,number=f'ANALYTICS-{i}'))
                for v in versions:insert('doc_versions6',dict(v,doc_id=new))
                for version,state,action,offset in ((1,'new','create',-2),(2,'registered','register',-1)):
                    insert('doc_history6',dict(doc_id=new,version=version,content_version=1,state=state,action=action,stamp=self.stamp(offset),actor=doc['creator'],reason='synthetic',details='{}'))
                tid=insert('business_tasks6',dict(task,doc_id=new,state='accepted',version=2))
                for version,state,action,offset in ((1,'issued','issued',-2),(2,'accepted','accept',-1)):
                    insert('business_task_history6',dict(task_id=tid,version=version,state=state,action=action,stamp=self.stamp(offset),actor=task['executor'],deadline=task['deadline'],reason='synthetic',details='{}'))
        for label in labels:
            result,count=measured(label)
            self.assertLess(count-before[label],100,(label,before[label],count))
            if label=='Президент':
                self.assertEqual(self.series(result,'documents6')['points'][-2]['value'],500)
                self.assertEqual(self.series(result,'tasks6')['points'][-2]['value'],500)

    def test_malformed_dates_baselines_and_no_n_plus_one(self):
        def measured():
            with app.connect() as c:
                trace=[]
                c.set_trace_callback(trace.append)
                result=self.ok(direction='contracts',connection=c)
                c.set_trace_callback(None)
                return self.series(result,'contracts'),len(trace)
        with app.connect() as c:
            c.execute('DELETE FROM co_history WHERE entry_id IN (SELECT id FROM entries WHERE registry=4)')
        empty,n1=measured()
        self.assertEqual(empty['availability'],'no_history')
        self.assertTrue(all(x['value'] is None for x in empty['points']))
        with app.connect() as c:
            for i in range(600):
                owner=self.orgs['Член А']
                key=c.execute("INSERT INTO entries(registry,title,source,owner,data) VALUES(4,'Synthetic','Synthetic','Test',?)",(json.dumps({'organization':owner}),)).lastrowid
                c.execute("INSERT INTO co_meta(entry_id,organization,author,editor,workflow) VALUES(?,?,'seed','seed','confirmed')",(key,owner))
                change=json.dumps({'workflow':{'old':'draft','new':'confirmed'}})
                c.execute("INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,1,'legacy',?,'baseline',?)",(key,self.stamp(-6),change))
                c.execute("INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,2,'worker',?,'test',?)",(key,self.stamp(-3),change))
                c.execute("INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,3,'worker','invalid','test',?)",(key,change))
                c.execute("INSERT INTO co_history(entry_id,version,actor,stamp,reason,changes) VALUES(?,4,'worker',?,'test',?)",(key,self.stamp(1),change))
        s,n2=measured()
        self.assertEqual(s['points'][-4]['value'],600)
        self.assertIsNone(s['points'][0]['value'])
        self.assertEqual(s['points'][-1]['value'],0)
        self.assertLess(n2-n1,40,(n1,n2))

if __name__=='__main__':
    unittest.main()
