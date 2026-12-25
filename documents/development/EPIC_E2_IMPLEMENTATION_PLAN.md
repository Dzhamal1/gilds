# Эпик E2 — план
Спецификация: documents/specifications/EPIC_E2_QUICK_ACTIONS.md.
Решение: переиспользовать существующие действия и формы; добавить контекстные кнопки, передавать ID исходной карточки и перепроверять серверный capability. Не трогать production, installer, ZIP, БД или права. 
- [x] E2.1 organization/contracts/membership: test RED → минимальная доработка существующей формы → GREEN.
- [x] E2.2 control inspection/finding/act: RED контекст и право → прямое создание через настоящую форму → GREEN.
- [x] E2.3 workspace6 document/task: RED отсутствие прямой кнопки и unauthorized → прямой вход → GREEN.
- [x] E2.4 finance import (UIT: сохранён штатный маршрут, однозначного can_create нет): RED → прямые варианты → GREEN.
- [ ] E2.5 интеграция патчей с E1, сквозной review, тесты, отчёт и отдельно подтверждённое обновление исходников.
