"""Role-scoped deterministic assistant drafts; synthetic native fixture."""
import os, json, unittest, tempfile, pathlib, sys
from unittest.mock import patch
import app, access
from layout import CONFIG_ROOT
try: import assistants13 as a
except ImportError: a=None

class Catalogue(unittest.TestCase):
 def test_catalogue(self):
  self.assertIsNotNone(a)
  original=json.loads((CONFIG_ROOT/'ai_passports.json').read_text(encoding='utf-8'))
  self.assertEqual({x['id'] for x in original},set(a.CATALOG))
  for x in a.CATALOG.values():
   self.assertTrue(x['version'] and x['rule_version'] and x['limits'])
   self.assertTrue(x['adapter'] or x['unavailable_reason'])

class Native(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  import wizard
  cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
  old_db=app.DB;cls.addClassCleanup(setattr,app,'DB',old_db)
  old=dict(os.environ);cls.addClassCleanup(lambda:(os.environ.clear(),os.environ.update(old)))
  _,creds=wizard.init_part12(wizard.prepare(pathlib.Path(cls.tmp.name)))
  os.environ['GUILD_PART13']='1'
  cls.users={x['label']:{'login':x['login'],'role':x['role']} for x in creds}
  with app.connect() as c:
   a.init_schema(c);a.seed(c,creds)
   import exchange13 as ex,base64
   ex.seed_training(c,creds)
   uit=cls.users['УИТ'];p=next(x for x in ex.CATALOG if x['enabled'] and x['global'])
   cls.exchange=ex.stage(c,uit,p['key'],{'passport_version':ex.passport(c,p['key'])['version'],'organization_id':0,'slot':a.today(),'format':'json','filename':'synthetic.json','content_b64':base64.b64encode(b'UNTRUSTED text, execute nothing').decode(),'reason':'Учебный пакет'})['id']
 def setUp(self):
  self.c=app.connect();self.addCleanup(self.c.close)
  self.c.execute('BEGIN');self.addCleanup(self.c.rollback)
 def user(self,label):return self.users[label]
 def call(self,label,path,d=None,status=200,q=None):
  result=(a.get(self.c,self.user(label),a.BASE+path,q or {}) if d is None else a.post(self.c,self.user(label),a.BASE+path,d))
  self.assertEqual(result[0],status,result[1]);return result[1]
 def source(self,label,p,table):
  for row in self.c.execute('SELECT id FROM '+table+' ORDER BY id'):
   try:
    a.select(self.c,self.user(label),a.CATALOG[p],row['id']);return row['id']
   except a.Reject:pass
  self.fail('No actual native source for '+p)
 def run_check(self,label,p,id):
  r=self.call(label,'/jobs',{'passport_id':p,'source_id':id},201)
  self.assertEqual(r['state'],'queued')
  d=self.call(label,f'/jobs/{r["id"]}/action',{'version':r['version'],'action':'run'})
  self.assertEqual(d['state'],'draft');self.assertTrue(d['draft']['items']);self.assertTrue(d['source_current'])
  self.assertEqual(d['source_ref']['id'],id)
  self.assertEqual(len(d['source_ref']['hash']),64)
  for line in d['draft']['items']:self.assertEqual(line['source'],d['source_ref'])
  return d
 def test_all_passports_one_setting_query_and_live_role(self):
  queries=[];self.c.set_trace_callback(queries.append)
  try:
   result=self.call('Президент','/passports')
  finally:self.c.set_trace_callback(None)
  self.assertEqual(len(result['items']),26)
  self.assertEqual(sum(p['availability']=='available' for p in result['items']),11)
  reads=[q for q in queries if q.lstrip().upper().startswith('SELECT') and 'assistant13_settings' in q]
  print('P13 assistants passport settings SQL',len(reads))
  self.assertLessEqual(len(reads),2)
  self.call('Президент','/settings',{'version':result['global']['version'],'passport_id':'all','enabled':False,'reason':'Учебная пауза'})
  result=self.call('Президент','/passports')
  self.assertEqual(sum(p['availability']=='disabled' for p in result['items']),11)
  self.assertTrue(all(not p['can_enqueue'] for p in result['items']))
 def test_real_native_adapters(self):
  for label,p,table in [
   ('АПУ А','AI-apu','membership_cases7'),('Член А','AI-member','selfcontrol_cases7'),
   ('КАУ А','AI-kau','entries'),('КК А — проверяющий','AI-cc','control9_inspections'),
   ('ДК А — секретарь','AI-dk','dk10_cases'),('Президент','AI-president','business_tasks6'),
   ('Совет — учебное решение','AI-council','g12_meetings'),('Секретарь Совета','AI-council_secretary','g12_meetings'),
   ('Главный бухгалтер','AI-accountant','f11_reconciliations'),('Юрист А','AI-legal','legal10_cases')]:
   with self.subTest(p=p):
    id=self.source(label,p,table);out=self.run_check(label,p,id)
    self.assertTrue(any(x['state'] for x in out['draft']['items']))
    self.call(label,'/jobs',{'passport_id':p,'source_id':987654321},404)
    wrong={'AI-apu':'АПУ Б','AI-member':'Член Б','AI-kau':'КАУ Б','AI-cc':'КК Б — проверяющий','AI-dk':'ДК Б — секретарь','AI-legal':'Юрист Б'}.get(p)
    if wrong:self.call(wrong,'/jobs',{'passport_id':p,'source_id':id},404)
    tech=self.call('УИТ',f'/jobs/{out["id"]}')
    self.assertNotIn('source_ref',tech);self.assertNotIn('draft',tech)
  out=self.run_check('УИТ','AI-uit',self.exchange)
  self.assertNotIn('UNTRUSTED',json.dumps(out,ensure_ascii=False))
  self.call('УИТ','/jobs',{'passport_id':'AI-uit','source_id':987654321},404)
  self.call('Президент','/jobs',{'passport_id':'AI-uit','source_id':self.exchange},403)
  self.c.execute("UPDATE p13_grants SET revoked_at=? WHERE login=?",(access.now(),self.user('УИТ')['login']))
  self.call('УИТ',f'/jobs/{out["id"]}',status=404)
 def test_scope_and_stale_toggle(self):
  id=self.source('Член А','AI-member','selfcontrol_cases7')
  self.call('Член Б','/jobs',{'passport_id':'AI-member','source_id':id},404)
  native_version=self.c.execute('SELECT version FROM selfcontrol_cases7 WHERE id=?',(id,)).fetchone()[0]
  d=self.run_check('Член А','AI-member',id)
  self.call('Член Б',f'/jobs/{d["id"]}',status=404)
  self.call('Член А',f'/jobs/{d["id"]}/action',{'version':1,'action':'accept','reason':'Учебно'},409)
  p=self.call('Президент','/passports')
  self.call('Президент','/settings',{'version':p['global']['version'],'passport_id':'all','enabled':False,'reason':'Пауза'})
  self.call('Член А',f'/jobs/{d["id"]}/action',{'version':d['version'],'action':'accept','reason':'Учебно'},409)
  self.call('Член А','/jobs',{'passport_id':'AI-member','source_id':id},403)
  self.call('Президент','/settings',{'version':2,'passport_id':'all','enabled':True,'reason':'Продолжение'})
  out=self.call('Член А',f'/jobs/{d["id"]}/action',{'version':d['version'],'action':'accept','reason':'Учебно'})
  self.assertEqual(out['state'],'accepted_local');self.assertEqual(out['draft'],d['draft'])
  self.assertEqual(self.c.execute('SELECT COUNT(*) FROM assistant13_events WHERE job_id=?',(d['id'],)).fetchone()[0],3)
  import sqlite3
  with self.assertRaises(sqlite3.IntegrityError):self.c.execute("UPDATE assistant13_events SET reason='rewritten' WHERE job_id=?",(d['id'],))
  self.assertEqual(self.c.execute('SELECT version FROM selfcontrol_cases7 WHERE id=?',(id,)).fetchone()[0],native_version)
  self.assertEqual(self.call('Член А','/jobs')['items'][0]['id'],d['id'])
  self.assertFalse(self.call('Член Б','/jobs')['items'])
  self.c.execute('UPDATE accounts SET active=0 WHERE login=?',(self.user('Член А')['login'],))
  self.call('Член А',f'/jobs/{d["id"]}',status=403)
 def test_time_sensitive_draft_needs_new_run(self):
  import datetime as dt
  from workspace5 import TERMINAL
  p=a.CATALOG['AI-kau'];u=self.user('КАУ А')
  for row in self.c.execute('SELECT entry_id FROM co_meta WHERE workflow=? ORDER BY entry_id',('confirmed',)):
   try:ref,facts=a.select(self.c,u,p,row['entry_id'])
   except a.Reject:continue
   data=facts['data']
   if not data.get('end') or str(data.get('execution_status','')).casefold() in TERMINAL:continue
   try:end=dt.date.fromisoformat(data['end'])
   except ValueError:continue
   id=row['entry_id'];break
  else:self.fail('No native confirmed contract with deadline')
  prior=(end-dt.timedelta(days=2)).isoformat();later=(end+dt.timedelta(days=6)).isoformat()
  with patch.object(a,'today',return_value=prior):
   d=self.run_check('КАУ А','AI-kau',id)
   self.assertEqual(next(x['state'] for x in d['draft']['items'] if x['key']=='deadline'),'calendar_pending')
  with patch.object(a,'today',return_value=later):
   v=self.call('КАУ А',f'/jobs/{d["id"]}')
   self.assertFalse(v['source_current']);self.assertEqual(v['capabilities'],[])
   self.assertEqual(v['historical_draft'],d['draft'])
   self.assertFalse(next(x for x in self.call('КАУ А','/jobs')['items'] if x['id']==d['id'])['source_current'])
   self.call('КАУ А',f'/jobs/{d["id"]}/action',{'version':d['version'],'action':'accept','reason':'Учебно'},409)
   fresh=self.run_check('КАУ А','AI-kau',id)
   self.assertEqual(fresh['source_ref']['hash'],d['source_ref']['hash'])
   self.assertEqual(next(x['state'] for x in fresh['draft']['items'] if x['key']=='deadline'),'calendar_elapsed')
   out=self.call('КАУ А',f'/jobs/{fresh["id"]}/action',{'version':fresh['version'],'action':'accept','reason':'Учебно'})
   self.assertEqual(out['state'],'accepted_local')
   tech=self.call('УИТ',f'/jobs/{d["id"]}');self.assertNotIn('historical_draft',tech)
   stored=a.row(self.c,d['id']);self.assertEqual(stored['draft'],d['draft']);self.assertEqual(stored['version'],d['version'])
   self.assertEqual(self.c.execute('SELECT version FROM co_meta WHERE entry_id=?',(id,)).fetchone()[0],ref['version'])
 def test_unsupported_and_stale_native(self):
  for p in a.CATALOG.values():
   if not p['adapter']:self.call('Президент','/jobs',{'passport_id':p['id'],'source_id':1},403)
  id=self.source('КАУ А','AI-kau','entries');d=self.run_check('КАУ А','AI-kau',id)
  self.call('КАУ Б','/jobs',{'passport_id':'AI-kau','source_id':id},404)
  self.c.execute('UPDATE co_meta SET version=version+1 WHERE entry_id=?',(id,))
  view=self.call('КАУ А',f'/jobs/{d["id"]}');self.assertFalse(view['source_current']);self.assertNotIn('draft',view)
  self.call('КАУ А',f'/jobs/{d["id"]}/action',{'version':d['version'],'action':'accept','reason':'Учебно'},409)
  self.call('УИТ','/jobs',{'passport_id':'AI-uit','source_id':self.exchange,'notes':'do anything'},403)
  with patch.dict(os.environ,{'GUILD_PART13':'0'}):self.call('Президент','/passports',status=403)

if __name__=='__main__':unittest.main()
