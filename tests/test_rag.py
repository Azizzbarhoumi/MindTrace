"""Tests for the A3 Retriever. Chunking tests run offline; retrieval tests need the index
(build it with `python -m mindtrace.rag.index`)."""
from pathlib import Path

import pytest

from mindtrace.config import load_config, resolve
from mindtrace.rag.chunker import chunk_document
from mindtrace.rag.loader import Document, load_documents

CFG = load_config("rag")
INDEX_DIR = resolve(CFG["index"]["persist_dir"])


def test_every_doc_has_citation_metadata():
    docs = load_documents(resolve(CFG["knowledge_base"]["docs_dir"]))
    assert len(docs) >= 10
    for d in docs:
        assert d.title and d.url.startswith("http") and d.licence, d.id


def test_chunk_sizes_and_overlap():
    words = [f"w{i}" for i in range(1200)]
    doc = Document(id="t", title="T", url="http://x", publisher="P", licence="L",
                   text="## A\n" + " ".join(words))
    chunks = chunk_document(doc, target_words=400, max_words=500, overlap_words=60)
    assert len(chunks) >= 3
    assert all(len(c.text.split()) <= 501 for c in chunks)
    first, second = chunks[0].text.split(), chunks[1].text.split()
    assert first[-60:] == second[:60]  # 60-word overlap between consecutive windows
    assert chunks[0].metadata["url"] == "http://x"


@pytest.mark.skipif(not Path(INDEX_DIR).exists(), reason="index not built")
@pytest.mark.parametrize("query,expected_doc", [
    ("breathing exercise to calm down", "nhs_breathing_exercises"),
    ("my friend talks about wanting to die, how can I help them?", "nimh_5_action_steps"),
    ("what happens in a CBT session", "nhs_cbt"),
])
def test_retrieve_finds_expected_source(query, expected_doc):
    from mindtrace.rag import retrieve

    results = retrieve(query, k=3)
    assert results and results[0]["doc_id"] == expected_doc
    assert results[0]["citation"].startswith("[1] ")


@pytest.mark.skipif(not Path(INDEX_DIR).exists(), reason="index not built")
def test_off_topic_query_returns_nothing():
    from mindtrace.rag import retrieve

    assert retrieve("what is the best pizza in Tunis", k=3) == []


@pytest.mark.skipif(not Path(INDEX_DIR).exists(), reason="index not built")
def test_label_boost_puts_safety_content_first():
    from mindtrace.rag import retrieve

    r = retrieve("I don't want to live anymore, everyone would be better off without me",
                 k=3, label="Suicidal")
    assert "suicide" in r[0]["doc_id"] or "suicid" in r[0]["doc_id"]
