"""Isolated synthetic data and environment for the Part 2 launcher.
No external endpoints, persisted credentials, or real member data.
"""
import base64, json, os, pathlib, secrets, sqlite3
from contextlib import closing

MARKER = 'gilds-part02-synthetic-v1'
DB_NAME = 'pilot-part02.sqlite3'


def configure_offline(db, part2=False):
    os.environ['GUILD_DB'] = str(db)
    os.environ['GUILD_PILOT_OFFLINE'] = '1'
    for key in list(os.environ):
        if key.startswith('GUILD_AI_') or key == 'GUILD_TOKEN':
            os.environ.pop(key, None)
    if part2:
        os.environ['GUILD_PART02'] = '1'
    else:
        os.environ.pop('GUILD_PART02', None)


def validate_database(db, part2=False, initializing=False):
    """Never use Part 2 data through the legacy handlers, or vice versa."""
    db = pathlib.Path(db)
    if db.is_symlink():
        raise RuntimeError('Запрещено использовать базу по символической ссылке')
    if not db.exists():
        if part2 and not initializing:
            raise RuntimeError('Сначала создайте отдельную учебную базу части 2')
        return
    if not db.is_file():
        raise RuntimeError('Ожидался файл отдельной учебной базы')
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)) as c:
        has_marker = bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='part2_training'").fetchone())
        is_part2 = has_marker and bool(c.execute('SELECT 1 FROM part2_training WHERE marker=?',(MARKER,)).fetchone())
        if has_marker != part2 or (part2 and not is_part2):
            raise RuntimeError('База не соответствует режиму запуска; выберите отдельный стенд')


def checksum_inn(prefix):
    return prefix+str(sum(int(a)*b for a,b in zip(prefix,[2,4,10,3,5,9,4,6,8])) % 11 % 10)


def checksum_ogrn(prefix):
    return prefix+str(int(prefix)%11%10)


def seed(c):
    """Create two expressly fictitious member profiles and eight distinct logins."""
    import app, portal, member, organization
    c.execute('CREATE TABLE part2_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part2_training VALUES(?)',(MARKER,))
    ids={}
    for index,key,label in [(1,'a','А'),(2,'b','Б')]:
        d={'registry_number':f'DEMO-PART2-{label}', 'inn':checksum_inn(f'00000000{index}'),
           'ogrn':checksum_ogrn(f'00000000000{index}'), 'short_name':f'Учебная организация {label}',
           'subject_type':'organization','kpp':f'00000000{index}','address':f'Вымышленный адрес, участок {label}',
           'region':'Учебный регион','phone':f'+7000000000{index}', 'email':f'example-{key}@training.invalid',
           'director':f'Вымышленный Руководитель {label}','director_position':'Руководитель (учебный)',
           'director_date':'2026-01-01','level_vv':index,'level_odo':index,
           'member_status':'Действующий','member_since':'2026-01-01','member_decision':f'УЧЕБНОЕ-РЕШЕНИЕ-{index}',
           'source':'Вымышленная локальная карточка части 2','external_id':f'DEMO-PART2-{index}',
           'acquired_at':'2026-12-01','verified_at':'2026-12-02','responsible':'АПУ (учебное назначение)',
           'quality':'подтверждено','activities':'Учебный вид деятельности','founders':f'Вымышленный Учредитель {label}'}
        org=organization.seed(c,f'УЧЕБНАЯ ОРГАНИЗАЦИЯ {label}',d);ids[key]=org
        for reg,title,data in [(9,f'Учебная запись НРС {label}',{'organization':org,'nrs_number':f'DEMO-NRS-{index}','specialty':'Учебная специальность'}),
                               (20,f'Учебный взнос {label}',{'organization':org,'period':'2026-12','accrued':str(index*1000),'paid':str(index*800)})]:
            rid=app.create(c,{'registry':reg,'title':title,'source':'Синтетические данные части 2','data':data})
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
                 'content_b64':base64.b64encode(text.encode()).decode(),'visibility':visibility,'reason':'Подготовка синтетического стенда части 2'})
            if status!=200: raise RuntimeError('Не удалось подготовить учебный файл')
            version=out['version']
    return credentials
