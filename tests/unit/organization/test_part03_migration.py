"""Actual previous-schema synthetic SQLite copy migration, repeat, recovery and no mutation of original."""
import hashlib, pathlib, sqlite3, tempfile, unittest
import app, portal, organization

class Part03Migration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=app.DB
        self.addCleanup(self.temp.cleanup);self.addCleanup(setattr,app,'DB',self.old_db)
        self.root=pathlib.Path(self.temp.name)
        self.old=self.root/'part02.sqlite3';self.copy=self.root/'part03-copy.sqlite3'
        app.DB=self.old;organization.init()
        portal.add_user('migration-president','president','synthetic-migration-password')
        portal.add_user('migration-kau','kau','synthetic-migration-password')
        with app.connect() as c:
            self.a=organization.seed(c,'Учебная исходная организация',{'inn':'1234567894','registry_number':'DEMO-MIG','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            self.o=app.create(c,{'registry':5,'title':'Учебный старый объект','source':'Синтетика','data':{'address':'Учебный адрес'}})
            self.d=app.create(c,{'registry':4,'title':'Учебный старый договор','source':'Синтетика','data':{'organization':self.a,'object':self.o,'eis_id':'DEMO-OLD','price':'100.00','start':'2027-01-01','end':'2027-02-01'}})
            organization.grant_scope(c,'migration-kau',self.a)
            self.old_entries=[tuple(x) for x in c.execute('SELECT * FROM entries ORDER BY id')]
            self.old_links=[tuple(x) for x in c.execute('SELECT * FROM links ORDER BY entry_id,field')]
        self.hash=hashlib.sha256(self.old.read_bytes()).hexdigest()
        self.copy_db(self.old,self.copy)
    @staticmethod
    def copy_db(src,dst):
        with sqlite3.connect(src,factory=app.ClosingConnection) as a, sqlite3.connect(dst,factory=app.ClosingConnection) as b:a.backup(b)
    def verify_copy(self,db):
        import contracts
        app.DB=db;contracts.init();contracts.init()
        with app.connect() as c:
            self.assertEqual([tuple(x) for x in c.execute('SELECT * FROM entries ORDER BY id')],self.old_entries)
            self.assertEqual([tuple(x) for x in c.execute('SELECT * FROM links ORDER BY entry_id,field')],self.old_links)
            u=c.execute("SELECT login,role FROM accounts WHERE login='migration-president'").fetchone()
            status,d=contracts.get(c,u,f'/api/contracts/{self.d}',{})
            self.assertEqual(status,200,d);self.assertEqual(d['workflow'],'draft')
            self.assertEqual([x['id'] for x in d['objects']],[self.o])
            status,o=contracts.get(c,u,f'/api/objects/{self.o}',{})
            self.assertEqual(status,200,o);self.assertEqual([x['id'] for x in o['contracts']],[self.d])
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertFalse(c.execute('PRAGMA foreign_key_check').fetchone())
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(),self.hash)
    def test_upgrade_repeat_and_restore_previous_schema(self):
        self.verify_copy(self.copy)
        recovered=self.root/'recovered.sqlite3';self.copy_db(self.old,recovered)
        self.verify_copy(recovered)
    def test_upgrade_failure_does_not_change_source(self):
        import contracts
        # Discover first new table name on a throwaway successful copy.
        with sqlite3.connect(self.old,factory=app.ClosingConnection) as c:
            old_names={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        app.DB=self.copy;contracts.init()
        with sqlite3.connect(self.copy,factory=app.ClosingConnection) as c:
            new_names={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}-old_names
        self.assertTrue(new_names)
        # Simulate a conflicting, malformed migration table in separate copy.
        bad=self.root/'bad.sqlite3';self.copy_db(self.old,bad)
        with sqlite3.connect(bad,factory=app.ClosingConnection) as c:
            for n in sorted(new_names):
                # Names are derived only from our synthetic test schema.
                c.execute('CREATE TABLE "'+n.replace('"','""')+'"(bad_column INTEGER)')
        app.DB=bad
        with self.assertRaises((sqlite3.Error,ValueError,RuntimeError)):contracts.init()
        self.assertEqual(hashlib.sha256(self.old.read_bytes()).hexdigest(),self.hash)
        recovered=self.root/'after-failure.sqlite3';self.copy_db(self.old,recovered);self.verify_copy(recovered)

if __name__=='__main__':unittest.main()
