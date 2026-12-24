import base64, json, tempfile, unittest
from pathlib import Path
import app, portal, organization
try:
    import contracts as ct
except ImportError:
    ct=None

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(ct,'contracts backend missing')
        self.tmp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.tmp.name)/'test.sqlite'
        self.addCleanup(self.tmp.cleanup);self.addCleanup(setattr,app,'DB',self.old);ct.init()
        for login,role in [('m1','member'),('m2','member'),('ka','kau'),('ka2','kau'),('kb','kau'),('apu','apu'),('pres','president'),('uit','uit')]:portal.add_user(login,role,'synthetic-password-'+login)
        with app.connect() as c:
            self.a=organization.seed(c,'Учебная А',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Учебная выписка','quality':'подтверждено'})
            self.b=organization.seed(c,'Учебная Б',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Учебная выписка','quality':'подтверждено'})
            c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('m1',self.a),('m2',self.b)])
            for login,id in [('m1',self.a),('m2',self.b),('ka',self.a),('ka2',self.a),('kb',self.b),('apu',self.a)]:organization.grant_scope(c,login,id)
    def call(self,login,path,d=None,q=None):
        with app.connect() as c:
            u=c.execute('SELECT login,role FROM accounts WHERE login=?',(login,)).fetchone()
            return ct.get(c,u,'/api/'+path,q or {}) if d is None else ct.post(c,u,'/api/'+path,d)
    def ok(self,login,path,d=None,q=None,status=200):
        code,result=self.call(login,path,d,q)[:2];self.assertEqual(code,status,result);return result
    def seed(self):
        with app.connect() as c:return ct.seed_demo(c,self.a,self.b,'ka','kb','m1','m2')
    def create(self,type='contracts',login='m1',data=None):
        d={'organization':self.a,'source':'Учебный ввод'}
        d.update({'number':'DEMO-C','date':'2027-01-01','subject':'Работы','customer':'Учебный заказчик','price':'100.00','currency':'RUB','start':'2027-01-01','end':'2027-02-01'} if type=='contracts' else {'address':'Учебный адрес','region':'Учебный регион','work_type':'Ремонт'})
        d.update(data or {});return self.ok(login,type,{'title':'Учебная карточка','data':d,'reason':'Учебный документ'},status=201)
    def act(self,login,type,r,action,data=None,status=200):
        return self.ok(login,f'{type}/{r["id"]}/{action}',{'version':r['version'],'reason':'Учебное основание'}| (data or {}),status=status)
    def file(self,type,r,login='m1',visibility='member'):
        return self.act(login,type,r,'files',{'name':'договор.txt','mime':'text/plain','content_b64':'YWJj','visibility':visibility})
    def test_member_submission_requires_confirmed_object_and_evidence(self):
        draft=self.create();self.assertEqual(draft['workflow'],'draft');self.assertEqual(self.call('m1','contracts',{'title':'Чужая','data':{'source':'X','organization':self.b,'subject':'X'},'reason':'X'})[0],404)
        draft=self.file('contracts',draft);draft=self.act('m1','contracts',draft,'submit');self.assertEqual(draft['workflow'],'submitted')
        self.act('m1','contracts',draft,'edit',{'changes':{'subject':'X'}},403)
        self.act('ka','contracts',draft,'review',{'action':'confirm'},409)
        obj=self.file('objects',self.create('objects'));obj=self.act('m1','objects',obj,'submit');obj=self.act('ka','objects',obj,'review',{'action':'confirm'});self.assertEqual(obj['workflow'],'confirmed')
        draft=self.act('ka','contracts',draft,'links',{'action':'add','object_id':obj['id']});draft=self.act('ka','contracts',draft,'review',{'action':'confirm'});self.assertEqual(draft['workflow'],'confirmed');self.assertEqual(draft['data']['original_price'],'100.00')
        self.act('m1','contracts',draft,'edit',{'changes':{'price':'200'}},403)
        self.act('ka','contracts',draft,'links',{'action':'remove','object_id':obj['id']},409)
        self.assertEqual(self.ok('m1',f'objects/{obj["id"]}')['contracts'][0]['id'],draft['id'])
    def test_confirmation_rejects_damaged_evidence_without_advancing_version(self):
        draft=self.file('objects',self.create('objects'));draft=self.act('m1','objects',draft,'submit')
        fid=draft['files'][0]['id'];version=draft['version']
        with app.connect() as c:c.execute('UPDATE co_files SET content=? WHERE id=?',(b'bad',fid))
        self.act('ka','objects',draft,'review',{'action':'confirm'},409)
        fresh=self.ok('ka',f'objects/{draft["id"]}');self.assertEqual(fresh['workflow'],'submitted');self.assertEqual(fresh['version'],version)
        with app.connect() as c:c.execute('UPDATE co_files SET content=?,size=? WHERE id=?',(b'abc',99,fid))
        self.assertEqual(self.call('ka',f'objects/{draft["id"]}/files/{fid}')[0],409)
        self.act('ka','objects',draft,'review',{'action':'confirm'},409)
        with app.connect() as c:c.execute('UPDATE co_files SET size=? WHERE id=?',(3,fid))
        confirmed=self.act('ka','objects',draft,'review',{'action':'confirm'});self.assertEqual(confirmed['workflow'],'confirmed')
    def test_return_and_self_review_denial(self):
        d=self.create();d=self.act('m1','contracts',d,'submit');d=self.act('ka','contracts',d,'review',{'action':'return'});self.assertEqual(d['workflow'],'returned')
        member_view=self.ok('m1',f'contracts/{d["id"]}');self.assertEqual(member_view['history'][-1]['reason'],'Учебное основание')
        d=self.act('m1','contracts',d,'edit',{'changes':{'subject':'Уточнено'}});d=self.act('m1','contracts',d,'submit');self.assertEqual(d['workflow'],'submitted')
        self.assertIn('returned',json.dumps(self.ok('ka',f'contracts/{d["id"]}')['history']))
        x=self.create('objects',login='ka');x=self.file('objects',x,'ka');x=self.act('ka','objects',x,'submit');self.act('ka','objects',x,'review',{'action':'confirm'},403);x=self.act('ka2','objects',x,'review',{'action':'confirm'});self.assertEqual(x['workflow'],'confirmed')
    def test_shared_foreign_object_details_and_search(self):
        demo=self.seed();obj=demo['objects'][0];b=demo['contracts'][2]
        d=self.ok('m2',f'objects/{obj}');self.assertNotIn('organization',d['data']);self.assertFalse(d['history']);self.assertFalse(d['files']);self.assertEqual([x['id'] for x in d['contracts']],[b])
        d=self.ok('kb',f'objects/{obj}');self.assertNotIn('organization',d['data']);self.assertFalse(d['history']);self.assertFalse(d['files'])
        self.assertEqual(self.ok('m1','contracts',q={'q':['3000.00']})['total'],0)
        self.assertEqual(self.ok('pres','contracts',q={'q':['3000.00']})['total'],1)
    def test_shared_member_cannot_see_foreign_operator_file_or_history(self):
        demo=self.seed();obj=demo['objects'][0]
        with app.connect() as c:ct.grant_object_scope(c,'kb',obj)
        foreign=self.ok('kb',f'objects/{obj}')
        body={'name':'foreign-file.txt','mime':'text/plain','content_b64':'YWJj','visibility':'member'}
        self.act('kb','objects',foreign,'files',body,403)
        # An imported/older attachment without a known member audience must still fail closed.
        import hashlib
        with app.connect() as c:
            fid=c.execute('INSERT INTO co_files(entry_id,version,name,mime,size,sha256,visibility,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(obj,1,'foreign-file.txt','text/plain',3,hashlib.sha256(b'abc').hexdigest(),'member',b'abc','kb',organization.now(),'Чужая запись')).lastrowid
        foreign=self.act('kb','objects',foreign,'edit',{'changes':{'work_type':'Новая работа'}})
        a=self.ok('m1',f'objects/{obj}');self.assertNotIn('foreign-file.txt',json.dumps(a,ensure_ascii=False));self.assertEqual(self.call('m1',f'objects/{obj}/files/{fid}')[0],404)
        self.assertNotIn('Новая работа',json.dumps(a['history'],ensure_ascii=False))
        self.assertEqual(self.ok('pres',f'objects/{obj}')['files'][-1]['id'],fid)
        self.assertEqual(self.call('kb',f'objects/{obj}/files/{fid}')[0],404)
    def test_hidden_pending_link_cannot_bump_public_object_version(self):
        demo=self.seed();obj=demo['objects'][0];before=self.ok('m1',f'objects/{obj}')
        d=self.create(login='kb',data={'organization':self.b,'number':'DEMO-HIDDEN'});d=self.act('kb','contracts',d,'links',{'action':'add','object_id':obj})
        after=self.ok('m1',f'objects/{obj}');self.assertEqual(after['version'],before['version']);self.assertEqual(after['contracts'],before['contracts']);self.assertEqual(after['participants'],before['participants'])
        self.assertNotIn(str(d['id']),[str(x.get('contract_id')) for x in after.get('relation_history',[])])
        self.assertTrue(any(x.get('contract_id')==d['id'] for x in self.ok('pres',f'objects/{obj}')['relation_history']))
        self.assertEqual(d['objects'][0]['relation_type'],'contract_object');self.assertEqual(d['objects'][0]['link_version'],1)
    def test_previous_contract_cycle_rejected(self):
        a,b,_=self.seed()['contracts'];x=self.ok('ka',f'contracts/{a}')
        x=self.act('ka','contracts',x,'changes',{'kind':'correction','changes':{'previous_contract':b}});rid=x['requests'][-1]['id'];self.ok('ka2',f'contracts/{a}/changes/{rid}/review',{'version':x['version'],'action':'confirm','reason':'Учебное подтверждение'})
        y=self.ok('ka',f'contracts/{b}');self.act('ka','contracts',y,'changes',{'kind':'correction','changes':{'previous_contract':a}},400);self.act('ka','contracts',y,'changes',{'kind':'correction','changes':{'previous_contract':999999}},400)
    def test_shared_object_isolation(self):
        demo=self.seed();a1,a2,b=demo['contracts'];obj=demo['objects'][0]
        d=self.ok('m1',f'objects/{obj}');self.assertEqual({x['id'] for x in d['contracts']},{a1,a2});self.assertEqual({x['title'] for x in d['participants']},{'Учебная А','Учебная Б'});self.assertTrue(all('id' not in x for x in d['participants']))
        self.assertEqual(self.call('m1',f'contracts/{b}')[0],404)
        self.assertEqual(self.call('ka',f'contracts/{b}')[0],404)
        self.assertEqual(self.ok('m1','contracts')['total'],2);self.assertEqual(self.ok('pres','contracts')['total'],3)
        self.assertFalse(self.ok('uit',f'contracts/{b}')['data']);self.assertFalse(self.ok('apu',f'contracts/{a1}')['files'])
        self.assertEqual(self.call('m1',f'objects/{obj}/edit',{'version':d['version'],'changes':{'title':'X'},'reason':'X'})[0],403)
    def test_amendment_independent_review_freezes_original(self):
        a=self.seed()['contracts'][0];r=self.ok('ka',f'contracts/{a}');old=r['data']['price'];v=r['version']
        self.act('ka','contracts',r,'edit',{'changes':{'price':'500'}},403)
        p=self.act('ka','contracts',r,'changes',{'kind':'amendment','changes':{'price':'500.00','amendment_number':'DEMO-D1','amendment_date':'2027-02-01','source':'Учебное допсоглашение'}});req=p['requests'][-1];self.assertEqual(p['data']['price'],old);self.assertEqual(req['state'],'pending')
        route=f'contracts/{a}/changes/{req["id"]}/review';self.assertEqual(self.call('ka',route,{'version':p['version'],'action':'confirm','reason':'X'})[0],403)
        p=self.ok('ka2',route,{'version':p['version'],'action':'confirm','reason':'Учебная сверка'});self.assertEqual(p['data']['price'],'500.00');self.assertEqual(p['data']['original_price'],old);self.assertEqual(p['requests'][-1]['state'],'confirmed');self.assertGreater(p['version'],v)
        self.assertEqual(self.call('ka2',route,{'version':p['version'],'action':'confirm','reason':'X'})[0],409)
    def test_version_duplicate_link_and_revoke(self):
        demo=self.seed();a=demo['contracts'][0];obj=demo['objects'][0];r=self.ok('ka',f'contracts/{a}');self.act('ka','contracts',r,'links',{'action':'add','object_id':obj},409)
        r2=self.act('ka','contracts',r,'edit',{'changes':{'subject':'Новые работы'}});self.act('ka','contracts',r,'edit',{'changes':{'subject':'Устаревшая'}},409)
        with app.connect() as c:organization.revoke_scope(c,'ka',self.a)
        self.assertEqual(self.call('ka',f'contracts/{a}')[0],404)
        self.assertEqual(self.call('ka',f'objects/{obj}')[0],404)
        self.assertEqual(self.ok('pres',f'contracts/{a}')['data']['subject'],'Новые работы')
    def test_safe_file_and_history(self):
        draft=self.create();self.act('m1','contracts',draft,'files',{'name':'../x.txt','mime':'text/plain','content_b64':'YWJj','visibility':'member'},400)
        draft=self.file('contracts',draft);fid=draft['files'][-1]['id'];self.assertEqual(self.call('m1',f'contracts/{draft["id"]}/files/{fid}')[1],b'abc');self.assertEqual(self.call('m2',f'contracts/{draft["id"]}/files/{fid}')[0],404)
        self.assertEqual(self.call('pres',f'contracts/{draft["id"]}/files/{fid}')[1],b'abc')
    def test_legacy_migration_idempotence_and_no_confirmation(self):
        with app.connect() as c:
            o=app.create(c,{'registry':5,'title':'Старый объект','source':'fixture','data':{'address':'Адрес'}})
            a=app.create(c,{'registry':4,'title':'Старый договор','source':'fixture','data':{'organization':self.a,'object':o,'eis_id':'DEMO-LEGACY'}})
        ct.init();ct.init();d=self.ok('pres',f'contracts/{a}');self.assertEqual(d['workflow'],'draft');self.assertEqual(d['objects'][0]['id'],o);self.assertEqual(len(d['objects']),1)
        with app.connect() as c:self.assertIsNotNone(c.execute('SELECT 1 FROM links WHERE entry_id=? AND target_id=?',(a,o)).fetchone())

if __name__=='__main__':unittest.main()
