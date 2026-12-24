"""Права и маршрутизация СЭД: только живые профильные назначения.

Эти проверки общие для прямых действий, списков и поручений. Пакетный снимок
списка не используется для записи: при изменении полномочия сверяются заново.
"""
import os,json,sqlite3
import access,organization as org
from organization import fail
from documents6_model import (
    ROOT, STAFF, REGULATED, ACTIONS, raw,
    same, person, member_original, approved_for
)

def enabled():return os.environ.get('GUILD_PART06')=='1' and org.part4()

def actor(c,u):return access.actor(c,u)

def member_document_link(c,u,reg,id,write=False):
    valid,owner=access.resolve_owner(c,reg,id,None)
    return bool(valid and owner is not None and access.membership_policy().member_can(c,u,owner,'documents',write))

def links_valid(c,u,links,scope=None):
    return all(scope.covers_link(x) if scope else member_document_link(c,u,x['registry'],x['entry_id']) if access.part7() and u['role']=='member' else access.covers(c,u,x['registry'],entry_id=x['entry_id']) for x in links)

def member_document_write(c,u,r,scope=None):
    if not access.part7():return True
    if not r['links']:return False
    if scope:
        permissions=scope.active_policy.member_permissions or {};return all((row:=scope.links.get(x['entry_id'])) and row[0]==x['registry'] and 'documents' in permissions.get(row[1],(set(),set()))[1] for x in r['links'])
    return all(member_document_link(c,u,x['registry'],x['entry_id'],True) for x in r['links'])

def in_participants(u,r):
    return any(same(u,x) for x in people(r))

def people(r):
    p=r['participants'];out=[r['creator'],r['sender'],r['recipient']]
    out.extend(p.get(k) for k in ('registrar','executor','approver','controller'));out.extend(p.get('coexecutors',[]));out.extend(p.get('reviewers',[]))
    result=[]
    for a in out:
        if a and not any(same(a,b) for b in result):result.append(a)
    return result

def technical(r):return bool(r and r['service']=='uit' and r['kind']=='internal' and r['template']=='technical' and not r['links'])

def access_read(c,u,r,scope=None):
    if not r or not (scope.active if scope else access.has_role(c,u)):return False
    role=u['role']
    if technical(r):return role in ROOT
    if role in ROOT:return True
    if not links_valid(c,u,r['links'],scope):return False
    if role=='member':return bool(member_original(u,r) or (scope.member_versions(r) if scope else approved_for(c,u,r))) and bool(r['links'])
    # Linked documents may be registered only by their scoped profile service; once registered,
    # explicit participation plus live coverage is required. Unlinked internal cases stay private.
    if role in STAFF:
        return in_participants(u,r) or r['state']=='new' and r['kind']=='incoming' and role==r['service'] and bool(r['links'])
    return False

def allowed(c,u,doc_id):return bool(enabled() and access_read(c,u,raw(c,doc_id)))

def row(c,u,id):
    r=raw(c,id)
    if not access_read(c,u,r):fail(404,'Документ недоступен')
    return r

def regulated(r):return bool(r and r.get('template') in REGULATED)

def stored_execution_proof(r):
    if not regulated(r) or not r.get('evidence'):return None
    try:
        value=json.loads(r['evidence']);return value if isinstance(value,dict) else None
    except (ValueError,TypeError):return None

def procedure_allowed(c,u,r,procedure):
    import authority_r
    if not u or not access.has_role(c,u):return False
    if r.get('links'):
        return all(authority_r.allowed(c,u,procedure,reg=x['registry'],entry_id=x['entry_id'],service=r['service']) for x in r['links'])
    return authority_r.allowed(c,u,procedure,service=r['service'])

def context(r,metadata_only=False,tech=None):
    return {'id':r['id'],'state':r['state'],'service':r['service'],'kind':r['kind'],'version':r['version'],'deadline':r['deadline'],'links':[] if metadata_only else r['links'],'technical':technical(r) if tech is None else tech,'regulated':regulated(r) if not metadata_only else False}

def task_context(c,u,doc_id,scope=None):
    if not enabled():return None
    r=scope.rows.get(doc_id) if scope else raw(c,doc_id)
    if not access_read(c,u,r,scope):return None
    if u['role']=='uit':
        permit=technical(r) and same(u,r['creator'])
        if technical(r) and not permit and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='business_tasks6'").fetchone():
            import tasks6
            if hasattr(tasks6,'technical_participant'):permit=tasks6.technical_participant(c,u,doc_id)
        return context(r,True,bool(permit))
    return context(r)

def task_candidate(c,u,doc_id,scope=None):
    if not enabled() or not u or not (scope.active if scope else access.has_role(c,u)):return None
    r=scope.rows.get(doc_id) if scope else raw(c,doc_id)
    if not r:return None
    if u['role']=='president':return context(r)
    if technical(r):return context(r,True,True) if u['role']=='uit' else None
    if u['role'] not in STAFF or (not links_valid(c,u,r['links'],scope) if r['links'] else not in_participants(u,r)):return None
    return context(r)

def can_cand(c,r,a,member=False,new_participant=True):
    if not access.has_role(c,a):return False
    if a['role']=='member':return member and bool(r['links']) and links_valid(c,a,r['links'])
    if a['role'] not in STAFF:return False
    if r['links']:return links_valid(c,a,r['links'])
    return in_participants(a,r) or new_participant and a['role']==r['service']

def approved_org_scope(c,a,id):
    return any(x['scope_kind']=='organization' and x['scope_id']==id and x['approve'] for x in access.appointment_rows(c,a['login'],a['role']))

def approve_scope(c,r,a):
    if a['role']!=r['service'] or a['role'] not in STAFF or not can_cand(c,r,a):return False
    if not procedure_allowed(c,a,r,'documents_approve'):return False
    if not r['links']:return True
    for x in r['links']:
        reg,id=x['registry'],x['entry_id']
        if reg in access.APPROVE[a['role']]:
            if not access.covers(c,a,reg,entry_id=id,approve=True):return False
        else:
            if reg==1:owner=id
            else:
                cr=c.execute('SELECT organization FROM co_meta WHERE entry_id=?',(id,)).fetchone();owner=cr['organization'] if cr else None
            if not owner or not approved_org_scope(c,a,owner):return False
    return True

def preparers(r):
    p=r['participants'];return [r['creator'],p.get('executor')]+p.get('coexecutors',[])

def independent(r,a):return not any(person(a,b) for b in preparers(r))

def candidate_list(c,u,r):
    if u['role'] not in STAFF or not can_resolution(u,r) and not in_participants(u,r):return {'items':[],'recipients':[]}
    items=[];recipients=[]
    for a in c.execute('SELECT login FROM accounts WHERE active=1 ORDER BY login'):
        for role in access.roles_for(c,a['login']):
            ident={'login':a['login'],'role':role}
            if can_cand(c,r,ident,member=True):
                recipients.append(ident)
                if role in STAFF:items.append(ident|{'can_approve':approve_scope(c,r,ident) and independent(r,ident),'can_regulated_review':procedure_allowed(c,ident,r,'regulated_execute') and independent(r,ident) if regulated(r) else False})
    return {'items':items,'recipients':recipients}

def can_resolution(u,r):return r['state']=='registered' and same(u,r['participants'].get('registrar'))

def can_archive(c,r):
    try:
        import tasks6
        return not tasks6.has_open(c,r['id'])
    except (ImportError,sqlite3.OperationalError):return False

def capabilities(c,u,r,scope=None):
    out={x:False for x in sorted(ACTIONS|{'upload','export'})};role=u['role'];p=r['participants'];s=r['state'];creator=same(u,r['creator']);registrar=same(u,p.get('registrar'));executor=same(u,p.get('executor'));worker=executor or any(same(u,a) for a in p.get('coexecutors',[]));controller=same(u,p.get('controller'));approver=same(u,p.get('approver'));reviewers=p.get('reviewers',[]);reviewer=r['review_index']<len(reviewers) and same(u,reviewers[r['review_index']]);
    if os.environ.get('GUILD_PART12')=='1':
        import governance12_execution as g12
        anchor=r['id'] in scope.anchor_ids if scope is not None and scope.anchor_ids is not None else g12.is_anchor(c,r['id'])
        if anchor:
            out['export']=role!='uit';return out
    if role=='uit':
        if technical(r) and creator and s=='new':out['register']=True
        return out
    out['export']=True
    if role=='president':return out
    if role=='member':out['upload']=member_original(u,r) and s=='new' and member_document_write(c,u,r,scope);return out
    if role not in STAFF:return out
    out['register']=s=='new' and role==r['service'] and (creator or r['kind']=='incoming')
    out['resolve']=can_resolution(u,r)
    out['receive']=s=='assigned' and executor
    out['revise']=s=='new' and creator or s in {'received','returned','draft'} and worker
    out['submit']=s=='draft' and executor
    out['review']=s=='review' and reviewer and independent(r,u)
    out['return']=(s=='review' and reviewer or s=='reviewed' and approver) and independent(r,u)
    out['approve']=s=='reviewed' and approver and independent(r,u) and not any(person(u,x) for x in reviewers) and approve_scope(c,r,u)
    out['queue']=s=='approved' and (executor or registrar) and r['kind']!='internal' and bool(r['recipient']) and can_cand(c,r,r['recipient'],member=True)
    out['simulate']=s in {'queued','transmitted'} and (executor or registrar) and bool(r['recipient']) and can_cand(c,r,r['recipient'],member=True)
    no_send=r['kind']=='internal' or r['kind']=='incoming' and r['recipient'] is None
    out['execute']=executor and (s=='delivered' or s=='approved' and no_send)
    if regulated(r):
        permit=controller and independent(r,u) and procedure_allowed(c,u,r,'regulated_execute')
        out['confirm_execution']=out['return_execution']=bool(s=='execution_review' and permit)
    out['archive']=s=='executed' and (executor or registrar or controller) and (r['id'] in scope.archivable_ids if scope is not None and scope.archivable_ids is not None else can_archive(c,r))
    out['amend']=s in {'approved','delivered','executed'} and worker
    out['hold']=not r['hold'] and (registrar or controller) and s!='new'
    out['release_hold']=r['hold'] and (registrar or controller)
    # Received and returned versions are frozen; revise to a new draft before adding files.
    out['upload']=s=='new' and creator or s=='draft' and worker
    return out
