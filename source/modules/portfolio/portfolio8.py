"""Портфель КАУ: предложения фактов, применение, повторные закупки и HTTP.

Модель, чистые правила, полномочия/связи и реестр сторон выделены отдельно.
Этот модуль сохраняет прежний API для частей 3, 8, 9 и локального импорта.
"""
import datetime,json,os,re,sqlite3,unicodedata
from decimal import Decimal,InvalidOperation
import app,contracts as co,organization as org
from organization import Reject,fail,now,j,clean_text
from portfolio8_model import (
    BASE, REG, COMMON, QUALITY, BOOL_FIELDS,
    MONEY_FIELDS, CONTRACT_FIELDS, OBJECT_FIELDS, FIELD_NAMES, CHECK_ITEMS,
    CHECK_STATES, LINK_TYPES, PARTY_TYPES, SINGLE, CHUNK,
    init, source_key, name_key, keys, index_validate,
    index_write, version, check_version, bump, event,
    batches, placeholders, fact_row, is_confirmed
)
from portfolio8_rules import (
    exact, ident, text, enum, decimal_amount,
    volume, stage_list, value_for, proof, fact,
    checklist, comparison_values, numeric_diff, differences
)
from portfolio8_scope import (
    business_actor, permitted, card, can_propose, can_review,
    _scoped_rows, _scoped_page_ids, _co_rows, _LinkScope, co_linked, co_relation_history,
    co_participants
)
from portfolio8_parties import (
    party_raw, party_access, party_projection, party_get, party_create,
    party_review, party_changes, party_request, party_propose, party_revision,
    party_review_change, _party_list, link_validate
)

def _facts_for_many(c,u,reg,entry_ids=None):
    if u['role'] not in {'president','kau'} or reg not in (4,5):return []
    rows=_scoped_rows(c,u,reg,entry_ids=entry_ids);all_by_id={r['id']:(r,d) for r,d in rows}
    ids=set(all_by_id)
    prev_ids={d['data'].get('previous_contract') for r,d in rows if reg==4}
    if entry_ids is not None:
        previous=prev_ids-ids-{None}
        if previous:all_by_id.update({r['id']:(r,d) for r,d in _scoped_rows(c,u,reg,entry_ids=previous)})
    fetch_ids=ids|(set(all_by_id)&prev_ids)
    facts={};versions={};repeats={}
    for group in batches(fetch_ids):
        ph=placeholders(group)
        for r in c.execute(f'SELECT * FROM p8_facts WHERE entry_id IN ({ph})',group):facts.setdefault(r['entry_id'],{})[r['field']]=fact_row(r)
        versions.update({r['entry_id']:r['version'] for r in c.execute(f'SELECT * FROM p8_cards WHERE entry_id IN ({ph})',group)})
        if reg==4:repeats.update({r['entry_id']:r for r in c.execute(f'SELECT * FROM p8_repeats WHERE entry_id IN ({ph})',group)})
    out=[]
    for r,d in rows:
        id=r['id']
        if id not in ids:continue
        core=d['data'] if r['workflow'] in {'confirmed','archived'} and r['quality']=='подтверждено' else {}
        fs=facts.get(id,{}) if core else {};repeat=None;q=repeats.get(id)
        if q and core and q['previous_id']==core.get('previous_contract') and q['previous_id'] in all_by_id:
            prev=all_by_id[q['previous_id']][0];a=fs.get('procurement_number');b=facts.get(q['previous_id'],{}).get('procurement_number')
            if prev['workflow'] in {'confirmed','archived'} and prev['quality']=='подтверждено' and is_confirmed(a) and is_confirmed(b) and a['value']==q['current_procurement'] and b['value']==q['previous_procurement']:
                repeat={k:q[k] for k in ('previous_id','version','source','external_id','observed_at','evidence','confirmed_at','request_id')}|{'quality':'confirmed'}
        out.append({'id':id,'registry':reg,'title':d['title'],'organization':d['data'].get('organization'),'workflow':r['workflow'],'quality':r['quality'],'base_version':r['version'],'version':versions.get(id,0),'core':core,'facts':fs,'repeat':repeat})
    return out

def facts_for_many(c,u,reg,entry_ids=None):
    """Trusted risk/UI adapter, scoped snapshot and fixed batched queries, no hidden raw JSON."""
    try:u=business_actor(c,u)
    except Reject:return []
    c.execute('SAVEPOINT p8_read')
    try:return _facts_for_many(c,u,reg,entry_ids)
    finally:c.execute('RELEASE p8_read')

def facts_for(c,u,reg,entry_id):
    try:u=business_actor(c,u)
    except Reject:return None
    if reg not in (4,5):return None
    c.execute('SAVEPOINT p8_single')
    try:
        r=co.raw(c,entry_id,reg)
        if not permitted(c,u,r):return None
        d=co.projection(c,u,r);core=d['data'] if r['workflow'] in {'confirmed','archived'} and r['quality']=='подтверждено' else {}
        fs={x['field']:fact_row(x) for x in c.execute('SELECT * FROM p8_facts WHERE entry_id=?',(entry_id,))} if core else {};repeat=None
        if reg==4 and core:
            q=c.execute('SELECT * FROM p8_repeats WHERE entry_id=?',(entry_id,)).fetchone()
            if q and core.get('previous_contract')==q['previous_id']:
                prev=co.raw(c,q['previous_id'],4);a=fs.get('procurement_number')
                b=c.execute("SELECT * FROM p8_facts WHERE entry_id=? AND field='procurement_number'",(q['previous_id'],)).fetchone() if permitted(c,u,prev) else None
                if b and prev['workflow'] in {'confirmed','archived'} and prev['quality']=='подтверждено' and is_confirmed(a) and b['quality']=='confirmed' and a['value']==q['current_procurement'] and json.loads(b['value'])==q['previous_procurement']:
                    repeat={k:q[k] for k in ('previous_id','version','source','external_id','observed_at','evidence','confirmed_at','request_id')}|{'quality':'confirmed'}
        return {'id':entry_id,'registry':reg,'title':d['title'],'organization':d['data'].get('organization'),'workflow':r['workflow'],'quality':r['quality'],'base_version':r['version'],'version':version(c,entry_id),'core':core,'facts':fs,'repeat':repeat}
    finally:c.execute('RELEASE p8_single')

def repeat_validate(c,u,r,prev_id):
    if r['registry']!=4:raise ValueError('Повторная закупка относится к договору')
    p=card(c,u,ident(prev_id),4)
    if p['id']==r['id'] or p['workflow'] not in {'confirmed','archived'} or p['quality']!='подтверждено' or p['organization']!=r['organization']:fail(409,'Недопустимая цепочка повторной закупки')
    vals={x['entry_id']:fact_row(x) for x in c.execute("SELECT * FROM p8_facts WHERE entry_id IN (?,?) AND field='procurement_number'",(r['id'],p['id']))}
    a,b=vals.get(r['id']),vals.get(p['id'])
    if not is_confirmed(a) or not is_confirmed(b) or a['value']==b['value']:fail(409,'Нужны разные подтверждённые номера закупок')
    try:co.validate(c,4,co.data(r)|{'previous_contract':p['id']},r['id'],True)
    except ValueError:fail(409,'Недопустимая цепочка повторной закупки')
    return a['value'],b['value']

def normalized_changes(c,u,r,kind,d):
    if kind=='facts':
        if not isinstance(d,dict) or not d or set(d)-FIELD_NAMES[r['registry']]:raise ValueError('Неизвестные поля факта')
        return {k:fact(k,v) for k,v in d.items()}
    if kind=='checklist':
        if r['registry']!=5:raise ValueError('Чек-лист относится к объекту')
        return checklist(d)
    if kind=='party_link':
        exact(d,COMMON|{'party_id','relation_type','action'});link_validate(c,u,r,d);return proof(d)|{k:d[k] for k in ('party_id','relation_type','action')}
    if kind=='repeat':
        exact(d,COMMON|{'previous_id'});repeat_validate(c,u,r,d['previous_id']);return proof(d)|{'previous_id':ident(d['previous_id'])}
    raise ValueError('Вид предложения')

def propose(c,u,r,d):
    if not can_propose(c,u,r):fail(403,'Изменения доступны только в подтверждённой карточке КАУ')
    exact(d,{'version','base_version','kind','changes','reason'});check_version(c,r,d);reason=text(d['reason'],'основание',2000);kind=enum(d['kind'],{'facts','party_link','repeat','checklist'});changes=normalized_changes(c,u,r,kind,d['changes']);blob=j(changes)
    if c.execute("SELECT 1 FROM p8_requests WHERE entry_id=? AND version=? AND base_version=? AND kind=? AND changes=? AND state='pending'",(r['id'],d['version'],d['base_version'],kind,blob)).fetchone():fail(409,'Предложение уже ожидает рассмотрения')
    rid=c.execute('INSERT INTO p8_requests(entry_id,version,base_version,kind,changes,reason,actor,stamp) VALUES(?,?,?,?,?,?,?,?)',(r['id'],d['version'],d['base_version'],kind,blob,reason,u['login'],now())).lastrowid
    return request_projection(c,u,r,c.execute('SELECT * FROM p8_requests WHERE id=?',(rid,)).fetchone())

def request_projection(c,u,r,q):
    changes=json.loads(q['changes'])
    if q['kind']=='repeat' and not permitted(c,u,co.raw(c,changes['previous_id'],4)):return None
    if q['kind']=='party_link' and not party_access(c,u,party_raw(c,changes['party_id'])):return None
    return {k:q[k] for k in ('id','version','base_version','kind','reason','actor','stamp','state','reviewer','review_reason','review_stamp','applied_version')}|{'changes':changes,'can_review':q['state']=='pending' and q['version']==version(c,r['id']) and q['base_version']==r['version'] and can_review(c,u,r,q['actor'])}

def apply_facts(c,r,q,changes,v,stamp):
    for field,d in changes.items():
        values=(r['id'],field,j(d['value']),d['quality'],d['source'],d['external_id'],d['observed_at'],d['evidence'],v,r['version'],stamp,q['id'])
        c.execute('INSERT INTO p8_fact_history(entry_id,field,value,quality,source,external_id,observed_at,evidence,version,base_version,confirmed_at,request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',values)
        c.execute('INSERT INTO p8_facts(entry_id,field,value,quality,source,external_id,observed_at,evidence,version,base_version,confirmed_at,request_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(entry_id,field) DO UPDATE SET value=excluded.value,quality=excluded.quality,source=excluded.source,external_id=excluded.external_id,observed_at=excluded.observed_at,evidence=excluded.evidence,version=excluded.version,base_version=excluded.base_version,confirmed_at=excluded.confirmed_at,request_id=excluded.request_id',values)

def review(c,u,r,rid,d):
    exact(d,{'version','base_version','action','reason'});check_version(c,r,d);action=enum(d['action'],{'confirm','return','reject'});reason=text(d['reason'],'основание',2000)
    q=c.execute('SELECT * FROM p8_requests WHERE id=? AND entry_id=?',(rid,r['id'])).fetchone()
    if not q or request_projection(c,u,r,q) is None:fail(404,'Предложение недоступно')
    if not can_review(c,u,r,q['actor']):fail(403,'Нет независимого полномочия')
    if q['state']!='pending':fail(409,'Предложение уже рассмотрено')
    v=None;stamp=now();kind=q['kind'];state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if q['version']!=d['version'] or q['base_version']!=d['base_version']:fail(409,'Предложение устарело; создайте новое')
        author={'login':q['actor'],'role':'kau'}
        if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
        changes=json.loads(q['changes']);normalized_changes(c,u,r,kind,changes);normalized_changes(c,author,r,kind,changes)
        v=bump(c,r,d['version'])
        if kind=='facts':apply_facts(c,r,q,changes,v,stamp)
        elif kind=='checklist':c.execute('INSERT INTO p8_checklists VALUES(?,?,?,?,?,?)',(r['id'],v,changes['template_version'],j(changes['items']),stamp,q['id']))
        elif kind=='party_link':
            old=link_validate(c,u,r,changes)
            if changes['action']=='link':c.execute('INSERT INTO p8_party_links(entry_id,party_id,relation_type,card_version,started,source,external_id,observed_at,evidence,request_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(r['id'],changes['party_id'],changes['relation_type'],v,stamp,changes['source'],changes['external_id'],changes['observed_at'],changes['evidence'],q['id']))
            else:c.execute('UPDATE p8_party_links SET ended=?,version=version+1,card_version=?,end_request_id=? WHERE id=?',(stamp,v,q['id'],old['id']))
        else:
            a,b=repeat_validate(c,u,r,changes['previous_id']);diff,_=co.save_fields(c,r,{'previous_contract':changes['previous_id']})
            if diff:r=co.change(c,r,u,reason,diff,editor=False)
            c.execute('INSERT INTO p8_repeats VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(entry_id) DO UPDATE SET previous_id=excluded.previous_id,version=excluded.version,current_procurement=excluded.current_procurement,previous_procurement=excluded.previous_procurement,source=excluded.source,external_id=excluded.external_id,observed_at=excluded.observed_at,evidence=excluded.evidence,confirmed_at=excluded.confirmed_at,request_id=excluded.request_id',(r['id'],changes['previous_id'],v,a,b,changes['source'],changes['external_id'],changes['observed_at'],changes['evidence'],stamp,q['id']))
    if c.execute("UPDATE p8_requests SET state=?,reviewer=?,review_reason=?,review_stamp=?,applied_version=? WHERE id=? AND state='pending'",(state,u['login'],reason,stamp,v,rid)).rowcount!=1:fail(409,'Предложение уже рассмотрено')
    return detail(c,u,r)

def checklist_row(r):
    items=json.loads(r['items']);counts={k:0 for k in CHECK_STATES}
    for value in items.values():counts[value['state']]+=1
    return {'version':r['version'],'template_version':r['template_version'],'items':items,'counts':counts,'stamp':r['stamp'],'request_id':r['request_id']}

def detail(c,u,r):
    a=facts_for(c,u,r['registry'],r['id'])
    if a is None:fail(404,'Карточка недоступна')
    links=[]
    for l in c.execute('SELECT * FROM p8_party_links WHERE entry_id=? ORDER BY id',(r['id'],)):
        p=party_raw(c,l['party_id'])
        if not party_access(c,u,p):continue
        links.append({k:l[k] for k in ('id','party_id','relation_type','version','card_version','started','ended','source','external_id','observed_at','evidence','request_id','end_request_id')}|{'party':party_projection(c,u,p)})
    checks=[checklist_row(x) for x in c.execute('SELECT * FROM p8_checklists WHERE entry_id=? ORDER BY version',(r['id'],))]
    requests=[]
    for q in c.execute('SELECT * FROM p8_requests WHERE entry_id=? ORDER BY id DESC',(r['id'],)):
        p=request_projection(c,u,r,q)
        if p is not None:requests.append(p)
    history=[dict(x)|{'value':json.loads(x['value'])} for x in c.execute('SELECT * FROM p8_fact_history WHERE entry_id=? ORDER BY version,field',(r['id'],))]
    return a|{'parties':[l for l in links if l['ended'] is None],'party_history':links,'requests':requests,'fact_history':history,'checklist':checks[-1] if checks else None,'checklist_history':checks,'capabilities':{'propose':can_propose(c,u,r),'review':can_propose(c,u,r) and co.may_approve(c,u,r)}}

def compare(c,u,r):
    a=facts_for(c,u,4,r['id']);original=comparison_values(a,True);current=comparison_values(a);previous=None
    if a['repeat']:
        b=facts_for(c,u,4,a['repeat']['previous_id'])
        if b:
            prev=comparison_values(b);previous={'id':b['id'],'title':b['title'],'current':prev,'difference':differences(current,prev),'relation':a['repeat']}
    return {'id':r['id'],'title':r['title'],'original':original,'current':current,'difference':differences(current,original),'previous':previous,'notes':['Разница рассчитана только по двум подтверждённым значениям одинаковой единицы; отсутствие сведений не равно нулю.']}

def queryval(q,name,default=''):
    x=q.get(name,default);return x[0] if isinstance(x,list) and x else x

def paging(q):
    limit=int(queryval(q,'limit',50));offset=int(queryval(q,'offset',0))
    if not 1<=limit<=200 or not 0<=offset<=1000000:raise ValueError('Границы страницы')
    return limit,offset

def list_cards(c,u,reg,q):
    limit,offset=paging(q);s=name_key(clean_text(queryval(q,'q'),'поиск'));o=queryval(q,'org');org_id=ident(int(o)) if o else None
    workflow=queryval(q,'workflow','all');regime=queryval(q,'regime','all');sort=queryval(q,'sort','id');order=queryval(q,'order','asc')
    enum(workflow,{'all','draft','submitted','returned','confirmed','archived'});enum(regime,{'all','44fz','223fz','mkd','other','unknown'});enum(sort,{'id','title','number','procurement_number'});enum(order,{'asc','desc'})
    # Ordered ID pages without data-dependent filters do not need fact
    # projections for every authorized record; count scoped rows first.
    fast=not s and workflow=='all' and regime=='all' and sort=='id'
    if fast:allowed,total=_scoped_page_ids(c,u,reg,org_id,offset,limit,order)
    else:allowed={r['id'] for r,d in _scoped_rows(c,u,reg,org_id)} if org_id else None
    rows=_facts_for_many(c,u,reg,allowed);result=[];customers={}
    for group in batches(a['id'] for a in rows):
        for p in c.execute(f"SELECT l.entry_id,p.id,p.title,p.inn FROM p8_party_links l JOIN p8_parties p ON p.id=l.party_id WHERE l.ended IS NULL AND l.relation_type='customer' AND p.state='confirmed' AND l.entry_id IN ({placeholders(group)}) ORDER BY l.id",group):customers[p['entry_id']]={'id':p['id'],'title':p['title'],'inn':p['inn']}
    for a in rows:
        d=a['core'];f=a['facts'];customer=customers.get(a['id']);rv=f['regime']['value'] if is_confirmed(f.get('regime')) else None
        if workflow!='all' and a['workflow']!=workflow or regime!='all' and (rv or 'unknown')!=regime:continue
        fields=[a['title'],d.get('number'),d.get('customer'),d.get('customer_inn'),d.get('address'),d.get('object_code'),d.get('external_id'),d.get('eis_id'),d.get('source')]+[f[k]['value'] for k in ('procurement_number','ikz') if is_confirmed(f.get(k))]
        if customer:fields.extend((customer['title'],customer['inn']))
        if s and not any(s in name_key(str(x)) for x in fields if x is not None):continue
        result.append({k:a[k] for k in ('id','title','version','base_version','workflow','quality','organization')}|{'number':d.get('number'),'customer':d.get('customer'),'typed_customer':customer,'address':d.get('address'),'regime':rv,'procurement_number':f['procurement_number']['value'] if is_confirmed(f.get('procurement_number')) else None,'ikz':f['ikz']['value'] if is_confirmed(f.get('ikz')) else None})
    if sort=='id':result.sort(key=lambda x:x['id'],reverse=order=='desc')
    else:
        known=[x for x in result if x.get(sort)];unknown=[x for x in result if not x.get(sort)];known.sort(key=lambda x:x['id']);known.sort(key=lambda x:name_key(str(x[sort])),reverse=order=='desc');result=known+sorted(unknown,key=lambda x:x['id'])
    return {'items':result if fast else result[offset:offset+limit],'total':total if fast else len(result),'offset':offset,'limit':limit,'sort':sort,'order':order}

def ours(path):return path==BASE or path.startswith(BASE+'/')

def route(path):
    m=re.fullmatch(BASE+r'/(contracts|objects|parties)(?:/([1-9][0-9]{0,17})(?:/(compare|propose|review|revise|requests/([1-9][0-9]{0,17})/review))?)?',path)
    if not m:return None
    typ,id,action,rid=m.groups();return typ,int(id) if id else None,action,int(rid) if rid else None

def get(c,u,path,q):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    typ,id,action,rid=rt
    c.execute('SAVEPOINT p8_get')
    try:
        u=business_actor(c,u)
        if typ=='parties':
            if action is not None:fail(404,'Не найдено')
            if id is not None:return 200,party_get(c,u,id)
            limit,offset=paging(q);return 200,_party_list(c,u,name_key(clean_text(queryval(q,'q'),'поиск')),limit,offset)
        reg=REG[typ]
        if id is None:return 200,list_cards(c,u,reg,q)
        r=card(c,u,id,reg)
        if action=='compare' and reg==4:return 200,compare(c,u,r)
        if action is None:return 200,detail(c,u,r)
        fail(404,'Не найдено')
    except Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError,InvalidOperation):return 400,{'error':'Некорректный запрос'}
    finally:c.execute('RELEASE p8_get')

def post(c,u,path,d):
    rt=route(path)
    if not rt:return (404,{'error':'Не найдено'}) if ours(path) else None
    typ,id,action,rid=rt;c.execute('SAVEPOINT p8_change')
    try:
        u=business_actor(c,u)
        if typ=='parties':
            if id is None and action is None:result=party_create(c,u,d);status=201
            elif id and action=='review':result=party_review(c,u,id,d);status=200
            elif id and action=='propose':result=party_propose(c,u,id,d);status=201
            elif id and action=='revise':result=party_revision(c,u,id,d);status=200
            elif id and rid and action.startswith('requests/'):result=party_review_change(c,u,id,rid,d);status=200
            else:fail(404,'Не найдено')
        else:
            if id is None:fail(404,'Не найдено')
            r=card(c,u,id,REG[typ]);status=200
            if action=='propose':result=propose(c,u,r,d);status=201
            elif rid and action.startswith('requests/'):result=review(c,u,r,rid,d)
            else:fail(404,'Не найдено')
        event(c,u,id,action or 'create','ok');c.execute('RELEASE p8_change');return status,result
    except (Reject,ValueError,TypeError,OverflowError,InvalidOperation,sqlite3.IntegrityError) as e:
        c.execute('ROLLBACK TO p8_change');c.execute('RELEASE p8_change');status=e.status if isinstance(e,Reject) else 409 if isinstance(e,sqlite3.IntegrityError) else 400
        return status,{'error':e.message if isinstance(e,Reject) else str(e) if isinstance(e,ValueError) else 'Некорректные данные или конфликт ключа'}
