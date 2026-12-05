#!/usr/bin/env python
"""Download, parse, chunk, embed and index a company's recent SEC reports.

Works for any company that files with the SEC: 10-K and 10-Q for US companies,
20-F for foreign private issuers, 40-F for Canadian issuers.

    python ingest.py --ticker AAPL --ticker BRK.B --years 2
    python ingest.py --ticker TSM --forms 20-F 6-K

Re-running adds only filings that aren't indexed yet, so it also picks up new reports.
"""
from __future__ import annotations

import argparse
import sys

from secrag.edgar import DEFAULT_FORMS, download, list_filings, lookup
from secrag.parse import chunk_section, html_to_lines, split_sections
from secrag.store import add_filing_chunks, indexed_accessions


def ingest_ticker(ticker: str, years: float = 2.0, forms=DEFAULT_FORMS, force: bool = False,
                  quiet: bool = False, out=None) -> int:
    """Index the ticker's filings; return how many filings were added."""
    out = out or sys.stdout
    say = (lambda *a: None) if quiet else (lambda *a: print(*a, file=out))
    company = lookup(ticker)
    filings = list_filings(company.ticker, years=years, forms=forms)
    label = f"{company.ticker} ({company.name})" if company.name else company.ticker
    say(f"{label}: {len(filings)} {'/'.join(forms)} filings in the last {years:g} years")
    if not filings:
        say("  Nothing to index. The company may file other forms (funds file N-CSR, for example);"
            " try --forms.")
        return 0
    done = set() if force else indexed_accessions(company.ticker)
    added = 0
    for f in filings:
        if f.accession in done:
            say(f"  skip  {f.form:5} {f.filing_date}  (already indexed)")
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
                    "company": company.name,
                    "form": f.form,
                    "filing_date": f.filing_date,
                    "report_date": f.report_date,
                    "accession": f.accession,
                    "section": sec.label,
                    "url": f.url,
                })
        if docs:
            add_filing_chunks(ids, docs, metas)
            added += 1
        say(f"  added {f.form:5} {f.filing_date}  {len(sections):2d} sections, {len(docs):4d} chunks")
    return added


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", action="append", required=True,
                    help="ticker (e.g. AAPL, BRK.B) or CIK number; repeat for several")
    ap.add_argument("--years", type=float, default=2.0, help="look-back window (default 2)")
    ap.add_argument("--forms", nargs="+", default=list(DEFAULT_FORMS),
                    help=f"form types to index (default: {' '.join(DEFAULT_FORMS)})")
    ap.add_argument("--force", action="store_true", help="re-index filings already in the store")
    args = ap.parse_args()
    for t in args.ticker:
        ingest_ticker(t, args.years, tuple(f.upper() for f in args.forms), args.force)


if __name__ == "__main__":
    main()
