"""Буквальное сравнение пользовательского текста в SQLite (Python casefold).

SQLite LOWER/NOCASE без ICU поддерживают только ASCII, поэтому не подходят
для русскоязычных реестров. Регистрируем функцию на конкретном соединении:
работают и штатные соединения приложения, и автономные тестовые базы.
"""


def register_casefold(connection):
    """Подключить Unicode casefold без изменения глобальных настроек SQLite."""
    connection.create_function(
        'guild_text_casefold', 1,
        lambda value: str(value).casefold() if value is not None else None,
        deterministic=True,
    )
