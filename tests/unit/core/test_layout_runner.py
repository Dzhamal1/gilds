"""Регрессия: распределение тестов по каталогам не меняет публичные идентификаторы."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from layout import TEST_ROOT


def load_runner():
    spec = importlib.util.spec_from_file_location('guild_test_runner', TEST_ROOT / 'run.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LayoutRunnerTests(unittest.TestCase):
    def test_group_discovery_and_public_selectors(self):
        runner = load_runner()
        unit = runner.test_names(runner.unit_dirs())
        self.assertIn('test_organization', unit)
        self.assertIn('test_dev_node', unit)
        self.assertIn('test_analytics15', unit)
        self.assertIn('test_access_ui', unit)
        self.assertNotIn('test_dom_acceptance', unit)
        self.assertNotIn('test_part13_launch', unit)
        # When source tests run in an isolated installation, integration files
        # are copied as well; the groups remain disjoint.
        integration = runner.test_names(runner.integration_dirs())
        self.assertIn('test_part13_launch', integration)
        self.assertIn('test_windows_bootstrap', integration)
        self.assertIn('test_dom_acceptance', integration)
        self.assertFalse(set(unit) & set(integration))
        self.assertEqual(len(unit), len(set(unit)))

    def test_duplicate_module_name_is_detected_before_loading(self):
        runner = load_runner()
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / 'a'
            b = Path(folder) / 'b'
            a.mkdir(); b.mkdir()
            (a / 'test_duplicate.py').write_text('', encoding='utf-8')
            (b / 'test_duplicate.py').write_text('', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'test_duplicate'):
                runner.test_names((a, b))
