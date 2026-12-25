"""Проверка памяти таблиц и совместимости существующих профильных реестров."""
import subprocess
import unittest

from frontend_paths import TEST_FRONTEND
from dev_node import clean_node_env, node_for_test


class EmployeeTableMemoryTests(unittest.TestCase):
    def run_js(self, name):
        result = subprocess.run(
            [node_for_test(self), str(TEST_FRONTEND / name)],
            capture_output=True, encoding='utf-8', text=True, timeout=60,
            env=clean_node_env(),
        )
        self.assertEqual(result.returncode, 0, result.stdout + '\n' + result.stderr)

    def test_return_to_list_and_scope(self):
        self.run_js('test_registry_table_ui.js')

    def test_explicit_filters_and_session_reset(self):
        for name in ('test_registry5_ui.js', 'test_shell_session_ui.js'):
            with self.subTest(name=name):
                self.run_js(name)

    def test_profile_lists(self):
        for name in (
            'test_workspace6_ui.js', 'test_membership7_ui.js',
            'test_portfolio8_ui.js', 'test_risks8_ui.js', 'test_control9_ui.js',
            'test_discipline10_ui.js', 'test_governance12_ui.js', 'test_finance11_ui.js',
        ):
            with self.subTest(name=name):
                self.run_js(name)
