"""One real HTTP entry point, isolated database and fail-closed route policy."""
import json, os, pathlib, secrets, tempfile, threading, unittest
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
import app, portal, suite

class Part02Routes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db, self.old_mode = app.DB, os.environ.get("GUILD_PART02")
        app.DB = pathlib.Path(self.tmp.name) / "pilot-part2.sqlite3"
        os.environ["GUILD_PART02"] = "1"
        suite.init()
        self.pwd = secrets.token_urlsafe(24)
        portal.add_user("admin", "uit", self.pwd)
        portal.add_user("apu", "apu", self.pwd)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), suite.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        portal.SESSIONS.clear()
        app.DB = self.old_db
        if self.old_mode is None:
            os.environ.pop("GUILD_PART02", None)
        else:
            os.environ["GUILD_PART02"] = self.old_mode
        self.tmp.cleanup()

    def call(self, path, token="", body=None):
        data = None if body is None else json.dumps(body).encode()
        req = Request(self.base + path, data=data, headers={"Authorization":"Bearer "+token, "Content-Type":"application/json"})
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=10) as res:
                return res.status, res.read(), res.headers
        except HTTPError as exc:
            with exc:
                return exc.code, exc.read(), exc.headers

    def login(self, login):
        status, body, _ = self.call('/api/login', body={'login':login,'password':self.pwd})
        self.assertEqual(status, 200, body)
        return json.loads(body)['token']

    def test_part2_closes_legacy_routes_and_keeps_real_login(self):
        self.assertEqual(self.call('/')[0], 200)
        for path in ['/legacy-portal','/module/completion','/api/records?registry=1','/api/completion','/api/member','/api/security','/api/suite/imports','/api/suite/assistants','/api/registries']:
            status, body, _ = self.call(path)
            self.assertIn(status, (403,404), (path,status,body[:100]))
        token=self.login('admin')
        for path in ['/api/records?registry=1','/api/suite/accounts','/api/suite/imports','/api/security','/api/member']:
            self.assertIn(self.call(path,token)[0], (403,404), path)
        for path in ['/api/records','/api/suite/account','/api/security/ingest','/api/member/submit','/api/suite/assistant','/api/suite/import-batch']:
            self.assertIn(self.call(path,token,body={})[0], (403,404), path)
        self.assertEqual(self.call('/api/organizations')[0], 401)
        self.assertEqual(self.call('/api/organizations',token)[0], 200)
        status, body, _=self.call('/api/suite/dashboard',token)
        self.assertEqual(status,200)
        self.assertIs(json.loads(body)['part02'],True)
        self.assertEqual(self.call('/api/logout',token,body={})[0],200)
        self.assertEqual(self.call('/api/organizations',token)[0],401)

if __name__ == '__main__':
    unittest.main()
