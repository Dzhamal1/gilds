"""Local synthetic-data pilot launcher. No external network connections."""
import argparse, os, pathlib, getpass, subprocess, sys
os.umask(0o077)
root=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser(description='Guild 6.0 pilot — synthetic pilot only')
p.add_argument('action',choices=['init','serve','test','backup'])
p.add_argument('--db',default=str(root/'pilot-data'/'pilot.sqlite3'))
p.add_argument('--destination')
p.add_argument('--port',type=int,default=8080)
a=p.parse_args(); db=pathlib.Path(a.db).resolve()
if a.action=='test': raise SystemExit(subprocess.call([sys.executable,'-m','unittest','discover','-v'],cwd=root))
if not db.name.startswith('pilot'): p.error('Use a dedicated pilot database named pilot*.sqlite3')
os.environ['GUILD_DB']=str(db)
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
