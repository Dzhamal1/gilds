"""Портфель КАУ: разрешённые карточки и связи канонического реестра.

Общий объект не расширяет права на чужой договор и внутренние материалы;
пакетные связи сохраняют те же ограничения, что прямое чтение.
"""
import contracts as co,organization as org
from organization import fail
from portfolio8_model import batches,placeholders

def business_actor(c,u):
    u=org.actor(c,u)
    if u['role'] not in {'president','kau'}:fail(403,'Портфель КАУ недоступен')
    return u

def permitted(c,u,r,scope=None):
    return bool(r and u['role'] in {'president','kau'} and (scope.read(r) and scope.full_scope(r) if scope else co.read(c,u,r) and co.full_scope(c,u,r)))

def card(c,u,id,reg=None):
    if reg is None:
        x=c.execute('SELECT registry FROM entries WHERE id=? AND registry IN (4,5)',(id,)).fetchone();reg=x['registry'] if x else None
    r=co.raw(c,id,reg) if reg in (4,5) else None
    if not permitted(c,u,r):fail(404,'Карточка недоступна')
    return r

def can_propose(c,u,r):return u['role']=='kau' and r['workflow']=='confirmed' and r['quality']=='подтверждено' and permitted(c,u,r) and co.capability(c,u,r)['request']

def can_review(c,u,r,author):return can_propose(c,u,r) and co.may_approve(c,u,r,author)

def _scoped_rows(c,u,reg,org_id=None,entry_ids=None):
    # Filter by full portfolio permission before creating any projections.
    rows,scope=co.list_scope_rows(c,u,reg,org_id)
    wanted=set(entry_ids) if entry_ids is not None else None
    return [(r,co.projection(c,u,r,scope)) for r in rows if (wanted is None or r['id'] in wanted) and permitted(c,u,r,scope)]

def _scoped_page_ids(c,u,reg,org_id,offset,limit,order):
    rows,scope=co.list_scope_rows(c,u,reg,org_id)
    ids=[r['id'] for r in rows if permitted(c,u,r,scope)]
    if order=='desc':ids.reverse()
    return ids[offset:offset+limit],len(ids)

def _co_rows(c,ids):
    out={}
    for group in batches(set(ids)):
        for r in c.execute(f'SELECT e.*,m.version,m.workflow,m.quality,m.organization,m.author,m.editor,m.original FROM entries e JOIN co_meta m ON m.entry_id=e.id WHERE e.id IN ({placeholders(group)}) AND e.registry IN (4,5)',group):out[r['id']]=r
    return out

class _LinkScope:
    def __init__(self,c,u,rows):
        self.role=u['role'];self.policy=org.policy().ReadScope(c,u);self.derived={}
        objects=[x['id'] for x in rows.values() if x['registry']==5 and x['workflow']=='confirmed']
        if self.role in {'member','kau','apu'}:
            for group in batches(objects):
                for l in c.execute(f"SELECT l.object_id,m.organization FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id WHERE l.object_id IN ({placeholders(group)}) AND l.ended IS NULL AND l.confirmed=1 AND m.workflow='confirmed'",group):
                    if l['organization'] and self.policy.covers_key(5,None,l['organization']):self.derived[l['object_id']]=True
    def own(self,r):return bool(r and self.policy.covers_key(r['registry'],r['id'],r['organization']))
    def read(self,r):return bool(r and (self.own(r) or r['registry']==5 and self.role in {'member','kau','apu'} and r['workflow']=='confirmed' and self.derived.get(r['id'])))
    def full(self,r):
        if not self.own(r):return False
        return r['registry']!=5 or self.role!='kau' or bool(r['organization'] and self.policy.can_create(5,r['organization'])) or self.policy.covers_key(5,r['id'],r['organization'],True)

def co_linked(c,u,r):
    if u['role']=='uit':return []
    ls=co.link_rows(c,r);key='object_id' if r['registry']==4 else 'contract_id';rows=_co_rows(c,(l[key] for l in ls));scope=_LinkScope(c,u,rows);out=[]
    for l in ls:
        x=rows.get(l[key])
        if not x or x['registry']!=(5 if r['registry']==4 else 4) or not scope.read(x):continue
        version=x['version'] if x['registry']!=5 or u['role'] not in {'member','kau','apu'} or scope.own(x) else None
        out.append({'id':x['id'],'title':x['title'],'workflow':x['workflow'],'version':version,'link_id':l['id'],'link_version':l['version'],'relation_type':l['relation_type']})
    return out

def co_relation_history(c,u,r):
    if u['role']=='uit':return []
    key='contract_id' if r['registry']==4 else 'object_id';other_key='object_id' if r['registry']==4 else 'contract_id'
    ls=c.execute(f'SELECT * FROM co_links WHERE {key}=? ORDER BY id',(r['id'],)).fetchall();rows=_co_rows(c,(l[other_key] for l in ls));rows[r['id']]=r;scope=_LinkScope(c,u,rows)
    selected=[l for l in ls if rows.get(l[other_key]) and rows[l[other_key]]['registry']==(5 if r['registry']==4 else 4) and scope.read(rows[l[other_key]]) and (u['role'] not in {'member','apu'} or scope.own(rows.get(l['contract_id'])))]
    hs={}
    for group in batches(l['id'] for l in selected):
        for h in c.execute(f'SELECT * FROM co_link_history WHERE link_id IN ({placeholders(group)}) ORDER BY link_id,version',group):hs.setdefault(h['link_id'],[]).append(h)
    out=[]
    for l in selected:
        for h in hs.get(l['id'],()):
            out.append({'link_id':l['id'],'contract_id':l['contract_id'],'object_id':l['object_id'],'relation_type':l['relation_type'],'link_version':h['version'],'action':h['action'],'actor':h['actor'] if u['role'] in {'president','kau'} else 'Участник','stamp':h['stamp'],'reason':h['reason'] if u['role'] in {'president','kau'} or h['actor']==u['login'] else ''})
    return out

def co_participants(c,u,r):
    if u['role']=='uit' or r['workflow']!='confirmed':return []
    policy=org.policy().ReadScope(c,u) if u['role']=='apu' else None;seen=set();out=[];key='contract_id' if r['registry']==4 else 'object_id'
    for x in c.execute(f"SELECT l.contract_id,m.organization,o.title FROM co_links l JOIN co_meta m ON m.entry_id=l.contract_id JOIN entries e ON e.id=l.contract_id AND e.registry=4 JOIN entries o ON o.id=m.organization AND o.registry=1 WHERE l.{key}=? AND l.ended IS NULL AND l.confirmed=1 AND m.workflow='confirmed' ORDER BY l.id",(r['id'],)):
        if x['organization'] in seen or policy and not policy.covers_key(4,x['contract_id'],x['organization']):continue
        seen.add(x['organization']);out.append({'title':x['title'],'role':'Подрядчик'})
    return out
