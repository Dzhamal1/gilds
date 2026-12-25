"""One-start offline training launcher, built on Guild 6.0 Admin Build.
No production data, no external connectors, bind only to loopback."""
import argparse, contextlib, datetime as dt, getpass, hashlib, json, os, pathlib, secrets
import shutil, sqlite3, subprocess, sys, threading, time, urllib.request, webbrowser, tempfile, re
ROOT=pathlib.Path(__file__).resolve().parent
VERSION="7.0 — Единый комплекс / кандидат на приёмку"
SOURCE=ROOT/"source"
ACTIVE_WORK=None
os.umask(0o077)
sys.path.insert(0,str(SOURCE))
from layout import configure_imports
configure_imports()
def stamp(): return dt.datetime.now(dt.timezone.utc).isoformat()
def sha(p):
 with open(p,"rb") as f: return hashlib.file_digest(f,"sha256").hexdigest() if hasattr(hashlib,"file_digest") else hashlib.sha256(f.read()).hexdigest()
def package_profile(manifest=None):
 m=manifest if manifest is not None else json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
 if not isinstance(m,dict) or not isinstance(m.get('files'),dict):raise RuntimeError('Некорректный манифест комплекта')
 profile=m.get('profile','developer')
 if profile not in ('developer','worker'):raise RuntimeError('Неизвестный профиль комплекта')
 return profile
def manifest_check():
 m=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
 profile=package_profile(m)
 if profile=='worker' and 'tools/worker_verify.py' not in m['files']:raise RuntimeError('Неполный комплект worker')
 for name,digest in m["files"].items():
  p=ROOT/name
  if p.is_symlink() or not p.is_file() or ROOT not in p.resolve().parents or sha(p)!=digest:
   raise RuntimeError("Нарушена целостность: "+name)
  if profile=='worker' and any(x.is_symlink() for x in p.parents if ROOT in x.parents):
   raise RuntimeError("Недопустимый путь worker: "+name)
 if profile=='worker':
  import runpy
  # Загружаем helper только по точному уже проверенному пути, не из site-packages.
  runpy.run_path(str(ROOT/'tools/worker_verify.py'))['validate_worker_manifest'](m,ROOT)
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
def bind(db,part2=False,_initializing=False,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
 import part2_launch
 part2_launch.validate_database(db,part2,initializing=_initializing,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
 if part13 and pathlib.Path(db).exists():
  import storage_profile
  storage_profile.declared_version(db)
 part2_launch.configure_offline(db,part2,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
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
def init_part2(work):
 import part2_launch, organization
 db=work/part2_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 2 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part02-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part2=True,_initializing=True);admin.init();organization.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part2_launch.seed(c)
  health(tmp);part2_launch.validate_database(tmp,part2=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 2 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part2=True)
 return db,creds
def init_part3(work):
 import part2_launch, part3_launch, organization, contracts
 db=work/part3_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 3 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part03-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part3=True,_initializing=True);admin.init();organization.init();contracts.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part3_launch.seed(c)
  health(tmp);part2_launch.validate_database(tmp,part3=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 3 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part3=True)
 return db,creds
def init_part4(work):
 import part2_launch, part4_launch, organization, contracts, access
 db=work/part4_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 4 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part04-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part4=True,_initializing=True);admin.init();organization.init();contracts.init();access.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part4_launch.seed(c)
  health(tmp);part2_launch.validate_database(tmp,part4=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 4 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part4=True)
 return db,creds
def init_part5(work):
 import part2_launch, part5_launch, organization, contracts, access
 db=work/part5_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 5 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part05-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part5=True,_initializing=True);admin.init();organization.init();contracts.init();access.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part5_launch.seed(c)
  health(tmp);part2_launch.validate_database(tmp,part5=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 5 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part5=True)
 return db,creds
def init_part6(work):
 import part2_launch, part6_launch, organization, contracts, access, documents6, tasks6
 db=work/part6_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 6 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part06-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part6=True,_initializing=True);admin.init();organization.init();contracts.init();access.init();documents6.init();tasks6.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part6_launch.seed(c)
  health(tmp);part2_launch.validate_database(tmp,part6=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 6 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part6=True)
 return db,creds
def init_part7(work):
 import part2_launch, part7_launch, organization, contracts, access, documents6, tasks6, membership7, membership7_access, selfcontrol7
 db=work/part7_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 7 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part07-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part7=True,_initializing=True)
  # Build the prior, independently validated fixture without changing its semantics.
  saved=os.environ.pop('GUILD_PART07',None)
  try:
   admin.init();organization.init();contracts.init();access.init();documents6.init();tasks6.init()
   with app.connect() as c:
    c.execute("BEGIN IMMEDIATE");creds=part7_launch.seed_prior(c)
  finally:
   if saved is not None:os.environ['GUILD_PART07']=saved
  # Initialize new mode schema only after the prior fixture transaction committed.
  admin.init();membership7.init();membership7_access.init();selfcontrol7.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part7_launch.seed(c,creds)
  health(tmp);part2_launch.validate_database(tmp,part7=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 7 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part7=True)
 return db,creds
def init_part8(work):
 import part2_launch, part7_launch, part8_launch, membership7, membership7_access, selfcontrol7, portfolio8, risks8, import8
 db=work/part8_launch.DB_NAME
 if db.exists() or db.is_symlink():raise RuntimeError("Учебная база части 8 уже существует; повторное создание запрещено")
 tmp=work/("pilot-part08-initializing-"+secrets.token_hex(8)+".sqlite3")
 try:
  app,admin,portal=bind(tmp,part8=True,_initializing=True)
  old8=os.environ.pop('GUILD_PART08',None)
  try:
   old7=os.environ.pop('GUILD_PART07',None)
   try:
    admin.init()
    with app.connect() as c:
     c.execute("BEGIN IMMEDIATE");creds=part7_launch.seed_prior(c)
   finally:
    if old7 is not None:os.environ['GUILD_PART07']=old7
   admin.init();membership7.init();membership7_access.init();selfcontrol7.init()
   with app.connect() as c:
    c.execute("BEGIN IMMEDIATE");creds=part7_launch.seed(c,creds);part8_launch.replace_marker(c)
  finally:
   if old8 is not None:os.environ['GUILD_PART08']=old8
  # Rebuild exact legacy identity keys before protected Part8 operations.
  admin.init();portfolio8.init();risks8.init();import8.init()
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE");creds=part8_launch.seed(c,creds)
  health(tmp);part2_launch.validate_database(tmp,part8=True)
  if os.name=="nt":os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,"initialization",detail="Created isolated synthetic Part 8 training database")
 finally:tmp.unlink(missing_ok=True)
 bind(db,part8=True)
 return db,creds
def init_next(work,n):
 # Earlier modes are generated in a new private temp directory. A real or
 # previously used user's database is never read, copied, migrated or changed.
 import part2_launch
 if n not in (9,10,11,12,13):raise ValueError('Недопустимый учебный режим')
 if n==9:
  import part9_launch as launcher
  prior_init=init_part8;prior=8
 elif n==11:
  import part11_launch as launcher
  prior_init=init_part9;prior=9
 elif n==10:
  import part10_launch as launcher
  prior_init=init_part9;prior=9
 elif n==12:
  import part12_launch as launcher
  prior_init=init_part11;prior=11
 else:
  import part13_launch as launcher
  prior_init=init_part12;prior=12
 db=work/f'pilot-part{n:02}.sqlite3'
 if db.exists() or db.is_symlink():raise RuntimeError('База уже существует, повторное создание запрещено')
 tmp=work/(f'pilot-part{n:02}-initializing-'+secrets.token_hex(8)+'.sqlite3')
 mode={f'part{n}':True}
 try:
  with tempfile.TemporaryDirectory(dir=work,prefix='synthetic-prior-') as prior_dir:
   orig,creds=prior_init(prepare(pathlib.Path(prior_dir)))
   health(orig);shutil.copyfile(orig,tmp)
  with contextlib.closing(sqlite3.connect(tmp)) as c,c:
   if c.execute(f'SELECT marker FROM part{prior}_training').fetchall()!=[(part2_launch._MODE_MARKERS[prior],)]:raise RuntimeError('Неверная учебная основа')
   c.execute(f'DROP TABLE part{prior}_training')
   c.execute(f'CREATE TABLE part{n}_training(marker TEXT PRIMARY KEY NOT NULL)')
   c.execute(f'INSERT INTO part{n}_training VALUES(?)',(part2_launch._MODE_MARKERS[n],))
  app,admin,portal=bind(tmp,**mode);admin.init()
  with app.connect() as c:
   c.execute('BEGIN IMMEDIATE');creds=launcher.seed(c,creds)
  health(tmp);part2_launch.validate_database(tmp,**mode)
  if os.name=='nt':os.rename(tmp,db)
  else:os.link(tmp,db)
  diary(work,'initialization',detail=f'Created isolated synthetic Part {n} training database')
 finally:tmp.unlink(missing_ok=True)
 bind(db,**mode);return db,creds
def init_part9(work):return init_next(work,9)
def init_part10(work):return init_next(work,10)
def init_part11(work):return init_next(work,11)
def init_part12(work):return init_next(work,12)
def init_part13(work):return init_next(work,13)
def show_part2_credentials(creds):
 print("Учебные учётные записи (пароли показываются один раз, не записываются в журнал):")
 for x in creds:print(f"{x['label']}: {x['login']} | пароль: {x['password']}")
 print("Сохраните их лично в безопасном месте. Не включайте пароли в отчёт, архив и скриншоты.")
def list_part2_logins(db,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
 app,_,_=bind(db,part2=True,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
 with app.connect() as c:listings=c.execute("SELECT login,role FROM accounts ORDER BY role,login").fetchall()
 print("Учебные аккаунты (используйте записанные при первом запуске пароли):")
 for a in listings:print(a["role"]+": "+a["login"])
def reset_part2_password(work,db,login):
 return reset_training_password(work,db,login,part3=False)
def reset_part3_password(work,db,login):
 return reset_training_password(work,db,login,part3=True)
def reset_part4_password(work,db,login):
 return reset_training_password(work,db,login,part4=True)
def reset_part5_password(work,db,login):
 return reset_training_password(work,db,login,part5=True)
def reset_part6_password(work,db,login):
 return reset_training_password(work,db,login,part6=True)
def reset_part7_password(work,db,login):
 return reset_training_password(work,db,login,part7=True)
def reset_part8_password(work,db,login):
 return reset_training_password(work,db,login,part8=True)
def reset_training_password(work,db,login,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
 # A running official master holds this same lock; do not touch its database.
 with lock(work):
  app,admin,portal=bind(db,part2=True,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
  with app.connect() as c:
   c.execute("BEGIN IMMEDIATE")
   row=c.execute("SELECT 1 FROM accounts WHERE login=? AND active=1",(login,)).fetchone()
   if not row:raise ValueError("Активная учебная учётная запись не найдена")
   password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
   c.execute("UPDATE accounts SET salt=?,hash=? WHERE login=?",(salt,portal.digest(password,salt),login))
   admin.audit(c,{"login":"local-training-master"},login,"reset-part13" if part13 else "reset-part12" if part12 else "reset-part10" if part10 else "reset-part11" if part11 else "reset-part9" if part9 else "reset-part8" if part8 else "reset-part7" if part7 else "reset-part6" if part6 else "reset-part5" if part5 else "reset-part4" if part4 else "reset-part3" if part3 else "reset-part2")
  admin.revoke(login)
  diary(work,"password-reset-part13" if part13 else "password-reset-part12" if part12 else "password-reset-part10" if part10 else "password-reset-part11" if part11 else "password-reset-part9" if part9 else "password-reset-part8" if part8 else "password-reset-part7" if part7 else "password-reset-part6" if part6 else "password-reset-part5" if part5 else "password-reset-part4" if part4 else "password-reset-part3" if part3 else "password-reset-part2",detail=login)
  return password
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
  diary(work,"backup",detail={"name":p.name,"sha256":sha(p)})
  return p,info
 except Exception:
  p.unlink(missing_ok=True);raise
_BACKUP_NAME=re.compile(r'pilot-[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\.sqlite3')
_RECOVERY_NAME=re.compile(r'restored-[0-9a-f]{16}')
def _recorded_backups(work):
 """Только завершённые копии этого профиля, без чтения содержимого БД."""
 journal=work/'journal.jsonl'
 if not journal.exists():return {}
 if journal.is_symlink() or not journal.is_file():raise RuntimeError('Недопустимый журнал копий')
 names={}
 with journal.open(encoding='utf-8') as f:
  for line in f:
   try:event=json.loads(line)
   except ValueError:continue # оборванная запись не является подтверждением
   if not isinstance(event,dict) or event.get('result')!='OK':continue
   detail=event.get('detail')
   if event.get('event')!='backup':continue
   if isinstance(detail,str) and _BACKUP_NAME.fullmatch(detail):
    names.setdefault(detail,None) # старые записи E3 без контрольной суммы
   elif isinstance(detail,dict):
    name,digest=detail.get('name'),detail.get('sha256')
    if isinstance(name,str) and _BACKUP_NAME.fullmatch(name) and isinstance(digest,str) and re.fullmatch(r'[0-9a-f]{64}',digest):
     names[name]=digest
 return names
def backup_inventory(work):
 work=pathlib.Path(work);folder=work/'backups'
 if work.is_symlink() or folder.is_symlink():raise RuntimeError('Каталог копий не должен быть ссылкой')
 recorded=_recorded_backups(work)
 items=[];total=0
 if folder.exists():
  if not folder.is_dir():raise RuntimeError('Некорректный каталог копий')
  for p in sorted(folder.iterdir(),key=lambda x:x.name,reverse=True):
   if p.is_file() and not p.is_symlink() and _BACKUP_NAME.fullmatch(p.name):
    size=p.stat().st_size;total+=size
    if p.name in recorded:
     items.append({'name':p.name,'bytes':size,'sha256_recorded':recorded[p.name] is not None})
 return {'count':len(items),'bytes':total,'free_bytes':shutil.disk_usage(work).free,
         'items':items,'retention':'Копии не удаляются автоматически; срок хранения определяет УИТ.'}
def print_backup_inventory(work):
 info=backup_inventory(work)
 print(f"Копий в журнале: {info['count']}; занято копиями: {info['bytes']//1048576} МБ; свободно: {info['free_bytes']//1048576} МБ.")
 for item in info['items']:
  print(item['name'],f"{item['bytes']} байт", 'SHA-256 записан' if item['sha256_recorded'] else 'старый журнал без SHA-256')
 print(info['retention'])
def _selected_backup(work,name):
 if not isinstance(name,str) or not _BACKUP_NAME.fullmatch(name):
  raise RuntimeError('Укажите только имя копии из списка --list-backups')
 folder=work/'backups'
 if work.is_symlink() or folder.is_symlink() or not folder.is_dir():raise RuntimeError('Недопустимый каталог копий')
 p=folder/name
 recorded=_recorded_backups(work)
 if name not in recorded or p.is_symlink() or not p.is_file():
  raise RuntimeError('Копия не подтверждена журналом этого профиля')
 # Резервный файл должен быть завершённым снимком, не работающей базой с WAL.
 if any(p.with_name(p.name+s).exists() or p.with_name(p.name+s).is_symlink() for s in ('-wal','-shm','-journal')):
  raise RuntimeError('Копия не является завершённым снимком')
 before=sha(p)
 if recorded[name] is not None and before!=recorded[name]:
  raise RuntimeError('Контрольная сумма копии не совпадает с журналом')
 return p,before
def _restore_selected_locked(work,name,migrate=False):
 """Создаёт новый отдельный профиль. Исходная БД и копия не открываются на запись."""
 import storage_profile
 p,before=_selected_backup(work,name)
 info=health(p);version=storage_profile.version_info(p)
 folder=work/'recoveries'
 if folder.is_symlink():raise RuntimeError('Каталог восстановления не должен быть ссылкой')
 folder.mkdir(mode=0o700,exist_ok=True)
 if shutil.disk_usage(folder).free<max(64*1024*1024,p.stat().st_size*3):
  raise RuntimeError('Недостаточно места для восстановления')
 destdir=folder/('restored-'+secrets.token_hex(8))
 destdir.mkdir(mode=0o700) # no overwrite
 dest=destdir/'pilot-part13.sqlite3'
 try:
  shutil.copyfile(p,dest)
  if sha(p)!=before or sha(dest)!=before or health(dest)!=info:
   raise RuntimeError('Копия изменилась во время восстановления')
  if storage_profile.version_info(dest)!=version:raise RuntimeError('Не совпадает версия копии')
  if migrate:storage_profile.migrate(dest)
  if health(dest)!=info:raise RuntimeError('Миграция изменила контрольные показатели данных')
  result=storage_profile.version_info(dest)
  metadata={'source':name,'source_sha256':before,'version':result['version'],'migrated':bool(migrate)}
  (destdir/'recovery.json').write_text(json.dumps(metadata,ensure_ascii=False),encoding='utf-8')
  diary(work,'restore-selected',detail=destdir.name)
  return dest
 except BaseException:
  shutil.rmtree(destdir);raise
def restore_selected_backup(work,name,migrate=False):
 work=pathlib.Path(work)
 if work.is_symlink() or not work.is_dir():raise RuntimeError("Учебный профиль отсутствует")
 with lock(work):return _restore_selected_locked(work,name,migrate)
def migrate_current_copy(work,db):
 import storage_profile
 work=pathlib.Path(work);db=pathlib.Path(db)
 if work.is_symlink() or not work.is_dir() or db!=work/"pilot-part13.sqlite3":raise RuntimeError("Ожидался файл текущего учебного профиля")
 with lock(work):
  storage_profile.version_info(db)
  p,_=backup(work,db)
  return _restore_selected_locked(work,p.name,True)
def recovery_work(work,name):
 """Открывается лишь явно выбранный ранее подготовленный отдельный профиль."""
 if not isinstance(name,str) or not _RECOVERY_NAME.fullmatch(name):
  raise RuntimeError('Некорректное имя отдельного профиля восстановления')
 work=pathlib.Path(work);folder=work/'recoveries';dest=folder/name
 marker=dest/'recovery.json';db=dest/'pilot-part13.sqlite3'
 if any(p.is_symlink() for p in (work,folder,dest,marker,db)) or not marker.is_file() or not db.is_file():
  raise RuntimeError('Отдельный профиль восстановления не найден')
 import storage_profile
 try:
  info=json.loads(marker.read_text(encoding="utf-8"))
 except (OSError,ValueError):raise RuntimeError("Повреждён паспорт восстановленного профиля") from None
 if (not isinstance(info,dict) or not isinstance(info.get("source"),str) or not _BACKUP_NAME.fullmatch(info["source"]) or not isinstance(info.get("source_sha256"),str) or not re.fullmatch(r"[0-9a-f]{64}",info["source_sha256"])):
  raise RuntimeError("Повреждён паспорт восстановленного профиля")
 if storage_profile.version_info(db)["version"]!=info.get("version"):
  raise RuntimeError("Версия восстановленного профиля не совпадает с паспортом")
 return dest

def run_checked_stage(command, log, mode, env, timeout, label, progress_interval=15):
 """Длинная разработческая проверка: лог живой, процесс ограничен по времени."""
 started=time.monotonic();last=''
 with open(log,mode,encoding='utf-8') as f:
  proc=subprocess.Popen(command,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
  try:
   while True:
    left=timeout-(time.monotonic()-started)
    if left<=0:raise subprocess.TimeoutExpired(command,timeout)
    try:
     proc.wait(timeout=min(progress_interval,left));return proc
    except subprocess.TimeoutExpired:
     if time.monotonic()-started>=timeout:raise subprocess.TimeoutExpired(command,timeout)
     # Windows может выполнять те же проверки заметно дольше. Показываем
     # последний реально записанный тест, а не проценты без измерений.
     try:
      with open(log,'rb') as current:
       current.seek(0,2);length=current.tell();current.seek(max(0,length-8192));lines=current.read().decode('utf-8',errors='replace').splitlines()
      last=next((line.strip() for line in reversed(lines) if line.strip()),last)
     except OSError:pass
     print(f'Проверка: {label}, прошло {int(time.monotonic()-started)} с. '+(last[:180] if last else 'Ожидание вывода…'),flush=True)
  except (subprocess.TimeoutExpired,KeyboardInterrupt):
   if proc.poll() is None:
    proc.terminate()
    try:proc.wait(timeout=10)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
   raise

def finish_verification(work, before, profile):
 # Старая отметка уже удалена. Никакая неполная запись не считается успешной.
 manifest_check()
 if sha(ROOT/'manifest.json')!=before or package_profile()!=profile:
  raise RuntimeError('Манифест изменился во время проверки; требуется повторный полный прогон')
 fd,temporary=tempfile.mkstemp(prefix='.verified-',suffix='.tmp',dir=work)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:
   json.dump({'manifest':before,'profile':profile,'time':stamp()},f)
   f.flush();os.fsync(f.fileno())
  os.replace(temporary,work/'verified.json')
 finally:pathlib.Path(temporary).unlink(missing_ok=True)

def check(work):
 # Даже неуспешная начальная проверка не должна сохранять результат прошлого прогона.
 (work/'verified.json').unlink(missing_ok=True)
 before=sha(ROOT/'manifest.json')
 n=manifest_check();print(f"Целостность комплекта: {n} файлов OK")
 log=work/"verification.log"
 env=os.environ.copy();env["PYTHONUTF8"]="1";env["PYTHONIOENCODING"]="utf-8";env["PYTHONUNBUFFERED"]="1";env["NO_PROXY"]="127.0.0.1,localhost";env["no_proxy"]=env["NO_PROXY"]
 for name in list(env):
  if name.startswith("GUILD_AI_") or name in ("GUILD_DB","GUILD_TOKEN","GUILD_PART02","GUILD_PART03","GUILD_PART04","GUILD_PART05","GUILD_PART06","GUILD_PART07","GUILD_PART08","GUILD_PART09","GUILD_PART10","GUILD_PART11","GUILD_PART12","GUILD_PART13"):env.pop(name,None)
 env["GUILD_PILOT_OFFLINE"]="1"
 profile=package_profile()
 if sha(ROOT/'manifest.json')!=before:raise RuntimeError('Манифест изменился во время проверки')
 if profile=='worker':
  # Отдельная честная проверка runtime, не запуск тестов разработчика.
  env.pop('GUILD_REQUIRE_NODE',None)
  print('Проверка облегчённого комплекта: старт временного учебного Part13',flush=True)
  with open(log,'w',encoding='utf-8') as f:
   result=subprocess.run([sys.executable,'-B',str(ROOT/'tools/worker_verify.py')],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode or sha(ROOT/'manifest.json')!=before:
   diary(work,'verification-worker','FAIL','See verification.log');raise RuntimeError('Проверка комплекта worker не пройдена: см. verification.log')
  diary(work,'verification-worker',detail='Temporary Part13: HTTP, scope, PDF, role picker/login/logout, backup and restoration')
  finish_verification(work,before,profile)
  print('Локальный Part13, HTTP, права, вход, выход и восстановление: OK')
  return
 print("Этап 1/3: исходные тесты и проверка установки",flush=True)
 r=run_checked_stage([sys.executable,str(ROOT/"tools/verify_install.py")],log,'w',env,1200,'исходные тесты и установка')
 if r.returncode:
  diary(work,"verification","FAIL","See verification.log");raise RuntimeError("Проверка не пройдена: см. verification.log")
 print("Этап 2/3: проверка мастера, базы и резервных копий",flush=True)
 extra=run_checked_stage([sys.executable,str(ROOT/"tests/run.py"),"integration"],log,'a',env,900,'мастер и интеграция')
 if extra.returncode:
  diary(work,"verification","FAIL","Wizard test failure; see verification.log");raise RuntimeError("Тесты мастера не пройдены: см. verification.log")
 print("Этап 3/3: расширенные испытания (несколько минут)",flush=True)
 extended=run_checked_stage([sys.executable,str(ROOT/"tools/extended_check.py"),str(work/"extended-results.json")],log,'a',env,900,'расширенные испытания')
 if extended.returncode:
  diary(work,"verification","FAIL","Extended regression test failure; see verification.log");raise RuntimeError("Расширенные тесты не пройдены: см. verification.log")
 diary(work,"verification",detail="Unit, HTTP, auth, recovery, wizard and extended regression tests")
 finish_verification(work,before,profile)
 print("Автотесты, вход, выход, расширенные испытания и восстановление: OK")
def verified(work):
 try:
  result=json.loads((work/"verified.json").read_text())
  return result["manifest"]==sha(ROOT/"manifest.json") and result.get('profile','developer')==package_profile()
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
def restore_training_check(work,db,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
 # Inspect an independent restored copy, never replace the active training data.
 import part2_launch
 with lock(work):
  bind(db,part2=True,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
  restored=restore_test(work,db)
  try:part2_launch.validate_database(restored,part2=True,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
  except Exception:
   restored.unlink(missing_ok=True);raise
  return restored
def serve(work,db,open_browser=True,port=0,stop_after=0,part2=False,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
 if part13:
  import storage_profile
  storage_profile.version_info(db)
 app,admin,portal=bind(db,part2=part2,part3=part3,part4=part4,part5=part5,part6=part6,part7=part7,part8=part8,part9=part9,part11=part11,part10=part10,part12=part12,part13=part13)
 # Disable input integrations on the training database; never configure external connectors.
 with app.connect() as c:c.execute("UPDATE integration_switch SET enabled=0 WHERE id=1")
 from http.server import ThreadingHTTPServer as server
 httpd=server(("127.0.0.1",port),admin.Handler)
 if part13:
  import training_picker
  try:training_picker.enable(httpd,db)
  except Exception:httpd.server_close();raise
 url=f"http://127.0.0.1:{httpd.server_port}"
 stop=threading.Event()
 def maintenance():
  while not stop.wait(3600):
   try:backup(work,db)
   except Exception as e:
    diary(work,"backup","FAIL",type(e).__name__);print("Ошибка резервного копирования; проверьте журнал.",flush=True)
 auto=None if part2 or part3 or part4 or part5 or part6 or part7 or part8 or part9 or part11 or part10 or part12 or part13 else threading.Thread(target=admin.admin_config.completion.automation.worker,args=(stop,),daemon=True)
 worker=threading.Thread(target=maintenance,daemon=True)
 if part13:
  def run_local_monitor():
   import monitor13
   while not stop.is_set():
    try:
     with app.connect() as c:monitor13.tick(c)
    except Exception as exc:diary(work,'monitor13-tick-error','FAIL',type(exc).__name__)
    stop.wait(30)
  auto=threading.Thread(target=run_local_monitor,daemon=True)
 if auto:auto.start()
 worker.start()
 thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=15) as r:
   if r.status!=200:raise RuntimeError("Портал не отвечает")
  diary(work,"start",detail=url)
  print("Учебная система: "+url,flush=True)
  print("Часть 13: выберите учебную персону и роль в браузере. Пароли не требуются." if part13 else "Часть 12: учебный полный комплекс. Используйте индивидуальный учебный логин." if part12 else "Часть 10: дисциплинарное производство и юридические дела. Используйте индивидуальный учебный логин." if part10 else "Часть 11: учебные финансовые реестры. Используйте индивидуальный учебный логин." if part11 else "Часть 9: КК и камеральный контроль. Используйте индивидуальный учебный логин." if part9 else "Часть 8: КАУ, портфель договоров, риски и учебный импорт. Используйте индивидуальный учебный логин." if part8 else "Часть 7: членство и кабинет члена. Используйте индивидуальный учебный логин." if part7 else "Часть 6: документы, поручения и уведомления. Используйте индивидуальный учебный логин." if part6 else "Часть 5: единая рабочая панель. Используйте индивидуальный учебный логин." if part5 else "Часть 4: назначения и доступы. Используйте индивидуальный учебный логин." if part4 else "Часть 3: карточки организации, договоры и объекты. Используйте индивидуальный учебный логин." if part3 else "Часть 2: карточки организации. Используйте индивидуальный учебный логин." if part2 else "Вход: pilot-uit.")
  print("Закройте сеанс клавишами Ctrl+C. Резервные копии каждый час при работающем мастере.")
  if open_browser:
   try:webbrowser.open(url)
   except Exception:print("Откройте показанный адрес вручную.")
  if stop_after:stop.wait(stop_after)
  else:
   while not stop.wait(1):pass
 finally:
  stop.set();httpd.shutdown();httpd.server_close();thread.join(timeout=10);worker.join(timeout=10)
  if auto:auto.join(timeout=10)
  diary(work,"stop")
def part13_work(root,maintenance=False,demo_profile=False):
 """Старый учебный файл не содержит проверенного списка персон; не переносим его."""
 import part2_launch,training_picker
 original=pathlib.Path(root)/'pilot-work-part13'
 demo=pathlib.Path(root)/'pilot-work-part13-demo'
 if original.is_symlink() or demo.is_symlink():
  raise RuntimeError('Каталог учебного выбора не должен быть ссылкой')
 db=original/'pilot-part13.sqlite3'
 if maintenance and not demo_profile:
  if demo.exists():print('Команда обслуживания относится к pilot-work-part13; для отдельного стенда добавьте --demo-profile.')
  return original
 if not demo_profile:
  if not db.exists() and not db.is_symlink():return original
  part2_launch.validate_database(db,part13=True)
  if training_picker.database_ready(db):return original
 new_db=demo/'pilot-part13.sqlite3'
 if new_db.exists() or new_db.is_symlink():
  part2_launch.validate_database(new_db,part13=True)
  if not training_picker.database_ready(new_db):raise RuntimeError('Отдельный учебный стенд не содержит проверенного списка персон; файлы сохранены')
 if maintenance and not new_db.exists():raise RuntimeError('Отдельный учебный стенд ещё не создан')
 print('Прежняя учебная база сохранена. Выбор ролей использует отдельный стенд pilot-work-part13-demo.')
 return demo

def invalidate_failed_profile_check(args):
 """При нечитаемом манифесте не оставляем прежнюю отметку явного прогона.

 Профиль невозможно определить достоверно: работаем только с заранее
 известными существующими каталогами, соответствующими аргументам.
 """
 selected=next((n for n in range(2,14) if getattr(args,f'part{n}')),None)
 if (args.menu and selected) or args.restore_check or args.reset_password is not None or args.recovery_profile or args.list_backups or args.restore_backup is not None or args.migrate_copy is not None:return
 if args.demo_profile:
  if selected not in (None,13):return
  directories=('pilot-work-part13-demo',)
 elif selected is not None:directories=(f'pilot-work-part{selected:02}',)
 else:directories=('pilot-work','pilot-work-part13')
 for directory in directories:
  work=ROOT/directory
  if work.is_symlink() or not work.is_dir():continue
  try:
   with lock(work):(work/'verified.json').unlink(missing_ok=True)
  except (OSError,RuntimeError) as exc:
   print(f'Не удалось аннулировать отметку {directory}: {exc}',file=sys.stderr)

def main():
 global ACTIVE_WORK
 ACTIVE_WORK=None
 if sys.version_info<(3,10):raise RuntimeError("Требуется Python 3.10+")
 parser=argparse.ArgumentParser(description=VERSION)
 parser.add_argument("--check-only",action="store_true");parser.add_argument("--prepare-only",action="store_true")
 parser.add_argument("--no-browser",action="store_true");parser.add_argument("--menu",action="store_true")
 mode=parser.add_mutually_exclusive_group()
 mode.add_argument("--part2",action="store_true",help="Отдельный синтетический стенд карточек организации (часть 2)")
 mode.add_argument("--part9",action="store_true",help="Отдельный синтетический стенд КК (часть 9)")
 mode.add_argument("--part10",action="store_true",help="Отдельный синтетический стенд ДК и юротдела (часть 10)")
 mode.add_argument("--part13",action="store_true",help="Учебный комплекс 1–13 с локальным обменом и внутренними справочными данными")
 mode.add_argument("--part12",action="store_true",help="Полный синтетический стенд частей 1–12")
 mode.add_argument("--part11",action="store_true",help="Отдельный синтетический стенд финансов (исторический отдельный режим 11)")
 mode.add_argument("--part8",action="store_true",help="Отдельный синтетический стенд КАУ, рисков и учебного импорта (часть 8)")
 mode.add_argument("--part7",action="store_true",help="Отдельный синтетический стенд членства и кабинета члена (часть 7)")
 mode.add_argument("--part6",action="store_true",help="Отдельный синтетический стенд документов, поручений и уведомлений (часть 6)")
 mode.add_argument("--part5",action="store_true",help="Отдельный синтетический стенд единого рабочего интерфейса (часть 5)")
 mode.add_argument("--part4",action="store_true",help="Отдельный синтетический стенд назначений и доступов (часть 4)")
 mode.add_argument("--part3",action="store_true",help="Отдельный синтетический стенд договоров и объектов (часть 3)")
 parser.add_argument("--reset-password",metavar="LOGIN",help="Только для части 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 или 13: сменить пароль учебного аккаунта на остановленном стенде")
 parser.add_argument("--demo-profile",action="store_true",help="Явно выбрать отдельный учебный стенд pilot-work-part13-demo; только для части 13")
 parser.add_argument("--restore-check",action="store_true",help="Только для части 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 или 13: создать и проверить отдельную восстановленную копию")
 parser.add_argument("--list-backups",action="store_true",help="Показать копии выбранного учебного профиля Part13; ничего не удалять")
 parser.add_argument("--restore-backup",metavar="NAME",help="Part13: восстановить записанную в журнале копию в отдельный профиль")
 parser.add_argument("--migrate-copy",nargs="?",const="",metavar="NAME",help="Part13: обновить версию отдельной копии текущей БД или выбранного резервного файла")
 parser.add_argument("--recovery-profile",metavar="NAME",help="Part13: явно открыть ранее подготовленный отдельный профиль восстановления")
 args=parser.parse_args()
 print("Интеллектуальная Ассоциация — 2027 / "+VERSION)
 print("Изолированный пилот. Только синтетические данные. Рабочая СЭД не затрагивается.")
 if not args.check_only:manifest_check()
 try:profile=package_profile()
 except (OSError,ValueError,TypeError,AttributeError,RuntimeError):
  if args.check_only:invalidate_failed_profile_check(args)
  raise
 if profile=='worker':
  if args.menu or any(getattr(args,f'part{n}') for n in range(2,13)):
   parser.error('Комплект worker предназначен только для учебного режима частей 1–13 (--part13)')
  args.part13=True
 if args.demo_profile and not args.part13:parser.error("--demo-profile доступен только в части 13")
 storage_maintenance=sum((args.list_backups,args.restore_backup is not None,args.migrate_copy is not None))
 if (storage_maintenance or args.recovery_profile is not None) and not args.part13:parser.error("Обслуживание копий доступно только в части 13")
 if storage_maintenance and (storage_maintenance!=1 or args.check_only or args.prepare_only or args.restore_check or args.reset_password is not None or args.menu or args.recovery_profile):
  parser.error("Выберите одно отдельное действие обслуживания")
 if args.recovery_profile and (args.reset_password is not None or args.restore_check):
  parser.error("Для восстановленной копии используйте обычный запуск или подготовку")
 if args.check_only:
  if args.recovery_profile:parser.error("Для отдельного профиля восстановления используйте обычный запуск или подготовку; они проверяют комплект.")
  # Проверка поставки не открывает БД и не импортирует непроверенные модули
  # выбранного режима. Имя рабочего каталога определяется только аргументами.
  selected=next((n for n in range(2,14) if getattr(args,f'part{n}')),None)
  if (args.menu and selected) or args.restore_check or args.reset_password is not None:
   parser.error('Проверку выполняйте отдельно от меню, восстановления и сброса пароля')
  directory=f'pilot-work-part{selected:02}' if selected is not None else 'pilot-work'
  if args.demo_profile:directory+='-demo'
  work=prepare(ROOT/directory);ACTIVE_WORK=work
  with lock(work):check(work)
  return
 from part2_launch import DB_NAME
 from part3_launch import DB_NAME as PART3_DB_NAME
 from part4_launch import DB_NAME as PART4_DB_NAME
 from part5_launch import DB_NAME as PART5_DB_NAME
 from part6_launch import DB_NAME as PART6_DB_NAME
 from part7_launch import DB_NAME as PART7_DB_NAME
 from part8_launch import DB_NAME as PART8_DB_NAME
 part13_base=None
 if args.part13:
  if storage_maintenance or args.recovery_profile:
   part13_base=ROOT/("pilot-work-part13-demo" if args.demo_profile else "pilot-work-part13")
   if part13_base.is_symlink() or not part13_base.is_dir():raise RuntimeError("Выбранный учебный профиль отсутствует")
   if args.recovery_profile:part13_base=recovery_work(part13_base,args.recovery_profile)
  else:part13_base=part13_work(ROOT,maintenance=args.check_only or args.restore_check or args.reset_password is not None,demo_profile=args.demo_profile)
 work=prepare(part13_base if args.part13 else ROOT/("pilot-work-part12" if args.part12 else "pilot-work-part10" if args.part10 else "pilot-work-part11" if args.part11 else "pilot-work-part09" if args.part9 else "pilot-work-part08" if args.part8 else "pilot-work-part07" if args.part7 else "pilot-work-part06" if args.part6 else "pilot-work-part05" if args.part5 else "pilot-work-part04" if args.part4 else "pilot-work-part03" if args.part3 else "pilot-work-part02" if args.part2 else "pilot-work"));db=work/("pilot-part13.sqlite3" if args.part13 else "pilot-part12.sqlite3" if args.part12 else "pilot-part10.sqlite3" if args.part10 else "pilot-part11.sqlite3" if args.part11 else "pilot-part09.sqlite3" if args.part9 else PART8_DB_NAME if args.part8 else PART7_DB_NAME if args.part7 else PART6_DB_NAME if args.part6 else PART5_DB_NAME if args.part5 else PART4_DB_NAME if args.part4 else PART3_DB_NAME if args.part3 else DB_NAME if args.part2 else "pilot.sqlite3")
 ACTIVE_WORK=work
 if storage_maintenance:
  if args.list_backups:print_backup_inventory(work);return
  dest=(restore_selected_backup(work,args.restore_backup) if args.restore_backup is not None
        else restore_selected_backup(work,args.migrate_copy,True) if args.migrate_copy
        else migrate_current_copy(work,db))
  print("Проверенная отдельная копия:",dest.parent.name)
  print("Для запуска: wizard.py --part13 "+("--demo-profile " if args.demo_profile else "")+"--recovery-profile "+dest.parent.name)
  return
 if (args.part2 or args.part3 or args.part4 or args.part5 or args.part6 or args.part7 or args.part8 or args.part9 or args.part11 or args.part10 or args.part12 or args.part13) and args.menu:parser.error("Для части 2/3/4/5/6/7/8/9/10/11/12/13 используйте выбранный режим без прежнего меню; учётные записи создаются отдельно при первом запуске")
 if args.restore_check:
  if not (args.part2 or args.part3 or args.part4 or args.part5 or args.part6 or args.part7 or args.part8 or args.part9 or args.part11 or args.part10 or args.part12 or args.part13) or args.check_only or args.prepare_only or args.reset_password is not None:parser.error("Восстановление: --part2, --part3, --part4, --part5, --part6, --part7, --part8, --part9, --part10, --part11, --part12 или --part13 --restore-check без других действий")
  restored=restore_training_check(work,db,part3=args.part3,part4=args.part4,part5=args.part5,part6=args.part6,part7=args.part7,part8=args.part8,part9=args.part9,part11=args.part11,part10=args.part10,part12=args.part12,part13=args.part13)
  print("Проверена отдельная восстановленная копия:",restored.name);return
 if args.reset_password is not None:
  if not (args.part2 or args.part3 or args.part4 or args.part5 or args.part6 or args.part7 or args.part8 or args.part9 or args.part11 or args.part10 or args.part12 or args.part13) or args.check_only or args.prepare_only:parser.error("Сброс: --part2, --part3, --part4, --part5, --part6, --part7, --part8, --part9, --part10, --part11, --part12 или --part13 --reset-password LOGIN без других действий")
  password=reset_training_password(work,db,args.reset_password,part3=args.part3,part4=args.part4,part5=args.part5,part6=args.part6,part7=args.part7,part8=args.part8,part9=args.part9,part11=args.part11,part10=args.part10,part12=args.part12,part13=args.part13)
  print(f"Логин: {args.reset_password} | Новый пароль: {password}")
  print("Одноразовый показ. Пароль не записан в журнал.");return
 with lock(work):
  if not verified(work):check(work)
  if args.part2 or args.part3 or args.part4 or args.part5 or args.part6 or args.part7 or args.part8 or args.part9 or args.part11 or args.part10 or args.part12 or args.part13:
   if not db.exists():
    db,creds=(init_part13 if args.part13 else init_part12 if args.part12 else init_part10 if args.part10 else init_part11 if args.part11 else init_part9 if args.part9 else init_part8 if args.part8 else init_part7 if args.part7 else init_part6 if args.part6 else init_part5 if args.part5 else init_part4 if args.part4 else init_part3 if args.part3 else init_part2)(work)
    if not args.part13:show_part2_credentials(creds)
    del creds
   elif not args.part13:list_part2_logins(db,part3=args.part3,part4=args.part4,part5=args.part5,part6=args.part6,part7=args.part7,part8=args.part8,part9=args.part9,part11=args.part11,part10=args.part10,part12=args.part12,part13=args.part13)
  elif not db.exists():init(work,passphrase())
  else:bind(db)
  print("Диагностика БД:",health(db))
  if args.part13:
   import storage_profile
   print("Версия учебной базы:",storage_profile.version_info(db)['version'])
  p,_=backup(work,db);print("Проверенная резервная копия:",p.name)
  info=backup_inventory(work)
  print(f"Хранение копий: {info['count']}, {info['bytes']//1048576} МБ; свободно {info['free_bytes']//1048576} МБ. Автоматического удаления нет.")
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
  else:serve(work,db,not args.no_browser,part2=args.part2,part3=args.part3,part4=args.part4,part5=args.part5,part6=args.part6,part7=args.part7,part8=args.part8,part9=args.part9,part11=args.part11,part10=args.part10,part12=args.part12,part13=args.part13)
if __name__=="__main__":
 try:main()
 except KeyboardInterrupt:print("\nРабота остановлена пользователем.")
 except Exception as e:
  print("Остановлено:",e,file=sys.stderr)
  log=ROOT/("pilot-work-part13" if "--part13" in sys.argv else "pilot-work-part12" if "--part12" in sys.argv else "pilot-work-part10" if "--part10" in sys.argv else "pilot-work-part11" if "--part11" in sys.argv else "pilot-work-part09" if "--part9" in sys.argv else "pilot-work-part08" if "--part8" in sys.argv else "pilot-work-part07" if "--part7" in sys.argv else "pilot-work-part06" if "--part6" in sys.argv else "pilot-work-part05" if "--part5" in sys.argv else "pilot-work-part04" if "--part4" in sys.argv else "pilot-work-part03" if "--part3" in sys.argv else "pilot-work-part02" if "--part2" in sys.argv else "pilot-work")/"verification.log"
  if ACTIVE_WORK is not None:log=ACTIVE_WORK/"verification.log"
  if log.is_file():
   print("Последние строки протокола:",file=sys.stderr)
   print("\n".join(log.read_text(encoding="utf-8",errors="replace").splitlines()[-15:]),file=sys.stderr)
  sys.exit(1)
