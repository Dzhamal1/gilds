"""Existing synthetic educational Part3 SQLite copied and upgraded, original unchanged."""
import hashlib, os, pathlib, sqlite3, tempfile, unittest
import app, portal, organization, contracts

class Part04Migration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=app.DB;self.old_mode=os.environ.get('GUILD_PART04')
        self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old_db)
        self.addCleanup(self.restore_env)
        self.root=pathlib.Path(self.temp.name);self.old=self.root/'previous.sqlite3';self.copy=self.root/'new.sqlite3'
        os.environ.pop('GUILD_PART04',None);app.DB=self.old
        contracts.init()
        portal.add_user('migration-apu','apu','synthetic-migration-password');portal.add_user('migration-kau','kau','synthetic-migration-password')
        portal.add_user('migration-member','member','synthetic-migration-password')
        with app.connect() as c:
            a=organization.seed(c,'Учебная А',{'inn':'1234567894','registry_number':'DEMO-MIG-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            b=organization.seed(c,'Учебная Б',{'inn':'1111111117','registry_number':'DEMO-MIG-B','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            self.a,self.b=a,b
            c.execute('INSERT INTO member_accounts VALUES(?,?,1)',('migration-member',a))
            organization.grant_scope(c,'migration-apu',a);organization.grant_scope(c,'migration-kau',a);organization.grant_scope(c,'migration-member',a)
            # Old permissive scope deliberately ignored by new authorization.
            c.execute('INSERT INTO scope VALUES(?,?)',('migration-kau',b))
            self.o=app.create(c,{'registry':5,'title':'Старый объект','source':'Синтетика','data':{'address':'Учебный адрес'}})
            self.d=app.create(c,{'registry':4,'title':'Старый договор','source':'Синтетика','data':{'organization':a,'object':self.o,'eis_id':'DEMO-MIG-4'}})
        contracts.init()
        with app.connect() as c:
            self.entries=[tuple(x) for x in c.execute('SELECT * FROM entries ORDER BY id')]
            self.links=[tuple(x) for x in c.execute('SELECT * FROM co_links ORDER BY id')]
        self.hash=hashlib.sha256(self.old.read_bytes()).hexdigest()
        self.copy_db(self.old,self.copy)
    def restore_env(self):
        if self.old_mode is None:os.environ.pop('GUILD_PART04',None)
        else:os.environ['GUILD_PART04']=self.old_mode
    @staticmethod
    def copy_db(src,dst):
        with sqlite3.connect(src,factory=app.ClosingConnection) as a, sqlite3.connect(dst,factory=app.ClosingConnection) as b:a.backup(b)
    def verify_copy(self,db):
        import access
        os.environ['GUILD_PART04']='1';app.DB=db;access.init();access.init()
        with app.connect() as c:
            self.assertEqual([tuple(x) for x in c.execute('SELECT * FROM entries ORDER BY id')],self.entries)
            self.assertEqual([tuple(x) for x in c.execute('SELECT * FROM co_links ORDER BY id')],self.links)
            self.assertTrue(access.covers(c,{'login':'migration-kau','role':'kau'},4,entry_id=self.d))
            self.assertFalse(access.covers(c,{'login':'migration-kau','role':'kau'},1,entry_id=self.b))
            self.assertTrue(access.covers(c,{'login':'migration-member','role':'member'},1,entry_id=self.a))
            self.assertFalse(access.covers(c,{'login':'migration-member','role':'member'},1,entry_id=self.b))
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchone())
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(),self.hash)
    def test_existing_part3_scope_migration_repeat_restore(self):
        self.verify_copy(self.copy)
        recovered=self.root/'restore.sqlite3';self.copy_db(self.old,recovered);self.verify_copy(recovered)
    def test_revoked_scope_not_resurrected_by_reinitialize(self):
        import access
        self.verify_copy(self.copy)
        with app.connect() as c:
            # Simulate previous explicit revocation (admin mutation itself tested through API).
            c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='migration-kau'",(organization.now(),))
        access.init();access.init()
        with app.connect() as c:
            self.assertFalse(access.covers(c,{'login':'migration-kau','role':'kau'},4,entry_id=self.d))
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(),self.hash)
    def test_failed_upgrade_preserves_source_and_restore(self):
        import access
        self.verify_copy(self.copy)
        bad=self.root/'bad.sqlite3';self.copy_db(self.old,bad)
        with sqlite3.connect(bad,factory=app.ClosingConnection) as c:
            c.execute('CREATE TABLE access_appointments(wrong_column INTEGER)')
        app.DB=bad
        with self.assertRaises((sqlite3.Error,ValueError,RuntimeError)):access.init()
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(),self.hash)
        recovered=self.root/'after-failure.sqlite3';self.copy_db(self.old,recovered);self.verify_copy(recovered)
if __name__=='__main__':unittest.main()
