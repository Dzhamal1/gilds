"""Явный вход по учебной персоне; не является обычной аутентификацией.

Разрешён только запущенному мастером стенду Part13 и только для точных
комбинаций аккаунт+роль, зарегистрированных при генерации синтетической БД.
Не выдаём пароль и не изменяем назначения; токен проверяет штатный access.
"""
from pathlib import Path
import os, re, secrets, sqlite3, time
from contextlib import closing

import app, access, portal, core_http

PATH = '/api/training-role-picker'
SCHEMA = 'part13-personas-v1'


def seed(c, credentials):
    """Создаётся один раз как часть общей транзакции нового стенда."""
    c.execute('CREATE TABLE training_picker_meta(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO training_picker_meta VALUES(?)', (SCHEMA,))
    c.execute('''CREATE TABLE training_picker_people(
        id TEXT PRIMARY KEY NOT NULL,
        login TEXT NOT NULL REFERENCES accounts(login),
        role TEXT NOT NULL, label TEXT NOT NULL,
        UNIQUE(login, role))''')
    for actor in credentials:
        roles = access.roles_for(c, actor['login'])
        if actor['role'] not in roles:
            raise RuntimeError('Не действует исходная учебная роль')
        for role in roles:
            c.execute('INSERT INTO training_picker_people VALUES(?,?,?,?)',
                      (secrets.token_hex(16), actor['login'], role, actor['label']))
    if not c.execute('SELECT 1 FROM training_picker_people LIMIT 1').fetchone():
        raise RuntimeError('Список учебных персон пуст')
    # В процессе работы список не меняется даже через административную форму.
    for table in ('training_picker_meta', 'training_picker_people'):
        for method in ('INSERT','UPDATE','DELETE'):
            c.execute(f'''CREATE TRIGGER {table}_{method.lower()}_immutable
                BEFORE {method} ON {table} BEGIN
                SELECT RAISE(ABORT,'Список учебных персон неизменяем'); END''')


def marker_valid(c):
    try:
        # Не принимаем соседний режим или ложную таблицу на произвольной БД.
        markers={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'part[0-9]*_training'")}
        return (markers == {'part13_training'}
                and [r[0] for r in c.execute('SELECT marker FROM part13_training LIMIT 2')] == ['gilds-part13-synthetic-v1']
                and [r[0] for r in c.execute('SELECT marker FROM training_picker_meta LIMIT 2')] == [SCHEMA]
                and c.execute('SELECT id,login,role,label FROM training_picker_people LIMIT 1').fetchone() is not None
                and {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND (tbl_name='training_picker_meta' OR tbl_name='training_picker_people')")}
                  == {f'{table}_{method}_immutable' for table in ('training_picker_meta','training_picker_people') for method in ('insert','update','delete')})
    except sqlite3.Error:
        return False


def database_ready(db):
    """Не создаёт, не мигрирует и не изменяет существующую БД."""
    if Path(db).is_symlink() or Path(db).parent.is_symlink() or not Path(db).is_file():
        return False
    try:
        with closing(sqlite3.connect(Path(db).resolve().as_uri()+'?mode=ro', uri=True)) as c:
            return marker_valid(c)
    except sqlite3.Error:
        return False


def enable(server, db):
    """Вызывается только wizard.serve после штатной проверки маркера."""
    if (server.server_address[0] != '127.0.0.1' or Path(db).resolve() != Path(app.DB).resolve()
            or os.environ.get('GUILD_PART13') != '1' or os.environ.get('GUILD_PILOT_OFFLINE') != '1'
            or not database_ready(db)):
        raise RuntimeError('Учебный выбор ролей возможен только на новом локальном стенде части 13')
    server.training_picker_db = Path(db).resolve()


def enabled(handler):
    return (getattr(handler.server, 'training_picker_db', None) == Path(app.DB).resolve()
            and handler.server.server_address[0] == '127.0.0.1'
            and handler.client_address[0] == '127.0.0.1'
            and os.environ.get('GUILD_PART13') == '1'
            and os.environ.get('GUILD_PILOT_OFFLINE') == '1'
            and database_ready(app.DB))


def same_origin(handler, method, *, page=False):
    """Проверка точного Host, Origin и заголовка, запрещённого для простых CSRF."""
    host = '127.0.0.1:' + str(handler.server.server_port)
    origin = 'http://' + host
    if handler.headers.get_all('Host',[]) != [host]:
        return False
    origins=handler.headers.get_all('Origin',[])
    if origins and origins != [origin] or method == 'POST' and origins != [origin]:
        return False
    if page:
        return True
    site=handler.headers.get_all('Sec-Fetch-Site',[])
    if site and site != ['same-origin']:
        return False
    if handler.headers.get_all('X-Guild-Training',[]) != ['1']:
        return False
    return method != 'POST' or handler.headers.get_all('Content-Type',[]) == ['application/json']


def choices(c):
    """Отображаем только действующие роли из исходного списка персон."""
    rows=c.execute('SELECT id,login,role,label FROM training_picker_people ORDER BY label,role,id')
    available={}
    output=[]
    for row in rows:
        login=row['login']
        if login not in available:
            available[login]=set(access.roles_for(c, login))
        if row['role'] in available[login]:
            output.append({'id':row['id'], 'label':row['label'], 'role':row['role'],
                           'group':portal.ROLES[row['role']]['name']})
    return sorted(output,key=lambda x:(x['group'],x['label'],x['id']))


def issue(c, body, old_token):
    if (not isinstance(body,dict) or set(body)!={'id'} or not isinstance(body['id'],str)):
        return 400, {'error':'Выберите учебную персону'}
    if not re.fullmatch(r'[0-9a-f]{32}',body['id']):
        return 404, {'error':'Учебная персона недоступна'}
    row=c.execute('SELECT login,role,label FROM training_picker_people WHERE id=?',(body['id'],)).fetchone()
    if not row or row['role'] not in access.roles_for(c,row['login']):
        return 404, {'error':'Учебная персона недоступна'}
    # BEGIN IMMEDIATE taken by HTTP caller; same lock order as access.switch.
    # Identity validates expiry and revocation without changing the prior scope.
    if old_token and not access.identity(c,old_token):
        return 401, {'error':'Сеанс завершён'}
    token=secrets.token_urlsafe(32)
    with portal.LOCK:
        now=time.monotonic()
        old=portal.SESSIONS.get(old_token)
        if old_token and (not old or old[1]<=now):
            return 401, {'error':'Сеанс завершён'}
        actor={'login':old[0],'role':old[2]} if old else {'login':row['login'],'role':row['role']}
        access.audit(c,actor,'training_switch' if old else 'training_login',row['login'],
                     'ok','Учебный выбор персоны: '+row['role'])
        c.execute('INSERT INTO access_log(login,action) VALUES(?,?)',
                  (row['login'],'training_login:'+row['role']))
        c.commit()
        for key,session in list(portal.SESSIONS.items()):
            if session[1]<=now:portal.SESSIONS.pop(key,None)
        if old_token:portal.SESSIONS.pop(old_token,None)
        portal.SESSIONS[token]=(row['login'],old[1] if old else now+3600,row['role'])
    return 200, {'token':token,'role':row['role'],'label':row['label']}


def dispatch(handler, method):
    if not enabled(handler):
        return handler.send(404,{'error':'Учебный выбор ролей недоступен'})
    if handler.path!=PATH or not same_origin(handler,method):
        return handler.send(403,{'error':'Только локальный учебный запрос'})
    try:
        if method=='GET':
            with app.connect() as c:
                if not marker_valid(c):return handler.send(404,{'error':'Учебный стенд недоступен'})
                out=choices(c)
            return handler.send(200,{'choices':out})
        if method!='POST':
            return handler.send(405,{'error':'Метод недоступен'})
        authorization=handler.headers.get_all('Authorization',[])
        old=handler.bearer()
        if len(authorization)>1 or authorization and not old:
            return handler.send(401,{'error':'Сеанс завершён'})
        body=core_http.read_json_body(handler,8192)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not marker_valid(c):return handler.send(404,{'error':'Учебный стенд недоступен'})
            result=issue(c,body,old)
        return handler.send(*result)
    except (ValueError,TypeError,KeyError,sqlite3.IntegrityError):
        return handler.send(400,{'error':'Некорректный учебный запрос'})
    except Exception as exc:
        return core_http.send_failure(handler,exc)
