"""Граница HTTP: корректная длина JSON-запроса и схема аутентификации.

Здесь нет доступа к БД и предметных полномочий. Общую проверку используют
старый портал и актуальный модульный сервер; лимиты пакетов задаёт маршрут.
"""
import json
import re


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
