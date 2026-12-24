# Сторонние компоненты и воспроизводимость локальной поставки

Рабочий стенд использует стандартную библиотеку CPython и SQLite из поставки Python. Отдельных обязательных пакетов PyPI и npm для запуска нет; браузер открывает локальные ресурсы. Список закреплённых компонентов установщика находится в `tools/bootstrap/bootstrap_dependencies.json`, контрольные суммы всех включённых файлов — в `manifest.json`.

| Компонент | Версия / назначение | Лицензия / исходник | Где проверить |
|---|---|---|---|
| CPython | минимум 3.10; для ручной подготовки локального пакета Windows закреплён 3.14.11 | [Python Software Foundation и сопутствующие лицензии](https://docs.python.org/3.14/license.html) | `tools/bootstrap/bootstrap_dependencies.json`, официальный архив с [python.org](https://www.python.org/downloads/release/python-31411/), SHA-256 по архитектуре; в архив проекта бинарник Python не включён |
| SQLite | версия, поставляемая конкретным Python, проверяется при запуске | [SQLite public domain](https://www.sqlite.org/copyright.html) | `python -c "import sqlite3; print(sqlite3.sqlite_version)"` |
| Apache ECharts | 6.1.0; локальные графики | Apache-2.0, дополнительные условия d3 | `source/frontend/vendor/echarts-LICENSE.txt`, `source/frontend/vendor/echarts-NOTICE.txt`, `source/frontend/vendor/echarts-LICENSE-d3.txt`, `source/frontend/vendor/echarts-6.1.0-provenance.json` |
| Golos Text | Fontsource Variable 5.3.1; локальная типографика | OFL-1.1 | `source/frontend/vendor/golos-text-OFL.txt`, `source/frontend/vendor/font-icons-provenance.json` |
| Tabler Icons | 3.61.0; выбранные локальные SVG-иконки | MIT | `source/frontend/vendor/tabler-icons-LICENSE.txt`, `source/frontend/vendor/font-icons-provenance.json` |
| Node.js | дополнительный инструмент разработчика для DOM-тестов, не зависимость рабочего сервера | [Node.js license](https://github.com/nodejs/node/blob/main/LICENSE) | установка/проверка описана в `documents/guides/START_LOCAL_TEST.md`; версия фактически использованного инструмента пишется в протокол |
| Playwright / Chrome / Edge | дополнительные браузерные испытания; уже установленные браузеры, CDP-скрипты используют стандартную библиотеку | лицензии соответствующих поставщиков, не включены в проект | `tests/browser/part*_browser_acceptance.py`; не скачиваются как обязательная часть рабочего стенда |

Три PDF из `data/reference13/source_docs` — опубликованные официальные регламентные документы Гильдии, а не сторонний программный код. Их источник, дата и SHA-256 зафиксированы в `data/reference13/source_docs/manifest.json`; они предоставлены для справочного учебного контура. Историческая корпоративная выборка отдельно от рабочей учебной базы.

При обновлении компонента нужно отдельно сохранить версию, исходный официальный URL, проверенную контрольную сумму, лицензию/NOTICE и проверить приложение без интернета. Не обновлять vendored файлы через CDN, не добавлять автоматическую загрузку библиотек в браузере. Никогда не «исправлять» манифест для принятия неизвестного содержимого. Формирование манифеста выполняет разработчик на проверенной исходной сборке; приёмщик только сверяет хэши.
