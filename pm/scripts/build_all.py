#!/usr/bin/env python3
"""
Единая команда полной пересборки всех проектных артефактов из pm/project_config.yaml:
1. Пересчёт PERT, расписания, бюджета и EVM (calculate_pm.py)
2. Генерация манифеста GitHub Projects (generate_github_manifest.py)
3. Генерация документов и диаграмм Фаз 1–3 (generate_predictive_docs.py)
4. Генерация артефактов Фазы 4 (generate_agile_docs.py)
5. Генерация планов и отчётов EVM Фаз 5–8 + бонусы (generate_iterations_and_evm.py)
6. Генерация Playbook защиты и README.md (generate_playbook.py)
7. Сборка PDF-комплекта в docs/pdf/ (compile_pdfs.py)
8. Сквозная проверка непротиворечивости (verify_consistency.py)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = [
    "calculate_pm.py",
    "generate_github_manifest.py",
    "generate_predictive_docs.py",
    "generate_agile_docs.py",
    "generate_iterations_and_evm.py",
    "generate_playbook.py",
    "compile_pdfs.py",
    "verify_consistency.py",
]


def main() -> None:
    for name in SCRIPTS:
        script = ROOT / "pm" / "scripts" / name
        if not script.exists():
            print(f"MISSING SCRIPT: {script}", file=sys.stderr)
            sys.exit(1)
        print(f"=== Запуск {name} ===")
        subprocess.run([sys.executable, str(script)], check=True)
    print("\nALL DONE: проектная документация, диаграммы, манифест и PDF собраны и проверены!")


if __name__ == "__main__":
    main()
