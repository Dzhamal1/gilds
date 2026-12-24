"""Actual HTTP session and route gate for part4; no production data."""
import os,pathlib,tempfile,secrets,threading,unittest,json
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
import app,portal,suite

class Part04Routes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=app.DB; self.keys=("GUILD_PART02","GUILD_PART03","GUILD_PART04")
        self.old_env={k:os.environ.get(k) for k in self.keys}
        for k in self.keys:os.environ[k]="1"
        app.DB=pathlib.Path(self.temp.name)/"pilot-part04.sqlite3"
        suite.init()
        self.pwd=secrets.token_urlsafe(24)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),suite.Handler)
        self.th=threading.Thread(target=self.server.serve_forever,daemon=True);self.th.start()
        self.base=f"http://127.0.0.1:{self.server.server_port}"
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.th.join()
        portal.SESSIONS.clear();app.DB=self.old_db
        for k,v in self.old_env.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v
        self.temp.cleanup()
    def call(self,path,t="",body=None):
        data=None if body is None else json.dumps(body).encode()
        req=Request(self.base+path,data=data,headers={"Authorization":"Bearer "+t,"Content-Type":"application/json"})
        try:
            with build_opener(ProxyHandler({})).open(req,timeout=10) as res:return res.status,res.read()
        except HTTPError as e:
            with e:return e.code,e.read()
    def test_part4_routes_auth_legacy_gate(self):
        for p in ("/api/access/me","/api/access/overview"):
            self.assertEqual(self.call(p)[0],401)
        self.assertIn(self.call("/api/access/switch",body={"role":"president"})[0],(401,403))
        for p in ("/api/records?registry=1","/api/member","/legacy-portal","/module/completion","/api/security","/api/suite/account"):
            self.assertIn(self.call(p)[0],(403,404),p)
    def test_actual_http_dual_role_and_registry_approval(self):
        import part4_launch,datetime as dt
        with app.connect() as c:
            creds=part4_launch.seed(c)
            by_label={x['label']:x for x in creds}
            m_a=by_label['Член А']['login'];m_b=by_label['Член Б']['login']
            a=c.execute('SELECT organization FROM member_accounts WHERE login=?',(m_a,)).fetchone()[0]
            b=c.execute('SELECT organization FROM member_accounts WHERE login=?',(m_b,)).fetchone()[0]
            import access
            now=dt.datetime.now(dt.timezone.utc)
            access.seed_assignment(c,by_label['АПУ А / КАУ Б']['login'],'kau','organization',b,start=(now-dt.timedelta(days=2)).isoformat(),end=(now-dt.timedelta(days=1)).isoformat())
        def ok(path,t,body=None,expected=200):
            status,raw=self.call(path,t,body);self.assertEqual(status,expected,(path,raw))
            return json.loads(raw)
        def login(label):
            row=by_label[label];return ok('/api/login','',{'login':row['login'],'password':row['password']})['token']
        dual=by_label['АПУ А / КАУ Б']['login']
        t=login('АПУ А / КАУ Б');uit=login('УИТ');pres=login('Президент')
        me=ok('/api/access/me',t);self.assertEqual(set(me['roles']),{'apu','kau'})
        self.assertEqual(me['role'],'apu')
        self.assertEqual({x['id'] for x in ok('/api/organizations',t)['items']},{a})
        old=t;t=ok('/api/access/switch',t,{'role':'kau'})['token']
        self.assertEqual(self.call('/api/organizations',old)[0],401)
        self.assertEqual({x['id'] for x in ok('/api/organizations',t)['items']},{b})
        self.assertEqual(ok('/api/contracts',t)['total'],1)
        self.assertEqual(self.call('/api/access/switch',t,{'role':'president'})[0],403)
        self.assertEqual(self.call('/api/access/registry/review',t,{'id':999,'action':'confirm','reason':'Нет права'})[0],403)
        self.assertEqual(self.call('/api/organizations/'+str(a),t)[0],404)
        start=dt.datetime.now(dt.timezone.utc).isoformat();end=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=2)).isoformat()
        d={'login':dual,'role':'kau','scope_kind':'registry','scope_id':4,'start':start,'end':end,'approve':False,'reason':'Учебное решение о реестре'}
        preview=ok('/api/access/preview',uit,d);self.assertTrue(preview['requires_approval'])
        self.assertEqual(ok('/api/contracts',t)['total'],1)
        q=ok('/api/access/grant',uit,d)
        self.assertEqual(ok('/api/contracts',t)['total'],1)
        self.assertEqual(q.get('state'),'pending')
        req=q
        ok('/api/access/overview',pres)
        self.assertEqual(self.call('/api/access/registry/review',t,{'id':req['id'],'action':'confirm','reason':'Нет полномочий'})[0],403)
        ok('/api/access/registry/review',pres,{'id':req['id'],'action':'confirm','reason':'Учебное подтверждение'})
        self.assertEqual(ok('/api/contracts',t)['total'],1)
        ok('/api/access/registry/apply',uit,{'id':req['id'],'reason':'Оформлено'})
        self.assertEqual(ok('/api/contracts',t)['total'],3)
        self.assertEqual({x['id'] for x in ok('/api/organizations',t)['items']},{b})
        t2=ok('/api/access/switch',t,{'role':'apu'})['token'];self.assertEqual(self.call('/api/contracts',t)[0],401)
        self.assertEqual({x['id'] for x in ok('/api/organizations',t2)['items']},{a})
        overview=ok('/api/access/overview',uit)
        owner=by_label['АПУ А']['login']
        task=next(x for x in overview['tasks'] if x['owner']==owner and x['state']=='open')
        req=ok('/api/access/transfers',uit,{'from':owner,'to':dual,'task_ids':[task['id']],'reason':'Учебное замещение'})
        self.assertEqual(req['state'],'pending')
        self.assertEqual(next(x for x in ok('/api/access/overview',uit)['tasks'] if x['id']==task['id'])['owner'],owner)
        self.assertEqual(self.call('/api/access/transfers/accept',t2,{'id':req['id'],'reason':'Рано'})[0],409)
        ok('/api/access/transfers/review',pres,{'id':req['id'],'action':'confirm','reason':'Учебное подтверждение'})
        self.assertEqual(ok('/api/access/transfers/accept',t2,{'id':req['id'],'reason':'Принимаю'})['state'],'accepted')
        updated=next(x for x in ok('/api/access/overview',uit)['tasks'] if x['id']==task['id'])
        self.assertEqual(updated['owner'],dual)
        self.assertEqual(updated['due'],task['due'])
    def test_part3_cannot_access_new_route(self):
        os.environ.pop("GUILD_PART04",None)
        self.assertIn(self.call("/api/access/me")[0],(403,404))
        self.assertIn(self.call("/api/access/overview")[0],(403,404))

if __name__=="__main__":unittest.main()
