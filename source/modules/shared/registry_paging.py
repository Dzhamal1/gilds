"""Явная серверная страница только из разрешённых строк/проекций.

Старый запрос без параметров страницы сохраняет прежний полный ответ.
Порядок всегда стабилен (ID — дополнительный ключ). При фильтрации полей
используется готовая разрешённая проекция, а не скрытые поля SQLite.
"""
import datetime
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

ORG_FILTERS={'all','active','archived','confirmed-quality','unverified','absent','conflict'}
CO_FILTERS={'all','draft','submitted','returned','confirmed','archived','overdue','due-soon','unknown-date'}
ORG_SORT={'id','title','registry_number','inn','region','status','quality','archived'}
CO_SORT={'id','title','number','subject','organization','price','currency','end','execution_status','address','region','work_type','object_code','status','workflow','quality','version'}
QUALITY={'confirmed-quality':'подтверждено','unverified':'непроверено','absent':'отсутствует','conflict':'противоречие'}
TERMINAL={'исполнен','исполнено','расторгнут','расторгнуто','завершён','завершен','завершено','прекращён','прекращен','прекращено','отменён','отменен','отменено','completed','terminated','cancelled','canceled'}

def scalar(query,key,default):
    value=query.get(key,default)
    if isinstance(value,list):
        if len(value)!=1:raise ValueError('Неоднозначный параметр страницы')
        value=value[0]
    if type(value) not in (str,int):raise ValueError('Некорректный параметр страницы')
    return value

def day(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):return None
    try:return datetime.date.fromisoformat(value)
    except ValueError:return None

@dataclass(frozen=True)
class Page:
    limit:int
    offset:int
    sort:str
    order:str
    filter:str
    as_of:datetime.date
    section:str

    def fast(self,q):
        return not q and self.sort=='id' and self.filter=='all'

    def raw(self,rows):
        # Строки уже прошли проверку полномочий, порядок задан явно.
        rows=sorted(rows,key=lambda x:x['id'],reverse=self.order=='desc')
        return rows[self.offset:self.offset+self.limit],len(rows)

    def matches(self,item):
        f=self.filter
        if f=='all':return True
        if self.section=='organizations':
            if f in {'active','archived'}:return item.get('archived') is (f=='archived')
            return item.get('quality')==QUALITY[f]
        if f not in {'overdue','due-soon','unknown-date'}:return item.get('workflow')==f
        d=item.get('data',{})
        if item.get('workflow')!='confirmed' or 'end' not in d or str(d.get('execution_status' if self.section=='contracts' else 'status') or '').strip().casefold() in TERMINAL:return False
        end=day(d['end'])
        if f=='unknown-date':return end is None
        if end is None:return False
        if f=='overdue':return end<self.as_of
        return 0<=(end-self.as_of).days<=7

    def projected(self,items):
        filtered=[item for item in items if self.matches(item)]
        def val(item):return item[self.sort] if self.sort in item else item.get('data',{}).get(self.sort)
        known=[x for x in filtered if val(x) not in (None,'')]
        unknown=[x for x in filtered if val(x) in (None,'')]
        known.sort(key=lambda x:x['id'])
        known.sort(key=lambda x:sort_key(val(x),self.sort),reverse=self.order=='desc')
        ordered=known+sorted(unknown,key=lambda x:x['id'])
        return ordered[self.offset:self.offset+self.limit],len(ordered)

    def meta(self,total):
        nxt=self.offset+self.limit
        return {'total':total,'limit':self.limit,'offset':self.offset,'sort':self.sort,'order':self.order,'filter':self.filter,'next_offset':nxt if nxt<total else None}

def sort_key(value,key):
    if key in {'price','organization','version','id'}:
        try:
            n=Decimal(str(value))
            if n.is_finite():return (0,n)
        except InvalidOperation:pass
    parts=re.split(r'([0-9]+)',str(value).casefold())
    return (1,tuple((0,int(p)) if p.isascii() and p.isdigit() else (1,p) for p in parts))

def parse(query,section):
    if not any(k in query for k in ('limit','offset','sort','order','filter','as_of')):return None
    limit=int(scalar(query,'limit','25'));offset=int(scalar(query,'offset','0'))
    sort=scalar(query,'sort','id');order=scalar(query,'order','desc' if section=='organizations' else 'asc')
    filt=scalar(query,'filter','all')
    as_of=day(scalar(query,'as_of',datetime.datetime.now(datetime.timezone.utc).date().isoformat()))
    if not 1<=limit<=200 or not 0<=offset<=1000000 or sort not in (ORG_SORT if section=='organizations' else CO_SORT) or order not in {'asc','desc'} or filt not in (ORG_FILTERS if section=='organizations' else CO_FILTERS) or as_of is None:raise ValueError('Некорректная страница реестра')
    return Page(limit,offset,sort,order,filt,as_of,section)
