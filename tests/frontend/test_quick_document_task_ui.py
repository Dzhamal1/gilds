"""DOM event regression of the direct document-to-task form."""
import shutil
import subprocess
import unittest
from pathlib import Path

class QuickDocumentTaskUI(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node unavailable')
    def test_direct_document_task(self):
        subprocess.run(
            [shutil.which('node'), str(Path(__file__).with_suffix('.js'))],
            check=True,
        )
