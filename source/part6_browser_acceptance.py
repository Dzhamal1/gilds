"""Portable actual-browser Part 6 regression. Fresh synthetic DB/profile only.
No downloads/real integrations. Exit 2 if installed Chromium/Edge unavailable.
"""
import argparse
import datetime as dt
import json
import hashlib
import pathlib
import tempfile
import threading
import time
import zipfile
import part5_browser_acceptance as b
import wizard

A='Учебное обращение А — в работе'
B='Учебное обращение Б — новое'
APPROVED='Учебное обращение А — ответ подготовлен'
TASK='Учебное поручение А — просрочено'
REPORTED='Учебное поручение А — отчёт на проверке'


def navigate(cdp,section):
    b.click(cdp,f'#nav [data-section="{section}"]')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#nav [aria-current=page][data-section="+json.dumps(section)+"]')"),'navigation '+section)


def text(cdp,value):
    return b.content_contains(cdp,value)


def visible_button(cdp,title):
    return cdp.evaluate("Array.from(document.querySelectorAll('#content button')).some(n=>n.textContent.trim()==="+json.dumps(title)+"&&!n.disabled&&n.getClientRects().length)")


def open_record(cdp,title):
    b.button(cdp,title)
    b.wait_for(lambda:text(cdp,title),'record detail '+title)


def action(cdp,label,fields=None):
    b.button(cdp,label)
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content form [name=reason]')"),'action form '+label)
    fields=dict(fields or {})
    fields.setdefault('reason','Учебная браузерная проверка')
    for key,value in fields.items():
        b.fill(cdp,'#content form [name="'+key+'"]',value)
    # The actual form submit control is used rather than a direct API write.
    b.click(cdp,'#content form button[type=submit]')
    b.wait_for(lambda:cdp.evaluate("!document.querySelector('#content form [name=reason]')"),'action completed '+label)


def docs_list(cdp):
    navigate(cdp,'documents6')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .w6-list-filter')&&!!document.querySelector('#content .w6-list')"),'documents list')


def tasks_list(cdp):
    navigate(cdp,'tasks6')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .w6-list-filter')&&!!document.querySelector('#content .w6-list')"),'tasks list')


def exercise(cdp,url,db,creds,report,screenshot_dir=None):
    by_label=lambda label:next(x for x in creds if x['label']==label)
    def passed(check,**kw):report.append({'check':check,'status':'pass',**kw})
    for role,label in [('president','Президент'),('uit','УИТ'),('apu','АПУ А'),('kau','КАУ А'),('member','Член А')]:
        b.login(cdp,url,by_label(label));b.dashboard(cdp)
        b.wait_for(lambda:cdp.evaluate("!!document.querySelector('.structure6 [data-node=assembly]')&&!!document.querySelector('.structure6 [data-node=council]')&&!!document.querySelector('.structure6 [data-node=gd]')"),'organigram')
        assert cdp.evaluate("!!document.querySelector('.structure6 [data-node=sed]')"),'SED structure missing'
        assert cdp.evaluate("document.querySelector('.structure6 [data-current=true]')!==null"),'Current role not highlighted'
        passed('role dashboard and project organigram',role=role)
        if role=='president':
            assert cdp.evaluate("document.querySelectorAll('svg[data-structure-diagram] [data-node]').length===19"),'Full SVG organigram missing nodes'
            assert cdp.evaluate("document.querySelectorAll('svg[data-structure-diagram] path[data-edge]').length===20"),'Routed org connections missing'
            b.click(cdp,'[data-structure-tool=zoom-in]')
            assert cdp.evaluate("document.querySelector('svg[data-structure-diagram]').getAttribute('data-zoomed')==='true'"),'Zoom did not update diagram viewbox'
            b.click(cdp,'[data-structure-tool=fit]')
            assert cdp.evaluate("document.querySelector('svg[data-structure-diagram]').getAttribute('data-zoomed')==='false'"),'Fit did not restore full structure'
            passed('SVG organigram full nodes, connections, zoom and fit')
            b.click(cdp,'#sidebarToggle')
            b.wait_for(lambda:cdp.evaluate("document.querySelector('#workspace').classList.contains('sidebar-collapsed')"),'collapsed desktop sidebar')
            assert cdp.evaluate("document.querySelector('#nav button[data-section=dashboard]').getAttribute('aria-label')?.length>0"),'Collapsed icon lacks accessible label'
            b.click(cdp,'#sidebarToggle')
            b.wait_for(lambda:cdp.evaluate("!document.querySelector('#workspace').classList.contains('sidebar-collapsed')"),'expanded sidebar')
            passed('desktop sidebar collapse, accessible label and expand')
            vendor=cdp.evaluate("(()=>{const h=document.querySelector('.w5-plot-host');const i=window.echarts?.getInstanceByDom(h);return {version:window.echarts?.version||null,renderer:i?.getZr()?.painter?.getType?.()||null,svg:!!h?.querySelector('svg')}})()")
            assert vendor=={'version':'5.6.0','renderer':'svg','svg':True},'Local ECharts SVG renderer not active: '+str(vendor)
            passed('actual pinned ECharts SVG renderer',version=vendor['version'])
            b.click(cdp,'[data-period="7"]')
            b.wait_for(lambda:cdp.evaluate("document.querySelector('[data-period=\"7\"]').getAttribute('aria-pressed')==='true'&&document.querySelector('.w5-filter-status').innerText.includes('События с')"),'7-day analytics results')
            assert cdp.evaluate("!document.querySelector('.w5-primary-plot .w5-chart-row')"),'Historical chart wrongly offered current status drilldowns'
            b.click(cdp,'[data-period="30"]')
            b.wait_for(lambda:cdp.evaluate("document.querySelector('[data-period=\"30\"]').getAttribute('aria-pressed')==='true'&&document.querySelector('.w5-filter-status').innerText.includes('События с')"),'30-day analytics results')
            b.click(cdp,'[data-period="90"]')
            b.wait_for(lambda:cdp.evaluate("document.querySelector('[data-period=\"90\"]').getAttribute('aria-pressed')==='true'&&document.querySelector('.w5-filter-status').innerText.includes('События с')"),'90-day analytics results')
            b.click(cdp,'[data-period=current]');b.dashboard(cdp)
            b.fill(cdp,'select[name=direction]','contracts');b.wait_for(lambda:cdp.evaluate("document.querySelector('select[name=direction]').value==='contracts'&&document.querySelector('.w5-filter-status').innerText.includes('Текущий срез')"),'direction filter')
            b.fill(cdp,'select[name=direction]','all');b.dashboard(cdp)
            passed('actual historical period buttons and scoped direction selector')
        if screenshot_dir is not None and role in ('president','kau'):
            b.screenshot(cdp,screenshot_dir,role);passed('synthetic dashboard and structure screenshot',role=role)
        docs_list(cdp)
        if role=='president':
            b.wait_for(lambda:visible_button(cdp,A) and visible_button(cdp,B),'all synthetic docs')
        elif role in ('apu','member'):
            b.wait_for(lambda:visible_button(cdp,A),'own scoped appeal')
            assert not text(cdp,B),'Foreign appeal title visible'
            if role=='member':
                open_record(cdp,A)
                assert not visible_button(cdp,'Зарегистрировать') and not visible_button(cdp,'Маршрут'),'Member received internal route controls'
        elif role=='uit':
            # Wait for the settled list, not the initial loading placeholder.
            b.wait_for(lambda:cdp.evaluate("document.querySelector('#content').innerText.length>60"),'technical list')
            assert not text(cdp,A) and not text(cdp,B),'Technical role saw business labels'
        elif role=='kau':
            b.wait_for(lambda:cdp.evaluate("document.querySelector('#content').innerText.length>60"),'scoped list')
            assert not text(cdp,A) and not text(cdp,B),'Unassigned appeal title visible'
        passed('document scope and role projection',role=role)
        b.logout(cdp)
    b.login(cdp,url,by_label('УИТ — второй технический сотрудник'));b.dashboard(cdp)
    tasks_list(cdp);open_record(cdp,'Учебное техническое поручение')
    assert not text(cdp,A) and not text(cdp,B) and not text(cdp,TASK),'Technical user saw business task content'
    action(cdp,'Принять поручение');action(cdp,'Начать работу')
    action(cdp,'Передать отчёт',{'report':'Учебный технический отчёт','evidence':'Техническая проверка только учебного стенда'})
    assert not visible_button(cdp,'Закрыть поручение')
    b.logout(cdp)
    b.login(cdp,url,by_label('УИТ'));b.dashboard(cdp)
    tasks_list(cdp);open_record(cdp,'Учебное техническое поручение')
    action(cdp,'Закрыть поручение');b.logout(cdp)
    passed('independent technical-only task workflow in UIT roles')
    # Real complete member appeal from creation to independently approved,
    # simulated local delivery and archive. Use UI actions, not hidden API calls.
    title='Учебное обращение браузерной приёмки'
    today=dt.datetime.now(dt.timezone.utc).date()
    deadline=(today+dt.timedelta(days=7)).isoformat()
    def enter(label):
        b.login(cdp,url,by_label(label));b.dashboard(cdp)
    def enter_doc(label):
        enter(label);docs_list(cdp);open_record(cdp,title)
    def person(label):
        return by_label(label)['login']+'|apu'
    enter('Член А');docs_list(cdp);b.button(cdp,'Создать документ')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .w6-form [name=title]')"),'member appeal form')
    for key,value in {'kind':'incoming','template':'appeal','service':'apu','title':title,'body':'Вымышленное учебное обращение из браузера','deadline':deadline}.items():
        b.fill(cdp,'#content .w6-form [name="'+key+'"]',value)
    b.click(cdp,'#content .w6-form button[type=submit]')
    b.wait_for(lambda:visible_button(cdp,'Прикрепить файл'),'member created appeal')
    b.button(cdp,'Прикрепить файл')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content input[type=file]')"),'member upload form')
    file=db.parent/'browser-training-appeal.txt'
    with file.open('xb') as f:f.write('Вымышленное учебное приложение'.encode())
    node=cdp.call('DOM.getDocument')['root']['nodeId']
    file_input=cdp.call('DOM.querySelector',nodeId=node,selector='#content input[type=file]')['nodeId']
    assert file_input
    cdp.call('DOM.setFileInputFiles',nodeId=file_input,files=[str(file)])
    b.fill(cdp,'#content .w6-form [name=reason]','Учебное приложение')
    b.click(cdp,'#content .w6-form button[type=submit]')
    b.wait_for(lambda:visible_button(cdp,'Скачать browser-training-appeal.txt'),'member attached original')
    passed('member created appeal and attached synthetic TXT')
    b.logout(cdp)
    enter_doc('АПУ А');action(cdp,'Зарегистрировать')
    b.button(cdp,'Оформить резолюцию')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content select[name=reviewer_1]')"),'scoped resolver candidates')
    for key,value in {'deadline':deadline,'resolution':'Учебная резолюция','reason':'Учебное назначение','executor':person('АПУ А / КАУ Б'),'controller':person('АПУ А — второй проверяющий'),'approver':person('АПУ А — второй проверяющий'),'reviewer_1':person('АПУ А')}.items():
        b.fill(cdp,'#content .w6-form [name="'+key+'"]',value)
    b.click(cdp,'#content .w6-form button[type=submit]')
    b.wait_for(lambda:cdp.evaluate("!document.querySelector('#content .w6-form')"),'registered and resolved')
    passed('APU registered and appointed explicit participants');b.logout(cdp)
    enter_doc('АПУ А / КАУ Б');action(cdp,'Подтвердить получение')
    action(cdp,'Редактировать проект',{'title':title,'body':'Вымышленный проект ответа 1'})
    action(cdp,'Отправить на согласование')
    assert not visible_button(cdp,'Утвердить учебно'),'Author can approve own document'
    b.logout(cdp)
    enter_doc('АПУ А');action(cdp,'Вернуть на доработку');b.logout(cdp)
    enter_doc('АПУ А / КАУ Б');action(cdp,'Редактировать проект',{'title':title,'body':'Вымышленный проект ответа 2'})
    action(cdp,'Отправить на согласование');b.logout(cdp)
    enter_doc('АПУ А');action(cdp,'Согласовать');b.logout(cdp)
    enter_doc('АПУ А — второй проверяющий');action(cdp,'Утвердить учебно')
    passed('return, new revision, sequential review and independent approval');b.logout(cdp)
    enter_doc('АПУ А / КАУ Б')
    action(cdp,'Поставить в учебную очередь')
    action(cdp,'Передать имитатору')
    action(cdp,'Учебно доставить')
    action(cdp,'Завершить исполнение',{'result':'Учебный результат','evidence':'Только учебное доказательство'})
    action(cdp,'В архив',{'case_index':'УЧЕБНОЕ-6','retain_until':(today+dt.timedelta(days=365)).isoformat()})
    assert text(cdp,'Архив'),'Document archive not visible'
    passed('simulated local delivery, execution, archive')
    downloads=db.parent/'browser-exports';downloads.mkdir()
    cdp.call('Browser.setDownloadBehavior',behavior='allow',downloadPath=str(downloads))
    b.button(cdp,'Экспорт ZIP')
    def export_file():
        for p in downloads.glob('*.zip'):
            try:
                with zipfile.ZipFile(p) as z:
                    if z.testzip() is None:return p
            except (OSError,zipfile.BadZipFile):pass
    exported=b.wait_for(export_file,'scope-authorized ZIP export')
    assert exported.parent==downloads
    with zipfile.ZipFile(exported) as z:
        inventory=json.loads(z.read('inventory.json'))
        assert inventory['items'] and all(hashlib.sha256(z.read(x['name'])).hexdigest()==x['sha256'] for x in inventory['items']),'Export inventory digest mismatch'
    passed('browser ZIP download in isolated temp and verified inventory')
    b.logout(cdp)
    # Explicit executor: two real UI status transitions and result/evidence.
    b.login(cdp,url,by_label('АПУ А / КАУ Б'));b.dashboard(cdp)
    tasks_list(cdp);open_record(cdp,TASK)
    action(cdp,'Принять поручение');action(cdp,'Начать работу')
    action(cdp,'Передать отчёт',{'report':'Учебный браузерный отчёт','evidence':'Только учебное доказательство'})
    assert not visible_button(cdp,'Закрыть поручение'),'Executor can close own task'
    passed('business task accept/start/report and no self-close')
    navigate(cdp,'notifications6')
    b.wait_for(lambda:visible_button(cdp,'Отметить прочитанным'),'unread notifications')
    unread=lambda:cdp.evaluate(r"Number((document.querySelector('#content').innerText.match(/Непрочитанные:\s*(\d+)/)||[])[1])")
    before=unread();assert before>0,'Missing positive unread count'
    b.wait_for(lambda:cdp.evaluate("Number(document.querySelector('#part6Unread').innerText)")==before,'header unread agrees')
    b.button(cdp,'Отметить прочитанным')
    b.wait_for(lambda:unread()==before-1,'notification read count')
    b.wait_for(lambda:cdp.evaluate("Number(document.querySelector('#part6Unread').innerText)")==before-1,'header unread count updated')
    tasks_list(cdp);open_record(cdp,TASK)
    assert not visible_button(cdp,'Закрыть поручение'),'Read notification improperly changed task authority'
    passed('unread counter and local notification read independent of task')
    b.logout(cdp)
    b.login(cdp,url,by_label('АПУ А'));b.dashboard(cdp)
    tasks_list(cdp);open_record(cdp,TASK);action(cdp,'Закрыть поручение')
    passed('independent initiator closes documented report')
    tasks_list(cdp);open_record(cdp,REPORTED);action(cdp,'Закрыть поручение')
    b.logout(cdp)
    # Scope is re-evaluated upon role change, not cached in tab.
    b.login(cdp,url,by_label('АПУ А / КАУ Б'));b.dashboard(cdp)
    docs_list(cdp);b.wait_for(lambda:visible_button(cdp,A),'APU assignment')
    b.open_role_picker(cdp);b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#dialog select')"),'role picker')
    b.fill(cdp,'#dialog select','kau');b.button(cdp,'Переключить','#dialog')
    b.wait_for(lambda:cdp.evaluate("!document.querySelector('#dialog').open&&!!document.querySelector('.w5-dashboard')"),'role switched')
    docs_list(cdp);b.wait_for(lambda:cdp.evaluate("document.querySelector('#content').innerText.length>60"),'new role data')
    assert not text(cdp,A),'Old role document persisted'
    passed('role change discards previous document projection')
    navigate(cdp,'dashboard');b.dashboard(cdp)
    cdp.evaluate("document.querySelector('#workspaceQuery').focus()")
    cdp.key('Tab','Tab',9)
    assert cdp.evaluate("document.activeElement!==document.body&&document.activeElement.id!=='workspaceQuery'"),'Tab focus did not move'
    passed('keyboard Tab')
    cdp.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=False)
    b.wait_for(lambda:cdp.evaluate('window.innerWidth===390'),'390px reflow')
    assert cdp.evaluate('document.documentElement.scrollWidth<=window.innerWidth+2'),'Global horizontal overflow'
    passed('390px viewport')
    cdp.call('Emulation.setDeviceMetricsOverride',width=640,height=450,deviceScaleFactor=2,mobile=False)
    b.wait_for(lambda:cdp.evaluate('window.innerWidth===640&&window.devicePixelRatio===2'),'2x equivalent')
    assert cdp.evaluate('document.documentElement.scrollWidth<=window.innerWidth+2'),'Global horizontal overflow at 2x equivalent'
    passed('640px layout at device scale factor 2 (zoom-equivalent)')
    cdp.call('Emulation.clearDeviceMetricsOverride')
    b.logout(cdp)
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    passed('no Runtime JavaScript exceptions')
    report.append({'check':'native toolbar zoom','status':'not-checked'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',help='Existing Chrome/Edge/Chromium executable')
    parser.add_argument('--screenshot-dir',type=pathlib.Path,help='Fresh directory under OS temp for clipped synthetic dashboards')
    args=parser.parse_args()
    screenshot_dir=None
    if args.screenshot_dir:
        screenshot_dir=args.screenshot_dir.resolve()
        temp_root=pathlib.Path(tempfile.gettempdir()).resolve()
        if temp_root not in screenshot_dir.parents or screenshot_dir.exists():
            parser.error('Screenshot directory must be a fresh directory within the OS temp folder')

    report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-part6-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp)
        proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}))
            return 2
        server=None;thread=None
        try:
            db,creds=wizard.init_part6(wizard.prepare(root/'isolated-training'))
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            if screenshot_dir is not None:screenshot_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
            exercise(cdp,f'http://127.0.0.1:{server.server_port}',db,creds,report,screenshot_dir)
            print(json.dumps({'status':'pass','checks':report},ensure_ascii=False));return 0
        except Exception as exc:
            print(json.dumps({'status':'fail','error':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__,'checks':report},ensure_ascii=False));return 1
        finally:
            try:cdp.call('Browser.close')
            except Exception:pass
            cdp.close();b.stop_browser(proc)
            if server:server.shutdown();server.server_close()
            if thread:thread.join(timeout=5)

if __name__=='__main__':raise SystemExit(main())
