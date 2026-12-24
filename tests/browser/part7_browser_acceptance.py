"""Part 7 actual Chromium/Edge acceptance of a fresh synthetic isolated database.

Uses the existing loopback CDP driver and HTML controls (including native file
inputs), never an API mutation shortcut. A few *read-only* SQLite assertions
identify seeded preconditions and independently check committed UI outcomes.
No live services, existing profiles or real records. Exit 2 if browser unavailable.
"""
import argparse
import collections
import contextlib
import datetime as dt
import hashlib
import json
import pathlib
import sqlite3
import tempfile
import threading
import time
import part5_browser_acceptance as b
import wizard

A='Учебный кандидат А — неполный пакет'
A_NEW='Учебный кандидат А — браузерная сверка'
B='Учебный кандидат Б — черновик'
ORG_A='УЧЕБНАЯ ОРГАНИЗАЦИЯ А'
ORG_B='УЧЕБНАЯ ОРГАНИЗАЦИЯ Б'
DECISION='BROWSER-7-COUNCIL'
REGISTRY='BROWSER-7-REG'
REP='browser7-training-representative'
NARROW={'applicant','cc','accountant','council','council_secretary','deputy_council','director'}
BUSINESS={'organizations','contracts','objects','documents6','tasks6','notifications6','action6','access','my-access','cabinet7','selfcontrol7','representatives7','search'}
STATES={'draft':'Черновик','submitted':'Подано','registered':'Зарегистрировано','returned':'Возвращено','checked':'Комплект проверен','kk_confirmed':'КК подтвердил','finance_confirmed':'Финансовая сверка завершена','council_recorded':'Протокол зафиксирован','council_signed':'Подпись председательствующего','payment_expired':'Срок оплаты истёк','council_decided':'Решение принято','notified':'Уведомление оформлено','applied':'Реестровое действие выполнено'}
ACTION_FORM='#content form[data-form="{}"]'


def rows(db,sql,*params):
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row
        return [dict(r) for r in c.execute(sql,params)]


def one(db,sql,*params):
    result=rows(db,sql,*params)
    assert len(result)==1,'Expected one synthetic fixture row'
    return result[0]


def visible(cdp,selector):
    return cdp.evaluate('(()=>{const n=document.querySelector('+json.dumps(selector)+');return !!(n&&!n.disabled&&n.getClientRects().length)})()')


def visible_button(cdp,title,root='#content'):
    return cdp.evaluate('(()=>{const e=document.querySelector('+json.dumps(root)+');return !!e&&Array.from(e.querySelectorAll("button")).some(n=>n.textContent.trim()==='+json.dumps(title)+'&&!n.disabled&&n.getClientRects().length)})()')


def click_visible(cdp,selector):
    b.wait_for(lambda:visible(cdp,selector),'visible '+selector)
    b.click(cdp,selector)


def text(cdp,value):return b.content_contains(cdp,value)


def nav_sections(cdp):
    return set(cdp.evaluate('Array.from(document.querySelectorAll("#nav button[data-section]"),n=>n.dataset.section)'))


def dashboard(cdp):
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('.w5-dashboard .w5-registry')&&!!document.querySelector('.w5-date strong')&&document.querySelector('.w5-filter-status')?.innerText.includes('Текущий срез')"),'scoped dashboard settled')
    # No external resource requests are needed by the actual local application.
    assert cdp.evaluate("performance.getEntriesByType('resource').every(r=>r.name.startsWith('blob:')||r.name.startsWith('data:')||new URL(r.name,location.href).origin===location.origin)"),'Unexpected external page resource'


def navigate(cdp,section):
    s='#nav [data-section='+json.dumps(section)+']'
    if cdp.evaluate('window.innerWidth<=700') and not visible(cdp,s):
        click_visible(cdp,'#menuToggle')
    click_visible(cdp,s)
    b.wait_for(lambda:cdp.evaluate('!!document.querySelector('+json.dumps(s+'[aria-current=page]')+')'),'navigation '+section)


def membership_list(cdp):
    navigate(cdp,'membership7')
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .m7-filterbar')&&!!document.querySelector('#content .m7-count')"),'membership list settled')


def open_case(cdp,title,state=None):
    b.button(cdp,title)
    b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#content .m7-route')&&!!document.querySelector('#content .m7-actionbar')"),'membership detail '+title)
    assert text(cdp,title),'Opened wrong membership record'
    if state is not None:assert_state(cdp,state)


def assert_state(cdp,state):
    expected=STATES[state]
    b.wait_for(lambda:cdp.evaluate("document.querySelector('#content .m7-subline .m7-status')?.textContent.trim()==="+json.dumps(expected)),'membership state '+state)


def no_actions(cdp,*codes):
    for code in codes:
        assert not visible(cdp,'#content button[data-action='+json.dumps(code)+']'),'Unauthorized control '+code


def begin(cdp,action):
    click_visible(cdp,'#content button[data-action='+json.dumps(action)+']')
    f=ACTION_FORM.format(action)
    b.wait_for(lambda:visible(cdp,f+' [name=reason]'),'action form '+action)
    return f


def fill(cdp,root,fields):
    for k,v in fields.items():
        selector=root+' [name='+json.dumps(k)+']'
        b.fill(cdp,selector,str(v))
        assert cdp.evaluate('document.querySelector('+json.dumps(selector)+')?.value==='+json.dumps(str(v))),'Value not accepted: '+k


def option(cdp,root,name,caption):
    selector=root+' [name='+json.dumps(name)+']'
    value=b.wait_for(lambda:cdp.evaluate('(()=>{const s=document.querySelector('+json.dumps(selector)+');return s&&Array.from(s.options).find(x=>x.textContent.trim()==='+json.dumps(caption)+')?.value})()'),'proof option '+caption)
    fill(cdp,root,{name:value})


def submit(cdp,f,state=None):
    click_visible(cdp,f+' button[type=submit]')
    b.wait_for(lambda:cdp.evaluate('!document.querySelector('+json.dumps(f)+')'),'committed UI form '+f)
    if state:assert_state(cdp,state)


def action(cdp,code,fields=None,state=None,proof=None,reason='Учебная браузерная проверка'):
    f=begin(cdp,code);fill(cdp,f,dict(fields or {})|{'reason':reason})
    if proof:option(cdp,f,'evidence_id',proof)
    submit(cdp,f,state)


def synthetic_file(folder,name):
    file=folder/name
    with file.open('xb') as f:f.write(('Вымышленное учебное доказательство: '+name).encode('utf-8'))
    return file


def set_file(cdp,selector,file):
    assert file.is_file() and file.stat().st_size<512*1024,'Invalid isolated fixture file'
    b.wait_for(lambda:visible(cdp,selector),'actual HTML file input')
    node=cdp.call('DOM.getDocument')['root']['nodeId']
    target=cdp.call('DOM.querySelector',nodeId=node,selector=selector)['nodeId']
    assert target,'Missing actual file input'
    cdp.call('DOM.setFileInputFiles',nodeId=target,files=[str(file.resolve())])
    assert cdp.evaluate('document.querySelector('+json.dumps(selector)+')?.files?.[0]?.name==='+json.dumps(file.name)),'Browser did not choose synthetic file'


def upload(cdp,folder,name,requirement='',reason='Учебное подтверждение из браузера'):
    f=begin(cdp,'upload');fill(cdp,f,{'requirement_id':requirement,'reason':reason})
    file=synthetic_file(folder,name);set_file(cdp,f+' input[type=file]',file);submit(cdp,f)
    # Upload initiated from the toolbar goes to the Files tab (or stays in Package).
    b.button(cdp,'Файлы')
    b.wait_for(lambda:visible_button(cdp,name),'stored visible attachment '+name)
    return file


def choose_org(cdp,id):
    b.wait_for(lambda:visible(cdp,'#content select[name=representative_org]'),'representative organization chooser')
    if cdp.evaluate('document.querySelector("#content select[name=representative_org]").value')!=str(id):
        b.fill(cdp,'#content select[name=representative_org]',str(id))
    b.wait_for(lambda:cdp.evaluate('document.querySelector("#content select[name=representative_org]")?.value==='+json.dumps(str(id))+'&&!!document.querySelector("#content .c7-section")'),'selected representative organization')


def checkbox(cdp,selector):
    b.wait_for(lambda:visible(cdp,selector),'checkbox '+selector)
    if not cdp.evaluate('document.querySelector('+json.dumps(selector)+').checked'):click_visible(cdp,selector)
    assert cdp.evaluate('document.querySelector('+json.dumps(selector)+').checked'),'Checkbox not selected'


def expected_history(db,ids,start,end,public=False):
    """Independent UTC projection from persisted events, not the analytics endpoint."""
    idset=set(ids);counts=collections.Counter();last={};observed=None
    for e in rows(db,'SELECT case_id,state,stamp,public FROM membership_events7 ORDER BY case_id,version'):
        if e['case_id'] not in idset or public and not e['public']:continue
        day=dt.datetime.fromisoformat(e['stamp']).astimezone(dt.timezone.utc).date()
        if day>end:continue
        observed=day if observed is None else min(observed,day)
        prev=last.get(e['case_id']);last[e['case_id']]=e['state']
        if prev is not None and prev!=e['state'] and start<=day<=end:counts[day]+=1
    return [(start+dt.timedelta(days=i),None if observed is None or start+dt.timedelta(days=i)<observed else counts[start+dt.timedelta(days=i)]) for i in range((end-start).days+1)]


def analytics_membership(cdp,db,ids,periods=(7,30,90),public=False):
    fill(cdp,'#content',{'direction':'membership7'})
    b.wait_for(lambda:cdp.evaluate("document.querySelector('select[name=direction]').value==='membership7'&&document.querySelector('.w5-filter-status')?.innerText.includes('Текущий срез')&&document.querySelector('.w5-primary-plot .w5-chart-title')?.innerText==='Членство: этапы дел'"),'membership current chart')
    current=cdp.evaluate("Array.from(document.querySelectorAll('.w5-primary-plot .w5-bucket-value'),n=>n.innerText)")
    assert sum(int(''.join(v.split())) for v in current)==len(ids),'Wrong current membership visible count'
    renderer=cdp.evaluate("(()=>{const h=document.querySelector('.w5-primary-plot .w5-plot-host'),i=window.echarts?.getInstanceByDom(h);return {version:window.echarts?.version||null,renderer:i?.getZr()?.painter?.getType?.()||null,svg:!!h?.querySelector('svg')}})()")
    assert renderer=={'version':'5.6.0','renderer':'svg','svg':True},'Pinned local ECharts SVG not active'
    end=dt.date.today()
    # Read the UTC date shown by the actual workspace, not a local-time assumption.
    stamp=cdp.evaluate("document.querySelector('.w5-date strong').innerText")
    end=dt.datetime.strptime(stamp,'%d.%m.%Y').date()
    counts={}
    for n in periods:
        click_visible(cdp,'[data-period='+json.dumps(str(n))+']')
        b.wait_for(lambda:cdp.evaluate("document.querySelector('[data-period="+json.dumps(str(n))+"]').getAttribute('aria-pressed')==='true'&&document.querySelector('.w5-filter-status')?.innerText.includes('События с')&&document.querySelectorAll('.w5-primary-plot .w5-history-values tbody tr').length==="+str(n)),'membership '+str(n)+' day history')
        if not cdp.evaluate("document.querySelector('.w5-primary-plot .w5-history-values').open"):
            click_visible(cdp,'.w5-primary-plot .w5-history-values summary')
        actual=cdp.evaluate("Array.from(document.querySelectorAll('.w5-primary-plot .w5-history-values tbody tr'),r=>Array.from(r.cells,x=>x.innerText))")
        expected=expected_history(db,ids,end-dt.timedelta(days=n-1),end,public)
        parsed=[(dt.datetime.strptime(day,'%d.%m.%Y').date(),None if value=='Нет данных' else int(''.join(value.split()))) for day,value in actual]
        assert parsed==expected,'Incorrect membership history for '+str(n)+' days'
        assert not cdp.evaluate("!!document.querySelector('.w5-primary-plot .w5-chart-row')"),'Historical chart offered current drill-down'
        counts[str(n)]=sum(x for _,x in expected if x is not None)
    click_visible(cdp,'[data-period=current]');b.wait_for(lambda:cdp.evaluate("document.querySelector('.w5-filter-status')?.innerText.includes('Текущий срез')&&!!document.querySelector('.w5-primary-plot .w5-chart-row')"),'return to membership current')
    return counts


def viewport(cdp,width,height,scale):
    cdp.call('Emulation.setDeviceMetricsOverride',width=width,height=height,deviceScaleFactor=scale,mobile=False)
    b.wait_for(lambda:cdp.evaluate(f'window.innerWidth==={width}&&window.devicePixelRatio==={scale}'),'viewport '+str(width))
    assert cdp.evaluate('document.documentElement.scrollWidth<=window.innerWidth+2'),'Global horizontal overflow at '+str(width)


def exercise(cdp,url,db,creds,report,screenshot_dir=None):
    labels={x['label']:x for x in creds}
    assert len(creds)==20 and len(labels)==20,'Expected 20 unique seeded accounts'
    assert all(x['role'] in {'president','uit','apu','kau','member'}|NARROW for x in creds),'Unexpected role fixture'
    for role in ('council_secretary','deputy_council','director'):
        assert sum(x['role']==role for x in creds)==1,'Missing narrow Epic R fixture: '+role
    fixture_a=one(db,'SELECT id,inn,state FROM membership_cases7 WHERE title=?',A)
    fixture_b=one(db,'SELECT id,inn,state FROM membership_cases7 WHERE title=?',B)
    assert fixture_a['state']=='registered' and fixture_b['state']=='draft','Unexpected candidate fixture state'
    case_id=fixture_a['id'];case_b_id=fixture_b['id']
    org_a=one(db,'SELECT organization FROM member_accounts WHERE login=?',labels['Член А']['login'])['organization']
    org_b=one(db,'SELECT organization FROM member_accounts WHERE login=?',labels['Член Б']['login'])['organization']
    sc_a=one(db,'SELECT id,state FROM selfcontrol_cases7 WHERE org_id=?',org_a)
    sc_b=one(db,'SELECT id,state FROM selfcontrol_cases7 WHERE org_id=?',org_b)
    assert sc_a['state']=='submitted' and sc_b['state']=='draft','Unexpected selfcontrol fixture'
    files=db.parent/'part7-browser-proofs';files.mkdir()
    today=dt.datetime.now(dt.timezone.utc).date();deadline=(today+dt.timedelta(days=7)).isoformat()
    def passed(check,**kw):report.append({'check':check,'status':'pass',**kw})
    def enter(label):b.login(cdp,url,labels[label]);dashboard(cdp)
    def enter_case(label,title=A_NEW,state=None):enter(label);membership_list(cdp);open_case(cdp,title,state)
    def case_state():return one(db,'SELECT state,version,public_version,technical_version,org_id FROM membership_cases7 WHERE id=?',case_id)
    # Every fixture account is genuinely authenticated using the HTML login form.
    for who in creds:
        label,role=who['label'],who['role'];enter(label);sections=nav_sections(cdp)
        assert 'dashboard' in sections,'Missing role dashboard'
        assert visible(cdp,'#activeRoleHeader'),'Active role is not displayed'
        if role in NARROW:
            assert 'membership7' in sections and not sections.intersection(BUSINESS),'Narrow role has inappropriate business navigation'
            assert not visible(cdp,'#workspaceSearch'),'Narrow role has global search'
        if role=='member':assert {'cabinet7','membership7','selfcontrol7','representatives7'}<=sections,'Missing current member cabinet navigation'
        if role=='kau':assert 'membership7' not in sections,'KAU received admission register'
        if role in {'president','uit','apu'}:assert 'membership7' in sections,'Missing membership register'
        if 'membership7' in sections:
            membership_list(cdp)
            if role=='president':assert visible_button(cdp,A) and visible_button(cdp,B),'President lacks both seeded cases'
            elif role=='uit':
                assert not text(cdp,A) and not text(cdp,B),'Technical role saw candidate names'
                open_case(cdp,'Дело №'+str(case_id),'registered');assert not text(cdp,fixture_a['inn']),'Technical detail revealed INN'
                no_actions(cdp,'upload','check','kk_confirm','finance_confirm','council_decide','council_sign','council_certify','apply');assert not visible_button(cdp,'Файлы'),'Technical role has business file tab'
            elif role=='applicant':
                own,foreign=(A,B) if label=='Кандидат А' else (B,A)
                assert visible_button(cdp,own) and not text(cdp,foreign),'Applicant projected foreign case'
                open_case(cdp,own,'registered' if label=='Кандидат А' else 'draft');assert not visible_button(cdp,'Проверки'),'Applicant sees internal review tab'
                no_actions(cdp,'register','check','kk_confirm','finance_confirm','council_decide','council_sign','council_certify','notify','apply')
            elif role in NARROW-{'applicant'}:
                assert visible_button(cdp,A) and not text(cdp,B),'Assigned stage role leaked unassigned draft'
                open_case(cdp,A,'registered');no_actions(cdp,'register','check','kk_confirm','finance_confirm','council_decide','council_sign','council_certify','notify','apply')
            elif role=='apu':
                assert not text(cdp,B),'APU saw another applicant’s private draft'
                if label=='АПУ А':assert visible_button(cdp,A),'Assigned APU lacks case'
            elif role=='member':assert not text(cdp,A) and not text(cdp,B),'Member saw applicants outside own scope'
        passed('seeded account login, role navigation and membership scope',label=label,role=role)
        b.logout(cdp)
    passed('all twenty seeded accounts exercised',count=len(creds))

    # Seed precondition: A already registered; only the initial seeded submit and
    # registration were prepared by wizard. Return, refill, resubmit and every
    # remaining transition below are actual UI interactions.
    enter_case('АПУ А',A,'registered')
    b.button(cdp,'Пакет');click_visible(cdp,'#content button[data-action="draft-request"]')
    b.wait_for(lambda:visible(cdp,'#content textarea[name=draft_text]'),'local request draft')
    assert cdp.evaluate("document.querySelector('#content textarea[name=draft_text]').value.includes('Учебное подтверждение реквизитов')"),'Missing item not in draft'
    assert text(cdp,'Ничего не отправляется автоматически.'),'Draft does not make local-only behavior clear'
    assert case_state()['state']=='registered','Opening local draft mutated case'
    internal=upload(cdp,files,'browser7-apu-incomplete.txt')
    f=begin(cdp,'check');option(cdp,f,'evidence_id',internal.name);fill(cdp,f,{'reason':'Попытка неполного комплекта'})
    click_visible(cdp,f+' button[type=submit]')
    b.wait_for(lambda:text(cdp,'Комплект не проверен'),'incomplete package refused')
    assert_state(cdp,'registered');assert case_state()['state']=='registered';assert visible(cdp,f+' [name=reason]'),'Rejected form unexpectedly discarded'
    fill(cdp,f,{'reason':'','evidence_id':''});b.button(cdp,'Отмена');b.wait_for(lambda:not visible(cdp,f),'cancel rejected form')
    action(cdp,'return',{'deadline':deadline},'returned',reason='Учебный дозапрос браузерной приёмки')
    passed('APU local request, actual internal upload, incomplete check blocked and return')
    b.logout(cdp)

    enter_case('Кандидат А',A,'returned');assert text(cdp,'Учебный дозапрос браузерной приёмки'),'Return reason hidden'
    b.button(cdp,'Файлы');assert not visible_button(cdp,internal.name),'Candidate saw internal APU proof'
    action(cdp,'revise',{'title':A_NEW,'representative':'Учебный представитель после дозапроса','level_vv':'2','level_odo':'1'},'returned')
    assert text(cdp,A_NEW),'Edited title not shown'
    candidate_files={}
    for requirement in ('application','identity','qualification','odo'):
        candidate_files[requirement]=upload(cdp,files,'browser7-candidate-'+requirement+'.txt',requirement).name
    b.button(cdp,'Пакет');assert text(cdp,'0 из 4 проверено'),'Uploads incorrectly considered verified'
    action(cdp,'submit',state='submitted');no_actions(cdp,'register','check','finance_confirm','council_decide','council_sign','council_certify','apply')
    passed('candidate actual revision, four proof uploads and resubmission; no automatic checks')
    b.logout(cdp)

    enter_case('АПУ А',A_NEW,'submitted');action(cdp,'register',{'deadline':deadline},'registered')
    for requirement,name in candidate_files.items():
        f=begin(cdp,'requirement');fill(cdp,f,{'requirement_id':requirement,'status':'verified','reason':'Учебная сверка позиции'});option(cdp,f,'file_id',name);submit(cdp,f,'registered')
    b.button(cdp,'Пакет');assert text(cdp,'4 из 4 проверено'),'Four applicable positions not confirmed'
    evidence=upload(cdp,files,'browser7-apu-complete.txt')
    action(cdp,'check',state='checked',proof=evidence.name);no_actions(cdp,'kk_confirm','finance_confirm','council_decide','council_sign','council_certify','apply')
    passed('APU registers resubmission, explicitly verifies four positions and confirms package')
    b.logout(cdp)

    enter_case('КК — проверка членства',A_NEW,'checked');proof=upload(cdp,files,'browser7-cc-proof.txt')
    action(cdp,'kk_confirm',state='kk_confirmed',proof=proof.name);no_actions(cdp,'finance_confirm','council_decide','council_sign','council_certify','apply')
    passed('independent assigned CC review using its own synthetic proof');b.logout(cdp)

    # Nobody may confirm funds or execute the registry before the independently
    # documented and signed decision has been locally notified.
    enter_case('Бухгалтер — подтверждение платежей',A_NEW,'kk_confirmed')
    no_actions(cdp,'finance_confirm','upload','council_decide','council_sign','council_certify','notify','apply')
    assert case_state()['state']=='kk_confirmed'
    b.logout(cdp)
    enter_case('УИТ','Дело №'+str(case_id),'kk_confirmed')
    no_actions(cdp,'apply','finance_confirm','council_sign','council_certify');b.logout(cdp)

    # Record a synthetic meeting, first demonstrate server rejection of a
    # no-quorum proposal, then independently sign and certify it.
    enter_case('Совет — учебное решение',A_NEW,'kk_confirmed')
    proof=upload(cdp,files,'browser7-council-protocol.txt')
    f=begin(cdp,'council_decide')
    chair=labels['Президент']['login']
    meeting_fields={'mode':'in_person','total':'7','present':'3','yes':'3','no':'0','abstain':'0','chair_login':chair,'chair_vote':'yes'}
    fill(cdp,f,meeting_fields|{'outcome':'approve','decision_number':DECISION,'registry_number':REGISTRY,'reason':'Учебный протокол браузерной приёмки'})
    option(cdp,f,'evidence_id',proof.name)
    before=case_state();click_visible(cdp,f+' button[type=submit]')
    b.wait_for(lambda:text(cdp,'Нет кворума или несогласованные итоги'),'server rejected invalid synthetic quorum')
    assert case_state()==before and visible(cdp,f),'Invalid meeting mutated membership case'
    fill(cdp,f,{'present':'4','yes':'3','no':'1'});submit(cdp,f,'council_recorded')
    no_actions(cdp,'finance_confirm','council_sign','council_certify','notify','apply')
    assert text(cdp,DECISION),'Recorded decision missing in authorized Council view'
    amounts={'entry_fee':'100.00','vv':'200.00','odo':'100.00'}
    decision=json.loads(one(db,'SELECT decision FROM membership_cases7 WHERE id=?',case_id)['decision'])
    assert decision['meeting']=={'mode':'in_person','total':7,'present':4,'yes':3,'no':1,'abstain':0,'chair_login':chair,'chair_vote':'yes'}
    assert decision['payment_requirements']==amounts and decision['payment_methodology']=='synthetic-v1' and decision['effective_date'] is None
    assert decision['signatures']=={},'Unsigned decision already had signatures'
    passed('Council UI records exact synthetic methodology and valid quorum; invalid quorum rejected without mutation')
    b.logout(cdp)

    def verify_private_decision():
        enter_case('Кандидат А',A_NEW,'kk_confirmed');b.button(cdp,'Решение и уведомление')
        assert not text(cdp,DECISION) and not text(cdp,REGISTRY),'Unnotified Council decision leaked to candidate'
        no_actions(cdp,'acknowledge','finance_confirm','council_sign','council_certify','notify','apply')
        b.button(cdp,'История')
        assert not text(cdp,DECISION) and not text(cdp,'Протокол зафиксирован') and not text(cdp,'Подпись председательствующего'),'Unnotified internal state in applicant history'
        b.button(cdp,'Файлы')
        assert not visible_button(cdp,'browser7-council-protocol.txt') and not visible_button(cdp,'browser7-chair-proof.txt') and not visible_button(cdp,'browser7-secretary-proof.txt'),'Applicant received unnotified internal evidence'
        b.logout(cdp)
    verify_private_decision()
    enter_case('Секретарь Совета',A_NEW,'council_recorded')
    no_actions(cdp,'council_certify','council_sign','finance_confirm','notify','apply');b.logout(cdp)
    enter_case('Заместитель председателя Совета',A_NEW,'council_recorded')
    no_actions(cdp,'council_decide','council_certify','council_sign','finance_confirm','notify','apply');b.logout(cdp)
    enter_case('Генеральный директор — дела членства',A_NEW,'council_recorded')
    no_actions(cdp,'council_decide','council_certify','council_sign','finance_confirm','notify','apply');b.logout(cdp)
    enter_case('АПУ А',A_NEW,'council_recorded');no_actions(cdp,'notify','finance_confirm','apply');b.logout(cdp)
    enter_case('Президент',A_NEW,'council_recorded')
    chair_proof=upload(cdp,files,'browser7-chair-proof.txt')
    action(cdp,'council_sign',state='council_signed',proof=chair_proof.name)
    no_actions(cdp,'council_certify','finance_confirm','notify','apply')
    decision=json.loads(one(db,'SELECT decision FROM membership_cases7 WHERE id=?',case_id)['decision'])
    assert set(decision['signatures'])=={'president'} and decision['signatures']['president']['login']==chair and decision['effective_date'] is None,'Chair proof did not independently sign conditional decision'
    passed('actual independent chair signing; assigned deputy/director cannot substitute without authority');b.logout(cdp)
    verify_private_decision()

    enter_case('Секретарь Совета',A_NEW,'council_signed')
    secretary_proof=upload(cdp,files,'browser7-secretary-proof.txt')
    action(cdp,'council_certify',state='council_decided',proof=secretary_proof.name)
    no_actions(cdp,'council_sign','finance_confirm','notify','apply')
    decision=json.loads(one(db,'SELECT decision FROM membership_cases7 WHERE id=?',case_id)['decision'])
    assert set(decision['signatures'])=={'president','council_secretary'} and decision['signatures']['council_secretary']['login']==labels['Секретарь Совета']['login']
    assert all(v['nonlegal'] is True for v in decision['signatures'].values()),'Synthetic signatures not explicitly nonlegal'
    assert decision['effective_date'] is None,'Certification activated an unpaid decision'
    passed('independent secretary certifies chair-signed conditional decision');b.logout(cdp)
    verify_private_decision()

    enter_case('АПУ А',A_NEW,'council_decided')
    action(cdp,'notify',{'received_date':today.isoformat()},'notified')
    no_actions(cdp,'finance_confirm','apply')
    decision=json.loads(one(db,'SELECT decision FROM membership_cases7 WHERE id=?',case_id)['decision'])
    assert decision['received_date']==today.isoformat() and decision['effective_date'] is None,'Receipt and effective dates conflated'
    b.logout(cdp)
    enter_case('Кандидат А',A_NEW,'notified');b.button(cdp,'Решение и уведомление')
    assert text(cdp,DECISION),'Notified decision absent'
    action(cdp,'acknowledge',state='notified');assert text(cdp,'Ознакомление подтверждено.'),'Acknowledgment not shown'
    passed('internal Council workflow remains private through certification; APU records receipt and candidate acknowledges separately');b.logout(cdp)
    enter_case('УИТ','Дело №'+str(case_id),'notified')
    assert not text(cdp,A_NEW) and not text(cdp,fixture_a['inn']),'Technical role leaked business identity'
    no_actions(cdp,'apply','finance_confirm','council_sign','council_certify')
    passed('UIT application unavailable even after notice while payment remains unconfirmed');b.logout(cdp)

    enter_case('Бухгалтер — подтверждение платежей',A_NEW,'notified')
    proofs={kind:upload(cdp,files,'browser7-finance-'+kind+'.txt') for kind in amounts}
    f=begin(cdp,'finance_confirm')
    assert cdp.evaluate('document.querySelectorAll('+json.dumps(f+' .m7-payment')+').length===3'),'Expected three applicable payment positions'
    assert cdp.evaluate('document.querySelectorAll('+json.dumps(f+' button[type=submit]')+').length===1'),'Finance has more than one confirmation action'
    assert text(cdp,'Не реальный тариф'),'Synthetic methodology not identified'
    for kind,amount in amounts.items():
        assert cdp.evaluate('document.querySelector('+json.dumps(f+' [name=amount_'+kind+']')+').value==='+json.dumps(amount)),'Wrong synthetic default payment amount'
        fill(cdp,f,{'date_'+kind:today.isoformat(),'source_'+kind:'Учебный документ платежа'});option(cdp,f,'evidence_'+kind,proofs[kind].name)
    fill(cdp,f,{'reason':'Единая учебная финансовая сверка','source_odo':''})
    before=case_state()
    assert cdp.evaluate('!document.querySelector('+json.dumps(f)+').checkValidity()'),'Missing evidence source not blocked by form validation'
    click_visible(cdp,f+' button[type=submit]');assert_state(cdp,'notified')
    assert case_state()==before and visible(cdp,f),'Incomplete finance form changed membership'
    fill(cdp,f,{'source_odo':'Учебный документ платежа','amount_odo':'99.99'})
    click_visible(cdp,f+' button[type=submit]')
    b.wait_for(lambda:text(cdp,'Неполная оплата или истекший срок'),'server refused incomplete payment amount')
    assert case_state()==before and visible(cdp,f),'Partial payment changed case'
    fill(cdp,f,{'amount_odo':amounts['odo']});option(cdp,f,'evidence_odo',proofs['vv'].name)
    click_visible(cdp,f+' button[type=submit]')
    b.wait_for(lambda:text(cdp,'Каждый компонент требует отдельного доказательства'),'server refused reused evidence')
    assert case_state()==before and visible(cdp,f),'Duplicate payment evidence changed case'
    option(cdp,f,'evidence_odo',proofs['odo'].name);submit(cdp,f,'finance_confirmed')
    finance=one(db,'SELECT payments,checks,decision FROM membership_cases7 WHERE id=?',case_id)
    payments=json.loads(finance['payments'])
    assert {x['kind']:x['amount'] for x in payments}==amounts,'Incorrect aggregate exact payment facts'
    assert len({x['evidence_id'] for x in payments})==3 and all(x['sha256']==hashlib.sha256(proofs[x['kind']].read_bytes()).hexdigest() for x in payments),'Wrong or reused evidence'
    assert json.loads(finance['checks'])['finance_confirm']['result']=='pass'
    assert json.loads(finance['decision'])['effective_date']==today.isoformat(),'Effective date not determined from complete synthetic payment'
    assert one(db,"SELECT count(*) n FROM membership_events7 WHERE case_id=? AND action='finance_confirm'",case_id)['n']==1,'More than one committed finance confirmation'
    passed('one complete finance action, three exact synthetic amounts and separate native proofs; missing/partial/reused evidence rejected');b.logout(cdp)

    enter_case('УИТ','Дело №'+str(case_id),'finance_confirmed')
    assert not text(cdp,A_NEW) and not text(cdp,fixture_a['inn']),'Technical role leaked business identity'
    no_actions(cdp,'upload','check','kk_confirm','finance_confirm','council_decide','council_sign','council_certify');action(cdp,'apply',state='applied');no_actions(cdp,'apply')
    final=case_state();new_org=final['org_id'];assert new_org and final['state']=='applied'
    current=one(db,'SELECT active,episode,decision_number,case_id FROM membership_current7 WHERE org_id=?',new_org)
    assert current=={'active':1,'episode':1,'decision_number':DECISION,'case_id':case_id},'Wrong applied membership state'
    assert one(db,'SELECT count(*) n FROM membership_episode_events7 WHERE case_id=?',case_id)['n']==1,'Membership episode not unique'
    row=one(db,'SELECT title,data FROM entries WHERE id=? AND registry=1',new_org);profile=json.loads(row['data']);assert row['title']==A_NEW and profile['inn']==fixture_a['inn'] and profile['registry_number']==REGISTRY and profile['member_status']=='Действующий','Registry entry not applied correctly'
    assert one(db,"SELECT count(*) n FROM entries WHERE registry=1 AND json_extract(data,'$.inn')=?",fixture_a['inn'])['n']==1,'Registry duplicated applicant identity'
    passed('UIT technical-only application; one stable registry and active membership episode');b.logout(cdp)

    # President's actual analytics is checked against independently read event rows.
    enter('Президент');counts=analytics_membership(cdp,db,[case_id,case_b_id]);passed('President membership current/7/30/90 exact UTC counts and local SVG',counts=counts)
    b.wait_for(lambda:visible(cdp,'.w5-primary-plot .w5-chart-row[aria-label^="Черновики:"]'),'draft chart drill')
    click_visible(cdp,'.w5-primary-plot .w5-chart-row[aria-label^="Черновики:"]')
    b.wait_for(lambda:visible(cdp,'#content .m7-filterbar [name=state]') and cdp.evaluate("document.querySelector('#content .m7-filterbar [name=state]').value==='draft'"),'membership chart drill filter')
    assert visible_button(cdp,B) and not text(cdp,A_NEW),'Current chart drill did not apply exact state filter'
    passed('current membership status graph drills to exact filtered register');b.logout(cdp)
    enter('Кандидат А');counts=analytics_membership(cdp,db,[case_id],periods=(7,),public=True);passed('candidate membership analytics limited to own public events',counts=counts);b.logout(cdp)

    # Own member cabinet and actual representative request/confirmation/application.
    enter('Член А');navigate(cdp,'cabinet7');b.wait_for(lambda:text(cdp,ORG_A),'member A cabinet');assert not text(cdp,ORG_B),'Foreign profile in A cabinet'
    assert visible_button(cdp,'Профиль организации') and visible_button(cdp,'Самоконтроль'),'Missing authorized personal cabinet controls'
    b.button(cdp,'Представители');choose_org(cdp,org_a);b.button(cdp,'Запросить представителя');b.wait_for(lambda:visible(cdp,'#content [name=rep_login]'),'member representative request form')
    local=dt.datetime.now().astimezone();fill(cdp,'#content',{'rep_login':REP,'rep_start':(local-dt.timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M'),'rep_end':(local+dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M'),'rep_reason':'Учебный представитель только для чтения самоконтроля'});checkbox(cdp,'#content [name="scope-selfcontrol"]')
    assert not cdp.evaluate("document.querySelector('#content [name=rep_write]').checked"),'Unexpected write scope'
    b.button(cdp,'Подать заявку');b.wait_for(lambda:visible_button(cdp,REP),'representative request stored');b.button(cdp,REP)
    assert not visible_button(cdp,'Подтвердить') and not visible_button(cdp,'Технически оформить'),'Member can independently approve own request'
    b.logout(cdp)
    enter('Член Б');navigate(cdp,'cabinet7');b.wait_for(lambda:text(cdp,ORG_B),'member B cabinet');assert not text(cdp,ORG_A),'Foreign profile in B cabinet'
    b.button(cdp,'Представители');choose_org(cdp,org_b);assert not text(cdp,REP),'Foreign representative request visible to B';b.logout(cdp)
    enter('АПУ А — второй проверяющий');navigate(cdp,'representatives7');choose_org(cdp,org_a);b.button(cdp,REP);fill(cdp,'#content',{'rep_action_reason':'Учебное независимое подтверждение'});b.button(cdp,'Подтвердить');b.wait_for(lambda:visible_button(cdp,REP) and not visible(cdp,'#content [name=rep_action_reason]'),'representative approval stored');b.logout(cdp)
    enter('УИТ');navigate(cdp,'representatives7');choose_org(cdp,org_a);b.button(cdp,REP);fill(cdp,'#content',{'rep_action_reason':'Учебное техническое оформление'});b.button(cdp,'Технически оформить');b.wait_for(lambda:visible(cdp,'#content .c7-credential'),'one-time synthetic representative credential')
    # Read only this newly generated synthetic credential, use once and never report it.
    secret=cdp.evaluate("document.querySelector('#content .c7-credential').innerText.split(': ').slice(1).join(': ')")
    assert isinstance(secret,str) and len(secret)>=12,'One-time credential missing'
    b.button(cdp,'Закрыть');b.wait_for(lambda:not visible(cdp,'#content .c7-credential'),'one-time credential removed');b.logout(cdp)
    row=one(db,'SELECT state,scopes,can_submit,org_id FROM membership_representatives7 WHERE login=?',REP)
    assert row['state']=='applied' and json.loads(row['scopes'])==['selfcontrol'] and row['can_submit']==0 and row['org_id']==org_a,'Incorrect technical representative scopes'
    b.login(cdp,url,{'login':REP,'password':secret});dashboard(cdp);navigate(cdp,'cabinet7');b.wait_for(lambda:text(cdp,'Личный кабинет члена'),'limited representative cabinet')
    assert not text(cdp,ORG_A) and not text(cdp,ORG_B),'Selfcontrol-only representative got organization profile'
    assert not visible_button(cdp,'Профиль организации') and not visible_button(cdp,'Договоры') and not visible_button(cdp,'Документы') and not visible_button(cdp,'Представители'),'Read-only scope expanded'
    assert visible_button(cdp,'Самоконтроль'),'Granted selfcontrol missing'
    assert not nav_sections(cdp).intersection({'organizations','contracts','objects','documents6','notifications6','representatives7'}),'Partial representative menu expanded'
    b.button(cdp,'Самоконтроль');b.wait_for(lambda:visible_button(cdp,'Чек-лист №'+str(sc_a['id'])),'permitted read-only checklist')
    assert not visible_button(cdp,'Создать чек-лист'),'Read-only representative got creation'
    b.button(cdp,'Чек-лист №'+str(sc_a['id']));b.wait_for(lambda:text(cdp,'Неизменяемые переданные версии'),'read-only selfcontrol detail')
    assert not visible_button(cdp,'Сохранить ответы') and not visible_button(cdp,'Передать на проверку'),'Read-only representative got mutation'
    passed('member cabinet A/B isolation, actual independent representative request/approval/apply and restricted new login');b.logout(cdp)
    enter('АПУ А — второй проверяющий');navigate(cdp,'representatives7');choose_org(cdp,org_a);b.button(cdp,REP);fill(cdp,'#content',{'rep_action_reason':'Учебный отзыв'});b.button(cdp,'Отозвать');b.wait_for(lambda:one(db,'SELECT state FROM membership_representatives7 WHERE login=?',REP)['state']=='revoked','representative revoked');b.wait_for(lambda:visible(cdp,'#content select[name=representative_org]') and not visible(cdp,'#content [name=rep_action_reason]'),'revocation list settled');b.logout(cdp)
    target=url+'/?acceptance-revoked=1';cdp.call('Page.navigate',url=target);b.wait_for(lambda:cdp.evaluate('location.href==='+json.dumps(target)+"&&document.readyState==='complete'&&!document.querySelector('#loginScreen').hidden"),'revoked representative login screen')
    fill(cdp,'#loginForm',{'login':REP,'password':secret});click_visible(cdp,'#loginSubmit');b.wait_for(lambda:cdp.evaluate("!!document.querySelector('#loginError').innerText.trim()&&!document.querySelector('#loginScreen').hidden"),'revoked login refused');secret=None
    passed('representative revocation and subsequent actual login denied (no active old-token claim)')

    # B's seeded draft: explicit manual saves, actual proof upload, then submit.
    enter('Член Б');navigate(cdp,'selfcontrol7');b.wait_for(lambda:visible_button(cdp,'Чек-лист №'+str(sc_b['id'])),'own seeded draft')
    assert not visible_button(cdp,'Чек-лист №'+str(sc_a['id'])),'Foreign selfcontrol visible to B'
    b.button(cdp,'Чек-лист №'+str(sc_b['id']));b.wait_for(lambda:visible_button(cdp,'Сохранить ответы'),'editable checklist')
    question_ids=cdp.evaluate("Array.from(document.querySelectorAll('#content select[name^=answer-]'),n=>n.name.slice(7))")
    assert len(question_ids)>=2,'Expected versioned selfcontrol questions'
    for i,k in enumerate(question_ids):fill(cdp,'#content',{'answer-'+k:'yes' if i==0 else 'unknown' if i==1 else 'not_applicable','reason-'+k:'Учебное основание ответа '+str(i+1)})
    before=one(db,'SELECT version,state FROM selfcontrol_cases7 WHERE id=?',sc_b['id']);b.button(cdp,'Передать на проверку')
    assert one(db,'SELECT version,state FROM selfcontrol_cases7 WHERE id=?',sc_b['id'])==before,'Unsaved responses submitted'
    dialogs=len(cdp.dialogs);navigate_attempt='#nav [data-section="dashboard"]';click_visible(cdp,navigate_attempt)
    b.wait_for(lambda:len(cdp.dialogs)>dialogs,'dirty checklist navigation confirmation')
    assert visible_button(cdp,'Сохранить ответы'),'Cancelled dirty navigation discarded checklist'
    b.button(cdp,'Сохранить ответы');b.wait_for(lambda:one(db,'SELECT version FROM selfcontrol_cases7 WHERE id=?',sc_b['id'])['version']>before['version'],'manual selfcontrol save')
    b.wait_for(lambda:visible(cdp,'#content [name=answer-'+question_ids[0]+']') and text(cdp,'версия '+str(before['version']+1)),'saved checklist rendered')
    proof=synthetic_file(files,'browser7-selfcontrol-proof.txt');q=question_ids[1];fill(cdp,'#content',{'question_id':q,'upload_reason':'Учебное доказательство ответа'});set_file(cdp,'#content input[type=file]',proof);b.button(cdp,'Прикрепить файл');b.wait_for(lambda:visible_button(cdp,proof.name),'attached selfcontrol proof')
    evidence=one(db,'SELECT id,sha256 FROM selfcontrol_files7 WHERE case_id=? AND name=?',sc_b['id'],proof.name);assert evidence['sha256']==hashlib.sha256(proof.read_bytes()).hexdigest()
    checkbox(cdp,'#content [name="evidence-'+str(evidence['id'])+'"]');before=one(db,'SELECT version FROM selfcontrol_cases7 WHERE id=?',sc_b['id'])['version'];b.button(cdp,'Сохранить ответы')
    b.wait_for(lambda:one(db,'SELECT version FROM selfcontrol_cases7 WHERE id=?',sc_b['id'])['version']>before,'manual proof association save');b.wait_for(lambda:text(cdp,'версия '+str(before+1)),'saved proof association rendered')
    b.button(cdp,'Передать на проверку');b.wait_for(lambda:text(cdp,'Передан на проверку') and not visible_button(cdp,'Сохранить ответы'),'submitted selfcontrol rendered')
    frozen=one(db,'SELECT snapshot,sha256 FROM selfcontrol_submissions7 WHERE case_id=?',sc_b['id']);snap=json.loads(frozen['snapshot']);assert snap['answers'][q]['evidence_ids']==[evidence['id']]
    assert any(x['sha256']==evidence['sha256'] for x in snap['files']),'Immutable submitted proof missing'
    assert one(db,'SELECT count(*) n FROM selfcontrol_referrals7 WHERE case_id=?',sc_b['id'])['n']==0,'Selfcontrol auto-created referral'
    passed('member manual save, unsaved navigation guard, native proof input and immutable submitted checklist');b.logout(cdp)

    # Actual role switching and responsive keyboard behavior in the same shell.
    enter('АПУ А / КАУ Б');membership_list(cdp);b.open_role_picker(cdp);b.wait_for(lambda:visible(cdp,'#dialog select'),'role selector');b.fill(cdp,'#dialog select','kau');b.button(cdp,'Переключить','#dialog');dashboard(cdp)
    assert 'membership7' not in nav_sections(cdp) and not text(cdp,A_NEW),'Role switch retained prior membership scope'
    passed('role switch discards membership navigation and projected data');b.logout(cdp)
    enter_case('Кандидат А',A_NEW,'applied')
    viewport(cdp,390,844,1);click_visible(cdp,'#menuToggle');b.wait_for(lambda:visible(cdp,'#nav [data-section="membership7"]'),'mobile drawer opened')
    cdp.key('Escape','Escape',27);b.wait_for(lambda:cdp.evaluate("document.querySelector('#menuToggle').getAttribute('aria-expanded')==='false'&&document.activeElement.id==='menuToggle'"),'mobile Escape restores trigger focus')
    b.wait_for(lambda:not visible(cdp,'#nav [data-section="membership7"]'),'mobile drawer hidden')
    cdp.evaluate("document.querySelector('#content .m7-tab[aria-selected=true]').focus()")
    before=cdp.evaluate("document.querySelector('#content .m7-tab[aria-selected=true]').textContent");cdp.key('ArrowRight','ArrowRight',39)
    b.wait_for(lambda:cdp.evaluate("document.querySelector('#content .m7-tab[aria-selected=true]').textContent!=="+json.dumps(before)+"&&document.activeElement===document.querySelector('#content .m7-tab[aria-selected=true]')"),'horizontal tab keyboard focus')
    viewport(cdp,640,450,2);cdp.call('Emulation.clearDeviceMetricsOverride');passed('390px mobile drawer/Escape and tab ArrowRight; 640px at 2x device scale')
    b.logout(cdp)
    if screenshot_dir is not None:
        enter('Президент');b.screenshot(cdp,screenshot_dir,'part7-president');b.logout(cdp);passed('synthetic President dashboard screenshot')
    assert not cdp.exceptions,'Unhandled Runtime JavaScript exception'
    passed('no Runtime JavaScript exceptions');report.append({'check':'native browser toolbar zoom','status':'not-checked'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',help='Existing Chrome/Edge/Chromium executable')
    parser.add_argument('--screenshot-dir',type=pathlib.Path,help='Fresh directory under OS temp for clipped synthetic dashboard')
    args=parser.parse_args();screenshot_dir=None
    if args.screenshot_dir:
        screenshot_dir=args.screenshot_dir.resolve();temp_root=pathlib.Path(tempfile.gettempdir()).resolve()
        if temp_root not in screenshot_dir.parents or screenshot_dir.exists():parser.error('Screenshot directory must be fresh within OS temp')
    report=[]
    with tempfile.TemporaryDirectory(prefix='gilds-part7-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp);proc,cdp=b.open_browser(b.candidates(args.browser),root)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'}));return 2
        server=None;thread=None
        try:
            db,creds=wizard.init_part7(wizard.prepare(root/'isolated-training'))
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            if screenshot_dir is not None:screenshot_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
            exercise(cdp,f'http://127.0.0.1:{server.server_port}',db,creds,report,screenshot_dir)
            print(json.dumps({'status':'pass','checks':report},ensure_ascii=False));return 0
        except Exception as exc:
            # Never include raw HTTP payloads, generated passwords or system paths.
            print(json.dumps({'status':'fail','error':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__,'checks':report},ensure_ascii=False));return 1
        finally:
            try:cdp.call('Browser.close')
            except Exception:pass
            cdp.close();b.stop_browser(proc)
            if server:server.shutdown();server.server_close()
            if thread:thread.join(timeout=5)

if __name__=='__main__':raise SystemExit(main())
