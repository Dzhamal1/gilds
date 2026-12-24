"""One-start offline training launcher, built on Guild 6.0 Admin Build.
No production data, no external connectors, bind only to loopback."""
import argparse, contextlib, datetime as dt, getpass, hashlib, json, os, pathlib, secrets
import shutil, sqlite3, subprocess, sys, threading, time, urllib.request, webbrowser
ROOT=pathlib.Path(__file__).resolve().parent
VERSION="7.0 — Единый комплекс / кандидат на приёмку"
SOURCE=ROOT/"source"
os.umask(0o077)
sys.path.insert(0,str(SOURCE))
def stamp(): return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(p):
 with open(p,"rb") as f: return hashlib.file_digest(f,"sha256").hexdigest() if hasattr(hashlib,"file_digest") else hashlib.sha256(f.read()).hexdigest()
def manifest_check():
 m=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
 for name,digest in m["files"].items():
  p=ROOT/name
  if p.is_symlink() or not p.is_file() or ROOT not in p.resolve().parents or sha(p)!=digest:
   raise RuntimeError("Нарушена целостность: "+name)
 return len(m["files"])
def prepare(work):
 work=pathlib.Path(work)
 if work.is_symlink(): raise RuntimeError("Каталог не должен быть ссылкой")
 work.mkdir(mode=0o700,parents=True,exist_ok=True)
 if shutil.disk_usage(work).free<64*1024*1024: raise RuntimeError("Менее 64 МБ свободного места для учебной базы")
 return work
def diary(work, event, result="OK", detail=""):
 with open(work/"journal.jsonl","a",encoding="utf-8") as f:
  f.write(json.dumps({"time":stamp(),"event":event,"result":result,"detail":detail},ensure_ascii=False)+"\n")
@contextlib.contextmanager
def lock(work):
 file=work/"wizard.lock"
 try: fd=os.open(file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
 except FileExistsError: raise RuntimeError("Мастер уже запущен или остался файл блокировки. Закройте работающий экземпляр. После аварии УИТ должен убедиться в остановке процесса до удаления блокировки.")
 try:
  with os.fdopen(fd,"w") as f:f.write(str(os.getpid()))
  yield
 finally:file.unlink(missing_ok=True)
def bind(db):
 os.environ["GUILD_DB"]=str(db)
 os.environ["GUILD_PILOT_OFFLINE"]="1"
 for key in ("GUILD_AI_ENDPOINT","GUILD_AI_MODEL","GUILD_AI_KEY"):os.environ.pop(key,None)
 import app, suite as admin_config, portal
 app.DB=pathlib.Path(db)
 return app,admin_config,portal
def passphrase():
 while True:
  p=getpass.getpass("Придумайте пароль УИТ (не менее 12 символов): ")
  if len(p)<12: print("Пароль слишком короткий.");continue
  if p!=getpass.getpass("Повторите пароль: "):print("Пароли не совпадают.");continue
  return p
def seed(app):
 def add(c,reg,title,data,deadline=None):
  return app.create(c,{"registry":reg,"title":"УЧЕБНЫЙ: "+title,"source":"Синтетические данные мастера 6.2","data":data,"deadline":deadline})
 with app.connect() as c:
  a=add(c,1,"Организация А",{"registry_number":"DEMO-A","inn":"DEMO-A"})
  b=add(c,1,"Организация Б",{"registry_number":"DEMO-B","inn":"DEMO-B"})
  obj=add(c,5,"Учебный объект",{"address":"Условный адрес, не реальный объект","object_code":"DEMO-OBJECT"})
  customer=add(c,6,"Учебный заказчик",{"inn":"DEMO-CUSTOMER"})
  contract=add(c,4,"Учебный договор",{"organization":a,"object":obj,"customer":customer,"eis_id":"DEMO-CONTRACT","price":"100000","end":"2020-01-01"})
  add(c,11,"Учебное несоответствие",{"organization":a,"contract":contract,"requirement":"Учебная проверка","remedy":"Представить учебный документ"})
  add(c,12,"Учебный риск",{"organization":a,"contract":contract,"likelihood":2,"impact":3,"measure":"Проверить срок"})
  add(c,22,"Учебное поручение Президента",{"organization":a,"result":"Учебный результат"}, "2020-01-01")
  add(c,23,"Учебное поручение ГД",{"result":"Подготовить учебный отчёт"})
def init(work,password):
 db=work/"pilot.sqlite3"
 if db.exists() or db.is_symlink():raise RuntimeError("База уже существует, повторное создание запрещено")
 # Build into an isolated temporary database. Publish only after successful integrity check.
 tmp=work/("pilot-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp);admin.init();portal.add_user("pilot-uit","uit",password);seed(app)
  health(tmp)
  # link refuses to overwrite an existing destination, even if another process created it.
  if os.name=="nt":os.rename(tmp,db) # Windows rename never replaces existing destination.
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created synthetic training database")
 finally:tmp.unlink(missing_ok=True)
 return db
def health(db):
 db=pathlib.Path(db)
 if db.is_symlink() or not db.is_file():raise RuntimeError("Учебная база отсутствует либо является ссылкой")
 c=sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)
 try:
  if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise RuntimeError("Не пройдена проверка целостности БД")
  if c.execute("PRAGMA foreign_key_check").fetchone():raise RuntimeError("Не пройдена проверка связей БД")
  return {"integrity":"OK","cards":c.execute("SELECT COUNT(*) FROM entries").fetchone()[0],"accounts":c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]}
 finally:c.close()
def backup(work,db):
 health(db)
 folder=work/"backups"
 if folder.is_symlink():raise RuntimeError("Каталог копий не должен быть ссылкой")
 folder.mkdir(mode=0o700,exist_ok=True)
 if shutil.disk_usage(folder).free<max(64*1024*1024,db.stat().st_size*3):raise RuntimeError("Недостаточно места для резервной копии")
 p=folder/("pilot-"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(4)+".sqlite3")
 fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 try:
  with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as src, contextlib.closing(sqlite3.connect(p,timeout=10)) as dst:src.backup(dst)
  info=health(p)
  diary(work,"backup",detail=p.name)
  return p,info
 except Exception:
  p.unlink(missing_ok=True);raise
def check(work):
 n=manifest_check();print(f"Целостность комплекта: {n} файлов OK")
 log=work/"verification.log"
 env=os.environ.copy();env["PYTHONUTF8"]="1";env["PYTHONIOENCODING"]="utf-8";env["PYTHONUNBUFFERED"]="1";env["NO_PROXY"]="127.0.0.1,localhost";env["no_proxy"]=env["NO_PROXY"]
 for name in ("GUILD_DB","GUILD_TOKEN"):env.pop(name,None)
 print("Этап 1/3: исходные тесты и проверка установки",flush=True)
 with open(log,"w",encoding="utf-8") as f:
  r=subprocess.run([sys.executable,str(ROOT/"verify_install.py")],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=300)
 if r.returncode:
  diary(work,"verification","FAIL","See verification.log");raise RuntimeError("Проверка не пройдена: см. verification.log")
 print("Этап 2/3: проверка мастера, базы и резервных копий",flush=True)
 with open(log,"a",encoding="utf-8") as f:
  extra=subprocess.run([sys.executable,str(ROOT/"test_wizard.py")],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=180)
 if extra.returncode:
  diary(work,"verification","FAIL","Wizard test failure; see verification.log");raise RuntimeError("Тесты мастера не пройдены: см. verification.log")
 print("Этап 3/3: расширенные испытания (несколько минут)",flush=True)
 with open(log,"a",encoding="utf-8") as f:
  extended=subprocess.run([sys.executable,str(ROOT/"extended_check.py"),str(work/"extended-results.json")],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900)
 if extended.returncode:
  diary(work,"verification","FAIL","Extended regression test failure; see verification.log");raise RuntimeError("Расширенные тесты не пройдены: см. verification.log")
 diary(work,"verification",detail="Unit, HTTP, auth, recovery, wizard and extended regression tests")
 (work/"verified.json").write_text(json.dumps({"manifest":sha(ROOT/"manifest.json"),"time":stamp()}),encoding="utf-8")
 print("Автотесты, вход, выход, расширенные испытания и восстановление: OK")
def verified(work):
 try:return json.loads((work/"verified.json").read_text())["manifest"]==sha(ROOT/"manifest.json")
 except (OSError,ValueError,KeyError):return False
def new_account(work,db):
 app,admin,portal=bind(db)
 print("Выберите код роли (доступ только учебный):")
 for k,v in portal.ROLES.items():print(k,"—",v["name"])
 role=input("Код роли: ").strip()
 if role not in portal.ROLES:raise ValueError("Неизвестная роль")
 name=input("Логин (латинские буквы, цифры, дефис): ").strip()
 import re
 if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",name):raise ValueError("Некорректный логин")
 login="training-"+name
 password=secrets.token_urlsafe(24)
 # For member account choose explicit synthetic organization, never grant both.
 org=None
 if role=="member":
  with app.connect() as c:
   rows=c.execute("SELECT id,title FROM entries WHERE registry=1 AND source IN ('Синтетические данные мастера 6.1','Синтетические данные мастера 6.2') ORDER BY id").fetchall()
  for row in rows:print(row["id"],row["title"])
  org=int(input("ID учебной организации: "))
  if org not in [r["id"] for r in rows]:raise ValueError("Организация не учебная")
  # Create account and membership in the same transaction.
  import member
  salt=secrets.token_hex(16)
  with app.connect() as c:
   c.execute("INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)",(login,role,salt,portal.digest(password,salt)))
   member.bind(c,login,org,True)
 else:portal.add_user(login,role,password)
 diary(work,"training-account",detail=role)
 print("Логин:",login,"\nОдноразовый показ пароля:",password)
 print("Передайте пароль лично. Пароль не записан в журнал. Ограниченные роли без назначенной области не получают доступ к чужим карточкам.")
def restore_test(work,db):
 p,info=backup(work,db)
 dest=work/("pilot-restored-"+secrets.token_hex(4)+".sqlite3")
 fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 try:
  shutil.copyfile(p,dest)
  if health(dest)!=info:raise RuntimeError("Не совпадают показатели восстановленной копии")
  diary(work,"restore-check",detail=dest.name)
  return dest
 except Exception:
  dest.unlink(missing_ok=True);raise
def serve(work,db,open_browser=True,port=0,stop_after=0):
 app,admin,portal=bind(db)
 # Disable input integrations on the training database; never configure external connectors.
 with app.connect() as c:c.execute("UPDATE integration_switch SET enabled=0 WHERE id=1")
 from http.server import ThreadingHTTPServer as server
 httpd=server(("127.0.0.1",port),admin.Handler)
 url=f"http://127.0.0.1:{httpd.server_port}"
 stop=threading.Event()
 def maintenance():
  while not stop.wait(3600):
   try:backup(work,db)
   except Exception as e:
    diary(work,"backup","FAIL",type(e).__name__);print("Ошибка резервного копирования; проверьте журнал.",flush=True)
 auto=threading.Thread(target=admin.admin_config.completion.automation.worker,args=(stop,),daemon=True)
 worker=threading.Thread(target=maintenance,daemon=True)
 auto.start();worker.start()
 thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=15) as r:
   if r.status!=200:raise RuntimeError("Портал не отвечает")
  diary(work,"start",detail=url)
  print("Учебная система: "+url,flush=True)
  print("Вход: pilot-uit. Закройте сеанс клавишами Ctrl+C. Резервные копии каждый час при работающем мастере.")
  if open_browser:
   try:webbrowser.open(url)
   except Exception:print("Откройте показанный адрес вручную.")
  if stop_after:stop.wait(stop_after)
  else:
   while not stop.wait(1):pass
 finally:
  stop.set();httpd.shutdown();httpd.server_close();thread.join(timeout=10);worker.join(timeout=10);auto.join(timeout=10)
  diary(work,"stop")
def main():
 if sys.version_info<(3,10):raise RuntimeError("Требуется Python 3.10+")
 parser=argparse.ArgumentParser(description=VERSION)
 parser.add_argument("--check-only",action="store_true");parser.add_argument("--prepare-only",action="store_true")
 parser.add_argument("--no-browser",action="store_true");parser.add_argument("--menu",action="store_true")
 args=parser.parse_args()
 print("Интеллектуальная Ассоциация — 2027 / "+VERSION)
 print("Изолированный пилот. Только синтетические данные. Рабочая СЭД не затрагивается.")
 manifest_check()
 work=prepare(ROOT/"pilot-work");db=work/"pilot.sqlite3"
 with lock(work):
  if args.check_only:check(work);return
  if not verified(work):check(work)
  if not db.exists():init(work,passphrase())
  print("Диагностика БД:",health(db))
  p,_=backup(work,db);print("Проверенная резервная копия:",p.name)
  if args.prepare_only: return
  if args.menu:
   while True:
    print("\n1 — открыть портал\n2 — создать учебную учётную запись\n3 — создать резервную копию\n4 — проверить восстановление\n5 — повторить автотесты\n6 — диагностика\n0 — выход")
    v=input("Действие: ").strip()
    try:
     if v=="1":serve(work,db,not args.no_browser);return
     elif v=="2":new_account(work,db)
     elif v=="3":print(backup(work,db)[0])
     elif v=="4":print("Проверена отдельная копия:",restore_test(work,db))
     elif v=="5":check(work)
     elif v=="6":print(health(db))
     elif v=="0":return
     else:print("Выберите пункт меню.")
    except (ValueError,sqlite3.Error,RuntimeError) as e:print("Действие остановлено:",e)
  else:serve(work,db,not args.no_browser)
if __name__=="__main__":
 try:main()
 except KeyboardInterrupt:print("\nРабота остановлена пользователем.")
 except Exception as e:
  print("Остановлено:",e,file=sys.stderr)
  log=ROOT/"pilot-work"/"verification.log"
  if log.is_file():
   print("Последние строки протокола:",file=sys.stderr)
   print("\n".join(log.read_text(encoding="utf-8",errors="replace").splitlines()[-15:]),file=sys.stderr)
  sys.exit(1)
