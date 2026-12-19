# Полная архитектура проекта «ScootFleet» (для быстрого ввода команды в курс дела)

Этот документ простым и понятным языком объясняет **всё, что создано в репозитории**, как между собой связаны код на Django, расчёты «Управления проектами», PDF-отчёты и таск-трекер, а также что именно команде нужно будет доработать перед финальной защитой.

---

## 1. Главная идея проекта «на пальцах»

В предмете **«Управление проектами»** оценивается **не красота кода и не сложность продукта**, а то, насколько согласованно, прозрачно и обоснованно команда управляет разработкой: считает сроки и бюджет, контролирует риски, ведёт доску задач и отчитывается по освоенному объёму (`EVM`).

Поэтому весь репозиторий состоит из **двух тесно связанных частей**:

1. **Продуктовая часть (`app/`)** — рабочее веб-приложение **ScootFleet** (сервис аренды и технического обслуживания электросамокатов для курьеров доставки) на **Python + Django + PostgreSQL** (с локальным SQLite-режимом для быстрого запуска без Docker). Оно нужно для наглядной 5-минутной демонстрации сквозного сценария на паре.
2. **Управленческий «движок» и документы (`pm/` + `docs/`)** — единая математическая модель проекта и генераторы всех 25 документов (от Концепта и Устава до PERT, Ганта, Story Map, отчётов по итерациям и PDF-версий). Главный принцип здесь — **Single Source of Truth (SSOT, единый источник правды)**: все цифры, имена, даты, ставки и пакеты работ хранятся в одном файле [pm/project_config.yaml](pm/project_config.yaml) и пересчитываются автоматически, чтобы ни один документ не противоречил другому.

---

## 2. Карта репозитория: что и где лежит

```text
up-zaebal/                          # Временное имя репо (перед защитой переименуете под сервис)
├── ARCHITECTURE.md                 # Этот файл — полное устройство проекта простым языком
├── README.md                       # Главная витрина репозитория для преподавателя
├── Задание.docx                    # Исходная методичка с требованиями и весами оценок
├── example.txt                     # Ссылки на референсный проект-пример
├── .gitignore                      # Исключает .pylibs/, db.sqlite3, .env и кэш
│
├── pm/                             # «Мозг» управления проектом (SSOT, расчёты, трекер)
│   ├── project_config.yaml         # ГЛАВНЫЙ КОНФИГ: команда, ставки, даты, 25 пакетов ИСР, US, факт часов
│   ├── github_issues.json          # Машинный манифест 36 задач трекера (SF-01..SF-36)
│   ├── github_project_board.csv    # Таблица тех же 36 задач для Excel / Google Sheets
│   ├── TRACKER_SETUP.md            # Инструкция по развёртыванию доски на GitHub Projects
│   ├── generated/
│   │   ├── metrics.json            # Все просчитанные цифры PERT, бюджета, нагрузки и EVM
│   │   └── schedule_projectlibre.csv # Экспорт расписания для ProjectLibre / Excel
│   └── scripts/
│       ├── build_all.py            # ГЛАВНАЯ КНОПКА: пересобирает всё (математику, доки, диаграммы, PDF)
│       ├── calculate_pm.py         # Считает PERT (ES/EF/LS/LF/TF/FF/IF), ресурс-левелинг, EVM
│       ├── generate_github_manifest.py # Генерирует 36 задач трекера с привязкой к PV и AC
│       ├── generate_predictive_docs.py # Генерирует docs/01..09 + wbs.png, pert_network.png, gantt.png
│       ├── generate_agile_docs.py      # Генерирует docs/10..13 + story_map.png
│       ├── generate_iterations_and_evm.py # Генерирует docs/14..24 + evm_overview.png, velocity.png
│       ├── generate_playbook.py    # Генерирует шпаргалку защиты (docs/00_*) и README.md
│       ├── compile_pdfs.py         # Конвертирует все docs/*.md -> docs/pdf/*.pdf
│       ├── setup_github_project.py # Заливает github_issues.json в живой GitHub Projects через gh CLI
│       └── verify_consistency.py   # Автоаудит: проверяет отсутствие расхождений в цифрах и ссылках
│
├── docs/                           # Все проектные артефакты (Фазы 1–8)
│   ├── 00_TEAM_PLAYBOOK_AND_DEFENSE.md # Шпаргалка для 5 участников + маршрут 5-мин. демо
│   ├── 01_concept.md .. 09_risks.md    # Предиктивный этап (Фазы 1–3)
│   ├── 10_story_map.md .. 13_sprint1_planning.md # Нулевой спринт (Фаза 4)
│   ├── 14_sprint2_planning.md .. 21_report_iter4_final.md # Итерации 2–4, Change Log, отчёты EVM
│   ├── 22_retrospectives.md .. 24_usability_check_template.md # Бонусные практики (+5 баллов)
│   ├── diagrams/                   # Сгенерированные графики и схемы (wbs, pert, gantt, story_map, evm, velocity)
│   ├── screens/                    # Реальные скриншоты работающего Django-прототипа (5 шт.)
│   └── pdf/                        # Скомпилированные PDF-версии всех 25 документов
│
└── app/                            # Веб-приложение ScootFleet (Django 6 + PostgreSQL / SQLite)
    ├── Dockerfile & docker-compose.yml # Запуск PostgreSQL 16 + Django одной командой
    ├── requirements.txt & .env.example # Зависимости Python и шаблон переменных среды
    ├── README_APP.md               # Инструкция запуска именно приложения
    ├── test_results.json           # Отчёт последнего прогона 15 автотестов pytest
    ├── scootfleet/                 # Конфигурация Django (settings.py, urls.py, wsgi/asgi)
    └── fleet/                      # Основное приложение (модели, сервисы, формы, views, шаблоны, тесты)
        ├── models.py               # 8 моделей БД (самокаты, хабы, тарифы, заказы, тикеты ТО, логи)
        ├── services.py             # Вся предметная логика и защита от двойного бронирования
        ├── decorators.py           # Проверка ролей (RBAC)
        ├── context_processors.py   # Панель быстрого переключения 4 демо-ролей в шапке
        ├── forms.py, views.py, urls.py, admin.py
        ├── management/commands/seed_demo.py # Команда наполнения БД тестовым парком и заказами
        ├── templates/fleet/        # HTML-шаблоны на Bootstrap 5 (интерфейсы ролей)
        └── tests/                  # 15 модульных и сквозных E2E-тестов pytest
```

> **Локальные Python-библиотеки (`.pylibs/`):** на машине не был установлен пакет `python3.12-venv`, поэтому зависимости (`Django 6`, `psycopg`, `pytest`, `matplotlib`, `weasyprint`, `jinja2`) установлены в локальную папку `.pylibs/` (она добавлена в `.gitignore` и в Git не попадает). Все скрипты в `pm/scripts/` сами подключают `.pylibs/` автоматически, а для запуска `app/` без Docker достаточно указывать `PYTHONPATH=../.pylibs`.

---

## 3. Архитектура управленческого блока (`pm/` $\rightarrow$ `docs/`)

### 3.1. Зачем сделана генерация из единого конфига (SSOT)
Типичная проблема студенческих команд — каждый делает свой файл отдельно, и в итоге в Уставе команда из 4 человек и 21 день, в PERT уже 5 человек и 40 дней, а в отчёте по итерации другие часы. Преподаватель такие нестыковки видит сразу и режет оценку.

У нас вся проектная математика течёт строго сверху вниз по одному конвейеру:

```mermaid
flowchart LR
    CFG["pm/project_config.yaml (Единый конфиг)"] --> CALC["calculate_pm.py"]
    CALC --> MET["pm/generated/metrics.json"]
    CALC --> CSV["schedule_projectlibre.csv"]
    CFG --> GH["generate_github_manifest.py"]
    MET --> GH
    GH --> GHJ["pm/github_issues.json + board.csv"]
    MET --> P1["generate_predictive_docs.py (01..09 + WBS/PERT/Gantt)"]
    MET --> P2["generate_agile_docs.py (10..13 + Story Map)"]
    MET --> P3["generate_iterations_and_evm.py (14..24 + EVM/Velocity)"]
    GHJ --> P2
    GHJ --> P3
    TR["app/test_results.json + docs/screens/*.png"] --> P3
    P1 --> PLAY["generate_playbook.py (00_PLAYBOOK + README)"]
    P2 --> PLAY
    P3 --> PLAY
    PLAY --> PDF["compile_pdfs.py -> docs/pdf/*.pdf"]
    PDF --> VER["verify_consistency.py (Автопроверка)"]
```

### 3.2. Как устроена математика внутри `calculate_pm.py`
Чтобы любой член команды мог ответить на вопросы преподавателя:

1. **Единая сетка времени и команда (`5` ролей-заглушек):**
   * Ускоренный график с нуля: **`2026-11-23` — `2026-12-22`** (целевое завершение — 22 рабочих дня, жёсткий директивный дедлайн — `2026-12-24`, то есть **24 рабочих дня** Пн–Пт).
   * На каждого из 5 участников заложен лимит **`4.0` часа в рабочий день** (`20` ч/нед). Итоговый фонд команды = $5 \times 24 \times 4.0 = 480.0$ чел.-ч.
   * Роли и ставки в условных единицах (`у.е./ч`): `PM` (1000), `BE` (900), `FE` (800), `QA` (700), `OPS` (750).

2. **ИСР (WBS) и трёхточечные оценки PERT (`25` листовых пакетов):**
   * Структура имеет 3 уровня под корнем: **6 веток** (`1..6`) $\rightarrow$ **12 групп** $\rightarrow$ **25 листовых пакетов** (`1.1.1`–`6.2.1`).
   * Для каждого пакета заданы 3 оценки длительности в днях ($O, M, P$) при занятости одного ответственного 4 ч/день:
     * Ожидаемая длительность: $t = \frac{O + 4M + P}{6}$
     * Дисперсия: $\sigma^2 = \left(\frac{P - O}{6}\right)^2$
     * Трудоёмкость в часах: $E_h = 4.0 \cdot t$
     * Базовая стоимость: $C = E_h \times \text{ставка роли}$ + отдельный **резервный буфер `15%`**.
   * **Суммарный базовый объём (`BAC`):** `127.87` чел.-ч (`108 021.50` у.е.), с 15% буфером — `147.12` чел.-ч (`30.6%` от фонда команды).

3. **Сетевой график PERT/CPM и резервы:**
   * Алгоритм выполняет прямой проход (`ES`, `EF`) и обратный проход (`LS`, `LF`), а также вычисляет **все 3 резерва**, требуемых методичкой:
     * `TF` (полный) $= LS - ES$
     * `FF` (свободный) $= \min ES_{\text{последователей}} - EF$
     * `IF` (независимый) $= \max(0, \min ES_{\text{последователей}} - \max LF_{\text{предшественников}} - t)$
   * На критическом пути (`14` пакетов) все три резерва строго равны `0`.
   * Ожидаемая длина критического пути без пауз между итерациями $T_E = 16.46$ раб. дн., $\sigma_{\text{КП}} = 0.78$ дн. По нормальному приближению вероятность уложиться в срок $24$ дня составляет **`99.99%`**.

4. **Ресурсное выравнивание (`Расписание и Гант`):**
   * В обычном PERT два пакета одного разработчика могут идти параллельно, создавая перегруз `8 ч/день`.
   * Планировщик в `calculate_pm.py` раскладывает задачи по часовым слотам с учётом итерационных окон (`I0` Д1–Д5, `I1` Д6–Д9, `I2` Д10–Д13, `I3` Д14–Д17, `I4` Д18–Д22) так, что **ни один участник не занят больше `4.0` часов в день**.
   * Итоговый календарный план укладывается в **`21` рабочий день** (заканчивается `2026-12-21`, с резервом `3` рабочих дня до `2026-12-24`).

5. **Связь `Story Map` $\leftrightarrow$ `ИСР` $\leftrightarrow$ `EVM`:**
   * Все `19` User Stories (`US-01`–`US-19`, включая `5` обеспечивающих историй команды `US-15`–`US-19`) привязаны к ID пакетов ИСР.
   * **Важное правило без двойного счёта:** пакет ИСР учитывается в `BAC` и `EV` ровно один раз (в итерации своего завершения).
   * Фактические часы (`AC`) заданы в `project_config.yaml`: `I0 = 36.85 ч`, `I1 = 22.0 ч` (`CV = +1.0 ч` экономия), `I2 = 24.0 ч` (`CV = -2.33 ч` из-за доработки 152-ФЗ и деталей залога по `CR-02`), `I3 = 21.0 ч` (`CV = -4.33 ч` из-за добавления визуального журнала СМС `CR-03`), `I4 = 26.0 ч` (`CV = +3.68 ч` экономия благодаря автотестам `pytest` и WIP-лимиту).
   * Накопленный итог на конце I4: `BAC = 127.87 ч`, `AC = 129.85 ч`, `CPI = 0.985`, прогноз `EAC = 129.82 ч`, `VAC = -1.95 ч` (отклонение `-1.5%`, полностью внутри заложенного 15% буфера).

### 3.3. Как устроен таск-трекер (`github_issues.json`)
В отличие от примера `StroyService`, где карточки на доске были пустые и без часов, у нас [generate_github_manifest.py](pm/scripts/generate_github_manifest.py) формирует **`36` детальных задач (`SF-01`–`SF-36`)**:
* У каждой задачи прописаны: `Итерация`, `Пакет ИСР`, `User Stories`, `Приоритет (Must/Should/Could)`, `SP`, `План (ч)`, `Факт (ч)`, ответственная роль и чек-лист DoD.
* Сумма плановых и фактических часов по задачам в каждой итерации **до сотых долей сходится** с `PV` и `AC` в отчётах EVM (это автоматически проверяет `verify_consistency.py`).
* 5 статусов доски: `Бэклог` $\rightarrow$ `Сделать` $\rightarrow$ `В процессе` *(WIP-лимит: 4)* $\rightarrow$ `Сделано` $\rightarrow$ `Сдано / Принято`. Задачи `I0–I3` закрыты, а 4 задачи финальной полировки из `I4` (`SF-31`, `SF-34`, `SF-35`, `SF-36`) специально оставлены в `В процессе` / `Сделать` для командной доработки.

---

## 4. Архитектура веб-приложения (`app/`)

Приложение написано на **Django 6.1.4** в виде монолитного веб-сервиса с серверным рендерингом шаблонов (SSR + Bootstrap 5 CDN + лёгкий JS для калькулятора на клиенте, при этом **финальный расчёт всегда выполняется на сервере**).

### 4.1. Инфраструктура и переключение БД (PostgreSQL / SQLite)
В [app/scootfleet/settings.py](app/scootfleet/settings.py) функция `_build_database_config()` работает в двух режимах:
1. **Production / Docker-режим (PostgreSQL 16):** если запущен `docker compose up` ([app/docker-compose.yml](app/docker-compose.yml)), поднимаются два контейнера — `db` (`postgres:16-alpine` с томом `scootfleet_pgdata` и healthcheck `pg_isready`) и `web` (Django на порту `8000`). Приложение подключается к PostgreSQL через драйвер `psycopg` по переменным `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` (или `DATABASE_URL`).
2. **Локальный режим без Docker (SQLite fallback):** если `USE_SQLITE=1` или не заданы `DATABASE_URL` / `POSTGRES_HOST`, Django автоматически переключается на локальный файл `app/db.sqlite3`. Именно в этом режиме сейчас прогнаны все `15` автотестов и сняты `5` скриншотов в `docs/screens/`.

### 4.2. Модель предметной области (`app/fleet/models.py`)
Всего в приложении **8 моделей базы данных**:

```mermaid
erDiagram
    User ||--o| UserProfile : "имеет роль"
    Hub ||--o{ Scooter : "хранит"
    Scooter ||--o{ RentalOrder : "сдаётся в"
    Tariff ||--o{ RentalOrder : "определяет цену"
    RentalOrder }o--o{ AddonOption : "включает опции"
    User ||--o{ RentalOrder : "оформляет (courier)"
    Scooter ||--o{ MaintenanceTicket : "проходит ТО"
    RentalOrder ||--o{ MaintenanceTicket : "причина поломки"
    User ||--o{ MaintenanceTicket : "создаёт/чинит"
    User ||--o{ NotificationLog : "получает заглушку"
```

Краткое назначение каждой таблицы:
1. **`UserProfile`** — расширяет стандартного `User` ролью (`courier`, `dispatcher`, `mechanic`, `admin`), телефоном и бейджем курьера (`courier_badge_id`).
2. **`Hub`** — пункт выдачи и зарядки (`name`, `address`, `capacity_slots`).
3. **`Scooter`** — электросамокат (`inventory_code`, `model_name`, `hub`, `status`, `battery_pct`, `mileage_km`, `km_since_service`, `service_interval_km` по умолчанию `500`). Имеет вычисляемое свойство `needs_service` (`km_since_service >= service_interval_km` или `battery_pct < 20`).
4. **`Tariff`** — тариф (`shift` / `week` / `month`, `duration_days`, `base_price`, `overdue_daily_fee`, `deposit_amount`).
5. **`AddonOption`** — доп. опция (`Запасной АКБ`, `Шлем защитный`, `Термокороб курьера`, `Держатель телефона` + `price`).
6. **`RentalOrder`** — заказ аренды (`courier`, `scooter`, `tariff`, `addons`, `units_count`, `start_date`, `planned_end_date`, `actual_end_date`, финансовые поля `base_total`, `addons_total`, `deposit_amount`, `overdue_fee`, `final_total`, `payment_mock_status`, флаг `pdn_consent_accepted`, `status`).
7. **`MaintenanceTicket`** — заявка на ремонт/ТО (`scooter`, `related_order`, `reporter`, `mechanic`, `issue_type`, `description`, `resolution_notes`, `status`, `closed_at`).
8. **`NotificationLog`** — таблица-журнал уведомлений-заглушек (`recipient`, `channel`: `SMS_MOCK`/`TG_MOCK`, `message`, `created_at`).

### 4.3. Жизненный цикл самоката и бизнес-логика (`app/fleet/services.py`)
Вся критичная логика вынесена из контроллеров (`views.py`) в сервисный слой `fleet/services.py` и защищена транзакциями (`@transaction.atomic` / `with transaction.atomic()` + `select_for_update()`):

```mermaid
stateDiagram-v2
    [*] --> available : "Создан / seed_demo"
    available --> reserved : "create_rental_order (Курьер + 152-ФЗ)"
    reserved --> available : "cancel_rental_order (Отмена)"
    reserved --> rented : "issue_scooter (Диспетчер)"
    rented --> available : "return_scooter (В норме)"
    rented --> maintenance : "return_scooter (Брак / АКБ < 20% / ТО по пробегу)"
    available --> maintenance : "create_maintenance_ticket / IoT порог"
    maintenance --> available : "complete_ticket (Механик обнулил км до ТО)"
    available --> retired : "Списание (Админ)"
```

Что делает каждая ключевая функция в `services.py`:
* **`calculate_rental_quote(tariff, days_or_units, addons)`** — считает базовую стоимость (`base_price * units`), сумму выбранных опций, залог и итоговую сумму. Даже если подменить сумму в POST-запросе с клиента, сервер пересчитает всё заново.
* **`create_rental_order(...)`** — проверяет `pdn_consent_accepted=True` (152-ФЗ) и `payment_confirmed=True` (заглушка), блокирует строку самоката через `select_for_update()`, запрещает двойное бронирование (если самокат не `available` или есть открытый заказ), создаёт `RentalOrder` в статусе `reserved` с `paid_mock`, переводит самокат в `reserved` и пишет СМС-заглушку в `NotificationLog`.
* **`issue_scooter(order, dispatcher)`** — проверяет, что заказ и самокат в статусе `reserved`, переводит заказ в `active`, самокат — в `rented`, пишет TG-заглушку.
* **`return_scooter(order, actual_end_date, send_to_maintenance, ...)`** — если `actual_end_date > planned_end_date`, начисляет `overdue_fee = overdue_days * tariff.overdue_daily_fee` и прибавляет его к `final_total`. Добавляет пробег поездки, обновляет заряд и **автоматически отправляет самокат на ТО** (`maintenance` + создаёт `MaintenanceTicket`), если нажата галочка осмотра, есть открытый тикет, пробег с последнего ТО `>= service_interval_km` или заряд `< 20%`. Иначе возвращает самокат в `available`.
* **`create_maintenance_ticket(...)` / `take_ticket(...)` / `complete_ticket(...)`** — цикл механика: открытие тикета ставит самокат в `maintenance`, взятие в работу назначает механика (`in_progress`), завершение (`done`) записывает акт, **обнуляет `km_since_service = 0`**, обновляет `battery_pct` и при отсутствии других открытых тикетов/аренд возвращает самокат в `available`.
* **`simulate_telemetry_update(...)`** — имитирует приход IoT-пакета (новый заряд АКБ и добавленный пробег). Если пробит порог пробега или `battery_pct < 20%`, автоматически переводит доступный самокат в `maintenance`, создаёт тикет и пишет `[IoT-Алерт]` в `NotificationLog`.

### 4.4. Роли, доступ (RBAC) и все URL-маршруты
Разграничение прав реализовано декоратором `@role_required(...)` в [app/fleet/decorators.py](app/fleet/decorators.py):
* Гостю доступны только главная `/`, каталог `/catalog/` и вход `/login/`.
* Роли `courier`, `dispatcher`, `mechanic` пускает только в свои кабинеты; при попытке зайти в чужой кабинет отдаётся `403` (`templates/403.html`).
* Роль `admin` (или `is_superuser=True`) имеет доступ ко всем разделам и к `/admin/`.
* В шапке сайта ([base.html](app/fleet/templates/fleet/base.html) + [context_processors.py](app/fleet/context_processors.py)) закреплена панель **«Быстрый демо-вход (1 клик)»** через POST на `/demo-login/` для 4 предзаполненных пользователей (`courier1`, `dispatcher1`, `mechanic1`, `admin1`).

| URL-маршрут | Имя маршрута | Доступ | Назначение |
| :--- | :--- | :--- | :--- |
| `/` | `fleet:home` | Все | Главная, KPI парка, тарифы, хабы, быстрый вход |
| `/login/`, `/logout/`, `/demo-login/` | `fleet:login` и др. | Все | Обычный вход по паролю и 1-клик демо-вход |
| `/catalog/` | `fleet:catalog` | Все | Каталог самокатов с фильтрами (хаб, мин. АКБ, статус) и JS-калькулятором |
| `/rent/<scooter_id>/` | `fleet:rent_scooter` | Курьер | Оформление брони, опции, чек-бокс 152-ФЗ, заглушка оплаты |
| `/courier/` | `fleet:courier` | Курьер | Активные аренды/брони, чек-заглушка, история, уведомления |
| `/courier/orders/<id>/cancel/` | `fleet:courier_cancel_order` | Курьер | Отмена неполученной брони (возврат заглушки оплаты) |
| `/courier/orders/<id>/report/` | `fleet:courier_report_issue` | Курьер | Заявка о поломке по аренде $\rightarrow$ тикет механику |
| `/dispatcher/` | `fleet:dispatcher` | Диспетчер | Брони/аренды, индикация просрочки, журнал уведомлений |
| `/dispatcher/orders/<id>/issue/` | `fleet:dispatcher_issue_order` | Диспетчер | Выдача самоката курьеру |
| `/dispatcher/orders/<id>/return/` | `fleet:dispatcher_return_order` | Диспетчер | Приёмка возврата с датой, пробегом, просрочкой и опцией ТО |
| `/dispatcher/scooters/<id>/maintenance/` | `fleet:dispatcher_send_maintenance` | Диспетчер | Принудительный перевод свободного самоката на ТО |
| `/mechanic/` | `fleet:mechanic` | Механик | Очередь тикетов ТО, архив, список самокатов на ТО |
| `/mechanic/tickets/<id>/take/` | `fleet:mechanic_take_ticket` | Механик | Взять заявку в работу |
| `/mechanic/tickets/<id>/complete/` | `fleet:mechanic_complete_ticket` | Механик | Закрыть ТО, сбросить пробег до ТО и вернуть в строй |
| `/telemetry-sim/` | `fleet:telemetry_sim` | Авторизованные | Симулятор IoT-телеметрии (заглушка датчиков) |
| `/analytics/` | `fleet:analytics` | Авторизованные | Сводка парка/выручки (каркас И4 с `[TODO]` для команды) |
| `/admin/` | `admin:index` | Админ | Полная админка Django для всех 8 моделей |

### 4.5. Заглушки внешних систем (разрешены Уставом)
1. **Онлайн-оплата и залог** — поле `payment_mock_status` (`paid_mock`/`refunded_mock`), чек-бокс подтверждения на форме аренды и блок «ЭЛЕКТРОННЫЙ ЧЕК (ЗАГЛУШКА)» в кабинете курьера.
2. **IoT-телеметрия (заряд/пробег/GPS)** — страница `/telemetry-sim/` и ручные поля пробега/АКБ при приёмке возврата.
3. **SMS и Telegram-уведомления** — модель `NotificationLog`, видимая в кабинетах курьера, диспетчера и симуляторе.
4. **Проверка документов курьера (KYC) и 152-ФЗ** — чек-бокс согласия 152-ФЗ при бронировании (без него заказ блокируется на уровне формы и сервиса) + строковое поле `courier_badge_id`.

### 4.6. Демо-данные (`seed_demo`) и автотесты (`pytest`)
* Команда `python3 manage.py seed_demo` (с опцией `--reset`) создаёт в БД: `4` демо-аккаунта (`courier1`, `dispatcher1`, `mechanic1`, `admin1`, пароль у всех `demo1234`), `3` хаба («Центральный», «Южный», «Восточный»), `3` тарифа («Смена» 600 ₽, «Неделя» 3200 ₽, «Месяц» 9900 ₽), `4` опции, `12` самокатов (`SF-001`..`SF-012` во всех статусах), `6` заказов (включая завершённые с просрочкой и текущую просроченную аренду для демо), `3` заявки ТО и `3` уведомления-заглушки.
* В `app/fleet/tests/` написаны **`15` тестов** (`test_pricing.py`, `test_status_machine.py`, `test_e2e_flow.py`), проверяющих расчёт тарифов, запрет аренды без 152-ФЗ, запрет двойной брони, начисление просрочки, RBAC (`403` для чужого кабинета) и полный сквозной HTTP-сценарий `Курьер -> Диспетчер -> Механик -> Доступен`. Все `15/15` тестов прошли на локальной SQLite-конфигурации (отчёт сохранён в [app/test_results.json](app/test_results.json)).

---

## 5. Что осталось «полузавершённым» и как команде с этим работать дальше

Проект специально оставлен с понятными точками доработки под замечания вашего преподавателя и участие команды:

1. **Заглушки персонала, названия и дат — правятся в одном файле:**
   * Откройте [pm/project_config.yaml](pm/project_config.yaml) и впишите реальные ФИО 5 участников, их GitHub-аккаунты, итоговое название сервиса/репозитория и (при необходимости) сдвинутые даты или часы.
   * После этого выполните одну команду — она автоматически пересчитает PERT, Гант, EVM, обновит все `.md`, диаграммы и пересоберёт все `25` PDF:
     ```bash
     python3 pm/scripts/build_all.py
     ```
2. **Точки расширения в коде Django (помечены `# TODO(team):`):**
   * [app/fleet/services.py](app/fleet/services.py): строка 43 (реальный шлюз уведомлений), строка 73 (скидка лояльности постоянным курьерам), строка 261 (настраиваемый порог критического разряда АКБ), строка 494 (вебхук телеметрии).
   * [app/fleet/views.py](app/fleet/views.py) (строка 603) и [app/fleet/templates/fleet/analytics.html](app/fleet/templates/fleet/analytics.html) (строка 15): раздел `/analytics/` сделан как работающий каркас с пометкой **`[TODO для команды: добавить графики загрузки и выгрузку CSV под требования преподавателя]`** — сюда очень легко добавить выгрузку CSV или диаграмму за 30 минут, если попросит преподаватель.
3. **Правки и бонусные материалы к сдаче:**
   * В [docs/17_change_log.md](docs/17_change_log.md) оставлены пустые строки `CR-05` и `CR-06` для фиксации реальных замечаний преподавателя.
   * В [docs/24_usability_check_template.md](docs/24_usability_check_template.md) есть готовый бланк юзабилити-проверки на 3–5 знакомых (даёт бонусные баллы на защите).
   * Для заливки задач в живой GitHub Projects используйте [pm/scripts/setup_github_project.py](pm/scripts/setup_github_project.py) после `gh auth login`.
4. **Шпаргалка перед выступлением:**
   * Обязательно прочитайте всей командой [docs/00_TEAM_PLAYBOOK_AND_DEFENSE.md](docs/00_TEAM_PLAYBOOK_AND_DEFENSE.md) — там лежит пошаговый сценарий 5-минутного показа в браузере и готовые ответы на каверзные вопросы преподавателя по Киневин, PERT, резервам, ЗС и EVM.
