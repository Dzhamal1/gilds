# Golos Text + Tabler Icons — отчёт точечного обновления

24.12.2026. Согласованный объём: только шрифт и иконки. Изолированная копия опубликованного R+7/8; макеты, цветовая схема, поля/формы, карточки, таблицы, меню, оргструктура, архитектурная иллюстрация входа, сценарии и полномочия не переработаны. Регистрационные/производственные данные не изменялись. 

## Источники и целостность

- **Golos Text Variable**: официальный пакет распространения [@fontsource-variable/golos-text 5.3.1](https://registry.npmjs.org/@fontsource-variable%2fgolos-text/5.3.1), [архив](https://registry.npmjs.org/@fontsource-variable/golos-text/-/golos-text-5.3.1.tgz), лицензия OFL-1.1/copyright из самого архива. Оригинальная [разработка семейства](https://github.com/googlefonts/golos-text). Сопоставлен SHA-512 из метаданных npm: `sha512-ECpitUEGUqJyKxKO3J3ZAMLcJ4oQmhDBamWTQ4bXgjiuKDJ8+8QsX97CdvDa8SoTGYMAz6YxSRweCnoh8xfgrA==`; SHA-256 архива `6e867c411b0bc151e46041ee6c68df6df62f1bd0a9d9aa8131b35d3abfbb0ece`. Четыре исходных WOFF2 не модифицировались. Unicode-range и вес 400–900 взяты из `package/index.css`; изменены только URL на локальные.
- **Tabler Icons Outline**: [@tabler/icons 3.61.0](https://registry.npmjs.org/@tabler%2ficons/3.61.0), [архив](https://registry.npmjs.org/@tabler/icons/-/icons-3.61.0.tgz), MIT из архива, [официальный релиз](https://github.com/tabler/tabler-icons/releases/tag/v3.61.0). Сопоставлен SHA-512 `sha512-WDY6TLfaGrMV4KP9w7YrHWupMK2pwVRYlQxinosm9v8LYGnpIvRh8rqg1CalUWfHZJUVbax23gFb/ndDjynyWg==`; SHA-256 архива `8967b6880cc6779a91a66ae423bebda96ec6ce4571c6391e2384a72b3d2ed4be`. Извлечена точная геометрия только 37 outline-иконок, исключён пустой прозрачный путь холста. SVG-пути собраны в маленький локальный whitelist, размеры/цвет/свойства доступности задаются кодом. Входные/API строки не могут стать путём, HTML, href или обработчиком SVG; неизвестный ключ получает нейтральную иконку.
- `source/vendor/font-icons-provenance.json` — источник, версия, лицензия, хеш архива, SHA-256/размер каждого исходного SVG и итогового файла. Лицензии `golos-text-OFL.txt`, `tabler-icons-LICENSE.txt` сохранены без редактирования. Никаких npm install, package scripts, runtime CDN, внешних шрифтовых запросов, сторонних UI-библиотек. Архивы использовались только для проверки; полный набор иконок не поставляется.

## Поставляемые assets

| Файл в `source/vendor/` | Байты | SHA-256 |
|---|---:|---|
| `golos-text-cyrillic-wght-normal.woff2` | 22 032 | `17d048ca05cb1218af3c0d6dcdf882989e6d1cc5dcb598ea50eaf54850ff7229` |
| `golos-text-cyrillic-ext-wght-normal.woff2` | 17 508 | `70cf502d77aa23c8a573db8853f20a8db705d18414d170f257a9e939113aad47` |
| `golos-text-latin-wght-normal.woff2` | 37 916 | `9a69d0aa4734c4022224c002a3d944a702e0204972a49d892789f5668b922c2a` |
| `golos-text-latin-ext-wght-normal.woff2` | 19 180 | `05befabe4813f41238ce6ea4f5ecd6b758591e9ef2f303a9932bff68ba66dc66` |
| `tabler-icons-3.61.0.js` | 8 918 | `d35ad96657fd7542ed808470b2f49fb36638b041a33531f7e79a6dd062c71ed3` |
| `golos-text-OFL.txt` | 4 392 | `54dcae300688bccf111e43c818a6ee2261d10fc8d7eb5b9c9aa2a1e9b03189c9` |
| `tabler-icons-LICENSE.txt` | 1 073 | `b740a1d46122672da62833e97f7e7c8a13fa85cbc7445b584b297cc00dde93db` |

4 шрифта — 96 636 B; runtime шрифтов и иконок — 105 554 B; с лицензиями и provenance — 121 776 B (≈119 KiB). Дополнительная CSS/HTML-подключение не вводит новый UI-пакет. Браузер загружает шрифтовые subsets по необходимости, а не все принудительно.

## Изменённые существующие файлы (только визуальная интеграция)

- `source/design.css`: 4 `@font-face` с `font-display:swap`; Golos Text Variable первым в уже существующей `.part05` цепочке, резерв системный/Segoe UI/sans-serif. Замена видимости eye/eye-off, скрытие старого символа меню только в современном режиме. Остальные CSS, размеры, интервалы и цвета неизменны.
- `source/suite.html`: один локальный defer-скрипт перед `workspace5.js`, SVG Tabler для глаза/скрытого глаза, закрытия, схлопывания и открытия меню, поиска, колокольчика и профиля. Сохранены все IDs, имена кнопок, `aria-*`, CSS классы и оригинальная архитектурная иллюстрация. Режимы до Part 5 сохраняют исходный символ меню.
- `source/workspace5.js`: `icon(kind)` использует безопасный Tabler whitelist для навигации и контекста (включая R/7/8 и зарезервированные разделы КК); старые локальные SVG остаются техническим fallback при недоступности helper. ECharts использует то же семейство и системные fallback, настройки графиков/данные не изменены.
- `source/suite.py`: пять точных static routes для четырёх WOFF2 (`font/woff2`) и JS (`application/javascript`). Не открывается произвольная директория `/vendor`; никакие бизнес-маршруты, режимы, аутентификация и БД не изменены.
- Новые `source/test_font_icons_ui.js`, `source/test_font_icons_assets.py`, assets таблицы и provenance. При переносе в cumulative checkout с новыми бизнес-модулями **объединять эти точечные изменения** `suite.html`/`suite.py`/`workspace5.js`, не заменять их старыми версиями целиком и не удалить добавленные маршруты новых частей.

## Проверки (фактически выполнены)

1. RED перед реализацией: отсутствовали 4 `@font-face` и provenance; оба новых теста падали. После реализации — GREEN.
2. Байты и SHA-256 всех поставляемых файлов, версии и лицензии, точные пути, WOFF2 magic, отсутствие wildcard маршрута. Реальный локальный HTTP-handler: получены четыре WOFF2 с `font/woff2` и JS с соответствующим MIME; байты совпали, неизвестный путь/неразрешённый provenance/path traversal вернули 404. Никаких внешних запросов во время runtime-проверки.
3. `fc-scan`/FreeType: каждый исходный WOFF2 распознан как Golos Text, variable face диапазона Fontconfig `[80 210]`, в совокупности подтверждены глифы Ё/ё, №, ₽, A, 0, Ж, Ӏ/ӏ, қ/ґ, NBSP, – и —. Табличные числа в CSS сохранены; визуальная оценка метрик и tnum в Windows ещё не выполнена.
4. Node: `node --check vendor/tabler-icons-3.61.0.js && node --check workspace5.js`; `node test_font_icons_ui.js` и полный цикл `for f in test_*ui.js; do node "$f"; done` — **17/17 DOM-наборов**, в том числе shell, dashboard, analytics, registry, member/R UI. XPath/API данные не используются для генерации SVG; unknown/malicious key не внедряет разметку, декоративные SVG `aria-hidden`, вкладки/меню и password visibility прошли регрессию.
5. Python: `PYTHONDONTWRITEBYTECODE=1 python -m unittest -q test_font_icons_assets test_suite test_workspace5 test_design_shell_ui` — **14 тестов, 13 прошли, 1 пропущен** (опциональный Chromium/Playwright отсутствует). HTTP, shell/dashboard и asset-проверки прошли. Синтетическая временная БД, никакой реальной внешней отправки или данных.

**Граница:** реальное сравнение Windows Chrome/Edge (login, навигация, реестры, графики, оргсхема; 390/640/1366 px, масштаб, offline/network panel, фактическое отображение шрифта и fallback) осталось за последующей интеграционной приёмкой. DOM не заявляется как реальный браузер. Не выполнять вторую переработку дизайна без отдельного пользовательского решения.
