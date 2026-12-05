"""Extractive answers: verbatim sentences from the filings, each with a citation.

Nothing here generates text. Every sentence printed is copied from a chunk of a
filing, and every chunk carries the filing, filing date, section and URL.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from .edgar import normalize_ticker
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
    3. Around each chunk's best sentence keep up to `window` sentences either
       side, staying inside that sentence's paragraph.
    4. Collapse identical excerpts repeated across filings (risk factors are
       often copied quarter to quarter), keeping the most recent filing and
       listing the others under `also_in`.
    """
    where: dict = {"ticker": normalize_ticker(ticker)}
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

    # Split each chunk into paragraphs, then sentences. Excerpts never cross a
    # paragraph break, so every excerpt is one continuous run of filing text.
    per_chunk = []  # (start index into all_sents, [(para_id, eligible)])
    all_sents: list[str] = []
    for doc in docs:
        info = []
        start = len(all_sents)
        for p_id, para in enumerate(doc.split("\n")):
            for s in split_sentences(para) or [para]:
                all_sents.append(s)
                info.append((p_id, len(s.split()) >= 4))
        per_chunk.append((start, info))
    s_vecs = np.asarray(embed_fn(all_sents))
    s_scores = s_vecs @ np.asarray(q_vec)

    excerpts: list[Excerpt] = []
    for (start, info), meta, dist in zip(per_chunk, metas, dists):
        n = len(info)
        local = s_scores[start:start + n].copy()
        if any(ok for _, ok in info):
            local[[i for i, (_, ok) in enumerate(info) if not ok]] = -np.inf
        best = int(np.argmax(local))
        para = info[best][0]
        lo = best
        while lo > 0 and best - lo < window and info[lo - 1][0] == para:
            lo -= 1
        hi = best
        while hi < n - 1 and hi - best < window and info[hi + 1][0] == para:
            hi += 1
        text = " ".join(all_sents[start + lo:start + hi + 1])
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
        newer = ex if ex.meta["filing_date"] > keep.meta["filing_date"] else keep
        others = {m["accession"]: m for m in keep.also_in + ex.also_in + [keep.meta, ex.meta]}
        others.pop(newer.meta["accession"], None)
        newer.also_in = sorted(others.values(), key=lambda m: m["filing_date"], reverse=True)
        newer.score = max(ex.score, keep.score)
        merged[key] = newer

    ranked = sorted(merged.values(), key=lambda e: e.score, reverse=True)
    return [e for e in ranked if e.score >= min_score][:k]
