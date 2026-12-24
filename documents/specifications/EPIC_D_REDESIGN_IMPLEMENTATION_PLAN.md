# Epic D — Implementation Plan

> Документ сохраняет постановку и решения этапа. Сведения о старой реализации, даты и номера строк относятся к соответствующей сборке; для текущего расположения и запуска см. [карту проекта](../development/PROJECT_LAYOUT_MIGRATION.md). Результаты прежних тестов не считаются результатами новой поставки.

**Goal:** Replace nested surfaces with a coherent management interface, scoped interactive analytics, full diagram and accessible register tables, while preserving all Parts 1–6 semantics.
**Architecture:** Existing offline Python HTTP and browser-native JS/CSS. A shell-owned shared token stylesheet, existing API-compatible renderers, new strictly scoped history analytics endpoint, deterministic SVG diagram. Integration in isolated source-only snapshot of exact main 9eeb14e2; no writes to the original Windows repo.
**Tech Stack:** Python/SQLite, HTML, JS, CSS, local SVG / pinned Apache ECharts if verified.
**Spec:** `documents/specifications/EPIC_D_REDESIGN_SPEC.md` (approved 24 Dec 2026 17:34 Moscow).

## Global constraints
- Never change business permissions; no hidden totals, files, titles, IDs, internal histories, or stale data after role switch. Existing Part 1–6 API behavior and manual save/confirmation unchanged.
- No nested cards; one surface per meaningful region; light workspace and #14263a sidebar 240 px/64 px, #2468c9 accent, status colors with text. 4/8px grid, local only, no CDN. No production data/external integration.
- History 7/30/90 days UTC only verified observable transitions of currently visible records; no fabricated series or retroactive state reconstruction. Current drilldowns exact filter; unknown distinct from zero.
- Preserve .gitattributes and raw manifest SHA; explicit closing of SQLite on Windows. Complete full `wizard.py --part6 --check-only` fresh Windows clone plus browser acceptance on final source. No main push without direction.
- Disjoint ownership below; root is sole manifest/static-whitelist/integration owner. Each implementer writes tests first, runs red/green, self-review and reports changed files/tests. Independent final Astra reviewer.

## Review focus
1. Old session requests completing after role switch/logout, stale dropdowns/graphs and focus/dirty guard: verify shell and analytics DOM test.
2. Direct unauthorized analytics request, hidden history events and expired role; assert exact aggregate noninterference, labels/IDs denied.
3. Unknown/partial period and same-state edits; assert null/availability separate from real zero and strict UTC boundary.
4. 390/640/1366 px, 125/150/200% zoom and collapsed sidebar; no document overflow, table/diagram local scroll, keyboard access, no nested cards.
5. Missing vendor or local browser: fail with graceful SVG fallback, no network fetch; actual browser plus Windows full checks as final gate.

## D-T1 Shell and login (Sol, `code_functional_audit`)
Files: suite.html/js/css, source/frontend/shell/design.css, test_design_shell_ui.js. Preserve element IDs, single login request, dirty guard, role-only menu; small arrangement change in showPart5: inbox after main chart, structure at end. `source/frontend/shell/design.css` loads last and provides existing token aliases. Red/green shell DOM and previous workspace5 UI tests; check syntax. root handles static whitelist. No other module files.

## D-T2 Scoped analytics API (Astra/performance, `part06_performance`)
Files analytics.py/test_analytics.py/test_analytics_routes.py, source/core/suite.py minimal route; optional workspace5.py/tasks6.py read-only refresh flag default preserving old behavior. `GET /api/workspace5/analytics?period=current|7|30|90&direction=all|section` returns as_of,role,period,from,to,directions[{section,title}],direction,current{metrics,charts},history[{key,section,label,unit:"events",availability,points[{date,value}],note}],notes; strict 400 invalid, 403 forbidden, no state writes from period. Test malformed params, boundaries, hidden/revoked IDs, same state, missing data, queries using trace and scaling. Run unittest and scoped HTTP. Preserve existing workspace5/dashboard.

## D-T3 Dashboard + charts (Astra, `tz_plan_review`)
Files workspace5.js/css, its tests and owned local vendor assets. `Workspace5.renderDashboard` initial canonical `/api/workspace5/dashboard` feeds existing `onData`, then separate analytics filter request with generation/role guard. Anchor `.w5-dashboard`/`.w5-analytics` retained; 4 flat KPIs, main chart, data legend/list, filters, rest accessible, catalogue table, org summary/search flat. ECharts local pinned release with license and fallback, no CDN; root will whitelist local asset. Test precise period/direction, no stale result, correct CTA current-only, unknown, fallback, old existing chart click. JS syntax and DOM.

## D-T4 Registries and full records (Sol, `access_audit`)
Files org.js/css, contracts.js/css, access_ui.js/css, workspace6.js/css and respective tests. `render` APIs unchanged. Replace grids/tiles with semantic tables with explicit accessible buttons and local overflow, no outer+inner cards; separate detail page, status/history/file actions as existing. Sorting only proven full allowed result or explicitly page-local; keep scope, filters, version conflict and dirty state. Test existing and targeted table rows, keyboard, filters, manual save, role scope; no API widening.

## D-T5 Full diagram (Sol, `site_correlation`)
Files structure6.js/css/test_structure6_ui.js. Existing `Structure6.render(root,{role,allowedSections,navigate})` signature unchanged. All 19 stable data-node attributes, TЗ relationships and distinct line types; real SVG paths; clear node access semantics; pan/zoom/fit/reset, accessible relationship list, role highlight. Test all nodes and relationship types, access gating, scale, local scroll keyboard, no undocumented links. No shell change.

## D-T6 Integration and review (root, independent Astra review)
1. Confirm baseline (139 Python tests, 133 pass/6 optional skips). Remove accidental scope overlaps via exact diff against 183 manifest-verified original files; root adds static route for design.css/vendor/local assets and new read-only endpoint only as implementer agreed.
2. Rebuild manifest after source/docs updates, preserve 24 legacy remote manifest entries and .gitattributes. Run all old/new tests, JS files, syntax, extended acceptance, verify install; inspect browser with synthetic users, role-specific graphs and zoom/sidebar, tables, paths, no CDN. Build verified source ZIP.
3. Send one independent whole-scope review to former Astra reviewer (not code contributor). Address P0/P1 findings and independently verify. Actual Windows ephemeral full wizard check and Chrome CDP (or state exact blocker; never report verified without evidence). Report changed files, exact tests, screenshot and launch path. Publish only dedicated review branch if authorized; main separate approval.
