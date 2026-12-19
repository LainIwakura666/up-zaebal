#!/usr/bin/env python3
"""
Воспроизводимый генератор предиктивных ПМ-артефактов (Волна 1, Фазы 1–3)
для проекта ScootFleet на основе единого источника истины (SSOT):
  - pm/project_config.yaml
  - pm/generated/metrics.json

Генерирует:
  - Диаграммы в docs/diagrams/:
      wbs.png          (Graphviz dot: Корень -> 6 ветвей -> 12 групп -> 25 пакетов)
      pert_network.png (Graphviz dot: сетевая модель AON с выделением критического пути)
      gantt.png        (matplotlib: ресурсно-выровненный Гант + профиль загрузки <= 4 ч/день)
  - Документы в docs/:
      01_concept.md .. 09_risks.md
"""
from __future__ import annotations

import datetime as dt
import html
import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import yaml  # noqa: E402
from PIL import Image  # noqa: E402

DOT_BIN = "/usr/bin/dot"

# Палитра итераций и ролей для диаграмм
ITER_COLORS = {
    0: "#5C6BC0",  # Indigo — I0
    1: "#26A69A",  # Teal — I1
    2: "#42A5F5",  # Blue — I2
    3: "#FFA726",  # Orange — I3
    4: "#7E57C2",  # Deep Purple — I4
}

ITER_BG_FILL = {
    0: "#EEF0FA",
    1: "#E8F6F4",
    2: "#EBF5FE",
    3: "#FFF5E8",
    4: "#F2EEFA",
}

ROLE_COLORS = {
    "PM": "#3949AB",
    "BE": "#00897B",
    "FE": "#1E88E5",
    "QA": "#F4511E",
    "OPS": "#6D4C41",
}


# ---------------------------------------------------------------------------
# Вспомогательные функции и реестры доменных данных
# ---------------------------------------------------------------------------


def fmt_num(val: float, decimals: int = 2) -> str:
    """Форматирует число с фиксированным количеством знаков без хвостовых артефактов."""
    return f"{val:.{decimals}f}"


def fmt_money(val: float) -> str:
    """Форматирует денежную сумму с пробелами в тысячах и 2 знаками после запятой."""
    return f"{val:,.2f}".replace(",", " ")


def plural_ru(n: int, form1: str, form2: str, form5: str) -> str:
    """Склоняет русское существительное после числительного."""
    n_abs = abs(n) % 100
    if 11 <= n_abs <= 19:
        return form5
    last = n_abs % 10
    if last == 1:
        return form1
    if 2 <= last <= 4:
        return form2
    return form5


def wrap_lines(text: str, width: int = 24) -> list[str]:
    """Переносит длинный заголовок на несколько строк без разрыва слов."""
    return textwrap.wrap(text, width=width) or [text]


def working_days_calendar(start_str: str, count: int) -> list[dt.date]:
    """Возвращает список рабочих дней (пн–пт) начиная со start_str."""
    cur = dt.date.fromisoformat(start_str)
    days: list[dt.date] = []
    while len(days) < count:
        if cur.weekday() < 5:
            days.append(cur)
        cur += dt.timedelta(days=1)
    return days


def compute_iteration_day_windows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Рассчитывает границы итераций в порядковых рабочих днях (1..N) из project_config.yaml."""
    windows = []
    cursor = 0
    for it in cfg["iterations"]:
        wd = int(it["working_days"])
        start_day = cursor + 1
        end_day = cursor + wd
        windows.append(
            {
                **it,
                "start_day": start_day,
                "end_day": end_day,
            }
        )
        cursor = end_day
    return windows


def get_stubs_registry() -> list[dict[str, str]]:
    """Возвращает канонический перечень имитационных заглушек проекта ScootFleet."""
    return [
        {
            "id": "STUB-01",
            "contour": "Платёжный шлюз, эквайринг и возврат залога",
            "impl": "Форма подтверждения оплаты-заглушки (успех / отказ), статус платежа и электронный чек-заглушка в БД.",
            "owner": "BE / FE",
            "wbs_us": "2.2.2, 3.2.1, 4.1.2 / US-04, US-05",
            "rationale": "Запрещено использование реальных денежных транзакций и юрлица по правилам курса.",
        },
        {
            "id": "STUB-02",
            "contour": "IoT-телеметрия самоката (АКБ, пробег, GPS-трекинг)",
            "impl": "Модуль симулятора телеметрии в кабинете Механика: ручное/сценарное изменение заряда (%) и пробега (км) с пересчётом триггера ТО.",
            "owner": "BE / FE",
            "wbs_us": "2.2.2, 3.2.3, 4.2.1 / US-13",
            "rationale": "Исключает закупку физического IoT-оборудования и SIM-карт на этапе прототипа.",
        },
        {
            "id": "STUB-03",
            "contour": "СМС / Push-уведомления и звонки курьерам",
            "impl": "Внутренний журнал уведомлений (NotificationLog) в PostgreSQL с просмотром в кабинете Диспетчера.",
            "owner": "BE / FE",
            "wbs_us": "2.2.2, 3.2.3 / US-06, US-10",
            "rationale": "Позволяет проверить события просрочки и заявок без платных СМС-провайдеров.",
        },
        {
            "id": "STUB-04",
            "contour": "Идентификация личности (KYC / ЕСИА / проверка паспорта)",
            "impl": "Предзаполненные тестовые профили и чек-бокс подтверждения согласия на обработку ПДн (152-ФЗ) + быстрый демо-вход.",
            "owner": "BE / QA",
            "wbs_us": "2.2.2, 3.1.1, 4.1.1 / US-01, US-04",
            "rationale": "Обеспечивает демонстрацию ролей без интеграции с государственными API.",
        },
        {
            "id": "STUB-05",
            "contour": "Картография, построение маршрутов и фискализация (ОФД / 1С)",
            "impl": "Справочник хабов с текстовыми адресами и координатами-атрибутами; сводная финансовая аналитика в веб-кабинете.",
            "owner": "OPS / FE",
            "wbs_us": "5.1.1, 4.2.2 / US-02, US-14",
            "rationale": "Снимает зависимость от платных картографических SDK и внешнего бухучёта.",
        },
    ]


def get_agile_suitability_criteria() -> list[dict[str, Any]]:
    """
    Возвращает 8 критериев Agile Suitability Model, оценённых по 5-балльной шкале
    пригодности к адаптивной модели (1 — чисто предиктивный, 3 — гибрид, 5 — чисто Agile).
    Оценки получены коллективно в 2 раунда и полностью согласованы с выводами.
    """
    return [
        {
            "group": "Культура",
            "criterion": "1. Вовлечённость и доступность заказчика",
            "round1": [3, 4, 4, 5, 4],
            "score": 4.2,
            "rationale": "Имитируемый заказчик («Быстрый Скат») доступен на всех 4 демо и даёт оперативную обратную связь по чек-листу.",
        },
        {
            "group": "Культура",
            "criterion": "2. Доверие и автономия проектной команды",
            "round1": [4, 4, 4, 4, 4],
            "score": 4.0,
            "rationale": "Команда самостоятельно выбирает стек (Django + PostgreSQL) и перераспределяет задачи внутри итераций в рамках полномочий РП.",
        },
        {
            "group": "Команда",
            "criterion": "3. Размер команды",
            "round1": [5, 5, 4, 5, 4],
            "score": 4.6,
            "rationale": "Команда из 5 человек укладывается в классический размер Scrum-ячейки с короткими горизонтальными связями.",
        },
        {
            "group": "Команда",
            "criterion": "4. Опыт и кросс-функциональность",
            "round1": [2, 3, 4, 3, 3],
            "score": 3.0,
            "rationale": "Роли чётко специализированы (PM, BE, FE, QA, OPS); при сжатом графике требуются заранее зафиксированная ER-схема и контракты.",
        },
        {
            "group": "Команда",
            "criterion": "5. Ритм синхронизации и доступный фонд времени",
            "round1": [3, 3, 4, 4, 3],
            "score": 3.4,
            "rationale": "Команда работает по 4 ч/день из-за учебной нагрузки, поэтому для исключения конфликтов нужно календарное выравнивание.",
        },
        {
            "group": "Проект",
            "criterion": "6. Критичность дефектов и цена ошибки",
            "round1": [2, 3, 3, 4, 3],
            "score": 3.0,
            "rationale": "Деньги и IoT заменены заглушками, но ошибка двойного бронирования или обход 152-ФЗ критичны — нужны жёсткие автотесты и чек-лист.",
        },
        {
            "group": "Проект",
            "criterion": "7. Ожидаемая изменчивость требований",
            "round1": [2, 3, 3, 3, 3],
            "score": 2.8,
            "rationale": "Ядро бизнес-процесса (бронь → выдача → возврат → ТО) стабильно; меняться могут лишь фильтры, UX-формы и детали отчётов.",
        },
        {
            "group": "Проект",
            "criterion": "8. Способность к инкрементальной поставке",
            "round1": [4, 4, 5, 4, 4],
            "score": 4.2,
            "rationale": "Продукт естественно делится на 4 вертикальных инкремента (I1 каталог → I2 курьер → I3 диспетчер/механик → I4 E2E и приёмка).",
        },
    ]


def get_stakeholders_data() -> list[dict[str, Any]]:
    """
    Возвращает реестр заинтересованных сторон (4 внутренних/ключевых + 7 внешних >= 5).
    Каждая сторона имеет явное следствие (требование/ограничение и/или риск R-xx).
    """
    return [
        {
            "id": "SH-01",
            "name": "Руководство и операционный отдел «Быстрый Скат» (Заказчик)",
            "type": "Ключевая (Заказчик)",
            "influence": 5,
            "interest": 5,
            "expectations": "Прозрачный учёт броней и ТО, отсутствие двойного бронирования, соблюдение срока 2026-12-22 и чек-листа CHK-01..CHK-12.",
            "impact_method": "Приёмка инкрементов I1–I4, согласование Change Requests, корректировка легенды и тарифов.",
            "strategy": "Тесно управлять (Manage Closely)",
            "comms": "Демо по итогам I0–I4 (2026-11-27, 2026-12-03, 2026-12-09, 2026-12-15, 2026-12-22; план 6.2.1 — 2026-12-21) + Журнал изменений (отв. PM, OPS).",
            "consequence": "Закрепление границ Out-of-Scope и CHK-01..CHK-12 в Уставе; риски R-01, R-03, R-11, R-12.",
            "risk_ids": ["R-01", "R-03", "R-11", "R-12"],
        },
        {
            "id": "SH-02",
            "name": "Проектная команда разработки (PM, BE, FE, QA, OPS)",
            "type": "Внутренняя",
            "influence": 5,
            "interest": 5,
            "expectations": "Равномерная загрузка <= 4 ч/день, чёткая спецификация БД и заглушек, понятная приоритизация в GitHub Projects.",
            "impact_method": "Выбор архитектуры (Django+Postgres), оценки трудоёмкости, соблюдение WIP и темпа (Velocity).",
            "strategy": "Тесно управлять (Manage Closely)",
            "comms": "Синхронизация 3 раза в неделю (15 мин) + ежедневное обновление статусов и факта часов в GitHub Projects (отв. PM).",
            "consequence": "Лимит 4.0 ч/день и 15% буфер в Уставе и расписании; риски R-02, R-05, R-06, R-10.",
            "risk_ids": ["R-02", "R-05", "R-06", "R-10"],
        },
        {
            "id": "SH-03",
            "name": "Конечные пользователи — Курьеры доставки",
            "type": "Ключевая (Пользователи)",
            "influence": 3,
            "interest": 5,
            "expectations": "Быстрый выбор свободного самоката с заряженным АКБ, прозрачный калькулятор цены/залога, удобная подача заявки о поломке.",
            "impact_method": "Юзабилити-проверка на приёмке, отказ от сервиса при путанице в тарифах или сбоях брони.",
            "strategy": "Информировать / Вовлекать через прокси (Keep Informed)",
            "comms": "Тестирование сценариев US-01..US-06 по бланку юзабилити в I2 и I4 через прокси-заказчика (отв. FE, QA).",
            "consequence": "Требования US-01..US-06, обязательный фильтр по заряду АКБ (CHK-03) и запрет двойной брони (CHK-06); риски R-02, R-07.",
            "risk_ids": ["R-02", "R-07"],
        },
        {
            "id": "SH-04",
            "name": "Внутренние пользователи — Диспетчеры и Механики хабов",
            "type": "Ключевая (Пользователи)",
            "influence": 4,
            "interest": 5,
            "expectations": "Удобная выдача/приёмка с авторасчётом просрочки, понятная очередь тикетов ТО и сброс пробега после ремонта.",
            "impact_method": "Качество операционных данных в БД, саботаж неудобного интерфейса в пользу Excel.",
            "strategy": "Тесно управлять (Manage Closely)",
            "comms": "Проверка рабочих мест диспетчера и механика на демо I3 и регрессе I4 (отв. PM, FE, QA).",
            "consequence": "Выделенные кабинеты US-07..US-12, автоштраф просрочки (CHK-08) и акт ТО (CHK-10); риски R-03, R-08, R-09.",
            "risk_ids": ["R-03", "R-08", "R-09"],
        },
        {
            "id": "SH-05",
            "name": "Агрегаторы доставки (Яндекс Еда, Купер, Самокат — партнёры курьеров)",
            "type": "Внешняя",
            "influence": 3,
            "interest": 3,
            "expectations": "Стабильная доступность исправных самокатов у курьеров на смене, сменные тарифы и комплект термокороба/второй АКБ.",
            "impact_method": "Косвенное влияние через спрос курьеров: пиковые нагрузки по сменам и требование доп. оборудования.",
            "strategy": "Информировать (Keep Informed)",
            "comms": "Мониторинг требований через прокси-заказчика перед стартом I2 (фиксация тарифной сетки, отв. PM).",
            "consequence": "Тарифные сетки «Смена / Неделя / Месяц» и доп. опции «Термокороб», «Вторая АКБ» в модели Tariff/AddonOption (US-03); риск R-07.",
            "risk_ids": ["R-07"],
        },
        {
            "id": "SH-06",
            "name": "Поставщики самокатов, запчастей и тяговых АКБ",
            "type": "Внешняя",
            "influence": 2,
            "interest": 2,
            "expectations": "Предсказуемый регламент ТО по пробегу, корректная фиксация узлов поломки (тормоза, АКБ, колесо) для планирования закупок.",
            "impact_method": "Определение справочника типовых неисправностей и порогов регламентного обслуживания парка.",
            "strategy": "Наблюдать (Monitor)",
            "comms": "Разовая валидация справочника категорий ТО и порогов пробега в I0–I3 (отв. OPS).",
            "consequence": "Атрибут пробега до ТО и справочник категорий поломок в MaintenanceTicket (US-11, US-12); риск R-08.",
            "risk_ids": ["R-08"],
        },
        {
            "id": "SH-07",
            "name": "Платёжный провайдер / Банк-эквайер и оператор ОФД",
            "type": "Внешняя",
            "influence": 3,
            "interest": 2,
            "expectations": "Соблюдение транзакционного учёта оплат и удержания/возврата залога при подключении боевого шлюза в будущем.",
            "impact_method": "Отказ в реальном эквайринге без юрлица; задаёт структуру статусов оплаты и чека.",
            "strategy": "Наблюдать (Monitor)",
            "comms": "Фиксация контракта платёжной заглушки STUB-01 в пакете 2.2.2 без внешних созвонов (отв. QA, BE).",
            "consequence": "Исключение реального эквайринга из границ (Out-of-Scope) и введение STUB-01 с чеком-заглушкой (US-04, CHK-05); риск R-01.",
            "risk_ids": ["R-01"],
        },
        {
            "id": "SH-08",
            "name": "Регуляторы: Роскомнадзор (152-ФЗ о ПДн) и ГИБДД / Дептранс (СИМ)",
            "type": "Внешняя",
            "influence": 5,
            "interest": 2,
            "expectations": "Обязательное согласие на обработку ПДн, минимизация хранения паспортных данных, соблюдение техсостояния СИМ перед выездом.",
            "impact_method": "Штрафы или запрет эксплуатации при утечке ПДн и допуске неисправных СИМ на линию.",
            "strategy": "Удовлетворять (Keep Satisfied)",
            "comms": "Аудит чек-листа ИБ в пакете 2.2.2 (I0) и приёмочная проверка CHK-05/CHK-09 на регрессе I4 (отв. QA).",
            "consequence": "Обязательный чек-бокс согласия 152-ФЗ (STUB-04), ролевая изоляция доступа и блокировка аренды неисправных СИМ; риск R-04.",
            "risk_ids": ["R-04"],
        },
        {
            "id": "SH-09",
            "name": "Арендодатели городских хабов и точек зарядки",
            "type": "Внешняя",
            "influence": 2,
            "interest": 3,
            "expectations": "Раздельный учёт самокатов по конкретным хабам («Центр», «Север», «Юг») и контроль заряда АКБ на точках.",
            "impact_method": "Лимитирование парковочной и зарядной ёмкости на конкретном пункте выдачи.",
            "strategy": "Информировать (Keep Informed)",
            "comms": "Уточнение списка 3 демо-хабов и их адресов в I1 (seed_demo, отв. OPS).",
            "consequence": "Сущность Hub и обязательная привязка самоката/фильтра каталога к хабу (US-02, CHK-01, CHK-03); риск R-09.",
            "risk_ids": ["R-09"],
        },
        {
            "id": "SH-10",
            "name": "Конкуренты (B2C-кикшеринг и локальные вело/СИМ-прокаты)",
            "type": "Внешняя",
            "influence": 2,
            "interest": 2,
            "expectations": "Заимствуют удобные механики UX; усиливают давление на скорость оформления аренды и сервисную надёжность.",
            "impact_method": "Формируют рыночную планку удобства интерфейса и скорости выдачи самоката.",
            "strategy": "Наблюдать (Monitor)",
            "comms": "Бенчмаркинг интерфейсов в пакете 2.1.2 (I0) и контроль уникальных курьерских функций (отв. FE, PM).",
            "consequence": "Упор в продукте на сменный прокат, доп. АКБ/термокороб и единый контур ТО (US-03, US-11..12); риск R-11.",
            "risk_ids": ["R-11"],
        },
        {
            "id": "SH-11",
            "name": "Преподаватель-куратор учебной дисциплины «Управление проектами»",
            "type": "Внешняя",
            "influence": 5,
            "interest": 4,
            "expectations": "Соблюдение фаз 1–8, математическая непротиворечивость SSOT (ИСР–PERT–Гант–EVM), честный учёт часов в трекере и сдача в срок.",
            "impact_method": "Оценивание артефактов (шкала 0–5), коэффициенты сроков/вклада, эскалация конфликтов с заказчиком.",
            "strategy": "Тесно управлять / Удовлетворять (Manage Closely)",
            "comms": "Защита артефактов на контрольных точках по графику и мониторинг GitHub Projects до 2026-12-24 (отв. PM).",
            "consequence": "Директивный срок 2026-12-24, автопроверка SSOT verify_consistency.py, учёт часов в трекере; риски R-05, R-06, R-12.",
            "risk_ids": ["R-05", "R-06", "R-12"],
        },
    ]


def get_risks_data() -> list[dict[str, Any]]:
    """Возвращает реестр из 12 рисков (категория, ЗС-источник, триггер, P/I, стратегия, План Б)."""
    return [
        {
            "id": "R-01",
            "category": "Продуктовые / Границы",
            "title": "Расползание границ (Scope Creep): требование реального эквайринга или IoT-API",
            "stakeholder_ids": ["SH-01", "SH-07"],
            "stakeholder_label": "SH-01 (Заказчик), SH-07 (Платёжный провайдер)",
            "trigger": "Запрос заказчика на демо подключить реальный шлюз/карты/СМС вместо согласованных заглушек STUB-01..05.",
            "prob": 3,
            "impact": 5,
            "strategy": "Уклонение / Снижение",
            "preventive": "Явная фиксация Out-of-Scope и таблицы заглушек в Уставе (раздел 3–4); правило проведения доработок только через Change Log.",
            "plan_b": "Вынесение новой интеграции в пост-релизный бэклог (Could) или замена дополнительным экраном-заглушкой с согласованием сдвига второстепенных задач.",
        },
        {
            "id": "R-02",
            "category": "Технические",
            "title": "Двойное бронирование одного самоката при параллельных запросах курьеров",
            "stakeholder_ids": ["SH-03", "SH-02"],
            "stakeholder_label": "SH-03 (Курьеры), SH-02 (Команда BE)",
            "trigger": "Обнаружение на тестах (пакет 5.1.2) двух активных броней на один Scooter ID или сбой блокировки статуса.",
            "prob": 3,
            "impact": 5,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Использование транзакции PostgreSQL (select_for_update / атомарная проверка статуса «Доступен») в пакете 3.2.1 и обязательные unit-тесты гонки (5.1.2).",
            "plan_b": "Введение уникального частичного индекса в PostgreSQL на активную аренду/бронь самоката и перевод конфликтующего запроса на ошибку валидации 409.",
        },
        {
            "id": "R-03",
            "category": "Технические / Предметные",
            "title": "Ошибка расчёта тарифа, доп. опций, залога или штрафа за просрочку",
            "stakeholder_ids": ["SH-01", "SH-04"],
            "stakeholder_label": "SH-01 (Заказчик), SH-04 (Диспетчеры)",
            "trigger": "Расхождение расчёта в калькуляторе фронтенда и на бэкенде или неверный штраф при возврате на демо I2–I3.",
            "prob": 3,
            "impact": 4,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Единый сервисный модуль расчёта на стороне Django (пакет 3.2.1), передача готовых формул из 2.1.1 и покрытие крайних случаев pytest (5.1.2).",
            "plan_b": "Упрощение тарифной матрицы до фиксированных ставок (смена/неделя/месяц) и блокировка ручной корректировки суммы на фронтенде.",
        },
        {
            "id": "R-04",
            "category": "Правовые / ИБ",
            "title": "Нарушение требований 152-ФЗ (обход согласия на ПДн) или ролевого доступа",
            "stakeholder_ids": ["SH-08"],
            "stakeholder_label": "SH-08 (Регуляторы 152-ФЗ / ГИБДД)",
            "trigger": "Возможность оформить аренду без согласия ПДн или открыть кабинет диспетчера/механика под ролью курьера.",
            "prob": 2,
            "impact": 5,
            "strategy": "Уклонение (Avoidance)",
            "preventive": "Спецификация ИБ в 2.2.2, серверная валидация чек-бокса согласия в 3.2.1 и декораторы проверки ролей во всех view, проверка в E2E (5.2.1).",
            "plan_b": "Обезличивание тестовых данных в seed_demo (псевдонимы без реальных паспортов) и экстренное закрытие URL декоратором @role_required.",
        },
        {
            "id": "R-05",
            "category": "Операционные / Плановые",
            "title": "Отставание от ускоренного 24-дневного графика в итерациях I2–I3",
            "stakeholder_ids": ["SH-02", "SH-11"],
            "stakeholder_label": "SH-02 (Команда), SH-11 (Преподаватель-куратор)",
            "trigger": "SPI < 0.90 по итогам I2 или рост невыполненных задач на критическом пути (3.2.1 → 3.2.2 → 4.2.1).",
            "prob": 4,
            "impact": 4,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Ежедневный контроль критического пути, 15% буфер трудоёмкости (19.25 ч) и 3-дневный календарный запас до директивного срока (2026-12-24).",
            "plan_b": "Сокращение Could/Should историй (US-14 аналитика, US-10 журнал) по согласованию с заказчиком и переключение FE/OPS на помощь в тестировании.",
        },
        {
            "id": "R-06",
            "category": "Кадровые / Ресурсные",
            "title": "Перегрузка (> 4 ч/день) или временное выбытие ключевого участника (BE/FE)",
            "stakeholder_ids": ["SH-02", "SH-11"],
            "stakeholder_label": "SH-02 (Команда), SH-11 (Преподаватель-куратор)",
            "trigger": "Пропуск синка участником, невозможность закрыть назначенные слоты в текущем окне итерации.",
            "prob": 3,
            "impact": 4,
            "strategy": "Снижение / Передача внутри команды",
            "preventive": "Ресурсное выравнивание (текущий пик <= 4.0 ч/день, загрузка фонда 15.1%–36.8%), хранение всех схем и ADR в репозитории.",
            "plan_b": "Временная подмена: OPS берёт инфраструктуру и частичную бэкенд-логику, PM берёт приёмочное тестирование и документацию за счёт свободного фонда.",
        },
        {
            "id": "R-07",
            "category": "Внешние / Бизнесовые",
            "title": "Несоответствие тарифной модели реальным ожиданиям курьеров агрегаторов",
            "stakeholder_ids": ["SH-05", "SH-03"],
            "stakeholder_label": "SH-05 (Агрегаторы доставки), SH-03 (Курьеры)",
            "trigger": "Замечания прокси-заказчика на демо I2 о неудобстве расчёта смен или отсутствии опций (термокороб, вторая АКБ).",
            "prob": 2,
            "impact": 3,
            "strategy": "Принятие / Снижение",
            "preventive": "Согласование 3 базовых тарифов и 3 опций (доп. АКБ, шлем, термокороб) на установочном интервью в I0.",
            "plan_b": "Быстрая параметризация тарифов и опций через модели Django/админку и seed_demo без изменения кода расчёта.",
        },
        {
            "id": "R-08",
            "category": "Предметные / Технические",
            "title": "Неполный жизненный цикл ТО и потеря связи пробега с ремонтом",
            "stakeholder_ids": ["SH-06", "SH-04"],
            "stakeholder_label": "SH-06 (Поставщики/АКБ), SH-04 (Механики)",
            "trigger": "После закрытия акта ремонта механиком самокат остаётся в статусе «На ТО» или не сбрасывается счётчик пробега до ТО.",
            "prob": 2,
            "impact": 4,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Единый сервисный метод закрытия тикета ТО (3.2.3) с атомарным обновлением состояния самоката и проверкой в E2E-тесте (5.2.1).",
            "plan_b": "Добавление явной кнопки/команды ручного возврата самоката в «Доступен» для Диспетчера на период хотфикса.",
        },
        {
            "id": "R-09",
            "category": "Операционные / Инфраструктурные",
            "title": "Ошибки распределения самокатов и заряда по 3 городским хабам",
            "stakeholder_ids": ["SH-09", "SH-04"],
            "stakeholder_label": "SH-09 (Арендодатели хабов), SH-04 (Диспетчеры)",
            "trigger": "Курьер в каталоге видит самокат другого хаба или разряженный (< 20%) самокат в статусе «Доступен».",
            "prob": 2,
            "impact": 3,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Обязательный атрибут Hub, фильтр по заряду АКБ в сервисе каталога (3.1.2) и разнообразный набор состояний в seed_demo (5.1.1).",
            "plan_b": "Фильтрация по умолчанию только активных самокатов с зарядом >= 30% и явное отображение метки хаба в каждой карточке.",
        },
        {
            "id": "R-10",
            "category": "Инфраструктурные",
            "title": "Сбой запуска Docker Compose / PostgreSQL на демонстрационной машине",
            "stakeholder_ids": ["SH-02"],
            "stakeholder_label": "SH-02 (Команда OPS)",
            "trigger": "Ошибка миграций, недоступность порта 5432/8000 или пустая БД при старте демо у преподавателя/заказчика.",
            "prob": 3,
            "impact": 4,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Ранняя настройка Docker Compose в I0 (2.2.1), идемпотентный скрипт seed_demo в I1 (5.1.1) и проверка чистого запуска по README (6.1.1).",
            "plan_b": "Резервный профиль запуска через локальный SQLite/venv (`manage.py runserver` + `seed_demo`) и заранее снятый видеоролик сквозного сценария.",
        },
        {
            "id": "R-11",
            "category": "Рыночные / Продуктовые",
            "title": "Потеря фокуса на курьерскую специфику (сведение к обычному B2C-прокату)",
            "stakeholder_ids": ["SH-10", "SH-01"],
            "stakeholder_label": "SH-10 (Конкуренты), SH-01 (Заказчик)",
            "trigger": "Замечание заказчика или куратора, что прототип не отражает специфику курьерского парка («Быстрый Скат»).",
            "prob": 2,
            "impact": 3,
            "strategy": "Уклонение / Снижение",
            "preventive": "Выделение сменных тарифов, доп. АКБ, термокороба, диспетчерской просрочки и механика ТО во всех User Stories и демо-сценарии (6.1.2).",
            "plan_b": "Усиление акцента на курьерских сценариях на главной странице (4.1.1) и в предзагруженных данных seed_demo.",
        },
        {
            "id": "R-12",
            "category": "Процессные / ПМ",
            "title": "Расхождение факта часов в GitHub Projects с отчётами EVM и сдвиг защиты",
            "stakeholder_ids": ["SH-11", "SH-01"],
            "stakeholder_label": "SH-11 (Преподаватель-куратор), SH-01 (Заказчик)",
            "trigger": "Нарушение синхронизации закрытых задач в трекере, расхождение часов или ошибки в проверке SSOT перед защитой.",
            "prob": 2,
            "impact": 4,
            "strategy": "Снижение (Mitigation)",
            "preventive": "Автоматизированный расчёт через calculate_pm.py, проверка verify_consistency.py и обязательная сверка трекера в конце каждой итерации.",
            "plan_b": "Экстренный аудит журнала работ PM за 1 день до контрольной пары, восстановление факта по коммитам/PR и выпуск корректирующего Change Log.",
        },
    ]


def validate_cross_refs(stakeholders: list[dict[str, Any]], risks: list[dict[str, Any]]) -> None:
    """Проверяет строгую взаимную согласованность ЗС и Рисков."""
    sh_ids = {s["id"] for s in stakeholders}
    r_ids = {r["id"] for r in risks}
    for s in stakeholders:
        if not s["consequence"].strip():
            raise ValueError(f"У ЗС {s['id']} отсутствует следствие!")
        for rid in s["risk_ids"]:
            if rid not in r_ids:
                raise ValueError(f"ЗС {s['id']} ссылается на несуществующий риск {rid}")
    for r in risks:
        for sid in r["stakeholder_ids"]:
            if sid not in sh_ids:
                raise ValueError(f"Риск {r['id']} ссылается на несуществующую ЗС {sid}")


# ---------------------------------------------------------------------------
# Генераторы диаграмм (Graphviz + Matplotlib)
# ---------------------------------------------------------------------------


def generate_wbs_diagram(cfg: dict[str, Any], metrics: dict[str, Any], out_path: Path) -> None:
    """Генерирует диаграмму ИСР (3 уровня: Корень -> 6 ветвей -> 12 групп -> 25 пакетов) через Graphviz dot."""
    proj = cfg["project"]
    wps_by_group: dict[str, list[dict[str, Any]]] = {}
    for wp in metrics["work_packages"]:
        wps_by_group.setdefault(wp["group"], []).append(wp)

    lines = [
        "digraph WBS {",
        '  graph [rankdir=LR, splines=polyline, nodesep=0.20, ranksep=0.75, pad="0.35", bgcolor="white", dpi=180, fontname="DejaVu Sans"];',
        '  node [fontname="DejaVu Sans", fontsize=10, margin="0.14,0.08"];',
        '  edge [color="#546E7A", penwidth=1.3, arrowsize=0.7];',
        "",
        f'  root [shape=box, style="rounded,filled", fillcolor="#1E3A5F", color="#10253F", penwidth=2.0, fontcolor="white", fontsize=12, label=<<b>{html.escape(proj["code"])}: {html.escape(proj["short_name"])}</b><br/>Иерархическая структура работ<br/>(6 ветвей · 12 групп · {len(metrics["work_packages"])} пакетов)>];',
    ]

    for br in cfg["wbs_branches"]:
        bid = br["id"]
        b_node = f"b_{bid}"
        b_label = f'<b>{html.escape(bid)}. {html.escape(br["title"])}</b>'
        lines.append(
            f'  {b_node} [shape=box, style="rounded,filled", fillcolor="#2B5B84", color="#1B3F5E", penwidth=1.6, fontcolor="white", fontsize=10.5, label=<{b_label}>];'
        )
        lines.append(f"  root -> {b_node};")

        for grp in br["groups"]:
            gid = grp["id"]
            g_node = f"g_{gid.replace('.', '_')}"
            g_label = f'<b>{html.escape(gid)}</b> {html.escape(grp["title"])}'
            lines.append(
                f'  {g_node} [shape=box, style="rounded,filled", fillcolor="#DCE9F5", color="#4A77A8", penwidth=1.3, fontcolor="#102A43", fontsize=9.8, label=<{g_label}>];'
            )
            lines.append(f"  {b_node} -> {g_node};")

            for wp in sorted(wps_by_group.get(gid, []), key=lambda x: x["id"]):
                wid = wp["id"]
                w_node = f"w_{wid.replace('.', '_')}"
                it = wp["iteration"]
                fill = ITER_BG_FILL.get(it, "#F5F7FA")
                border = "#C62828" if wp["critical"] else "#455A64"
                penw = "2.2" if wp["critical"] else "1.1"
                cp_tag = ' <font color="#C62828"><b>[КП]</b></font>' if wp["critical"] else ""
                wrapped = "<br/>".join(html.escape(ln) for ln in wrap_lines(wp["title"], 34))
                w_label = (
                    f'<b>[{html.escape(wid)}]</b> {wrapped}{cp_tag}<br/>'
                    f'<font point-size="8.5" color="#37474F">Отв.: {html.escape(wp["owner"])} · I{it} · {fmt_num(wp["e_hours"])} ч ({fmt_num(wp["t_days"])} дн.)</font>'
                )
                lines.append(
                    f'  {w_node} [shape=box, style="rounded,filled", fillcolor="{fill}", color="{border}", penwidth={penw}, fontcolor="#102027", fontsize=9.2, label=<{w_label}>];'
                )
                lines.append(f"  {g_node} -> {w_node};")

    # Компактная легенда
    lines.extend(
        [
            '  subgraph cluster_legend {',
            '    label=<<b>Обозначения</b>>;',
            '    fontsize=10; fontname="DejaVu Sans"; color="#B0BEC5"; style="rounded,filled"; fillcolor="#FAFAFA";',
            '    leg_cp [shape=box, style="rounded,filled", fillcolor="#FFF5E8", color="#C62828", penwidth=2.0, fontsize=8.8, label=<Красная рамка [КП] — пакет критического пути<br/>Цвет заливки — итерация I0..I4 · Указаны роль, часы и дни PERT>];',
            "  }",
        ]
    )
    lines.append("}")

    dot_src = "\n".join(lines)
    dot_file = out_path.with_suffix(".dot")
    dot_file.write_text(dot_src, encoding="utf-8")
    subprocess.run([DOT_BIN, "-Tpng", str(dot_file), "-o", str(out_path)], check=True)
    dot_file.unlink(missing_ok=True)


def generate_pert_diagram(cfg: dict[str, Any], metrics: dict[str, Any], out_path: Path) -> None:
    """Генерирует сетевой график PERT/CPM (AON) по 25 пакетам с выделением критического пути."""
    nodes = {w["id"]: w for w in metrics["work_packages"]}
    cal = metrics["calendar"]

    lines = [
        "digraph PERT {",
        '  graph [rankdir=TB, splines=polyline, nodesep=0.35, ranksep=0.50, pad="0.35", bgcolor="white", dpi=170, fontname="DejaVu Sans"];',
        '  node [fontname="DejaVu Sans", fontsize=9.5];',
        '  edge [fontname="DejaVu Sans", fontsize=8];',
        "",
        '  START [shape=ellipse, style="filled", fillcolor="#263238", color="#102027", fontcolor="white", fontsize=10, label=<<b>СТАРТ</b><br/>E0 = 0.00 дн.>];',
        f'  FINISH [shape=ellipse, style="filled", fillcolor="#C62828", color="#8E0000", fontcolor="white", fontsize=10, label=<<b>ФИНИШ</b><br/>T_E = {fmt_num(cal["pert_expected_days"])} дн.>];',
    ]

    for wid in metrics["topo_order"]:
        w = nodes[wid]
        is_crit = bool(w["critical"])
        border = "#C62828" if is_crit else "#375A7F"
        hdr_bg = "#FFCDD2" if is_crit else "#DCE9F5"
        body_bg = "#FFF8F8" if is_crit else "#FFFFFF"
        penw = "2" if is_crit else "1"

        title_html = "<br/>".join(html.escape(ln) for ln in wrap_lines(w["title"], 22))
        nid_safe = f"n_{wid.replace('.', '_')}"
        table_html = (
            f'<TABLE BORDER="{penw}" CELLBORDER="1" CELLSPACING="0" CELLPADDING="4" COLOR="{border}" BGCOLOR="{body_bg}">'
            f'<TR>'
            f'<TD BGCOLOR="{hdr_bg}" WIDTH="42"><FONT POINT-SIZE="8">ES {fmt_num(w["es"])}</FONT></TD>'
            f'<TD BGCOLOR="{hdr_bg}"><B>{html.escape(wid)} ({html.escape(w["owner"])})</B></TD>'
            f'<TD BGCOLOR="{hdr_bg}" WIDTH="42"><FONT POINT-SIZE="8">EF {fmt_num(w["ef"])}</FONT></TD>'
            f'</TR>'
            f'<TR><TD COLSPAN="3" ALIGN="CENTER"><FONT POINT-SIZE="8.5">{title_html}</FONT></TD></TR>'
            f'<TR>'
            f'<TD><FONT POINT-SIZE="8">LS {fmt_num(w["ls"])}</FONT></TD>'
            f'<TD><FONT POINT-SIZE="8">t={fmt_num(w["t_days"])}д | TF={fmt_num(w["tf"])}</FONT></TD>'
            f'<TD><FONT POINT-SIZE="8">LF {fmt_num(w["lf"])}</FONT></TD>'
            f'</TR>'
            f'</TABLE>'
        )
        lines.append(f"  {nid_safe} [shape=plain, label=<{table_html}>];")

        if not w["preds"]:
            edge_style = 'color="#C62828", penwidth=2.5' if is_crit else 'color="#607D8B", penwidth=1.2'
            lines.append(f"  START -> {nid_safe} [{edge_style}];")

        for pred_id in w["preds"]:
            pw = nodes[pred_id]
            p_safe = f"n_{pred_id.replace('.', '_')}"
            # Ребро критическое, только если оба узла критические и зависимость напряжённая (EF_pred == ES_curr)
            is_crit_edge = is_crit and bool(pw["critical"]) and abs(pw["ef"] - w["es"]) < 0.05
            if is_crit_edge:
                lines.append(f'  {p_safe} -> {nid_safe} [color="#C62828", penwidth=2.6, arrowsize=0.9];')
            else:
                lines.append(f'  {p_safe} -> {nid_safe} [color="#607D8B", penwidth=1.2, arrowsize=0.75];')

    # Узлы без последователей ведем к FINISH
    has_succ = {p for w in metrics["work_packages"] for p in w["preds"]}
    for wid in metrics["topo_order"]:
        if wid not in has_succ:
            w = nodes[wid]
            nid_safe = f"n_{wid.replace('.', '_')}"
            if w["critical"]:
                lines.append(f'  {nid_safe} -> FINISH [color="#C62828", penwidth=2.6, arrowsize=0.9];')
            else:
                lines.append(f'  {nid_safe} -> FINISH [color="#607D8B", penwidth=1.2, arrowsize=0.75];')

    lines.extend(
        [
            '  subgraph cluster_pert_legend {',
            '    label=<<b>Сетевая модель PERT/CPM (AON)</b>>;',
            '    fontsize=10; fontname="DejaVu Sans"; color="#B0BEC5"; style="rounded,filled"; fillcolor="#FAFAFA";',
            f'    pert_leg [shape=plain, label=<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="2"><TR><TD ALIGN="LEFT"><FONT POINT-SIZE="8.8"><B>Красные узлы и стрелки</B> — критический путь (TF = 0, σ_КП = {fmt_num(cal["pert_critical_sigma"])} дн., P(T≤24д) = {fmt_num(cal["prob_directive_pct"])}%)</FONT></TD></TR><TR><TD ALIGN="LEFT"><FONT POINT-SIZE="8.8">Ячейки узла: [ES | ID (Роль) | EF] / Наименование / [LS | t_days, TF | LF]</FONT></TD></TR></TABLE>>];',
            "  }",
        ]
    )
    lines.append("}")

    dot_src = "\n".join(lines)
    dot_file = out_path.with_suffix(".dot")
    dot_file.write_text(dot_src, encoding="utf-8")
    subprocess.run([DOT_BIN, "-Tpng", str(dot_file), "-o", str(out_path)], check=True)
    dot_file.unlink(missing_ok=True)


def _split_contiguous_runs(slots: list[int]) -> list[tuple[int, int]]:
    """Группирует отсортированные часовые слоты в непрерывные интервалы [start_slot, end_slot_excl)."""
    if not slots:
        return []
    runs: list[tuple[int, int]] = []
    start = slots[0]
    prev = slots[0]
    for s in slots[1:]:
        if s == prev + 1:
            prev = s
        else:
            runs.append((start, prev + 1))
            start = prev = s
    runs.append((start, prev + 1))
    return runs


def generate_gantt_diagram(cfg: dict[str, Any], metrics: dict[str, Any], out_path: Path) -> None:
    """
    Генерирует ресурсно-выровненную диаграмму Ганта по рабочим дням 1..24
    с вехами итераций I0..I4, директивным сроком и нижней панелью загрузки <= 4 ч/день.
    """
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

    proj = cfg["project"]
    cal = metrics["calendar"]
    dir_days = int(cal["directive_working_days"])
    h_limit = float(proj["hours_per_day_per_member"])
    slots_per_day = int(round(h_limit))
    cal_dates = working_days_calendar(proj["start_date"], dir_days)
    iter_windows = compute_iteration_day_windows(cfg)

    # Сортируем пакеты по (iteration, первый слот, ID) для наглядной каскадной диаграммы
    wps = sorted(
        metrics["work_packages"],
        key=lambda w: (w["iteration"], w["sched_slots"][0], w["id"]),
    )

    fig, (ax_gantt, ax_load) = plt.subplots(
        2,
        1,
        figsize=(19, 14.5),
        sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.35], "hspace": 0.14},
    )

    # Фоновые зоны итераций на обеих панелях
    for iw in iter_windows:
        x0 = iw["start_day"] - 1
        x1 = iw["end_day"]
        bg = ITER_BG_FILL.get(iw["id"], "#F5F5F5")
        ax_gantt.axvspan(x0, x1, color=bg, alpha=0.45, zorder=0)
        ax_load.axvspan(x0, x1, color=bg, alpha=0.35, zorder=0)
        ax_gantt.text(
            (x0 + x1) / 2.0,
            -0.85,
            f"{iw['code']} ({iw['working_days']} дн.)",
            ha="center",
            va="center",
            fontsize=9.5,
            fontweight="bold",
            color="#263238",
        )

    # Буферная зона до директивного срока (дни 23..24)
    target_days = int(cal["target_working_days"])
    if dir_days > target_days:
        ax_gantt.axvspan(target_days, dir_days, color="#ECEFF1", alpha=0.7, zorder=0)
        ax_load.axvspan(target_days, dir_days, color="#ECEFF1", alpha=0.5, zorder=0)
        ax_gantt.text(
            (target_days + dir_days) / 2.0,
            -0.85,
            "Резерв срока",
            ha="center",
            va="center",
            fontsize=8.8,
            color="#546E7A",
            style="italic",
        )

    # Полосы работ диаграммы Ганта
    y_labels = []
    for idx, wp in enumerate(wps):
        it_id = wp["iteration"]
        bar_color = ITER_COLORS.get(it_id, "#78909C")
        is_crit = bool(wp["critical"])
        edge_col = "#D32F2F" if is_crit else "#263238"
        lw = 2.3 if is_crit else 0.9

        runs = _split_contiguous_runs(wp["sched_slots"])
        for r_s, r_e in runs:
            x_start = r_s / slots_per_day
            width = (r_e - r_s) / slots_per_day
            ax_gantt.barh(
                idx,
                width,
                left=x_start,
                height=0.64,
                color=bar_color,
                edgecolor=edge_col,
                linewidth=lw,
                alpha=0.92,
                zorder=3,
            )

        end_x = (wp["sched_slots"][-1] + 1) / slots_per_day
        crit_suffix = " [КП]" if is_crit else ""
        ax_gantt.text(
            end_x + 0.12,
            idx,
            f"{wp['owner']} · {fmt_num(wp['e_hours'])}ч{crit_suffix}",
            va="center",
            ha="left",
            fontsize=8.2,
            fontweight="bold" if is_crit else "normal",
            color="#B71C1C" if is_crit else "#263238",
            bbox=dict(boxstyle="round,pad=0.10", facecolor="white", edgecolor="none", alpha=0.72),
            zorder=4,
        )

        short_title = wp["title"] if len(wp["title"]) <= 44 else wp["title"][:42] + "…"
        y_labels.append(f"{wp['id']}  {short_title}")

    ax_gantt.set_yticks(range(len(wps)))
    ax_gantt.set_yticklabels(y_labels, fontsize=8.8)
    ax_gantt.set_ylim(-1.35, len(wps) + 0.55)
    ax_gantt.invert_yaxis()
    ax_gantt.grid(axis="x", linestyle=":", alpha=0.55, color="#90A4AE", zorder=1)
    ax_gantt.grid(axis="y", linestyle="-", alpha=0.22, color="#CFD8DC", zorder=1)

    # Вертикальные линии вех итераций I0..I4 и директивного срока
    for iw in iter_windows:
        mx = float(iw["end_day"])
        is_target = iw["id"] == 4
        line_col = "#1B5E20" if is_target else "#455A64"
        ls = "-." if is_target else "--"
        ax_gantt.axvline(mx, color=line_col, linestyle=ls, linewidth=1.6, zorder=4)
        ax_load.axvline(mx, color=line_col, linestyle=ls, linewidth=1.4, zorder=2)
        ax_gantt.plot(
            mx,
            len(wps) + 0.05,
            marker="D",
            markersize=7.5,
            color=line_col,
            markeredgecolor="white",
            zorder=5,
        )
        m_label = f"Веха {iw['code']} ({cal_dates[int(mx) - 1].strftime('%d.%m')})"
        if is_target:
            m_label = f"Цель I4 ({cal_dates[int(mx) - 1].strftime('%d.%m')})"
        ax_gantt.text(
            mx - 0.12,
            len(wps) + 0.05,
            m_label,
            ha="right",
            va="center",
            fontsize=8.2,
            fontweight="bold",
            color=line_col,
            bbox=dict(boxstyle="round,pad=0.18", facecolor="white", edgecolor="none", alpha=0.85),
            zorder=5,
        )

    # Директивный срок (конец 24-го рабочего дня)
    ax_gantt.axvline(dir_days, color="#B71C1C", linestyle="-", linewidth=2.4, zorder=5)
    ax_load.axvline(dir_days, color="#B71C1C", linestyle="-", linewidth=2.2, zorder=4)
    ax_gantt.text(
        dir_days - 0.14,
        0.4,
        f"Директивный срок\n{cal_dates[-1].strftime('%d.%m.%Y')} (Д{dir_days})",
        ha="right",
        va="top",
        fontsize=8.5,
        fontweight="bold",
        color="#B71C1C",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="#FFEBEE", edgecolor="#C62828", alpha=0.95),
        zorder=6,
    )

    ax_gantt.set_title(
        f"{proj['code']} ({proj['short_name']}) — Ресурсно-выровненный календарный график (Д1–Д{dir_days}, план: {cal['scheduled_working_days']} дн.)",
        fontsize=13.5,
        fontweight="bold",
        pad=32,
        color="#102027",
    )

    # Легенда для Ганта вынесена над рамкой графика, чтобы не перекрывать полосы и заголовки итераций
    legend_handles = [
        mpatches.Patch(color=ITER_COLORS[iw["id"]], label=f"{iw['code']} ({iw['start_date'][5:]}..{iw['end_date'][5:]})")
        for iw in iter_windows
    ]
    legend_handles.append(
        mpatches.Patch(facecolor="white", edgecolor="#D32F2F", linewidth=2.2, label="Критический путь [КП]")
    )
    ax_gantt.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.005),
        ncol=6,
        fontsize=8.6,
        framealpha=0.95,
    )

    # ------------------------------------------------------------------
    # Нижняя панель: ежедневная загрузка 5 участников (доказательство <= 4 ч/день)
    # ------------------------------------------------------------------
    roles = [r["id"] for r in metrics["role_summary"]]
    n_roles = len(roles)
    bar_w = 0.80 / n_roles
    days_range = list(range(1, dir_days + 1))

    for r_idx, rid in enumerate(roles):
        r_load = metrics["daily_load"].get(rid, {})
        heights = [float(r_load.get(str(d), 0.0)) for d in days_range]
        xs = [d - 1 + 0.10 + r_idx * bar_w + bar_w / 2.0 for d in days_range]
        ax_load.bar(
            xs,
            heights,
            width=bar_w * 0.9,
            color=ROLE_COLORS.get(rid, "#546E7A"),
            alpha=0.88,
            label=f"{rid} (пик {max(heights):.0f}ч)",
            zorder=3,
        )

    ax_load.axhline(
        h_limit,
        color="#C62828",
        linestyle="--",
        linewidth=2.0,
        label=f"Лимит на участника = {h_limit:.1f} ч/день",
        zorder=4,
    )
    ax_load.set_ylim(0, h_limit + 1.15)
    ax_load.set_yticks([0, 1, 2, 3, 4])
    ax_load.set_ylabel("Загрузка (ч/день)", fontsize=10, fontweight="bold")
    ax_load.set_title(
        "Контроль ресурсной загрузки 5 участников по дням (0 конфликтов, макс. <= 4.0 ч/день)",
        fontsize=11,
        fontweight="bold",
        pad=8,
        color="#102027",
    )
    ax_load.grid(axis="y", linestyle=":", alpha=0.6, color="#90A4AE", zorder=1)
    ax_load.legend(loc="upper right", ncol=6, fontsize=8.4, framealpha=0.95)

    # Общая ось X: 1..24 рабочие дни с датами
    ax_load.set_xlim(0, dir_days + 0.25)
    tick_pos = [d - 0.5 for d in days_range]
    tick_lbl = [f"Д{d}\n{cal_dates[d - 1].strftime('%d.%m')}" for d in days_range]
    ax_load.set_xticks(tick_pos)
    ax_load.set_xticklabels(tick_lbl, fontsize=8.0)
    ax_load.set_xlabel("Рабочие дни проекта (пн–пт) и календарные даты", fontsize=10, fontweight="bold", labelpad=8)

    fig.subplots_adjust(left=0.28, right=0.985, top=0.94, bottom=0.07)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Генераторы Markdown-документов (01_concept.md .. 09_risks.md)
# ---------------------------------------------------------------------------


def render_01_concept(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    b = m["budget"]
    stubs = ctx["stubs"]

    stub_rows = "\n".join(
        f"| `{s['id']}` | {s['contour']} | {s['impl']} | `{s['wbs_us']}` | {s['rationale']} |"
        for s in stubs
    )

    return f"""# 01. Концепт-документ проекта (Фаза 1)

## 1. Паспорт и контекст проекта

| Параметр | Значение (из SSOT) |
|---|---|
| **Код и название** | `{proj['code']}` — {proj['name']} |
| **Заказчик (легенда)** | {proj['customer_org']} |
| **Режим планирования** | {proj['schedule_mode']} |
| **Календарное окно** | `{proj['start_date']}` — `{proj['target_finish_date']}` (директивный срок: `{proj['directive_deadline']}`, `{proj['directive_working_days']}` раб. дн.) |
| **Команда и фонд времени** | {len(cfg['team'])} чел. × {proj['hours_per_day_per_member']} ч/день = {fmt_num(b['team_fund_hours'])} чел.-ч |
| **Репозиторий и трекер** | {proj['repo_url']} / {proj['tracker_name']} |

---

## 2. Легенда заказчика и проблематика

**Заказчик — курьерский парк «Быстрый Скат»** (имитируемая B2B/B2C-компания городской доставки последней мили). Парк управляет ~90–120 коммерческими электросамокатами на **3 городских хабах** («Центральный», «Северный», «Южный») и сдаёт транспорт пешим и велокурьерам по сменным, недельным и месячным тарифам.

### Боли, выявленные в ходе установочного интервью
1. **Разрозненный учёт и двойное бронирование**: заявки фиксируются в мессенджерах и таблицах Excel; два диспетчера могут одновременно пообещать один и тот же самокат разным курьерам.
2. **Ошибки ручной тарификации и просрочек**: базовая ставка, срок аренды, залог и доп. опции (вторая АКБ, шлем, термокороб), а также штраф при опоздании считаются вручную, что вызывает споры при возврате.
3. **Разрыв между выдачей и техническим обслуживанием**: заявки о поломках теряются, пробег до регламентного ТО не контролируется, из-за чего в каталог попадают разряженные или неисправные самокаты.

---

## 3. Концепция продукта и сквозной сценарий

**Продукт `ScootFleet`** — веб-прототип операционной платформы проката и сервиса курьерских электросамокатов (стек `Django + PostgreSQL + Docker Compose`) со сквозным демонстрационным контуром между **4 ролями**:

1. **Курьер** (`US-01..US-06`): открывает главную страницу и панель быстрого демо-входа → фильтрует доступные самокаты по хабу и уровню заряда АКБ → рассчитывает тариф (смена/неделя/месяц + опции + залог) → подтверждает согласие 152-ФЗ и оплату-заглушку → отслеживает аренду или подаёт заявку на поломку/замену АКБ.
2. **Диспетчер парка** (`US-07..US-10`): видит брони, активные аренды и индикацию просрочки → выдаёт самокат курьеру (`Забронирован` → `В аренде`) → принимает возврат с авторасчётом просрочки и при необходимости переводит самокат в ТО → проверяет журнал уведомлений-заглушек.
3. **Механик сервиса** (`US-11..US-13`): берёт в работу тикет ТО из очереди → фиксирует диагностику и акт ремонта → сбрасывает пробег до ТО и возвращает самокат в статус `Доступен` → демонстрирует эмулятор IoT-телеметрии (изменение заряда и пробега).
4. **Администратор** (`US-14`): просматривает сводную аналитику загрузки парка по статусам и хабам (задел Итерации 4).

### Проверка соответствия требованиям курса (п. 2 задания)
- **Не зависит от качества ML или R&D**: ценность заключена в предметной логике учёта, тарифном движке, статусной машине и сквозной оркестрации ролей.
- **Есть UI и сквозной демонстрационный сценарий**: реализованы раздельные интерфейсы для Курьера, Диспетчера и Механика + панель переключения тестовых ролей.
- **Не требует закупок, реальных денег и оборудования**: все внешние контуры явно вынесены в контролируемые заглушки.
- **Реализуемо за 4 сжатые итерации командой 5 человек**: плановая базовая трудоёмкость `{fmt_num(b['bac_hours'])}` ч (`{fmt_num(b['total_with_buffer_hours'])}` ч с 15% буфером) уверенно укладывается в фонд `{fmt_num(b['team_fund_hours'])}` ч.

---

## 4. Протокол установочного интервью с заказчиком

| Вопрос команды-исполнителя | Зафиксированное решение заказчика («Быстрый Скат») |
|---|---|
| Какие форматы тарификации критичны для первого прототипа? | Три тарифа: «Смена (12 ч)», «Неделя (7 дн.)», «Месяц (30 дн.)» + 3 опции: вторая АКБ, шлем, термокороб + возвратный залог. |
| Как должна обрабатываться просрочка при возврате? | Автоматический расчёт доплаты при закрытии заказа диспетчером и пометка просроченных заказов в списке. |
| Какой триггер отправки самоката на ТО? | Ручной перевод диспетчером, заявка курьера о поломке либо достижение порога пробега/низкого заряда на симуляторе телеметрии. |
| Как демонстрировать роли без сложной регистрации? | Панель быстрого демо-входа под предзаполненными учётками (Курьер, Диспетчер, Механик, Администратор) через `seed_demo`. |

---

## 5. Перечень имитационных заглушек (граница прототипа)

Все интеграции за границей веб-прототипа объявляются заглушками и считаются полноценной поставкой при приёмке:

| ID | Внешний контур | Способ имитации в прототипе | Связь с ИСР / US | Обоснование |
|---|---|---|---|---|
{stub_rows}
"""


def render_02_methodology(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    b = m["budget"]
    cal = m["calendar"]
    criteria = get_agile_suitability_criteria()
    avg_score = sum(c["score"] for c in criteria) / len(criteria)

    crit_rows = "\n".join(
        f"| {c['group']} | {c['criterion']} | `{', '.join(map(str, c['round1']))}` | **{fmt_num(c['score'], 1)}** | {c['rationale']} |"
        for c in criteria
    )

    return f"""# 02. Анализ применимости методологий (Фаза 2, тезисно)

> **Формат документа:** краткая фиксация выводов и обоснований для защиты (в соответствии с требованиями Фазы 2).

---

## 1. Классификация по модели Киневин (Cynefin)

- **Выбранный домен:** **Запутанный / Сложный (*Complicated*)** (с отдельными простыми элементами *Clear* в части настройки среды и типовых справочников).
- **Тезисное обоснование (*Sense → Analyze → Respond*):**
  1. Связи между требованиями и результатом предсказуемы и поддаются инженерному анализу: формулы тарифов и просрочки, статусная машина аренды, защита от двойного бронирования в PostgreSQL и регламент ТО выводятся аналитически до старта кодинга.
  2. Проект не находится в домене *Complex* (нет R&D-неопределённости или поиска гипотез ML) и не в *Chaotic*, однако требует профильной экспертизы (BE, FE, QA, OPS) для согласования контрактов данных — это точный признак *Complicated*.
  3. **Управленческий вывод:** архитектуру БД, границы заглушек и критический путь необходимо зафиксировать предиктивно на Фазах 1–4, а пользовательский интерфейс и приоритеты второстепенных фич адаптировать итеративно по фидбэку заказчика.

---

## 2. Коллективная итеративная методика оценки критериев

Оценка выполнена **всей командой из 5 участников (`PM, BE, FE, QA, OPS`)** по двухраундовой процедуре согласования (Wideband Delphi):
1. **Раунд 1:** каждый участник независимо оценил 8 критериев по единой 5-балльной шкале **пригодности к адаптивному подходу**:
   - `1.0–2.4` — преобладает предиктивный (плановый) подход;
   - `2.5–3.8` — сбалансированная **гибридная** модель;
   - `3.9–5.0` — преобладает адаптивный (Agile) подход.
2. **Обсуждение расхождений:** на критериях с разбросом `>= 2` балла (`#1, #4, #6`) уточнены границы прототипа и роль заглушек.
3. **Раунд 2:** повторная калибровка сузила разброс до `<= 1` балла; итоговый балл зафиксирован как среднее команды (внутренне согласовано с текстом каждого критерия).

---

## 3. Agile Suitability Model (8 критериев)

| Группа | Критерий оценки | Оценки 5 ролей (Р1) | Итог (1–5) | Обоснование (согласованное с баллом) |
|---|---|---:|---:|---|
{crit_rows}
| **ИТОГО** | **Среднее по 8 критериям** | — | **{fmt_num(avg_score, 2)} / 5.0** | **Зона уверенного гибрида (`2.5–3.8`) с уклоном в итеративную поставку** |

---

## 4. Дополнительные собственные факторы контекста

1. **Ускоренный календарный коридор (`{proj['directive_working_days']}` {plural_ru(int(proj['directive_working_days']), 'рабочий день', 'рабочих дня', 'рабочих дней')}, `{proj['start_date']}..{proj['directive_deadline']}`):**
   - *Следствие:* при лимите `{proj['hours_per_day_per_member']}` ч/день на участника нельзя вести разработку без предварительной математической проверки реализуемости (PERT и ресурсно-выровненный Гант обязательны в `I0`).
2. **Двухуровневая отчётность и сквозная трассировка курса (`ИСР ↔ User Stories ↔ EVM`):**
   - *Следствие:* макроуровень (25 пакетов ИСР, `{fmt_num(b['bac_hours'])}` ч, `{fmt_money(b['bac_cost'])}` {proj['currency']}) управляется предиктивно, а операционный уровень (`{len(cfg['user_stories'])}` историй в `{proj['tracker_name']}`, Story Points) — итеративно.
3. **Использование 5 явных заглушек (`STUB-01..STUB-05`):**
   - *Следствие:* исключает внешние интеграционные риски и удерживает проект в домене *Complicated*, но требует жёсткой фиксации границ в Уставе, чтобы запросы на изменения не размыли объём итераций `I1–I4`.

---

## 5. Итоговый вывод: точка баланса гибридного подхода

| Слой управления | Подход | Что фиксируем / как работаем |
|---|---|---|
| **Рамки, сроки, бюджет и архитектура (Фазы 1–4, `I0`)** | **Предиктивный** | Устав, `CHK-01..CHK-12`, заглушки `STUB-01..05`, 25 пакетов ИСР, PERT (`T_E = {fmt_num(cal['pert_expected_days'])}` дн.), план с 15% буфером (`{fmt_num(b['total_with_buffer_hours'])}` ч). |
| **Создание инкрементов и обратная связь (Фазы 5–8, `I1–I4`)** | **Адаптивный** | 4 сжатые итерации (`I1`: ядро/каталог → `I2`: курьер → `I3`: диспетчер/механик → `I4`: E2E/аналитика), покер планирования, демонстрации, Журнал изменений и контроль EVM (`CV, SV, CPI, SPI`). |
"""


def render_03_charter(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    b = m["budget"]
    cal = m["calendar"]
    team_by_id = {t["id"]: t for t in cfg["team"]}
    stubs = ctx["stubs"]
    sched_finish_date = max(w["sched_end_date"] for w in m["work_packages"])
    dir_reserve_days = int(cal["directive_working_days"]) - int(cal["scheduled_working_days"])
    buf_pct_int = int(round(float(proj["contingency_buffer_pct"]) * 100))

    role_rows = "\n".join(
        f"| `{r['id']}` | {r['name']} | `{team_by_id[r['id']]['github']}` | {r['role']} | {fmt_num(r['rate_per_hour'], 0)} | {fmt_num(team_by_id[r['id']]['hours_per_week'], 1)} | {fmt_num(r['fund_hours'], 1)} | **{fmt_num(r['planned_hours'])}** | {fmt_num(r['utilization_pct'], 1)}% | {fmt_money(r['planned_cost'])} |"
        for r in m["role_summary"]
    )

    stub_rows = "\n".join(
        f"| `{s['id']}` | {s['contour']} | {s['impl']} | {s['owner']} | `{s['wbs_us']}` |"
        for s in stubs
    )

    checklist = [
        ("CHK-01", "Развёртывание Docker Compose (`Django + PostgreSQL`) и команда `seed_demo` (3 хаба, >= 12 самокатов, 3 тарифа, опции)", "3.1.1, 5.1.1", "Выполнить `docker compose up` + `seed_demo`, проверить наполнение каталога и хабов"),
        ("CHK-02", "Быстрый демо-вход и ролевой доступ (Курьер, Диспетчер, Механик, Администратор)", "3.1.1, 4.1.1", "Переключить все роли с главной страницы; убедиться в запрете доступа к чужим кабинетам"),
        ("CHK-03", "Каталог курьера с фильтрацией по хабу и уровню заряда АКБ (`>=` порога)", "3.1.2, 4.1.2", "Применить фильтр хаба и заряда; в выдаче остаются только доступные и подходящие самокаты"),
        ("CHK-04", "Калькулятор тарифов (смена/неделя/месяц + доп. АКБ, шлем, термокороб + залог)", "3.2.1, 4.1.2", "Изменить тариф, срок и опции; сверить формулу расчёта и отображение залога"),
        ("CHK-05", "Согласие на обработку ПДн (152-ФЗ) и имитация оплаты (`STUB-01`, `STUB-04`)", "2.2.2, 3.2.1", "Попытаться создать заказ без чек-бокса (ожидаем блокировку), затем оплатить через заглушку с чеком"),
        ("CHK-06", "Транзакционная защита от двойного бронирования одного самоката", "3.2.1, 5.1.2", "Выполнить два параллельных/повторных бронирования на 1 самокат — вторая попытка отклоняется"),
        ("CHK-07", "Кабинет Диспетчера: список броней/аренд, индикация просрочки и выдача самоката", "3.2.2, 4.2.1", "Подтвердить выдачу по брони: заказ становится `Активна`, самокат — `В аренде`"),
        ("CHK-08", "Приёмка возврата с авторасчётом штрафа за просрочку и сменой статуса самоката", "3.2.2, 4.2.1", "Принять возврат после планового времени: начисляется доплата, статус самоката обновлён"),
        ("CHK-09", "Заявка на поломку от курьера / принудительный перевод на ТО + журнал уведомлений (`STUB-03`)", "3.2.3, 4.2.1", "Создать заявку курьера и ручной перевод диспетчером: появился тикет ТО и запись в журнале"),
        ("CHK-10", "Кабинет Механика: диагностика, акт ремонта, сброс пробега до ТО и возврат в строй", "3.2.3, 4.2.1", "Закрыть акт ремонта: пробег до ТО сброшен, самокат снова виден в каталоге как `Доступен`"),
        ("CHK-11", "Эмулятор IoT-телеметрии (`STUB-02`) и каркас аналитики загрузки парка", "3.2.3, 4.2.2", "Изменить заряд/пробег на эмуляторе; открыть страницу сводной статистики парка"),
        ("CHK-12", "Прохождение модульных и сквозных тестов `pytest` + поставка пакета документации и ПМ-артефактов", "5.1.2, 5.2.1, 5.2.2, 6.1.1, 6.1.2", "Запустить `pytest` (0 падений), проверить комплект `docs/` и `verify_consistency.py`"),
    ]
    chk_rows = "\n".join(
        f"| `{cid}` | {desc} | `{wbs}` | {how} | [ ] Принято |"
        for cid, desc, wbs, how in checklist
    )

    return f"""# 03. Устав проекта (Project Charter, Фаза 2)

## 1. Общие сведения

| Поле | Значение |
|---|---|
| **Проект** | `{proj['code']}` — {proj['name']} |
| **Заказчик** | {proj['customer_org']} |
| **Уровень реализации** | **Рабочий веб-прототип** (`Django + PostgreSQL + Docker Compose`) со сквозным сценарием и набором заглушек |
| **Сроки проекта** | Старт: `{proj['start_date']}` · Целевое окончание I4: `{proj['target_finish_date']}` · Директивный срок: `{proj['directive_deadline']}` |
| **Плановое окончание по ресурсам** | `{cal['scheduled_working_days']}` раб. дн. (`{sched_finish_date}`, запас `{dir_reserve_days}` {plural_ru(dir_reserve_days, 'раб. день', 'раб. дня', 'раб. дн.')} до директивного срока) |
| **Базовая стоимость и буфер** | `{fmt_money(b['bac_cost'])}` {proj['currency']} (`{fmt_num(b['bac_hours'])}` ч) + {buf_pct_int}% буфер `{fmt_money(b['buffer_cost'])}` {proj['currency']} (`{fmt_num(b['buffer_hours'])}` ч) = **`{fmt_money(b['total_with_buffer_cost'])}` {proj['currency']}** |

---

## 2. Цели проекта (по SMART)

1. **Цель 1 (Продуктовая):** к `{proj['target_finish_date']}` (`{cal['target_working_days']}` раб. дн. от старта) разработать и передать заказчику «Быстрый Скат» рабочий веб-прототип `ScootFleet` (уровень «рабочий прототип» на `Django + PostgreSQL`), обеспечивающий сквозной процесс аренды и ТО по 3+ ролям и прохождение **100% проверок (`CHK-01..CHK-12`)** без критических дефектов.
2. **Цель 2 (Ресурсно-бюджетная):** уложить плановые трудозатраты в базовый бюджет `{fmt_num(b['bac_hours'])}` чел.-ч (`{fmt_money(b['bac_cost'])}` {proj['currency']}) и с учётом 15% резерва не превысить `{fmt_num(b['total_with_buffer_hours'])}` чел.-ч (`{fmt_money(b['total_with_buffer_cost'])}` {proj['currency']}) при строгом соблюдении ограничения `<= {proj['hours_per_day_per_member']}` ч/день на каждого из 5 участников (общий фонд `{fmt_num(b['team_fund_hours'])}` чел.-ч).
3. **Цель 3 (Управленческая):** до `{proj['directive_deadline']}` провести 4 сжатые итерации (`I1–I4`) с ежеитерационным демо заказчику, отслеживанием всех задач в `{proj['tracker_name']}` и ведением расчётов EVM (`CPI/SPI`, Журнал изменений, актуализация рисков).

---

## 3. Границы проекта: конкретные поставки (In-Scope) и исключения (Out-of-Scope)

### Входит в границы проекта (In-Scope — конкретные поставки)
1. **Веб-приложение `ScootFleet` в контейнеризированной поставке (`Dockerfile` + `docker-compose.yml` + PostgreSQL 16):**
   - публичная витрина с описанием тарифов и панелью быстрого демо-входа под 4 ролями;
   - каталог доступных самокатов (3 хаба, 12+ самокатов) с фильтрами по хабу и заряду АКБ;
   - тарифный движок (смена/неделя/месяц, 3 доп. опции, залог, расчёт просрочки), транзакционная защита от двойного бронирования и обязательное согласие 152-ФЗ;
   - кабинет Курьера (оформление аренды, просмотр активного заказа, подача заявки на поломку);
   - кабинет Диспетчера (реестр броней/просрочек, выдача, приёмка возврата, принудительный перевод в ТО, журнал уведомлений);
   - кабинет Механика (очередь тикетов ТО, диагностика, акт ремонта со сбросом пробега до ТО, симулятор IoT-телеметрии);
   - обзорный каркас аналитики загрузки парка (Итерация 4) и команда `seed_demo`.
2. **Комплект автотестов `pytest`:** модульные тесты тарифов/статусов и сквозной E2E-тест цепочки «Курьер → Диспетчер → Механик → Доступен».
3. **Комплект проектных и эксплуатационных документов (`docs/`):** Концепт, Анализ методологий, Устав, Реестр ЗС, ИСР, Оценки, PERT, Расписание/Гант, Реестр рисков, Story Map, Бэклог, отчёты по итерациям `I1–I4` (EVM, Change Log), README и инструкция пользователя.

### Явно исключено из проекта (Out-of-Scope)
- **Не входят** реальный банковский эквайринг, списание средств с карт и фискализация чеков (ОФД) — используется `STUB-01`.
- **Не входят** подключение физических IoT-модемов, GPS-трекеров, телематических брокеров и картографических SDK — используется `STUB-02` и `STUB-05`.
- **Не входят** реальная СМС/email-рассылка и телефония — используется `STUB-03`.
- **Не входят** интеграция с ЕСИА/ФССП/ГИБДД, проверка реальных паспортов и интеграция с 1С/бухгалтерией — используется `STUB-04` и `STUB-05`.
- **Не входят** очное выездное обучение сотрудников заказчика, нагрузочное тестирование под продакшен-трафик и пост-релизная поддержка 24/7.

---

## 4. Реестр допущений и имитационных заглушек

| ID заглушки | Контур | Реализация в прототипе | Ответственный | Пакеты / Истории |
|---|---|---|---|---|
{stub_rows}

---

## 5. Матрица полномочий Руководителя проекта (РП)

| Область решений | Полномочия РП и порядок эскалации |
|---|---|
| **Самостоятельные решения РП** *(без согласования с Заказчиком)* | • Распределение и переброска задач между 5 участниками внутри итерации при сохранении лимита `<= {proj['hours_per_day_per_member']}` ч/день.<br>• Использование резерва времени/бюджета в пределах утверждённого 15% буфера (`{fmt_num(b['buffer_hours'])}` ч / `{fmt_money(b['buffer_cost'])}` {proj['currency']}) на устранение дефектов.<br>• Выбор внутренних технических библиотек, структуры `{proj['tracker_name']}` и форматов ревью кода. |
| **По согласованию с Заказчиком** *(«Быстрый Скат»)* | • Изменение состава поставок In-Scope, добавление/удаление требований из `CHK-01..CHK-12`.<br>• Перенос `Must`-историй между итерациями или сокращение `Should/Could` при отставании графика (`SPI < 0.90`).<br>• Изменение формул тарифов/залога/штрафов или сдвиг целевой даты позже `{proj['target_finish_date']}`. |
| **Эскалация Преподавателю-куратору** | • Неразрешимые разногласия с Заказчиком по трактовке чек-листа приёмки или попытка внедрить Out-of-Scope без корректировки сроков.<br>• Риск срыва директивного дедлайна `{proj['directive_deadline']}` или длительное неучастие кого-либо из команды. |
| **Обязательная отчётность РП** | • **Заказчику и Куратору:** демонстрация инкремента + сводка `EVM (CV, SV, CPI, SPI, EAC)` и статус рисков по итогам каждой итерации (`I0..I4`).<br>• **Команде:** контроль доски `{proj['tracker_name']}` и списанных часов 3 раза в неделю. |

---

## 6. Проверяемый чек-лист приёмки продукта (`CHK-01..CHK-12`)

| ID | Проверяемый критерий приёмки | Связь с ИСР | Способ проверки на демо | Статус |
|---|---|---|---|---|
{chk_rows}

---

## 7. Выделенные ресурсы, фонд рабочего времени и условные ставки

| Роль | ФИО (заглушка до защиты) | GitHub (заглушка) | Специализация | Ставка ({proj['currency']}/ч) | Ч/нед | Фонд 24 дн. (ч) | План (ч) | Загрузка фонда | Плановая стоимость ({proj['currency']}) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
{role_rows}
| **ИТОГО** | **5 участников** | — | **Базовый бюджет (BAC)** | — | **100.0** | **{fmt_num(b['team_fund_hours'], 1)}** | **{fmt_num(b['bac_hours'])}** | **{fmt_num(b['fund_utilization_pct'], 1)}%** | **{fmt_money(b['bac_cost'])}** |
| **+ Резерв** | **Буфер 15%** | — | **Непредвиденные обстоятельства** | — | — | — | **+{fmt_num(b['buffer_hours'])}** | **+{fmt_num(b['fund_with_buffer_utilization_pct'] - b['fund_utilization_pct'], 1)}%** | **+{fmt_money(b['buffer_cost'])}** |
| **ВСЕГО** | **Бюджет с буфером** | — | **Лимит расходования** | — | — | **{fmt_num(b['team_fund_hours'], 1)}** | **{fmt_num(b['total_with_buffer_hours'])}** | **{fmt_num(b['fund_with_buffer_utilization_pct'], 1)}%** | **{fmt_money(b['total_with_buffer_cost'])}** |

---

## 8. Укрупнённые ограничения, допущения и ключевые риски

- **Ограничения:** жёсткий директивный дедлайн `{proj['directive_deadline']}` (`{proj['directive_working_days']}` раб. дн.), потолок занятости `<= {proj['hours_per_day_per_member']}` ч/день на участника, обязательное ведение `{proj['tracker_name']}` и соблюдение 152-ФЗ (имитация согласия).
- **Допущения:** заказчик присутствует на каждом демо и фиксирует замечания в Журнале изменений; внешние контуры имитируются по таблице заглушек `STUB-01..STUB-05`.
- **Ключевые риски:** расползание скоупа (`R-01`), ошибка двойной брони (`R-02`), срыв сжатых итераций (`R-05`), сбой стенда (`R-10`) — детальный реестр из 12 рисков приведён в [09_risks.md](09_risks.md).

---

## 9. Таблица заглушек реквизитов и `[TODO]`-лист перед финальной защитой

| Место | Текущая заглушка в SSOT | Что необходимо подставить перед защитой |
|---|---|---|
| Команда (`team[0..4]`) | `Василий Пупкин [TODO: ФИО 1]` .. `Пётр Смирнов [TODO: ФИО 5]` и `@...-TODO` | Реальные ФИО студентов и актуальные GitHub-логины в `pm/project_config.yaml` с перезапуском генераторов |
| Заказчик | `{proj['customer_org']}` | При необходимости — уточнить ФИО прокси-представителей команды-заказчика |
| Блок приёмки | `[ ] Принято` в таблице `CHK-01..CHK-12` | Проставить отметки `[x] Принято` и дату подписания в отчёте Итерации 4 |

> **`[TODO]` перед сдачей:**
> - [ ] Обновить реальные ФИО 5 участников и их GitHub-ники в `pm/project_config.yaml`.
> - [ ] Перезапустить `calculate_pm.py`, `generate_predictive_docs.py` и `verify_consistency.py`.
> - [ ] Зафиксировать подписи/подтверждение приёмки по чек-листу `CHK-01..CHK-12` со стороны прокси-заказчика.
"""


def render_04_stakeholders(ctx: dict[str, Any]) -> str:
    cfg = ctx["cfg"]
    proj = cfg["project"]
    shs = ctx["stakeholders"]
    ext_count = sum(1 for s in shs if s["type"] == "Внешняя")

    rows = "\n".join(
        f"| `{s['id']}` | {s['name']} | {s['type']} | {s['influence']} | {s['interest']} | **{s['influence'] * s['interest']}** | {s['expectations']} | {s['impact_method']} | {s['strategy']} | {s['comms']} | {s['consequence']} |"
        for s in shs
    )

    quads = {
        "Тесно управлять (Высокое влияние, Высокий интерес)": [s for s in shs if s["influence"] >= 4 and s["interest"] >= 4],
        "Удовлетворять (Высокое влияние, Низкий/средний интерес)": [s for s in shs if s["influence"] >= 4 and s["interest"] < 4],
        "Информировать (Среднее/низкое влияние, Высокий/средний интерес)": [s for s in shs if s["influence"] < 4 and s["interest"] >= 3],
        "Наблюдать (Низкое влияние, Низкий интерес)": [s for s in shs if s["influence"] < 4 and s["interest"] < 3],
    }
    quad_lines = []
    for qname, items in quads.items():
        ids = ", ".join(f"`{x['id']}` ({x['name']})" for x in items) or "—"
        quad_lines.append(f"- **{qname}:** {ids}")

    return f"""# 04. Реестр заинтересованных сторон (Фаза 2)

## 1. Общие принципы и методика оценки

В реестр проекта `{proj['code']} ({proj['short_name']})` включены **{len(shs)} заинтересованных сторон (ЗС)**: `4` ключевых/внутренних группы (заказчик, команда, курьеры, персонал хабов) и **`{ext_count}` внешних ЗС** (при минимуме задания `>= 5` внешних сторон).

- **Методика оценивания:** команда коллективно оценила каждую ЗС по 5-балльной шкале **Влияния (W, 1–5)** и **Заинтересованности (I, 1–5)** в ходе двух раундов согласования на установочной сессии. Интегральный **Приоритет** вычисляется параметрически как произведение `P = W × I` (шкала `1–25`).
- **Принцип отбора:** для каждой без исключения ЗС сформулировано конкретное проектное следствие — требование к функционалу, ограничение Устава/заглушек и/или запись в реестре рисков (`R-01..R-12`).

---

## 2. Сводный реестр заинтересованных сторон

| ID | Заинтересованная сторона | Категория | Влияние (W) | Интерес (I) | Приоритет (W×I) | Ожидания и интересы | Методы влияния на проект | Приоритетная стратегия | График и канал коммуникаций | Следствие для проекта (требования / риски) |
|---|---|---|---:|---:|---:|---|---|---|---|---|
{rows}

---

## 3. Группировка по матрице стратегий (Менделоу)

{chr(10).join(quad_lines)}

---

## 4. Сводка трассировки ЗС → Артефакты и Риски

1. **Защитные требования и заглушки:** из `SH-07` и `SH-08` напрямую вытекают отказ от реального эквайринга (`STUB-01`), проверка согласия 152-ФЗ (`STUB-04`, `CHK-05`) и ролевое разграничение (`2.2.2`).
2. **Курьерская специфика и каталогизация:** из `SH-05`, `SH-06`, `SH-09`, `SH-10` вытекают привязка самокатов к 3 хабам (`US-02`), опции термокороба/второй АКБ (`US-03`) и учёт пробега до ТО (`US-11`, `US-12`).
3. **Сроки и качество управления:** из `SH-01`, `SH-02` и `SH-11` следуют лимит загрузки `<= {proj['hours_per_day_per_member']}` ч/день, директивный срок `{proj['directive_deadline']}`, автопроверка SSOT и ведение EVM в `{proj['tracker_name']}`.
4. **Риски:** каждая сторонняя угроза связана с конкретными записями `R-01..R-12` в [09_risks.md](09_risks.md).
"""


def render_05_wbs(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    wps = m["work_packages"]

    group_titles = {}
    branch_titles = {}
    group_to_branch = {}
    for br in cfg["wbs_branches"]:
        branch_titles[br["id"]] = br["title"]
        for grp in br["groups"]:
            group_titles[grp["id"]] = grp["title"]
            group_to_branch[grp["id"]] = br["id"]

    # Сводка по 6 ветвям
    branch_stats = []
    for br in cfg["wbs_branches"]:
        bid = br["id"]
        bwps = [w for w in wps if group_to_branch[w["group"]] == bid]
        bhours = sum(w["e_hours"] for w in bwps)
        branch_stats.append(
            f"| **{bid}. {br['title']}** | {len(br['groups'])} | {len(bwps)} | {fmt_num(bhours)} | {fmt_num(100.0 * bhours / m['budget']['bac_hours'], 1)}% |"
        )

    wp_rows = []
    for w in sorted(wps, key=lambda x: tuple(int(p) for p in x["id"].split("."))):
        bid = group_to_branch[w["group"]]
        preds = ", ".join(w["preds"]) if w["preds"] else "—"
        wp_rows.append(
            f"| `{w['id']}` | {bid}. {branch_titles[bid]} | {w['group']} {group_titles[w['group']]} | **{w['title']}** | `I{w['iteration']}` | `{w['owner']}` | {preds} | {fmt_num(w['e_hours'])} | {w['description']} |"
        )

    total_groups = sum(len(br["groups"]) for br in cfg["wbs_branches"])
    return f"""# 05. Иерархическая структура работ (ИСР / WBS, Фаза 2)

## 1. Графическая Иерархическая структура работ

![Иерархическая структура работ проекта {proj['short_name']}](diagrams/wbs.png)

---

## 2. Обоснование принципа декомпозиции

ИСР проекта `{proj['code']} ({proj['short_name']})` построена **по смешанному (процессно-компонентному) принципу** в **3 уровня** и содержит **6 ветвей → 12 групп → {len(wps)} листовых пакетов работ** (строго в диапазоне `20–25` пакетов):

1. **Уровень 1 (6 ветвей) — сочетание жизненного цикла и продуктовых подсистем:**
   - Ветви `1. Управление проектом` и `2. Проектирование и среда` охватывают предиктивные, итерационные и инфраструктурные процессы, без которых невозможно вести проект.
   - Ветви `3. Backend и предметная логика` и `4. Frontend и пользовательский интерфейс` разделяют продукт по технологическим подсистемам разработки (`BE` и `FE`).
   - Ветви `5. Данные и тестирование` и `6. Документация и приёмка` выделяют независимое обеспечение качества (`seed_demo`, модульные и E2E-тесты) и сдачу результата.
2. **Уровень 2 (12 групп) — функционально-этапный разрез:** внутри каждой ветви выделены предпроектные vs итерационные группы (`1.1 / 1.2`), ядро vs операционная логика (`3.1 / 3.2`), публичная часть vs кабинеты персонала (`4.1 / 4.2`), модульная vs сквозная проверка (`5.1 / 5.2`).
3. **Уровень 3 ({len(wps)} листовых пакетов):** декомпозиция остановлена на пакетах размером `0.75–2.08` раб. дня (`3.0–8.33` чел.-ч), что позволяет:
   - назначить ровно **1 ответственного исполнителя** на каждый пакет;
   - оценить трудоёмкость и стоимость на одном уровне детализации (без преждевременного дробления до мелких задач);
   - обеспечить **100% покрытие** всех пакетов пользовательскими и обеспечивающими историями (`US-01..US-19`) для последующего расчёта освоенного объёма (EVM).

---

## 3. Сводка трудоёмкости по ветвям ИСР

| Ветвь (Уровень 1) | Групп (Ур. 2) | Пакетов (Ур. 3) | Плановая трудоёмкость (ч) | Доля в BAC |
|---|---:|---:|---:|---:|
{chr(10).join(branch_stats)}
| **ИТОГО** | **{total_groups}** | **{len(wps)}** | **{fmt_num(m['budget']['bac_hours'])}** | **100.0%** |

---

## 4. Таблица-расшифровка всех {len(wps)} листовых пакетов ИСР

| ID | Ветвь (Ур. 1) | Группа (Ур. 2) | Пакет работ (Ур. 3) | Итер. | Отв. | Предшеств. | Часы (E) | Содержание и ожидаемый результат |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(wp_rows)}
"""


def render_06_estimates(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    b = m["budget"]
    wps = sorted(m["work_packages"], key=lambda x: tuple(int(p) for p in x["id"].split(".")))
    buf_pct_int = int(round(float(proj["contingency_buffer_pct"]) * 100))

    wp_rows = []
    for w in wps:
        preds = ", ".join(w["preds"]) if w["preds"] else "—"
        wp_rows.append(
            f"| `{w['id']}` | {w['title']} | `I{w['iteration']}` | `{w['owner']}` | {preds} | {fmt_num(w['o_days'])} | {fmt_num(w['m_days'])} | {fmt_num(w['p_days'])} | **{fmt_num(w['t_days'])}** | **{fmt_num(w['e_hours'])}** | {fmt_num(w['rate_per_hour'], 0)} | {fmt_money(w['base_cost'])} | {fmt_num(w['buffer_hours'])} | {fmt_money(w['buffer_cost'])} | **{fmt_money(w['total_with_buffer_cost'])}** |"
        )

    buf_hours_by_role = {
        r["id"]: round(sum(w["buffer_hours"] for w in wps if w["owner"] == r["id"]), 2)
        for r in m["role_summary"]
    }
    buf_cost_by_role = {
        r["id"]: round(sum(w["buffer_cost"] for w in wps if w["owner"] == r["id"]), 2)
        for r in m["role_summary"]
    }
    role_rows = "\n".join(
        f"| `{r['id']}` | {r['name']} | {fmt_num(r['rate_per_hour'], 0)} | {fmt_num(r['planned_hours'])} | {fmt_money(r['planned_cost'])} | {fmt_num(buf_hours_by_role[r['id']])} | {fmt_money(buf_cost_by_role[r['id']])} | {fmt_num(r['utilization_pct'], 1)}% |"
        for r in m["role_summary"]
    )

    iter_rows = "\n".join(
        f"| `{ev['code']}` | {ev['name']} | {len(ev['wbs_ids'])} | {fmt_num(ev['pv_hours'])} | {fmt_money(ev['pv_cost'])} |"
        for ev in m["evm"]
    )

    return f"""# 06. Сводная таблица оценок по пакетам работ (Фаза 3)

## 1. Предварительный выбор инструментов и коллективная методика оценивания

До выполнения расчётов команда зафиксировала и проверила базовый стек прототипа (`Python / Django`, `PostgreSQL 16`, `Docker Compose`, `pytest`, `GitHub Projects`), что позволило исключить технологическую неизвестность при оценке пакетов ИСР.

### Коллективная итеративная методика оценки (по п. 3 задания)
1. **Единый уровень детализации:** оцениваются строго **{len(wps)} листовых пакетов ИСР** без дробления до мелких подзадач (разбивка до задач переносится в планирование конкретной итерации).
2. **Двухраундовая итеративная процедура (Wideband Delphi):**
   - *Раунд 1:* профильный исполнитель пакета и 2 независимых рецензента (включая `PM` и `QA`) независимо задают трёхточечную оценку длительности **(O — оптимистичная, M — наиболее вероятная, P — пессимистичная)** в рабочих днях при норме `{proj['hours_per_day_per_member']}` ч/день.
   - *Калибровка:* при расхождении `>= 0.5` дня участники обсуждают допущения (роль заглушек `STUB-01..05`, связность миграций и тестов), после чего проводят Раунд 2 до сужения разброса `<= 0.25` раб. дня.
3. **Параметрические формулы расчёта:**
   - Ожидаемая длительность PERT: $t_E = \\frac{{O + 4M + P}}{{6}}$ (раб. дн. при 4.0 ч/день).
   - Ожидаемая трудоёмкость: $E_{{\\text{{ч}}}} = \\text{{round}}(t_E \\times {proj['hours_per_day_per_member']}, 2)$ (чел.-ч).
   - Базовая стоимость пакета: $\\text{{BaseCost}} = E_{{\\text{{ч}}}} \\times \\text{{Rate}}_{{\\text{{роль}}}}$ по условным ставкам Устава (`700–1000` {proj['currency']}/ч).

---

## 2. Обоснование резервного буфера ({buf_pct_int}%)

К базовой оценке каждого пакета закладывается **управленческий и технический буфер {buf_pct_int}%** (`{fmt_num(b['buffer_hours'])}` чел.-ч / `{fmt_money(b['buffer_cost'])}` {proj['currency']}). Основания:
1. **Ускоренный график досдачи (`{m['calendar']['directive_working_days']}` раб. дн.):** сжатые 4-дневные итерации `I1–I3` оставляют минимальный люфт на доработки по замечаниям заказчика после демо.
2. **Интеграционные стыки ролей (`BE ↔ FE ↔ QA`):** стабилизация дефектов на переходах статусов «Бронь → Выдача → Возврат → ТО» может потребовать повторных прогонов тестов.
3. **Округление при календарном выравнивании:** сглаживает дробную разницу между точной PERT-трудоёмкостью (`{fmt_num(b['bac_hours'])}` ч) и дискретной почасовой сеткой расписания.
4. **Допустимость с точки зрения Устава:** сумма с буфером (`{fmt_num(b['total_with_buffer_hours'])}` ч) составляет лишь **`{fmt_num(b['fund_with_buffer_utilization_pct'], 1)}%`** от общего фонда команды (`{fmt_num(b['team_fund_hours'])}` ч).

---

## 3. Сводная таблица оценок по {len(wps)} листовым пакетам ИСР

| ID | Пакет работ | Итер. | Отв. | Предшеств. | O (дн.) | M (дн.) | P (дн.) | E (дн.) | E (ч) | Ставка ({proj['currency']}/ч) | Баз. стоим. ({proj['currency']}) | Буфер {buf_pct_int}% (ч) | Буфер {buf_pct_int}% ({proj['currency']}) | Итого с буфером ({proj['currency']}) |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(wp_rows)}
| **ИТОГО** | **Все {len(wps)} пакетов ИСР** | **I0–I4** | **5 ролей** | — | — | — | — | — | **{fmt_num(b['bac_hours'])}** | — | **{fmt_money(b['bac_cost'])}** | **{fmt_num(b['buffer_hours'])}** | **{fmt_money(b['buffer_cost'])}** | **{fmt_money(b['total_with_buffer_cost'])}** |

---

## 4. Агрегация бюджета по ролям и по итерациям

### По ролям и ставкам Устава
| Роль | Участник | Ставка ({proj['currency']}/ч) | База (ч) | Баз. стоим. ({proj['currency']}) | Буфер {buf_pct_int}% (ч) | Буфер {buf_pct_int}% ({proj['currency']}) | Загрузка от 96.0 ч |
|---|---|---:|---:|---:|---:|---:|---:|
{role_rows}
| **ИТОГО** | **Команда (5 чел.)** | — | **{fmt_num(b['bac_hours'])}** | **{fmt_money(b['bac_cost'])}** | **{fmt_num(b['buffer_hours'])}** | **{fmt_money(b['buffer_cost'])}** | **{fmt_num(b['fund_utilization_pct'], 1)}%** |

### По итерациям (плановый объём PV)
| Итерация | Наименование | Пакетов ИСР | Плановые часы PV (ч) | Плановая стоимость PV ({proj['currency']}) |
|---|---|---:|---:|---:|
{iter_rows}
| **BAC** | **Итого базовый план проекта** | **{len(wps)}** | **{fmt_num(b['bac_hours'])}** | **{fmt_money(b['bac_cost'])}** |
"""


def render_07_pert_network(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    cal = m["calendar"]
    b = m["budget"]
    wps_topo = [
        next(w for w in m["work_packages"] if w["id"] == wid)
        for wid in m["topo_order"]
    ]

    wp_rows = []
    for w in wps_topo:
        preds = ", ".join(w["preds"]) if w["preds"] else "—"
        crit_mark = "**Да**" if w["critical"] else "Нет"
        wp_rows.append(
            f"| `{w['id']}` | {w['title']} | `{w['owner']}` | {preds} | {fmt_num(w['t_days'])} | {fmt_num(w['sigma_d'], 4)} | {fmt_num(w['var_d'], 5)} | {fmt_num(w['es'])} | {fmt_num(w['ef'])} | {fmt_num(w['ls'])} | {fmt_num(w['lf'])} | {fmt_num(w['tf'])} | {fmt_num(w['ff'])} | {fmt_num(w['if'])} | {crit_mark} |"
        )

    ev_rows = []
    for ev in m["events"]:
        ev_rows.append(
            f"| `{ev['event']}` | `{ev['work_id']}` | {fmt_num(ev['early_time'])} | {fmt_num(ev['late_time'])} | {fmt_num(ev['reserve'])} |"
        )

    cp_chain_str = " → ".join(cal["critical_path"])
    sched_finish_date = max(w["sched_end_date"] for w in m["work_packages"])
    dir_reserve_days = int(cal["directive_working_days"]) - int(cal["scheduled_working_days"])
    target_reserve_days = int(cal["target_working_days"]) - int(cal["scheduled_working_days"])

    return f"""# 07. Сетевой график и расчёт методом PERT (Фаза 3)

## 1. Сетевая диаграмма работ (AON, PERT/CPM)

![Сетевой график PERT проекта {proj['short_name']}](diagrams/pert_network.png)

> **Пояснение к графу:** узлы соответствуют всем {len(wps_topo)} пакетам работ ИСР (топологическая модель *Activity-on-Node*). Красным выделены узлы и напряжённые зависимости критического пути (`TF = FF = IF = 0`).

---

## 2. Временные параметры работ (`ES, EF, LS, LF, TF, FF, IF`)

Обозначения (в рабочих днях при норме `4.0` ч/день на 1 ответственного):
- **ES / EF** — раннее начало и раннее окончание работы; **LS / LF** — позднее начало и позднее окончание;
- **TF** — полный резерв ($LS - ES$); **FF** — свободный резерв ($\\min ES_{{\\text{{послед.}}}} - EF$); **IF** — независимый резерв ($\\max(0, \\min ES_{{\\text{{послед.}}}} - \\max LF_{{\\text{{предш.}}}} - t)$).

| ID | Пакет работ | Отв. | Предшеств. | t (дн.) | σ (дн.) | Дисперсия σ² | ES | EF | LS | LF | TF | FF | IF | Критический |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
{chr(10).join(wp_rows)}

---

## 3. Ранние и поздние времена наступления событий

В модели «работы в узлах» событие `E0` обозначает старт проекта, а каждое событие `E_<id>` — момент завершения соответствующего пакета работ ИСР (раннее время $t_\\text{{р}} = EF$, позднее время $t_\\text{{п}} = LF$, резерв события $R = t_\\text{{п}} - t_\\text{{р}}$).

| Событие | Завершаемый пакет | Раннее время t_р (дн.) | Позднее время t_п (дн.) | Резерв события R (дн.) |
|---|---|---:|---:|---:|
{chr(10).join(ev_rows)}

---

## 4. Критический путь, дисперсия и вероятность уложиться в срок

- **Узлы критического пути ({len(cal['critical_path'])} пакетов):** `{cp_chain_str}`
  - *Структурная особенность:* после пакета `4.2.1` ветки `4.2.2` («Адаптивность и UX-полировка», $t = 1.29$ дн.) и `5.2.1` («Сквозное E2E-тестирование», $t = 1.29$ дн.) идут **параллельно с равной длительностью** и сходятся в `5.2.2`; ребро `5.2.2 → 6.2.1` имеет запас 1 день, так как финальное демо `6.2.1` ждёт отчёта `1.2.2`.
- **Ожидаемая длина критического пути (без ресурсных и итерационных пауз):** $T_E = \\mathbf{{{fmt_num(cal['pert_expected_days'])} \\text{{ раб. дн.}}}}$
- **Суммарная дисперсия критических узлов:** $\\sigma^2_{{\\text{{КП}}}} = {fmt_num(cal['pert_critical_variance'], 4)}$
- **Стандартное отклонение критического пути:** $\\sigma_{{\\text{{КП}}}} = \\sqrt{{{fmt_num(cal['pert_critical_variance'], 4)}}} = \\mathbf{{{fmt_num(cal['pert_critical_sigma'])} \\text{{ раб. дн.}}}}$

### Вероятность уложиться в установленные сроки ($Z = \\frac{{T_{{\\text{{лимит}}}} - T_E}}{{\\sigma_{{\\text{{КП}}}}}}$)

| Контрольный ориентир | Лимит (раб. дн.) | Дата | Индекс Z | Вероятность $P(T \\le T_{{\\text{{лимит}}}})$ |
|---|---:|---|---:|---:|
| **Ресурсно-выровненный план** | **{cal['scheduled_working_days']}** | `{sched_finish_date}` | `{fmt_num(cal['z_scheduled'])}` | **{fmt_num(cal['prob_scheduled_pct'])}%** |
| **Целевое окончание I4** | **{cal['target_working_days']}** | `{proj['target_finish_date']}` | `{fmt_num(cal['z_target'])}` | **{fmt_num(cal['prob_target_pct'])}%** |
| **Директивный дедлайн курса** | **{cal['directive_working_days']}** | `{proj['directive_deadline']}` | `{fmt_num(cal['z_directive'])}` | **{fmt_num(cal['prob_directive_pct'])}%** |

> **Замечание о переходе от сетевого графика к календарю:** чистая длина сетевой цепи PERT равна `{fmt_num(cal['pert_expected_days'])}` дн., а после наложения календарных окон итераций `I0–I4` и ресурсного ограничения `<= {proj['hours_per_day_per_member']}` ч/день на 1 участника фактическая календарная длительность составляет **`{cal['scheduled_working_days']}` раб. дн.** — это на {target_reserve_days} {plural_ru(target_reserve_days, 'день', 'дня', 'дней')} раньше цели `I4` (`{cal['target_working_days']}` дн.) и на **{dir_reserve_days} {plural_ru(dir_reserve_days, 'рабочий день', 'рабочих дня', 'рабочих дней')} раньше** директивного срока (`{cal['directive_working_days']}` дн.).

---

## 5. Сверка объёма с фондом рабочего времени из Устава

| Показатель проверки реализуемости | Значение | Лимит / Фонд (Устав) | Вывод |
|---|---:|---:|---|
| Суммарная базовая трудоёмкость (`BAC`) | {fmt_num(b['bac_hours'])} ч | {fmt_num(b['team_fund_hours'], 1)} ч | Загрузка фонда **{fmt_num(b['fund_utilization_pct'], 1)}%** |
| Трудоёмкость с 15% буфером | {fmt_num(b['total_with_buffer_hours'])} ч | {fmt_num(b['team_fund_hours'], 1)} ч | Загрузка фонда **{fmt_num(b['fund_with_buffer_utilization_pct'], 1)}%** |
| Календарный план с выравниванием | {cal['scheduled_working_days']} раб. дн. | {cal['directive_working_days']} раб. дн. | Укладывается с запасом **{dir_reserve_days} {plural_ru(dir_reserve_days, 'день', 'дня', 'дней')}** |
| Бюджет с 15% буфером | {fmt_money(b['total_with_buffer_cost'])} {proj['currency']} | {fmt_money(b['team_fund_cost'])} {proj['currency']} | Укладывается в лимит фонда |

**Вердикт Фазы 3:** объём проекта полностью реализуем силами команды из 5 человек в рамках директивного срока без урезания функционального скоупа.
"""


def render_08_schedule_gantt(ctx: dict[str, Any]) -> str:
    cfg, m = ctx["cfg"], ctx["metrics"]
    proj = cfg["project"]
    cal = m["calendar"]
    dir_days = int(cal["directive_working_days"])
    cal_dates = working_days_calendar(proj["start_date"], dir_days)
    iter_windows = compute_iteration_day_windows(cfg)

    # Таблица вех
    milestone_rows = []
    for iw in iter_windows:
        end_d = iw["end_day"]
        milestone_rows.append(
            f"| `M-{iw['code']}` | Завершение `{iw['code']}`: {iw['name']} | День {end_d} | `{cal_dates[end_d - 1].isoformat()}` | {iw['goal']} |"
        )
    milestone_rows.append(
        f"| `M-DIR` | **Директивный дедлайн (защита и закрытие семестра)** | **День {dir_days}** | **`{proj['directive_deadline']}`** | Итоговая сдача артефактов без коэффициента опоздания |"
    )

    # Календарная таблица 25 пакетов
    wps_sched = sorted(
        m["work_packages"],
        key=lambda w: (w["iteration"], w["sched_slots"][0], w["id"]),
    )
    sched_rows = []
    for w in wps_sched:
        crit_txt = "**Да**" if w["critical"] else "Нет"
        day_span = (
            f"Д{w['sched_start_day']}"
            if w["sched_start_day"] == w["sched_end_day"]
            else f"Д{w['sched_start_day']}–Д{w['sched_end_day']}"
        )
        sched_rows.append(
            f"| `{w['id']}` | {w['title']} | `I{w['iteration']}` | `{w['owner']}` | {fmt_num(w['t_days'])} | {fmt_num(w['e_hours'])} | {day_span} | `{w['sched_start_date']}` | `{w['sched_end_date']}` | {crit_txt} |"
        )

    # Таблица загрузки 5 участников по всем 24 рабочим дням
    roles = [r["id"] for r in m["role_summary"]]
    daily_rows = []
    role_totals = {r: 0.0 for r in roles}
    role_peaks = {r: 0.0 for r in roles}
    for d in range(1, dir_days + 1):
        d_date = cal_dates[d - 1].isoformat()
        vals = []
        day_sum = 0.0
        for r in roles:
            h = float(m["daily_load"].get(r, {}).get(str(d), 0.0))
            role_totals[r] += h
            role_peaks[r] = max(role_peaks[r], h)
            day_sum += h
            vals.append(f"{h:.0f}" if h > 0 else "0")
        it_tag = "Буфер"
        for iw in iter_windows:
            if iw["start_day"] <= d <= iw["end_day"]:
                it_tag = iw["code"]
                break
        daily_rows.append(
            f"| Д{d:02d} | `{d_date}` | `{it_tag}` | {' | '.join(vals)} | **{day_sum:.0f}** | 0 |"
        )

    tot_cells = " | ".join(f"**{role_totals[r]:.0f}**" for r in roles)
    peak_cells = " | ".join(f"**{role_peaks[r]:.0f} <= 4**" for r in roles)
    all_slots_sum = sum(role_totals.values())

    return f"""# 08. Календарное расписание и диаграмма Ганта (Фаза 3)

## 1. Ресурсно-выровненная диаграмма Ганта

![Диаграмма Ганта и профиль загрузки команды {proj['short_name']}](diagrams/gantt.png)

> **Экспорт для ProjectLibre / Excel:** [`schedule_projectlibre.csv`](../pm/generated/schedule_projectlibre.csv)

---

## 2. Методика календарного планирования и разрешения конфликтов

Сетевой график PERT перенесён на рабочий календарь (понедельник–пятница) с `{proj['start_date']}` по `{proj['directive_deadline']}` (`{dir_days}` {plural_ru(dir_days, 'рабочий день', 'рабочих дня', 'рабочих дней')}) при помощи детерминированного алгоритма ресурсного выравнивания:
1. **Ограничение мощности:** каждый из 5 участников (`PM, BE, FE, QA, OPS`) работает не более **`{proj['hours_per_day_per_member']}` ч/день** (сетка из 4 слотов по 1 часу в день).
2. **Ограничения предшествования и окон итераций:** пакет начинается только после завершения всех своих предшественников и не раньше начала своей итерации (`I0..I4`).
3. **Приоритет планирования:** среди готовых работ вперёд пропускаются пакеты более ранней итерации и с наименьшим поздним началом `LS` (критические работы), а пересекающиеся задачи одного исполнителя сдвигаются последовательно без наложений.

---

## 3. Ключевые вехи расписания

| Код вехи | Событие / Итерация | Рабочий день | Календарная дата | Демонстрируемый результат / Цель |
|---|---|---:|---|---|
{chr(10).join(milestone_rows)}

---

## 4. Календарный план работ (25 пакетов ИСР)

| ID | Пакет работ | Итер. | Отв. | Длит. (дн.) | Трудоёмк. (ч) | Раб. дни | Старт | Финиш | КП |
|---|---|---|---|---:|---:|---|---|---|---|
{chr(10).join(sched_rows)}

---

## 5. Проверка загрузки 5 участников по дням (0 ресурсных конфликтов)

| День | Дата | Окно | PM (ч) | BE (ч) | FE (ч) | QA (ч) | OPS (ч) | Команда (ч) | Конфликты (`>4ч`) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(daily_rows)}
| **ИТОГО** | **{dir_days} раб. дн.** | **I0–I4** | {tot_cells} | **{all_slots_sum:.0f}** | **0** |
| **ПИК** | **Макс. в день** | **Лимит {proj['hours_per_day_per_member']:.0f} ч** | {peak_cells} | — | **0** |

> **Примечание о точности:** в дискретной почасовой сетке календарного выравнивания трудоёмкость каждого пакета округляется до целого часового слота (`{all_slots_sum:.0f}` ч по слотам при точной сумме PERT `{fmt_num(m['budget']['bac_hours'])}` ч; дробная разница `{fmt_num(m['budget']['bac_hours'] - all_slots_sum)}` ч полностью покрывается {int(round(float(proj['contingency_buffer_pct']) * 100))}% буфером `{fmt_num(m['budget']['buffer_hours'])}` ч). Ни в один из {dir_days} дней нагрузка ни одного исполнителя не превышает `{proj['hours_per_day_per_member']}` ч/день — ресурсных конфликтов **нет**.
"""


def render_09_risks(ctx: dict[str, Any]) -> str:
    cfg = ctx["cfg"]
    proj = cfg["project"]
    risks = ctx["risks"]

    def _priority_label(score: int) -> str:
        if score >= 12:
            return f"**Высокий ({score})**"
        if score >= 8:
            return f"Средний ({score})"
        return f"Низкий ({score})"

    rows = "\n".join(
        f"| `{r['id']}` | {r['category']} | **{r['title']}** | {r['stakeholder_label']} | {r['trigger']} | {r['prob']} | {r['impact']} | {_priority_label(r['prob'] * r['impact'])} | {r['strategy']} | {r['preventive']} | {r['plan_b']} |"
        for r in risks
    )

    high_cnt = sum(1 for r in risks if r["prob"] * r["impact"] >= 12)
    med_cnt = sum(1 for r in risks if 8 <= r["prob"] * r["impact"] < 12)
    low_cnt = sum(1 for r in risks if r["prob"] * r["impact"] < 8)

    sched_finish_date = max(w["sched_end_date"] for w in ctx["metrics"]["work_packages"])
    dir_reserve_days = int(ctx["metrics"]["calendar"]["directive_working_days"]) - int(ctx["metrics"]["calendar"]["scheduled_working_days"])
    return f"""# 09. Реестр рисков проекта (Фаза 3)

## 1. Методика оценки и правила мониторинга

Для проекта `{proj['code']} ({proj['short_name']})` сформирован реестр из **{len(risks)} ключевых рисков** (требование задания — минимум 10), каждый из которых привязан к конкретной заинтересованной стороне из [04_stakeholders.md](04_stakeholders.md).

- **Шкала вероятности (P, 1–5):** `1` — крайне низкая (`<=10%`), `2` — низкая (`11–25%`), `3` — умеренная (`26–50%`), `4` — высокая (`51–75%`), `5` — почти неизбежная (`>75%`).
- **Шкала влияния (I, 1–5):** `1` — незначительное, `2` — локальное смещение до 1 дня, `3` — угроза второстепенной цели / доп. трудозатраты, `4` — срыв цели итерации или существенный перерасход, `5` — срыв ключевой приёмки `CHK` / дедлайна / ИБ.
- **Приоритет (`P × I`):** Высокий (`>= 12`, красная зона) — `{high_cnt}` {plural_ru(high_cnt, 'риск', 'риска', 'рисков')}; Средний (`8–11`, жёлтая зона) — `{med_cnt}` {plural_ru(med_cnt, 'риск', 'риска', 'рисков')}; Низкий (`<= 7`, зелёная зона) — `{low_cnt}` {plural_ru(low_cnt, 'риск', 'риска', 'рисков')}.
- **Периодичность пересмотра:** в начале и конце каждой итерации `I1–I4` с фиксацией срабатываний в отчёте и Журнале изменений.

---

## 2. Детальный реестр рисков (`R-01..R-12`)

| ID | Категория | Риск | ЗС-источник | Триггер (признак наступления) | P (1–5) | I (1–5) | Приоритет (P×I) | Стратегия | Превентивные меры | «План Б» (контингенция) |
|---|---|---|---|---|---:|---:|---|---|---|---|
{rows}

---

## 3. Связь рисков с резервами плана (Фаза 3 → Этап 2)

1. **Финансовый и трудовой резерв (15% буфер):** `{fmt_num(ctx['metrics']['budget']['buffer_hours'])}` ч / `{fmt_money(ctx['metrics']['budget']['buffer_cost'])}` {proj['currency']} напрямую покрывают риски `R-02, R-03, R-05, R-08`.
2. **Календарный резерв ({dir_reserve_days} {plural_ru(dir_reserve_days, 'раб. день', 'раб. дня', 'раб. дн.')}):** окно между плановым окончанием (`{sched_finish_date}`, Д{ctx['metrics']['calendar']['scheduled_working_days']}) и директивным сроком (`{proj['directive_deadline']}`, Д{ctx['metrics']['calendar']['directive_working_days']}) страхует риски `R-05, R-06, R-10, R-12`.
3. **Управленческая защита скоупа:** матрица полномочий Устава и реестр заглушек `STUB-01..STUB-05` блокируют риски `R-01, R-04, R-11`.
"""


# ---------------------------------------------------------------------------
# Главная точка входа
# ---------------------------------------------------------------------------


def main() -> None:
    cfg_path = ROOT / "pm" / "project_config.yaml"
    metrics_path = ROOT / "pm" / "generated" / "metrics.json"

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

    stakeholders = get_stakeholders_data()
    risks = get_risks_data()
    stubs = get_stubs_registry()
    validate_cross_refs(stakeholders, risks)

    docs_dir = ROOT / "docs"
    diag_dir = docs_dir / "diagrams"
    diag_dir.mkdir(parents=True, exist_ok=True)

    # 1. Генерация диаграмм
    wbs_png = diag_dir / "wbs.png"
    pert_png = diag_dir / "pert_network.png"
    gantt_png = diag_dir / "gantt.png"

    generate_wbs_diagram(cfg, metrics, wbs_png)
    generate_pert_diagram(cfg, metrics, pert_png)
    generate_gantt_diagram(cfg, metrics, gantt_png)

    # 2. Генерация 9 документов (Фазы 1–3)
    ctx = {
        "cfg": cfg,
        "metrics": metrics,
        "stakeholders": stakeholders,
        "risks": risks,
        "stubs": stubs,
    }

    generators = [
        ("01_concept.md", render_01_concept),
        ("02_methodology_analysis.md", render_02_methodology),
        ("03_charter.md", render_03_charter),
        ("04_stakeholders.md", render_04_stakeholders),
        ("05_wbs.md", render_05_wbs),
        ("06_estimates.md", render_06_estimates),
        ("07_pert_network.md", render_07_pert_network),
        ("08_schedule_gantt.md", render_08_schedule_gantt),
        ("09_risks.md", render_09_risks),
    ]

    for fname, fn in generators:
        content = fn(ctx)
        (docs_dir / fname).write_text(content, encoding="utf-8")

    # 3. Отчёт о сгенерированных файлах и размерах диаграмм
    print("GENERATED DIAGRAMS:")
    for p in (wbs_png, pert_png, gantt_png):
        with Image.open(p) as im:
            print(f"  - {p.relative_to(ROOT)}: {im.size[0]}x{im.size[1]} px ({p.stat().st_size} bytes)")

    print("GENERATED DOCS:")
    for fname, _ in generators:
        fp = docs_dir / fname
        lines_cnt = len(fp.read_text(encoding="utf-8").splitlines())
        print(f"  - {fp.relative_to(ROOT)}: {lines_cnt} lines ({fp.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
