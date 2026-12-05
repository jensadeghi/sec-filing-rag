# sec-filing-rag

Ask questions about any SEC-reporting company's recent annual and quarterly reports (10-K and 10-Q, or 20-F and 40-F for foreign issuers), and get back passages **quoted word for word** from the filings, each one cited to the filing, its date, the section it came from, and a link to the document on EDGAR.

Nothing is generated. `ask.py` only returns sentences copied from the filings, so every answer can be checked against its source, and `verify.py` does that check automatically.

```
python ask.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"
python ask.py --ticker BRK.B "what did management say about share repurchases?"
```

The first question about a ticker downloads and indexes that company's last 2 years of reports, which takes a few minutes. Questions after that use the local index and return in seconds.

## How it works

1. **Fetch** (`secrag/edgar.py`): looks up the ticker's CIK in the SEC's `company_tickers.json` (refreshed daily, and again whenever a ticker isn't found, so new listings resolve). `BRK.B`, `BRK/B` and `BRK-B` are treated as the same ticker, and a CIK number works too. It lists the company's filings from the EDGAR submissions API (`data.sec.gov/submissions/CIK##########.json`, including the older pages that very active filers spill into), keeps original 10-K, 10-Q, 20-F and 40-F filings from the last N years (amendments are skipped), and downloads each primary HTML document. Requests send the `User-Agent` the SEC requires and stay under its 10 requests/second limit. Files are cached in `data/raw/`.
2. **Parse** (`secrag/parse.py`): strips hidden inline-XBRL data, flattens tables into `a | b | c` rows, and splits the document into its `Part` / `Item` sections (for example *Part I, Item 2. Management's Discussion and Analysis*). Table-of-contents entries are folded into the front matter, and financial statement notes get their own label.
3. **Chunk and embed** (`secrag/parse.py`, `secrag/store.py`): packs whole paragraphs into chunks of about 180 words, embeds them locally with [`all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), and stores them in a local ChromaDB collection with the ticker, form, filing date, period, section and URL.
4. **Answer** (`secrag/answer.py`): retrieves the 30 closest chunks for the ticker, scores every sentence in them against the question, and keeps the best sentence with up to one sentence of context on each side, without crossing a paragraph break. Identical excerpts repeated across filings (risk factors are often copied quarter to quarter) are shown once, from the newest filing, with the others listed under "Same text also in".

## Setup

Python 3.10 to 3.13.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Edit `.env` and set `SEC_USER_AGENT` to your name and email. The SEC blocks requests that don't identify themselves ([SEC guidance](https://www.sec.gov/os/accessing-edgar-data)).

The first run downloads the embedding model (about 90 MB) from Hugging Face. Everything after that runs locally.

## Usage

```bash
# Ask a question about any ticker. If it isn't indexed yet, its filings are downloaded first.
python ask.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"

# Options
python ask.py --ticker PLSE -k 3 --form 10-K "..."   # 3 excerpts, annual reports only
python ask.py --ticker PLSE --json "..."             # machine-readable output
python ask.py --ticker PLSE --update "..."           # first index any reports filed since the last run
python ask.py --ticker PLSE --no-fetch "..."         # never contact EDGAR; local index only
python ask.py --ticker 1599298 "..."                 # a CIK number instead of a ticker

# Or index companies ahead of time (re-running only adds new filings)
python ingest.py --ticker SMMT --ticker PLSE --years 2
python ingest.py --ticker XYZ --forms 10-K           # only some form types

# Check that every excerpt appears word for word in the filing and section it cites
python verify.py --ticker SMMT "what did management say about Phase 3 enrollment timelines?"

# Unit tests (no network needed)
python -m pytest -q tests
```

`verify.py` re-reads each cited filing from `data/raw/` and runs two independent checks per excerpt: that it is in the cited section's text, and that its letters and digits appear in order and unbroken in the raw HTML's visible text, which involves no section parsing. It exits with status 1 if any excerpt fails.

## Example questions and answers

These were run on 2026-12-04 against 2 years of filings: 8 for Summit Therapeutics (SMMT, 10-K and 10-Q filings from 2025-02-24 to 2026-11-04) and 8 for Pulse Biosciences (PLSE, 2025-03-31 to 2026-11-05). The output below is `ask.py`'s text format, rendered from that run's `--json` output. Every excerpt passed `verify.py`, and each one (including the "Same text also in" filings) was checked again on a second machine against the downloaded filing HTML. The "What the excerpts say" notes only restate the excerpts, with their numbers.

### 1. Summit Therapeutics: Phase 3 enrollment timelines

```
python ask.py --ticker SMMT "What did management say about Phase 3 enrollment timelines?"
```

```text
Q: What did management say about Phase 3 enrollment timelines?

Excerpts quoted verbatim from the filings, most relevant first:

[1] "Enrollment in the non-squamous cohort of HARMONi-3 is expected to complete by the end of the
    second quarter of 2026. The Company expects to perform the PFS analysis for this cohort in the
    first half of 2027."
    Source: SMMT 10-Q filed 2026-04-30 (period ended 2026-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000039/smmt-20260331.htm

[2] "Enrollment in the squamous cohort of HARMONi-3 is expected to complete in the first half of
    2026. The Company expects to reach the prespecified number of events for the PFS primary
    endpoint analysis for this cohort in the second half of 2026."
    Source: SMMT 10-Q filed 2025-10-20 (period ended 2025-09-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929825000159/smmt-20250930.htm

[3] "Enrollment in the non-squamous cohort of the global HARMONi-3 study was completed in the second
    quarter of 2026. For this cohort, the number of events needed to conduct the PFS analysis is
    expected to be reached in the first half of 2027."
    Source: SMMT 10-Q filed 2026-11-04 (period ended 2026-09-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000090/smmt-20260930.htm
    Same text also in: 10-Q 2026-07-23

[4] "Patient enrollment was completed for the squamous cohort of HARMONi-3 in the first quarter of
    2026. Previously, Summit announced its intention to perform an interim PFS analysis for the
    squamous cohort of the HARMONi-3 study in the second quarter of 2026 and final PFS analysis in
    the second half of 2026."
    Source: SMMT 10-Q filed 2026-04-30 (period ended 2026-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000039/smmt-20260331.htm

[5] "Patient enrollment was completed for the squamous cohort of HARMONi-3 in the first quarter of
    2026. Previously, Summit announced its intention to perform an interim PFS analysis for the
    squamous cohort of the HARMONi-3 study in the second quarter of 2026."
    Source: SMMT 10-Q filed 2026-11-04 (period ended 2026-09-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000090/smmt-20260930.htm
    Same text also in: 10-Q 2026-07-23
```

**What the excerpts say:** HARMONi-3 has two cohorts. For the squamous cohort, the October 2025 10-Q expected enrollment to complete in the first half of 2026 [2], and the April 2026 10-Q reports it completed in the first quarter of 2026 [4]. For the non-squamous cohort, the April 2026 10-Q expected enrollment to complete by the end of the second quarter of 2026 [1], and the November 2026 10-Q reports it completed in the second quarter of 2026, with the events for the PFS analysis expected in the first half of 2027 [3].

### 2. Summit Therapeutics: cash runway

```
python ask.py --ticker SMMT "How long does the company expect its cash to fund operations?"
```

```text
Q: How long does the company expect its cash to fund operations?

Excerpts quoted verbatim from the filings, most relevant first:

[1] "During the year ended December 31, 2025, the Company raised gross proceeds of $500,037 from a
    private placement and $106,498 from the Company's at-the-market sales agreement. With these
    recent financings, the Company has evaluated and concluded that its cash, cash equivalents and
    short-term investments provide sufficient cash to fund its operating cash needs for at least the
    next 12 months from the date of issuance of these consolidated financial statements."
    Source: SMMT 10-K filed 2026-02-23 (period ended 2025-12-31), Part II, Item 7. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000015/smmt-20251231.htm

[2] "We have evaluated whether our cash, cash equivalents and short-term investments provide
    sufficient cash to fund our operating cash needs for the next 12 months from the date of
    issuance of these quarterly financials. We concluded that our cash, cash equivalents, and short-
    term investments as of March 31, 2025 will fund our operating cash needs for at least the next
    12 months from the date of issuance of these unaudited condensed consolidated financial
    statements."
    Source: SMMT 10-Q filed 2025-05-01 (period ended 2025-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929825000089/smmt-20250331.htm

[3] "During the year ended December 31, 2025, the Company raised gross proceeds of $500,037 from a
    private placement and $106,498 from the Company's at-the-market sales agreement, both described
    further in Note 13. With these recent financings, the Company has evaluated and concluded that
    its cash, cash equivalents and short-term investments provide sufficient cash to fund its
    operating cash needs for at least the next 12 months from the date of issuance of these
    consolidated financial statements."
    Source: SMMT 10-K filed 2026-02-23 (period ended 2025-12-31), Part IV, Notes to Consolidated Financial Statements
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000015/smmt-20251231.htm

[4] "We have evaluated whether our cash, cash equivalents and short-term investments provide
    sufficient cash to fund our operating cash needs for the next 12 months from the date of
    issuance of these annual financials. We concluded that our cash, cash equivalents and short-term
    investments as of December 31, 2024 will fund our operating cash needs for at least the next 12
    months from the date of issuance of these financial statements."
    Source: SMMT 10-K filed 2025-02-24 (period ended 2024-12-31), Part II, Item 7. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929825000048/smmt-20241231.htm

[5] "Net cash provided by financing activities for the three months ended March 31, 2026 was $3.8
    million and driven by $3.8 million of proceeds received related to employee stock awards and
    purchase plans."
    Source: SMMT 10-Q filed 2026-04-30 (period ended 2026-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1599298/000159929826000039/smmt-20260331.htm
```

**What the excerpts say:** In each annual report and in the Q1 2025 10-Q, Summit concluded that its cash, cash equivalents and short-term investments will fund operating cash needs for at least the next 12 months [1] [2] [4]. The FY2025 10-K ties that to the private placement and at-the-market sales in 2025 [1] and repeats it in the financial statement notes [3]. Excerpt [5] is a cash-flow line item and doesn't answer the question; it is included because it is what the tool returned.

### 3. Pulse Biosciences: FDA status of the cardiac surgical clamp

```
python ask.py --ticker PLSE "What is the regulatory status of the cardiac surgical clamp with the FDA?"
```

```text
Q: What is the regulatory status of the cardiac surgical clamp with the FDA?

Excerpts quoted verbatim from the filings, most relevant first:

[1] "The device was designed with the input of key physicians in cardiac surgery, and we believe it
    will offer a highly differentiated option relative to the standard of care thermal modalities.
    Since 2023, we have been meeting with the FDA to discuss the regulatory requirements for a
    potential 510(k) clearance or other approval to market our cardiac clamp in the United States.
    Today, we plan to pursue a PMA application for FDA approval to market the cardiac clamp
    specifically as a surgical way to treat AF."
    Source: PLSE 10-Q filed 2025-11-05 (period ended 2025-09-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1625101/000143774925033354/plse20250930_10q.htm
    Same text also in: 10-Q 2025-08-12, 10-Q 2025-05-08, 10-K 2025-03-31

[2] "The device was designed with the input of key physicians in cardiac surgery, and we believe it
    will offer a highly differentiated option relative to the standard of care thermal modalities.
    Today, we plan to pursue a PMA application for FDA approval to market the cardiac clamp
    specifically as a surgical way to treat both paroxysmal and persistent AF. Seeking an AF
    indication through a PMA application will require pivotal clinical data to support the
    application."
    Source: PLSE 10-Q filed 2026-11-05 (period ended 2026-09-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1625101/000143774926035267/plse20260930_10q.htm
    Same text also in: 10-Q 2026-08-06

[3] "The device was designed with the input of key physicians in cardiac surgery, and we believe it
    will offer a highly differentiated option relative to the standard of care thermal modalities.
    Today, we plan to pursue a PMA application for FDA approval to market the cardiac clamp
    specifically as a surgical way to treat AF. Seeking an AF indication through a PMA application
    will require pivotal clinical data to support the application."
    Source: PLSE 10-Q filed 2026-05-14 (period ended 2026-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1625101/000143774926016897/plse20260331_10q.htm
    Same text also in: 10-K 2026-02-19

[4] "Separately, we have already enrolled thirty patients in our first-in-human clinical feasibility
    study of the cardiac clamp, a multi-site study of AF in the Netherlands. All of the patients in
    our first-in-human study have tolerated the procedure well and acute data have been
    encouraging."
    Source: PLSE 10-Q filed 2025-05-08 (period ended 2025-03-31), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1625101/000143774925015565/plse20250331_10q.htm
    Same text also in: 10-K 2025-03-31

[5] "All of the patients in our first-in-human study have tolerated the procedure well and acute
    data have been encouraging. The data has served to provide an initial safety profile in support
    of the IDE submission for the pivotal clinical trial of our cardiac surgical ablation clamp as a
    surgical way to treat AF."
    Source: PLSE 10-Q filed 2025-08-12 (period ended 2025-06-30), Part I, Item 2. Management's Discussion and Analysis of Financial Condition and Results of Operations
    https://www.sec.gov/Archives/edgar/data/1625101/000143774925026209/plse20250630_10q.htm
```

**What the excerpts say:** Pulse has met with the FDA since 2023 about the requirements for a 510(k) clearance or other approval [1], and plans to pursue a PMA application to market the clamp as a surgical treatment for AF [1] [3], which the November 2026 10-Q describes as both paroxysmal and persistent AF [2]. A PMA for an AF indication will require pivotal clinical data [2] [3]. Thirty patients had been enrolled in a first-in-human feasibility study in the Netherlands as of the Q1 2025 10-Q [4], and that data provides an initial safety profile supporting the IDE submission for the pivotal trial [5].

## Limitations

- **Extractive only.** The tool shows what the filings say; it does not summarise or reason across excerpts. Read all of the excerpts, not only the first one: the most relevant sentence is sometimes ranked second or third, and a cash-flow line item can rank above a narrative statement (see excerpt [5] in example 2).
- **Recent reports only.** The window is set with `--years` (default 2). Press releases, 8-Ks, 6-Ks and earnings call transcripts are not included by default (`--forms` can add 8-K or 6-K, but their main document is often just a cover page).
- **Only the main document is read.** Most 10-K, 10-Q and 20-F filings put the whole report in the main document. Canadian 40-F filers usually attach the annual information form and MD&A as exhibits, which aren't indexed yet, so expect thin answers for them.
- **Companies that don't file these forms** (funds, ETFs, most trusts) have nothing to index; the tool says so.
- **First use takes a few minutes per company.** On a Windows laptop (CPU only), indexing 8 filings took about 3 minutes for Summit and 6.5 minutes for Pulse. Large companies with long reports take longer.
- **Section labels come from the document's own Item headings.** Filings with unusual layouts may get coarser labels. The link always points to the exact source document.
- **Wording counts.** Retrieval is semantic, but phrasing a question the way a filing would ("sufficient to fund operating requirements for the next twelve months") usually ranks the most direct statement first.

## Project layout

```
ask.py              CLI: question in, cited verbatim excerpts out
ingest.py           CLI: download, parse, chunk, embed and index filings
verify.py           CLI: check every excerpt against its cited filing and section
secrag/edgar.py     EDGAR API client (ticker -> CIK, filing list, download)
secrag/parse.py     HTML -> lines -> Part/Item sections -> sentences -> chunks
secrag/store.py     sentence-transformers embeddings and ChromaDB storage
secrag/answer.py    retrieval, sentence scoring, de-duplication across filings
secrag/config.py    settings from .env
tests/              unit tests (offline; use a toy embedder)
```
