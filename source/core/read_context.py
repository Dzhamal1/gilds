"""Локальный снимок только для составных GET-проекций.

Контекст ограничен одной SQLite-транзакцией и одним вызовом панели/поиска.
При любой записи через соединение кэш отключается до конца снимка;
даже откат вложенной транзакции не оставит старые права. За пределами явного
snapshot, в том числе в мутациях, функции выполняют исходные запросы.
"""
from contextlib import contextmanager
from contextvars import ContextVar

_current=ContextVar('gilds_read_snapshot',default=None)

@contextmanager
def snapshot(c):
    previous=_current.get()
    if previous is not None and previous[0] is c and c.in_transaction:
        yield
        return
    c.execute('SAVEPOINT read_context_snapshot')
    token=_current.set([c,c.total_changes,{}])
    try:yield
    except BaseException:
        c.execute('ROLLBACK TO read_context_snapshot')
        raise
    finally:
        _current.reset(token)
        c.execute('RELEASE read_context_snapshot')

def memo(c,key,load):
    ctx=_current.get()
    if ctx is None or ctx[0] is not c or not c.in_transaction:return load()
    try:hash(key)
    except TypeError:return load()
    if ctx[1]!=c.total_changes:
        ctx[2].clear()
        return load()
    if key not in ctx[2]:
        value=load()
        # Не сохранять значение, полученное на меняющемся состоянии.
        if ctx[1]!=c.total_changes:
            ctx[2].clear()
        else:ctx[2][key]=value
        return value
    return ctx[2][key]
