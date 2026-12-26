"""Disposable worker QA: verify actual process restart without altering existing data."""
import json, os, pathlib, signal, sqlite3, subprocess, sys, time, urllib.error, urllib.request
root = pathlib.Path(sys.argv[1]).resolve()
work = root/'pilot-work-part13'
log = pathlib.Path(sys.argv[2]).resolve()
path = '/api/training-role-picker'

def call(base, url, body=None, token=None):
    h={'X-Guild-Training':'1','Origin':base,'Content-Type':'application/json'}
    if token: h['Authorization']='Bearer '+token
    req=urllib.request.Request(base+url, data=None if body is None else json.dumps(body).encode(),headers=h)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=30) as r:
        return json.load(r)

def start(stream):
    existing=(work/'journal.jsonl').read_text(encoding='utf-8').splitlines()
    p=subprocess.Popen([sys.executable,'-B',str(root/'wizard.py'),'--no-browser'],cwd=root,stdout=stream,stderr=subprocess.STDOUT)
    try:
        for i in range(600):
            lines=(work/'journal.jsonl').read_text(encoding='utf-8').splitlines()
            for line in lines[len(existing):]:
                try:item=json.loads(line)
                except ValueError:continue
                if item['event']=='start': return p,item['detail']
            if p.poll() is not None:raise AssertionError(f'launcher exited: {p.returncode}')
            time.sleep(.1)
        raise TimeoutError('launcher did not enter HTTP')
    except BaseException:
        if p.poll() is None:p.kill();p.wait(timeout=10)
        raise

def choices(base):
    data=call(base,path)['choices'];assert len(data)==80,len(data)
    for role in ('president','finance_operator','legal_counsel','assembly_secretary','applicant','member'):
        item=next(x for x in data if x['role']==role)
        token=call(base,path,{'id':item['id']})['token']
        assert call(base,'/api/suite/dashboard',token=token)['role_id']==role
        call(base,'/api/logout',{},token)
    return sorted((x['id'],x['role']) for x in data)

with log.open('w',encoding='utf-8') as stream:
    p,base=start(stream)
    try:
        first=choices(base)
        blocked=subprocess.run([sys.executable,'-B',str(root/'wizard.py'),'--prepare-only'],cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=15)
        assert blocked.returncode!=0,'second process must be rejected'
        print('LIVE_DUPLICATE_BLOCKED')
    finally:
        if p.poll() is None:p.kill()
        p.wait(timeout=10)
    assert p.poll() is not None
    assert (work/'wizard.lock').exists(),'forced-exit marker must remain to exercise recovery'
    p,base=start(stream)
    try:
        assert first==choices(base),'roles/IDs changed across restart'
        print('RESTART_80_ROLES_OK')
    finally:
        if p.poll() is None:
            if os.name=='nt':p.kill()
            else:p.send_signal(signal.SIGINT)
        p.wait(timeout=20)
    with sqlite3.connect(work/'pilot-part13.sqlite3') as c:
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        assert c.execute('SELECT count(*) FROM training_picker_people').fetchone()==(80,)
    again=subprocess.run([sys.executable,'-B',str(root/'wizard.py'),'--prepare-only'],cwd=root,stdout=stream,stderr=subprocess.STDOUT,timeout=30)
    assert again.returncode==0,again.returncode
    assert not (work/'wizard.lock').exists()
    print('RESTART_DB_PRESERVED_AND_PROCESS_EXIT_OK')
