#!/usr/bin/env python
"""Ask a question about any SEC-reporting company's recent filings and get cited excerpts.

    python ask.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"
    python ask.py --ticker AAPL "what are the main supply chain risks?"

Works for any company that files with the SEC. The first question about a ticker
downloads and indexes its last 2 years of reports (10-K/10-Q, or 20-F/40-F for
foreign issuers); later questions use the local index. Pass --update to pick up
reports filed since then.

Answers are extractive: every sentence shown is quoted verbatim from a filing,
followed by the filing, its date, the section it came from, and a link.
"""
from __future__ import annotations

import argparse
import json
import sys
import textwrap

from ingest import ingest_ticker
from secrag.answer import answer
from secrag.edgar import DEFAULT_FORMS, canonical_ticker, lookup
from secrag.store import indexed_accessions


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True, help="ticker (e.g. AAPL, BRK.B) or CIK number")
    ap.add_argument("question")
    ap.add_argument("-k", type=int, default=5, help="number of excerpts (default 5)")
    ap.add_argument("--form", type=str.upper, help="only search this form type, e.g. 10-K or 20-F")
    ap.add_argument("--update", action="store_true", help="index any reports filed since the last run first")
    ap.add_argument("--years", type=float, default=2.0, help="look-back window when indexing (default 2)")
    ap.add_argument("--no-fetch", action="store_true", help="never contact EDGAR; use only the local index")
    ap.add_argument("--window", type=int, default=1, help="sentences of context either side (default 1)")
    ap.add_argument("--min-score", type=float, default=0.30, help="drop excerpts below this relevance")
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = ap.parse_args()

    if args.no_fetch:
        ticker = canonical_ticker(args.ticker, offline=True)
        if not indexed_accessions(ticker):
            raise SystemExit(f"No filings indexed for {ticker}. Run: python ingest.py --ticker {ticker}")
    else:
        ticker = lookup(args.ticker).ticker  # fails here, clearly, for an unknown ticker
        indexed = bool(indexed_accessions(ticker))
    if not args.no_fetch and (args.update or not indexed):
        if not indexed:
            print(f"{ticker} isn't indexed yet. Downloading and indexing its filings (one-time)...",
                  file=sys.stderr)
        ingest_ticker(ticker, years=args.years, forms=DEFAULT_FORMS, out=sys.stderr)
        if not indexed_accessions(ticker):
            raise SystemExit(f"No 10-K, 10-Q, 20-F or 40-F filings found for {ticker} in the last "
                             f"{args.years:g} years, so there is nothing to search.")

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
