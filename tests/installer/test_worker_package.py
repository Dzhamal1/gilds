"""Изолированная приёмка облегчённого пакета; без установки Windows runtime."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def run_python(root, script, *args, timeout=90):
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(('GUILD_', 'PYTHON')):
            env.pop(key)
    env['PYTHONUTF8'] = '1'
    env['PYTHONUNBUFFERED'] = '1'
    return subprocess.run([sys.executable, '-B', str(root / script), *args], cwd=root,
                          env=env, capture_output=True, text=True, encoding='utf-8', timeout=timeout)


class WorkerPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='gilds-worker-fixtures-')
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cls.project = cls.base / 'developer fixture'
        cls.project.mkdir()
        # Явный список из исходного манифеста; изменения в текущей разработке
        # закрепляются только во временной фикстуре. Исходный манифест не меняется.
        original = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))
        names = {name for name in original['files'] if name.startswith(('source/', 'data/reference13/', 'tools/bootstrap/'))}
        names.update({'README.md', 'wizard.py', 'START_WINDOWS.cmd',
                      'tools/build_worker_package.py', 'tools/worker_verify.py'})
        names.update({'documents/acceptance/draft.md', 'tests/fake.py', 'tools/build_local_release.py'})
        hashes = {}
        for name in sorted(names):
            target = cls.project / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if (ROOT / name).is_file():
                shutil.copyfile(ROOT / name, target)
            elif name in {'documents/acceptance/draft.md', 'tests/fake.py'}:
                target.write_text('fixture only', encoding='utf-8')
            else:
                continue
            hashes[name] = digest_bytes(target.read_bytes())
        cls.source_manifest = cls.project / 'manifest.json'
        cls.source_manifest.write_text(json.dumps({'version': 'worker test fixture', 'files': hashes},
                                                   ensure_ascii=False), encoding='utf-8')
        cls.untracked = cls.project / 'source/core/untracked-local.sqlite3'
        cls.untracked.write_bytes(b'Private fixture must not enter ZIP')
        cls.archive = cls.base / 'worker.zip'

    def build(self, target):
        return run_python(self.project, 'tools/build_worker_package.py', '--output', str(target))

    def extract(self):
        target = Path(tempfile.mkdtemp(prefix='worker with spaces ', dir=self.base))
        if not self.archive.exists():
            result = self.build(self.archive)
            self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(self.archive) as z:
            z.extractall(target)
        return target

    def test_archive_is_runtime_only_and_reproducible(self):
        first = self.base / 'first.zip'
        second = self.base / 'second.zip'
        for p in (first, second):
            result = self.build(p)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(digest_bytes(first.read_bytes()), digest_bytes(second.read_bytes()))
        with zipfile.ZipFile(first) as z:
            names = set(z.namelist())
            self.assertEqual(len(names), len(z.namelist()))
            manifest = json.loads(z.read('manifest.json'))
            self.assertEqual(manifest['profile'], 'worker')
            self.assertEqual(names, set(manifest['files']) | {'manifest.json'})
            self.assertTrue({'wizard.py', 'README.md', 'START_WINDOWS.cmd', 'tools/worker_verify.py',
                             'tools/bootstrap/bootstrap_windows.ps1', 'tools/bootstrap/bootstrap_dependencies.json',
                             'source/layout.py', 'data/reference13/snapshot_manifest.json'} <= names)
            self.assertEqual(len([n for n in names if n.startswith('data/reference13/source_docs/') and n.endswith('.pdf')]), 3)
            self.assertEqual(z.read('README.md'), (self.project / 'README.md').read_bytes())
            self.assertNotIn('source/pilot.py', names)
            for name in names:
                self.assertFalse(name.startswith(('tests/', 'documents/', '.git', '.guild-runtime/', 'pilot-work')))
                self.assertFalse(name.endswith(('.db', '.sqlite3', '.pyc', '.log', '.zip')))
                self.assertFalse(name.startswith('tools/') and name not in {'tools/worker_verify.py', 'tools/bootstrap/bootstrap_windows.ps1', 'tools/bootstrap/bootstrap_dependencies.json'})
            for name, expected in manifest['files'].items():
                self.assertEqual(digest_bytes(z.read(name)), expected, name)

    def test_candidate_cannot_be_built_into_delivery_directory(self):
        output=self.project/'downloads'/'worker.zip'
        result=self.build(output)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(output.exists())

    def test_release_gate_requires_exact_manual_evidence(self):
        target=self.base/'gate-candidate.zip'
        self.assertEqual(self.build(target).returncode,0)
        verification=self.base/'gate-verified.json'
        verification.write_text(json.dumps({'manifest':digest_bytes(self.source_manifest.read_bytes()),'time':'2026-01-01T10:00:00+00:00'}))
        acceptance=self.base/'gate-acceptance.json'
        windows=self.base/'gate-windows.log';windows.write_text('SYNTHETIC TEST FIXTURE: Windows evidence')
        defender=self.base/'gate-defender.log';defender.write_text('SYNTHETIC TEST FIXTURE: Defender evidence')
        data={'schema':1,'archive_sha256':digest_bytes(target.read_bytes()),'source_manifest_sha256':digest_bytes(self.source_manifest.read_bytes()),
              'windows':{'passed':True,'tested_at':'2026-01-01T11:00:00+00:00','tester':'synthetic tester','platform':'Windows 11',
                         'evidence':windows.name,'sha256':digest_bytes(windows.read_bytes())},
              'defender':{'passed':True,'tested_at':'2026-01-01T11:01:00+00:00','tester':'synthetic tester','signatures':'synthetic version',
                          'protection_enabled':True,'active_threats':0,'evidence':defender.name,'sha256':digest_bytes(defender.read_bytes())},
              'approval':{'approved':True,'by':'synthetic approver','at':'2026-01-01T12:00:00+00:00'}}
        def gate():
            return run_python(self.project,'tools/build_worker_package.py','--check-release',str(target),
                              '--verification',str(verification),'--acceptance',str(acceptance))
        # Missing report, non-passed Defender, mismatch, changed evidence: fail closed.
        self.assertNotEqual(gate().returncode,0)
        for key in ('archive_sha256','source_manifest_sha256'):
            bad=dict(data,**{key:'0'*64})
            acceptance.write_text(json.dumps(bad))
            self.assertNotEqual(gate().returncode,0)
        acceptance.write_text(json.dumps(dict(data,defender=dict(data['defender'],protection_enabled=False))))
        self.assertNotEqual(gate().returncode,0)
        acceptance.write_text(json.dumps(data))
        result=gate();self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('RELEASE_GATE_OK',result.stdout)
        defender.write_text('altered synthetic evidence')
        self.assertNotEqual(gate().returncode,0)
        self.assertFalse((self.project/'downloads').exists())

    def test_worker_contains_only_current_frontend_pages(self):
        target = self.base / 'current-pages.zip'
        result = self.build(target)
        self.assertEqual(result.returncode, 0, result.stderr)
        with zipfile.ZipFile(target) as archive:
            names = set(archive.namelist())
            self.assertFalse(any(n.startswith('source/frontend/legacy/') for n in names))
            catalog = json.loads(archive.read('source/frontend/assets.json'))
            self.assertFalse(any(v.startswith('legacy/') for v in catalog.values()))
            self.assertEqual({n.removeprefix('source/frontend/') for n in names
                              if n.startswith('source/frontend/') and n != 'source/frontend/assets.json'},
                             set(catalog.values()))
            self.assertIn('source/frontend/shell/suite.html', names)
            self.assertIn('source/modules/legacy/admin_config.py', names)
        # Исторический интерфейс разработчика не изменяется сборщиком.
        original = json.loads((self.project / 'source/frontend/assets.json').read_text(encoding='utf-8'))
        self.assertEqual(original['admin_config.html'], 'legacy/admin_config.html')
        self.assertTrue((self.project / 'source/frontend/legacy/admin_config.html').is_file())

    def test_builder_detects_changed_runtime_and_never_uses_untracked_files(self):
        changed = self.project / 'source/layout.py'
        original = changed.read_bytes()
        bad = self.base / 'bad.zip'
        try:
            changed.write_bytes(original + b'\n# changed synthetic fixture\n')
            result = self.build(bad)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(bad.exists())
        finally:
            changed.write_bytes(original)

    def test_worker_check_prepare_reset_and_restore_in_fresh_tree(self):
        target = self.extract()
        result = run_python(target, 'wizard.py', '--part13', '--check-only')
        self.assertEqual(result.returncode, 0, result.stderr)
        work = target / 'pilot-work-part13'
        db = work / 'pilot-part13.sqlite3'
        self.assertFalse(db.exists(), 'Проверка должна использовать отдельную временную БД')
        stamp = json.loads((work / 'verified.json').read_text(encoding='utf-8'))
        self.assertEqual(stamp['profile'], 'worker')
        self.assertEqual(stamp['manifest'], digest_bytes((target / 'manifest.json').read_bytes()))
        self.assertIn('WORKER_SMOKE_OK', (work / 'verification.log').read_text(encoding='utf-8'))
        self.assertIn('WORKER_ROLE_PICKER_OK', (work / 'verification.log').read_text(encoding='utf-8'))
        self.assertNotIn('пароль:', result.stdout.lower(), 'Диагностика не печатает тестовые учётные данные')
        # Повторный запуск без указания режима: worker всегда открывает часть 13.
        result = run_python(target, 'wizard.py', '--prepare-only')
        self.assertEqual(result.returncode, 0, 'Не удалось создать местную учебную базу')
        self.assertTrue(db.is_file())
        with sqlite3.connect(db) as connection:
            self.assertEqual(connection.execute('SELECT marker FROM part13_training').fetchone()[0], 'gilds-part13-synthetic-v1')
            login, old_hash = connection.execute('SELECT login,hash FROM accounts WHERE active=1 ORDER BY login LIMIT 1').fetchone()
        self.assertTrue(list((work / 'backups').glob('*.sqlite3')))
        result = run_python(target, 'wizard.py', '--part13', '--reset-password', login)
        self.assertEqual(result.returncode, 0, 'Не удалось сбросить локальный учебный пароль')
        with sqlite3.connect(db) as connection:
            self.assertNotEqual(connection.execute('SELECT hash FROM accounts WHERE login=?', (login,)).fetchone()[0], old_hash)
        before = db.read_bytes()
        result = run_python(target, 'wizard.py', '--part13', '--restore-check')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(db.read_bytes(), before)
        self.assertTrue(list(work.glob('pilot-restored-*.sqlite3')))

    def test_worker_rejects_old_mode_developer_checkout_and_tampering(self):
        target = self.extract()
        for arguments in (('--part12', '--prepare-only'), ('--menu', '--check-only')):
            result = run_python(target, 'wizard.py', *arguments)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse(list(target.glob('pilot-work*')))
        tests = target / 'tests'
        tests.mkdir()
        try:
            result = run_python(target, 'wizard.py', '--part13', '--check-only')
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((target / 'pilot-work-part13/verified.json').exists())
        finally:
            tests.rmdir()
        work=target/'pilot-work-part13';work.mkdir(exist_ok=True)
        previous=work/'verified.json'
        previous.write_text(json.dumps({'manifest':digest_bytes((target/'manifest.json').read_bytes()),'profile':'worker'}))
        path = target / 'source/layout.py'
        path.write_bytes(path.read_bytes() + b'\n# tampered fixture\n')
        result = run_python(target, 'wizard.py', '--part13', '--check-only')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((target / 'pilot-work-part13/verified.json').exists())

    def test_powershell_worker_bootstrap_rejects_dev_tools_and_never_probes_node(self):
        shell = (shutil.which('powershell.exe') if sys.platform == 'win32' else None) or shutil.which('pwsh')
        if not shell:
            self.skipTest('PowerShell отсутствует')
        target = self.extract()
        env = dict(os.environ, GILD_WORKER_TEST_ROOT=str(target), GILD_WORKER_TEST_PYTHON=str(Path(sys.executable).resolve()))
        # Dot-source actual relocated bootstrap; tests run only installed Python, no downloads.
        script = r"""
$ErrorActionPreference='Stop'
. (Join-Path $env:GILD_WORKER_TEST_ROOT 'tools/bootstrap/bootstrap_windows.ps1')
if ((Assert-ProjectManifest $env:GILD_WORKER_TEST_ROOT) -cne 'worker') { throw 'Worker profile expected' }
$script:probes = 0
function Find-InstalledPython { $script:probes++; return $env:GILD_WORKER_TEST_PYTHON }
function Find-InstalledNode { throw 'Worker must not probe Node' }
function Ensure-PrivateNode { throw 'Worker must not install Node' }
try { Invoke-GuildBootstrap $env:GILD_WORKER_TEST_ROOT @('--offline','--dev-tools','--bootstrap-only'); throw 'No refusal' }
catch { if ($_.Exception.Message -like '*No refusal*') { throw } }
if ($script:probes -ne 0) { throw 'Dev tools were not rejected before Python probe' }
Invoke-GuildBootstrap $env:GILD_WORKER_TEST_ROOT @('--offline','--bootstrap-only')
if ($script:BootstrapExitCode -ne 0 -or $script:probes -ne 1) { throw 'Bootstrap failed' }
Write-Output 'WORKER_BOOTSTRAP_OK'
"""
        args = [shell, '-NoLogo', '-NoProfile', '-NonInteractive']
        if sys.platform == 'win32':
            args += ['-ExecutionPolicy', 'Bypass']
        result = subprocess.run([*args, '-Command', script], cwd=target, env=env, capture_output=True,
                                text=True, encoding='utf-8', errors='replace', timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('WORKER_BOOTSTRAP_OK', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
