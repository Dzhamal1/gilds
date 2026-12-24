"""T15-D: направления аналитики соответствуют фактическому серверному каталогу.

Реальный loopback HTTP на отдельном синтетическом экземпляре Part13.
Проверяет право текущей роли, а не только допустимость имени фильтра.
"""
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

import app
import portal
import suite
import wizard


class AnalyticsPart15Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {}, clear=False))
        stack.enter_context(patch.dict(portal.ROLES, {}, clear=False))
        for name in tuple(os.environ):
            if name.startswith('GUILD_PART'):
                os.environ.pop(name)
        stack.callback(portal.SESSIONS.clear)
        stack.callback(setattr, app, 'DB', app.DB)
        temp = stack.enter_context(tempfile.TemporaryDirectory(prefix='gilds-analytics15-'))
        db, credentials = wizard.init_part13(wizard.prepare(pathlib.Path(temp)))
        wizard.bind(db, part13=True)
        cls.creds = {c['label']: c for c in credentials}
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), suite.Handler)
        stack.callback(cls.server.server_close)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(cls.server.shutdown)
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
        cls.opener = build_opener(ProxyHandler({}))
        cls.tokens = {}

    def call(self, path, token='', body=None):
        data = None if body is None else json.dumps(body).encode('utf-8')
        request = Request(self.base + path, data=data, headers={
            'Authorization': 'Bearer ' + token,
            'Content-Type': 'application/json',
        })
        try:
            with self.opener.open(request, timeout=15) as result:
                return result.status, json.loads(result.read())
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def login(self, label):
        if label not in self.tokens:
            row = self.creds[label]
            code, data = self.call('/api/login', body={
                'login': row['login'], 'password': row['password'],
            })
            self.assertEqual(code, 200, label)
            self.tokens[label] = data['token']
        return self.tokens[label]

    def get(self, label, direction='all', period='current'):
        query = urlencode({'period': period, 'direction': direction})
        return self.call('/api/workspace5/analytics?' + query, self.login(label))

    def test_every_advertised_president_direction_is_selectable(self):
        code, result = self.get('Президент')
        self.assertEqual(code, 200, result)
        directions = {r['section'] for r in result['directions']}
        self.assertTrue({'membership7','risks8','control9-profiles','finance11-overview',
                         'legal10-cases','governance12-decisions','exchange13-sources',
                         'reference13-summary'} <= directions)
        for direction in sorted(directions - {'all'}):
            with self.subTest(direction=direction):
                code, selected = self.get('Президент', direction)
                self.assertEqual(code, 200, (direction, selected))
                self.assertEqual(selected['direction'], direction)
                self.assertEqual(selected['history'], [])
                self.assertTrue(all(x['section'] == direction
                    for key in ('metrics','charts') for x in selected['current'][key]))

    def test_history_in_new_directions_and_exact_scope(self):
        for direction in ('membership7','risks8','finance11-overview','reference13-summary'):
            with self.subTest(direction=direction):
                code, result = self.get('Президент', direction, '7')
                self.assertEqual(code, 200, result)
                self.assertEqual(len(result['history']), 1)
                row = result['history'][0]
                self.assertEqual(row['section'], direction)
                self.assertEqual(len(row['points']), 7)
                if direction.startswith(('finance11','reference13')):
                    self.assertEqual(row['availability'],'not_applicable')
                    self.assertTrue(all(x['value'] is None for x in row['points']))
        self.assertEqual(self.get('Член А','cabinet7')[0],200)
        self.assertEqual(self.get('Член А','reference13-organizations')[0],403)
        self.assertEqual(self.get('Член А','finance11-overview')[0],403)
        self.assertEqual(self.get('Президент','secret')[0],400)
        self.assertEqual(self.get('Президент','control9-unrecognized')[0],400)

    def test_scoped_reference_summary_survives_analytics_snapshot(self):
        for label in ('Президент','АПУ А','Главный бухгалтер','Член А','УИТ'):
            with self.subTest(label=label):
                code, dashboard = self.call('/api/workspace5/dashboard',self.login(label))
                self.assertEqual(code,200,dashboard)
                code, result = self.get(label)
                self.assertEqual(code,200,result)
                expected = dashboard.get('reference13')
                projected = result['snapshot'].get('reference13')
                self.assertEqual(projected,expected)
                if label == 'Президент':
                    self.assertEqual(len(projected['metrics']),4)
                if label == 'Главный бухгалтер':
                    self.assertEqual(len(projected['metrics']),2)
                    self.assertIsNone(projected['organizations_total'])
                if label in {'Член А','УИТ'} and projected is not None:
                    self.assertIsNone(projected['organizations_total'])
                    self.assertEqual(projected['metrics'],[])

if __name__ == '__main__':
    unittest.main()
