"""Download the 'manual' WHO PDFs listed in data/knowledge_base/sources.yaml.

Run this on a machine with normal internet access:
    python scripts/fetch_sources.py
Sources without a direct `download_url` are printed so you can save them by hand
(open the `url`, click Download, save as data/knowledge_base/manual/<manual_file>).
Then rebuild the index:  python -m mindtrace.rag.index
"""
from __future__ import annotations

from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
KB = ROOT / "data" / "knowledge_base"


def main() -> None:
    sources = yaml.safe_load((KB / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    out_dir = KB / "manual"
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = []
    for s in sources:
        if s.get("status") != "manual":
            continue
        dest = out_dir / s["manual_file"]
        if dest.exists():
            print(f"ok      {dest.name} (already there)")
            continue
        url = s.get("download_url")
        if not url:
            todo.append(s)
            continue
        try:
            r = requests.get(url, timeout=60, headers={"User-Agent": "MindTrace-academic/0.1"})
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError("response is not a PDF")
            dest.write_bytes(r.content)
            print(f"saved   {dest.name} ({len(r.content) // 1024} KB)")
        except Exception as e:  # noqa: BLE001 - report and continue
            print(f"failed  {s['id']}: {e}")
            todo.append(s)
    if todo:
        print("\nSave these by hand into", out_dir)
        for s in todo:
            print(f"  - {s['title']}\n    {s['url']}\n    save as: {s['manual_file']}")


if __name__ == "__main__":
    main()
