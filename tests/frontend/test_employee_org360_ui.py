import pathlib,shutil,subprocess,unittest

class EmployeeOrg360UI(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node.js not installed')
    def test_dom_routes(self):
        subprocess.run(['node',str(pathlib.Path(__file__).with_suffix('.js'))],check=True)
