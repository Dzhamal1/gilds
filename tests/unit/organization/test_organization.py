import base64, json, tempfile, unittest, datetime
from pathlib import Path
import app, portal
try:
    import organization as org
except ImportError:
    org = None

class Organizations(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(org, 'organization backend not implemented')
        self.tmp=tempfile.TemporaryDirectory();self.old=app.DB;app.DB=Path(self.tmp.name)/'test.sqlite'
        self.addCleanup(self.tmp.cleanup);self.addCleanup(setattr,app,'DB',self.old)
        org.init()
        for login,role in [('apu','apu'),('kau','kau'),('member','member'),('other','member'),('pres','president'),('uit','uit')]:
            portal.add_user(login,role,'password-for-test-'+login)
        with app.connect() as c:
            self.a=org.seed(c,'Учебная А',{'inn':'1234567894','registry_number':'DEMO-1','subject_type':'organization','ogrn':'1234567890127','quality':'подтверждено','member_status':'действует','level_vv':2,'phone':'+71234567890','founders':'PRIVATE-FOUNDER','director':'Первый','source':'Учебный ввод'})
            self.b=org.seed(c,'Учебная Б',{'inn':'1111111117','registry_number':'DEMO-2','subject_type':'organization','source':'Учебный ввод'})
            c.executemany('INSERT INTO member_accounts VALUES(?,?,?)',[('member',self.a,1),('other',self.b,1)])
            for login,id in [('apu',self.a),('kau',self.a),('member',self.a),('other',self.b)]:org.grant_scope(c,login,id)
    def get(self,login,path='',query=None):
        with app.connect() as c:
            u=c.execute('SELECT login,role FROM accounts WHERE login=?',(login,)).fetchone()
            return org.get(c,u,'/api/organizations'+path,query or {})
    def post(self,login,path='',data=None):
        with app.connect() as c:
            u=c.execute('SELECT login,role FROM accounts WHERE login=?',(login,)).fetchone()
            return org.post(c,u,'/api/organizations'+path,data or {})
    def detail(self,login='apu',entry=None):
        code,d=self.get(login,'/'+str(entry or self.a));self.assertEqual(code,200,d);return d
    def mutate(self,kind,payload,login='apu',entry=None):return self.post(login,'/'+str(entry or self.a)+'/'+kind,payload)
    def test_scoped_projection_search_and_counts(self):
        self.assertEqual(self.get('apu')[1]['total'],1)
        self.assertEqual(self.get('kau',query={'q':['PRIVATE-FOUNDER']})[1]['total'],0)
        self.assertNotIn('founders',self.detail('kau')['data'])
        self.assertEqual(self.get('member','/'+str(self.b))[0],404)
        self.assertEqual(self.get('member',query={'q':['Учебная Б']})[1]['total'],0)
        self.assertEqual(self.get('pres')[1]['total'],2)
        self.assertFalse(self.detail('uit')['data']);self.assertNotEqual(self.detail('uit')['title'],'Учебная А')
    def test_file_download_rejects_incorrect_recorded_size(self):
        body={'version':self.detail()['version'],'name':'file.txt','mime':'text/plain','content_b64':'YWJj','visibility':'internal','reason':'Учебное доказательство'}
        code,r=self.mutate('files',body);self.assertEqual(code,200,r);fid=r['files'][-1]['id']
        with app.connect() as c:c.execute('UPDATE org_files SET size=100 WHERE id=?',(fid,))
        self.assertEqual(self.get('apu',f'/{self.a}/files/{fid}')[0],409)
        self.assertEqual(self.get('member',f'/{self.a}/files/{fid}')[0],404)
    def test_external_source_identifier_is_casefolded_for_cyrillic_source(self):
        code,row=self.mutate('edit',{'version':1,'changes':{'external_id':'EXT-UNICODE'},'reason':'Учебный источник'});self.assertEqual(code,200,row)
        body={'title':'Учебная новая','reason':'Учебный ввод','data':{'inn':'9876543210','registry_number':'DEMO-NEW','subject_type':'organization','source':'УЧЕБНЫЙ ВВОД','external_id':'EXT-UNICODE'}}
        self.assertEqual(self.post('apu','',body)[0],409)
        self.assertEqual(self.post('apu','',dict(body,data=dict(body['data'],source='Другой учебный источник')))[0],201)
    def test_create_protected_and_duplicate(self):
        data={'title':'Учебная В','reason':'Учебная выписка','data':{'inn':'9876543210','registry_number':'DEMO-3','subject_type':'organization','source':'Учебный ввод'}}
        self.assertEqual(self.post('member','',data)[0],403)
        bad=dict(data,data=dict(data['data'],level_vv=3));self.assertEqual(self.post('apu','',bad)[0],403)
        self.assertEqual(self.post('apu','',dict(data,data=dict(data['data'],inn='9876543211')))[0],400)
        code,r=self.post('apu','',data);self.assertEqual(code,201,r)
        self.assertEqual(self.detail('apu',r['id'])['data']['registry_number'],'DEMO-3')
        self.assertEqual(self.post('apu','',data)[0],409)
    def test_version_history_and_protected_request(self):
        v=self.detail()['version']
        code,r=self.mutate('edit',{'version':v,'changes':{'director':'Второй'},'reason':'Документ'});self.assertEqual(code,200,r)
        self.assertEqual(r['version'],v+1);self.assertEqual(r['data']['director'],'Второй');self.assertEqual(r['history'][-1]['changes']['director'],{'old':'Первый','new':'Второй'})
        self.assertEqual(self.mutate('edit',{'version':v,'changes':{'director':'Третий'},'reason':'Документ'})[0],409)
        self.assertEqual(self.mutate('edit',{'version':v+1,'changes':{'level_vv':3},'reason':'Документ'})[0],403)
        code,r=self.mutate('request',{'version':v+1,'kind':'levels','text':'Предлагаю изменение'});self.assertEqual(code,200,r)
        self.assertEqual(r['data']['level_vv'],2);self.assertEqual(r['requests'][-1]['state'],'pending')
        self.assertEqual(self.mutate('request',{'version':r['version'],'kind':'archive','text':'Обращение'},'member')[0],403)
        self.assertEqual(self.mutate('request',{'version':r['version'],'kind':'correction','text':'Обращение'},'member')[0],200)
        self.assertEqual(self.mutate('edit',{'version':r['version'],'changes':{'director':'X'},'reason':'X'},'uit')[0],403)
    def test_file_visibility_download_and_parent(self):
        text=b'fictional document'; v=self.detail()['version']
        body={'version':v,'name':'file.txt','mime':'text/plain','content_b64':base64.b64encode(text).decode(),'visibility':'internal','reason':'Учебный документ'}
        self.assertEqual(self.mutate('files',dict(body,name='../file.txt'))[0],400)
        code,r=self.mutate('files',body);self.assertEqual(code,200,r);fid=r['files'][-1]['id']
        self.assertEqual(self.get('apu',f'/{self.a}/files/{fid}')[1],text)
        self.assertEqual(self.get('member',f'/{self.a}/files/{fid}')[0],404)
        self.assertEqual(self.get('other',f'/{self.b}/files/{fid}')[0],404)
        self.assertFalse(self.detail('uit')['files'])
        code,r=self.mutate('files',dict(body,version=r['version'],visibility='member'));self.assertEqual(code,200,r)
        self.assertEqual(len(self.detail('member')['files']),1)
    def test_president_full_business_read_but_no_mutation_or_secrets(self):
        with app.connect() as c:
            r=c.execute('SELECT data FROM entries WHERE id=?',(self.a,)).fetchone();data=json.loads(r['data']);data['password']='HIDDEN-TECH-SECRET';data['api_token']='HIDDEN-TOKEN';c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.a))
            app.create(c,{'registry':9,'title':'Учебная запись','source':'Документ','data':{'organization':self.a,'nrs_number':'NRS-DETAIL'}})
            app.create(c,{'registry':20,'title':'Учебная выписка','source':'Документ','data':{'organization':self.a,'period':'2027','accrued':'10','paid':'5'}})
        d=self.detail('pres');self.assertEqual(d['data'].get('founders'),'PRIVATE-FOUNDER');self.assertEqual(d['data']['director'],'Первый');self.assertEqual(d['data']['phone'],'+71234567890')
        self.assertEqual(self.get('pres',query={'q':['PRIVATE-FOUNDER']})[1]['total'],1)
        self.assertEqual(d['data']['nrs'][0]['nrs_number'],'NRS-DETAIL');self.assertEqual(d['data']['nrs'][0]['quality'],'непроверено')
        self.assertEqual(d['data']['dues'][0]['paid'],'5.00');self.assertEqual(d['data']['dues'][0]['quality'],'непроверено')
        self.assertNotIn('HIDDEN-TECH-SECRET',json.dumps(d,ensure_ascii=False));self.assertNotIn('HIDDEN-TOKEN',json.dumps(d,ensure_ascii=False));self.assertEqual(self.get('pres',query={'q':['HIDDEN-TOKEN']})[1]['total'],0)
        self.assertEqual(d['history'][0]['reason'],'Учебная исходная запись');self.assertFalse(d['capabilities']['edit']);self.assertFalse(d['capabilities']['request']);self.assertFalse(d['capabilities']['upload'])
        code,r=self.mutate('files',{'version':1,'name':'restricted.txt','mime':'text/plain','content_b64':'YWJj','visibility':'internal','reason':'Учебный документ'});self.assertEqual(code,200,r)
        fid=r['files'][-1]['id'];self.assertEqual(self.get('pres',f'/{self.a}/files/{fid}')[1],b'abc');self.assertEqual(self.detail('pres')['files'][-1]['name'],'restricted.txt')
        self.assertEqual(self.mutate('request',{'version':r['version'],'kind':'levels','text':'Учебная заявка'})[0],200)
        self.assertEqual(self.detail('pres')['requests'][-1]['text'],'Учебная заявка')
        self.assertEqual(self.mutate('edit',{'version':r['version'],'changes':{'director':'Нельзя'},'reason':'Нет права'},'pres')[0],403)
        self.assertEqual(self.mutate('request',{'version':r['version'],'kind':'levels','text':'Нельзя'},'pres')[0],403)
        self.assertEqual(self.mutate('approve',{'version':r['version']},'pres')[0],404)
        self.assertEqual(self.post('pres','',{'title':'Нельзя','data':{},'reason':'Нет права'})[0],403)
        self.assertEqual(self.detail('pres')['data']['director'],'Первый')
    def test_external_id_removal_requires_correction_request(self):
        code,d=self.mutate('edit',{'version':1,'changes':{'external_id':'DEMO-EXT'},'reason':'Сверка источника'});self.assertEqual(code,200,d)
        v=d['version'];code,d=self.mutate('edit',{'version':v,'changes':{'external_id':None},'reason':'Убрать ID'})
        self.assertEqual(code,403);self.assertEqual(self.detail()['data']['external_id'],'DEMO-EXT');self.assertEqual(self.detail()['version'],v)
        self.assertEqual(self.mutate('request',{'version':v,'kind':'correction','text':'Предлагаю исправить ID'})[0],200)
    def test_unconfirmed_member_projection_excludes_unapproved_fields(self):
        with app.connect() as c:
            r=c.execute('SELECT data FROM entries WHERE id=?',(self.a,)).fetchone();data=json.loads(r['data']);data['quality']='непроверено';c.execute('UPDATE entries SET data=? WHERE id=?',(json.dumps(data),self.a))
            rid=app.create(c,{'registry':9,'title':'Учебная запись','source':'Документ','data':{'organization':self.a,'nrs_number':'CONFIRMED-NRS'}})
            c.execute("UPDATE entries SET status='Подтверждено' WHERE id=?",(rid,))
        d=self.detail('member');self.assertEqual(d['data']['nrs'][0]['nrs_number'],'CONFIRMED-NRS');self.assertNotIn('director',d['data']);self.assertNotIn('inn',d['data']);self.assertNotIn('phone',d['data'])
        self.assertNotIn('1234567894',json.dumps(d,ensure_ascii=False));self.assertNotIn('Первый',json.dumps(d,ensure_ascii=False))
        self.assertEqual(self.get('member',query={'q':['1234567894']})[1]['total'],0)
    def test_attachment_history_is_projected_by_visibility(self):
        body={'version':1,'name':'private.txt','mime':'text/plain','content_b64':'YWJj','visibility':'internal','reason':'Учебный документ'}
        code,d=self.mutate('files',body);self.assertEqual(code,200,d)
        self.assertEqual(d['history'][-1]['version'],2)
        self.assertIn('private.txt',json.dumps(d['history'][-1],ensure_ascii=False))
        self.assertNotIn('private.txt',json.dumps(self.detail('member')['history'],ensure_ascii=False))
    def test_nrs_history_does_not_disclose_unconfirmed_record(self):
        code,d=self.mutate('edit',{'version':1,'changes':{'nrs':[{'nrs_number':'SECRET-NRS','source':'Учебный источник'}]},'reason':'Новая запись'});self.assertEqual(code,200,d)
        self.assertEqual(len(d['data']['nrs']),1)
        self.assertIn('SECRET-NRS',json.dumps(d['history'][-1],ensure_ascii=False))
        self.assertNotIn('SECRET-NRS',json.dumps(self.detail('member'),ensure_ascii=False))
    def test_expired_revoked_assignment(self):
        with app.connect() as c:
            org.revoke_scope(c,'apu',self.a)
        self.assertEqual(self.get('apu')[1]['total'],0)
        self.assertEqual(self.get('apu',f'/{self.a}')[0],404)
        with app.connect() as c:
            org.grant_scope(c,'apu',self.a,'2020-01-01T00:00:00+00:00','2020-01-02T00:00:00+00:00')
        self.assertEqual(self.get('apu')[1]['total'],0)
    def test_member_binding_and_active_account(self):
        # Legacy scope alone and an erroneously inserted second active grant must not authorize.
        with app.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS member_accounts(login TEXT PRIMARY KEY,organization INTEGER,can_submit INTEGER)')
            c.execute('INSERT OR REPLACE INTO member_accounts VALUES(?,?,?)',('member',self.b,1))
        self.assertEqual(self.get('member',f'/{self.a}')[0],404)
        self.assertEqual(self.get('member',f'/{self.b}')[0],404)
        with app.connect() as c:
            c.execute('UPDATE member_accounts SET organization=? WHERE login=?',(self.a,'member'))
            c.execute('INSERT INTO org_scope(login,entry_id,starts_at,expires_at) VALUES(?,?,?,?)',('member',self.b,'2000-01-01T00:00:00+00:00','2099-01-01T00:00:00+00:00'))
        self.assertEqual(self.get('member',f'/{self.b}')[0],404)
        self.assertEqual(self.get('member',f'/{self.a}')[0],200)
        with app.connect() as c:c.execute("UPDATE accounts SET active=0 WHERE login='member'")
        self.assertEqual(self.get('member')[0],403)
    def test_linked_facts_and_rollback(self):
        for reg, data in [(9,{'organization':self.a,'nrs_number':'NRS-1','specialty':'Учебная'}),(20,{'organization':self.a,'period':'2027','accrued':'10','paid':'5'})]:
            with app.connect() as c:
                rid=app.create(c,{'registry':reg,'title':'Учебная запись','source':'Документ','data':data})
                c.execute("UPDATE entries SET status='Подтверждено' WHERE id=?",(rid,))
        d=self.detail('apu')['data'];self.assertEqual(d['nrs'][0]['nrs_number'],'NRS-1');self.assertEqual(d['dues'][0]['paid'],'5.00')
        self.assertNotIn('dues',self.detail('kau')['data'])
        before=self.detail()['version']
        code,_=self.mutate('edit',{'version':before,'changes':{'director':'Не должно сохраниться','nrs':[{'nrs_number':'NRS-2','source':'Учебный источник'},{'nrs_number':'NRS-1','source':'Учебный источник'}]},'reason':'Дубликат'})
        self.assertEqual(code,409);after=self.detail();self.assertEqual(after['version'],before);self.assertEqual(after['data']['director'],'Первый');self.assertEqual(len(after['data']['nrs']),1)
    def test_migration_preserves_legacy_and_no_implicit_scope(self):
        with app.connect() as c:
            rid=app.create(c,{'registry':1,'title':'Старая карточка','source':'учебная','data':{'inn':'DEMO-OLD','registry_number':'OLD'}})
            c.execute('INSERT INTO scope VALUES(?,?)',('apu',rid))
        org.init();org.init()
        self.assertEqual(self.get('apu',f'/{rid}')[0],404)
        with app.connect() as c:org.grant_scope(c,'apu',rid)
        self.assertEqual(self.detail('apu',rid)['data']['inn'],'DEMO-OLD')
        self.assertEqual(self.detail('apu',rid)['quality'],'непроверено')

if __name__=='__main__':unittest.main()
