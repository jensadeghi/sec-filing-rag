"""EDGAR client logic with the network mocked out."""
import json

import pytest

import secrag.edgar as edgar

TICKERS = {
    "0": {"cik_str": 1599298, "ticker": "SMMT", "title": "Summit Therapeutics Inc."},
    "1": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
    "2": {"cik_str": 1046179, "ticker": "TSM", "title": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"},
}


def block(rows):
    keys = ["form", "filingDate", "reportDate", "accessionNumber", "primaryDocument"]
    return {k: [r[i] for r in rows] for i, k in enumerate(keys)}


class FakeResp:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


@pytest.fixture
def fake_sec(tmp_path, monkeypatch):
    monkeypatch.setattr(edgar, "DATA_DIR", tmp_path)
    calls = []
    pages = {}

    def fake_get(url):
        calls.append(url)
        if url.endswith("company_tickers.json"):
            return FakeResp(TICKERS)
        for key, data in pages.items():
            if url.endswith(key):
                return FakeResp(data)
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(edgar, "_get", fake_get)
    return calls, pages


@pytest.mark.parametrize("raw,norm", [("brk.b", "BRK-B"), ("BRK/B", "BRK-B"), (" smmt ", "SMMT")])
def test_normalize_ticker(raw, norm):
    assert edgar.normalize_ticker(raw) == norm


def test_lookup_dotted_ticker_and_cik(fake_sec):
    c = edgar.lookup("brk.b")
    assert (c.ticker, c.cik) == ("BRK-B", 1067983)
    assert edgar.lookup("1599298").cik == 1599298


def test_lookup_refreshes_stale_cache_for_new_ticker(fake_sec, tmp_path):
    calls, _ = fake_sec
    (tmp_path / "company_tickers.json").write_text(json.dumps({"0": TICKERS["0"]}))
    assert edgar.lookup("TSM").cik == 1046179  # not in cache -> refetched once
    assert sum(u.endswith("company_tickers.json") for u in calls) == 1


def test_unknown_ticker_is_a_clear_error(fake_sec):
    with pytest.raises(SystemExit, match="isn't in the SEC's ticker list"):
        edgar.lookup("NOPE")


def test_list_filings_forms_window_and_extra_pages(fake_sec, monkeypatch):
    calls, pages = fake_sec
    today = edgar.date.today()
    d = lambda days: (today - edgar.timedelta(days=days)).isoformat()
    pages["CIK0001046179.json"] = {"filings": {
        "recent": block([
            ("6-K", d(5), d(5), "a1", "x.htm"),
            ("20-F", d(200), d(300), "a2", "tsm-20f.htm"),
            ("20-F/A", d(210), d(300), "a3", "amend.htm"),
        ]),
        "files": [
            {"name": "CIK0001046179-submissions-001.json", "filingFrom": d(900), "filingTo": d(400)},
            {"name": "CIK0001046179-submissions-002.json", "filingFrom": d(3000), "filingTo": d(1500)},
        ],
    }}
    pages["CIK0001046179-submissions-001.json"] = block([
        ("20-F", d(560), d(650), "a4", "old-20f.htm"),
        ("20-F", d(800), d(900), "a5", "too-old.htm"),
    ])
    out = edgar.list_filings("TSM", years=2)
    assert [(f.form, f.accession) for f in out] == [("20-F", "a4"), ("20-F", "a2")]
    assert not any("submissions-002" in u for u in calls)  # page entirely outside the window
    assert out[-1].url.endswith("/1046179/a2/tsm-20f.htm")


def test_cik_resolves_to_its_ticker(fake_sec, tmp_path):
    c = edgar.lookup("1599298")
    assert (c.ticker, c.cik, c.name) == ("SMMT", 1599298, "Summit Therapeutics Inc.")
    # offline: uses the cached list written by the lookup above, no network
    calls, _ = fake_sec
    n = len(calls)
    assert edgar.canonical_ticker("1599298", offline=True) == "SMMT"
    assert edgar.canonical_ticker("brk.b", offline=True) == "BRK-B"
    assert len(calls) == n
    assert edgar.lookup("999999999").ticker == "999999999"  # CIK without a ticker
