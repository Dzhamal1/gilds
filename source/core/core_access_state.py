"""Вычисление состояния цепочек назначений на один момент времени.

Политика прав остаётся в access.py. Этот модуль отвечает за загрузку и
проверку зависимых назначений: отсутствие родителя, отзыв, срок, аккаунт и
циклические связи. Результат живёт только в рамках вызова, не между запросами.
"""


def chunks(values, size=500):
    values = list(values)
    for pos in range(0, len(values), size):
        yield values[pos:pos + size]


def evaluate(connection, rows, at, blocked=()):
    roots = list(rows)
    by_id = {row['id']: row for row in roots}
    # CTE с UNION, а не UNION ALL завершится даже при повреждённой циклической
    # связи. Загружаем недостающих родителей пачками, без запроса на каждый узел.
    missing = {row['parent_id'] for row in roots
               if row['parent_id'] is not None and row['parent_id'] not in by_id}
    for group in chunks(missing):
        markers = ','.join('?' for _ in group)
        for row in connection.execute(f'''WITH RECURSIVE chain(id) AS (
            SELECT id FROM access_appointments WHERE id IN ({markers})
            UNION
            SELECT a.parent_id FROM access_appointments a JOIN chain c ON a.id=c.id
                WHERE a.parent_id IS NOT NULL
        ) SELECT a.* FROM access_appointments a JOIN chain c ON a.id=c.id''', group):
            by_id.setdefault(row['id'], row)
    active = {}
    for group in chunks(sorted({row['login'] for row in by_id.values()})):
        markers = ','.join('?' for _ in group)
        active.update(dict.fromkeys(group, False))
        for row in connection.execute(f'SELECT login,active FROM accounts WHERE login IN ({markers})', group):
            active[row['login']] = bool(row['active'])
    blocked = set(blocked)
    cache = {}

    def terminal(row):
        if row['id'] in blocked or row['revoked_at'] or not active.get(row['login'], False):
            return 'revoked'
        if row['end'] <= at:
            return 'expired'
        return None

    for root in roots:
        current = root['id']
        chain = []
        seen = set()
        while current not in cache:
            if current in seen or current not in by_id:
                status = 'revoked'
                break
            row = by_id[current]
            status = terminal(row)
            if status is not None:
                cache[current] = status
                break
            seen.add(current)
            chain.append(row)
            current = row['parent_id']
            if current is None:
                status = 'active'
                break
        else:
            status = cache[current]
        # Разматываем цепочку без рекурсии. Любой неактивный предок отзывает
        # зависимое назначение, даже если его собственный срок ещё не наступил.
        for row in reversed(chain):
            status = ('revoked' if status != 'active' else
                      'future' if row['start'] > at else 'active')
            cache[row['id']] = status
    return {row['id']: cache[row['id']] for row in roots}
