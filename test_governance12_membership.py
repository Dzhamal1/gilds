"""Actual fresh Part12 loopback HTTP admission with unified external protocol.
Only synthetic temporary records and read-only SQL fixture/final assertions.
The historical Part11 admission E2E is run separately for compatibility.
"""
import base64,datetime as dt,hashlib,json,os,pathlib,tempfile,threading,unittest,sys
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
sys.path.insert(0,str(pathlib.Path(__file__).parent/'source'))

class Governance12Membership(unittest.TestCase):
 def test_registered_source_and_exact_attestations_then_finance(self):
  import wizard,app,portal,suite,membership7,next12_integration,finance11_obligations as ob
  old=app.DB;server=None;thread=None
  t=dt.datetime.now(dt.timezone.utc).date();today=t.isoformat()
  why='Синтетическая локальная приёмка Part12, не юридическое действие'
  def enc(s):return base64.b64encode(s.encode('utf-8')).decode()
  def sha(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
  try:
   with tempfile.TemporaryDirectory(prefix='g12-membership-e2e-') as tmp,patch.dict(os.environ,{},clear=False):
    db,creds=wizard.init_part12(wizard.prepare(pathlib.Path(tmp)))
    by={x['label']:x for x in creds}
    with app.connect() as c:
     case=c.execute("SELECT id,inn,state FROM membership_cases7 WHERE title='Учебный кандидат А — неполный пакет'").fetchone()
     self.assertEqual(case['state'],'registered');cid,inn=case['id'],case['inn']
     accounts={r['alias']:r['id'] for r in c.execute('SELECT alias,id FROM f11_accounts')}
     rules={r['kind']:r['id'] for r in c.execute("SELECT id,kind FROM f11_rules WHERE rule_key IN ('TRAIN-ENTRY','TRAIN-VV-2','TRAIN-ODO-1')")}
     roster=[dict(r) for r in c.execute("SELECT id,person_key FROM g12_mandates WHERE organ='council' ORDER BY id")]
    server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    opener=build_opener(ProxyHandler({}));base='/api/governance12';fin='/api/finance11';path='/api/membership7/cases/'+str(cid)
    def call(p,token='',data=None):
     q=Request(f'http://127.0.0.1:{server.server_port}'+p,data=None if data is None else json.dumps(data).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
     try:
      with opener.open(q,timeout=10) as r:return r.status,json.loads(r.read())
     except HTTPError as e:
      with e:return e.code,json.loads(e.read())
    def ok(p,token='',data=None,status=200):
     code,r=call(p,token,data);self.assertEqual(code,status,(p,r.get('error')));return r
    def login(label):
     x=by[label];return ok('/api/login',data={'login':x['login'],'password':x['password']})['token']
    candidate,foreign,apu,kk,council,chair,secretary,accountant,uit,operator,chief=(login(name) for name in ('Кандидат А','Кандидат Б','АПУ А','КК — проверка членства','Совет — учебное решение','Президент','Секретарь Совета','Бухгалтер — подтверждение платежей','УИТ','Бухгалтер-оператор — дела членства','Главный бухгалтер'))
    chair_login=by['Президент']['login'];sec_login=by['Секретарь Совета']['login']
    def action(token,name,state=None,**extra):
     r=ok(path,token);r=ok(path+'/action',token,{'version':r['version'],'action':name,'reason':why}|extra)
     if state:self.assertEqual(r['state'],state)
     return r
    def deny(token,name,expected,**extra):
     r=ok(path,token);v=r['version'];code,ans=call(path+'/action',token,{'version':v,'action':name,'reason':why}|extra)
     self.assertIn(code,expected,ans);self.assertEqual(ok(path,token)['version'],v)
    def upload(token,key,content=None,req=None):
     r=ok(path,token);d={'version':r['version'],'name':'g12-'+key+'.txt','mime':'text/plain','content_b64':enc(content or 'Вымышленный файл '+key),'reason':why,'visibility':'applicant' if req else 'internal'}
     if req:d['requirement_id']=req
     out=ok(path+'/files',token,d)
     return next(f['id'] for f in out['files'] if f['name']==d['name'])
    action(apu,'return','returned');action(candidate,'revise','returned',changes={'levels':{'level_vv':2,'level_odo':1}})
    ids={r['id']:upload(candidate,r['id'],req=r['id']) for r in ok(path,candidate)['requirements'] if r['applicable']}
    self.assertEqual(set(ids),{'application','identity','qualification','odo'})
    action(candidate,'submit','submitted');action(apu,'register','registered')
    for req,f in ids.items():action(apu,'requirement','registered',requirement_id=req,file_id=f,status='verified')
    action(apu,'check','checked',result='pass',evidence_id=upload(apu,'apu'))
    action(kk,'kk_confirm','kk_confirmed',result='pass',evidence_id=upload(kk,'kk'))
    amounts={'entry_fee':'100.00','vv':'200.00','odo':'100.00'}
    protocol='Учебный внешний протокол G12: точные байты'
    chproof='Учебное удостоверение председательствующего G12'
    secproof='Учебное удостоверение секретаря G12'
    wrong=upload(council,'wrong-protocol','Не тот протокол')
    right=upload(council,'protocol-copy',protocol)
    deny(council,'council_decide',{400,403,409},outcome='approve',decision_number='OLD',registry_number='OLD',evidence_id=right,meeting={'mode':'in_person','total':7,'present':4,'yes':3,'no':1,'abstain':0,'chair_login':chair_login,'chair_vote':'yes'},payment_requirements=amounts)
    # The canonical external record has seven seats and one invalid and one
    # nonvoting participant. Old simplified membership tally would reject it.
    def sealed(tag,src,extension=None,outcome='approve',texts=None,points_count=1):
     question_kind='membership_payment_extension' if extension else 'membership_accept'
     payload={'outcome':outcome,'decision_number':'G12-MEMBER-'+tag,'registry_number':'G12-TRAIN-REG','payment_requirements':amounts}
     if extension:payload['new_deadline']=extension
     protocol_text,chair_text,secretary_text=texts or (protocol,chproof,secproof)
     m=ok(base+'/meetings',secretary,{'organ':'council','format':'in_person','title':'Учебное вступление '+tag,'scheduled_at':today+'T12:00:00+03:00','convened_on':(t-dt.timedelta(days=10)).isoformat(),'reason':why,'initiative':'president'},201)
     mp=base+'/meetings/'+str(m['id'])
     m=ok(mp+'/action',secretary,{'version':m['version'],'action':'agenda','reason':why,'items':[{'kind':question_kind,'title':'Учебное решение о членстве'}]})
     proofs={}
     for kind in ('roster','notice','pre_materials','materials','protocol','chair_signature','secretary_signature'):
      actor=chair if kind=='chair_signature' else secretary
      content={'protocol':protocol_text,'chair_signature':chair_text,'secretary_signature':secretary_text}.get(kind,'Учебный '+tag+' '+kind)
      observed=(t-dt.timedelta(days=6)).isoformat() if kind in {'roster','notice','pre_materials'} else today
      m=ok(mp+'/evidence',actor,{'version':m['version'],'kind':'signature' if kind.endswith('signature') else kind,'name':kind+'.txt','observed_on':observed,'content_b64':enc(content),'reason':why},201)
      proofs[kind]=m['evidence_id']
     m=ok(mp+'/action',chair,{'version':m['version'],'action':'convene','reason':why})
     seat=next(x for x in roster if x['person_key']==chair_login)
     attendees=[seat]+[x for x in roster if x['id']!=seat['id']][:5]
     self.assertEqual(len(attendees),6)
     ref={'module':'membership7','id':cid}
     record={'meeting_id':m['id'],'meeting_version':m['version'],'protocol_number':'G12-MEMBER-'+tag,'held_on':today,'chair_login':chair_login,'secretary_login':sec_login,'chair_mandate_id':seat['id'],'protocol_evidence_id':proofs['protocol'],'materials_evidence_id':proofs['materials'],'notice_evidence_id':proofs['notice'],'pre_materials_evidence_id':proofs['pre_materials'],'roster_evidence_id':proofs['roster'],'attendance':[{'mandate_id':x['id']} for x in attendees],'questions':[{'agenda_id':1,'yes':4,'no':0,'abstain':0,'invalid':1,'not_voted':1,'recused':[],'chair_vote':None,'outcome':'approved','source_ref':ref,'source_version':src['version'],'source_sha256':src['sha256'],'source_payload':payload,'points':[{'kind':'profile_handoff','title':'Учебное применение решения','body':'Передать удостоверенную запись в профиль членства','requires_execution':True} for _ in range(points_count)]}],'reason':why}
     q=ok(base+'/records',secretary,record,201);rp=base+'/records/'+str(q['id'])+'/action'
     q=ok(rp,chair,{'version':q['version'],'action':'attest_chair','reason':why,'evidence_id':proofs['chair_signature']})
     q=ok(rp,secretary,{'version':q['version'],'action':'attest_secretary','reason':why,'evidence_id':proofs['secretary_signature']})
     self.assertEqual(q['state'],'sealed')
     return ok(base+'/decisions/'+str(q['decisions'][0]['id']),council)
    srcp=base+'/sources/membership7/'+str(cid)
    batch=sealed('BATCH',ok(srcp,secretary),points_count=100)
    with app.connect() as c:
     import governance12_execution as execution
     for label in ('Президент','Секретарь Совета','Кандидат А'):
      u={k:by[label][k] for k in ('login','role')};traces=[]
      for limit in (1,100):
       sql=[];c.set_trace_callback(sql.append)
       try:code,page=execution.get(c,u,execution.BASE,{'limit':[str(limit)]})
       finally:c.set_trace_callback(None)
       self.assertEqual(code,200,page)
       traces.append(sum(x.lstrip().upper().startswith('SELECT') for x in sql))
       if label=='Кандидат А':self.assertEqual(page['total'],0)
       else:self.assertEqual(len(page['items']),limit)
      self.assertLessEqual(traces[1],traces[0]+5,(label,traces))
      print('Part12 actual sealed execution SQL 1→100',label,traces)
     # Issue 100 real sealed points in a synthetic savepoint; measure the
     # participant projection (all exact named tasks) and then roll back only
     # this performance fixture segment so the original case scenario continues.
     c.execute('SAVEPOINT assigned_page_probe')
     try:
      puser={k:by['Президент'][k] for k in ('login','role')};euser={k:by['АПУ А'][k] for k in ('login','role')};ctuser={k:by['КАУ А — второй проверяющий'][k] for k in ('login','role')}
      draft_ids=[x[0] for x in c.execute('SELECT id FROM governance12_task_drafts WHERE decision_id=? ORDER BY id',(batch['id'],))]
      self.assertEqual(len(draft_ids),100)
      for draft_id in draft_ids:
       code,assigned_row=execution.post(c,puser,execution.BASE+'/'+str(draft_id)+'/action',{'version':1,'action':'assign','reason':why,'executor':euser,'controller':ctuser,'deadline':(t+dt.timedelta(days=15)).isoformat(),'description':'Учебная проверка пакетной проекции'})
       self.assertEqual(code,200,assigned_row)
      for u in (euser,ctuser):
       traces=[]
       for limit in (1,100):
        sql=[];c.set_trace_callback(sql.append)
        try:code,page=execution.get(c,u,execution.BASE,{'limit':[str(limit)]})
        finally:c.set_trace_callback(None)
        self.assertEqual(code,200,page);self.assertEqual(len(page['items']),limit)
        traces.append(sum(x.lstrip().upper().startswith('SELECT') for x in sql))
        for item in page['items']:
         self.assertIsNone(item['body']);self.assertIsNone(item['source_ref']);self.assertIsNone(item['decision_sha256'])
       self.assertLessEqual(traces[1],traces[0]+5,traces)
       item=page['items'][0];code,detail=execution.get(c,u,execution.BASE+'/'+str(item['id']),{})
       self.assertEqual(code,200);self.assertEqual(item['capabilities'],detail['capabilities'])
       print('Part12 actual assigned participant SQL 1→100',u['role'],traces)
     finally:c.execute('ROLLBACK TO assigned_page_probe');c.execute('RELEASE assigned_page_probe')
    stale=sealed('STALE',ok(srcp,secretary))
    upload(council,'later-material','Учебное изменение версии после старого протокола')
    deny(council,'council_decide',{409},governance_decision_id=stale['id'],evidence_id=right)
    src=ok(srcp,secretary);decision=sealed('CURRENT',src)
    self.assertEqual(decision['meeting']['invalid'],1);self.assertEqual(decision['meeting']['not_voted'],1)
    self.assertEqual(decision['protocol_sha256'],sha(protocol))
    deny(council,'council_decide',{409},governance_decision_id=decision['id'],evidence_id=wrong)
    deny(council,'council_decide',{404,409},governance_decision_id=decision['id']+99999,evidence_id=right)
    deny(council,'council_decide',{409},governance_decision_id=decision['id'],evidence_id=right,version=src['version']-1)
    # Simulate the profile clerk opening the recorded decision the next day.
    # Only membership's clock is shifted; the sealed event date remains actual.
    with patch.object(membership7,'today',lambda:(t+dt.timedelta(days=1)).isoformat()):
     approved=action(council,'council_decide','council_recorded',governance_decision_id=decision['id'],evidence_id=right)
    self.assertEqual(approved['decision']['decision_date'],today)
    self.assertEqual(approved['decision']['meeting']['invalid'],1)
    self.assertEqual(approved['decision']['meeting']['not_voted'],1)
    with app.connect() as c:
     applied=next12_integration.profile_application(c,decision['id'])
     self.assertEqual((applied['source_version'],applied['source_sha256']),(src['version'],src['sha256']))
     self.assertEqual(applied['result_version'],approved['version'])
     self.assertIsNone(next12_integration.profile_application(c,stale['id']))
     self.assertEqual(c.execute('SELECT count(*) FROM governance12_task_drafts WHERE decision_id=?',(decision['id'],)).fetchone()[0],1)
    deny(council,'council_reopen',{409})
    bad=upload(chair,'chair-wrong','Неверное удостоверение председателя');deny(chair,'council_sign',{409},evidence_id=bad)
    signed=action(chair,'council_sign','council_signed',evidence_id=upload(chair,'chair-copy',chproof))
    self.assertEqual(signed['decision']['signatures']['president']['sha256'],decision['chair_attestation']['evidence_sha256'])
    bad=upload(secretary,'secretary-wrong','Неверное удостоверение секретаря');deny(secretary,'council_certify',{409},evidence_id=bad)
    signed=action(secretary,'council_certify','council_decided',evidence_id=upload(secretary,'secretary-copy',secproof))
    self.assertEqual(signed['decision']['signatures']['council_secretary']['sha256'],decision['secretary_attestation']['evidence_sha256'])
    self.assertIsNone(ok(path,candidate)['decision'])
    self.assertEqual(call(path,foreign)[0],404)
    action(apu,'notify','notified',received_date=today);action(candidate,'acknowledge','notified')
    # The auto-draft's exact historical application remains usable after
    # native signatures and notice, not an arbitrary new source version.
    controller=login('КАУ А — второй проверяющий')
    with app.connect() as c:
     task_id=c.execute('SELECT id FROM governance12_task_drafts WHERE decision_id=?',(decision['id'],)).fetchone()[0]
    ep=base+'/execution/'+str(task_id)
    draft=ok(ep,chair)
    assigned=ok(ep+'/action',chair,{'version':draft['version'],'action':'assign','reason':why,'executor':{k:by['АПУ А'][k] for k in ('login','role')},'controller':{k:by['КАУ А — второй проверяющий'][k] for k in ('login','role')},'deadline':(t+dt.timedelta(days=15)).isoformat(),'description':'Учебное исполнение точно связанного решения'})
    self.assertEqual(assigned['state'],'issued')
    def task_action(token,a,**fields):
     task_row=ok(ep,token)
     return ok(ep+'/action',token,{'version':task_row['version'],'action':'task_action','task_action':a,'task_version':task_row['task']['version'],'reason':why}|fields)
    original=ok(path,apu)['deadline']
    extended=(dt.date.fromisoformat(original)+dt.timedelta(days=10)).isoformat()
    refusal_texts=('Учебный протокол отказа в продлении','Удостоверение отказа председателем','Удостоверение отказа секретарём')
    extension_texts=('Учебный протокол разрешения продления','Удостоверение продления председателем','Удостоверение продления секретарём')
    refusal_file=upload(council,'extension-refusal-protocol',refusal_texts[0])
    extension_file=upload(council,'extension-approved-protocol',extension_texts[0])
    deny(council,'payment_extend',{400,403,409},new_deadline=extended,evidence_id=extension_file,meeting=decision['meeting'])
    refused=sealed('EXTENSION-REFUSED',ok(srcp,secretary),extended,'refuse',refusal_texts)
    deny(council,'payment_extend',{409},governance_decision_id=refused['id'],evidence_id=refusal_file)
    self.assertEqual(ok(path,apu)['deadline'],original)
    with app.connect() as c:self.assertIsNone(next12_integration.profile_application(c,refused['id']))
    source_extension=ok(srcp,secretary)
    extension=sealed('EXTENSION-APPROVED',source_extension,extended,'approve',extension_texts)
    deny(council,'payment_extend',{409},governance_decision_id=extension['id'],evidence_id=refusal_file)
    deny(council,'payment_extend',{409},governance_decision_id=extension['id'],evidence_id=extension_file,version=source_extension['version']-1)
    pending=action(council,'payment_extend','payment_extension_recorded',governance_decision_id=extension['id'],evidence_id=extension_file)
    self.assertEqual(pending['deadline'],original)
    self.assertEqual(pending['decision']['pending_extension']['new_deadline'],extended)
    self.assertEqual(ok(path,candidate)['deadline'],original)
    with app.connect() as c:
     binding=next12_integration.profile_application(c,extension['id'])
     self.assertEqual((binding['source_version'],binding['source_sha256']),(source_extension['version'],source_extension['sha256']))
     self.assertEqual(binding['result_version'],pending['version'])
    pending_source=ok(srcp,secretary)
    self.assertEqual((pending_source['version'],pending_source['sha256']),(binding['result_version'],binding['result_sha256']))
    deny(council,'council_reopen',{409})
    bad=upload(chair,'extension-chair-wrong','Неверное удостоверение продления председателем')
    deny(chair,'council_sign',{409},evidence_id=bad)
    signed=action(chair,'council_sign','payment_extension_signed',evidence_id=upload(chair,'extension-chair-copy',extension_texts[1]))
    self.assertEqual(signed['deadline'],original)
    self.assertEqual(signed['decision']['pending_extension']['signatures']['president']['sha256'],extension['chair_attestation']['evidence_sha256'])
    signed_source=ok(srcp,secretary);self.assertEqual(signed_source['version'],signed['version']);self.assertNotEqual(signed_source['sha256'],pending_source['sha256'])
    bad=upload(secretary,'extension-secretary-wrong','Неверное удостоверение продления секретарём')
    deny(secretary,'council_certify',{409},evidence_id=bad)
    confirmed=action(secretary,'council_certify','notified',evidence_id=upload(secretary,'extension-secretary-copy',extension_texts[2]))
    self.assertEqual(confirmed['deadline'],extended)
    self.assertEqual(confirmed['decision']['extension']['signatures']['council_secretary']['sha256'],extension['secretary_attestation']['evidence_sha256'])
    self.assertEqual(ok(path,candidate)['deadline'],extended)
    deny(council,'payment_extend',{409},governance_decision_id=extension['id'],evidence_id=extension_file)
    with app.connect() as c:
     self.assertEqual(c.execute('SELECT count(*) FROM g12_profile_applications WHERE decision_id=?',(extension['id'],)).fetchone()[0],1)
    self.assertEqual(task_action(apu,'accept')['state'],'accepted')
    self.assertEqual(task_action(apu,'start')['state'],'in_progress')
    row=ok(path,apu);version=row['version'];deadline=row['deadline'];reference='G12-MEMBER-CURRENT'
    self.assertIsNone(ok(path,accountant)['finance11_marker'])
    self.assertFalse(ok(path,uit)['capabilities']['apply'])
    marker_body={'case_id':cid,'case_version':version,'reason':why}
    self.assertEqual(call(fin+'/markers',operator,marker_body)[0],409)
    def review(entity,r):
     return ok(fin+'/'+entity+'/'+str(r['id'])+'/review',chief,{'version':r['version'],'action':'confirm','reason':why})
    # Actual Part11 independent evidence, bank and accounting copies, allocation,
    # one exact marker. No mocked finance adapter or SQL mutations.
    for kind,alias in (('entry_fee','Учебный счёт взносов А'),('vv','Учебный счёт КФ ВВ'),('odo','Учебный счёт КФ ОДО')):
     aid=accounts[alias]
     evidence=ok(fin+'/evidence',operator,{'account_id':aid,'source_kind':'decision','source_ref':'G12-CHARGE-'+kind,'source_version':1,'observed_at':today,'content_b64':enc('Учебное начисление '+kind)},201)['id']
     charge=ok(fin+'/obligations',operator,{'rule_id':rules[kind],'org_id':None,'episode':None,'case_id':cid,'case_version':version,'date':today,'due':deadline,'period':'once','reference':reference,'evidence_id':evidence,'reason':why},201)
     charge=review('obligations',charge)
     raw={'account_alias':alias,'bank_source':'Вымышленная локальная база G12','external_id':'G12-MEMBER-'+kind,'booking_date':today,'direction':'credit','amount':amounts[kind],'currency':'RUB','payer_ref':inn,'purpose':reference}
     data=enc(json.dumps({'schema_version':1,'rows':[raw]},ensure_ascii=False))
     event=None
     for src_kind in ('statement','accounting_copy'):
      batch=ok(fin+'/imports',operator,{'account_id':aid,'source_kind':src_kind,'format':'json','source_ref':'G12-'+kind+'-'+src_kind,'source_version':1,'observed_at':today,'period_start':today,'period_end':today,'coverage':'partial','content_b64':data},201)
      bp=fin+'/imports/'+str(batch['id'])+'/action'
      batch=ok(bp,operator,{'version':batch['version'],'action':'submit','reason':why,'selected':[batch['rows'][0]['id']],'duplicate_reasons':{},'excluded_reasons':{}})
      batch=ok(bp,chief,{'version':batch['version'],'action':'confirm','reason':why})
      if src_kind=='statement':event=batch['rows'][0]['event_ids'][0]
     proposal=ok(fin+'/allocations',operator,{'event_id':event,'obligation_id':charge['id'],'amount':amounts[kind],'reason':why},201)
     self.assertEqual(review('allocations',proposal)['state'],'confirmed')
    marker=review('markers',ok(fin+'/markers',operator,marker_body,201))
    self.assertEqual(marker['state'],'confirmed')
    deny(accountant,'finance_confirm',{409},marker_id=marker['id']+1)
    action(accountant,'finance_confirm','finance_confirmed',marker_id=marker['id'])
    final=action(uit,'apply','applied');self.assertIsNotNone(final['org_id'])
    self.assertEqual(task_action(apu,'report',report='Учебный отчёт о прохождении процедуры',evidence='Учебная ссылка на подтверждённое исполнение')['state'],'reported')
    with app.connect() as c:
     import governance12_execution as execution
     from organization import Reject
     d=execution.raw(c,task_id)
     self.assertTrue(execution.verify_decision(c,d)['confirmed_application'])
     stale_draft=c.execute('SELECT id FROM governance12_task_drafts WHERE decision_id=?',(stale['id'],)).fetchone()[0]
     with self.assertRaises(Reject):execution.verify_decision(c,execution.raw(c,stale_draft))
     c.execute('SAVEPOINT tamper_probe')
     try:
      c.execute('UPDATE membership_cases7 SET title=? WHERE id=?',('Учебная подмена исходного заявления',cid))
      with self.assertRaises(Reject):execution.verify_decision(c,d)
     finally:c.execute('ROLLBACK TO tamper_probe');c.execute('RELEASE tamper_probe')
     stored=membership7.raw(c,cid)
     self.assertEqual(stored['decision']['governance_origin']['decision_id'],decision['id'])
     self.assertEqual(stored['decision']['extension']['governance_origin']['decision_id'],extension['id'])
     self.assertEqual(stored['decision']['decision_date'],today)
     self.assertEqual(c.execute('SELECT count(*) FROM membership_episode_events7 WHERE case_id=?',(cid,)).fetchone()[0],1)
     self.assertEqual(ob.marker_snapshot(c,cid,version)['marker_id'],marker['id'])
  finally:
   if server:server.shutdown();server.server_close()
   if thread:thread.join(timeout=5)
   app.DB=old;portal.SESSIONS.clear()

if __name__=='__main__':unittest.main()
