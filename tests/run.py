"""Единая точка входа для проверок; имена тестов не зависят от каталогов.

python tests/run.py unit
python tests/run.py integration
python tests/run.py cases test_organization.Organizations.test_version_history_and_protected_request
"""
import argparse
import os
from pathlib import Path
import sys
import unittest

# Даже при запуске из чужого cwd подключаем только каталоги этого проекта.
_PROJECT = Path(__file__).resolve().parents[1]
_source = str(_PROJECT / 'source')
if _source not in sys.path:
    sys.path.insert(0, _source)
from layout import PROJECT_ROOT, TEST_ROOT, TEST_DIRS, configure_imports


def unit_dirs():
    unit = TEST_ROOT / 'unit'
    return tuple(p for p in TEST_DIRS if unit in p.parents) + (TEST_ROOT / 'http', TEST_ROOT / 'frontend')


def integration_dirs():
    return TEST_ROOT / 'integration', TEST_ROOT / 'installer'


def test_names(directories):
    """Сохраняем единый плоский namespace тестовых идентификаторов unittest."""
    found = {}
    for directory in directories:
        for path in sorted(directory.glob('test_*.py')):
            if path.stem in found:
                raise ValueError(f'Повторяется имя тестового модуля {path.stem}: {found[path.stem]} и {path}')
            found[path.stem] = path
    return sorted(found)


# Порядок большого сценария мастера до переноса; новые тесты автоматически
# добавляются в конец, а не теряются из-за устаревшего списка.
_INTEGRATION_ORDER = (
    'test_wizard', 'test_part2_launch', 'test_part3_launch', 'test_part4_launch',
    'test_part5_launch', 'test_part6_launch', 'test_part7_launch', 'test_part8_launch',
    'test_next_modes', 'test_part11_launch', 'test_part10_12_launch',
    'test_governance12_membership', 'test_part13_launch', 'test_windows_bootstrap',
    'test_part15_acceptance', 'test_dom_acceptance', 'test_local_release',
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('group', choices=('unit', 'integration', 'cases'))
    parser.add_argument('selectors', nargs='*', help='Имена module[.Class[.method]] для режима cases')
    parser.add_argument('--list', action='store_true', help='Показать состав без импорта и запуска тестов')
    args = parser.parse_args(argv)
    try:
        all_names = set(test_names(unit_dirs() + integration_dirs()))
        if args.group == 'cases':
            if not args.selectors:
                parser.error('Режим cases требует хотя бы один тест')
            for selector in args.selectors:
                if selector.split('.')[0] not in all_names or not all(p.isidentifier() for p in selector.split('.')):
                    parser.error(f'Неизвестный тест: {selector}')
            names = args.selectors
        else:
            if args.selectors:
                parser.error('Отдельные тесты выбираются в режиме cases')
            names = test_names(unit_dirs() if args.group == 'unit' else integration_dirs())
            if args.group == 'integration':
                deferred = [name for name in names if name not in _INTEGRATION_ORDER]
                names = [name for name in _INTEGRATION_ORDER if name in names] + deferred
    except ValueError as exc:
        parser.error(str(exc))
    if not names:
        parser.error('Тестовые модули не найдены')
    if args.list:
        print('\n'.join(names))
        return 0
    configure_imports(include_tests=True)
    os.chdir(PROJECT_ROOT)
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(names)
    if suite.countTestCases() == 0:
        parser.error('Ни одной проверки не обнаружено')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
