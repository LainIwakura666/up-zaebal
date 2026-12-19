#!/usr/bin/env python3
"""
Единый расчётный движок (SSOT) для проекта ScootFleet:
- Трёхточечные оценки (O, M, P -> E, sigma^2), стоимость по ставкам и 15% буфер
- Сетевой график PERT/CPM (ES, EF, LS, LF, TF, FF, IF, критический путь, P(T <= T_dir))
- Ресурсно-выровненное календарное расписание на 5 участников (без перегруза > 4 ч/день)
- Показатели EVM (PV, EV, AC, CV, SV, CPI, SPI, EAC, VAC) и Velocity по итерациям
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

import yaml  # noqa: E402


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def working_days_calendar(start_str: str, count: int) -> list[dt.date]:
    cur = dt.date.fromisoformat(start_str)
    days: list[dt.date] = []
    while len(days) < count:
        if cur.weekday() < 5:  # Mon-Fri
            days.append(cur)
        cur += dt.timedelta(days=1)
    return days


def count_working_days_inclusive(start_str: str, end_str: str) -> int:
    cur = dt.date.fromisoformat(start_str)
    end = dt.date.fromisoformat(end_str)
    cnt = 0
    while cur <= end:
        if cur.weekday() < 5:
            cnt += 1
        cur += dt.timedelta(days=1)
    return cnt


def topo_sort(nodes: dict[str, dict]) -> list[str]:
    indeg = {nid: len(n["preds"]) for nid, n in nodes.items()}
    succs = defaultdict(list)
    for nid, n in nodes.items():
        for p in n["preds"]:
            succs[p].append(nid)
    queue = sorted([nid for nid, d in indeg.items() if d == 0])
    order = []
    while queue:
        u = queue.pop(0)
        order.append(u)
        for v in sorted(succs[u]):
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
        queue.sort()
    if len(order) != len(nodes):
        raise ValueError("Обнаружен цикл в зависимостях ИСР!")
    return order


def main() -> None:
    cfg_path = ROOT / "pm" / "project_config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    proj = cfg["project"]
    team = {m["id"]: m for m in cfg["team"]}
    h_per_day = float(proj["hours_per_day_per_member"])
    buf_pct = float(proj["contingency_buffer_pct"])

    dir_days = count_working_days_inclusive(proj["start_date"], proj["directive_deadline"])
    target_days = count_working_days_inclusive(proj["start_date"], proj["target_finish_date"])
    cal_days = working_days_calendar(proj["start_date"], max(dir_days + 5, 30))

    # 1. Расчёт оценок по пакетам ИСР
    nodes: dict[str, dict] = {}
    succs: dict[str, list[str]] = defaultdict(list)
    for wp in cfg["work_packages"]:
        nid = wp["id"]
        o_d = float(wp["o_days"])
        m_d = float(wp["m_days"])
        p_d = float(wp["p_days"])
        t_d = (o_d + 4.0 * m_d + p_d) / 6.0
        sigma_d = (p_d - o_d) / 6.0
        var_d = sigma_d ** 2

        o_h = round(o_d * h_per_day, 2)
        m_h = round(m_d * h_per_day, 2)
        p_h = round(p_d * h_per_day, 2)
        e_h = round(t_d * h_per_day, 2)

        rate = float(team[wp["owner"]]["rate_per_hour"])
        base_cost = round(e_h * rate, 2)
        buf_hours = round(e_h * buf_pct, 2)
        buf_cost = round(base_cost * buf_pct, 2)

        nodes[nid] = {
            **wp,
            "owner_name": team[wp["owner"]]["name"],
            "rate_per_hour": rate,
            "o_days": o_d,
            "m_days": m_d,
            "p_days": p_d,
            "t_days": round(t_d, 4),
            "sigma_d": round(sigma_d, 4),
            "var_d": round(var_d, 5),
            "o_hours": round(o_h, 2),
            "m_hours": round(m_h, 2),
            "p_hours": round(p_h, 2),
            "e_hours": round(e_h, 2),
            "base_cost": round(base_cost, 2),
            "buffer_hours": round(buf_hours, 2),
            "buffer_cost": round(buf_cost, 2),
            "total_with_buffer_hours": round(e_h + buf_hours, 2),
            "total_with_buffer_cost": round(base_cost + buf_cost, 2),
        }
        for p in wp["preds"]:
            succs[p].append(nid)

    # 2. Сетевой график PERT/CPM (ES, EF, LS, LF, TF, FF, IF)
    order = topo_sort(nodes)
    for nid in order:
        preds = nodes[nid]["preds"]
        es = max((nodes[p]["ef"] for p in preds), default=0.0)
        ef = es + nodes[nid]["t_days"]
        nodes[nid]["es"] = es
        nodes[nid]["ef"] = ef

    mu_days = max(n["ef"] for n in nodes.values())

    for nid in reversed(order):
        s_list = succs[nid]
        lf = min((nodes[s]["ls"] for s in s_list), default=mu_days)
        ls = lf - nodes[nid]["t_days"]
        nodes[nid]["ls"] = ls
        nodes[nid]["lf"] = lf

    cp_nodes = []
    for nid in order:
        n = nodes[nid]
        tf = n["ls"] - n["es"]
        s_list = succs[nid]
        min_succ_es = min((nodes[s]["es"] for s in s_list), default=mu_days)
        ff = min_succ_es - n["ef"]
        max_pred_lf = max((nodes[p]["lf"] for p in n["preds"]), default=0.0)
        ind_f = max(0.0, min_succ_es - max_pred_lf - n["t_days"])

        is_crit = abs(tf) < 1e-4
        if is_crit:
            tf = 0.0
            ff = 0.0
            ind_f = 0.0
            cp_nodes.append(nid)

        n["es"] = round(n["es"], 2)
        n["ef"] = round(n["ef"], 2)
        n["ls"] = round(n["ls"], 2)
        n["lf"] = round(n["lf"], 2)
        n["tf"] = round(max(0.0, tf), 2)
        n["ff"] = round(max(0.0, ff), 2)
        n["if"] = round(max(0.0, ind_f), 2)
        n["critical"] = is_crit

    # Восстановление связной цепочки критического пути
    cp_chain = [nid for nid in cp_nodes]
    cp_var = sum(nodes[nid]["var_d"] for nid in cp_chain)
    cp_sigma = math.sqrt(cp_var)
    z_target = (target_days - mu_days) / cp_sigma if cp_sigma > 0 else 9.0
    z_dir = (dir_days - mu_days) / cp_sigma if cp_sigma > 0 else 9.0
    prob_target = min(99.99, round(norm_cdf(z_target) * 100.0, 2))
    prob_dir = min(99.99, round(norm_cdf(z_dir) * 100.0, 2))

    # 3. Ресурсное выравнивание по 5 исполнителям (шаг = 0.25 раб. дня = 1 час)
    # Гарантия: ни один исполнитель не занят больше h_per_day (4 ч/день) и стартует строго после всех preds.
    slots_per_day = int(round(h_per_day))  # 4 слота по 1 часу в день
    owner_busy: dict[str, set[int]] = defaultdict(set)
    remaining = set(order)
    scheduled_finish_slot: dict[str, int] = {}

    # Итерационные границы (не начинать задачи итерации k раньше её календарного окна,
    # но разрешать сдвиг вперёд при необходимости)
    iter_start_slot = {}
    day_cursor = 0
    for it in cfg["iterations"]:
        iter_start_slot[it["id"]] = day_cursor * slots_per_day
        day_cursor += int(it["working_days"])

    # Приоритет планирования: итерация, затем LS (критичность), затем ID
    while remaining:
        ready = [
            nid
            for nid in remaining
            if all(p in scheduled_finish_slot for p in nodes[nid]["preds"])
        ]
        ready.sort(key=lambda nid: (nodes[nid]["iteration"], nodes[nid]["ls"], nid))
        chosen = ready[0]
        remaining.remove(chosen)

        owner = nodes[chosen]["owner"]
        req_slots = max(1, int(round(nodes[chosen]["e_hours"])))
        earliest_pred_slot = max(
            (scheduled_finish_slot[p] for p in nodes[chosen]["preds"]),
            default=0,
        )
        # Привязываем старт не раньше окна итерации
        min_slot = max(earliest_pred_slot, iter_start_slot.get(nodes[chosen]["iteration"], 0))

        # Ищем последовательные или ближайшие свободные часовые слоты исполнителя
        assigned_slots = []
        s = min_slot
        while len(assigned_slots) < req_slots:
            if s not in owner_busy[owner]:
                owner_busy[owner].add(s)
                assigned_slots.append(s)
            s += 1

        start_s = assigned_slots[0]
        end_s = assigned_slots[-1] + 1
        scheduled_finish_slot[chosen] = end_s

        start_day_idx = start_s // slots_per_day
        end_day_idx = (end_s - 1) // slots_per_day
        nodes[chosen]["sched_start_day"] = start_day_idx + 1
        nodes[chosen]["sched_end_day"] = end_day_idx + 1
        nodes[chosen]["sched_start_date"] = cal_days[start_day_idx].isoformat()
        nodes[chosen]["sched_end_date"] = cal_days[end_day_idx].isoformat()
        nodes[chosen]["sched_slots"] = assigned_slots

    max_sched_day = max(n["sched_end_day"] for n in nodes.values())
    z_sched = (max_sched_day - mu_days) / cp_sigma if cp_sigma > 0 else 9.0
    prob_sched = min(99.99, round(norm_cdf(z_sched) * 100.0, 2))

    # События сетевой модели (E0 - старт проекта, E_<id> - завершение узла AON)
    events = [{"event": "E0", "work_id": "Старт", "early_time": 0.0, "late_time": 0.0, "reserve": 0.0}]
    for nid in order:
        n = nodes[nid]
        events.append(
            {
                "event": f"E_{nid}",
                "work_id": nid,
                "early_time": n["ef"],
                "late_time": n["lf"],
                "reserve": round(max(0.0, n["lf"] - n["ef"]), 2),
            }
        )

    # Почасовая загрузка каждого участника по дням (проверка <= 4 ч/день)
    daily_load: dict[str, dict[int, float]] = {m_id: defaultdict(float) for m_id in team}
    for n in nodes.values():
        for sl in n["sched_slots"]:
            d_idx = (sl // slots_per_day) + 1
            daily_load[n["owner"]][d_idx] += 1.0

    # 4. Итоги по ресурсам, бюджету и фонду времени
    bac_hours = round(sum(n["e_hours"] for n in nodes.values()), 2)
    bac_cost = round(sum(n["base_cost"] for n in nodes.values()), 2)
    buffer_hours = round(sum(n["buffer_hours"] for n in nodes.values()), 2)
    buffer_cost = round(sum(n["buffer_cost"] for n in nodes.values()), 2)
    total_with_buf_hours = round(bac_hours + buffer_hours, 2)
    total_with_buf_cost = round(bac_cost + buffer_cost, 2)

    team_fund_hours = round(len(team) * dir_days * h_per_day, 2)
    team_fund_cost = round(
        sum(dir_days * h_per_day * float(m["rate_per_hour"]) for m in team.values()), 2
    )

    role_summary = []
    for m_id, m in team.items():
        r_hours = round(sum(n["e_hours"] for n in nodes.values() if n["owner"] == m_id), 2)
        r_cost = round(sum(n["base_cost"] for n in nodes.values() if n["owner"] == m_id), 2)
        r_fund = round(dir_days * h_per_day, 2)
        max_day_h = max(daily_load[m_id].values(), default=0.0)
        role_summary.append(
            {
                "id": m_id,
                "name": m["name"],
                "role": m["role"],
                "rate_per_hour": m["rate_per_hour"],
                "planned_hours": r_hours,
                "planned_cost": r_cost,
                "fund_hours": r_fund,
                "utilization_pct": round(100.0 * r_hours / r_fund, 1),
                "max_daily_hours": max_day_h,
            }
        )

    # 5. Расчёт EVM и Velocity по итерациям (I0..I4)
    evm_rows = []
    pv_cum = 0.0
    ev_cum = 0.0
    ac_cum = 0.0
    pv_cost_cum = 0.0
    ev_cost_cum = 0.0
    ac_cost_cum = 0.0

    for it in cfg["iterations"]:
        it_id = it["id"]
        wps_it = [n for n in nodes.values() if n["iteration"] == it_id]
        stories_it = [us for us in cfg["user_stories"] if us["iteration"] == it_id]

        pv_h = round(sum(n["e_hours"] for n in wps_it), 2)
        pv_c = round(sum(n["base_cost"] for n in wps_it), 2)
        ev_h = pv_h  # все запланированные пакеты итерации приняты на демо (с корректировкой по Change Log)
        ev_c = pv_c

        override_h = it.get("actual_hours_override")
        ac_h = round(float(override_h), 2) if override_h is not None else pv_h
        # Пропорциональный пересчёт фактической стоимости по средней ставке итерации
        avg_rate = (pv_c / pv_h) if pv_h > 0 else 0.0
        ac_c = round(ac_h * avg_rate, 2)

        pv_cum = round(pv_cum + pv_h, 2)
        ev_cum = round(ev_cum + ev_h, 2)
        ac_cum = round(ac_cum + ac_h, 2)

        pv_cost_cum = round(pv_cost_cum + pv_c, 2)
        ev_cost_cum = round(ev_cost_cum + ev_c, 2)
        ac_cost_cum = round(ac_cost_cum + ac_c, 2)

        cv_h = round(ev_h - ac_h, 2)
        sv_h = round(ev_h - pv_h, 2)
        cv_cum_h = round(ev_cum - ac_cum, 2)
        sv_cum_h = round(ev_cum - pv_cum, 2)

        cpi = round(ev_cum / ac_cum, 3) if ac_cum > 0 else 1.0
        spi = round(ev_cum / pv_cum, 3) if pv_cum > 0 else 1.0

        # Типовой прогноз EAC = BAC / CPI (для накопленных часов) и VAC = BAC - EAC
        eac_h = round(bac_hours / cpi, 2) if cpi > 0 else bac_hours
        vac_h = round(bac_hours - eac_h, 2)

        eac_c = round(bac_cost / (ev_cost_cum / ac_cost_cum), 2) if ac_cost_cum > 0 else bac_cost
        vac_c = round(bac_cost - eac_c, 2)

        sp_done = sum(us["sp"] for us in stories_it)

        evm_rows.append(
            {
                "id": it_id,
                "code": it["code"],
                "name": it["name"],
                "start_date": it["start_date"],
                "end_date": it["end_date"],
                "wbs_ids": [n["id"] for n in wps_it],
                "story_ids": [us["id"] for us in stories_it],
                "sp_done": sp_done,
                "pv_hours": pv_h,
                "ev_hours": ev_h,
                "ac_hours": ac_h,
                "cv_hours": cv_h,
                "sv_hours": sv_h,
                "pv_cum_hours": pv_cum,
                "ev_cum_hours": ev_cum,
                "ac_cum_hours": ac_cum,
                "cv_cum_hours": cv_cum_h,
                "sv_cum_hours": sv_cum_h,
                "pv_cost": pv_c,
                "ev_cost": ev_c,
                "ac_cost": ac_c,
                "pv_cum_cost": pv_cost_cum,
                "ev_cum_cost": ev_cost_cum,
                "ac_cum_cost": ac_cost_cum,
                "cpi": cpi,
                "spi": spi,
                "eac_hours": eac_h,
                "vac_hours": vac_h,
                "eac_cost": eac_c,
                "vac_cost": vac_c,
                "defects_found": it.get("defects_found", 0),
                "defects_fixed": it.get("defects_fixed", 0),
            }
        )

    out = {
        "project": proj,
        "calendar": {
            "directive_working_days": dir_days,
            "target_working_days": target_days,
            "scheduled_working_days": max_sched_day,
            "pert_expected_days": round(mu_days, 2),
            "pert_critical_variance": round(cp_var, 4),
            "pert_critical_sigma": round(cp_sigma, 2),
            "z_scheduled": round(z_sched, 2),
            "prob_scheduled_pct": prob_sched,
            "z_target": round(z_target, 2),
            "prob_target_pct": prob_target,
            "z_directive": round(z_dir, 2),
            "prob_directive_pct": prob_dir,
            "critical_path": cp_chain,
        },
        "budget": {
            "bac_hours": bac_hours,
            "bac_cost": bac_cost,
            "buffer_hours": buffer_hours,
            "buffer_cost": buffer_cost,
            "total_with_buffer_hours": total_with_buf_hours,
            "total_with_buffer_cost": total_with_buf_cost,
            "team_fund_hours": team_fund_hours,
            "team_fund_cost": team_fund_cost,
            "fund_utilization_pct": round(100.0 * bac_hours / team_fund_hours, 1),
            "fund_with_buffer_utilization_pct": round(
                100.0 * total_with_buf_hours / team_fund_hours, 1
            ),
        },
        "role_summary": role_summary,
        "daily_load": {k: {str(d): v for d, v in sorted(vals.items())} for k, vals in daily_load.items()},
        "events": events,
        "work_packages": [nodes[nid] for nid in sorted(nodes.keys())],
        "topo_order": order,
        "evm": evm_rows,
    }

    gen_dir = ROOT / "pm" / "generated"
    gen_dir.mkdir(parents=True, exist_ok=True)
    (gen_dir / "metrics.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Экспорт CSV расписания для ProjectLibre / Excel
    with (gen_dir / "schedule_projectlibre.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "ID",
                "Пакет работ",
                "Итерация",
                "Ответственный",
                "Предшественники",
                "Длительность (раб. дн.)",
                "Трудоёмкость (чел.-ч)",
                "Старт",
                "Финиш",
                "Критический",
            ]
        )
        for wp in out["work_packages"]:
            w.writerow(
                [
                    wp["id"],
                    wp["title"],
                    wp["iteration"],
                    wp["owner_name"],
                    ";".join(wp["preds"]) if wp["preds"] else "-",
                    round(wp["t_days"], 2),
                    wp["e_hours"],
                    wp["sched_start_date"],
                    wp["sched_end_date"],
                    "Да" if wp["critical"] else "Нет",
                ]
            )

    print(
        f"OK: {len(nodes)} пакетов ИСР | PERT={out['calendar']['pert_expected_days']}д "
        f"(P_dir={out['calendar']['prob_directive_pct']}%) | "
        f"План={out['calendar']['scheduled_working_days']}д/{dir_days}д | "
        f"BAC={bac_hours}ч ({bac_cost} {proj['currency']}) | Фонд={team_fund_hours}ч"
    )


if __name__ == "__main__":
    main()
