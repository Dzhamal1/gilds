"""Проверка E1.3 через реальный HTTP, включая узкие роли."""
import os,pathlib,tempfile,threading,unittest,json
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from urllib.parse import quote

class EmployeeSearchHTTP(unittest.TestCase):
 def test_scope_and_navigation(self):
  import wizard as w, app,portal,suite
  previous=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    work=w.prepare(pathlib.Path(t));db,creds=w.init_part13(work);w.bind(db,part13=True)
    by_label={x['label']:x for x in creds}
    http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}));base='http://127.0.0.1:'+str(http.server_port)
    def call(path,token='',body=None):
     req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
     try:
      with opener.open(req,timeout=30) as r:return r.status,json.loads(r.read())
     except HTTPError as e:
      with e:return e.code,json.loads(e.read())
    def login(label):
     x=by_label[label];code,r=call('/api/login',body={'login':x['login'],'password':x['password']})
     self.assertEqual(code,200,r);return r['token']
    def search(token,q):
     code,data=call('/api/workspace5/search?q='+quote(q),token)
     self.assertEqual(code,200,data);self.assertLessEqual(len(data['items']),100);self.assertGreaterEqual(data['total'],len(data['items']))
     return data
    try:
     a=login('Кандидат А');b=login('Кандидат Б');pres=login('Президент');member=login('Член А')
     self.assertEqual(call('/api/workspace5/search?q=x')[0],401)
     self.assertEqual(call('/api/organizations',a)[0],403)
     self.assertEqual(call('/api/workspace5/organization/1',a)[0],403)
     result=search(a,'уЧЕБНЫЙ КАНДИДАТ А')
     matches=[r for r in result['items'] if r['section']=='membership7']
     self.assertEqual(len(matches),1,result)
     code,detail=call('/api/membership7/cases/'+str(matches[0]['id']),a);self.assertEqual(code,200,detail)
     self.assertFalse(any(r['section']=='membership7' for r in search(b,'Учебный кандидат А')['items']))
     self.assertEqual(call('/api/membership7/cases/'+str(matches[0]['id']),b)[0],404)
     self.assertFalse(any(r['section']=='membership7' for r in search(a,'учебное-заявление.txt')['items']))
     self.assertFalse(any(r['section']=='membership7' for r in search(member,'Учебный кандидат А')['items']))
     self.assertEqual(search(a,'')['items'],[])
     code,reference=call('/api/reference13/organizations?limit=1',pres);self.assertEqual(code,200)
     public=reference['items'][0]['legal_entity_name']
     self.assertTrue(any(r['section']=='reference13-organizations' for r in search(pres,public)['items']))
     self.assertFalse(any(r['section']=='reference13-organizations' for r in search(member,public)['items']))
     code,meetings=call('/api/governance12/meetings?limit=1',pres);self.assertEqual(code,200)
     if meetings['items']:
      title=meetings['items'][0]['title'];match=[r for r in search(pres,title)['items'] if r['section']=='governance12-meetings']
      self.assertTrue(match);self.assertEqual(call('/api/governance12/meetings/'+str(match[0]['id']),pres)[0],200)
     # A genuine mixed assignment: finance-domain listing remains available
     # to the finance mandate, but the central narrow legal cabinet blocks it.
     chief=login('Главный бухгалтер')
     code,obligations=call('/api/finance11/obligations?limit=1',chief);self.assertEqual(code,200,obligations)
     self.assertTrue(obligations['items'])
     term=obligations['items'][0]['reference']
     self.assertTrue(any(r['section']=='finance11-obligations' for r in search(chief,term)['items']))
     with app.connect() as c:
      c.execute('INSERT INTO legal10_narrow_accounts(login,reason) VALUES(?,?)',(by_label['Главный бухгалтер']['login'],'Синтетическое совмещение'))
     self.assertEqual(call('/api/finance11/obligations?limit=1',chief)[0],403)
     mixed=search(chief,term)
     self.assertFalse(any(r['section'].startswith('finance11-') for r in mixed['items']))
     self.assertFalse(any(r.startswith('finance11-') for r in mixed['sections']))

    finally:http.shutdown();thread.join();http.server_close()
  finally:app.DB=previous;portal.SESSIONS.clear()
