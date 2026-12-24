"""Optional real-browser smoke of the workflow components; no real records/services."""
import os, shutil, unittest
from pathlib import Path
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
from frontend_paths import web_file
CHROME = os.getenv('ORG_UI_CHROMIUM') or shutil.which('chromium') or shutil.which('google-chrome')
if CHROME == '/usr/bin/chromium' and not Path('/usr/lib/chromium/chromium').is_file():
    CHROME = None

@unittest.skipUnless(sync_playwright and CHROME,'Optional Chromium and Playwright unavailable')
class Workspace6Browser(unittest.TestCase):
    def test_document_action_and_unread_notice(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1050,'height':760})
            try:
                page.set_content('<body class="part05"><main id="target" class="content"></main></body>')
                for name in ['suite.css','workspace5.css','workspace6.css']:
                    page.add_style_tag(path=str(web_file(name)))
                page.add_script_tag(path=str(web_file('workspace6.js')))
                page.evaluate('''() => {
                   window.calls=[];let d={id:1,title:'Учебное обращение',state:'new',kind:'incoming',version:1,body:'Учебный текст <img src=x onerror=alert(1)>',deadline:'2027-01-01',participants:{},links:[],versions:[],attachments:[],history:[],capabilities:{register:true}};
                   return Workspace6.render(document.querySelector('#target'),{section:'documents6',role:'apu',api:async(path,method='GET',body)=>{calls.push({path,method,body});if(path.startsWith('/api/documents6?'))return {items:[d],total:1,can_create:true};if(method==='POST')d={...d,state:'registered',number:'УЧ-2027-000001',version:2,capabilities:{}};return d;}});
                }''')
                page.get_by_role('button',name='Учебное обращение').click()
                page.get_by_text('Учебный текст <img src=x onerror=alert(1)>',exact=True).wait_for()
                self.assertEqual(page.locator('img').count(),0)
                page.get_by_role('button',name='Зарегистрировать').click()
                page.locator('[name="reason"]').fill('Учебная регистрация')
                page.get_by_role('button',name='Зарегистрировать').click()
                page.get_by_text('УЧ-2027-000001',exact=True).wait_for()
                self.assertEqual(page.evaluate('calls.find(x=>x.method==="POST").body.version'),1)
                page.set_viewport_size({'width':350,'height':700})
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
                page.evaluate('''() => {let read=false;return Workspace6.render(document.querySelector('#target'),{section:'notifications6',initialFilter:'unread',role:'member',api:async(path,method='GET')=>{if(method==='POST'){read=true;return {ok:true};}return {items:[{id:7,message:'Учебное уведомление',read}],unread:read?0:1};}});}''')
                page.get_by_role('button',name='Отметить прочитанным').click()
                page.get_by_text('Непрочитанные: 0',exact=True).wait_for()
                self.assertEqual(page.get_by_text('Учебное уведомление',exact=True).count(),0)
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
