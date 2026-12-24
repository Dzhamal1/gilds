"""Actual Chromium/Edge Part13 acceptance in fresh local synthetic SQLite/CDP profile.
Read-only browser checks: packaged public reference is distinct from synthetic facts,
scoped source and assistant views, recorded monitoring history and internal bulletin.
No browser download, real data changes, external source navigation or LLM calls.
Exit 0 = exercised checks passed, 1 = failure, 2 = installed browser not usable.
"""
import hashlib
import json
from pathlib import Path

import part5_browser_acceptance as b
import part7_browser_acceptance as b7
from part8_browser_acceptance import one, current_http, resources_local
from part10_browser_acceptance import enter, leave, menus, heading, visible, contains, fonts, responsive, run
import reference13
import wizard


def ref_list(cdp, section, title):
    b7.navigate(cdp, section)
    b.wait_for(lambda: heading(cdp, title) and b7.visible(cdp, '#content .ref13-table'), 'reference registry')


def ref_search(cdp, text):
    b.fill(cdp, '#content .ref13-filters input[type=search]', text)
    b.click(cdp, '#content .ref13-filters button[type=submit]')


def ref_detail(cdp, text):
    b.button(cdp, text)
    b.wait_for(lambda: b7.visible(cdp, '#content .ref13-details') and contains(cdp, text), 'reference detail')


def p13_list(cdp, section, title):
    b7.navigate(cdp, section)
    b.wait_for(lambda: heading(cdp, title) and b7.visible(cdp, '#content .p13-workspace table'), 'Part13 registry '+title)


def local_json(cdp, path):
    # Read-only assertion using the current authenticated browser session. No
    # credentials or full private bodies are included in the eventual report.
    return cdp.evaluate("(async()=>{const r=await fetch("+json.dumps(path)+",{headers:{Authorization:'Bearer '+token},cache:'no-store',credentials:'same-origin'});if(!r.ok)return null;return await r.json()})()")


def exercise(cdp, url, db, creds, report):
    who={x['label']:x for x in creds}
    labels=('Президент','АПУ А','Главный бухгалтер','Юрист А','Член А','УИТ')
    assert all(x in who for x in labels),'Required synthetic account missing'
    snapshot=reference13.load_snapshot()
    hist=snapshot['organizations'][0]
    pdf=next(x for x in snapshot['docs'] if x['category']=='documents' and x['local_file'])
    finance=next(x for x in snapshot['docs'] if x['category']=='finance')
    # Never click source links to remote sites. Use only locally packaged references.
    def passed(name,**extra):report.append({'check':name,'status':'pass',**extra})
    def forbidden(path):assert current_http(cdp,path) in (403,404),'Forbidden direct reference read'
    def section_text(selector):return cdp.evaluate("document.querySelector("+json.dumps(selector)+")?.innerText||''")

    enter(cdp,url,who['Президент'])
    assert {'reference13-summary','reference13-documents','reference13-organizations','exchange13-sources','monitor13-overview','assistants13-passports'}<=menus(cdp),'President sections missing'
    b.wait_for(lambda:cdp.evaluate("document.querySelectorAll('.design-dashboard-reference13 .ref13-metric').length===4"),'four dated public metrics')
    metrics=cdp.evaluate("""(()=>[...document.querySelectorAll('.design-dashboard-reference13 .ref13-metric')].map(e=>({label:e.querySelector('h3').innerText,value:e.querySelector('strong').innerText,text:e.innerText})))()""")
    names={'members_reported':'Члены по данным сайта','nrs_specialists_reported':'Специалисты НРС по данным сайта','kf_vv_reported_size':'Опубликованный размер КФ ВВ','kf_odo_reported_size':'Опубликованный размер КФ ОДО'}
    for item in snapshot['metrics']:
        expected=cdp.evaluate("new Intl.NumberFormat('ru-RU'"+(",{style:'currency',currency:'RUB'}" if 'value_minor' in item else "")+").format("+str(item.get('value_minor',0)/100 if 'value_minor' in item else item['value'])+")")
        found=next((x for x in metrics if x['label']==names[item['metric']]),None)
        assert found and found['value']==expected and item['as_of'] in found['text'],'Dated public metric mismatch'
    assert 'не текущий банковский остаток' in section_text('.design-dashboard-reference13') and cdp.evaluate("!!document.querySelector('.w5-dashboard .w5-analytics')"),'Public snapshot must be visibly separate from internal analytics'
    passed('President dashboard: four exact dated public metrics in a separate reference panel')
    fonts(cdp,'monitor13-overview')

    p13_list(cdp,'assistants13-passports','26 паспортов помощников')
    b.wait_for(lambda:cdp.evaluate("document.querySelectorAll('#content table tbody tr').length===26"),'all 26 assistant passports')
    passports=local_json(cdp,'/api/assistants13/passports')['items']
    unavailable=next(x for x in passports if x['availability']=='unavailable' and x.get('unavailable_reason'))
    b.button(cdp,unavailable['name'])
    b.wait_for(lambda:heading(cdp,unavailable['name']) and contains(cdp,unavailable['unavailable_reason']),'unconfigured assistant explicit reason')
    assert not visible(cdp,'Создать задание') and not visible(cdp,'Выполнить локальное правило'),'Unsupported assistant unexpectedly executable'
    passed('All 26 assistant passports; unsupported scenario has explicit reason and no execution action')

    p13_list(cdp,'monitor13-overview','Пять направлений мониторинга')
    b.wait_for(lambda:cdp.evaluate("document.querySelectorAll('#content table[aria-label=\"Разрешённые направления\"] tbody tr').length===5"),'five authorized President lanes')
    for period in (7,30,90):
        b.click(cdp,'#content [data-period="'+str(period)+'"]')
        selector='#content table[aria-label="Фактические сохранённые запуски"] tbody tr'
        b.wait_for(lambda:cdp.evaluate("document.querySelectorAll("+json.dumps(selector)+").length==="+str(period)+"&&document.querySelector('#content [data-period=\""+str(period)+"\"]')?.getAttribute('aria-pressed')==='true'"),'actual scoped period '+str(period))
        actual=cdp.evaluate("Array.from(document.querySelectorAll("+json.dumps(selector)+"),r=>[...r.cells].map(x=>x.innerText.trim()))")
        expected=local_json(cdp,'/api/monitor13/history?period='+str(period))
        points=expected['series']
        assert len(points)==period and len(actual)==period,'Monitor history length mismatch'
        def show(value):return 'Нет сведений' if value is None else str(value)
        values=[[x['date'],show(x['successful']),show(x['failed']),show(x['pending'])] for x in points]
        assert actual==values,'Monitor chart accessible table differs from actual scoped stored history'
        assert any(p['successful'] is None for p in points),'Fresh fixture lacks unobserved historical dates'
        if any(isinstance(p['successful'],int) for p in points):
            assert cdp.evaluate("!!document.querySelector('#content .p13-graph svg[role=img]')"),'Real recorded graph missing'
    passed('Five monitor lanes, 7/30/90 day table equals actual scoped API; unobserved days remain unknown')

    assert 'bulletin13-articles' in menus(cdp),'Internal bulletin section missing'
    p13_list(cdp,'bulletin13-articles','Материалы внутреннего вестника')
    title='Учебная справка: официальный сайт Ассоциации'
    b.wait_for(lambda:visible(cdp,title),'seeded synthetic editorial material')
    b.button(cdp,title)
    b.wait_for(lambda:heading(cdp,title) and contains(cdp,'Только внутренний учебный вестник'),'internal article')
    assert contains(cdp,'Это не новость о реальных событиях') and not visible(cdp,'Опубликовать') and not visible(cdp,'Отправить')
    passed('Internal bulletin displays explicitly synthetic material without public dispatch')
    leave(cdp)

    enter(cdp,url,who['АПУ А'])
    assert 'reference13-organizations' in menus(cdp),'APU historical reference menu missing'
    ref_list(cdp,'reference13-organizations','Исторический справочник организаций')
    assert contains(cdp,'Текущий статус членства неизвестен') and contains(cdp,'Не рабочий реестр')
    assert contains(cdp,'Записей в доступной выборке: '+str(len(snapshot['organizations'])))
    ref_search(cdp,hist['inn'])
    b.wait_for(lambda:visible(cdp,hist['legal_entity_name']) and contains(cdp,'Записей в доступной выборке: 1'),'historical INN filter')
    # Keyboard open the actual filtered row, without public navigation.
    assert cdp.evaluate("(()=>{const n=[...document.querySelectorAll('#content .ref13-table button')].find(x=>x.textContent==="+json.dumps(hist['legal_entity_name'])+");if(!n)return false;n.focus();return document.activeElement===n})()")
    cdp.key('Enter','Enter',13)
    b.wait_for(lambda:b7.visible(cdp,'#content .ref13-details') and contains(cdp,'Текущий статус членства') and contains(cdp,'Неизвестен'),'keyboard historical detail')
    assert not visible(cdp,'Принять в члены') and not visible(cdp,'Изменить')
    passed('APU historical 40-row reference; exact INN search and keyboard opens unknown-status record')
    leave(cdp)

    enter(cdp,url,who['Главный бухгалтер'])
    ref_list(cdp,'reference13-documents','Официальные документы')
    b.fill(cdp,'#content .ref13-filters select','finance')
    ref_search(cdp,finance['title'])
    b.wait_for(lambda:visible(cdp,finance['title']),'finance reference filter')
    ref_detail(cdp,finance['title'])
    assert contains(cdp,'Финансы') and not visible(cdp,'Изменить') and 'reference13-organizations' not in menus(cdp)
    forbidden('/api/reference13/organizations/'+hist['id'])
    assert current_http(cdp,'/api/reference13/documents/'+pdf['id']+'/file')==404
    passed('Finance role sees financial reference documents, not unrelated organization/PDF detail')
    leave(cdp)

    enter(cdp,url,who['Юрист А'])
    ref_list(cdp,'reference13-documents','Официальные документы')
    ref_search(cdp,pdf['title'])
    b.wait_for(lambda:visible(cdp,pdf['title']),'legal reference document')
    ref_detail(cdp,pdf['title'])
    assert visible(cdp,'Скачать проверенный по SHA PDF (справочно)')
    downloads=db.parent/'part13-reference-downloads';downloads.mkdir()
    cdp.call('Browser.setDownloadBehavior',behavior='allow',downloadPath=str(downloads))
    b.button(cdp,'Скачать проверенный по SHA PDF (справочно)')
    file=pdf['local_file']
    downloaded=b.wait_for(lambda:next((p for p in downloads.glob('*.pdf') if p.is_file() and p.stat().st_size==file['size_bytes']),None),'actual local reference PDF download')
    assert downloaded.name==file['filename'] and hashlib.sha256(downloaded.read_bytes()).hexdigest()==file['sha256'],'Local PDF name or digest differs from approved snapshot'
    forbidden('/api/reference13/documents/'+finance['id'])
    passed('Legal reference document, actual safe local PDF download exact size and SHA-256, unrelated finance detail denied')
    leave(cdp)

    enter(cdp,url,who['Член А'])
    assert 'reference13-organizations' not in menus(cdp)
    forbidden('/api/reference13/organizations');forbidden('/api/reference13/organizations/'+hist['id']);forbidden('/api/reference13/documents/'+pdf['id']+'/file')
    passed('Member cannot list or directly read historical organization rows or unrelated PDF')
    leave(cdp)

    enter(cdp,url,who['УИТ'])
    assert 'reference13-organizations' not in menus(cdp) and 'reference13-documents' not in menus(cdp)
    forbidden('/api/reference13/organizations');forbidden('/api/reference13/organizations/'+hist['id']);forbidden('/api/reference13/documents/'+pdf['id']+'/file')
    b7.navigate(cdp,'reference13-sources')
    b.wait_for(lambda:contains(cdp,'Автоматической сетевой синхронизации нет.'),'local reference package status')
    p13_list(cdp,'exchange13-sources','Паспорта источников')
    b.fill(cdp,'#content .c9-filters [name=source_key]','guild');b.click(cdp,'#content .c9-filters button[type=submit]')
    title='Гильдия строителей СКФО'
    b.wait_for(lambda:visible(cdp,title),'scoped source catalog filter')
    responsive(cdp,'exchange13-sources')
    b.button(cdp,title)
    b.wait_for(lambda:heading(cdp,title) and contains(cdp,'Последний успешный пакет'),'scoped source passport')
    assert visible(cdp,'Загрузить локальный пакет'),'Technical source stage capability missing'
    # Read-only: do not upload, change a passport, or execute a new worker job.
    b.button(cdp,'Загрузить локальный пакет')
    b.wait_for(lambda:b7.visible(cdp,'#content .c9-form[data-form=stage] input[type=file]'),'manual bounded local staging form')
    accept=cdp.evaluate("document.querySelector('#content .c9-form[data-form=stage] input[type=file]').accept")
    assert accept=='.json,.csv','Staging form accepted unsupported type'
    b.button(cdp,'Отмена')
    r=one(db,"SELECT id FROM p13_runs WHERE source_key='guild' ORDER BY id LIMIT 1")
    assert r,'Synthetic source run not seeded'
    p13_list(cdp,'exchange13-runs','Пакеты и запуски обмена')
    b.fill(cdp,'#content .c9-filters [name=source_key]','guild');b.click(cdp,'#content .c9-filters button[type=submit]')
    b.wait_for(lambda:visible(cdp,'№'+str(r['id'])),'scoped local source run')
    b.button(cdp,'№'+str(r['id']));b.wait_for(lambda:heading(cdp,'Пакет №'+str(r['id'])),'technical run detail')
    assert contains(cdp,'Содержательные наблюдения недоступны в технической проекции') and not contains(cdp,'Учебная справка: официальный сайт Ассоциации')
    passed('UIT technical reference state, denied private reference rows, scoped source passport, manual upload form and metadata-only run; no upload',mobile_width=390)
    leave(cdp)
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    assert resources_local(cdp),'Unexpected external page resource'
    passed('Local Golos/Tabler; keyboard and responsive drawer; no Runtime JS exceptions or external page resources')
    report.append({'check':'mutation workflows and native toolbar zoom','status':'not-checked','note':'Read-only acceptance; advanced workflow mutations covered by synthetic HTTP and DOM tests.'})


if __name__=='__main__':raise SystemExit(run('part13',wizard.init_part13,exercise,description=__doc__))
