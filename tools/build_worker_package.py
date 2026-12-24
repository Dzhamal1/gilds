"""Сборка самостоятельного облегчённого Windows-комплекта для работников.

Developer-манифест остаётся исходным; ZIP содержит только проверенные файлы
runtime и собственный манифест профиля worker. История, тесты разработчика,
аккаунты, БД и загруженные интерпретаторы не попадают в архив.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from build_local_release import ROOT, check, checked_file
from worker_verify import WORKER_REQUIRED, is_worker_file, validate_worker_manifest


def create_worker_archive(output):
    developer = check()
    if developer.get('profile', 'developer') != 'developer':
        raise ValueError('Комплект работника собирается только из полной поставки разработчика')
    names = sorted(name for name in developer['files'] if is_worker_file(name))
    if not set(WORKER_REQUIRED) <= set(names):
        raise ValueError('Полная поставка не содержит всех обязательных компонентов worker')
    # Карта ресурсов конкретного профиля: не оставляем ссылок на исключённые
    # исторические страницы, исходная developer-карта остаётся неизменной.
    asset_name = 'source/frontend/assets.json'
    original_assets = checked_file(asset_name).read_bytes()
    if hashlib.sha256(original_assets).hexdigest() != developer['files'][asset_name]:
        raise RuntimeError('Карта ресурсов изменилась в процессе сборки')
    catalog = json.loads(original_assets)
    included = {n.removeprefix('source/frontend/') for n in names
                if n.startswith('source/frontend/') and n != asset_name}
    worker_catalog = {key: value for key, value in catalog.items() if value in included}
    if set(worker_catalog.values()) != included or len(worker_catalog) != len(included):
        raise ValueError('Карта ресурсов не соответствует составу worker')
    worker_assets = (json.dumps(worker_catalog, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    manifest = {
        'version': developer['version'] + ' / worker',
        'profile': 'worker',
        'files': {name: developer['files'][name] for name in names},
    }
    manifest['files'][asset_name] = hashlib.sha256(worker_assets).hexdigest()
    validate_worker_manifest(manifest)
    payload = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f'Архив уже существует: {output}')
    temporary = output.with_name(output.name + '.partial')
    if temporary.exists():
        raise FileExistsError(f'Временный архив уже существует: {temporary}')

    def write(archive, name, data):
        # Фиксированная дата/режим: одинаковая сборка даёт одинаковые байты ZIP.
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

    try:
        with zipfile.ZipFile(temporary, 'x') as archive:
            for name in names:
                data = worker_assets if name == asset_name else checked_file(name).read_bytes()
                if hashlib.sha256(data).hexdigest() != manifest['files'][name]:
                    raise RuntimeError(f'Файл изменился в процессе сборки: {name}')
                write(archive, name, data)
            write(archive, 'manifest.json', payload)
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None or len(archive.namelist()) != len(names) + 1:
                raise RuntimeError('Архив повреждён')
            if set(archive.namelist()) != set(names) | {'manifest.json'} or archive.read('manifest.json') != payload:
                raise RuntimeError('Перечень файлов ZIP не совпадает с манифестом')
            for name, expected in manifest['files'].items():
                if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                    raise RuntimeError(f'Файл ZIP не соответствует манифесту: {name}')
        if output.exists():
            raise FileExistsError(f'Архив появился во время сборки: {output}')
        temporary.rename(output)
    finally:
        temporary.unlink(missing_ok=True)
    print(f'Облегчённый комплект: {output.name}; {len(names)} файлов; {output.stat().st_size} байт')
    print('SHA-256:', hashlib.sha256(output.read_bytes()).hexdigest())
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'downloads' / 'gilds-worker-windows.zip')
    args = parser.parse_args(argv)
    try:
        create_worker_archive(args.output)
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        parser.exit(1, f'Сборка остановлена: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
