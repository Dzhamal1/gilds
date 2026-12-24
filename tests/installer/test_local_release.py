"""Проверки инструмента разработчика на искусственном комплекте, без реальных файлов."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import build_local_release as release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.manifest = self.root / 'manifest.json'
        self.good = self.root / 'source.py'
        self.good.write_text('synthetic = True\n')
        self.manifest.write_text(json.dumps({'version':'candidate','files':{'source.py':release.digest(self.good)}}))
        for name, value in [('ROOT',self.root),('MANIFEST',self.manifest)]:
            context=patch.object(release,name,value);context.start();self.addCleanup(context.stop)
        self.verify = self.root / 'verified.json'
        self.acceptance = self.root / 'acceptance15.json'
        self.protocol()

    def protocol(self, changed=None):
        digest = release.digest(self.manifest)
        self.verify.write_text(json.dumps({'manifest':digest}))
        rows = {str(n):{'status':'deferred' if n==14 else 'not-tested' if n==18 else 'passed-tests'} for n in range(1,20)}
        if changed:rows.update(changed)
        self.acceptance.write_text(json.dumps({'manifest_sha256':digest,'results':rows,'browser':{}}))

    def test_exact_package_only_named_files(self):
        (self.root/'pilot-work-private').mkdir();(self.root/'pilot-work-private'/'secret.txt').write_text('never include')
        out = self.root/'archive.zip';release.package(out,self.verify,self.acceptance)
        with zipfile.ZipFile(out) as archive:
            self.assertEqual(set(archive.namelist()),{'manifest.json','source.py'})
            self.assertEqual(hashlib.sha256(archive.read('source.py')).hexdigest(), release.digest(self.good))
        with self.assertRaises(FileExistsError):release.package(out,self.verify,self.acceptance)

    def test_stale_manifest_and_incomplete_scenario_rejected(self):
        out = self.root/'archive.zip';self.good.write_text('changed')
        with self.assertRaises(RuntimeError):release.package(out,self.verify,self.acceptance)
        self.assertFalse(out.exists())
        release.prepare('next',[])
        with self.assertRaises(RuntimeError):release.package(out,self.verify,self.acceptance)
        self.protocol({'3':{'status':'failed'}})
        with self.assertRaises(RuntimeError):release.package(out,self.verify,self.acceptance)
        self.assertFalse(out.exists())

    def test_no_database_or_private_directories_or_path_escape(self):
        for name in ('../outside.txt','pilot-work-part13/credentials.txt','source/demo.sqlite3','manifest.json','C:/other.py','source/a.py:secret','./source.py','source//x.py','.env','.env.local','source/CON.txt','source/name.','Pilot-work-X/a.py'):
            with self.subTest(name=name),self.assertRaises(ValueError): release.checked_file(name)

    def test_clean_install_copy_uses_only_manifest_files(self):
        (self.root/'pilot-work-private').mkdir();(self.root/'pilot-work-private'/'secret.txt').write_text('never copy')
        (self.root/'unexpected.db').write_text('local working data')
        with tempfile.TemporaryDirectory() as name:
            destination=Path(name)
            self.assertEqual(release.copy_verified(destination),1)
            self.assertEqual({p.name for p in destination.iterdir()},{'manifest.json','source.py'})
            self.assertEqual((destination/'source.py').read_bytes(),self.good.read_bytes())
            with self.assertRaises(ValueError): release.copy_verified(destination)

    def test_explicit_relocation_preserves_manifest_without_duplicate(self):
        self.good.rename(self.root/'new.py')
        release.prepare('next', [], ['source.py=new.py'])
        self.assertEqual(set(release.check()['files']), {'new.py'})
        with self.assertRaises(ValueError): release.prepare('next', [], ['source.py=new.py'])

    def test_case_aliases_refused_before_packaging(self):
        with self.assertRaises(ValueError): release.prepare('next',['SOURCE.py'])
        data=json.loads(self.manifest.read_text());data['files']['SOURCE.py']=data['files']['source.py'];self.manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError): release.check()

    def test_nested_manifest_allowed_but_symlink_denied(self):
        directory=self.root/'data';directory.mkdir();nested=directory/'manifest.json';nested.write_text('{}')
        self.assertEqual(release.checked_file('data/manifest.json'),nested)
        linked=self.root/'link.py'
        try:linked.symlink_to(self.good)
        except (OSError,NotImplementedError):self.skipTest('Нет права создавать symlink на этой ОС')
        with self.assertRaises(ValueError):release.checked_file('link.py')


if __name__ == '__main__':unittest.main()
