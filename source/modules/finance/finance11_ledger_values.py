"""Единая нормализация входов денежного журнала.
 Денежные суммы хранятся в целых копейках, даты фактов не бывают будущими,
 а нормализованный отпечаток связывает устойчивые поля. Без SQLite или I/O.
 """
import datetime as dt,hashlib,re,unicodedata
from organization import j

MAX_CENTS=99999999999999

def exact(d,required,optional=()):
    if not isinstance(d,dict) or not set(required)<=set(d) or set(d)-set(required)-set(optional):raise ValueError('Некорректные поля запроса')

def ident(v):
    if type(v) is not int or not 1<=v<=2**63-1:raise ValueError('Некорректный ID')
    return v

def txt(v,label,limit=500,optional=False):
    if optional and v in (None,''):return None
    if not isinstance(v,str) or not v.strip() or len(v.strip())>limit or any(ord(x)<32 and x not in '\n\t' for x in v):raise ValueError('Укажите '+label)
    return unicodedata.normalize('NFC',v.strip())

def day(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError('Дата в формате YYYY-MM-DD')
    return dt.date.fromisoformat(v).isoformat()

def today():return dt.datetime.now(dt.timezone.utc).date().isoformat()

def observed_day(v):
    d=day(v)
    if d>today():raise ValueError('Дата факта не может быть будущей')
    return d

def period(v):
    if not isinstance(v,str):raise ValueError('Дата назначения')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):v+='T00:00:00+00:00'
    t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.tzinfo is None:raise ValueError('Дата назначения требует часового пояса')
    return t.astimezone(dt.timezone.utc).isoformat(timespec='microseconds')

def cents(amount,allow_zero=False):
    if not isinstance(amount,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,2})?',amount):raise ValueError('Сумма RUB: точная десятичная строка, не более двух знаков')
    a,_,b=amount.partition('.');v=int(a)*100+int(b.ljust(2,'0') or '0')
    if v>MAX_CENTS or not allow_zero and v==0:raise ValueError('Недопустимая сумма')
    return v

def money(v):
    if type(v) is not int:raise ValueError('Копейки должны быть целыми')
    sign='-' if v<0 else '';v=abs(v);return f'{sign}{v//100}.{v%100:02d}'

def normalized_source(value):return txt(value,'банковский источник',150).casefold()

def fp(row):
    # Evidence identity is not a transaction identity.
    keys=('account_id','booking_date','direction','amount_cents','bank_source','payer_ref','purpose')
    return hashlib.sha256(j([row.get(k) for k in keys]).encode()).hexdigest()

def movement_fields(account_id,p):
    """Чистая нормализация наблюдения; сама по себе не подтверждает доказательство."""
    exact(p,{'booking_date','direction','amount','bank_source','purpose','evidence_id'},{'external_id','payer_ref','duplicate_reason'})
    direction=p['direction']
    if direction not in ('credit','debit'):raise ValueError('Направление движения')
    d=observed_day(p['booking_date']);proof=ident(p['evidence_id'])
    row={'account_id':account_id,'kind':'movement','booking_date':d,'direction':direction,'amount_cents':cents(p['amount']),
         'bank_source':normalized_source(p['bank_source']),'external_id':txt(p.get('external_id'),'внешний ключ',150,True),
         'payer_ref':txt(p.get('payer_ref'),'плательщик',200,True),'purpose':txt(p['purpose'],'назначение',1000),
         'evidence_id':proof,'duplicate_reason':txt(p.get('duplicate_reason'),'различающее доказательство',1000,True)}
    row['fingerprint']=fp(row)
    return row
