"""Инструмент разработчика для упаковки локальной версии.

Не используется установщиком. Не обновляет контрольные суммы сам по себе:
проверяющий никогда не должен выполнять prepare для неизвестного архива.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'manifest.json'
FORBIDDEN_SUFFIXES = {'.sqlite', '.sqlite3', '.db', '.zip', '.log', '.pyc', '.key', '.pem', '.env'}
FORBIDDEN_PARTS = {'.git', '.guild-runtime', '.venv', '__pycache__', 'pilot-data', 'backups', 'node_modules'}


def checked_file(name):
    relative = PurePosixPath(name)
    windows_reserved = {'con','prn','aux','nul', *(f'com{i}' for i in range(1,10)), *(f'lpt{i}' for i in range(1,10))}
    parts = tuple(part.casefold() for part in relative.parts)
    if (relative.as_posix() != name or relative.is_absolute() or not relative.parts or '..' in relative.parts or '\\' in name
            or any(part in FORBIDDEN_PARTS or part.startswith('pilot-work') for part in parts)
            or any(part.endswith(('.', ' ')) or part.split('.')[0] in windows_reserved
                   or any(ch in part for ch in ':*?"<>|') or part.startswith('.env') for part in parts)
            or relative.suffix.lower() in FORBIDDEN_SUFFIXES or parts[-1] in {'verified.json','journal.jsonl','acceptance15.json'}
            or name.casefold() == 'manifest.json'):
        raise ValueError(f'Недопустимый путь поставки: {name}')
    path = ROOT.joinpath(*relative.parts)
    if ROOT not in path.resolve().parents or not path.is_file() or any(p.is_symlink() for p in (path, *path.parents) if p != ROOT and ROOT in p.parents):
        raise ValueError(f'Файл отсутствует либо является ссылкой: {name}')
    return path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding='utf-8'))


def prepare(version, additions, moves=()):
    """Явный список новых исходников; никогда не обходить каталог рекурсивно."""
    prior = load_manifest()
    names = set(prior['files'])
    for move in moves:
        old,sep,new = move.partition('=')
        if not sep or old not in names or new in names or old == new:
            raise ValueError(f'Некорректный перенос: {move}')
        if (ROOT / old).exists():
            raise ValueError(f'Старый путь всё ещё существует: {old}')
        checked_file(new)
        names.remove(old);names.add(new)
    names = sorted(names | set(additions))
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError('Имена файлов дублируются без учёта регистра Windows')
    files = {name: digest(checked_file(name)) for name in names}
    data = {'version': version, 'files': files}
    temporary = MANIFEST.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(MANIFEST)
    print(f'Новый список: {len(files)} исходных файлов. Теперь обязательны полные проверки.')


def check():
    data = load_manifest()
    if len({name.casefold() for name in data['files']}) != len(data['files']):
        raise ValueError('Имена файлов дублируются без учёта регистра Windows')
    for name, expected in data['files'].items():
        if digest(checked_file(name)) != expected:
            raise RuntimeError(f'Нарушена целостность: {name}')
    return data



def copy_verified(destination):
    """Копия чистой поставки для интеграционного теста: только манифест.

    Даже случайно появившийся локальный файл обмена/БД не читается и не
    переносится во временную среду. Сверяем каждый файл после копирования.
    """
    destination = Path(destination).resolve()
    if destination == ROOT or not destination.is_dir() or any(destination.iterdir()):
        raise ValueError('Каталог испытаний должен быть отдельным и пустым')
    original_manifest = MANIFEST.read_bytes()
    data = check()
    if MANIFEST.read_bytes() != original_manifest:
        raise RuntimeError('Манифест изменился во время проверки')
    for name, expected in data['files'].items():
        target = destination.joinpath(*PurePosixPath(name).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checked_file(name), target)
        if digest(target) != expected:
            raise RuntimeError(f'Копия файла не соответствует манифесту: {name}')
    (destination/'manifest.json').write_bytes(original_manifest)
    return len(data['files'])


def package(output, verified_file, acceptance_file):
    data = check()
    manifest_hash = digest(MANIFEST)
    verified = json.loads(verified_file.read_text(encoding='utf-8'))
    protocol = json.loads(acceptance_file.read_text(encoding='utf-8'))
    if verified.get('manifest') != manifest_hash or protocol.get('manifest_sha256') != manifest_hash:
        raise RuntimeError('Проверки относятся к другой версии манифеста')
    states = {int(n): row.get('status') for n, row in protocol.get('results', {}).items()}
    if set(states) != set(range(1, 20)) or any(states[n] != 'passed-tests' for n in states if n not in (14,18)) or states[14] != 'deferred' or states[18] != 'not-tested':
        raise RuntimeError('Не завершены обязательные локальные сценарии или неверно обозначены ограничения')
    if any(row.get('status') == 'failed' for row in protocol.get('browser', {}).values()):
        raise RuntimeError('Есть неустранённая ошибка браузерного сценария')
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f'Архив существует: {output}')
    output.parent.mkdir(parents=True, exist_ok=True)
    # Архив содержит только разрешённый список исходных файлов, не протоколы с
    # локальными именами, базы, пароли, загруженные рантаймы или историю сеансов.
    temporary = output.with_name(output.name + '.partial')
    if temporary.exists():
        raise FileExistsError(f'Временный архив существует: {temporary}')
    try:
        with zipfile.ZipFile(temporary, 'x', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name in data['files']:
                archive.write(checked_file(name), name)
            archive.write(MANIFEST, 'manifest.json')
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None or len(archive.namelist()) != len(data['files']) + 1:
                raise RuntimeError('Архив повреждён')
            if archive.read('manifest.json') != MANIFEST.read_bytes():
                raise RuntimeError('Манифест в архиве не совпадает')
            for name, expected in data['files'].items():
                if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                    raise RuntimeError(f'Файл в архиве не совпадает: {name}')
        if output.exists():
            raise FileExistsError(f'Архив появился во время сборки: {output}')
        temporary.rename(output)
    finally:
        temporary.unlink(missing_ok=True)
    print(f'Проверенный архив: {output} ({output.stat().st_size} байт)\nSHA-256: {digest(output)}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    refresh = sub.add_parser('prepare', help='Только разработчик: сформировать манифест явно перечисленных исходников')
    refresh.add_argument('--version', required=True)
    refresh.add_argument('--add', nargs='*', default=[])
    refresh.add_argument('--move', action='append', default=[], metavar='OLD=NEW', help='Явно заменить перемещённый исходник без удаления истории Git')
    sub.add_parser('check', help='Сверить точные байты, ничего не менять')
    archive = sub.add_parser('archive', help='Упаковать после проверок')
    archive.add_argument('--output', type=Path, required=True)
    archive.add_argument('--verified', type=Path, default=ROOT / 'pilot-work-part13' / 'verified.json')
    archive.add_argument('--acceptance', type=Path, default=ROOT / 'pilot-work-part13' / 'acceptance15.json')
    args = parser.parse_args(argv)
    if args.command == 'prepare':
        prepare(args.version, args.add, args.move)
    elif args.command == 'check':
        data = check()
        print(f'Целостность: {len(data["files"])} файлов')
    else:
        package(args.output, args.verified, args.acceptance)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
