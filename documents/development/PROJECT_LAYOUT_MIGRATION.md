# Физическая модульная структура (эпик L)

## Как ориентироваться

Эпик L меняет расположение, а не предметные полномочия, API, учебные данные и утверждённый дизайн. Старый снимок дерева сохранён отдельно; исторические документы внутри [архива](../archive/README.md) не утрачены. Полный состав финального комплекта определяется `manifest.json`.

| Каталог | Ответственность |
|---|---|
| `source/core` | HTTP, SQLite, аккаунты, права, запросы, маршруты и статические ресурсы |
| `source/modules/organization` | Полная карточка организации, договоры и объекты |
| `source/modules/workspace` | Рабочие панели, аналитика, уведомления |
| `source/modules/documents` | СЭД и поручения |
| `source/modules/membership` | Членство, представители, кабинет, самоконтроль |
| `source/modules/portfolio` | Портфель КАУ, риски, импорт |
| `source/modules/control` | Контрольный комитет и проверки |
| `source/modules/legal` | Дисциплинарное производство и юридические дела |
| `source/modules/finance` | Финансовый учёт, сверка, обязательства, займы и размещения |
| `source/modules/governance` | Органы управления, решения, исполнение, вспомогательные службы |
| `source/modules/exchange` | Локальный обмен, мониторинг, помощники, вестник и справочник |
| `source/modules/shared` | Общие безопасные вспомогательные функции предметных модулей |
| `source/modules/launchers` | Подготовка исключительно учебных данных, режимов и метаданных частей |
| `source/modules/legacy` | Совместимость с проверенными историческими режимами |
| `source/config` | JSON-схемы, базовые роли и исходные паспорта |
| `source/frontend/shell` | Общая сессия и навигация, рабочий стол, формы, дизайн-система |
| `source/frontend/modules` | UI по предметным областям; shared-компоненты переиспользуются |
| `source/frontend/legacy`, `source/frontend/vendor` | Совместимые страницы; закреплённые версии зависимостей/лицензии |
| `tests/unit/<направление>` | Предметные проверки / тесты ядра / legacy |
| `tests/http`, `tests/frontend`, `tests/browser`, `tests/integration`, `tests/installer`, `tests/support` | HTTP, автономный DOM, реальный браузер, сквозные/запуск, установка/упаковка, общие тестовые helpers |
| `tools`, `tools/bootstrap`, `tools/maintenance` | Приёмка, верификация, выпуск, локальный bootstrap, обслуживание схемы |
| `data/reference13` | Отдельный неизменяемый снимок датированных публичных материалов; не рабочая БД |
| `documents/guides`, `documents/specifications`, `documents/development`, `documents/acceptance` | С чего начать; ТЗ и утверждённые решения; архитектура и обслуживание; испытания и ревью |
| `documents/archive` | История предыдущих частей, QA, устаревшие входные инструкции и отчёты |

## Совместимость и точки входа

- `START_WINDOWS.cmd`, `start.sh`, `wizard.py` остаются в корне; полный режим — `--part13`. `install.py` и `source/pilot.py` сохранены для исторической проверки, а не для обычного запуска полной версии.
- `source/layout.py` — фиксированное сопоставление локальных директорий. Исторические имена импортов (`app`, `access`, `suite`, `finance11_…`) и `source/pilot.py` совместимы через настройку путей в официальных точках входа, а не через дубли исходников. Запускать из корня, не добавлять пользовательские пути глобально.
- `source/frontend/assets.json` сопоставляет прежнее логическое имя (HTML/JS/CSS/`vendor/...`) с фактическим файлом. HTTP-URL и gates прежних режимов остаются как раньше. Изменяя UI, обновить карту, разрешённый список в `source/core/core_assets.py`, зависимости в `source/frontend/shell/suite.html` и тесты.
- `tests/run.py` — единый runner. Селекторы `test_имя.Класс.test_метод` не зависят от физического каталога; новые тесты размещаются в профильной папке. Тестовые helpers не являются зависимостью рабочего HTTP.
- `tools/verify_install.py` и `tools/extended_check.py` вызываются полным мастером; вручную для сценариев `python tools/part15_acceptance.py`, для подготовленного релиза `python tools/build_local_release.py check`/`archive`. Windows: `START_WINDOWS.cmd --dev-tools --check-only`.
- Рабочая учебная база, пароли, копии, журналы и `.guild-runtime/` создаются после запуска и не являются частью исходного манифеста. Не смешивать с предыдущими каталогами и реальными данными.

Прежняя плоская структура: `source/<module>.py` → `source/core/` либо `source/modules/<направление>/`; старые `source/*.html|*.js|*.css` → `source/frontend/`; `source/vendor/` → `source/frontend/vendor/`; `source/test_*.py`/JS и корневые `test_*.py` → `tests/`; `source/part*_browser_acceptance.py` → `tests/browser/`; bootstrap и инструменты из корня → `tools/`. Исходное ТЗ перенесено без изменения в `documents/specifications/`, старые документы распределены по назначению.

## Файловая карта

Имена сгруппированы по реальным каталогам исходников, тестов и инструментов (без runtime-состояния и кэша).

### `source/`

`layout.py`, `pilot.py`

### `source/config/`

`ai_passports.json`, `roles.json`, `schema.json`

### `source/core/`

`access.py`, `app.py`, `authority_r.py`, `core_access_state.py`, `core_assets.py`, `core_db.py`, `core_http.py`, `core_routes.py`, `portal.py`, `security.py`, `suite.py`

### `source/frontend/`

`assets.json`

### `source/frontend/legacy/`

`admin_config.html`, `ai.html`, `automation.html`, `completion.html`, `control.html`, `finance.html`, `governance.html`, `index.html`, `management.html`, `member.html`, `portal.html`, `sed.html`, `sed6.html`, `staff.html`, `workflow.html`, `workspace.html`

### `source/frontend/modules/control/`

`control9_acts_ui.css`, `control9_acts_ui.js`, `control9_findings_ui.css`, `control9_findings_ui.js`, `control9_member_ui.js`, `control9_schedule_ui.css`, `control9_schedule_ui.js`

### `source/frontend/modules/exchange/`

`part13_ui.css`, `part13_ui.js`, `reference13_ui.css`, `reference13_ui.js`

### `source/frontend/modules/finance/`

`finance11_metadata.js`, `finance11_ui.css`, `finance11_ui.js`

### `source/frontend/modules/governance/`

`governance12_ui.css`, `governance12_ui.js`

### `source/frontend/modules/legal/`

`discipline10_ui.css`, `discipline10_ui.js`, `legal10_ui.css`, `legal10_ui.js`

### `source/frontend/modules/membership/`

`cabinet7_ui.css`, `cabinet7_ui.js`, `membership7_ui.css`, `membership7_ui.js`

### `source/frontend/modules/organization/`

`contracts.css`, `contracts.js`, `org.css`, `org.js`

### `source/frontend/modules/portfolio/`

`import8_ui.css`, `import8_ui.js`, `portfolio8_ui.css`, `portfolio8_ui.js`, `risks8_ui.css`, `risks8_ui.js`

### `source/frontend/modules/shared/`

`flow_record_ui.css`, `flow_record_ui.js`

### `source/frontend/modules/workspace/`

`notifications_r.css`, `notifications_r.js`

### `source/frontend/shell/`

`access_ui.css`, `access_ui.js`, `design.css`, `structure6.css`, `structure6.js`, `suite-dashboard.js`, `suite-legacy.js`, `suite-navigation.js`, `suite-sections.js`, `suite.css`, `suite.html`, `suite.js`, `workspace5.css`, `workspace5.js`, `workspace5_plots.js`, `workspace6.css`, `workspace6.js`

### `source/frontend/vendor/`

`echarts-5.6.0-provenance.json`, `echarts-LICENSE-d3.txt`, `echarts-LICENSE.txt`, `echarts-NOTICE.txt`, `echarts.common-5.6.0.min.js`, `font-icons-provenance.json`, `golos-text-OFL.txt`, `golos-text-cyrillic-ext-wght-normal.woff2`, `golos-text-cyrillic-wght-normal.woff2`, `golos-text-latin-ext-wght-normal.woff2`, `golos-text-latin-wght-normal.woff2`, `tabler-icons-3.61.0.js`, `tabler-icons-LICENSE.txt`

### `source/modules/control/`

`control9_acts.py`, `control9_calendar.py`, `control9_findings.py`, `control9_inspection.py`, `control9_member.py`, `control9_schedule.py`, `control9_schema.py`

### `source/modules/documents/`

`documents6.py`, `documents6_evidence.py`, `documents6_model.py`, `documents6_policy.py`, `documents6_read.py`, `tasks6.py`

### `source/modules/exchange/`

`assistants13.py`, `assistants13_passports.json`, `bulletin13.py`, `exchange13.py`, `exchange13_bridge.py`, `exchange13_catalog.json`, `monitor13.py`, `next13_integration.py`, `reference13.py`

### `source/modules/finance/`

`finance11_import_format.py`, `finance11_ledger.py`, `finance11_ledger_schema.py`, `finance11_ledger_scope.py`, `finance11_ledger_values.py`, `finance11_loan_math.py`, `finance11_loan_schema.py`, `finance11_loan_store.py`, `finance11_loan_views.py`, `finance11_loans.py`, `finance11_membership_basis.py`, `finance11_obligation_schema.py`, `finance11_obligations.py`, `finance11_reconcile.py`, `finance11_reconcile_imports.py`, `finance11_reconcile_schema.py`

### `source/modules/governance/`

`governance12_core.py`, `governance12_execution.py`, `governance12_membership_evidence.py`, `governance12_record.py`, `governance12_services.py`, `next12_integration.py`

### `source/modules/launchers/`

`part10_launch.py`, `part11_launch.py`, `part12_launch.py`, `part13_launch.py`, `part2_launch.py`, `part3_launch.py`, `part4_launch.py`, `part5_launch.py`, `part6_launch.py`, `part7_launch.py`, `part8_launch.py`, `part9_launch.py`

### `source/modules/legacy/`

`admin_config.py`, `ai_center.py`, `automation.py`, `completion.py`, `control.py`, `finance.py`, `governance.py`, `legacy.py`, `management.py`, `member.py`, `release4.py`, `sed.py`, `sed6.py`, `staff.py`, `workflow.py`

### `source/modules/legal/`

`discipline10.py`, `legal10.py`, `legal10_access.py`, `legal10_common.py`, `legal10_evidence.py`, `legal10_finance.py`, `legal10_schema.py`, `legal10_seed.py`

### `source/modules/membership/`

`cabinet7.py`, `member_next.py`, `member_release.py`, `membership7.py`, `membership7_access.py`, `membership7_rules.py`, `membership7_schema.py`, `membership7_workflow.py`, `selfcontrol7.py`

### `source/modules/organization/`

`contracts.py`, `organization.py`

### `source/modules/portfolio/`

`import8.py`, `portfolio8.py`, `portfolio8_model.py`, `portfolio8_parties.py`, `portfolio8_rules.py`, `portfolio8_scope.py`, `risks8.py`

### `source/modules/shared/`

`domain_evidence.py`, `domain_text.py`

### `source/modules/workspace/`

`analytics.py`, `notifications_r.py`, `workspace5.py`, `workspace7.py`, `workspace8.py`, `workspace_next.py`

### `tests/`

`run.py`

### `tests/browser/`

`part10_browser_acceptance.py`, `part11_browser_acceptance.py`, `part12_browser_acceptance.py`, `part13_browser_acceptance.py`, `part5_browser_acceptance.py`, `part6_browser_acceptance.py`, `part7_browser_acceptance.py`, `part8_browser_acceptance.py`, `part9_browser_acceptance.py`

### `tests/frontend/`

`asset_path.js`, `frontend_paths.py`, `test_access_ui.js`, `test_access_ui.py`, `test_cabinet7_ui.js`, `test_contracts_ui.js`, `test_contracts_ui.py`, `test_control9_ui.js`, `test_design_shell_ui.js`, `test_design_shell_ui.py`, `test_discipline10_ui.js`, `test_finance11_ui.js`, `test_font_icons_assets.py`, `test_font_icons_ui.js`, `test_frontend_architecture_ui.js`, `test_governance12_ui.js`, `test_import8_ui.js`, `test_membership7_ui.js`, `test_notifications_r_ui.js`, `test_org_ui.js`, `test_org_ui.py`, `test_part10_12_ui.py`, `test_part13_browserless_ui.py`, `test_part13_ui.js`, `test_portfolio8_ui.js`, `test_reference13_ui.js`, `test_registry5_ui.js`, `test_registry_table_ui.js`, `test_risks8_ui.js`, `test_shell_session_ui.js`, `test_structure6_ui.js`, `test_workspace5_analytics_ui.js`, `test_workspace5_ui.js`, `test_workspace5_ui.py`, `test_workspace6_ui.js`, `test_workspace6_ui.py`

### `tests/http/`

`test_analytics15.py`, `test_analytics_routes.py`, `test_core15.py`, `test_part02_routes.py`, `test_part03_routes.py`, `test_part04_routes.py`, `test_part05_routes.py`, `test_part06_routes.py`, `test_part09_routes.py`

### `tests/installer/`

`test_local_release.py`, `test_windows_bootstrap.ps1`, `test_windows_bootstrap.py`

### `tests/integration/`

`test_dom_acceptance.py`, `test_governance12_membership.py`, `test_next_modes.py`, `test_part10_12_launch.py`, `test_part11_launch.py`, `test_part13_launch.py`, `test_part15_acceptance.py`, `test_part2_launch.py`, `test_part3_launch.py`, `test_part4_launch.py`, `test_part5_launch.py`, `test_part6_launch.py`, `test_part7_launch.py`, `test_part8_launch.py`, `test_project_layout.py`, `test_wizard.py`

### `tests/support/`

`dev_node.py`

### `tests/unit/control/`

`test_control9_acts.py`, `test_control9_findings.py`, `test_control9_member.py`, `test_control9_schedule.py`

### `tests/unit/core/`

`test_access.py`, `test_app.py`, `test_authority_r.py`, `test_backend_performance.py`, `test_dev_node.py`, `test_layout_runner.py`, `test_security.py`, `test_suite.py`

### `tests/unit/documents/`

`test_documents6.py`, `test_tasks6.py`

### `tests/unit/exchange/`

`test_assistants13.py`, `test_bulletin13.py`, `test_exchange13.py`, `test_exchange13_bridge.py`, `test_monitor13.py`, `test_reference13.py`

### `tests/unit/finance/`

`test_finance11_ledger.py`, `test_finance11_loans.py`, `test_finance11_obligations.py`, `test_finance11_reconcile.py`

### `tests/unit/governance/`

`test_governance12_core.py`, `test_governance12_execution.py`, `test_governance12_record.py`, `test_governance12_services.py`

### `tests/unit/legacy/`

`test_admin_config.py`, `test_ai.py`, `test_automation.py`, `test_completion.py`, `test_control.py`, `test_finance.py`, `test_governance.py`, `test_management.py`, `test_member.py`, `test_member_next.py`, `test_member_release.py`, `test_release4.py`, `test_sed.py`, `test_sed6.py`, `test_staff.py`, `test_workflow.py`

### `tests/unit/legal/`

`test_discipline10.py`, `test_legal10.py`

### `tests/unit/membership/`

`test_cabinet7.py`, `test_membership7.py`, `test_membership7_access.py`, `test_selfcontrol7.py`, `test_workspace7.py`

### `tests/unit/organization/`

`test_contracts.py`, `test_organization.py`, `test_part02_migration.py`, `test_part03_migration.py`

### `tests/unit/portfolio/`

`test_import8.py`, `test_portfolio8.py`, `test_risks8.py`

### `tests/unit/workspace/`

`test_analytics.py`, `test_notifications_r.py`, `test_part04_migration.py`, `test_part04_policy.py`, `test_workspace5.py`

### `tools/`

`build_local_release.py`, `extended_check.py`, `part15_acceptance.py`, `verify_install.py`

### `tools/bootstrap/`

`bootstrap_dependencies.json`, `bootstrap_windows.ps1`

### `tools/maintenance/`

`build_schema.py`

## Правила изменения

1. Для нового модуля использовать существующее направление; отделять SQL-схему, правила, чтение и переходы осмысленно. Сохранять контракт и ответственность.
2. Указывать точный файл и путь, фиксировать тест на положительный и отрицательный сценарий. Новые импорты разрешаются только явной структурой приложения; не сканировать произвольные каталоги.
3. Публичные URL/API, role gates, стабильные идентификаторы, рабочие версии и права не менять при чистке структуры.
4. Обновить соответствующий документ и финальный манифест только после проверки; см. [руководство разработчика](DEVELOPER_GUIDE_7.0.md) и [сценарии приёмки](../acceptance/LOCAL_TEST_SCENARIOS.md).
