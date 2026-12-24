"""Unified local workspace, registry overview and account administration. No external services."""
import json,re,secrets,sqlite3,datetime,html,os,time,threading
from urllib.parse import urlparse,parse_qs,quote
import app,portal,admin_config,member,staff,automation,ai_center,release4

MODULES=[
 ('workflow','Поручения и контроль','Поручения, статусы, исполнение'),
 ('sed6','Электронный документооборот','Документы, дела, маршруты и поручения'),
 ('control','КК, ДК и КАУ','Риски, проверки, несоответствия'),
 ('finance','Финансы и право','Фонды, займы, претензии и суды'),
 ('governance','Совет и общее собрание','Решения, протоколы и голосование'),
 ('staff','Личный кабинет сотрудника','Личный план и задания'),
 ('workspace','Рабочее место','План, задания и подготовка обмена'),
 ('management','Управленческий контроль','Показатели и сигналы'),
 ('automation','Автоматизация','Очередь сигналов по локальным правилам'),
 ('completion','Расчёты и проекты','График, расчёты и проекты документов'),
 ('ai','Центр ИИ','Паспорта, задания и рассмотрение проектов'),
 ('admin-config','Настройки УИТ','Шаблоны отчётов и диагностика'),
 ('member','Личный кабинет члена','Профиль, договоры, обращения, самоконтроль')]
CLOSED=automation.CLOSED
def part13_enabled():return os.environ.get('GUILD_PART13')=='1'
def part12_enabled():return os.environ.get('GUILD_PART12')=='1'
def part10_enabled():return os.environ.get('GUILD_PART10')=='1'
def part11_enabled():return os.environ.get('GUILD_PART11')=='1'
def part09_enabled():return os.environ.get('GUILD_PART09')=='1' or part11_enabled() or part10_enabled()

def part08_enabled():
 return os.environ.get("GUILD_PART08")=="1" or part09_enabled()

def part07_enabled():
 return os.environ.get("GUILD_PART07")=="1" or part08_enabled()

def part06_enabled():
 return os.environ.get("GUILD_PART06")=="1" or part07_enabled()

def part05_enabled():
 return os.environ.get("GUILD_PART05")=="1" or part06_enabled()

def part04_enabled():
 return os.environ.get("GUILD_PART04")=="1" or part05_enabled()

def part03_enabled():
 return os.environ.get("GUILD_PART03")=="1" or part04_enabled()

def part02_enabled():
 return os.environ.get("GUILD_PART02")=="1" or part03_enabled()

def init():
 admin_config.init()
 if part02_enabled():
  import organization
  organization.init()
 if part03_enabled():
  import contracts
  contracts.init()
 if part04_enabled():
  import access
  access.init()
 if part06_enabled():
  import documents6,tasks6
  documents6.init();tasks6.init()
 if part07_enabled():
  portal.ROLES['applicant']={'id':'applicant','name':'Кандидат','read':[],'write':[],'restricted':True}
  import membership7,membership7_access,selfcontrol7
  membership7.init();membership7_access.init();selfcontrol7.init()
 else:portal.ROLES.pop('applicant',None)
 if part08_enabled():
  import portfolio8,risks8,import8,notifications_r
  portfolio8.init();risks8.init();import8.init();notifications_r.init()
 if part09_enabled():
  import control9_schedule,control9_findings,control9_acts,control9_member
  control9_schedule.init();control9_findings.init();control9_acts.init();control9_member.init()
 if part11_enabled():
  for role,name in [('finance_operator','Бухгалтер-оператор'),('finance_chief','Главный бухгалтер'),('finance_deputy','Заместитель главного бухгалтера')]:
   portal.ROLES[role]={'id':role,'name':name,'read':[],'write':[],'restricted':True}
  import finance11_ledger,finance11_reconcile,finance11_obligations,finance11_loans
  finance11_ledger.init();finance11_reconcile.init();finance11_obligations.init();finance11_loans.init()
 else:
  for role in ('finance_operator','finance_chief','finance_deputy'):portal.ROLES.pop(role,None)
 import next12_integration
 next12_integration.initialize()
 import next13_integration
 next13_integration.initialize()
 with app.connect() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS suite_account_audit(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, target TEXT NOT NULL, action TEXT NOT NULL, stamp TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS suite_import_audit(id INTEGER PRIMARY KEY, staged INTEGER NOT NULL REFERENCES staged_import(id), actor TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL, entry INTEGER REFERENCES entries(id), stamp TEXT DEFAULT CURRENT_TIMESTAMP);''')

def modules(u):
 role=u['role'];r=portal.ROLES[role];read=set(r['read'])
 if role=='member': keys={'member'}
 elif r['restricted']:keys=set()
 else:
  keys={'workflow','sed6','staff','workspace','management','automation','completion'}
  if read&{11,12,13,14}:keys.add('control')
  if read&{15,16,17,18,19,20}:keys.add('finance')
  if read&{21,27,28,29,33,36,37,38,39,40,41,42}:keys.add('governance')
  if role in {'uit','ai','president','director'}|{x['owner'] for x in ai_center.PASSPORTS}:keys.add('ai')
  if role=='uit':keys.add('admin-config')
 return [{'id':k,'name':n,'description':d} for k,n,d in MODULES if k in keys]
def dashboard(c,u):
 role=portal.ROLES[u['role']];today=datetime.date.today().isoformat()
 result={'login':u['login'],'role':role['name'],'role_id':role['id'],'restricted':role['restricted'],'counts':[],'signals':[],'modules':modules(u)}
 if u['role']=='member':
  m=member.dashboard(c,u);result['member']=m
  result['counts']=[{'registry':x['registry'],'name':x['name'],'count':len(x['records']),'open':sum(z['status'] not in CLOSED for z in x['records'])} for x in m['sections']]
  return result
 for reg in role['read']:
  q='SELECT id,registry,title,status,deadline,data FROM entries WHERE registry=?'; args=[reg]
  if role['restricted']:q+=' AND EXISTS (SELECT 1 FROM scope WHERE login=? AND entry_id=entries.id)';args.append(u['login'])
  rows=list(c.execute(q,args)); opened=[r for r in rows if r['status'] not in CLOSED]
  result['counts'].append({'registry':reg,'name':app.S[reg]['name'],'count':len(rows),'open':len(opened)})
  for r in opened:
   due=r['deadline'];reason=None
   if due and due<today:reason='Истёк срок карточки'
   elif reg==4 and not role['restricted']:
    data=json.loads(r['data'])
    if data.get('end') and data['end']<today:reason='Проверить срок договора'
   elif reg==11:reason='Открытое несоответствие'
   elif reg==12:reason='Открытая карточка риска'
   if reason:result['signals'].append({'id':r['id'],'registry':reg,'title':r['title'],'reason':reason,'deadline':due,'status':'Требует проверки'})
 result['signals'].sort(key=lambda s:(s['deadline'] is None,s['deadline'] or '',s['id']))
 result['signal_count']=len(result['signals']);result['signals']=result['signals'][:100]
 return result

def require_admin(u):
 if u['role']!='uit':raise PermissionError()
def accounts(c,u):
 require_admin(u)
 return {'accounts':[dict(r) for r in c.execute('SELECT a.login,a.role,a.active,m.organization,(SELECT COUNT(*) FROM scope s WHERE s.login=a.login) AS assigned FROM accounts a LEFT JOIN member_accounts m ON m.login=a.login ORDER BY a.login')], 'roles':[{'id':k,'name':v['name'],'restricted':v['restricted'],'read':v['read']} for k,v in portal.ROLES.items()],'history':[dict(r) for r in c.execute('SELECT * FROM suite_account_audit ORDER BY id DESC LIMIT 50')]}
def revoke(login):
 with portal.LOCK:
  for t,s in list(portal.SESSIONS.items()):
   if s[0]==login:portal.SESSIONS.pop(t,None)
def audit(c,u,login,action):c.execute('INSERT INTO suite_account_audit(actor,target,action) VALUES(?,?,?)',(u['login'],login,action))
def account_action(c,u,d):
 require_admin(u); login=d['login']; action=d['action']
 if not isinstance(login,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',login):raise ValueError('Логин: латинские буквы, цифры, дефис')
 if action=='create':
  role=d['role']; r=portal.ROLES[role]
  if c.execute('SELECT 1 FROM accounts WHERE login=?',(login,)).fetchone():raise ValueError('Логин уже существует')
  pwd=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(pwd,salt)))
  if role=='member':
   org=int(d['organization']);member.bind(c,login,org,True)
  audit(c,u,login,'create:'+role);return {'login':login,'password':pwd}
 a=c.execute('SELECT login,role,active FROM accounts WHERE login=?',(login,)).fetchone()
 if not a:raise ValueError('Учётная запись не найдена')
 if action=='reset':
  if login==u['login']:raise ValueError('Свой пароль меняйте отдельно после завершения сеанса')
  pwd=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('UPDATE accounts SET salt=?,hash=? WHERE login=?',(salt,portal.digest(pwd,salt),login));audit(c,u,login,'reset');revoke(login);return {'login':login,'password':pwd}
 if action in ('disable','enable'):
  if login==u['login']:raise ValueError('Нельзя блокировать собственную запись')
  c.execute('UPDATE accounts SET active=? WHERE login=?',(int(action=='enable'),login));audit(c,u,login,action);revoke(login);return {'ok':True}
 if action in ('grant','revoke'):
  if not portal.ROLES[a['role']]['restricted'] or a['role']=='member':raise ValueError('Назначение только ограниченной роли, кроме члена')
  entry=int(d['entry']);row=c.execute('SELECT registry FROM entries WHERE id=?',(entry,)).fetchone()
  if not row or row[0] not in portal.ROLES[a['role']]['read']:raise ValueError('Реестр недоступен роли')
  if action=='grant':c.execute('INSERT OR IGNORE INTO scope VALUES(?,?)',(login,entry))
  else:c.execute('DELETE FROM scope WHERE login=? AND entry_id=?',(login,entry))
  audit(c,u,login,action+':'+str(entry));return {'ok':True}
 raise ValueError('Неизвестное действие')
def change_password(c,u,d):
 old=d['old'];new=d['new']
 if not isinstance(old,str) or not isinstance(new,str) or not 12<=len(new)<=128:raise ValueError('Пароль: 12–128 символов')
 row=c.execute('SELECT salt,hash FROM accounts WHERE login=?',(u['login'],)).fetchone()
 if not secrets.compare_digest(portal.digest(old,row['salt']),row['hash']):raise PermissionError()
 salt=secrets.token_hex(16);c.execute('UPDATE accounts SET salt=?,hash=? WHERE login=?',(salt,portal.digest(new,salt),u['login']))
 audit(c,u,u['login'],'change-password');revoke(u['login']);return {'ok':True}
def assistant(c,u,d):
 # Deterministic local analytical draft with role-specific records; no external model.
 if u['role']=='member':raise PermissionError()
 passports=[p for p in ai_center.PASSPORTS if p['owner']==u['role']]
 agent=d['agent']; p=next((x for x in passports if x['id']==agent),None)
 if not p:raise PermissionError()
 if c.execute('SELECT 1 FROM ai_disabled WHERE agent=?',(agent,)).fetchone():raise PermissionError()
 data=dashboard(c,u)
 return {'agent':p['name'],'function':p['function'],'mode':'Локальный анализ по правилам — не языковая модель','counts':data['counts'],'signals':data['signals'][:20],'recommendations':['Проверить первоисточники и актуальность сведений.','Рассмотреть выявленные сигналы ответственным специалистом.','Решения и официальные документы утверждает уполномоченное лицо.']}
def import_list(c,u):
 if portal.ROLES[u['role']]['restricted']:raise PermissionError()
 out=[]
 for r in c.execute('SELECT * FROM staged_import ORDER BY id DESC LIMIT 2000'):
  data=json.loads(r['payload']);reg=int(data['registry']);reviewer=portal.allowed(c,u,reg,write=True)
  if u['role']=='uit' or reviewer:
   item={k:r[k] for k in ('id','source','external_id','state','actor')}
   item.update({'registry':reg,'name':app.S[reg]['name'],'can_review':reviewer and r['state']=='pending'})
   if reviewer:item['record']=data
   out.append(item)
 return out
def import_batch(c,u,d):
 require_admin(u)
 if set(d)!={'rows'} or not isinstance(d['rows'],list) or not 1<=len(d['rows'])<=500:raise ValueError('Пакет: 1–500 записей')
 ids=[release4.stage(c,u,x) for x in d['rows']]
 return {'ids':ids,'unique':len(set(ids))}
def import_review(c,u,d):
 r=c.execute('SELECT * FROM staged_import WHERE id=?',(int(d['id']),)).fetchone()
 if not r:raise ValueError('Пакет не найден')
 data=json.loads(r['payload']);reg=int(data['registry'])
 if not portal.allowed(c,u,reg,write=True):raise PermissionError()
 if r['state']!='pending':raise ValueError('Запись уже рассмотрена')
 note=d['note'].strip()
 if not 1<=len(note)<=2000:raise ValueError('Укажите основание')
 entry=None
 if d['action']=='accept':
  for f in app.S[reg]['fields']:
   v=data.get('data',{}).get(f['key'])
   if f['type']=='ref' and v not in (None,'') and not portal.allowed(c,u,f['target'],int(v)):raise PermissionError()
  data['owner']=app.S[reg]['owner'];entry=app.create(c,data);state='accepted'
 elif d['action']=='reject':state='rejected'
 else:raise ValueError('Действие')
 c.execute('UPDATE staged_import SET state=? WHERE id=?',(state,r['id']))
 c.execute('INSERT INTO suite_import_audit(staged,actor,action,note,entry) VALUES(?,?,?,?,?)',(r['id'],u['login'],state,note,entry))
 return {'state':state,'entry':entry}
def embedded(name):
 files={k:('admin_config' if k=='admin-config' else k) for k,_,_ in MODULES}
 path=app.ROOT/(files[name]+'.html')
 content=path.read_text(encoding='utf-8')
 # Legacy modules run in same-origin frame; no persistent token or second login.
 style='<style>body{background:#f5f7fb!important;color:#16304a!important;max-width:1180px!important;margin:16px auto!important}h1{font-size:25px!important}section,form,article{box-shadow:0 2px 6px #18344a0a;border-radius:12px!important}button{background:#214b68!important;border-radius:8px!important}input,textarea,select{border:1px solid #cbd6df!important;border-radius:7px!important}pre{background:#f4f7fa;padding:12px;border-radius:8px}</style>'
 script="""<script>
 window.addEventListener('message',async e=>{if(e.origin!==location.origin||e.source!==parent||e.data?.type!=='guild-session'||typeof e.data.token!=='string')return;
 token=e.data.token;const loginEl=document.getElementById('login');if(loginEl){if(loginEl.tagName==='FORM')loginEl.hidden=true;else{loginEl.hidden=true;let node=loginEl.closest('section');if(node){for(const x of node.querySelectorAll('input,button')){if(!/обновить/i.test(x.textContent))x.hidden=true}}else{for(const x of [document.getElementById('pw'),document.getElementById('password')])if(x)x.hidden=true;for(const x of document.querySelectorAll('button'))if(/войти|выйти/i.test(x.textContent))x.hidden=true;}}}
 try{if(typeof load==='function')await load();else if(typeof refresh==='function')await refresh();}catch(ex){const msg=document.getElementById('msg')||document.getElementById('message')||document.getElementById('out');if(msg)msg.textContent=ex.message;}
 const out=document.getElementById('logout');if(out)out.hidden=true;
 });
 document.addEventListener('click',e=>{const a=e.target.closest('a');if(a&&a.origin===location.origin&&!a.download&&['/workflow','/sed6','/staff','/member','/workspace','/management','/automation','/control','/finance','/governance','/ai','/completion','/admin-config'].includes(a.pathname)){e.preventDefault();parent.postMessage({type:'guild-navigate',module:a.pathname.slice(1)},location.origin)}});
 parent.postMessage({type:'guild-module-ready'},location.origin);
 </script>"""
 return (content+style+script).encode('utf-8')
PART02_ASSETS={
 '/':('suite.html','text/html; charset=utf-8'),
 '/suite.css':('suite.css','text/css; charset=utf-8'),
 '/suite.js':('suite.js','application/javascript; charset=utf-8'),
 '/org.css':('org.css','text/css; charset=utf-8'),
 '/org.js':('org.js','application/javascript; charset=utf-8'),
 '/contracts.css':('contracts.css','text/css; charset=utf-8'),
 '/contracts.js':('contracts.js','application/javascript; charset=utf-8'),
 '/access_ui.css':('access_ui.css','text/css; charset=utf-8'),
 '/access_ui.js':('access_ui.js','application/javascript; charset=utf-8'),
 '/design.css':('design.css','text/css; charset=utf-8'),
 '/workspace5.css':('workspace5.css','text/css; charset=utf-8'),
 '/workspace5.js':('workspace5.js','application/javascript; charset=utf-8'),
 '/vendor/echarts.common-5.6.0.min.js':('vendor/echarts.common-5.6.0.min.js','application/javascript; charset=utf-8'),
 '/vendor/golos-text-cyrillic-wght-normal.woff2':('vendor/golos-text-cyrillic-wght-normal.woff2','font/woff2'),
 '/vendor/golos-text-cyrillic-ext-wght-normal.woff2':('vendor/golos-text-cyrillic-ext-wght-normal.woff2','font/woff2'),
 '/vendor/golos-text-latin-wght-normal.woff2':('vendor/golos-text-latin-wght-normal.woff2','font/woff2'),
 '/vendor/golos-text-latin-ext-wght-normal.woff2':('vendor/golos-text-latin-ext-wght-normal.woff2','font/woff2'),
 '/vendor/tabler-icons-3.61.0.js':('vendor/tabler-icons-3.61.0.js','application/javascript; charset=utf-8'),
 '/workspace6.css':('workspace6.css','text/css; charset=utf-8'),
 '/workspace6.js':('workspace6.js','application/javascript; charset=utf-8'),
 '/structure6.css':('structure6.css','text/css; charset=utf-8'),
 '/structure6.js':('structure6.js','application/javascript; charset=utf-8'),
 '/membership7_ui.js':('membership7_ui.js','application/javascript; charset=utf-8'),
 '/membership7_ui.css':('membership7_ui.css','text/css; charset=utf-8'),
 '/cabinet7_ui.js':('cabinet7_ui.js','application/javascript; charset=utf-8'),
 '/cabinet7_ui.css':('cabinet7_ui.css','text/css; charset=utf-8'),
 '/portfolio8_ui.js':('portfolio8_ui.js','application/javascript; charset=utf-8'),
 '/portfolio8_ui.css':('portfolio8_ui.css','text/css; charset=utf-8'),
 '/control9_schedule_ui.js':('control9_schedule_ui.js','application/javascript; charset=utf-8'),
 '/control9_schedule_ui.css':('control9_schedule_ui.css','text/css; charset=utf-8'),
 '/control9_findings_ui.js':('control9_findings_ui.js','application/javascript; charset=utf-8'),
 '/control9_findings_ui.css':('control9_findings_ui.css','text/css; charset=utf-8'),
 '/control9_member_ui.js':('control9_member_ui.js','application/javascript; charset=utf-8'),
 '/control9_acts_ui.js':('control9_acts_ui.js','application/javascript; charset=utf-8'),
 '/control9_acts_ui.css':('control9_acts_ui.css','text/css; charset=utf-8'),
 '/part13_ui.js':('part13_ui.js','application/javascript; charset=utf-8'),
 '/part13_ui.css':('part13_ui.css','text/css; charset=utf-8'),
 '/reference13_ui.js':('reference13_ui.js','application/javascript; charset=utf-8'),
 '/reference13_ui.css':('reference13_ui.css','text/css; charset=utf-8'),
 '/discipline10_ui.js':('discipline10_ui.js','application/javascript; charset=utf-8'),
 '/discipline10_ui.css':('discipline10_ui.css','text/css; charset=utf-8'),
 '/legal10_ui.js':('legal10_ui.js','application/javascript; charset=utf-8'),
 '/legal10_ui.css':('legal10_ui.css','text/css; charset=utf-8'),
 '/governance12_ui.js':('governance12_ui.js','application/javascript; charset=utf-8'),
 '/governance12_ui.css':('governance12_ui.css','text/css; charset=utf-8'),
 '/finance11_ui.js':('finance11_ui.js','application/javascript; charset=utf-8'),
 '/finance11_ui.css':('finance11_ui.css','text/css; charset=utf-8'),
 '/notifications_r.js':('notifications_r.js','application/javascript; charset=utf-8'),
 '/notifications_r.css':('notifications_r.css','text/css; charset=utf-8'),
 '/risks8_ui.js':('risks8_ui.js','application/javascript; charset=utf-8'),
 '/risks8_ui.css':('risks8_ui.css','text/css; charset=utf-8'),
 '/import8_ui.js':('import8_ui.js','application/javascript; charset=utf-8'),
 '/import8_ui.css':('import8_ui.css','text/css; charset=utf-8')
}
LOGIN_FAILURES={}
LOGIN_LOCK=threading.Lock()

class Handler(admin_config.Handler):
 def bearer(self):return self.headers.get("Authorization","").removeprefix("Bearer ")
 def body(self):
  p=urlparse(self.path).path
  if part09_enabled() and p.startswith('/api/control9/') or part11_enabled() and p.startswith('/api/finance11/') or part10_enabled() and p.startswith(('/api/discipline10/','/api/legal10/')) or part12_enabled() and p.startswith('/api/governance12/') or part13_enabled() and p.startswith(('/api/exchange13','/api/monitor13','/api/assistants13','/api/bulletin13','/api/reference13')):
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=3*1024*1024:raise ValueError('Размер учебного пакета')
   return json.loads(self.rfile.read(n))
  return super().body()
 def user(self,c):
  if part04_enabled():
   import access
   return access.resolve(c,self.bearer())
  return super().user(c)
 def part02_error(self,status=404):
  return self.send(status,{'error':'Раздел недоступен в части 2' if status==404 else 'Нет доступа'})
 def part02_dispatch(self,method):
  import organization
  url=urlparse(self.path); p=url.path
  if method=='GET' and p in PART02_ASSETS:
   if p.startswith('/control9_') and not part09_enabled():return self.part02_error()
   if p.startswith('/finance11_') and not part11_enabled():return self.part02_error()
   if p.startswith(('/discipline10_','/legal10_')) and not part10_enabled():return self.part02_error()
   if p.startswith('/governance12_') and not part12_enabled():return self.part02_error()
   if p.startswith(('/part13_','/reference13_')) and not part13_enabled():return self.part02_error()
   if p in {'/portfolio8_ui.js','/portfolio8_ui.css','/risks8_ui.js','/risks8_ui.css','/import8_ui.js','/import8_ui.css','/notifications_r.js','/notifications_r.css'} and not part08_enabled():return self.part02_error()
   if p in {'/membership7_ui.js','/membership7_ui.css','/cabinet7_ui.js','/cabinet7_ui.css'} and not part07_enabled():return self.part02_error()
   name,mime=PART02_ASSETS[p]
   path=app.ROOT/name
   if not path.is_file():return self.part02_error()
   content=path.read_bytes()
   if p=='/' and part05_enabled():content=content.replace(b'<body>',b'<body data-mode="part05" class="part05">',1)
   if p=='/' and not part07_enabled():content=re.sub(br'<!--PART07_ASSETS_BEGIN-->.*?<!--PART07_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part09_enabled():content=re.sub(br'<!--PART09_ASSETS_BEGIN-->.*?<!--PART09_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part10_enabled():content=re.sub(br'<!--PART10_ASSETS_BEGIN-->.*?<!--PART10_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part13_enabled():content=re.sub(br'<!--PART13_ASSETS_BEGIN-->.*?<!--PART13_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part12_enabled():content=re.sub(br'<!--PART12_ASSETS_BEGIN-->.*?<!--PART12_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part11_enabled():content=re.sub(br'<!--PART11_ASSETS_BEGIN-->.*?<!--PART11_ASSETS_END-->',b'',content,flags=re.S)
   if p=='/' and not part08_enabled():content=re.sub(br'<!--PART08_ASSETS_BEGIN-->.*?<!--PART08_ASSETS_END-->',b'',content,flags=re.S)
   return self.send(200,content,mime)
  if part04_enabled() and method=='POST' and p=='/api/logout' and self.path==p:
   import access
   with app.connect() as c:
    if not access.identity(c,self.bearer()):return self.send(401,{'error':'Войдите в систему'})
   with portal.LOCK:portal.SESSIONS.pop(self.bearer(),None)
   return self.send(200,{'ok':True})
  if method=='POST' and p in {'/api/login','/api/logout'} and self.path==p:
   if p=='/api/login':
    address=self.client_address[0]; now=time.monotonic()
    with LOGIN_LOCK:
     failures=[stamp for stamp in LOGIN_FAILURES.get(address,[]) if now-stamp<60]
     LOGIN_FAILURES[address]=failures
     if len(failures)>=8:return self.send(429,{'error':'Слишком много попыток. Повторите через минуту.'})
    self._part02_login_address=address
   return portal.Handler.do_POST(self)
  is_access=part04_enabled() and p.startswith('/api/access/')
  is_org=p=='/api/organizations' or p.startswith('/api/organizations/')
  is_contract=part03_enabled() and any(p==prefix or p.startswith(prefix+'/') for prefix in ('/api/contracts','/api/objects'))
  is_workspace5=part05_enabled() and method=='GET' and (p in {'/api/workspace5/dashboard','/api/workspace5/search'} or re.fullmatch(r'/api/workspace5/organization/[1-9][0-9]{0,15}',p) is not None)
  part6=part06_enabled();num=r'[1-9][0-9]{0,15}'
  is_analytics=part6 and method=='GET' and p=='/api/workspace5/analytics'
  is_document6=part6 and ((method=='GET' and (p in {'/api/documents6','/api/documents6/templates'} or re.fullmatch(r'/api/documents6/'+num+r'(?:/candidates|/export|/files/'+num+r')?',p))) or (method=='POST' and (p=='/api/documents6' or re.fullmatch(r'/api/documents6/'+num+r'/(?:action|files)',p))))
  is_task6=part6 and ((method=='GET' and (p in {'/api/tasks6','/api/tasks6/candidates','/api/notifications6'} or re.fullmatch(r'/api/tasks6/'+num,p))) or (method=='POST' and (p=='/api/tasks6' or re.fullmatch(r'/api/tasks6/'+num+r'/action',p) or re.fullmatch(r'/api/notifications6/'+num+r'/read',p))))
  part7=part07_enabled()
  case7='/api/membership7/cases';rep7='/api/membership7/representatives';sc7='/api/selfcontrol7'
  is_case7=part7 and ((method=='GET' and (p in {case7,case7+'/templates'} or re.fullmatch(case7+'/'+num+r'(?:/draft-request|/reapply-draft|/files/'+num+r')?',p))) or (method=='POST' and (p==case7 or re.fullmatch(case7+'/'+num+r'/(?:action|files)',p))))
  is_rep7=part7 and (method=='GET' and p==rep7 or method=='POST' and (p==rep7 or re.fullmatch(rep7+'/'+num+r'/action',p)))
  is_sc7=part7 and ((method=='GET' and (p in {sc7,sc7+'/templates',sc7+'/referrals',sc7+'/notices'} or re.fullmatch(sc7+'/'+num+r'(?:/candidates|/files/'+num+r')?',p))) or (method=='POST' and (p==sc7 or re.fullmatch(sc7+'/'+num+r'/(?:action|files)',p) or re.fullmatch(sc7+'/notices/'+num+r'/read',p))))
  is_cab7=part7 and method=='GET' and p=='/api/cabinet7'
  part8=part08_enabled()
  pf8='/api/portfolio8';risk8='/api/risks8';imp8='/api/import8'
  is_pf8=part8 and ((method=='GET' and re.fullmatch(pf8+r'/(?:contracts|objects|parties)(?:/'+num+r'(?:/compare)?)?',p)) or (method=='POST' and (p==pf8+'/parties' or re.fullmatch(pf8+r'/(?:contracts|objects|parties)/'+num+r'/(?:propose|review|revise|requests/'+num+r'/review)',p))))
  is_risk8=part8 and ((method=='GET' and (p in {risk8,risk8+'/observations',risk8+'/rules',risk8+'/assignments',risk8+'/candidates'} or re.fullmatch(risk8+'/'+num+r'(?:/evidence/'+num+r')?',p))) or (method=='POST' and (p in {risk8,risk8+'/rules',risk8+'/assignments'} or re.fullmatch(risk8+'/'+num+r'/action',p))))
  is_imp8=part8 and ((method=='GET' and (p==imp8 or re.fullmatch(imp8+'/'+num+r'(?:/rows/'+num+r')?',p))) or (method=='POST' and (p in {imp8+'/upload',imp8+'/manual'} or re.fullmatch(imp8+'/'+num+r'/rows/'+num+r'/review',p))))
  nr='/api/notifications-r'
  is_nr=part8 and ((method=='GET' and (p in {nr,nr+'/quarterly'} or re.fullmatch(nr+'/'+num+r'(?:/evidence/'+num+r')?',p))) or (method=='POST' and (p==nr or re.fullmatch(nr+'/'+num+r'/(?:register|verify|evidence)',p))))
  c9='/api/control9/'
  f11='/api/finance11/'
  is_control9=part09_enabled() and any(p==c9+x or p.startswith(c9+x+'/') for x in ('schedule','findings','acts','member-requests'))
  is_finance11=part11_enabled() and p.startswith(f11)
  import next12_integration as newer
  import next13_integration
  specialist=newer.route(p) or next13_integration.route(p)
  is_new=specialist is not None
  is_dash=method=='GET' and p=='/api/suite/dashboard'
  is_password=method=='POST' and p=='/api/suite/password'
  if not (is_access or is_org or is_contract or is_workspace5 or is_analytics or is_document6 or is_task6 or is_dash or is_password or is_case7 or is_rep7 or is_sc7 or is_cab7 or is_pf8 or is_risk8 or is_imp8 or is_nr or is_control9 or is_finance11 or is_new):return self.part02_error()
  try:
   with app.connect() as c:
    # Part4 identity may log expiry; establish the mutation transaction before
    # resolving the role so authorization, expiry and write are one unit.
    if part04_enabled():
     if method=='POST':c.execute('BEGIN IMMEDIATE')
     import access
     identity=access.identity(c,self.bearer())
     if not identity:return self.send(401,{'error':'Войдите в систему'})
     if is_access and p=='/api/access/me' and method=='GET':
      view=access.my_view(c,identity['login'],identity.get('role'))
      return self.send(200,{**view,**identity})
     if is_access and p=='/api/access/switch' and method=='POST':
      d=self.body()
      if not isinstance(d,dict) or set(d)!={'role'} or not isinstance(d['role'],str):return self.send(400,{'error':'Укажите роль'})
      return self.send(200,access.switch(c,self.bearer(),d['role']))
    u=self.user(c)
    if not u:return self.send(403 if part04_enabled() else 401,{'error':'Выберите действующую роль' if part04_enabled() else 'Войдите в систему'})
    narrow7=part7 and u['role'] in {'applicant','cc','accountant','council','council_secretary','deputy_council','director'}
    import workspace_next
    narrow_control=workspace_next.control_only(c,u);narrow_finance=workspace_next.finance_only(c,u)
    plan_reader=False
    if part12_enabled() and is_control9 and method=='GET' and p.startswith(c9+'schedule/plans'):
     import control9_schedule
     plan_reader=control9_schedule.function(c,u,'council_reader')
    narrow_new=newer.narrow(c,u)
    narrow=bool(narrow7 or narrow_control or narrow_finance or narrow_new)
    dash_access=is_dash or is_password or is_workspace5 and p=='/api/workspace5/dashboard' or is_analytics
    if narrow and not (dash_access or is_new or plan_reader or is_case7 and narrow7 and not narrow_control and not narrow_finance and not narrow_new or is_control9 and narrow_control or is_finance11 and not narrow_new and (narrow_finance or narrow7 and not narrow_control and u['role']=='applicant')):
     return self.part02_error(403)
    if is_new:target_module=specialist
    elif is_control9:
     if p.startswith(c9+'schedule'):import control9_schedule as target_module
     elif p.startswith(c9+'findings'):import control9_findings as target_module
     elif p.startswith(c9+'member-requests'):import control9_member as target_module
     else:import control9_acts as target_module
    elif is_finance11:
     import finance11_ledger,finance11_reconcile,finance11_obligations,finance11_loans
     key=p[len(f11):].split('/')[0]
     mapping={**{k:finance11_ledger for k in ('funds','accounts','entries','proposals','evidence')},**{k:finance11_reconcile for k in ('imports','reconciliations','acts','fund-acts')},**{k:finance11_obligations for k in ('rules','obligations','allocations','markers','charge-corrections','allocation-suggestions','member-acts','member-obligations','case-obligations')},**{k:finance11_loans for k in ('loans','loan-allocations','security','placements')}}
     target_module=mapping.get(key)
     if target_module is None:return self.part02_error()
    elif is_nr:
     import notifications_r as target_module
    elif is_pf8:
     import portfolio8 as target_module
    elif is_risk8:
     import risks8 as target_module
    elif is_imp8:
     import import8 as target_module
    elif is_case7:
     import membership7 as target_module
    elif is_rep7:
     import membership7_access as target_module
    elif is_sc7:
     import selfcontrol7 as target_module
    elif is_cab7:
     import cabinet7 as target_module
    elif is_access:target_module=access
    elif is_document6:
     import documents6 as target_module
    elif is_task6:
     import tasks6 as target_module
    elif is_analytics:
     import analytics as target_module
    elif is_workspace5:
     import workspace5 as target_module
    elif is_contract:
     import contracts as target_module
    else:target_module=organization
    if is_dash and narrow:
     role=portal.ROLES[u['role']]
     result=(200,{'part02':True,'part03':True,'part04':True,'part05':True,'part06':True,'part07':True,'part08':part08_enabled(),'part09':part09_enabled(),'part11':part11_enabled(),'part10':part10_enabled(),'part12':part12_enabled(),'part13':part13_enabled(),'next12_narrow':narrow_new,'control9_narrow':narrow_control,'finance11_narrow':narrow_finance,'login':u['login'],'role':role['name'],'role_id':role['id'],'restricted':True,'counts':[],'signals':[],'signal_count':0,'modules':[],'access_roles':access.roles_for(c,u['login']),'access_notices':[]})
    elif is_dash:
     result=organization.get(c,u,'/api/organizations',{})
     if not result or result[0]!=200:return self.part02_error(403)
     listing=result[1]; role=portal.ROLES[u['role']]
     out={'part02':True,'login':u['login'],'role':role['name'],'role_id':role['id'],'restricted':True,'counts':[{'registry':1,'name':'Организации','count':listing['total'],'open':sum(not x.get('archived',False) for x in listing['items'])}],'signals':[],'signal_count':0,'modules':[]}
     if part03_enabled():
      import contracts
      out['part03']=True
      for reg,name,path in [(4,'Договоры','/api/contracts'),(5,'Объекты','/api/objects')]:
       cr=contracts.get(c,u,path,{})
       if cr is not None and cr[0]==200:
        listing=cr[1];out['counts'].append({'registry':reg,'name':name,'count':listing['total'],'open':sum(x.get('workflow')!='archived' for x in listing['items'])})
      if part04_enabled():
       out['part04']=True
       if part05_enabled():out['part05']=True
       if part06_enabled():out['part06']=True
       if part07_enabled():out['part07']=True
       if part08_enabled():out['part08']=True
       if part09_enabled():out['part09']=True
       if part11_enabled():out['part11']=True
       if part10_enabled():out['part10']=True
       if part12_enabled():out['part12']=True
       if part13_enabled():out['part13']=True
       view=access.my_view(c,u['login'],u['role'])
       out['access_roles']=access.roles_for(c,u['login'])
       out['access_notices']=view.get('notices',[])
      result=(200,out)
     else:result=(200,out)
    elif method=='GET':result=target_module.get(c,u,p,parse_qs(url.query,keep_blank_values=is_analytics))
    else:
     d=self.body()
     if not part04_enabled():c.execute('BEGIN IMMEDIATE')
     if is_new:
      c.execute('SAVEPOINT next12_http_write')
      try:
       result=target_module.post(c,u,p,d)
       if result is None or result[0]>=400:c.execute('ROLLBACK TO next12_http_write')
      except BaseException:
       c.execute('ROLLBACK TO next12_http_write');raise
      finally:c.execute('RELEASE next12_http_write')
     else:result=(200,change_password(c,u,d)) if is_password else target_module.post(c,u,p,d)
     if part10_enabled() and is_control9 and p.startswith(c9+'acts') and d.get('action')=='handoff_dk' and result and result[0]<300:
      import discipline10
      discipline10.sync_ready(c)
   if result is None:return self.part02_error()
   if len(result)==4:
    status,data,mime,filename=result
    self._attachment_filename=quote(str(filename),safe='')
    return self.send(status,data,mime)
   return self.send(result[0],result[1])
  except organization.Reject as exc:return self.send(exc.status,{'error':exc.message})
  except PermissionError:return self.part02_error(403)
  except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):
   return self.send(400,{'error':'Некорректные данные или недоступная операция'})
 def do_HEAD(self):
  if part02_enabled():return self.part02_error()
  return super().do_HEAD()
 def send(self,status,data,typ='application/json; charset=utf-8'):
  b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
  login_address=getattr(self,'_part02_login_address',None)
  if login_address and status in (400,401):
   with LOGIN_LOCK:LOGIN_FAILURES.setdefault(login_address,[]).append(time.monotonic())
  self.send_response(status)
  if getattr(self,'_attachment_filename',None):
   self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+self._attachment_filename)
  self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','SAMEORIGIN');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'");self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if part02_enabled():return self.part02_dispatch("GET")
  p=urlparse(self.path).path
  files=PART02_ASSETS|{'/legacy-portal':('portal.html','text/html; charset=utf-8')}
  if p in files:
   if p.startswith(('/control9_','/finance11_','/discipline10_','/legal10_','/governance12_','/part13_','/reference13_')):return self.send(404,{'error':'Нет раздела'})
   if p in {'/membership7_ui.js','/membership7_ui.css','/cabinet7_ui.js','/cabinet7_ui.css','/portfolio8_ui.js','/portfolio8_ui.css','/risks8_ui.js','/risks8_ui.css','/import8_ui.js','/import8_ui.css','/notifications_r.js','/notifications_r.css'}:return self.send(404,{'error':'Нет раздела'})
   f,m=files[p];content=(app.ROOT/f).read_bytes()
   if p=='/':content=re.sub(br'<!--PART(?:0[789]|10|11|12|13)_ASSETS_BEGIN-->.*?<!--PART(?:0[789]|10|11|12|13)_ASSETS_END-->',b'',content,flags=re.S)
   return self.send(200,content,m)
  if p.startswith('/module/'):
   name=p.split('/')[-1]
   if name not in {k for k,_,_ in MODULES}:return self.send(404,{'error':'Нет раздела'})
   return self.send(200,embedded(name),'text/html; charset=utf-8')
  if p not in ('/api/suite/dashboard','/api/suite/accounts','/api/suite/assistants','/api/suite/imports'):return super().do_GET()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    if p.endswith('/dashboard'):out=dashboard(c,u)
    elif p.endswith('/accounts'):out=accounts(c,u)
    elif p.endswith('/imports'):out=import_list(c,u)
    else:out=[x for x in ai_center.PASSPORTS if x['owner']==u['role']]
   return self.send(200,out)
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
 def do_POST(self):
  if part02_enabled():return self.part02_dispatch("POST")
  actions={'/api/suite/account':account_action,'/api/suite/password':change_password,'/api/suite/assistant':assistant,'/api/suite/import-batch':import_batch,'/api/suite/import-review':import_review}
  if self.path not in actions:return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE');out=actions[self.path](c,u,d)
   return self.send(200,out)
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error) as e:return self.send(400,{'error':str(e) if isinstance(e,ValueError) else 'Некорректные данные'})
