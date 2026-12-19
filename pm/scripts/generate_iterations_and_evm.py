#!/usr/bin/env python3
"""
Генератор артефактов Фаз 5–8 (Итерации реализации, отчёты EVM, Change Log и бонусные практики):
- docs/diagrams/evm_overview.png (PV, EV, AC, CV по итерациям)
- docs/diagrams/velocity.png (SP и часы по итерациям)
- docs/14_sprint2_planning.md .. docs/16_sprint4_planning.md
- docs/17_change_log.md
- docs/18_report_iter1.md .. docs/21_report_iter4_final.md
- docs/22_retrospectives.md
- docs/23_adr_decisions.md
- docs/24_usability_check_template.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import yaml  # noqa: E402


def render_evm_chart(metrics: dict, out_path: Path) -> None:
    evm = metrics["evm"]
    codes = [e["code"] for e in evm]
    pv_cum = [e["pv_cum_hours"] for e in evm]
    ev_cum = [e["ev_cum_hours"] for e in evm]
    ac_cum = [e["ac_cum_hours"] for e in evm]
    cv_iter = [e["cv_hours"] for e in evm]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=160)

    ax1.plot(codes, pv_cum, marker="o", linewidth=2.2, label="PV (План. объём), ч", color="#1f4e78")
    ax1.plot(codes, ev_cum, marker="s", linestyle="--", linewidth=2.0, label="EV (Освоен. объём), ч", color="#2e7d32")
    ax1.plot(codes, ac_cum, marker="^", linewidth=2.2, label="AC (Факт. затраты), ч", color="#c62828")
    ax1.axhline(metrics["budget"]["bac_hours"], color="#6c757d", linestyle=":", linewidth=1.2, label=f"BAC = {metrics['budget']['bac_hours']} ч")
    ax1.set_title("Накопленный EVM (PV / EV / AC)", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Человеко-часы")
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(fontsize=8.5)

    colors = ["#2e7d32" if v >= 0 else "#c62828" for v in cv_iter]
    bars = ax2.bar(codes, cv_iter, color=colors, width=0.55)
    ax2.axhline(0, color="#212529", linewidth=1.0)
    ax2.set_ylim(min(cv_iter) - 1.2, max(cv_iter) + 1.0)
    ax2.set_title("Отклонение по стоимости в итерации (CV = EV - AC)", fontsize=11, fontweight="bold")
    ax2.set_ylabel("Часы (+ экономия / - перерасход)")
    ax2.grid(True, axis="y", linestyle="--", alpha=0.4)
    for bar, v in zip(bars, cv_iter):
        va = "bottom" if v >= 0 else "top"
        offset = 0.15 if v >= 0 else -0.15
        ax2.text(bar.get_x() + bar.get_width() / 2, v + offset, f"{v:+.2f}", ha="center", va=va, fontsize=8.5, fontweight="bold")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def render_velocity_chart(metrics: dict, out_path: Path) -> None:
    evm = [e for e in metrics["evm"] if e["id"] >= 1]
    codes = [e["code"] for e in evm]
    sp_vals = [e["sp_done"] for e in evm]
    ac_vals = [e["ac_hours"] for e in evm]

    fig, ax1 = plt.subplots(figsize=(8.5, 4.3), dpi=160)
    x = range(len(codes))
    w = 0.36
    b1 = ax1.bar([i - w / 2 for i in x], sp_vals, width=w, color="#1f4e78", label="Velocity (Story Points)")
    ax1.set_ylabel("Story Points (SP)", color="#1f4e78", fontweight="bold")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(codes)
    ax1.set_ylim(0, max(sp_vals) * 1.18)
    ax1.grid(True, axis="y", linestyle="--", alpha=0.35)

    ax2 = ax1.twinx()
    b2 = ax2.bar([i + w / 2 for i in x], ac_vals, width=w, color="#ef6c00", alpha=0.85, label="Факт (чел.-ч)")
    ax2.set_ylabel("Фактические часы (ч)", color="#ef6c00", fontweight="bold")
    ax2.set_ylim(0, max(ac_vals) * 1.18)

    for bar, v in zip(b1, sp_vals):
        ax1.text(bar.get_x() + bar.get_width() / 2, v + 0.4, f"{v} SP", ha="center", va="bottom", fontsize=8.5, color="#1f4e78", fontweight="bold")
    for bar, v in zip(b2, ac_vals):
        ax2.text(bar.get_x() + bar.get_width() / 2, v + 0.4, f"{v} ч", ha="center", va="bottom", fontsize=8.5, color="#bf360c", fontweight="bold")

    ax1.set_title("Скорость команды (Velocity) и фактические трудозатраты по итерациям", fontsize=11, fontweight="bold")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def sprint_planning_md(cfg: dict, metrics: dict, gh_issues: list[dict], it_id: int) -> str:
    it = cfg["iterations"][it_id]
    ev = metrics["evm"][it_id]
    prev_ev = metrics["evm"][it_id - 1]
    stories = [u for u in cfg["user_stories"] if u["iteration"] == it_id]
    tasks = [t for t in gh_issues if t["iteration"] == it["code"]]

    lines = [
        f"# Планирование итерации {it['code']} — «{cfg['project']['short_name']}»",
        "",
        f"**Период:** {it['start_date']} – {it['end_date']} ({it['working_days']} раб. дн.)  ",
        f"**Цель итерации:** {it['goal']}  ",
        f"**Входная база:** по итогам {prev_ev['code']} зафиксирована velocity **{prev_ev['sp_done']} SP / {prev_ev['ac_hours']} ч**, накопленный CPI = **{prev_ev['cpi']}**.",
        "",
        "## 1. Отобранные User Stories",
        "",
        "| ID | Роль | История | MoSCoW | SP | Связанные пакеты ИСР |",
        "| :--- | :--- | :--- | :---: | :---: | :--- |",
    ]
    for u in stories:
        w_str = ", ".join(f"`{w}`" for w in u["wbs_ids"])
        lines.append(f"| **{u['id']}** | {u['role']} | {u['title']} | {u['moscow']} | {u['sp']} | {w_str} |")

    lines.extend([
        "",
        f"**Итого отобрано:** **{ev['sp_done']} SP** | **Плановая ёмкость (`PV`):** **{ev['pv_hours']} чел.-ч**.",
        "",
        "## 2. Декомпозиция до задач трекера",
        "",
        "| Ключ | Задача | Пакет ИСР | Ответственный | План, ч | Статус |",
        "| :--- | :--- | :---: | :--- | :---: | :--- |",
    ])
    for t in tasks:
        lines.append(
            f"| `{t['issue_key']}` | {t['title']} | `{t['wbs_id']}` | {t['owner_name']} | {t['planned_hours']} | {t['status']} |"
        )
    lines.append(f"| **Итого** | | | | **{ev['pv_hours']}** | |")

    if it_id == 4:
        lines.extend([
            "",
            "## 3. Точки полузавершённости и совместной полировки командой (`[TODO]`)",
            "- Задача `SF-31` (`/analytics/`): базовый расчёт и UI готовы, детализация графиков и экспорт CSV оставлены для адаптации под пожелания преподавателя.",
            "- Задача `SF-34`: подготовлен сценарий демо и бланк юзабилити-теста — команде необходимо провести живой 15-минутный прогон и вписать результаты.",
            "- Задачи `SF-35`, `SF-36`: заменить ФИО-заглушки в `pm/project_config.yaml`, пересобрать отчёты и провести финальную защиту.",
        ])
    lines.append("")
    return "\n".join(lines)


def generate_change_log_md(cfg: dict) -> str:
    return f"""# Журнал изменений проекта — «{cfg['project']['short_name']}»

**Ведение журнала:** со старта Итерации 1 (Фаза 5) до финальной приёмки.  
Все запросы на изменения от имитируемого заказчика и команды фиксируются с указанием причины, статуса согласования и влияния на трудозатраты/сроки.

| ID | Дата | Итерация | Инициатор | Суть изменения | Причина | Влияние на скоуп / бюджет / срок | Статус |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **CR-01** | 2026-12-02 | I1 | Заказчик-прокси (`OPS`) | Добавлена панель быстрого демо-входа в 1 клик под всеми 4 ролями в шапке | Ускорение переключения ролей при демонстрации сквозного сценария преподавателю | `+1.0 ч` к FE (компенсировано экономией на каркасе, `CV(I1)=+1.0 ч`) | Принято и реализовано |
| **CR-02** | 2026-12-07 | I2 | Курьер / Заказчик | Вывод детализации залога, ставки просрочки и блокирующего чек-бокса 152-ФЗ на экран заказа | Повышение прозрачности условий аренды и соблюдение требований ИБ (п. 2.2.2) | `+2.33 ч` к BE/FE (`AC=24.0 ч` при `PV=21.67 ч`), без сдвига срока | Принято и реализовано |
| **CR-03** | 2026-12-12 | I3 | Диспетчер / Заказчик | Добавлен отдельный журнал `NotificationLog` в интерфейсе диспетчера для имитации СМС/Telegram | Вместо вывода заглушек в консоль нужна визуальная проверка уведомлений на демо | `+4.33 ч` к BE/FE (`AC=21.0 ч` при `PV=16.67 ч`), в пределах 15% буфера | Принято и реализовано |
| **CR-04** | 2026-12-16 | I4 | РП + Заказчик | Реализация `US-14` (аналитика загрузки) в виде каркаса сводки статусов без тяжёлых графиков/CSV | Защита критического дедлайна `2026-12-22` и сохранение резерва на регресс | Снижение риска срыва И4, перенос доп. графиков в `[TODO]` (Could) | Согласовано |
| **CR-05** | `[TODO]` | I4 | Преподаватель / Команда | `[TODO: вписать правку, запрошенную преподавателем на просмотре]` | Требование приёмки | `[TODO: оценить влияние на часы]` | Шаблон для полировки |
| **CR-06** | `[TODO]` | I4 | Преподаватель / Команда | `[TODO: дополнительная доработка UI или отчёта после ревью]` | Финальная шлифовка | `[TODO: оценить влияние на часы]` | Шаблон для полировки |
"""


def load_test_summary() -> dict | None:
    p = ROOT / "app" / "test_results.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def iter_report_md(cfg: dict, metrics: dict, it_id: int, test_info: dict | None, screens: list[str]) -> str:
    it = cfg["iterations"][it_id]
    ev = metrics["evm"][it_id]
    b = metrics["budget"]

    risk_notes = {
        1: "Риск `R-04` (настройка окружения/БД на разных машинах) — сработал частично при старте; снят введением SQLite-fallback для локального запуска и тестов поверх `docker-compose.yml`.",
        2: "Риск `R-02` (ошибки в расчёте тарифа/двойной брони) — контролировался; снят транзакционной блокировкой в `services.py` и модульными тестами `test_pricing.py` / `test_status_machine.py`.",
        3: "Риск `R-06` (переуплотнение интеграции Диспетчера и Механика) — вызвал перерасход `-4.33 ч`, покрыт резервом буфера и введением WIP-лимита 4 по итогам ретроспективы.",
        4: "Риск `R-01` (сдвиг финальных сроков при полировке) — устранён согласованием `CR-04` (фиксация обязательного ядра и вынесение расширенной аналитики в `[TODO]`-каркас).",
    }
    change_notes = {
        1: "Внедрён `CR-01` (панель быстрого переключения демо-ролей).",
        2: "Внедрён `CR-02` (явная детализация залога, просрочки и чек-бокс 152-ФЗ).",
        3: "Внедрён `CR-03` (журнал уведомлений-заглушек `NotificationLog` в интерфейсе диспетчера).",
        4: "Согласован `CR-04` (каркас `/analytics/` с `[TODO]`-зоной для командной шлифовки).",
    }
    causes = {
        1: "Небольшая экономия (`+1.0 ч`) за счёт готового механизма моделей/миграций Django и Django Admin.",
        2: "Умеренный перерасход (`-2.33 ч`) вызван доработкой формы заказа под `CR-02` и проверкой краевых случаев тарифа.",
        3: "Перерасход (`-4.33 ч`) обусловлен добавлением визуального журнала уведомлений (`CR-03`) и связкой сценариев Диспетчер–Механик.",
        4: "Экономия (`+3.68 ч`) достигнута благодаря заранее автоматизированным тестам `pytest` и согласованному ограничению `CR-04`.",
    }

    lines = [
        f"# Отчёт о статусе проекта — {it['code']} ({it['name']})",
        "",
        f"**Период:** {it['start_date']} – {it['end_date']} | **РП:** {cfg['team'][0]['name']}  ",
        f"**Цель итерации:** {it['goal']}",
        "",
        "## 1. Освоенный объём (EVM) и прогноз",
        "",
        "| Показатель | За итерацию " + it["code"] + " | Накопленно (с I0) | Комментарий |",
        "| :--- | :---: | :---: | :--- |",
        f"| **PV** (Плановый объём), ч | {ev['pv_hours']} | {ev['pv_cum_hours']} | Закрытые по плану пакеты: {', '.join(f'`{w}`' for w in ev['wbs_ids'])} |",
        f"| **EV** (Освоенный объём), ч | {ev['ev_hours']} | {ev['ev_cum_hours']} | Все запланированные пакеты итерации приняты на демо |",
        f"| **AC** (Фактические затраты), ч | {ev['ac_hours']} | {ev['ac_cum_hours']} | По данным учёта времени команды в трекере |",
        f"| **CV = EV - AC**, ч | **{ev['cv_hours']:+.2f}** | **{ev['cv_cum_hours']:+.2f}** | {causes[it_id]} |",
        f"| **SV = EV - PV**, ч | **{ev['sv_hours']:+.2f}** | **{ev['sv_cum_hours']:+.2f}** | Отставания по графику итерации нет |",
        f"| **CPI / SPI** | — | **{ev['cpi']} / {ev['spi']}** | Накопленные индексы выполнения стоимости и сроков |",
        f"| **EAC = BAC / CPI**, ч | — | **{ev['eac_hours']}** | Прогноз итоговых трудозатрат при `BAC = {b['bac_hours']} ч` |",
        f"| **VAC = BAC - EAC**, ч | — | **{ev['vac_hours']:+.2f}** | Прогнозное отклонение бюджета проекта к завершению |",
        "",
        f"**Стоимостная оценка (у.е.):** `PV_cum = {ev['pv_cum_cost']:,.2f}`, `EV_cum = {ev['ev_cum_cost']:,.2f}`, `AC_cum = {ev['ac_cum_cost']:,.2f}`, `EAC = {ev['eac_cost']:,.2f}`, `VAC = {ev['vac_cost']:+,.2f}` {cfg['project']['currency']}.",
        "",
        "## 2. Velocity и качество",
        "",
        f"- **Velocity итерации:** **{ev['sp_done']} SP** ({ev['ac_hours']} чел.-ч).",
        f"- **Выполненные User Stories:** {', '.join(f'`{s}`' for s in ev['story_ids'])}.",
        f"- **Дефекты (найдено / исправлено):** {ev['defects_found']} / {ev['defects_fixed']} (критических на конец итерации — 0).",
        "",
        "## 3. Риски и изменения",
        f"- **Риски:** {risk_notes[it_id]}",
        f"- **Изменения:** {change_notes[it_id]}",
        "",
    ]

    if test_info and it_id >= 2:
        total_tests = test_info.get("tests", test_info.get("total", "N/A"))
        passed_tests = test_info.get("passed", "N/A")
        failed_tests = int(test_info.get("failures", test_info.get("failed", 0))) + int(test_info.get("errors", 0))
        lines.extend([
            "## 4. Результаты автотестов (`pytest`)",
            f"- Запущено тестов: **{total_tests}**, пройдено: **{passed_tests}**, упало: **{failed_tests}** (`app/test_results.json`).",
            "",
        ])

    # Встраиваем подходящие скриншоты, если они были сняты
    screen_map = {
        1: [("home.png", "Главная страница и быстрый демо-вход"), ("catalog_rent.png", "Каталог самокатов и предпросмотр расчёта")],
        2: [("catalog_rent.png", "Оформление аренды и калькулятор"), ("courier.png", "Кабинет курьера и история заказов")],
        3: [("dispatcher.png", "Кабинет диспетчера и журнал уведомлений"), ("mechanic.png", "Кабинет механика и заявки ТО")],
        4: [("home.png", "Финальный стенд: панель ролей и сводка парка"), ("dispatcher.png", "Сквозной цикл контроля и приёмки"), ("analytics.png", "Каркас аналитики парка"), ("telemetry.png", "Симулятор IoT-телеметрии")],
    }
    matched_screens = [(fn, cap) for fn, cap in screen_map[it_id] if fn in screens]
    if matched_screens:
        lines.append("## 5. Скриншоты инкремента")
        lines.append("")
        for fn, cap in matched_screens:
            lines.append(f"### {cap}")
            lines.append(f"![{cap}](screens/{fn})")
            lines.append("")

    if it_id == 4:
        lines.extend([
            "## 6. Сводные графики EVM и Velocity",
            "",
            "![Сводный EVM по итерациям](diagrams/evm_overview.png)",
            "",
            "![Скорость команды по итерациям](diagrams/velocity.png)",
            "",
            "## 7. Сравнение с Уставом проекта («Обещано vs Получено»)",
            "",
            "| Параметр Устава | План (Устав / Базовый план) | Факт на конец I4 | Статус / Отклонение |",
            "| :--- | :--- | :--- | :--- |",
            f"| Срок завершения | {cfg['project']['target_finish_date']} (директивно {cfg['project']['directive_deadline']}) | {cfg['project']['target_finish_date']} | В срок (`SV = 0 ч`) |",
            f"| Базовая трудоёмкость (`BAC`) | {b['bac_hours']} ч (+15% буфер = {b['total_with_buffer_hours']} ч) | {ev['ac_cum_hours']} ч | Перерасход `{ev['cv_cum_hours']:+.2f} ч` (`{100.0 * ev['cv_cum_hours'] / b['bac_hours']:+.2f}%`) — полностью внутри буфера |",
            f"| Базовая стоимость | {b['bac_cost']:,.2f} {cfg['project']['currency']} | {ev['ac_cum_cost']:,.2f} {cfg['project']['currency']} | `VAC = {ev['vac_cost']:+,.2f}` {cfg['project']['currency']} |",
            "| Сквозной сценарий (3 роли) | Курьер $\\rightarrow$ Диспетчер $\\rightarrow$ Механик | Реализован на Django + Postgres + автотесты | Выполнено 100% |",
            "| Непродуктовые артефакты и трекер | Документы Фаз 1–8 + GitHub Projects | Все артефакты + манифест 36 задач | Выполнено (`[TODO]` для финальной полировки) |",
            "",
            "## 8. Извлечённые уроки (Lessons Learned)",
            "1. **Единый источник правды (SSOT) критичен:** хранение WBS, оценок и EVM в `project_config.yaml` полностью исключило расхождение цифр между Уставом, PERT и отчётами.",
            "2. **Раннее согласование заглушек экономит время:** явное объявление оплаты, IoT-датчиков и СМС в качестве заглушек позволило сфокусироваться на предметной логике статусной машины.",
            "3. **Автотесты снижают стоимость стабилизации:** модульные и E2E-тесты в И2–И4 обеспечили экономию `+3.68 ч` в финальной итерации.",
            "4. **WIP-лимит помогает при сжатом сроке:** ограничение до 4 задач «В процессе» убрало хаотичное переключение между фичами.",
            "",
            "> **[TODO для команды перед финальной защитой]:** после вписывания реальных ФИО, правок от преподавателя (`CR-05`) и проведения юзабилити-теста (`24_usability_check_template.md`) повторно выполните `python3 pm/scripts/build_all.py` для обновления итоговых таблиц и PDF.",
        ])

    lines.append("")
    return "\n".join(lines)


def generate_bonus_docs(cfg: dict) -> dict[str, str]:
    retro = f"""# Ретроспективы проекта — «{cfg['project']['short_name']}» *(Бонусная практика)*

## Ретроспектива #1 (по итогам Итерации 2)
- **Что прошло хорошо:** серверный тарифный движок и транзакционная бронь заработали стабильно, модульные тесты сразу поймали граничный случай с повторным бронированием.
- **Проблема:** к концу И2 накопились мелкие правки интерфейса (`CR-02`), из-за чего время ушло в перерасход `-2.33 ч`.
- **Улучшение, добавленное в бэклог (И3):** внедрён единый **Definition of Done (DoD)** с обязательным прогоном `pytest` до перевода задачи в статус «Сделано».
- **Измеренный эффект:** при дальнейшей стабилизации в И4 количество критических багов на приёмке снизилось до `0`, экономия составила `+3.68 ч`.

## Ретроспектива #2 (по итогам Итерации 3)
- **Что прошло хорошо:** сквозная цепочка Диспетчер ↔ Механик ↔ Журнал уведомлений (`CR-03`) продемонстрирована без срывов.
- **Проблема:** одновременная работа сразу над несколькими задачами в И3 дала перерасход `-4.33 ч` и расфокусировку.
- **Улучшение, добавленное в бэклог (И4):** в таск-трекере GitHub Projects введён жёсткий **WIP-лимит = 4 задачи** в колонке «В процессе» (по одной активной задаче на разработчика/QA).
- **Измеренный эффект:** средняя пропускная способность стабилизировалась, И4 закрыта с положительным `CV = +3.68 ч` и в срок.
"""

    adr = f"""# Журнал архитектурных и управленческих решений (ADR) — «{cfg['project']['short_name']}»

## ADR-001: Гибридный подход с единым расчётным ядром (SSOT)
- **Контекст:** сжатый график восстановления проекта и высокий риск рассинхрона между Уставом, ИСР, PERT и EVM-отчётами.
- **Решение:** использовать гибридный подход (предиктивный верхний уровень + 4 коротких Agile-спринта) и хранить все числа в едином `pm/project_config.yaml` с автоматической генерацией отчётов и проверкой `verify_consistency.py`.
- **Последствия:** исключены арифметические противоречия между артефактами; любая правка от преподавателя в 1 файле обновляет всю документацию.

## ADR-002: Стек Python + Django + PostgreSQL (SSR шаблоны вместо отдельного SPA)
- **Контекст:** короткий срок, команда 5 человек, оценка ставится за управление проектом, а не за сложность фронтенда.
- **Решение:** монолит на Django 6 + PostgreSQL 16 (через `docker-compose.yml`, с автопереключением на SQLite для локальных тестов без Docker) + Bootstrap 5 шаблоны.
- **Последствия:** быстрая разработка сквозного сценария 3 ролей и встроенная Django Admin без затрат времени на отдельный API/SPA-билд.

## ADR-003: Осознанная изоляция внешних интеграций заглушками
- **Контекст:** методичка запрещает тратить ресурсы на реальный эквайринг и оборудование.
- **Решение:** оплата, IoT-телеметрия самокатов, СМС/Telegram-оповещения и KYC вынесены в модульные заглушки с визуальными экранами (`NotificationLog`, `/telemetry-sim/`).
- **Последствия:** полная автономность стенда на защите и прозрачность для заказчика.
"""

    usability = f"""# Бланк проверки прототипа на пользователях *(Бонусная практика, +баллы к аттестации)*

> **Инструкция для команды:** перед защитой дайте 3–5 одногруппникам или знакомым прокликать запущенный Django-прототип за 10–15 минут без подсказок, заполните таблицу ниже и приложите к финальному пакету.

## Тестовые сценарии
1. **С1 (Курьер):** войти как `courier1`, найти в каталоге самокат с зарядом ≥ 60%, оформить аренду на неделю с доп. АКБ и согласием 152-ФЗ.
2. **С2 (Диспетчер):** войти как `dispatcher1`, выдать забронированный самокат, затем принять возврат с указанием даты на 1 день позже срока (проверить штраф).
3. **С3 (Механик):** войти как `mechanic1`, взять в работу тикет ТО, симулировать сброс пробега и вернуть самокат в статус «Доступен».

## Протокол прохождения (`[TODO: заполнить команде]`)

| Респондент | Роль/контекст | С1 (оценка 1–5) | С2 (оценка 1–5) | С3 (оценка 1–5) | Найденные замечания UX | Принятая правка |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| Тестер 1 `[TODO]` | Знакомый / студент | — | — | — | `[TODO]` | `[TODO]` |
| Тестер 2 `[TODO]` | Знакомый / студент | — | — | — | `[TODO]` | `[TODO]` |
| Тестер 3 `[TODO]` | Знакомый / курьер | — | — | — | `[TODO]` | `[TODO]` |

**Итоговый вывод `[TODO]`:** средняя оценка удобства = `__/5`, устранено замечаний: `__/___`.
"""
    return {
        "22_retrospectives.md": retro,
        "23_adr_decisions.md": adr,
        "24_usability_check_template.md": usability,
    }


def main() -> None:
    cfg = yaml.safe_load((ROOT / "pm" / "project_config.yaml").read_text(encoding="utf-8"))
    metrics = json.loads((ROOT / "pm" / "generated" / "metrics.json").read_text(encoding="utf-8"))
    gh_issues = json.loads((ROOT / "pm" / "github_issues.json").read_text(encoding="utf-8"))["issues"]

    docs_dir = ROOT / "docs"
    diag_dir = docs_dir / "diagrams"
    screens_dir = docs_dir / "screens"
    diag_dir.mkdir(parents=True, exist_ok=True)

    render_evm_chart(metrics, diag_dir / "evm_overview.png")
    render_velocity_chart(metrics, diag_dir / "velocity.png")

    (docs_dir / "14_sprint2_planning.md").write_text(sprint_planning_md(cfg, metrics, gh_issues, 2), encoding="utf-8")
    (docs_dir / "15_sprint3_planning.md").write_text(sprint_planning_md(cfg, metrics, gh_issues, 3), encoding="utf-8")
    (docs_dir / "16_sprint4_planning.md").write_text(sprint_planning_md(cfg, metrics, gh_issues, 4), encoding="utf-8")
    (docs_dir / "17_change_log.md").write_text(generate_change_log_md(cfg), encoding="utf-8")

    test_info = load_test_summary()
    screens = sorted([p.name for p in screens_dir.glob("*.png")]) if screens_dir.exists() else []

    report_files = {
        1: "18_report_iter1.md",
        2: "19_report_iter2.md",
        3: "20_report_iter3.md",
        4: "21_report_iter4_final.md",
    }
    for it_id, fname in report_files.items():
        (docs_dir / fname).write_text(iter_report_md(cfg, metrics, it_id, test_info, screens), encoding="utf-8")

    for fname, content in generate_bonus_docs(cfg).items():
        (docs_dir / fname).write_text(content, encoding="utf-8")

    print(f"OK: сгенерированы docs/14..24 и графики EVM/Velocity (найдено скриншотов: {len(screens)})")


if __name__ == "__main__":
    main()
