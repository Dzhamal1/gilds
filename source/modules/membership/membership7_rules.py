"""Членство: неизменяемые учебные правила шаблона, сроков, сумм и кворума.

Это чистые вычисления, не проверка полномочий, не нормативный тариф и не
реальное голосование. Жизненный цикл проверяет права и доказательства отдельно.
"""
import datetime
from decimal import Decimal
from documents6_model import exact
from organization import clean_text,fail

KINDS={'accept','reapply','level_change','exit','exclusion','level_correction'}
TEMPLATE_VERSION=1

def text(v,name='поле',limit=500,required=True):
    return None if v is None and not required else clean_text(v,name,limit,required)

def level_values(value,kind):
    exact(value,{'level_vv','level_odo'});out={}
    for key,v in value.items():
        if v is None:
            if key=='level_vv' and kind not in {'exit','exclusion'}:raise ValueError('Укажите заявленный уровень ВВ')
            out[key]=None
        elif type(v) is int and 1<=v<=99:out[key]=v
        else:raise ValueError('Учебный уровень ответственности')
    return out

def template(kind,levels):
    # Учебный версионный перечень, не утверждённые правовые требования.
    rows=[('application','Учебное заявление/основание',True),('identity','Учебное подтверждение реквизитов',True)]
    if kind in {'accept','reapply','level_change'}:
        rows.extend([('qualification','Учебное подтверждение заявленного уровня ВВ',True),('odo','Учебное подтверждение заявленного уровня ОДО',levels.get('level_odo') is not None)])
    if kind in {'exit','exclusion'}:rows.append(('grounds','Учебное основание прекращения членства',True))
    return [{'id':k,'title':t,'applicable':a,'conditional':k=='odo','status':'missing' if a else 'not_applicable','file_id':None,'sha256':None,'reason':None,'stamp':None,'actor':None,'revision':1} for k,t,a in rows]

def templates():return {'version':TEMPLATE_VERSION,'local_only':True,'note':'Учебные перечни и отметки, не нормативные требования.', 'items':[{'kind':k,'requirements':template(k,{'level_odo':None})} for k in sorted(KINDS)]}

def workdays(start,n):
    # Учебный календарь Пн–Пт без производственных праздников.
    d=datetime.date.fromisoformat(start)
    while n:
        d+=datetime.timedelta(days=1)
        if d.weekday()<5:n-=1
    return d.isoformat()

def due_months(start,n):
    import calendar
    d=datetime.date.fromisoformat(start);m=d.month-1+n;y=d.year+m//12;m=m%12+1
    return datetime.date(y,m,min(d.day,calendar.monthrange(y,m)[1])).isoformat()

def increase_amounts(prior,requested):
    old=level_values(prior,'level_change');new=level_values(requested,'level_change')
    changes={k:(new['level_'+k] or 0)-(old['level_'+k] or 0) for k in ('vv','odo')}
    if any(n<0 for n in changes.values()) or not any(changes.values()):fail(409,'Обычное заявление допускает только повышение хотя бы одного уровня; исправление или снижение — отдельная процедура')
    return {k:str((Decimal(100)*n).quantize(Decimal('.01'))) for k,n in changes.items() if n>0}

def payment_deadline(kind,received):
    return (datetime.date.fromisoformat(received)+datetime.timedelta(days=5)).isoformat() if kind=='level_change' else workdays(received,7)

def payment_requirements(r,values,basis=None):
    if r['kind']=='level_change':
        if basis is None:fail(409,'Нет подтверждённого исходного уровня')
        expected=increase_amounts(basis['levels'],r['levels'])
    else:
        needed={'entry_fee','vv'} if r['kind'] in {'accept','reapply'} else set()
        if r['levels']['level_odo'] is not None and r['kind'] not in {'exit','exclusion'}:needed.add('odo')
        expected={k:'100.00' if k=='entry_fee' else str((Decimal(100)*r['levels']['level_'+k]).quantize(Decimal('.01'))) for k in needed}
    if not isinstance(values,dict) or values!=expected:fail(409,'Суммы не соответствуют подтверждённой учебной методике')
    return expected

def meeting_record(v):
    exact(v,{'mode','total','present','yes','no','abstain','chair_vote','chair_login'})
    if v['mode'] not in {'in_person','remote','absentee'} or v['chair_vote'] not in {'yes','no','abstain'}:raise ValueError('Вид заседания')
    if any(type(v[k]) is not int or v[k]<0 for k in ('total','present','yes','no','abstain')):raise ValueError('Голоса')
    total,present,yes,no,abstain=(v[k] for k in ('total','present','yes','no','abstain'))
    if total<7 or present>total or (present*2<=total if v['mode']=='absentee' else present*2<total) or yes+no+abstain!=present:fail(409,'Нет кворума или несогласованные итоги')
    if not (yes*2>present or v['mode']!='absentee' and yes==no and abstain==0 and v['chair_vote']=='yes'):fail(409,'Решение не принято')
    return dict(v)|{'chair_login':text(v['chair_login'],'председатель заседания',48)}
