#!/usr/bin/env python3
"""
Скрипт развёртывания локального манифеста (pm/github_issues.json) в живой GitHub Projects V2.
Запускается вручную командой после `gh auth login` и получения прав `project`:
    gh auth refresh -s project,read:org,repo
    python3 pm/scripts/setup_github_project.py --owner <GITHUB_USER> --repo <REPO_NAME> --dry-run
    python3 pm/scripts/setup_github_project.py --owner <GITHUB_USER> --repo <REPO_NAME>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_gh(args: list[str], input_data: str | None = None) -> str:
    res = subprocess.run(
        ["gh", *args],
        input=input_data,
        text=True,
        capture_output=True,
        check=True,
    )
    return res.stdout.strip()


def ensure_labels(repo_slug: str, issues: list[dict], dry_run: bool) -> None:
    labels = sorted({lbl for it in issues for lbl in it["labels"]})
    for lbl in labels:
        if dry_run:
            print(f"[DRY-RUN] gh label create '{lbl}' --repo {repo_slug} --force")
        else:
            subprocess.run(
                ["gh", "label", "create", lbl, "--repo", repo_slug, "--force"],
                capture_output=True,
                text=True,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Синхронизация pm/github_issues.json с GitHub Issues и Projects V2")
    parser.add_argument("--owner", required=True, help="Логин владельца репозитория на GitHub")
    parser.add_argument("--repo", required=True, help="Имя репозитория на GitHub")
    parser.add_argument("--dry-run", action="store_true", help="Показать команды без отправки запросов в GitHub")
    args = parser.parse_args()

    manifest = json.loads((ROOT / "pm" / "github_issues.json").read_text(encoding="utf-8"))
    repo_slug = f"{args.owner}/{args.repo}"
    issues = manifest["issues"]

    print(f"Проект: {manifest['project_title']}")
    print(f"Репозиторий: {repo_slug} | Задач: {len(issues)}")

    ensure_labels(repo_slug, issues, args.dry_run)

    if args.dry_run:
        print(f"[DRY-RUN] gh project create --owner {args.owner} --title \"{manifest['project_title']}\"")
        for f in manifest["custom_fields"]:
            opts = f" (options={','.join(f['options'])})" if "options" in f else ""
            print(f"[DRY-RUN] gh project field-create <NUM> --owner {args.owner} --name \"{f['name']}\" --data-type {f['type']}{opts}")
        for it in issues[:5]:
            print(f"[DRY-RUN] gh issue create --repo {repo_slug} --title \"[{it['issue_key']}] {it['title']}\" --label \"{','.join(it['labels'])}\"")
        print(f"... и ещё {len(issues) - 5} задач.")
        return

    # 1. Создаём проект V2
    proj_json = json.loads(
        run_gh(["project", "create", "--owner", args.owner, "--title", manifest["project_title"], "--format", "json"])
    )
    proj_num = str(proj_json["number"])
    proj_id = proj_json["id"]
    print(f"Создан GitHub Project #{proj_num} (id={proj_id})")

    # 2. Создаём кастомные поля
    field_map: dict[str, dict] = {}
    for f in manifest["custom_fields"]:
        cmd = [
            "project", "field-create", proj_num,
            "--owner", args.owner,
            "--name", f["name"],
            "--data-type", f["type"],
            "--format", "json",
        ]
        if "options" in f:
            cmd += ["--single-select-options", ",".join(f["options"])]
        created = json.loads(run_gh(cmd))
        field_map[f["name"]] = created

    # Получаем системное поле Status и его опции
    fields_list = json.loads(run_gh(["project", "field-list", proj_num, "--owner", args.owner, "--format", "json"]))
    status_field = next((fl for fl in fields_list.get("fields", []) if fl["name"] == "Status"), None)

    # 3. Создаём issues и добавляем в проект с заполнением полей
    for it in issues:
        issue_url = run_gh(
            [
                "issue", "create",
                "--repo", repo_slug,
                "--title", f"[{it['issue_key']}] {it['title']}",
                "--body", it["body"],
                "--label", ",".join(it["labels"]),
            ]
        )
        item_json = json.loads(
            run_gh(["project", "item-add", proj_num, "--owner", args.owner, "--url", issue_url, "--format", "json"])
        )
        item_id = item_json["id"]

        # Заполняем текстовые и числовые поля
        for fname, val, kind in [
            ("Пакет ИСР", it["wbs_id"], "--text"),
            ("SP", str(it["sp"]), "--number"),
            ("План (ч)", str(it["planned_hours"]), "--number"),
            ("Факт (ч)", str(it["actual_hours"]), "--number"),
        ]:
            fld = field_map[fname]
            run_gh(["project", "item-edit", "--id", item_id, "--project-id", proj_id, "--field-id", fld["id"], kind, val])

        # Заполняем single-select поля
        for fname, target_opt in [
            ("Итерация", it["iteration"]),
            ("Приоритет", it["priority"]),
            ("Ответственный (роль)", it["owner_role"]),
        ]:
            fld = field_map[fname]
            opt = next((o for o in fld.get("options", []) if o["name"] == target_opt), None)
            if opt:
                run_gh(["project", "item-edit", "--id", item_id, "--project-id", proj_id, "--field-id", fld["id"], "--single-select-option-id", opt["id"]])

        # Закрываем выполненные задачи в GitHub Issues
        if it["status"] in ("Сделано", "Сдано / Принято"):
            run_gh(["issue", "close", issue_url])

        # Ставим статус (если опции Status совпадают, либо маппинг на стандартные Todo/In Progress/Done)
        if status_field and "options" in status_field:
            fallback_map = {
                "Бэклог": "Todo",
                "Сделать": "Todo",
                "В процессе": "In Progress",
                "Сделано": "Done",
                "Сдано / Принято": "Done",
            }
            opt = next((o for o in status_field["options"] if o["name"] == it["status"]), None)
            if not opt:
                fb = fallback_map.get(it["status"], "Todo")
                opt = next((o for o in status_field["options"] if o["name"] == fb), None)
            if opt:
                run_gh(["project", "item-edit", "--id", item_id, "--project-id", proj_id, "--field-id", status_field["id"], "--single-select-option-id", opt["id"]])

        print(f"  + {it['issue_key']} -> {issue_url} ({it['status']})")

    print("Синхронизация с GitHub Projects завершена!")


if __name__ == "__main__":
    main()
