"""Портфель КАУ: отдельный реестр сторон, их реквизитов и типизированных связей.

Устойчивый ключ источника неизменен, кандидат по имени — только подсказка,
подтверждение и изменение проходят отдельное независимое полномочие.
"""
import json,re
import contracts as co,organization as org
from organization import fail,now,j
from portfolio8_model import (
    PARTY_TYPES, LINK_TYPES, SINGLE, source_key, name_key,
    batches, placeholders
)
from portfolio8_rules import (
    exact, ident, text, enum
)
from portfolio8_scope import (
    permitted, card, can_propose, can_review, _scoped_rows
)

def party_raw(c,id):return c.execute('SELECT * FROM p8_parties WHERE id=?',(id,)).fetchone()

def party_access(c,u,p,anchored=False):
    if not p:return False
    if permitted(c,u,co.raw(c,p['entry_id'],p['registry'])):return True
    if anchored or p['state']!='confirmed':return False
    for a in c.execute('SELECT l.entry_id,e.registry FROM p8_party_links l JOIN entries e ON e.id=l.entry_id WHERE l.party_id=? AND l.ended IS NULL',(p['id'],)):
        if permitted(c,u,co.raw(c,a['entry_id'],a['registry'])):return True
    return False

def party_projection(c,u,p,full=None):
    full=party_access(c,u,p,True) if full is None else full
    d={k:p[k] for k in ('id','title','kind','inn','registry_number','state','version','verified_at')}
    if full:d.update({k:p[k] for k in ('entry_id','source','external_id','reason','evidence','actor','created_at','reviewer','review_reason')})
    d['can_review']=bool(full and p['state']=='pending' and can_review(c,u,co.raw(c,p['entry_id'],p['registry']),p['actor']))
    return d

def party_get(c,u,id):
    p=party_raw(c,id)
    if not party_access(c,u,p):fail(404,'Сторона недоступна')
    out=party_projection(c,u,p)
    if party_access(c,u,p,True):
        r=card(c,u,p['entry_id'],p['registry']);out['history']=[dict(x)|{'changes':json.loads(x['changes'])} for x in c.execute('SELECT * FROM p8_party_events WHERE party_id=? ORDER BY version',(id,))]
        out['requests']=[party_request(c,u,p,r,x) for x in c.execute('SELECT * FROM p8_party_requests WHERE party_id=? ORDER BY id DESC',(id,))]
        out['can_propose']=bool(p['state']=='confirmed' and can_propose(c,u,r));out['can_revise']=bool(p['state']=='returned' and can_propose(c,u,r) and p['actor']==u['login'])
        candidates=_party_list(c,u,p['name_key'],200,0)['items'];out['name_candidates']=[{k:x[k] for k in ('id','title','inn','state')} for x in candidates if x['id']!=id and name_key(x['title'])==p['name_key']][:20]
    return out

def party_create(c,u,d):
    required={'entry_id','title','inn','source','external_id','reason','evidence'}
    if not isinstance(d,dict) or not required<=set(d) or set(d)-required-{'kind','registry_number'}:raise ValueError('Поля стороны')
    r=card(c,u,ident(d['entry_id']))
    if not can_propose(c,u,r):fail(403,'Создание стороны недоступно')
    kind=enum(d.get('kind','organization'),PARTY_TYPES);title=text(d['title'],'наименование');inn=d['inn'];rn=d.get('registry_number')
    if inn is not None:
        inn=text(inn,'ИНН',12)
        if not re.fullmatch(r'[0-9]{10}|[0-9]{12}',inn):raise ValueError('ИНН: 10 или 12 цифр')
    if kind=='organization' and not inn:raise ValueError('ИНН организации обязателен')
    if rn is not None:rn=text(rn,'реестровый номер',200)
    if kind in {'specialist','laboratory'} and not rn:raise ValueError('Реестровый номер обязателен')
    source=text(d['source'],'источник');ext=text(d['external_id'],'устойчивый ключ',200);reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000)
    if c.execute('SELECT 1 FROM p8_parties WHERE source_key=? AND external_id=?',(source_key(source),ext)).fetchone():fail(409,'Такой ключ источника уже существует; необходима сверка')
    pid=c.execute('INSERT INTO p8_parties(entry_id,registry,title,name_key,kind,inn,registry_number,source,source_key,external_id,reason,evidence,actor,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(r['id'],r['registry'],title,name_key(title),kind,inn,rn,source,source_key(source),ext,reason,evidence,u['login'],now())).lastrowid
    initial={'title':title,'kind':kind,'inn':inn,'registry_number':rn,'source':source,'external_id':ext,'evidence':evidence,'reason':reason};c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,1,?,?,?,?,?)',(pid,u['login'],now(),'create',reason,j({k:{'old':None,'new':x} for k,x in initial.items()})));return party_get(c,u,pid)

def party_review(c,u,id,d):
    exact(d,{'version','action','reason'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry']);reason=text(d['reason'],'основание',2000);action=enum(d['action'],{'confirm','return','reject'})
    if not can_review(c,u,r,p['actor']):fail(403,'Нет независимого полномочия')
    if type(d['version']) is not int or d['version']!=p['version'] or p['state']!='pending':fail(409,'Устаревшая сторона')
    author={'login':p['actor'],'role':'kau'}
    if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
    state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action];stamp=now()
    if c.execute('UPDATE p8_parties SET state=?,version=version+1,reviewer=?,review_reason=?,verified_at=? WHERE id=? AND version=?',(state,u['login'],reason,stamp if action=='confirm' else None,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
    c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason) VALUES(?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,action,reason));return party_get(c,u,id)

def party_changes(p,d):
    if not isinstance(d,dict) or not d or set(d)-{'title','inn','registry_number'}:raise ValueError('Допустимы только название и реквизиты; устойчивый ключ не заменяется')
    changes={}
    if 'title' in d:changes['title']=text(d['title'],'наименование')
    if 'inn' in d:
        v=d['inn'];v=text(v,'ИНН',12) if v is not None else None
        if p['kind']=='organization' and not v or v is not None and not re.fullmatch(r'[0-9]{10}|[0-9]{12}',v):raise ValueError('ИНН: 10 или 12 цифр')
        changes['inn']=v
    if 'registry_number' in d:
        v=text(d['registry_number'],'реестровый номер',200) if d['registry_number'] is not None else None
        if p['kind'] in {'specialist','laboratory'} and not v:raise ValueError('Реестровый номер обязателен')
        changes['registry_number']=v
    return {k:v for k,v in changes.items() if p[k]!=v}

def party_request(c,u,p,r,q):
    return {k:q[k] for k in ('id','version','reason','evidence','actor','stamp','state','reviewer','review_reason','review_stamp')}|{'changes':json.loads(q['changes']),'can_review':q['state']=='pending' and p['version']==q['version'] and can_review(c,u,r,q['actor'])}

def party_propose(c,u,id,d):
    exact(d,{'version','changes','reason','evidence'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry'])
    if not can_propose(c,u,r) or p['state']!='confirmed':fail(403,'Изменения стороны недоступны')
    if type(d['version']) is not int or d['version']!=p['version']:fail(409,'Устаревшая версия стороны')
    changes=party_changes(p,d['changes']);reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000)
    if not changes:raise ValueError('Нет изменений')
    rid=c.execute('INSERT INTO p8_party_requests(party_id,version,changes,reason,evidence,actor,stamp) VALUES(?,?,?,?,?,?,?)',(id,p['version'],j(changes),reason,evidence,u['login'],now())).lastrowid
    return party_request(c,u,p,r,c.execute('SELECT * FROM p8_party_requests WHERE id=?',(rid,)).fetchone())

def party_revision(c,u,id,d):
    exact(d,{'version','changes','reason','evidence'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry'])
    if not can_propose(c,u,r) or p['state']!='returned' or p['actor']!=u['login']:fail(403,'Доработка стороны недоступна')
    if type(d['version']) is not int or d['version']!=p['version']:fail(409,'Устаревшая версия стороны')
    changes=party_changes(p,d['changes']) if d['changes']!={} else {};reason=text(d['reason'],'основание',2000);evidence=text(d['evidence'],'доказательство',2000);stamp=now()
    v=dict(p)|changes
    if c.execute("UPDATE p8_parties SET title=?,name_key=?,inn=?,registry_number=?,reason=?,evidence=?,state='pending',version=version+1,reviewer=NULL,review_reason=NULL WHERE id=? AND version=?",(v['title'],name_key(v['title']),v['inn'],v['registry_number'],reason,evidence,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
    c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,'revise',reason,j({k:{'old':p[k],'new':x} for k,x in (changes|{'evidence':evidence,'reason':reason}).items()})));return party_get(c,u,id)

def party_review_change(c,u,id,rid,d):
    exact(d,{'version','action','reason'});p=party_raw(c,id)
    if not party_access(c,u,p,True):fail(404,'Сторона недоступна')
    r=card(c,u,p['entry_id'],p['registry']);q=c.execute('SELECT * FROM p8_party_requests WHERE id=? AND party_id=?',(rid,id)).fetchone()
    if not q:fail(404,'Предложение недоступно')
    if not can_review(c,u,r,q['actor']):fail(403,'Нет независимого полномочия')
    if type(d['version']) is not int or d['version']!=p['version'] or q['state']!='pending' or p['state']!='confirmed':fail(409,'Устаревшая версия')
    action=enum(d['action'],{'confirm','return','reject'});reason=text(d['reason'],'основание',2000);stamp=now();state={'confirm':'confirmed','return':'returned','reject':'rejected'}[action]
    if action=='confirm':
        if q['version']!=p['version']:fail(409,'Предложение устарело')
        author={'login':q['actor'],'role':'kau'}
        if not org.policy().has_role(c,author) or not can_propose(c,author,r):fail(403,'Полномочие автора истекло')
        changes=party_changes(p,json.loads(q['changes']));v=dict(p)|changes
        if not changes:fail(409,'Изменения уже применены')
        if c.execute('UPDATE p8_parties SET title=?,name_key=?,inn=?,registry_number=?,evidence=?,reason=?,version=version+1,reviewer=?,review_reason=?,verified_at=? WHERE id=? AND version=?',(v['title'],name_key(v['title']),v['inn'],v['registry_number'],q['evidence'],q['reason'],u['login'],reason,stamp,id,p['version'])).rowcount!=1:fail(409,'Устаревшая версия')
        c.execute('INSERT INTO p8_party_events(party_id,version,actor,stamp,action,reason,changes) VALUES(?,?,?,?,?,?,?)',(id,p['version']+1,u['login'],stamp,'confirm_change',reason,j({k:{'old':p[k],'new':x} for k,x in (changes|{'evidence':q['evidence'],'reason':q['reason']}).items()})))
    if c.execute("UPDATE p8_party_requests SET state=?,reviewer=?,review_reason=?,review_stamp=? WHERE id=? AND state='pending'",(state,u['login'],reason,stamp,rid)).rowcount!=1:fail(409,'Предложение устарело')
    return party_get(c,u,id)

def _party_list(c,u,q,limit,offset):
    # Batch authorization on source cards and active links. Do not query each party's anchor separately.
    full={r['id']:r for reg in (4,5) for r,_ in _scoped_rows(c,u,reg)};via=set()
    for group in batches(full):
        via.update(r['party_id'] for r in c.execute(f'SELECT DISTINCT party_id FROM p8_party_links WHERE ended IS NULL AND entry_id IN ({placeholders(group)})',group))
    result=[]
    for p in c.execute('SELECT * FROM p8_parties ORDER BY name_key,id'):
        owned=p['entry_id'] in full
        if not owned and (p['state']!='confirmed' or p['id'] not in via):continue
        fields=[p['title'],p['inn'],p['registry_number']]+([p['source'],p['external_id']] if owned else [])
        if q and not any(q in name_key(str(x)) for x in fields if x is not None):continue
        d={k:p[k] for k in ('id','title','kind','inn','registry_number','state','version','verified_at')}
        if owned:d.update({k:p[k] for k in ('entry_id','source','external_id')})
        result.append(d)
    return {'items':result[offset:offset+limit],'total':len(result),'limit':limit,'offset':offset}

def link_validate(c,u,r,changes):
    relation=enum(changes['relation_type'],LINK_TYPES[r['registry']]);action=enum(changes['action'],{'link','unlink'});pid=ident(changes['party_id']);p=party_raw(c,pid)
    if not party_access(c,u,p):fail(404,'Сторона недоступна')
    if p['state']!='confirmed':fail(409,'Сторона не подтверждена')
    if relation=='nrs' and p['kind']!='specialist' or relation=='laboratory' and p['kind']!='laboratory' or relation not in {'nrs','laboratory'} and p['kind']!='organization':raise ValueError('Тип стороны не соответствует связи')
    old=c.execute('SELECT * FROM p8_party_links WHERE entry_id=? AND party_id=? AND relation_type=? AND ended IS NULL',(r['id'],pid,relation)).fetchone()
    if action=='link':
        if old or relation in SINGLE and c.execute('SELECT 1 FROM p8_party_links WHERE entry_id=? AND relation_type=? AND ended IS NULL',(r['id'],relation)).fetchone():fail(409,'Активная связь уже существует')
    elif not old:fail(409,'Активная связь отсутствует')
    return old
