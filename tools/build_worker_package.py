"""Сборка самостоятельного облегчённого Windows-комплекта для работников.

Developer-манифест остаётся исходным; ZIP содержит только проверенные файлы
runtime и собственный манифест профиля worker. История, тесты разработчика,
аккаунты, БД и загруженные интерпретаторы не попадают в архив.
"""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import zipfile

from build_local_release import ROOT, check, checked_file, digest
from worker_verify import WORKER_REQUIRED, is_worker_file, validate_worker_manifest


def worker_payload(developer):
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
    return manifest, worker_assets, payload


def create_worker_archive(output):
    """Техническая сборка кандидата, не допуск к распространению."""
    developer = check()
    manifest, worker_assets, payload = worker_payload(developer)
    names = sorted(manifest['files'])
    asset_name = 'source/frontend/assets.json'
    output = Path(output).resolve()
    delivery = (ROOT / 'downloads').resolve()
    if output == delivery or delivery in output.parents:
        raise ValueError('Кандидат собирается вне каталога доставки downloads; сначала требуется приёмка точных байтов')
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
    print(f'Кандидат для проверки (не релиз): {output.name}; {len(names)} файлов; {output.stat().st_size} байт')
    print('SHA-256:', hashlib.sha256(output.read_bytes()).hexdigest())
    return output


def text(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 400:
        raise ValueError('Отсутствует поле подтверждения: ' + field)
    return value.strip()


def dated(value, field):
    date = dt.datetime.fromisoformat(text(value, field))
    if date.tzinfo is None:
        raise ValueError('Укажите часовой пояс: ' + field)
    return date


def evidence(record, directory):
    name = text(record.get('evidence'), 'evidence')
    # Брать только отдельный протокол рядом с актом, а не произвольный файл.
    if Path(name).name != name or '/' in name or '\\' in name or name in ('.', '..'):
        raise ValueError('Некорректное имя протокола')
    path = directory / name
    if path.is_symlink() or not path.is_file() or digest(path) != record.get('sha256') or path.stat().st_size == 0:
        raise ValueError('Протокол приёмки отсутствует или изменён: ' + name)


def check_release(candidate, verification, acceptance):
    """Проверка соответствия точного ZIP подтверждённому акту, без публикации.

    Факт физического испытания удостоверяют ответственные сотрудники.
    Программа только связывает отчёты, хэши и полноту подтверждения; она не
    имитирует Windows/Defender и не выдаёт отсутствие угроз по своему решению.
    """
    before = digest(ROOT / 'manifest.json')
    developer = check()
    if digest(ROOT / 'manifest.json') != before:
        raise RuntimeError('Манифест изменился')
    receipt = json.loads(Path(verification).read_text(encoding='utf-8'))
    if receipt.get('profile', 'developer') != 'developer' or receipt.get('manifest') != before:
        raise ValueError('Нет успешного полного прогона для данных исходников')
    verified_at = dated(receipt.get('time'), 'verification.time')
    candidate = Path(candidate)
    if candidate.is_symlink() or not candidate.is_file():
        raise ValueError('Нужен проверенный файл-кандидат')
    zip_hash = digest(candidate)
    manifest, _, payload = worker_payload(developer)
    with zipfile.ZipFile(candidate) as archive:
        if (len(archive.namelist()) != len(manifest['files']) + 1 or
                set(archive.namelist()) != set(manifest['files']) | {'manifest.json'} or
                archive.read('manifest.json') != payload or archive.testzip() is not None):
            raise ValueError('Архив не соответствует текущему worker-манифесту')
        for name, expected in manifest['files'].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError('Изменён файл архива: '+name)
    acceptance = Path(acceptance)
    data = json.loads(acceptance.read_text(encoding='utf-8'))
    if data.get('schema') != 1 or data.get('archive_sha256') != zip_hash or data.get('source_manifest_sha256') != before:
        raise ValueError('Акт не относится к этим точным байтам')
    windows, defender, approval = (data[key] for key in ('windows', 'defender', 'approval'))
    if not all(isinstance(item, dict) for item in (windows, defender, approval)):
        raise ValueError('Некорректные разделы акта')
    if windows.get('passed') is not True:
        raise ValueError('Нет подтверждения успешного испытания на Windows')
    text(windows.get('platform'), 'windows.platform')
    win_time = dated(windows.get('tested_at'), 'windows.tested_at')
    win_tester = text(windows.get('tester'), 'windows.tester')
    if (defender.get('passed') is not True or defender.get('protection_enabled') is not True or
            type(defender.get('active_threats')) is not int or defender['active_threats'] != 0):
        raise ValueError('Нет подтверждения чистой проверки Defender с включённой защитой')
    text(defender.get('signatures'), 'defender.signatures')
    av_time = dated(defender.get('tested_at'), 'defender.tested_at')
    av_tester = text(defender.get('tester'), 'defender.tester')
    for section in (windows, defender):
        evidence(section, acceptance.parent)
    if windows['evidence'] == defender['evidence']:
        raise ValueError('Нужны раздельные протоколы Windows и Defender')
    approver = text(approval.get('by'), 'approval.by')
    if approval.get('approved') is not True or approver.casefold() in (win_tester.casefold(), av_tester.casefold()):
        raise ValueError('Требуется самостоятельное подтверждение выпуска ответственным лицом')
    approved_at = dated(approval.get('at'), 'approval.at')
    if min(win_time, av_time) < verified_at or approved_at < max(win_time, av_time):
        raise ValueError('Подтверждения должны следовать за полным прогоном и испытаниями')
    check()
    if digest(ROOT / 'manifest.json') != before or digest(candidate) != zip_hash:
        raise RuntimeError('Исходники или кандидат изменились во время проверки')
    print('RELEASE_GATE_OK: проверены точные байты, протоколы и отдельное подтверждение')
    print('SHA-256 кандидата:', zip_hash)
    print('Публикация НЕ выполнялась; ответственному лицу требуется отдельное решение и сверка SHA-256 перед передачей.')
    return zip_hash


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--output', type=Path, help='Собрать только кандидат вне downloads')
    action.add_argument('--check-release', type=Path, help='Проверить допуск уже собранного кандидата; ничего не публикуется')
    parser.add_argument('--verification', type=Path, help='verified.json полного developer-прогона')
    parser.add_argument('--acceptance', type=Path, help='Заполненный акт Windows/Defender и независимого согласования')
    args = parser.parse_args(argv)
    try:
        if args.check_release:
            if not (args.verification and args.acceptance):
                raise ValueError('Для допуска обязательны --verification и --acceptance')
            check_release(args.check_release, args.verification, args.acceptance)
        else:
            if args.verification or args.acceptance:
                raise ValueError('Акт и отметка относятся только к --check-release')
            create_worker_archive(args.output)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as error:
        parser.exit(1, f'Сборка/допуск остановлены: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
