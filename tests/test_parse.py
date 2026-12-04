from secrag.parse import chunk_section, html_to_lines, split_sections, split_sentences

HTML = """
<html><body>
<ix:header><ix:hidden>hidden-fact-should-not-appear</ix:hidden></ix:header>
<div><span>Table of Contents</span></div>
<table>
<tr><td>PART I</td><td></td></tr>
<tr><td>Item 1.</td><td>Financial Statements</td><td>3</td></tr>
<tr><td>Item 2.</td><td>Management's Discussion and Analysis</td><td>20</td></tr>
<tr><td>PART II</td></tr>
<tr><td>Item 1A.</td><td>Risk Factors</td><td>40</td></tr>
</table>
<p style="text-align:center">PART I. FINANCIAL INFORMATION</p>
<p>Item 1. Financial Statements</p>
<p>%s</p>
<p>12</p>
<p><b>Item 2.</b></p>
<p><b>Management&#8217;s Discussion and Analysis of Financial Condition</b></p>
<p>We expect to complete <span>enrollment</span> in the Phase 3 trial in 2025. %s</p>
<table><tr><td>Research and development</td><td>$</td><td>1,234</td></tr></table>
<p>PART II. OTHER INFORMATION</p>
<p>Item 1A. Risk Factors</p>
<p>%s</p>
<p>Item 3. Defaults Upon Senior Securities</p>
<p>None.</p>
</body></html>
""" % ("Balance sheet text. " * 30, "More MD&A detail. " * 30, "Risk text here. " * 30)


def test_sections():
    lines = html_to_lines(HTML)
    assert not any("hidden-fact" in l for l in lines)
    assert "Research and development | 1,234" in lines
    secs = split_sections(lines)
    labels = [s.label for s in secs]
    assert labels == [
        "Part I, Item 1. Financial Statements",
        "Part I, Item 2. Management's Discussion and Analysis of Financial Condition",
        "Part II, Item 1A. Risk Factors",
    ], labels
    mdna = secs[1].text
    assert "We expect to complete enrollment in the Phase 3 trial in 2025." in mdna


def test_sentences():
    s = split_sentences(
        "The U.S. Food and Drug Administration (FDA) accepted the BLA. "
        "Enrollment completed in Q2 2024. See Note 5. It is done."
    )
    assert s[0] == "The U.S. Food and Drug Administration (FDA) accepted the BLA."
    assert s[1] == "Enrollment completed in Q2 2024."


def test_chunks_cover_all_text():
    secs = split_sections(html_to_lines(HTML))
    chunks = chunk_section(secs[1], target_words=40, max_words=60)
    assert len(chunks) > 1
    joined = " ".join(c.replace("\n", " ") for c in chunks)
    for para in secs[1].paragraphs:
        assert para in joined or all(w in joined for w in para.split()[:5])


def test_financial_statement_notes_get_own_section():
    lines = ["PART IV", "Item 16. Form 10-K Summary", "None. " * 60,
             "Notes to Consolidated Financial Statements", "Liquidity text. " * 40]
    labels = [s.label for s in split_sections(lines)]
    assert labels[-1] == "Part IV, Notes to Consolidated Financial Statements"
