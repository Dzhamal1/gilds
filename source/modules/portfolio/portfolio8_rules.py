"""Портфель КАУ: проверка типизированных фактов и точные расчёты сравнений.

Числа сравниваются как Decimal, единицы и подтверждённость обязательны;
неизвестное значение не превращается в ноль и не считается нарушением.
"""
import datetime,re,unicodedata
from decimal import Decimal,InvalidOperation
import contracts as co
from organization import clean_text
from portfolio8_model import (
    COMMON, QUALITY, BOOL_FIELDS, MONEY_FIELDS, CHECK_ITEMS,
    CHECK_STATES, source_key, is_confirmed
)

def exact(d,k):co.exact(d,k)

def ident(v):return co.intid(v)

def text(v,k,limit=500):return clean_text(v,k,limit,True)

def enum(v,allowed):
    if not isinstance(v,str) or v not in allowed:raise ValueError('Недопустимое значение')
    return v

def decimal_amount(value,places=6):
    if type(value) not in (str,int):raise ValueError('Точное число передаётся строкой или целым')
    try:
        n=Decimal(str(value));unit=Decimal(1).scaleb(-places)
        if not n.is_finite() or n<0 or n>Decimal('1000000000000000') or n!=n.quantize(unit):raise ValueError('Некорректное число')
    except InvalidOperation:raise ValueError('Некорректное число') from None
    if not n:return '0'
    return format(n.normalize(),'f')

def volume(value):
    exact(value,{'amount','unit'});return {'amount':decimal_amount(value['amount']),'unit':unicodedata.normalize('NFC',text(value['unit'],'единица',40))}

def stage_list(value):
    if not isinstance(value,list) or not 1<=len(value)<=100:raise ValueError('Проверяемый график: 1–100 этапов')
    out=[];seen=set()
    for item in value:
        if not isinstance(item,dict) or not {'key','title','start','end'}<=set(item) or set(item)-{'key','title','start','end','volume'}:raise ValueError('Поля этапа')
        v={'key':text(item['key'],'ключ этапа',100),'title':text(item['title'],'название этапа'),'start':co.clean_date(item['start'],'начало'),'end':co.clean_date(item['end'],'окончание')}
        if v['key'] in seen or v['start']>v['end']:raise ValueError('Повтор или даты этапа')
        seen.add(v['key']);
        if 'volume' in item:v['volume']=volume(item['volume'])
        out.append(v)
    return out

def value_for(field,v):
    if field in BOOL_FIELDS:
        if type(v) is not bool:raise ValueError('Требуется подтверждённое Да/Нет')
        return v
    if field in MONEY_FIELDS:
        if type(v) not in (str,int):raise ValueError('Точная сумма передаётся строкой или целым')
        return co.money(v,field)
    if field in {'volume','original_volume'}:return volume(v)
    if field in {'stages','schedule'}:return stage_list(v)
    if field=='regime':return enum(v,{'44fz','223fz','mkd','other'})
    if field=='ikz':
        v=text(v,'ИКЗ',64)
        if not re.fullmatch(r'[0-9]+',v):raise ValueError('ИКЗ: цифры')
        return v
    return text(v,field,2000)

def proof(d,optional=False):
    if optional and all(d.get(k) in (None,'') for k in COMMON):return {k:None for k in COMMON}
    return {'source':text(d['source'],'источник'),'external_id':text(d['external_id'],'ключ источника',200),'observed_at':co.clean_date(d['observed_at'],'дата проверки'),'evidence':text(d['evidence'],'доказательство',2000)}

def fact(field,d):
    exact(d,COMMON|{'value','quality'});q=enum(d['quality'],QUALITY);v=d['value'];p=proof(d,q=='unknown')
    if q=='confirmed':v=value_for(field,v)
    elif v is not None:raise ValueError('Непроверенное значение не считается фактом; укажите null')
    return p|{'quality':q,'value':v}

def checklist(changes):
    exact(changes,{'template_version','items'})
    if type(changes['template_version']) is not int or changes['template_version']!=1:raise ValueError('Неизвестная версия чек-листа')
    items=changes['items']
    if not isinstance(items,dict) or not items or set(items)-set(CHECK_ITEMS):raise ValueError('Пункты чек-листа')
    out={k:{'state':'unknown',**{x:None for x in COMMON}} for k in CHECK_ITEMS}
    for k,item in items.items():
        exact(item,COMMON|{'state'});state=enum(item['state'],CHECK_STATES);out[k]=proof(item,state=='unknown')|{'state':state}
    return {'template_version':1,'items':out}

def comparison_values(a,original=False):
    core=a['core'];facts=a['facts'];prefix='original_' if original else ''
    out={k:core.get(prefix+k) for k in ('price','start','end')};out['currency']=core.get('currency');out['source']=None if original else core.get('source');out['external_id']=None if original else core.get('external_id')
    for key in ('procurement_number','ikz','regime'):
        out[key]=facts[key]['value'] if not original and is_confirmed(facts.get(key)) else None
    f=facts.get(prefix+'volume');out['volume']=f['value'] if is_confirmed(f) else None
    return out

def numeric_diff(a,b,unit=None):
    if a is None or b is None:return None
    try:
        x,y=Decimal(str(a)),Decimal(str(b))
        if not x.is_finite() or not y.is_finite():return None
        result=x-y
        return format(result.quantize(Decimal('.01')),'f') if unit=='RUB' else format(result.normalize(),'f')
    except (InvalidOperation,ValueError,TypeError):return None

def differences(current,old):
    d={'price':numeric_diff(current['price'],old['price'],'RUB') if current['currency']==old['currency']=='RUB' else None}
    for k in ('start','end'):
        try:d[k]=(datetime.date.fromisoformat(current[k])-datetime.date.fromisoformat(old[k])).days
        except (ValueError,TypeError):d[k]=None
    a,b=current.get('volume'),old.get('volume');d['volume']=numeric_diff(a['amount'],b['amount']) if a and b and a['unit']==b['unit'] else None
    d['source']=None if not current.get('source') or not old.get('source') else 'same' if source_key(current['source'])==source_key(old['source']) else 'different'
    return d
