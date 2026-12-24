"""Длительные проверки на Windows должны писать лог до завершения и иметь границы."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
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


if __name__ == '__main__':
    unittest.main()
