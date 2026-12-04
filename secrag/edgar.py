"""Download 10-K and 10-Q filings from SEC EDGAR.

Uses three public, keyless EDGAR endpoints:
  * https://www.sec.gov/files/company_tickers.json        ticker -> CIK
  * https://data.sec.gov/submissions/CIK##########.json  a company's filing list
  * https://www.sec.gov/Archives/edgar/data/...          the filing documents
The SEC allows at most 10 requests per second; we stay well under that.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

import requests

from .config import DATA_DIR, require_user_agent

FORMS = ("10-K", "10-Q")
_MIN_INTERVAL = 0.2  # seconds between requests
_last_request = 0.0


@dataclass
class Filing:
    ticker: str
    cik: int
    form: str
    filing_date: str
    report_date: str
    accession: str
    primary_document: str

    @property
    def url(self) -> str:
        acc = self.accession.replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{self.cik}/{acc}/{self.primary_document}"

    @property
    def index_url(self) -> str:
        acc = self.accession.replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{self.cik}/{acc}/{self.accession}-index.htm"


def _get(url: str) -> requests.Response:
    global _last_request
    wait = _MIN_INTERVAL - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": require_user_agent(), "Accept-Encoding": "gzip, deflate"}
    for attempt in range(4):
        _last_request = time.monotonic()
        r = requests.get(url, headers=headers, timeout=60)
        if r.status_code in (429, 503):
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r


def ticker_to_cik(ticker: str) -> int:
    cache = DATA_DIR / "company_tickers.json"
    if cache.exists():
        data = json.loads(cache.read_text())
    else:
        data = _get("https://www.sec.gov/files/company_tickers.json").json()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data))
    for row in data.values():
        if row["ticker"].upper() == ticker.upper():
            return int(row["cik_str"])
    raise SystemExit(f"Ticker {ticker!r} not found in SEC company_tickers.json")


def list_filings(ticker: str, years: float = 2.0) -> list[Filing]:
    """Original (non-amended) 10-K and 10-Q filings from the last `years` years."""
    cik = ticker_to_cik(ticker)
    sub = _get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").json()
    recent = sub["filings"]["recent"]
    cutoff = (date.today() - timedelta(days=round(365.25 * years))).isoformat()
    out = []
    for i, form in enumerate(recent["form"]):
        if form not in FORMS or recent["filingDate"][i] < cutoff:
            continue
        out.append(
            Filing(
                ticker=ticker.upper(),
                cik=cik,
                form=form,
                filing_date=recent["filingDate"][i],
                report_date=recent["reportDate"][i],
                accession=recent["accessionNumber"][i],
                primary_document=recent["primaryDocument"][i],
            )
        )
    return sorted(out, key=lambda f: f.filing_date)


def download(filing: Filing) -> Path:
    """Save the filing's primary HTML document (cached) and a metadata sidecar."""
    folder = DATA_DIR / "raw" / filing.ticker
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{filing.accession}.htm"
    if not path.exists():
        path.write_bytes(_get(filing.url).content)
    (folder / f"{filing.accession}.json").write_text(json.dumps(asdict(filing), indent=2))
    return path
