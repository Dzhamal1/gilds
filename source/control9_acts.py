"""Educational inspection acts, immutable versions and local DK packages.
No external delivery, legal signatures, sanctions or mutation of findings.
"""
import base64,binascii,datetime as dt,hashlib,json,os,re,sqlite3
import app,access,documents6 as doc,control9_findings as findings
from organization import Reject,fail,now,j

BASE='/api/control9/acts'
ANALYSIS={'risks','dynamics','contracts','forecast','recommendations'}
PERM={'revise':'act_revise','review_kau':'act_kau_review','chair_approve':'act_chair','return_for_revision':'act_chair','record_delivery':'act_delivery','extend_objections':'act_chair','object':'act_object','committee_vote':'act_committee_vote','committee_review':'act_committee_review','recheck':'act_recheck','close':'act_close','handoff_dk':'act_handoff'}
STATES={'draft','returned','kau_approved','chair_approved','issued','committee_reviewed','closed'}
OUTCOMES={'no_violation','recheck','handoff'}
MAX_FILE=256*1024
def enabled():return os.environ.get('GUILD_PART09')=='1'
def policy_for(p=None):
 if p is not None:return p
 try:import control9_schedule as schedule
 except ImportError:fail(403,'Модуль назначений проверки недоступен')
 return schedule
def init():
 with app.connect() as c:c.executescript("""
 CREATE TABLE IF NOT EXISTS acts9(id INTEGER PRIMARY KEY,inspection_id INTEGER NOT NULL UNIQUE,organization INTEGER NOT NULL REFERENCES entries(id),state TEXT NOT NULL,version INTEGER NOT NULL,public_version INTEGER NOT NULL,revision INTEGER NOT NULL,author TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,kau_actor TEXT,chair_actor TEXT,issued_at TEXT,receipt_date TEXT,objection_due TEXT,objection_version INTEGER NOT NULL DEFAULT 0,committee_outcome TEXT,committee_actor TEXT,committee_record TEXT,recheck_snapshot TEXT,closed_at TEXT);
 CREATE INDEX IF NOT EXISTS acts9_scope ON acts9(organization,inspection_id,id);
 CREATE TABLE IF NOT EXISTS act_versions9(act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,snapshot TEXT NOT NULL,sha256 TEXT NOT NULL,author TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(act_id,revision));
 CREATE TABLE IF NOT EXISTS act_evidence9(id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,purpose TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,content BLOB NOT NULL);
 CREATE INDEX IF NOT EXISTS act_evidence9_parent ON act_evidence9(act_id,id);
 CREATE TABLE IF NOT EXISTS act_history9(id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES acts9(id),version INTEGER NOT NULL,action TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(act_id,version));
 CREATE TABLE IF NOT EXISTS act_copies9(act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,copy_no INTEGER NOT NULL,recipient TEXT NOT NULL,sha256 TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(act_id,revision,copy_no));
 CREATE TABLE IF NOT EXISTS act_receipts9(id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,outcome TEXT NOT NULL,receipt_date TEXT,actor TEXT NOT NULL,stamp TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES act_evidence9(id));
 CREATE TABLE IF NOT EXISTS act_objections9(id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,body TEXT NOT NULL,finding_ids TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES act_evidence9(id),late INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS act_votes9(act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,objection_version INTEGER NOT NULL,actor TEXT NOT NULL,role TEXT NOT NULL,vote TEXT NOT NULL,evidence_id INTEGER NOT NULL REFERENCES act_evidence9(id),stamp TEXT NOT NULL,PRIMARY KEY(act_id,revision,objection_version,actor));
 CREATE TABLE IF NOT EXISTS act_handoffs9(id INTEGER PRIMARY KEY,act_id INTEGER NOT NULL REFERENCES acts9(id),revision INTEGER NOT NULL,payload TEXT NOT NULL,sha256 TEXT NOT NULL,created TEXT NOT NULL,actor TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('ready','stale')),sent_at TEXT,review_round INTEGER NOT NULL,UNIQUE(act_id,revision,review_round));
 """)
def digest(v):return hashlib.sha256(j(v).encode('utf-8')).hexdigest()
def today():return dt.datetime.now(dt.timezone.utc).date()
def ddate(v):return dt.date.fromisoformat(doc.date(v))
def workdays(v,n):
 while n:
  v+=dt.timedelta(days=1)
  if v.weekday()<5:n-=1
 return v.isoformat()
def txt(v,k='значение',length=2000):return doc.text(v,k,length,True)
def exact(d,r,o=()):doc.exact(d,r,o)
def actor(c,u):return findings.actor(c,u)
def ctx(c,u,i,p,a):
 if not p.can_inspection(c,u,i,a):fail(404 if a=='act_read' else 403,'Назначение проверки недоступно')
 x=p.inspection_context(c,u,i)
 if not isinstance(x,dict) or x.get('id')!=i or type(x.get('org_id')) is not int or type(x.get('version')) is not int or not access.target_exists(c,'organization',x['org_id']):fail(404,'Проверка недоступна')
 return x
def raw(c,i):
 r=c.execute('SELECT * FROM acts9 WHERE id=?',(i,)).fetchone();return dict(r) if r else None
def row(c,u,i,p):
 r=raw(c,i)
 if not r:fail(404,'Акт недоступен')
 x=ctx(c,u,r['inspection_id'],p,'act_read')
 if x['org_id']!=r['organization'] or u['role']=='member' and not r['issued_at']:fail(404,'Акт недоступен')
 return r
def version_row(c,r):
 v=c.execute('SELECT * FROM act_versions9 WHERE act_id=? AND revision=?',(r['id'],r['revision'])).fetchone()
 if not v:fail(409,'Версия акта отсутствует')
 snapshot=json.loads(v['snapshot'])
 if digest(snapshot)!=v['sha256']:fail(409,'Нарушена целостность версии акта')
 return snapshot,v['sha256']
def program(x):
 # Adapter conveys approved immutable program/checklist snapshot; no free client IDs.
 pv=x.get('program_version');cv=x.get('checklist_version')
 if type(pv) is not int or pv<1 or type(cv) is not int or cv<1:fail(409,'Нет утверждённой версии программы или чек-листа')
 done=x.get('completed_at')
 if x.get('state') not in {'completed','finished','performed','act_preparation'} or not done:fail(409,'Проверка не завершена для составления акта')
 completed=ddate(done[:10] if isinstance(done,str) else done)
 if completed>today():fail(409,'Дата завершения проверки ещё не наступила')
 procedure=x.get('procedure')
 if procedure not in {'field','camera','documentary','desk','on_site','камеральная','документарная','выездная'}:fail(409,'Не указан вид проверки')
 return {'inspection_id':x['id'],'inspection_version':x['version'],'program_version':pv,'checklist_version':cv,'program':x.get('program'),'checklist':x.get('checklist'),'answers':x.get('answers'),'group':x.get('group'),'order_ref':x.get('order_ref'),'origin':x.get('origin'),'notice':x.get('notice'),'procedure':procedure,'start':x.get('start'),'end':x.get('end'),'completed_at':completed.isoformat(),'act_due':workdays(completed,3) if procedure in {'field','on_site','выездная'} else None,'calendar':'Учебный Пн–Пт без праздников'}
def checklist_clean(pg):
 cl=pg.get('checklist');answers=pg.get('answers')
 if not isinstance(cl,list) or not cl or not isinstance(answers,dict):return False
 return all(isinstance(item,dict) and isinstance(answers.get(item.get('id')),dict) and answers[item['id']].get('state') in {'confirmed_compliance','not_applicable'} and bool(answers[item['id']].get('reason')) and (answers[item['id']]['state']=='not_applicable' or bool(answers[item['id']].get('evidence'))) for item in cl)
def make_snapshot(c,u,x,d,p):
 exact(d,{'inspection_id','inspection_version','finding_ids','analysis','result','place','reason'})
 if type(d['inspection_version']) is not int or d['inspection_version']!=x['version']:fail(409,'Версия проверки изменилась')
 pg=program(x);ana=d['analysis'];exact(ana,ANALYSIS);ana={k:txt(v,k,4000) for k,v in ana.items()}
 ids=d['finding_ids']
 manifest=findings.act_snapshot(c,u,x['id'],ids,policy=p)
 if manifest['inspection_version']!=x['version'] or manifest['sha256']!=digest(manifest['findings']):fail(409,'Некорректная сверка замечаний')
 # Text explicitly designated for member, no raw analytical note or source metadata.
 return {'program':pg,'manifest':manifest,'analysis':ana,'result':txt(d['result'],'разрешённый итог',4000),'place':txt(d['place'],'место',500),'reason':txt(d['reason'],'основание',2000),'organization':x['org_id'],'checklist_status':'confirmed_compliance' if checklist_clean(pg) else 'requires_review'}
def current_snapshot(c,u,r,p):
 x=ctx(c,u,r['inspection_id'],p,'act_read');snapshot,_=version_row(c,r)
 pg=program(x)
 old=snapshot['program'];ids=[f['id'] for f in snapshot['manifest']['findings']]
 fresh=findings.act_snapshot(c,u,r['inspection_id'],ids,policy=p)
 if pg!=old or fresh!=snapshot['manifest']:fail(409,'Исходные подтверждённые версии изменились; требуется возврат и новая версия акта')
 return snapshot
def evidence(c,u,r,purpose,d):
 exact(d,{'name','mime','content_b64'});name=txt(d['name'],'имя файла',120);mime=d['mime'];b=d['content_b64']
 if not isinstance(b,str) or len(b)>MAX_FILE*2:raise ValueError('Размер доказательства')
 data=base64.b64decode(b,validate=True)
 if not 0<len(data)<=MAX_FILE or mime not in {'text/plain','application/pdf'}:raise ValueError('Только учебные TXT/PDF')
 doc.verify_file(name,mime,data);sha=hashlib.sha256(data).hexdigest()
 id=c.execute('INSERT INTO act_evidence9(act_id,revision,purpose,actor,stamp,name,mime,size,sha256,content) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],r['revision'],purpose,u['login'],now(),name,mime,len(data),sha,data)).lastrowid
 return {'id':id,'sha256':sha,'name':name,'mime':mime,'size':len(data)}
def proof_rows(c,r):
 out=[]
 for e in c.execute('SELECT * FROM act_evidence9 WHERE act_id=? AND revision=? ORDER BY id',(r['id'],r['revision'])):
  if len(e['content'])!=e['size'] or hashlib.sha256(e['content']).hexdigest()!=e['sha256']:fail(409,'Нарушена целостность доказательства акта')
  out.append({k:e[k] for k in ('id','purpose','actor','stamp','name','mime','size','sha256')})
 return out
def event(c,u,r,a,reason,details):
 c.execute('INSERT INTO act_history9(act_id,version,action,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?)',(r['id'],r['version'],a,u['login'],now(),reason,j(details)))
def bump(c,u,r,a,reason,changes=None,details=None,public=False):
 changes=dict(changes or {});changes.update(version=r['version']+1,public_version=r['public_version']+int(public),updated=now())
 if c.execute('UPDATE acts9 SET '+','.join(k+'=?' for k in changes)+' WHERE id=? AND version=?',(*changes.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия акта изменилась')
 r=raw(c,r['id']);event(c,u,r,a,reason,details or {});return r
def caps(c,u,r,p):
 if u['role'] in {'president','uit'}:return []
 state=r['state'];role=u['role'];a=[]
 groups={'draft':['review_kau'],'returned':['revise'],'kau_approved':['chair_approve','return_for_revision'],'chair_approved':['record_delivery','return_for_revision'],'issued':['record_delivery','extend_objections','object','committee_vote','committee_review','recheck'],'committee_reviewed':['object','handoff_dk','recheck','close']}
 for name in groups.get(state,[]):
  if role=='member' and name!='object' or role!='member' and name=='object':continue
  if p.can_inspection(c,u,r['inspection_id'],PERM[name]):a.append(name)
 return a
def public_act(snapshot):
 return {'organization':snapshot['organization'],'inspection_id':snapshot['program']['inspection_id'],'procedure':snapshot['program']['procedure'],'checklist_status':snapshot['checklist_status'],'completed_at':snapshot['program']['completed_at'],'start':snapshot['program']['start'],'end':snapshot['program']['end'],'order_ref':snapshot['program'].get('order_ref'),'inspectors':[{k:g[k] for k in ('login','role') if k in g} for g in snapshot['program'].get('group') or [] if g.get('function')=='inspector'],'place':snapshot['place'],'result':snapshot['result'],'findings':[{k:f[k] for k in ('id','norm','deadline')} for f in snapshot['manifest']['findings']]}
def public_view(c,u,r,snapshot,sha,p):
 manifest=snapshot['manifest'];return {'id':r['id'],'inspection_id':r['inspection_id'],'organization':r['organization'],'version':r['public_version'],'revision':r['revision'],'state':'issued','result':snapshot['result'],'sha256':digest(public_act(snapshot)),'receipt_date':r['receipt_date'],'objection_due':r['objection_due'],'public_act':public_act(snapshot),'local_only':True,'evidence':[{k:e[k] for k in ('id','name','sha256','size')} for e in c.execute("SELECT id,name,sha256,size FROM act_evidence9 WHERE act_id=? AND actor=? AND purpose='object'",(r['id'],u['login']))],'findings':[{k:f[k] for k in ('id','norm','deadline')} for f in manifest['findings']],'objections':[{k:e[k] for k in ('id','body','stamp','late')}|{'finding_ids':json.loads(e['finding_ids'])} for e in c.execute('SELECT * FROM act_objections9 WHERE act_id=? AND actor=? ORDER BY id',(r['id'],u['login']))],'capabilities':caps(c,u,r,p)}
def view(c,u,r,p):
 snapshot,sha=version_row(c,r)
 if u['role']=='member':return public_view(c,u,r,snapshot,sha,p)
 if u['role']=='uit':return {k:r[k] for k in ('id','inspection_id','state','version','revision','issued_at','receipt_date','objection_due')}|{'technical_only':True,'local_only':True,'capabilities':[]}
 out=dict(r);out.update(snapshot=snapshot,sha256=sha,public_act_sha256=digest(public_act(snapshot)),capabilities=caps(c,u,r,p),local_only=True)
 out['deadlines']={'act_due':snapshot['program']['act_due'],'kau_review_due':workdays(ddate(r['created'][:10]),2),'objection_due':r['objection_due'],'calendar':snapshot['program']['calendar'],'sources':{'act_due':'Положение о контроле 2026 п.7.6, выездная','kau_review_due':'Положение №406 п.4.6.2.4, учебный отсчёт от регистрации проекта','objection_due':'Положение о контроле п.11.5; учебная трактовка 5 календарных дней от получения; согласованный срок и вид дней требуют сверки'},'committee_due':workdays(ddate(snapshot['program']['completed_at']),10) if snapshot['program'].get('origin')=='planned' else None,'committee_note':'S3 п.4.3.1: плановая — 10 рабочих дней; отдельные случаи, жалобы и коллизии требуют сверки; срок не выдуман'}
 out['deadline_warnings']=[k for k in ('act_due','kau_review_due','objection_due') if out['deadlines'][k] and today().isoformat()>out['deadlines'][k] and (k=='act_due' and not r['chair_actor'] or k=='kau_review_due' and not r['kau_actor'] or k=='objection_due' and not r['committee_outcome'])]
 out['copies']=[dict(x) for x in c.execute('SELECT * FROM act_copies9 WHERE act_id=? AND revision=? ORDER BY copy_no',(r['id'],r['revision']))]
 out['evidence']=proof_rows(c,r);out['history']=[dict(x)|{'details':json.loads(x['details'])} for x in c.execute('SELECT version,action,actor,stamp,reason,details FROM act_history9 WHERE act_id=? ORDER BY version',(r['id'],))]
 out['receipts']=[dict(x) for x in c.execute('SELECT * FROM act_receipts9 WHERE act_id=? ORDER BY id',(r['id'],))]
 out['objections']=[dict(x)|{'finding_ids':json.loads(x['finding_ids'])} for x in c.execute('SELECT * FROM act_objections9 WHERE act_id=? ORDER BY id',(r['id'],))]
 out['votes']=[dict(x) for x in c.execute('SELECT * FROM act_votes9 WHERE act_id=? ORDER BY revision,objection_version,actor',(r['id'],))]
 hand=c.execute('SELECT * FROM act_handoffs9 WHERE act_id=? ORDER BY id DESC LIMIT 1',(r['id'],)).fetchone();out['handoff']=dict(hand)|{'payload':json.loads(hand['payload'])} if hand else None
 out['recheck_snapshot']=json.loads(r['recheck_snapshot']) if r['recheck_snapshot'] else None
 return out
def create(c,u,d,p):
 if u['role'] in {'president','member','uit'}:fail(403,'Составление акта недоступно')
 i=doc.ident(d.get('inspection_id'));x=ctx(c,u,i,p,'act_create');snap=make_snapshot(c,u,x,d,p);stamp=now()
 rid=c.execute("INSERT INTO acts9(inspection_id,organization,state,version,public_version,revision,author,created,updated) VALUES(?,?,'draft',1,1,1,?,?,?)",(i,x['org_id'],u['login'],stamp,stamp)).lastrowid
 c.execute('INSERT INTO act_versions9 VALUES(?,?,?,?,?,?)',(rid,1,j(snap),digest(snap),u['login'],stamp))
 r=raw(c,rid);event(c,u,r,'create',snap['reason'],{'sha256':digest(snap)});return 201,view(c,u,r,p)
def transition(c,u,r,d,p):
 a=d.get('action');reason=txt(d.get('reason'),'основание');base={'action','version','reason'}
 if a not in PERM or not p.can_inspection(c,u,r['inspection_id'],PERM[a]) or u['role'] in {'president','uit'} or u['role']=='member' and a!='object' or u['role']!='member' and a=='object':fail(403,'Действие недоступно')
 ver=r['public_version'] if u['role']=='member' else r['version']
 if type(d.get('version')) is not int or d['version']!=ver:fail(409,'Версия акта изменилась')
 if a not in caps(c,u,r,p):fail(409,'Действие недоступно на текущем этапе')
 snapshot,sha=version_row(c,r);changes={};details={};public=False
 if a=='revise':
  exact(d,base|{'inspection_version','finding_ids','analysis','result','place'});x=ctx(c,u,r['inspection_id'],p,'act_revise')
  if u['login']!=r['author']:fail(403,'Только автор новой версии')
  snap=make_snapshot(c,u,x,{k:v for k,v in d.items() if k not in {'action','version'}}|{'inspection_id':r['inspection_id']},p)
  rev=r['revision']+1;c.execute('INSERT INTO act_versions9 VALUES(?,?,?,?,?,?)',(r['id'],rev,j(snap),digest(snap),u['login'],now()))
  changes={'revision':rev,'state':'draft','kau_actor':None,'chair_actor':None};details={'sha256':digest(snap)}
 elif a=='review_kau':
  exact(d,base|{'outcome','evidence'})
  if u['login']==r['author']:fail(403,'Нужно независимое согласование КАУ')
  if d['outcome'] not in {'approve','return'}:raise ValueError('Решение')
  if d['outcome']=='approve':current_snapshot(c,u,r,p)
  details={'proof':evidence(c,u,r,a,d['evidence'])};changes={'state':'kau_approved' if d['outcome']=='approve' else 'returned','kau_actor':u['login'] if d['outcome']=='approve' else None}
 elif a=='chair_approve':
  exact(d,base|{'evidence'})
  if u['login'] in {r['author'],r['kau_actor']}:fail(403,'Нужен независимый председатель КК')
  current_snapshot(c,u,r,p);proof_rows(c,r);details={'proof':evidence(c,u,r,a,d['evidence']),'local_only':True}
  c.executemany('INSERT INTO act_copies9 VALUES(?,?,?,?,?,?)',[(r['id'],r['revision'],i,to,digest(public_act(snapshot)),now()) for i,to in ((1,'member'),(2,'association'))])
  changes={'state':'chair_approved','chair_actor':u['login']}
 elif a=='return_for_revision':
  exact(d,base|{'evidence'});details={'proof':evidence(c,u,r,a,d['evidence'])};changes={'state':'returned'}
 elif a=='record_delivery':
  exact(d,base|{'outcome','received_date','evidence'})
  if r['receipt_date']:fail(409,'Получение уже зарегистрировано')
  if d['outcome'] not in {'received','refused','absent'}:raise ValueError('Исход вручения')
  if r['state']=='chair_approved':current_snapshot(c,u,r,p)
  if d['outcome']=='received':
   received=ddate(d['received_date'])
   sealed=c.execute('SELECT created FROM act_copies9 WHERE act_id=? AND revision=? AND copy_no=1',(r['id'],r['revision'])).fetchone()
   if not sealed or received>today() or received<ddate(snapshot['program']['completed_at']) or received<ddate(sealed['created'][:10]):raise ValueError('Дата получения')
   changes={'receipt_date':received.isoformat(),'objection_due':(received+dt.timedelta(days=5)).isoformat()}
  elif d['received_date'] is not None:raise ValueError('Нет подтверждённой даты получения')
  proof=evidence(c,u,r,a,d['evidence']);
  if c.execute('SELECT 1 FROM act_receipts9 t JOIN act_evidence9 e ON e.id=t.evidence_id WHERE t.act_id=? AND t.revision=? AND t.outcome=? AND t.receipt_date IS ? AND e.sha256=?',(r['id'],r['revision'],d['outcome'],changes.get('receipt_date'),proof['sha256'])).fetchone():fail(409,'Доказательство регистрации уже учтено')
  c.execute('INSERT INTO act_receipts9(act_id,revision,outcome,receipt_date,actor,stamp,evidence_id) VALUES(?,?,?,?,?,?,?)',(r['id'],r['revision'],d['outcome'],changes.get('receipt_date'),u['login'],now(),proof['id']))
  changes.update(state='issued',issued_at=r['issued_at'] or now());details={'outcome':d['outcome'],'proof':proof,'local_only':True,'explanations_required':d['outcome']!='received'};public=True
 elif a=='extend_objections':
  exact(d,base|{'new_due','evidence'})
  if not r['receipt_date'] or not r['objection_due']:fail(409,'Не подтверждена дата получения')
  new=ddate(d['new_due'])
  if new.isoformat()<=r['objection_due'] or new<today():raise ValueError('Согласованный срок')
  proof=evidence(c,u,r,a,d['evidence'])
  changes={'objection_due':new.isoformat(),'objection_version':r['objection_version']+1};details={'old_due':r['objection_due'],'new_due':new.isoformat(),'agreement_proof':proof,'local_only':True};public=True
 elif a=='object':
  exact(d,base|{'text','finding_ids','evidence'})
  ids=d['finding_ids'];valid={x['id'] for x in snapshot['manifest']['findings']}
  if not isinstance(ids,list) or any(type(i) is not int or i not in valid for i in ids) or len(set(ids))!=len(ids):raise ValueError('Положения акта')
  if r['committee_outcome']:c.execute("UPDATE act_handoffs9 SET state='stale' WHERE act_id=? AND state='ready' AND sent_at IS NULL",(r['id'],))
  body=txt(d['text'],'возражение',5000);proof=evidence(c,u,r,a,d['evidence']);late=bool(r['objection_due'] and today().isoformat()>r['objection_due'])
  id=c.execute('INSERT INTO act_objections9(act_id,revision,actor,stamp,body,finding_ids,evidence_id,late) VALUES(?,?,?,?,?,?,?,?)',(r['id'],r['revision'],u['login'],now(),body,j(ids),proof['id'],int(late))).lastrowid
  changes={'objection_version':r['objection_version']+1,'state':'issued','committee_outcome':None,'committee_actor':None,'committee_record':None};details={'objection_id':id,'late':late};public=True
 elif a=='committee_vote':
  exact(d,base|{'vote','evidence'})
  if d['vote'] not in OUTCOMES or u['login'] in {r['author'],r['kau_actor']}:fail(403,'Нужно независимое волеизъявление КК')
  if not r['receipt_date'] or today().isoformat()<=r['objection_due']:fail(409,'Не истёк срок возражений или нет получения')
  proof=evidence(c,u,r,a,d['evidence']);c.execute('INSERT INTO act_votes9 VALUES(?,?,?,?,?,?,?,?)',(r['id'],r['revision'],r['objection_version'],u['login'],u['role'],d['vote'],proof['id'],now()));details={'vote':d['vote'],'proof':proof}
 elif a=='committee_review':
  exact(d,base|{'outcome','meeting','evidence'});out=d['outcome'];m=d['meeting'];exact(m,{'number','result'});meeting={k:txt(v,k) for k,v in m.items()}
  if out not in OUTCOMES or u['login'] in {r['author'],r['kau_actor']}:fail(403,'Решение КК недоступно')
  if not r['receipt_date'] or today().isoformat()<=r['objection_due']:fail(409,'Не истёк срок возражений или нет получения')
  votes=[dict(x) for x in c.execute('SELECT * FROM act_votes9 WHERE act_id=? AND revision=? AND objection_version=?',(r['id'],r['revision'],r['objection_version'])) if p.can_inspection(c,{'login':x['actor'],'role':x['role']},r['inspection_id'],'act_committee_vote')]
  eligible=p.committee_members(c,u,r['inspection_id']) if hasattr(p,'committee_members') else None
  if eligible is not None:
   roster={x['login'] for x in eligible};votes=[x for x in votes if x['actor'] in roster]
   if len(votes)*2<len(roster):fail(409,'Недостаточно независимых учебных аттестаций назначенной группы')
  if len(votes)<2 or sum(x['vote']==out for x in votes)*2<=len(votes):fail(409,'Нужны независимые учебные подтверждения КК, не одно лицо')
  ids=[x['id'] for x in snapshot['manifest']['findings']]
  fresh=findings.act_snapshot(c,u,r['inspection_id'],ids,policy=p)
  if out=='handoff' and (not ids or all(x['state']=='closed' for x in fresh['findings'])):fail(409,'Не подтверждено неустранённое замечание')
  if out=='no_violation':
   if ids or snapshot['checklist_status']!='confirmed_compliance':fail(409,'Нет подтверждённого чистого чек-листа; отсутствие сведений не равно отсутствию нарушений')
   findings.act_snapshot(c,u,r['inspection_id'],[],policy=p)
  proof_rows(c,r);proof=evidence(c,u,r,a,d['evidence']);record={'meeting':meeting,'outcome':out,'votes':votes,'proof':proof,'objection_version':r['objection_version'],'finding_snapshot':fresh,'nonlegal':True,'roster_count':len(roster) if eligible is not None else None,'quorum_notice':'Учебные независимые аттестации; не юридический кворум'}
  changes={'state':'committee_reviewed','committee_outcome':out,'committee_actor':u['login'],'committee_record':j(record)};details=record
 elif a=='recheck':
  exact(d,base|{'evidence'})
  ids=[x['id'] for x in snapshot['manifest']['findings']]
  if not ids:fail(409,'Нет замечаний для повторной сверки')
  fresh=findings.act_snapshot(c,u,r['inspection_id'],ids,policy=p)
  if fresh['sha256']!=digest(fresh['findings']):fail(409,'Некорректные доказательства')
  if r['committee_outcome']:c.execute("UPDATE act_handoffs9 SET state='stale' WHERE act_id=? AND state='ready' AND sent_at IS NULL",(r['id'],))
  changes={'recheck_snapshot':j(fresh),'objection_version':r['objection_version']+1,'state':'issued','committee_outcome':None,'committee_actor':None,'committee_record':None};details={'snapshot':fresh,'proof':evidence(c,u,r,a,d['evidence'])}
 elif a=='close':
  exact(d,base|{'evidence'})
  if r['committee_outcome'] not in {'no_violation','recheck'}:fail(409,'Требуется отдельное решение, передача ДК не закрывает проверки')
  ids=[x['id'] for x in snapshot['manifest']['findings']]
  if ids:details['closure']=findings.closure_snapshot(c,u,r['inspection_id'],ids,policy=p)
  else:
   if snapshot['checklist_status']!='confirmed_compliance':fail(409,'Нет подтверждённого чистого чек-листа')
   findings.act_snapshot(c,u,r['inspection_id'],[],policy=p)
  proof_rows(c,r);details['proof']=evidence(c,u,r,a,d['evidence']);changes={'state':'closed','closed_at':now()}
 elif a=='handoff_dk':
  exact(d,base|{'evidence'})
  if r['committee_outcome']!='handoff':fail(409,'Нет коллегиально зафиксированного основания передачи')
  ids=[x['id'] for x in snapshot['manifest']['findings']]
  if not ids:fail(409,'Нет замечаний для передачи')
  fresh=findings.act_snapshot(c,u,r['inspection_id'],ids,policy=p)
  if all(x['state']=='closed' for x in fresh['findings']):fail(409,'Все замечания устранены; нужна сверка КК')
  if fresh!=json.loads(r['committee_record'])['finding_snapshot']:fail(409,'Замечания изменились после решения КК; повторная сверка необходима')
  proof=evidence(c,u,r,a,d['evidence']);proofs=proof_rows(c,r)
  objections=[dict(x)|{'finding_ids':json.loads(x['finding_ids'])} for x in c.execute('SELECT * FROM act_objections9 WHERE act_id=? ORDER BY id',(r['id'],))]
  pkg={'act_id':r['id'],'revision':r['revision'],'act_sha256':sha,'act':snapshot,'current_findings':fresh,'committee':json.loads(r['committee_record']),'objections':objections,'inventory':proofs,'local_only':True,'destination':'dk'}
  c.execute("INSERT INTO act_handoffs9(act_id,revision,payload,sha256,created,actor,state,sent_at,review_round) VALUES(?,?,?,?,?,?,'ready',NULL,?)",(r['id'],r['revision'],j(pkg),digest(pkg),now(),u['login'],r['objection_version']))
  details={'handoff_sha256':digest(pkg),'proof':proof}
 r=bump(c,u,r,a,reason,changes,details,public);return 200,view(c,u,r,p)
def listing(c,u,p,q):
 exact(q,set(),{'limit','offset','inspection_id'})
 def scalar(k,v):x=q.get(k,[str(v)]);return int(x[0]) if isinstance(x,list) and len(x)==1 else int(x)
 limit=scalar('limit',50);offset=scalar('offset',0)
 if not 1<=limit<=100 or not 0<=offset<=100000:raise ValueError('Фильтр')
 ids={i for i in p.act_readable_inspection_ids(c,u) if type(i) is int and i>0} if hasattr(p,'act_readable_inspection_ids') else {i for i in p.readable_inspection_ids(c,u) if type(i) is int and i>0 and p.can_inspection(c,u,i,'act_read')} if hasattr(p,'readable_inspection_ids') else set()
 if 'inspection_id' in q:
  i=scalar('inspection_id',0)
  if i not in ids:fail(404,'Проверка недоступна')
  ids={i}
 if not ids:return {'items':[],'total':0,'limit':limit,'offset':offset}
 where="inspection_id IN (SELECT value FROM json_each(?))"+(" AND issued_at IS NOT NULL" if u['role']=='member' else "")
 params=(j(sorted(ids)),);total=c.execute('SELECT count(*) FROM acts9 WHERE '+where,params).fetchone()[0]
 rows=[dict(x) for x in c.execute('SELECT id,inspection_id,organization,state,version,public_version,revision,issued_at,receipt_date,objection_due FROM acts9 WHERE '+where+' ORDER BY id DESC LIMIT ? OFFSET ?',(*params,limit,offset))]
 if u['role']=='member':
  for r in rows:r.update(state='issued',version=r.pop('public_version'))
 elif u['role']=='uit':
  for r in rows:r.pop('organization',None);r.pop('public_version',None)
 else:
  for r in rows:r.pop('public_version',None)
 return {'items':rows,'total':total,'limit':limit,'offset':offset,'local_only':True}
def get(c,u,path,q,policy=None):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT acts9_read')
 try:
  p=policy_for(policy);u=actor(c,u)
  if path==BASE:return 200,listing(c,u,p,q)
  m0=re.fullmatch(BASE+r'/inspections/([1-9][0-9]{0,17})',path)
  if m0:
   if q or u['role'] in {'president','uit','member'}:fail(403,'Подготовка акта недоступна')
   i=int(m0[1]);x=ctx(c,u,i,p,'act_create');pg=program(x)
   status,items=findings.get(c,u,findings.BASE,{'inspection_id':[str(i)],'limit':['100']},policy=p)
   if status!=200:fail(status,'Замечания недоступны')
   return 200,{'program':pg,'organization':x['org_id'],'findings':[r for r in items['items'] if r['state'] in {'verified','closed'}],'local_only':True}
  if q:raise ValueError('Фильтр')
  m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
  if not m:fail(404,'Не найдено')
  r=row(c,u,int(m[1]),p)
  if m[2]:
   e=c.execute('SELECT * FROM act_evidence9 WHERE id=? AND act_id=?',(int(m[2]),r['id'])).fetchone()
   if not e or u['role']=='uit' or u['role']=='member' and (e['actor']!=u['login'] or e['purpose']!='object'):fail(404,'Доказательство недоступно')
   if hashlib.sha256(e['content']).hexdigest()!=e['sha256'] or len(e['content'])!=e['size']:fail(409,'Нарушена целостность')
   return 200,e['content'],e['mime'],e['name']
  return 200,view(c,u,r,p)
 except Reject as e:return e.status,{'error':e.message}
 except (ValueError,TypeError,KeyError,OverflowError,UnicodeError,sqlite3.OperationalError):return 400,{'error':'Некорректные данные или недоступный источник'}
 finally:c.execute('RELEASE acts9_read')
def post(c,u,path,d,policy=None):
 if not enabled():return 403,{'error':'Режим недоступен'}
 c.execute('SAVEPOINT acts9_write')
 try:
  p=policy_for(policy);u=actor(c,u)
  if path==BASE:result=create(c,u,d,p)
  else:
   m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/action',path)
   if not m:fail(404,'Не найдено')
   result=transition(c,u,row(c,u,int(m[1]),p),d,p)
  c.execute('RELEASE acts9_write');return result
 except Exception as e:
  c.execute('ROLLBACK TO acts9_write');c.execute('RELEASE acts9_write')
  if isinstance(e,Reject):return e.status,{'error':e.message}
  if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Повтор или конфликт данных'}
  if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,UnicodeError,sqlite3.OperationalError)):return 400,{'error':'Некорректные данные или недоступный источник'}
  raise
