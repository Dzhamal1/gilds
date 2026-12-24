"""Синтетическое учебное наполнение Part10; вызывается только мастером запуска.

Используются те же бизнес-методы, что у HTTP: фикстура не подменяет маршруты
и не фиксирует результат в обход независимой проверки.
"""
import base64
import secrets
import access
from legal10_common import LABELS, money, p12, table, today
from legal10_access import seed_scope, seed_mandate
from legal10_finance import create_finance_packet
from legal10 import action_step, case_action, create_action, create_case, payout_snapshot

def seed(c,credentials):
 """Trusted isolated synthetic fixture, no real external action or credential logs."""
 import portal
 if c.execute('SELECT 1 FROM legal10_cases LIMIT 1').fetchone() or any(x['label'] in LABELS for x in credentials):raise RuntimeError('Учебный юридический контур уже заполнен')
 out=list(credentials);prior={x['label']:x for x in credentials}
 owners={}
 for key in ('А','Б'):
  member=prior.get('Член '+key)
  if not member:raise RuntimeError('Нет учебного члена '+key)
  owners[key]=c.execute('SELECT organization FROM member_accounts WHERE login=?',(member['login'],)).fetchone()[0]
 end=access.future(3650)
 def account(label,role,org):
  login='training-p10-legal-'+secrets.token_hex(5);password=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
  c.execute('INSERT INTO accounts(login,role,salt,hash) VALUES(?,?,?,?)',(login,role,salt,portal.digest(password,salt)))
  c.execute('INSERT INTO access_people(login,name,department) VALUES(?,?,?)',(login,label,'Учебный юридический контур'))
  c.execute('INSERT INTO legal10_narrow_accounts VALUES(?,?)',(login,'Только конкретная учебная юридическая компетенция, не общий доступ'))
  seed_scope(c,login,role,'organization',org,end=end,person_key='legal10-'+login,basis='Вымышленное учебное назначение, не фактическое должностное право')
  out.append({'label':label,'role':role,'login':login,'password':password})
  return {'login':login,'role':role}
 counsel=account('Юрист А','legal_counsel',owners['А']);lead=account('Юрист А — руководитель','legal_lead',owners['А'])
 other=account('Юрист Б','legal_counsel',owners['Б']);other_lead=account('Юрист Б — руководитель','legal_lead',owners['Б'])
 director=account('ГД — юридические дела А','director',owners['А']);rep=account('Представитель по доверенности А','legal_representative',owners['А'])
 if p12():
  for label,role in [('Совет — учебное решение','council'),('Секретарь Совета','council_secretary')]:
   prev=prior.get(label)
   if not prev or prev['role']!=role:raise RuntimeError('Не найдено точное учебное лицо Совета: '+label)
   seed_scope(c,prev['login'],role,'organization',owners['А'],end=end,person_key='legal10-'+prev['login'],basis='Только учебная предметная область А для локальной фиксации удостоверенного решения')
 else:
  council=account('Совет — юридический акт А','council',owners['А']);secretary=account('Секретарь Совета — юридический акт А','council_secretary',owners['А'])
 def sf(name,kind='source_copy',content=None):
  return {'name':name,'mime':'text/plain','kind':kind,'content_b64':base64.b64encode((content or 'Вымышленный учебный документ, не реальное юридическое действие: '+name).encode()).decode()}
 why='Вымышленное учебное основание, внешняя отправка не производится'
 def create(who,org,title,kind='court',amount=None,fund=None,source=None):
  return create_case(c,who,{'kind':kind,'org_id':org,'contract_id':None,'source':source or {'kind':'manual','id':None,'version':None,'reference':'Учебное локальное основание '+title},'title':title,'subject':'Вымышленный учебный вопрос','parties':'Только учебные стороны','claim_amount':amount,'fund':fund,'basis':sf('basis.txt'),'reason':why})
 def change(who,x,event,**kw):return case_action(c,who,x['id'],{'version':x['version'],'action':event,'reason':why}|kw)
 a=create(counsel,owners['А'],'Учебная судебная позиция А');a=change(lead,a,'open')
 a=change(counsel,a,'upload',file=sf('director-authority.txt','director_authority'))
 a=change(counsel,a,'upload',file=sf('power-of-attorney.txt','power_of_attorney'))
 a=change(counsel,a,'analysis',analysis='Учебный анализ представленной копии; отправка не выполняется',normative_basis='Учебно зафиксированная редакция основания; не юридическое заключение',evidence_ids=[a['files'][0]['id']])
 da=next(x for x in a['files'] if x['kind']=='director_authority');pa=next(x for x in a['files'] if x['kind']=='power_of_attorney')
 for k in ('court_position','lawsuit','appeal'):
  seed_mandate(c,director['login'],'director',a['id'],k,da['id'],end=end,basis='Вымышленное точное основание процедуры')
  seed_mandate(c,rep['login'],'legal_representative',a['id'],k,pa['id'],end=end,basis='Учебная доверенность только на указанное локальное действие')
 draft=create_action(c,counsel,a['id'],{'version':a['version'],'kind':'court_position','title':'Учебный проект правовой позиции А','body':'Вымышленный проект без подачи и отправки','basis':'Учебное основание и редакция','evidence_ids':[a['files'][0]['id']],'amount':None,'fund':None,'reason':why})
 action_step(c,lead,draft['id'],{'version':draft['version'],'action':'review','reason':why})
 b=create(other,owners['Б'],'Учебное юридическое дело Б');change(other_lead,b,'open')
 cf=create(counsel,owners['А'],'Учебная угроза КФ ВВ А','cf_threat','50.00','VV');cf=change(lead,cf,'open')
 cf=change(counsel,cf,'upload',file=sf('council-protocol.txt','council_protocol'))
 cf=change(counsel,cf,'upload',file=sf('court-basis.txt','court_document','Учебная копия окончательного основания КФ ВВ: 50,00 RUB; вымышленное событие.'))
 if p12():cf=change(counsel,cf,'upload',file=sf('financial-basis.txt','financial_document','Учебная документированная сверка объёма требования КФ ВВ: 50,00 RUB. Не банковская операция; вымышленное основание для рассмотрения.'))
 cf=change(counsel,cf,'analysis',analysis='Учебная проверка обстоятельств требования',normative_basis='Вымышленное документированное основание',evidence_ids=[cf['files'][0]['id']])
 cf=change(counsel,cf,'event',event_kind='court_decision_final',observed_at=today(),reference='Учебная полученная копия с отметкой основания',evidence_id=next(x['id'] for x in cf['files'] if x['kind']=='court_document'),amount='50.00')
 cf=change(lead,cf,'verify_event',event_id=cf['events'][0]['id'])
 if p12():
  payout=create_action(c,counsel,cf['id'],{'version':cf['version'],'kind':'cf_payout','title':'Учебный проект решения Совета по КФ ВВ А','body':'Вымышленное рассмотрение документированного требования; не платёж','basis':'Учебно проверенная копия окончательного основания и финансового документа','evidence_ids':[x['id'] for x in cf['files'] if x['kind'] in {'court_document','financial_document','source_copy'}],'amount':'50.00','fund':'VV','reason':why})
  payout=action_step(c,lead,payout['id'],{'version':payout['version'],'action':'review','reason':why})
  payout_snapshot(c,payout['id'])

 # If a verified Part11 baseline is present, bridge a real local loan handoff.
 # The recorded-only amount must not be promoted to confirmed legal recovery.
 if table(c,'f11_loans') and table(c,'f11_loan_reviews') and 'Главный бухгалтер' in prior and 'Бухгалтер-оператор А' in prior:
  import finance11_ledger as l,finance11_loans as loans
  loan=c.execute("SELECT x.* FROM f11_loans x JOIN f11_loan_reviews v ON v.entity='loan' AND v.item_id=x.id AND v.state='confirmed' ORDER BY x.id LIMIT 1").fetchone()
  if loan:
   chief={k:prior['Главный бухгалтер'][k] for k in ('login','role')};operator={k:prior['Бухгалтер-оператор А'][k] for k in ('login','role')}
   account_id=loan['account_id']
   if not l.authorize(c,operator,account_id,'propose'):
    for cr in prior.values():
     u={k:cr[k] for k in ('login','role')}
     if l.authorize(c,u,account_id,'propose'):operator=u;break
   ev=l.create_evidence(c,operator,account_id,{'source_kind':'decision','source_ref':'P10-HISTORICAL-LOCAL-AUTH','source_version':1,'observed_at':today(),'content_b64':base64.b64encode('Учебное основание локального юридического пакета'.encode()).decode()})
   h=loans.create_handoff(c,operator,loan['id'],{'evidence_id':ev['id'],'reason':why});h=loans.review(c,chief,'handoff',h['id'],{'version':h['version'],'action':'confirm','reason':why})
   ev2=l.create_evidence(c,chief,account_id,{'source_kind':'reconciliation','source_ref':'P10-HISTORICAL-PACKET','source_version':1,'observed_at':today(),'content_b64':base64.b64encode('Учебная сверка исходных наблюдений, покрытие неизвестно'.encode()).decode()})
   packet=create_finance_packet(c,chief,{'source_kind':'loan_handoff','source_id':h['id'],'source_version':h['version'],'org_id':loan['org_id'],'as_of':h['snapshot']['summary']['as_of'],'evidence_id':ev2['id'],'reason':why})
   for u in (counsel,lead):seed_scope(c,u['login'],u['role'],'organization',loan['org_id'],end=end,person_key='legal10-'+u['login'],basis='Отдельная учебная область исторического юридического вопроса')
   recorded=packet['snapshot']['recorded_remaining_cents']
   create(counsel,loan['org_id'],'Учебный исторический финансовый вопрос','debt',None if recorded is None else money(recorded),'ODO',{'kind':'finance_packet','id':packet['id'],'version':packet['version'],'reference':'Учебный локальный финансовый пакет'})
 return out
