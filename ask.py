#!/usr/bin/env python
"""Ask a question about a company's 10-K / 10-Q filings and get cited excerpts.

    python ask.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"

Answers are extractive: every sentence shown is quoted verbatim from a filing,
followed by the filing, its date, the section it came from, and a link.
"""
from __future__ import annotations

import argparse
import json
import textwrap

from secrag.answer import answer
from secrag.store import indexed_accessions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True)
    ap.add_argument("question")
    ap.add_argument("-k", type=int, default=5, help="number of excerpts (default 5)")
    ap.add_argument("--form", choices=["10-K", "10-Q"], help="only search this form type")
    ap.add_argument("--window", type=int, default=1, help="sentences of context either side (default 1)")
    ap.add_argument("--min-score", type=float, default=0.30, help="drop excerpts below this relevance")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = ap.parse_args()

    ticker = args.ticker.upper()
    if not indexed_accessions(ticker):
        raise SystemExit(f"No filings indexed for {ticker}. Run: python ingest.py --ticker {ticker}")

    results = answer(args.question, ticker, k=args.k, form=args.form,
                     window=args.window, min_score=args.min_score)

    if args.json:
        print(json.dumps([
            {"excerpt": r.text, "score": round(r.score, 3), "citation": r.citation,
             "url": r.meta["url"], "also_in": [f"{m['form']} filed {m['filing_date']}" for m in r.also_in]}
            for r in results
        ], indent=2))
        return

    print(f"\nQ: {args.question}\n")
    if not results:
        print("No passage in the indexed filings answers this closely enough. Nothing to cite.")
        return
    print("Excerpts quoted verbatim from the filings, most relevant first:\n")
    for i, r in enumerate(results, 1):
        print(textwrap.fill(f'[{i}] "{r.text}"', width=100, subsequent_indent="    "))
        print(f"    Source: {r.citation}")
        print(f"    {r.meta['url']}")
        if r.also_in:
            dates = ", ".join(f"{m['form']} {m['filing_date']}" for m in r.also_in)
            print(f"    Same text also in: {dates}")
        print()


if __name__ == "__main__":
    main()
