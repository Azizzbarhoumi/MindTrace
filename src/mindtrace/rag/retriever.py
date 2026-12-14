"""retrieve(query, k): return the most relevant knowledge-base chunks with citations."""
from __future__ import annotations

from functools import lru_cache

from ..config import load_config, resolve
from .embeddings import get_embedding_function

# Classifier label -> knowledge-base topic tag used to boost on-topic chunks.
LABEL_TOPICS = {
    "Suicidal": "suicide",
    "Depression": "depression",
    "Anxiety": "anxiety",
    "Stress": "stress",
    "Normal": "wellbeing",
}
LABEL_BOOST = 0.10


@lru_cache(maxsize=1)
def _collection():
    import chromadb

    cfg = load_config("rag")
    client = chromadb.PersistentClient(path=str(resolve(cfg["index"]["persist_dir"])))
    return client.get_collection(
        name=cfg["index"]["collection"],
        embedding_function=get_embedding_function(cfg["embeddings"]["model"]),
    )


def retrieve(query: str, k: int | None = None, max_distance: float | None = None,
             where: dict | None = None, label: str | None = None) -> list[dict]:
    """Return up to k chunks most similar to `query`.

    Each result is a dict with: rank, text, title, publisher, url, section, licence,
    doc_id, chunk_id, distance (cosine, lower is closer), score (1 - distance) and
    citation (a ready-to-print string like "[1] NHS (England), 'Stress' - <url>").
    Chunks further than max_distance are dropped, so an off-topic query can return [].

    If `label` (a classifier class such as "Suicidal") is given, chunks tagged with the
    matching topic get a small score boost, so e.g. a first-person crisis message pulls
    safety content ahead of general wellbeing tips.
    """
    cfg = load_config("rag")["retrieval"]
    k = k or cfg["k"]
    max_distance = cfg["max_distance"] if max_distance is None else max_distance
    n = k * 3 if label else k
    res = _collection().query(query_texts=[query], n_results=n, where=where)
    topic = LABEL_TOPICS.get(label or "")
    hits = []
    for cid, text, meta, dist in zip(res["ids"][0], res["documents"][0],
                                     res["metadatas"][0], res["distances"][0]):
        if dist > max_distance:
            continue
        adj = dist - (LABEL_BOOST if topic and topic in (meta.get("topics") or "") else 0.0)
        hits.append((adj, cid, text, meta, dist))
    hits.sort(key=lambda h: h[0])
    out: list[dict] = []
    for _, cid, text, meta, dist in hits[:k]:
        rank = len(out) + 1
        out.append({
            "rank": rank,
            "chunk_id": cid,
            "doc_id": meta.get("doc_id"),
            "title": meta.get("title"),
            "publisher": meta.get("publisher"),
            "url": meta.get("url"),
            "section": meta.get("section"),
            "licence": meta.get("licence"),
            "text": text,
            "distance": round(float(dist), 4),
            "score": round(1.0 - float(dist), 4),
            "citation": f"[{rank}] {meta.get('publisher')}, \"{meta.get('title')}\" - {meta.get('url')}",
        })
    return out


def format_citations(results: list[dict]) -> str:
    """Join the citation lines of a retrieve() result, one per line."""
    return "\n".join(r["citation"] for r in results)


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]) or "how can I cope with stress before exams?"
    for r in retrieve(q):
        print(f"{r['citation']}  (score {r['score']})\n    {r['section']}: {r['text'][:200]}...\n")
