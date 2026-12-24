"""Non-production regression checks: 55 schema fixtures, 28 roles, HTTP and load."""
import sys, pathlib, tempfile, time, threading, json, concurrent.futures, urllib.request, urllib.error, urllib.parse, sqlite3, os, secrets, statistics
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import wizard as w
from http.server import ThreadingHTTPServer
def run():
 results={"checks":{},"defects":[]}
 def result(key,ok,details=None):
  results["checks"][key]={"passed":bool(ok),"details":details}
  print(key, "PASS" if ok else "FAIL",details,flush=True)
 with tempfile.TemporaryDirectory(prefix="guild-full-audit-") as tmp:
  work=w.prepare(pathlib.Path(tmp)/"work");password=secrets.token_urlsafe(24);db=w.init(work,password)
  app,admin,portal=w.bind(db)
  import member, automation
  roles=portal.ROLES
  with app.connect() as c:
   a,b=[r[0] for r in c.execute("SELECT id FROM entries WHERE registry=1 ORDER BY id")]
  for k in roles:
   portal.add_user("audit-"+k,k,password)
  with app.connect() as c:
   member.bind(c,"audit-member",a,True)
  portal.add_user("audit-member-b","member",password)
  with app.connect() as c:member.bind(c,"audit-member-b",b,True)
  ids={}; pending=dict(app.S); schema_fail={}
  while pending:
   progressed=False
   for reg,s in list(pending.items()):
    required=[f for f in s["fields"] if f["required"]]
    if any(f["type"]=="ref" and f["target"] not in ids for f in required):continue
    values={"text":"AUDIT-TEST","date":"2027-01-01","int":1,"money":"1.00"}
    d={f["key"]:ids[f["target"]] if f["type"]=="ref" else f"{values[f['type']]}-{reg}-{f['key']}" if f["type"]=="text" else values[f["type"]] for f in required}
    try:
     with app.connect() as c:ids[reg]=app.create(c,{"registry":reg,"title":f"АУДИТ-{reg}","source":"synthetic audit","data":d})
    except Exception as e:schema_fail[reg]=str(e)
    pending.pop(reg);progressed=True
   if not progressed:break
  result("schema_create",len(ids)==55,{"tested":len(ids),"expected":55,"errors":schema_fail,"not_built":list(pending)})
  # Member membership checks interpret registry 3 as exclusion. Remove only synthetic fixture via rollback-independent fresh separate org? Fixture linked to ids[1], not member a.
  server=ThreadingHTTPServer(("127.0.0.1",0),admin.Handler)
  th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
  base=f"http://127.0.0.1:{server.server_port}"
  def call(path,token=None,body=None):
   h={"Content-Type":"application/json"}
   if token:h["Authorization"]="Bearer "+token
   req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=h)
   try:
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=30) as r:
     raw=r.read();return r.status,raw
   except urllib.error.HTTPError as e:return e.code,e.read()
  def j(path,token=None,body=None):
   s,b=call(path,token,body);return s,json.loads(b)
  try:
   pages=["/","/workflow","/control","/finance","/governance","/ai","/member","/staff","/workspace","/sed","/sed6","/management","/automation","/completion","/admin-config"]
   bad=[(p,call(p)[0]) for p in pages if call(p)[0]!=200]
   result("http_pages",not bad,{"tested":len(pages),"errors":bad})
   endpoints=["/api/me","/api/registries","/api/records?registry=1","/api/workflow","/api/control","/api/finance","/api/governance","/api/ai","/api/security","/api/member","/api/lk/requests","/api/staff","/api/workspace","/api/sed","/api/management","/api/automation","/api/admin-config","/api/admin-health"]
   unauth_bad=[]
   for ep in endpoints:
    status,_=call(ep)
    if status not in (401,403):unauth_bad.append((ep,status))
   result("unauthenticated_denial",not unauth_bad,{"tested":len(endpoints),"errors":unauth_bad})
   tokens={}; login_bad=[]
   for k in roles:
    status,data=j("/api/login",body={"login":"audit-"+k,"password":password})
    if status==200:tokens[k]=data["token"]
    else:login_bad.append((k,status))
   result("role_login",not login_bad and len(tokens)==28,{"tested":len(tokens),"errors":login_bad})
   bad=[];tested=0
   for k,t in tokens.items():
    for reg in app.S:
     status,data=j(f"/api/records?registry={reg}",t);tested+=1
     expect=403 if k=="member" or reg not in roles[k]["read"] else 200
     if status!=expect:bad.append((k,reg,status,expect))
     elif status==200 and roles[k]["restricted"] and data:bad.append((k,reg,"unexpected records"))
   result("registry_role_matrix",not bad,{"tested":tested,"errors":bad[:25],"total_errors":len(bad)})
   # 28 roles x permission check for malformed write; approved role should receive validation 400, forbidden role 403.
   bad=[];tested=0
   for k,t in tokens.items():
    for reg in app.S:
     status,_=j("/api/records",t,{"registry":reg,"title":"","source":"","data":{}});tested+=1
     expect=400 if k!="member" and reg in roles[k]["write"] and not roles[k]["restricted"] else 403
     if status!=expect:bad.append((k,reg,status,expect))
   result("registry_write_matrix",not bad,{"tested":tested,"errors":bad[:25],"total_errors":len(bad)})
   # Direct member cabinet isolation
   s1,d1=j("/api/member",tokens["member"])
   sb,dbb=j("/api/login",body={"login":"audit-member-b","password":password});tb=dbb["token"]
   s2,d2=j("/api/member",tb)
   text1=json.dumps(d1,ensure_ascii=False);text2=json.dumps(d2,ensure_ascii=False)
   result("member_isolation",s1==s2==200 and "Организация А" in text1 and "Организация Б" not in text1 and "Организация Б" in text2 and "Организация А" not in text2,{"statuses":[s1,s2]})
   t=tokens["uit"]
   # Staged import idempotence; collision with changed data rejected.
   payload={"source":"registry","external_id":"DEMO-AUDIT","record":{"registry":1,"title":"AUDIT","source":"demo","data":{"inn":"DEMO","registry_number":"AUDIT-STAGE"}}}
   x,y=j("/api/workspace/stage",t,payload); xx,yy=j("/api/workspace/stage",t,payload)
   payload["record"]["title"]="changed";z,_=j("/api/workspace/stage",t,payload)
   result("staged_import_idempotence",x==xx==200 and y==yy and z==400,{"statuses":[x,xx,z]})
   # Confirm external AI disabled for offline mode (must not call network).
   os.environ.pop("GUILD_AI_ENDPOINT",None);os.environ.pop("GUILD_AI_MODEL",None);os.environ.pop("GUILD_AI_KEY",None)
   s,data=j("/api/workspace/ai",t,{"topic":"quality"})
   result("ai_offline_default",s==200 and data.get("result",{}).get("mode")=="disabled",{"status":s})
   # Case-insensitive Cyrillic (currently SQLite lower() is ASCII only).
   t=tokens["president"]
   s,data=j("/api/records?registry=1&q="+urllib.parse.quote("организация а"),t)
   result("cyrillic_search",s==200 and any("Организация А" in x["title"] for x in data),{"status":s,"matching":len(data) if isinstance(data,list) else 0})
   # Registry counts > 1000: use 1100 synthetic records, ensure paging works.
   with app.connect() as c:
    for i in range(1100):app.create(c,{"registry":1,"title":f"НАГРУЗКА {i:04d}","source":"audit-load","data":{"registry_number":f"LOAD-{i}","inn":f"LOAD-{i}"}})
   s,p1=j("/api/records?registry=1&limit=1000&offset=0",t)
   ss,p2=j("/api/records?registry=1&limit=1000&offset=1000",t)
   with app.connect() as c:count=c.execute("SELECT count(*) FROM entries WHERE registry=1").fetchone()[0]
   result("pagination",s==ss==200 and len(p1)+len(p2)==count and len({x["id"] for x in p1+p2})==count,{"total":count,"first":len(p1),"second":len(p2)})
   negatives=[]
   for arg in ["limit=0","limit=1001","limit=x","offset=-1","offset=10000001"]:
    if call("/api/records?registry=1&"+arg,t)[0]!=400:negatives.append(arg)
   result("invalid_pagination",not negatives,{"tested":5,"errors":negatives})
   with app.connect() as c:c.execute("INSERT INTO scope(login,entry_id) VALUES(?,?)",("audit-project",a))
   s,scoped=j("/api/records?registry=1&limit=1&offset=0",tokens["project"])
   result("restricted_old_record",s==200 and len(scoped)==1 and scoped[0]["id"]==a and scoped[0]["data"]=={},{"status":s})
   s,data=j("/api/me",tokens["member"])
   result("member_identity",s==200 and data.get("role",{}).get("id")=="member",{"status":s})
   # Confirm offline mode remains disabled even with inherited dummy configuration.
   os.environ["GUILD_AI_ENDPOINT"]="https://example.invalid";os.environ["GUILD_AI_MODEL"]="dummy";os.environ["GUILD_AI_KEY"]="dummy"
   try:
    s,data=j("/api/workspace/ai",tokens["uit"],{"topic":"quality"})
    result("ai_offline_with_env",s==200 and data.get("result",{}).get("mode")=="disabled",{"status":s})
   finally:
    for key in ["GUILD_AI_ENDPOINT","GUILD_AI_MODEL","GUILD_AI_KEY"]:os.environ.pop(key,None)
   s,data=j("/api/admin-config",tokens["uit"],{"name":"audit-full","kind":"report","payload":{"registry":1,"fields":["id","title"]}})
   ss,report=j("/api/config-report",t,{"name":"audit-full"})
   result("report_complete",s==ss==200 and isinstance(report,list) and len(report)==count,{"expected":count,"actual":len(report) if isinstance(report,list) else 0,"status":ss})
   def request(i):
    start=time.perf_counter();status,_=call("/api/records?registry=1&limit=30&offset="+str(i%10*30),t)
    return status,(time.perf_counter()-start)*1000
   start=time.perf_counter()
   with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:r=list(pool.map(request,range(300)))
   timings=sorted(x[1] for x in r)
   result("concurrent_reads",all(x[0]==200 for x in r),{"requests":len(r),"workers":10,"records":count,"p50_ms":round(statistics.median(timings),1),"p95_ms":round(timings[int(.95*len(timings))-1],1),"total_s":round(time.perf_counter()-start,2),"non_200":sum(x[0]!=200 for x in r)})
   # Backup filled database, check count and integrity.
   bp,info=w.backup(work,db);restored=w.restore_test(work,db)
   result("filled_backup_restore",w.health(restored)==w.health(db)==w.health(bp),w.health(restored))
   bad=[]
   for role,t in tokens.items():
    s,_=j("/api/logout",t,{})
    s2,_=j("/api/registries",t)
    if s!=200 or s2 not in (401,403):bad.append((role,s,s2))
   result("logout_revocation",not bad,{"tested":len(tokens),"errors":bad})
  finally:server.shutdown();server.server_close();th.join(timeout=10)
 return results
if __name__=="__main__":
 r=run();pathlib.Path(sys.argv[1] if len(sys.argv)>1 else "extended-results.json").write_text(json.dumps(r,ensure_ascii=False,indent=2));sys.exit(0 if all(x["passed"] for x in r["checks"].values()) else 1)
