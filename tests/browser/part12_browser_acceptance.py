"""Actual-browser Part12 acceptance in a fresh synthetic SQLite/CDP profile.
The documented fixture precondition registers one imaginary Council record via
actual module workflows, not SQL insertion. Browser checks then use real UI,
including scoped calendar/filter, workload graphs and role/session changes.
No downloaded browser, real decision, payment, sanction or external service.
"""
import base64,datetime as dt,json
import part5_browser_acceptance as b
import part7_browser_acceptance as b7
from part8_browser_acceptance import one,scalar,current_http,resources_local
from part10_browser_acceptance import enter,leave,menus,heading,visible,contains,open_list,open_row,tab,query,fonts,responsive,run
import wizard

TITLE='Учебная браузерная рекомендация Совета'
MEETING='Учебное браузерное заседание Совета'
NUMBER='BROWSER12-TRAIN-COUNCIL'

def preseed(db,creds):
    """Explicit synthetic fixture precondition; not a claimed browser mutation."""
    import app,governance12_core as g,governance12_record as rec
    who={x['label']:x for x in creds}
    pres={k:who['Президент'][k] for k in ('login','role')};sec={k:who['Секретарь Совета'][k] for k in ('login','role')}
    t=dt.datetime.now(dt.timezone.utc).date();today=t.isoformat()
    why='Вымышленная локальная подготовка браузерной приёмки, не реальное заседание'
    with app.connect() as c:
        m=g.create(c,sec,{'organ':'council','format':'in_person','title':MEETING,'scheduled_at':today+'T12:00:00+03:00','convened_on':(t-dt.timedelta(days=10)).isoformat(),'reason':why,'initiative':'president'})
        m=g.action(c,sec,m['id'],{'version':m['version'],'action':'agenda','reason':why,'items':[{'kind':'council_other','title':TITLE}]})
        proofs={}
        for kind in ('roster','notice','pre_materials','materials','protocol','chair_signature','secretary_signature'):
            actor=pres if kind=='chair_signature' else sec
            m=g.add_evidence(c,actor,m['id'],{'version':m['version'],'kind':'signature' if kind.endswith('signature') else kind,'name':kind+'.txt','observed_on':(t-dt.timedelta(days=6)).isoformat() if kind in {'roster','notice','pre_materials'} else today,'content_b64':base64.b64encode(('Вымышленное доказательство '+kind).encode()).decode(),'reason':why})
            proofs[kind]=m['evidence_id']
        m=g.action(c,pres,m['id'],{'version':m['version'],'action':'convene','reason':why})
        roster=g.roster(c,'council',today);seat=next(x for x in roster if x['person_key']==pres['login'])
        attendees=[seat]+[x for x in roster if x['id']!=seat['id']][:4]
        q=rec.create_record(c,sec,{'meeting_id':m['id'],'meeting_version':m['version'],'protocol_number':NUMBER,'held_on':today,'chair_login':pres['login'],'secretary_login':sec['login'],'chair_mandate_id':seat['id'],'protocol_evidence_id':proofs['protocol'],'materials_evidence_id':proofs['materials'],'notice_evidence_id':proofs['notice'],'pre_materials_evidence_id':proofs['pre_materials'],'roster_evidence_id':proofs['roster'],'attendance':[{'mandate_id':x['id']} for x in attendees],'questions':[{'agenda_id':1,'yes':4,'no':1,'abstain':0,'invalid':0,'not_voted':0,'recused':[],'chair_vote':None,'outcome':'approved','points':[{'kind':'information','title':'Учебный результат','body':'Вымышленная рекомендация, не нормативный акт','requires_execution':False}]}],'reason':why})
        q=rec.attest(c,pres,q['id'],{'version':q['version'],'action':'attest_chair','reason':why,'evidence_id':proofs['chair_signature']})
        q=rec.attest(c,sec,q['id'],{'version':q['version'],'action':'attest_secretary','reason':why,'evidence_id':proofs['secretary_signature']})
        assert q['state']=='sealed' and len(q['decisions'])==1,'Synthetic precondition failed'

def exercise(cdp,url,db,creds,report):
    who={x['label']:x for x in creds}
    dec=one(db,'SELECT id,title,number,sha256 FROM g12_decisions WHERE title=?',(TITLE,))
    meeting=one(db,'SELECT id,title FROM g12_meetings WHERE title=?',(MEETING,))
    agents={side:one(db,"SELECT id,title FROM gov12_service_requests WHERE kind='agent' AND title=?",('Учебное обращение по организации '+side,)) for side in ('А','Б')}
    assert dec and meeting and all(agents.values()),'Synthetic Part12 precondition missing'
    def passed(name,**extra):report.append({'check':name,'status':'pass',**extra})
    enter(cdp,url,who['Президент'])
    assert {'governance12-calendar','governance12-decisions','governance12-services-overview'}<=menus(cdp)
    fonts(cdp,'governance12-decisions')
    open_list(cdp,'governance12-calendar','Календарь заседаний')
    b.wait_for(lambda:visible(cdp,MEETING) and b7.visible(cdp,'#content .gov12-calendar'),'calendar month and seeded meeting')
    open_row(cdp,MEETING);assert contains(cdp,'Повестка') or visible(cdp,'Повестка')
    passed('actual calendar view and meeting detail (synthetic sealed precondition)')
    open_list(cdp,'governance12-decisions','Единый реестр решений')
    # Real select change performs server filter; search then exact visible result.
    b.fill(cdp,'#content .c9-filters [name=organ]','council')
    b.wait_for(lambda:visible(cdp,TITLE) and cdp.evaluate("document.querySelector('#content .c9-filters [name=organ]')?.value==='council'"),'Council filter')
    query(cdp,dec['number']);b.wait_for(lambda:visible(cdp,TITLE),'exact decision result')
    assert not contains(cdp,'Учебное отдельное поручение Президента')
    responsive(cdp,'governance12-decisions')
    open_row(cdp,TITLE);assert contains(cdp,dec['sha256']) and contains(cdp,dec['number'])
    assert not visible(cdp,'Голосовать') and not visible(cdp,'Утвердить решение')
    passed('server-filtered sealed decision with exact digest; no live voting',mobile_width=390)
    leave(cdp)

    # Real AHO dashboard is compared to actual workflow facts, not an invented chart.
    for role in ('АХО — специалист','АХО — руководитель'):
        enter(cdp,url,who[role])
        assert {'governance12-services-overview','governance12-services'}<=menus(cdp) and not {'organizations','legal10-cases','membership7','governance12-decisions'}&menus(cdp)
        b7.navigate(cdp,'governance12-services-overview')
        b.wait_for(lambda:heading(cdp,'Рабочая панель вспомогательных служб') and cdp.evaluate("document.querySelectorAll('#content .gov12-metric').length===4"),'actual AHO workload')
        def metrics():
            return cdp.evaluate("Object.fromEntries([...document.querySelectorAll('#content .gov12-metric')].map(e=>[e.querySelector('span').innerText,e.querySelector('strong').innerText]))")
        expected={'Задачи сегодня':'1','Просрочено':'1','Ожидает проверки':'0','Закрыто за период':'1'}
        assert metrics()==expected,'Incorrect actual AHO fixture metrics'
        for period in (7,30,90):
            b.click(cdp,'#content [data-period="'+str(period)+'"]')
            def ready():
                return cdp.evaluate("document.querySelector('#content [data-period="+json.dumps(str(period))+"]')?.getAttribute('aria-pressed')==='true'&&document.querySelectorAll('#content table[aria-label=\"Подтверждённые закрытия\"] tbody tr').length==="+str(period))
            b.wait_for(ready,'actual history '+str(period))
            data=cdp.evaluate("Array.from(document.querySelectorAll('#content table[aria-label=\"Подтверждённые закрытия\"] tbody tr'),r=>r.cells[r.cells.length-1].innerText)")
            assert len(data)==period and data[-1]=='1' and data[0]=='Нет данных' and cdp.evaluate("!!document.querySelector('#content .gov12-graph svg[role=img]')")
        assert current_http(cdp,'/api/governance12/services/requests/'+str(agents['А']['id']))==404
        if role.endswith('руководитель'):assert contains(cdp,'Фактическая нагрузка')
        passed(role+' exact actual workload, SVG and 7/30/90 day table; foreign agent case denied')
        leave(cdp)

    for side in ('А','Б'):
        other='Б' if side=='А' else 'А';enter(cdp,url,who['Агент Гильдии '+side])
        open_list(cdp,'governance12-services','АХО, агенты и комитеты')
        b.wait_for(lambda:visible(cdp,agents[side]['title']),'own scoped agent request')
        assert not visible(cdp,agents[other]['title']) and current_http(cdp,'/api/governance12/services/requests/'+str(agents[other]['id']))==404
        open_row(cdp,agents[side]['title']);tab(cdp,'История')
        assert contains(cdp,'История') and not visible(cdp,'Утвердить акт')
        passed('human agent '+side+' only assigned organization workflow; no external action')
        leave(cdp)
    enter(cdp,url,who['ГД — агентские назначения'])
    assert 'governance12-mandates' in menus(cdp) and not {'membership7','organizations','finance11-overview'}&menus(cdp)
    assert current_http(cdp,'/api/membership7/cases')==403
    b7.navigate(cdp,'governance12-mandates')
    b.wait_for(lambda:contains(cdp,'Назначения') and cdp.evaluate("!!document.querySelector('#content table')"),'documented agent grants')
    passed('dedicated director sees agent mandate registry instead of membership powers')
    leave(cdp)

    enter(cdp,url,who['АПУ А / КАУ Б']);b7.membership_list(cdp);b.open_role_picker(cdp)
    b.wait_for(lambda:b7.visible(cdp,'#dialog select'),'role selector');b.fill(cdp,'#dialog select','kau');b.button(cdp,'Переключить','#dialog')
    b7.dashboard(cdp)
    assert 'membership7' not in menus(cdp) and 'governance12-services-overview' not in menus(cdp)
    assert current_http(cdp,'/api/governance12/services/requests/'+str(agents['А']['id'])) in (403,404)
    passed('role switch drops prior membership and protected service context')
    leave(cdp)
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    report.append({'check':'full new Council attestation and admission via browser','status':'not-checked','note':'Separate actual Part12 HTTP E2E covers the full flow; browser uses explicit synthetic precondition.'})

if __name__=='__main__':raise SystemExit(run('part12',wizard.init_part12,exercise,preseed,__doc__))
