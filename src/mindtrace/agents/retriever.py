"""A3 Retriever node: wraps mindtrace.rag.retrieve for the graph.

Label-aware: if the text matches a crisis phrase or P(Suicidal) is high, the reply must be able
to cite crisis/safety guidance, so the two closest chunks from documents tagged "suicide" are
always placed first (semantic search alone often misses them for indirect wording such as
"I feel like a burden"), followed by the usual label-boosted results.
"""
from __future__ import annotations

from functools import lru_cache

from ..rag import retrieve
from ..rag.retriever import _collection
from .safety import SUICIDAL_PROB_THRESHOLD, crisis_matches

SAFETY_TOPIC = "suicide"
N_SAFETY = 2


def is_crisis(state: dict) -> bool:
    p_suicidal = float((state.get("probs") or {}).get("Suicidal", 0.0))
    return bool(crisis_matches(state.get("text", ""))) or p_suicidal >= SUICIDAL_PROB_THRESHOLD \
        or state.get("label") == "Suicidal"


@lru_cache(maxsize=1)
def safety_doc_ids() -> tuple[str, ...]:
    metas = _collection().get(include=["metadatas"])["metadatas"]
    return tuple(sorted({m["doc_id"] for m in metas if SAFETY_TOPIC in (m.get("topics") or "")}))


def _renumber(passages: list[dict]) -> list[dict]:
    out = []
    for i, p in enumerate(passages, 1):
        q = dict(p, rank=i)
        q["citation"] = f"[{i}] {p.get('publisher')}, \"{p.get('title')}\" - {p.get('url')}"
        out.append(q)
    return out


def retriever_node(state: dict, k: int = 4) -> dict:
    text = state["text"]
    if not is_crisis(state):
        return {"passages": retrieve(text, k=k, label=state.get("label"))}
    ids = list(safety_doc_ids())
    safety = retrieve(text, k=N_SAFETY, max_distance=2.0, where={"doc_id": {"$in": ids}}) if ids else []
    seen = {p["chunk_id"] for p in safety}
    rest = [p for p in retrieve(text, k=k + N_SAFETY, label="Suicidal") if p["chunk_id"] not in seen]
    return {"passages": _renumber((safety + rest)[:k])}
