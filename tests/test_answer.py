"""End-to-end check of indexing and extractive answering with a toy embedder."""
import hashlib

import numpy as np


def toy_embed(texts):
    out = []
    for t in texts:
        v = np.zeros(64)
        for w in t.lower().replace(".", " ").split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        n = np.linalg.norm(v)
        out.append((v / n if n else v).tolist())
    return out


def test_answer_roundtrip(tmp_path, monkeypatch):
    import secrag.store as store
    monkeypatch.setattr(store, "CHROMA_DIR", tmp_path)
    import secrag.answer as ans
    monkeypatch.setattr(ans, "collection", store.collection)

    base = {"ticker": "XYZ", "form": "10-Q", "report_date": "2025-06-30",
            "accession": "a", "url": "http://x", "section": "Part I, Item 2. MD&A"}
    text = ("We completed enrollment in the Phase 3 trial in March 2025. "
            "Topline data are expected in the fourth quarter. Revenue was zero.")
    docs = [text, text, "Our offices are leased in Miami. The lease expires in 2030."]
    metas = [dict(base, filing_date="2025-08-01", accession="a"),
             dict(base, filing_date="2025-05-01", accession="b"),
             dict(base, filing_date="2025-08-01", accession="a")]
    store.add_filing_chunks(["1", "2", "3"], docs, metas, embed_fn=toy_embed)

    res = ans.answer("when did Phase 3 enrollment complete", "XYZ", k=3,
                     min_score=0.0, embed_fn=toy_embed)
    assert res[0].text.startswith("We completed enrollment in the Phase 3 trial in March 2025.")
    assert res[0].text in text  # verbatim
    assert res[0].meta["filing_date"] == "2025-08-01"
    assert [m["filing_date"] for m in res[0].also_in] == ["2025-05-01"]
    assert "XYZ 10-Q filed 2025-08-01" in res[0].citation


def test_excerpt_stays_in_one_paragraph(tmp_path, monkeypatch):
    """Regression: a short subheading between paragraphs must not be skipped over."""
    import secrag.store as store
    monkeypatch.setattr(store, "CHROMA_DIR", tmp_path)
    import secrag.answer as ans
    monkeypatch.setattr(ans, "collection", store.collection)

    doc = ("Net cash used in investing activities was $5 million in the period.\n"
           "Financing Activities\n"
           "Net cash provided by financing activities was $9 million from the offering.")
    meta = {"ticker": "XYZ", "form": "10-Q", "report_date": "2025-06-30", "accession": "a",
            "url": "http://x", "section": "Part I, Item 2. MD&A", "filing_date": "2025-08-01"}
    store.add_filing_chunks(["1"], [doc], [meta], embed_fn=toy_embed)
    res = ans.answer("net cash provided by financing activities offering", "XYZ",
                     k=1, min_score=0.0, embed_fn=toy_embed)
    assert res[0].text == "Net cash provided by financing activities was $9 million from the offering."
    assert res[0].text in doc


def test_also_in_lists_each_other_filing_once(tmp_path, monkeypatch):
    import secrag.store as store
    monkeypatch.setattr(store, "CHROMA_DIR", tmp_path)
    import secrag.answer as ans
    monkeypatch.setattr(ans, "collection", store.collection)
    text = "Enrollment in the Phase 3 study completed in March 2025."
    base = {"ticker": "XYZ", "form": "10-Q", "report_date": "x", "url": "u", "section": "s"}
    metas = [dict(base, accession="new", filing_date="2025-08-01"),
             dict(base, accession="new", filing_date="2025-08-01"),
             dict(base, accession="old", filing_date="2025-05-01"),
             dict(base, accession="old", filing_date="2025-05-01")]
    store.add_filing_chunks(["1", "2", "3", "4"], [text] * 4, metas, embed_fn=toy_embed)
    res = ans.answer("phase 3 enrollment", "XYZ", k=1, min_score=0.0, embed_fn=toy_embed)
    assert res[0].meta["accession"] == "new"
    assert [m["accession"] for m in res[0].also_in] == ["old"]
