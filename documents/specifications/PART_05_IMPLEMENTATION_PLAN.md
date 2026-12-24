# Part 5 Implementation Plan

> Документ сохраняет постановку и решения этапа. Сведения о старой реализации, даты и номера строк относятся к соответствующей сборке; для текущего расположения и запуска см. [карту проекта](../development/PROJECT_LAYOUT_MIGRATION.md). Результаты прежних тестов не считаются результатами новой поставки.

> For agentic workers: use test-driven-development and subagent-driven-development. Work only in gilds-part05 (isolated copy); one independent final reviewer.

**Goal:** единый доступный интерфейс с роль-ориентированной аналитикой, быстрым поиском, сводкой организации и ручным сохранением.
**Architecture:** отдельный read-only workspace API, существующие серверные проекции доступа, локальные визуальные компоненты, безопасные scoped view definitions; независимый новый режим/БД.
**Tech Stack:** Python/SQLite, vanilla HTML/CSS/JS, SVG or vetted local licensed UI components.
**Spec:** documents/specifications/PART_05_FUNCTIONAL_SPEC.md (approved 15:53 МСК).

## Global constraints
- Never change original checkout, part4 snapshot or production; use synthetic data only. No external runtime dependencies, CDN, storage of business data in browser, network analytics, auto-save, permission expansion.
- No fabricated trends, risk counts, missing-document definitions, or leaked hidden values. All numbers and drilldowns must match role-filtered records; expired role fails closed and old sessions lose access. User explicitly approved browser-only test using PC separate synthetic copy if necessary.
- Preserve previous modes, endpoints and regression suites. User wants same GitHub branch; controller handles commit, archive, report. Tests first, include negative cases.

## Task A - Scoped analytics and search API (Astra)
Files: source/modules/workspace/workspace5.py, tests/unit/workspace/test_workspace5.py. Expose `get(c,u,path,query)` returning (status,payload) for GET `/api/workspace5/dashboard`, `/api/workspace5/search?q=...`, `/api/workspace5/organization/<id>`; denied/invalid requests return 403/404/400 and no data. Dashboard `{as_of,role,registries:[{section,title,count}],metrics:[{label,value,section,filter?,note?}],charts:[{title,section,buckets:[{label,value,filter?}]}],notes:[str]}`; section names organizations/contracts/objects/my-access/access. Search `{items:[{section,id,title,subtitle}],total}` (empty query no results; explicit projected fields). Organization `{organization:{id,title},contracts:[{id,title,workflow}],objects:[...],facts:{dues,nrs},pending_requests,missing_fields,notes}`; unavailable value null/omitted not zero; no invented missing docs; include document status if known. Use existing projections, role/access restrictions, no count leak, tests for foreign search/summary (including direct object only), shared object and old role, dates/status counts and no secret search. Inform UI agent of exact schema if changed. No source/core/suite.py changes.

## Task B - Dashboard/search/shell visual design (Sol)
Files: source/frontend/shell/workspace5.js, source/frontend/shell/workspace5.css, suite.js/html/css, tests source/test_workspace5_ui.js/.py; use approved spec plus portable unslop skill. `Workspace5.renderDashboard(root,{api,navigate,role})`, `Workspace5.renderSearch(root,{api,navigate,query})`, `Workspace5.renderOrganization(root,{api,navigate,id})`; navigation can open registry, detail, filter; UI API closure scoped/cancelled. Include modern elegant light layout and native accessible SVG with real data or vetted local components; no remote assets. Preserve prior parts by enabling only `dash.part05` (e.g. body class); set session-safe nav/search, role switch clears stale output, support breadcrumbs/state callbacks with Task C. Write tests before code and record visual checks/limitations.

## Task C - Form usability and saved registry views (Sol)
Files org.js/contracts.js/org.css/contracts.css and new test files; collaborate with B on context contract: pass `part5`, `viewState` mutable scoped per session and registry, `initialFilter`, `onNavigate` if needed; expose safe manual dirty check through `window.Workspace5` or callback agreed with B. Preserve list filters when navigating back; saved definitions scoped per user+role (no business/query data in browser storage, only normalized predefined status filters; if persisted, store keys only). Provide status/scope-aware filters incl deadline where visible, validation warnings and duplicate only visible; no automatic mutations. Add explicit required fields and unsaved confirmation on navigation, version conflict does not silently overwrite. Organization summary tab/button invokes B helper. Test filter, dirty, cancel and earlier behavior. No source/frontend/shell/suite.js edits.

## Task D - Isolated launcher / data (Sol)
Files source/modules/launchers/part5_launch.py, tests/integration/test_part5_launch.py, wizard.py, start.sh, START_WINDOWS.cmd, source/modules/launchers/part2_launch.py, source/modules/launchers/part3_launch.py, source/modules/launchers/part4_launch.py, source/pilot.py as needed. `--part5`, `GUILD_PART05`, `part5_training`, `pilot-work-part05/pilot-part05.sqlite3`, old modes refuse new DB and vice versa. Fixtures include meaningful, not fabricated UI metrics using existing formats, avoid changing part4 fixtures unless compat. Test old DB rejection, clean re-run, reset/restore/portable integrity, no real data. Root handles source/core/suite.py mode dispatch/assets/marker on server if necessary; coordinate exact marker.

## Task E - Integration, acceptance and final review (controller + one reviewer)
- Write failing HTTP tests for mode5 routes/old mode deny, role switch, expired authorization; implement source/core/suite.py `part05_enabled`, part04 implies part5, `part05` dashboard flag, gated assets + new GET routes only after resolve. Ensure no additional mutation route and correct part4 marker restrictions. Run complete Python and JS suite including these tests, wizard --part5 --check-only, verify actual loopback routes. Browser acceptance separate: all five roles, search, charts, filter, manual save, role change, keyboard and 200% zoom/narrow window. Use PC only isolated synthetic test if cloud unavailable. Record exact observed pass/skips. Independent Astra reviewer reads all changed files/security and checks, fix findings and re-run. Rebuild manifest and archive, verify remote branch blobs and main untouched. Deliver report, instruction, ZIP, commit link.

## Review focus
- Hidden search terms and mismatched scopes must produce no results/count leakage (Task A/E).
- Empty/unknown/date-expired metrics not falsely represented as zero or trend (A/B).
- Old async render after role switch cannot display prior scope (B/C/E).
- Dirty unsaved form, denied mutation, stale version must preserve or explicitly discard user input, no automatic write (C).
- Existing mode cannot access part5 routes or DB; no leak on PC test; integrity report matches actual code (D/E).
