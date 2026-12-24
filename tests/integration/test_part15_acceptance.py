"""Приёмка текущего стенда: запись, реальные HTTP-права, файл и восстановление.

Только временный синтетический экземпляр Part13. Никакой связи с рабочей СЭД.
"""
from contextlib import contextmanager
import base64
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import build_opener, ProxyHandler, Request
import os
import wizard
import app
import portal
import suite


@contextmanager
def live_http(db):
    """Новый HTTP-сервер читает только указанную изолированную базу."""
    wizard.bind(db, part13=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), suite.Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f'http://127.0.0.1:{server.server_port}'
    opener = build_opener(ProxyHandler({}))

    def call(path, token=None, body=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        request = Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with opener.open(request, timeout=15) as result:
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
        # Перезапуск не должен переносить временные токены из старого процесса.
        portal.SESSIONS.clear()


def current_date(days=0):
    return (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=days)).isoformat()


class Part15Acceptance(unittest.TestCase):
    def test_contract_approval_file_privacy_and_restored_state(self):
        old_db = app.DB
        self.addCleanup(setattr, app, 'DB', old_db)
        self.addCleanup(portal.SESSIONS.clear)
        with tempfile.TemporaryDirectory(prefix='guild-part15-http-') as name, patch.dict(os.environ, {}, clear=False):
            work = wizard.prepare(Path(name))
            db, credentials = wizard.init_part13(work)
            by_label = {row['label']: row for row in credentials}
            with app.connect() as conn:
                org = conn.execute('SELECT organization FROM member_accounts WHERE login=?',
                                   (by_label['Член А']['login'],)).fetchone()[0]
                shared = conn.execute("SELECT id FROM entries WHERE json_extract(data,'$.external_id')='PART3-DEMO-O1'").fetchone()[0]
            payload = 'Учебное вложение — только синтетические данные'.encode()
            digest = hashlib.sha256(payload).hexdigest()
            title = 'Приёмка 15: договор с доказательством'

            def result(call, path, token=None, body=None, expected=200):
                code, raw = call(path, token, body)
                self.assertEqual(code, expected, (path, code))
                return json.loads(raw)

            def login(call, label):
                person = by_label[label]
                return result(call, '/api/login', body={'login': person['login'], 'password': person['password']})['token']

            with live_http(db) as call:
                member, foreign, reviewer, president, uit = (login(call, x) for x in ('Член А','Член Б','КАУ А','Президент','УИТ'))
                draft = result(call, '/api/contracts', member, {
                    'title': title, 'data': {'source': 'Учебная приёмка', 'organization': org,
                    'number': 'P15-SYNTHETIC', 'date': current_date(), 'subject': 'Учебные работы',
                    'customer': 'Учебный заказчик', 'price': '1250.00', 'currency': 'RUB',
                    'start': current_date(), 'end': current_date(30)}, 'reason': 'Проверка части 15'}, 201)
                route = '/api/contracts/' + str(draft['id'])
                draft = result(call, route + '/files', member, {'version': draft['version'],
                    'name': 'учебное-доказательство.txt', 'mime': 'text/plain', 'content_b64': base64.b64encode(payload).decode(),
                    'visibility': 'member', 'reason': 'Учебное доказательство'})
                file_route = route + '/files/' + str(draft['files'][-1]['id'])
                self.assertEqual(call(file_route, member), (200, payload))
                self.assertEqual(call(route, foreign)[0], 404)
                self.assertIn(call(file_route, foreign)[0], (403, 404))
                self.assertIn(call(file_route, uit)[0], (403, 404))
                self.assertEqual(call(route)[0], 401)
                draft = result(call, route + '/submit', member, {'version': draft['version'], 'reason': 'Проверка'})
                self.assertEqual(call(route + '/review', reviewer, {'version': draft['version'], 'action': 'confirm', 'reason': 'Нет объекта'})[0], 409)
                version = draft['version']
                draft = result(call, route + '/review', reviewer, {'version': version, 'action': 'return', 'reason': 'Уточнить объект'})
                draft = result(call, route + '/edit', member, {'version': draft['version'], 'changes': {'subject': 'Уточнённые учебные работы'}, 'reason': 'Исправлено'})
                draft = result(call, route + '/submit', member, {'version': draft['version'], 'reason': 'Повтор'})
                draft = result(call, route + '/links', reviewer, {'version': draft['version'], 'action': 'add', 'object_id': shared, 'reason': 'Связь'})
                self.assertIn(call(route + '/review', reviewer, {'version': version, 'action': 'confirm', 'reason': 'Устаревшая версия'})[0], (409, 403))
                confirmed = result(call, route + '/review', reviewer, {'version': draft['version'], 'action': 'confirm', 'reason': 'Независимая сверка'})
                self.assertEqual(confirmed['workflow'], 'confirmed')
                self.assertEqual(confirmed['data']['original_price'], '1250.00')
                self.assertEqual(call(route + '/edit', member, {'version': confirmed['version'], 'changes': {'price': '9999'}, 'reason': 'Обход'})[0], 403)
                self.assertEqual(result(call, route, president)['data']['price'], '1250.00')
                search_path = '/api/workspace5/search?q=' + quote(title)
                visible = result(call, search_path, president)
                self.assertTrue(any(item.get('id') == confirmed['id'] and item.get('section') == 'contracts' for item in visible['items']))
                scoped = result(call, search_path, foreign)
                self.assertFalse(any(item.get('id') == confirmed['id'] and item.get('section') == 'contracts' for item in scoped['items']))
                result(call, '/api/logout', member, {})
                self.assertEqual(call(route, member)[0], 401)
                saved_version = confirmed['version']

            # Сначала перезапуск с исходной БД, затем проверка отдельного восстановления.
            with live_http(db) as call:
                self.assertEqual(call(route, president)[0], 401)
                member = login(call, 'Член А')
                restored_card = result(call, route, member)
                self.assertEqual(restored_card['version'], saved_version)
                self.assertEqual(restored_card['workflow'], 'confirmed')
                self.assertEqual(hashlib.sha256(call(file_route, member)[1]).hexdigest(), digest)
                self.assertTrue(any(event.get('reason') == 'Уточнить объект' for event in restored_card['history']))

            before = db.read_bytes()
            restored = wizard.restore_training_check(work, db, part13=True)
            self.assertNotEqual(restored, db)
            self.assertEqual(wizard.health(restored), wizard.health(db))
            self.assertEqual(db.read_bytes(), before)
            # Повреждается только наша заведомо отдельная учебная копия.
            damaged = work / 'damaged-copy.sqlite3'
            shutil.copyfile(restored, damaged)
            damaged.write_bytes(b'not a database')
            with self.assertRaises((RuntimeError, sqlite3.DatabaseError)):
                wizard.health(damaged)
            with live_http(restored) as call:
                member = login(call, 'Член А')
                foreign = login(call, 'Член Б')
                row = result(call, route, member)
                self.assertEqual(row['version'], saved_version)
                self.assertEqual(row['data']['price'], '1250.00')
                self.assertEqual(call(file_route, member), (200, payload))
                self.assertEqual(call(route, foreign)[0], 404)
                self.assertIn(call(file_route, foreign)[0], (403, 404))


if __name__ == '__main__':
    unittest.main()
