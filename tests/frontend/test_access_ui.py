"""Optional real-browser smoke of the access component's preview boundary."""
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
class AccessUISmoke(unittest.TestCase):
    def test_preview_before_wide_request(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
            page = browser.new_page()
            try:
                page.set_content('<main id="target"></main>')
                page.add_script_tag(path=str(web_file('access_ui.js')))
                page.evaluate('''() => {
                   window.calls=[];
                   const overview={capabilities:{manage:true,review:false,accept:false},accounts:[{login:'b',name:'Учебный сотрудник',role:'kau',active:true}],assignments:[],scope_options:[{kind:'registry',id:4,label:'Реестр №4'}],matrix:[],requests:[],notices:[],tasks:[],transfers:[],audit:[]};
                   return AccessUI.render(document.querySelector('#target'),{role:'uit',section:'access',api:async(path,method='GET',body)=>{calls.push({path,method,body});if(path.endsWith('/me'))return {login:'uit',role:'uit',roles:['uit']};if(path.endsWith('/overview'))return overview;if(path.endsWith('/preview'))return {valid:true,requires_approval:true,operations:['read'],fields:['title'],technical_matches:[{reg:4,id:20}],details:{overlapping_appointment_ids:[]}};return {id:1,state:'pending'};}});
                }''')
                page.get_by_role('tab',name='Назначения').click()
                page.get_by_role('button',name='Новое назначение').click()
                page.locator('[name="login"]').select_option('b')
                page.locator('[name="role"]').select_option('kau')
                page.locator('[name="scope_kind"]').select_option('registry')
                page.locator('[name="scope_id"]').select_option('4')
                page.locator('[name="start"]').fill('2026-12-24T12:00')
                page.locator('[name="end"]').fill('2027-01-31T12:00')
                page.locator('[name="reason"]').fill('Учебный запрос')
                page.get_by_role('button',name='Предпросмотр').click()
                page.get_by_role('heading',name='Предпросмотр назначения').wait_for()
                self.assertEqual(page.evaluate('calls.filter(x=>x.path.endsWith("/grant")).length'),0)
                self.assertEqual(page.get_by_role('button',name='Оформить назначение').count(),0)
                page.get_by_role('button',name='Запросить доступ к реестру').click()
                page.get_by_role('heading',name='Сотрудники и доступы').wait_for()
                equal=page.evaluate('JSON.stringify(calls.find(x=>x.path.endsWith("/preview")).body)===JSON.stringify(calls.find(x=>x.path.endsWith("/grant")).body)')
                self.assertTrue(equal)
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
