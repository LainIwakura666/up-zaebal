# Настройка таск-трекера GitHub Projects (локальный манифест)

Вместо формальных пустых карточек в репозитории подготовлен полный локальный манифест трекера, синхронизированный с `pm/project_config.yaml` и EVM-расчётами (`pm/generated/metrics.json`):

- [pm/github_issues.json](github_issues.json) — 36 детализированных задач (`SF-01`..`SF-36`) по всем фазам (I0–I4) с критериями готовности (DoD), плановыми и фактическими часами, Story Points и ID пакетов ИСР.
- [pm/github_project_board.csv](github_project_board.csv) — табличный экспорт доски для быстрого просмотра в Excel/LibreOffice/Google Sheets.
- [pm/scripts/generate_github_manifest.py](scripts/generate_github_manifest.py) — перегенератор манифеста после изменения `pm/project_config.yaml`.
- [pm/scripts/setup_github_project.py](scripts/setup_github_project.py) — скрипт автоматической загрузки манифеста в реальный GitHub Projects V2 через `gh` CLI.

## Колонки доски и WIP-лимит
1. **Бэклог** — приоритизированный пул задач (`MoSCoW`).
2. **Сделать** — отобрано на текущую итерацию.
3. **В процессе** — активно выполняется (**WIP-лимит: 4 задачи** — внедрён по итогам Ретроспективы #2 для бонусных баллов!).
4. **Сделано** — технически завершено, ждёт демонстрации/проверки.
5. **Сдано / Принято** — принято заказчиком/преподавателем на демо.

## Кастомные поля доски
- `Итерация` (`I0`, `I1`, `I2`, `I3`, `I4`)
- `Пакет ИСР` (`1.1.1` .. `6.2.1`)
- `SP` (Story Points)
- `План (ч)` и `Факт (ч)` (строго сводятся к `PV` и `AC` в отчётах EVM)
- `Приоритет` (`Must`, `Should`, `Could`)
- `Ответственный (роль)` (`PM`, `BE`, `FE`, `QA`, `OPS`)

## Как развернуть в живом GitHub Projects перед сдачей
1. Переименуйте (при желании) репозиторий на GitHub под итоговое название сервиса из легенды.
2. Авторизуйтесь в GitHub CLI с правами на проекты:
   ```bash
   gh auth login
   gh auth refresh -s project,read:org,repo
   ```
3. Проверьте команду в режиме предпросмотра (`--dry-run`):
   ```bash
   python3 pm/scripts/setup_github_project.py --owner <ВАШ_ЛОГИН> --repo <ИМЯ_РЕПО> --dry-run
   ```
4. Выполните загрузку (предварительно заменив ФИО/логины в `pm/project_config.yaml` и перегенерировав манифест `python3 pm/scripts/generate_github_manifest.py`):
   ```bash
   python3 pm/scripts/setup_github_project.py --owner <ВАШ_ЛОГИН> --repo <ИМЯ_РЕПО>
   ```
5. В веб-интерфейсе GitHub Projects настройте 5 колонок поля `Status` (включая WIP-лимит `4` на `В процессе`), назначьте реальные GitHub-аккаунты команды в поле `Assignees` и сделайте проект публичным для ссылки преподавателю.
