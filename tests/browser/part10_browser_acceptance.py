"""Actual-browser Part10 acceptance on a fresh synthetic SQLite/CDP profile.
Existing installed Chrome/Edge only; no downloads, real legal activity, credentials
in reports or API mutations. Fixture SQL and direct API checks are read-only.
Exit 2 = browser unavailable, 1 = exercised check failed, 0 = passed.
"""
import argparse,json,pathlib,tempfile,threading
import part5_browser_acceptance as b
import part7_browser_acceptance as b7
from part8_browser_acceptance import one,scalar,current_http,resources_local
import wizard

def heading(cdp,text):
    return cdp.evaluate("Array.from(document.querySelectorAll('#content h2')).some(n=>n.textContent.trim()==="+json.dumps(text)+")")
def visible(cdp,title):return b7.visible_button(cdp,title)
def contains(cdp,text):return b.content_contains(cdp,text)
def enter(cdp,url,who):
    b.login(cdp,url,who)
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('.w5-dashboard')&&!!document.querySelector('#nav [data-section=dashboard]')"),'dashboard')
def leave(cdp):
    assert resources_local(cdp),'External page resource detected'
    b.logout(cdp)
def menus(cdp):return b7.nav_sections(cdp)
def open_list(cdp,section,title):
    b7.navigate(cdp,section)
    b.wait_for(lambda:heading(cdp,title) and b7.visible(cdp,'#content .c9-filters'),'registry '+title)
def open_row(cdp,title):
    b.button(cdp,title);b.wait_for(lambda:heading(cdp,title) and b7.visible(cdp,'#content [role=tablist]'),'detail '+title)
def tab(cdp,title):
    b.button(cdp,title);b.wait_for(lambda:cdp.evaluate("Array.from(document.querySelectorAll('#content [role=tab]')).some(x=>x.textContent.trim()==="+json.dumps(title)+"&&x.getAttribute('aria-selected')==='true')"),'selected tab '+title)
def query(cdp,term):
    b.fill(cdp,'#content .c9-filters [name=q]',term)
    b.click(cdp,'#content .c9-filters button[type=submit]')
    b.wait_for(lambda:cdp.evaluate("document.querySelector('#content .c9-filters [name=q]')?.value==="+json.dumps(term)),'filtered registry')
def fonts(cdp,section):
    q='#nav [data-section='+json.dumps(section)+'] svg[aria-hidden=true]'
    result=cdp.evaluate("""(async()=>{await document.fonts.ready;await document.fonts.load('600 16px "Golos Text Variable"','Учебное юридическое дело');return {loaded:[...document.fonts].some(x=>x.family.includes('Golos Text Variable')&&x.status==='loaded'),local:performance.getEntriesByType('resource').some(r=>new URL(r.name).pathname.includes('/vendor/golos-text-cyrillic-')),icon:!!window.TablerIcons&&!!document.querySelector("""+json.dumps(q)+""")}})()""")
    assert result=={'loaded':True,'local':True,'icon':True},'Local font/SVG icon missing'
def responsive(cdp,section):
    b7.viewport(cdp,390,844,1)
    measure=cdp.evaluate("(()=>{const e=document.querySelector('#content .registry-table-scroll');return {viewport:innerWidth,page:document.documentElement.scrollWidth,table:!!e,client:e?.clientWidth,scroll:e?.scrollWidth}})()")
    assert measure['viewport']==390 and measure['page']<=392 and measure['table'] and measure['scroll']>=measure['client'],'Responsive registry overflow'
    b7.click_visible(cdp,'#menuToggle')
    selector='#nav [data-section='+json.dumps(section)+']'
    b.wait_for(lambda:b7.visible(cdp,selector),'mobile drawer')
    cdp.key('Escape','Escape',27)
    b.wait_for(lambda:cdp.evaluate("document.querySelector('#menuToggle').getAttribute('aria-expanded')==='false'&&document.activeElement.id==='menuToggle'"),'Escape focus')
    b7.viewport(cdp,1366,800,1)
def fixture(db,creds):
    who={x['label']:x for x in creds}
    dk={l:one(db,'SELECT id,subject,organization FROM dk10_cases WHERE subject=?',('Учебное поступление '+l,)) for l in ('А','Б')}
    legal={l:one(db,'SELECT id,title,org_id FROM legal10_cases WHERE title=?',(title,)) for l,title in [('А','Учебная судебная позиция А'),('Б','Учебное юридическое дело Б')]}
    assert all(dk.values()) and all(legal.values()) and dk['А']['organization']!=dk['Б']['organization'],'Fixture missing independent A/B scope'
    return who,dk,legal
def exercise(cdp,url,db,creds,report):
    who,dk,legal=fixture(db,creds)
    def passed(name):report.append({'check':name,'status':'pass'})
    for side in ('А','Б'):
        other='Б' if side=='А' else 'А';label='ДК '+side+' — секретарь'
        enter(cdp,url,who[label])
        assert 'discipline10-cases' in menus(cdp) and not {'legal10-cases','finance11-overview','organizations','governance12-decisions'}&menus(cdp)
        open_list(cdp,'discipline10-cases','Дисциплинарные дела')
        b.wait_for(lambda:visible(cdp,dk[side]['subject']),'own scoped disciplinary case')
        assert not visible(cdp,dk[other]['subject']) and current_http(cdp,'/api/discipline10/cases/'+str(dk[other]['id']))==404
        if side=='А':responsive(cdp,'discipline10-cases');fonts(cdp,'discipline10-cases')
        open_row(cdp,dk[side]['subject']);tab(cdp,'Материалы')
        assert contains(cdp,'Разрешённый комплект') and not contains(cdp,dk[other]['subject'])
        passed('DK secretary '+side+' sees own case/materials; foreign direct ID denied')
        leave(cdp)
    for side in ('А','Б'):
        other='Б' if side=='А' else 'А';enter(cdp,url,who['Юрист '+side])
        assert 'legal10-cases' in menus(cdp) and not {'discipline10-cases','finance11-overview','organizations','governance12-decisions'}&menus(cdp)
        open_list(cdp,'legal10-cases','Юридические дела');query(cdp,legal[side]['title'])
        b.wait_for(lambda:visible(cdp,legal[side]['title']),'own filtered legal case')
        assert not visible(cdp,legal[other]['title']) and current_http(cdp,'/api/legal10/cases/'+str(legal[other]['id']))==404
        open_row(cdp,legal[side]['title']);tab(cdp,'Анализ и материалы')
        assert contains(cdp,'Разрешённый анализ')
        if side=='А':
            tab(cdp,'Проекты действий');b.wait_for(lambda:visible(cdp,'Учебный проект правовой позиции А'),'seeded approved local project')
            b.button(cdp,'Учебный проект правовой позиции А');b.wait_for(lambda:heading(cdp,'Учебный проект правовой позиции А'),'legal project detail')
            assert not visible(cdp,'Отправить иск') and not visible(cdp,'Выполнить платёж')
        passed('legal counsel '+side+' sees only permitted legal details; no real filing/payment')
        leave(cdp)
    enter(cdp,url,who['АПУ А / КАУ Б'])
    b7.membership_list(cdp);b.open_role_picker(cdp);b.wait_for(lambda:b7.visible(cdp,'#dialog select'),'role selector')
    b.fill(cdp,'#dialog select','kau');b.button(cdp,'Переключить','#dialog')
    b7.dashboard(cdp);assert 'membership7' not in menus(cdp) and not contains(cdp,'Учебный кандидат А — неполный пакет')
    assert current_http(cdp,'/api/legal10/cases/'+str(legal['А']['id'])) in (403,404)
    passed('actual role switch removes previous membership scope and denies legal detail')
    leave(cdp)
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    report.append({'check':'full external legal or disciplinary disposition','status':'not-checked','note':'No real or simulated legal sanction, filing or payment performed.'})

def run(label,initializer,exercise_fn,preseed=None,description=None):
    parser=argparse.ArgumentParser(description=description or __doc__);parser.add_argument('--browser',help='Existing Chrome/Edge/Chromium executable');args=parser.parse_args();report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-'+label+'-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp);proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}));return 2
        server=None;thread=None
        try:
            db,creds=initializer(wizard.prepare(root/'isolated-training'))
            if preseed:preseed(db,creds)
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            exercise_fn(cdp,f'http://127.0.0.1:{server.server_port}',db,creds,report)
            print(json.dumps({'status':'pass','checks':report},ensure_ascii=False));return 0
        except Exception as exc:
            print(json.dumps({'status':'fail','error':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__,'checks':report},ensure_ascii=False));return 1
        finally:
            try:cdp.call('Browser.close')
            except Exception:pass
            cdp.close();b.stop_browser(proc)
            if server:server.shutdown();server.server_close()
            if thread:thread.join(timeout=5)

if __name__=='__main__':raise SystemExit(run('part10',wizard.init_part10,exercise))
