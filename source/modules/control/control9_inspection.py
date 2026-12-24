"""КК: конкретная проверка от назначения группы до завершения и доказательств.

Общий график и проверка живой компетенции не копируются. Методы используют
единый API control9_schedule при вызове, включая часы/даты и проверки области,
поэтому старые сценарии и тестовые подмены времени остаются совместимыми.
"""
import base64,datetime as dt,hashlib,json
import documents6 as doc,membership7_access as mem
from organization import fail,j

def can_source(c,u,inspection_id,source_kind,source_id,source_version):
 from control9_schedule import (
  can_inspection, row
 )
 r=row(c,'inspections',inspection_id)
 if not r or not can_inspection(c,u,inspection_id,'finding_create'):return False
 if source_kind=='inspection':return source_id==inspection_id and source_version==r['version'] and r['state'] in {'in_progress','completed'}
 return bool(c.execute('SELECT 1 FROM control9_source_refs WHERE inspection_id=? AND kind=? AND source_id=? AND source_version=?',(inspection_id,source_kind,source_id,source_version)).fetchone())

def inspection_source_snapshot(c,u,ctx,item_id):
 from control9_schedule import (
  digest, row
 )
 if not isinstance(item_id,str) or not item_id:fail(409,'Выберите точный пункт утверждённого чек-листа')
 r=row(c,'inspections',ctx['id']);cl=json.loads(r['checklist'] or '[]');answers=json.loads(r['answers']);item=next((x for x in cl if x['id']==item_id),None);answer=answers.get(item_id)
 if not item or not answer or answer['state']!='confirmed_fact' or not answer['evidence']:fail(409,'Нет подтверждённого факта и файла этого пункта')
 evidence=inspection_file_rows(c,r,[x['id'] for x in answer['evidence']],item_id)
 if evidence!=answer['evidence']:fail(409,'Доказательство пункта изменилось')
 return {'inspection_id':r['id'],'state':r['state'],'program_version':r['program_version'],'checklist_version':r['checklist_version'],'item_id':item_id,'item_sha256':digest(item),'answer_sha256':digest(answer),'evidence':evidence}

def recheck_inspection_source(c,snap):
 from control9_schedule import (
  digest, row
 )
 r=row(c,'inspections',snap['id'])
 if not r or r['organization']!=snap['org_id'] or r['program_version']!=snap['program_version'] or r['checklist_version']!=snap['checklist_version']:fail(409,'Исходная программа изменилась')
 item=next((x for x in json.loads(r['checklist'] or '[]') if x['id']==snap['item_id']),None);answer=json.loads(r['answers']).get(snap['item_id'])
 if not item or not answer or digest(item)!=snap['item_sha256'] or digest(answer)!=snap['answer_sha256'] or inspection_file_rows(c,r,[x['id'] for x in snap['evidence']],snap['item_id'])!=snap['evidence']:fail(409,'Исходный пункт или доказательство изменились')

def seed_source_ref(c,inspection_id,kind,source_id,source_version,actor,reason='Учебный принятый пакет'):
 from control9_schedule import (
  ident, now, row, text
 )
 r=row(c,'inspections',ident(inspection_id));source_id=ident(source_id);source_version=ident(source_version)
 if not r or kind not in {'selfcontrol','risk'}:fail(404,'Источник недоступен')
 if kind=='risk':x=c.execute("SELECT r.organization,h.case_version FROM risk_handoffs8 h JOIN risk_cases8 r ON r.id=h.case_id WHERE h.id=? AND h.target='kk' AND h.kind='handoff' AND h.state='ready'",(source_id,)).fetchone()
 else:x=c.execute('SELECT k.org_id AS organization,s.public_version AS case_version FROM selfcontrol_referrals7 f JOIN selfcontrol_cases7 k ON k.id=f.case_id JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=k.id WHERE f.id=?',(source_id,)).fetchone()
 if not x or x['organization']!=r['organization'] or x['case_version']!=source_version:fail(404,'Источник недоступен')
 return c.execute('INSERT INTO control9_source_refs(inspection_id,kind,source_id,source_version,actor,reason,stamp) VALUES(?,?,?,?,?,?,?)',(inspection_id,kind,source_id,source_version,j(actor),text(reason),now())).lastrowid

def inspection_create(c,u,d):
 from control9_schedule import (
  PROCEDURES, clear, detail, digest, event, function, ident,
  now, plan_row, plan_rows, row, stamp, text
 )
 doc.exact(d,{'reason'},{'plan_id','row_id','org_id','procedure','start','end','basis','parent_id'});reason=text(d['reason'])
 if d.get('plan_id') is not None:
  p=row(c,'plans',ident(d['plan_id']));x=plan_row(c,p,d['row_id']) if p else None
  if not p or p['state']!='approved' or digest(plan_rows(c,p['id']))!=p['approved_sha']:fail(409,'Нет утверждённого снимка плана')
  org=x['organization'];proc=p['procedure'];st,en=x['start'],x['end'];current=mem.current(c,org)
  if not mem.member_active(c,org) or not current or current['episode']!=x['episode']:fail(409,'Эпизод членства изменился')
  shift_=c.execute("SELECT new_start,new_end FROM control9_shifts WHERE row_id=? AND state='approved' ORDER BY id DESC LIMIT 1",(x['id'],)).fetchone()
  if shift_:st,en=shift_[0],shift_[1]
  if not st or not en:fail(409,'Строка не имеет назначенной даты')
  if not function(c,u,'chair',org) or not clear(c,u['login'],org):fail(403,'Нет назначения или независимости председателя')
  plan_id,row_id,origin,parent=p['id'],x['id'],'planned',None
 else:
  org=ident(d['org_id']);proc=d['procedure'];st,en=stamp(d['start']),stamp(d['end']);origin=text(d['basis']);parent=d.get('parent_id')
  if not function(c,u,'chair',org) or not clear(c,u['login'],org) or not mem.member_active(c,org):fail(403,'Нет полномочий, независимости или активного членства')
  if proc not in PROCEDURES or st>=en:raise ValueError('Внеплановая проверка')
  if parent:
   pp=row(c,'inspections',ident(parent))
   if not pp or pp['organization']!=org:fail(404,'Предыдущая проверка недоступна')
  plan_id=row_id=None
 current=mem.current(c,org)
 if not current:fail(409,'Эпизод членства недоступен')
 id=c.execute("INSERT INTO control9_inspections(organization,membership_episode,plan_id,row_id,procedure,state,version,start,end,origin,parent_id,creator,created,updated) VALUES(?,?,?,?,?,'planned',1,?,?,?,?,?,?,?)",(org,current['episode'],plan_id,row_id,proc,st,en,origin,parent,j(u),now(),now())).lastrowid;r=row(c,'inspections',id);event(c,u,'inspections',r,'create',reason);return 201,detail(c,u,'inspections',r)

def need_fn(c,u,r,fn):
 from control9_schedule import (
  clear, function
 )
 if not function(c,u,fn,r['organization'],r['id']) or fn!='gd' and not clear(c,u['login'],r['organization']):fail(403,'Назначение или независимость недоступны')

def inspection_file_rows(c,r,ids,item_id):
 if not isinstance(ids,list) or len(ids)>20 or any(type(i) is not int or i<1 for i in ids) or len(set(ids))!=len(ids):raise ValueError('Список доказательств')
 out=[]
 for id in ids:
  x=c.execute('SELECT * FROM control9_inspection_evidence WHERE inspection_id=? AND item_id=? AND id=?',(r['id'],item_id,id)).fetchone()
  if not x:fail(404,'Доказательство недоступно')
  if len(x['content'])!=x['size'] or hashlib.sha256(x['content']).hexdigest()!=x['sha256']:fail(409,'Нарушена целостность доказательства')
  out.append({k:x[k] for k in ('id','item_id','name','mime','size','sha256','stamp')})
 return out

def inspection_action(c,u,r,d):
 from control9_schedule import (
  bump, business_days, clear, digest, eligible_slot, function, group,
  group_function, ident, interval_eligible, live_account, member_scope, notice_recipient, now,
  row, slot_busy, stamp, text, timing
 )
 a=d['action'];reason=text(d['reason']);common={'action','version','reason'};changes={};details={}
 if a=='assign':
  doc.exact(d,common|{'group'});need_fn(c,u,r,'chair')
  if r['state'] not in {'planned','authorized','preparing'}:fail(409,'Изменение группы на этом этапе недоступно')
  g=d['group']
  if not isinstance(g,list) or not 1<=len(g)<=20:raise ValueError('Группа')
  used=set();out=[]
  for x in g:
   doc.exact(x,{'login','role','function'});fn=x['function']
   if fn not in {'inspector','chair','secretary','committee','kau_lead'} or x['login'] in used or not function(c,x,fn,r['organization'],r['id']) or not clear(c,x['login'],r['organization']):fail(403,'Конфликт или нет назначения')
   if fn=='inspector' and (not eligible_slot(c,x['login'],r['organization'],r['start'],r['end']) or slot_busy(c,x['login'],r['start'],r['end'],r['id']) or not c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<=? AND end>=?',(x['login'],r['start'],r['end'])).fetchone()):fail(403,'Несовместимый интервал проверяющего')
   used.add(x['login']);out.append(x)
  if not {'inspector','chair','secretary','kau_lead'}<={x['function'] for x in out}:raise ValueError('Неполная группа')
  c.execute('DELETE FROM control9_group WHERE inspection_id=?',(r['id'],));c.executemany('INSERT INTO control9_group(inspection_id,login,role,function) VALUES(?,?,?,?)',[(r['id'],x['login'],x['role'],x['function']) for x in out]);changes['group_json']=j(out);details={'group':out}
 elif a=='authorize':
  doc.exact(d,common|{'order_ref'})
  if not function(c,u,'gd',r['organization'],r['id']):fail(403,'Приказ ГД')
  if r['state']!='planned' or not group(c,r['id']):fail(409,'Нет группы')
  changes={'state':'authorized','order_ref':text(d['order_ref'])};details={'source':'S3 №406 п.9.2.2.1 / S2 №411 п.4.2','working_days_since_case':business_days(dt.datetime.fromisoformat(r['created']).date(),dt.datetime.fromisoformat(now()).date()),'local_only':True}
 elif a=='program':
  doc.exact(d,common|{'checklist_id','program'});need_fn(c,u,r,'inspector')
  if group_function(c,u,r)!='inspector' or r['state'] not in {'authorized','preparing'}:fail(403,'Нет назначения на подготовку')
  if r['notice']:fail(409,'Нельзя менять программу после подготовки уведомления без отдельного согласованного изменения')
  cl=row(c,'checklists',ident(d['checklist_id']))
  if not cl or cl['state']!='approved' or cl['procedure']!=r['procedure'] or digest(json.loads(cl['items']))!=cl['sha256']:fail(409,'Нужен утверждённый применимый чек-лист')
  changes={'state':'preparing','program':j({'text':text(d['program'],'программа',8000)}),'program_version':(r['program_version'] or 0)+1,'checklist_id':cl['id'],'checklist_version':cl['version'],'checklist':cl['items'],'answers':'{}'};details={'program':json.loads(changes['program']),'program_version':changes['program_version'],'checklist_id':cl['id'],'checklist_version':cl['version'],'checklist_sha256':cl['sha256']}
 elif a=='propose_source':
  doc.exact(d,common|{'source'});doc.exact(d['source'],{'type','id','version'});s=d['source']
  if s['type']!='selfcontrol' or group_function(c,u,r)!='kau_lead':fail(403,'Передача только назначенным получателем самоконтроля')
  f=c.execute('SELECT f.specialist_login,f.specialist_role,k.org_id,s.public_version FROM selfcontrol_referrals7 f JOIN selfcontrol_cases7 k ON k.id=f.case_id JOIN selfcontrol_submissions7 s ON s.id=f.submission_id AND s.case_id=k.id WHERE f.id=?',(ident(s['id']),)).fetchone()
  if not f or f['org_id']!=r['organization'] or f['public_version']!=ident(s['version']) or f['specialist_login']!=u['login'] or f['specialist_role']!=u['role']:fail(404,'Передача самоконтроля недоступна')
  id=c.execute("INSERT INTO control9_source_requests(inspection_id,kind,source_id,source_version,actor,state,reason,stamp) VALUES(?,?,?,?,?,'pending',?,?)",(r['id'],s['type'],s['id'],s['version'],j(u),reason,now())).lastrowid;details={'source_request':id}
 elif a=='attach_source':
  doc.exact(d,common|{'source'});need_fn(c,u,r,'chair');doc.exact(d['source'],{'type','id','version'});s=d['source']
  if s['type']=='selfcontrol':
   q=c.execute("SELECT * FROM control9_source_requests WHERE inspection_id=? AND kind=? AND source_id=? AND source_version=? AND state='pending'",(r['id'],s['type'],s['id'],s['version'])).fetchone()
   if not q or json.loads(q['actor'])['login']==u['login'] or group_function(c,json.loads(q['actor']),r)!='kau_lead':fail(403,'Нужна явная разрешённая передача самоконтроля')
   c.execute("UPDATE control9_source_requests SET state='accepted' WHERE id=?",(q['id'],))
  sid=seed_source_ref(c,r['id'],s['type'],s['id'],s['version'],u,reason);details={'source_ref':sid}
 elif a.startswith('notice_'):
  doc.exact(d,common|({'reference','recipient_login'} if a=='notice_prepare' else set()));n=json.loads(r['notice']) if r['notice'] else None
  stages={'notice_prepare':('preparing','draft','secretary'),'notice_approve':('draft','approved_for_local_delivery','chair'),'notice_queue':('approved_for_local_delivery','queued','secretary'),'notice_transmit':('queued','transmitted_local','secretary'),'notice_deliver':('transmitted_local','delivered_local','secretary'),'notice_acknowledge':('delivered_local','acknowledged','member')}
  if a not in stages:raise ValueError('Уведомление')
  old,new,fn=stages[a]
  if fn=='member':
   if not member_scope(c,u,r) or not notice_recipient(u,r) or not mem.member_can(c,u,r['organization'],'documents',True):fail(403,'Адресат недоступен')
  elif group_function(c,u,r)!=fn:fail(403,'Нет назначения уведомления')
  if a=='notice_prepare':
   if r['state']!='preparing' or not r['program_version'] or n:fail(409,'Программа или очередь недоступна')
   recipient={'login':text(d['recipient_login'],'получатель',160),'role':'member'}
   if not live_account(c,recipient) or not mem.member_can(c,recipient,r['organization'],'documents'):fail(404,'Адресат недоступен')
   n={'state':'draft','reference':text(d['reference']),'recipient_login':recipient['login'],'events':[],'local_only':True,'program_version':r['program_version']}
  elif not n or n['state']!=old:fail(409,'Неверный этап учебной доставки')
  if n['program_version']!=r['program_version']:fail(409,'Программа изменилась')
  n['state']=new;n['events'].append({'state':new,'actor':u,'stamp':now()});changes={'notice':j(n)}
  details={'notice_event':n['events'][-1],'program_version':n['program_version'],'local_only':True}
  if new=='delivered_local':changes['state']='notified'
 elif a=='extend_period':
  doc.exact(d,common|{'new_end','decision_ref'});need_fn(c,u,r,'chair')
  if r['state'] not in {'notified','in_progress'}:fail(409,'Продление недоступно на этом этапе')
  en=stamp(d['new_end']);st=max(r['end'],stamp(now()))
  if en<=st:fail(409,'Новый срок должен быть будущим')
  for x in group(c,r['id']):
   if not interval_eligible(c,x,x['function'],r['organization'],st,en,r['id']):fail(403,'Группа утратила назначение или независимость')
   if x['function']=='inspector' and (slot_busy(c,x['login'],st,en,r['id']) or not c.execute('SELECT 1 FROM control9_availability WHERE login=? AND start<=? AND end>=?',(x['login'],st,en)).fetchone()):fail(409,'Нет совместимой ёмкости продления')
  changes={'end':en};details={'old_end':r['end'],'new_end':en,'decision_ref':text(d['decision_ref']),'local_only':True,'procedure':r['procedure'],'legal_effect':False}
 elif a=='start':
  doc.exact(d,common)
  if group_function(c,u,r)!='inspector':fail(403,'Только проверяющий')
  if r['state']!='notified' or not r['order_ref'] or not r['program_version'] or not r['notice']:fail(409,'Нет решения, программы или доставки')
  n=json.loads(r['notice']);delivered=next(x['stamp'] for x in n['events'] if x['state']=='delivered_local');start=dt.datetime.fromisoformat(r['start']);sent=dt.datetime.fromisoformat(delivered);days=business_days(sent.date(),start.date())
  rule=timing(r)
  valid_notice=(start-sent)>=dt.timedelta(hours=rule['required']) if rule['unit']=='hours' else days>=rule['required']
  if not valid_notice or not r['start']<=stamp(now())<r['end']:fail(409,'Не соблюдён отдельный учебный срок уведомления или начала; применимость источников требует проверки')
  if any(not clear(c,x['login'],r['organization']) or not function(c,x,x['function'],r['organization'],r['id']) for x in group(c,r['id'])):fail(403,'Группа утратила назначение или независимость')
  changes={'state':'in_progress'};details={'notice_days':days,'policy':rule}
 elif a=='upload_evidence':
  doc.exact(d,common|{'item_id','name','mime','content_b64'})
  if group_function(c,u,r)!='inspector' or r['state']!='in_progress':fail(403,'Нет назначения на доказательства')
  if d['item_id'] not in {x['id'] for x in json.loads(r['checklist'])}:fail(404,'Пункт недоступен')
  name=text(d['name'],'файл',120);b=d['content_b64'];mime=d['mime']
  if not isinstance(b,str) or len(b)>(doc.MAX_FILE+2)//3*4:raise ValueError('Размер файла')
  blob=base64.b64decode(b,validate=True)
  if not 0<len(blob)<=doc.MAX_FILE:raise ValueError('Размер файла')
  doc.verify_file(name,mime,blob);sha=hashlib.sha256(blob).hexdigest();id=c.execute('INSERT INTO control9_inspection_evidence(inspection_id,item_id,name,mime,size,sha256,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],d['item_id'],name,mime,len(blob),sha,blob,j(u),now(),reason)).lastrowid;details={'evidence_id':id,'sha256':sha}
 elif a=='answers':
  doc.exact(d,common|{'answers'})
  if group_function(c,u,r)!='inspector' or r['state']!='in_progress':fail(403,'Нет назначения на проведение')
  if not isinstance(d['answers'],dict):raise ValueError('Ответы')
  approved=json.loads(r['checklist']);keys={x['id'] for x in approved};answers=json.loads(r['answers'])
  for k,v in d['answers'].items():
   doc.exact(v,{'state','reason'},{'evidence_ids','evidence'});state=v['state']
   if k not in keys or state not in {'confirmed_compliance','potentially_inconsistent','confirmed_fact','insufficient_data','not_applicable','not_assessed'}:raise ValueError('Пункт')
   ev=inspection_file_rows(c,r,v.get('evidence_ids',[]),k)
   if state in {'confirmed_compliance','confirmed_fact'} and not ev:fail(409,'Нужен существующий файл доказательства этого пункта')
   answers[k]={'state':state,'reason':text(v['reason']),'evidence':ev,'evidence_note':doc.text(v.get('evidence',''),'пояснение',2000,False)}
  changes={'answers':j(answers)}
 elif a=='complete':
  doc.exact(d,common)
  if group_function(c,u,r)!='inspector':fail(403,'Только проверяющий')
  if r['state']!='in_progress':fail(409,'Проверка не ведётся')
  if not r['start']<=stamp(now())<=r['end']:fail(409,'Фактическое окончание вне утверждённого учебного интервала; требуется отдельное решение о продлении')
  ans=json.loads(r['answers']);cl=json.loads(r['checklist'])
  if any(x['required'] and (x['id'] not in ans or ans[x['id']]['state']=='not_assessed') for x in cl):fail(409,'Неполный чек-лист')
  for k,v in ans.items():
   if inspection_file_rows(c,r,[x['id'] for x in v['evidence']],k)!=v['evidence']:fail(409,'Доказательство изменилось')
  changes={'state':'completed','completed_at':now()}
 else:raise ValueError('Действие')
 return bump(c,u,'inspections',r,a,reason,changes,details)
