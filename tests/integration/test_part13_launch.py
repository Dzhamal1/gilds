"""Isolation regression for the new local exchange + published-reference candidate."""
import os,pathlib,sqlite3,tempfile,unittest,sys
from unittest.mock import patch
import part2_launch as p
class Part13LaunchTests(unittest.TestCase):
 def test_exclusive_part13_marker_and_old_modes(self):
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
   db=pathlib.Path(t)/'13.sqlite'
   with sqlite3.connect(db) as c:
    c.execute('CREATE TABLE part13_training(marker TEXT PRIMARY KEY NOT NULL)')
    c.execute('INSERT INTO part13_training VALUES(?)',('gilds-part13-synthetic-v1',))
   p.validate_database(db,part13=True)
   for n in (9,10,11,12):
    with self.assertRaises(RuntimeError):p.validate_database(db,**{f'part{n}':True})
   p.configure_offline(db,part13=True)
   self.assertEqual({i for i in range(2,14) if os.environ.get(f'GUILD_PART{i:02}')=='1'},set(range(2,14)))
   p.configure_offline(db,part12=True)
   self.assertNotIn('GUILD_PART13',os.environ)

 def test_full_part13_http_reference_and_scoped_panels(self):
  import wizard as w,app,portal,suite,json,threading,access
  from http.server import ThreadingHTTPServer
  from urllib.request import Request,build_opener,ProxyHandler
  from urllib.error import HTTPError
  old=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t));prior,_=w.init_part12(work);prior_bytes=prior.read_bytes()
    db,creds=w.init_part13(work);self.assertEqual(prior.read_bytes(),prior_bytes);self.assertEqual(len(creds),len({x['login'] for x in creds}));self.assertEqual(len(creds),79)
    with self.assertRaises(RuntimeError):w.bind(db,part12=True)
    with self.assertRaises(RuntimeError):w.bind(prior,part13=True)
    w.bind(db,part13=True)
    restored=w.restore_training_check(work,db,part13=True);self.assertNotEqual(restored,db);self.assertEqual(w.health(restored),w.health(db))
    w.bind(db,part13=True)
    with app.connect() as c:
     self.assertEqual(c.execute("SELECT COUNT(*) FROM entries").fetchone()[0],17)
     ref_ids={r[0] for r in c.execute("SELECT json_extract(data,'$.inn') FROM entries WHERE registry=1")}
     sample=json.loads((w.ROOT/'data/reference13/organizations.json').read_text())['items']
     self.assertFalse(ref_ids&{o['inn'] for o in sample},'Real public organization must not be a synthetic operational entity')
    http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}));base='http://127.0.0.1:'+str(http.server_port)
    def call(path,token='',body=None):
     req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
     try:
      with opener.open(req,timeout=10) as r:return r.status,r.read()
     except HTTPError as e:
      with e:return e.code,e.read()
    def obj(path,token='',body=None):
     code,data=call(path,token,body);return code,json.loads(data)
    try:
     for url in ('/api/reference13/summary','/api/exchange13/sources','/api/monitor13/jobs','/api/assistants13/passports','/api/bulletin13/articles'):
      self.assertEqual(call(url)[0],401,url)
     self.assertEqual(call('/public')[0],404)
     tokens={};sections={}
     for x in creds:
      code,data=obj('/api/login',body={'login':x['login'],'password':x['password']});self.assertEqual(code,200,x['label'])
      token=data['token'];tokens[x['label']]=token
      code,data=obj('/api/suite/dashboard',token);self.assertEqual(code,200,(x['label'],data));self.assertTrue(data['part13']);self.assertEqual(data['role_id'],x['role'])
      code,data=obj('/api/workspace5/dashboard',token);self.assertEqual(code,200,(x['label'],data))
      sections[x['label']]={a['section'] for a in data['registries']}
     pres=tokens['Президент'];apu=tokens['АПУ А'];member=tokens['Член А'];tech=tokens['УИТ'];finance=tokens['Главный бухгалтер']
     # The catalogue already offers settings to the President via API capabilities.
     for label,role_sections in sections.items():
      self.assertNotIn('assistants13-settings',role_sections,label)
     self.assertTrue({'assistants13-passports','assistants13-jobs'}<=sections['Президент'])
     self.assertIn('reference13-summary',sections['Президент']);self.assertIn('reference13-organizations',sections['АПУ А'])
     self.assertNotIn('reference13-organizations',sections['Член А']);self.assertNotIn('reference13-organizations',sections['УИТ'])
     code,data=obj('/api/reference13/summary',pres);self.assertEqual(code,200);self.assertEqual(len(data['metrics']),4);self.assertEqual(data['organizations_total'],40)
     code,data=obj('/api/reference13/summary',finance);self.assertEqual(code,200);self.assertEqual(len(data['metrics']),2)
     code,data=obj('/api/reference13/organizations?limit=100',apu);self.assertEqual(code,200,data);self.assertEqual(data['total'],40)
     self.assertTrue(all(x['membership_status'] is None and x['current_status_verified'] is False for x in data['items']))
     one=data['items'][0]['id'];self.assertEqual(call('/api/reference13/organizations/'+one,member)[0],404)
     self.assertEqual(call('/api/reference13/organizations',tech)[0],403)
     self.assertEqual(call('/api/reference13/organizations/'+one,pres,{'status':'active'})[0],405)
     code,docs=obj('/api/reference13/documents?limit=100',pres);self.assertEqual(code,200);self.assertEqual(docs['total'],84)
     doc=next(x for x in docs['items'] if x.get('local_file'));self.assertEqual(call('/api/reference13/documents/'+doc['id']+'/file',pres)[0],200);self.assertEqual(call('/api/reference13/documents/'+doc['id']+'/file',tech)[0],404)
     code,passes=obj('/api/assistants13/passports',pres);self.assertEqual(code,200);self.assertEqual(len(passes['items']),26)
     self.assertTrue(all(x['can_toggle'] for x in passes['items']))
     code,member_passes=obj('/api/assistants13/passports',member);self.assertEqual(code,200)
     self.assertTrue(all(not x['can_toggle'] for x in member_passes['items']))
     settings={'version':passes['global']['version'],'passport_id':'all','enabled':False,'reason':'Учебная проверка прав'}
     self.assertEqual(call('/api/assistants13/settings',member,settings)[0],403)
     self.assertEqual(call('/api/assistants13/settings',pres,settings)[0],200)

     code,runs=obj('/api/monitor13/jobs',pres);self.assertEqual(code,200,runs);self.assertEqual({x['direction'] for x in runs['items']},{'bulletin','contracts','control','governance','management'})
     code,history=obj('/api/monitor13/history?period=7',pres);self.assertEqual(code,200);self.assertEqual(len(history['series']),7);self.assertTrue(any(x['successful'] is None for x in history['series']))
     code,src=obj('/api/exchange13/sources',tech);self.assertEqual(code,200);self.assertTrue(src['items'])
     self.assertEqual(call('/api/exchange13/sources',member)[0],403)
     self.assertEqual(call('/api/bulletin13/articles',tech)[0],200)
     # Revoked base President root cannot revive access via metadata/monitor grants.
     with app.connect() as c:
      preslogin=next(x['login'] for x in creds if x['label']=='Президент');c.execute("UPDATE access_appointments SET revoked_at=? WHERE login=? AND role='president'",(access.now(),preslogin))
     self.assertEqual(call('/api/reference13/summary',pres)[0],403)
    finally:http.shutdown();thread.join();http.server_close()
  finally:app.DB=old;portal.SESSIONS.clear()
if __name__=='__main__':unittest.main()
