"""Embeddings (sentence-transformers, local) and the ChromaDB vector store."""
from __future__ import annotations

from functools import lru_cache

import chromadb

from .config import CHROMA_DIR, COLLECTION, EMBED_MODEL


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBED_MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    vecs = _model().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    return vecs.tolist()


def collection():
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def add_filing_chunks(ids, documents, metadatas, embed_fn=embed, batch: int = 256) -> None:
    col = collection()
    for start in range(0, len(ids), batch):
        sl = slice(start, start + batch)
        col.upsert(
            ids=ids[sl],
            documents=documents[sl],
            metadatas=metadatas[sl],
            embeddings=embed_fn(documents[sl]),
        )


def indexed_accessions(ticker: str) -> set[str]:
    from .edgar import normalize_ticker

    res = collection().get(where={"ticker": normalize_ticker(ticker)}, include=["metadatas"])
    return {m["accession"] for m in res["metadatas"]}
