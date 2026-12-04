#!/usr/bin/env python
"""Download, parse, chunk, embed and index a ticker's recent 10-K / 10-Q filings.

    python ingest.py --ticker SMMT --ticker PLSE --years 2
"""
from __future__ import annotations

import argparse

from secrag.edgar import download, list_filings
from secrag.parse import chunk_section, html_to_lines, split_sections
from secrag.store import add_filing_chunks, indexed_accessions


def ingest_ticker(ticker: str, years: float, force: bool = False) -> None:
    filings = list_filings(ticker, years=years)
    done = set() if force else indexed_accessions(ticker)
    print(f"{ticker.upper()}: {len(filings)} 10-K/10-Q filings in the last {years:g} years")
    for f in filings:
        if f.accession in done:
            print(f"  skip  {f.form:5} {f.filing_date}  (already indexed)")
            continue
        path = download(f)
        sections = split_sections(html_to_lines(path.read_bytes()))
        ids, docs, metas = [], [], []
        for s_idx, sec in enumerate(sections):
            for c_idx, chunk in enumerate(chunk_section(sec)):
                ids.append(f"{f.accession}-{s_idx:03d}-{c_idx:03d}")
                docs.append(chunk)
                metas.append({
                    "ticker": f.ticker,
                    "form": f.form,
                    "filing_date": f.filing_date,
                    "report_date": f.report_date,
                    "accession": f.accession,
                    "section": sec.label,
                    "url": f.url,
                })
        add_filing_chunks(ids, docs, metas)
        print(f"  added {f.form:5} {f.filing_date}  {len(sections):2d} sections, {len(docs):4d} chunks")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", action="append", required=True, help="repeat for several tickers")
    ap.add_argument("--years", type=float, default=2.0, help="look-back window (default 2)")
    ap.add_argument("--force", action="store_true", help="re-index filings already in the store")
    args = ap.parse_args()
    for t in args.ticker:
        ingest_ticker(t, args.years, args.force)


if __name__ == "__main__":
    main()
