"""Organization and contract navigation follows the shared blue palette.

These are static stylesheet contracts; interactive flow tests remain in the
corresponding UI test modules. Semantic warnings/errors must stay distinct.
"""
import re
import unittest
from frontend_paths import web_file


def declaration(css, selector, name):
    match = re.search(re.escape(selector) + r'\s*\{([^{}]+)\}', css)
    if match is None:
        raise AssertionError(f'No rule for {selector}')
    result = re.search(r'(?:^|;)\s*' + re.escape(name) + r'\s*:\s*([^;]+)', match.group(1).strip())
    if result is None:
        raise AssertionError(f'No {name} in {selector}')
    return re.sub(r'\s+', '', result.group(1))


class ModuleBluePalette(unittest.TestCase):
    def test_selected_tabs_and_keyboard_focus_use_blue_tokens(self):
        for name, prefix in [('org.css', 'org'), ('contracts.css', 'ctr')]:
            with self.subTest(asset=name):
                css = web_file(name).read_text(encoding='utf-8')
                active = f'.{prefix}-tab[aria-selected=true]'
                focus = ','.join(f'.{prefix}-view {tag}:focus-visible' for tag in ('button', 'input', 'textarea', 'select'))
                self.assertEqual(declaration(css, active, 'background'), 'var(--accent,#2468c9)')
                self.assertEqual(declaration(css, focus, 'outline'), '3pxsolidvar(--focus,#2468c9)')

    def test_shared_registry_filters_and_links_no_green(self):
        css = web_file('org.css').read_text(encoding='utf-8')
        self.assertEqual(declaration(css, '.part05 .registry5-filters', 'background'), 'var(--surface-muted,#f3f5f9)')
        self.assertEqual(declaration(css, '.part05 .registry5-filters', 'border'), '1pxsolidvar(--line,#dbe2eb)')
        self.assertEqual(declaration(css, '.registry-table-scroll:focus-visible', 'outline'), '2pxsolidvar(--focus,#2468c9)')
        self.assertNotIn('#24727a', css.lower())
        self.assertNotIn('#17666c', css.lower())

    def test_warning_and_error_are_not_recolored_blue(self):
        org = web_file('org.css').read_text(encoding='utf-8')
        ctr = web_file('contracts.css').read_text(encoding='utf-8')
        self.assertEqual(declaration(org, '.part05 .registry5-warning', 'background'), '#fff5df')
        self.assertEqual(declaration(org, '.org-message.error', 'color'), '#8a2020')
        self.assertEqual(declaration(ctr, '.ctr-message.ctr-error', 'color'), '#8a2020')
