"""Полный автономный прогон всех поставляемых DOM-наборов, без браузера/сети."""
from pathlib import Path
import subprocess
import unittest

from dev_node import clean_node_env, node_for_test
from layout import TEST_ROOT

SOURCE = TEST_ROOT / 'frontend'


class DOMAcceptance(unittest.TestCase):
    def test_all_browserless_ui_scenarios(self):
        scripts = sorted(SOURCE.glob('test_*ui.js'))
        self.assertTrue(scripts, 'Набор DOM-тестов не найден')
        node = node_for_test(self)
        env = clean_node_env()
        for script in scripts:
            with self.subTest(script=script.name):
                run = subprocess.run([node, str(script)], cwd=SOURCE, env=env,
                                     capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
                self.assertEqual(run.returncode, 0, run.stdout + '\n' + run.stderr)
                print(f'DOM {script.name}: OK', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
