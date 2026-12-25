"""Регрессии ядра. Только временные синтетические базы и локальный HTTP."""
import contextlib
import io
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import access
import app
import portal


class TemporaryDatabase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        old = app.DB
        app.DB = Path(temp.name) / 'synthetic.sqlite3'
        self.addCleanup(setattr, app, 'DB', old)
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for name in list(os.environ):
            if name.startswith('GUILD_PART'):
                os.environ.pop(name)
        self.addCleanup(portal.SESSIONS.clear)


class SessionBoundaryTests(TemporaryDatabase):
    def setUp(self):
        super().setUp()
        portal.init()
        self.password = 'synthetic-original-password'
        portal.add_user('learner', 'apu', self.password)

    def start_http(self):
        http = ThreadingHTTPServer(('127.0.0.1', 0), portal.Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        return 'http://127.0.0.1:' + str(http.server_port)

    def request(self, base, path, body=None, authorization=None):
        headers = {'Content-Type': 'application/json'}
        if authorization is not None:
            headers['Authorization'] = authorization
        data = None if body is None else json.dumps(body).encode('utf-8')
        req = urllib.request.Request(base + path, data=data, headers=headers)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=7) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_password_reset_during_login_cannot_recreate_old_session(self):
        base = self.start_http()
        real_digest = portal.digest
        hashing = threading.Event()
        reset_done = threading.Event()

        def controlled_digest(password, salt):
            value = real_digest(password, salt)
            if password == self.password:
                hashing.set()
                if not reset_done.wait(5):
                    raise RuntimeError('Тест не дождался смены пароля')
            return value

        new_password = 'synthetic-replacement-password'
        new_salt = '12' * 16
        with patch.object(portal, 'digest', controlled_digest):
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.request, base, '/api/login', {'login': 'learner', 'password': self.password})
                try:
                    self.assertTrue(hashing.wait(4), 'Вход должен начать проверку прежнего хэша')
                    with app.connect() as c:
                        c.execute('BEGIN IMMEDIATE')
                        c.execute('UPDATE accounts SET salt=?,hash=? WHERE login=?',
                                  (new_salt, real_digest(new_password, new_salt), 'learner'))
                        access.revoke_sessions('learner')
                finally:
                    reset_done.set()
                code, payload = pending.result(7)
        self.assertEqual(code, 401, payload)
        self.assertFalse(any(s[0] == 'learner' for s in portal.SESSIONS.values()))
        status, response = self.request(base, '/api/login', {'login': 'learner', 'password': new_password})
        self.assertEqual(status, 200)
        self.assertEqual(self.request(base, '/api/me', authorization='Bearer ' + response['token'])[0], 200)

    def test_only_bearer_scheme_accepts_a_session(self):
        base = self.start_http()
        _, response = self.request(base, '/api/login', {'login': 'learner', 'password': self.password})
        token = response['token']
        self.assertEqual(self.request(base, '/api/me', authorization='Bearer ' + token)[0], 200)
        self.assertEqual(self.request(base, '/api/me', authorization=token)[0], 401)

    def test_protected_login_busy_preserves_credentials_and_no_session(self):
        base = self.start_http()
        real_connect = app.connect

        def short_timeout():
            c = real_connect()
            c.execute('PRAGMA busy_timeout=100')
            return c

        with app.connect() as writer:
            writer.execute('BEGIN IMMEDIATE')
            with patch.object(app, 'connect', side_effect=short_timeout):
                with self.assertLogs('guild.http', level='WARNING') as logs:
                    code, response = self.request(base, '/api/login', {
                        'login': 'learner', 'password': self.password})
            self.assertEqual(code, 503)
            self.assertNotIn('token', response)
            self.assertNotIn(self.password, ' '.join(logs.output))
            self.assertFalse(portal.SESSIONS)
        # Только новый явный запрос после завершения конкурирующей записи.
        code, response = self.request(base, '/api/login', {
            'login': 'learner', 'password': self.password})
        self.assertEqual(code, 200)
        self.assertIn('token', response)

    def test_short_body_is_not_a_complete_request(self):
        handler = object.__new__(portal.Handler)
        handler.headers = Message()
        handler.headers['Content-Length'] = '10'
        handler.rfile = io.BytesIO(b'{}')
        with self.assertRaises(ValueError):
            handler.body()

    def test_audit_history_cannot_be_rewritten_or_deleted(self):
        with app.connect() as c:
            c.execute("INSERT INTO access_log(login,action) VALUES('learner','login')")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("UPDATE access_log SET action='forged'")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute('DELETE FROM access_log')
            self.assertEqual(c.execute('SELECT action FROM access_log').fetchone()[0], 'login')


class AccessCoreTests(TemporaryDatabase):
    def setUp(self):
        super().setUp()
        os.environ['GUILD_PART04'] = '1'
        access.init()
        with app.connect() as c:
            c.execute("INSERT INTO accounts(login,role,salt,hash) VALUES('learner','apu','00','synthetic')")
            self.a = c.execute("INSERT INTO entries(registry,title,source,owner,data) VALUES(1,'A','Synthetic','Test','{}')").lastrowid
            self.b = c.execute("INSERT INTO entries(registry,title,source,owner,data) VALUES(1,'B','Synthetic','Test','{}')").lastrowid
            self.grant = access.seed_assignment(c, 'learner', 'apu', 'organization', self.a)

    def test_logged_expirations_do_not_acquire_write_transaction_on_every_read(self):
        with app.connect() as c:
            for i in range(25):
                c.execute('INSERT INTO access_appointments(login,role,scope_kind,scope_id,start,end,approve,reason,issuer,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
                          ('learner', 'apu', 'organization', self.a, '2020-01-01T00:00:00+00:00', '2020-01-02T00:00:00+00:00', 0, 'Expired', 'seed', access.now()))
            access.expiry_log(c, 'learner')
            self.assertEqual(c.execute("SELECT COUNT(*) FROM access_audit WHERE action='appointment_expired'").fetchone()[0], 25)
        with app.connect() as c:
            sql = []
            c.set_trace_callback(sql.append)
            access.expiry_log(c, 'learner')
            c.set_trace_callback(None)
            self.assertFalse(c.in_transaction, sql)
            self.assertFalse(any('INSERT' in stmt.upper() for stmt in sql), sql)

    def test_assigned_tasks_list_uses_bounded_number_of_queries(self):
        with app.connect() as c:
            for i in range(150):
                org = self.a if i % 2 == 0 else self.b
                c.execute('INSERT INTO access_tasks(reg,entry_id,owner,title,due,created,reason) VALUES(?,?,?,?,?,?,?)',
                          (1, org, 'learner', f'Учебное поручение {i}', '2027-01-03', access.now(), 'Synthetic'))
            expected = [dict(r) for r in c.execute('SELECT * FROM access_tasks ORDER BY id') if access.task_scope(c, 'learner', r['reg'], r['entry_id'], 'apu')]
            sql = []
            c.set_trace_callback(sql.append)
            result = access.projection(c, 'learner', 'apu')
            c.set_trace_callback(None)
            self.assertEqual(result['tasks'], expected)
            self.assertEqual(len(result['tasks']), 75)
            self.assertLess(len(sql), 60, f'Запросов: {len(sql)}')

    def suite_http(self):
        import suite
        http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        self.addCleanup(http.server_close);self.addCleanup(thread.join);self.addCleanup(http.shutdown)
        portal.SESSIONS['synthetic-token']=('learner',time.monotonic()+3600,'apu')
        return 'http://127.0.0.1:'+str(http.server_port)

    def suite_response(self,base,path,data=None):
        req=urllib.request.Request(base+path,data=None if data is None else json.dumps(data).encode(),headers={'Authorization':'Bearer synthetic-token','Content-Type':'application/json'})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=8) as r:
                return r.status,json.loads(r.read()),r.headers
        except urllib.error.HTTPError as e:return e.code,json.loads(e.read()),e.headers

    def suite_request(self,base,path,data=None):
        return self.suite_response(base,path,data)[:2]

    def test_request_body_does_not_hold_sqlite_write_lock(self):
        import suite
        base=self.suite_http();entered=threading.Event();release=threading.Event()
        real_body=suite.Handler.body
        def delayed_body(handler):
            entered.set()
            if not release.wait(5):raise RuntimeError('Тест не дождался чтения тела')
            return real_body(handler)
        with patch.object(suite.Handler,'body',delayed_body),ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(self.suite_request,base,'/api/access/switch',{'role':'apu'})
            try:
                self.assertTrue(entered.wait(4))
                locked=None
                try:
                    with app.connect() as c:
                        c.execute('PRAGMA busy_timeout=150');c.execute('BEGIN IMMEDIATE')
                        c.execute("UPDATE accounts SET active=active WHERE login='learner'")
                except sqlite3.OperationalError as exc:locked=str(exc)
            finally:release.set()
            self.assertEqual(pending.result(8)[0],200)
        self.assertIsNone(locked,'Медленное тело запроса блокировало SQLite: '+str(locked))

    def test_suite_resolves_current_identity_once_for_one_read(self):
        base=self.suite_http()
        with patch.object(access,'identity',wraps=access.identity) as identity:
            status,payload=self.suite_request(base,'/api/organizations')
        self.assertEqual(status,200,payload)
        self.assertEqual(identity.call_count,1)

    def test_role_switch_failed_commit_keeps_existing_session(self):
        """Обычный конфликт записи SQLite не должен оставлять пользователя без сеанса."""
        with app.connect() as c:
            access.seed_assignment(c, 'learner', 'kau', 'organization', self.a)
        base = self.suite_http()
        original = portal.SESSIONS['synthetic-token']
        real_connect = app.connect

        def short_timeout():
            c = real_connect()
            c.execute('PRAGMA busy_timeout=100')
            return c

        # Реальное чтение удерживает SHARED lock; изменение роли пишет журнал,
        # но в этот короткий интервал SQLite не сможет зафиксировать транзакцию.
        with contextlib.closing(sqlite3.connect(app.DB)) as reader:
            reader.execute('BEGIN')
            reader.execute('SELECT COUNT(*) FROM accounts').fetchone()
            with patch.object(app, 'connect', side_effect=short_timeout):
                status, payload, headers = self.suite_response(base, '/api/access/switch', {'role': 'kau'})
            reader.rollback()
        self.assertEqual(status, 503, payload)
        self.assertEqual(headers.get('Retry-After'), '1')
        self.assertEqual(headers.get('X-Request-ID'), payload['request_id'])
        self.assertNotIn('token', payload)
        with app.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM access_audit WHERE action='switch_role'").fetchone()[0], 0)
        self.assertEqual(portal.SESSIONS, {'synthetic-token': original})
        code, current = self.suite_request(base, '/api/access/me')
        self.assertEqual(code, 200, current)
        self.assertEqual(current['role'], 'apu')

    def test_busy_read_is_retryable_and_recovery_is_manual(self):
        base = self.suite_http()
        real_connect = app.connect

        def short_timeout():
            c = real_connect()
            c.execute('PRAGMA busy_timeout=100')
            return c

        # Список организаций ведёт журнал; имитируем обычную конкурирующую
        # запись без изменения данных или повторного выполнения запроса.
        with app.connect() as writer:
            writer.execute('BEGIN IMMEDIATE')
            with patch.object(app, 'connect', side_effect=short_timeout):
                with self.assertLogs('guild.http', level='WARNING') as logs:
                    status, payload, headers = self.suite_response(base, '/api/organizations')
            self.assertEqual(status, 503, payload)
            self.assertEqual(headers.get('Retry-After'), '1')
            self.assertEqual(headers.get('X-Request-ID'), payload['request_id'])
            self.assertIn(payload['request_id'], ' '.join(logs.output))
            self.assertNotIn('synthetic-token', ' '.join(logs.output))
            self.assertNotIn('database is locked', json.dumps(payload))
        self.assertEqual(self.suite_request(base, '/api/organizations')[0], 200)

    def test_internal_failure_uses_safe_local_diagnostic(self):
        import organization
        base = self.suite_http()
        for problem in (sqlite3.OperationalError('private diagnostic detail'), RuntimeError('private diagnostic detail')):
            with patch.object(organization, 'get', side_effect=problem), self.assertLogs('guild.http', level='WARNING') as logs:
                status, payload, headers = self.suite_response(base, '/api/organizations')
            self.assertEqual(status, 500)
            self.assertEqual(headers.get('X-Request-ID'), payload['request_id'])
            self.assertNotIn('Retry-After', headers)
            self.assertNotIn('private diagnostic detail', json.dumps(payload))
            log = ' '.join(logs.output)
            self.assertIn(payload['request_id'], log)
            self.assertNotIn('private diagnostic detail', log)
            self.assertNotIn('synthetic-token', log)

    def test_validation_and_domain_conflict_are_not_internal_errors(self):
        import organization
        base = self.suite_http()
        status, _, headers = self.suite_response(base, '/api/access/switch', {'role': 1})
        self.assertEqual(status, 400)
        self.assertNotIn('Retry-After', headers)
        with patch.object(organization, 'get', side_effect=organization.Reject(409, 'Версия изменилась')):
            status, payload, headers = self.suite_response(base, '/api/organizations')
        self.assertEqual((status, payload), (409, {'error': 'Версия изменилась'}))
        self.assertNotIn('Retry-After', headers)

    def test_concurrent_initial_reads_share_equivalent_role_pin(self):
        """Два первых GET одного живого сеанса должны закрепить одну текущую роль."""
        base = self.suite_http()
        session = ('learner', time.monotonic() + 3600)
        portal.SESSIONS['synthetic-token'] = session
        barrier = threading.Barrier(2)
        per_thread = threading.local()
        roles_for = access.roles_for

        def synchronize_first_lookup(c, login):
            roles = roles_for(c, login)
            if login == 'learner' and not getattr(per_thread, 'ready', False):
                per_thread.ready = True
                barrier.wait(timeout=5)
            return roles

        with patch.object(access, 'roles_for', side_effect=synchronize_first_lookup):
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = [pool.submit(self.suite_request, base, '/api/access/me') for _ in range(2)]
                results = [f.result(timeout=8) for f in pending]
        self.assertEqual([status for status, _ in results], [200, 200])
        self.assertEqual([payload['role'] for _, payload in results], ['apu', 'apu'])
        self.assertEqual(portal.SESSIONS['synthetic-token'], (*session, 'apu'))

    def test_initial_read_does_not_restore_revoked_session(self):
        """Совпадение закрепления не позволяет воскресить отозванный токен."""
        base = self.suite_http()
        portal.SESSIONS['synthetic-token'] = ('learner', time.monotonic() + 3600)
        reached = threading.Event()
        resume = threading.Event()
        roles_for = access.roles_for

        def delay_lookup(c, login):
            roles = roles_for(c, login)
            if login == 'learner':
                reached.set()
                if not resume.wait(5):
                    raise RuntimeError('Тест не дождался отзыва сеанса')
            return roles

        with patch.object(access, 'roles_for', side_effect=delay_lookup):
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.suite_request, base, '/api/access/me')
                try:
                    self.assertTrue(reached.wait(4))
                    access.revoke_sessions('learner')
                finally:
                    resume.set()
                self.assertEqual(pending.result(timeout=8)[0], 401)
        self.assertNotIn('synthetic-token', portal.SESSIONS)

    def test_active_html_loads_each_declared_local_script_and_stylesheet(self):
        """HTTP разрешает все активные ресурсы реального HTML и не открывает будущие части."""
        from html.parser import HTMLParser
        from urllib.parse import urlsplit

        class Assets(HTMLParser):
            def __init__(self):
                super().__init__()
                self.resources = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == 'script' and attrs.get('src'):
                    self.resources.append((attrs['src'], 'application/javascript'))
                elif tag == 'link' and attrs.get('rel') == 'stylesheet' and attrs.get('href'):
                    self.resources.append((attrs['href'], 'text/css'))

        base = self.suite_http()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def actual_assets():
            with opener.open(base + '/', timeout=5) as response:
                self.assertEqual(response.status, 200)
                parsed = Assets()
                parsed.feed(response.read().decode('utf-8'))
                self.assertTrue(parsed.resources)
                return parsed.resources

        # Ресурсы статические: для этого теста расширяется только набор
        # разрешённых частей, никакая схема БД или бизнес-операция не меняется.
        with patch.dict(os.environ, {f'GUILD_PART{n:02}': '1' for n in range(2, 14)}):
            resources = actual_assets()
            self.assertIn(('/suite-sections.js', 'application/javascript'), resources)
            self.assertIn(('/flow_record_ui.js', 'application/javascript'), resources)
            for path, mime in resources:
                with self.subTest(path=path):
                    parsed = urlsplit(path)
                    self.assertFalse(parsed.scheme or parsed.netloc)
                    self.assertTrue(path.startswith('/') and not path.startswith('//'))
                    try:
                        with opener.open(base + path, timeout=5) as response:
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.headers.get_content_type(), mime)
                            self.assertTrue(response.read(), f'Пустой ресурс {path}')
                    except urllib.error.HTTPError as error:
                        self.fail(f'Сервер не обслуживает активный ресурс {path}: {error.code}')
        old_resources = [path for path, _ in actual_assets()]
        for path in ('/flow_record_ui.js', '/flow_record_ui.css'):
            self.assertNotIn(path, old_resources)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                opener.open(base + path, timeout=5)
            self.assertEqual(caught.exception.code, 404)
            caught.exception.read()
            caught.exception.close()

    def test_deep_substitution_chain_preserves_state_without_recursion_crash(self):
        with app.connect() as c:
            parent = self.grant
            start, end = access.now(), access.future()
            for _ in range(1100):
                parent = c.execute('INSERT INTO access_appointments(login,role,scope_kind,scope_id,start,end,approve,reason,issuer,created,parent_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                   ('learner', 'apu', 'organization', self.a, start, end, 0, 'Synthetic chain', 'seed', start, parent)).lastrowid
            deepest = c.execute('SELECT * FROM access_appointments WHERE id=?', (parent,)).fetchone()
            self.assertEqual(access.state(c, deepest), 'active')
            self.assertEqual(access.appointment_states(c, [deepest])[parent], 'active')
            c.execute('UPDATE access_appointments SET revoked_at=? WHERE id=?', (access.now(), self.grant))
            self.assertEqual(access.state(c, deepest), 'revoked')
            self.assertEqual(access.appointment_states(c, [deepest])[parent], 'revoked')


if __name__ == '__main__':
    unittest.main()
