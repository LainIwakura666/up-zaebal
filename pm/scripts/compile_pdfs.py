#!/usr/bin/env python3
"""
Компилятор всех Markdown-документов (docs/*.md) в оформленные PDF (docs/pdf/*.pdf)
с помощью Markdown + WeasyPrint (полная поддержка кириллицы, таблиц и встроенных диаграмм/скриншотов).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYLIBS = ROOT / ".pylibs"
if PYLIBS.exists() and str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

from bs4 import BeautifulSoup  # noqa: E402
import markdown  # noqa: E402
from weasyprint import HTML  # noqa: E402

LANDSCAPE_PREFIXES = (
    "04_stakeholders",
    "06_estimates",
    "07_pert_network",
    "08_schedule_gantt",
    "09_risks",
    "10_story_map",
    "17_change_log",
)

BASE_CSS = """
@page {
    size: A4 {orientation};
    margin: 14mm 14mm 15mm 14mm;
    @bottom-right {
        content: "ScootFleet • Страница " counter(page) " из " counter(pages);
        font-family: "DejaVu Sans", "Liberation Sans", sans-serif;
        font-size: 8pt;
        color: #6c757d;
    }
}
body {
    font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
    font-size: 9.5pt;
    line-height: 1.45;
    color: #1f2933;
}
h1 {
    font-size: 16pt;
    color: #163a5f;
    border-bottom: 2px solid #163a5f;
    padding-bottom: 4px;
    margin-top: 0;
}
h2 {
    font-size: 12.5pt;
    color: #1f4e78;
    margin-top: 14px;
    margin-bottom: 6px;
    page-break-after: avoid;
}
h3 {
    font-size: 10.5pt;
    color: #2c3e50;
    margin-top: 10px;
    page-break-after: avoid;
}
table {
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 12px 0;
    font-size: 7.8pt;
    table-layout: auto;
}
table.wide-lg {
    font-size: 6.3pt;
    table-layout: fixed;
}
table.wide-lg th, table.wide-lg td {
    padding: 3px 4px;
}
table.wide-xl {
    font-size: 5.4pt;
    table-layout: fixed;
}
table.wide-xl th, table.wide-xl td {
    padding: 2px 2px;
    text-align: center;
}
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
th {
    background-color: #1f4e78;
    color: #ffffff;
    font-weight: bold;
    text-align: left;
    padding: 5px 6px;
    border: 1px solid #cbd5e1;
    overflow-wrap: anywhere;
    word-wrap: break-word;
}
td {
    padding: 4px 6px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
    overflow-wrap: anywhere;
    word-wrap: break-word;
}
tbody tr:nth-child(even) {
    background-color: #f8fafc;
}
table.wide-lg code { font-size: 6pt; }
table.wide-xl code { font-size: 5pt; }
code {
    background-color: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 8.5pt;
}
pre {
    background-color: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 8px;
    font-size: 8pt;
    white-space: pre-wrap;
    page-break-inside: avoid;
}
blockquote {
    border-left: 3px solid #1f4e78;
    background-color: #f0f6fc;
    margin: 8px 0;
    padding: 6px 10px;
    color: #1e293b;
}
img {
    max-width: 100%;
    max-height: {max_img_h};
    width: auto;
    height: auto;
    display: block;
    margin: 8px auto;
    border: 1px solid #e2e8f0;
    page-break-inside: avoid;
}
"""


def _latex_to_html(expr: str) -> str:
    s = expr.strip()
    s = s.replace(r"\rightarrow", "→").replace(r"\leftrightarrow", "↔")
    s = s.replace(r"\le", "≤").replace(r"\ge", "≥").replace(r"\times", "×").replace(r"\approx", "≈")
    s = s.replace(r"\sigma", "σ").replace(r"\mu", "μ").replace(r"\Phi", "Φ").replace(r"\sum", "∑")
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\mathbf\{([^}]*)\}", r"<b>\1</b>", s)
    s = re.sub(r"\\sqrt\{([^}]*)\}", r"√(\1)", s)
    s = re.sub(r"\\frac\{([^}]*)\}\{([^}]*)\}", r"(\1) / (\2)", s)
    s = re.sub(r"\\min\s*", "min ", s)
    s = re.sub(r"\\max\s*", "max ", s)
    s = re.sub(r"_\{([^}]*)\}", r"<sub>\1</sub>", s)
    s = re.sub(r"\^\{([^}]*)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"_([A-Za-zА-Яа-я0-9])", r"<sub>\1</sub>", s)
    s = re.sub(r"\^([A-Za-zА-Яа-я0-9])", r"<sup>\1</sup>", s)
    s = s.replace(r"\ ", " ").replace("{", "").replace("}", "")
    return s


def preprocess_markdown_for_pdf(raw: str) -> str:
    # Сохраняем блоки кода, преобразуем только $...$ в тексте
    parts = re.split(r"(```[\s\S]*?```|`[^`]*`)", raw)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(part)
        else:
            p = re.sub(r"\$\$([^$]+)\$\$", lambda m: f"<b>{_latex_to_html(m.group(1))}</b>", part)
            p = re.sub(r"\$([^$\n]+)\$", lambda m: _latex_to_html(m.group(1)), p)
            p = p.replace(r"\rightarrow", "→").replace(r"\leftrightarrow", "↔")
            out.append(p)
    return "".join(out)


def compile_markdown_to_pdf(md_path: Path, pdf_path: Path, base_dir: Path) -> None:
    raw = md_path.read_text(encoding="utf-8")
    cleaned = preprocess_markdown_for_pdf(raw)
    body_html = markdown.markdown(
        cleaned,
        extensions=["tables", "fenced_code", "sane_lists", "nl2br"],
    )
    soup = BeautifulSoup(body_html, "html.parser")
    for tbl in soup.find_all("table"):
        first_row = tbl.find("tr")
        cols = len(first_row.find_all(["th", "td"])) if first_row else 0
        if cols >= 18:
            tbl["class"] = tbl.get("class", []) + ["wide-xl"]
        elif cols >= 9:
            tbl["class"] = tbl.get("class", []) + ["wide-lg"]
    body_html = str(soup)
    orientation = "landscape" if md_path.stem.startswith(LANDSCAPE_PREFIXES) else "portrait"
    max_img_h = "162mm" if orientation == "landscape" else "235mm"
    css = BASE_CSS.replace("{orientation}", orientation).replace("{max_img_h}", max_img_h)
    full_html = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<style>{css}</style>
</head>
<body>
{body_html}
</body>
</html>"""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=full_html, base_url=str(base_dir)).write_pdf(str(pdf_path))


def main() -> None:
    docs_dir = ROOT / "docs"
    pdf_dir = docs_dir / "pdf"
    md_files = sorted(docs_dir.glob("*.md"))
    if not md_files:
        print("Нет Markdown-файлов в docs/")
        return

    for md in md_files:
        out_pdf = pdf_dir / f"{md.stem}.pdf"
        compile_markdown_to_pdf(md, out_pdf, docs_dir)
        print(f"  PDF: {out_pdf.name} ({out_pdf.stat().st_size // 1024} KB)")

    print(f"OK: скомпилировано {len(md_files)} PDF в docs/pdf/")


if __name__ == "__main__":
    main()
