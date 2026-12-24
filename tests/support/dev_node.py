"""Поиск подходящего Node для автономных DOM-тестов, не для запуска сервера."""
import os
from pathlib import Path
import re
import subprocess

MINIMUM_MAJOR = 18
TIMEOUT_SECONDS = 5
UNAVAILABLE = ('Node.js 18+ отсутствует или не запускается; '
               'Windows: START_WINDOWS.cmd --dev-tools --check-only')


def clean_node_env(env=None):
    """Не подхватываем пользовательские опции, модули и каталоги покрытия."""
    result = dict(os.environ if env is None else env)
    for key in list(result):
        if key.upper() in {'NODE_OPTIONS', 'NODE_PATH', 'NODE_V8_COVERAGE'}:
            result.pop(key)
    return result


def find_usable_node(env=None):
    """Возвращает абсолютный путь к работающему Node >= 18, иначе None.

    Проверяем все абсолютные каталоги PATH в порядке поиска: устаревший
    интерпретатор не должен скрывать подходящий. Текущий каталог не добавляем.
    """
    env = clean_node_env(env)
    name = 'node.exe' if os.name == 'nt' else 'node'
    seen = set()
    for directory in env.get('PATH', os.defpath).split(os.pathsep):
        folder = Path(directory.strip('"'))
        if not folder.is_absolute():
            continue
        try:
            candidate = (folder / name).resolve(strict=True)
            if not candidate.is_file() or candidate in seen:
                continue
            seen.add(candidate)
            result = subprocess.run([str(candidate), '--version'], env=env,
                                    capture_output=True, text=True, encoding='utf-8',
                                    errors='replace', timeout=TIMEOUT_SECONDS)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            continue
        match = re.fullmatch(r'v(\d+)\.\d+\.\d+', result.stdout.strip())
        if result.returncode == 0 and match and int(match.group(1)) >= MINIMUM_MAJOR:
            return str(candidate)
    return None


def node_for_test(test):
    """Обычный запуск пропускает необязательный Node; dev-tools требует его."""
    node = find_usable_node()
    if node is None:
        if os.getenv('GUILD_REQUIRE_NODE') == '1':
            test.fail(UNAVAILABLE)
        test.skipTest(UNAVAILABLE)
    return node
