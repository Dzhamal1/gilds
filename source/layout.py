"""Явные пути модульного монолита и локальных ресурсов.

Сохраняем проверенные исторические имена импортов (app, access, finance11_…):
путь поиска настраивает только официальная точка входа. Приложение не
сканирует произвольные каталоги пользователя и не импортирует дубликаты.
"""
import json
from functools import lru_cache
from pathlib import Path, PurePosixPath
from types import MappingProxyType
import sys

SOURCE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = SOURCE_ROOT.parent
CONFIG_ROOT = SOURCE_ROOT / 'config'
FRONTEND_ROOT = SOURCE_ROOT / 'frontend'
DATA_ROOT = PROJECT_ROOT / 'data'
TEST_ROOT = PROJECT_ROOT / 'tests'
TOOLS_ROOT = PROJECT_ROOT / 'tools'
MODULE_DIRS = (SOURCE_ROOT / 'core', *(SOURCE_ROOT / 'modules' / group for group in (
    'shared','organization','workspace','documents','membership','portfolio','control','legal',
    'finance','governance','exchange','launchers','legacy')))
TEST_DIRS = (TEST_ROOT / 'support', TEST_ROOT / 'frontend', TEST_ROOT / 'http',
             TEST_ROOT / 'integration', TEST_ROOT / 'installer', TEST_ROOT / 'browser',
             *(TEST_ROOT / 'unit' / group for group in ('core','organization','workspace','documents',
                'membership','portfolio','control','legal','finance','governance','exchange','legacy')))


def configure_imports(include_tests=False):
    """Один фиксированный порядок локальных импортов, включая тесты по запросу."""
    directories = (PROJECT_ROOT, SOURCE_ROOT, *MODULE_DIRS)
    if include_tests:
        directories += (TOOLS_ROOT, *TEST_DIRS)
    for folder in reversed(directories):
        value = str(folder)
        if folder.is_dir() and value not in sys.path:
            sys.path.insert(0,value)


@lru_cache(maxsize=1)
def asset_catalog():
    # Манифест поставки проверяется до запуска, карта фиксирована на сеанс.
    files = json.loads((FRONTEND_ROOT/'assets.json').read_text(encoding='utf-8'))
    if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k,v in files.items()):
        raise ValueError('Некорректная карта ресурсов')
    return MappingProxyType(files)


def web_file(logical_name):
    """Точное сопоставление прежнего логического имени с новым файлом UI."""
    target = asset_catalog()[logical_name]
    relative = PurePosixPath(target)
    if relative.is_absolute() or '..' in relative.parts or relative.as_posix()!=target or '\\' in target or ':' in target:
        raise ValueError('Некорректный путь ресурса')
    path = FRONTEND_ROOT.joinpath(*relative.parts)
    if FRONTEND_ROOT not in path.resolve().parents or not path.is_file() or any(p.is_symlink() for p in (path, *path.parents) if FRONTEND_ROOT in p.parents):
        raise FileNotFoundError(logical_name)
    return path
