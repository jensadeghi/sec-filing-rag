"""Download annual and quarterly reports from SEC EDGAR for any listed company.

Uses three public, keyless EDGAR endpoints:
  * https://www.sec.gov/files/company_tickers.json        ticker -> CIK and company name
  * https://data.sec.gov/submissions/CIK##########.json  a company's filing list
  * https://www.sec.gov/Archives/edgar/data/...          the filing documents
The SEC allows at most 10 requests per second; we stay well under that.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

import requests

from .config import DATA_DIR, require_user_agent

# US domestic filers file 10-K / 10-Q. Foreign private issuers file 20-F, and
# Canadian issuers under the multijurisdictional system file 40-F.
DEFAULT_FORMS = ("10-K", "10-Q", "20-F", "40-F")
_TICKER_CACHE_MAX_AGE = 24 * 3600  # seconds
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


@dataclass
class Company:
    ticker: str
    cik: int
    name: str


def normalize_ticker(ticker: str) -> str:
    """'brk.b', 'BRK/B' and 'BRK-B' all become 'BRK-B', the form EDGAR uses."""
    return re.sub(r"[./\s]+", "-", ticker.strip().upper())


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


def _ticker_table(refresh: bool = False) -> dict:
    cache = DATA_DIR / "company_tickers.json"
    fresh = cache.exists() and (time.time() - cache.stat().st_mtime) < _TICKER_CACHE_MAX_AGE
    if fresh and not refresh:
        return json.loads(cache.read_text())
    data = _get("https://www.sec.gov/files/company_tickers.json").json()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data))
    return data


def _find(data: dict, ticker: str) -> Company | None:
    for row in data.values():
        if normalize_ticker(row["ticker"]) == ticker:
            return Company(ticker=ticker, cik=int(row["cik_str"]), name=row["title"])
    return None


def _find_cik(data: dict, cik: int) -> Company | None:
    for row in data.values():
        if int(row["cik_str"]) == cik:
            return Company(ticker=normalize_ticker(row["ticker"]), cik=cik, name=row["title"])
    return None


def canonical_ticker(ticker: str, offline: bool = False) -> str:
    """The key filings are stored under: the normalized ticker, or for a CIK number
    the company's ticker when it has one. With offline=True only the cached
    ticker list is used."""
    t = normalize_ticker(ticker)
    if not t.isdigit():
        return t
    cache = DATA_DIR / "company_tickers.json"
    if offline:
        data = json.loads(cache.read_text()) if cache.exists() else {}
    else:
        data = _ticker_table()
    company = _find_cik(data, int(t))
    return company.ticker if company else t


def lookup(ticker: str) -> Company:
    """Resolve a ticker (any exchange-listed company that files with the SEC) to its CIK.

    A plain number is taken as a CIK, for companies without a ticker; if the CIK
    has a ticker, that ticker is used so its filings share one index key.
    """
    t = normalize_ticker(ticker)
    if t.isdigit():
        return _find_cik(_ticker_table(), int(t)) or Company(ticker=t, cik=int(t), name="")
    company = _find(_ticker_table(), t)
    if company is None:  # the cached table may predate a new listing or ticker change
        company = _find(_ticker_table(refresh=True), t)
    if company is None:
        raise SystemExit(
            f"Ticker {t!r} isn't in the SEC's ticker list (https://www.sec.gov/files/company_tickers.json). "
            "Check the symbol, or pass the company's CIK number instead."
        )
    return company


def ticker_to_cik(ticker: str) -> int:
    return lookup(ticker).cik


def _rows(block: dict):
    for i, form in enumerate(block["form"]):
        yield {
            "form": form,
            "filingDate": block["filingDate"][i],
            "reportDate": block["reportDate"][i],
            "accessionNumber": block["accessionNumber"][i],
            "primaryDocument": block["primaryDocument"][i],
        }


def list_filings(ticker: str, years: float = 2.0, forms=DEFAULT_FORMS) -> list[Filing]:
    """Original (non-amended) filings of the given forms from the last `years` years."""
    company = lookup(ticker)
    sub = _get(f"https://data.sec.gov/submissions/CIK{company.cik:010d}.json").json()
    cutoff = (date.today() - timedelta(days=round(365.25 * years))).isoformat()

    rows = list(_rows(sub["filings"]["recent"]))
    # Very active filers (lots of Form 4s, 8-Ks) push older filings out of
    # "recent" into extra pages; fetch the pages that overlap the window.
    for page in sub["filings"].get("files", []):
        if page.get("filingTo", "") >= cutoff:
            rows.extend(_rows(_get(f"https://data.sec.gov/submissions/{page['name']}").json()))

    wanted = {f.upper() for f in forms}
    out, seen = [], set()
    for r in rows:
        if r["form"] not in wanted or r["filingDate"] < cutoff or r["accessionNumber"] in seen:
            continue
        if not r["primaryDocument"].lower().endswith((".htm", ".html")):
            continue  # very old text-only filings
        seen.add(r["accessionNumber"])
        out.append(Filing(
            ticker=company.ticker, cik=company.cik, form=r["form"],
            filing_date=r["filingDate"], report_date=r["reportDate"],
            accession=r["accessionNumber"], primary_document=r["primaryDocument"],
        ))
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
