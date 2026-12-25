"""Таблица учебных HTTP-маршрутов, без SQL и проверки полномочий.

Маршрут распознаётся по методу, пути и включённым частям. Модули загружаются
по фиксированному имени только после аутентификации. Эта граница не выдаёт
права: область и действующие назначения проверяет suite и предметный модуль.
"""
from dataclasses import dataclass
from importlib import import_module
import re

NUM = r'[1-9][0-9]{0,15}'
CONTROL = '/api/control9/'
FINANCE = '/api/finance11/'


@dataclass(frozen=True)
class Route:
    kind: str
    module_name: str | None = None
    specialist: object = None

    def load(self):
        if self.specialist is not None:
            return self.specialist
        return import_module(self.module_name) if self.module_name else None


# Номер части, категория, метод, полный шаблон пути, модуль.
# Номер 2 является базовым режимом этого диспетчера. '*' — GET/POST.
SPECS = (
    (4, 'access', '*', r'/api/access/.*', 'access'),
    (2, 'organization', '*', r'/api/organizations(?:/.*)?', 'organization'),
    (3, 'contract', '*', r'/api/(?:contracts|objects)(?:/.*)?', 'contracts'),
    (5, 'workspace5', 'GET', rf'/api/workspace5/(?:dashboard|actions|search|organization/{NUM})', 'workspace5'),
    (6, 'analytics', 'GET', r'/api/workspace5/analytics', 'analytics'),
    (6, 'document6', 'GET', rf'/api/documents6(?:/templates|/{NUM}(?:/candidates|/export|/files/{NUM})?)?', 'documents6'),
    (6, 'document6', 'POST', rf'/api/documents6(?:/{NUM}/(?:action|files))?', 'documents6'),
    (6, 'task6', 'GET', rf'/api/(?:tasks6(?:/candidates|/{NUM})?|notifications6)', 'tasks6'),
    (6, 'task6', 'POST', rf'/api/(?:tasks6(?:/{NUM}/action)?|notifications6/{NUM}/read)', 'tasks6'),
    (7, 'case7', 'GET', rf'/api/membership7/cases(?:/templates|/{NUM}(?:/draft-request|/reapply-draft|/files/{NUM})?)?', 'membership7'),
    (7, 'case7', 'POST', rf'/api/membership7/cases(?:/{NUM}/(?:action|files))?', 'membership7'),
    (7, 'rep7', 'GET', r'/api/membership7/representatives', 'membership7_access'),
    (7, 'rep7', 'POST', rf'/api/membership7/representatives(?:/{NUM}/action)?', 'membership7_access'),
    (7, 'selfcontrol7', 'GET', rf'/api/selfcontrol7(?:/templates|/referrals|/notices|/{NUM}(?:/candidates|/files/{NUM})?)?', 'selfcontrol7'),
    (7, 'selfcontrol7', 'POST', rf'/api/selfcontrol7(?:/{NUM}/(?:action|files)|/notices/{NUM}/read)?', 'selfcontrol7'),
    (7, 'cabinet7', 'GET', r'/api/cabinet7', 'cabinet7'),
    (8, 'portfolio8', 'GET', rf'/api/portfolio8/(?:contracts|objects|parties)(?:/{NUM}(?:/compare)?)?', 'portfolio8'),
    (8, 'portfolio8', 'POST', rf'/api/portfolio8/(?:parties|(?:contracts|objects|parties)/{NUM}/(?:propose|review|revise|requests/{NUM}/review))', 'portfolio8'),
    (8, 'risk8', 'GET', rf'/api/risks8(?:/observations|/rules|/assignments|/candidates|/{NUM}(?:/evidence/{NUM})?)?', 'risks8'),
    (8, 'risk8', 'POST', rf'/api/risks8(?:/rules|/assignments|/{NUM}/action)?', 'risks8'),
    (8, 'import8', 'GET', rf'/api/import8(?:/{NUM}(?:/rows/{NUM})?)?', 'import8'),
    (8, 'import8', 'POST', rf'/api/import8/(?:upload|manual|{NUM}/rows/{NUM}/review)', 'import8'),
    (8, 'notifications', 'GET', rf'/api/notifications-r(?:/quarterly|/{NUM}(?:/evidence/{NUM})?)?', 'notifications_r'),
    (8, 'notifications', 'POST', rf'/api/notifications-r(?:/{NUM}/(?:register|verify|evidence))?', 'notifications_r'),
    (9, 'control9', '*', r'/api/control9/schedule(?:/.*)?', 'control9_schedule'),
    (9, 'control9', '*', r'/api/control9/findings(?:/.*)?', 'control9_findings'),
    (9, 'control9', '*', r'/api/control9/member-requests(?:/.*)?', 'control9_member'),
    (9, 'control9', '*', r'/api/control9/acts(?:/.*)?', 'control9_acts'),
    (2, 'dashboard', 'GET', r'/api/suite/dashboard', None),
    (2, 'password', 'POST', r'/api/suite/password', None),
)
_COMPILED = tuple((part, kind, method, re.compile(pattern), module)
                  for part, kind, method, pattern, module in SPECS)
FINANCE_MODULES = {
    **dict.fromkeys(('funds','accounts','entries','proposals','evidence'), 'finance11_ledger'),
    **dict.fromkeys(('imports','reconciliations','acts','fund-acts'), 'finance11_reconcile'),
    **dict.fromkeys(('rules','obligations','allocations','markers','charge-corrections',
                    'allocation-suggestions','member-acts','member-obligations','case-obligations'),
                   'finance11_obligations'),
    **dict.fromkeys(('loans','loan-allocations','security','placements','loan-terms','placement-terms',
                     'loan-handoffs','loan-voids'), 'finance11_loans'),
}


def match(path, method, enabled, specialist=None):
    if method not in ('GET','POST'):
        return None
    if specialist is not None:
        return Route('specialist', specialist=specialist)
    if enabled.get(11) and path.startswith(FINANCE):
        group=path[len(FINANCE):].split('/')[0]
        return Route('finance11', FINANCE_MODULES.get(group))
    for part,kind,verb,pattern,module in _COMPILED:
        if enabled.get(part) and verb in (method,'*') and pattern.fullmatch(path):
            return Route(kind,module)
    return None


def narrow_route_allowed(kind, role, *, narrow7, narrow_control, narrow_finance,
                         narrow_new, plan_reader=False, dash_access=False):
    """Общая граница типов маршрутов; предметный модуль проверяет сам объект.

    Используется и для HTTP, и для агрегатов, вызывающих scoped GET напрямую.
    Флаги описывают действующее назначение, а не только название роли.
    """
    if not (narrow7 or narrow_control or narrow_finance or narrow_new):
        return True
    return bool(
        dash_access or kind == 'specialist' or plan_reader
        or kind == 'case7' and narrow7 and not (narrow_control or narrow_finance or narrow_new)
        or kind == 'control9' and narrow_control
        or kind == 'finance11' and not narrow_new
           and (narrow_finance or narrow7 and not narrow_control and role == 'applicant')
    )


def body_limit(path, enabled):
    larger = ((9, (CONTROL,)), (11, (FINANCE,)),
              (10, ('/api/discipline10/','/api/legal10/')),
              (12, ('/api/governance12/',)),
              (13, ('/api/exchange13','/api/monitor13','/api/assistants13','/api/bulletin13','/api/reference13')))
    return 3*1024*1024 if any(enabled.get(part) and path.startswith(prefixes)
                              for part,prefixes in larger) else 1_000_000
