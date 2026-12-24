"""Проверка цепочки применения удостоверенного решения по членству.
Каждый переход сверяется с точной версией исходного дела, файлами и историей.
Чтение без реестровых изменений; более новая карточка сама по себе
не доказывает исполнение прежнего решения.
"""
import hashlib,json
from organization import fail,j

def digest(x):return hashlib.sha256(j(x).encode()).hexdigest()

def membership_progression(c,r,application,src):
 """Проверить исходный снимок и каждый допустимый дальнейший переход.
 Новая версия сама по себе не подтверждает прежнее решение.
 """
 import membership7 as m
 from governance12_record import execution_snapshot
 id=r['source_ref']['id'];current=m.raw(c,id)
 first=application['source_version'];last=src['version'];result=application['result_version']
 if result!=first+1 or last<result:fail(409,'Нарушена последовательность применения')
 events={x['version']:dict(x) for x in c.execute('SELECT version,action,role,actor,details,snapshot,state FROM membership_events7 WHERE case_id=? AND version BETWEEN ? AND ? ORDER BY version',(id,first,last))}
 if set(events)!=set(range(first,last+1)):fail(409,'Неполная история профильного действия')
 files={}
 for f in c.execute('SELECT id,name,size,sha256,content,case_version,requirement_id,actor,role FROM membership_files7 WHERE case_id=? ORDER BY id',(id,)):
  if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность пакета членства')
  files[f['id']]={k:f[k] for k in f.keys() if k!='content'}
 def snap(v):return json.loads(events[v]['snapshot'])
 def at_hash(v):
  rows=[{k:f[k] for k in ('id','name','size','sha256')} for f in files.values() if f['case_version']<=v]
  return digest({'source':snap(v),'files':rows,'id':id,'version':v})
 def only(a,b,allowed):
  if any(a.get(k)!=b.get(k) for k in (set(a)|set(b))-set(allowed)):fail(409,'Изменилось исходное содержание заявления')
 def origin_check(origin,version,expected_kind):
  if not isinstance(origin,dict) or origin.get('source_version')!=version-1:fail(409,'Нет точной связи профильного решения')
  a=c.execute('SELECT * FROM g12_profile_applications WHERE decision_id=?',(origin.get('decision_id'),)).fetchone()
  if not a or (a['module'],a['source_id'],a['source_version'],a['source_sha256'],a['result_version'],a['result_sha256'])!=('membership7',id,version-1,origin.get('source_sha256'),version,at_hash(version)) or at_hash(version-1)!=origin.get('source_sha256'):fail(409,'Историческая версия применения не подтверждена')
  sealed=execution_snapshot(c,origin['decision_id'],1,origin['sha256'])
  if sealed['kind']!=expected_kind or sealed['source_ref']!={'module':'membership7','id':id} or sealed['source_version']!=version-1 or sealed['source_sha256']!=origin['source_sha256']:fail(409,'Решение относится к другому основанию')
  if json.loads(events[version]['details']).get('governance_origin')!=origin or a['actor']!=events[version]['actor']:fail(409,'Событие профильного применения не соответствует решению')
  return sealed
 def proof_check(p,sha):
  if not isinstance(p,dict) or p.get('sha256')!=sha or p.get('id') not in files or files[p['id']]['sha256']!=sha:fail(409,'Подтверждение не соответствует документу')
 def extension_apply(a,b,v):
  if a['state']!='notified' or b['state']!='payment_extension_recorded':fail(409,'Неподтвержденное продление')
  only(a,b,{'state','decision'});old=a['decision'];new=b['decision'];only(old,new,{'pending_extension'})
  ext=new.get('pending_extension') or {};origin=ext.get('governance_origin')
  sealed=origin_check(origin,v,'membership_payment_extension')
  if sealed['source_payload'].get('outcome')!='approve' or ext.get('new_deadline')!=sealed['source_payload'].get('new_deadline') or ext.get('meeting')!=sealed['meeting'] or ext.get('signatures')!={}:fail(409,'Продление не соответствует удостоверенной записи')
  proof_check(ext.get('proof'),sealed['protocol_sha256'])
  return sealed
 a=snap(first);b=snap(result);e=events[result]
 if at_hash(first)!=application['source_sha256'] or at_hash(result)!=application['result_sha256'] or b.get('state')!=e['state']:fail(409,'Историческое основание изменилось')
 if e['action']=='council_decide' and e['role']=='council' and a['state']=='kk_confirmed' and b['state']=='council_recorded':
  only(a,b,{'state','decision'})
  d=b['decision'];main=origin_check(d.get('governance_origin'),result,'membership_'+b['kind'])
  if d['governance_origin']['decision_id']!=r['decision_id'] or d['sha256']!=main['protocol_sha256'] or d.get('meeting')!=main['meeting'] or d.get('outcome')!=main['source_payload'].get('outcome') or d.get('decision_number')!=main['source_payload'].get('decision_number') or d.get('decision_date')!=main['held_on']:fail(409,'Применение не соответствует исходному решению')
  proof_check({'id':d['evidence_id'],'sha256':d['sha256']},main['protocol_sha256']);extension=None
 elif e['action']=='payment_extend' and e['role']=='council':
  extension=extension_apply(a,b,result)
  if b['decision']['pending_extension']['governance_origin']['decision_id']!=r['decision_id']:fail(409,'Продление относится к другому решению')
  main=m.verified_governance_origin(c,current,b['decision'])
  if not main:fail(409,'Нет исходного удостоверенного решения')
 else:fail(409,'Не подтверждено профильное действие')
 # Только явно допустимые дальнейшие переходы; новое доказательство
 # добавляется в допустимом состоянии, не меняя прежние требования.
 for v in range(result+1,last+1):
  a,b=b,snap(v);ev=events[v];action=ev['action'];role=ev['role'];old=a['decision'];new=b['decision'];details=json.loads(ev['details'])
  if b['state']!=ev['state']:fail(409,'Состояние не соответствует истории')
  if action=='upload':
   only(a,b,set());fid=details.get('file_id');f=files.get(fid)
   roles={'council_recorded':'president','council_signed':'council_secretary','notified':('council','accountant'),'payment_extension_recorded':'president','payment_extension_signed':'council_secretary'}
   allowed=roles.get(a['state'],());allowed=(allowed,) if isinstance(allowed,str) else allowed
   if role not in allowed or not f or f['case_version']!=v or f['requirement_id'] is not None or f['actor']!=ev['actor'] or f['role']!=role or f['sha256']!=details.get('sha256') or details.get('reused'):fail(409,'Не подтверждено новое доказательство')
  elif action=='acknowledge' and role in m.APPLICANTS and a['state'] in {'notified','refused','applied'}:
   only(a,b,set())
  elif action=='payment_extend' and role=='council':
   extension=extension_apply(a,b,v)
  elif action in {'council_sign','council_certify'}:
   key='president' if action=='council_sign' else 'council_secretary'
   if role!=key:fail(409,'Не соответствует роль удостоверения')
   is_ext=a['state'] in {'payment_extension_recorded','payment_extension_signed'}
   expected=('payment_extension_recorded','payment_extension_signed') if is_ext and action=='council_sign' else ('payment_extension_signed','notified') if is_ext else ('council_recorded','council_signed') if action=='council_sign' else ('council_signed','council_decided')
   if (a['state'],b['state'])!=expected:fail(409,'Неверный переход удостоверения')
   if is_ext:
    if not extension:fail(409,'Нет удостоверенного продления')
    old_ext=old['pending_extension'];new_ext=new['pending_extension'] if action=='council_sign' else new['extension']
    only(a,b,{'state','decision','deadline'} if action=='council_certify' else {'state','decision'});only(old,new,{'pending_extension','extension'} if action=='council_certify' else {'pending_extension'})
    only(old_ext,new_ext,{'signatures'})
    if action=='council_certify' and ('pending_extension' in new or b['deadline']!=new_ext['new_deadline']):fail(409,'Срок продления не соответствует решению')
    target=extension
   else:
    only(a,b,{'state','decision'});target=main;old_ext,new_ext=old,new
    allowed={'signatures'}
    if action=='council_certify' and b['kind']=='exclusion' and new.get('outcome')=='approve':allowed|={'effective_date','legal_basis','actor'}
    only(old,new,allowed)
   osig,nsig=old_ext['signatures'],new_ext['signatures']
   if key in osig or set(nsig)!=set(osig)|{key} or any(nsig[k]!=osig[k] for k in osig) or nsig[key].get('login')!=ev['actor']:fail(409,'История удостоверения изменена')
   proof_check(nsig[key],target['chair_attestation' if key=='president' else 'secretary_attestation']['evidence_sha256'])
  elif action=='notify' and role=='apu' and a['state']=='council_decided' and b['state'] in {'notified','refused'}:
   only(a,b,{'state','decision','deadline'});only(old,new,{'received_date','notice_due'})
   received=new.get('received_date')
   if not received or received<new['decision_date'] or b['state']!=('notified' if new['outcome']=='approve' else 'refused') or b['deadline']!=(m.payment_deadline(b['kind'],received) if b['state']=='notified' and b['kind'] not in {'exit','exclusion'} else None):fail(409,'Уведомление не соответствует решению')
  elif action=='finance_confirm' and role=='accountant' and (a['state'],b['state'])==('notified','finance_confirmed'):
   only(a,b,{'state','payments','decision','checks','deadline'});only(old,new,{'effective_date'});only(a['checks'],b['checks'],{'finance_confirm'})
   if not b['checks'].get('finance_confirm',{}).get('marker'):fail(409,'Нет финансового подтверждения')
  elif action=='apply' and role=='uit' and a['state'] in {'finance_confirmed','notified'} and b['state']=='applied':
   only(a,b,{'state','org_id'})
   if b['org_id']!=details.get('org_id') or (a['org_id'] is not None and a['org_id']!=b['org_id']) or details.get('effective_date')!=new.get('effective_date'):fail(409,'Реестровое действие не соответствует решению')
  else:fail(409,'Исходный пакет изменился; требуется новый согласованный источник')
 if b!=m.snapshot(current) or at_hash(last)!=src['sha256']:fail(409,'Текущий пакет не соответствует неизмененной истории')
 # Дополнительные файлы должны соответствовать проверенным событиям истории.
 if any(f['case_version']>result and (f['case_version']>last or events[f['case_version']]['action']!='upload' or json.loads(events[f['case_version']]['details']).get('file_id')!=f['id']) for f in files.values()):fail(409,'Неподтвержденное изменение комплекта')
 if current['state'] in {'finance_confirmed','applied'}:m.verify_apply(c,current)
 return True
