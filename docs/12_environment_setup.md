# Регламент настройки рабочего окружения — «ScootFleet»

**Фаза:** Фаза 4 (Нулевой спринт) | **Ответственный:** Ярослав Янышев  
**Репозиторий:** `https://github.com/LainIwakura666/up-zaebal` *(временное имя до финального переименования)*

## 1. Участники и доступы к инфраструктуре

| Роль-ID | Участник (заглушка) | Зона ответственности | GitHub аккаунт | Права в репо и трекере |
| :--- | :--- | :--- | :--- | :--- |
| PM | Леонид Будюкин | Руководитель проекта / Бизнес-аналитик | @StanceInfaim | Admin / Maintainer |
| BE | Илья Мартьянов | Backend-разработчик (Python / Django / PostgreSQL) | @s-windevil | Admin / Maintainer |
| FE | Артем Дмитриев | Frontend / UX-UI разработчик | @hxnzy | Admin / Maintainer |
| QA | Ярослав Янышев | QA-инженер / Специалист по документации | @LainIwakura666 | Admin / Maintainer |
| OPS | Ярослав Янышев | DevOps / Данные / Представитель заказчика (прокси) | @LainIwakura666 | Admin / Maintainer |

## 2. Локальный стенд (Docker Compose + PostgreSQL 16 + Django)

1. Клонирование репозитория и переход в директорию приложения:
   ```bash
   git clone https://github.com/LainIwakura666/up-zaebal.git
   cd up-zaebal/app
   cp .env.example .env
   ```
2. Запуск базы данных **PostgreSQL 16** и веб-сервера **Django** одной командой:
   ```bash
   docker compose up --build -d
   docker compose exec web python manage.py migrate
   docker compose exec web python manage.py seed_demo
   ```
3. Локальный запуск без Docker (режим разработки / автотестов с SQLite fallback):
   ```bash
   PYTHONPATH=../.pylibs python3 manage.py migrate
   PYTHONPATH=../.pylibs python3 manage.py seed_demo
   PYTHONPATH=../.pylibs python3 manage.py runserver 8000
   ```
4. Прогон автотестов `pytest`:
   ```bash
   PYTHONPATH=../.pylibs pytest -v
   ```

## 3. Настройка таск-трекера GitHub Projects

В соответствии с требованиями [Задание.docx](../Задание.docx) на доске настроены:
- **5 статусов:** `Бэклог` $\rightarrow$ `Сделать` $\rightarrow$ `В процессе` *(WIP-лимит = 4)* $\rightarrow$ `Сделано` $\rightarrow$ `Сдано / Принято`.
- **Кастомные поля:** `Итерация` (`I0`..`I4`), `Пакет ИСР`, `SP`, `План (ч)`, `Факт (ч)`, `Приоритет`, `Ответственный (роль)`.
- **Автозаливка манифеста:** `python3 pm/scripts/setup_github_project.py --owner <LOGIN> --repo <REPO>`.

## 4. Чек-лист готовности окружения (выполнено в I0)
- [x] Инициализирован Git-репозиторий и структура каталогов `app/`, `pm/`, `docs/`.
- [x] Подготовлен `docker-compose.yml` с PostgreSQL 16 и переменными `.env.example`.
- [x] Настроен генератор демо-данных `seed_demo` (3 хаба, 12 самокатов, 3 тарифа, 4 опции, 4 демо-аккаунта).
- [x] Подготовлен локальный манифест GitHub Projects (`pm/github_issues.json`, 36 задач).
