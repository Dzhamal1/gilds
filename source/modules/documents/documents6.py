"""СЭД: бизнес-действия и совместимый HTTP API части 6.

Модель, права, доказательства и чтение выделены отдельно; все существующие
имена документов сохранены для интеграций с поручениями и поздними частями.
"""
import base64,binascii,datetime,hashlib,json,os,re,sqlite3
import app,access,organization as org
from organization import Reject,fail,now,j
from documents6_model import (
    BASE, STAFF, ROOT, TEMPLATES, SPECIALIZED,
    REGULATED, TECH_TITLE, TECH_BODY, STATES, KINDS,
    ACTIONS, INBOX, MAX_FILE, MAX_BODY, MIME_EXT,
    OFFICE, init, text, date, ident,
    exact, same, person, identity, identities,
    decode_document, raw, doc_revision, member_original, approved_for,
    queue_row, version_rows, member_versions, version_view, visible_versions,
    file_visible, member_state
)
from documents6_policy import (
    enabled, actor, member_document_link, links_valid, member_document_write,
    in_participants, people, technical, access_read, allowed,
    row, regulated, stored_execution_proof, procedure_allowed, context,
    task_context, task_candidate, can_cand, approved_org_scope, approve_scope,
    preparers, independent, candidate_list, can_resolution, can_archive,
    capabilities
)
from documents6_evidence import (
    _proof_from_rows, proof, checked_version_files, proof_options, regulated_proof,
    verify_png, verify_office, verify_file, file_row
)
from documents6_read import (
    detail, visible, export, list_item, search_hit,
    query_value, load_document_rows, DocumentReadScope, list_projection, list_search_hit,
    list_docs, _list_docs, template_items
)

def log(c,u,r,action,reason,details=None):
    c.execute('INSERT INTO doc_history6(doc_id,version,content_version,action,actor,stamp,reason,state,details) VALUES(?,?,?,?,?,?,?,?,?)',(r['id'],r['version'],r['content_version'],action,j(u),now(),reason,r['state'],j(details or {})))
    access.audit(c,u,'document6_'+action,r['id'],'ok','Учебный документ')

def emit(c,r,event):
    # The standalone document schema may be initialized before tasks; final suite initializes both.
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notifications6'").fetchone():return
    import tasks6
    tasks6.emit_doc(c,r['id'],event,people(r))

def bump(c,u,r,action,reason,event,fields=None,details=None):
    fields=fields or {};allowed_fields={'state','content_version','number','registered_at','participants','recipient','deadline','resolution','review_index','hold','case_index','retain_until','result','evidence'}
    if set(fields)-allowed_fields:raise ValueError('Неверные поля версии')
    values={k:j(v) if k in {'participants','recipient'} and v is not None else v for k,v in fields.items()};values['updated_at']=now();columns=', '.join(f'{k}=?' for k in values)
    if c.execute(f'UPDATE documents6 SET {columns},version=version+1 WHERE id=? AND version=?',(*values.values(),r['id'],r['version'])).rowcount!=1:fail(409,'Версия устарела')
    q=raw(c,r['id']);log(c,u,q,action,reason,details)
    if event:emit(c,q,event)
    return q

def add_version(c,r,u,title,body,state='draft'):
    ver=r['content_version']+1;digest=hashlib.sha256(j({'title':title,'body':body}).encode()).hexdigest()
    c.execute('INSERT INTO doc_versions6(doc_id,version,title,body,sha256,actor,stamp,state) VALUES(?,?,?,?,?,?,?,?)',(r['id'],ver,title,body,digest,j(u),now(),state));return ver

def duplicate_draft(c,u,kind,template,service,title,body,deadline,links,sender,recipient):
    """Reject only the actor's still-unregistered, exact visible duplicate."""
    identity_key=j(u);digest=hashlib.sha256(j({'title':title,'body':body}).encode()).hexdigest()
    sql="""SELECT d.* FROM documents6 d JOIN doc_versions6 v ON v.doc_id=d.id AND v.version=d.content_version
      WHERE d.state='new' AND d.number IS NULL AND d.creator=? AND d.sender=? AND d.kind=? AND d.template=?
      AND d.service=? AND d.deadline IS ? AND d.recipient IS ? AND v.sha256=? AND v.title=? AND v.body=?"""
    params=(identity_key,j(sender),kind,template,service,deadline,j(recipient) if recipient else None,digest,title,body)
    wanted={(x['registry'],x['entry_id']) for x in links}
    for row in c.execute(sql,params):
        r=decode_document(row)
        if wanted=={(x['registry'],x['entry_id']) for x in r['links']} and access_read(c,u,r):fail(409,'Идентичный ваш незарегистрированный документ уже существует')

def create(c,u,d):
    if u['role'] not in STAFF|{'member','uit'}:fail(403,'Создание документа не разрешено')
    exact(d,{'kind','template','service','title','body','deadline','links'},{'sender','recipient'});kind=d['kind'];template=d['template'];service=d['service'];role=u['role']
    if isinstance(template,str) and template in SPECIALIZED:fail(403,'Специализированный документ недоступен в общем СЭД. Используйте: '+SPECIALIZED[template])
    if kind not in KINDS or template not in TEMPLATES or TEMPLATES[template][1]!=kind or service not in STAFF|{'uit'}:raise ValueError('Вид или шаблон документа')
    if role=='uit' and (template!='technical' or service!='uit' or kind!='internal' or d.get('links')!=[] or d.get('title')!=TECH_TITLE or d.get('body')!=TECH_BODY or d.get('recipient') is not None):fail(403,'Разрешён только учебный технический шаблон без деловых сведений')
    if role!='uit' and (template=='technical' or service=='uit'):fail(403,'Технический шаблон предназначен УИТ')
    if role=='member' and access.part7() and not access.membership_policy().member_any(c,u,'documents',True):fail(403,'Подача документов не разрешена представителю')
    if role=='member' and (kind!='incoming' or template!='appeal') or role in STAFF and role!=service:fail(403,'Шаблон не входит в компетенцию роли')
    title=text(d['title'],'тема',500);body=text(d['body'],'текст',MAX_BODY);deadline=date(d['deadline'],False)
    links=d['links']
    if not isinstance(links,list) or len(links)>30:raise ValueError('Связи документа')
    out=[]
    for x in links:
        exact(x,{'registry','entry_id'});reg=ident(x['registry']);id=ident(x['entry_id'])
        if reg not in {1,4,5}:raise ValueError('Тип связанной карточки')
        item={'registry':reg,'entry_id':id}
        if item in out:raise ValueError('Дублирующая связь')
        if role=='member' and access.part7():
            if not member_document_link(c,u,reg,id,True) or reg!=1 and not access.covers(c,u,reg,entry_id=id):fail(404,'Связанная карточка недоступна')
        elif not access.covers(c,u,reg,entry_id=id):fail(404,'Связанная карточка недоступна')
        out.append(item)
    if role=='member' and not any(x['registry']==1 for x in out):fail(403,'Обращение должно быть связано со своей организацией')
    if kind!='internal' and not out:raise ValueError('Укажите связанную организацию, договор или объект')
    sender=identity(d['sender']) if d.get('sender') else u
    if not same(sender,u):fail(403,'Подмена отправителя запрещена')
    recipient=identity(d['recipient']) if d.get('recipient') else None
    if role=='member':
        if recipient:fail(403,'Назначение адресата обращения выполняет служба')
        recipient=u # eventual approved answer addressed to original sender
    p={'registrar':None,'executor':None,'coexecutors':[],'reviewers':[],'approver':None,'controller':None}
    prospective={'links':out,'creator':u,'sender':sender,'recipient':recipient,'participants':p,'service':service}
    if recipient and not can_cand(c,prospective,recipient,member=True):fail(404,'Адресат недоступен')
    duplicate_draft(c,u,kind,template,service,title,body,deadline,out,sender,recipient)
    t=now();id=c.execute('INSERT INTO documents6(kind,template,service,state,version,content_version,creator,sender,recipient,participants,links,deadline,initial_deadline,created_at,updated_at) VALUES(?,?,?,\'new\',1,0,?,?,?,?,?,?,?,?,?)',(kind,template,service,j(u),j(sender),j(recipient) if recipient else None,j(p),j(out),deadline,deadline,t,t)).lastrowid
    r=raw(c,id);v=add_version(c,r,u,title,body,'original' if role=='member' else 'draft');c.execute('UPDATE documents6 SET content_version=? WHERE id=?',(v,id));r=raw(c,id);log(c,u,r,'create','Создание учебного документа');return 201,detail(c,u,r)

def register_number(c):
    year=datetime.datetime.now(datetime.timezone.utc).year;c.execute('INSERT OR IGNORE INTO doc_seq6(year,last) VALUES(?,0)',(year,));c.execute('UPDATE doc_seq6 SET last=last+1 WHERE year=?',(year,));n=c.execute('SELECT last FROM doc_seq6 WHERE year=?',(year,)).fetchone()[0];return f'УЧ-{year}-{n:06d}'

def check_version(r,d):
    if type(d.get('version')) is not int:raise ValueError('Укажите версию')
    if d['version']!=r['version']:fail(409,'Версия устарела')

def perform(c,u,r,d):
    if not isinstance(d,dict) or not {'action','version','reason'}<=set(d):raise ValueError('Поля действия')
    a=d['action'];reason=text(d['reason'],'основание',2000);check_version(r,d)
    if a not in ACTIONS:raise ValueError('Недопустимое действие')
    caps=capabilities(c,u,r)
    if not caps[a]:
        # Explicit state conflicts must not erase the existing record. Unauthorized actors still fail closed.
        if a=='archive' and r['state']=='executed' and u['role'] in STAFF and any(same(u,r['participants'].get(k)) for k in ('registrar','executor','controller')):fail(409,'Связанное поручение открыто или проверка недоступна')
        if a=='register' and r['number'] and same(u,r['participants'].get('registrar')) or a=='simulate' and r['state']=='delivered' and any(same(u,r['participants'].get(k)) for k in ('registrar','executor')):fail(409,'Действие уже выполнено')
        fail(403,'Действие недоступно')
    common={'action','version','reason'};p=r['participants'];id=r['id'];fields={};details={};event=None
    if a=='register':
        exact(d,common);p['registrar']=u;fields={'state':'registered','number':register_number(c),'registered_at':now(),'participants':p};event='registered'
    elif a=='resolve':
        exact(d,common|{'executor','coexecutors','reviewers','approver','controller','deadline','resolution'},{'recipient'});executor=identity(d['executor']);co=identities(d['coexecutors']);reviewers=identities(d['reviewers']);approver=identity(d['approver']);controller=identity(d['controller']);deadline=date(d['deadline']);resolution=text(d['resolution'],'резолюция',2000)
        if not reviewers:raise ValueError('Нужен согласующий')
        if any(person(executor,x) for x in co):raise ValueError('Повтор исполнителя')
        if any(not can_cand(c,r,x) for x in [executor,*co,*reviewers,approver,controller]):fail(404,'Участник вне области полномочий')
        preparing=[r['creator'],executor,*co]
        if any(person(x,y) for x in [*reviewers,approver] for y in preparing):fail(403,'Автор или исполнитель не согласует и не утверждает собственный документ')
        if any(person(approver,x) for x in reviewers):fail(403,'Утверждающий должен отличаться от согласующих сотрудников')
        if not approve_scope(c,r,approver):fail(403,'У утверждающего нет отдельного полномочия')
        if regulated(r) and (any(person(controller,x) for x in preparing) or not procedure_allowed(c,controller,r,'regulated_execute')):fail(403,'Для учебного регламентируемого исполнения нужен независимый компетентный контролёр')
        rec=identity(d['recipient']) if d.get('recipient') else r['recipient']
        if member_original(r['sender'],r) and not same(rec,r['sender']):fail(403,'Нельзя изменить адресата ответа заявителю')
        if rec and not can_cand(c,r,rec,member=True):fail(404,'Адресат вне области полномочий')
        p.update(executor=executor,coexecutors=co,reviewers=reviewers,approver=approver,controller=controller);fields={'state':'assigned','participants':p,'deadline':deadline,'resolution':resolution,'recipient':rec,'review_index':0};details={'participants':p,'deadline':deadline,'resolution':resolution};event='resolved'
    elif a=='receive':exact(d,common);fields={'state':'received'};event='received'
    elif a in {'revise','amend'}:
        exact(d,common|{'title','body'});title=text(d['title'],'тема',500);body=text(d['body'],'текст',MAX_BODY);v=add_version(c,r,u,title,body)
        fields={'content_version':v,'review_index':0,'state':'new' if r['state']=='new' else 'draft'};event='amended' if a=='amend' else 'revised'
    elif a=='submit':
        exact(d,common);proof(c,r);fields={'state':'review','review_index':0};event='submitted'
    elif a=='review':
        exact(d,common);proof(c,r);idx=r['review_index']+1;fields={'review_index':idx,'state':'reviewed' if idx==len(p['reviewers']) else 'review'};event='reviewed';details={'review_index':idx}
    elif a=='return':exact(d,common);fields={'state':'returned','review_index':0};event='returned'
    elif a=='approve':
        exact(d,common);digest=proof(c,r)
        # Seal current immutable content and inventory; mark approval only once.
        cur=c.execute("UPDATE doc_versions6 SET state='approved',approved_at=?,approved_by=?,proof_sha256=?,recipient=? WHERE doc_id=? AND version=? AND state!='approved'",(now(),j(u),digest,j(r['recipient']) if r['recipient'] else None,id,r['content_version']))
        if cur.rowcount!=1:fail(409,'Версия уже утверждена')
        fields={'state':'approved'};event='approved';details={'proof_sha256':digest,'nonlegal':True}
    elif a=='queue':
        exact(d,common);proof(c,r)
        if not r['recipient'] or not can_cand(c,r,r['recipient'],member=True):fail(403,'Адресат недоступен')
        v=c.execute('SELECT state,recipient FROM doc_versions6 WHERE doc_id=? AND version=?',(id,r['content_version'])).fetchone()
        if not v or v['state']!='approved' or not v['recipient'] or not same(json.loads(v['recipient']),r['recipient']):fail(409,'Адресат не соответствует утверждённой версии')
        c.execute('INSERT INTO doc_queues6(doc_id,content_version,recipient,state,created_at) VALUES(?,?,?,\'created\',?)',(id,r['content_version'],j(r['recipient']),now()));fields={'state':'queued'};event='queued'
    elif a=='simulate':
        exact(d,common|{'step'});step=d['step'];q=queue_row(c,r)
        if not q or not r['recipient'] or not can_cand(c,r,r['recipient'],member=True):fail(403,'Очередь или адресат недоступны')
        if step=='transmit' and q['state']=='created':state='transmitted';column='transmitted_at'
        elif step=='deliver' and q['state']=='transmitted':state='delivered';column='delivered_at'
        else:fail(409,'Неверный или повторный этап имитатора')
        c.execute(f'UPDATE doc_queues6 SET state=?,{column}=? WHERE doc_id=? AND content_version=?',(state,now(),id,r['content_version']));fields={'state':state};event=state;details={'local_only':True}
    elif a=='execute':
        if regulated(r):
            exact(d,common|{'result','proof'});claim=regulated_proof(c,u,r,d['proof']);fields={'state':'execution_review','result':text(d['result'],'результат',5000),'evidence':j(claim)};details={'proof':claim,'nonlegal':True};event='execution_reported'
        else:
            exact(d,common|{'result','evidence'});fields={'state':'executed','result':text(d['result'],'результат',5000),'evidence':text(d['evidence'],'доказательство',5000)};event='executed'
    elif a=='confirm_execution':
        exact(d,common);claim=regulated_proof(c,u,r,stored_execution_proof(r));fields={'state':'executed'};details={'proof':claim,'nonlegal':True};event='executed'
    elif a=='return_execution':
        exact(d,common);fields={'state':'approved','result':None,'evidence':None};event='execution_returned'
    elif a=='archive':
        exact(d,common|{'case_index','retain_until'});fields={'state':'archived','case_index':text(d['case_index'],'номенклатура',200),'retain_until':date(d['retain_until'])};event='archived'
    elif a in {'hold','release_hold'}:
        exact(d,common);fields={'hold':int(a=='hold')};event='hold' if a=='hold' else 'released'
    r=bump(c,u,r,a,reason,event,fields,details);return detail(c,u,r)

def attach(c,u,r,d):
    exact(d,{'version','name','mime','content_b64','reason'},{'visibility'});check_version(r,d)
    if not capabilities(c,u,r)['upload']:fail(403,'Прикрепление недоступно')
    name=text(d['name'],'имя файла',120);mime=d['mime'];reason=text(d['reason'],'основание',2000);vis=d.get('visibility','member' if u['role']=='member' else 'internal');b=d['content_b64']
    if vis not in {'internal','member'} or u['role']=='member' and vis!='member':fail(403,'Недопустимая область вложения')
    if not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Размер файла')
    content=base64.b64decode(b,validate=True)
    if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
    verify_file(name,mime,content);digest=hashlib.sha256(content).hexdigest();id=r['id'];cv=r['content_version']
    if c.execute('SELECT 1 FROM doc_files6 WHERE doc_id=? AND content_version=? AND name=? AND sha256=? AND visibility=?',(id,cv,name,digest,vis)).fetchone():fail(409,'Файл уже прикреплён')
    c.execute('INSERT INTO doc_files6(doc_id,content_version,name,mime,size,sha256,visibility,content,actor,stamp,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(id,cv,name,mime,len(content),digest,vis,content,j(u),now(),reason));r=bump(c,u,r,'attach',reason,None,details={'name':name,'mime':mime,'sha256':digest,'visibility':vis});return detail(c,u,r)

def route(path):
    if path==BASE:return ()
    if path==BASE+'/templates':return ('templates',)
    m=re.fullmatch(re.escape(BASE)+r'/([1-9][0-9]{0,17})(?:/(action|files|export|candidates)(?:/([1-9][0-9]{0,17}))?)?',path)
    if not m:return None
    id,a,n=m.groups();return int(id),a,int(n) if n else None

def get(c,u,path,query):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    try:
        if not enabled():fail(403,'Режим недоступен')
        u=actor(c,u)
        if rt==():return 200,list_docs(c,u,query)
        if rt==('templates',):
            if query:raise ValueError('Некорректный запрос')
            return 200,{'items':template_items(u),'specialized': [{'id':k,'description':v,'section':'membership7' if k=='council_protocol' and access.part7() and u['role']=='apu' else None} for k,v in SPECIALIZED.items()] if u['role'] in STAFF else []}
        if query:raise ValueError('Некорректный запрос')
        id,action,n=rt;r=row(c,u,id)
        if action is None:return 200,detail(c,u,r)
        if action=='candidates' and n is None:return 200,candidate_list(c,u,r)
        if action=='files' and n:
            f=file_row(c,u,r,n);access.audit(c,u,'document6_download',id,'ok','Учебное вложение');return 200,f['content'],f['mime'],f['name']
        if action=='export' and n is None:
            result=export(c,u,r);access.audit(c,u,'document6_export',id,'ok','Учебная опись');return result
        fail(404,'Не найдено')
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):return 400,{'error':'Некорректный запрос'}

def post(c,u,path,d):
    rt=route(path)
    if rt is None:return (404,{'error':'Не найдено'}) if path.startswith(BASE+'/') else None
    if not enabled():return 403,{'error':'Режим недоступен'}
    id=None;c.execute('SAVEPOINT doc6_change')
    try:
        u=actor(c,u)
        if rt==():result=create(c,u,d)
        elif len(rt)!=3:fail(404,'Не найдено')
        else:
            id,a,n=rt;r=row(c,u,id)
            if os.environ.get('GUILD_PART12')=='1':
                import governance12_execution as g12
                if g12.is_anchor(c,id):fail(403,'Основание решения неизменно; используйте реестр исполнения')
            if n or a not in {'action','files'}:fail(404,'Не найдено')
            result=(200,(perform if a=='action' else attach)(c,u,r,d))
        c.execute('RELEASE doc6_change');return result
    except (Reject,ValueError,TypeError,KeyError,OverflowError,sqlite3.IntegrityError,binascii.Error,UnicodeError) as e:
        c.execute('ROLLBACK TO doc6_change');c.execute('RELEASE doc6_change');status=e.status if isinstance(e,Reject) else 400
        if u:access.audit(c,u,'document6_denied',id,str(status),'Операция отклонена')
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректный запрос'}
