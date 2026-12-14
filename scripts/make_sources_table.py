"""Regenerate SOURCES.md from data/knowledge_base/sources.yaml."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
data = yaml.safe_load((ROOT / "data/knowledge_base/sources.yaml").read_text(encoding="utf-8"))
lines = [
    "# Knowledge-base sources",
    "",
    f"Retrieved: {data['retrieved']}. Generated from `data/knowledge_base/sources.yaml` by "
    "`scripts/make_sources_table.py`.",
    "",
    "Texts were saved as Markdown in `data/knowledge_base/docs/` with light edits: navigation "
    "and link lists removed, UK/US helpline numbers removed (MindTrace shows only locally "
    "verified helplines from `configs/helplines.yaml`), and some wording shortened. "
    "No DSM-5 text is included.",
    "",
    "| # | Status | Publisher | Title | URL | Licence | Page date |",
    "|---|--------|-----------|-------|-----|---------|-----------|",
]
for i, s in enumerate(data["sources"], 1):
    lines.append(f"| {i} | {s['status']} | {s['publisher']} | {s['title']} | {s['url']} | "
                 f"{s['licence']} | {s.get('page_date', '')} |")
lines += [
    "",
    "## Licence notes",
    "",
    "- **NHS**: Open Government Licence v3.0 allows copying and adapting with attribution "
    "(\"Contains public sector information licensed under the Open Government Licence v3.0\").",
    "- **NIMH**: US Government public domain. Cite NIMH as the source; do not reuse NIMH images.",
    "- **WHO web pages**: copyright WHO. Used here for a non-commercial academic project with "
    "attribution. Check WHO's permissions page before any public deployment.",
    "- **WHO publications (manual PDFs)**: CC BY-NC-SA 3.0 IGO: non-commercial use, attribute, "
    "share alike.",
    "- **PHQ-9 / GAD-7**: free to reproduce without permission; cite Spitzer, Kroenke, Williams et al.",
]
(ROOT / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("wrote SOURCES.md")
