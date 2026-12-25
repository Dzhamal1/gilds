"""Регрессии ошибочной маскировки временной блокировки в нативных GET."""
import json
import os
import pathlib
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request


class BusyNativeRoutes(unittest.TestCase):
    def test_scoped_native_reads_propagate_busy_without_losing_session(self):
        import app, portal, suite, wizard, monitor13
        import control9_acts, control9_findings, control9_member, control9_schedule
        import governance12_execution
        previous = app.DB
        try:
            with tempfile.TemporaryDirectory() as name, patch.dict(os.environ):
                work = wizard.prepare(pathlib.Path(name))
                db, creds = wizard.init_part13(work)
                wizard.bind(db, part13=True)
                president = next(row for row in creds if row['label'] == 'Президент')
                server = ThreadingHTTPServer(('127.0.0.1', 0), suite.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = 'http://127.0.0.1:' + str(server.server_port)
                opener = build_opener(ProxyHandler({}))

                def call(path, token=None, body=None):
                    headers = {'Content-Type': 'application/json'}
                    if token:
                        headers['Authorization'] = 'Bearer ' + token
                    request = Request(base + path, headers=headers,
                                      data=None if body is None else json.dumps(body).encode())
                    try:
                        with opener.open(request, timeout=15) as result:
                            return result.status, json.loads(result.read()), result.headers
                    except HTTPError as error:
                        with error:
                            return error.code, json.loads(error.read()), error.headers

                try:
                    code, login, _ = call('/api/login', body={
                        'login': president['login'], 'password': president['password']})
                    self.assertEqual(code, 200)
                    token = login['token']
                    self.assertGreater(call('/api/monitor13/jobs', token)[1]['total'], 0)
                    cases = [
                        (monitor13, 'jobs', '/api/monitor13/jobs'),
                        (monitor13, 'scope_stamp', '/api/monitor13/runs'),
                        (control9_acts, 'listing', '/api/control9/acts'),
                        (control9_findings, 'listing', '/api/control9/findings'),
                        (control9_member, 'listing', '/api/control9/member-requests'),
                        (control9_schedule, 'route', '/api/control9/schedule/plans'),
                        (governance12_execution, 'execution_scope', '/api/governance12/execution'),
                    ]
                    for module, attribute, path in cases:
                        with self.subTest(path=path, function=attribute):
                            self.assertEqual(call(path, token)[0], 200)
                            # Inject a normal transient SQLite error at the native read,
                            # not a route or permission override.
                            with patch.object(module, attribute, side_effect=sqlite3.OperationalError('database is locked')) as inner:
                                code, data, headers = call(path, token)
                            self.assertTrue(inner.called)
                            self.assertEqual(code, 503)
                            self.assertEqual(headers.get('Retry-After'), '1')
                            self.assertEqual(headers.get('X-Request-ID'), data['request_id'])
                            self.assertNotIn('database is locked', json.dumps(data))
                            self.assertEqual(call(path, token)[0], 200)
                    self.assertEqual(call('/api/monitor13/history?period=99', token)[0], 400)
                    # Unknown source schema is still the existing fail-closed scope.
                    with patch.object(monitor13, 'scope_stamp',
                                      side_effect=sqlite3.OperationalError('no such table: fixture')):
                        code, data, _ = call('/api/monitor13/findings', token)
                    self.assertEqual(code, 200)
                    self.assertEqual(data['total'], 0)
                finally:
                    server.shutdown()
                    thread.join(timeout=10)
                    server.server_close()
        finally:
            app.DB = previous
            portal.SESSIONS.clear()
