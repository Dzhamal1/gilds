"""Part8 synthetic risks. Observations are evidence, never automatic sanctions."""
import base64
import binascii
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
from decimal import Decimal, InvalidOperation

import access, app, contracts, documents6, organization as org, tasks6

BASE='/api/risks8'
FUNCS={'monitor','lead','chief'}
KINDS={'deadline','price_change_pct','repeat_procurement','stage_gap','obligation_limit',
       'claims','lawsuits','rnp','bankruptcy','advance','kf_threat'}
STATES={'signal','verified','assessed','confirmed','not_confirmed','needs_evidence','reassessed','close_pending','closed'}
PRIORITIES={'low','medium','high','critical'}
OUTCOMES={'confirmed','not_confirmed','needs_evidence'}
TERMINAL={'исполнен','исполнено','расторгнут','расторгнуто','завершен','завершён','завершено','прекращен','прекращён','прекращено','отменен','отменён','отменено','completed','terminated','cancelled','canceled'}
MAX_FILE=256*1024

def fail(status,message):raise org.Reject(status,message)
def enabled():return os.environ.get('GUILD_PART08')=='1' and org.part4()
def j(v):return access.j(v)
def now():return access.now()
def today():return dt.datetime.now(dt.timezone.utc).date()
def text(v,field='значение',length=500):return access.text(v,field,length)
def ident(v):return access.ident(v)
def exact(d,fields):access.exact(d,fields)
def date(v):return tasks6.date(v)
def digest(v):return hashlib.sha256(j(v).encode('utf-8')).hexdigest()
def decimal(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{1,15}(?:\.\d{1,6})?',v):raise ValueError('Некорректное число')
    x=Decimal(v)
    return x
def canonical_decimal(v):
    x=decimal(v)
    return format(x.normalize(),'f') if x else '0'
def value_date(v):
    try:return dt.date.fromisoformat(date(v))
    except (ValueError,TypeError):return None
def object_row(c,id):
    return contracts.raw(c,id,4)

def ensure(c):
    for sql in (
      """CREATE TABLE IF NOT EXISTS risk_rules8(id INTEGER PRIMARY KEY, key TEXT NOT NULL, kind TEXT NOT NULL, version INTEGER NOT NULL, threshold TEXT NOT NULL, state TEXT NOT NULL, proposer TEXT NOT NULL, approver TEXT, reason TEXT NOT NULL, created TEXT NOT NULL, approved_at TEXT, approval_reason TEXT, UNIQUE(key,version))""",
      "CREATE UNIQUE INDEX IF NOT EXISTS risk_rules8_current ON risk_rules8(key) WHERE state='active'",
      "CREATE UNIQUE INDEX IF NOT EXISTS risk_rules8_pending ON risk_rules8(key) WHERE state='proposed'",
      """CREATE TABLE IF NOT EXISTS risk_assignments8(id INTEGER PRIMARY KEY,contract_id INTEGER NOT NULL REFERENCES entries(id),organization INTEGER NOT NULL REFERENCES entries(id),function TEXT NOT NULL,login TEXT NOT NULL REFERENCES accounts(login),starts_at TEXT NOT NULL,expires_at TEXT NOT NULL,reason TEXT NOT NULL,issuer TEXT NOT NULL,created TEXT NOT NULL,revoked_at TEXT,revoked_by TEXT,revoke_reason TEXT)""",
      "CREATE INDEX IF NOT EXISTS risk_assignments8_contract ON risk_assignments8(contract_id,login,starts_at,expires_at)",
      """CREATE TABLE IF NOT EXISTS risk_cases8(id INTEGER PRIMARY KEY,contract_id INTEGER NOT NULL REFERENCES entries(id),organization INTEGER NOT NULL REFERENCES entries(id),rule_key TEXT NOT NULL,state TEXT NOT NULL,version INTEGER NOT NULL,previous_id INTEGER REFERENCES risk_cases8(id),created TEXT NOT NULL,updated TEXT NOT NULL,priority TEXT,outcome TEXT,summary TEXT,assessor TEXT,verifier TEXT,approver TEXT,close_proposer TEXT,close_evidence TEXT)""",
      "CREATE UNIQUE INDEX IF NOT EXISTS risk_cases8_active ON risk_cases8(contract_id,organization,rule_key) WHERE state!='closed'",
      "CREATE INDEX IF NOT EXISTS risk_cases8_scope ON risk_cases8(organization,contract_id,id)",
      """CREATE TABLE IF NOT EXISTS risk_observations8(id INTEGER PRIMARY KEY,contract_id INTEGER NOT NULL REFERENCES entries(id),organization INTEGER NOT NULL REFERENCES entries(id),rule_id INTEGER NOT NULL REFERENCES risk_rules8(id),rule_key TEXT NOT NULL,rule_version INTEGER NOT NULL,contract_version INTEGER NOT NULL,classification TEXT NOT NULL,fingerprint TEXT NOT NULL,fact TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,case_id INTEGER REFERENCES risk_cases8(id),UNIQUE(rule_id,contract_id,organization,fingerprint))""",
      "CREATE INDEX IF NOT EXISTS risk_observations8_case ON risk_observations8(case_id,id)",
      "CREATE INDEX IF NOT EXISTS risk_observations8_scope ON risk_observations8(organization,contract_id,id)",
      """CREATE TABLE IF NOT EXISTS risk_history8(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES risk_cases8(id),version INTEGER NOT NULL,action TEXT NOT NULL,state TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,reason TEXT NOT NULL,details TEXT NOT NULL,UNIQUE(case_id,version))""",
      """CREATE TABLE IF NOT EXISTS risk_evidence8(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES risk_cases8(id),source TEXT NOT NULL,reference TEXT NOT NULL,description TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,name TEXT,mime TEXT,sha256 TEXT,content BLOB)""",
      "CREATE INDEX IF NOT EXISTS risk_evidence8_case ON risk_evidence8(case_id,id)",
      """CREATE TABLE IF NOT EXISTS risk_task_links8(case_id INTEGER NOT NULL REFERENCES risk_cases8(id),task_id INTEGER NOT NULL REFERENCES business_tasks6(id),actor TEXT NOT NULL,stamp TEXT NOT NULL,PRIMARY KEY(case_id,task_id))""",
      """CREATE TABLE IF NOT EXISTS risk_handoffs8(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES risk_cases8(id),kind TEXT NOT NULL,target TEXT NOT NULL,responsible TEXT,evidence_ids TEXT NOT NULL,deadline TEXT NOT NULL,actor TEXT NOT NULL,stamp TEXT NOT NULL,state TEXT NOT NULL,sent_at TEXT,case_version INTEGER NOT NULL DEFAULT 1,task_id INTEGER REFERENCES business_tasks6(id))""",
      "CREATE INDEX IF NOT EXISTS risk_handoffs8_case ON risk_handoffs8(case_id,id)",
      """CREATE TABLE IF NOT EXISTS risk_publications8(id INTEGER PRIMARY KEY,case_id INTEGER NOT NULL REFERENCES risk_cases8(id),organization INTEGER NOT NULL REFERENCES entries(id),contract_id INTEGER NOT NULL REFERENCES entries(id),revision INTEGER NOT NULL,state TEXT NOT NULL,result TEXT NOT NULL,instructions TEXT NOT NULL,deadline TEXT NOT NULL,materials TEXT NOT NULL,author TEXT NOT NULL,reviewer TEXT,created TEXT NOT NULL,published_at TEXT,case_version INTEGER,UNIQUE(case_id,revision))""",
      "CREATE UNIQUE INDEX IF NOT EXISTS risk_publications8_pending ON risk_publications8(case_id) WHERE state='proposed'",
      "CREATE INDEX IF NOT EXISTS risk_publications8_scope ON risk_publications8(organization,state,id)"
    ):c.execute(sql)
    existing={r['name'] for r in c.execute('PRAGMA table_info(risk_handoffs8)')}
    if 'case_version' not in existing:c.execute('ALTER TABLE risk_handoffs8 ADD COLUMN case_version INTEGER NOT NULL DEFAULT 1')
    if 'task_id' not in existing:c.execute('ALTER TABLE risk_handoffs8 ADD COLUMN task_id INTEGER REFERENCES business_tasks6(id)')
    publications={r['name'] for r in c.execute('PRAGMA table_info(risk_publications8)')}
    if 'case_version' not in publications:c.execute('ALTER TABLE risk_publications8 ADD COLUMN case_version INTEGER')
    # A proposal from the previous schema has no reliable case-version
    # binding, so it must be recreated and independently approved.
    c.execute("UPDATE risk_publications8 SET state='returned' WHERE state='proposed' AND case_version IS NULL")

def init():
    with app.connect() as c:ensure(c)

class Scope:
    """A read snapshot, not an independent privilege grant."""
    def __init__(self,c,u):
        self.c=c;self.u=u;self.role=u['role'];self.policy=access.ReadScope(c,u)
        t=now()
        self.assignments={(r['contract_id'],r['organization']):r['function'] for r in c.execute(
            """SELECT a.* FROM risk_assignments8 a JOIN co_meta m ON m.entry_id=a.contract_id AND m.organization=a.organization WHERE a.login=? AND a.revoked_at IS NULL
               AND a.starts_at<=? AND a.expires_at>? ORDER BY a.id""",(u['login'],t,t))} if self.role=='kau' else {}
    def own(self,id,owner):
        return owner is not None and self.policy.covers_organization(owner) and self.policy.covers_key(4,id,owner)
    def function(self,id,owner):
        return self.assignments.get((id,owner)) if self.role=='kau' and self.own(id,owner) else None
    def internal(self,row):
        if self.role=='president':return True
        return row['organization']==row['current_organization'] and bool(self.function(row['contract_id'],row['organization']))
    def published(self,row):
        return self.role=='member' and row['organization']==row['current_organization'] and self.policy.covers_key(4,row['contract_id'],row['organization'])

def base_row(c,id):
    return c.execute("""SELECT r.*,m.organization AS current_organization FROM risk_cases8 r
                      JOIN co_meta m ON m.entry_id=r.contract_id WHERE r.id=?""",(id,)).fetchone()
def case_row(c,u,id,scope=None):
    r=base_row(c,id);scope=scope or Scope(c,u)
    if not r or not scope.internal(r):fail(404,'Дело недоступно')
    return r
def need_function(scope,r,fn):
    if r['organization']!=r['current_organization'] or scope.function(r['contract_id'],r['organization'])!=fn:fail(403,'Нет действующего назначения для действия')
def own_contract(c,u,id,scope=None):
    r=object_row(c,id);scope=scope or Scope(c,u)
    if not r or not scope.own(id,r['organization']):fail(404,'Договор недоступен')
    return r
def rule_view(r):return dict(r)
def rule_post(c,u,d):
    action=d.get('action')
    if action=='propose':
        exact(d,{'action','key','kind','threshold','reason'})
        if u['role']=='kau':
            scope=Scope(c,u)
            if not any(fn=='chief' and scope.function(id,owner)=='chief' for (id,owner),fn in scope.assignments.items()):fail(403,'Нет полномочий правила')
        elif u['role']!='president':fail(403,'Нет полномочий правила')
        key=text(d['key'],'ключ',64);kind=d['kind'];threshold=canonical_decimal(d['threshold']);reason=text(d['reason'],'основание',2000)
        if not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}',key) or kind not in KINDS:raise ValueError('Некорректное правило')
        n=decimal(threshold)
        if kind=='deadline' and (n!=n.to_integral_value() or n>365) or kind=='stage_gap' and n!=n.to_integral_value():raise ValueError('Порог в целых днях')
        if kind in {'repeat_procurement','claims','lawsuits','rnp','bankruptcy','kf_threat'} and n!=1:raise ValueError('Булев признак: порог 1')
        previous=c.execute('SELECT kind,MAX(version) version FROM risk_rules8 WHERE key=?',(key,)).fetchone()
        if previous['version'] is not None and previous['kind']!=kind:fail(409,'Тип существующего правила неизменен')
        v=(previous['version'] or 0)+1
        rid=c.execute("""INSERT INTO risk_rules8(key,kind,version,threshold,state,proposer,reason,created)
                         VALUES(?,?,?,?,'proposed',?,?,?)""",(key,kind,v,threshold,u['login'],reason,now())).lastrowid
        return 201,rule_view(c.execute('SELECT * FROM risk_rules8 WHERE id=?',(rid,)).fetchone())
    if action=='approve':
        exact(d,{'action','id','version','reason'})
        if u['role']!='president':fail(403,'Нет полномочий утверждения')
        r=c.execute('SELECT * FROM risk_rules8 WHERE id=?',(ident(d['id']),)).fetchone()
        if not r:fail(404,'Правило недоступно')
        if r['proposer']==u['login']:fail(403,'Нужно независимое утверждение')
        if r['state']!='proposed' or type(d['version']) is not int or r['version']!=d['version']:fail(409,'Версия правила изменилась')
        reason=text(d['reason'],'основание',2000)
        c.execute("UPDATE risk_rules8 SET state='superseded' WHERE key=? AND state='active'",(r['key'],))
        if c.execute("UPDATE risk_rules8 SET state='active',approver=?,approved_at=?,approval_reason=? WHERE id=? AND state='proposed'",(u['login'],now(),reason,r['id'])).rowcount!=1:fail(409,'Версия правила изменилась')
        return 200,rule_view(c.execute('SELECT * FROM risk_rules8 WHERE id=?',(r['id'],)).fetchone())
    if action=='return':
        exact(d,{'action','id','version','reason'})
        if u['role']!='president':fail(403,'Нет полномочий')
        r=c.execute('SELECT * FROM risk_rules8 WHERE id=?',(ident(d['id']),)).fetchone()
        if not r:fail(404,'Правило недоступно')
        if r['proposer']==u['login']:fail(403,'Нужно независимое решение')
        if r['state']!='proposed' or r['version']!=d['version']:fail(409,'Версия правила изменилась')
        c.execute("UPDATE risk_rules8 SET state='returned',approver=?,approved_at=?,approval_reason=? WHERE id=?",(u['login'],now(),text(d['reason'],'основание',2000),r['id']))
        return 200,rule_view(c.execute('SELECT * FROM risk_rules8 WHERE id=?',(r['id'],)).fetchone())
    raise ValueError('Действие')

def assignment_post(c,u,d):
    if u['role']!='president':fail(403,'Нет полномочий назначать функции')
    action=d.get('action')
    if action=='grant':
        exact(d,{'action','contract_id','function','login','starts_at','expires_at','reason'})
        rid=ident(d['contract_id']);r=own_contract(c,u,rid)
        fn=d['function'];login=text(d['login'],'логин',160)
        if fn not in FUNCS:raise ValueError('Функция')
        recipient={'login':login,'role':'kau'};scope=Scope(c,recipient)
        if not access.has_role(c,recipient) or not scope.own(rid,r['organization']):fail(403,'У сотрудника нет действующей области договора')
        start=access.stamp(d['starts_at']);end=access.stamp(d['expires_at']);reason=text(d['reason'],'основание',2000)
        if end<=start or end<=now():raise ValueError('Некорректный период')
        if c.execute("""SELECT 1 FROM risk_assignments8 WHERE contract_id=? AND organization=? AND revoked_at IS NULL
                     AND starts_at<? AND expires_at>? AND (function=? OR login=?)""",(rid,r['organization'],end,start,fn,login)).fetchone():fail(409,'Функции должны быть независимы, периоды не пересекаются')
        aid=c.execute("""INSERT INTO risk_assignments8(contract_id,organization,function,login,starts_at,expires_at,reason,issuer,created)
                         VALUES(?,?,?,?,?,?,?,?,?)""",(rid,r['organization'],fn,login,start,end,reason,u['login'],now())).lastrowid
        return 201,dict(c.execute('SELECT * FROM risk_assignments8 WHERE id=?',(aid,)).fetchone())
    if action=='revoke':
        exact(d,{'action','id','reason'});aid=ident(d['id']);reason=text(d['reason'],'основание',2000)
        if c.execute("UPDATE risk_assignments8 SET revoked_at=?,revoked_by=?,revoke_reason=? WHERE id=? AND revoked_at IS NULL",(now(),u['login'],reason,aid)).rowcount!=1:fail(404,'Назначение недоступно')
        return 200,dict(c.execute('SELECT * FROM risk_assignments8 WHERE id=?',(aid,)).fetchone())
    raise ValueError('Действие')

def trusted_portfolio(c,u,r):
    try:import portfolio8
    except ImportError:return None
    getter=getattr(portfolio8,'facts_for',None)
    return getter(c,u,4,r['id']) if getter else None

def verified_fact(f):
    return (isinstance(f,dict) and f.get('quality')=='confirmed' and f.get('source') and
            f.get('external_id') and f.get('evidence') and type(f.get('version')) is int and f.get('confirmed_at'))

def classify(c,u,r,rule):
    """Only proof-backed contract or independently confirmed typed portfolio facts."""
    kind=rule['kind'];threshold=decimal(rule['threshold'])
    if r['workflow']!='confirmed' or r['quality']!='подтверждено':
        return 'reconcile',{'kind':kind,'reason':'Нет подтверждённой карточки договора'}
    raw=contracts.data(r);fact={'kind':kind,'source':raw.get('source'),'external_id':raw.get('external_id') or raw.get('number')}
    if not fact['source'] or not fact['external_id']:return 'reconcile',{'kind':kind,'reason':'Не указан стабильный источник'}
    if kind=='deadline':
        due=value_date(raw.get('end'));status=raw.get('execution_status')
        if due is None or not isinstance(status,str) or not status.strip() or status.strip().casefold() in {'неизвестно','не указано','нет сведений','отсутствует','unknown'}:return 'reconcile',{'kind':kind,'reason':'Нет подтверждённых срока и состояния'}
        terminal=status.strip().casefold() in TERMINAL
        days=(due-today()).days
        band='terminal' if terminal else 'overdue' if days<0 else 'approaching' if days<=threshold else 'later'
        return ('signal' if band in {'approaching','overdue'} else 'below'),fact|{'end':due.isoformat(),'status':status,'band':band,'note':'Календарный срок сам по себе не доказывает нарушения'}
    if kind=='price_change_pct':
        original=json.loads(r['original']).get('price');current=raw.get('price')
        try:a=decimal(str(original));b=decimal(str(current))
        except (ValueError,InvalidOperation):return 'reconcile',{'kind':kind,'reason':'Нет подтверждённых исходной и текущей цены'}
        # Part3 original stores no currency; any recorded currency mutation
        # makes original/current comparison unsafe without explicit source.
        currency_changed=c.execute("SELECT 1 FROM co_history WHERE entry_id=? AND version>1 AND CASE WHEN json_valid(changes) THEN json_type(changes,'$.currency')='object' ELSE 1 END LIMIT 1",(r['id'],)).fetchone()
        if a<=0 or not raw.get('currency') or currency_changed:return 'reconcile',{'kind':kind,'reason':'Нет сопоставимой исходной базы'}
        delta=abs(b-a)*100/a
        return ('signal' if a!=b and delta>=threshold else 'below'),fact|{'original':canonical_decimal(str(original)),'current':canonical_decimal(str(current)),'currency':raw['currency'],'absolute_percent':format(delta,'f')}
    if kind=='advance':
        try:a=decimal(str(raw.get('advance')))
        except (ValueError,InvalidOperation):return 'reconcile',{'kind':kind,'reason':'Нет подтверждённой суммы аванса'}
        if raw.get('currency')!='RUB':return 'reconcile',{'kind':kind,'reason':'Правило аванса применимо только к подтверждённым суммам в RUB'}
        return ('signal' if a>0 and a>=threshold else 'below'),fact|{'advance':format(a,'f'),'currency':raw['currency']}
    p=trusted_portfolio(c,u,r)
    if not isinstance(p,dict):return 'reconcile',{'kind':kind,'reason':'Нет проверенных дополнительных сведений'}
    fields=p.get('facts') or {}
    if kind=='repeat_procurement':
        repeat=p.get('repeat')
        if not verified_fact(repeat) or not repeat.get('previous_id'):return 'reconcile',{'kind':kind,'reason':'Не подтверждена связь повторной закупки'}
        other=object_row(c,repeat['previous_id'])
        if not other or other['organization']!=r['organization'] or not Scope(c,u).own(other['id'],other['organization']):return 'reconcile',{'kind':kind,'reason':'Нет сопоставимой подтверждённой связи'}
        return 'signal',fact|{'repeat':{'previous_id':other['id'],'proof':repeat}}
    if kind=='obligation_limit':
        a,b=fields.get('obligations'),fields.get('limit')
        if not verified_fact(a) or not verified_fact(b):return 'reconcile',{'kind':kind,'reason':'Нет подтверждённых обязательств и лимита'}
        try:av,bv=decimal(a['value']),decimal(b['value'])
        except (ValueError,InvalidOperation,KeyError):return 'reconcile',{'kind':kind,'reason':'Несопоставимые обязательства и лимит'}
        # Compare only if both explicitly express the same unit/currency.
        unit=raw.get('currency')
        if unit!='RUB':return 'reconcile',{'kind':kind,'reason':'Не подтверждена общая единица расчёта'}
        return ('signal' if av>bv and av-bv>=threshold else 'below'),fact|{'obligations':a,'limit':b,'difference':format(av-bv,'f')}
    if kind=='stage_gap':
        f=fields.get('stages')
        if not verified_fact(f) or not isinstance(f.get('value'),list):return 'reconcile',{'kind':kind,'reason':'Нет подтверждённых этапов'}
        stages=f['value'];intervals=[]
        for stage in stages:
            if not isinstance(stage,dict):return 'reconcile',{'kind':kind,'reason':'Несопоставимые этапы'}
            a,b=value_date(stage.get('start')),value_date(stage.get('end'))
            if a is None or b is None or a>b:return 'reconcile',{'kind':kind,'reason':'Не подтверждены даты этапа'}
            intervals.append((a,b))
        if len(intervals)<2:return 'reconcile',{'kind':kind,'reason':'Мало подтверждённых этапов'}
        intervals.sort();maxgap=0;covered=intervals[0][1]
        for a,b in intervals[1:]:
            maxgap=max(maxgap,(a-covered).days-1)
            covered=max(covered,b)
        return ('signal' if maxgap>0 and maxgap>=threshold else 'below'),fact|{'stages':f,'gap_days':maxgap,'note':'Разрыв между подтверждёнными этапами сам по себе не доказывает нарушения'}
    f=fields.get(kind)
    if not verified_fact(f) or type(f.get('value')) is not bool:return 'reconcile',{'kind':kind,'reason':'Нет подтверждённого источника'}
    return ('signal' if f['value'] else 'below'),fact|{'proof':f}

def history(c,u,r,action,reason,details=None):
    c.execute("INSERT INTO risk_history8(case_id,version,action,state,actor,stamp,reason,details) VALUES(?,?,?,?,?,?,?,?)",(r['id'],r['version'],action,r['state'],u['login'],now(),reason,j(details or {})))
def bump(c,u,r,action,reason,changes=None,details=None):
    changes=changes or {}
    allowed={'state','priority','outcome','summary','assessor','verifier','approver','close_proposer','close_evidence'}
    if set(changes)-allowed:raise ValueError('Изменение')
    sql='version=version+1,updated=?'+''.join(','+k+'=?' for k in changes)
    if c.execute(f'UPDATE risk_cases8 SET {sql} WHERE id=? AND version=?',[now(),*changes.values(),r['id'],r['version']]).rowcount!=1:fail(409,'Версия изменилась')
    details=dict(details or {})
    if action not in {'publish_propose','publish_approve','publish_return'}:
        n=c.execute("UPDATE risk_publications8 SET state='returned' WHERE case_id=? AND state='proposed'",(r['id'],)).rowcount
        if n:details['publication_invalidated']=n
    new=base_row(c,r['id']);history(c,u,new,action,reason,details);return new

def obs_view(r):
    out=dict(r);out['fact']=json.loads(out['fact']);return out
def projected_observations(c,scope,rows):
    """Redact related previous contracts if their owner/scope changed after observation."""
    out=[obs_view(r) for r in rows]
    if scope.role=='president':return out
    ids={v['fact']['repeat']['previous_id'] for v in out if isinstance(v['fact'].get('repeat'),dict) and type(v['fact']['repeat'].get('previous_id')) is int}
    owners={}
    ids=sorted(ids)
    for pos in range(0,len(ids),400):
        batch=ids[pos:pos+400];ph=','.join('?'*len(batch))
        owners.update({r['entry_id']:r['organization'] for r in c.execute(f'SELECT entry_id,organization FROM co_meta WHERE entry_id IN ({ph})',batch)})
    for row in out:
        related=row['fact'].get('repeat')
        if related:
            id=related.get('previous_id')
            if owners.get(id)!=row['organization'] or not scope.own(id,owners.get(id)):
                row['fact']={'kind':'repeat_procurement','reason':'Связанный первичный факт недоступен'}
                # The fingerprint is opaque, but avoid correlation with the
                # now-inaccessible source across authorized exports.
                row.pop('fingerprint',None)
    return out

def case_list_view(c,u,r,scope):
    return {k:r[k] for k in ('id','contract_id','organization','rule_key','state','version','previous_id','created','updated','priority','outcome')}|{'function':scope.function(r['contract_id'],r['organization'])}
def evidence_view(r):return {k:r[k] for k in ('id','source','reference','description','actor','stamp','name','mime','sha256')}
def pub_view(r):return {k:r[k] for k in ('id','contract_id','revision','result','instructions','deadline','materials','published_at')}
def capabilities(c,u,r,scope):
    fn=scope.function(r['contract_id'],r['organization']);state=r['state'];out=[]
    if fn=='monitor' and state in {'signal','needs_evidence'}:out.append('verify')
    if fn=='lead':
        if state=='verified':out.append('assess')
        if state in {'confirmed','not_confirmed'}:out+=['reassess','close_propose','publish_propose']
        if state=='closed':out+=['publish_propose']
    if fn=='chief':
        if state in {'assessed','reassessed'} and u['login']!=r['assessor']:out+=['confirm','return']
        if state=='close_pending' and u['login']!=r['close_proposer']:out.append('close')
        if state=='confirmed':out+=['escalate','handoff','qualify']
        if state in {'confirmed','not_confirmed','closed'}:out+=['publish_approve','publish_return']
    if fn in FUNCS and state!='closed':out+=['evidence','evidence_file','link_task']
    return out

def detail(c,u,r,scope=None):
    scope=scope or Scope(c,u)
    out=case_list_view(c,u,r,scope)
    out.update(priority_type='internal',summary=r['summary'],assessor=r['assessor'],approver=r['approver'],verifier=r['verifier'],capabilities=capabilities(c,u,r,scope))
    out['observations']=projected_observations(c,scope,c.execute('SELECT * FROM risk_observations8 WHERE case_id=? ORDER BY id',(r['id'],)))
    out['history']=[dict(v)|{'details':json.loads(v['details'])} for v in c.execute('SELECT version,action,state,actor,stamp,reason,details FROM risk_history8 WHERE case_id=? ORDER BY version',(r['id'],))]
    out['evidence']=[evidence_view(v) for v in c.execute('SELECT id,source,reference,description,actor,stamp,name,mime,sha256 FROM risk_evidence8 WHERE case_id=? ORDER BY id',(r['id'],))]
    out['handoffs']=[dict(v)|{'evidence_ids':json.loads(v['evidence_ids'])} for v in c.execute('SELECT * FROM risk_handoffs8 WHERE case_id=? ORDER BY id',(r['id'],))]
    # A linked Part6 task conveys no additional grant. Hidden linked IDs are not returned.
    ids=[v[0] for v in c.execute('SELECT task_id FROM risk_task_links8 WHERE case_id=? ORDER BY task_id',(r['id'],))]
    task_scope=tasks6.TaskReadContext(c)
    for pos in range(0,len(ids),400):
        batch=ids[pos:pos+400];ph=','.join('?'*len(batch))
        for t in c.execute(f'SELECT * FROM business_tasks6 WHERE id IN ({ph})',batch):
            task_scope.tasks[t['id']]=tasks6.decode_task(t)
    task_scope.prepare_documents({t['doc_id'] for t in task_scope.tasks.values()})
    out['tasks']=[{k:t[k] for k in ('id','doc_id','state','deadline')} for t in task_scope.tasks.values() if tasks6.visible(c,u,t,task_scope)]
    allowed_tasks={v['id'] for v in out['tasks']}
    for handoff in out['handoffs']:
        if handoff.get('task_id') not in allowed_tasks:handoff.pop('task_id',None)
    publication=c.execute('SELECT * FROM risk_publications8 WHERE case_id=? ORDER BY revision DESC LIMIT 1',(r['id'],)).fetchone()
    out['publication']=dict(publication) if publication else None
    return out

def evaluate(c,u,d):
    exact(d,{'contract_id','contract_version','rule_id','reason'})
    scope=Scope(c,u);contract=own_contract(c,u,ident(d['contract_id']),scope)
    owner=contract['organization']
    if scope.function(contract['id'],owner)!='monitor':fail(403,'Нет назначения мониторинга')
    if type(d['contract_version']) is not int or contract['version']!=d['contract_version']:fail(409,'Версия договора изменилась')
    rule=c.execute('SELECT * FROM risk_rules8 WHERE id=?',(ident(d['rule_id']),)).fetchone()
    if not rule or rule['state']!='active':fail(409,'Правило не действует')
    reason=text(d['reason'],'основание',2000)
    classification,fact=classify(c,u,contract,rule)
    body={'classification':classification,'fact':fact}
    fingerprint=digest(body|{'contract_version':contract['version']})
    # Retain exact replay idempotency, including older stored fingerprints,
    # but a new canonical version can carry the same facts after a recurrence.
    legacy=digest(body)
    old=c.execute("SELECT * FROM risk_observations8 WHERE rule_id=? AND contract_id=? AND organization=? AND contract_version=? AND fingerprint IN (?,?)",(rule['id'],contract['id'],owner,contract['version'],fingerprint,legacy)).fetchone()
    if old:
        case=base_row(c,old['case_id']) if old['case_id'] else None
        return 200,{'observation':projected_observations(c,scope,[old])[0],'case':detail(c,u,case,scope) if case else None,'duplicate':True}
    case=None
    if classification in {'signal','below'}:
        case=c.execute("""SELECT r.*,m.organization current_organization FROM risk_cases8 r JOIN co_meta m ON m.entry_id=r.contract_id
                          WHERE r.contract_id=? AND r.organization=? AND r.rule_key=? AND r.state!='closed'""",(contract['id'],owner,rule['key'])).fetchone()
        if case is None and classification=='signal':
            previous=c.execute("SELECT id FROM risk_cases8 WHERE contract_id=? AND organization=? AND rule_key=? AND state='closed' ORDER BY id DESC LIMIT 1",(contract['id'],owner,rule['key'])).fetchone()
            cid=c.execute("""INSERT INTO risk_cases8(contract_id,organization,rule_key,state,version,previous_id,created,updated)
                         VALUES(?,?,?,'signal',1,?,?,?)""",(contract['id'],owner,rule['key'],previous[0] if previous else None,now(),now())).lastrowid
            case=base_row(c,cid);history(c,u,case,'signal',reason)
        elif case is not None:
            # Even a new below-threshold confirmed fact may resolve a live case.
            # It triggers a new human review, never automatic closure.
            changes={'state':'signal','outcome':None,'priority':None,'summary':None,'assessor':None,'approver':None,'verifier':None,'close_proposer':None,'close_evidence':None}
            case=bump(c,u,case,'observation',reason,changes,{'classification':classification})
    oid=c.execute("""INSERT INTO risk_observations8(contract_id,organization,rule_id,rule_key,rule_version,contract_version,classification,fingerprint,fact,actor,stamp,case_id)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(contract['id'],owner,rule['id'],rule['key'],rule['version'],contract['version'],classification,fingerprint,j(fact),u['login'],now(),case['id'] if case else None)).lastrowid
    return 201,{'observation':projected_observations(c,scope,[c.execute('SELECT * FROM risk_observations8 WHERE id=?',(oid,)).fetchone()])[0],'case':detail(c,u,case,scope) if case else None,'duplicate':False}

def evidence_ids(c,r,ids):
    if not isinstance(ids,list) or not ids or len(ids)>50 or any(type(v) is not int or v<1 for v in ids) or len(set(ids))!=len(ids):raise ValueError('Укажите доказательства')
    ph=','.join('?'*len(ids))
    rows=c.execute(f'SELECT id,sha256,content FROM risk_evidence8 WHERE case_id=? AND id IN ({ph})',[r['id'],*ids]).fetchall()
    if len(rows)!=len(ids):fail(404,'Доказательство недоступно')
    if any(v['content'] is not None and hashlib.sha256(v['content']).hexdigest()!=v['sha256'] for v in rows):fail(409,'Нарушена целостность доказательства')
    return sorted(ids)

def attach_evidence(c,u,r,d,action):
    fields={'action','version','reason','source','reference','description'}
    if action=='evidence_file':fields|={'name','mime','content_b64'}
    exact(d,fields)
    source=text(d['source'],'источник');ref=text(d['reference'],'ссылка',1000);desc=text(d['description'],'описание',4000)
    name=mime=sha=content=None
    if action=='evidence_file':
        name=text(d['name'],'имя файла',120);mime=d['mime']
        if not re.fullmatch(r'[\w .()-]+',name,re.UNICODE) or name in {'.','..'} or name.endswith(('.', ' ')) or '..' in name:raise ValueError('Некорректное имя файла')
        if not isinstance(d['content_b64'],str) or len(d['content_b64'])>MAX_FILE*2:raise ValueError('Размер файла')
        try:content=base64.b64decode(d['content_b64'],validate=True)
        except (ValueError,binascii.Error):raise ValueError('Файл')
        if not 0<len(content)<=MAX_FILE:raise ValueError('Размер файла')
        if mime=='application/pdf' and name.lower().endswith('.pdf'):
            if not content.startswith(b'%PDF-') or b'%%EOF' not in content[-1024:]:raise ValueError('Сигнатура PDF')
        elif mime=='text/plain' and name.lower().endswith('.txt'):
            if any(ord(x)<32 and x not in '\n\r\t' for x in content.decode('utf-8')):raise ValueError('Текстовый файл')
        else:raise ValueError('Только TXT/PDF')
        sha=hashlib.sha256(content).hexdigest()
    if c.execute("SELECT 1 FROM risk_evidence8 WHERE case_id=? AND source=? AND reference=? AND description=? AND sha256 IS ?",(r['id'],source,ref,desc,sha)).fetchone():fail(409,'Доказательство уже приложено')
    eid=c.execute("""INSERT INTO risk_evidence8(case_id,source,reference,description,actor,stamp,name,mime,sha256,content)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",(r['id'],source,ref,desc,u['login'],now(),name,mime,sha,content)).lastrowid
    return eid

def link_task(c,u,r,tid):
    t=tasks6.get_task(c,u,ident(tid))
    doc=documents6.raw(c,t['doc_id'])
    if not doc or t['technical'] or not documents6.access_read(c,u,doc):fail(404,'Поручение недоступно')
    # Link only a document whose confirmed association is exactly this contract;
    # broad organization-only links or foreign additional entries are not enough.
    if not any(x['registry']==4 and x['entry_id']==r['contract_id'] for x in doc['links']):fail(403,'Поручение не связано с договором')
    for link in doc['links']:
        if link['registry']==1 and link['entry_id']==r['organization']:continue
        if link['registry']==4 and link['entry_id']==r['contract_id']:continue
        if link['registry']==5:
            obj=contracts.raw(c,link['entry_id'],5)
            if obj and obj['organization']==r['organization'] and c.execute("SELECT 1 FROM co_links WHERE contract_id=? AND object_id=? AND ended IS NULL AND confirmed=1",(r['contract_id'],obj['id'])).fetchone():continue
        fail(403,'Поручение связано с другой областью')
    c.execute('INSERT INTO risk_task_links8(case_id,task_id,actor,stamp) VALUES(?,?,?,?)',(r['id'],tid,u['login'],now()))

def open_tasks(c,id):
    return bool(c.execute("""SELECT 1 FROM risk_task_links8 l LEFT JOIN business_tasks6 t ON t.id=l.task_id
                            WHERE l.case_id=? AND (t.id IS NULL OR t.state!='closed') LIMIT 1""",(id,)).fetchone())

def action_post(c,u,r,d):
    if not isinstance(d,dict):raise ValueError('Действие')
    if type(d.get('version')) is not int or d['version']!=r['version']:fail(409,'Версия дела изменилась')
    action=d.get('action');reason=text(d.get('reason'),'основание',2000)
    scope=Scope(c,u);state=r['state'];changes={};details={}
    base={'action','version','reason'}
    if action not in capabilities(c,u,r,scope):fail(403,'Действие недоступно')
    if action=='verify':
        exact(d,base);need_function(scope,r,'monitor')
        changes={'state':'verified','verifier':u['login']}
    elif action in {'assess','reassess'}:
        exact(d,base|{'outcome','priority','summary'});need_function(scope,r,'lead')
        if u['login']==r['verifier']:fail(403,'Независимая оценка обязательна')
        if d['outcome'] not in OUTCOMES or d['priority'] not in PRIORITIES:raise ValueError('Оценка')
        changes={'state':'assessed' if action=='assess' else 'reassessed','assessor':u['login'],'outcome':d['outcome'],'priority':d['priority'],'summary':text(d['summary'],'оценка',4000),'approver':None}
    elif action in {'confirm','return'}:
        exact(d,base);need_function(scope,r,'chief')
        if u['login'] in {r['assessor'],r['verifier']}:fail(403,'Независимое подтверждение обязательно')
        changes={'state':r['outcome'] if action=='confirm' else 'needs_evidence','approver':u['login']}
    elif action in {'evidence','evidence_file'}:
        details['evidence_id']=attach_evidence(c,u,r,d,action)
    elif action=='link_task':
        exact(d,base|{'task_id'});link_task(c,u,r,d['task_id'])
        # Don't leak task IDs through generic case history; separately scoped task list.
    elif action in {'escalate','handoff'}:
        need_function(scope,r,'chief')
        required=base|{'target','evidence_ids','deadline'}
        if action=='escalate':required|={'responsible'}
        exact(d,required)
        if r['priority'] not in {'high','critical'} and action=='escalate':fail(403,'Эскалация применяется к существенным оценкам')
        target=d['target'];responsible=None;task_id=None
        if action=='escalate':
            if target!='president':raise ValueError('Адресат эскалации')
            responsible=text(d['responsible'],'ответственный',160)
            target_scope=Scope(c,{'login':responsible,'role':'kau'})
            if not target_scope.function(r['contract_id'],r['organization']):fail(403,'Ответственный не имеет разрешённого назначения')
            linked=[tasks6.decode_task(t) for t in c.execute("SELECT t.* FROM risk_task_links8 l JOIN business_tasks6 t ON t.id=l.task_id WHERE l.case_id=? AND t.state!='closed'",(r['id'],))]
            recipient={'login':responsible,'role':'kau'}
            task_scope=tasks6.TaskReadContext(c);task_scope.prepare_documents({t['doc_id'] for t in linked})
            qualifying=sorted(t['id'] for t in linked if tasks6.participant(recipient,t) and tasks6.visible(c,recipient,t,task_scope))
            if not qualifying:fail(409,'Нужно связанное открытое поручение ответственному')
            task_id=qualifying[0]
        elif target not in {'kk','legal','gd'}:raise ValueError('Будущий адресат')
        ids=evidence_ids(c,r,d['evidence_ids']);deadline=date(d['deadline'])
        if c.execute("SELECT 1 FROM risk_handoffs8 WHERE case_id=? AND kind=? AND target=? AND responsible IS ? AND evidence_ids=? AND deadline=?",(r['id'],action,target,responsible,j(ids),deadline)).fetchone():fail(409,'Пакет уже подготовлен')
        # Internal package only, never external send. The President sees all cases;
        # the named responsible already holds live case scope.
        hid=c.execute("""INSERT INTO risk_handoffs8(case_id,kind,target,responsible,evidence_ids,deadline,actor,stamp,state,sent_at,case_version,task_id)
                     VALUES(?,?,?,?,?,?,?,?,?,NULL,?,?)""",(r['id'],action,target,responsible,j(ids),deadline,u['login'],now(),'escalated' if action=='escalate' else 'ready',r['version']+1,task_id)).lastrowid
        details['handoff_id']=hid
    elif action=='qualify':
        exact(d,base|{'indicator','evidence_ids','deadline'});need_function(scope,r,'chief')
        indicator=d['indicator']
        # Official provision 2.2: internal documented indicators, not formal risk category or sanction.
        if indicator not in {'disciplinary_repeat','documented_damage','contract_failure','reporting_repeat'}:raise ValueError('Квалифицированный индикатор')
        ids=evidence_ids(c,r,d['evidence_ids']);deadline=date(d['deadline'])
        if deadline<today().isoformat():raise ValueError('Срок пакета')
        if c.execute("SELECT 1 FROM risk_handoffs8 WHERE case_id=? AND kind=?",(r['id'],'qualify:'+indicator)).fetchone():fail(409,'Обязательный пакет уже подготовлен')
        hid=c.execute("INSERT INTO risk_handoffs8(case_id,kind,target,evidence_ids,deadline,actor,stamp,state,sent_at,case_version) VALUES(?,?,'kk_gd',?,?,?,?,'ready',NULL,?)",(r['id'],'qualify:'+indicator,j(ids),deadline,u['login'],now(),r['version']+1)).lastrowid
        details.update(handoff_id=hid,indicator=indicator,mandatory_route='КК → ГД; локальный пакет, приказ не издан')
    elif action=='close_propose':
        exact(d,base|{'evidence_ids'});need_function(scope,r,'lead')
        ids=evidence_ids(c,r,d['evidence_ids'])
        if open_tasks(c,r['id']):fail(409,'Есть незавершённые связанные поручения')
        changes={'state':'close_pending','close_proposer':u['login'],'close_evidence':j(ids)}
    elif action=='close':
        exact(d,base);need_function(scope,r,'chief')
        if u['login']==r['close_proposer']:fail(403,'Нужно независимое закрытие')
        if open_tasks(c,r['id']):fail(409,'Есть незавершённые связанные поручения')
        evidence_ids(c,r,json.loads(r['close_evidence'] or '[]'))
        changes={'state':'closed'}
    elif action=='publish_propose':
        exact(d,base|{'result','instructions','deadline','materials'});need_function(scope,r,'lead')
        values=[text(d['result'],'результат',2000),text(d['instructions'],'действия',2000),date(d['deadline']),text(d['materials'],'разрешённые материалы',2000)]
        revision=c.execute('SELECT COALESCE(MAX(revision),0)+1 FROM risk_publications8 WHERE case_id=?',(r['id'],)).fetchone()[0]
        c.execute("""INSERT INTO risk_publications8(case_id,organization,contract_id,revision,state,result,instructions,deadline,materials,author,created,case_version)
                     VALUES(?,?,?,?,'proposed',?,?,?,?,?,?,?)""",(r['id'],r['organization'],r['contract_id'],revision,*values,u['login'],now(),r['version']+1))
    elif action in {'publish_approve','publish_return'}:
        exact(d,base);need_function(scope,r,'chief')
        p=c.execute("SELECT * FROM risk_publications8 WHERE case_id=? AND state='proposed'",(r['id'],)).fetchone()
        if not p:fail(409,'Нет проекта публикации')
        if p['author']==u['login']:fail(403,'Нужно независимое утверждение')
        if action=='publish_approve' and p['case_version']!=r['version']:fail(409,'Проект публикации устарел')
        c.execute("UPDATE risk_publications8 SET state=?,reviewer=?,published_at=? WHERE id=? AND state='proposed'",('published' if action=='publish_approve' else 'returned',u['login'],now() if action=='publish_approve' else None,p['id']))
    else:raise ValueError('Действие')
    if changes:details['changes']={k:{'old':r[k],'new':v} for k,v in changes.items() if r[k]!=v}
    r=bump(c,u,r,action,reason,changes,details)
    return 200,detail(c,u,r,scope)

def param(query,k,default=''):
    v=query.get(k,[default])
    if not isinstance(v,list) or len(v)!=1 or not isinstance(v[0],str):raise ValueError('Параметр')
    return v[0]
def page(query):
    if not isinstance(query,dict) or set(query)-{'q','status','filter','limit','offset'}:raise ValueError('Параметр')
    status=param(query,'status');f=param(query,'filter');needle=param(query,'q').casefold().strip()
    if len(needle)>500 or f not in {'','all','action','active','closed'} or status not in STATES|{'','published','signal','below','reconcile'}:raise ValueError('Фильтр')
    limit=param(query,'limit','100');offset=param(query,'offset','0')
    if not re.fullmatch(r'[0-9]{1,3}',limit) or not 1<=int(limit)<=200 or not re.fullmatch(r'[0-9]{1,8}',offset):raise ValueError('Страница')
    return needle,status,f,int(limit),int(offset)
def page_out(rows,limit,offset,**kw):return {'items':rows[offset:offset+limit],'total':len(rows)}|kw

def listing(c,u,query,scope,observations=False):
    needle,status,f,limit,offset=page(query)
    if scope.role=='member':
        if observations:fail(403,'Раздел недоступен')
        rows=[]
        for r in c.execute("""SELECT p.*,m.organization current_organization FROM risk_publications8 p JOIN co_meta m ON m.entry_id=p.contract_id
                             WHERE p.state='published' ORDER BY p.id DESC"""):
            if not scope.published(r) or status not in {'','published'} or f not in {'','all'}:continue
            item=pub_view(r)
            if needle and not any(needle in str(item[k]).casefold() for k in ('result','instructions','materials')):continue
            rows.append(item)
        return page_out(rows,limit,offset,can_create=False,functions=[])
    if scope.role not in {'president','kau'}:return page_out([],limit,offset,can_create=False,functions=[])
    table='risk_observations8' if observations else 'risk_cases8'
    rows=[];params=[]
    sql=f"SELECT r.*,m.organization current_organization FROM {table} r JOIN co_meta m ON m.entry_id=r.contract_id"
    if scope.role=='kau':
        sql+=" WHERE EXISTS (SELECT 1 FROM risk_assignments8 a WHERE a.contract_id=r.contract_id AND a.organization=r.organization AND a.login=? AND a.revoked_at IS NULL AND a.starts_at<=? AND a.expires_at>?)"
        t=now();params=[u['login'],t,t]
    for r in c.execute(sql+" ORDER BY r.id DESC",params):
        if not scope.internal(r):continue
        state=r['classification'] if observations else r['state']
        if status and status!=state or f=='closed' and state!='closed' or f=='active' and state=='closed':continue
        if f=='action' and (observations or not capabilities(c,u,r,scope)):continue
        if needle and not any(needle in str(r[k]).casefold() for k in ('contract_id','rule_key')):continue
        rows.append(r if observations else case_list_view(c,u,r,scope))
    functions=sorted({fn for (id,owner),fn in scope.assignments.items() if scope.function(id,owner)})
    if observations:return {'items':projected_observations(c,scope,rows[offset:offset+limit]),'total':len(rows),'can_create':'monitor' in functions,'functions':functions}
    return page_out(rows,limit,offset,can_create='monitor' in functions,functions=functions)

def get(c,u,path,query):
    if not enabled():return 403,{'error':'Раздел недоступен'}
    c.execute('SAVEPOINT risks8_read')
    try:
        u=access.actor(c,u);scope=Scope(c,u)
        if path==BASE:return 200,listing(c,u,query,scope)
        if path==BASE+'/observations':return 200,listing(c,u,query,scope,True)
        if path==BASE+'/rules':
            if query:raise ValueError('Параметр')
            if u['role'] not in {'president','kau'}:fail(403,'Раздел недоступен')
            sql='SELECT * FROM risk_rules8'+('' if u['role']=='president' else " WHERE state='active' OR proposer=?")+' ORDER BY key,version DESC'
            return 200,{'items':[rule_view(r) for r in c.execute(sql,() if u['role']=='president' else (u['login'],))]}
        if path==BASE+'/assignments':
            if query:raise ValueError('Параметр')
            if u['role'] not in {'president','kau'}:fail(403,'Раздел недоступен')
            sql="SELECT a.*,m.organization current_organization FROM risk_assignments8 a JOIN co_meta m ON m.entry_id=a.contract_id"+('' if u['role']=='president' else ' WHERE a.login=?')+' ORDER BY a.id DESC'
            rows=[dict(r) for r in c.execute(sql,() if u['role']=='president' else (u['login'],)) if u['role']=='president' or scope.own(r['contract_id'],r['organization']) and r['organization']==r['current_organization']]
            return 200,{'items':rows}
        if path==BASE+'/candidates':
            if set(query)!={'contract_id'}:raise ValueError('Параметры')
            if u['role']!='president':fail(403,'Нет полномочий')
            id=ident(int(param(query,'contract_id')));contract=own_contract(c,u,id,scope)
            appointments=list(c.execute("SELECT * FROM access_appointments WHERE role='kau' ORDER BY id"))
            states=access.appointment_states(c,appointments)
            grants={}
            for a in appointments:
                if states[a['id']]=='active':grants.setdefault(a['login'],set()).add((a['scope_kind'],a['scope_id']))
            owner=contract['organization']
            rows=[{'login':login,'role':'kau'} for login,g in sorted(grants.items())
                  if ('organization',owner) in g or ('registry',1) in g and (('contract',id) in g or ('registry',4) in g)]
            return 200,{'items':rows}
        m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})(?:/evidence/([1-9][0-9]{0,17}))?',path)
        if m:
            if query:raise ValueError('Параметр')
            id=int(m[1])
            if u['role']=='member':
                if m[2]:fail(404,'Недоступно')
                p=c.execute("""SELECT p.*,m.organization current_organization FROM risk_publications8 p JOIN co_meta m ON m.entry_id=p.contract_id
                               WHERE p.id=? AND p.state='published'""",(id,)).fetchone()
                if not p or not scope.published(p):fail(404,'Недоступно')
                return 200,pub_view(p)
            case=case_row(c,u,id,scope)
            if m[2]:
                f=c.execute('SELECT * FROM risk_evidence8 WHERE case_id=? AND id=?',(id,int(m[2]))).fetchone()
                if not f or f['content'] is None:fail(404,'Доказательство недоступно')
                if hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность файла')
                return 200,f['content'],f['mime'],f['name']
            return 200,detail(c,u,case,scope)
        return 404,{'error':'Не найдено'}
    except org.Reject as e:return e.status,{'error':e.message}
    except (ValueError,TypeError,OverflowError,InvalidOperation):return 400,{'error':'Некорректные данные'}
    finally:c.execute('RELEASE risks8_read')

def post(c,u,path,d):
    if not enabled():return 403,{'error':'Раздел недоступен'}
    c.execute('SAVEPOINT risks8_write')
    try:
        u=access.actor(c,u)
        if not isinstance(d,dict):raise ValueError('Запрос')
        if path==BASE:result=evaluate(c,u,d)
        elif path==BASE+'/rules':result=rule_post(c,u,d)
        elif path==BASE+'/assignments':result=assignment_post(c,u,d)
        else:
            m=re.fullmatch(BASE+r'/([1-9][0-9]{0,17})/action',path)
            if not m:fail(404,'Не найдено')
            result=action_post(c,u,case_row(c,u,int(m[1])),d)
        c.execute('RELEASE risks8_write');return result
    except Exception as e:
        c.execute('ROLLBACK TO risks8_write');c.execute('RELEASE risks8_write')
        if isinstance(e,org.Reject):return e.status,{'error':e.message}
        if isinstance(e,sqlite3.IntegrityError):return 409,{'error':'Запись уже существует или версия изменена'}
        if isinstance(e,sqlite3.OperationalError) and ('locked' in str(e).lower() or 'busy' in str(e).lower()):return 409,{'error':'Данные изменились, повторите запрос'}
        if isinstance(e,(ValueError,TypeError,KeyError,OverflowError,InvalidOperation,UnicodeError)):return 400,{'error':'Некорректные данные'}
        raise
