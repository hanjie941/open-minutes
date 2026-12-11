from docx import Document

from open_minutes.docx_export import (
    CODE_FONT,
    HEADER_FILL,
    TBC,
    TBC_COLOR,
    export_docx,
    iter_runs,
    markdown_to_document,
    parse_blocks,
    parse_inline,
)

from .conftest import DEMO

SAMPLE = """# Weekly Sync

## Meeting Details

| Field | Value |
|-------|-------|
| Date | [TO BE CONFIRMED] |
| Tool | `open-minutes` |

## Topics Discussed

- **Beta** is ready *(inferred)* [00:00:10]
  - nested detail
1. First step
2. Second step

Plain paragraph with a [link](https://example.com) and `code`.

```
raw code block
```
"""


def test_parse_blocks_kinds():
    kinds = [b.kind for b in parse_blocks(SAMPLE)]
    assert kinds == ["heading", "heading", "table", "heading", "bullet", "bullet", "numbered", "numbered", "paragraph", "code"]
    table = parse_blocks(SAMPLE)[2]
    assert table.rows[0] == ["Field", "Value"] and table.rows[2][1] == "`open-minutes`"
    nested = parse_blocks(SAMPLE)[5]
    assert nested.level == 1


def test_parse_inline_marks():
    spans = parse_inline("**Bold [TO BE CONFIRMED]** and *it* and `x`")
    assert any(s.bold and s.text == "Bold " for s in spans)
    assert any(s.tbc and s.bold for s in spans)
    assert any(s.italic and s.text == "it" for s in spans)
    assert any(s.code and s.text == "x" for s in spans)


def test_document_styles(tmp_path):
    path = export_docx(SAMPLE, tmp_path / "out" / "minutes.docx")
    document = Document(str(path))

    assert document.styles["Normal"].font.name == "Calibri"
    headings = [p for p in document.paragraphs if p.style.name.startswith("Heading")]
    assert [h.text for h in headings] == ["Weekly Sync", "Meeting Details", "Topics Discussed"]

    runs = list(iter_runs(document))
    tbc = [r for r in runs if r.text == TBC]
    assert tbc and all(r.bold and r.font.color.rgb == TBC_COLOR for r in tbc)
    code = [r for r in runs if r.text in ("open-minutes", "code")]
    assert code and all(r.font.name == CODE_FONT for r in code)

    table = document.tables[0]
    header_xml = table.cell(0, 0)._element.xml
    assert HEADER_FILL in header_xml
    assert all(run.bold for run in table.cell(0, 0).paragraphs[0].runs)
    assert table.cell(1, 1).text == TBC

    styles = [p.style.name for p in document.paragraphs if p.text in ("First step", "nested detail")]
    assert styles == ["List Bullet 2", "List Number"]
    assert not any("example.com" in r.text for r in runs)


def test_demo_minutes_render():
    document = markdown_to_document((DEMO / "sample" / "demo-meeting.minutes.md").read_text(encoding="utf-8"))
    assert len(document.tables) >= 3
    assert any(r.text == TBC for r in iter_runs(document))
