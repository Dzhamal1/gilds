# E4–E6 — план работ

> Выполнение по независимым задачам, тест-first и интеграция. 
**Goal:** устранить подтверждённые дефекты полной проверки, улучшить удобство и скорость, сохранить изолированный стенд.
**Architecture:** небольшие совместимые изменения в Python/SQLite и JS; отдельных профилей и транзакций придерживаемся.
**Tech stack:** существующий Python, локальный HTTP, SQLite, JavaScript. Новых зависимостей нет.
**Spec:** documents/specifications/EPIC_E4_E5_E6_REVIEW_IMPROVEMENTS.md

- [x] T4.1 release: wizard check, worker_verify, release gate, docs (R1–R4). Тест предыдущий успех→ошибка→новая проверка обязательна; worker реальный E3; допуск exact digest.
- [x] T4.2 error contracts: suite/core_http and related JS (R5), tests ordinary validation/conflict/busy/internal, no auto replay.
- [x] T5.1 forms: scoped searchable and paginated selector reusing native routes, names rather than IDs, dynamic rows, tests over cap; U1/U2.
- [x] T5.2 workspace: U3–U7, explicit partial search, queue stage adapters, bounded due refresh, breadcrumb/aria, regression tests with real role projections and stale sessions.
- [x] T6.1 data: explicit server paging, list client integration; safe request-local optimization and org summary; measured tests, scope, revoked role and legacy compatibility, mixed local load.
- [x] T6.2 storage: schema version, opt-in safe checked copy, backup diagnostics, restore selected backup to separate profile; no destructive migration, retention guidance not auto-delete, test old/current/invalid backup/rollback.
- [ ] Integration: merge exact isolated changes, review conflicts, verify all legacy/new tests and release manifest; independent review and final acceptance report. Publish source only after explicit branch approval.

Результаты независимых проверок и полный интеграционный проход фиксируются в отчёте приёмки. Не все специализированные формы/реестры переведены на новые универсальные селекторы; фильтрованные страницы пока строят разрешённые проекции. Рабочий запуск на Windows и допуск нового ZIP остаются отдельными этапами.
