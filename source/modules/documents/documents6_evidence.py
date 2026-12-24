"""СЭД: типы вложений, неизменная опись и хэш утверждения.

Проверки байтов/имени не выполняют документ и не открывают его во внешней
программе. Все допустимые формы evidence проходят те же проверки SHA.
"""
import hashlib,io,json,stat,struct,zipfile,zlib
from pathlib import PurePosixPath
from organization import fail,j
from documents6_model import (
    MIME_EXT, OFFICE, ident, exact, member_versions,
    file_visible
)
from documents6_policy import (
    access_read
)

def _proof_from_rows(c,r,cv,file_rows):
    v=c.execute('SELECT * FROM doc_versions6 WHERE doc_id=? AND version=?',(r['id'],cv)).fetchone()
    if not v:fail(409,'Версия недоступна')
    original=hashlib.sha256(j({'title':v['title'],'body':v['body']}).encode()).hexdigest()
    if original!=v['sha256']:fail(409,'Нарушена целостность версии')
    files=[]
    for f in file_rows:
        if f['doc_id']!=r['id'] or f['content_version']!=cv:fail(409,'Файл не относится к версии документа')
        if hashlib.sha256(f['content']).hexdigest()!=f['sha256'] or len(f['content'])!=f['size']:fail(409,'Нарушена целостность файла')
        files.append({'id':f['id'],'sha256':f['sha256'],'size':f['size'],'name':f['name'],'visibility':f['visibility']})
    recipient=json.loads(v['recipient']) if v['state']=='approved' and v['recipient'] else r['recipient'] if v['state']!='approved' else None
    digest=hashlib.sha256(j({'version':v['version'],'sha256':original,'files':files,'recipient':recipient}).encode()).hexdigest()
    if v['state']=='approved' and v['proof_sha256']!=digest:fail(409,'Нарушена целостность утверждённой версии')
    return digest

def proof(c,r,content_version=None):
    cv=r['content_version'] if content_version is None else content_version
    files=c.execute('SELECT * FROM doc_files6 WHERE doc_id=? AND content_version=? ORDER BY id',(r['id'],cv))
    return _proof_from_rows(c,r,cv,files)

def checked_version_files(c,r,content_version):
    """Загрузить и проверить опись одной версии ровно один раз за чтение.

    Даже скрытый файл входит в хэш утверждённой версии; проверяем всю опись,
    но наружу выдаём только отдельно разрешённые вложения.
    """
    rows=c.execute('SELECT * FROM doc_files6 WHERE doc_id=? AND content_version=? ORDER BY id',(r['id'],content_version)).fetchall()
    _proof_from_rows(c,r,content_version,rows)
    return rows

def proof_options(c,u,r):
    if not access_read(c,u,r):return []
    cv=r['content_version'];v=c.execute("SELECT 1 FROM doc_versions6 WHERE doc_id=? AND version=? AND state='approved'",(r['id'],cv)).fetchone()
    if not v:return []
    visible_ids={x['version'] for x in member_versions(c,u,r)} if u['role']=='member' else None
    return [{'doc_id':r['id'],'content_version':cv,'file_id':f['id'],'name':f['name'],'sha256':f['sha256']} for f in c.execute('SELECT id,name,sha256,visibility,content_version FROM doc_files6 WHERE doc_id=? AND content_version=? ORDER BY id',(r['id'],cv)) if file_visible(c,u,r,f,visible_ids)]

def regulated_proof(c,u,r,claim):
    exact(claim,{'doc_id','content_version','file_id'},{'name','sha256','proof_sha256'})
    if not r or not access_read(c,u,r) or ident(claim['doc_id'])!=r['id']:fail(404,'Документ доказательства недоступен')
    cv=ident(claim['content_version']);fid=ident(claim['file_id'])
    if cv!=r['content_version']:fail(409,'Версия доказательства устарела')
    v=c.execute("SELECT 1 FROM doc_versions6 WHERE doc_id=? AND version=? AND state='approved'",(r['id'],cv)).fetchone()
    if not v:fail(409,'Нужна утверждённая учебная версия доказательства')
    f=file_row(c,u,r,fid)
    if f['content_version']!=cv:fail(409,'Файл не относится к текущей утверждённой версии')
    result={'doc_id':r['id'],'content_version':cv,'file_id':fid,'name':f['name'],'sha256':f['sha256'],'proof_sha256':proof(c,r,cv)}
    if any(k in claim and claim[k]!=result[k] for k in ('name','sha256','proof_sha256')):fail(409,'Доказательство изменилось')
    return result

def verify_png(b):
    if not b.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Сигнатура PNG')
    pos=8;first=True;ended=False
    while pos+12<=len(b):
        size=struct.unpack('>I',b[pos:pos+4])[0];end=pos+12+size
        if end>len(b):raise ValueError('Повреждён PNG')
        kind=b[pos+4:pos+8];payload=b[pos+8:pos+8+size]
        if zlib.crc32(kind+payload)&0xffffffff!=int.from_bytes(b[pos+8+size:end],'big'):raise ValueError('Нарушена целостность PNG')
        if first and (kind!=b'IHDR' or size!=13):raise ValueError('Заголовок PNG')
        first=False;pos=end
        if kind==b'IEND':ended=size==0 and pos==len(b);break
    if not ended:raise ValueError('Повреждён PNG')

def verify_office(b,ext):
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            rows=z.infolist()
            if not rows or len(rows)>256 or sum(x.file_size for x in rows)>4*1024*1024:raise ValueError('Превышен размер офисного контейнера')
            names=set()
            for x in rows:
                n=x.filename;path=PurePosixPath(n);lower=n.casefold()
                if not n or path.is_absolute() or '..' in path.parts or '\\' in n or ':' in n or n in names or x.flag_bits&1 or x.compress_type not in {zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED} or stat.S_ISLNK(x.external_attr>>16):raise ValueError('Небезопасный офисный контейнер')
                if 'vbaproject' in lower or 'macros' in lower or lower.endswith(('.exe','.dll','.bat','.cmd','.js','.vbs','.ps1','.xlsm','.docm','.pptm')):raise ValueError('Макроформаты и исполняемые вложения запрещены')
                names.add(n)
            if '[Content_Types].xml' not in names or OFFICE[ext] not in names or z.testzip() is not None:raise ValueError('Повреждён офисный контейнер')
            ct=z.read('[Content_Types].xml').lower()
            wanted={'.docx':b'wordprocessingml.document.main+xml','.xlsx':b'spreadsheetml.sheet.main+xml','.pptx':b'presentationml.presentation.main+xml'}[ext]
            if wanted not in ct or any(x in ct for x in (b'macroenabled',b'vbaproject',b'<!doctype',b'<!entity')):raise ValueError('Неверный офисный формат')
    except (zipfile.BadZipFile,RuntimeError,NotImplementedError,OSError) as exc:raise ValueError('Повреждён офисный контейнер') from exc

def verify_file(name,mime,contents):
    if any(ch in name for ch in '/\\:\r\n\x00') or name in ('.','..') or any(ord(ch)<32 for ch in name):raise ValueError('Небезопасное имя файла')
    ext=MIME_EXT.get(mime)
    if not ext or not (name.lower().endswith(ext) or mime=='image/jpeg' and name.lower().endswith('.jpeg')):raise ValueError('Тип файла не соответствует имени')
    if ext=='.txt':
        v=contents.decode('utf-8')
        if any(ord(x)<32 and x not in '\r\n\t' for x in v):raise ValueError('Недопустимый TXT')
    elif ext=='.pdf':
        if not contents.startswith(b'%PDF-') or b'%%EOF' not in contents[-1024:]:raise ValueError('Сигнатура PDF')
    elif ext=='.png':verify_png(contents)
    elif ext=='.jpg':
        if len(contents)<4 or not contents.startswith(b'\xff\xd8\xff') or not contents.endswith(b'\xff\xd9'):raise ValueError('Сигнатура JPEG')
    else:verify_office(contents,ext)

def file_row(c,u,r,id):
    f=c.execute('SELECT * FROM doc_files6 WHERE doc_id=? AND id=?',(r['id'],id)).fetchone()
    if not f or not file_visible(c,u,r,f):fail(404,'Файл недоступен')
    if len(f['content'])!=f['size'] or hashlib.sha256(f['content']).hexdigest()!=f['sha256']:fail(409,'Нарушена целостность файла')
    proof(c,r,f['content_version'])
    return f
