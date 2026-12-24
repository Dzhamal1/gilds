"""Part8 synthetic local staging, canonical contract proposals and access."""
import base64
import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app, access, contracts, organization as org, portfolio8
try:
    import import8 as imp
except ImportError:
    imp=None


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(imp,'import8 backend missing')
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        old=app.DB;app.DB=Path(temp.name)/'synthetic.sqlite';self.addCleanup(setattr,app,'DB',old)
        env=patch.dict(os.environ,{'GUILD_PART04':'1','GUILD_PART08':'1'});env.start();self.addCleanup(env.stop)
        access.init();portfolio8.init();imp.init()
        roles={'uit':'uit','pres':'president','ka':'kau','chief':'kau','kb':'kau','ma':'member'}
        self.actors={l:{'login':l,'role':r} for l,r in roles.items()}
        with app.connect() as c:
            for l,r in roles.items():c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(l,r,'00','synthetic'))
            self.a=org.seed(c,'Synthetic Alpha',{'inn':'1234567894','registry_number':'IMP-A','subject_type':'organization','source':'Synthetic'})
            self.b=org.seed(c,'Synthetic Beta',{'inn':'1111111117','registry_number':'IMP-B','subject_type':'organization','source':'Synthetic'})
            c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('ma',self.a))
            for l,o in [('ka',self.a),('chief',self.a),('kb',self.b),('ma',self.a)]:access.seed_assignment(c,l,roles[l],'organization',o,approve=l=='chief')
            for l in ('uit','pres'):access.seed_assignment(c,l,roles[l],'global',None)
            self.demo=contracts.seed_demo(c,self.a,self.b,'ka','kb','ma','ma')
        self.c1,self.c2,self.c3=self.demo['contracts']
        self.source='Учебный источник'
    def call(self,who,path='',body=None,query=None):
        with app.connect() as c:
            return imp.get(c,self.actors[who],'/api/import8'+path,query or {}) if body is None else imp.post(c,self.actors[who],'/api/import8'+path,body)
    def ok(self,who,path='',body=None,status=200,query=None):
        code,d=self.call(who,path,body,query)[:2];self.assertEqual(code,status,d);return d
    def envelope(self,owner=None,source=None):
        return {'organization':owner or self.a,'source':source or self.source,'observed_at':'2027-01-01','coverage':'Synthetic contract test'}
    def row(self,**kw):
        return {'organization_inn':'1234567894','external_id':'PART3-DEMO-C1','price':'1100.00'}|kw
    def upload(self,rows,owner=None,source=None,status=201,raw=None,format='json',name=None):
        content=raw if raw is not None else json.dumps(rows,ensure_ascii=False).encode()
        return self.ok('uit','/upload',self.envelope(owner,source)|{'format':format,'name':name or ('test.'+format),'content_b64':base64.b64encode(content).decode()},status)
    def manual(self,rows,who='ka',owner=None,status=201):
        return self.ok(who,'/manual',self.envelope(owner)|{'rows':rows},status)
    def detail(self,b,who='ka'):
        return self.ok(who,f"/{b['id']}")
    def first(self,b,who='ka'):
        return self.detail(b,who)['rows'][0]
    def review(self,b,r,action='confirm',who='ka',status=200):
        return self.ok(who,f"/{b['id']}/rows/{r['id']}/review",{'action':action,'version':r['version'],'reason':'Synthetic review'},status)
    def test_exact_duplicate_file_and_changed_protected_value(self):
        b=self.upload([self.row()])
        again=self.upload([self.row()],status=200)
        self.assertEqual(b['id'],again['id'])
        self.assertNotIn('1100',json.dumps(self.detail(b,'uit')))
        old=self.first(b);self.assertEqual(old['state'],'staged');self.assertEqual(old['record_id'],self.c1)
        self.assertEqual(old['changes']['price'],{'old':'1000.00','new':'1100.00'})
        self.review(b,old,who='uit',status=403)
        reviewed=self.review(b,old)
        self.assertEqual(reviewed['state'],'proposal_created');self.assertTrue(reviewed['request_id'])
        self.review(b,old,status=409)
        with app.connect() as c:
            r=contracts.raw(c,self.c1,4);self.assertEqual(contracts.data(r)['price'],'1000.00')
            code,d=contracts.post(c,self.actors['ka'],f"/api/contracts/{self.c1}/changes/{reviewed['request_id']}/review",{'version':r['version'],'action':'confirm','reason':'bad'})
            self.assertEqual(code,403)
            code,d=contracts.post(c,self.actors['chief'],f"/api/contracts/{self.c1}/changes/{reviewed['request_id']}/review",{'version':r['version'],'action':'confirm','reason':'Independent'})
            self.assertEqual(code,200,d);self.assertEqual(contracts.data(contracts.raw(c,self.c1,4))['price'],'1100.00')
    def test_scope_and_wrong_owner_and_hidden_payload(self):
        b=self.upload([self.row(external_id='PART3-DEMO-C3',price='997.99'),self.row(organization_inn='1111111117',external_id='FOREIGN-ID',title='SECRET-FOREIGN')])
        d=self.detail(b);self.assertEqual([x['state'] for x in d['rows']],['quarantined','quarantined'])
        self.assertNotIn('997.99',json.dumps(d));self.assertNotIn('SECRET-FOREIGN',json.dumps(d));self.assertNotIn('PART3-DEMO-C3',json.dumps(d))
        self.assertEqual(self.call('kb',f"/{b['id']}")[0],404)
        self.assertEqual(self.call('ma')[0],403)
        self.assertEqual(self.ok('kb')['total'],0)
        self.manual([self.row()],who='kb',status=404)
        self.review(b,d['rows'][0],status=409)
    def test_registry_only_role_cannot_read_business_stage(self):
        b=self.upload([self.row()])
        with app.connect() as c:
            c.execute("INSERT INTO accounts(login,role,salt,hash) VALUES('registry','kau','00','synthetic')")
            access.seed_assignment(c,'registry','kau','registry',1)
        self.actors['registry']={'login':'registry','role':'kau'}
        self.assertEqual(self.ok('registry')['total'],0)
        self.assertEqual(self.call('registry',f"/{b['id']}")[0],404)
        self.manual([self.row()],who='registry',status=404)

    def test_csv_strict_duplicate_rows_and_invalid_inputs(self):
        csvdata='organization_inn,external_id,price\n1234567894,PART3-DEMO-C1,1300.00\n1234567894,PART3-DEMO-C1,1400.00\n'.encode()
        b=self.upload([],raw=csvdata,format='csv')
        self.assertTrue(all(x['state']=='quarantined' for x in self.detail(b)['rows']))
        for raw in (b'organization_inn,external_id,external_id\na,b,c',b'organization_inn,external_id,foo\na,b,c',b'organization_inn,external_id\na,b,c'):
            self.upload([],raw=raw,format='csv',status=400)
        b=self.upload([self.row(price='=HYPERLINK("https://example.test")')])
        self.assertEqual(self.first(b)['state'],'quarantined')
        self.upload([],raw=b'[{"organization_inn":"1234567894","external_id":"a","external_id":"b"}]',status=400)
    def test_stale_preview_and_atomic_failure(self):
        b=self.upload([self.row(price='1500.00')]);r=self.first(b)
        with app.connect() as c:c.execute('UPDATE co_meta SET version=version+1 WHERE entry_id=?',(self.c1,))
        self.review(b,r,status=409)
        self.assertEqual(self.first(b)['version'],r['version'])
        with app.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM co_requests').fetchone()[0],0)
    def test_new_draft_and_semantic_duplicate(self):
        row=self.row(external_id='NEW-TEST',title='Учебный договор 2',subject='Study',number='NEW-001',date='2027-01-01',customer='Synthetic',price='1000.00',currency='RUB',start='2027-01-01',end='2027-03-01')
        b=self.manual([row]);r=self.first(b)
        self.assertEqual(r['state'],'staged');self.assertTrue(r['candidates']);self.assertIsNone(r['record_id'])
        result=self.review(b,r);self.assertEqual(result['state'],'draft_created')
        with app.connect() as c:self.assertEqual(contracts.raw(c,result['record_id'],4)['workflow'],'draft')
        # Formatting difference must not produce another proposal or draft.
        b2=self.upload([row],raw=json.dumps([row],indent=2,ensure_ascii=False).encode())
        self.assertEqual(self.first(b2)['state'],'duplicate')
    def test_refresh_and_ownership_transfer_redaction(self):
        b=self.upload([self.row(price='1510.00')]);r=self.first(b)
        with app.connect() as c:c.execute('UPDATE co_meta SET version=version+1 WHERE entry_id=?',(self.c1,))
        self.review(b,r,status=409)
        refreshed=self.review(b,r,'refresh')
        self.assertEqual(refreshed['version'],r['version']+1);self.assertEqual(refreshed['base_version'],2)
        with app.connect() as c:c.execute('UPDATE co_meta SET organization=? WHERE entry_id=?',(self.b,self.c1))
        hidden=self.first(b)
        self.assertEqual(hidden['state'],'quarantined');self.assertNotIn('payload',hidden);self.assertNotIn('record_id',hidden)
        self.assertNotIn('1510.00',json.dumps(self.ok('ka',f"/{b['id']}/rows/{r['id']}")))
        self.assertNotIn('history',self.ok('ka',f"/{b['id']}/rows/{r['id']}"))
        self.review(b,refreshed,'return',status=404)

    def test_draft_evidence_failure_rolls_back_everything(self):
        row=self.row(external_id='ATOMIC-TEST',title='Synthetic new draft',subject='Study',number='ATOMIC-001',date='2027-01-01',customer='Synthetic',price='1000.00',currency='RUB',start='2027-01-01',end='2027-03-01')
        b=self.manual([row]);r=self.first(b)
        original=contracts.post
        def fail_file(c,u,path,data):
            if path.endswith('/files'):return 409,{'error':'Synthetic failure'}
            return original(c,u,path,data)
        with patch.object(contracts,'post',side_effect=fail_file):
            self.review(b,r,status=409)
        with app.connect() as c:
            self.assertIsNone(c.execute("SELECT entry_id FROM co_unique_keys WHERE kind='external' AND k2='ATOMIC-TEST'").fetchone())
            self.assertEqual(c.execute('SELECT count(*) FROM entries WHERE registry=4').fetchone()[0],3)
        self.assertEqual(self.first(b)['state'],'staged')
        self.assertEqual(self.first(b)['version'],r['version'])
        self.assertEqual(self.review(b,r)['state'],'draft_created')

    def test_batch_preview_query_count(self):
        one=self.upload([self.row()])
        rows=[self.row(external_id=f'LOAD-{i}',title='Учебный договор 2',subject='Study',number=f'LOAD-{i}',date='2027-01-01',customer='Synthetic',price='1000.00',currency='RUB',start='2027-01-01',end='2027-03-01') for i in range(500)]
        many=self.upload(rows)
        counts=[]
        for batch,amount in ((one,1),(many,500)):
            with app.connect() as c:
                trace=[];c.set_trace_callback(trace.append)
                code,d=imp.get(c,self.actors['ka'],f"/api/import8/{batch['id']}",{})
                c.set_trace_callback(None)
                self.assertEqual(code,200,d);self.assertEqual(len(d['rows']),amount);counts.append(len(trace))
        self.assertLessEqual(counts[1],counts[0]+5,counts)

    def test_dated_source_a_b_a_is_not_global_duplicate(self):
        def dated(price,day,status=201):
            content=json.dumps([self.row(price=price)],ensure_ascii=False).encode()
            return self.ok('uit','/upload',self.envelope()|{'observed_at':day,'format':'json','name':'test.json','content_b64':base64.b64encode(content).decode()},status)
        def confirm_batch(batch):
            record=self.first(batch)
            self.assertEqual(record['state'],'staged')
            reviewed=self.review(batch,record)
            with app.connect() as c:
                r=contracts.raw(c,self.c1,4)
                code,d=contracts.post(c,self.actors['chief'],f"/api/contracts/{self.c1}/changes/{reviewed['request_id']}/review",{'version':r['version'],'action':'confirm','reason':'Independent'})
                self.assertEqual(code,200,d)
        a=dated('1100.00','2027-01-01');confirm_batch(a)
        b=dated('1200.00','2027-01-02');confirm_batch(b)
        new_a=dated('1100.00','2027-01-03')
        self.assertNotEqual(a['id'],new_a['id'])
        row=self.first(new_a)
        self.assertEqual(row['state'],'staged')
        self.assertEqual(row['changes']['price'],{'old':'1200.00','new':'1100.00'})
        self.assertEqual(dated('1100.00','2027-01-03',200)['id'],new_a['id'])
        confirm_batch(new_a)
        unchanged=dated('1100.00','2027-01-04')
        self.assertIn(self.first(unchanged)['state'],{'unchanged','duplicate'})

    def test_legacy_batch_unique_key_migrates_without_losing_proof(self):
        batch=self.upload([self.row()])
        row=self.first(batch)
        # Reconstruct the earlier disposable Part8 pilot schema while keeping
        # its exact bytes and existing foreign-key child rows.
        with app.connect() as c:
            c.execute('PRAGMA foreign_keys=OFF')
            c.execute('BEGIN IMMEDIATE')
            c.execute(imp.BATCH_SCHEMA.replace('IF NOT EXISTS import_batches8','import_batches8_legacy').replace('UNIQUE(organization,source_key,observed_at,sha256)','UNIQUE(organization,source_key,sha256)'))
            c.execute('INSERT INTO import_batches8_legacy SELECT * FROM import_batches8')
            c.execute('DROP TABLE import_batches8')
            c.execute('ALTER TABLE import_batches8_legacy RENAME TO import_batches8')
            c.commit();c.execute('PRAGMA foreign_keys=ON')
        imp.init();imp.init()
        self.assertEqual(self.first(batch)['id'],row['id'])
        self.assertEqual(self.detail(batch)['sha256'],batch['sha256'])
        with app.connect() as c:
            self.assertIsNone(c.execute('PRAGMA foreign_key_check').fetchone())
            self.assertEqual(c.execute('PRAGMA foreign_keys').fetchone()[0],1)
            raw=c.execute('SELECT content FROM import_batches8 WHERE id=?',(batch['id'],)).fetchone()[0]
            self.assertEqual(imp.sha(raw),batch['sha256'])
        new=self.ok('uit','/upload',self.envelope()|{'observed_at':'2027-01-02','format':'json','name':'test.json','content_b64':base64.b64encode(raw).decode()},201)
        self.assertNotEqual(new['id'],batch['id'])
        self.assertEqual(self.first(new)['state'],'duplicate')

    def test_return_and_mode_gate_read_only(self):
        b=self.upload([self.row()]);r=self.first(b)
        done=self.review(b,r,'return');self.assertEqual(done['state'],'returned')
        self.review(b,r,status=409)
        with app.connect() as c:
            c.execute('PRAGMA query_only=ON')
            trace=[];c.set_trace_callback(trace.append)
            code,d=imp.get(c,self.actors['ka'],'/api/import8',{})
            self.assertEqual(code,200,d);self.assertLess(len(trace),30)
        with patch.dict(os.environ,{'GUILD_PART08':'0'}):self.assertEqual(self.call('pres')[0],403)

if __name__=='__main__':unittest.main()
