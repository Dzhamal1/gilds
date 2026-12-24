"""Actual Chromium/Edge Part11 acceptance; fresh synthetic DB/profile only.
Uses UI for import, independent review, chair approval and member acknowledgment.
Read-only SQL fixture lookup/API assertions; no API mutations, downloads or bank access.
Exit 2 = installed browser not usable; 1 = exercised check failed; 0 = passed.
"""
import argparse
import datetime as dt
import json
import pathlib
import tempfile
import threading
import part5_browser_acceptance as b
import part7_browser_acceptance as b7
from part8_browser_acceptance import one, scalar, current_http, resources_local
import part11_launch as fixture
import wizard

A='Бухгалтер-оператор А'
B='Бухгалтер-оператор Б'
CHIEF='Главный бухгалтер'
DEPUTY='Заместитель главного бухгалтера'
BASE='/api/finance11/'

def visible(cdp,title):return b7.visible_button(cdp,title)
def text(cdp,value):return b.content_contains(cdp,value)
def heading(cdp,value):
    return cdp.evaluate("Array.from(document.querySelectorAll('#content h2')).some(n=>n.textContent.trim()==="+json.dumps(value)+")")
def navigate(cdp,section):
    b7.navigate(cdp,'finance11-'+section)
def list_ready(cdp,title):
    b.wait_for(lambda:heading(cdp,title) and b7.visible(cdp,'#content .f11-filter'),'finance registry '+title)
def open_record(cdp,title,id):
    b.button(cdp,'№'+str(id));b.wait_for(lambda:heading(cdp,title+' №'+str(id)),'finance detail '+title)
def save(cdp,fields):
    f='#content .f11-form'
    b.wait_for(lambda:b7.visible(cdp,f+' button[type=submit]'),'finance manual form')
    b7.fill(cdp,f,fields);b.click(cdp,f+' button[type=submit]')
    b.wait_for(lambda:not cdp.evaluate('!!document.querySelector('+json.dumps(f)+')'),'committed finance form')
def amount(cdp,cents):
    return cdp.evaluate("document.querySelector('#content').innerText.includes(("+str(cents)+"/100).toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2})+' ₽')")
def accounts(cdp):
    return cdp.evaluate("(async()=>{const r=await fetch('/api/finance11/accounts?limit=100',{headers:{Authorization:'Bearer '+token},cache:'no-store'});const d=await r.json();return {status:r.status,ids:(d.items||[]).map(x=>x.id),aliases:(d.items||[]).map(x=>x.alias||null)}})()")
def action(cdp,label):
    b.button(cdp,label);save(cdp,{'reason':'Вымышленная локальная браузерная сверка части 11'})
def setup(db,creds):
    labels={x['label']:x for x in creds}
    for l in (A,B,CHIEF,DEPUTY,'Президент','УИТ','Член А','Член Б','Кандидат А','Кандидат Б','АПУ А'):
        assert l in labels,'Missing synthetic role: '+l
    ids={l:scalar(db,'SELECT id FROM f11_accounts WHERE alias=?',(l,)) for l in (fixture.VV,fixture.ODO,fixture.OP_A,fixture.OP_B)}
    assert all(ids.values()),'Missing isolated accounts'
    org={l:scalar(db,'SELECT organization FROM member_accounts WHERE login=?',(labels[l]['login'],)) for l in ('Член А','Член Б')}
    cases={l:scalar(db,'SELECT id FROM membership_cases7 WHERE applicant_login=? ORDER BY id LIMIT 1',(labels[l]['login'],)) for l in ('Кандидат А','Кандидат Б')}
    act=one(db,"SELECT id,period FROM f11_fund_acts WHERE fund='VV' AND state='pending'")
    ma=one(db,'SELECT id,as_of FROM f11_member_acts WHERE org_id=?',(org['Член А'],))
    assert act and ma and all(org.values()) and all(cases.values()),'Missing synthetic scenario'
    return labels,ids,org,cases,act,ma

def exercise(cdp,url,db,creds,report):
    who,ids,org,cases,act,ma=setup(db,creds)
    def passed(name,**extra):report.append({'check':name,'status':'pass',**extra})
    def enter(label):
        b.login(cdp,url,who[label]);b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#nav [data-section=dashboard]')&&!!document.querySelector('.w5-dashboard')"),'dashboard')
    def leave():
        assert resources_local(cdp),'Unexpected external resource';b.logout(cdp)
    def menu():return b7.nav_sections(cdp)
    def scope(expected):
        r=accounts(cdp);assert r['status']==200 and set(r['ids'])==set(expected),'Incorrect account scope'
    vv,odo,opa,opb=[ids[x] for x in (fixture.VV,fixture.ODO,fixture.OP_A,fixture.OP_B)]
    enter('Президент');navigate(cdp,'overview')
    b.wait_for(lambda:cdp.evaluate("document.querySelectorAll('#content .f11-kpi').length===3"),'three separate funds')
    scope(ids.values());assert amount(cdp,112550),'Missing confirmed VV accounting amount'
    font=cdp.evaluate("""(async()=>{await document.fonts.ready;await document.fonts.load('600 16px "Golos Text Variable"','Учебная бухгалтерия');return {loaded:[...document.fonts].some(f=>f.family.includes('Golos Text Variable')&&f.status==='loaded'),local:performance.getEntriesByType('resource').some(r=>new URL(r.name).pathname.includes('/vendor/golos-text-cyrillic-')),icons:!!window.TablerIcons&&!!document.querySelector('#nav [data-section="finance11-overview"] svg[aria-hidden=true]')}})()""")
    assert font=={'loaded':True,'local':True,'icons':True},'Local font or icon not loaded'
    passed('President separate fund overview with confirmed balance, local Cyrillic font and SVG icons')
    navigate(cdp,'acts');b.button(cdp,'Сводные акты КФ');list_ready(cdp,'Сводные акты КФ');open_record(cdp,'Сводные акты КФ',act['id'])
    assert visible(cdp,'Утвердить акт председателем') and not visible(cdp,'Подтвердить проверку'),'Chair-specific approval missing'
    action(cdp,'Утвердить акт председателем')
    assert scalar(db,'SELECT state FROM f11_fund_acts WHERE id=?',(act['id'],))=='act_approved','Chair approval not persisted'
    passed('President separately approved preseeded monthly VV act through actual UI');leave()

    enter(A);scope([vv,opa]);assert 'finance11-odo' not in menu() and current_http(cdp,BASE+'accounts/'+str(odo))==404
    navigate(cdp,'obligations');list_ready(cdp,'Начисления')
    assert amount(cdp,10000) and amount(cdp,4000) and amount(cdp,6000) and not amount(cdp,16000),'Expected own partial dues, no foreign dues'
    # Actual fresh file imported into the operating account, not the preseeded monthly fund act.
    navigate(cdp,'imports');list_ready(cdp,'Источники и пакеты');b.button(cdp,'Загрузить источник')
    f='#content .f11-form'
    b.wait_for(lambda:b7.visible(cdp,f+' [name=account_id]'),'scoped import form')
    opts=cdp.evaluate("Array.from(document.querySelector('#content .f11-form [name=account_id]').options,x=>x.value)")
    assert str(opa) in opts and str(opb) not in opts and str(odo) not in opts
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    key='BROWSER11-NEW-LOCAL'
    payload={'schema_version':1,'rows':[{'account_alias':fixture.OP_A,'bank_source':'Вымышленный браузерный источник','external_id':key,'booking_date':today,'direction':'credit','amount':'12.34','currency':'RUB','payer_ref':'BROWSER-SYNTHETIC','purpose':'Учебное нераспределённое поступление'}]}
    p=db.parent/'part11-synthetic-bank.json';p.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    b7.set_file(cdp,f+' input[type=file]',p)
    save(cdp,{'account_id':opa,'source_kind':'statement','source_ref':key,'source_version':1,'observed_at':today,'period_start':today,'period_end':today,'coverage':'partial','format':'json'})
    batch=one(db,'SELECT id,state FROM f11_imports WHERE source_ref=?',(key,));assert batch and batch['state']=='preview'
    assert visible(cdp,'Отправить на проверку') and not visible(cdp,'Подтвердить проверку')
    b.button(cdp,'Отправить на проверку')
    b.wait_for(lambda:b7.visible(cdp,f+' [name=reason]'),'import selection')
    save(cdp,{'reason':'Учебный пакет; не платёж'})
    assert scalar(db,'SELECT state FROM f11_imports WHERE id=?',(batch['id'],))=='submitted'
    assert scalar(db,"SELECT count(*) FROM f11_events WHERE external_id=?",(key,))==0
    passed('operator A scope + partial 40/100 dues; new local JSON preview and submit without cash event');leave()

    enter(B);scope([odo,opb]);assert 'finance11-vv' not in menu()
    assert current_http(cdp,BASE+'accounts/'+str(opa))==404 and current_http(cdp,BASE+'imports/'+str(batch['id']))==404
    navigate(cdp,'obligations');list_ready(cdp,'Начисления')
    assert amount(cdp,16000) and not amount(cdp,4000)
    passed('operator B sees its account and own outstanding dues, not A import or allocation');leave()

    enter(CHIEF);scope(ids.values());navigate(cdp,'imports');list_ready(cdp,'Источники и пакеты')
    # Filter by the known account; direct ID API above only checked authorization.
    b7.fill(cdp,'#content .f11-filter',{'account':opa,'state':'submitted'})
    b.click(cdp,'#content .f11-filter button[type=submit]')
    b.wait_for(lambda:visible(cdp,'№'+str(batch['id'])),'submitted import visible to chief')
    open_record(cdp,'Источники и пакеты',batch['id']);action(cdp,'Подтвердить проверку')
    row=one(db,'SELECT state,reviewer FROM f11_imports WHERE id=?',(batch['id'],))
    assert row=={'state':'confirmed','reviewer':who[CHIEF]['login']}
    assert scalar(db,'SELECT amount_cents FROM f11_events WHERE external_id=?',(key,))==1234
    passed('chief independent review creates exactly 1234 cents through UI');leave()

    enter(DEPUTY);scope([opa,opb]);assert not {'finance11-vv','finance11-odo','finance11-loans','finance11-security'}&menu()
    navigate(cdp,'obligations');list_ready(cdp,'Начисления')
    assert amount(cdp,10000) and amount(cdp,16000)
    assert current_http(cdp,BASE+'accounts/'+str(vv))==404
    passed('deputy scoped operating obligations only');leave()

    enter('УИТ');navigate(cdp,'overview')
    b.wait_for(lambda:text(cdp,'Доступна только техническая информация.'),'technical projection')
    assert not cdp.evaluate("document.querySelector('#content').innerText.includes('₽')")
    assert all(x is None for x in accounts(cdp)['aliases'])
    navigate(cdp,'movements');list_ready(cdp,'Движения')
    assert not cdp.evaluate("document.querySelector('#content').innerText.includes('₽')") and not visible(cdp,'Создать учебную запись')
    for s in ('finance11-obligations','finance11-review','finance11-member'):
        assert s not in menu()
    passed('UIT technical amounts/aliases and review controls absent');leave()

    # Real narrow projections: no business list. Actual member/case links are
    # asserted via navigation if available; a missing chooser is not a pass.
    enter('Член А')
    assert 'finance11-overview' not in menu() and current_http(cdp,BASE+'member-obligations/'+str(org['Член Б'])) in (403,404)
    navigate(cdp,'member')
    org_title=scalar(db,'SELECT title FROM entries WHERE id=?',(org['Член А'],))
    foreign_title=scalar(db,'SELECT title FROM entries WHERE id=?',(org['Член Б'],))
    b.wait_for(lambda:visible(cdp,org_title),'own approved organization picker')
    assert not visible(cdp,foreign_title),'Foreign organization offered'
    b.button(cdp,org_title)
    b.wait_for(lambda:amount(cdp,10000),'own dues loaded')
    assert amount(cdp,4000) and amount(cdp,6000) and not amount(cdp,16000)
    b.button(cdp,'Акт №'+str(ma['id'])+' · '+ma['as_of'])
    b.wait_for(lambda:heading(cdp,'Акт расчётов №'+str(ma['id'])),'own act')
    b.button(cdp,'Ознакомлен с актом')
    b.wait_for(lambda:scalar(db,'SELECT count(*) FROM f11_member_act_acks WHERE act_id=? AND login=?',(ma['id'],who['Член А']['login']))==1,'persisted acknowledgment')
    passed('member A actual own dues and acknowledgment; other organization denied');leave()

    enter('Член Б');assert current_http(cdp,BASE+'member-acts/'+str(ma['id'])) in (403,404)
    assert current_http(cdp,BASE+'member-obligations/'+str(org['Член А'])) in (403,404)
    passed('member B direct foreign dues/act denied');leave()
    for label in ('Кандидат А','АПУ А'):
        enter(label);assert 'finance11-overview' not in menu()
        assert current_http(cdp,BASE+'case-obligations/'+str(cases['Кандидат А']))==200
        assert current_http(cdp,BASE+'case-obligations/'+str(cases['Кандидат Б'])) in (403,404)
        assert current_http(cdp,BASE+'accounts/'+str(opa)) in (403,404)
        navigate(cdp,'case')
        own_title=scalar(db,'SELECT title FROM membership_cases7 WHERE id=?',(cases['Кандидат А'],))
        other_title=scalar(db,'SELECT title FROM membership_cases7 WHERE id=?',(cases['Кандидат Б'],))
        b.wait_for(lambda:visible(cdp,own_title),'own case picker')
        assert not visible(cdp,other_title),'Foreign case offered'
        b.button(cdp,own_title)
        b.wait_for(lambda:visible(cdp,'Выбрать другую запись'),'safe case details')
        assert not cdp.evaluate("document.querySelector('#content').innerText.includes('₽')")
        passed(label+' safe case selector and financial projection; foreign case denied');leave()
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    report.append({'check':'full admission payment marker and all 44 logins in browser','status':'not-checked','note':'Separate actual HTTP admission E2E; browser exercises listed roles only.'})

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--browser',help='Existing installed Chrome/Edge/Chromium executable');args=parser.parse_args()
    report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-part11-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp);proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}));return 2
        server=None;thread=None
        try:
            db,creds=wizard.init_part11(wizard.prepare(root/'isolated-training'))
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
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
