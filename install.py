import sys, pathlib, subprocess
project=pathlib.Path(__file__).resolve().parent
root=project/'source'
if sys.version_info < (3,10): raise SystemExit('Python 3.10+ required')
def run(*args):
 # Unit runner has its own 900-second bound; leave time for cleanup.
 subprocess.run([sys.executable,str(root/'pilot.py'),*args],cwd=project,check=True,timeout=1000 if args[0]=='test' else 120)
run('test')
if not (root/'pilot-data'/'pilot.sqlite3').exists(): run('init')
else: print('Existing pilot database preserved.')
print('Start: python source/pilot.py serve')
