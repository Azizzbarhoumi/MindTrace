"""Embedding function factory for Chroma."""
from __future__ import annotations


def get_embedding_function(model: str = "default"):
    """Return a Chroma embedding function.

    "default" uses Chroma's bundled ONNX all-MiniLM-L6-v2 (same model as
    sentence-transformers/all-MiniLM-L6-v2, no torch needed). Any other value is treated as a
    sentence-transformers model name.
    """
    from chromadb.utils import embedding_functions as ef

    if model in (None, "", "default"):
        return ef.DefaultEmbeddingFunction()
    return ef.SentenceTransformerEmbeddingFunction(model_name=model, normalize_embeddings=True)
