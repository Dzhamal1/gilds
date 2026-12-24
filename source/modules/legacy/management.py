"""Read-only operational dashboard. Signals are not verified findings or sanctions."""
from layout import web_file
import app, portal, sed6, staff, json, datetime
from decimal import Decimal

def init(): sed6.init()
def dashboard(c,u,today=None):
 staff.require(u)
 if portal.ROLES[u['role']]['restricted']: raise PermissionError()
 today=today or datetime.date.today().isoformat()
 counts=[]; signals=[]
 def signal(r,reason): signals.append(dict(id=r['id'],registry=r['registry'],title=r['title'],source=r['source'],reason=reason,verification='Требует проверки'))
 for reg in (1,4,9,10,11,12,13,14,15,18,20,21,22,23,42):
  if not portal.allowed(c,u,reg):continue
  rows=c.execute('SELECT * FROM entries WHERE registry=? ORDER BY id',(reg,)).fetchall()
  counts.append(dict(registry=reg,name=app.S[reg]['name'],count=len(rows)))
  for r in rows:
   d=json.loads(r['data']); closed=r['status'] in ('Закрыт','Архив','Исполнено','Завершен','Завершён')
   if closed:continue
   if r['deadline'] and r['deadline']<today:signal(r,'Истёк срок карточки; проверить исполнение')
   if reg==4:
    if d.get('end') and d['end']<today:signal(r,'Истёк указанный срок договора; сверить действующий срок и исполнение')
    if d.get('previous_contract'):signal(r,'Есть связь с предыдущим договором; проверить повторную закупку')
   if reg==20 and 'accrued' in d and 'paid' in d and Decimal(d['accrued'])>Decimal(d['paid']):signal(r,'Начислено больше, чем оплачено; сверить бухгалтерию')
   if reg==11:signal(r,'Открытая карточка несоответствия; проверить устранение')
 return dict(role=portal.ROLES[u['role']]['name'],date=today,counts=counts,signals=signals,mode='Локальные правила; не заключение ИИ')
class Handler(sed6.Handler):
 def do_GET(self):
  if self.path=='/management':return self.send(200,web_file('management.html').read_bytes(),'text/html; charset=utf-8')
  if self.path!='/api/management':return super().do_GET()
  with app.connect() as c:
   u=self.user(c)
   if not u:return self.send(401,{'error':'Войдите'})
   try:return self.send(200,dashboard(c,u))
   except PermissionError:return self.send(403,{'error':'Нет доступа'})
