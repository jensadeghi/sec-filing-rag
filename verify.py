#!/usr/bin/env python
"""Check that every excerpt ask.py returns appears word for word in the cited filing.

    python verify.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"

For each excerpt it re-reads the downloaded filing (data/raw/<TICKER>/<accession>.htm) and runs
two independent checks:
  section  the excerpt is in the cited section's text, as the parser splits it
  raw      the excerpt's letters and digits appear, in order and unbroken, in the raw
           HTML's visible text (no section parsing involved)
Exits with status 1 if either check fails for any excerpt.
"""
from __future__ import annotations

import argparse
import re
import sys

from secrag.answer import answer
from secrag.config import DATA_DIR
from bs4 import BeautifulSoup

from secrag.parse import html_to_lines, split_sections


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _alnum(s: str) -> str:
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9]", "", s.lower())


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
        in_section = _squash(r.text) in sections.get(m["section"], "")
        raw_text = BeautifulSoup(path.read_bytes(), "lxml").get_text("")
        in_raw = _alnum(r.text) in _alnum(raw_text)
        ok = in_section and in_raw
        failures += not ok
        print(f"[{i}] {'OK  ' if ok else 'FAIL'} section={in_section} raw={in_raw}  {r.citation}")
    print(f"{len(results) - failures}/{len(results)} excerpts found verbatim in the cited section.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
