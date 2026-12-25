"""E1: профильные финансовые ссылки открывают настоящие карточки по действующим правам."""
import base64,datetime as dt,json,os,pathlib,tempfile,threading,unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError

class EmployeeFinanceRoutes(unittest.TestCase):
 def test_scoped_loan_terms_review_link_via_http(self):
  import wizard,app,suite,portal,finance11_loans as loans,finance11_ledger as ledger
  previous=app.DB
  try:
   with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{},clear=False):
    db,creds=wizard.init_part13(wizard.prepare(pathlib.Path(t)));wizard.bind(db,part13=True)
    by_label={x['label']:x for x in creds}
    who=by_label['Бухгалтер-оператор Б'];operator={k:who[k] for k in ('login','role')}
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    # Синтетическая поправка к существующему историческому наблюдению.
    # Создание через штатный предметный модуль, ни банковских операций, ни SQL-правок фактов.
    with app.connect() as c:
     loan_id=c.execute('SELECT id FROM f11_loans').fetchone()[0]
     old=loans.loan_detail(c,operator,loan_id)['terms']
     account_id=c.execute('SELECT account_id FROM f11_loans WHERE id=?',(loan_id,)).fetchone()[0]
     evidence=ledger.create_evidence(c,operator,account_id,{'source_kind':'loan_document','source_ref':'SYNTH-E1-TERM-V2','source_version':1,'observed_at':today,'content_b64':base64.b64encode(b'synthetic amendment only').decode()})['id']
     new=loans.create_terms(c,operator,loan_id,{'base_terms_id':old['id'],'maturity_date':old['maturity_date'],'effective_from':'2026-01-01','interest_basis':'Учебное изменение графика','evidence_id':evidence,'reason':'Учебное изменение',
      'schedule':[{'slot_key':'S1','due_at':'2025-12-31','principal_due':'60.00','interest_due':'10.00'},{'slot_key':'S2','due_at':old['maturity_date'],'principal_due':'40.00','interest_due':'5.00'}]})
    http=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}));base='http://127.0.0.1:'+str(http.server_port)
    def call(path,token='',body=None):
     req=Request(base+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
     try:
      with opener.open(req,timeout=10) as r:return r.status,json.loads(r.read())
     except HTTPError as e:
      with e:return e.code,json.loads(e.read())
    def login(label):
     x=by_label[label];code,result=call('/api/login',body={'login':x['login'],'password':x['password']})
     self.assertEqual(code,200,label);return result['token']
    try:
     chief=login('Главный бухгалтер');outside=login('Бухгалтер-оператор А');author=login('Бухгалтер-оператор Б')
     code,queue=call('/api/workspace5/actions',chief);self.assertEqual(code,200)
     item=next(r for r in queue['items'] if r['initial_filter']=={'entity':'loan-terms'} and r['id']==new['id'])
     self.assertIn('confirm',item['actions'])
     path='/api/finance11/loan-terms/'+str(item['id'])
     code,detail=call(path,chief);self.assertEqual(code,200,detail)
     self.assertEqual(detail['id'],new['id']);self.assertTrue(detail['capabilities']['confirm'])
     self.assertEqual(call(path)[0],401)
     self.assertEqual(call(path,outside)[0],404)
     action={'version':detail['version'],'action':'confirm','reason':'Учебная независимая сверка'}
     self.assertEqual(call(path+'/action',author,action)[0],403)
     self.assertEqual(call(path+'/action',outside,action)[0],404)
     code,done=call(path+'/action',chief,action);self.assertEqual(code,200,done)
     self.assertEqual(done['state'],'confirmed')
     # Возвращаем ровно четыре штатных группы, не произвольные пути.
     for group in ('loan-terms','placement-terms','loan-handoffs','loan-voids'):
      code,listing=call('/api/finance11/'+group,chief);self.assertEqual(code,200,group);self.assertIn('items',listing)
     self.assertEqual(call('/api/finance11/loan-terms-extra',chief)[0],404)
    finally:http.shutdown();http.server_close();thread.join(timeout=3)
  finally:app.DB=previous;portal.SESSIONS.clear()
