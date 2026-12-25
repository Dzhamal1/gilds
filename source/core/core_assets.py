"""Локальные ресурсы интерфейса и совместимые встроенные страницы."""
import re
from layout import web_file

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
def embedded(name):
 files={k:('admin_config' if k=='admin-config' else k) for k,_,_ in MODULES}
 path=web_file(files[name]+'.html')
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
 '/suite-sections.js':('suite-sections.js','application/javascript; charset=utf-8'),
 '/suite-navigation.js':('suite-navigation.js','application/javascript; charset=utf-8'),
 '/suite-dashboard.js':('suite-dashboard.js','application/javascript; charset=utf-8'),
 '/suite-legacy.js':('suite-legacy.js','application/javascript; charset=utf-8'),
 '/org.css':('org.css','text/css; charset=utf-8'),
 '/org.js':('org.js','application/javascript; charset=utf-8'),
 '/contracts.css':('contracts.css','text/css; charset=utf-8'),
 '/contracts.js':('contracts.js','application/javascript; charset=utf-8'),
 '/access_ui.css':('access_ui.css','text/css; charset=utf-8'),
 '/access_ui.js':('access_ui.js','application/javascript; charset=utf-8'),
 '/design.css':('design.css','text/css; charset=utf-8'),
 '/page-help.css':('page-help.css','text/css; charset=utf-8'),
 '/page-help.js':('page-help.js','application/javascript; charset=utf-8'),
 '/workspace5.css':('workspace5.css','text/css; charset=utf-8'),
 '/workspace5.js':('workspace5.js','application/javascript; charset=utf-8'),
 '/workspace5_plots.js':('workspace5_plots.js','application/javascript; charset=utf-8'),
 '/vendor/echarts.common-6.1.0.min.js':('vendor/echarts.common-6.1.0.min.js','application/javascript; charset=utf-8'),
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
 '/flow_record_ui.js':('flow_record_ui.js','application/javascript; charset=utf-8'),
 '/flow_record_ui.css':('flow_record_ui.css','text/css; charset=utf-8'),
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
 '/finance11_metadata.js':('finance11_metadata.js','application/javascript; charset=utf-8'),
 '/finance11_ui.css':('finance11_ui.css','text/css; charset=utf-8'),
 '/notifications_r.js':('notifications_r.js','application/javascript; charset=utf-8'),
 '/notifications_r.css':('notifications_r.css','text/css; charset=utf-8'),
 '/risks8_ui.js':('risks8_ui.js','application/javascript; charset=utf-8'),
 '/risks8_ui.css':('risks8_ui.css','text/css; charset=utf-8'),
 '/import8_ui.js':('import8_ui.js','application/javascript; charset=utf-8'),
 '/import8_ui.css':('import8_ui.css','text/css; charset=utf-8')
}


# Старые режимы получают только свои assets; перечень неизменяемых путей
# исключает чтение произвольных файлов через каталог vendor или исходники.
ASSET_GROUPS = {
    7: ('/membership7_ui.', '/cabinet7_ui.'),
    8: ('/portfolio8_ui.', '/risks8_ui.', '/import8_ui.', '/notifications_r.'),
    9: ('/control9_', '/flow_record_ui.'),
    10: ('/discipline10_', '/legal10_'),
    11: ('/finance11_',),
    12: ('/governance12_',),
    13: ('/part13_', '/reference13_'),
}

def asset_part(path):
    for part,prefixes in ASSET_GROUPS.items():
        if path.startswith(prefixes):return part
    return None

def local_asset(path,enabled):
    item=PART02_ASSETS.get(path)
    required=asset_part(path)
    if item is None or required is not None and not enabled.get(required):return None
    name,mime=item
    # Повреждённая или недоступная локальная карта не открывает другой путь.
    try:content=web_file(name).read_bytes()
    except (KeyError, FileNotFoundError, ValueError, PermissionError):return None
    if path=='/':content=page_for_mode(content,enabled)
    return content,mime

def page_for_mode(content,enabled):
    if enabled.get(5):
        content=content.replace(b'<body>',b'<body data-mode="part05" class="part05">',1)
    for part in ASSET_GROUPS:
        if not enabled.get(part):
            marker=f'PART{part:02}_ASSETS'.encode()
            content=re.sub(b'<!--'+marker+b'_BEGIN-->.*?<!--'+marker+b'_END-->',b'',content,flags=re.S)
    return content
