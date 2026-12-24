"""Структурные регрессии: расположение модулей, тестов и ресурсов UI."""
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import layout


class ProjectLayoutTests(unittest.TestCase):
    def test_functionality_and_tests_are_not_mixed(self):
        root = layout.PROJECT_ROOT
        self.assertTrue((root/'README.md').is_file())
        self.assertTrue((root/'START_WINDOWS.cmd').is_file())
        self.assertTrue((layout.TEST_ROOT/'unit').is_dir())
        self.assertTrue((layout.TEST_ROOT/'frontend').is_dir())
        self.assertTrue((layout.TEST_ROOT/'browser').is_dir())
        self.assertTrue((layout.TEST_ROOT/'integration').is_dir())
        self.assertEqual(list(layout.SOURCE_ROOT.rglob('test_*.py')), [])
        self.assertEqual(list(layout.SOURCE_ROOT.rglob('test_*.js')), [])
        self.assertEqual(list(root.glob('test_*')), [])
        self.assertEqual({p.name for p in layout.SOURCE_ROOT.glob('*.py')}, {'layout.py','pilot.py'})

    def test_canonical_module_locations_and_no_duplicate_names(self):
        modules = {}
        for folder in layout.MODULE_DIRS:
            self.assertTrue(folder.is_dir(), folder)
            for path in folder.glob('*.py'):
                self.assertNotIn(path.stem, modules, f'Две реализации одного модуля: {path.stem}')
                modules[path.stem] = path
        layout.configure_imports(include_tests=True)
        for name in ('app','suite','access','contracts','membership7','finance11_loans','exchange13','reference13'):
            with self.subTest(name=name):
                item=importlib.import_module(name)
                self.assertEqual(Path(item.__file__).resolve(), modules[name].resolve())
                self.assertIs(item,importlib.import_module(name))
        for folder in layout.MODULE_DIRS:
            self.assertEqual(sys.path.count(str(folder)),1)

    def test_web_paths_are_exact_and_all_assets_are_accounted_for(self):
        root = layout.FRONTEND_ROOT
        assets=layout.asset_catalog()
        files = {path.relative_to(root).as_posix() for path in root.rglob('*')
                 if path.is_file() and path.name!='assets.json'}
        self.assertEqual(set(assets.values()), files)
        self.assertEqual(len(set(assets.values())), len(assets))
        self.assertEqual(layout.web_file('suite.html'),root/'shell/suite.html')
        self.assertEqual(layout.web_file('org.js'),root/'modules/organization/org.js')
        self.assertTrue(layout.web_file('vendor/echarts.common-6.1.0.min.js').is_file())
        for name in ('../wizard.py','unknown.js','modules/organization/org.js'):
            with self.subTest(name=name),self.assertRaises(KeyError):layout.web_file(name)

    def test_bad_asset_map_fails_without_reading_elsewhere(self):
        import core_assets
        for path in ('../wizard.py','shell\\suite.html','C:/other.html','./shell/suite.html'):
            with self.subTest(path=path),patch.object(layout,'asset_catalog',return_value={'suite.html':path}):
                with self.assertRaises(ValueError): layout.web_file('suite.html')
                self.assertIsNone(core_assets.local_asset('/',{n:True for n in range(2,14)}))


if __name__ == '__main__':
    unittest.main()
