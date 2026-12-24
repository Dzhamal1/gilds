"""Loopback HTTP test of the new read-only workspace gate and active-role rotation."""
import json, os, pathlib, tempfile, threading, unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
import app, portal, suite

class Part05Routes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.old_db=app.DB
        self.keys=tuple('GUILD_PART0'+str(n) for n in range(2,6))
        self.old_env={k:os.environ.get(k) for k in self.keys}
        for k in self.keys: os.environ.pop(k,None)
        os.environ['GUILD_PART05']='1'
        self.server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.base='http://127.0.0.1:'+str(self.server.server_port)
        app.DB=pathlib.Path(self.temp.name)/'part05-route-test.sqlite3'
        suite.init()
    def tearDown(self):
        self.server.shutdown(); self.server.server_close();self.thread.join()
        portal.SESSIONS.clear();app.DB=self.old_db
        for k,v in self.old_env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        self.temp.cleanup()
    def call(self,path,t='',body=None):
        req=Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+t,'Content-Type':'application/json'})
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,res.read()
        except HTTPError as e:
            with e:return e.code,e.read()
    def ok(self,path,t='',body=None):
        code,raw=self.call(path,t,body);self.assertEqual(code,200,(path,raw));return json.loads(raw)
    def test_part5_implies_prior_modes_and_requires_session(self):
        self.assertIn(b'data-mode="part05"', self.call('/')[1])
        self.assertTrue(suite.part02_enabled())
        self.assertTrue(suite.part03_enabled())
        self.assertTrue(suite.part04_enabled())
        self.assertEqual(self.call('/api/workspace5/dashboard')[0],401)
        self.assertEqual(self.call('/api/workspace5/search?q=x')[0],401)
        self.assertEqual(self.call('/api/workspace5/organization/1')[0],401)
        self.assertEqual(self.call('/api/workspace5/search',body={'q':'x'})[0],404)
        self.assertEqual(self.call('/api/records?registry=1')[0],404)
    def test_old_mode_cannot_open_new_api(self):
        os.environ.pop('GUILD_PART05'); os.environ['GUILD_PART04']='1'
        self.assertNotIn(b'data-mode="part05"',self.call('/')[1])
        for p in ('/api/workspace5/dashboard','/api/workspace5/search?q=x','/api/workspace5/organization/1'):
            self.assertEqual(self.call(p)[0],404)
    def test_five_role_dashboard_counts_match_permitted_registries(self):
        import part5_launch
        with app.connect() as c:
            creds={x['label']:x for x in part5_launch.seed(c)}
        for label in ('Президент','УИТ','АПУ А','КАУ А','Член А'):
            row=creds[label]
            t=self.ok('/api/login',body={'login':row['login'],'password':row['password']})['token']
            dash=self.ok('/api/workspace5/dashboard',t)
            self.assertEqual(dash['role'],row['role'])
            self.assertTrue(dash['charts'],label)
            for r in dash['registries']:
                if r['section'] in {'organizations','contracts','objects'}:
                    self.assertEqual(r['count'],self.ok('/api/'+r['section'],t)['total'],(label,r))
            if row['role']=='uit':
                self.assertEqual(self.ok('/api/workspace5/search?q=PART5-DEMO',t)['total'],0)
            self.ok('/api/logout',t,{})

    def test_scope_and_token_rotation(self):
        import part4_launch
        # Part 4 seed constructs synthetic data and its old-mode workflow; disable 5 only while constructing it.
        os.environ.pop('GUILD_PART05');os.environ['GUILD_PART04']='1'
        try:
            with app.connect() as c:
                rows={x['label']:x for x in part4_launch.seed(c)}
                a,b=(c.execute('SELECT organization FROM member_accounts WHERE login=?',(rows[label]['login'],)).fetchone()[0] for label in ('Член А','Член Б'))
                names=[c.execute('SELECT title FROM entries WHERE id=?',(oid,)).fetchone()[0] for oid in (a,b)]
        finally:
            os.environ.pop('GUILD_PART04',None);os.environ['GUILD_PART05']='1'
        user=rows['АПУ А / КАУ Б']
        t=self.ok('/api/login',body={'login':user['login'],'password':user['password']})['token']
        self.assertTrue(self.ok('/api/suite/dashboard',t)['part05'])
        self.assertEqual(self.ok('/api/workspace5/dashboard',t)['role'],'apu')
        from urllib.parse import quote
        r=self.ok('/api/workspace5/search?q='+quote(names[1]),t)
        self.assertNotIn(b,[x['id'] for x in r['items'] if x['section']=='organizations'])
        self.assertEqual(self.call('/api/workspace5/organization/'+str(a),t)[0],200)
        self.assertIn(self.call('/api/workspace5/organization/'+str(b),t)[0],(403,404))
        new=self.ok('/api/access/switch',t,{'role':'kau'})['token']
        self.assertEqual(self.call('/api/workspace5/dashboard',t)[0],401)
        self.assertEqual(self.call('/api/workspace5/search?q='+quote(names[0]),t)[0],401)
        self.assertEqual(self.ok('/api/workspace5/dashboard',new)['role'],'kau')
        self.assertIn(self.call('/api/workspace5/organization/'+str(a),new)[0],(403,404))
        self.assertEqual(self.call('/api/workspace5/organization/'+str(b),new)[0],200)
        self.assertEqual(self.call('/api/workspace5/dashboard',new,{'anything':1})[0],404)
        import access
        with app.connect() as c:
            c.execute("UPDATE access_appointments SET revoked_at=? WHERE login=? AND role='kau'",(access.now(),user['login']))
        self.assertEqual(self.call('/api/workspace5/dashboard',new)[0],403)
        self.assertEqual(self.call('/api/workspace5/search?q=x',new)[0],403)
        self.assertNotEqual(self.call('/api/workspace5/organization/'+str(b),new)[0],200)

if __name__=='__main__':unittest.main()
