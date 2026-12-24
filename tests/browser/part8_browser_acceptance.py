"""Portable actual-browser Part 8 acceptance (fresh synthetic SQLite and Chromium profile).
No downloads, production databases, real credentials or external integrations.
Exit 2 = installed browser not usable; exit 1 = exercised check failed; exit 0 = checks passed.
"""
import argparse
import contextlib
import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import tempfile
import threading
import urllib.parse

import part5_browser_acceptance as b
import part6_browser_acceptance as b6
import wizard

MONITOR='КАУ А'
LEAD='КАУ А — ведущий специалист'
CHIEF='КАУ А — второй проверяющий'
PRESIDENT='Президент'
UIT='УИТ'
MEMBER_A='Член А'
MEMBER_B='Член Б'


def ro(db):
    c=sqlite3.connect(pathlib.Path(db).resolve().as_uri()+'?mode=ro',uri=True)
    c.row_factory=sqlite3.Row
    return contextlib.closing(c)


def scalar(db,sql,args=()):
    with ro(db) as c:
        row=c.execute(sql,args).fetchone()
        return row[0] if row else None


def one(db,sql,args=()):
    with ro(db) as c:
        row=c.execute(sql,args).fetchone()
        return dict(row) if row else None


def entry(db,external):
    return one(db,"SELECT id,title,source,data FROM entries WHERE json_extract(data,'$.external_id')=?",(external,))


def fixture(db,creds):
    by_label={x['label']:x for x in creds}
    for label in (MONITOR,LEAD,CHIEF,PRESIDENT,UIT,MEMBER_A,MEMBER_B):
        assert label in by_label,'Synthetic fixture role missing: '+label
    risk=entry(db,'PART5-DEMO-C4');compare=entry(db,'PART3-DEMO-C2');obj=entry(db,'PART3-DEMO-O1');import_contract=entry(db,'PART3-DEMO-C1')
    assert risk and compare and obj and import_contract,'Required synthetic Part8 records missing'
    rule=one(db,"SELECT id,key,version FROM risk_rules8 WHERE key='deadline' AND kind='deadline' AND state='active'")
    assert rule,'Active synthetic deadline rule missing'
    owner=scalar(db,'SELECT organization FROM co_meta WHERE entry_id=?',(risk['id'],))
    assert owner and owner==scalar(db,'SELECT organization FROM member_accounts WHERE login=?',(by_label[MEMBER_A]['login'],)),'Risk not in member A fixture'
    assert owner!=scalar(db,'SELECT organization FROM member_accounts WHERE login=?',(by_label[MEMBER_B]['login'],)),'Member isolation fixture missing'
    for label,fn in ((MONITOR,'monitor'),(LEAD,'lead'),(CHIEF,'chief')):
        assert scalar(db,"SELECT count(*) FROM risk_assignments8 WHERE contract_id=? AND organization=? AND login=? AND function=? AND revoked_at IS NULL",(risk['id'],owner,by_label[label]['login'],fn))==1,'Risk assignment fixture missing: '+fn
    assert scalar(db,"SELECT count(*) FROM risk_cases8 WHERE contract_id=? AND rule_key=?",(risk['id'],rule['key']))==0,'Fresh A risk must not be pre-created'
    foreign=one(db,'SELECT id,contract_id FROM risk_cases8 WHERE organization!=? ORDER BY id LIMIT 1',(owner,))
    assert foreign,'Foreign synthetic risk fixture missing'
    imp=one(db,"SELECT r.id,r.batch_id,r.line,r.record_id,r.changes,b.source FROM import_rows8 r JOIN import_batches8 b ON b.id=r.batch_id WHERE r.state='staged' AND r.record_id=? AND b.organization=? ORDER BY r.id LIMIT 1",(import_contract['id'],owner))
    assert imp and json.loads(imp['changes'] or '{}').get('price'),'Protected staged price fixture missing'
    owner_data=json.loads(scalar(db,'SELECT data FROM entries WHERE id=?',(owner,)))
    return {'by_label':by_label,'risk':risk,'compare':compare,'object':obj,'import_contract':import_contract,'owner':owner,'owner_inn':owner_data['inn'],'rule':rule,'foreign':foreign,'import_row':imp}


def text(cdp,value):return b.content_contains(cdp,value)
def visible(cdp,label):return b6.visible_button(cdp,label)
def navigate(cdp,section):b6.navigate(cdp,section)
def heading(cdp,value):
    return cdp.evaluate("Array.from(document.querySelectorAll('#content h2')).some(n=>n.textContent.trim()==="+json.dumps(value)+")")
def open_table(cdp,section,label,ready=None):
    navigate(cdp,section)
    b.wait_for(lambda:visible(cdp,label),'permitted table row')
    b.button(cdp,label)
    if ready:b.wait_for(lambda:heading(cdp,ready),'record detail')
def form_submit(cdp,cls,fields,wait=True):
    b.wait_for(lambda:cdp.evaluate('!!document.querySelector('+json.dumps('#content '+cls)+')'),'manual form')
    for key,value in fields.items():b.fill(cdp,'#content '+cls+' [name="'+key+'"]',str(value))
    b.click(cdp,'#content '+cls+' button[type=submit]')
    if wait:b.wait_for(lambda:cdp.evaluate('!document.querySelector('+json.dumps('#content '+cls)+')'),'manual save')
def risk_action(cdp,label,extra=None):
    b.button(cdp,label)
    form_submit(cdp,'.risk-form',{'reason':'Учебное основание браузерной приёмки',**(extra or {})})
def risk_id(cdp):
    n=cdp.evaluate(r"Number((document.querySelector('#content h2')?.innerText.match(/^Дело риска №(\d+)$/)||[])[1])")
    return n if isinstance(n,int) and n>0 else None

def batch_id(cdp):
    n=cdp.evaluate(r"Number((document.querySelector('#content h2')?.innerText.match(/^Пакет №(\d+)$/)||[])[1])")
    return n if isinstance(n,int) and n>0 else None

def current_http(cdp,path):
    # Deliberately read-only direct ID probe with the browser's own current token.
    # Never return the bearer token, credential values or response body to the report.
    return cdp.evaluate("(async()=>{const r=await fetch("+json.dumps(path)+",{headers:{Authorization:'Bearer '+token},cache:'no-store',credentials:'same-origin'});return r.status})()")

def attach_file(cdp,path,selector='#content input[type=file]'):
    node=cdp.call('DOM.getDocument')['root']['nodeId'];target=cdp.call('DOM.querySelector',nodeId=node,selector=selector)['nodeId'];assert target,'File input missing'
    cdp.call('DOM.setFileInputFiles',nodeId=target,files=[str(path)])

def resources_local(cdp):
    return cdp.evaluate("performance.getEntriesByType('resource').every(e=>{try{const u=new URL(e.name);return u.origin===location.origin||['blob:','data:'].includes(u.protocol)}catch{return false}})")


def exercise(cdp,url,db,creds,report,screenshot_dir=None):
    f=fixture(db,creds);who=f['by_label'];contract=f['risk']['id'];rule=f['rule']['id'];today=dt.datetime.now(dt.timezone.utc).date();deadline=(today+dt.timedelta(days=7)).isoformat()
    def passed(name,**extra):report.append({'check':name,'status':'pass',**extra})
    def enter(label):b.login(cdp,url,who[label]);b.wait_for(lambda:cdp.evaluate("!!document.querySelector('.w5-dashboard')"),'dashboard')
    def leave():assert resources_local(cdp),'Unexpected external page resource URL';b.logout(cdp)
    def case(label,id):enter(label);open_table(cdp,'risks8','Дело №'+str(id),'Дело риска №'+str(id))
    def assert_state(id,state):assert scalar(db,'SELECT state FROM risk_cases8 WHERE id=?',(id,))==state,'Unexpected persisted risk state: '+state
    def assert_menu_absent(section):assert not cdp.evaluate("!!document.querySelector('#nav [data-section='+JSON.stringify("+json.dumps(section)+")+']')"),'Unauthorized menu item'

    # Verify actual authorized portfolio and its confirmed comparison/checklist projections.
    enter(MONITOR)
    open_table(cdp,'portfolio8-contracts',f['compare']['title'],f['compare']['title'])
    b.button(cdp,'Сравнение');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('table[aria-label=\"Исходные и текущие условия\"]')"),'confirmed procurement comparison table')
    assert text(cdp,'Первоначальная цена') or text(cdp,'Цена'),'Price comparison missing'
    assert text(cdp,'Предыдущая и повторная закупка') and text(cdp,'Учебный договор 1'),'Repeat procurement comparison missing'
    assert text(cdp,'101.250') or text(cdp,'101.25'),'Confirmed volume comparison missing'
    # Stored comparison fixture is viewed, not falsely reported as created in the browser.
    passed('KAU portfolio table and comparison UI (seeded confirmed facts viewed)')
    open_table(cdp,'portfolio8-objects',f['object']['title'],f['object']['title'])
    b.button(cdp,'Чек-лист');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('table[aria-label=\"Чек-лист\"]')"),'object checklist table')
    assert text(cdp,'ПСД') and text(cdp,'ППР') and text(cdp,'Отсутствие не считается нарушением') and text(cdp,'В наличии') and text(cdp,'Отсутствует'),'Object checklist meaning or seeded states missing'
    passed('object preparation checklist UI (seeded approved material states viewed)')
    # Browser creates a genuinely new evaluation in the monitor's assigned scope.
    navigate(cdp,'signals8');b.button(cdp,'Зафиксировать факт по правилу');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content select[name=rule_id]')"),'scoped monitor options')
    assert cdp.evaluate("[...document.querySelector('#content select[name=contract_id]').options].some(o=>o.value==="+json.dumps(str(contract))+")"),'Monitor contract option missing'
    assert not cdp.evaluate("[...document.querySelector('#content select[name=contract_id]').options].some(o=>o.value==="+json.dumps(str(f['foreign']['contract_id']))+")"),'Foreign contract offered in monitor options'
    form_submit(cdp,'.risk-form',{'contract_id':contract,'rule_id':rule,'reason':'Учебный календарный сигнал'})
    id=b.wait_for(lambda:risk_id(cdp),'new risk after evaluation');assert_state(id,'signal')
    assert scalar(db,'SELECT contract_id FROM risk_cases8 WHERE id=?',(id,))==contract
    assert scalar(db,'SELECT COUNT(*) FROM risk_observations8 WHERE case_id=?',(id,))>=1
    assert text(cdp,'не устанавливает нарушение'),'Signal/violation distinction missing'
    assert not visible(cdp,'Оценить'),'Monitor can perform expert assessment'
    risk_action(cdp,'Сверить сигнал');assert_state(id,'verified');passed('monitor recorded fresh observed fact and verified signal through UI')
    assert current_http(cdp,'/api/risks8/'+str(f['foreign']['id']))==404,'Foreign risk ID accessible to monitor'
    leave()
    # Separate lead creates expert assessment and file-backed proof. This internal marker must never be shown to member.
    case(LEAD,id);private='ВНУТРЕННЯЯ УЧЕБНАЯ ОЦЕНКА 8 — НЕ ПУБЛИКОВАТЬ';risk_action(cdp,'Оценить',{'outcome':'confirmed','priority':'high','summary':private});assert_state(id,'assessed')
    assert not visible(cdp,'Подтвердить оценку'),'Lead can confirm own assessment'
    proof=db.parent/'part8-risk-proof.txt';proof_bytes='Только учебное внутреннее доказательство'.encode('utf-8');proof.write_bytes(proof_bytes)
    b.button(cdp,'Прикрепить доказательство');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .risk-form input[type=file]')"),'evidence attachment')
    attach_file(cdp,proof);form_submit(cdp,'.risk-form',{'source':'Учебный источник','reference':'Учебная фиксация №8','description':'Учебное внутреннее доказательство','reason':'Приложение к оценке'})
    evidence=one(db,'SELECT id,name,sha256 FROM risk_evidence8 WHERE case_id=? AND name=?',(id,proof.name));assert evidence and evidence['sha256']==hashlib.sha256(proof_bytes).hexdigest(),'Evidence file not persisted or digest invalid'
    b.wait_for(lambda:visible(cdp,'Скачать '+proof.name),'visible evidence download')
    downloads=db.parent/'risk-browser-downloads';downloads.mkdir();cdp.call('Browser.setDownloadBehavior',behavior='allow',downloadPath=str(downloads));b.button(cdp,'Скачать '+proof.name)
    p=b.wait_for(lambda:next((x for x in downloads.glob('*.txt') if x.is_file() and x.stat().st_size==len(proof_bytes)),None),'evidence download');assert p.read_bytes()==proof_bytes,'Downloaded file differs'
    passed('independent lead assessment, uploaded proof and actual download with matching digest');leave()
    case(CHIEF,id);risk_action(cdp,'Подтвердить оценку');assert_state(id,'confirmed')
    # Future recipient packet: ready, never fabricated delivery.
    b.button(cdp,'Подготовить пакет передачи');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .risk-form [name=evidence_ids]')"),'evidence selection')
    b.click(cdp,'#content .risk-form input[name=evidence_ids][value="'+str(evidence['id'])+'"]')
    form_submit(cdp,'.risk-form',{'target':'kk','deadline':deadline,'reason':'Учебный пакет будущему КК'})
    handoff=one(db,"SELECT state,sent_at FROM risk_handoffs8 WHERE case_id=? AND kind='handoff' AND target='kk'",(id,));assert handoff=={'state':'ready','sent_at':None},'Handoff incorrectly sent or missing'
    assert text(cdp,'не отправлено'),'Ready/not sent indicator missing'
    passed('independent chief confirmation and future handoff remains ready, unsent');leave()
    case(LEAD,id);public='Учебный разрешённый итог браузерной приёмки';risk_action(cdp,'Подготовить публикацию',{'result':public,'instructions':'Сверить сроки учебного договора','deadline':deadline,'materials':'Учебная публичная памятка'})
    pub=one(db,"SELECT id,state FROM risk_publications8 WHERE case_id=? ORDER BY revision DESC LIMIT 1",(id,));assert pub and pub['state']=='proposed';assert not visible(cdp,'Утвердить публикацию'),'Publication author can approve own publication';leave()
    case(CHIEF,id);risk_action(cdp,'Утвердить публикацию');assert scalar(db,'SELECT state FROM risk_publications8 WHERE id=?',(pub['id'],))=='published';passed('independent publication approval through UI');leave()
    enter(MEMBER_A);assert_menu_absent('signals8');assert_menu_absent('risk-rules8');assert_menu_absent('risk-assignments8');open_table(cdp,'risks8','Публикация №'+str(pub['id']),'Публикация №'+str(pub['id']))
    assert text(cdp,public) and text(cdp,'Учебная публичная памятка') and not text(cdp,private) and not text(cdp,proof.name),'Publication projection leaked or missing'
    assert not visible(cdp,'Закрыть риск') and not visible(cdp,'Утвердить публикацию') and current_http(cdp,f'/api/risks8/{id}/evidence/{evidence["id"]}')==404,'Member obtained internal access'
    passed('own member sees published immutable result, not internal assessment or file');leave()
    enter(MEMBER_B);navigate(cdp,'risks8');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .risk-view')&&(document.querySelector('#content').innerText.includes('Показано')||document.querySelector('#content').innerText.includes('Доступные записи'))"),'foreign member risk list')
    assert not text(cdp,public) and current_http(cdp,'/api/risks8/'+str(pub['id']))==404,'Foreign member publication accessible'
    passed('second member cannot see or fetch foreign publication');leave()

    # Technical upload is actually performed in the UI with a fresh local synthetic CSV.
    enter(UIT);assert_menu_absent('risks8');navigate(cdp,'import8');b.button(cdp,'Загрузить файл');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .i8-form input[type=file]')"),'technical import form')
    synthetic_key='BROWSER-8-PREVIEW-ONLY';csv_path=db.parent/'part8-browser-import.csv'
    with csv_path.open('x',encoding='utf-8',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['organization_inn','external_id','title']);writer.writerow([f['owner_inn'],synthetic_key,'Учебная неполная строка браузера'])
    attach_file(cdp,csv_path);form_submit(cdp,'.i8-form',{'organization':f['owner'],'source':'Учебная браузерная загрузка 8','observed_at':today.isoformat(),'coverage':'Синтетический тест неполной строки; без реальных источников'})
    new_batch=b.wait_for(lambda:batch_id(cdp),'actual technical CSV batch')
    assert new_batch!=f['import_row']['batch_id'],'Expected distinct uploaded batch';assert scalar(db,'SELECT COUNT(*) FROM import_batches8 WHERE id=?',(new_batch,))==1
    assert not text(cdp,synthetic_key) and not text(cdp,'Учебная неполная строка браузера') and not visible(cdp,'Строка 1'),'Technical role saw business row content'
    # Existing verified fixture batch: technical metadata only, no business detail.
    b.button(cdp,'Все пакеты');open_table(cdp,'import8','Пакет №'+str(f['import_row']['batch_id']),'Пакет №'+str(f['import_row']['batch_id']))
    probe='/api/import8/'+str(f['import_row']['batch_id'])+'/rows/'+str(f['import_row']['id'])
    technical=cdp.evaluate("(async()=>{const r=await fetch("+json.dumps(probe)+",{headers:{Authorization:'Bearer '+token},cache:'no-store'});const d=await r.json();return {status:r.status,safe:Object.keys(d).every(k=>['id','line','version','state'].includes(k))}})()")
    assert not visible(cdp,'Строка '+str(f['import_row']['line'])) and technical=={'status':200,'safe':True},'UIT can access business import payload'
    passed('UIT actual local CSV upload and technical-only seeded batch projection');leave()
    # Scoped KAU reviews seeded protected price difference and creates pending canonical request.
    imp=f['import_row'];before=one(db,'SELECT e.data,m.version FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.id=?',(imp['record_id'],));diff=json.loads(imp['changes'])['price'];old_price=json.loads(before['data'])['price']
    enter(MONITOR);open_table(cdp,'import8','Пакет №'+str(imp['batch_id']),'Пакет №'+str(imp['batch_id']));b.button(cdp,'Строка '+str(imp['line']));b.wait_for(lambda:text(cdp,'Предлагаемые изменения'),'scoped import diff')
    assert text(cdp,'Цена') and text(cdp,str(diff['new'])),'Protected price preview missing';b.button(cdp,'Подтвердить сверку');form_submit(cdp,'.i8-form',{'reason':'Учебная сверка подтверждённого источника'})
    imported=one(db,'SELECT state,request_id FROM import_rows8 WHERE id=?',(imp['id'],));assert imported and imported['state']=='proposal_created' and imported['request_id'],'Canonical protected change request not created'
    current_price=json.loads(scalar(db,'SELECT data FROM entries WHERE id=?',(imp['record_id'],)))['price'];assert current_price==old_price,'Import changed protected price without independent approval'
    req=imported['request_id'];assert scalar(db,'SELECT state FROM co_requests WHERE id=?',(req,))=='pending';passed('KAU staged price preview and manual confirmation creates pending protected request, no immediate change');leave()
    # Independent chief opens the specific canonical request and approves outside the import screen.
    enter(CHIEF);open_table(cdp,'contracts',f['import_contract']['title'],f['import_contract']['title']);b.button(cdp,'Изменения и допсоглашения')
    expr="(()=>{const row=[...document.querySelectorAll('#content .ctr-record')].find(x=>x.querySelector('dl dd')?.textContent.trim()==="+json.dumps(str(req))+");const n=row&&[...row.querySelectorAll('button')].find(b=>b.textContent.trim()==='Подтвердить изменение'&&!b.disabled);if(!n)return false;n.click();return true;})()"
    b.wait_for(lambda:cdp.evaluate(expr),'independent protected request approval button');form_submit(cdp,'.ctr-form',{'reason':'Учебное независимое подтверждение цены'})
    assert scalar(db,'SELECT state FROM co_requests WHERE id=?',(req,))=='confirmed','Protected request not independently confirmed';new_price=json.loads(scalar(db,'SELECT data FROM entries WHERE id=?',(imp['record_id'],)))['price']
    import decimal
    assert decimal.Decimal(str(new_price))==decimal.Decimal(str(diff['new'])),'Confirmed price does not match preview';passed('separate chief confirms exact canonical protected price request via contract UI');leave()

    # Actual Part8 dashboard chart values against the same scoped analytics API, including null points.
    enter(PRESIDENT);b.dashboard(cdp);b.fill(cdp,'select[name=direction]','risks8');b.wait_for(lambda:cdp.evaluate("document.querySelector('select[name=direction]')?.value==='risks8'&&document.querySelector('.w5-filter-status')?.innerText.includes('Текущий срез')"),'current risk graph')
    for days in (7,30,90):
        b.click(cdp,f'[data-period="{days}"]');b.wait_for(lambda days=days:cdp.evaluate("document.querySelector('[data-period="+json.dumps(str(days))+"]')?.getAttribute('aria-pressed')==='true'&&document.querySelector('.w5-filter-status')?.innerText.includes('События с')&&!!document.querySelector('.w5-history-values tbody')"),'risk history period')
        path='/api/workspace5/analytics?period='+str(days)+'&direction=risks8'
        observed=cdp.evaluate("(async()=>{const r=await fetch("+json.dumps(path)+",{headers:{Authorization:'Bearer '+token},cache:'no-store'});const d=await r.json();const s=(d.history||[]).find(x=>x.section==='risks8');const vals=[...document.querySelectorAll('.w5-history-values tbody tr td:last-child')].map(n=>n.textContent.trim());const expected=(s?.points||[]).map(p=>p.value===null?'Нет данных':new Intl.NumberFormat('ru-RU').format(p.value));return {length:vals.length,match:JSON.stringify(vals)===JSON.stringify(expected),svg:!!document.querySelector('.w5-history-host svg'),known:(s?.points||[]).some(p=>typeof p.value==='number'&&p.value>0)}})()")
        assert observed and observed['length']==days and observed['match'] and observed['svg'] and observed['known'],'Risk history graph or date values differ from scoped series: '+str(observed)
        passed('real risk history chart and identical scoped point values',period=days)
    b.click(cdp,'[data-period=current]');b.wait_for(lambda:cdp.evaluate("document.querySelector('.w5-filter-status')?.innerText.includes('Текущий срез')"),'return current')
    if screenshot_dir is not None:b.screenshot(cdp,screenshot_dir,'part8-president-current')
    navigate(cdp,'risks8');b.wait_for(lambda:visible(cdp,'Дело №'+str(id)) and visible(cdp,'Дело №'+str(f['foreign']['id'])),'all President scoped cases')
    for width,height,scale in ((390,844,1),(640,450,2),(1366,800,1)):
        cdp.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=scale,mobile=False);b.wait_for(lambda width=width:cdp.evaluate('window.innerWidth=== '+str(width)),'viewport reflow')
        measure=cdp.evaluate("(()=>{const e=document.querySelector('#content .registry-table-scroll');return {page:document.documentElement.scrollWidth,viewport:innerWidth,table:!!e,client:e?.clientWidth,scroll:e?.scrollWidth,sticky:e?.querySelector('th')?getComputedStyle(e.querySelector('th')).position:null}})()")
        assert measure and measure['table'] and measure['page']<=measure['viewport']+2 and measure['sticky']=='sticky','Risk table overflows viewport or header not sticky: '+str(measure)
        if width==390:assert measure['scroll']>measure['client'],'Expected local horizontal table scrolling'
        passed('responsive risk table with local overflow and sticky headers',width=width,device_scale=scale)
    cdp.call('Emulation.clearDeviceMetricsOverride')
    # Focus and open a real row by keyboard rather than clicking.
    assert cdp.evaluate("(()=>{const b=[...document.querySelectorAll('#content .registry-row-title')].find(n=>n.textContent.trim()==="+json.dumps('Дело №'+str(id))+" );if(!b)return false;b.focus();return document.activeElement===b})()")
    cdp.key('Enter','Enter',13);b.wait_for(lambda:heading(cdp,'Дело риска №'+str(id)),'keyboard row activation');passed('keyboard risk row activation')
    leave();assert not cdp.exceptions,'Unhandled Runtime JavaScript exception';passed('no Runtime JavaScript exceptions; page resources loopback only')
    report.append({'check':'native toolbar zoom','status':'not-checked'})


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--browser',help='Existing Chrome/Edge/Chromium executable');parser.add_argument('--screenshot-dir',type=pathlib.Path,help='Fresh directory under OS temp for clipped synthetic dashboard');args=parser.parse_args();screenshot_dir=None
    if args.screenshot_dir:
        screenshot_dir=args.screenshot_dir.resolve();temp_root=pathlib.Path(tempfile.gettempdir()).resolve()
        if temp_root not in screenshot_dir.parents or screenshot_dir.exists():parser.error('Screenshot directory must be fresh within OS temp')
    report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-part8-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp);proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}));return 2
        server=None;thread=None
        try:
            db,creds=wizard.init_part8(wizard.prepare(root/'isolated-training'))
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            if screenshot_dir is not None:screenshot_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
            exercise(cdp,f'http://127.0.0.1:{server.server_port}',db,creds,report,screenshot_dir);print(json.dumps({'status':'pass','checks':report},ensure_ascii=False));return 0
        except Exception as exc:
            print(json.dumps({'status':'fail','error':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__,'checks':report},ensure_ascii=False));return 1
        finally:
            try:cdp.call('Browser.close')
            except Exception:pass
            cdp.close();b.stop_browser(proc)
            if server:server.shutdown();server.server_close()
            if thread:thread.join(timeout=5)

if __name__=='__main__':raise SystemExit(main())
