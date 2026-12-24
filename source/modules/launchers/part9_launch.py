"""Fresh isolated Part9 synthetic fixture only; no external delivery or real data.

The two short historical inspection timelines are relative to the launch date.
Only the schedule module's clock is injected while replaying the explicitly
local notice/inspection actions. All mandates and conflict reviews cover those
synthetic intervals and the next-year plan. Later act actions use the actual
local pilot clock. No source account or real record is migrated.
"""
import base64,datetime as dt,secrets
from unittest.mock import patch

DB_NAME='pilot-part09.sqlite3'
def seed(c,credentials):
    import access,portal,control9_schedule as schedule,control9_findings as findings,control9_acts as acts
    import membership7_access as mem
    c.execute('CREATE TABLE IF NOT EXISTS control9_narrow_accounts(login TEXT PRIMARY KEY REFERENCES accounts(login), reason TEXT NOT NULL)')
    now=dt.datetime.now(dt.timezone.utc)
    def iso(t):return t.isoformat(timespec='microseconds')
    beginning=iso(now-dt.timedelta(days=90));end=iso(now+dt.timedelta(days=3650))
    def existing(label):
        x=next((x for x in credentials if x['label']==label),None)
        if not x:raise RuntimeError('Отсутствует учебная роль предыдущего режима: '+label)
        return {'login':x['login'],'role':x['role']}
    members={key:existing('Член '+key) for key in ('А','Б')}
    owners={key:c.execute('SELECT organization FROM member_accounts WHERE login=?',(u['login'],)).fetchone()[0] for key,u in members.items()}
    for key,u in members.items():
        if not mem.member_can(c,u,owners[key],'documents',True):raise RuntimeError('Учебный представитель без права документов: '+key)
    def account(label,role,function,scope_kind,scope_id):
        login='training-p9-'+secrets.token_hex(4);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
        c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,'Контрольная учебная область'))
        c.execute('INSERT INTO control9_narrow_accounts VALUES(?,?)',(login,'Учебный Part9: только контрольные процедуры; не общий доступ КАУ или органа'))
        u={'login':login,'role':role};credentials.append({'login':login,'password':password,'label':label,'role':role})
        schedule.seed_mandate(c,login,role,function,scope_kind,scope_id,start=beginning,end=end,basis='Синтетическое назначение Part9, не должностное право')
        if role=='kau':
            for owner in ([scope_id] if scope_kind=='organization' else list(owners.values())):
                access.seed_assignment(c,login,role,'organization',owner,end=end,reason='Учебная область контроля')
        return u
    direction=account('КАУ — направление 4','kau','direction4','process','control9')
    plan_chair=account('КК — председатель графика','cc','chair','process','control9')
    plan_comm=account('КК — член комитета графика','cc','committee','process','control9')
    council=[account('Совет — проверяющий '+str(i),'council','council','process','control9') for i in (1,2)]
    gd=account('ГД — контрольные мероприятия','director','gd','organization',owners['А'])
    schedule.seed_mandate(c,gd['login'],'director','gd','organization',owners['Б'],start=beginning,end=end,basis='Вторая учебная область')
    groups={}
    for key,owner in owners.items():
        g={'kau_lead':account('КАУ '+key+' — руководитель проверки','kau','kau_lead','organization',owner)}
        for fn,title in [('chair','председатель'),('secretary','секретарь'),('inspector','проверяющий'),('committee','член комитета')]:
            g[fn]=account('КК '+key+' — '+title,'cc',fn,'organization',owner)
        for fn,u in g.items():
            reviewer=g['committee'] if fn=='chair' else g['chair']
            schedule.seed_conflict(c,u['login'],owner,'clear',reviewer['login'],start=beginning,end=end,reason='Учебная фиксация независимости, не реальная проверка')
        groups[key]=g
    conflict=account('КК — конфликт интересов','cc','inspector','organization',owners['А'])
    schedule.seed_conflict(c,conflict['login'],owners['А'],'declared_conflict',groups['А']['chair']['login'],start=beginning,end=end,reason='Вымышленный конфликт: назначение запрещено')
    future_year=now.year+1
    future=dt.datetime(future_year,3,1,9,tzinfo=dt.timezone.utc)
    while future.weekday()>=5:future+=dt.timedelta(days=1)
    for g in groups.values():schedule.seed_availability(c,g['inspector']['login'],iso(future),iso(future+dt.timedelta(hours=8)),240,'Учебный календарь следующего года')
    schedule.seed_availability(c,conflict['login'],iso(future),iso(future+dt.timedelta(hours=8)),240,'Учебная ёмкость, конфликт её блокирует')
    def step(module,user,path,payload=None,expected=200):
        result=module.get(c,user,path,{}) if payload is None else module.post(c,user,path,payload)
        if result[0]!=expected:raise RuntimeError('Не удалось создать учебный сценарий Part9: '+path+' '+str(result[0])+' '+str(result[1].get('error','')))
        return result[1]
    def action(module,user,kind,r,action_name,**fields):
        path=module.BASE+('/'+kind if kind else '')+'/'+str(r['id'])+'/action'
        return step(module,user,path,{'action':action_name,'version':r['version'],'reason':'Синтетический сценарий Part9, не юридическое действие',**fields})
    # Explicit profile is a source-backed training input, never computed from Part8 priority.
    step(schedule,direction,schedule.BASE+'/profiles',{'org_id':owners['А'],'category':6,'methodology':'S2-v1','source':'Синтетический подтверждённый профиль периодичности','source_version':'TRAINING-P9-1','last_inspection':(now.date()-dt.timedelta(days=730)).isoformat(),'duration_minutes':120,'reason':'Вымышленный пример для проекта графика'},201)
    step(schedule,direction,schedule.BASE+'/profiles',{'org_id':owners['Б'],'category':None,'methodology':'S2-v1','source':'Учебный неполный профиль','source_version':'TRAINING-P9-UNKNOWN','last_inspection':None,'duration_minutes':120,'reason':'Нет подтверждённой категории; ручная сверка'},201)
    plan=step(schedule,direction,schedule.BASE+'/plans',{'year':future_year,'procedure':'camera','reason':'Учебный график на следующий год'},201)
    for row in plan['rows']:
        if row['coverage'] in {'unknown','new'} or row['coverage']=='due' and not row['start']:
            plan=action(schedule,plan_chair,'plans',plan,'resolve_row',row_id=row['id'],disposition='manual_review')
    plan=action(schedule,plan_chair,'plans',plan,'consolidate')
    for voter in council:plan=action(schedule,voter,'plans',plan,'vote',vote='approve')
    plan=action(schedule,council[0],'plans',plan,'approve',protocol='Учебный протокол графика — не решение Совета в действительности')
    cl=step(schedule,direction,schedule.BASE+'/checklists',{'procedure':'camera','title':'Учебный чек-лист договора и сведений','items':[{'id':'q1','norm':'Учебный пункт 1 (не нормативный акт)','question':'Есть подтверждённая карточка?','evidence':'Локальный учебный файл','required':True},{'id':'q2','norm':'Учебный пункт 2 (не нормативный акт)','question':'Подтверждена комплектность?','evidence':'Локальный учебный файл','required':True}],'reason':'Учебная программа'},201)
    cl=action(schedule,plan_comm,'checklists',cl,'vote',vote='approve')
    cl=action(schedule,plan_chair,'checklists',cl,'vote',vote='approve')
    cl=action(schedule,plan_chair,'checklists',cl,'approve',protocol='Учебный протокол чек-листа')
    def evidence(label,body):return {'name':label+'.txt','mime':'text/plain','content_b64':base64.b64encode(body.encode('utf-8')).decode('ascii')}
    analysis={'risks':'Условная проверка рисков, без официальной оценки категории','dynamics':'История ограничена учебным срезом; динамика не вычислена','contracts':'Вымышленная карточка, первичные сведения приложены','forecast':'Недостаточно данных для достоверного прогноза','recommendations':'Проверить комплектность, не считать сигнал нарушением'}
    for idx,(key,owner) in enumerate(owners.items()):
        g=groups[key];when=(now-dt.timedelta(days=5-idx*2)).replace(hour=9,minute=0,second=0,microsecond=0)
        finish=when+dt.timedelta(hours=2);notice_time=when-dt.timedelta(days=14)
        schedule.seed_availability(c,g['inspector']['login'],iso(when),iso(finish),120,'Учебная историческая ёмкость')
        # Local replay of disclosed historical fixture. All typed APIs & evidence are exercised.
        with patch.object(schedule,'now',lambda:iso(notice_time)):
            inspection=step(schedule,g['chair'],schedule.BASE+'/inspections',{'org_id':owner,'procedure':'camera','start':iso(when),'end':iso(finish),'basis':'Учебное внеплановое мероприятие — исторический синтетический сценарий','reason':'Только демонстрационная проверка'},201)
            group=[dict(u,function=fn) for fn,u in g.items()]
            inspection=action(schedule,g['chair'],'inspections',inspection,'assign',group=group)
            inspection=action(schedule,gd,'inspections',inspection,'authorize',order_ref='Учебный приказ '+key+' (не официальный)')
            inspection=action(schedule,g['inspector'],'inspections',inspection,'program',checklist_id=cl['id'],program='Проверить два пункта утверждённого учебного чек-листа')
            inspection=action(schedule,g['secretary'],'inspections',inspection,'notice_prepare',reference='Локальный учебный журнал уведомления '+key,recipient_login=members[key]['login'])
            inspection=action(schedule,g['chair'],'inspections',inspection,'notice_approve')
            for name in ('notice_queue','notice_transmit','notice_deliver'):
                inspection=action(schedule,g['secretary'],'inspections',inspection,name)
        with patch.object(schedule,'now',lambda:iso(when)):
            inspection=action(schedule,g['inspector'],'inspections',inspection,'start')
            answers={}
            for item in ('q1','q2'):
                inspection=action(schedule,g['inspector'],'inspections',inspection,'upload_evidence',item_id=item,**evidence('check-'+item,'Вымышленное доказательство '+key+' '+item))
                ev=inspection['evidence'][-1]
                answers[item]={'state':'confirmed_fact' if key=='А' and item=='q2' else 'confirmed_compliance','reason':'Учебная проверка документа','evidence_ids':[ev['id']]}
            inspection=action(schedule,g['inspector'],'inspections',inspection,'answers',answers=answers)
        with patch.object(schedule,'now',lambda:iso(finish)):
            inspection=action(schedule,g['inspector'],'inspections',inspection,'complete')
        ids=[]
        if key=='А':
            finding=step(findings,g['inspector'],findings.BASE,{'inspection_id':inspection['id'],'norm':{'document':'Учебная норма, не нормативный акт','clause':'2'},'subject_key':'SYNTHETIC-P9-CHECK-Q2','description':'Условная неполнота комплекта; не реальное нарушение','source':{'type':'inspection','id':inspection['id'],'version':inspection['version'],'item_id':'q2'},'deadline':(now.date()+dt.timedelta(days=14)).isoformat(),'measures':['Проверить и представить вымышленный подтверждающий документ'],'reason':'Учебное замечание'},201)
            finding=action(findings,g['inspector'],'',finding,'add_evidence',purpose='observation',**evidence('finding-q2','Вымышленный подтверждённый факт неполноты'))
            finding=action(findings,g['committee'],'',finding,'verify',evidence_ids=[finding['evidence'][0]['id']]);ids=[finding['id']]
        act=step(acts,g['inspector'],acts.BASE,{'inspection_id':inspection['id'],'inspection_version':inspection['version'],'finding_ids':ids,'analysis':analysis,'result':'Учебное замечание и рекомендация по сверке' if ids else 'Учебные пункты проверены, замечания не зарегистрированы','place':'Вымышленная площадка '+key,'reason':'Синтетический акт'},201)
        if key=='А':
            act=action(acts,g['kau_lead'],'',act,'review_kau',outcome='approve',evidence=evidence('review-lead','Синтетическое независимое согласование'))
            act=action(acts,g['chair'],'',act,'chair_approve',evidence=evidence('review-chair','Учебное утверждение без подписи'))
            action(acts,g['secretary'],'',act,'record_delivery',outcome='received',received_date=now.date().isoformat(),evidence=evidence('receipt','Синтетическая запись получения, без реального вручения'))
    return credentials
