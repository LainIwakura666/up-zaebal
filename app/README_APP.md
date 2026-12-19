# ScootFleet MVP — Сервис аренды и технического обслуживания электросамокатов для курьеров

Веб-приложение на **Django 6 + PostgreSQL 16** (с автоматическим fallback на **SQLite** для локального запуска и автотестов без Docker).

## Структура приложения (`/app`)

- `scootfleet/` — конфигурация Django (`settings.py`, `urls.py`, `wsgi.py`, `asgi.py`)
- `fleet/` — основное приложение:
  - `models.py` — `UserProfile`, `Hub`, `Scooter`, `Tariff`, `AddonOption`, `RentalOrder`, `MaintenanceTicket`, `NotificationLog`
  - `services.py` — расчёт тарифов/просрочки, транзакционная бронь, выдача/возврат, жизненный цикл заявок ТО, симулятор IoT-телеметрии и журнал уведомлений
  - `views.py`, `forms.py`, `decorators.py`, `urls.py` — экраны и RBAC-разграничение ролей
  - `management/commands/seed_demo.py` — идемпотентный генератор демо-данных (`--reset` для сброса)
  - `tests/` — модульные и сквозные E2E-тесты (`test_pricing.py`, `test_status_machine.py`, `test_e2e_flow.py`)
- `Dockerfile`, `docker-compose.yml`, `.env.example`, `requirements.txt`

## Быстрый старт через Docker Compose (PostgreSQL 16)

```bash
cd app
cp .env.example .env
docker compose up --build
```

Приложение автоматически выполнит миграции, заполнит демо-данные (`seed_demo`) и будет доступно на `http://localhost:8000/`.

## Локальный запуск без Docker (SQLite)

Если `POSTGRES_HOST` не задан или установлен `USE_SQLITE=1`, проект автоматически использует `app/db.sqlite3`.

```bash
cd app
PYTHONPATH=../.pylibs USE_SQLITE=1 python3 manage.py migrate
PYTHONPATH=../.pylibs USE_SQLITE=1 python3 manage.py seed_demo
PYTHONPATH=../.pylibs USE_SQLITE=1 python3 manage.py runserver 127.0.0.1:8000
```

## Демонстрационные роли и быстрый вход

На главной странице, странице входа (`/login/`) и в верхней панели доступен **1-кликовый переключатель демо-ролей**. Пароль для входа по логину: `demo1234`.

| Логин | Роль | Основной кабинет |
| --- | --- | --- |
| `courier1` | Курьер | `/courier/` и `/catalog/` |
| `dispatcher1` | Диспетчер | `/dispatcher/` |
| `mechanic1` | Механик | `/mechanic/` |
| `admin1` | Администратор | `/analytics/` и `/admin/` |

## Автотесты (`pytest`)

```bash
cd app
PYTHONPATH=../.pylibs USE_SQLITE=1 pytest -v
```

## Заглушки MVP и точки доработки (`TODO(team)`)

1. **Оплата и чек (`paid_mock` / `refunded_mock`)** — имитация эквайринга и возврата залога без обращения к внешнему платёжному провайдеру.
2. **IoT-телеметрия (`/telemetry-sim/`)** — ручная эмуляция заряда АКБ и пробега для проверки автопостановки на ТО (`battery_pct < 20%` или `km_since_service >= service_interval_km`).
3. **Уведомления (`NotificationLog`)** — имитация SMS и Telegram-уведомлений в БД вместо реальных шлюзов.
4. **Аналитика (`/analytics/`)** — базовый срез метрик из БД; в UI и коде отмечен `# TODO(team)` для добавления графиков и CSV-экспорта.
5. **152-ФЗ** — обязательный чекбокс согласия на обработку персональных данных проверяется как в форме, так и в сервисном слое (`create_rental_order`).
