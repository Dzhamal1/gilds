"""Проверка справки всех маршрутов и поведения диалога в переносимой DOM-среде."""
import subprocess
import unittest
from frontend_paths import TEST_FRONTEND
from dev_node import clean_node_env, node_for_test

class PageHelpDOMTests(unittest.TestCase):
    def test_route_help_and_modal(self):
        p = subprocess.run([node_for_test(self), str(TEST_FRONTEND / 'test_page_help_ui.js')],
                           capture_output=True, encoding='utf-8', text=True, timeout=30, env=clean_node_env())
        self.assertEqual(p.returncode, 0, p.stdout + '\n' + p.stderr)

    def test_assets_served_from_explicit_local_allowlist(self):
        from core_assets import local_asset
        for path, mime in (('/page-help.js', 'application/javascript'), ('/page-help.css', 'text/css')):
            response = local_asset(path, {5: True, 13: True})
            self.assertIsNotNone(response, path)
            self.assertIn(mime, response[1])
            self.assertTrue(response[0])
