"""Строгий формат локального финансового импорта и сравнение строк.
Без БД и открывания файлов: принимаем байты, определяем канонические поля,
сравниваем только точные ключи/факты, не угадываем сумму или счёт.
"""
import base64, collections, csv, io, json
import finance11_ledger as l
from organization import fail

MAX_ROWS=200

MAPPING_VERSION=1

COLS={'account_alias','bank_source','external_id','booking_date','direction','amount','currency','payer_ref','purpose','evidence_ref'}

REQUIRED={'account_alias','bank_source','booking_date','direction','amount','currency','purpose'}

ALIASES={k:k for k in COLS}|{'Счёт':'account_alias','Источник':'bank_source','Внешний ID':'external_id','Дата':'booking_date','Направление':'direction','Сумма':'amount','Валюта':'currency','Плательщик':'payer_ref','Назначение':'purpose','Основание':'evidence_ref'}

def decode_content(value):
 if not isinstance(value,str) or len(value)>(l.MAX_FILE+2)//3*4:raise ValueError('Размер локального файла')
 try:raw=base64.b64decode(value,validate=True)
 except (ValueError,TypeError):raise ValueError('Формат локального файла') from None
 if not raw or len(raw)>l.MAX_FILE:raise ValueError('Размер локального файла')
 return raw

def strict_object(pairs):
 d={}
 for k,v in pairs:
  if k in d:raise ValueError('Повторяющийся ключ JSON')
  d[k]=v
 return d

def parse_upload(fmt,raw,delimiter=None,mapping=None):
 """Только канонические колонки или явно выбранные известные названия."""
 if fmt not in {'csv','json','manual'}:raise ValueError('Формат источника')
 try:text=raw.decode('utf-8-sig')
 except UnicodeDecodeError:raise ValueError('Только UTF-8/UTF-8 BOM') from None
 if '\x00' in text:raise ValueError('Недопустимый символ файла')
 if mapping is not None and (not isinstance(mapping,dict) or any(k not in ALIASES or ALIASES[k]!=v for k,v in mapping.items()) or len(set(mapping.values()))!=len(mapping)):raise ValueError('Недопустимое сопоставление колонок')
 def transform(d):
  if not isinstance(d,dict):return None
  use=mapping or {k:k for k in d}
  if set(d)-set(use) or set(use.values())-COLS:raise ValueError('Неизвестный заголовок; укажите версию сопоставления')
  return {use[k]:v for k,v in d.items()}
 if fmt=='csv':
  if delimiter not in {',',';','\t'}:raise ValueError('Выберите разделитель CSV')
  try:
   reader=csv.reader(io.StringIO(text,newline=''),delimiter=delimiter,strict=True);head=next(reader,None)
   if not head or len(head)!=len(set(head)) or not REQUIRED<=set(transform(dict.fromkeys(head)).keys()):raise ValueError('Некорректный набор заголовков CSV')
   out=[]
   for line,values in enumerate(reader,2):
    if len(out)>=MAX_ROWS:raise ValueError('Слишком много строк файла')
    if not values:continue
    if len(values)!=len(head):out.append((line,{'_invalid':'Число колонок не соответствует заголовку'}));continue
    out.append((line,transform(dict(zip(head,values)))))
  except csv.Error:raise ValueError('Некорректный CSV') from None
 else:
  if delimiter is not None:raise ValueError('Разделитель допустим только для CSV')
  try:doc=json.loads(text,object_pairs_hook=strict_object,parse_float=lambda token:{'_invalid_decimal_token':token},parse_constant=lambda v:(_ for _ in ()).throw(ValueError('Недопустимая константа JSON')))
  except (json.JSONDecodeError,RecursionError):raise ValueError('Некорректный JSON') from None
  if not isinstance(doc,dict) or set(doc)!={'schema_version','rows'} or type(doc['schema_version']) is not int or doc['schema_version']!=1 or not isinstance(doc['rows'],list):raise ValueError('JSON schema_version=1 и список rows')
  if len(doc['rows'])>MAX_ROWS or fmt=='manual' and len(doc['rows'])!=1:raise ValueError('Недопустимое число строк файла')
  out=[(i,transform(r) if isinstance(r,dict) else {'_invalid':'Строка не является объектом'}) for i,r in enumerate(doc['rows'],1)]
 return out

def norm_row(raw,alias,start,end):
 if '_invalid' in raw:raise ValueError(raw['_invalid'])
 if not REQUIRED<=set(raw):raise ValueError('Нет обязательных полей')
 if raw['account_alias']!=alias:fail(404,'Счёт источника недоступен')
 d=l.observed_day(raw['booking_date'])
 if not start<=d<=end:raise ValueError('Дата вне периода источника')
 if raw['direction'] not in {'credit','debit'} or raw['currency']!='RUB':raise ValueError('Допустимы credit/debit и RUB')
 return {'booking_date':d,'direction':raw['direction'],'amount':l.money(l.cents(raw['amount'])),'bank_source':l.normalized_source(raw['bank_source']),
  'external_id':l.txt(raw.get('external_id'),'внешний ключ',150,True),'payer_ref':l.txt(raw.get('payer_ref'),'плательщик',200,True),'purpose':l.txt(raw['purpose'],'назначение',1000)}

def signature(p):
 return tuple(p.get(k) for k in ('booking_date','direction','amount','bank_source','payer_ref','purpose'))

def business_key(p):
 return ('external',p['bank_source'],p['external_id']) if p.get('external_id') else ('fingerprint',)+signature(p)

def source_match(bank,book):
 b=collections.defaultdict(list);a=collections.defaultdict(list)
 for r in bank:b[business_key(r['normalized'])].append(r)
 for r in book:a[business_key(r['normalized'])].append(r)
 matches=[];differences=[]
 for key in sorted(set(b)|set(a),key=repr):
  x=b.get(key,[]);y=a.get(key,[])
  rec={'bank_rows':[r['id'] for r in x],'accounting_rows':[r['id'] for r in y]}
  if not x:differences.append({'type':'missing_bank'}|rec)
  elif not y:differences.append({'type':'missing_accounting'}|rec)
  elif len(x)!=1 or len(y)!=1:differences.append({'type':'ambiguous'}|rec)
  elif signature(x[0]['normalized'])!=signature(y[0]['normalized']):differences.append({'type':'fact_conflict'}|rec)
  else:matches.append(rec)
 return matches,differences
