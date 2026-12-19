#!/usr/bin/env python3
"""
Автопроверка сквозной непротиворечивости проекта (SSOT Guard):
- 20-25 листовых пакетов ИСР, каждый с оценкой и >= 1 покрывающей User Story
- Вся сумма трудоёмкости + буфер <= фонду рабочего времени команды
- Ресурсное расписание <= директивному сроку и <= 4 ч/день на каждого участника
- Отсутствие следов чужих шаблонов (Tumba, StroyService и т.п.)
- Неотрицательные резервы PERT и 0 на критическом пути
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

import yaml  # noqa: E402


def main() -> None:
    cfg = yaml.safe_load((ROOT / "pm" / "project_config.yaml").read_text(encoding="utf-8"))
    metrics = json.loads((ROOT / "pm" / "generated" / "metrics.json").read_text(encoding="utf-8"))

    errors: list[str] = []

    wps = metrics["work_packages"]
    if not (20 <= len(wps) <= 25):
        errors.append(f"Количество пакетов ИСР ({len(wps)}) вне диапазона 20–25.")

    wp_ids = {w["id"] for w in wps}
    covered_by_us = set()
    for us in cfg["user_stories"]:
        for wid in us["wbs_ids"]:
            if wid not in wp_ids:
                errors.append(f"{us['id']} ссылается на несуществующий пакет ИСР {wid}")
            covered_by_us.add(wid)

    missing_cov = sorted(wp_ids - covered_by_us)
    if missing_cov:
        errors.append(f"Не покрыты User Stories пакеты ИСР: {missing_cov}")

    # Проверка фонда и сроков
    b = metrics["budget"]
    c = metrics["calendar"]
    if b["total_with_buffer_hours"] > b["team_fund_hours"]:
        errors.append(
            f"Трудоёмкость с буфером ({b['total_with_buffer_hours']}ч) > фонда ({b['team_fund_hours']}ч)"
        )
    if c["scheduled_working_days"] > c["target_working_days"]:
        errors.append(
            f"Календарное расписание ({c['scheduled_working_days']}д) > целевого окончания И4 ({c['target_working_days']}д)"
        )
    if c["scheduled_working_days"] > c["directive_working_days"]:
        errors.append(
            f"Календарное расписание ({c['scheduled_working_days']}д) > директивного срока ({c['directive_working_days']}д)"
        )
    if c["pert_expected_days"] > c["directive_working_days"]:
        errors.append(
            f"Ожидаемая длина PERT ({c['pert_expected_days']}д) > директивного срока ({c['directive_working_days']}д)"
        )

    # Проверка отсутствия перегруза участников
    h_limit = float(cfg["project"]["hours_per_day_per_member"])
    for rs in metrics["role_summary"]:
        if rs["max_daily_hours"] > h_limit + 1e-6:
            errors.append(
                f"Ресурсный конфликт у {rs['id']}: {rs['max_daily_hours']} ч/день > {h_limit} ч/день"
            )

    # Проверка резервов
    for w in wps:
        if w["critical"] and (w["tf"] != 0 or w["ff"] != 0 or w["if"] != 0):
            errors.append(f"Критический пакет {w['id']} имеет ненулевой резерв!")
        if min(w["tf"], w["ff"], w["if"]) < 0:
            errors.append(f"Отрицательный резерв у пакета {w['id']}")

    # Проверка EVM
    evm_last = metrics["evm"][-1]
    if abs(evm_last["pv_cum_hours"] - b["bac_hours"]) > 0.1:
        errors.append(f"EVM PV_cum ({evm_last['pv_cum_hours']}) != BAC ({b['bac_hours']})")

    # Проверка отсутствия чужого копипаста и битых картинок в docs/
    docs_dir = ROOT / "docs"
    if docs_dir.exists():
        forbidden = ["Tumba", "СтройСервис", "StroyService", "мебельн"]
        for md in docs_dir.glob("*.md"):
            txt = md.read_text(encoding="utf-8", errors="ignore")
            for bad in forbidden:
                if bad.lower() in txt.lower():
                    errors.append(f"Найден запрещённый маркер '{bad}' в {md.name}")
            for rel_img in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", txt):
                if not rel_img.startswith("http") and not (docs_dir / rel_img).exists():
                    errors.append(f"Отсутствует изображение '{rel_img}', указанное в {md.name}")

    # Проверка манифеста GitHub Projects против EVM
    gh_path = ROOT / "pm" / "github_issues.json"
    if gh_path.exists():
        gh_issues = json.loads(gh_path.read_text(encoding="utf-8"))["issues"]
        for ev in metrics["evm"]:
            it_tasks = [t for t in gh_issues if t["iteration"] == ev["code"]]
            sum_p = round(sum(t["planned_hours"] for t in it_tasks), 2)
            sum_a = round(sum(t["actual_hours"] for t in it_tasks), 2)
            if abs(sum_p - ev["pv_hours"]) > 0.05:
                errors.append(f"Трекер {ev['code']}: сумма плановых часов ({sum_p}) != PV ({ev['pv_hours']})")
            if abs(sum_a - ev["ac_hours"]) > 0.05:
                errors.append(f"Трекер {ev['code']}: сумма фактических часов ({sum_a}) != AC ({ev['ac_hours']})")

    if errors:
        print("CONSISTENCY ERRORS:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    print("VERIFY OK: 0 ошибок непротиворечивости.")


if __name__ == "__main__":
    main()
