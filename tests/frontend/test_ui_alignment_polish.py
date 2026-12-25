"""Контракт единого синего оформления и браузерные проверки выравнивания.

Сценарий использует CSS и настоящую шапку проекта, упрощённые структуры
обычных фильтров и синтетические подписи. Никаких запросов к рабочей системе.
"""
from html.parser import HTMLParser
from pathlib import Path
import os
import re
import shutil
import unittest
from frontend_paths import web_file

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

CHROME = os.getenv('ORG_UI_CHROMIUM') or shutil.which('chromium') or shutil.which('google-chrome')
if CHROME == '/usr/bin/chromium' and not Path('/usr/lib/chromium/chromium').is_file():
    CHROME = None

FILTERS = ('c9-filters', 'm7-filterbar', 'w6-list-filter', 'f11-filter', 'registry5-filters',
           'risk-filter', 'p8-filter', 'ref13-filters')


def css(name):
    return web_file(name).read_text(encoding='utf-8')


def header_fixture():
    # Берём исходную разметку без копии и без изменения настоящих атрибутов.
    # Видимость и синтетические подписи задаются как после входа в систему.
    header = re.search(r'<header>.*?</header>', css('suite.html'), flags=re.S)
    if header is None:
        raise AssertionError('В рабочей оболочке нет шапки')
    return header.group(0)


class UIAlignmentContract(unittest.TestCase):
    def test_shell_blue_accent_is_consistent_in_both_shell_generations(self):
        for name in ('suite.css', 'workspace5.css', 'workspace6.css', 'access_ui.css', 'structure6.css'):
            with self.subTest(name=name):
                self.assertNotRegex(css(name), r'(?i)#(?:24727a|278b94|17666c|09636b|096b80|244f63|e2eeed|f8fbfa)\b')
        self.assertIn('--accent:#2468c9', css('suite.css'))
        self.assertIn('#0a8279', css('structure6.css'))  # Цвет линии функциональной ответственности — смысловой.
        self.assertIn('.tag.ok', css('suite.css'))  # Статусы сохраняют зелёный, не становятся синими.

    def test_filter_label_and_controls_share_bottom_edge(self):
        design = css('design.css')
        # Общий слой в конце каскада: все панели фильтров без нижнего отступа label,
        # все текстовые поля/кнопки — одинаковой высоты; checkbox/textarea не изменяем.
        label_rule = re.search(r'\.part05\s+:is\(([^)]+)\)\s*>\s*label\s*\{([^}]+)\}', design)
        self.assertIsNotNone(label_rule)
        for name in FILTERS:
            self.assertIn('.' + name, label_rule.group(1))
        self.assertRegex(label_rule.group(2), r'margin\s*:\s*0\s*[;}]?')
        self.assertIn('--control-height:40px', design)
        self.assertRegex(design, r'min-height\s*:\s*var\(--control-height\)')

    def test_browser_fixture_keeps_actual_header_and_icons(self):
        header = header_fixture()
        for control in ('menuToggle', 'workspaceSearch', 'pageHelpButton', 'part6NotificationButton', 'part6Unread', 'profileMenu', 'activeRoleHeader'):
            self.assertIn(f'id="{control}"', header)
        self.assertIn('class="chip"', header)
        self.assertGreaterEqual(header.count('<svg'), 5)

    def test_header_actions_do_not_depend_on_search_visibility(self):
        # Основное правило назначает явную колонку; narrow/mobile правила
        # меняют её только на своих контрольных ширинах.
        design = css('design.css')
        actions = re.search(r'\.part05\s+\.header-right\s*\{([^}]+)\}', design)
        self.assertIsNotNone(actions)
        self.assertRegex(actions.group(1), r'grid-column\s*:\s*3\b')
        self.assertRegex(actions.group(1), r'flex-wrap\s*:\s*nowrap\b')
        # На средних экранах скрытый поиск не должен растягивать единственную
        # оставшуюся grid-строку до минимальной высоты header.
        compact = re.search(r'@media \(max-width:1180px\)\s*\{\s*\.part05 header\s*\{([^}]+)\}', design)
        self.assertIsNotNone(compact)
        self.assertRegex(compact.group(1), r'align-content\s*:\s*start\b')


@unittest.skipUnless(sync_playwright and CHROME, 'Optional Chromium and Playwright unavailable')
class UIAlignmentBrowser(unittest.TestCase):
    def test_header_and_filter_rows_on_desktop_and_mobile(self):
        class Links(HTMLParser):
            styles = []
            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                if tag == 'link' and a.get('rel') == 'stylesheet':
                    self.styles.append(a['href'].lstrip('/'))
        parser = Links()
        parser.feed(css('suite.html'))
        styles = '\n'.join(css(name) for name in parser.styles)
        filter_markup = ''.join(f'<form id="{f}" class="{f}"><label>Поиск<input type="search"></label><label>Состояние<select><option>Все</option></select></label><button type="button" class="primary">Найти</button></form>' for f in FILTERS)
        markup = f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><style>{styles}</style></head>
        <body class="part05"><div class="workspace"><aside class="sidebar">Меню</aside><div class="main">{header_fixture()}
        <main class="content">{filter_markup}</main></div></div></body></html>'''
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME, args=['--no-sandbox'])
            page = browser.new_page()
            page.route('**/*', lambda route: route.abort())
            page.set_content(markup)
            # Состояние после успешного входа: реальные SVG, счётчик, профиль,
            # учебная метка и настоящая кнопка справки, без имитации API.
            page.evaluate("""() => {
              for (const id of ['workspaceSearch','pageHelpButton','part6NotificationButton','activeRoleHeader']) {
                document.getElementById(id).hidden = false;
              }
              document.getElementById('profileMenu').open = false;
              document.getElementById('pageTitle').textContent = 'Исторический справочник организаций';
              document.getElementById('activeRoleHeader').textContent = 'Заместитель председателя коллегиального органа';
              document.getElementById('part6Unread').textContent = '123';
            }""")
            try:
                for width in (1600, 1366, 1180, 1024, 800, 640, 390, 320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width':width, 'height':900})
                        page.locator('#workspaceSearch').evaluate('el => el.hidden=false')
                        page.locator('#part6NotificationButton').evaluate('el => el.hidden=false')
                        right = page.locator('.header-right').bounding_box()
                        page.locator('#workspaceSearch').evaluate('el => el.hidden=true')
                        right_hidden = page.locator('.header-right').bounding_box()
                        self.assertAlmostEqual(right['x'], right_hidden['x'], delta=1)
                        self.assertAlmostEqual(right['y'], right_hidden['y'], delta=1)
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
                        # Узкая роль скрывает и счётчик, но справка и профиль остаются доступны.
                        page.locator('#part6NotificationButton').evaluate('el => el.hidden=true')
                        for control in ('pageHelpButton', 'profileSummary'):
                            locator = page.locator('#'+control)
                            self.assertTrue(locator.is_visible())
                            box = locator.bounding_box()
                            self.assertGreaterEqual(box['x'], 0)
                            self.assertLessEqual(box['x'] + box['width'], width+1)
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
                        page.locator('#part6NotificationButton').evaluate('el => el.hidden=false')
                        page.locator('#workspaceSearch').evaluate('el => el.hidden=false')
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'))
                        if width >= 1366:
                            for f in FILTERS:
                                if f == 'p8-filter':
                                    continue  # В портфеле кнопки вынесены в отдельный ряд.
                                boxes = [page.locator('#'+f+' '+name).bounding_box() for name in ('input','select','button')]
                                self.assertLessEqual(max(x['height'] for x in boxes)-min(x['height'] for x in boxes), 1, f)
                                self.assertLessEqual(max(x['y']+x['height'] for x in boxes)-min(x['y']+x['height'] for x in boxes), 1, f)
            finally:
                browser.close()
