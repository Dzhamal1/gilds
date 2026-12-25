"""Synthetic SQLite regression tests: bounded query count and unchanged projections."""
import json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import app, access, contracts, organization, workspace5


class BackendPerformance(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        old=app.DB; app.DB=Path(temp.name)/'synthetic.sqlite'; self.addCleanup(setattr,app,'DB',old)
        env=patch.dict(os.environ,{'GUILD_PART04':'1'},clear=False);env.start();self.addCleanup(env.stop)
        access.init()
        with app.connect() as c:
            for login,role in [('pres','president'),('kau','kau'),('member','member')]:
                c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,'00','synthetic'))
            self.orgs=[c.execute('INSERT INTO entries(registry,title,source,owner,data) VALUES(1,?,?,?,?)',(f'Synthetic {i}','Synthetic','Test','{}')).lastrowid for i in range(2)]
            c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('member',self.orgs[0]))
            self.assignment=access.seed_assignment(c,'kau','kau','organization',self.orgs[0],approve=True)
            access.seed_assignment(c,'member','member','organization',self.orgs[0]);access.seed_assignment(c,'pres','president','global',None)
            self.contracts=[]
            for i in range(200):
                owner=self.orgs[i%2];r=c.execute('INSERT INTO entries(registry,title,source,owner,data) VALUES(4,?,?,?,?)',(f'Contract {i}','Synthetic','Test',json.dumps({'number':f'TEST{i}','organization':owner,'previous_contract':self.contracts[-1]} if i else {'number':'TEST0','organization':owner}))).lastrowid
                c.execute('INSERT INTO co_meta(entry_id,organization,author,editor,workflow) VALUES(?,?,?,?,?)',(r,owner,'seed','seed','confirmed'));self.contracts.append(r)
            self.obj=c.execute('INSERT INTO entries(registry,title,source,owner,data) VALUES(5,?,?,?,?)',('Shared','Synthetic','Test',json.dumps({'organization':self.orgs[1],'address':'ADDRESS','source':'PRIVATE-SOURCE'}))).lastrowid
            c.execute('INSERT INTO co_meta(entry_id,organization,author,editor,workflow) VALUES(?,?,?,?,?)',(self.obj,self.orgs[1],'seed','seed','confirmed'))
            c.execute('INSERT INTO co_links(contract_id,object_id,started,author,reason,confirmed) VALUES(?,?,?,?,?,1)',(self.contracts[0],self.obj,access.now(),'seed','Synthetic'))
    def test_contract_list_matches_reference_bounded_queries(self):
        for login,role in [('pres','president'),('kau','kau'),('member','member')]:
            with app.connect() as c:
                u={'login':login,'role':role};expected=[contracts.projection(c,u,r) for id in self.contracts if (r:=contracts.raw(c,id,4)) and contracts.read(c,u,r)]
                calls=[];c.set_trace_callback(calls.append)
                status,result=contracts.get(c,u,'/api/contracts',{})
                c.set_trace_callback(None)
                self.assertEqual(status,200);self.assertEqual(result['items'],expected)
                self.assertLess(len(calls),60,f'{role}: {len(calls)} statements')
    def test_server_paging_scoped_total_and_full_search(self):
        for login,role,expected_count in [('pres','president',200),('kau','kau',100),('member','member',100)]:
            with app.connect() as c:
                u={'login':login,'role':role};legacy=contracts.get(c,u,'/api/contracts',{})[1]['items']
                self.assertEqual(len(legacy),expected_count)
                first=contracts.get(c,u,'/api/contracts',{'limit':['25'],'offset':['0']})[1]
                second=contracts.get(c,u,'/api/contracts',{'limit':['25'],'offset':['25']})[1]
                self.assertEqual(first['items'],legacy[:25]);self.assertEqual(second['items'],legacy[25:50]);self.assertEqual(first['total'],expected_count)
                self.assertEqual(first['next_offset'],25)
                tail=contracts.get(c,u,'/api/contracts',{'limit':['25'],'offset':[str(expected_count)]})[1]
                self.assertEqual(tail['items'],[]);self.assertIsNone(tail['next_offset'])
                q=legacy[-1]['title']
                match=contracts.get(c,u,'/api/contracts',{'limit':['25'],'q':[q]})[1]
                self.assertIn(legacy[-1],match['items'])
                reverse=contracts.get(c,u,'/api/contracts',{'limit':['25'],'sort':['id'],'order':['desc']})[1]
                self.assertEqual(reverse['items'],legacy[::-1][:25])
                self.assertEqual(contracts.get(c,u,'/api/contracts',{'limit':['201']})[0],400)
                self.assertEqual(contracts.get(c,u,'/api/contracts',{'limit':['10','9']})[0],400)
                self.assertEqual(contracts.get(c,u,'/api/contracts',{'sort':['secret']})[0],400)
    def test_organization_paging_and_filter_beyond_first_row(self):
        with app.connect() as c:
            u={'login':'pres','role':'president'}
            old=organization.get(c,u,'/api/organizations',{})[1]['items']
            page=organization.get(c,u,'/api/organizations',{'limit':['1']})[1]
            self.assertEqual(page['items'],old[:1]);self.assertEqual(page['total'],len(old))
            page=organization.get(c,u,'/api/organizations',{'limit':['1'],'q':[old[-1]['title']]})[1]
            self.assertIn(old[-1],page['items'])
            c.execute('UPDATE org_meta SET archived=1 WHERE entry_id=?',(self.orgs[0],))
            # Metadata may be absent on artificially inserted rows: create safely.
            c.execute('INSERT OR IGNORE INTO org_meta(entry_id,archived) VALUES(?,1)',(self.orgs[0],))
            res=organization.get(c,u,'/api/organizations',{'limit':['1'],'filter':['archived']})[1]
            self.assertEqual(res['total'],1);self.assertEqual(res['items'][0]['id'],self.orgs[0])
    def test_org_summary_batched_requests_with_scoped_result(self):
        u={'login':'pres','role':'president'}
        with app.connect() as c:
            ids=self.contracts[::2][:50]
            for i in ids:
                c.execute("INSERT INTO co_requests(entry_id,version,kind,reason,changes,actor,state,stamp) VALUES(?,1,'correction','Synthetic','{}','seed','pending',?)",(i,access.now()))
            calls=[]
            c.set_trace_callback(calls.append)
            result=workspace5.organization_summary(c,u,self.orgs[0])
            c.set_trace_callback(None)
            self.assertEqual(len(result['contracts']),100)
            self.assertEqual({x['entry_id'] for x in result['pending_requests'] if x['section']=='contracts'},set(ids))
            self.assertLess(len(calls),250,f'{len(calls)} statements')
    def test_shared_object_and_revocation_match_reference(self):
        for login,role in [('pres','president'),('kau','kau'),('member','member')]:
            u={'login':login,'role':role}
            with app.connect() as c:
                row=contracts.raw(c,self.obj,5);expected=[contracts.projection(c,u,row)] if contracts.read(c,u,row) else []
                self.assertEqual(contracts.get(c,u,'/api/objects',{})[1]['items'],expected)
        with app.connect() as c:
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.assignment))
            self.assertEqual(contracts.get(c,{'login':'kau','role':'kau'},'/api/contracts',{})[0],403)
    def test_organization_and_workspace_queries_are_batched(self):
        u={'login':'pres','role':'president'}
        with app.connect() as c:
            c.executemany('INSERT INTO entries(registry,title,source,owner,data) VALUES(1,?,?,?,?)',[(f'Synthetic extra {i}','Synthetic','Test','{}') for i in range(150)])
            c.execute('INSERT OR IGNORE INTO org_meta(entry_id) SELECT id FROM entries WHERE registry=1')
            for id in self.orgs:
                c.execute('INSERT INTO org_requests(entry_id,version,kind,text,actor,stamp,state) VALUES(?,1,?,?,?,?,?)',(id,'correction','Request','seed',access.now(),'pending'))
            query=[];c.set_trace_callback(query.append)
            status,res=organization.get(c,u,'/api/organizations',{})
            c.set_trace_callback(None);self.assertEqual(status,200);self.assertEqual(res['total'],152);self.assertLess(len(query),60)
            query=[];c.set_trace_callback(query.append)
            result=workspace5.search(c,u,'TEST');c.set_trace_callback(None)
            self.assertEqual(result['total'],200);self.assertLess(len(query),100)
            query=[];c.set_trace_callback(query.append)
            dashboard=workspace5.dashboard(c,u);c.set_trace_callback(None)
            pending=[m['value'] for m in dashboard['metrics'] if m['label']=='Организации: видимые заявки на рассмотрении']
            self.assertEqual(pending,[2]);self.assertLess(len(query),150)
    def test_appointment_batch_state_is_bounded_and_matches_reference(self):
        with app.connect() as c:
            parent=access.seed_assignment(c,'kau','kau','registry',4)
            before=access.now();end=access.future()
            for i in range(200):
                c.execute('INSERT INTO access_appointments(login,role,scope_kind,scope_id,start,end,approve,reason,issuer,created,parent_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',('kau','kau','organization',self.orgs[0],before,end,0,'Synthetic','seed',before,parent))
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),parent))
            rows=access.appointment_rows(c,'kau',active=False)
            expected=[r['id'] for r in rows if access.state(c,r)=='active']
            calls=[];c.set_trace_callback(calls.append)
            actual=[r['id'] for r in access.appointment_rows(c,'kau')]
            c.set_trace_callback(None)
            self.assertEqual(expected,actual);self.assertLess(len(calls),10)
    def test_read_context_is_bounded_and_invalidates_on_mutation(self):
        import read_context
        with app.connect() as c:
            u={'login':'kau','role':'kau'};calls=[]
            c.set_trace_callback(calls.append)
            with read_context.snapshot(c):
                for _ in range(50):
                    self.assertTrue(access.has_role(c,u))
                    self.assertTrue(access.covers(c,u,4,entry_id=self.contracts[0]))
                self.assertLess(len(calls),30)
                self.assertFalse(access.has_role(c,{'login':'kau','role':'apu'}))
                with app.connect() as other:
                    self.assertTrue(access.has_role(other,{'login':'pres','role':'president'}))
                    self.assertFalse(access.has_role(other,{'login':'pres','role':'kau'}))
                c.execute('SAVEPOINT test_revoke')
                c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.assignment))
                self.assertFalse(access.has_role(c,u));self.assertFalse(access.covers(c,u,4,entry_id=self.contracts[0]))
                c.execute('ROLLBACK TO test_revoke');c.execute('RELEASE test_revoke')
                self.assertTrue(access.has_role(c,u));self.assertTrue(access.covers(c,u,4,entry_id=self.contracts[0]))
            c.set_trace_callback(None)
            c.execute('UPDATE access_appointments SET revoked_at=NULL WHERE id=?',(self.assignment,))
            self.assertTrue(access.has_role(c,u))
            with read_context.snapshot(c):self.assertTrue(access.has_role(c,u))
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?',(access.now(),self.assignment))
            with read_context.snapshot(c):self.assertFalse(access.has_role(c,u))
    def test_hot_lookup_indexes(self):
        with app.connect() as c:
            for table in ('co_files','co_requests','org_files','org_requests'):
                details=' '.join(x['detail'] for x in c.execute(f'EXPLAIN QUERY PLAN SELECT * FROM {table} WHERE entry_id=? ORDER BY id',(1,)))
                self.assertIn('SEARCH',details,table+': '+details)

class TaskPerformance(unittest.TestCase):
    def test_task_list_batches_rows_and_shared_document_scope(self):
        from test_tasks6 import Tasks6Test
        import tasks6
        fixture=Tasks6Test();fixture.setUp()
        try:
            task=fixture.create(deadline=fixture.today(2))
            with app.connect() as c:
                initial=dict(c.execute('SELECT * FROM business_tasks6 WHERE id=?',(task['id'],)).fetchone());initial.pop('id');keys=list(initial)
                c.executemany(f'INSERT INTO business_tasks6({",".join(keys)}) VALUES({",".join("?"*len(keys))})',[list(initial.values())]*199)
                for login in ('pres','exec','member','outside','uit'):
                    u=fixture.u[login]
                    expected=[tasks6.view(c,u,t) for r in c.execute('SELECT id FROM business_tasks6 ORDER BY id DESC') if (t:=tasks6.task_row(c,r['id'])) and tasks6.visible(c,u,t)]
                    trace=[];c.set_trace_callback(trace.append)
                    status,res=tasks6.get(c,u,'/api/tasks6',{});c.set_trace_callback(None)
                    self.assertEqual(status,200);self.assertEqual(res['items'],expected);self.assertLess(len(trace),50,(login,len(trace)))
                plan=' '.join(r['detail'] for r in c.execute("EXPLAIN QUERY PLAN SELECT * FROM business_tasks6 WHERE state!='closed' AND deadline<=?",(fixture.today(3),)))
                self.assertIn('SEARCH',plan)
        finally:fixture.doCleanups()

class DocumentPerformance(unittest.TestCase):
    def test_duplicate_draft_is_scope_local_and_registered_copy_allowed(self):
        from test_documents6 import Documents6Test
        f=Documents6Test();f.setUp()
        try:
            data={'kind':'incoming','template':'appeal','service':'apu','title':'Synthetic duplicate','body':'Same body','deadline':f.due,'links':[{'registry':1,'entry_id':f.a}]}
            first=f.ok('m1','',data,status=201);f.ok('m1','',data,status=409)
            other=dict(data,links=[{'registry':1,'entry_id':f.b}]);f.ok('m2','',other,status=201)
            f.act('apu',first,'register');f.ok('m1','',data,status=201)
        finally:f.doCleanups()
    def test_document_light_list_and_search_preserve_projection(self):
        from test_documents6 import Documents6Test
        import documents6 as doc
        fixture=Documents6Test();fixture.setUp()
        try:
            own=fixture.to_review();other=fixture.make('m2',fixture.b,title='PRIVATE-OTHER')
            with app.connect() as c:
                for i in range(100):
                    src=own if i%2==0 else other
                    row=dict(c.execute('SELECT * FROM documents6 WHERE id=?',(src['id'],)).fetchone());row.pop('id');row['number']=f'PERF{i}' if row['number'] else None
                    keys=list(row);id=c.execute(f'INSERT INTO documents6({",".join(keys)}) VALUES({",".join("?"*len(keys))})',list(row.values())).lastrowid
                    for v in c.execute('SELECT * FROM doc_versions6 WHERE doc_id=?',(src['id'],)).fetchall():
                        vr=dict(v);vr['doc_id']=id;keys=list(vr);c.execute(f'INSERT INTO doc_versions6({",".join(keys)}) VALUES({",".join("?"*len(keys))})',list(vr.values()))
                for login in ('pres','apu','m1','uit'):
                    u=fixture.actor(login);expected=[]
                    for raw in c.execute('SELECT id FROM documents6 ORDER BY id DESC'):
                        r=doc.raw(c,raw['id'])
                        if doc.access_read(c,u,r):expected.append(doc.list_item(c,u,r,doc.detail(c,u,r)))
                    trace=[];c.set_trace_callback(trace.append)
                    status,res=doc.get(c,u,'/api/documents6',{});c.set_trace_callback(None)
                    self.assertEqual(status,200);self.assertEqual(res['items'],expected);self.assertLess(len(trace),80,(login,len(trace)))
                    q='private-draft';expected_search=[]
                    for raw in c.execute('SELECT id FROM documents6 ORDER BY id DESC'):
                        r=doc.raw(c,raw['id'])
                        if doc.access_read(c,u,r):
                            detail=doc.detail(c,u,r)
                            if doc.search_hit(c,u,r,detail,q):expected_search.append(doc.list_item(c,u,r,detail))
                    status,res=doc.get(c,u,'/api/documents6',{'q':[q]});self.assertEqual(status,200);self.assertEqual(res['items'],expected_search)
                    filtered=doc.get(c,u,'/api/documents6',{'status':['review']})[1]['items'];self.assertEqual(filtered,[x for x in expected if x['state']=='review'])
        finally:fixture.doCleanups()

if __name__=='__main__':unittest.main()
