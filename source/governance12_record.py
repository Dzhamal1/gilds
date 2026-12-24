"""Documentary registration of external synthetic results, never a voting system."""
import datetime as dt,hashlib,json,re,sqlite3
import app,governance12_core as g
from organization import Reject,fail,now,j
BASE=g.BASE
def init():
 with app.connect() as c:init_schema(c)
def init_schema(c):
 g.init_schema(c)
 c.executescript("""
 CREATE TABLE IF NOT EXISTS g12_records(id INTEGER PRIMARY KEY,meeting_id INTEGER NOT NULL REFERENCES g12_meetings(id),organ TEXT NOT NULL,protocol_number TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,state TEXT NOT NULL DEFAULT 'pending_chair',snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,actor TEXT NOT NULL,actor_person TEXT NOT NULL,chair_login TEXT NOT NULL,secretary_login TEXT NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,supersedes_id INTEGER REFERENCES g12_records(id));
 CREATE UNIQUE INDEX IF NOT EXISTS g12_one_current_record ON g12_records(meeting_id) WHERE state<>'withdrawn';
 CREATE UNIQUE INDEX IF NOT EXISTS g12_unique_protocol_number ON g12_records(organ,protocol_number) WHERE state<>'withdrawn';
 CREATE TABLE IF NOT EXISTS g12_record_withdrawals(id INTEGER PRIMARY KEY,record_id INTEGER NOT NULL UNIQUE REFERENCES g12_records(id),version INTEGER NOT NULL,record_sha256 TEXT NOT NULL,actor TEXT NOT NULL,person_key TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES g12_evidence(id),evidence_sha256 TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS g12_attestations(id INTEGER PRIMARY KEY,record_id INTEGER NOT NULL REFERENCES g12_records(id),stage TEXT NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,person_key TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES g12_evidence(id),evidence_sha256 TEXT NOT NULL,record_sha256 TEXT NOT NULL,reason TEXT NOT NULL,stamp TEXT NOT NULL,UNIQUE(record_id,stage),UNIQUE(record_id,person_key),UNIQUE(record_id,evidence_sha256));
 CREATE TABLE IF NOT EXISTS g12_decisions(id INTEGER PRIMARY KEY,record_id INTEGER NOT NULL REFERENCES g12_records(id),meeting_id INTEGER NOT NULL REFERENCES g12_meetings(id),organ TEXT NOT NULL,agenda_id INTEGER NOT NULL,kind TEXT NOT NULL,number TEXT NOT NULL,title TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,outcome TEXT NOT NULL,source_ref TEXT,source_version INTEGER,source_sha256 TEXT,source_payload TEXT,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,registered_at TEXT NOT NULL,UNIQUE(record_id,agenda_id));
 CREATE INDEX IF NOT EXISTS g12_decision_meeting ON g12_decisions(meeting_id,id);
 CREATE TABLE IF NOT EXISTS g12_decision_points(id INTEGER PRIMARY KEY,decision_id INTEGER NOT NULL REFERENCES g12_decisions(id),ordinal INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,kind TEXT NOT NULL,requires_execution INTEGER NOT NULL,source_ref TEXT,source_version INTEGER,source_sha256 TEXT,UNIQUE(decision_id,ordinal));
 """)
 for table in ('g12_record_withdrawals','g12_attestations','g12_decisions','g12_decision_points'):
  for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Immutable documentary decision'); END")
def iso_date(v):return dt.date.fromisoformat(g.date(v))
def hash64(v):
 if not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{64}',v):raise ValueError('Хэш')
 return v
def count(v):
 if type(v) is not int or not 0<=v<=g.MAX_SEATS:raise ValueError('Число голосов')
 return v
def row(c,t,id):
 x=c.execute(f'SELECT * FROM {t} WHERE id=?',(g.ident(id),)).fetchone()
 if not x:fail(404,'Запись недоступна')
 return dict(x)
def source(c,x,validate=True):
 ref=x.get('source_ref');version=x.get('source_version');sha=x.get('source_sha256')
 if ref is None and version is None and sha is None:return None,None,None
 g.exact(ref,{'module','id'});g.ident(ref['id']);g.ident(version);hash64(sha)
 if ref['module'] not in {'membership7','control9','finance11','disciplinary10','legal10','governance12_execution','local'}:raise ValueError('Предметная связь')
 if validate:
  import governance12_execution as ex
  actual=ex.profile_source(c,ref)
  if not actual or actual.get('version')!=version or actual.get('sha256')!=sha:fail(409,'Предметное основание изменилось или отсутствует')
  if ref['module']=='legal10' and x.get('source_payload') is not None:
   p=x['source_payload'];canonical=actual.get('source_payload') or {}
   if not isinstance(p,dict) or any(p.get(k)!=canonical.get(k) for k in ('amount_cents','fund')):fail(409,'Размер или фонд не соответствует проверенному проекту выплаты')
 return ref,version,sha
def native_read(c,u,ref):
    if not ref:return True
    module=ref['module'];id=g.ident(ref['id'])
    if module=='membership7':
        import membership7 as m
        r=m.raw(c,id);return bool(r and m.can(c,u,r,'read'))
    if module=='control9':
        import control9_schedule as m
        r=m.row(c,'plans',id);return bool(r and m.visible(c,u,'plans',r))
    if module=='finance11':
        import finance11_reconcile as f
        try:f.fund_act_detail(c,u,id);return u['role']!='uit'
        except Reject:return False
    if module=='disciplinary10':
        import discipline10 as dk
        return bool(dk.read(c,u,dk.raw(c,id)))
    if module=='legal10':
        import legal10
        return bool(legal10.payout_native_read(c,u,id))
    if module=='local':
        import documents6 as doc
        return bool(doc.allowed(c,u,id))
    if module=='governance12_execution':
        import governance12_execution as ex
        try:return bool(ex.visible(c,u,ex.raw(c,id)))
        except Reject:return False
    return False
def source_projection(c,u,module,id):
    ref={'module':module,'id':id}
    if not g.account(c,u) or not any(g.can(c,u,o,'register') for o in g.ORGANS) or not native_read(c,u,ref):fail(404,'Предметный источник недоступен')
    import governance12_execution as ex
    d=ex.profile_source(c,ref)
    return {k:d[k] for k in ('module','id','version','sha256','local_only')}
def payload(kind,x):
 p=x.get('source_payload')
 if kind.startswith('membership_'):
  if not x.get('source_ref') or x['source_ref']['module']!='membership7':fail(409,'Нужно конкретное дело членства')
  required={'outcome','decision_number','registry_number','payment_requirements'}
  if kind=='membership_payment_extension':required.add('new_deadline')
  if kind=='membership_exclusion' and isinstance(p,dict) and p.get('outcome')=='approve':required|={'effective_date','effective_basis'}
  g.exact(p,required);g.txt(p['decision_number'],150)
  if p['outcome'] not in {'approve','refuse'} or p['registry_number'] is not None and not isinstance(p['registry_number'],str) or not isinstance(p['payment_requirements'],dict) or set(p['payment_requirements'])-{'entry_fee','vv','odo'}:raise ValueError('Предметные параметры')
  for v in p['payment_requirements'].values():
   if not isinstance(v,str) or not re.fullmatch(r'\d{1,12}\.\d{2}',v):raise ValueError('Учебная сумма')
  if kind=='membership_payment_extension':g.date(p['new_deadline'])
  if kind=='membership_exclusion' and p['outcome']=='approve':g.date(p['effective_date']);g.txt(p['effective_basis'],2000)
 elif kind=='compensation_payout':
  if not x.get('source_ref') or x['source_ref']['module']!='legal10':fail(409,'Нужно конкретное действие юридического дела о выплате из КФ')
  g.exact(p,{'outcome','amount_cents','fund'})
  if p['outcome'] not in {'approve','refuse'} or type(p['amount_cents']) is not int or not 0<p['amount_cents']<=10**14 or p['fund'] not in {'VV','ODO'}:raise ValueError('Учебная сумма и вид компенсационного фонда')
 elif kind in {'disciplinary_appeal','disciplinary_recommendation'}:
  if not x.get('source_ref') or x['source_ref']['module']!='disciplinary10':fail(409,'Нужен точный пакет ДК')
  g.exact(p,{'result','protocol'});g.txt(p['result'],100);g.txt(p['protocol'],200)
 elif p is not None or kind in {'control_plan','control_plan_next_year'}:
  # Narrow additional record formats; no arbitrary client mutation instruction.
  if kind in {'control_plan','control_plan_next_year'}:
   if not x.get('source_ref') or x['source_ref']['module']!='control9':fail(409,'Нужен конкретный план КК')
   g.exact(p,{'outcome','protocol'}|({'shift_id','new_start','new_end'} if kind=='control_plan_next_year' else set()))
   if p['outcome'] not in {'approve','refuse'}:raise ValueError('Исход')
   g.txt(p['protocol'],200)
   if kind=='control_plan_next_year':
    g.ident(p['shift_id']);p=dict(p);p['new_start']=g.timestamp(p['new_start']);p['new_end']=g.timestamp(p['new_end'])
    if p['new_start']>p['new_end']:raise ValueError('Период переноса')
  else:raise ValueError('Предметные параметры не применимы')
 return p
def normalized_point(c,x,i,question_source):
 g.exact(x,{'kind','title','body','requires_execution'},{'source_ref','source_version','source_sha256'})
 kind=x['kind'];required=x['requires_execution']
 if kind not in {'instruction','profile_handoff','information'} or type(required) is not bool or required!=(kind!='information'):raise ValueError('Тип пункта')
 ref,v,sha=source(c,x)
 if kind=='profile_handoff' and ref is None:ref,v,sha=question_source
 if kind=='profile_handoff' and ref is None:fail(409,'Нет предметного основания')
 return {'ordinal':i,'kind':kind,'title':g.txt(x['title'],200),'body':g.txt(x['body']),'requires_execution':required,'source_ref':ref,'source_version':v,'source_sha256':sha}
def actual_roster(c,m,check_live=True):
 if m['state'] not in {'convened','recorded'} or not m['roster'] or g.hashobj(m['roster'])!=m['roster_hash']:fail(409,'Нет зафиксированного состава')
 if check_live:
  for x in m['roster']:
   a=g.mandate_live(c,x['id'],m['organ'],m['convened_on']);g.mandate_live(c,x['id'],m['organ'],g.today())
   if any(a[k]!=x[k] for k in ('person_key','member_key','org_id','independent','start','end','basis')):fail(409,'Мандат изменился')
  # New appointments after convening must be reconciled, not silently counted.
  if g.hashobj(g.roster(c,m['organ'],m['convened_on']))!=m['roster_hash']:fail(409,'Состав изменился')
 return {x['id']:x for x in m['roster']}
def proof_plain(c,m,id,kind):
 p=g.proof(c,m['id'],id,kind)
 return {'id':p['id'],'kind':p['kind'],'sha256':p['sha256'],'observed_on':p['observed_on']}
def date_evidence(c,m,d,held):
 proofs={}
 for n,kind in [('protocol_evidence_id','protocol'),('materials_evidence_id','materials'),('notice_evidence_id','notice'),('pre_materials_evidence_id','pre_materials'),('roster_evidence_id','roster')]:
  proofs[n]=proof_plain(c,m,d[n],kind)
 if any(proofs[k]['observed_on']<held for k in ('protocol_evidence_id','materials_evidence_id')):fail(409,'Итоговый документ предшествует заседанию')
 if proofs['roster_evidence_id']['observed_on']>held:fail(409,'Состав не доказан на дату заседания')
 notice_gap=(iso_date(held)-iso_date(proofs['notice_evidence_id']['observed_on'])).days
 prior_gap=(iso_date(held)-iso_date(proofs['pre_materials_evidence_id']['observed_on'])).days
 if notice_gap<(30 if m['organ']=='assembly' and m['format']!='absentee' else 5 if m['organ']=='council' and m['format']!='absentee' else 1):fail(409,'Нет своевременного доказательства уведомления')
 if prior_gap<(10 if m['organ']=='assembly' and m['format']!='absentee' else 1):fail(409,'Нет своевременного доказательства ознакомления')
 ids=[x['id'] for x in proofs.values()]
 if len(set(ids))!=len(ids) or len({x['sha256'] for x in proofs.values()})!=len(ids):fail(409,'Нужны раздельные доказательства')
 return proofs
def normalize_attendance(c,m,d,roster):
 raw=d['attendance']
 if not isinstance(raw,list) or not raw or len(raw)>len(roster):raise ValueError('Регистрация присутствия')
 ids=set();people=set();out=[]
 for x in raw:
  g.exact(x,{'mandate_id'},{'evidence_id','representative_key','ballot_evidence_id'})
  id=g.ident(x['mandate_id'])
  if id not in roster or id in ids:fail(409,'Нет уникального мандата')
  seat=roster[id];person=seat['person_key'];representative=x.get('representative_key')
  if representative is not None:
   if not x.get('evidence_id'):fail(409,'Нет доверенности представителя')
   person=g.txt(representative,120)
  if person in people:fail(409,'Один представитель уже зарегистрирован')
  proof=proof_plain(c,m,x['evidence_id'],'mandate') if x.get('evidence_id') else None
  ballot=proof_plain(c,m,x['ballot_evidence_id'],'ballot') if x.get('ballot_evidence_id') else None
  if m['format']=='absentee' and not ballot:fail(409,'Нет доказательства действительного бюллетеня')
  if m['format']!='absentee' and ballot:raise ValueError('Бюллетень другого формата')
  ids.add(id);people.add(person);out.append({'mandate_id':id,'person_key':person,'proof':proof,'ballot':ballot})
 if m['format']=='absentee':
  ballots=[x['ballot'] for x in out]
  if len({x['sha256'] for x in ballots})!=len(ballots):fail(409,'Повтор бюллетеня')
 return out
def question(c,m,d,agenda,attendance,total,chair_mandate,held):
 g.exact(d,{'agenda_id','yes','no','abstain','invalid','not_voted','recused','chair_vote','outcome','points'},{'source_ref','source_version','source_sha256','source_payload','secret_ballot'})
 if d['agenda_id']!=agenda['id']:raise ValueError('Повестка')
 y,n,a,invalid,not_voted=[count(d[k]) for k in ('yes','no','abstain','invalid','not_voted')]
 rec=d['recused']
 if not isinstance(rec,list):raise ValueError('Отводы')
 blocked=set();recused=[]
 for z in rec:
  g.exact(z,{'mandate_id','evidence_id'});mid=g.ident(z['mandate_id'])
  if mid not in {x['mandate_id'] for x in attendance} or mid in blocked:fail(409,'Некорректный отвод')
  blocked.add(mid);recused.append({'mandate_id':mid,'proof':proof_plain(c,m,z['evidence_id'],'recusal')})
 present=len(attendance)-len(blocked)
 if present*2<=total:fail(409,'Нет бесспорного кворума (ровно половина требует правовой сверки)')
 if y+n+a+invalid+not_voted!=present:fail(409,'Агрегаты не соответствуют составу')
 secret=d.get('secret_ballot',agenda['kind'] in {'assembly_elect_council','assembly_elect_president'})
 if type(secret) is not bool or agenda['kind'] in {'assembly_elect_council','assembly_elect_president'} and not secret:fail(409,'Выборы должны быть тайными')
 cv=d['chair_vote']
 if cv not in {None,'yes','no','abstain'} or secret and cv is not None or cv is not None and chair_mandate in blocked:fail(409,'Недопустимый индивидуальный голос')
 if m['format']=='absentee' and secret:fail(409,'Для тайного заочного опроса требуется отдельное подтверждённое обезличенное основание; пилот не связывает выбор с мандатом')
 if m['format']=='absentee' and (invalid or not_voted or cv is not None):fail(409,'В заочной явке учитываются только действительные бюллетени; отдельная диагностика нужна вне подсчёта')
 if agenda['kind'] in g.EXCLUSIVE or agenda['kind']=='council_suspend':
  accepted=3*y>=2*present;all_present=3*y>=2*len(attendance)
 else:
  accepted=2*y>present or (m['organ']=='council' and m['format']!='absentee' and not secret and y==n and y+n==present and cv=='yes')
  all_present=2*y>len(attendance) or (not blocked and accepted)
 if blocked and accepted!=all_present and d['outcome']!='deferred':fail(409,'Отвод меняет порог: требуется документированная правовая сверка')
 outcome=d['outcome']
 if outcome not in {'approved','rejected','deferred'}:raise ValueError('Результат')
 if outcome!='deferred' and accepted!=(outcome=='approved'):fail(409,'Итог не соответствует агрегатам')
 if outcome=='deferred' and (y or n or a or invalid or not_voted!=present):fail(409,'Перенос фиксируется без результата голосования')
 qsrc=source(c,d);params=payload(agenda['kind'],d)
 if agenda['kind']=='membership_exclusion' and params.get('outcome')=='approve' and params['effective_date']<held:fail(409,'Дата действия решения предшествует заседанию; нужна отдельная правовая проверка')
 if not isinstance(d['points'],list) or len(d['points'])>100:raise ValueError('Пункты')
 if outcome=='approved' and not d['points'] or outcome!='approved' and d['points']:fail(409,'Исполнительские пункты только для принятого решения')
 points=[normalized_point(c,x,i,qsrc) for i,x in enumerate(d['points'],1)]
 return {'agenda_id':agenda['id'],'kind':agenda['kind'],'title':agenda['title'],'yes':y,'no':n,'abstain':a,'invalid':invalid,'not_voted':not_voted,'present':present,'recused':recused,'chair_vote':cv,'secret_ballot':secret,'outcome':outcome,'points':points,'source_ref':qsrc[0],'source_version':qsrc[1],'source_sha256':qsrc[2],'source_payload':params}
def _commission(c,m,d):
 if m['organ']!='assembly':return []
 groups=d.get('commissions')
 if not isinstance(groups,list) or {x.get('kind') for x in groups}!={'mandate','counting','editorial'} or len(groups)!=3:fail(409,'Обязательны три рабочие комиссии ОС')
 out=[]
 for x in groups:
  g.exact(x,{'kind','member_keys','evidence_id'})
  members=x['member_keys']
  if not isinstance(members,list) or not 3<=len(members)<=100 or len({g.txt(v,120) for v in members})!=len(members):fail(409,'Нужно не менее трёх состава комиссии')
  out.append({'kind':x['kind'],'member_keys':members,'proof':proof_plain(c,m,x['evidence_id'],'commission')})
 if len({x['proof']['sha256'] for x in out})!=3:fail(409,'Нужны раздельные протоколы комиссий')
 return out
def create_record(c,u,d):
 g.exact(d,{'meeting_id','meeting_version','protocol_number','held_on','chair_login','secretary_login','chair_mandate_id','protocol_evidence_id','materials_evidence_id','notice_evidence_id','pre_materials_evidence_id','roster_evidence_id','attendance','questions','reason'},{'commissions','substitute_evidence_id','poll_end','supersedes_id'})
 with g.atomic(c,'g12_record'):
  m=g.scoped(c,u,d['meeting_id'],'register')
  if type(d['meeting_version']) is not int or d['meeting_version']!=m['version'] or m['state']!='convened':fail(409,'Версия заседания изменилась или не созвано')
  previous=c.execute('SELECT id,state FROM g12_records WHERE meeting_id=? ORDER BY id DESC LIMIT 1',(m['id'],)).fetchone();supersedes=d.get('supersedes_id')
  if previous and (previous['state']!='withdrawn' or supersedes!=previous['id']) or not previous and supersedes is not None:fail(409,'Нужна точная ссылка на отозванный черновик; повторная регистрация недоступна')
  held=g.date(d['held_on'])
  if held!=g.day_of(m['scheduled_at']) or held>g.today():fail(409,'Фактическая дата не соответствует зафиксированной дате завершения')
  rs=actual_roster(c,m);att=normalize_attendance(c,m,d,rs);chairid=g.ident(d['chair_mandate_id']) if d['chair_mandate_id'] is not None else None
  chair_login=g.txt(d['chair_login'],100);sec_login=g.txt(d['secretary_login'],100)
  chair={'login':chair_login,'role':'president'}
  if not g.can(c,chair,m['organ'],'chair',m['id']):
   chair['role']='deputy_council'
   if not g.can(c,chair,m['organ'],'chair',m['id']) or not d.get('substitute_evidence_id'):fail(409,'Нет действующего председательствующего')
  secretary={'login':sec_login,'role':'council_secretary' if m['organ']=='council' else 'assembly_secretary'}
  if not g.can(c,secretary,m['organ'],'secretary',m['id']) or g.person(c,chair)==g.person(c,secretary) or (m['organ']=='council' or chairid is not None) and (chairid not in {x['mandate_id'] for x in att} or rs[chairid]['person_key']!=g.person(c,chair)):fail(409,'Нет независимого председательствующего и секретаря')
  proofs=date_evidence(c,m,d,held);poll_end=g.date(d['poll_end']) if d.get('poll_end') else None
  if m['format']=='absentee':
   if poll_end!=held:fail(409,'Нет срока завершения внешнего опроса')
   if any(x['ballot']['observed_on']>poll_end or x['ballot']['observed_on']<m['convened_on'] for x in att):fail(409,'Бюллетень вне срока')
  elif poll_end is not None:raise ValueError('Срок опроса')
  sub=proof_plain(c,m,d['substitute_evidence_id'],'mandate') if d.get('substitute_evidence_id') else None
  if chair['role']=='deputy_council' and (not sub or sub['observed_on']>held):fail(409,'Нет своевременного основания замещения')
  qs=d['questions'];ag=m['agenda']
  if not isinstance(qs,list) or len(qs)!=len(ag) or {q.get('agenda_id') for q in qs}!={x['id'] for x in ag}:fail(409,'Не все вопросы повестки зарегистрированы')
  for q in qs:
   for item in [q,*q.get('points',[])]:
    ref=item.get('source_ref')
    if ref is not None:
     g.exact(ref,{'module','id'})
     if not native_read(c,u,ref):fail(404,'Предметный источник недоступен')
  qs=[question(c,m,next(q for q in qs if q['agenda_id']==a['id']),a,att,len(rs),chairid,held) for a in ag]
  snapshot={'meeting_id':m['id'],'supersedes_id':supersedes,'organ':m['organ'],'format':m['format'],'held_on':held,'poll_end':poll_end,'roster_hash':m['roster_hash'],'agenda_hash':g.hashobj(ag),'total':len(rs),'attendance':att,'chair':chair,'secretary':secretary,'chair_mandate_id':chairid,'substitute':sub,'proofs':proofs,'commissions':_commission(c,m,d),'questions':qs,'local_only':True}
  id=c.execute('INSERT INTO g12_records(meeting_id,organ,protocol_number,snapshot,sha256,actor,actor_person,chair_login,secretary_login,reason,created_at,supersedes_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(m['id'],m['organ'],g.txt(d['protocol_number'],100),j(snapshot),g.hashobj(snapshot),u['login'],g.person(c,u),chair_login,sec_login,g.txt(d['reason']),now(),supersedes)).lastrowid
  return record_detail(c,u,id)
def verify_snapshot(c,r,live=False):
 s=json.loads(r['snapshot']);m=g.raw(c,r['meeting_id'])
 if g.hashobj(s)!=r['sha256'] or s['roster_hash']!=m['roster_hash'] or s['agenda_hash']!=g.hashobj(m['agenda']):fail(409,'Состав, повестка или протокол изменились')
 actual_roster(c,m,live)
 proofs=list(s['proofs'].values())
 if s['substitute']:proofs.append(s['substitute'])
 proofs.extend(z['proof'] for z in s['commissions'])
 for a in s['attendance']:
  proofs.extend(x for x in (a['proof'],a['ballot']) if x)
 for q in s['questions']:
  proofs.extend(z['proof'] for z in q['recused'])
  if live:
   source(c,q)
   for p in q['points']:source(c,p)
 for p in proofs:
  if proof_plain(c,m,p['id'],p['kind'])!=p:fail(409,'Доказательство изменилось')
 return s,m
def attestations(c,id):
 return [dict(x) for x in c.execute('SELECT * FROM g12_attestations WHERE record_id=? ORDER BY id',(id,))]
def seal(c,r,s,m):
 for q in s['questions']:
  number=r['protocol_number']+'/'+str(q['agenda_id'])
  snap={'record_sha256':r['sha256'],'question':q,'meeting_id':m['id'],'organ':r['organ'],'number':number}
  sha=g.hashobj(snap)
  id=c.execute('INSERT INTO g12_decisions(record_id,meeting_id,organ,agenda_id,kind,number,title,outcome,source_ref,source_version,source_sha256,source_payload,snapshot,sha256,registered_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],m['id'],r['organ'],q['agenda_id'],q['kind'],number,q['title'],q['outcome'],j(q['source_ref']) if q['source_ref'] else None,q['source_version'],q['source_sha256'],j(q['source_payload']) if q['source_payload'] else None,j(snap),sha,now())).lastrowid
  for p in q['points']:
   c.execute('INSERT INTO g12_decision_points(decision_id,ordinal,title,body,kind,requires_execution,source_ref,source_version,source_sha256) VALUES(?,?,?,?,?,?,?,?,?)',(id,p['ordinal'],p['title'],p['body'],p['kind'],int(p['requires_execution']),j(p['source_ref']) if p['source_ref'] else None,p['source_version'],p['source_sha256']))
  # Downstream hook is atomic with sealed record, never generates a vote.
  if q['outcome']=='approved' and any(p['requires_execution'] for p in q['points']):
   import governance12_execution as ex
   ex.on_decision_registered(c,id,1,sha)
def withdraw_pending(c,u,id,d):
    g.exact(d,{'version','action','reason','evidence_id'})
    with g.atomic(c,'g12_withdraw'):
        r=row(c,'g12_records',id);m=g.scoped(c,u,r['meeting_id'],'register');g.check_version(d,r)
        if r['state'] not in {'pending_chair','pending_secretary'}:fail(409,'Отзыв допустим только до окончательной фиксации')
        proof=g.proof(c,m['id'],d['evidence_id'],'withdrawal')
        pk=g.person(c,u)
        if proof['actor']!=u['login'] or proof['person_key']!=pk or proof['observed_on']<json.loads(r['snapshot'])['held_on']:fail(409,'Требуется своё документированное основание отзыва')
        reason=g.txt(d['reason'])
        c.execute('INSERT INTO g12_record_withdrawals(record_id,version,record_sha256,actor,person_key,evidence_id,evidence_sha256,reason,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(id,r['version']+1,r['sha256'],u['login'],pk,proof['id'],proof['sha256'],reason,now()))
        if c.execute("UPDATE g12_records SET state='withdrawn',version=version+1 WHERE id=? AND version=?",(id,r['version'])).rowcount!=1:fail(409,'Версия изменилась')
        return record_detail(c,u,id)
def attest(c,u,id,d):
 g.exact(d,{'version','action','reason','evidence_id'});act=d['action']
 if act=='withdraw_pending':return withdraw_pending(c,u,id,d)
 stage={'attest_chair':'chair','attest_secretary':'secretary'}.get(act)
 if not stage:fail(403,'Допустима только документарная фиксация')
 with g.atomic(c,'g12_attestation'):
  r=row(c,'g12_records',id);m=g.scoped(c,u,r['meeting_id'],stage);g.check_version(d,r)
  if r['state']!=('pending_chair' if stage=='chair' else 'pending_secretary'):fail(409,'Неверный этап удостоверения')
  s,m=verify_snapshot(c,r,True);who=s[stage]
  if any(u.get(k)!=who[k] for k in ('login','role')):fail(403,'Удостоверяет именно зарегистрированный участник')
  if not g.can(c,s['chair'],m['organ'],'chair',m['id']) or not g.can(c,s['secretary'],m['organ'],'secretary',m['id']) or g.person(c,s['chair'])==g.person(c,s['secretary']):fail(409,'Назначение подписанта изменилось')
  p=g.proof(c,m['id'],d['evidence_id'],'signature');pk=g.person(c,u)
  if p['person_key']!=pk or p['actor']!=u['login'] or p['actor_role']!=u['role'] or p['observed_on']<s['held_on'] or p['sha256'] in {q['sha256'] for q in s['proofs'].values()}:fail(409,'Требуется отдельное собственное доказательство удостоверения')
  c.execute('INSERT INTO g12_attestations(record_id,stage,actor,role,person_key,evidence_id,evidence_sha256,record_sha256,reason,stamp) VALUES(?,?,?,?,?,?,?,?,?,?)',(id,stage,u['login'],u['role'],pk,p['id'],p['sha256'],r['sha256'],g.txt(d['reason']),now()))
  state='pending_secretary' if stage=='chair' else 'sealed'
  if c.execute('UPDATE g12_records SET state=?,version=version+1 WHERE id=? AND version=?',(state,id,r['version'])).rowcount!=1:fail(409,'Версия изменилась')
  if state=='sealed':
   g.bump(c,u,m,'recorded','Зарегистрирован учебный протокол',{'state':'recorded'})
   seal(c,r,s,m)
  return record_detail(c,u,id)
def points_for(c,id):
 return [dict(x)|{'source_ref':json.loads(x['source_ref']) if x['source_ref'] else None,'requires_execution':bool(x['requires_execution'])} for x in c.execute('SELECT * FROM g12_decision_points WHERE decision_id=? ORDER BY ordinal',(id,))]
def execution_points(c,id):return points_for(c,g.ident(id))
def attest_verified(c,r,m,s):
 at=attestations(c,r['id'])
 if r['state']!='sealed' or len(at)!=2 or {a['stage'] for a in at}!={'chair','secretary'} or len({a['person_key'] for a in at})!=2:fail(409,'Нет двух независимых удостоверений')
 for a in at:
  p=g.proof(c,m['id'],a['evidence_id'],'signature')
  if a['record_sha256']!=r['sha256'] or a['evidence_sha256']!=p['sha256'] or p['person_key']!=a['person_key'] or p['actor']!=a['actor'] or s[a['stage']]!={'login':a['actor'],'role':a['role']}:fail(409,'Удостоверение изменилось')
 return at
def execution_snapshot(c,id,expected_version,expected_sha256):
 d=row(c,'g12_decisions',id)
 if d['version']!=expected_version or d['sha256']!=expected_sha256:fail(409,'Версия решения изменилась')
 record=row(c,'g12_records',d['record_id']);s,m=verify_snapshot(c,record,False);at=attest_verified(c,record,m,s)
 snap=json.loads(d['snapshot'])
 if g.hashobj(snap)!=d['sha256'] or snap['record_sha256']!=record['sha256']:fail(409,'Нарушена целостность решения')
 q=next((x for x in s['questions'] if x['agenda_id']==d['agenda_id']),None)
 if q!=snap['question'] or any(q[k]!=d[k] for k in ('outcome','kind','title','source_version','source_sha256')) or q['source_ref']!=(json.loads(d['source_ref']) if d['source_ref'] else None) or q['source_payload']!=(json.loads(d['source_payload']) if d['source_payload'] else None) or d['organ']!=snap['organ'] or d['number']!=snap['number'] or d['meeting_id']!=snap['meeting_id']:fail(409,'Решение не соответствует протоколу')
 pts=points_for(c,id)
 if [{k:v for k,v in x.items() if k not in {'id','decision_id'}} for x in pts]!=q['points']:fail(409,'Пункты решения изменились')
 chair=next(a for a in at if a['stage']=='chair')
 base={k:d[k] for k in ('id','version','organ','kind','number','title','record_id','meeting_id','sha256','registered_at','outcome','source_version','source_sha256')}
 return base|{'source_ref':q['source_ref'],'source_payload':q['source_payload'],'points':pts,'held_on':s['held_on'],'owner':{'login':chair['actor'],'role':chair['role']},'owner_person':chair['person_key'],'meeting':{'mode':s['format'],'total':s['total'],'present':q['present'],'yes':q['yes'],'no':q['no'],'abstain':q['abstain'],'invalid':q['invalid'],'not_voted':q['not_voted'],'chair_login':s['chair']['login'],'chair_vote':q['chair_vote'] or 'abstain'},'protocol_evidence_id':s['proofs']['protocol_evidence_id']['id'],'protocol_sha256':s['proofs']['protocol_evidence_id']['sha256'],'chair_attestation':{k:chair[k] for k in ('actor','role','evidence_id','evidence_sha256','stamp')},'secretary_attestation':{k:next(a for a in at if a['stage']=='secretary')[k] for k in ('actor','role','evidence_id','evidence_sha256','stamp')},'local_only':True}
def verified_source(c,u,decision_id,kind,source_id,source_version,source_hash):
 d=row(c,'g12_decisions',decision_id);g.scoped(c,u,d['meeting_id'])
 result=execution_snapshot(c,decision_id,d['version'],d['sha256'])
 expected_module='membership7' if kind.startswith('membership_') else 'control9' if kind in {'control_plan','control_plan_next_year'} else 'disciplinary10' if kind in {'disciplinary_appeal','disciplinary_recommendation'} else 'legal10' if kind=='compensation_payout' else None
 if result['kind']!=kind or result['outcome']!='approved' or not result['source_ref'] or expected_module and result['source_ref']['module']!=expected_module or result['source_ref']['id']!=source_id or result['source_version']!=source_version or result['source_sha256']!=source_hash:fail(409,'Решение не соответствует предметному основанию')
 source(c,result);return result
def record_detail(c,u,id):
 r=row(c,'g12_records',id);m=g.scoped(c,u,r['meeting_id']);base={k:r[k] for k in ('id','meeting_id','organ','version','state','created_at','supersedes_id')}
 if u['role']=='uit':return base|{'capabilities':{}}
 s=json.loads(r['snapshot']);withdrawal=c.execute('SELECT version,actor,evidence_id,evidence_sha256,reason,stamp FROM g12_record_withdrawals WHERE record_id=?',(id,)).fetchone()
 base.update(withdrawal=dict(withdrawal) if withdrawal else None,protocol_number=r['protocol_number'],sha256=r['sha256'],held_on=s['held_on'],total=s['total'],present=len(s['attendance']),questions=s['questions'],proofs=s['proofs'],commissions=[{'kind':x['kind'],'count':len(x['member_keys']),'proof':x['proof']} for x in s['commissions']],attestations=[{k:v for k,v in x.items() if k!='person_key'} for x in attestations(c,id)],decisions=[{k:x[k] for k in ('id','version','kind','number','title','outcome','sha256')} for x in c.execute('SELECT * FROM g12_decisions WHERE record_id=? ORDER BY id',(id,))],capabilities={'withdraw_pending':r['state'] in {'pending_chair','pending_secretary'} and g.can(c,u,m['organ'],'register',m['id']),'attest_chair':r['state']=='pending_chair' and all(u.get(k)==s['chair'][k] for k in ('login','role')) and g.can(c,u,m['organ'],'chair',m['id']),'attest_secretary':r['state']=='pending_secretary' and all(u.get(k)==s['secretary'][k] for k in ('login','role')) and g.can(c,u,m['organ'],'secretary',m['id'])})
 # No personal choice exposed for secret ballots; no per-person attendance data.
 return base
def officer_organs(c,u):
 if not g.table(c,'g12_officer_records'):return []
 import governance12_execution as ex
 read=getattr(ex,'officer_read',None)
 return [organ for organ in ('president','director') if read(c,u,organ)] if read else [organ for organ in ('president','director') if ex.officer_can(c,u,organ,{'owner','secretary','deputy'})]
def decision_detail(c,u,id):
 if id>=10**12 and g.table(c,'g12_officer_records'):
  import governance12_execution as ex
  r=ex.order_raw(c,id)
  if r['organ'] not in officer_organs(c,u) or r['state']!='registered':fail(404,'Решение недоступно')
  snap=ex.noncollegiate_snapshot(c,id,r['version'],r['sha256'])
  return {'id':id,'record_id':id,'meeting_id':None,'organ':r['organ'],'kind':snap['kind'],'number':r['number'],'title':r['title'],'version':r['version'],'outcome':'recorded','sha256':r['sha256'],'registered_at':r['registered_at'],'held_on':r['meeting_date'],'points':snap['points'],'local_only':True,'recorded_only':True}
 d=row(c,'g12_decisions',id);g.scoped(c,u,d['meeting_id'])
 if u['role']=='uit':return {k:d[k] for k in ('id','record_id','meeting_id','organ','version','outcome','registered_at')}
 v=execution_snapshot(c,id,d['version'],d['sha256']);v.pop('owner_person');return v
def listing(c,u,k,q):
 extra={'execution_state','due_before','due_from','responsible'} if k=='decisions' else set()
 g.exact(q,set(),{'organ','kind','state','q','cursor','limit','outcome'}|extra)
 officer=officer_organs(c,u) if k=='decisions' else []
 has=g.has_grant(c,u)
 if not has and not officer:fail(403,'Раздел недоступен')
 cond,args=g.scope_sql(c,u);conds=[cond]
 if k=='decisions':
  fields='d.id,d.meeting_id,d.organ,d.version,d.outcome,d.registered_at,d.kind,d.number,d.title,d.sha256'
  eligible='SELECT '+fields+' FROM g12_decisions d JOIN g12_meetings m ON m.id=d.meeting_id WHERE '+cond
  if officer:
   eligible+=" UNION ALL SELECT id,NULL meeting_id,organ,version,'recorded' outcome,registered_at,CASE WHEN organ='president' THEN 'president_instruction' ELSE record_type END kind,number,title,sha256 FROM g12_officer_records WHERE state='registered' AND organ IN (SELECT value FROM json_each(?))";args.append(j(officer))
  conds=['1']
 for name,options in [('organ',g.ORGANS|({'director','president'} if k=='decisions' else set())),('kind',g.COUNCIL|g.ASSEMBLY|({'president_instruction','weekly_meeting','monthly_meeting','quarterly_report'} if k=='decisions' else set())),('state',{'pending_chair','pending_secretary','sealed','withdrawn'}),('outcome',{'approved','rejected','deferred','recorded'})]:
  v=g.qvalue(q,name)
  if v is not None:
   if v not in options or (name=='state')!=(k=='records') and name in {'state','outcome'} or name=='kind' and k=='records':raise ValueError('Фильтр')
   conds.append('d.'+name+'=?');args.append(v)
 term=g.qvalue(q,'q','')
 if term:
  if u['role']=='uit':fail(403,'Поиск технических сведений ограничен')
  field='d.protocol_number' if k=='records' else 'd.number||\' \'||d.title';conds.append(field+' LIKE ? ESCAPE \'!\'');args.append('%'+g.txt(term,150).replace('!','!!').replace('%','!%').replace('_','!_')+'%')
 # Derive completion and dates from actual linked drafts/tasks. The scope
 # predicate is applied before count and page; no extra per-row SQL.
 task_table=g.table(c,'governance12_task_drafts')
 state_sql="'unknown'"
 due_sql='NULL'
 responsible_sql='NULL'
 if k=='decisions':
  no_points="NOT EXISTS(SELECT 1 FROM g12_decision_points p WHERE p.decision_id=d.id AND p.requires_execution=1)"
  if g.table(c,'g12_officer_records'):
   no_points="CASE WHEN d.id>=1000000000000 THEN NOT EXISTS(SELECT 1 FROM g12_officer_records o JOIN json_each(o.points) p WHERE o.id=d.id AND json_extract(p.value,'$.requires_execution')=1) ELSE ("+no_points+") END"
  state_sql="CASE WHEN "+no_points+" THEN 'not_required' ELSE 'unknown' END"
  if task_table:
   rel='FROM governance12_task_drafts t WHERE t.decision_id=d.id'
   state_sql="CASE WHEN "+no_points+" THEN 'not_required' WHEN NOT EXISTS(SELECT 1 "+rel+") THEN 'unknown' WHEN NOT EXISTS(SELECT 1 "+rel+" AND t.state!='closed') THEN 'closed' WHEN EXISTS(SELECT 1 "+rel+" AND t.deadline IS NOT NULL AND t.deadline<date('now') AND t.state!='closed') THEN 'overdue' WHEN NOT EXISTS(SELECT 1 "+rel+" AND t.state!='draft') THEN 'draft' ELSE 'in_progress' END"
   due_sql="(SELECT MIN(t.deadline) "+rel+" AND t.state!='closed')"
   responsible_sql="(SELECT group_concat(DISTINCT json_extract(t.executor,'$.login')) "+rel+" AND t.executor IS NOT NULL AND t.state!='closed')"
  state=g.qvalue(q,'execution_state')
  if state is not None:
   if state not in {'not_required','unknown','closed','overdue','draft','in_progress'}:raise ValueError('Фильтр исполнения')
   conds.append("("+state_sql+")=?");args.append(state)
  for key,op in [('due_before','<='),('due_from','>=')]:
   v=g.qvalue(q,key)
   if v is not None:
    conds.append(due_sql+op+'?');args.append(g.date(v))
  responsible=g.qvalue(q,'responsible')
  if responsible is not None:
   if u['role']=='uit':fail(403,'Технический поиск ограничен')
   if not task_table:conds.append('0')
   else:conds.append("EXISTS(SELECT 1 FROM governance12_task_drafts t WHERE t.decision_id=d.id AND json_extract(t.executor,'$.login')=?)");args.append(g.txt(responsible,160))
 limit=g.qnum(q,'limit',25,1,100);cursor=g.qnum(q,'cursor',0,0,2**63-1);base=(' FROM ('+eligible+') d WHERE ' if k=='decisions' else f' FROM g12_{k} d JOIN g12_meetings m ON m.id=d.meeting_id WHERE ')+' AND '.join(conds)
 total=c.execute('SELECT count(*)'+base,args).fetchone()[0];fields='d.id,d.meeting_id,d.organ,d.version'
 fields+=',d.state,d.created_at' if k=='records' else ',d.outcome,d.registered_at'
 if u['role']!='uit':fields+=',d.protocol_number' if k=='records' else ',d.kind,d.number,d.title,d.sha256,('+state_sql+') execution_state,'+due_sql+' due,'+responsible_sql+' responsible'
 rows=[dict(x) for x in c.execute('SELECT '+fields+base+(' AND d.id<?' if cursor else '')+' ORDER BY d.id DESC LIMIT ?',(*args,*([cursor] if cursor else []),limit+1))]
 return {'items':rows[:limit],'total':total,'next_cursor':rows[limit-1]['id'] if len(rows)>limit else None}
def route(path):
 m=re.fullmatch(re.escape(BASE)+r'/(records|decisions)(?:/([1-9][0-9]{0,17})(?:/(action|extract))?)?',path)
 return (m[1],int(m[2]) if m[2] else None,m[3]) if m else None
def source_route(path):return re.fullmatch(re.escape(BASE)+r'/sources/([a-z0-9_]+)/([1-9][0-9]{0,17})',path)
def ours(path):return route(path) is not None or source_route(path) is not None
def get(c,u,path,q):
 rt=route(path);src=source_route(path)
 if not rt and not src:return None
 try:
  if src:
   if q:raise ValueError('Фильтр')
   return 200,source_projection(c,u,src[1],int(src[2]))
  k,id,a=rt
  if not id:return 200,listing(c,u,k,q)
  if a=='extract' and k=='decisions':
   if u['role']=='uit':fail(404,'Выписка недоступна')
   d=decision_detail(c,u,id);return 200,{'id':id,'number':d['number'],'title':d['title'],'organ':d['organ'],'outcome':d['outcome'],'version':d['version'],'sha256':d['sha256'],'registered_at':d['registered_at'],'points':[{k:x.get(k) for k in ('ordinal','title','body','kind')} for x in d['points']],'local_only':True,'notice':'Учебная выписка, не юридически значимый документ'}
  if a:fail(404,'Запись недоступна')
  return 200,(record_detail(c,u,id) if k=='records' else decision_detail(c,u,id))
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректный запрос'}
def post(c,u,path,d):
 rt=route(path)
 if not rt:return None
 try:
  k,id,a=rt
  if k=='records' and id is None:return 201,create_record(c,u,d)
  if k=='records' and id and a=='action':return 200,attest(c,u,id,d)
  fail(403,'Прямые изменения решений запрещены')
 except Reject as e:return e.status,{'error':e.message}
 except sqlite3.IntegrityError:return 409,{'error':'Повтор протокола или удостоверения'}
 except (ValueError,TypeError,KeyError,OverflowError):return 400,{'error':'Некорректные данные'}
