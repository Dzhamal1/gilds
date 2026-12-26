"""Длительные проверки на Windows должны писать лог до завершения и иметь границы."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import wizard


class VerificationProgressTests(unittest.TestCase):
    def test_running_child_reports_progress_and_keeps_exit_code(self):
        with tempfile.TemporaryDirectory() as name:
            log=Path(name)/'verification.log'
            out=io.StringIO()
            code="import time; print('test_started',flush=True); time.sleep(.25); print('test_finished',flush=True); raise SystemExit(3)"
            with redirect_stdout(out):
                result=wizard.run_checked_stage([sys.executable,'-u','-c',code],log,'w',dict(os.environ),3,'fixture',.08)
            self.assertEqual(result.returncode,3)
            self.assertIn('test_started',log.read_text())
            self.assertIn('test_finished',log.read_text())
            self.assertIn('Проверка: fixture',out.getvalue())

    def test_timeout_preserves_partial_log(self):
        with tempfile.TemporaryDirectory() as name:
            log=Path(name)/'verification.log'
            code="import time; print('still_running',flush=True); time.sleep(10)"
            with redirect_stdout(io.StringIO()),self.assertRaises(subprocess.TimeoutExpired):
                wizard.run_checked_stage([sys.executable,'-u','-c',code],log,'w',dict(os.environ),.5,'fixture',.1)
            self.assertIn('still_running',log.read_text())


class VerificationReceiptTests(unittest.TestCase):
    def exercise(self, fail_at=None, mutate_at=None):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            work=root/'work';work.mkdir()
            manifest=root/'manifest.json'
            manifest.write_text('{"files":{}}', encoding='utf-8')
            verified=work/'verified.json'
            verified.write_text('{"manifest":"'+wizard.sha(manifest)+'"}', encoding='utf-8')
            stages=[]
            def run(*args, **kwargs):
                stages.append(args)
                if len(stages)==mutate_at:
                    manifest.write_text('{"files":{},"version":"changed"}', encoding='utf-8')
                return subprocess.CompletedProcess(args, 1 if len(stages)==fail_at else 0)
            with patch.object(wizard,'ROOT',root),patch.object(wizard,'manifest_check',return_value=1),patch.object(wizard,'run_checked_stage',side_effect=run),redirect_stdout(io.StringIO()):
                self.assertTrue(wizard.verified(work))
                if fail_at or mutate_at:
                    with self.assertRaises(RuntimeError):wizard.check(work)
                    self.assertFalse(wizard.verified(work))
                    self.assertFalse(verified.exists())
                else:
                    wizard.check(work)
                    self.assertTrue(wizard.verified(work))
                    self.assertEqual(len(stages),3)
    def test_failed_repeat_invalidates_previous_receipt(self):
        for stage in (1,2,3):
            with self.subTest(stage=stage):self.exercise(fail_at=stage)
    def test_manifest_mutated_during_verification_is_rejected(self):
        self.exercise(mutate_at=2)
    def test_fresh_success_receipt(self):
        self.exercise()
    def test_failed_initial_integrity_invalidates_previous_receipt(self):
        with tempfile.TemporaryDirectory() as name:
            work=Path(name)
            (work/'verified.json').write_text('{}', encoding='utf-8')
            with patch.object(wizard,'manifest_check',side_effect=RuntimeError('integrity')):
                with self.assertRaises(RuntimeError):wizard.check(work)
            self.assertFalse((work/'verified.json').exists())


class VerificationReceiptCLITests(unittest.TestCase):
    def fixture(self, root, profile):
        source=Path(wizard.__file__).resolve().parent
        shutil.copyfile(source/'wizard.py',root/'wizard.py')
        (root/'source').mkdir()
        shutil.copyfile(source/'source'/'layout.py',root/'source'/'layout.py')
        (root/'source'/'core').mkdir()
        shutil.copyfile(source/'source'/'core'/'launcher_lock.py',root/'source'/'core'/'launcher_lock.py')
        manifest=root/'manifest.json'
        manifest.write_text('{"files":{},"profile":"'+profile+'"}',encoding='utf-8')
        return manifest

    def receipt(self, root, directory, manifest, profile):
        work=root/directory;work.mkdir()
        (work/'verified.json').write_text('{"manifest":"'+wizard.sha(manifest)+'","profile":"'+profile+'"}',encoding='utf-8')
        return work/'verified.json'

    def run_check(self, root, *flags):
        return subprocess.run([sys.executable,'-B',str(root/'wizard.py'),*flags,'--check-only'],
                              cwd=root,capture_output=True,encoding='utf-8',timeout=10)

    def test_invalid_manifest_cli_invalidates_only_existing_targets(self):
        for profile, flags, expected, corruption in (
            ('developer',('--part13',),('pilot-work-part13',),None),
            ('worker',('--part13',),('pilot-work-part13',),'{'),
            ('worker',(),('pilot-work','pilot-work-part13'),'[]'),
            ('worker',(),('pilot-work','pilot-work-part13'),'{"profile":"unknown","files":{}}'),
            ('worker',(),('pilot-work','pilot-work-part13'),'{"profile":"worker","files":null}'),
            ('developer',('--part13','--demo-profile'),('pilot-work-part13-demo',),'{'),
        ):
            with self.subTest(profile=profile,flags=flags,corruption=corruption),tempfile.TemporaryDirectory() as name:
                root=Path(name);manifest=self.fixture(root,profile)
                original=manifest.read_bytes()
                directories=('pilot-work','pilot-work-part13','pilot-work-part13-demo','pilot-work-part02')
                receipts={directory:self.receipt(root,directory,manifest,profile) for directory in directories}
                if corruption is None:manifest.unlink()
                else:manifest.write_text(corruption,encoding='utf-8')
                self.assertNotEqual(self.run_check(root,*flags).returncode,0)
                manifest.write_bytes(original)
                for directory,receipt in receipts.items():
                    self.assertEqual(receipt.exists(),directory not in expected,directory)
                    self.assertFalse((receipt.parent/'wizard.lock').exists())

    def test_invalid_manifest_does_not_create_new_directory_or_follow_link(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);manifest=self.fixture(root,'worker')
            foreign=self.receipt(root,'unrelated',manifest,'worker')
            try:(root/'pilot-work').symlink_to(foreign.parent,target_is_directory=True)
            except OSError:self.skipTest('Ссылки на каталоги недоступны на этом стенде')
            manifest.write_text('{',encoding='utf-8')
            self.assertNotEqual(self.run_check(root).returncode,0)
            self.assertTrue(foreign.exists())
            self.assertFalse((root/'pilot-work-part13').exists())

    def test_invalid_manifest_respects_existing_work_lock(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);manifest=self.fixture(root,'developer')
            receipt=self.receipt(root,'pilot-work-part13',manifest,'developer')
            lock=receipt.parent/'wizard.lock';lock.write_text('active',encoding='utf-8')
            manifest.write_text('{',encoding='utf-8')
            result=self.run_check(root,'--part13')
            self.assertNotEqual(result.returncode,0)
            self.assertTrue(receipt.exists())
            self.assertEqual(lock.read_text(encoding='utf-8'),'active')
            self.assertIn('блокиров',result.stderr.lower())


if __name__ == '__main__':
    unittest.main()
