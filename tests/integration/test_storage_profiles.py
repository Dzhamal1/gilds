"""Проверки восстановления и версий только на локальных синтетических копиях."""
import contextlib, io, os, pathlib, shutil, sqlite3, tempfile, unittest
from unittest.mock import patch
import wizard as w

class StorageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.original_db=app.DB
        cls.env=patch.dict(os.environ,{},clear=False);cls.env.start()
        cls.seed=tempfile.TemporaryDirectory()
        cls.seed_db,_=w.init_part13(w.prepare(pathlib.Path(cls.seed.name)))

    @classmethod
    def tearDownClass(cls):
        import app
        app.DB=cls.original_db
        cls.seed.cleanup();cls.env.stop()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.work=w.prepare(pathlib.Path(self.temp.name))
        self.db=self.work/'pilot-part13.sqlite3'
        shutil.copyfile(self.seed_db,self.db)
    
    def version(self,db):
        with sqlite3.connect(db) as c:
            return c.execute('PRAGMA user_version').fetchone()[0]

    def test_fresh_version_and_unknown_refusal(self):
        self.assertEqual(self.version(self.db),1)
        with sqlite3.connect(self.db) as c:c.execute('PRAGMA user_version=9')
        with self.assertRaises(RuntimeError):w.bind(self.db,part13=True)

    def test_old_known_migration_preserves_source_and_personas(self):
        from storage_profile import version_info
        with sqlite3.connect(self.db) as c:
            c.execute('DROP TABLE guild_storage_schema')
            c.execute('PRAGMA user_version=0')
        present=self.db.read_bytes()
        p,_=w.backup(self.work,self.db)
        source=p.read_bytes()
        with sqlite3.connect(p) as c:
            allowed=c.execute('SELECT id,login,role,label FROM training_picker_people ORDER BY id').fetchall()
        dest=w.restore_selected_backup(self.work,p.name,migrate=True)
        self.assertEqual(version_info(dest)['version'],1)
        self.assertEqual(self.db.read_bytes(),present)
        self.assertEqual(p.read_bytes(),source)
        self.assertEqual(w.health(dest),w.health(self.db))
        with sqlite3.connect(dest) as c:
            self.assertEqual(c.execute('SELECT id,login,role,label FROM training_picker_people ORDER BY id').fetchall(),allowed)
        self.assertEqual(w.recovery_work(self.work,dest.parent.name),dest.parent)

    def test_selected_restore_works_without_current_database_and_keeps_old_copy(self):
        p,info=w.backup(self.work,self.db)
        before=p.read_bytes()
        self.db.write_bytes(b'broken synthetic fixture')
        self.assertEqual(w.backup_inventory(self.work)['count'],1)
        dest=w.restore_selected_backup(self.work,p.name)
        self.assertEqual(w.health(dest),info)
        self.assertEqual(self.db.read_bytes(),b'broken synthetic fixture')
        self.assertEqual(p.read_bytes(),before)
        second=w.restore_selected_backup(self.work,p.name)
        self.assertNotEqual(second,dest)
        self.assertTrue(dest.exists())

    def test_cli_selected_backup_survives_broken_current_database(self):
        import sys
        root=self.work/'root';old=root/'pilot-work-part13-demo'
        old.mkdir(parents=True)
        db=old/'pilot-part13.sqlite3';shutil.copyfile(self.seed_db,db)
        p,_=w.backup(old,db);self.assertEqual(w.backup_inventory(old)['count'],1)
        db.write_bytes(b'broken synthetic fixture')
        def invoke(*args):
            out=io.StringIO()
            with patch.object(w,'ROOT',root),patch.object(w,'manifest_check',return_value=1),patch.object(w,'package_profile',return_value='developer'),patch.object(w,'verified',return_value=True),patch.object(sys,'argv',['wizard.py','--part13','--demo-profile',*args]),contextlib.redirect_stdout(out):
                w.main()
            return out.getvalue()
        self.assertIn(p.name,invoke('--list-backups'))
        self.assertIn('--recovery-profile',invoke('--restore-backup',p.name))
        recovered=next((old/'recoveries').iterdir())
        self.assertIn('Версия учебной базы: 1',invoke('--recovery-profile',recovered.name,'--prepare-only'))
        self.assertEqual(db.read_bytes(),b'broken synthetic fixture')
        self.assertEqual(w.health(recovered/'pilot-part13.sqlite3'),w.health(self.seed_db))

    def test_legacy_recorded_backup_has_no_hash_but_valid_schema(self):
        import json
        p,_=w.backup(self.work,self.db)
        (self.work/'journal.jsonl').write_text(json.dumps({'event':'backup','result':'OK','detail':p.name})+'\n')
        self.assertFalse(w.backup_inventory(self.work)['items'][0]['sha256_recorded'])
        with sqlite3.connect(p) as c:
            c.execute('DROP TABLE guild_storage_schema');c.execute('PRAGMA user_version=0')
        dest=w.restore_selected_backup(self.work,p.name,migrate=True)
        self.assertEqual(self.version(dest),1)
        (dest.parent/'recovery.json').write_text('{}')
        with self.assertRaises(RuntimeError):w.recovery_work(self.work,dest.parent.name)

    def test_invalid_source_no_copy(self):
        p,_=w.backup(self.work,self.db)
        for name in ('../pilot-part13.sqlite3','unrecorded.sqlite3'):
            with self.assertRaises(RuntimeError):w.restore_selected_backup(self.work,name)
        p.write_bytes(b'broken synthetic fixture')
        with self.assertRaises(RuntimeError):w.restore_selected_backup(self.work,p.name)
        self.assertEqual(list((self.work/'recoveries').glob('*')),[])

    def test_migration_unknown_legacy_and_transaction_failure(self):
        with sqlite3.connect(self.db) as c:
            c.execute('DROP TABLE guild_storage_schema');c.execute('PRAGMA user_version=0')
            c.execute('CREATE TABLE unrelated_fixture(x)')
        p,_=w.backup(self.work,self.db)
        with self.assertRaises(RuntimeError):w.restore_selected_backup(self.work,p.name,migrate=True)
        self.assertEqual(list((self.work/'recoveries').glob('*')),[])
        # Reconstruct known E3 version 0, then fail after an additive write.
        with sqlite3.connect(self.db) as c:c.execute('DROP TABLE unrelated_fixture')
        p,_=w.backup(self.work,self.db)
        before=p.read_bytes()
        def bad(c):
            c.execute('CREATE TABLE partial_fixture(x)')
            raise RuntimeError('synthetic migration failure')
        with patch('storage_profile._install_v1',bad):
            with self.assertRaises(RuntimeError):w.restore_selected_backup(self.work,p.name,migrate=True)
        self.assertEqual(p.read_bytes(),before)
        self.assertEqual(list((self.work/'recoveries').glob('*')),[])
        self.assertEqual(self.version(p),0)

if __name__=='__main__':unittest.main()
