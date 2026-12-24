"""Part 8 synthetic portfolio, risk and import scenarios, no external services."""
import base64,datetime as dt,json,secrets
import part2_launch,part7_launch
DB_NAME='pilot-part08.sqlite3'
MARKER=part2_launch.PART8_MARKER

def replace_marker(c):
    if [r[0] for r in c.execute('SELECT marker FROM part7_training')]!=[part2_launch.PART7_MARKER]:raise RuntimeError('Неожиданная метка учебной основы')
    c.execute('DROP TABLE part7_training')
    c.execute('CREATE TABLE part8_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part8_training VALUES(?)',(MARKER,))

def seed(c,credentials):
    import access,portal,contracts,portfolio8,risks8,import8,authority_r
    def actor(label):
        x=next(x for x in credentials if x['label']==label)
        return {'login':x['login'],'role':x['role']}
    def account(label,org,approve=False):
        login='training-kau-'+secrets.token_hex(4);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,'kau',salt,portal.digest(password,salt)))
        c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,'КАУ'))
        access.seed_assignment(c,login,'kau','organization',org,approve=approve,end=access.future(3650),reason='Начальное учебное назначение части 8')
        credentials.append({'role':'kau','label':label,'login':login,'password':password})
        return {'login':login,'role':'kau'}
    a,b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(actor(x)['login'],)).fetchone()[0] for x in ('Член А','Член Б'))
    monitor,chief,foreign,president,uit=(actor(x) for x in ('КАУ А','КАУ А — второй проверяющий','КАУ Б','Президент','УИТ'))
    lead=account('КАУ А — ведущий специалист',a);foreign_chief=account('КАУ Б — второй проверяющий',b,True)
    for actor8,org8 in [(lead,a),(foreign_chief,b)]:
        for procedure in ('tasks_issue','regulated_execute'):
            authority_r.seed(c,actor8['login'],'kau',procedure,'organization',org8,end=access.future(3650),basis='Учебная компетенция по назначенной области КАУ, Epic R')
        if actor8==foreign_chief:authority_r.seed(c,actor8['login'],'kau','documents_approve','organization',org8,end=access.future(3650),basis='Учебное независимое согласование КАУ, Epic R')
    def entry(key):return c.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')=?",(key,)).fetchone()[0]
    c1,c2,c3,c4,o1=(entry(key) for key in ('PART3-DEMO-C1','PART3-DEMO-C2','PART3-DEMO-C3','PART5-DEMO-C4','PART3-DEMO-O1'))
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    def step(module,user,path,payload=None,expected=200):
        code,out=(module.get(c,user,path,{}) if payload is None else module.post(c,user,path,payload))[:2]
        if code!=expected:raise RuntimeError('Не удалось создать учебный сценарий части 8: '+str(out.get('error',code)))
        return out
    # Keep canonical history and independent approval even for the educational due-date fixture.
    raw=contracts.raw(c,c4,4);path=f'/api/contracts/{c4}'
    step(contracts,monitor,path+'/changes',{'version':raw['version'],'kind':'status','changes':{'execution_status':'исполняется'},'reason':'Учебное подтверждение текущего исполнения'})
    req=c.execute("SELECT id FROM co_requests WHERE entry_id=? AND kind='status' AND state='pending' ORDER BY id DESC LIMIT 1",(c4,)).fetchone()[0]
    raw=contracts.raw(c,c4,4)
    step(contracts,chief,path+f'/changes/{req}/review',{'version':raw['version'],'action':'confirm','reason':'Учебная независимая проверка состояния'})
    def proof(value,key):return {'value':value,'quality':'confirmed','source':'Вымышленный источник части 8','external_id':key,'observed_at':today,'evidence':'Только учебное подтверждение, не реальный факт'}
    def propose(who,reviewer,path,kind,changes):
        card=step(portfolio8,who,path)
        req=step(portfolio8,who,path+'/propose',{'version':card['version'],'base_version':card['base_version'],'kind':kind,'changes':changes,'reason':'Учебное предложение'},201)
        card=step(portfolio8,reviewer,path)
        return step(portfolio8,reviewer,path+f'/requests/{req["id"]}/review',{'version':card['version'],'base_version':card['base_version'],'action':'confirm','reason':'Учебная независимая проверка'})
    for id,num,volume in ((c1,'Учебная закупка 1','100.125'),(c2,'Учебная закупка 2','101.250')):
        propose(monitor,chief,f'{portfolio8.BASE}/contracts/{id}','facts',{'procurement_number':proof(num,'P8-PROC-'+str(id)),'volume':proof({'amount':volume,'unit':'м³'},'P8-VOLUME-'+str(id))})
    propose(monitor,chief,f'{portfolio8.BASE}/contracts/{c2}','repeat',{'previous_id':c1,'source':'Вымышленный источник части 8','external_id':'P8-REPEAT-A','observed_at':today,'evidence':'Учебное сопоставление закупок'})
    propose(monitor,chief,f'{portfolio8.BASE}/objects/{o1}','checklist',{'template_version':1,'items':{'psd':{'state':'available','source':'Вымышленный источник части 8','external_id':'P8-PSD','observed_at':today,'evidence':'Учебный пакет ПСД'},'ppr':{'state':'missing','source':'Вымышленный источник части 8','external_id':'P8-PPR','observed_at':today,'evidence':'Учебная сверка комплектности'}}})
    # Synthetic unrelated B risk for a meaningful negative access test.
    propose(foreign,foreign_chief,f'{portfolio8.BASE}/contracts/{c3}','facts',{'rnp':proof(True,'P8-RNP-B')})
    def assignment(id,fn,who):return step(risks8,president,risks8.BASE+'/assignments',{'action':'grant','contract_id':id,'function':fn,'login':who['login'],'starts_at':access.now(),'expires_at':access.future(3650),'reason':'Учебное назначение функции КАУ'},201)
    for fn,who in (('monitor',monitor),('lead',lead),('chief',chief)):assignment(c4,fn,who)
    for fn,who in (('monitor',foreign),('chief',foreign_chief)):assignment(c3,fn,who)
    def rule(key,kind,threshold):
        draft=step(risks8,chief,risks8.BASE+'/rules',{'action':'propose','key':key,'kind':kind,'threshold':threshold,'reason':'Только учебное правило, не нормативный порог'},201)
        return step(risks8,president,risks8.BASE+'/rules',{'action':'approve','id':draft['id'],'version':draft['version'],'reason':'Учебное независимое утверждение'})
    rule('deadline','deadline','7');rnp=rule('rnp','rnp','1')
    obs=step(risks8,foreign,risks8.BASE,{'contract_id':c3,'contract_version':contracts.raw(c,c3,4)['version'],'rule_id':rnp['id'],'reason':'Вымышленный учебный сигнал Б'},201)
    if obs['observation']['classification']!='signal':raise RuntimeError('Не получен отдельный учебный сигнал Б')
    # UIT stages only. No business approval and no direct canonical update.
    data=json.loads(c.execute('SELECT data FROM entries WHERE id=?',(a,)).fetchone()[0]);csv='organization_inn,external_id,price\n'+data['inn']+',PART3-DEMO-C1,1100.00\n'
    step(import8,uit,import8.BASE+'/upload',{'organization':a,'source':'Учебный источник','observed_at':today,'coverage':'Одна вымышленная запись организации А','name':'учебная-сверка.csv','format':'csv','content_b64':base64.b64encode(csv.encode()).decode()},201)
    return credentials
