"""Build the Chroma index for the knowledge base.

Usage:
    python -m mindtrace.rag.index            # (re)build the index
    python -m mindtrace.rag.index --stats    # show chunk statistics only
"""
from __future__ import annotations

import argparse
import statistics

from ..config import load_config, resolve
from .chunker import chunk_document
from .embeddings import get_embedding_function
from .loader import load_documents


def build_chunks(cfg: dict | None = None):
    cfg = cfg or load_config("rag")
    kb, ch = cfg["knowledge_base"], cfg["chunking"]
    docs = load_documents(resolve(kb["docs_dir"]), resolve(kb["manual_dir"]), resolve(kb["sources_file"]))
    chunks = []
    for d in docs:
        chunks.extend(chunk_document(d, ch["target_words"], ch["max_words"], ch["overlap_words"]))
    return docs, chunks


def build_index(cfg: dict | None = None, reset: bool = True) -> int:
    import chromadb

    cfg = cfg or load_config("rag")
    docs, chunks = build_chunks(cfg)
    client = chromadb.PersistentClient(path=str(resolve(cfg["index"]["persist_dir"])))
    name = cfg["index"]["collection"]
    if reset:
        try:
            client.delete_collection(name)
        except Exception:
            pass
    col = client.get_or_create_collection(
        name=name,
        embedding_function=get_embedding_function(cfg["embeddings"]["model"]),
        metadata={"hnsw:space": "cosine"},
    )
    batch = 64
    for i in range(0, len(chunks), batch):
        part = chunks[i:i + batch]
        col.add(ids=[c.id for c in part], documents=[c.text for c in part],
                metadatas=[c.metadata for c in part])
    print(f"Indexed {len(chunks)} chunks from {len(docs)} documents into '{name}'.")
    return len(chunks)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stats", action="store_true", help="print chunk statistics and exit")
    args = ap.parse_args()
    if args.stats:
        docs, chunks = build_chunks()
        lens = [len(c.text.split()) for c in chunks]
        print(f"{len(docs)} docs, {len(chunks)} chunks; words/chunk min {min(lens)}, "
              f"median {statistics.median(lens)}, max {max(lens)}")
        for d in docs:
            n = sum(c.doc_id == d.id for c in chunks)
            print(f"  {d.id:35s} {len(d.text.split()):5d} words -> {n} chunks")
        return
    build_index()


if __name__ == "__main__":
    main()
