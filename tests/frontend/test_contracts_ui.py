"""Optional real-browser contract component smoke; no application/database starts."""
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

@unittest.skipUnless(sync_playwright and CHROME, 'Optional Chromium and Playwright unavailable')
class ContractsUISmoke(unittest.TestCase):
    def test_member_draft_and_shared_object(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
            page = browser.new_page()
            try:
                page.set_content('<main id="target"></main>')
                page.add_script_tag(path=str(web_file('contracts.js')))
                page.evaluate('''() => {
                  window.calls=[];window.moves=[];
                  const draft={id:1,title:'Учебный договор',version:1,workflow:'draft',quality:'непроверено',data:{organization:10,subject:'Работы',source:'Учебный файл'},capabilities:{edit:true,submit:true,link:true,upload:true},objects:[],history:[],requests:[],files:[]};
                  const shared={id:2,title:'Учебная школа',version:3,workflow:'confirmed',data:{address:'Учебный адрес'},capabilities:{},participants:[{title:'Альфа',role:'Подрядчик'},{title:'<img src=x onerror=alert(1)>',role:'Подрядчик'}],contracts:[{id:1,title:'Учебный договор',link_id:8}],history:[],requests:[],files:[]};
                  window.options={role:'member',token:'test-only',notify:()=>{},navigate:(...x)=>moves.push(x),api:async(path,method='GET',body)=>{calls.push({path,method,body});if(path.startsWith('/api/contracts?'))return {items:[],total:0,can_create:true,organizations:[{id:10,title:'Альфа'}]};if(path==='/api/contracts'&&method==='POST')return {...draft,title:body.title,data:body.data};if(path.endsWith('/submit'))return {...draft,version:2,workflow:'submitted',capabilities:{}};if(path==='/api/objects/2')return shared;return draft;}};
                  return ContractUI.render(document.querySelector('#target'),{...options,section:'contracts'});
                }''')
                page.get_by_role('button',name='Создать договор').click()
                page.locator('[name="title"]').fill('Учебный договор')
                page.locator('[name="organization"]').select_option('10')
                page.locator('[name="subject"]').fill('Работы')
                page.locator('[name="source"]').fill('Учебный файл')
                page.locator('[name="reason"]').fill('Учебный черновик')
                page.get_by_role('button',name='Сохранить',exact=True).click()
                page.get_by_role('heading',name='Учебный договор').wait_for()
                self.assertEqual(page.get_by_role('button',name='Подтвердить',exact=True).count(),0)
                page.get_by_role('button',name='Отправить на проверку').click()
                page.locator('[name="reason"]').fill('Представлены сведения')
                page.get_by_role('button',name='Отправить',exact=True).click()
                page.get_by_role('heading',name='Учебный договор').wait_for()
                self.assertEqual(page.get_by_role('button',name='Редактировать').count(),0)
                self.assertEqual(page.evaluate('calls.find(x=>x.path.endsWith("/submit")).body.version'),1)
                page.evaluate('() => ContractUI.render(document.querySelector("#target"),{...options,section:"objects",initialId:2})')
                page.get_by_role('tab',name='Участники').click()
                page.get_by_text('Альфа',exact=True).wait_for()
                self.assertEqual(page.locator('img').count(),0)
                self.assertEqual(page.get_by_role('button',name='Альфа').count(),0)
                page.get_by_role('tab',name='Договоры').click()
                page.get_by_role('button',name='Учебный договор').click()
                self.assertEqual(page.evaluate('moves.at(-1).slice(0,2)'),['contracts',1])
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
