"""Optional browser smoke against the component's documented API contract."""
import os, shutil, unittest
from pathlib import Path
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from frontend_paths import web_file
CHROME = os.getenv('ORG_UI_CHROMIUM') or shutil.which('chromium') or shutil.which('google-chrome')
# This executor exposes a Chromium shell wrapper even when its binary is not mounted.
if CHROME == '/usr/bin/chromium' and not Path('/usr/lib/chromium/chromium').is_file():
    CHROME = None

@unittest.skipUnless(sync_playwright and CHROME, 'Optional Chromium and Playwright unavailable')
class OrganizationUISmoke(unittest.TestCase):
    def test_profile_and_ordinary_edit(self):
        self.assertTrue(web_file('org.js').is_file(), 'Organization UI component not implemented yet')
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
            page = browser.new_page()
            try:
                page.set_content('<main id="target"></main>')
                page.add_script_tag(path=str(web_file('org.js')))
                page.evaluate('''() => {
                    const detail={id:1,title:'Учебная организация А',version:1,status:'Новое',quality:'confirmed',archived:false,data:{inn:'123',registry_number:'DEMO',subject_type:'organization',director:'Учебный руководитель',director_position:'Директор',level_vv:1,level_odo:2,dues:[{period:'2027',accrued:'10',paid:'0'}],nrs:[{nrs_number:'DEMO-NRS',specialty:'Строительство'}],address:'Учебный адрес'},capabilities:{edit:true,upload:true,request:true},history:[],files:[],requests:[]};
                    window.calls=[];window.demo=detail;
                    window.options={role:'apu',token:'test-only',notify:()=>{},api:async(path,method='GET',body)=>{calls.push({path,method,body});if(path.startsWith('/api/organizations?'))return {items:[detail],total:1,can_create:true};if(path.endsWith('/edit')){if(!body.reason)throw Error('Missing reason');return {...detail,version:2,data:{...detail.data,address:body.changes.address}};}return detail;}};
                    return OrganizationUI.render(document.querySelector('#target'),options);
                }''')
                page.get_by_role('button',name='Учебная организация А').click()
                page.get_by_role('tab',name='Руководитель').click()
                page.get_by_text('Учебный руководитель',exact=True).wait_for()
                page.get_by_role('tab',name='Взносы').click()
                page.get_by_text('2027',exact=True).wait_for()
                page.get_by_role('tab',name='НРС').click()
                page.get_by_text('DEMO-NRS',exact=True).wait_for()
                page.get_by_role('button',name='Редактировать').click()
                page.get_by_label('Адрес',exact=True).fill('Новый учебный адрес')
                self.assertEqual(page.get_by_label('Уровень ответственности КФ ВВ',exact=True).count(),0)
                page.get_by_label('Основание изменения',exact=False).fill('Учебное подтверждение')
                page.get_by_role('button',name='Сохранить',exact=True).click()
                page.get_by_text('Новый учебный адрес',exact=True).wait_for()
                edit=page.evaluate('calls.find(x=>x.path.endsWith("/edit"))')
                self.assertEqual(edit['body']['version'],1)
                self.assertEqual(edit['body']['changes'],{'address':'Новый учебный адрес'})
                self.assertEqual(page.locator('script').count(),1)
            finally:
                browser.close()

    def test_member_has_no_edit_or_protected_requests(self):
        self.assertTrue(web_file('org.js').is_file(), 'Organization UI component not implemented yet')
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
            page=browser.new_page()
            try:
                page.set_content('<main id="target"></main>')
                page.add_script_tag(path=str(web_file('org.js')))
                page.evaluate('''() => {
                  let detail={id:3,title:'<img src=x onerror=alert(1)>',version:1,data:{inn:'DEMO-A'},capabilities:{edit:false,upload:false,request:true},history:[],files:[],requests:[]};window.calls=[];
                  return OrganizationUI.render(document.querySelector('#target'),{role:'member',token:'test-only',notify:()=>{},api:async(path,method='GET',body)=>{calls.push({path,method,body});return path.includes('?')?{items:[detail],can_create:false,total:1}:detail;}});
                }''')
                page.get_by_role('button',name='<img src=x onerror=alert(1)>').click()
                self.assertEqual(page.locator('img').count(),0)
                self.assertEqual(page.get_by_role('button',name='Редактировать').count(),0)
                self.assertEqual(page.get_by_role('button',name='Создать организацию').count(),0)
                page.get_by_role('button',name='Подать заявку').click()
                self.assertEqual(page.locator('select[name="kind"] option').count(),1)
                self.assertEqual(page.locator('select[name="kind"]').input_value(),'correction')
                page.get_by_label('Описание заявки',exact=False).fill('Исправить данные')
                page.get_by_role('button',name='Отправить заявку').click()
                page.get_by_role('heading',name='<img src=x onerror=alert(1)>').wait_for()
                value=page.evaluate('calls.find(x=>x.path.endsWith("/request"))')
                self.assertEqual(value['body']['kind'],'correction')
                self.assertEqual(value['body']['version'],1)
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
