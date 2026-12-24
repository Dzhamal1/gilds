"""Проверка неизменности байтового вложения по зафиксированной описи."""
import hashlib


def payload_intact(row):
    """Истина только при совпадении и размера, и SHA-256 исходных байтов."""
    content = row['content']
    return (
        isinstance(content, (bytes, bytearray, memoryview))
        and len(content) == row['size']
        and hashlib.sha256(content).hexdigest() == row['sha256']
    )
