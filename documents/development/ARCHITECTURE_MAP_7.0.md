# Интеллектуальная Ассоциация — 2027: архитектура и карта кода

**Расположение файлов после эпика L:** физическая структура приведена в [карте переноса](PROJECT_LAYOUT_MIGRATION.md); публичные API/имена модулей сохранены, рабочие данные и тесты отделены.

**Область:** локальный учебный комплекс частей 1–13. Архитектурная карта составлена по фактическим исходникам, схемам, планам и выделению модулей в частях 15–16. Она описывает стабильные публичные модули, маршруты и принадлежащие им данные; новые внутренние модули перечислены по состоянию разработки до заключительной проверки. Сверить окончательный состав с манифестом и отчётами аудита 15–16. Публичный сайт отложен; на схеме он не является работающим компонентом.

## 1. Архитектурный принцип

Модульный монолит — один процесс HTTP-сервера, один файл SQLite на конкретный учебный режим, несколько предметных модулей с собственными функциями и таблицами, один браузерный интерфейс. Не требуется сборщик, внешний сервер БД, интернет, подписка или LLM для основных сценариев. ТЗ допускает такую архитектуру (АР-03, стр. 2). Пользователь начинает с `wizard.py` или его актуальной Windows-обёртки, а не вызывает предметные модули вручную.

```text
      ЛОКАЛЬНЫЙ ПК/ВМ, только учебные данные
      ┌──────────────────────────────────────────────────────────┐
      │ START_WINDOWS.cmd / wizard.py                            │
      │ диагностика, SHA-256, режим, отдельная БД, тесты, backup   │
      ├──────────────────────────────────────────────────────────┤
      │ Браузер 127.0.0.1        HTTP, Authorization: Bearer      │
      │ source/frontend/shell/suite.html + UI assets  ────────────────────────────┐    │
      │ локальные ECharts/Golos/Tabler                       ▼    │
      │              suite.Handler / композиция маршрутов        │
      │              portal (сеанс) → access (назначение)         │
      │              → предметное право + состояние              │
      │                       │                                  │
      │       ┌───────────────┼─────────────────┐                │
      │       ▼               ▼                 ▼                │
      │ org/contracts    Членство/КАУ/КК    Финансы/ДК/право     │
      │ СЭД/поручения    Совет/ГД/службы     Обмен/помощники13    │
      │       └───────────────┼─────────────────┘                │
      │                       ▼                                  │
      │               app.connect() → SQLite                    │
      │ версии, назначения, история, доказательства/BLOB, события│
      │                       ▲                                  │
      │       локальное расписание, очередь и резервирование     │
      │                                                          │
      │ source/modules/exchange/reference13.py ──→ data/reference13 (read-only + SHA)    │
      │     отдельный источник, не рабочие дела/договоры/платежи   │
      └──────────────────────────────────────────────────────────┘
      ВНЕ локального контура: публичная витрина (отложена),
      почта/банк/ЕИС/НОСТРОЙ/ФНС/реальная СЭД и LLM (не подключены).
```

Система рассчитывает локальные сигналы, задачи и черновики. Компетентное утверждение — отдельный серверный переход. Связь между конечными модулями выполняется через точную запись, версию, источник и допустимое действие; ни модуль мониторинга, ни браузер не переписывает подписанный/подтверждённый факт сам. Совпадающий ID разных таблиц — не идентичность; при обмене ссылаться на владельца сущности (module/type + id + версия + SHA при необходимости).

## 2. Дерево и ответственность файлов

| Путь (от корня) | Назначение |
|---|---|
| `wizard.py`, `START_WINDOWS.cmd`, `tools/bootstrap/bootstrap_windows.ps1`, `tools/bootstrap/bootstrap_dependencies.json`, `start.sh`, `install.py` | Оркестрация локальной установки/диагностики/запуска и исторических режимов. Windows: проверка SHA комплекта, обнаружение рабочего Python 3.10+ или проверенный локальный официальный CPython 3.14.11 ZIP, `--dev-tools` для отдельного Node; см. `documents/guides/START_LOCAL_TEST.md`. `install.py`/`source/pilot.py` также нужны исторической проверке: не использовать их для запуска полного стенда напрямую. |
| `manifest.json`, `.gitattributes` | Целостность поставки/предсказуемые байты при Git checkout. SHA-256 файлов исходников, локальных ресурсов и документов. Не манифест рабочих данных. |
| `source/core/`, `source/modules/` | Python-сервер и предметные модули по направлениям; тестов в `source/` нет. |
| `source/config/`, `source/frontend/`, `source/frontend/assets.json` | Конфигурация, UI (оболочка/направления/legacy/vendor), явное сопоставление прежних URL с локальными файлами. |
| `source/layout.py` | Единственная карта локальных путей и совместимых импортов; сохраняет публичные имена старых Python-модулей без копирования исходников. |
| `tests/` | Изолированные модульные, HTTP, DOM, браузерные, сценарные и установочные тесты; запуск из корня через `tests/run.py`. |
| `source/frontend/vendor/` | Версионные автономные зависимости UI: `source/frontend/vendor/echarts.common-6.1.0.min.js` (LICENSE/NOTICE/d3), Golos Text 5.3.1 (OFL), Tabler Icons 3.61.0 (MIT), provenance и SHA. Не редактировать минифицированный vendor; обновлять источник/версию/лицензии и тестировать автономность. |
| `source/config/schema.json`, `source/config/roles.json`, `source/config/ai_passports.json` | Базовая конфигурация 55 логических реестров, 28 исходных ролей и 26 паспортов. Специализированная авторизация расширяет это динамически; число/состав учётных записей полного стенда не равны числу исходных ролей. |
| `source/modules/launchers/part2_launch.py`, `source/modules/launchers/part3_launch.py` … `source/modules/launchers/part13_launch.py` | Проверка исключительной метки режима и учебные `seed`; при последовательном наполнении создаются только новые синтетические записи. Части 10 и 11 исторически отдельные ветви после 9; часть 12 объединяет, 13 расширяет. |
| `data/reference13/` | Проверенный локальный снимок публичных справочных источников, даты, URL, SHA, отдельный манифест и PDF. Не импортировать в рабочие записи. |
| `documents/specifications/`, `documents/guides/`, `documents/development/`, `documents/acceptance/`, `documents/archive/` | ТЗ, планы и эпики, решения, исторические QA-отчёты, инструкции частей; новые карты приёмки/сопровождения. История не определяет актуальный статус без свежей проверки. |
| `tools/verify_install.py`, `tools/extended_check.py`, `tests/integration/test_wizard.py`, `test_part*_launch.py`, `tools/part15_acceptance.py`, `tests/integration/test_part15_acceptance.py` | Изолированная установка, тесты входа/выхода, восстановление, расширенный регрессионный прогон, фактическое HTTP для новых/старых режимов, 19-групповая матрица локальной приёмки. |
| `tests/support/dev_node.py` | Единая диагностика доступного Node.js версии 18+ для вспомогательных JS/DOM-тестов разработчика. Не зависимость рабочего HTTP, не замена настоящему браузеру. |
| `tools/build_local_release.py`, `documents/development/THIRD_PARTY_LICENSES.md` | Прозрачная упаковка после тестов: явное включение исходников (`prepare` только разработчик), `check`, `archive` при совпадении манифеста с обоими протоколами. Версии и лицензии зависимостей. |
| `tests/{unit,http,frontend}/test_*.py`, `tests/frontend/test_*_ui.js`, `tests/browser/part*_browser_acceptance.py` | Предметные, серверные тесты, DOM-имитация и реальные браузерные сценарии (последние требуют исполняемого Chrome/Edge/Chromium). |
| `pilot-work-part13/` и иные `pilot-work*` (создаются при запуске) | Отдельная изменяемая учебная база, журнал, верификация, блокировка, резервные копии. **Не исходники и не содержимое поставочного ZIP/Git.** |

## 3. Базовое ядро и предметный API

### 3.1. Ядро

- `source/core/app.py`: база `app.DB`, соединение `app.connect`, базовые схемы `entries`, `links`, `audit` и каталог полей. `ClosingConnection` гарантирует закрытие SQLite-соединения после контекста; `PRAGMA foreign_keys=ON`. Многочисленные предметные модули импортируют этот API; не менять его смысл при декомпозиции.
- `source/core/portal.py`: `ROLES`, учётные записи, scrypt с солью, вход/выход, локальные сессии, активность. Старый статический ролевой доступ оставлен для исторических режимов, не является окончательной политикой в частях 4–13.
- `source/core/access.py`: активные назначения, сроки и отзыв, проверка области записи и поля, переключение роли, передача прав/задач; `source/core/authority_r.py`: отдельные процедурные компетенции с основанием. Предметные `*_scopes`, `*_mandates`, `*_grants` дополняют общую ACL. Защита от технического присвоения прав и старых/отозванных назначений — отдельная проверка.
- `source/core/suite.py`: публичная точка входа полноценного HTTP-приложения. Режимы/разрешённые assets и маршруты, аутентификация, ограничение narrow-кабинета, единый контекст запроса, выдача JSON/вложений, вызов предметного `get/post`. `source/modules/governance/next12_integration.py`, `source/modules/exchange/next13_integration.py` добавляют модули, узкие полномочия, sections и защищённые логины. Эта граница не должна превращаться в место реализации всех бизнес-правил.
- `source/modules/workspace/workspace5.py`, `source/modules/workspace/workspace7.py`, `source/modules/workspace/workspace8.py`, `source/modules/workspace/workspace_next.py`, `source/modules/workspace/analytics.py`, `source/modules/membership/cabinet7.py` — ролевые композиции пользовательских представлений. Dashboard/sidebar не источник полномочий, только выдача уже разрешённого результата.
- `source/core/security.py`, `source/modules/legacy/admin_config.py`, `source/modules/legacy/release4.py`, `source/modules/legacy/automation.py`, `source/modules/legacy/ai_center.py`, `source/modules/legacy/completion.py`, прежние `member*.py`, `source/modules/legacy/control.py`, `source/modules/legacy/finance.py`, `source/modules/legacy/staff.py`, `source/modules/legacy/management.py`, `source/modules/legacy/governance.py`, `sed*.py`, `source/modules/legacy/workflow.py`, исторические страницы и `README-*`: унаследованная основа, используется для совместимости/старых проверок. Не подключать на новом маршруте автоматически. В частности, универсальные старые записи и проекты не должны обойти специализированные переходы.
- В части 15 из ядра выделены технические границы: `source/core/core_http.py` — точная длина JSON и схема заголовка; `source/core/core_db.py` — общие защитные примитивы SQLite/append-only (не промышленное внешнее журналирование); `source/core/core_access_state.py` — расчёт цепочки назначений с единой датой и request-local снимком; `source/core/core_assets.py` — явно допустимые локальные ресурсы и совместимые страницы; `source/core/core_routes.py` — распознавание фиксированных маршрутов/режимов без выдачи полномочия. `suite.Handler`, `app.connect`, предметные `get/post` сохраняют публичный контракт; HTTP-парсинг и таблица маршрутов не дают права на данные.

### Внутреннее разделение крупных предметных модулей в части 15

| Публичный вход сохраняется | Выделенные зоны ответственности |
|---|---|
| `source/modules/documents/documents6.py` | `source/modules/documents/documents6_model.py` — модель/формат/версии; `source/modules/documents/documents6_policy.py` — полномочия и маршрутизация; `source/modules/documents/documents6_evidence.py` — опись, проверка байтов/SHA; `source/modules/documents/documents6_read.py` — пакетные ролевые проекции, поиск/экспорт. |
| `source/modules/membership/membership7.py` | `source/modules/membership/membership7_schema.py` — схема и additive upgrade; `source/modules/membership/membership7_rules.py` — чистые учебные правила шаблона, сроков, сумм и кворума (не нормативный тариф); `source/modules/membership/membership7_workflow.py` — атомарные командные переходы регистрации, проверок и Совета. `source/modules/membership/membership7_access.py` сохраняет свои scoped полномочия и эпизоды. |
| `source/modules/control/control9_schedule.py` | `source/modules/control/control9_schema.py` — схема графиков/назначений/проверок/источников; `source/modules/control/control9_calendar.py` — чистые учебные календарные вычисления (Пн–Пт без праздников); `source/modules/control/control9_inspection.py` — переходы конкретной проверки от группы до результата и доказательств, с переиспользованием общего API графика и живой компетенции. |
| `source/modules/portfolio/portfolio8.py` | `source/modules/portfolio/portfolio8_model.py` — структура, устойчивые ключи/версии; `source/modules/portfolio/portfolio8_scope.py` — разрешённые канонические карточки и связи; `source/modules/portfolio/portfolio8_rules.py` — факты и чистое сравнение Decimal; `source/modules/portfolio/portfolio8_parties.py` — стороны и типизированные связи, независимое подтверждение. |
| `source/modules/legal/legal10.py` | `source/modules/legal/legal10_schema.py` — схема; `source/modules/legal/legal10_common.py` — базовая валидация/константы/атомарность; `source/modules/legal/legal10_access.py` — точные мандаты; `source/modules/legal/legal10_evidence.py` — scoped файлы; `source/modules/legal/legal10_finance.py` — снимки финансового основания, не операция; `source/modules/legal/legal10_seed.py` — синтетическое наполнение. |
| Общие примитивы предметных областей | `source/modules/shared/domain_evidence.py` — сверка зафиксированных байтов/описи; `source/modules/shared/domain_text.py` — буквальное сравнение пользовательского кириллического текста в SQLite (Python casefold), а не разрешение на чтение. |
| `source/modules/finance/finance11_ledger.py` | `source/modules/finance/finance11_ledger_schema.py`, `source/modules/finance/finance11_ledger_scope.py`, `source/modules/finance/finance11_ledger_values.py` — схема/назначение финансовой области/чистая нормализация денежных значений и ключей; журнал владеет переходами. |
| `source/modules/finance/finance11_reconcile.py` | `source/modules/finance/finance11_reconcile_schema.py`, `source/modules/finance/finance11_import_format.py`, `source/modules/finance/finance11_reconcile_imports.py` — схема, строгий формат и атомарный импорт; сверки/сводные акты — в главном модуле. |
| `source/modules/finance/finance11_obligations.py` | `source/modules/finance/finance11_obligation_schema.py`, `source/modules/finance/finance11_membership_basis.py` — схема и точное основание/версия дела, сроки и правила взносов без реестровых мутаций. |
| `source/modules/finance/finance11_loans.py` | `source/modules/finance/finance11_loan_schema.py`, `source/modules/finance/finance11_loan_math.py`, `source/modules/finance/finance11_loan_store.py`, `source/modules/finance/finance11_loan_views.py` — схема, чистые вычисления, scoped хранение/чтение и проекции; команды и независимое утверждение в основном модуле. |
| `source/modules/governance/governance12_execution.py`, профильное применение | `source/modules/governance/governance12_membership_evidence.py` — проверка цепочки точного решения по членству. |

Подробные причины, отрицательные сценарии и фактические SQL-замеры финансового/обменного рефакторинга — [PART_15_C_AUDIT_REPORT.md](../acceptance/PART_15_C_AUDIT_REPORT.md); независимые проверки — [T15_CORE_REVIEW.md](../acceptance/T15_CORE_REVIEW.md) и [T15_C_INDEPENDENT_REVIEW.md](../acceptance/T15_C_INDEPENDENT_REVIEW.md). Актуальное интегрированное состояние и ограничения — [PART_15_16_REPORT.md](../acceptance/PART_15_16_REPORT.md); сопоставлять проверку с конкретным манифестом, не переносить промежуточные показатели. Не удалять совместимые импорты просто потому, что функция вынесена в отдельный Python-файл. В крупных предметных модулях остались жизненные циклы и серверные команды: это содержательные границы, не повод механически разделять каждую функцию.

### 3.2. Карта маршрутов (основные группы)

Полный контракт — функции `get(c,u,path,q)`/`post(c,u,path,d)` владельца и тесты. Таблица — навигация, не разрешение на действие/гарантия, что все методы доступны любой роли. `c` — SQLite-соединение текущего запроса; `u` — установленная сервером активная личность и роль; `path` — путь маршрута, `q` — разобранный query string, `d` — JSON. Возвращаются `status, payload`, для выдачи файла — `status, bytes, mime, filename`. Проверять конкретный метод, маршрут, текущий режим, назначение, область, версию и предметное полномочие.

| Группа HTTP | Владелец Python | Публичный интерфейс/предназначение |
|---|---|---|
| `POST /api/login`, `/api/logout` | `source/core/portal.py`, `source/core/suite.py`, `source/core/access.py` | Локальный индивидуальный сеанс, отзыв и активная роль. Нет общего пароля. |
| `/api/access/*` | `source/core/access.py`, `source/core/authority_r.py` | Мои роли, переключение, назначения, технический CRUD/подтверждение и история в рамках матрицы. |
| `GET /api/suite/dashboard`, `POST /api/suite/password` | `source/core/suite.py` | Совместимый вход рабочего пространства и изменение собственного пароля. |
| `/api/organizations`, `/api/organizations/...` | `source/modules/organization/organization.py` | Карточки, scoped список/поиск, правки, документы, заявки, история. |
| `/api/contracts`, `/api/objects` и дочерние | `source/modules/organization/contracts.py` | Договоры/объекты, связанные заявки и связи M:N, версия и подтверждение. |
| `/api/workspace5/dashboard`, `/api/workspace5/search`, `/api/workspace5/organization/<id>`; `/api/workspace5/analytics` | `source/modules/workspace/workspace5.py`, `source/modules/workspace/analytics.py` | Ролевые показатели, поиск, аналитика. Навигация новых модулей добавляется композицией. |
| `/api/documents6`, `/api/documents6/templates`, `/<id>/action`, `/<id>/files`, `/<id>/export` (относительно `/api/documents6`) | `source/modules/documents/documents6.py` | СЭД: версии, маршрут, материалы, опись/экспорт. |
| `/api/tasks6`, `/api/notifications6` | `source/modules/documents/tasks6.py` | Деловые поручения, уведомления и прочтение. |
| `/api/membership7/cases`, `/api/membership7/representatives`, `/api/cabinet7` | `source/modules/membership/membership7.py`, `source/modules/membership/membership7_access.py`, `source/modules/membership/cabinet7.py` | Кандидат, дела и представители, своя проекция члена. |
| `/api/selfcontrol7` | `source/modules/membership/selfcontrol7.py` | Шаблон, версии ответов, доказательства, ручная передача. |
| `/api/portfolio8/{contracts,objects,parties}`, `/api/risks8`, `/api/import8`, `/api/notifications-r` | `source/modules/portfolio/portfolio8.py`, `source/modules/portfolio/risks8.py`, `source/modules/portfolio/import8.py`, `source/modules/workspace/notifications_r.py` | Портфель, оценка и публикация разрешённого результата, preview/сверка, точные уведомления. |
| `/api/control9/{schedule,findings,acts,member-requests}` | `source/modules/control/control9_schedule.py`, `source/modules/control/control9_findings.py`, `source/modules/control/control9_acts.py`, `source/modules/control/control9_member.py` | Графики, группа/проверка, замечания, акт, возражения и копии. |
| `/api/discipline10/*`, `/api/legal10/*` | `source/modules/legal/discipline10.py`, `source/modules/legal/legal10.py`, `source/modules/governance/next12_integration.py` | Предметные дела, действия, мандаты, протоколы и проверенные материалы. |
| `/api/finance11/{funds,accounts,entries,proposals,evidence}` | `source/modules/finance/finance11_ledger.py` | Раздельный учебный денежный учёт и предложения. |
| `/api/finance11/{imports,reconciliations,acts,fund-acts}` | `source/modules/finance/finance11_reconcile.py` | Источник, сопоставление/расхождение, акт сверки. |
| `/api/finance11/{rules,obligations,allocations,markers,charge-corrections,allocation-suggestions,member-acts,member-obligations,case-obligations}` | `source/modules/finance/finance11_obligations.py` | Начисление, назначение платежа, актуальная отметка и отдельный акт. |
| `/api/finance11/{loans,loan-allocations,security,placements}` | `source/modules/finance/finance11_loans.py` | Исторические займы/размещения и обеспечение. |
| `/api/governance12/{meetings,calendar,agendas,mandates,organs}` | `source/modules/governance/governance12_core.py` | Органы/мандаты/заседания и проект повестки. |
| `/api/governance12/{records,decisions,sources}` | `source/modules/governance/governance12_record.py` | Регистрация внешних решений, два независимых подтверждения, канонический источник. |
| `/api/governance12/{execution,reports,task-drafts,gd}`; `/api/governance12/services/*` | `source/modules/governance/governance12_execution.py`, `source/modules/governance/governance12_services.py` | Исполнение решений/распоряжений, отдельные службы и поручения. |
| `/api/exchange13/*`, `/api/exchange13-bridge/*`, `/api/monitor13/*` | `source/modules/exchange/exchange13.py`, `source/modules/exchange/exchange13_bridge.py`, `source/modules/exchange/monitor13.py`, `source/modules/exchange/next13_integration.py` | Локальные версии источников, наблюдения, мост к native, задания/история мониторинга. |
| `/api/assistants13/*`, `/api/bulletin13/*` | `source/modules/exchange/assistants13.py`, `source/modules/exchange/bulletin13.py` | Локальные детерминированные проекты и версионный внутренний вестник. |
| `GET /api/reference13/{summary,sources,documents,organizations}` и дочерние (PDF: `documents/<id>/file`) | `source/modules/exchange/reference13.py` | Датированные справочные сведения. Разрешённый POST возвращает 405, источник не изменяется. |

Не переносить функцию со старого префикса, оставив незащищённую точку входа. Для нового модуля: добавить чёткое владение префиксом, gate режима, `init`/миграцию, предметные проверки, навигацию только из серверной разрешённой проекции, assets только нужного режима и тесты старых/новых режимов. Технические helpers общего формата HTTP безопасно переиспользовать, не смешивать их с предметными мандатами и SQL.

### 3.3. Путь защищённого запроса

1. Браузер получает статический HTML/JS того режима. Клиент отправляет `Authorization: Bearer <сеанс>`; вход извлекается сервером, нельзя доверять login/role из пользовательского JSON. Не считать JS-кнопку/скрытие полей авторизацией.
2. `suite.Handler` маршрутизирует только разрешённые для текущего режима методы/пути. `portal` проверяет сеанс и активность. В частях 4+ `access.identity` и текущая роль/назначения уточняют область, узкий кабинет допускается только к предназначенным маршрутам. Предметный модуль проверяет свою компетенцию, доказательства, scope записи и состояние/версию.
3. Изменяющий запрос использует согласованную транзакцию SQLite; после `BEGIN IMMEDIATE` проверяются актуальные полномочия, состояние и версия. Для профильных операций, которые возвращают статус вместо исключения, следить за rollback/savepoint при ошибке, не оставлять частично созданный факт. Не отправлять успешный ответ раньше фиксации данных. Не превращать `Reject`/401/403/404/409 в ошибку с раскрытием чужих сведений. Конфликт возвращает понятную причину в пределах доступной области.
4. Чтение строится на scoped выборке до поиска/счётчиков/пагинации, затем projection полей. Получение файла/истории заново проверяет право на родительский объект и конкретный материал. Метаданные чужой записи также могут раскрывать факт её существования. Статические ссылки, имена файлов и заголовки не должны обходить авторизацию.
5. Ответ JSON/безопасный материал получает только нужный извлечённый набор, UI выводит текст безопасно, не вставляет непроверенную разметку и не хранит токен/секрет в постоянном хранилище. `suite.Handler` выдаёт ограничивающие заголовки; локальное приложение не является производственным защищённым шлюзом.

## 4. Модель данных: логические реестры и предметные таблицы

Не существует одной таблицы на каждый из 55 реестров. `source/config/schema.json` задаёт логические схемы и отношения. `entries` хранит устойчивый внутренний ID, номер реестра, title, source, owner, статус, deadline, JSON `data`; `links` исторически описывает единственную ссылку на поле; `audit` — базовые события. Специализированные модели добавляют собственные стабильные идентификаторы, версии и доказательства, не ограничиваясь JSON. Часть 3 ввела настоящие M:N связи, последующие части — отдельные таблицы процедур. Права и должностные мандаты — также данные, не статический if по названию должности.

Ниже — важные таблицы (не полный DDL). Поля и связи уточнять из `init()`/`init_schema(c)` и миграций соответствующего модуля, а не создавать самостоятельно. Для справочного пакета таблиц рабочей БД нет. Отдельно проверять `PRAGMA foreign_key_check` и `PRAGMA integrity_check` на копии.

| Домен и таблицы | Отношения/инварианты |
|---|---|
| `entries`, `links`, `audit` (`source/core/app.py`) | Базовые общие карточки и логический тип реестра. Не изменять существующие JSON-факты обходным SQL; использовать владельца предметной модели. |
| `accounts`, `scope`, `access_log`; `member_accounts`; `access_people`, `access_appointments`, `access_registry_requests`, `access_tasks`, `access_transfers`, `access_task_history`, `access_audit`; `authority_appointments_r`, `authority_history_r` | Аккаунт может иметь много назначений. Интервалы, область, отзыв/замещение и основание; история передачи. Базовый `scope` нужен исторической совместимости. Процедурный мандат не выдаётся названием роли. |
| `org_meta`, `org_scope`, `org_history`, `org_files`, `org_requests`, `org_events` | Профиль и отдельные подтверждения, файлы по разрешённому ID. Организация №1 — устойчивая карточка, не текущий юридический статус сам по себе. |
| `co_meta`, `co_links`, `co_link_history`, `co_history`, `co_requests`, `co_files`, `co_events`, `co_object_scope` | Договор №4 и объект №5 с версиями; M:N через `co_links` с периодом/версией/историей. Один объект не раскрывает чужой договор. Повторный договор — отдельная карточка. |
| `documents6`, `doc_seq6`, `doc_versions6`, `doc_files6`, `doc_history6`, `doc_queues6`; `business_tasks6`, `business_task_history6`, `notifications6` | Документ 1:N версий, файлов, истории; согласование точной версии; связанные поручения и локальная очередь/прочтение. Опись и хеш, ручное утверждение, отсутствие внешней отправки. Дела/документы не удаляются ради видимости. |
| `membership_cases7`, `membership_events7`, `membership_files7`; `membership_current7`, `membership_episode_events7`, `membership_exit_orders7`, `membership_case_assignments7`, `membership_applicants7`, `membership_intake7`, `membership_representatives7`, `membership_rep_history7` | Кандидатское дело и устойчивый ID организации; членство — текущая проекция и исторические эпизоды. Оформление требует подтверждённых оснований; доступ представителя не равен доступу организации без срока/мандата. |
| `selfcontrol_cases7`, `selfcontrol_files7`, `selfcontrol_submissions7`, `selfcontrol_history7`, `selfcontrol_referrals7`, `selfcontrol_notices7` | Версионные ответы и доказательства, отдельная ручная передача профильной проверки. |
| `p8_cards`, `p8_requests`, `p8_facts`, `p8_fact_history`, `p8_parties`, `p8_party_links`, `p8_repeats`, `p8_checklists`; `risk_rules8`, `risk_assignments8`, `risk_cases8`, `risk_observations8`, `risk_evidence8`, `risk_handoffs8`, `risk_publications8`; `import_batches8`, `import_rows8`, `import_history8`; `notifications_r`, `notification_evidence_r` | Факт источника/наблюдение, правило, оценка и результат отдельно. Устойчивый ключ и квалифицированный риск. Пакет/строка/сверка ещё не нативный факт. |
| `control9_plans`, `control9_plan_rows`, `control9_votes`, `control9_inspections`, `control9_mandates`, `control9_group`, `control9_checklists`, `control9_conflicts`, `control9_inspection_evidence`, `control9_load_exceptions` | План → строки/проверки/группа, отдельные полномочия и конфликт; утверждённые версии/хеши. Данные состава, сроки и исключения не подменяют фактический результат. |
| `findings9`, `finding_inspections9`, `finding_sources9`, `finding_evidence9`, `finding_measures9`, `finding_recurrences9`; `acts9`, `act_versions9`, `act_evidence9`, `act_copies9`, `act_receipts9`, `act_objections9`, `act_handoffs9`; `control9_member_requests`, `control9_member_responses`, `control9_member_evidence`, `control9_member_reviews` | Связь замечания с источниками/проверками; доказательства и меры; акт 1:N версий и разрешённых копий. Возражение/частичное устранение не закрывает акт автоматически. |
| `dk10_people`, `dk10_participant_rights`, `dk10_mandates`, `dk10_cases`, `dk10_evidence`, `dk10_materials`, `dk10_decisions`, `dk10_events` | Дело ДК, точные материалы, участник и временные права, зафиксированное внешнее решение и его исполнение. |
| `legal10_scopes`, `legal10_cases`, `legal10_files`, `legal10_mandates`, `legal10_actions`, `legal10_deadlines`, `legal10_history`, `legal10_finance_packets` | Судебно-правовое основание/действие, независимая проверка и действующая доверенность конкретного дела. Финансовый пакет привязан к действующим расчётам, не платёж. |
| `f11_accounts`, `f11_people`, `f11_scopes`, `f11_evidence`, `f11_proposals`, `f11_events`, `f11_history` | Учебные счета VV/ODO/OPERATING, денежные события неизменяемы, `amount_cents` целое в копейках, отдельное предложение и подтверждение другой физической личностью. Отмена через компенсирующую запись. |
| `f11_imports`, `f11_import_rows`, `f11_reconciliations`, `f11_fund_acts`, `f11_fund_act_accounts`; `f11_rules`, `f11_obligations`, `f11_allocations`, `f11_charge_corrections`, `f11_markers`, `f11_member_acts` | Выписка → факты → сверка → распределение. Недоступные данные не ноль; маркер считается только из подтверждённых компонентов, не из свободной отметки. |
| `f11_loans`, `f11_loan_terms`, `f11_loan_schedule`, `f11_placements`, `f11_placement_terms`, `f11_loan_allocations`, `f11_loan_security`, `f11_loan_handoffs` | Только исторические правомерно заданные учебные суммы и наблюдения. Тело/проценты/обеспечение/банковский факт отдельно, не новая выдача. |
| `g12_people`, `g12_grants`, `g12_mandates`, `g12_meetings`, `g12_evidence`, `g12_meeting_history`; `g12_records`, `g12_record_withdrawals`, `g12_attestations`, `g12_decisions`, `g12_decision_points` | Орган/мандат → заседание → запись внешнего протокола → независимые удостоверения → решение → точки исполнения, каждая с точной связью. Нет живого голосования. |
| `governance12_task_drafts`, `governance12_exec_history`, `g12_officer_grants`, `g12_officer_records`, `g12_officer_evidence`, `g12_profile_applications`; `gov12_service_people`, `gov12_service_mandates`, `gov12_service_requests`, `gov12_service_events`, `gov12_service_files` | Исполнение по пункту решения или распоряжению, связь с профильным действием однократна; служебное поручение по собственному мандату. |
| `p13_sources`, `p13_source_versions`, `p13_grants`, `p13_runs`, `p13_observations`, `p13_native_links`, `p13_native_history` | Источник/версия → пакет → наблюдение → актуальный нативный связанный проект с проверкой SHA/INN/версии/области. Карантин и конфликт не стирают последний хороший факт. |
| `monitor13_jobs`, `monitor13_schedule_versions`, `monitor13_runs`, `monitor13_attempts`, `monitor13_findings`, `monitor13_run_facts`, `monitor13_finding_events`; `assistant13_settings`, `assistant13_settings_history`, `assistant13_jobs`, `assistant13_events` | Локальные задания и попытки, расписание/lease, результаты только по разрешённым фактам. Помощник выполняет правила, не внешнюю модель и не бизнес-переход. |
| `b13_people`, `b13_grants`, `b13_articles`, `b13_article_events`, `b13_issues`, `b13_issue_events`; `data/reference13/*` | Версионные внутренние материалы и выпуски; отдельный неизменяемый справочник без рабочих FK. Никакой анонимной витрины. |

### 4.1. Взаимодействия между областями

```text
Организация ──< договоры >──< объекты
       │             │              │
       │             └── портфель/наблюдение ── риск ── пакет КК
       │                                          │
       ├── заявление/эпизод членства              ▼
       │   ├─ материалы/КК                   график/проверка
       │   ├─ решение Совета (точный внешний документ) │
       │   ├─ финансовый маркер                    замечание
       │   └─ техническое оформление                  ▼
       │                                             акт ──> ДК
       ├─ поручения / документы / уведомления              │
       └─ самоконтроль ── ручная передача ─> замечание      ▼
                                        правовое дело / КФ / исполнение
  УИТ: подготовка/технические факты ≠ компетентное решение.
```

Порядок стрелок иллюстрирует связи, не выдачу полномочий. Каждый переход проходит собственное правило и версию; при отсутствии актуального доказательства цепочка прерывается. История прошлых этапов сохраняется. Документ, который уже принят юридически, не отменять автоматическим наблюдением о потере актуальности: фиксировать новое событие и требовать надлежащее разбирательство.

### 4.2. Обмен, идентификаторы, доказательства

- Внутренний ID записи устойчив; внешний идентификатор имеет смысл только с источником/типом и областью. Для конкретного реестра организации проверяются точный ИНН (и ОГРН, если указан) и полномочия владельца. Подмена внешнего ID или не подтверждённая неоднозначность уходит в карантин.
- CAS: обновляется ожидаемая версия; существенный переход отдельно. История и подтверждённое доказательство должны содержать дату, автора, причину, точную версию и связанный ID. SHA фиксирует байты/каноническое представление, но не доказывает полномочие или юридическую достоверность документа.
- Файлы в предметных BLOB/таблицах доказательств, с допустимыми типами/размерами и проверкой SHA. Лимиты различаются по модулю. Не отдавать файл по имени пути, `file_id` из другого дела или произвольному URL; извлечение из родителя и авторизация обязательны.
- Финансовые деньги в модуле 11 — **целые копейки**, не float; API принимает строгие десятичные значения и не преобразует неизвестное в ноль. Суммы в старых формах/договорах имеют другой контракт (десятичные строки), не менять формат без миграции.
- У учебного мониторинга времена запуска/интервалы МСК; даты событий, версия источника и время записи различны. Учебный календарь Пн–Пт без праздников в ряде процессов не является официальным производственным календарём. Использовать фиксированное время в тестах срочности и повторов.

## 5. Интерфейс и ассеты

`source/frontend/shell/suite.html` — оболочка, `source/frontend/shell/suite.js` — координация сеанса и общего интерфейса. В части 15 отдельно выделены `source/frontend/shell/suite-sections.js` (инвентарь UI/карты секций), `source/frontend/shell/suite-navigation.js` (разрешённое меню/навигация), `source/frontend/shell/suite-dashboard.js` (дополнительные блоки рабочей панели), `source/frontend/shell/suite-legacy.js` (исторические реестры/пользователи/сверка), `source/frontend/modules/shared/flow_record_ui.js` и `source/frontend/modules/shared/flow_record_ui.css` (общий цикл записи, список/карточка/ручное сохранение/версии и доказательства); `source/frontend/shell/workspace5_plots.js` (графики SVG/ECharts, доступный текст и освобождение ресурсов); `source/frontend/modules/finance/finance11_metadata.js` (чистые подписи, типы полей, схемы форм/преобразования без DOM/HTTP); `source/frontend/shell/suite.css`/`source/frontend/shell/design.css` — общие токены/композиция D, `workspace5.*`, `workspace6.*`, `structure6.*` — главная/формы/схема; `org.*`, `contracts.*`, `access_ui.*`, `membership7_ui.*`, `cabinet7_ui.*`, `portfolio8_ui.*`, `risks8_ui.*`, `import8_ui.*`, `control9_*_ui.*`, `discipline10_ui.*`, `legal10_ui.*`, `finance11_ui.*`, `governance12_ui.*`, `part13_ui.*`, `reference13_ui.*` — локальные страницы. Навигация знает разделы, но не определяет серверное разрешение. Новый модуль не должен вручную дублировать общую панель и модальные окна, пользуйтесь существующими helpers и стилем; крупный экран разумно разделить на независимую форму, список, график и проверяемую проекцию.

Ресурсы доставляются сервером по явно разрешённым путям, не произвольное чтение файлов каталога `source`. Legacy HTML сохранён для старых режимов; в полной сборке защищён mode gates. При добавлении JS/CSS обновить `source/frontend/shell/suite.html` и серверный перечень используемых assets, порядок загрузки, зависимости и тесты старых режимов. Отдельно проверить отсутствие внешних запросов и доступность файлов `vendor/` при отключённой сети. Не рисовать KPI из списка одной страницы, если заголовок говорит о всём портфеле; использовать проверенный агрегат, неполный охват отмечать. Не сохранять карточки, пароли/токены в localStorage; допустимы только несекретные пресеты фильтров в области активной роли и адреса.

## 6. Установка, режимы, фоновые операции и восстановление

`START_WINDOWS.cmd` вызывает `tools/bootstrap/bootstrap_windows.ps1` с локальным `tools/bootstrap/bootstrap_dependencies.json`, сначала проверяя целостность, затем наличие требуемого Python; при отсутствии требуется ручная установка либо заранее предоставленный официальный CPython ZIP, проверяемый и распаковываемый в частный `.guild-runtime`; Node — только для `--dev-tools`. Сетевое скачивание компонентов отключено во всех режимах. После подготовки штатное приложение работает офлайн. `wizard.py` связывает выбранный режим с отдельной БД и флагами окружения, очищает нежелательные внешние параметры, проверяет целостность исходников, запускает тесты на временной копии, инициализирует новую базу во временном файле, проверяет SQLite, атомарно создаёт итоговый файл, запускает сервер на loopback и локальный maintenance/monitoring. При старте уже существующей допустимой базы не перезаписывает ее. Первый запуск выводит случайные учебные логины/пароли, дальнейший запуск не переиздаёт их. Проверить `wizard.py --help` вместо предположений о параметрах.

| Режим | Связь |
|---|---|
| 2–9 | Отдельные учебные варианты, нарастающий набор возможностей. Каждому — эксклюзивная метка режима. |
| 10 | Исторически части 1–9 + ДК/право; финансовый новый режим отсутствует. |
| 11 | Исторически части 1–9 + финансы 11 (без части 10). Нельзя объявить его полным стендом. |
| 12 | Объединённый 1–12. Старые маршруты/регламенты проверяются в существующей совместимости, новые точные зарегистрированные решения обязательны. |
| 13 | Часть 12 плюс 13 и справочное наполнение; база `pilot-work-part13/pilot-part13.sqlite3`, маркер `gilds-part13-synthetic-v1`. Это текущий полный локальный вариант. |
| 14–16 | 14 отложена; 15–16 — качество/поставка, не включают реальную СЭД или дополнительные бизнес-режимы. |

Фоновые операции выполняются только при живом сервере, не обещаны ежедневно при выключенном ПК. Мониторинг — локальный `monitor13.tick` (maintenance), сохраняет попытку, lease, результат и актуальность входов; повтор одного и того же входа не должен автоматически дублировать результат. Уведомления не закрывают дела. Временный сбой не уничтожает последний успешный шаг.

`wizard.backup/health/restore_*` — резервирование SQLite через API backup, проверка целостности и ссылок, отдельный путь и учебная метка; опись локальных файлов справочного пакета в `data/reference13/snapshot_manifest.json`. Проверка копии не равно восстановлению production. Убедиться, что прогон восстанавливает данные, вложения, версии, назначения и возможность входа, а не только открывает файл. Пароли в архиве исходников и протоколе отсутствуют. Runtime-файлы не переносить в Git; при обновлении code schema сначала новая копия, сверка ID, тесты и план отката.

## 7. Архитектурные правила масштабирования

**Сначала измерять.** Те же входные условия и область пользователя, 1 и 100+ доступных строк, число SQL, время, запросы/страница, результат/счётчики, отсутствие чужих фактов. `tests/unit/core/test_backend_performance.py`, тесты прикладных областей, `tools/extended_check.py`. Избегать N+1, фильтровать разрешённые ID до пагинации/поиска, индексы по использованным ключам и verified snapshot, проектировать ограниченные страницы. Проверять `EXPLAIN QUERY PLAN` и устойчивость; нельзя ускорять за счёт исключения срока/отзыва/маскирования, выдачи при устаревшем кэше или перехода к привилегированной роли. Не заявлять промышленные 100 тыс. карточек/50 пользователей без профильного испытания.

**Как дробить файлы.** Модуль должен иметь одну содержательную ответственность. Хорошие точки извлечения: общий HTTP-парсинг/заголовки, вычисление состояния назначения, чистый денежный/срочный расчёт, узкий reachability helper, явная композиция маршрутов, таблица/форма UI; сохранять публичные функции, импорты и тестовые подмены. Не создавать «универсальный» сервис, который выдаёт разрешения по заголовку или смешивает финансы/согласование. Если файл пока крупный из-за цельной предметной схемы — объяснить выбор и способ будущего split, не резать на произвольное число строк.

**Миграция данных.** Для каждой новой схемы — явный DDL/миграция, совместимость с прежними данными, повторяемая проверка на копии; индексы/foreign keys/unique/CHECK и неизменяемые события там, где оправданы. Сохранить историю, модульные ID и SHA. Не изменять режимный marker, не убирать миграционный тест, чтобы старое состояние прошло. SQLite в одном файле ограничивает промышленную конкуренцию; при росте нагрузки отдельно оценить транзакционную СУБД, объектное хранилище, индекс поиска и очереди после измерений, а не переписывать ядро без требований. Внешние адаптеры подключаются на явных интерфейсах, не прямое чтение базы подрядчиком.

**ИБ и будущая эксплуатация.** Локальные права, SHA и защитные заголовки — только исходный уровень. Физический администратор SQLite может изменить схему; триггеры истории не замена внешнему защищённому аудиту. Промышленное размещение, TLS, MFA, управление ключами, архив/подписи, изоляция публичной витрины, резервные копии/восстановление файлов/ключей, журналы событий доступа и инцидентов, поиск, наблюдаемость, договорные SLA — отдельная архитектурная и правовая проверка. Защищённый шлюз ИИ должен иметь минимизацию и разрешение данных/ключей; до этого `assistants13` остаётся правилами и черновиками. Не подключать реальные источники и не открывать `0.0.0.0` по умолчанию.

Следующий разработчик начинает с [краткого старта](../guides/START_DEVELOPER.md), [руководства](DEVELOPER_GUIDE_7.0.md), [трассируемости ТЗ](../specifications/REQUIREMENTS_TRACEABILITY_LOCAL.md) и [сценариев](../acceptance/LOCAL_TEST_SCENARIOS.md), затем сверяет новый итоговый отчёт 15–16 с этой картой. Автоматический протокол `tools/part15_acceptance.py` сохраняется в `pilot-work-part13/acceptance15.json` и относится к конкретному манифесту; не включать runtime-протокол в поставку. Все решения о полномочиях и официальных процедурах подтверждаются отдельно, а не автоматически выводятся из схемы кода.
