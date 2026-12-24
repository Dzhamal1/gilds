"""Файлы юридического дела: типизированное доказательство и точный SHA-256.

Сохраняются только локальные учебные материалы; при каждом использовании
проверяется принадлежность дела, допустимый тип и неизменность содержимого.
"""
import base64
import hashlib
from legal10_common import FILE_KINDS, MAX_FILE, exact, ident, txt
from organization import fail, now

def file_payload(d):
 exact(d,{'name','mime','content_b64'},{'kind'});name=txt(d['name'],'имя файла',120);kind=d.get('kind','manual_document');mime=d['mime'];b=d['content_b64']
 if kind not in FILE_KINDS or any(ch in name for ch in '/\\:\r\n\x00') or name in {'.','..'} or not isinstance(b,str) or len(b)>(MAX_FILE+2)//3*4:raise ValueError('Учебный файл')
 try:raw=base64.b64decode(b,validate=True)
 except (TypeError,ValueError):raise ValueError('Кодировка файла') from None
 if not 0<len(raw)<=MAX_FILE:raise ValueError('Размер учебного файла')
 if mime=='text/plain' and name.lower().endswith('.txt'):
  text=raw.decode('utf-8')
  if any(ord(x)<32 and x not in '\r\n\t' for x in text):raise ValueError('Недопустимый текстовый файл')
 elif mime=='application/pdf' and name.lower().endswith('.pdf') and raw.startswith(b'%PDF-') and b'%%EOF' in raw[-1024:]:pass
 else:raise ValueError('Только TXT/PDF')
 return kind,name,mime,raw
def save_file(c,case,u,d):
 kind,name,mime,raw=file_payload(d);sha=hashlib.sha256(raw).hexdigest()
 old=c.execute('SELECT id FROM legal10_files WHERE case_id=? AND kind=? AND name=? AND sha256=?',(case,kind,name,sha)).fetchone()
 if old:fail(409,'Доказательство уже зарегистрировано')
 return c.execute('INSERT INTO legal10_files(case_id,kind,name,mime,size,sha256,content,actor,stamp) VALUES(?,?,?,?,?,?,?,?,?)',(case,kind,name,mime,len(raw),sha,raw,u['login'],now())).lastrowid
def verify_file(c,case,id,kinds=None):
 r=c.execute('SELECT * FROM legal10_files WHERE id=? AND case_id=?',(ident(id),case)).fetchone()
 if not r:fail(404,'Доказательство недоступно')
 if kinds is not None and r['kind'] not in kinds:fail(409,'Тип документа не соответствует основанию')
 if len(r['content'])!=r['size'] or hashlib.sha256(r['content']).hexdigest()!=r['sha256']:fail(409,'Нарушена целостность доказательства')
 return dict(r)
def evidence_refs(c,case,ids):
 if not isinstance(ids,list) or not 1<=len(ids)<=40 or any(type(x) is not int for x in ids) or len(set(ids))!=len(ids):raise ValueError('Выберите конкретные доказательства')
 return [{k:x[k] for k in ('id','version','sha256','kind')} for x in (verify_file(c,case,id) for id in ids)]
def reverify(c,case,refs):
 for r in refs:
  f=verify_file(c,case,r['id'])
  if f['version']!=r['version'] or f['sha256']!=r['sha256'] or f['kind']!=r['kind']:fail(409,'Версия доказательства изменилась')

