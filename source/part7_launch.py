"""Part 7 isolated membership fixture, only synthetic cases and explicit assignments."""
import base64,datetime as dt,secrets
import part2_launch,part6_launch

DB_NAME='pilot-part07.sqlite3'
MARKER=part2_launch.PART7_MARKER

def seed_prior(c):
    """Called in the unpublished temporary DB with mode7 disabled."""
    credentials=part6_launch.seed(c)
    # This marker was created solely by the immediately preceding synthetic seed.
    if c.execute('SELECT marker FROM part6_training').fetchall()[0][0]!=part2_launch.PART6_MARKER:
        raise RuntimeError('Неожиданная метка учебной основы')
    c.execute('DROP TABLE part6_training')
    c.execute('CREATE TABLE part7_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part7_training VALUES(?)',(MARKER,))
    return credentials

def seed(c,credentials):
    import membership7,membership7_access as policy,selfcontrol7,access,portal,authority_r
    policy.seed_existing(c)
    def actor(label):
        x=next(x for x in credentials if x['label']==label)
        return {'login':x['login'],'role':x['role']}
    def account(role,label,department):
        login='training-'+role+'-'+secrets.token_hex(4);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
        c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,department))
        credentials.append({'role':role,'label':label,'login':login,'password':password})
        return {'login':login,'role':role}
    a=account('applicant','Кандидат А','Учебный кандидат');b=account('applicant','Кандидат Б','Учебный кандидат')
    kk=account('cc','КК — проверка членства','КК');finance=account('accountant','Бухгалтер — подтверждение платежей','Бухгалтерия');council=account('council','Совет — учебное решение','Совет')
    secretary=account('council_secretary','Секретарь Совета','Совет');deputy=account('deputy_council','Заместитель председателя Совета','Совет');director=account('director','Генеральный директор — дела членства','Исполнительный орган')
    registrar=actor('АПУ А');uit=actor('УИТ')
    until=access.future(3650)
    # The fixture records named synthetic procedural appointments independently
    # of each case assignment. These privileges never come from an ACL grant.
    for who,procedure in [(kk,'membership_expertise'),(finance,'membership_finance'),(council,'membership_council'),(secretary,'membership_council_secretary'),(deputy,'membership_deputy_review'),(director,'membership_director'),(actor('Президент'),'membership_president'),(uit,'membership_registry_apply'),(registrar,'membership_register'),(actor('АПУ Б'),'membership_register')]:
        authority_r.seed(c,who['login'],who['role'],procedure,'process','membership',end=until,basis='Учебное подтверждённое назначение на специализированный процесс членства')
    for who in (a,b):policy.seed_applicant(c,who['login'],end=until)
    policy.seed_intake(c,registrar['login'],end=until)
    today=dt.datetime.now(dt.timezone.utc).date()
    def day(delta):return (today+dt.timedelta(days=delta)).isoformat()
    def step(module,user,path,payload,expected=200):
        code,out=module.post(c,user,path,payload)
        if code!=expected:raise RuntimeError('Не удалось создать учебный сценарий части 7: '+str(out.get('error',code)))
        return out
    def create(who,index,title):
        return step(membership7,who,membership7.BASE,{'kind':'accept','title':title,'inn':part2_launch.checksum_inn(f'00000000{index}'),'ogrn':part2_launch.checksum_ogrn(f'00000000000{index}'),'subject_type':'organization','representative':'Вымышленный учебный представитель','levels':{'level_vv':1,'level_odo':None},'reason':'Учебное заявление без реальных данных'},201)
    case=create(a,3,'Учебный кандидат А — неполный пакет');path=f'{membership7.BASE}/{case["id"]}'
    case=step(membership7,a,path+'/files',{'version':case['version'],'requirement_id':'application','name':'учебное-заявление.txt','mime':'text/plain','content_b64':base64.b64encode('Вымышленное учебное заявление'.encode()).decode(),'reason':'Учебный оригинал','visibility':'applicant'})
    case=step(membership7,a,path+'/action',{'action':'submit','version':case['version'],'reason':'Передать учебный неполный пакет'})
    code,internal=membership7.get(c,registrar,path,{})
    if code!=200:raise RuntimeError('Учебная заявка не доступна приёмной АПУ')
    case=step(membership7,registrar,path+'/action',{'action':'register','version':internal['version'],'reason':'Учебная регистрация неполного пакета','deadline':day(7)})
    for who in (kk,finance,council,uit,secretary,deputy,director):policy.seed_case_assignment(c,case['id'],who['login'],who['role'],end=until,reason='Начальное учебное назначение на дело')
    create(b,4,'Учебный кандидат Б — черновик')
    for label in ('Член А','Член Б'):
        member=actor(label);org=c.execute('SELECT organization FROM member_accounts WHERE login=?',(member['login'],)).fetchone()[0]
        draft=step(selfcontrol7,member,selfcontrol7.BASE,{'org_id':org,'period_start':day(-30),'period_end':day(-1),'deadline':day(7),'template_version':selfcontrol7.CURRENT},201)
        if label=='Член А':
            target=f'{selfcontrol7.BASE}/{draft["id"]}/action'
            answers={q['id']:{'answer':'unknown','reason':'Учебные сведения требуют проверки','evidence_ids':[]} for q in draft['questions']}
            draft=step(selfcontrol7,member,target,{'action':'save','version':draft['version'],'reason':'Учебные ответы','answers':answers})
            step(selfcontrol7,member,target,{'action':'submit','version':draft['version'],'reason':'Учебная подача на проверку'})
    return credentials
