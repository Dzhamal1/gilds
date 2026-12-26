"""Малый автономный smoke-тест комплекта сотрудника; без тестов разработчика.

Временная синтетическая БД исчезает после проверки. Пароли не печатаются.
"""
from contextlib import contextmanager
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import sys
import tempfile
import threading
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[1]
# Эти же правила применяет сборщик; source/pilot.py — старый developer entrypoint.
WORKER_ENTRYPOINTS = frozenset({
    'README.md', 'START_WINDOWS.cmd', 'wizard.py', 'source/layout.py',
    'tools/worker_verify.py', 'tools/bootstrap/bootstrap_windows.ps1',
    'tools/bootstrap/bootstrap_dependencies.json',
})
WORKER_REQUIRED = WORKER_ENTRYPOINTS | frozenset({
    'source/config/roles.json', 'source/config/schema.json', 'source/frontend/assets.json',
    'source/core/app.py', 'source/core/portal.py', 'source/core/suite.py', 'source/core/training_picker.py',
    'source/core/launcher_lock.py',
    'source/modules/launchers/part13_launch.py', 'data/reference13/snapshot_manifest.json',
})
DEVELOPER_PATHS = ('tests', 'documents', '.git', 'install.py', 'start.sh', 'source/pilot.py',
                   'tools/verify_install.py', 'tools/build_local_release.py', 'tools/build_worker_package.py',
                   'tools/extended_check.py', 'tools/part15_acceptance.py', 'tools/maintenance')


def is_worker_file(name):
    """Только известные каталоги runtime, никаких БД, журналов или секретов."""
    if not isinstance(name, str):
        return False
    p = PurePosixPath(name)
    if (p.as_posix() != name or p.is_absolute() or not p.parts or '..' in p.parts
            or any(part.startswith('.') or part.endswith(('.', ' ')) or any(ch in part for ch in '\\:*?"<>|')
                   or part.casefold() in {'__pycache__', 'pilot-data', 'backups', 'node_modules', 'tests', 'credentials', 'secrets'}
                   or part.casefold().startswith(('pilot-work', 'test_')) for part in p.parts)):
        return False
    # Старые страницы нужны только историческому режиму разработчика.
    if tuple(x.casefold() for x in p.parts[:3]) == ('source', 'frontend', 'legacy'):
        return False
    if name in WORKER_ENTRYPOINTS:
        return True
    if len(p.parts) >= 3 and p.parts[0] == 'source' and p.parts[1] in {'core', 'modules', 'config', 'frontend'}:
        return p.suffix.lower() in {'.py', '.json', '.js', '.css', '.html', '.txt', '.woff2'}
    return len(p.parts) >= 3 and p.parts[:2] == ('data', 'reference13') and p.suffix.lower() in {'.json', '.pdf'}


def validate_worker_manifest(manifest, root=None):
    if manifest.get('profile') != 'worker':
        raise ValueError('Требуется манифест облегчённого пакета worker')
    files = manifest.get('files')
    if (not isinstance(files, dict) or not WORKER_REQUIRED <= files.keys()
            or not all(is_worker_file(name) for name in files)):
        raise ValueError('Неполный или некорректный состав пакета worker')
    if len({name.casefold() for name in files}) != len(files):
        raise ValueError('В пакете worker повторяются имена Windows')
    if root is not None:
        catalog = json.loads((Path(root) / 'source/frontend/assets.json').read_text(encoding='utf-8'))
        expected = {name.removeprefix('source/frontend/') for name in files
                    if name.startswith('source/frontend/') and name != 'source/frontend/assets.json'}
        if (not isinstance(catalog, dict) or not all(isinstance(v, str) for v in catalog.values())
                or set(catalog.values()) != expected or len(catalog) != len(expected)):
            raise ValueError('Карта ресурсов worker не соответствует поставке')
        for name in (*DEVELOPER_PATHS, 'source/frontend/legacy'):
            path = Path(root) / name
            if path.exists() or path.is_symlink():
                raise ValueError('Распакуйте пакет worker отдельно от комплекта разработчика')


def require(condition, label):
    if not condition:
        raise RuntimeError('Проверка worker не пройдена: ' + label)


@contextmanager
def live_http(wizard, db):
    _, suite, portal = wizard.bind(db, part13=True)
    import training_picker
    server = ThreadingHTTPServer(('127.0.0.1', 0), suite.Handler)
    try:
        training_picker.enable(server, db)
    except BaseException:
        server.server_close()
        raise
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f'http://127.0.0.1:{server.server_port}'
    opener = build_opener(ProxyHandler({}))

    def call(path, token=None, body=None):
        headers = {'Content-Type': 'application/json'}
        if path == '/api/training-role-picker':
            headers.update({'Origin': base, 'X-Guild-Training': '1'})
        if token:
            headers['Authorization'] = 'Bearer ' + token
        req = Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with opener.open(req, timeout=15) as result:
                return result.status, result.read()
        except HTTPError as error:
            with error:
                return error.code, error.read()

    try:
        yield call
    finally:
        server.shutdown()
        worker.join(timeout=10)
        server.server_close()
        portal.SESSIONS.clear()


def smoke():
    sys.path.insert(0, str(ROOT))
    import wizard
    wizard.manifest_check()
    validate_worker_manifest(json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8')), ROOT)
    with tempfile.TemporaryDirectory(prefix='gilds-worker-smoke-') as name:
        work = wizard.prepare(Path(name))
        db, credentials = wizard.init_part13(work)
        roles = {row['label']: row for row in credentials}
        require(len(roles) == len(credentials) and wizard.health(db)['accounts'] == len(credentials), 'учебные аккаунты')
        with live_http(wizard, db) as call:
            def obj(path, token=None, body=None):
                status, raw = call(path, token, body)
                require(status == 200, 'HTTP ' + path)
                return json.loads(raw)

            def normal_login(label):
                row = roles[label]
                token = obj('/api/login', body={'login': row['login'], 'password': row['password']})['token']
                board = obj('/api/suite/dashboard', token)
                require(board['part13'] and board['role_id'] == row['role'], 'роль и режим')
                return token

            # Все зарегистрированные ресурсы современного режима должны быть доступны.
            from core_assets import PART02_ASSETS
            for path in PART02_ASSETS:
                require(call(path)[0] == 200, 'ресурс Part13 ' + path)
            for path in ('/admin-config', '/module/admin-config', '/legacy-portal', '/api/admin-config', '/api/admin-health'):
                require(call(path)[0] == 404, 'исторический маршрут закрыт ' + path)
            require(call('/api/config-report', body={})[0] == 404, 'исторический отчёт закрыт')
            require(call('/api/contracts')[0] == 401, 'анонимный доступ запрещён')
            # Проверка именно штатного пользовательского входа E3, а не только пароля API.
            import app, access, training_picker
            code, html = call('/')
            require(code == 200 and b'data-training-picker="true"' in html, 'учебный экран E3')
            choices = obj(training_picker.PATH)['choices']
            with app.connect() as c:
                expected={(row['label'], role) for row in credentials for role in access.roles_for(c, row['login'])}
            require({(row['label'],row['role']) for row in choices} == expected
                    and len(choices) == len(expected), 'все учебные персоны и роли')
            require(all(set(row)=={'id','label','role','group'} for row in choices), 'без учётных реквизитов')
            by_choice = {(row['label'],row['role']):row['id'] for row in choices}
            def select(label, token=None, role=None):
                role = role or roles[label]['role']
                response = obj(training_picker.PATH, token, {'id':by_choice[label,role]})
                current = response['token']
                board = obj('/api/suite/dashboard', current)
                require(response['role']==role and board['part13'] and board['role_id']==role, 'рабочая учебная роль')
                if token:
                    require(call('/api/suite/dashboard', token)[0]==401, 'отзыв предыдущего сеанса')
                return current
            # Проверяем все зарегистрированные сочетания, каждый переход отзывает предыдущий токен.
            current=None
            for label,role in sorted(expected):
                current=select(label,current,role)
            obj('/api/logout',current,{})
            require(call('/api/suite/dashboard',current)[0]==401,'выход из учебной роли')
            # Обычный парольный вход отдельно сохраняется, но не является путём сотрудника.
            normal = normal_login('Член А')
            obj('/api/logout', normal, {})
            require(call('/api/suite/dashboard',normal)[0]==401,'выход из обычного сеанса')
            member, foreign, president, tech = map(select, ('Член А', 'Член Б', 'Президент', 'УИТ'))
            cards = obj('/api/contracts', member)['items']
            require(bool(cards), 'собственные учебные договоры')
            card = '/api/contracts/' + str(cards[0]['id'])
            require(call(card, member)[0] == 200 and call(card, foreign)[0] == 404, 'область доступа к договору')
            summary = obj('/api/reference13/summary', president)
            require(len(summary['metrics']) == 4 and summary['organizations_total'] == 40, 'открытый справочный снимок')
            require(call('/api/reference13/organizations', tech)[0] == 403, 'ограничение справочника')
            docs = obj('/api/reference13/documents?limit=100', president)['items']
            document = next(row for row in docs if row.get('local_file'))
            path = '/api/reference13/documents/' + document['id'] + '/file'
            code, content = call(path, president)
            require(code == 200 and content.startswith(b'%PDF') and call(path, tech)[0] == 404, 'PDF и права доступа')
            switched = select('Член Б', member)
            require(call(card, switched)[0] == 404 and call(card, member)[0] == 401, 'смена области и отзыв старого токена')
            obj('/api/logout', switched, {})
            require(call('/api/suite/dashboard', switched)[0] == 401, 'завершение сеанса')
            print('WORKER_ROLE_PICKER_OK:', len(choices), 'сочетаний; вход, смена, отзыв и выход')
        before = hashlib.sha256(db.read_bytes()).digest()
        restored = wizard.restore_training_check(work, db, part13=True)
        require(restored != db and wizard.health(restored) == wizard.health(db), 'отдельное восстановление')
        require(hashlib.sha256(db.read_bytes()).digest() == before, 'неизменность исходной БД')
        # Проверяем не только целостность SQLite, но и фактический вход после восстановления.
        with live_http(wizard, restored) as call:
            code, raw = call(training_picker.PATH)
            require(code==200,'восстановленный список учебных ролей')
            choice = next(row for row in json.loads(raw)['choices'] if row['label']=='Член А' and row['role']==roles['Член А']['role'])
            code, raw = call(training_picker.PATH, body={'id':choice['id']})
            require(code == 200 and call(card, json.loads(raw)['token'])[0] == 200, 'восстановленный учебный доступ')
    print('WORKER_SMOKE_OK: временный Part13, HTTP, права, PDF, вход/выход, SQLite и восстановление')


if __name__ == '__main__':
    try:
        smoke()
    except Exception as exc:
        print('Проверка пакета worker остановлена:', str(exc), file=sys.stderr)
        raise SystemExit(1)
