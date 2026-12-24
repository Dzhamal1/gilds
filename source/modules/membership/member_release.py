"""Additional acceptance-candidate operations; local synthetic data only."""
import member_next as n, member, app, security, portal, base64, sqlite3, time, threading

def bulk_invite(c,u,items):
 security.require(u)
 if not isinstance(items,list) or not 1<=len(items)<=500: raise ValueError('batch size')
 return [{'login':x['login'],'token':n.invite(c,u,x['org'],x['login'])} for x in items]

def documents(c,u,rid):
 allowed={r['id'] for r in n.requests(c,u)}
 if rid not in allowed: raise PermissionError()
 return [{'id':r['id'],'name':r['name'],'sha':r['sha'],'content':base64.b64encode(r['content']).decode()} for r in c.execute('SELECT * FROM member_documents WHERE request=?',(rid,))]

class Handler(n.Handler):
 def do_POST(self):
  if self.path not in ('/api/lk/bulk-invite','/api/lk/documents'):return super().do_POST()
  try:
   with app.connect() as c:
    u=self.user(c)
    if not u:return self.send(401,{'error':'Войдите'})
    d=self.body();c.execute('BEGIN IMMEDIATE')
    if self.path.endswith('bulk-invite'):
     result=bulk_invite(c,u,d['items']);security.log(c,u,'bulk_invite')
    else:result=documents(c,u,int(d['request']))
   return self.send(200,{'result':result})
  except PermissionError:return self.send(403,{'error':'Нет доступа'})
  except (ValueError,TypeError,KeyError,sqlite3.Error):return self.send(400,{'error':'Некорректные данные'})
init=n.init
