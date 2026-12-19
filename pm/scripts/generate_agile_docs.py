#!/usr/bin/env python3
"""
Генератор артефактов Фазы 4 (Нулевой спринт):
- docs/diagrams/story_map.png (визуальная карта историй по ролям и релизам/итерациям)
- docs/10_story_map.md (Story Map + матрица 100% покрытия пакетов ИСР)
- docs/11_product_backlog.md (Бэклог продукта: MoSCoW + RICE + план 4 итераций)
- docs/12_environment_setup.md (Регламент настройки окружения и GitHub Projects)
- docs/13_sprint1_planning.md (Планирование I1: протокол покера планирования + декомпозиция)
"""
from __future__ import annotations

import json
import sys
import textwrap
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as patches  # noqa: E402
import yaml  # noqa: E402


def render_story_map_png(cfg: dict, out_path: Path) -> None:
    roles = ["Курьер", "Диспетчер парка", "Механик сервиса", "Администратор", "Проектная команда"]
    by_role_iter: dict[str, dict[int, list[dict]]] = {r: defaultdict(list) for r in roles}
    for us in cfg["user_stories"]:
        by_role_iter[us["role"]][us["iteration"]].append(us)

    iters = [0, 1, 2, 3, 4]
    iter_labels = {
        0: "I0: Подготовка\n(Фазы 1–4)",
        1: "I1: Каталог и роли\n(Фаза 5)",
        2: "I2: Аренда курьера\n(Фаза 6)",
        3: "I3: Диспетчер и ТО\n(Фаза 7)",
        4: "I4: Тесты и сдача\n(Фаза 8)",
    }

    fig, ax = plt.subplots(figsize=(16, 9.5), dpi=160)
    ax.set_xlim(0, 6.2)
    ax.set_ylim(0, 6.0)
    ax.axis("off")

    ax.text(
        3.1, 5.75,
        f"Story Map продукта «{cfg['project']['short_name']}» (по ролям и итерациям)",
        ha="center", va="center", fontsize=14, fontweight="bold", color="#1a2533",
    )

    col_w = 1.0
    x_start = 1.15
    # Заголовки колонок (итерации)
    for c_idx, it_id in enumerate(iters):
        x = x_start + c_idx * col_w
        rect = patches.FancyBboxPatch(
            (x + 0.03, 5.05), col_w - 0.06, 0.45,
            boxstyle="round,pad=0.02", facecolor="#1f4e78", edgecolor="none",
        )
        ax.add_patch(rect)
        ax.text(x + col_w / 2, 5.275, iter_labels[it_id], ha="center", va="center", color="white", fontsize=9, fontweight="bold")

    moscow_colors = {
        "Must": "#d9ead3",
        "Should": "#fff2cc",
        "Could": "#cfe2f3",
    }

    # Строки по ролям
    row_h = 0.96
    for r_idx, role in enumerate(roles):
        y = 4.0 - r_idx * row_h
        role_box = patches.FancyBboxPatch(
            (0.05, y + 0.05), 1.05, row_h - 0.12,
            boxstyle="round,pad=0.02", facecolor="#eef3f8", edgecolor="#8faadc", linewidth=1.0,
        )
        ax.add_patch(role_box)
        ax.text(0.575, y + row_h / 2, role, ha="center", va="center", fontsize=9.5, fontweight="bold", color="#1a2533")

        for c_idx, it_id in enumerate(iters):
            x = x_start + c_idx * col_w
            cell_bg = patches.Rectangle(
                (x + 0.03, y + 0.05), col_w - 0.06, row_h - 0.12,
                facecolor="#fafafa", edgecolor="#e0e4ea", linewidth=0.8,
            )
            ax.add_patch(cell_bg)
            stories = by_role_iter[role][it_id]
            if stories:
                card_h = (row_h - 0.18) / max(len(stories), 1)
                for s_i, us in enumerate(stories):
                    cy = y + row_h - 0.10 - (s_i + 1) * card_h
                    fc = moscow_colors.get(us["moscow"], "#f4cccc")
                    card = patches.FancyBboxPatch(
                        (x + 0.06, cy + 0.02), col_w - 0.12, card_h - 0.04,
                        boxstyle="round,pad=0.01", facecolor=fc, edgecolor="#7f8c8d", linewidth=0.6,
                    )
                    ax.add_patch(card)
                    wrapped = textwrap.fill(us["title"], width=26, max_lines=2, placeholder="...")
                    ax.text(
                        x + col_w / 2, cy + card_h / 2,
                        f"{us['id']} ({us['sp']} SP)\n{wrapped}",
                        ha="center", va="center", fontsize=6.4, color="#1a2533",
                    )

    # Легенда
    legend_items = [
        patches.Patch(facecolor="#d9ead3", edgecolor="#7f8c8d", label="Must"),
        patches.Patch(facecolor="#fff2cc", edgecolor="#7f8c8d", label="Should"),
        patches.Patch(facecolor="#cfe2f3", edgecolor="#7f8c8d", label="Could"),
    ]
    ax.legend(handles=legend_items, loc="lower center", ncol=3, frameon=False, fontsize=9)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def generate_story_map_md(cfg: dict, metrics: dict) -> str:
    stories = cfg["user_stories"]
    wps = {w["id"]: w for w in metrics["work_packages"]}
    cov: dict[str, list[str]] = defaultdict(list)
    for us in stories:
        for wid in us["wbs_ids"]:
            cov[wid].append(us["id"])

    lines = [
        f"# Story Map продукта «{cfg['project']['short_name']}»",
        "",
        f"**Проект:** {cfg['project']['name']}  ",
        f"**Фаза:** Фаза 4 (Нулевой спринт) | **РП:** {cfg['team'][0]['name']}",
        "",
        "## 1. Назначение и визуальная карта",
        "",
        "Story Map систематизирует пользовательские пути по ролям системы и связывает каждую историю с листовыми пакетами ИСР для последующего расчёта освоенного объёма (EV) в отчётах по итерациям.",
        "",
        "![Story Map продукта](diagrams/story_map.png)",
        "",
        "## 2. Реестр пользовательских историй по ролям",
        "",
    ]

    roles_order = ["Курьер", "Диспетчер парка", "Механик сервиса", "Администратор", "Проектная команда"]
    for role in roles_order:
        role_stories = [u for u in stories if u["role"] == role]
        lines.append(f"### Роль: {role}")
        lines.append("")
        lines.append("| ID | Пользовательская история | Приоритет | SP | Итерация | Пакеты ИСР | Критерий приёмки |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :--- | :--- |")
        for u in role_stories:
            w_str = ", ".join(f"`{w}`" for w in u["wbs_ids"])
            lines.append(
                f"| **{u['id']}** | {u['title']} | {u['moscow']} | {u['sp']} | I{u['iteration']} | {w_str} | {u['acceptance']} |"
            )
        lines.append("")

    lines.extend([
        "## 3. Матрица трассируемости: 100% покрытие ИСР историями",
        "",
        "Проверка: все **25 листовых пакетов ИСР** связаны минимум с одной историей (`verify_consistency.py`). Пакеты учитываются в базовой стоимости (`BAC`) ровно один раз, без двойного счёта.",
        "",
        "| Пакет ИСР | Наименование пакета | План, ч | Покрывающие User Stories | Итерация завершения |",
        "| :--- | :--- | :---: | :--- | :---: |",
    ])
    for wid in sorted(wps.keys()):
        w = wps[wid]
        us_str = ", ".join(f"`{x}`" for x in cov[wid])
        lines.append(f"| `{wid}` | {w['title']} | {w['e_hours']} | {us_str} | I{w['iteration']} |")

    lines.append("")
    return "\n".join(lines)


def generate_backlog_md(cfg: dict, metrics: dict, gh_issues: list[dict]) -> str:
    stories = sorted(cfg["user_stories"], key=lambda x: (-x["rice"], x["iteration"], x["id"]))
    evm_by_id = {e["id"]: e for e in metrics["evm"]}
    b = metrics["budget"]

    lines = [
        f"# Бэклог продукта и планирование итераций — «{cfg['project']['short_name']}»",
        "",
        f"**Трекер проекта:** {cfg['project']['tracker_name']} (локальный манифест `pm/github_issues.json` и `pm/github_project_board.csv`)  ",
        f"**Базовый объём (`BAC`):** {b['bac_hours']} чел.-ч / {b['bac_cost']:,.2f} {cfg['project']['currency']} (+15% буфер = {b['total_with_buffer_hours']} чел.-ч)",
        "",
        "## 1. Методика приоритизации (MoSCoW + RICE)",
        "",
        "Истории оценены двумя дополняющими методами:",
        "- **MoSCoW:** `Must` (без этого сквозной сценарий невозможен), `Should` (повышает ценность на демо), `Could` (выполняется по остатку ресурса/как задел для доработки), `Won't` (исключено в рамках Устава — реальный эквайринг, IoT-железо, мобильное приложение, 1С).",
        "- **RICE (упорядочивание внутри приоритета):** взвешенная оценка охвата, влияния на сквозной сценарий, уверенности и трудоёмкости (приведена к шкале 0–100 для наглядной сортировки очереди).",
        "",
        "## 2. Приоритизированный бэклог продукта",
        "",
        "| Порядок | ID | Роль | История | MoSCoW | RICE | SP | Итерация | ИСР |",
        "| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for idx, u in enumerate(stories, 1):
        w_str = ", ".join(f"`{w}`" for w in u["wbs_ids"])
        lines.append(
            f"| {idx} | **{u['id']}** | {u['role']} | {u['title']} | {u['moscow']} | {u['rice']} | {u['sp']} | I{u['iteration']} | {w_str} |"
        )

    lines.extend([
        "",
        "## 3. Нарезка на 4 ускоренные итерации и демо-инкременты",
        "",
        "| Итерация | Даты | Раб. дн. | План, ч (PV) | SP | Пакеты ИСР | Демонстрируемый заказчику результат |",
        "| :--- | :--- | :---: | :---: | :---: | :--- | :--- |",
    ])
    for it in cfg["iterations"]:
        ev = evm_by_id[it["id"]]
        w_str = ", ".join(f"`{w}`" for w in ev["wbs_ids"])
        lines.append(
            f"| **{it['code']}** — {it['name']} | {it['start_date']} – {it['end_date']} | {it['working_days']} | {ev['pv_hours']} | {ev['sp_done']} | {w_str} | {it['goal']} |"
        )

    lines.extend([
        "",
        "## 4. Детализация задач в таск-трекере (сводка по манифесту)",
        "",
        f"Все продуктовые истории и непродуктовые пакеты ИСР декомпозированы на **{len(gh_issues)} задач** (`SF-01`..`SF-{len(gh_issues):02d}`) в `pm/github_issues.json` со статусами `Бэклог`, `Сделать`, `В процессе` (WIP-лимит 4), `Сделано`, `Сдано / Принято` и обязательной фиксацией фактических часов.",
        "",
        "| Статус в трекере | Кол-во задач | Примечание для доработки командой |",
        "| :--- | :---: | :--- |",
    ])
    counts: dict[str, int] = defaultdict(int)
    for gi in gh_issues:
        counts[gi["status"]] += 1
    for st in ["Сдано / Принято", "Сделано", "В процессе", "Сделать", "Бэклог"]:
        if counts[st]:
            note = "Завершено по плану ускоренной сдачи" if st in ("Сдано / Принято", "Сделано") else "Оставлено под совместную полировку с командой перед защитой"
            lines.append(f"| {st} | {counts[st]} | {note} |")

    lines.append("")
    return "\n".join(lines)


def generate_env_setup_md(cfg: dict) -> str:
    team_rows = "\n".join(
        f"| {m['id']} | {m['name']} | {m['role']} | {m['github']} | Admin / Maintainer |"
        for m in cfg["team"]
    )
    return f"""# Регламент настройки рабочего окружения — «{cfg['project']['short_name']}»

**Фаза:** Фаза 4 (Нулевой спринт) | **Ответственный:** {cfg['team'][4]['name']}  
**Репозиторий:** `{cfg['project']['repo_url']}` *(временное имя до финального переименования)*

## 1. Участники и доступы к инфраструктуре

| Роль-ID | Участник (заглушка) | Зона ответственности | GitHub аккаунт | Права в репо и трекере |
| :--- | :--- | :--- | :--- | :--- |
{team_rows}

## 2. Локальный стенд (Docker Compose + PostgreSQL 16 + Django)

1. Клонирование репозитория и переход в директорию приложения:
   ```bash
   git clone {cfg['project']['repo_url']}.git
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
- **5 статусов:** `Бэклог` $\\rightarrow$ `Сделать` $\\rightarrow$ `В процессе` *(WIP-лимит = 4)* $\\rightarrow$ `Сделано` $\\rightarrow$ `Сдано / Принято`.
- **Кастомные поля:** `Итерация` (`I0`..`I4`), `Пакет ИСР`, `SP`, `План (ч)`, `Факт (ч)`, `Приоритет`, `Ответственный (роль)`.
- **Автозаливка манифеста:** `python3 pm/scripts/setup_github_project.py --owner <LOGIN> --repo <REPO>`.

## 4. Чек-лист готовности окружения (выполнено в I0)
- [x] Инициализирован Git-репозиторий и структура каталогов `app/`, `pm/`, `docs/`.
- [x] Подготовлен `docker-compose.yml` с PostgreSQL 16 и переменными `.env.example`.
- [x] Настроен генератор демо-данных `seed_demo` (3 хаба, 12 самокатов, 3 тарифа, 4 опции, 4 демо-аккаунта).
- [x] Подготовлен локальный манифест GitHub Projects (`pm/github_issues.json`, 36 задач).
"""


def generate_sprint1_md(cfg: dict, metrics: dict, gh_issues: list[dict]) -> str:
    i1_info = cfg["iterations"][1]
    ev1 = metrics["evm"][1]
    i1_stories = [u for u in cfg["user_stories"] if u["iteration"] == 1]
    i1_tasks = [t for t in gh_issues if t["iteration"] == "I1"]

    lines = [
        f"# Планирование первой итерации ({i1_info['code']}) — «{cfg['project']['short_name']}»",
        "",
        f"**Период итерации:** {i1_info['start_date']} – {i1_info['end_date']} ({i1_info['working_days']} рабочих дня)  ",
        f"**Плановая ёмкость (`PV`):** {ev1['pv_hours']} чел.-ч | **Цель:** {i1_info['goal']}",
        "",
        "## 1. Отобранные элементы бэклога продукта",
        "",
        "| ID | Роль | История | Приоритет | Пакеты ИСР | Итого, SP |",
        "| :--- | :--- | :--- | :---: | :--- | :---: |",
    ]
    for u in i1_stories:
        w_str = ", ".join(f"`{w}`" for w in u["wbs_ids"])
        lines.append(f"| **{u['id']}** | {u['role']} | {u['title']} | {u['moscow']} | {w_str} | {u['sp']} |")

    lines.extend([
        "",
        "## 2. Оценка методом покера планирования (Planning Poker)",
        "",
        "- **Инструмент:** ScrumPoker Online (`https://scrumpoker.online/`) — имитация в составе команды 5 человек.",
        "- **Колода:** модифицированный ряд Фибоначчи (`1, 2, 3, 5, 8, 13 SP`).",
        "- **Эталонная история (1–2 SP):** `US-01` (главная страница и быстрый демо-вход) принята как базовая точка отсчёта (`2 SP`).",
        "- **Порядок:** чтение критериев приёмки $\\rightarrow$ скрытое голосование $\\rightarrow$ обсуждение крайних оценок $\\rightarrow$ повторное голосование до консенсуса.",
        "",
        "| История | Раунд 1 (PM / BE / FE / QA / OPS) | Причина разброса | Раунд 2 (Консенсус) | Итог, SP |",
        "| :--- | :--- | :--- | :--- | :---: |",
        "| **US-01** *(эталон)* | 2 / 2 / 2 / 2 / 2 | Единогласно выбрана как эталонная простая связка UI+роли | 2 / 2 / 2 / 2 / 2 | **2** |",
        "| **US-02** *(каталог)* | 5 / 3 / 5 / 5 / 5 | Backend оценил выборку как 3, но Frontend и QA учли фильтры АКБ и статусов | 5 / 5 / 5 / 5 / 5 | **5** |",
        "| **US-17** *(каркас и сиды)* | 3 / 5 / 5 / 5 / 8 | OPS заложил риск Docker+Postgres на разных ОС; после шаблона SQLite-fallback пришли к 5 | 5 / 5 / 5 / 5 / 5 | **5** |",
        "",
        f"**Итого отобрано на Итерацию 1:** **{ev1['sp_done']} SP**.",
        "",
        "## 3. Декомпозиция до задач (Бэклог Итерации 1)",
        "",
        "| Ключ | Задача | Пакет ИСР | Истории | Ответственный | План, ч | Статус |",
        "| :--- | :--- | :---: | :--- | :--- | :---: | :--- |",
    ])
    for t in i1_tasks:
        us_str = ", ".join(t["story_ids"])
        lines.append(
            f"| `{t['issue_key']}` | {t['title']} | `{t['wbs_id']}` | {us_str} | {t['owner_name']} | {t['planned_hours']} | {t['status']} |"
        )
    lines.extend([
        f"| **Итого** | | | | | **{ev1['pv_hours']}** | |",
        "",
        "## 4. Критерии завершения итерации (Demo Criteria)",
        "1. Локально и через Docker Compose поднимается Django-проект с применёнными миграциями.",
        "2. Выполнена команда `seed_demo` — в каталоге отображаются 12+ самокатов и 3 хаба.",
        "3. На странице логина/шапке работает переключение между демо-ролями (`courier1`, `dispatcher1`, `mechanic1`).",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    cfg = yaml.safe_load((ROOT / "pm" / "project_config.yaml").read_text(encoding="utf-8"))
    metrics = json.loads((ROOT / "pm" / "generated" / "metrics.json").read_text(encoding="utf-8"))
    gh_issues = json.loads((ROOT / "pm" / "github_issues.json").read_text(encoding="utf-8"))["issues"]

    docs_dir = ROOT / "docs"
    diag_dir = docs_dir / "diagrams"
    diag_dir.mkdir(parents=True, exist_ok=True)

    render_story_map_png(cfg, diag_dir / "story_map.png")
    (docs_dir / "10_story_map.md").write_text(generate_story_map_md(cfg, metrics), encoding="utf-8")
    (docs_dir / "11_product_backlog.md").write_text(generate_backlog_md(cfg, metrics, gh_issues), encoding="utf-8")
    (docs_dir / "12_environment_setup.md").write_text(generate_env_setup_md(cfg), encoding="utf-8")
    (docs_dir / "13_sprint1_planning.md").write_text(generate_sprint1_md(cfg, metrics, gh_issues), encoding="utf-8")

    print("OK: сгенерированы docs/10..13 и docs/diagrams/story_map.png")


if __name__ == "__main__":
    main()
