"""Portable real Chromium/Edge acceptance of a freshly seeded isolated Part 5.

No browser dependency is installed. No existing profile or database is opened.
Exit 0 = exercised checks passed, 1 = failure, 2 = no usable browser.
Run from the package: python tests/browser/part5_browser_acceptance.py [--browser PATH].
"""
import contextlib, argparse
import base64
import hashlib
import json
import os
import pathlib
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import wizard

HTTP=urllib.request.build_opener(urllib.request.ProxyHandler({}))


def wait_for(fn, label, timeout=15):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        try:
            result=fn()
            if result:return result
        except (OSError,ValueError,RuntimeError,urllib.error.URLError):
            pass
        time.sleep(.07)
    raise AssertionError('Timeout: '+label)


def candidates(explicit=None):
    if explicit:return [pathlib.Path(explicit)]
    found=[]
    for name in ('msedge','chrome','google-chrome','chromium','chromium-browser'):
        path=shutil.which(name)
        if path:found.append(pathlib.Path(path))
    for base in (os.environ.get('PROGRAMFILES'),os.environ.get('PROGRAMFILES(X86)'),os.environ.get('LOCALAPPDATA')):
        if base:
            found.extend(pathlib.Path(base)/name for name in ('Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'))
    found.extend(pathlib.Path(p) for p in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge','/usr/lib/chromium/chromium'))
    return list(dict.fromkeys(x for x in found if x.is_file()))


class CDP:
    """Small loopback-only WebSocket client for Chrome DevTools Protocol."""
    def __init__(self,url):
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!='ws' or parsed.hostname not in ('localhost','127.0.0.1'):
            raise RuntimeError('DevTools must be on loopback')
        self.socket=socket.create_connection((parsed.hostname,parsed.port),timeout=15)
        self.stream=self.socket.makefile('rb')
        key=base64.b64encode(secrets.token_bytes(16)).decode()
        request=f'GET {parsed.path} HTTP/1.1\r\nHost: {parsed.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
        self.socket.sendall(request.encode('ascii'))
        status=self.stream.readline().decode('ascii','replace')
        headers={}
        while True:
            line=self.stream.readline().decode('ascii','replace').strip()
            if not line:break
            k,v=line.split(':',1);headers[k.lower()]=v.strip()
        expected=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        if ' 101 ' not in status or headers.get('sec-websocket-accept')!=expected:
            self.close();raise RuntimeError('Chrome DevTools WebSocket handshake rejected')
        self.next_id=0
        self.dialogs=[]
        self.exceptions=[]
    def close(self):
        self.stream.close();self.socket.close()
    def exact(self,n):
        data=self.stream.read(n)
        if len(data)!=n:raise RuntimeError('DevTools disconnected')
        return data
    def send(self,payload,opcode=1):
        mask=secrets.token_bytes(4);n=len(payload)
        if n<126:head=bytes((128|opcode,128|n))
        elif n<65536:head=bytes((128|opcode,254))+struct.pack('!H',n)
        else:head=bytes((128|opcode,255))+struct.pack('!Q',n)
        self.socket.sendall(head+mask+bytes(v^mask[i%4] for i,v in enumerate(payload)))
    def receive(self):
        bits=bytearray()
        while True:
            a,b=self.exact(2);n=b&127
            if n==126:n=struct.unpack('!H',self.exact(2))[0]
            elif n==127:n=struct.unpack('!Q',self.exact(8))[0]
            if n>32*1024*1024:raise RuntimeError('Oversized DevTools response')
            mask=self.exact(4) if b&128 else None
            value=self.exact(n)
            if mask:value=bytes(v^mask[i%4] for i,v in enumerate(value))
            op=a&15
            if op==8:raise RuntimeError('DevTools closed')
            if op==9:self.send(value,10);continue
            if op==10:continue
            bits.extend(value)
            if a&128:return json.loads(bits)
    def call(self,method,**params):
        self.next_id+=1;id=self.next_id
        self.send(json.dumps({'id':id,'method':method,'params':params}).encode())
        while True:
            message=self.receive()
            if message.get('id')==id:
                if message.get('error'):raise RuntimeError('DevTools command failed: '+method)
                return message.get('result',{})
            if message.get('method')=='Runtime.exceptionThrown':
                self.exceptions.append('JavaScript exception')
            if message.get('method')=='Page.javascriptDialogOpening':
                self.dialogs.append(message['params']['type'])
                # Test clicks that may trigger a confirm are asynchronous; do
                # not block Runtime.evaluate waiting for the browser dialog.
                self.next_id+=1
                self.send(json.dumps({'id':self.next_id,'method':'Page.handleJavaScriptDialog','params':{'accept':False}}).encode())
    def evaluate(self,expression):
        r=self.call('Runtime.evaluate',expression=expression,returnByValue=True,awaitPromise=True)
        if 'exceptionDetails' in r:raise RuntimeError('Browser evaluation failed')
        return r.get('result',{}).get('value')
    def key(self,key,code,number,modifiers=0):
        self.call('Input.dispatchKeyEvent',type='keyDown',key=key,code=code,windowsVirtualKeyCode=number,modifiers=modifiers)
        self.call('Input.dispatchKeyEvent',type='keyUp',key=key,code=code,windowsVirtualKeyCode=number,modifiers=modifiers)


def open_browser(paths,root):
    for index,path in enumerate(paths):
        profile=root/('browser-profile-'+str(index))
        profile.mkdir()
        args=[str(path),'--headless=new','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1',
              '--user-data-dir='+str(profile),'--no-first-run','--no-default-browser-check','--disable-sync',
              '--disable-background-networking','--disable-component-update','--disable-extensions',
              '--disable-features=OptimizationHints,MediaRouter,AutofillServerCommunication',
              '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1','--no-proxy-server',
              '--window-size=1280,900','about:blank']
        if sys.platform.startswith('linux') and os.geteuid()==0:args.append('--no-sandbox')
        try:proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:continue
        try:
            def port_file():
                if proc.poll() is not None:raise AssertionError('Browser exited before DevTools')
                portfile=profile/'DevToolsActivePort'
                if portfile.exists():return int(portfile.read_text().splitlines()[0])
            port=wait_for(port_file,'DevTools startup',timeout=15)
            tabs=json.load(HTTP.open(f'http://127.0.0.1:{port}/json/list',timeout=5))
            page=next(x for x in tabs if x.get('type')=='page')
            cdp=CDP(page['webSocketDebuggerUrl'])
            cdp.call('Page.enable');cdp.call('Runtime.enable')
            return proc,cdp
        except (OSError,RuntimeError,AssertionError,ValueError,StopIteration):
            stop_browser(proc)
    return None,None


def stop_browser(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)


def click(cdp,selector,label=None):
    s=json.dumps(selector)
    expr=f"(()=>{{const n=document.querySelector({s});if(!n||n.disabled)return false;n.click();return true}})()"
    wait_for(lambda:cdp.evaluate(expr),label or selector)

def button(cdp,text,root='#content'):
    t=json.dumps(text);r=json.dumps(root)
    expr=f"(()=>{{const e=document.querySelector({r});const n=e&&[...e.querySelectorAll('button')].find(x=>x.textContent.trim()=== {t}&&!x.disabled&&x.getClientRects().length);if(!n)return false;n.click();return true}})()"
    wait_for(lambda:cdp.evaluate(expr),text)

def fill(cdp,selector,value):
    q,v=map(json.dumps,(selector,value))
    if not cdp.evaluate(f"(()=>{{const n=document.querySelector({q});if(!n)return false;n.focus();n.value={v};n.dispatchEvent(new Event('input',{{bubbles:true}}));n.dispatchEvent(new Event('change',{{bubbles:true}}));return true}})()"):
        raise AssertionError('Missing field: '+selector)

def content_contains(cdp,term):
    return cdp.evaluate("document.querySelector('#content').innerText.includes("+json.dumps(term)+")")

def login(cdp,url,who):
    target=url+'/?acceptance='+secrets.token_hex(8)
    result=cdp.call('Page.navigate',url=target)
    assert not result.get('errorText'),'Navigation error'
    wait_for(lambda:cdp.evaluate('location.href==='+json.dumps(target)+"&&document.readyState==='complete'&&!!document.querySelector('#loginForm')&&!document.querySelector('#loginScreen').hidden"),'fresh login screen')
    fill(cdp,'#login',who['login']);fill(cdp,'#password',who['password']);click(cdp,'#loginForm button[type=submit],#loginForm button:not([type])')
    wait_for(lambda:cdp.evaluate("!document.querySelector('#workspace').hidden&&document.querySelector('#content').innerText.length>60"),'dashboard')
    assert cdp.evaluate("document.querySelector('#password').value===''"),'Password not cleared'

def logout(cdp):
    if cdp.evaluate("document.body.classList.contains('part05')&&!!document.querySelector('#workspaceExit')"):
        if not cdp.evaluate("document.querySelector('#profileMenu').open"):
            click(cdp,'#profileSummary')
        assert cdp.evaluate("document.querySelector('#workspaceExit').getClientRects().length>0"),'New logout not visible'
        click(cdp,'#workspaceExit')
    else:
        assert cdp.evaluate("document.querySelector('#logout').getClientRects().length>0"),'Logout not visible'
        click(cdp,'#logout')
    wait_for(lambda:cdp.evaluate("!document.querySelector('#loginScreen').hidden"),'logout')

def open_role_picker(cdp):
    if cdp.evaluate("!!document.querySelector('#profileMenu') && !document.querySelector('#profileMenu').open"):
        click(cdp,'#profileSummary')
    assert cdp.evaluate("document.querySelector('#roleSwitchButton').getClientRects().length>0"),'Role switch not visible'
    click(cdp,'#roleSwitchButton')


def search(cdp,text):
    fill(cdp,'#workspaceQuery',text)
    click(cdp,'#workspaceSearch button[type=submit]')
    wait_for(lambda:cdp.evaluate("!!document.querySelector('.w5-search-page .w5-result-count')"),'search results')
    # Wait for the new query, not stale previous results.
    wait_for(lambda:cdp.evaluate("document.querySelector('.w5-search-page input[name=query]')?.value==="+json.dumps(text)), 'current search query')
    return cdp.evaluate("Array.from(document.querySelectorAll('.w5-result strong'), n=>n.innerText)")

def dashboard(cdp):
    wait_for(lambda:cdp.evaluate("!!document.querySelector('.w5-dashboard .w5-registry')"),'role dashboard')
    assert cdp.evaluate("!!document.querySelector('.w5-date strong')"),'Missing data date'
    wait_for(lambda:cdp.evaluate("document.querySelectorAll('.w5-chart-row').length>0 && !!document.querySelector('.w5-plot-host svg,.w5-bar-svg,.w5-plot-svg')"),'rendered current chart')
    return int(cdp.evaluate("document.querySelectorAll('.w5-registry').length"))

def org_value(db,org_id,key):
    import sqlite3
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        return json.loads(conn.execute('SELECT data FROM entries WHERE id=?',(org_id,)).fetchone()[0]).get(key)

def screenshot(cdp,directory,role):
    # Clip only the dashboard. Sidebar account ID and hidden login form
    # are deliberately excluded, even though credentials are synthetic.
    bounds=cdp.evaluate("(()=>{const r=document.querySelector('.w5-dashboard').getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()")
    if not bounds or min(bounds['width'],bounds['height'])<=0:
        raise AssertionError('Dashboard screenshot bounds unavailable')
    result=cdp.call('Page.captureScreenshot',format='png',clip=bounds,captureBeyondViewport=True,fromSurface=True)
    data=base64.b64decode(result['data'],validate=True)
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):raise AssertionError('Invalid synthetic screenshot')
    with (directory/(role+'-dashboard.png')).open('xb') as f:f.write(data)

def exercise(cdp,url,db,creds,report,screenshot_dir=None):
    by_label=lambda label:next(x for x in creds if x['label']==label)
    import sqlite3
    with contextlib.closing(sqlite3.connect(db)) as conn:
        org_a=conn.execute('SELECT organization FROM member_accounts WHERE login=?',(by_label('Член А')['login'],)).fetchone()[0]
        org_b=conn.execute('SELECT organization FROM member_accounts WHERE login=?',(by_label('Член Б')['login'],)).fetchone()[0]
        title_a,title_b=(conn.execute('SELECT title FROM entries WHERE id=?',(id,)).fetchone()[0] for id in (org_a,org_b))
    for role,label in [('president','Президент'),('uit','УИТ'),('apu','АПУ А'),('kau','КАУ А'),('member','Член А')]:
        login(cdp,url,by_label(label));count=dashboard(cdp)
        report.append({'check':'dashboard','role':role,'registry_cards':count,'status':'pass'})
        if screenshot_dir is not None and role in ('president','kau'):
            screenshot(cdp,screenshot_dir,role)
            report.append({'check':'synthetic dashboard screenshot','role':role,'status':'pass'})
        result=search(cdp,title_b)
        if role=='president':assert title_b in result,'President cannot find organization B'
        else:assert title_b not in result,'Disallowed organization B in search'
        report.append({'check':'role-filtered search','role':role,'status':'pass'})
        if role=='president':
            # Real chart click and result navigation; at least one selectable
            # bucket must open a registry, not merely toggle an illustrative bar.
            click(cdp,'#nav [data-section="dashboard"]')
            dashboard(cdp)
            click(cdp,'.w5-chart-row:not(:disabled)')
            wait_for(lambda:cdp.evaluate("!document.querySelector('#content .w5-dashboard')&&document.querySelector('#content').innerText.length>60"),'chart drilldown')
            report.append({'check':'chart drilldown','status':'pass'})
        if role=='apu':
            result=search(cdp,title_a);assert title_a in result,'Own organization absent'
            click(cdp,'.w5-result')
            wait_for(lambda:content_contains(cdp,title_a),'open organization result')
            wait_for(lambda:cdp.evaluate("!![...document.querySelectorAll('#content button')].find(x=>x.textContent.trim()==='Редактировать')"),'editable organization')
            button(cdp,'Редактировать')
            wait_for(lambda:cdp.evaluate("!!document.querySelector('.org-form [name=email]')"),'edit form')
            before=org_value(db,org_a,'email');replacement='browser-test@training.invalid'
            fill(cdp,'.org-form [name=email]',replacement)
            fill(cdp,'.org-form [name=reason]','Учебная ручная проверка в браузере')
            time.sleep(.3)
            assert org_value(db,org_a,'email')==before,'Unsaved input persisted automatically'
            previous_dialogs=len(cdp.dialogs)
            click(cdp,'#nav [data-section="dashboard"]')
            wait_for(lambda:len(cdp.dialogs)>previous_dialogs,'unsaved navigation warning')
            assert cdp.evaluate("document.querySelector('.org-form [name=email]')?.value==="+json.dumps(replacement)),'Cancelled navigation lost unsaved edit'
            report.append({'check':'cancel unsaved navigation','status':'pass'})
            button(cdp,'Сохранить')
            wait_for(lambda:org_value(db,org_a,'email')==replacement,'manual save persisted')
            report.append({'check':'manual save and no autosave','status':'pass'})
        logout(cdp)
    login(cdp,url,by_label('АПУ А / КАУ Б'));dashboard(cdp)
    assert title_a in search(cdp,title_a)
    open_role_picker(cdp)
    wait_for(lambda:cdp.evaluate("!!document.querySelector('#dialog select')"),'role picker')
    fill(cdp,'#dialog select','kau')
    button(cdp,'Переключить','#dialog')
    wait_for(lambda:cdp.evaluate("!document.querySelector('#dialog').open&&!!document.querySelector('.w5-dashboard')"),'role switched')
    assert title_a not in search(cdp,title_a),'Stale permissions survived role switch'
    assert title_b in search(cdp,title_b),'New assigned scope unavailable'
    report.append({'check':'dual account role switch and search isolation','status':'pass'})
    click(cdp,'#nav [data-section="dashboard"]');dashboard(cdp)
    # Genuine keyboard navigation through browser input events.
    cdp.evaluate("document.querySelector('#workspaceQuery').focus()")
    cdp.key('Tab','Tab',9)
    assert cdp.evaluate("document.activeElement!==document.body&&document.activeElement.id!=='workspaceQuery'"),'Tab focus did not move'
    report.append({'check':'keyboard focus via CDP Tab','status':'pass'})
    cdp.call('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=False)
    wait_for(lambda:cdp.evaluate("window.innerWidth===390"),'narrow viewport')
    assert cdp.evaluate("document.documentElement.scrollWidth<=window.innerWidth+2"),'Whole page horizontal overflow at 390px'
    report.append({'check':'390px viewport, global horizontal overflow','status':'pass'})
    # CDP visual scale is magnification, not a browser toolbar zoom. Also
    # exercise reflow using a halved viewport (200% desktop zoom equivalent).
    cdp.call('Emulation.setDeviceMetricsOverride',width=640,height=450,deviceScaleFactor=2,mobile=False)
    wait_for(lambda:cdp.evaluate('window.innerWidth===640&&window.devicePixelRatio===2'),'200% equivalent reflow')
    assert cdp.evaluate("document.documentElement.scrollWidth<=window.innerWidth+2"),'Horizontal overflow at 200% equivalent'
    report.append({'check':'640px layout at device scale factor 2 (zoom-equivalent, not native toolbar zoom)','status':'pass'})
    cdp.call('Emulation.setPageScaleFactor',pageScaleFactor=2)
    if cdp.evaluate('window.visualViewport.scale>=1.9'):
        report.append({'check':'visual viewport magnified 2x','status':'pass'})
    else:
        report.append({'check':'visual viewport magnified 2x','status':'not-supported'})
    report.append({'check':'native browser toolbar zoom and visual taste','status':'not-checked'})
    cdp.call('Emulation.clearDeviceMetricsOverride')
    cdp.call('Emulation.setPageScaleFactor',pageScaleFactor=1)
    logout(cdp)
    assert not cdp.exceptions,'Unhandled JavaScript exception occurred'
    report.append({'check':'no Runtime JavaScript exceptions','status':'pass'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',help='Path to installed Chrome/Edge/Chromium executable')
    parser.add_argument('--screenshot-dir',type=pathlib.Path,help='Fresh directory under the OS temp folder, optional dashboard-only PNGs')
    args=parser.parse_args()
    screenshot_dir=None
    if args.screenshot_dir:
        screenshot_dir=args.screenshot_dir.resolve()
        temp_root=pathlib.Path(tempfile.gettempdir()).resolve()
        if temp_root not in screenshot_dir.parents or screenshot_dir.exists():
            parser.error('Screenshot directory must be a fresh directory within the OS temp folder')

    report=[]
    paths=candidates(args.browser)
    with tempfile.TemporaryDirectory(prefix='gilds-part5-browser-',ignore_cleanup_errors=True) as tmp:
        root=pathlib.Path(tmp)
        proc,cdp=open_browser(paths,root) if paths else (None,None)
        if not proc:
            print(json.dumps({'status':'not-run','reason':'No usable installed Chromium/Edge browser. No download attempted.'},ensure_ascii=False))
            return 2
        server=None;thread=None
        try:
            work=wizard.prepare(root/'isolated-training')
            db,creds=wizard.init_part5(work)
            import suite
            from http.server import ThreadingHTTPServer
            server=ThreadingHTTPServer(('127.0.0.1',0),suite.Handler)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url=f'http://127.0.0.1:{server.server_port}'
            if screenshot_dir is not None:screenshot_dir.mkdir(mode=0o700,parents=False,exist_ok=False)
            exercise(cdp,url,db,creds,report,screenshot_dir)
            print(json.dumps({'status':'pass','checks':report},ensure_ascii=False))
            return 0
        except Exception as exc:
            # Output assertion/check descriptions only; never dump pages,
            # tokens, requests, tracebacks, or generated login credentials.
            print(json.dumps({'status':'fail','error':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__,'checks':report},ensure_ascii=False))
            return 1
        finally:
            try:cdp.call('Browser.close')
            except Exception:pass
            cdp.close();stop_browser(proc)
            if server:
                server.shutdown();server.server_close()
            if thread:thread.join(timeout=5)

if __name__=='__main__':raise SystemExit(main())
