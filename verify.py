#!/usr/bin/env python
"""Check that every excerpt ask.py returns appears word for word in the cited filing.

    python verify.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"

For each excerpt it re-reads the downloaded filing (data/raw/<TICKER>/<accession>.htm),
re-parses it, finds the cited section, and confirms the excerpt is in that section's text.
Exits with status 1 if any excerpt can't be found.
"""
from __future__ import annotations

import argparse
import re
import sys

from secrag.answer import answer
from secrag.config import DATA_DIR
from secrag.parse import html_to_lines, split_sections


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ticker", required=True)
    ap.add_argument("question")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()

    results = answer(args.question, args.ticker, k=args.k)
    failures = 0
    for i, r in enumerate(results, 1):
        m = r.meta
        path = DATA_DIR / "raw" / m["ticker"] / f"{m['accession']}.htm"
        sections = {s.label: _squash(s.text.replace("\n", " ")) for s in split_sections(html_to_lines(path.read_bytes()))}
        found = _squash(r.text) in sections.get(m["section"], "")
        failures += not found
        print(f"[{i}] {'OK  ' if found else 'FAIL'} {r.citation}")
    print(f"{len(results) - failures}/{len(results)} excerpts found verbatim in the cited section.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
