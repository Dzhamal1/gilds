"""Part3 actual HTTP route and legacy isolation; no real DB or external network."""
import os, pathlib, tempfile, secrets, threading, unittest, json
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
import app, portal, suite

class Part03Routes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old_db=app.DB
        self.old_env={k:os.environ.get(k) for k in ("GUILD_PART02","GUILD_PART03")}
        app.DB=pathlib.Path(self.temp.name)/"pilot-part03.sqlite3"
        os.environ["GUILD_PART02"]="1";os.environ["GUILD_PART03"]="1"
        suite.init()
        self.pwd=secrets.token_urlsafe(24)
        portal.add_user("pres","president",self.pwd)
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
    def test_part3_new_routes_auth_and_legacy_gate(self):
        for p in ("/api/contracts","/api/objects"):self.assertEqual(self.call(p)[0],401)
        status,data=self.call("/api/login",body={"login":"pres","password":self.pwd})
        self.assertEqual(status,200,data);token=json.loads(data)["token"]
        for p in ("/api/contracts","/api/objects","/api/organizations"):
            status,body=self.call(p,token);self.assertEqual(status,200,body)
            self.assertEqual(json.loads(body)["total"],0)
        code,body=self.call("/api/suite/dashboard",token);self.assertEqual(code,200,body)
        self.assertTrue(json.loads(body)["part03"])
        for p in ("/api/records?registry=4","/api/member","/legacy-portal","/module/completion","/api/security","/api/suite/account"):
            self.assertIn(self.call(p,token)[0],(403,404),p)
        self.assertEqual(self.call("/api/contracts",token,{"title":"No mutation","data":{},"reason":"test"})[0],403)
        self.assertEqual(self.call("/api/logout",token,{})[0],200)
        self.assertEqual(self.call("/api/contracts",token)[0],401)
    def test_actual_http_member_draft_review_and_shared_object_projection(self):
        import organization, contracts, member
        for login,role in [('m1','member'),('m2','member'),('ka','kau'),('ka2','kau'),('kb','kau')]:
            portal.add_user(login,role,self.pwd)
        with app.connect() as c:
            a=organization.seed(c,'Учебная Альфа',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            b=organization.seed(c,'Учебная Бета',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика','quality':'подтверждено'})
            for login,id in [('m1',a),('m2',b)]:member.bind(c,login,id,True)
            for login,id in [('m1',a),('m2',b),('ka',a),('ka2',a),('kb',b)]:organization.grant_scope(c,login,id)
            demo=contracts.seed_demo(c,a,b,'ka','kb','m1','m2')
        def login(l):
            status,raw=self.call('/api/login',body={'login':l,'password':self.pwd})
            self.assertEqual(status,200,raw)
            return json.loads(raw)['token']
        def ok(path,t,body=None,expected=200):
            status,raw=self.call(path,t,body)
            self.assertEqual(status,expected,(path,raw))
            return json.loads(raw)
        ma=login('m1'); ka=login('ka'); pres=login('pres')
        ca,cb,cc=demo['contracts']; shared=demo['objects'][0]
        obj=ok(f'/api/objects/{shared}',ma)
        self.assertEqual({x['id'] for x in obj['contracts']},{ca,cb})
        self.assertEqual({x['title'] for x in obj['participants']},{'Учебная Альфа','Учебная Бета'})
        self.assertEqual(self.call(f'/api/contracts/{cc}',ma)[0],404)
        self.assertEqual(self.call(f'/api/contracts/{cc}',pres)[0],200)
        draft=ok('/api/contracts',ma,{'title':'Учебное строительство','data':{'source':'Учебный ввод','organization':a,'number':'DEMO-HTTP','date':'2027-01-01','subject':'Работы','customer':'Учебный заказчик','price':'1200.00','currency':'RUB','start':'2027-01-01','end':'2027-05-01'},'reason':'Черновик'},201)
        route=f"/api/contracts/{draft['id']}"
        draft=ok(route+'/files',ma,{'version':draft['version'],'name':'evidence.txt','mime':'text/plain','content_b64':'YWJj','visibility':'member','reason':'Учебный документ'})
        fd=draft['files'][-1]['id'];status,raw=self.call(route+f'/files/{fd}',ma);self.assertEqual((status,raw),(200,b'abc'))
        draft=ok(route+'/submit',ma,{'version':draft['version'],'reason':'Проверка'})
        self.assertEqual(self.call(route+'/review',ka,{'version':draft['version'],'action':'confirm','reason':'Объект не указан'})[0],409)
        draft=ok(route+'/review',ka,{'version':draft['version'],'action':'return','reason':'Уточните описание работ'})
        received=ok(route,ma)
        self.assertEqual(received['workflow'],'returned')
        self.assertIn('Уточните описание работ', [x.get('reason') for x in received['history']])
        received=ok(route+'/edit',ma,{'version':received['version'],'changes':{'subject':'Уточнённые учебные работы'},'reason':'Исправление участником'})
        draft=ok(route+'/submit',ma,{'version':received['version'],'reason':'Повторная проверка'})
        draft=ok(route+'/links',ka,{'version':draft['version'],'action':'add','object_id':shared,'reason':'Подтверждённая связь'})
        draft=ok(route+'/review',ka,{'version':draft['version'],'action':'confirm','reason':'Проверено'})
        self.assertEqual(draft['workflow'],'confirmed')
        self.assertEqual(draft['data']['original_price'],'1200.00')
        self.assertEqual(self.call(route+'/edit',ma,{'version':draft['version'],'changes':{'price':'9999'},'reason':'Запрет'})[0],403)
        self.assertEqual(ok(route,pres)['data']['price'],'1200.00')
        self.assertEqual(ok('/api/contracts?org='+str(b),ma)['total'],0)
    def test_part2_does_not_expose_part3_routes(self):
        os.environ.pop("GUILD_PART03",None)
        status,data=self.call("/api/login",body={"login":"pres","password":self.pwd});self.assertEqual(status,200)
        t=json.loads(data)["token"]
        self.assertIn(self.call("/api/contracts",t)[0],(403,404))
        self.assertIn(self.call("/api/objects",t)[0],(403,404))
        d=json.loads(self.call("/api/suite/dashboard",t)[1])
        self.assertFalse(d.get("part03",False))

if __name__=="__main__":unittest.main()
