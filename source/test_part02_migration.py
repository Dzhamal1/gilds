"""Upgrade an actual previous-schema synthetic copy; preserve original and recover separately."""
import base64, hashlib, os, pathlib, sqlite3, tempfile, unittest
import app, portal, organization as org

class MigrationCopy(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old_db=app.DB
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr,app,'DB',self.old_db)
        self.root=pathlib.Path(self.tmp.name)
        self.original=self.root/'old.sqlite3'
        self.copy=self.root/'migrated.sqlite3'
        app.DB=self.original
        portal.init()
        portal.add_user('old-apu','apu','synthetic-test-password')
        with app.connect() as c:
            self.card=app.create(c,{'registry':1,'title':'Учебная старая запись','source':'Синтетический источник','data':{'registry_number':'LEGACY-1','inn':'DEMO-OLD'}})
            c.execute('INSERT INTO scope VALUES(?,?)',('old-apu',self.card))
            self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name='org_meta'").fetchone())
        self.original_hash=hashlib.sha256(self.original.read_bytes()).hexdigest()
        self.copy_db(self.original,self.copy)

    @staticmethod
    def copy_db(src,dst):
        with sqlite3.connect(src,factory=app.ClosingConnection) as a, sqlite3.connect(dst,factory=app.ClosingConnection) as b:
            a.backup(b)

    def test_actual_previous_schema_migration_repeat_and_restore(self):
        app.DB=self.copy
        org.init()
        org.init()
        with app.connect() as c:
            u=c.execute("SELECT login,role FROM accounts WHERE login='old-apu'").fetchone()
            uri=f'/api/organizations/{self.card}'
            self.assertEqual(org.get(c,u,uri,{})[0],404) # prior unrestricted scope not implicitly accepted
            org.grant_scope(c,'old-apu',self.card)
            status,row=org.get(c,u,uri,{})
            self.assertEqual(status,200)
            self.assertEqual(row['data']['inn'],'DEMO-OLD')
            v=row['version']
            status,row=org.post(c,u,uri+'/edit',{'version':v,'changes':{'phone':'+70000000001'},'reason':'Учебная правка'})
            self.assertEqual(status,200,row)
            status,row=org.post(c,u,uri+'/files',{'version':row['version'],'name':'evidence.txt','mime':'text/plain','visibility':'internal','content_b64':base64.b64encode(b'training evidence').decode(),'reason':'Учебная копия'})
            self.assertEqual(status,200,row)
            version=row['version']
            fileid=row['files'][0]['id']
            self.assertEqual(org.post(c,u,uri+'/edit',{'version':v,'changes':{'phone':'+70000000002'},'reason':'Stale'})[0],409)
            self.assertEqual(org.get(c,u,uri,{})[1]['version'],version)
        restored=self.root/'restored.sqlite3'
        self.copy_db(self.copy,restored)
        app.DB=restored
        org.init()
        with app.connect() as c:
            u=c.execute("SELECT login,role FROM accounts WHERE login='old-apu'").fetchone()
            row=org.get(c,u,uri,{})[1]
            self.assertEqual(row['data']['phone'],'+70000000001')
            self.assertEqual(row['version'],version)
            self.assertTrue(row['history'])
            self.assertEqual(org.get(c,u,uri+f'/files/{fileid}',{})[1],b'training evidence')
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchone())
        self.assertEqual(hashlib.sha256(self.original.read_bytes()).hexdigest(),self.original_hash)

    def test_failed_upgrade_copy_can_be_replaced_from_original(self):
        app.DB=self.copy
        # Artificially incompatible table only in disposable copy, never the source.
        with app.connect() as c:c.execute('CREATE TABLE org_meta(wrong_column INTEGER)')
        with self.assertRaises(sqlite3.Error):org.init()
        self.assertEqual(hashlib.sha256(self.original.read_bytes()).hexdigest(),self.original_hash)
        restored=self.root/'recovered.sqlite3'
        self.copy_db(self.original,restored)
        app.DB=restored
        org.init()
        with app.connect() as c:
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('SELECT title FROM entries WHERE id=?',(self.card,)).fetchone()[0],'Учебная старая запись')
        self.assertEqual(hashlib.sha256(self.original.read_bytes()).hexdigest(),self.original_hash)

if __name__=='__main__':unittest.main()
