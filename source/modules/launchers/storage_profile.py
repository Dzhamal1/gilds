"""Версия локального учебного хранилища Part13 и миграция проверенной копии.

Не изменяет исходные файлы и не создаёт учебные учётные записи. Версия 0 —
точная схема E3; версия 1 добавляет только служебные сведения о схеме.
Не является универсальным импортёром SQLite.
"""
from pathlib import Path
from contextlib import closing
import hashlib
import json
import sqlite3

CURRENT = 1
# Схема E3 (d5009ce), полученная при штатной генерации нового Part13.
# Не включаем данные, autoindex SQLite и служебную таблицу версии.
E3_SCHEMA = '738f46ad3dff2e54f6dcd52e73d98d0c0b05cee8a076c494b191ad7badd5fa7d'
META = 'guild_storage_schema'


def _read_only(db):
    p = Path(db)
    if p.is_symlink() or p.parent.is_symlink() or not p.is_file():
        raise RuntimeError('Ожидался отдельный файл учебной базы')
    return sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)


def fingerprint(c):
    rows = c.execute(
        'SELECT type,name,tbl_name,sql FROM sqlite_master '
        "WHERE name NOT LIKE 'sqlite_%' AND name<>? ORDER BY type,name", (META,)
    ).fetchall()
    return hashlib.sha256(json.dumps([list(r) for r in rows], ensure_ascii=False,
                            separators=(',', ':')).encode()).hexdigest()


def declared_version(db):
    try:
        with closing(_read_only(db)) as c:
            v = c.execute('PRAGMA user_version').fetchone()[0]
            if v not in (0, CURRENT):
                raise RuntimeError('Неподдерживаемая версия учебной базы')
            return v
    except sqlite3.Error:
        raise RuntimeError('Невозможно проверить версию учебной базы') from None


def _validate(c):
    import training_picker
    if not training_picker.marker_valid(c):
        raise RuntimeError('Копия не содержит проверенного учебного списка E3; перенос не разрешён')
    if c.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise RuntimeError('Не пройдена проверка целостности копии')
    if c.execute('PRAGMA foreign_key_check').fetchone():
        raise RuntimeError('Не пройдена проверка связей копии')
    version = c.execute('PRAGMA user_version').fetchone()[0]
    digest = fingerprint(c)
    if version == 0:
        if digest != E3_SCHEMA or c.execute('SELECT 1 FROM sqlite_master WHERE name=?', (META,)).fetchone():
            raise RuntimeError('Неизвестная схема версии 0: автоматический перенос запрещён')
    elif version == CURRENT:
        try:
            rows = c.execute(f'SELECT version,schema_digest FROM {META} LIMIT 2').fetchall()
        except sqlite3.Error:
            raise RuntimeError('Отсутствует паспорт версии учебной базы') from None
        if rows != [(CURRENT, digest)]:
            raise RuntimeError('Паспорт версии не соответствует схеме учебной базы')
    else:
        raise RuntimeError('Неподдерживаемая версия учебной базы')
    return {'version': version, 'schema_digest': digest}


def version_info(db):
    try:
        with closing(_read_only(db)) as c:
            return _validate(c)
    except sqlite3.Error:
        raise RuntimeError('Невозможно проверить версию и схему учебной базы') from None


def _install_v1(c):
    # Единственное изменение между версиями — паспорт фактической схемы.
    digest = fingerprint(c)
    c.execute(f'CREATE TABLE {META}(version INTEGER PRIMARY KEY CHECK(version=1),'
              'schema_digest TEXT NOT NULL CHECK(length(schema_digest)=64))')
    c.execute(f'INSERT INTO {META} VALUES(?,?)', (CURRENT, digest))
    c.execute('PRAGMA user_version=1')


def mark_new(c):
    """Только внутри транзакции штатного генератора после установки персон."""
    if c.execute('PRAGMA user_version').fetchone()[0] != 0:
        raise RuntimeError('Ожидалась новая учебная база без версии')
    _install_v1(c)


def migrate(copy):
    """Вызывается только для новой изолированной копии, до её публикации."""
    info = version_info(copy)
    if info['version'] == CURRENT:
        return info
    try:
        with closing(sqlite3.connect(copy, timeout=10)) as c, c:
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('BEGIN IMMEDIATE')
            if _validate(c)['version'] != 0:
                raise RuntimeError('Версия копии изменилась во время проверки')
            _install_v1(c)
            result = _validate(c)
        return result
    except sqlite3.Error:
        raise RuntimeError('Не удалось обновить версию независимой копии') from None
