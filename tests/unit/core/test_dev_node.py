"""Необязательный Node: несовместимый PATH не должен ломать запуск приложения."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import dev_node


class OptionalNodeTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)

    def candidate(self, directory):
        path = self.root / directory
        path.mkdir()
        executable = path / ('node.exe' if os.name == 'nt' else 'node')
        executable.touch()  # Файл только для проверки поиска; запуска нет, subprocess подменён.
        return executable

    def test_old_broken_and_timed_out_node_do_not_hide_a_supported_one(self):
        old = self.candidate('old')
        broken = self.candidate('broken')
        timed = self.candidate('timed')
        good = self.candidate('good')
        env = {'PATH': os.pathsep.join(str(p.parent) for p in (old, broken, timed, good)),
               'NODE_OPTIONS': 'synthetic', 'NODE_PATH': 'synthetic', 'NODE_V8_COVERAGE': 'synthetic'}
        responses = [subprocess.CompletedProcess([], 0, 'v16.1.0\n', ''),
                     OSError('synthetic failed launch'), subprocess.TimeoutExpired([], 5),
                     subprocess.CompletedProcess([], 0, 'v22.24.0\n', '')]
        with patch.object(dev_node.subprocess, 'run', side_effect=responses) as run:
            self.assertEqual(dev_node.find_usable_node(env), str(good.resolve()))
        self.assertEqual(run.call_count, 4)
        for call in run.call_args_list:
            clean = call.kwargs['env']
            self.assertNotIn('NODE_OPTIONS', clean)
            self.assertNotIn('NODE_PATH', clean)
            self.assertNotIn('NODE_V8_COVERAGE', clean)
            self.assertLessEqual(call.kwargs['timeout'], 5)

    def test_incompatible_node_is_not_selected(self):
        old = self.candidate('old')
        with patch.object(dev_node.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, 'v16.0.0', '')):
            self.assertIsNone(dev_node.find_usable_node({'PATH': str(old.parent)}))

    def test_missing_node_is_deliberate_skip_unless_dev_tools_requested(self):
        with patch.object(dev_node, 'find_usable_node', return_value=None):
            with patch.dict(os.environ, {'GUILD_REQUIRE_NODE': '0'}):
                with self.assertRaises(unittest.SkipTest):
                    dev_node.node_for_test(self)
            with patch.dict(os.environ, {'GUILD_REQUIRE_NODE': '1'}):
                with self.assertRaises(AssertionError):
                    dev_node.node_for_test(self)


if __name__ == '__main__':
    unittest.main()
