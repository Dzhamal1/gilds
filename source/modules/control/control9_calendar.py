"""КК: чистые учебные календарные вычисления и интервал планирования.

Пн–Пт без праздников: не нормативный производственный календарь.
"""
import calendar,datetime as dt
from access import stamp

POLICY={'id':'S2-v1','source':'Регламент №411 от 20.10.2026, п.3.3–3.4','interval_years':{1:3,2:3,3:2,4:2,5:1,6:1},'local_only':True,'calendar':'Учебный календарь Пн–Пт без производственных праздников; отдельные источники/коллизии сохраняются'}

def plus_month(day):
 y=day.year+(day.month==12);m=1 if day.month==12 else day.month+1
 return dt.date(y,m,min(day.day,calendar.monthrange(y,m)[1]))

def business_days(a,b):
 if b<a:return 0
 total=(b-a).days;weeks,rest=divmod(total,7);return weeks*5+sum((a+dt.timedelta(days=i)).weekday()<5 for i in range(1,rest+1))

def timing(r):
 if r['procedure']=='camera':return {'source':'S2 №411 п.4.3','required':10 if r['origin']=='planned' else 3,'unit':'working_days','calendar':POLICY['calendar'],'other_sources':['S1 п.6.1/6.5','S3 №406 п.9.2.2.3'], 'urgent_exception':'Не моделируется без отдельного основания'}
 return {'source':'S1 п.6.1/6.5','required':10 if r['origin']=='planned' else 24,'unit':'working_days' if r['origin']=='planned' else 'hours','calendar':POLICY['calendar'],'other_sources':['S3 №406 п.9.2.2.3'],'note':'Для плановой S1 вид дней не уточнён; консервативная учебная политика, не правовой вывод'}

def add_years(day,n):
 try:return day.replace(year=day.year+n)
 except ValueError:return day.replace(year=day.year+n,day=28)

def minutes(a,b):return int((dt.datetime.fromisoformat(b)-dt.datetime.fromisoformat(a)).total_seconds()//60)

def add_minutes(a,n):return stamp((dt.datetime.fromisoformat(a)+dt.timedelta(minutes=n)).isoformat())
