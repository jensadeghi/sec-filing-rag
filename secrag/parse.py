"""Turn a 10-K / 10-Q HTML document into labelled sections and chunks."""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

BLOCK_TAGS = [
    "p", "div", "br", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6",
    "section", "article", "ul", "ol", "center", "font",
]
_ITEM = re.compile(r"^item\s*(\d{1,2}[abc]?)\s*[\.:\-–—]?\s*(.*)$", re.I)
_PART = re.compile(r"^part\s+(iv|i{1,3})\b[\s\.:\-–—]*(.*)$", re.I)
_PAGE_NOISE = re.compile(r"^(\d{1,3}|[ivx]{1,5}|table of contents|index)$", re.I)
_MAX_HEADING_LEN = 160
_MIN_SECTION_CHARS = 300  # drops table-of-contents entries and "None." items


@dataclass
class Section:
    part: str | None
    item: str | None
    title: str
    paragraphs: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        if self.item is None:
            return self.title
        head = f"Item {self.item.upper()}. {self.title}".strip()
        return f"Part {self.part}, {head}" if self.part else head

    @property
    def text(self) -> str:
        return "\n".join(self.paragraphs)


def html_to_lines(html: str | bytes) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "head", "title"]):
        tag.decompose()
    # Inline XBRL keeps hidden machine-readable facts in <ix:header>.
    for tag in soup.find_all(["ix:header", "ix:hidden"]):
        tag.decompose()
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none", re.I)):
        tag.decompose()

    # Flatten each table row into one " | "-separated line.
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [_clean(td.get_text(" ")) for td in tr.find_all(["td", "th"])]
            cells = [c for c in cells if c and c not in {"$", "%", ")"}]
            if cells:
                rows.append(" | ".join(cells))
        table.replace_with(NavigableString("\n" + "\n".join(rows) + "\n"))

    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")

    lines = []
    for raw in soup.get_text("").split("\n"):
        line = _clean(raw)
        if line and not _PAGE_NOISE.match(line):
            lines.append(line)
    return lines


def _clean(s: str) -> str:
    s = s.replace("\xa0", " ").replace("​", "")
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def _heading_title(text: str) -> str:
    text = text.replace("|", " ")
    text = re.sub(r"\s+\d{1,3}$", "", text)  # trailing page number from a TOC row
    return _clean(text).rstrip(".")


def split_sections(lines: list[str]) -> list[Section]:
    sections = [Section(part=None, item=None, title="Cover page and introductory text")]
    part = None
    i = 0
    while i < len(lines):
        line = lines[i]
        probe = _clean(line.replace("|", " "))
        if len(probe) <= _MAX_HEADING_LEN:
            m = _PART.match(probe)
            if m:
                part = m.group(1).upper()
                rest = m.group(2)
                m2 = _ITEM.match(rest) if rest else None
                if not m2:
                    i += 1
                    continue
                probe = rest
            m = _ITEM.match(probe)
            if m:
                title = _heading_title(m.group(2))
                if not title and i + 1 < len(lines) and len(lines[i + 1]) <= _MAX_HEADING_LEN \
                        and not _ITEM.match(lines[i + 1]) and not _PART.match(lines[i + 1]):
                    title = _heading_title(lines[i + 1])
                    i += 1
                sections.append(Section(part=part, item=m.group(1).upper(), title=title))
                i += 1
                continue
        sections[-1].paragraphs.append(line)
        i += 1
    return [s for s in sections if len(s.text) >= _MIN_SECTION_CHARS]


# ---- sentences and chunks -------------------------------------------------

_ABBREV = {
    "u.s.", "inc.", "co.", "corp.", "ltd.", "no.", "nos.", "e.g.", "i.e.", "vs.", "mr.",
    "ms.", "dr.", "st.", "approx.", "u.k.", "n.a.", "jan.", "feb.", "mar.", "apr.",
    "jun.", "jul.", "aug.", "sep.", "sept.", "oct.", "nov.", "dec.", "fig.", "et al.",
    "al.", "ph.d.", "l.p.", "llc.", "s.a.", "b.v.", "n.v.", "a.g.", "sec.", "approx.",
}
_SPLIT = re.compile(r'(?<=[.!?])["\')]?\s+(?=["(\[]?[A-Z0-9])')


def split_sentences(text: str) -> list[str]:
    parts = _SPLIT.split(text)
    out: list[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if out:
            last_word = out[-1].rsplit(" ", 1)[-1].lower()
            if last_word in _ABBREV or re.fullmatch(r"[a-z]\.", last_word):
                out[-1] = f"{out[-1]} {p}"
                continue
        out.append(p)
    return out


def chunk_section(section: Section, target_words: int = 180, max_words: int = 250) -> list[str]:
    """Pack whole paragraphs into chunks of about `target_words` words.

    A paragraph longer than `max_words` is split on sentence boundaries.
    """
    units: list[str] = []
    for para in section.paragraphs:
        if len(para.split()) <= max_words:
            units.append(para)
        else:
            buf: list[str] = []
            for sent in split_sentences(para):
                if buf and len(" ".join(buf + [sent]).split()) > target_words:
                    units.append(" ".join(buf))
                    buf = []
                buf.append(sent)
            if buf:
                units.append(" ".join(buf))

    chunks: list[str] = []
    buf, n = [], 0
    for u in units:
        w = len(u.split())
        if buf and n + w > target_words:
            chunks.append("\n".join(buf))
            buf, n = [], 0
        buf.append(u)
        n += w
    if buf:
        chunks.append("\n".join(buf))
    return chunks
