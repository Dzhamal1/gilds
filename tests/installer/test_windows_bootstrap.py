"""Контракт Windows-запуска и необязательная проверка PowerShell без сети."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from dev_node import clean_node_env, find_usable_node

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = ROOT / "tools" / "bootstrap"
HERE = Path(__file__).resolve().parent
PINS = {
    'amd64': ('python-3.14.11-amd64.zip', '3cc72b5a42e613a1927f9fcf8c595760164fb488ec86db37bda4d6c6f0e75d6e'),
    'win32': ('python-3.14.11-win32.zip', '5119eea8fb723aea86d537e346a30d7b8819454ccc3ebc16fd013f5cafffae55'),
    'arm64': ('python-3.14.11-arm64.zip', '4aebca86f3c049fbea42fc3b22991b5e8db01e6f9ec705e9d7b1253c649039af'),
}


class BootstrapContract(unittest.TestCase):
    def test_one_click_cmd_preserves_arguments_and_exit_status(self):
        cmd = (ROOT / 'START_WINDOWS.cmd').read_text(encoding='ascii')
        self.assertIn(r'%~dp0tools\bootstrap\bootstrap_windows.ps1', cmd)
        self.assertIn(r'documents\guides\START_LOCAL_TEST.md', cmd)
        self.assertIn('%*', cmd)
        self.assertIn('exit /b %rc%', cmd)
        self.assertNotIn('--part6 %*', cmd)
        self.assertNotIn('where py', cmd)

    def test_runtime_pins_match_official_install_manager_manifest(self):
        file = BOOTSTRAP / 'bootstrap_dependencies.json'
        self.assertTrue(file.is_file(), 'Отсутствуют закреплённые версии и SHA-256')
        lock = json.loads(file.read_text(encoding='utf-8'))
        self.assertEqual(lock['python']['version'], '3.14.11')
        self.assertEqual(lock['python']['minimum_version'], '3.10')
        self.assertEqual(lock['python']['source_manifest'],
                         'https://www.python.org/ftp/python/3.14.11/windows-3.14.11.json')
        self.assertEqual(set(lock['python']['packages']), set(PINS))
        for arch, (name, sha) in PINS.items():
            with self.subTest(arch=arch):
                pin = lock['python']['packages'][arch]
                self.assertEqual(pin['filename'], name)
                self.assertEqual(pin['url'], 'https://www.python.org/ftp/python/3.14.11/' + name)
                self.assertEqual(pin['sha256'], sha)
        self.assertEqual(lock['required_pypi'], [])
        self.assertIn('source/frontend/vendor', lock['runtime_assets'])
        self.assertTrue((ROOT / 'source/frontend/vendor').is_dir())

    def test_optional_node_pins_match_signed_official_release(self):
        lock = json.loads((BOOTSTRAP / 'bootstrap_dependencies.json').read_text(encoding='utf-8'))
        self.assertIn('node', lock, 'Нет закреплённого developer runtime Node')
        node = lock['node']
        self.assertEqual(node['version'], '22.24.0')
        self.assertEqual(node['release_page'], 'https://nodejs.org/en/blog/release/v22.24.0')
        expected = {
            'amd64': ('x64', 'f691be7921d1e32d13307f3ed4ef16958d2ea36b69586c5a51043cbd220ca825'),
            'win32': ('x86', '028b5b7034737b404997f65a9f594100d8cd39e0f138e0aaa56f2c991d16909d'),
            'arm64': ('arm64', '9f698fb1ce34f5441dda74f36bc1cc3a8ccc0b602117db17fc6c96544d6ed0ac'),
        }
        self.assertEqual(set(node['packages']), set(expected))
        for arch, (target, sha) in expected.items():
            self.assertEqual(node['packages'][arch]['url'], f'https://nodejs.org/dist/v22.24.0/win-{target}/node.exe')
            self.assertEqual(node['packages'][arch]['sha256'], sha)

    def test_bootstrap_has_integrity_gate_before_install_and_no_global_install(self):
        script = BOOTSTRAP / 'bootstrap_windows.ps1'
        self.assertTrue(script.is_file(), 'Отсутствует локальный bootstrap')
        code = script.read_text(encoding='utf-8-sig')
        self.assertIn('Invoke-GuildBootstrap', code)
        # Это лишь статическая проверка границы полномочий, не живой тест Windows.
        main = code.split('function Invoke-GuildBootstrap', 1)[1]
        self.assertLess(main.index('Assert-ProjectManifest'), main.index('Ensure-PrivatePython'))
        self.assertIn('Test-ArchiveHash', code)
        self.assertIn('Assert-RuntimeMatchesArchive', code)
        self.assertIn('ExtractToDirectory', code)
        self.assertNotIn('setx ', code.lower())
        self.assertNotIn('InstallAllUsers=', code)
        self.assertNotIn('pip install', code.lower())
        self.assertNotIn('SkipCertificateCheck', code)

    def test_bootstrap_never_downloads_dependencies(self):
        code = (BOOTSTRAP / 'bootstrap_windows.ps1').read_text(encoding='utf-8-sig')
        archive = code.split('function Get-VerifiedArchive', 1)[1].split('function Get-PlainFiles', 1)[0]
        self.assertNotIn('Invoke-WebRequest', archive)
        self.assertNotIn('Invoke-RestMethod', archive)
        self.assertIn('скачивание запрещено', archive.lower())
        self.assertNotIn('if ($Offline)', archive)
        self.assertIn('$offline = $true', code)

    def test_bootstrap_check_is_part_of_root_acceptance(self):
        tree = ast.parse((ROOT / 'wizard.py').read_text(encoding='utf-8'))
        check = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'check')
        strings = {n.value for n in ast.walk(check) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertIn('tests/run.py', strings)
        self.assertIn('integration', strings)
        self.assertTrue((ROOT / 'tests/integration/test_part15_acceptance.py').is_file())
        self.assertTrue((ROOT / 'tests/integration/test_dom_acceptance.py').is_file())
        self.assertTrue((HERE / 'test_windows_bootstrap.py').is_file())
        listing = subprocess.run([sys.executable, str(ROOT / 'tests/run.py'), 'integration', '--list'],
                                 cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertTrue({'test_windows_bootstrap', 'test_part15_acceptance', 'test_dom_acceptance'}
                        <= set(listing.stdout.splitlines()))


class PosixLauncher(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix' and shutil.which('sh'), 'POSIX shell не установлен')
    def test_start_defaults_to_current_mode_preserves_explicit_mode_and_exit_status(self):
        # Подменяем только запуск интерпретатора; мастер не открывает БД или браузер.
        with tempfile.TemporaryDirectory() as temp:
            python = Path(temp) / 'python3'
            python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\nexit 7\n', encoding='utf-8')
            python.chmod(0o700)
            env = dict(os.environ, PATH=temp + os.pathsep + os.environ.get('PATH', ''))
            cases = [
                (['--check-only'], ['--part13', '--check-only']),
                (['--part6', '--no-browser'], ['--part6', '--no-browser']),
                (['--menu'], ['--menu']),
                (['--help'], ['--help']),
                (['--part1', '--check-only'], ['--check-only']),
                (['--reset-password', 'login with spaces'], ['--part13', '--reset-password', 'login with spaces']),
            ]
            for supplied, expected in cases:
                with self.subTest(supplied=supplied):
                    run = subprocess.run(['sh', str(ROOT / 'start.sh'), *supplied], cwd=temp,
                                         env=env, capture_output=True, text=True, timeout=10)
                    self.assertEqual(run.returncode, 7, run.stderr)
                    self.assertEqual(run.stdout.splitlines(), ['wizard.py', *expected])
            rejected = subprocess.run(['sh', str(ROOT / 'start.sh'), '--part1', '--part2'],
                                      cwd=temp, env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(rejected.returncode, 1)
            self.assertEqual(rejected.stdout, '')


class PowerShellBootstrap(unittest.TestCase):
    def test_no_network_functional_harness(self):
        self.assertTrue((HERE / 'test_windows_bootstrap.ps1').is_file(), 'Нет автономного теста PowerShell')
        shell = (shutil.which('powershell.exe') if sys.platform == 'win32' else None) or shutil.which('pwsh')
        if not shell:
            self.skipTest('PowerShell отсутствует: статический контракт отдельно, Windows не подтверждён')
        args = [shell, '-NoLogo', '-NoProfile', '-NonInteractive']
        if sys.platform == 'win32':
            args += ['-ExecutionPolicy', 'Bypass']  # только процесс, GPO сохраняет приоритет
        args += ['-File', str(HERE / 'test_windows_bootstrap.ps1')]
        env = clean_node_env()
        env['GUILD_BOOTSTRAP_TEST_PYTHON'] = str(Path(sys.executable).resolve())
        env.pop('GUILD_BOOTSTRAP_TEST_NODE', None)
        node = find_usable_node(env)
        if node:
            env['GUILD_BOOTSTRAP_TEST_NODE'] = node
        run = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + '\n' + run.stderr)
        self.assertIn('GUILD_BOOTSTRAP_SELFTEST_OK', run.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
