"""Isolated synthetic data and environment for the Part 2 launcher.
No external endpoints, persisted credentials, or real member data.
"""
import base64, json, os, pathlib, secrets, sqlite3, re
from contextlib import closing

MARKER = 'gilds-part02-synthetic-v1'
PART7_MARKER = 'gilds-part07-synthetic-v1'
PART8_MARKER = 'gilds-part08-synthetic-v1'
PART6_MARKER = 'gilds-part06-synthetic-v1'
PART5_MARKER = 'gilds-part05-synthetic-v1'
PART4_MARKER = 'gilds-part04-synthetic-v1'
PART3_MARKER = 'gilds-part03-synthetic-v1'
DB_NAME = 'pilot-part02.sqlite3'


PART9_MARKER = 'gilds-part09-synthetic-v1'
PART10_MARKER = 'gilds-part10-synthetic-v1'
PART12_MARKER = 'gilds-part12-synthetic-v1'
PART13_MARKER = 'gilds-part13-synthetic-v1'
PART11_MARKER = 'gilds-part11-synthetic-v1'
_MODE_MARKERS={2:MARKER,3:PART3_MARKER,4:PART4_MARKER,5:PART5_MARKER,6:PART6_MARKER,7:PART7_MARKER,8:PART8_MARKER,9:PART9_MARKER,10:PART10_MARKER,11:PART11_MARKER,12:PART12_MARKER,13:PART13_MARKER}

def mode_number(part2=False,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
    return max((n for n,selected in zip(_MODE_MARKERS,(part2,part3,part4,part5,part6,part7,part8,part9,part10,part11,part12,part13)) if selected), default=0)

def configure_offline(db,part2=False,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
    os.environ['GUILD_DB']=str(db);os.environ['GUILD_PILOT_OFFLINE']='1'
    for key in list(os.environ):
        if key.startswith('GUILD_AI_') or key=='GUILD_TOKEN':os.environ.pop(key,None)
    selected=mode_number(part2,part3,part4,part5,part6,part7,part8,part9,part11,part10,part12,part13)
    for n in range(2,14):
        key=f'GUILD_PART{n:02}'
        if n in _MODE_MARKERS and n<=selected and not (n==10 and selected==11):os.environ[key]='1'
        else:os.environ.pop(key,None)

def validate_database(db,part2=False,initializing=False,part3=False,part4=False,part5=False,part6=False,part7=False,part8=False,part9=False,part11=False,part10=False,part12=False,part13=False):
    """Exclusive fixed marker; even an old-mode restore cannot open future parts."""
    selected=mode_number(part2,part3,part4,part5,part6,part7,part8,part9,part11,part10,part12,part13)
    db=pathlib.Path(db)
    if db.is_symlink():raise RuntimeError('Запрещено использовать базу по символической ссылке')
    if not db.exists():
        if selected and not initializing:raise RuntimeError('Сначала создайте отдельную учебную базу выбранной части')
        return
    if not db.is_file():raise RuntimeError('Ожидался файл отдельной учебной базы')
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        markers={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'part[0-9]*_training'") if re.fullmatch(r'part[0-9]+_training',r[0])}
        expected={f'part{selected}_training'} if selected else set()
        if markers!=expected:raise RuntimeError('База не соответствует режиму запуска; выберите отдельный стенд')
        if expected:
            table=next(iter(expected));marker=_MODE_MARKERS[selected]
            if c.execute(f'SELECT marker FROM {table} LIMIT 2').fetchall()!=[(marker,)]:raise RuntimeError('Неверная метка учебной базы')


def checksum_inn(prefix):
    return prefix+str(sum(int(a)*b for a,b in zip(prefix,[2,4,10,3,5,9,4,6,8])) % 11 % 10)


def checksum_ogrn(prefix):
    return prefix+str(int(prefix)%11%10)


def seed(c, part3=False):
    """Create two expressly fictitious member profiles and eight distinct logins."""
    import app, portal, member, organization
    phase=3 if part3 else 2
    if not part3:
        c.execute('CREATE TABLE part2_training(marker TEXT PRIMARY KEY NOT NULL)')
        c.execute('INSERT INTO part2_training VALUES(?)',(MARKER,))
    ids={}
    for index,key,label in [(1,'a','А'),(2,'b','Б')]:
        d={'registry_number':f'DEMO-PART{phase}-{label}', 'inn':checksum_inn(f'00000000{index}'),
           'ogrn':checksum_ogrn(f'00000000000{index}'), 'short_name':f'Учебная организация {label}',
           'subject_type':'organization','kpp':f'00000000{index}','address':f'Вымышленный адрес, участок {label}',
           'region':'Учебный регион','phone':f'+7000000000{index}', 'email':f'example-{key}@training.invalid',
           'director':f'Вымышленный Руководитель {label}','director_position':'Руководитель (учебный)',
           'director_date':'2026-01-01','level_vv':index,'level_odo':index,
           'member_status':'Действующий','member_since':'2026-01-01','member_decision':f'УЧЕБНОЕ-РЕШЕНИЕ-{index}',
           'source':f'Вымышленная локальная карточка части {phase}','external_id':f'DEMO-PART{phase}-{index}',
           'acquired_at':'2026-12-01','verified_at':'2026-12-02','responsible':'АПУ (учебное назначение)',
           'quality':'подтверждено','activities':'Учебный вид деятельности','founders':f'Вымышленный Учредитель {label}'}
        org=organization.seed(c,f'УЧЕБНАЯ ОРГАНИЗАЦИЯ {label}',d);ids[key]=org
        for reg,title,data in [(9,f'Учебная запись НРС {label}',{'organization':org,'nrs_number':f'DEMO-NRS-{index}','specialty':'Учебная специальность'}),
                               (20,f'Учебный взнос {label}',{'organization':org,'period':'2026-12','accrued':str(index*1000),'paid':str(index*800)})]:
            rid=app.create(c,{'registry':reg,'title':title,'source':f'Синтетические данные части {phase}','data':data})
            row=c.execute('SELECT data FROM entries WHERE id=?',(rid,)).fetchone()
            payload=json.loads(row['data']);payload.update({'quality':'подтверждено','verified_at':'2026-12-02'})
            c.execute("UPDATE entries SET data=?,status='Подтверждено' WHERE id=?",(json.dumps(payload,ensure_ascii=False),rid))
    credentials=[]
    apu={}
    for role,key,label in [('president',None,'Президент'),('uit',None,'УИТ'),('apu','a','АПУ А'),('apu','b','АПУ Б'),('kau','a','КАУ А'),('kau','b','КАУ Б'),('member','a','Член А'),('member','b','Член Б')]:
        login=f'training-{role}'+(f'-{key}' if key else '')+'-'+secrets.token_hex(4)
        password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
        c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
        if key:
            if role=='member': member.bind(c,login,ids[key],True)
            organization.grant_scope(c,login,ids[key])
            if role=='apu': apu[key]=login
        credentials.append({'role':role,'label':label,'login':login,'password':password})
    for key,label in [('a','А'),('b','Б')]:
        org=ids[key]
        version=1
        for visibility in ('member','internal'):
            text=f'ВЫМЫШЛЕННЫЙ УЧЕБНЫЙ ДОКУМЕНТ {label}, {visibility}. Никаких реальных сведений.'
            status,out=organization.post(c,{'login':apu[key],'role':'apu'},f'/api/organizations/{org}/files',
                {'version':version,'name':f'training-{key}-{visibility}.txt','mime':'text/plain',
                 'content_b64':base64.b64encode(text.encode()).decode(),'visibility':visibility,'reason':f'Подготовка синтетического стенда части {phase}'})
            if status!=200: raise RuntimeError('Не удалось подготовить учебный файл')
            version=out['version']
    return credentials
