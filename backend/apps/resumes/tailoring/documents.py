"""Render resume content as DOCX and PDF with the same simple, ATS-friendly layout.

One column, standard headings, real text, and no tables, images or text boxes.
"""

import io
import re
from html import escape

import docx
import pymupdf
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor


def outline(data):
    """The document as a list of (kind, text). Both formats are drawn from this."""
    contact = data["contact"]
    items = [("name", contact["name"])]
    details = [contact["location"], contact["phone"], contact["email"], *contact["links"]]
    items.append(("contact", [d for d in details if d]))

    def section(title, content):
        if content:
            items.append(("heading", title))
            items.extend(content)

    def bullets(lines):
        return [("bullet", line) for line in lines if line]

    section("Summary", [("text", data["summary"])] if data["summary"] else [])
    section("Skills", [("text", ", ".join(data["skills"]))] if data["skills"] else [])

    experience = []
    for job in data["experience"]:
        experience.append(("title", _join(", ", job["title"], job["company"])))
        experience.append(("detail", _join(" | ", job["location"], _join(" – ", job["start_date"], job["end_date"]))))
        experience += bullets(job["description"])
    section("Experience", experience)

    projects = []
    for project in data["projects"]:
        projects.append(("title", project["name"]))
        projects.append(("detail", _join(" | ", ", ".join(project["technologies"]), project["link"])))
        projects += bullets(project["description"])
    section("Projects", projects)

    education = []
    for item in data["education"]:
        education.append(("title", item["degree"] or item["institution"]))
        school = item["institution"] if item["degree"] else ""
        education.append(("detail", _join(" | ", school, _join(" – ", item["start_date"], item["end_date"]))))
        education += bullets(item["details"])
    section("Education", education)

    section("Certifications", bullets(data["certifications"]))
    section("Achievements", bullets(data["achievements"]))
    section("Additional Information", [("text", line) for line in data["other"].split("\n") if line.strip()])
    return [(kind, value) for kind, value in items if value]


def _join(separator, *parts):
    return separator.join(part for part in parts if part)


def _link_target(text):
    if "@" in text and " " not in text:
        return f"mailto:{text}"
    if text.startswith(("http://", "https://")):
        return text
    if text.lower().startswith(("www.", "linkedin.com/", "github.com/")):
        return f"https://{text}"
    return ""


def _link_label(text):
    return text.removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")


# --- DOCX ------------------------------------------------------------------


def render_docx(data):
    document = docx.Document()
    section = document.sections[0]
    section.page_width, section.page_height = Pt(595), Pt(842)  # A4
    section.left_margin = section.right_margin = Pt(50)
    section.top_margin = section.bottom_margin = Pt(42)
    _style(document, "Normal", 10.5, after=3)
    _style(document, "Title", 20, bold=True, after=2)
    _style(document, "Heading 1", 12, bold=True, before=10, after=4)
    _style(document, "Heading 2", 10.5, bold=True, before=5, after=0)
    _style(document, "List Bullet", 10.5, after=2)
    document.core_properties.title = _join(" ", data["contact"]["name"], "Resume")
    document.core_properties.author = data["contact"]["name"]

    for kind, value in outline(data):
        if kind == "name":
            document.add_paragraph(value, style="Title").alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "contact":
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for index, item in enumerate(value):
                if index:
                    paragraph.add_run(" | ")
                _add_text_or_link(paragraph, item)
        elif kind == "heading":
            _add_rule(document.add_paragraph(value, style="Heading 1"))
        elif kind == "title":
            document.add_paragraph(value, style="Heading 2")
        elif kind == "detail":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.keep_with_next = True
            paragraph.add_run(value).font.color.rgb = RGBColor(0x52, 0x52, 0x52)
        else:
            document.add_paragraph(value, style="List Bullet" if kind == "bullet" else "Normal")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _style(document, name, size, bold=False, before=0, after=0):
    style = document.styles[name]
    style.font.name, style.font.size, style.font.bold = "Calibri", Pt(size), bold
    style.font.color.rgb = RGBColor(0x17, 0x17, 0x17)
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attribute in list(fonts.attrib):
        if "Theme" in attribute:  # Theme fonts would override Calibri.
            del fonts.attrib[attribute]
    for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        fonts.set(qn(attribute), "Calibri")
    style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(before), Pt(after)
    style.paragraph_format.line_spacing = 1.05
    borders = style.element.get_or_add_pPr().find(qn("w:pBdr"))
    if borders is not None:
        borders.getparent().remove(borders)


def _add_rule(paragraph):
    borders, bottom = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
    for name, value in (("val", "single"), ("sz", "4"), ("space", "1"), ("color", "A3A3A3")):
        bottom.set(qn(f"w:{name}"), value)
    borders.append(bottom)
    paragraph._p.get_or_add_pPr().insert_element_before(borders, "w:shd", "w:tabs", "w:spacing", "w:ind", "w:jc", "w:rPr")


def _add_text_or_link(paragraph, text):
    target = _link_target(text)
    if not target:
        paragraph.add_run(text)
        return
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(target, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = paragraph.add_run(_link_label(text))
    run.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)
    link.append(run._r)
    paragraph._p.append(link)


# --- PDF -------------------------------------------------------------------

_CSS = """
body { font-family: sans-serif; font-size: 9.5pt; line-height: 1.3; color: #171717; }
.name { font-size: 18pt; font-weight: bold; text-align: center; margin: 0 0 3pt 0; }
.contact { text-align: center; margin: 0 0 4pt 0; }
.heading { font-size: 11pt; font-weight: bold; margin: 9pt 0 4pt 0; border-bottom: 0.5pt solid #a3a3a3; }
.title { font-weight: bold; margin: 5pt 0 0 0; }
.detail { color: #525252; margin: 0 0 2pt 0; }
.text { margin: 0 0 3pt 0; }
ul { margin: 0; padding-left: 13pt; }
li { margin: 0 0 2pt 0; }
a { color: #1d4ed8; text-decoration: none; }
"""


def render_pdf(data):
    html, in_list = [], False
    for kind, value in outline(data):
        if in_list and kind != "bullet":
            html.append("</ul>")
            in_list = False
        if kind == "bullet":
            if not in_list:
                html.append("<ul>")
                in_list = True
            html.append(f"<li>{escape(value)}</li>")
        elif kind == "contact":
            html.append(f'<p class="contact">{" | ".join(_html_link(item) for item in value)}</p>')
        else:
            html.append(f'<p class="{kind}">{escape(value)}</p>')
    if in_list:
        html.append("</ul>")

    story = pymupdf.Story(html=f"<body>{''.join(html)}</body>", user_css=_CSS)
    page = pymupdf.paper_rect("a4")
    area = page + (50, 42, -50, -42)
    document = story.write_with_links(lambda number, filled: (page, area, None))
    document.set_metadata({"title": _join(" ", data["contact"]["name"], "Resume"), "author": data["contact"]["name"]})
    document.subset_fonts()
    _expand_ligatures(document)
    return document.tobytes(garbage=4, deflate=True)


_LIGATURES = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl", 0xFB05: "st", 0xFB06: "st"}
_CMAP_RANGE = re.compile(r"<([0-9a-f]+)>\s*<([0-9a-f]+)>\s*<(fb0[0-6])>", re.I)
_CMAP_CHAR = re.compile(r"(?<=[\s>])<(fb0[0-6])>", re.I)


def _expand_ligatures(document):
    """Make copied text read "fi", not the single character "\ufb01".

    The PDF engine joins such letters and cannot be told not to, and some applicant
    tracking systems cannot read them. Only the glyph-to-text map changes.
    """

    def code(value):
        text = _LIGATURES.get(value) or chr(value)
        return f"<{text.encode('utf-16-be').hex()}>"

    def expand_range(match):
        low, high, start = (int(part, 16) for part in match.groups())
        targets = " ".join(code(start + offset) for offset in range(high - low + 1))
        return f"<{match.group(1)}> <{match.group(2)}> [{targets}]"

    for xref in range(1, document.xref_length()):
        kind, value = document.xref_get_key(xref, "ToUnicode")
        if kind == "xref":
            stream = int(value.split()[0])
            cmap = document.xref_stream(stream).decode("latin-1")
            cmap = _CMAP_RANGE.sub(expand_range, cmap)
            cmap = _CMAP_CHAR.sub(lambda match: code(int(match.group(1), 16)), cmap)
            document.update_stream(stream, cmap.encode("latin-1"))


def _html_link(text):
    target = _link_target(text)
    return f'<a href="{escape(target)}">{escape(_link_label(text))}</a>' if target else escape(text)
