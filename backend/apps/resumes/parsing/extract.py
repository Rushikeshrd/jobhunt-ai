"""Turn a PDF or DOCX file into plain text lines and hyperlinks."""

import io
import re
import zipfile
from dataclasses import dataclass, field

import docx
import pymupdf
from docx.table import Table

MAX_PAGES = 20
MAX_DOCX_UNCOMPRESSED = 100 * 1024 * 1024
BULLET = "• "
_BULLET_CHARS = "•●▪■◦○‣⁃∙·➢➤►✓✔\uf0b7\uf0a7\uf0d8"
_BULLET_RE = re.compile(rf"^\s*(?:[{_BULLET_CHARS}]|[-–*](?=\s))\s*")


class InvalidResumeFile(Exception):
    """The file cannot be accepted. The message is safe to show to the user."""


_LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}


@dataclass
class ExtractedText:
    lines: list[str]
    links: list[str] = field(default_factory=list)

    @property
    def text(self):
        return "\n".join(self.lines)


def extract(data, file_type):
    return _extract_pdf(data) if file_type == "pdf" else _extract_docx(data)


def _clean(text):
    # PostgreSQL text cannot hold NUL. Tabs are kept because they separate columns.
    for joined, letters in _LIGATURES.items():
        text = text.replace(joined, letters)
    text = text.replace("\x00", "").replace("\u200b", "").replace("\xa0", " ").replace("\xad", "")
    return re.sub(r"[ \r\f\v]+", " ", text).strip()


def _mark_bullet(text):
    match = _BULLET_RE.match(text)
    return BULLET + text[match.end() :] if match else text


def _unique(items):
    return list(dict.fromkeys(items))


# --- PDF ---------------------------------------------------------------


@dataclass
class _Line:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def _extract_pdf(data):
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise InvalidResumeFile("This PDF is damaged or cannot be opened.") from exc
    with document:
        if document.needs_pass:
            raise InvalidResumeFile("This PDF is password-protected. Upload an unprotected copy.")
        if document.page_count > MAX_PAGES:
            raise InvalidResumeFile(f"This PDF has more than {MAX_PAGES} pages.")
        try:
            lines, links = [], []
            for page in document:
                lines += _page_lines(page)
                links += [link["uri"] for link in page.get_links() if link.get("uri")]
        except Exception as exc:
            raise InvalidResumeFile("This PDF is damaged or cannot be read.") from exc
    return ExtractedText(lines, _unique(links))


def _page_lines(page):
    fragments = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = _clean("".join(span["text"] for span in line["spans"]))
            if text:
                fragments.append(_Line(*line["bbox"], text))
    fragments.sort(key=lambda item: (item.y0, item.x0))

    gutter = _find_gutter(fragments, page.rect.width)
    if gutter is None:
        return _join_wrapped_bullets(_merge_rows(fragments))

    # Two columns: read left then right, restarting at each full-width line.
    result, left, right = [], [], []

    def flush():
        for column in (left, right):
            result.extend(_join_wrapped_bullets(_merge_rows(column)))
            column.clear()

    for item in fragments:
        if item.x1 <= gutter:
            left.append(item)
        elif item.x0 >= gutter:
            right.append(item)
        else:
            flush()
            result.append(_mark_bullet(item.text))
    flush()
    return result


def _find_gutter(fragments, width):
    """Find an x position separating two real columns, not just right-aligned dates."""
    if len(fragments) < 16:
        return None
    best, fewest_crossing = None, len(fragments) * 0.12
    for percent in range(25, 76):
        x = width * percent / 100
        left = [f for f in fragments if f.x1 <= x]
        right = [f for f in fragments if f.x0 >= x]
        crossing = len(fragments) - len(left) - len(right)
        if min(len(left), len(right)) < 8 or crossing >= fewest_crossing:
            continue
        # Dates and places are short; a real column holds some longer lines or section headings.
        narrow_side = min(left, right, key=lambda side: sum(len(f.text) for f in side))
        if sum(len(f.text) for f in narrow_side) / len(narrow_side) < 12:
            continue
        # Short dates on the right usually share a start or end with headings only by chance;
        # columns start most of their lines at the same x.
        starts = [round(f.x0 / 4) for f in right]
        if max(starts.count(s) for s in set(starts)) < len(right) * 0.4:
            continue
        best, fewest_crossing = x, crossing
    return best


def _merge_rows(fragments):
    """Join pieces on the same baseline, such as a job title and its right-aligned dates."""
    rows = []
    for item in fragments:
        middle = (item.y0 + item.y1) / 2
        if rows and rows[-1].y0 < middle < rows[-1].y1 and item.x0 >= rows[-1].x1 - 2:
            last = rows[-1]
            only_bullet = _BULLET_RE.fullmatch(last.text + " ")
            separator = " " if only_bullet or item.x0 - last.x1 < 12 else "\t"
            rows[-1] = _Line(last.x0, last.y0, item.x1, max(last.y1, item.y1), last.text + separator + item.text)
        else:
            rows.append(item)
    return rows


def _join_wrapped_bullets(rows):
    """Join a bullet's following lines: they are indented under it, or it ends with a comma."""
    result, bullet = [], None
    for row in rows:
        text = _mark_bullet(row.text)
        if text.startswith(BULLET):
            bullet = row
        elif bullet and (row.x0 > bullet.x0 + 3 or result[-1].endswith(",")) and 0 <= row.y0 - bullet.y0 < 2.2 * (bullet.y1 - bullet.y0):
            result[-1] = f"{result[-1]} {text}"
            bullet = _Line(bullet.x0, row.y0, row.x1, row.y1, "")
            continue
        else:
            bullet = None
        result.append(text)
    return result


# --- DOCX --------------------------------------------------------------


def _extract_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_DOCX_UNCOMPRESSED:
                raise InvalidResumeFile("This DOCX is too large when unpacked.")
        document = docx.Document(io.BytesIO(data))
        lines = []
        for section in document.sections:
            # Contact details are often placed in the page header.
            if not section.header.is_linked_to_previous:
                lines += _container_lines(section.header)
        lines += _container_lines(document)
        links = [
            rel.target_ref for rel in document.part.rels.values() if rel.is_external and "hyperlink" in rel.reltype
        ]
    except InvalidResumeFile:
        raise
    except Exception as exc:
        raise InvalidResumeFile("This DOCX is damaged or is not a Word document.") from exc
    return ExtractedText(lines, _unique(links))


def _container_lines(container):
    lines = []
    for block in container.iter_inner_content():
        if isinstance(block, Table):
            lines += _table_lines(block)
        else:
            lines += _paragraph_lines(block)
    return lines


def _table_lines(table):
    lines = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if cell._tc not in seen:  # Merged cells repeat the same element.
                seen.add(cell._tc)
                cells.append(_container_lines(cell))
        cells = [cell for cell in cells if cell]
        if cells and all(len(cell) == 1 for cell in cells):
            lines.append("\t".join(cell[0] for cell in cells))
        else:
            for cell in cells:
                lines += cell
    return lines


def _paragraph_lines(paragraph):
    properties = paragraph._p.pPr
    is_list = (properties is not None and properties.numPr is not None) or (
        paragraph.style is not None and (paragraph.style.name or "").startswith("List")
    )
    lines = []
    for part in paragraph.text.split("\n"):
        text = _clean(part)
        if text:
            text = _mark_bullet(text)
            lines.append(BULLET + text if is_list and not lines and not text.startswith(BULLET) else text)
    return lines
