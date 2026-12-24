"""Portable actual-browser Part 9 acceptance on fresh synthetic SQLite/CDP profile.
No downloads, real data, real notifications, or existing user profile.
Exit 0 = exercised checks passed, 1 = failure, 2 = no usable installed browser.
Run from package: python tests/browser/part9_browser_acceptance.py [--browser PATH].
"""
import argparse
import hashlib
import json
import pathlib
import tempfile
import threading

import part5_browser_acceptance as b
import part6_browser_acceptance as b6
import part8_browser_acceptance as b8
import wizard

P9={'control9-'+x for x in ('profiles','plans','checklists','inspections','findings','acts','member-requests')}
BUSINESS={'organizations','contracts','objects','portfolio8-contracts','portfolio8-objects','portfolio8-parties','membership7','documents6','risks8'}
FINDING='SYNTHETIC-P9-CHECK-Q2'
CHECKLIST='Учебный чек-лист договора и сведений'
RESULT='Учебное замечание и рекомендация по сверке'
ANALYSIS='Недостаточно данных для достоверного прогноза'
REQUEST='Учебный запрос браузера: подтверждение устранения'
REQUEST_BODY='Представить вымышленное подтверждение комплектности.'
RESPONSE='Учебный ответ представителя: комплект приложен.'


def fixture(db,creds):
    who={x['label']:x for x in creds}
    labels=['Президент','КАУ — направление 4','Совет — проверяющий 1','КК А — проверяющий','КК Б — проверяющий',
            'КК А — председатель','КК А — секретарь','Член А','Член Б','АПУ А / КАУ Б']
    assert all(x in who for x in labels),'Missing synthetic Part 9 role'
    f={'who':who}
    for key in ('А','Б'):
        owner=b8.scalar(db,'SELECT organization FROM member_accounts WHERE login=?',(who['Член '+key]['login'],))
        inspection=b8.one(db,'SELECT id,state FROM control9_inspections WHERE organization=? ORDER BY id LIMIT 1',(owner,))
        act=b8.one(db,'SELECT id,state FROM acts9 WHERE inspection_id=?',(inspection['id'],)) if inspection else None
        assert owner and inspection and inspection['state']=='completed' and act,'Missing completed synthetic inspection or act'
        f[key]={'org':owner,'inspection':inspection['id'],'act':act['id'],'state':act['state']}
    assert f['А']['org']!=f['Б']['org'] and f['А']['state']=='issued' and f['Б']['state']=='draft'
    f['finding']=b8.scalar(db,'SELECT id FROM findings9 WHERE subject_key=? AND organization=? AND state=?',(FINDING,f['А']['org'],'verified'))
    f['plan']=b8.one(db,"SELECT id,year FROM control9_plans WHERE state='approved' ORDER BY id LIMIT 1")
    f['checklist']=b8.scalar(db,"SELECT id FROM control9_checklists WHERE state='approved' AND title=?",(CHECKLIST,))
    assert f['finding'] and f['plan'] and f['checklist'],'Missing approved synthetic plan/checklist/finding'
    return f


def sections(cdp):
    return set(cdp.evaluate("[...document.querySelectorAll('#nav [data-section]')].map(e=>e.dataset.section)"))


def visible(cdp,selector):
    return cdp.evaluate("(()=>{const n=document.querySelector("+json.dumps(selector)+");return !!(n&&n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden')})()")


def list_view(cdp,section):
    b6.navigate(cdp,section)
    b.wait_for(lambda:visible(cdp,'#content .c9-pager'),'scoped list '+section)


def open_record(cdp,section,label):
    list_view(cdp,section)
    b.button(cdp,label)
    b.wait_for(lambda:visible(cdp,'#content .c9-tabs'),'record '+label)


def actions(cdp):
    return set(cdp.evaluate("[...document.querySelectorAll('#content .c9-actionbar button[data-action]')].filter(b=>!b.disabled&&b.getClientRects().length).map(b=>b.dataset.action)"))


def require_no_actions(cdp):
    assert not actions(cdp),'Unexpected action capability'


def manual(cdp,name,fields=None,file=None):
    form='#content .c9-form[data-form="'+name+'"]'
    if name!='create':b.click(cdp,'#content .c9-actionbar [data-action="'+name+'"]')
    b.wait_for(lambda:visible(cdp,form+' [name=reason]'),'manual form '+name)
    if file:b8.attach_file(cdp,file,form+' input[type=file]')
    for key,value in {'reason':'Учебное основание браузерной приёмки',**(fields or {})}.items():
        b.fill(cdp,form+' [name="'+key+'"]',str(value))
    b.click(cdp,form+' button[type=submit]')
    b.wait_for(lambda:not visible(cdp,form) and visible(cdp,'#content .c9-tabs'),'manual save '+name)


def assert_denied(cdp,path):
    assert b8.current_http(cdp,path) in (403,404),'Forbidden direct ID read '+path


def exercise(cdp,url,db,creds,report):
    f=fixture(db,creds);who=f['who'];a=f['А'];z=f['Б']
    def passed(name,**extra):report.append({'check':name,'status':'pass',**extra})
    def enter(label):
        b.login(cdp,url,who[label])
        b.wait_for(lambda:visible(cdp,'.w5-dashboard .w5-registry'),'scoped workspace')
    def leave():
        assert b8.resources_local(cdp),'Unexpected external page resource'
        b.logout(cdp)
    def inspect(org):open_record(cdp,'control9-inspections','№'+str(org['inspection']))
    def act(org):open_record(cdp,'control9-acts','Акт №'+str(org['act']))
    def req_state(expected):
        assert b8.scalar(db,'SELECT state FROM control9_member_requests WHERE subject=?',(REQUEST,))==expected,'Unexpected persisted request state'
    def row(label):return b6.visible_button(cdp,label)
    def text(term):return b.content_contains(cdp,term)

    enter('Президент')
    assert P9<=sections(cdp) and {'contracts','organizations'}<=sections(cdp),'President full navigation missing'
    b.dashboard(cdp)
    # Force both script subsets to load locally; verify actual font resolution and local resources, not just stylesheet.
    assets=cdp.evaluate("""(async()=>{const faces=await document.fonts.load('400 16px "Golos Text Variable"','ЖA');const resources=performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname);const icon=document.querySelector('#nav [data-section="control9-acts"] svg');return {font:getComputedStyle(document.body).fontFamily.includes('Golos Text Variable'),loaded:faces.length>0&&faces.every(x=>x.status==='loaded'),woff:resources.some(x=>x.endsWith('golos-text-cyrillic-wght-normal.woff2'))&&resources.some(x=>x.endsWith('golos-text-latin-wght-normal.woff2')),tabler:resources.some(x=>x.endsWith('tabler-icons-3.61.0.js'))&&typeof window.TablerIcons?.workspace==='function'&&!!icon?.querySelector('path')&&icon.getAttribute('aria-hidden')==='true'}})()""")
    assert assets and all(assets.values()),'Local Golos/Tabler not actually loaded: '+str(assets)
    passed('President full dashboard and local Golos/Tabler rendering')
    list_view(cdp,'control9-inspections')
    assert row('№'+str(a['inspection'])) and row('№'+str(z['inspection'])),'President cannot see both inspections'
    list_view(cdp,'control9-acts')
    assert row('Акт №'+str(a['act'])) and row('Акт №'+str(z['act'])),'President cannot see both acts'
    b.button(cdp,'Акт №'+str(a['act']));b.wait_for(lambda:visible(cdp,'#content .c9-tabs'),'President act detail')
    require_no_actions(cdp);b.button(cdp,'Аналитическая записка');assert text(ANALYSIS),'President lacks internal analysis'
    passed('President reads both scopes and internal analysis without modifying act')
    leave()

    enter('КАУ — направление 4')
    assert {'control9-plans','control9-profiles','control9-checklists'}<=sections(cdp) and not sections(cdp)&BUSINESS,'Direction 4 grants leaked ordinary business'
    open_record(cdp,'control9-plans','Год '+str(f['plan']['year']))
    assert text('Учебный протокол графика') and text('Неизвестно'),'Approved plan/unknown coverage missing'
    require_no_actions(cdp)
    b.button(cdp,'Нагрузка');assert visible(cdp,'#content [role=tabpanel]'),'Plan workload tab missing'
    open_record(cdp,'control9-checklists',CHECKLIST)
    assert text('Есть подтверждённая карточка?'),'Approved checklist item missing'
    require_no_actions(cdp)
    assert_denied(cdp,'/api/contracts')
    passed('direction 4 reads plan/checklist, unknown category, workload; no ordinary contract access')
    leave()

    enter('Совет — проверяющий 1')
    assert sections(cdp)&P9=={'control9-plans'} and not sections(cdp)&BUSINESS,'Council control access is not plan-only'
    open_record(cdp,'control9-plans','Год '+str(f['plan']['year']))
    assert actions(cdp)<={'reschedule_vote','reschedule_approve'},'Council can re-approve finalized plan or edit rows'
    assert_denied(cdp,'/api/control9/acts/'+str(a['act']))
    assert_denied(cdp,'/api/control9/schedule/inspections/'+str(a['inspection']))
    passed('Council plan-only, approved plan cannot be approved again')
    leave()

    enter('КК А — проверяющий')
    list_view(cdp,'control9-inspections')
    assert row('№'+str(a['inspection'])) and not row('№'+str(z['inspection'])),'Inspector A scope mismatch'
    inspect(a);b.button(cdp,'Чек-лист');assert text('Подтверждена комплектность?'),'Approved checklist evidence missing'
    assert not actions(cdp)&{'assign','authorize','notice_approve','notice_deliver','complete'},'Inspector gained unauthorized action on completed inspection'
    open_record(cdp,'control9-findings',FINDING);assert text('Условная неполнота комплекта'),'Own finding detail missing'
    assert not actions(cdp)&{'verify','close'},'Inspector can independently verify/close own finding'
    act(a);assert text(RESULT) and not actions(cdp)&{'chair_approve','record_delivery','committee_review','handoff_dk'},'Inspector act capability mismatch'
    assert_denied(cdp,'/api/control9/schedule/inspections/'+str(z['inspection']))
    assert_denied(cdp,'/api/control9/acts/'+str(z['act']))
    # A genuine local document request through the UI, not direct HTTP. Completed inspections allow remediation.
    list_view(cdp,'control9-member-requests');b.button(cdp,'Новый запрос')
    manual(cdp,'create',{'inspection_id':a['inspection'],'kind':'remediation','recipient_login':who['Член А']['login'],'subject':REQUEST,'request':REQUEST_BODY,'days':5})
    req_state('draft')
    request_id=b8.scalar(db,'SELECT id FROM control9_member_requests WHERE subject=?',(REQUEST,))
    assert request_id and not actions(cdp)&{'approve','deliver','submit'},'Author can approve or deliver own request'
    passed('inspector A own inspection/finding/act and manual document request draft, no foreign access or self-approval')
    leave()

    enter('КК А — председатель');open_record(cdp,'control9-member-requests',REQUEST)
    manual(cdp,'approve');req_state('approved');leave()
    enter('КК А — секретарь');open_record(cdp,'control9-member-requests',REQUEST)
    proof=db.parent/'part9-delivery.txt';proof.write_text('Локальное учебное подтверждение вручения',encoding='utf-8')
    manual(cdp,'deliver',file=proof);req_state('delivered')
    passed('independent chair approval and secretary records local evidence-backed delivery')
    leave()

    enter('КК Б — проверяющий')
    list_view(cdp,'control9-inspections')
    assert row('№'+str(z['inspection'])) and not row('№'+str(a['inspection'])),'Inspector B scope mismatch'
    list_view(cdp,'control9-findings');assert not row(FINDING),'Foreign verified finding visible'
    list_view(cdp,'control9-acts');assert row('Акт №'+str(z['act'])) and not row('Акт №'+str(a['act'])),'Inspector B act scope mismatch'
    list_view(cdp,'control9-member-requests');assert not row(REQUEST),'Foreign request visible'
    for path in ('/api/control9/findings/'+str(f['finding']),'/api/control9/schedule/inspections/'+str(a['inspection']),'/api/control9/acts/'+str(a['act']),'/api/control9/member-requests/'+str(request_id)):assert_denied(cdp,path)
    passed('inspector B cannot list or directly fetch A finding, inspection, act, document request')
    leave()

    enter('Член А')
    assert sections(cdp)&P9=={'control9-inspections','control9-acts','control9-member-requests'},'Member control menu scope mismatch'
    list_view(cdp,'control9-acts')
    assert row('Акт №'+str(a['act'])) and not row('Акт №'+str(z['act'])),'Member issued-act scope mismatch'
    act(a)
    assert text(RESULT) and not text(ANALYSIS) and not row('Аналитическая записка') and not row('Доказательства и вручение'),'Internal act data exposed to member'
    assert actions(cdp)<={'object'},'Member got staff act actions'
    inspect(a);assert not row('Группа и программа') and not row('Чек-лист'),'Member sees internal inspection tabs'
    assert actions(cdp)<={'notice_acknowledge'},'Member got staff inspection actions'
    open_record(cdp,'control9-member-requests',REQUEST)
    assert text(REQUEST_BODY) and actions(cdp)=={'submit'} and not row('История'),'Member request projection/action mismatch'
    response=db.parent/'part9-response.txt';response.write_text(RESPONSE,encoding='utf-8')
    manual(cdp,'submit',{'text':RESPONSE},response);req_state('submitted')
    assert b8.scalar(db,'SELECT sha256 FROM control9_member_evidence WHERE request_id=? AND purpose=?',(request_id,'response'))==hashlib.sha256(response.read_bytes()).hexdigest(),'Actual submitted response file mismatch'
    assert not actions(cdp),'Submitted member request remains writable'
    passed('member A own issued act, private tabs hidden, own local request and actual file submission')
    # Keyboard tab navigation + responsive drawer and local table overflow.
    cdp.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=False)
    b.wait_for(lambda:cdp.evaluate('innerWidth===390'),'mobile viewport')
    b.click(cdp,'#menuToggle');b.wait_for(lambda:visible(cdp,'#nav [data-section="control9-member-requests"]'),'mobile drawer')
    cdp.key('Escape','Escape',27)
    b.wait_for(lambda:cdp.evaluate("document.querySelector('#menuToggle').getAttribute('aria-expanded')==='false'&&document.activeElement.id==='menuToggle'"),'Escape focus restore')
    before=cdp.evaluate("(()=>{const n=document.querySelector('#content .c9-tab[aria-selected=true]');n.focus();return n.textContent})()")
    cdp.key('ArrowRight','ArrowRight',39)
    b.wait_for(lambda:cdp.evaluate("document.activeElement===document.querySelector('#content .c9-tab[aria-selected=true]')&&document.activeElement.textContent!=="+json.dumps(before)),'keyboard tab selection')
    assert cdp.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),'Mobile detail horizontal page overflow'
    cdp.call('Emulation.setDeviceMetricsOverride',width=640,height=450,deviceScaleFactor=2,mobile=False)
    b.wait_for(lambda:cdp.evaluate('innerWidth===640'),'2x scaled viewport')
    assert cdp.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),'Scaled detail horizontal page overflow'
    cdp.call('Emulation.clearDeviceMetricsOverride')
    passed('mobile drawer Escape, keyboard tabs, 390px/640px responsive detail')
    leave()

    enter('Член Б');list_view(cdp,'control9-acts');assert not row('Акт №'+str(a['act'])) and not row('Акт №'+str(z['act'])),'Unissued/foreign act visible'
    list_view(cdp,'control9-member-requests');assert not row(REQUEST),'Foreign member request visible'
    assert_denied(cdp,'/api/control9/member-requests/'+str(request_id))
    assert_denied(cdp,'/api/control9/acts/'+str(a['act']))
    passed('member B sees neither foreign publication/request nor own unissued draft')
    leave()

    enter('КК А — председатель');open_record(cdp,'control9-member-requests',REQUEST)
    manual(cdp,'verify',{'comment':'Учебный комплект сверён независимо.'});req_state('verified');leave()
    passed('independent review of actual member response through UI')
    enter('АПУ А / КАУ Б')
    assert 'membership7' in sections(cdp),'Dual-role initial APU scope missing'
    b.open_role_picker(cdp);b.wait_for(lambda:visible(cdp,'#dialog select'),'role chooser');b.fill(cdp,'#dialog select','kau');b.button(cdp,'Переключить','#dialog')
    b.wait_for(lambda:visible(cdp,'.w5-dashboard .w5-registry') and 'membership7' not in sections(cdp),'rotated KAU workspace')
    assert not sections(cdp)&P9,'Unassigned KAU role gained P9 control access'
    assert_denied(cdp,'/api/control9/acts/'+str(a['act']))
    passed('actual role switch removes prior role and cannot gain control mandates')
    leave()
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    passed('all observed loaded page resources loopback only; no Runtime JavaScript exceptions')
    report.append({'check':'native toolbar zoom and exhaustive schedule mutations','status':'not-checked'})


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--browser',help='Existing Chrome/Edge/Chromium executable');args=parser.parse_args()
    report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-part9-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp);proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}));return 2
        server=None;thread=None
        try:
            db,creds=wizard.init_part9(wizard.prepare(root/'isolated-training'))
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            exercise(cdp,f'http://127.0.0.1:{server.server_port}',db,creds,report)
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
