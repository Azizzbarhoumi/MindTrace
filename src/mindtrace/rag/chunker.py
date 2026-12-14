"""Section-aware word chunking with overlap."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .loader import Document

HEADING = re.compile(r"^#{1,6}\s+(.*)$", re.MULTILINE)


@dataclass
class Chunk:
    id: str
    doc_id: str
    text: str
    section: str
    metadata: dict


def _sections(text: str) -> list[tuple[str, str]]:
    """Split Markdown into (heading, body) pairs. Text before the first heading gets ''."""
    parts: list[tuple[str, str]] = []
    matches = list(HEADING.finditer(text))
    if not matches:
        return [("", text)]
    if matches[0].start() > 0:
        parts.append(("", text[: matches[0].start()]))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        parts.append((m.group(1).strip(), text[m.end():end]))
    return [(h, b.strip()) for h, b in parts if b.strip() or h]


def chunk_document(doc: Document, target_words: int = 400, max_words: int = 500,
                   overlap_words: int = 60) -> list[Chunk]:
    """Pack whole sections into chunks of ~target_words.

    Sections longer than max_words are split with a sliding window that overlaps by
    overlap_words. When a chunk is closed, the last overlap_words words carry over to the
    next chunk so context is not lost at the boundary.
    """
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_sections: list[str] = []

    def flush(carry: bool = True) -> None:
        nonlocal buf, buf_sections
        if not buf:
            return
        text = " ".join(buf).strip()
        idx = len(chunks)
        section = " / ".join(dict.fromkeys(s for s in buf_sections if s)) or doc.title
        chunks.append(Chunk(
            id=f"{doc.id}::{idx:03d}",
            doc_id=doc.id,
            text=text,
            section=section,
            metadata={
                "doc_id": doc.id, "title": doc.title, "url": doc.url,
                "publisher": doc.publisher, "licence": doc.licence,
                "section": section, "chunk_index": idx,
                "topics": ",".join(map(str, doc.meta.get("topics", []))),
            },
        ))
        words = text.split()
        buf = [" ".join(words[-overlap_words:])] if carry and overlap_words and len(words) > overlap_words else []
        buf_sections = buf_sections[-1:] if buf else []

    def n_words() -> int:
        return sum(len(b.split()) for b in buf)

    for heading, body in _sections(doc.text):
        piece = (f"{heading}: " if heading else "") + " ".join(body.split())
        words = piece.split()
        if len(words) > max_words:
            flush()
            step = max(1, max_words - overlap_words)
            for start in range(0, len(words), step):
                buf = [" ".join(words[start:start + max_words])]
                buf_sections = [heading]
                flush(carry=False)
                if start + max_words >= len(words):
                    break
            continue
        if n_words() + len(words) > max_words or n_words() >= target_words:
            flush()
        buf.append(piece)
        buf_sections.append(heading)
    flush(carry=False)
    return chunks
