"""Part 8 isolated data/scope/precision regressions; no external I/O."""
import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,portal,organization as org,contracts as ct,access as ac
try:import portfolio8 as p8
except ImportError:p8=None

class Portfolio8Tests(unittest.TestCase):
 def setUp(self):
  self.assertIsNotNone(p8,'Portfolio8 backend is missing')
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);old=app.DB;app.DB=Path(temp.name)/'p8.sqlite';self.addCleanup(setattr,app,'DB',old)
  env=patch.dict(os.environ,{'GUILD_PART06':'1','GUILD_PART08':'1'});env.start();self.addCleanup(env.stop)
  ac.init();p8.init()
  roles={'ka':'kau','ka2':'kau','kb':'kau','kb2':'kau','pa':'president','u':'uit','ma':'member','mb':'member','apu':'apu'}
  self.users={k:{'login':k,'role':v} for k,v in roles.items()}
  for login,role in roles.items():portal.add_user(login,role,'synthetic-password-'+login)
  with app.connect() as c:
   self.a=org.seed(c,'Alpha',{'inn':'1234567894','registry_number':'DEMO-A','subject_type':'organization','source':'Синтетика'})
   self.b=org.seed(c,'Beta',{'inn':'1111111117','registry_number':'DEMO-B','subject_type':'organization','source':'Синтетика'})
   c.executemany('INSERT INTO member_accounts VALUES(?,?,1)',[('ma',self.a),('mb',self.b)])
   for login,id in [('ka',self.a),('ka2',self.a),('kb',self.b),('kb2',self.b),('ma',self.a),('mb',self.b),('apu',self.a)]:ac.seed_assignment(c,login,roles[login],'organization',id,approve=roles[login]=='kau')
   for login in ('pa','u'):ac.seed_assignment(c,login,roles[login],'global',None)
   self.demo=ct.seed_demo(c,self.a,self.b,'ka','kb','ma','mb')
   self.c1,self.c2,self.c3=self.demo['contracts'];self.o1=self.demo['objects'][0]
 def call(self,login,path,d=None,q=None):
  with app.connect() as c:
   return (p8.get(c,self.users[login],'/api/portfolio8/'+path,q or {}) if d is None else p8.post(c,self.users[login],'/api/portfolio8/'+path,d))[:2]
 def ok(self,login,path,d=None,q=None,status=200):
  code,r=self.call(login,path,d,q);self.assertEqual(code,status,r);return r
 def card(self,login='ka',path=None):return self.ok(login,path or f'contracts/{self.c1}')
 def proof(self,value,quality='confirmed',key='fact-01'):
  return {'value':value,'quality':quality,'source':'Синтетика','external_id':key,'observed_at':'2027-01-01','evidence':'Учебное подтверждение'}
 def propose(self,login,path,kind,changes,status=201):
  d=self.card(login,path);return self.ok(login,path+'/propose',{'version':d['version'],'base_version':d['base_version'],'kind':kind,'changes':changes,'reason':'Учебное основание'},status=status)
 def review(self,login,path,req,status=200,action='confirm'):
  d=self.card(login,path);return self.ok(login,path+f'/requests/{req["id"]}/review',{'version':d['version'],'base_version':d['base_version'],'action':action,'reason':'Учебная проверка'},status=status)
 def fact(self,login,reviewer,path,changes):
  req=self.propose(login,path,'facts',changes);return self.review(reviewer,path,req)
 def test_id_paging_projects_only_selected_portfolio_cards(self):
  with app.connect() as c:
   for i in range(120):
    owner=self.a if i%2 else self.b
    row=c.execute('INSERT INTO entries(registry,title,source,owner,status,data) VALUES(4,?,?,?,?,?)',(f'Extra {i}','Synthetic','Test','Черновик',json.dumps({'organization':owner,'number':f'P-{i}','source':'Synthetic'}))).lastrowid
    c.execute('INSERT INTO co_meta(entry_id,organization,author,editor,workflow,quality) VALUES(?,?,?,?,?,?)',(row,owner,'seed','seed','confirmed','подтверждено'))
  for login in ('pa','ka'):
   full=self.ok(login,'contracts',q={'limit':['200'],'order':['desc'],'workflow':['confirmed']})
   with patch.object(ct,'projection',wraps=ct.projection) as calls:
    page=self.ok(login,'contracts',q={'limit':['25'],'offset':['25'],'order':['desc']})
    self.assertLessEqual(calls.call_count,50)
   self.assertEqual(page['items'],full['items'][25:50]);self.assertEqual(page['total'],full['total'])
 def test_scope_and_confirmed_facts(self):
  path=f'contracts/{self.c1}';req=self.propose('ka',path,'facts',{'ikz':self.proof('1234567890'),'obligations':self.proof('123.45'),'limit':self.proof(None,'unknown')})
  self.assertEqual(self.card('ka',path)['facts'],{})
  self.review('ka',path,req,403);self.review('ka2',path,req)
  facts=self.card('ka',path)['facts'];self.assertEqual(facts['obligations']['value'],'123.45');self.assertEqual(facts['limit']['quality'],'unknown');self.assertIsNone(facts['limit']['value'])
  for login,resource,status in [('kb',path,404),('kb',f'objects/{self.o1}',404),('ma',path,403),('u',path,403),('apu',path,403)]:self.ok(login,resource,status=status)
  self.assertEqual(self.ok('kb','contracts',q={'q':['1234567890']})['total'],0)
  with app.connect() as c:
   self.assertIsNone(p8.facts_for(c,self.users['kb'],4,self.c1)); self.assertIsNone(p8.facts_for(c,self.users['kb'],5,self.o1))
   self.assertEqual(p8.facts_for(c,self.users['pa'],4,self.c1)['facts']['obligations']['value'],'123.45')
 def test_party_name_candidates_and_typed_link(self):
  path=f'contracts/{self.c1}';body={'entry_id':self.c1,'title':'Одинаковое имя','inn':'1234567890','source':'Синтетика','external_id':'PTY-A','reason':'Учебный ввод','evidence':'Учебная выписка'}
  first=self.ok('ka','parties',body,status=201); self.ok('ka','parties',body,status=409)
  second=self.ok('ka','parties',body|{'inn':'1111111111','external_id':'PTY-B'},status=201);self.assertNotEqual(first['id'],second['id'])
  self.ok('ka',f'parties/{first["id"]}/review',{'version':first['version'],'action':'confirm','reason':'Основание'},status=403)
  first=self.ok('ka2',f'parties/{first["id"]}/review',{'version':first['version'],'action':'confirm','reason':'Основание'})
  req=self.propose('ka',path,'party_link',{'party_id':first['id'],'relation_type':'customer','action':'link','source':'Синтетика','external_id':'link-1','observed_at':'2027-01-01','evidence':'Учебная ссылка'})
  self.review('ka2',path,req); detail=self.card('ka',path);self.assertEqual(detail['parties'][0]['party_id'],first['id']);self.assertEqual(detail['parties'][0]['relation_type'],'customer')
  self.assertEqual(self.ok('kb','parties',q={'q':['Одинаковое имя']})['total'],0);self.ok('kb',f'parties/{first["id"]}',status=404)
 def test_party_correction_preserves_identity_and_explicit_search(self):
  path=f'contracts/{self.c1}';body={'entry_id':self.c1,'title':'Заказчик старый','inn':'1234567890','source':'Синтетика','external_id':'PTY-C','reason':'Учебный ввод','evidence':'Учебная выписка'}
  party=self.ok('ka','parties',body,status=201);pid=party['id'];p=f'parties/{pid}'
  party=self.ok('ka2',p+'/review',{'version':party['version'],'action':'confirm','reason':'Основание'})
  req=self.ok('ka',p+'/propose',{'version':party['version'],'changes':{'title':'Заказчик уточнённый'},'reason':'Уточнение','evidence':'Учебная новая выписка'},status=201)
  self.assertEqual(self.ok('ka',p)['title'],'Заказчик старый')
  review={'version':party['version'],'action':'confirm','reason':'Проверено'}
  self.ok('ka',p+f'/requests/{req["id"]}/review',review,status=403)
  changed=self.ok('ka2',p+f'/requests/{req["id"]}/review',review);self.assertEqual(changed['title'],'Заказчик уточнённый');self.assertEqual(changed['external_id'],'PTY-C');self.assertEqual(changed['id'],pid)
  self.ok('ka',p+'/propose',{'version':changed['version'],'changes':{'external_id':'REPLACEMENT'},'reason':'X','evidence':'Y'},status=400)
  link=self.propose('ka',path,'party_link',{'party_id':pid,'relation_type':'customer','action':'link','source':'Синтетика','external_id':'link-c','observed_at':'2027-01-01','evidence':'Учебная ссылка'});self.review('ka2',path,link)
  self.assertEqual(self.ok('ka','contracts',q={'q':['УТОЧНЁННЫЙ']})['total'],1)
  self.assertEqual(self.ok('kb','contracts',q={'q':['УТОЧНЁННЫЙ']})['total'],0)
  self.assertEqual(self.ok('ka','parties',q={'q':['Заказчик']})['items'][0]['title'],'Заказчик уточнённый')
 def test_fact_precision_rejects_binary_float_and_party_proof_history(self):
  path=f'contracts/{self.c1}'
  self.propose('ka',path,'facts',{'obligations':self.proof(123.45)},400)
  self.propose('ka',path,'facts',{'volume':self.proof({'amount':123.45,'unit':'м³'})},400)
  party=self.ok('ka','parties',{'entry_id':self.c1,'title':'Proof','inn':'1234567890','source':'Синтетика','external_id':'PTY-PROOF','reason':'Учебно','evidence':'Первичное подтверждение'},status=201);p=f'parties/{party["id"]}'
  party=self.ok('ka2',p+'/review',{'version':party['version'],'action':'confirm','reason':'Проверено'})
  req=self.ok('ka',p+'/propose',{'version':party['version'],'changes':{'title':'Proof new'},'reason':'Уточнение','evidence':'Новое подтверждение'},status=201)
  revised=self.ok('ka2',p+f'/requests/{req["id"]}/review',{'version':party['version'],'action':'confirm','reason':'Проверено'})
  self.assertEqual(revised['history'][0]['changes']['evidence']['new'],'Первичное подтверждение');self.assertEqual(revised['history'][-1]['changes']['evidence'],{'old':'Первичное подтверждение','new':'Новое подтверждение'})
 def test_migration_conflict_stops_without_merging(self):
  with app.connect() as c:
   r=ct.raw(c,self.c1,4);values=ct.data(r);duplicate=c.execute('INSERT INTO entries(registry,title,source,owner,status,data) VALUES(4,?,?,?,?,?)',('Duplicate',values['source'],'КАУ','Черновик',json.dumps(values,ensure_ascii=False))).lastrowid
   c.execute('INSERT INTO co_meta(entry_id,organization,author,editor) VALUES(?,?,?,?)',(duplicate,self.a,'ka','ka'))
  with self.assertRaises(org.Reject) as exc:p8.init()
  self.assertEqual(exc.exception.status,409)
  with app.connect() as c:
   self.assertIsNotNone(ct.raw(c,duplicate,4));self.assertEqual(c.execute('SELECT count(*) FROM co_unique_keys').fetchone()[0],8)
 def test_repeat_comparison_decimal_cycle_scope_and_stale(self):
  p1,p2=f'contracts/{self.c1}',f'contracts/{self.c2}'
  for path,num,volume in [(p1,'P-1','100.125'),(p2,'P-2','101.250')]:
   self.fact('ka','ka2',path,{'procurement_number':self.proof(num),'volume':self.proof({'amount':volume,'unit':'м³'})})
  changes={'previous_id':self.c1,'source':'Синтетика','external_id':'repeat-1','observed_at':'2027-01-01','evidence':'Учебная сверка'}
  req=self.propose('ka',p2,'repeat',changes);self.review('ka2',p2,req)
  comp=self.ok('ka',p2+'/compare');self.assertEqual(comp['previous']['id'],self.c1);self.assertEqual(comp['previous']['difference']['price'],'1000.00');self.assertEqual(comp['previous']['difference']['volume'],'1.125')
  self.propose('ka',p1,'repeat',changes|{'previous_id':self.c2},409);self.propose('ka',p2,'repeat',changes|{'previous_id':self.c3},404)
  stale=self.propose('ka',p2,'facts',{'rnp':self.proof(True)})
  self.fact('ka','ka2',p2,{'bankruptcy':self.proof(False)})
  self.review('ka2',p2,stale,409)
  self.assertIsNone(self.card('ka',p2)['facts'].get('rnp'))
 def test_direct_repeat_partial_scope_and_stale_base_author(self):
  p1,p2=f'contracts/{self.c1}',f'contracts/{self.c2}'
  self.fact('ka','ka2',p1,{'procurement_number':self.proof('P-1')});self.fact('ka','ka2',p2,{'procurement_number':self.proof('P-2')})
  r=self.propose('ka',p2,'repeat',{'previous_id':self.c1,'source':'Синтетика','external_id':'R','observed_at':'2027-01-01','evidence':'Учебная сверка'});self.review('ka2',p2,r)
  portal.add_user('limited','kau','synthetic-password-limited');self.users['limited']={'login':'limited','role':'kau'}
  with app.connect() as c:ac.seed_assignment(c,'limited','kau','contract',self.c2)
  self.assertIsNone(self.ok('limited',p2+'/compare')['previous'])
  with app.connect() as c:
   one=p8.facts_for(c,self.users['limited'],4,self.c2);many=p8.facts_for_many(c,self.users['limited'],4,[self.c2])[0]
   self.assertEqual(one,many);self.assertIsNone(one['repeat']);self.assertNotIn('previous_contract',one['core'])
  req=self.propose('ka',p2,'facts',{'claims':self.proof(True)})
  with app.connect() as c:
   raw=ct.raw(c,self.c2,4);code,_=ct.post(c,self.users['ka'],f'/api/contracts/{self.c2}/edit',{'version':raw['version'],'changes':{'subject':'Уточнено'},'reason':'Учебно'});self.assertEqual(code,200)
  self.review('ka2',p2,req,409)
  req=self.propose('ka',p2,'facts',{'lawsuits':self.proof(True)})
  with app.connect() as c:c.execute("UPDATE access_appointments SET revoked_at=? WHERE login='ka'",(org.now(),))
  self.review('ka2',p2,req,403);self.assertNotIn('lawsuits',self.card('ka2',p2)['facts'])
 def test_checklist_missing_unknown_and_history(self):
  path=f'objects/{self.o1}';changes={'template_version':1,'items':{'psd':{'state':'available','source':'Синтетика','external_id':'obj-1','observed_at':'2027-01-01','evidence':'Учебный файл'},'ppr':{'state':'missing','source':'Синтетика','external_id':'obj-2','observed_at':'2027-01-01','evidence':'Проверен пакет'}}}
  r=self.propose('ka',path,'checklist',changes);self.review('ka2',path,r)
  checklist=self.card('ka',path)['checklist'];self.assertEqual(checklist['items']['psd']['state'],'available');self.assertEqual(checklist['items']['ppr']['state'],'missing');self.assertEqual(checklist['items']['pos']['state'],'unknown');self.assertEqual(checklist['counts']['missing'],1);self.assertNotIn('violation',json.dumps(checklist))
  self.assertEqual(len(self.card('ka',path)['checklist_history']),1)
 def test_batch_legacy_relations_preserve_scope_fields_and_bound_queries(self):
  with app.connect() as c:
   obj=ct.raw(c,self.o1,5)
   def relation_view(u):return (ct.linked(c,u,obj),ct.relation_history(c,u,obj),ct.participants(c,u,obj))
   def trace_view(u):
    seen=[];c.set_trace_callback(seen.append);value=relation_view(u);c.set_trace_callback(None);return value,len(seen)
   _,small=trace_view(self.users['pa'])
   r=ct.raw(c,self.c3,4)
   for i in range(120):
    d=ct.data(r)|{'source':'Учебные связи','external_id':f'REL-{i}','number':f'REL-{i}'};ct.validate(c,4,d);id=ct.insert(c,4,f'PRIVATE-B-{i}',d,'kb','Учебно','confirmed')
    lid=c.execute('INSERT INTO co_links(contract_id,object_id,started,author,reason,confirmed) VALUES(?,?,?,?,?,1)',(id,self.o1,org.now(),'kb','Учебная закрытая связь')).lastrowid
    ct.link_event(c,lid,1,'confirm','kb','SECRET-B')
   value,large=trace_view(self.users['pa']);self.assertGreater(len(value[0]),120);self.assertLessEqual(large,small+6)
   for login in ('pa','ka','kb','ma','mb','apu','u'):
    actual=relation_view(self.users[login])
    with patch.dict(os.environ,{'GUILD_PART08':'0'}):old=relation_view(self.users[login])
    self.assertEqual(actual,old,login)
   own=relation_view(self.users['ma']);self.assertNotIn('SECRET-B',json.dumps(own));self.assertNotIn('PRIVATE-B-',json.dumps(own))
 def test_batch_wrong_registry_legacy_link_is_not_projected(self):
  # A malformed imported pair is possible with old FK-only schema; prior projection ignored it.
  with app.connect() as c:
   c.execute('INSERT INTO co_links(contract_id,object_id,started,author,reason,confirmed) VALUES(?,?,?,?,?,1)',(self.c1,self.c2,org.now(),'ka','Учебная повреждённая связь'))
   r=ct.raw(c,self.c1,4);u=self.users['pa']
   actual=ct.linked(c,u,r)
   with patch.dict(os.environ,{'GUILD_PART08':'0'}):old=ct.linked(c,u,r)
   self.assertEqual(actual,old)
 def test_normalized_uniqueness_and_batch_queries(self):
  # The same casefolded Unicode source + exact stable ID identifies the same contract.
  with app.connect() as c:
   r=ct.raw(c,self.c1,4);d=ct.data(r)|{'source':'УЧЕБНЫЙ ИСТОЧНИК','external_id':'PART3-DEMO-C1','number':'NEW'}
   with self.assertRaises(org.Reject) as exc:ct.validate(c,4,d)
   self.assertEqual(exc.exception.status,409)
   trace=[];c.set_trace_callback(trace.append);p8.facts_for_many(c,self.users['pa'],4);c.set_trace_callback(None);before=len(trace)
   for i in range(120):
    d=ct.data(r)|{'source':'Учебная нагрузка','external_id':f'LOAD-{i}','number':f'LOAD-{i}'};ct.validate(c,4,d);ct.insert(c,4,f'Load {i}',d,'ka','Учебно','confirmed')
   trace=[];c.set_trace_callback(trace.append);items=p8.facts_for_many(c,self.users['pa'],4);c.set_trace_callback(None)
   self.assertEqual(len(items),123);self.assertLessEqual(len(trace),before+8)
   self.assertEqual(c.execute('SELECT count(*) FROM co_unique_keys').fetchone()[0],sum(2 for _ in range(123))+2,'each contract source and number/date, two object external IDs')

if __name__=='__main__':unittest.main()
