"""Extractive answers: verbatim sentences from the filings, each with a citation.

Nothing here generates text. Every sentence printed is copied from a chunk of a
filing, and every chunk carries the filing, filing date, section and URL.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from .parse import split_sentences
from .store import collection, embed


@dataclass
class Excerpt:
    text: str
    score: float
    meta: dict
    also_in: list[dict] = field(default_factory=list)

    @property
    def citation(self) -> str:
        m = self.meta
        return (
            f"{m['ticker']} {m['form']} filed {m['filing_date']} "
            f"(period ended {m['report_date']}), {m['section']}"
        )


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def answer(
    question: str,
    ticker: str,
    k: int = 5,
    candidates: int = 30,
    window: int = 1,
    min_score: float = 0.30,
    form: str | None = None,
    embed_fn=embed,
) -> list[Excerpt]:
    """Return up to `k` distinct verbatim excerpts that best answer `question`.

    1. Retrieve the `candidates` nearest chunks for this ticker from ChromaDB.
    2. Score every sentence in those chunks against the question.
    3. Around each chunk's best sentence keep `window` sentences either side.
    4. Collapse identical excerpts repeated across filings (risk factors are
       often copied quarter to quarter), keeping the most recent filing and
       listing the others under `also_in`.
    """
    where: dict = {"ticker": ticker.upper()}
    if form:
        where = {"$and": [where, {"form": form}]}
    col = collection()
    if col.count() == 0:
        return []
    q_vec = embed_fn([question])[0]
    res = col.query(
        query_embeddings=[q_vec],
        n_results=candidates,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    docs, metas, dists = res["documents"][0], res["metadatas"][0], res["distances"][0]
    if not docs:
        return []

    per_chunk = []
    all_sents: list[str] = []
    for doc in docs:
        sents = [s for para in doc.split("\n") for s in split_sentences(para)]
        sents = [s for s in sents if len(s.split()) >= 4] or [doc]
        per_chunk.append((len(all_sents), len(sents)))
        all_sents.extend(sents)
    s_vecs = np.asarray(embed_fn(all_sents))
    s_scores = s_vecs @ np.asarray(q_vec)

    excerpts: list[Excerpt] = []
    for (start, n), meta, dist in zip(per_chunk, metas, dists):
        local = s_scores[start:start + n]
        best = int(np.argmax(local))
        lo, hi = max(0, best - window), min(n, best + window + 1)
        text = " ".join(all_sents[start + lo:start + hi])
        chunk_sim = 1.0 - dist
        score = 0.5 * float(local[best]) + 0.5 * chunk_sim
        excerpts.append(Excerpt(text=text, score=score, meta=meta))

    merged: dict[str, Excerpt] = {}
    for ex in excerpts:
        key = _norm(ex.text)
        if key not in merged:
            merged[key] = ex
            continue
        keep = merged[key]
        newer, older = (ex, keep) if ex.meta["filing_date"] > keep.meta["filing_date"] else (keep, ex)
        newer.also_in = keep.also_in + ex.also_in + [older.meta]
        newer.score = max(ex.score, keep.score)
        merged[key] = newer

    ranked = sorted(merged.values(), key=lambda e: e.score, reverse=True)
    return [e for e in ranked if e.score >= min_score][:k]
