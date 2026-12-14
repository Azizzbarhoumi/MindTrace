"""Load knowledge-base documents (Markdown with YAML front matter, plus manual PDFs/TXT)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FRONT_MATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


@dataclass
class Document:
    id: str
    title: str
    url: str
    publisher: str
    licence: str
    text: str
    meta: dict = field(default_factory=dict)


def _parse_markdown(path: Path) -> Document:
    raw = path.read_text(encoding="utf-8")
    meta: dict = {}
    m = FRONT_MATTER.match(raw)
    if m:
        meta = yaml.safe_load(m.group(1)) or {}
        raw = raw[m.end():]
    return Document(
        id=str(meta.get("id", path.stem)),
        title=str(meta.get("title", path.stem)),
        url=str(meta.get("url", "")),
        publisher=str(meta.get("publisher", "")),
        licence=str(meta.get("licence", "")),
        text=raw.strip(),
        meta=meta,
    )


def _parse_pdf(path: Path, meta: dict) -> Document:
    from pypdf import PdfReader  # imported lazily: only needed for manual PDFs

    reader = PdfReader(str(path))
    pages = [(p.extract_text() or "").strip() for p in reader.pages]
    text = "\n\n".join(t for t in pages if t)
    return Document(
        id=str(meta.get("id", path.stem)),
        title=str(meta.get("title", path.stem)),
        url=str(meta.get("url", "")),
        publisher=str(meta.get("publisher", "")),
        licence=str(meta.get("licence", "")),
        text=text,
        meta=meta,
    )


def load_documents(docs_dir: Path, manual_dir: Path | None = None,
                   sources_file: Path | None = None) -> list[Document]:
    """Load every curated Markdown doc, plus any manual PDF/TXT listed in sources.yaml."""
    docs = [_parse_markdown(p) for p in sorted(Path(docs_dir).glob("*.md"))]

    if manual_dir and Path(manual_dir).exists():
        by_file: dict[str, dict] = {}
        if sources_file and Path(sources_file).exists():
            data = yaml.safe_load(Path(sources_file).read_text(encoding="utf-8")) or {}
            for s in data.get("sources", []):
                if s.get("manual_file"):
                    by_file[s["manual_file"]] = s
        for p in sorted(Path(manual_dir).iterdir()):
            meta = by_file.get(p.name, {"id": p.stem, "title": p.stem})
            if p.suffix.lower() == ".pdf":
                docs.append(_parse_pdf(p, meta))
            elif p.suffix.lower() in {".md", ".txt"}:
                d = _parse_markdown(p)
                for k in ("id", "title", "url", "publisher", "licence"):
                    if meta.get(k):
                        setattr(d, k, str(meta[k]))
                docs.append(d)
    return [d for d in docs if d.text]
