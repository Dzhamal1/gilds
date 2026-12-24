"""Optional actual-browser smoke for the workspace chart/search components."""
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
class Workspace5Browser(unittest.TestCase):
    def test_scoped_chart_and_search(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1050,'height':760})
            try:
                page.set_content('<body class="part05"><main id="target" class="content"></main></body>')
                page.add_style_tag(path=str(web_file('suite.css')))
                page.add_style_tag(path=str(web_file('workspace5.css')))
                page.add_script_tag(path=str(web_file('suite-sections.js')))
                page.add_script_tag(path=str(web_file('workspace5_plots.js')))
                page.add_script_tag(path=str(web_file('workspace5.js')))
                page.evaluate('''() => {
                  window.moves=[];
                  const d={as_of:'2026-12-24',role:'kau',registries:[{section:'contracts',title:'Договоры',count:3}],metrics:[{label:'Срок неизвестен',value:null,section:'contracts',note:'Нет данных'}],charts:[{title:'Договоры по состоянию',section:'contracts',buckets:[{label:'Черновики',value:2,filter:'draft'},{label:'На проверке',value:1,filter:'submitted'},{label:'Возвращённые',value:0,filter:'returned'}]}],notes:['Риски — следующая часть']};
                  return Workspace5.renderDashboard(document.querySelector('#target'),{api:async()=>d,navigate:(...x)=>moves.push(x),role:'kau'});
                }''')
                page.get_by_text('24.12.2026',exact=True).wait_for()
                self.assertGreaterEqual(page.locator('.w5-bar-svg').count(),3)
                page.get_by_role('button',name='Черновики: 2, открыть выборку').click()
                self.assertEqual(page.evaluate('moves.at(-1)'),['contracts',None,None,'draft'])
                page.set_viewport_size({'width':350,'height':700})
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
                page.evaluate('''() => Workspace5.renderSearch(document.querySelector('#target'),{query:'Д-01',api:async()=>({total:1,items:[{section:'contracts',id:10,title:'<img src=x onerror=alert(1)>',subtitle:'Учебный договор'}]}),navigate:(...x)=>moves.push(x)})''')
                page.get_by_text('<img src=x onerror=alert(1)>',exact=True).wait_for()
                self.assertEqual(page.locator('img').count(),0)
                page.get_by_role('button',name='<img src=x onerror=alert(1)> Учебный договор').click()
                self.assertEqual(page.evaluate('moves.at(-1).slice(0,2)'),['contracts',10])
            finally:
                browser.close()

if __name__=='__main__':unittest.main()
