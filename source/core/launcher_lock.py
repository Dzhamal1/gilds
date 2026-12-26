"""Блокировка одного учебного профиля на время жизни процесса.

Системный дескриптор автоматически освобождается при обычном или аварийном
завершении. Файл guard сохраняется: удаление его во время работы создало бы
два разных объекта блокировки. wizard.lock оставлен для совместимости со
старыми версиями; новый маркер публикуется атомарно.
"""
import contextlib
import os
import re
import stat
import tempfile
from pathlib import Path


BUSY = 'Мастер уже запущен или блокировка недоступна. Закройте работающий экземпляр.'
UNKNOWN = 'Старая блокировка не проверена. Убедитесь, что мастер остановлен; сохраните учебную базу.'
MARKER = 'guild-lock-v2:'


def _plain_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0):
        raise RuntimeError(UNKNOWN)
    return info


def _old_process_stopped(pid):
    """Только проверка существования PID; никогда не завершаем чужие процессы."""
    if not 0 < pid <= 2**31 - 1:
        return False
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE, только наблюдение.
        if not handle:
            return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER: PID отсутствует.
        try:
            return kernel.WaitForSingleObject(handle, 0) == 0  # WAIT_OBJECT_0: процесс завершён.
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)  # POSIX: проверка существования, сигнал не отправляется.
    except ProcessLookupError:
        return True
    except (PermissionError, OverflowError, OSError):
        return False
    return False


@contextlib.contextmanager
def _system_guard(path):
    try:
        if path.exists() or path.is_symlink():
            _plain_file(path)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)
    except OSError as exc:
        raise RuntimeError(BUSY) from exc
    try:
        _plain_file(path)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RuntimeError(UNKNOWN)
        try:
            if os.name == 'nt':
                import msvcrt
                # Блокируем первый байт, в том числе за концом пустого файла.
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(BUSY) from exc
        yield
    finally:
        os.close(fd)  # Закрытие дескриптора освобождает блокировку в обеих ОС.


def _remove_stale_marker(path):
    if not path.exists() and not path.is_symlink():
        return
    if _plain_file(path).st_size > 64:
        raise RuntimeError(UNKNOWN)
    try:
        content = path.read_text(encoding='ascii').strip()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(UNKNOWN) from exc
    if re.fullmatch(r'guild-lock-v2:[1-9][0-9]{0,9}', content):
        pass  # guard уже захвачен: прежний владелец этого формата не работает.
    elif not (re.fullmatch(r'[1-9][0-9]{0,9}', content) and _old_process_stopped(int(content))):
        raise RuntimeError(UNKNOWN)
    path.unlink()


def _publish_marker(path):
    with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=path.parent, prefix='wizard-marker-', delete=False) as stream:
        staging = Path(stream.name)
        stream.write(MARKER + str(os.getpid()))
    try:
        # Windows rename и POSIX link не заменяют уже существующий маркер.
        # Старый мастер, стартовавший одновременно, не может быть вытеснен.
        if os.name == 'nt':
            os.rename(staging, path)
        else:
            os.link(staging, path)
    except FileExistsError as exc:
        raise RuntimeError(BUSY) from exc
    finally:
        staging.unlink(missing_ok=True)


@contextlib.contextmanager
def lock(work):
    work = Path(work)
    marker = work / 'wizard.lock'
    with _system_guard(work / 'wizard.guard'):
        _remove_stale_marker(marker)
        _publish_marker(marker)
        try:
            yield
        finally:
            marker.unlink(missing_ok=True)
