"""Optional real-browser shell acceptance, isolated fixture (no live server or credentials)."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from html.parser import HTMLParser
try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    sync_playwright = None

from frontend_paths import TEST_FRONTEND, web_file
from dev_node import clean_node_env, node_for_test
CHROME = os.getenv('ORG_UI_CHROMIUM') or shutil.which('chromium') or shutil.which('google-chrome')
if CHROME == '/usr/bin/chromium' and not Path('/usr/lib/chromium/chromium').is_file():
    CHROME = None

class EmployeeNavigationDOM(unittest.TestCase):
    def test_sidebar_search_shortcuts_and_session_reset(self):
        result = subprocess.run(
            [node_for_test(self), str(TEST_FRONTEND / "test_design_shell_ui.js")],
            capture_output=True, encoding="utf-8", text=True, timeout=30, env=clean_node_env())
        self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)


class LoginFormContract(unittest.TestCase):
    def test_native_login_fallback_does_not_send_credentials_in_url(self):
        forms = []
        class Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                values = dict(attrs)
                if tag == 'form' and values.get('id') == 'loginForm':
                    forms.append(values)
        Parser().feed(web_file('suite.html').read_text(encoding='utf-8'))
        self.assertEqual(len(forms), 1)
        # Без JS браузер по умолчанию использует GET. Пароль не должен
        # появляться в адресной строке; не-JSON POST сервер отклоняет.
        self.assertEqual(forms[0].get('method', 'get').lower(), 'post')
        self.assertEqual(forms[0].get('action'), '/api/login')


@unittest.skipUnless(sync_playwright and CHROME, 'Optional Chromium and Playwright unavailable')
class DesignShellBrowser(unittest.TestCase):
    def test_shell_login_navigation_and_responsive(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1366,'height':860})
            auth = {'role':'apu', 'posts':0}
            roles = {'apu':'АПУ','kau':'КАУ'}
            # Every network path is intercepted. Only static source assets and a synthetic
            # scoped API fixture are served, never real data or a live authentication system.
            def serve(route):
                url = route.request.url
                if not url.startswith('https://guild-shell.test/'):
                    return route.abort()
                path = url.split('https://guild-shell.test',1)[1].split('?',1)[0]
                if path == '/':
                    return route.fulfill(content_type='text/html', body=web_file('suite.html').read_text(encoding='utf-8').replace('<body>','<body data-mode="part05" class="part05">',1))
                if path.startswith('/api/'):
                    status=200
                    if path=='/api/login':
                        auth['posts']+=1
                        if json.loads(route.request.post_data or '{}').get('password')!='synthetic-password':
                            status=403; data={'error':'Неверные данные'}
                        else: data={'token':'fixture-apu'}
                    elif path=='/api/suite/dashboard':
                        data={'part02':True,'part03':True,'part04':True,'part05':True,'part06':True,'role_id':auth['role'],'role':roles[auth['role']],'login':'fixture-user'}
                    elif path=='/api/workspace5/dashboard':
                        data={'as_of':'2026-12-24','role':auth['role'],'part06':True,'registries':[{'section':'organizations','title':'Организации','count':1},{'section':'my-access','title':'Мои назначения','count':1},{'section':'notifications6','title':'Уведомления','count':1}],'metrics':[],'charts':[],'notes':[],'unread':1,'action_count':0,'action_items':[]}
                    elif path=='/api/workspace5/analytics':
                        data={'as_of':'2026-12-24','period':'current','direction':'all','directions':[],'charts':[],'series':[],'notes':[]}
                    elif path=='/api/access/me': data={'role':auth['role'],'roles':['apu','kau']}
                    elif path=='/api/access/switch':
                        auth['role']=json.loads(route.request.post_data or '{}')['role']; data={'token':'fixture-'+auth['role']}
                    elif path=='/api/logout': data={'ok':True}
                    else: status=404; data={'error':'Незапланированный путь'}
                    return route.fulfill(status=status,content_type='application/json',body=json.dumps(data,ensure_ascii=False))
                try:
                    asset = web_file(path.removeprefix('/'))
                except (KeyError, ValueError, OSError):
                    return route.fulfill(status=404,body='')
                if asset.suffix in ('.js','.css'):
                    return route.fulfill(path=str(asset),content_type='text/javascript' if asset.suffix=='.js' else 'text/css')
                route.fulfill(status=404,body='')
            page.route('**/*',serve)
            def login():
                page.locator('#login').fill('fixture-user'); page.locator('#password').fill('synthetic-password')
                page.locator('#loginSubmit').click(); page.locator('#workspace').wait_for(state='visible')
                page.locator('#nav [data-section=organizations]').wait_for(state='visible')
            def no_overflow():
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
            try:
                page.goto('https://guild-shell.test/')
                self.assertTrue(page.locator('#loginBlueprint').is_visible())
                self.assertEqual(page.locator('#loginForm').evaluate("el=>getComputedStyle(el).borderTopWidth"),'0px')
                page.locator('#loginPasswordToggle').click(); self.assertEqual(page.locator('#password').get_attribute('type'),'text')
                page.locator('#loginPasswordToggle').click(); self.assertEqual(page.locator('#password').get_attribute('type'),'password')
                page.locator('#login').fill('fixture-user'); page.locator('#password').fill('wrong'); page.locator('#password').press('Enter')
                expect(page.locator('#loginError')).to_have_text('Неверные данные')
                self.assertEqual(auth['posts'],1); self.assertTrue(page.locator('#loginSubmit').is_enabled())
                login(); no_overflow()
                menu_search = page.get_by_role('searchbox', name='Поиск по разделам меню')
                expect(menu_search).to_be_visible()
                menu_search.fill('ОРГАН')
                expect(page.locator('#nav [data-section=organizations]')).to_be_visible()
                expect(page.locator('#nav [data-section=dashboard]')).to_be_hidden()
                # Свернув меню во время поиска, получаем полный набор пиктограмм.
                page.locator('#sidebarToggle').click()
                expect(menu_search).to_be_hidden()
                expect(page.locator('#nav [data-section=dashboard]')).to_be_visible()
                no_overflow()
                page.locator('#sidebarToggle').click()
                expect(menu_search).to_have_value('')
                self.assertEqual(round(page.locator('#workspaceSidebar').bounding_box()['width']),240)
                page.locator('#sidebarToggle').click(); self.assertEqual(round(page.locator('#workspaceSidebar').bounding_box()['width']),64)
                page.reload(); login(); self.assertEqual(round(page.locator('#workspaceSidebar').bounding_box()['width']),64)
                page.locator('#sidebarToggle').click(); self.assertEqual(round(page.locator('#workspaceSidebar').bounding_box()['width']),240)
                page.locator('#nav [data-nav-pin=true]').click()
                expect(page.locator('#nav [data-quick-kind=pinned][data-quick-section=dashboard]')).to_be_visible()
                self.assertEqual(page.locator('#nav [data-nav-pin=true]').get_attribute('aria-pressed'),'true')
                page.locator('#profileSummary').click(); self.assertTrue(page.locator('#roleSwitchButton').is_visible())
                page.locator('#roleSwitchButton').focus(); page.keyboard.press('Escape')
                self.assertEqual(page.evaluate('document.activeElement.id'),'profileSummary'); self.assertFalse(page.locator('#roleSwitchButton').is_visible())
                page.locator('#profileSummary').click(); page.locator('#roleSwitchButton').click()
                page.locator('#dialog select').select_option('kau'); page.locator('#dialog').get_by_role('button',name='Переключить').click()
                expect(page.locator('#activeRoleHeader')).to_have_text('КАУ')
                expect(page.locator('#nav [data-quick-kind=pinned]')).to_have_count(0)
                for width in (640,390):
                    page.set_viewport_size({'width':width,'height':844}); no_overflow()
                    self.assertFalse(page.locator('#nav [data-section=dashboard]').is_visible())
                    page.locator('#menuToggle').click(); page.locator('#nav [data-section=dashboard]').wait_for(state='visible')
                    self.assertTrue(page.locator('#workspaceMain').evaluate('el=>el.inert'))
                    expect(menu_search).to_be_visible()
                    expect(menu_search).to_be_focused()
                    page.keyboard.press('Escape'); page.locator('#nav [data-section=dashboard]').wait_for(state='hidden')
                    self.assertEqual(page.evaluate('document.activeElement.id'),'menuToggle')
                page.locator('#profileSummary').click(); page.locator('#workspaceExit').click(); page.locator('#loginForm').wait_for(state='visible'); no_overflow()
                self.assertEqual(page.evaluate('document.activeElement.id'),'login')
            finally:
                browser.close()

if __name__=='__main__': unittest.main()
