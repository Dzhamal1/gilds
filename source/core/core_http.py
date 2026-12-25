"""Граница HTTP: корректная длина JSON-запроса и схема аутентификации.

Здесь нет доступа к БД и предметных полномочий. Общую проверку используют
старый портал и актуальный модульный сервер; лимиты пакетов задаёт маршрут.
"""
import json
import logging
import re
import secrets
import sqlite3


def bearer(headers):
    value = headers.get('Authorization', '')
    # Не принимаем голый токен, лишние части и неоднозначный заголовок.
    if len(headers.get_all('Authorization', [])) != 1:
        return ''
    match = re.fullmatch(r'Bearer ([A-Za-z0-9._~+/-]+=*)', value, flags=re.IGNORECASE)
    return match.group(1) if match else ''


def read_json_body(handler, maximum=1_000_000):
    lengths = handler.headers.get_all('Content-Length', [])
    if (len(lengths) != 1 or handler.headers.get('Transfer-Encoding') is not None
            or not re.fullmatch(r'[0-9]{1,10}', lengths[0])):
        raise ValueError('Некорректная длина запроса')
    length = int(lengths[0])
    if not 0 < length <= maximum:
        raise ValueError('Размер запроса')
    body = handler.rfile.read(length)
    # При раннем закрытии сокета JSON может выглядеть завершённым, но пакет
    # нельзя применять: фактическая длина не совпала с заявленной.
    if len(body) != length:
        raise ValueError('Неполный запрос')
    return json.loads(body)


_LOG = logging.getLogger('guild.http')


def sqlite_busy(error):
    """SQLite расширенные коды содержат основной код в младших 8 битах."""
    code = getattr(error, 'sqlite_errorcode', None)
    if type(code) is int:
        return code & 0xff in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
    # Python 3.10 ещё не предоставляет sqlite_errorcode. Сравниваем только
    # типовые сообщения блокировки, не возвращая сообщение наружу.
    if not isinstance(error, sqlite3.OperationalError):
        return False
    msg = str(error).lower()
    return msg in {'database is locked', 'database is busy',
                   'database table is locked', 'database schema is locked'} or msg.startswith(
                       ('database table is locked:', 'database schema is locked:'))


def send_failure(handler, error):
    """Общая диагностика без SQL, URL, логинов, токенов, тел и traceback.

    Обработчик вызывает её после выхода из контекста транзакции. При
    блокировке ответа на запись нельзя предполагать её успех или повторять
    запрос автоматически: пользователь сначала проверяет состояние.
    """
    if isinstance(error, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
        return None
    busy = isinstance(error, sqlite3.Error) and sqlite_busy(error)
    status = 503 if busy else 500
    category = 'sqlite_busy' if busy else 'sqlite_internal' if isinstance(error, sqlite3.Error) else 'internal'
    code = getattr(error, 'sqlite_errorcode', None) if isinstance(error, sqlite3.Error) else None
    if type(code) is not int:
        code = '-'
    request_id = secrets.token_hex(8)
    # Только генерируемый нами идентификатор, фиксированная категория и
    # числовой код SQLite. Обычный локальный журнал logging/stderr.
    _LOG.log(logging.WARNING if busy else logging.ERROR,
             'request_id=%s status=%d category=%s sqlite_code=%s',
             request_id, status, category, code, exc_info=False)
    message = ('База данных временно занята. Проверьте состояние и повторите запрос вручную.'
               if busy else 'Внутренняя ошибка. Сообщите номер ошибки администратору.')
    return handler.send(status, {'error': f'{message} Номер: {request_id}',
                                 'request_id': request_id})


def error_headers(handler, status, data):
    """Заголовки только для фактической временной недоступности и нашей диагностики."""
    if status == 503:
        handler.send_header('Retry-After', '1')
    if status in {500, 503} and isinstance(data, dict):
        request_id = data.get('request_id')
        if isinstance(request_id, str) and re.fullmatch(r'[0-9a-f]{16}', request_id):
            handler.send_header('X-Request-ID', request_id)
