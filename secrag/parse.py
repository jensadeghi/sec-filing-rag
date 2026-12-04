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
# Financial statements in a 10-K usually follow Item 15/16 as unnumbered F-pages.
_FS_HEAD = re.compile(
    r"^(notes to (the )?(unaudited )?(condensed )?(consolidated )?financial statements"
    r"|report of independent registered public accounting firm)$", re.I)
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
            return f"Part {self.part}, {self.title}" if self.part else self.title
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
            if _FS_HEAD.match(probe) and sections[-1].title.lower() != probe.lower():
                sections.append(Section(part=part, item=None, title=probe))
                i += 1
                continue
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
    return _merge_front_matter(sections)


def _merge_front_matter(sections: list[Section]) -> list[Section]:
    """Fold table-of-contents entries into the front matter.

    An Item heading that appears again later in the document was a table of
    contents entry, so text that follows it (forward-looking statement notices,
    summary risk factors) belongs to the front matter, not to that Item.
    """
    def key(s: Section):
        return (s.part, s.title.lower()) if s.item is None else (s.part, s.item)

    later_items = {}
    for idx, s in enumerate(sections):
        if s.item is not None:
            later_items.setdefault(s.item, []).append((idx, s.part))

    def is_toc_entry(idx: int, s: Section) -> bool:
        if s.item is None:
            return False
        return any(j > idx and (p == s.part or s.part is None or p is None)
                   for j, p in later_items[s.item])

    out: list[Section] = []
    for idx, s in enumerate(sections):
        if idx == 0 or is_toc_entry(idx, s):
            if out and out[-1].item is None and out[-1].title == sections[0].title:
                out[-1].paragraphs.extend(s.paragraphs)
            else:
                out.append(Section(part=None, item=None, title=sections[0].title,
                                   paragraphs=list(s.paragraphs)))
        else:
            out.append(s)
    return [s for s in out if len(s.text) >= _MIN_SECTION_CHARS]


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
