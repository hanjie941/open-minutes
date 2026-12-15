"""Render minutes Markdown as a clean, styled Word document.

Covers the Markdown the minutes prompt produces: headings, paragraphs, bullet and numbered
lists, GFM tables, code fences, horizontal rules and inline bold / italic / code / links.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

BODY_FONT = "Calibri"
CODE_FONT = "Consolas"
HEADER_FILL = "D9E2F3"
TBC_COLOR = RGBColor(0xC0, 0x00, 0x00)
HEADING_COLOR = RGBColor(0x1F, 0x3A, 0x5F)
TBC = "[TO BE CONFIRMED]"

_INLINE = re.compile(
    r"(?P<tbc>\[TO BE CONFIRMED\])"
    r"|`(?P<code>[^`]+)`"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|__(?P<bold2>.+?)__"
    r"|(?<![\w*])\*(?P<italic>[^*]+?)\*(?![\w*])"
    r"|(?<![\w_])_(?P<italic2>[^_]+?)_(?![\w_])"
    r"|\[(?P<link>[^\]]+)\]\((?P<url>[^)]+)\)"
)
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_BULLET = re.compile(r"^(?P<indent>\s*)[-*+]\s+(?P<text>.*)$")
_NUMBERED = re.compile(r"^(?P<indent>\s*)\d+[.)]\s+(?P<text>.*)$")
_HEADING = re.compile(r"^(?P<level>#{1,6})\s+(?P<text>.*?)\s*#*\s*$")


@dataclass(frozen=True)
class Span:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    tbc: bool = False


def parse_inline(text: str, bold: bool = False, italic: bool = False) -> list[Span]:
    """Split a line into styled spans. Nested bold/italic is handled recursively."""
    spans: list[Span] = []
    position = 0
    for match in _INLINE.finditer(text):
        if match.start() > position:
            spans.append(Span(text[position : match.start()], bold=bold, italic=italic))
        if match.group("tbc"):
            spans.append(Span(TBC, bold=True, italic=italic, tbc=True))
        elif match.group("code") is not None:
            spans.append(Span(match.group("code"), bold=bold, italic=italic, code=True))
        elif match.group("bold") is not None or match.group("bold2") is not None:
            spans.extend(parse_inline(match.group("bold") or match.group("bold2"), True, italic))
        elif match.group("italic") is not None or match.group("italic2") is not None:
            spans.extend(parse_inline(match.group("italic") or match.group("italic2"), bold, True))
        elif match.group("link") is not None:
            spans.extend(parse_inline(match.group("link"), bold, italic))
        position = match.end()
    if position < len(text):
        spans.append(Span(text[position:], bold=bold, italic=italic))
    return spans


def _split_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", row)]


@dataclass
class Block:
    kind: str  # heading | paragraph | bullet | numbered | table | code | rule
    text: str = ""
    level: int = 0
    rows: list[list[str]] | None = None


def parse_blocks(markdown: str) -> list[Block]:
    """Group Markdown lines into blocks."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    paragraph: list[str] = []
    i = 0

    def flush() -> None:
        if paragraph:
            blocks.append(Block("paragraph", " ".join(part.strip() for part in paragraph)))
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            flush()
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            blocks.append(Block("code", "\n".join(code)))
            i += 1
            continue
        if not stripped:
            flush()
            i += 1
            continue
        heading = _HEADING.match(stripped)
        if heading:
            flush()
            blocks.append(Block("heading", heading.group("text"), len(heading.group("level"))))
            i += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            flush()
            blocks.append(Block("rule"))
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_split_row(stripped)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        bullet = _BULLET.match(line)
        numbered = _NUMBERED.match(line)
        if bullet or numbered:
            flush()
            match = bullet or numbered
            assert match is not None
            level = len(match.group("indent").replace("\t", "  ")) // 2
            blocks.append(Block("bullet" if bullet else "numbered", match.group("text"), min(level, 2)))
            i += 1
            continue
        if stripped.startswith(">"):
            stripped = stripped.lstrip("> ")
        paragraph.append(stripped)
        i += 1
    flush()
    return blocks


def _add_runs(paragraph, text: str, bold: bool = False) -> None:  # type: ignore[no-untyped-def]
    for span in parse_inline(text, bold=bold):
        run = paragraph.add_run(span.text)
        run.bold = span.bold or None
        run.italic = span.italic or None
        if span.code:
            run.font.name = CODE_FONT
            run._element.rPr.rFonts.set(qn("w:eastAsia"), CODE_FONT)
        if span.tbc:
            run.font.color.rgb = TBC_COLOR
            run.bold = True


def _shade(cell, fill: str) -> None:  # type: ignore[no-untyped-def]
    properties = cell._element.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def _style_document(document) -> None:  # type: ignore[no-untyped-def]
    normal = document.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    for level in range(1, 4):
        style = document.styles[f"Heading {level}"]
        style.font.name = BODY_FONT
        style.font.color.rgb = HEADING_COLOR
        style.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        style.element.rPr.rFonts.set(qn("w:ascii"), BODY_FONT)
        style.element.rPr.rFonts.set(qn("w:hAnsi"), BODY_FONT)


def markdown_to_document(markdown: str):  # type: ignore[no-untyped-def]
    """Build a python-docx Document from Markdown."""
    document = Document()
    _style_document(document)
    for block in parse_blocks(markdown):
        if block.kind == "heading":
            heading = document.add_heading(level=min(block.level, 4))
            _add_runs(heading, block.text)
        elif block.kind == "paragraph":
            _add_runs(document.add_paragraph(), block.text)
        elif block.kind in ("bullet", "numbered"):
            base = "List Bullet" if block.kind == "bullet" else "List Number"
            style = base if block.level == 0 else f"{base} {block.level + 1}"
            _add_runs(document.add_paragraph(style=style), block.text)
        elif block.kind == "code":
            paragraph = document.add_paragraph()
            run = paragraph.add_run(block.text)
            run.font.name = CODE_FONT
            run.font.size = Pt(9.5)
        elif block.kind == "rule":
            document.add_paragraph("_" * 40)
        elif block.kind == "table" and block.rows:
            width = max(len(row) for row in block.rows)
            table = document.add_table(rows=len(block.rows), cols=width)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.LEFT
            for r, row in enumerate(block.rows):
                for c in range(width):
                    cell = table.cell(r, c)
                    _add_runs(cell.paragraphs[0], row[c] if c < len(row) else "", bold=r == 0)
                    if r == 0:
                        _shade(cell, HEADER_FILL)
            document.add_paragraph()
    return document


def export_docx(markdown: str, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_to_document(markdown).save(str(output_path))
    return output_path


def iter_runs(document) -> Iterator:  # type: ignore[no-untyped-def]
    """Every run in body paragraphs and table cells (handy for tests and checks)."""
    for paragraph in document.paragraphs:
        yield from paragraph.runs
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    yield from paragraph.runs
