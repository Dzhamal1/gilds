"""Проверка условий и расчёт учебных исторических займов.
Чистые расчёты и проверка входа; не читают БД, не меняют факты.
План, распределённые факты и юридический долг намеренно раздельны.
"""
import collections, re
import finance11_ledger as l
from organization import fail

MAX_SLOTS=200

def amount(v,zero=False):return l.cents(v,allow_zero=zero)

def optional_amount(v):return None if v is None else amount(v,True)

def checked_inn(data):
 inn=data.get('inn') if isinstance(data,dict) else None
 if not isinstance(inn,str) or not re.fullmatch(r'[0-9]{10}|[0-9]{12}',inn) or not int(inn) or data.get('quality')!='подтверждено':fail(409,'Нет подтверждённого канонического ИНН заёмщика')
 def digit(weights):return sum(int(a)*b for a,b in zip(inn,weights))%11%10
 if len(inn)==10:
  good=digit([2,4,10,3,5,9,4,6,8])==int(inn[-1]);kind='organization'
 else:
  good=digit([7,2,4,10,3,5,9,4,6,8])==int(inn[-2]) and digit([3,7,2,4,10,3,5,9,4,6,8])==int(inn[-1]);kind='ip'
 if not good or data.get('subject_type',kind)!=kind:fail(409,'Нет подтверждённого канонического ИНН заёмщика')
 return inn

def schedule(raw,principal,issued,maturity,basis):
 if not isinstance(raw,list) or not 1<=len(raw)<=MAX_SLOTS:raise ValueError('График исторического договора')
 slots=[];keys=set()
 for x in raw:
  l.exact(x,{'slot_key','due_at','principal_due','interest_due'})
  key=l.txt(x['slot_key'],'устойчивый ключ строки графика',64);d=l.day(x['due_at']);p=amount(x['principal_due'],True);i=optional_amount(x['interest_due'])
  if key in keys or not issued<=d<=maturity or p==0 and i==0:raise ValueError('Недопустимая строка графика')
  if i is not None and not basis:fail(409,'Для плановых процентов требуется документированная методика')
  keys.add(key);slots.append({'slot_key':key,'due_at':d,'principal_due_cents':p,'interest_due_cents':i})
 if sum(x['principal_due_cents'] for x in slots)!=principal:fail(409,'График должен покрывать ровно наблюдённое тело займа')
 if sum(x['interest_due_cents'] or 0 for x in slots)>l.MAX_CENTS:raise ValueError('Переполнение процентов')
 return slots

def term_basis(d):return l.txt(d,'документированное основание процентов',1000,True)

def component_totals(rows):
 total=collections.defaultdict(int)
 for r in rows:total[(r['slot_key'],r['component'])]+=r['amount_cents']
 return total

def date_calc(v=None):
 d=l.day(v) if v is not None else l.today()
 if d>l.today():raise ValueError('Дата расчёта не может быть будущей')
 return d

def loan_summary(loan,term,slots,rows,state,as_of):
 # Раздельно показываем план и фактические распределения. Неполная сверка не доказывает долг.
 valid=[x for x in rows if not x.get('bank_reversed')];total=component_totals(valid)
 p=sum(x['amount_cents'] for x in valid if x['component']=='principal');i=sum(x['amount_cents'] for x in valid if x['component']=='interest')
 interest=None if not term or any(x['interest_due_cents'] is None for x in slots) else sum(x['interest_due_cents'] for x in slots)
 if as_of<loan['issued_at']:state='not_yet_observed'
 confirmed=state=='confirmed';principal_left=loan['principal_cents']-p if confirmed else None
 past=[x for x in slots if x['due_at']<as_of];past_p=sum(max(0,x['principal_due_cents']-total[(x['slot_key'],'principal')]) for x in past) if confirmed else None
 past_i=None if not confirmed or any(x['interest_due_cents'] is None for x in past) else sum(max(0,x['interest_due_cents']-total[(x['slot_key'],'interest')]) for x in past)
 status='recorded_open'
 if not confirmed:status='voided_observation' if state=='voided' else state
 elif any(x.get('bank_reversed') for x in rows):status='source_conflict'
 elif principal_left==0 and interest is not None and i==interest:status='recorded_paid'
 elif principal_left==0 and interest is None:status='principal_recorded_paid_interest_unknown'
 elif p or i:status='recorded_partial'
 return {'as_of':as_of,'status':status,'principal_paid_cents':p if confirmed else None,'interest_paid_cents':i if confirmed else None,
 'principal_recorded_outstanding_cents':principal_left,'interest_due_cents':interest,'interest_recorded_outstanding_cents':None if not confirmed or interest is None else interest-i,
 'principal_past_due_unallocated_cents':past_p,'planned_overdue_unallocated_cents':None if past_p is None or past_i is None else past_p+past_i,
 'confirmed_overdue_cents':None,'coverage':'unknown','notice':'Расчёт только по подтверждённым распределениям; полнота всех поступлений и юридическая просрочка/прекращение обязательства не установлены.'}

def placement_summary(r,term,rows,state,as_of):
 valid=[x for x in rows if not x.get('bank_reversed')]
 p=sum(x['amount_cents'] for x in valid if x['component']=='principal');i=sum(x['amount_cents'] for x in valid if x['component']=='interest');interest=term['planned_interest_cents'] if term else None
 if as_of<r['placed_at']:state='not_yet_observed'
 ok=state=='confirmed';left=r['nominal_cents']-p if ok else None
 status='recorded_open'
 if not ok:status='voided_observation' if state=='voided' else state
 elif any(x.get('bank_reversed') for x in rows):status='source_conflict'
 elif left==0 and interest is not None and i==interest:status='recorded_paid'
 elif left==0 and interest is None:status='principal_recorded_paid_interest_unknown'
 elif p or i:status='recorded_partial'
 return {'as_of':as_of,'status':status,'nominal_recorded_outstanding_cents':left,'principal_paid_cents':p if ok else None,'interest_paid_cents':i if ok else None,
 'planned_interest_cents':interest,'interest_recorded_outstanding_cents':interest-i if ok and interest is not None else None,
 'planned_maturity_elapsed':bool(term and term['maturity_date']<as_of),'confirmed_overdue_cents':None,'coverage':'unknown',
 'notice':'Наблюдённое размещение и возвраты не являются новым взносом или денежным остатком фонда. Полнота источников не установлена.'}
