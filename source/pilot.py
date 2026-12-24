"""Local synthetic-data pilot launcher. No external network connections."""
import argparse, os, pathlib, getpass, subprocess, sys
os.umask(0o077)
root=pathlib.Path(__file__).resolve().parent
from layout import PROJECT_ROOT, TEST_ROOT, configure_imports
configure_imports()
p=argparse.ArgumentParser(description='Guild 6.0 pilot — synthetic pilot only')
p.add_argument('action',choices=['init','serve','test','backup'])
p.add_argument('--db',default=str(root/'pilot-data'/'pilot.sqlite3'))
p.add_argument('--destination')
p.add_argument('--port',type=int,default=8080)
a=p.parse_args(); raw_db=pathlib.Path(a.db)
if raw_db.is_symlink(): p.error('Use a dedicated non-symlink pilot database')
db=raw_db.resolve()
import part2_launch
if os.getenv('GUILD_PART06')=='1':p.error('Use wizard.py --part6 for Part 6; legacy launcher refused')
if os.getenv('GUILD_PART05')=='1':p.error('Use wizard.py --part5 for Part 5; legacy launcher refused')
if os.getenv('GUILD_PART04')=='1':p.error('Use wizard.py --part4 for Part 4; legacy launcher refused')
if os.getenv('GUILD_PART03')=='1':p.error('Use wizard.py --part3 for Part 3; legacy launcher refused')
if os.getenv('GUILD_PART02')=='1':p.error('Use wizard.py --part2 for Part 2; legacy launcher refused')
part2_launch.configure_offline(db,part2=False)
if a.action=='test':
 os.environ.pop('GUILD_DB',None)
 raise SystemExit(subprocess.call([sys.executable,str(TEST_ROOT/'run.py'),'unit'],cwd=PROJECT_ROOT,timeout=900))
if not db.name.startswith('pilot'): p.error('Use a dedicated pilot database named pilot*.sqlite3')
try:part2_launch.validate_database(db,part2=False)
except (RuntimeError,ValueError,OSError) as exc:p.error(str(exc))

import security, portal, suite as member
if a.action=='init':
 if db.exists(): p.error('Database already exists; initialization refused')
 # A piped password is used only by the isolated automated installation test.
 password=getpass.getpass('Пароль УИТ (12+ символов): ') if sys.stdin.isatty() else sys.stdin.readline().rstrip('\r\n')
 if len(password)<12:p.error('Password must contain at least 12 characters')
 db.parent.mkdir(parents=True,exist_ok=True); member.init(); portal.add_user('pilot-uit','uit',password); print('Создана тестовая база')
else:
 if not db.is_file(): p.error('Run init first')
 if a.action=='backup':
  if not a.destination:p.error('--destination required')
  print(security.backup(a.destination))
 else:
  member.init(); import threading; threading.Thread(target=member.admin_config.completion.automation.worker,args=(threading.Event(),),daemon=True).start(); server=security.ThreadingHTTPServer(('127.0.0.1',a.port),member.Handler); print(f'Тестовый портал: http://127.0.0.1:{server.server_port}',flush=True); server.serve_forever()
