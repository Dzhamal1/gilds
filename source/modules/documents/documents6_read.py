"""СЭД: безопасные проекции кабинетов, поиск, экспорт и снимок чтения.

Перечни читаются пакетно в том же scoped снимке, где проверены права.
Скрытая версия и внутренние вложения члена не попадают в текст поиска/архив.
"""
import datetime,hashlib,io,json,os,zipfile
import access
from organization import fail,j
from documents6_model import (
    STAFF, ROOT, STATES, INBOX, KINDS,
    TEMPLATES, TECH_TITLE, TECH_BODY, REGULATED, same,
    text, decode_document, raw, member_original, version_view,
    visible_versions, file_visible, member_state, queue_row
)
from documents6_policy import (
    enabled, access_read, capabilities, links_valid, in_participants,
    technical, regulated, stored_execution_proof, row
)
from documents6_evidence import (
    file_row, checked_version_files, proof_options
)

def detail(c,u,r):
    caps=capabilities(c,u,r);role=u['role']
    if role=='uit':
        d={'id':r['id'],'title':f'Документ №{r["id"]}','state':r['state'],'version':r['version'],'deadline':r['deadline'],'capabilities':caps,'links':[],'participants':{},'versions':[],'attachments':[],'history':[],'queue':None}
        if technical(r):d.update(kind='internal',template='technical',service='uit',technical=True,number=r['number'])
        return d
    vs=visible_versions(c,u,r);latest=vs[-1];member=role=='member';ids={v['version']:i+1 for i,v in enumerate(vs)}
    files=[]
    for f in c.execute('SELECT id,name,mime,size,sha256,visibility,content_version,actor,stamp FROM doc_files6 WHERE doc_id=? ORDER BY id',(r['id'],)):
        if file_visible(c,u,r,f,ids):
            item={k:f[k] for k in ('id','name','mime','size','sha256','visibility','content_version')}
            if member:item['content_version']=ids[f['content_version']]
            else:item.update(actor=json.loads(f['actor']),stamp=f['stamp'])
            files.append(item)
    version_list=[version_view(v,member,ids[v['version']]) for v in vs]
    if member:
        approved=[v for v in vs if v['state']=='approved'];q=queue_row(c,r,approved[-1]['version']) if approved else None
        if q:q={k:q[k] for k in ('state','created_at','transmitted_at','delivered_at','local_only')}
        p={};history=[];links=[x for x in r['links'] if access.covers(c,u,x['registry'],entry_id=x['entry_id'])]
        # Never disclose internal revisions, participant names, resolution, internal deadline or hidden transition count.
        return {'id':r['id'],'title':vs[0]['title'],'body':latest['body'],'number':r['number'],'registered_at':r['registered_at'],'kind':r['kind'],'template':r['template'],'service':r['service'],'state':member_state(c,u,r,vs),'version':r['version'] if r['state']=='new' else None,'content_version':len(vs),'deadline':r['initial_deadline'] if member_original(u,r) else None,'links':links,'participants':p,'versions':version_list,'attachments':files,'history':history,'queue':q,'capabilities':caps}
    history=[]
    for h in c.execute('SELECT * FROM doc_history6 WHERE doc_id=? ORDER BY version',(r['id'],)):
        item={k:h[k] for k in ('action','version','content_version','stamp','reason','state')};a=json.loads(h['actor']);item.update(actor=a['login'],role=a['role'],details=json.loads(h['details']));history.append(item)
    p=r['participants']|{'creator':r['creator'],'sender':r['sender'],'recipient':r['recipient']}
    return {'id':r['id'],'number':r['number'],'registered_at':r['registered_at'],'title':latest['title'],'body':latest['body'],'kind':r['kind'],'template':r['template'],'service':r['service'],'state':r['state'],'version':r['version'],'content_version':r['content_version'],'deadline':r['deadline'],'links':r['links'],'participants':p,'resolution':r['resolution'],'review_index':r['review_index'],'hold':r['hold'],'case_index':r['case_index'],'retain_until':r['retain_until'],'result':r['result'],'evidence':None if regulated(r) else r['evidence'],'versions':version_list,'attachments':files,'history':history,'queue':queue_row(c,r),'capabilities':caps,'regulated':regulated(r),'nonlegal':True,'execution_proof':stored_execution_proof(r),'proof_options':proof_options(c,u,r) if regulated(r) else []}

def visible(c,u,doc_id):
    r=raw(c,doc_id)
    return detail(c,u,r) if enabled() and access_read(c,u,r) else None

def export(c,u,r):
    # Выгрузка и контроль хэшей выполняются в одном снимке чтения, чтобы
    # метаданные не относились к другой версии при параллельном изменении.
    c.execute('SAVEPOINT documents6_export_read')
    try:
        current=row(c,u,r['id'])
        if not capabilities(c,u,current)['export']:fail(403,'Экспорт недоступен')
        d=detail(c,u,current);parts={'document.json':j(d).encode('utf-8')}
        allowed={f['id'] for f in d['attachments']};checked={}
        for original in visible_versions(c,u,current):
            for f in checked_version_files(c,current,original['version']):
                if f['id'] in allowed:checked[f['id']]=f
        if checked.keys()!=allowed:fail(409,'Опись разрешённых вложений изменилась')
        for v in d['versions']:
            if hashlib.sha256(j({'title':v['title'],'body':v['body']}).encode()).hexdigest()!=v['sha256']:fail(409,'Нарушена целостность версии')
            parts[f'version-{v["version"]}.txt']=(v['title']+'\n\n'+v['body']).encode('utf-8')
        for f in d['attachments']:
            x=checked[f['id']];parts[f'attachments/file-{x["id"]}-{x["name"]}']=x['content']
        inventory={'local_only':True,'document_id':current['id'],'items':[{'name':name,'size':len(b),'sha256':hashlib.sha256(b).hexdigest()} for name,b in parts.items()]}
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for name,b in parts.items():z.writestr(name,b)
            z.writestr('inventory.json',j(inventory).encode())
        return 200,out.getvalue(),'application/zip',f'doc-{current["id"]}.zip'
    finally:
        c.execute('RELEASE documents6_export_read')

def list_item(c,u,r,d):
    keys=('id','number','title','kind','template','service','state','version','deadline','capabilities')
    return {k:d[k] for k in keys if k in d}

def search_hit(c,u,r,d,q):
    if not q:return True
    if u['role']=='uit':return q in d['title'].casefold()
    parts=[d.get('number') or '',d['title']]
    for v in d['versions']:parts.extend((v['title'],v['body']))
    if any(q in str(x).casefold() for x in parts):return True
    for f in d['attachments']:
        if f['mime']=='text/plain':
            x=file_row(c,u,r,f['id'])
            if q in x['content'].decode('utf-8').casefold():return True
    return False

def query_value(q,key):
    vs=q.get(key,[''])
    if not isinstance(vs,list) or len(vs)!=1 or not isinstance(vs[0],str):raise ValueError('Некорректный фильтр')
    return text(vs[0],key,500,False)

def load_document_rows(c,ids):
    """Trusted backend-only raw document rows for a batched permission context."""
    result=[];ids=sorted(set(ids))
    for i in range(0,len(ids),500):
        chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
        result.extend(decode_document(x) for x in c.execute(f'SELECT * FROM documents6 WHERE id IN ({ph})',chunk))
    return result

class DocumentReadScope:
    """One read snapshot with trusted linked-card keys and visible version rows.
    No cross-request cache; direct actions, proof checking and exports stay unchanged.
    """
    def __init__(self,c,u,rows,body=False,versions=True):
        self.u=u;self.active_policy=access.ReadScope(c,u);self.active=bool(self.active_policy.grants)
        self.rows={r['id']:r for r in rows};self.links={};self.versions={};self.queues={};self.text_files={};self.anchor_ids=None;self.archivable_ids=None
        ids=sorted({x['entry_id'] for r in rows for x in r['links']})
        if u['role'] not in ROOT:
            for i in range(0,len(ids),500):
                chunk=ids[i:i+500];ph=','.join('?'*len(chunk))
                for x in c.execute(f'SELECT e.id,e.registry,m.organization FROM entries e LEFT JOIN co_meta m ON m.entry_id=e.id WHERE e.id IN ({ph})',chunk):
                    self.links[x['id']]=(x['registry'],x['id'] if x['registry']==1 else x['organization'])
        if not versions or u['role']=='uit':return
        # First exclude scopes without coverage; a member may need approved-version
        # metadata to establish access, but never sees unapproved internal revisions.
        ids=[r['id'] for r in rows if (links_valid(c,u,r['links'],self) if u['role']=='member' else access_read(c,u,r,self))]
        fields='doc_id,version,title,state,recipient'+(',body' if body else '')
        for i in range(0,len(ids),500):
            chunk=ids[i:i+500];ph=','.join('?'*len(chunk));extra=" AND (version=1 OR state='approved')" if u['role']=='member' else ''
            for x in c.execute(f'SELECT {fields} FROM doc_versions6 WHERE doc_id IN ({ph})'+extra+' ORDER BY doc_id,version',chunk):
                self.versions.setdefault(x['doc_id'],[]).append(dict(x))
            if u['role']=='member':
                for q in c.execute(f'SELECT doc_id,content_version,state FROM doc_queues6 WHERE doc_id IN ({ph})',chunk):self.queues[(q['doc_id'],q['content_version'])]=dict(q)
            if body:
                for f in c.execute(f"SELECT doc_id,id,visibility,content_version FROM doc_files6 WHERE doc_id IN ({ph}) AND mime='text/plain' ORDER BY doc_id,id",chunk):
                    self.text_files.setdefault(f['doc_id'],[]).append(dict(f))
    def prepare_capabilities(self,c,rows):
        """Пакетные отметки только для доступных документов этого снимка."""
        if os.environ.get('GUILD_PART12')=='1':
            import governance12_execution as g12
            self.anchor_ids=g12.anchor_ids(c,[r['id'] for r in rows])
        if self.u['role'] in STAFF:
            executed={r['id'] for r in rows if r['state']=='executed'}
            if executed:
                import tasks6
                opened=tasks6.open_document_ids(c,executed)
                self.archivable_ids=executed-opened if opened is not None else set()

    def covers_link(self,x):
        row=self.links.get(x['entry_id']);reg=x['registry']
        if access.part7() and self.u['role']=='member':return bool(row and row[0]==reg and 'documents' in (self.active_policy.member_permissions or {}).get(row[1],(set(),set()))[0])
        return bool(row and row[0]==reg and self.active_policy.covers_key(reg,x['entry_id'],row[1]))
    def member_versions(self,r):
        original=member_original(self.u,r)
        return [v for v in self.versions.get(r['id'],()) if original and v['version']==1 or v['state']=='approved' and v['recipient'] and same(self.u,json.loads(v['recipient']))]
    def visible_versions(self,r):
        return self.member_versions(r) if self.u['role']=='member' else self.versions.get(r['id'],[])

def list_projection(c,u,r,scope):
    """Only metadata already exposed by detail; payload parity without history."""
    caps=capabilities(c,u,r,scope);role=u['role'];d={'id':r['id'],'state':r['state'],'version':r['version'],'deadline':r['deadline'],'capabilities':caps}
    if role=='uit':
        d['title']=f'Документ №{r["id"]}'
        if technical(r):d.update(kind='internal',template='technical',service='uit',number=r['number'])
        return d
    vs=scope.visible_versions(r)
    if not vs:fail(409,'Версия недоступна')
    d.update({k:r[k] for k in ('number','kind','template','service')})
    if role=='member':
        d.update(title=vs[0]['title'],state=member_state(c,u,r,vs,scope),version=r['version'] if r['state']=='new' else None,deadline=r['initial_deadline'] if member_original(u,r) else None)
    else:d['title']=vs[-1]['title']
    return d

def list_search_hit(c,u,r,d,scope,q):
    if not q:return True
    if u['role']=='uit':return q in d['title'].casefold()
    vs=scope.visible_versions(r)
    parts=[d.get('number') or '',d['title']]
    for v in vs:parts.extend((v['title'],v['body']))
    if any(q in str(x).casefold() for x in parts):return True
    visible_ids={v['version'] for v in vs}
    # Проверяем весь SHA утверждённой описи, но только один раз для каждой
    # версии, нужной поиску. Скрытые вложения по-прежнему не ищутся.
    checked={}
    for f in scope.text_files.get(r['id'],()):
        if not file_visible(c,u,r,f,visible_ids):continue
        cv=f['content_version']
        if cv not in checked:checked[cv]={x['id']:x for x in checked_version_files(c,r,cv)}
        x=checked[cv].get(f['id'])
        if x is None:fail(409,'Опись вложений изменилась')
        if q in x['content'].decode('utf-8').casefold():return True
    return False

def list_docs(c,u,query):
    c.execute('SAVEPOINT documents6_list_read')
    try:return _list_docs(c,u,query)
    finally:c.execute('RELEASE documents6_list_read')

def _list_docs(c,u,query):
    if not isinstance(query,dict) or set(query)-{'q','status','direction','filter','service'}:raise ValueError('Некорректный фильтр')
    q=query_value(query,'q').casefold();status=query_value(query,'status');direction=query_value(query,'direction');f=query_value(query,'filter');service=query_value(query,'service')
    if status and status not in STATES or direction and direction not in KINDS or service and service not in STAFF|{'uit'} or f not in STATES|{'','all','action','mine','overdue','due-soon','archive'}:raise ValueError('Некорректный фильтр')
    where=[];params=[];role=u['role']
    if role!='member':
        if status:where.append('state=?');params.append(status)
        if f=='archive' or f in STATES:where.append('state=?');params.append('archived' if f=='archive' else f)
    if role not in {'member','uit'}:
        if direction:where.append('kind=?');params.append(direction)
        if service:where.append('service=?');params.append(service)
    rows=[decode_document(x) for x in c.execute('SELECT * FROM documents6'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY id DESC',params)]
    if f=='mine':rows=[r for r in rows if in_participants(u,r)]
    scope=DocumentReadScope(c,u,rows,body=bool(q));now_date=datetime.datetime.now(datetime.timezone.utc).date();items=[]
    allowed_rows=[r for r in rows if access_read(c,u,r,scope)]
    scope.prepare_capabilities(c,allowed_rows)
    for r in allowed_rows:
        d=list_projection(c,u,r,scope)
        if status and d['state']!=status or direction and d.get('kind')!=direction or service and d.get('service')!=service:continue
        if f=='action' and not any(d['capabilities'].get(k) for k in INBOX):continue
        if f=='archive' and d['state']!='archived' or f in STATES and d['state']!=f:continue
        if f in {'overdue','due-soon'}:
            if d['state'] in {'executed','archived','delivered'} or not d.get('deadline'):continue
            due=datetime.date.fromisoformat(d['deadline'])
            if f=='overdue' and due>=now_date or f=='due-soon' and not now_date<=due<=now_date+datetime.timedelta(days=3):continue
        if list_search_hit(c,u,r,d,scope,q):items.append(d)
    return {'items':items,'total':len(items),'can_create':u['role'] in STAFF|{'member','uit'} and (not access.part7() or role!='member' or access.membership_policy().member_any(c,u,'documents',True))}

def template_items(u):
    if u['role']=='president':return []
    if u['role']=='uit':return [{'id':'technical','code':'technical','title':TECH_TITLE,'kind':'internal','fields':['title','body','deadline'],'services':['uit'],'fixed':{'title':TECH_TITLE,'body':TECH_BODY}}]
    return [{'id':k,'code':k,'title':v[0],'kind':v[1],'fields':['title','body','deadline','links'],'services':sorted(STAFF) if u['role']=='member' else [u['role']],'regulated':k in REGULATED,'nonlegal':True} for k,v in TEMPLATES.items() if k!='technical' and (u['role']!='member' or k=='appeal')]
