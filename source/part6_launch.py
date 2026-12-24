"""Part 6 isolated synthetic documents and business tasks from validated workflows."""
import base64
import datetime as dt
import os
import secrets
import part2_launch, part5_launch

DB_NAME='pilot-part06.sqlite3'
MARKER=part2_launch.PART6_MARKER


def seed(c):
    import documents6, tasks6, access, portal
    c.execute('CREATE TABLE part6_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part6_training VALUES(?)',(MARKER,))
    old=os.environ.pop('GUILD_PART06',None)
    try:
        credentials=part5_launch.seed(c,part6=True)
    finally:
        if old is not None:os.environ['GUILD_PART06']=old
    def actor(label,role=None):
        x=next(x for x in credentials if x['label']==label)
        return {'login':x['login'],'role':role or x['role']}
    member_a=actor('Член А');member_b=actor('Член Б')
    registrar=actor('АПУ А');executor=actor('АПУ А / КАУ Б','apu')
    approver=actor('АПУ А — второй проверяющий')
    org_a,org_b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(m['login'],)).fetchone()[0] for m in (member_a,member_b))
    today=dt.datetime.now(dt.timezone.utc).date()
    def day(delta):return (today+dt.timedelta(days=delta)).isoformat()
    def step(module,user,path,data,expected=200):
        code,out=module.post(c,user,path,data)
        if code!=expected:raise RuntimeError('Не удалось создать учебный сценарий части 6: '+str(out.get('error',code)))
        return out
    def create(member,org,title,deadline):
        return step(documents6,member,'/api/documents6',
                    {'kind':'incoming','template':'appeal','service':'apu','title':title,
                     'body':'Вымышленное учебное обращение. Реальных сведений нет.',
                     'deadline':deadline,'links':[{'registry':1,'entry_id':org}]},201)
    def action(user,doc,action,**kw):
        return step(documents6,user,f"/api/documents6/{doc['id']}/action",
                    {'action':action,'version':doc['version'],'reason':'Учебное действие части 6',**kw})
    def route(doc,deadline):
        doc=action(registrar,doc,'register')
        doc=action(registrar,doc,'resolve',executor=executor,coexecutors=[],reviewers=[registrar],
                   approver=approver,controller=approver,deadline=deadline,resolution='Учебная резолюция')
        return action(executor,doc,'receive')
    title_a='Учебное обращение А — в работе'
    doc=create(member_a,org_a,title_a,day(3))
    doc=step(documents6,member_a,f"/api/documents6/{doc['id']}/files",
             {'version':doc['version'],'name':'учебное-обращение.txt','mime':'text/plain','visibility':'member',
              'content_b64':base64.b64encode('Только вымышленные сведения'.encode()).decode(),'reason':'Учебный оригинал'})
    doc=route(doc,day(3))
    def task(desc,deadline):
        return step(tasks6,registrar,'/api/tasks6',
                    {'doc_id':doc['id'],'executor':executor,'coexecutors':[],'controller':approver,
                     'deadline':deadline,'description':desc,'reason':'Учебное поручение по документу'},201)
    task('Учебное поручение А — просрочено',day(-1))
    task2=task('Учебное поручение А — отчёт на проверке',day(3))
    def task_action(task,action,**kw):
        return step(tasks6,executor,f"/api/tasks6/{task['id']}/action",
                    {'action':action,'version':task['version'],'reason':'Учебное действие по поручению',**kw})
    task2=task_action(task2,'accept');task2=task_action(task2,'start')
    task_action(task2,'report',report='Учебный отчёт',evidence='Учебное доказательство')
    create(member_b,org_b,'Учебное обращение Б — новое',day(7))
    second=create(member_a,org_a,'Учебное обращение А — ответ подготовлен',day(7))
    second=route(second,day(7))
    second=action(executor,second,'revise',title=second['title'],body='Вымышленный проект учебного ответа')
    second=action(executor,second,'submit')
    second=action(registrar,second,'review')
    second=action(approver,second,'approve')
    # Separate technical-only fixture. Root roles can only be seeded here,
    # never granted by the ordinary UI. No linked business subject or content.
    tech_issuer=actor('УИТ')
    login='training-uit-tech-'+secrets.token_hex(4)
    password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
    c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,'uit',salt,portal.digest(password,salt)))
    c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,'Учебный УИТ 2','УИТ'))
    access.seed_assignment(c,login,'uit','global',None,end=access.future(3650),reason='Начальная учебная техническая конфигурация')
    credentials.append({'role':'uit','label':'УИТ — второй технический сотрудник','login':login,'password':password})
    tech_executor={'login':login,'role':'uit'}
    tech=step(documents6,tech_issuer,'/api/documents6',
              {'kind':'internal','template':'technical','service':'uit','title':'Учебный технический документ',
               'body':'Технический контур; деловые сведения не используются.','deadline':day(7),'links':[]},201)
    tech=action(tech_issuer,tech,'register')
    step(tasks6,tech_issuer,'/api/tasks6',
         {'doc_id':tech['id'],'executor':tech_executor,'coexecutors':[],'controller':tech_issuer,
          'deadline':day(7),'description':'Учебное техническое поручение','reason':'Учебная техническая проверка'},201)
    return credentials
