"""Небольшие общие примитивы хранения; SQL предметных областей остаётся там."""
import re


def protect_append_only(connection, *tables):
    """Защита истории от случайных UPDATE/DELETE из прикладного кода.

    Это не защита от администратора файла SQLite, который может изменить
    схему. Для промышленной неизменяемости нужен отдельный журнал/контур ИБ.
    Имена передаются только из статических миграций, не из HTTP.
    """
    for table in tables:
        if not re.fullmatch(r'[a-z][a-z0-9_]*', table):
            raise ValueError('Недопустимое имя таблицы журнала')
        for action in ('UPDATE', 'DELETE'):
            trigger = f'{table}_immutable_{action.lower()}'
            connection.execute(f"""CREATE TRIGGER IF NOT EXISTS {trigger}
                BEFORE {action} ON {table} BEGIN
                    SELECT RAISE(ABORT, 'Журнал доступен только на добавление');
                END""")
