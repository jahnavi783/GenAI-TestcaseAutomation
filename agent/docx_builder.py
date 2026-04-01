"""
DOCX builder for the Test Case Generator.
Produces a clean .docx report with:
  - Cover page
  - BDD Scenarios section  (rendered as preformatted Gherkin text)
  - Functional Test Cases  (rendered as a styled table)
"""

import os
import re
from datetime import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Inches

# ── Colour palette ────────────────────────────────────────────────────────────
CLR_DARK_BLUE = RGBColor(0x1F, 0x4E, 0x79)
CLR_MID_BLUE  = RGBColor(0x2E, 0x74, 0xB5)
CLR_WHITE     = "FFFFFF"
CLR_TBL_HDR   = "1F4E79"
CLR_TBL_ALT   = "DEEAF1"
CLR_GHERKIN   = RGBColor(0x1E, 0x1E, 0x2E)   # dark background feel in text


# =============================================================================
# PUBLIC API
# =============================================================================

def build_test_docx(ctx: dict) -> str:
    """
    Builds a .docx test case document from the pipeline context.
    Returns the saved file path.
    """
    doc = Document()
    _set_default_font(doc)

    repo   = ctx.get("repo", os.getenv("GITHUB_REPO", "Unknown"))
    owner  = ctx.get("owner", os.getenv("GITHUB_OWNER", ""))
    branch = ctx.get("branch", "main")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ── Cover ─────────────────────────────────────────────────────────────────
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run("Test Case Document")
    run.bold = True
    run.font.size = Pt(26)
    run.font.color.rgb = CLR_DARK_BLUE
    run.font.name = "Arial"

    sub_para = doc.add_paragraph()
    sub_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = sub_para.add_run(f"{owner}/{repo}")
    sub_run.font.size = Pt(14)
    sub_run.font.color.rgb = CLR_MID_BLUE
    sub_run.font.name = "Arial"

    doc.add_paragraph()

    # ── Metadata table ────────────────────────────────────────────────────────
    _add_heading(doc, "Document Information", level=1)
    meta = [
        ("Repository", f"{owner}/{repo}"),
        ("Branch",     branch),
        ("Generated",  now_str),
    ]
    tbl = _make_table(doc, rows=len(meta), cols=2, col_widths=[2160, 7200])
    for i, (label, value) in enumerate(meta):
        fill = CLR_TBL_ALT if i % 2 == 0 else CLR_WHITE
        _cell(tbl, i, 0, label, bold=True, fill=fill)
        _cell(tbl, i, 1, value, fill=fill)
    doc.add_paragraph()

    # ── BDD Scenarios ─────────────────────────────────────────────────────────
    _add_heading(doc, "BDD Scenarios (Gherkin)", level=1)
    bdd_text = ctx.get("bdd_scenarios", "")
    if bdd_text:
        _render_gherkin(doc, bdd_text)
    else:
        doc.add_paragraph("No BDD scenarios generated.")

    doc.add_page_break()

    # ── Functional Test Cases ─────────────────────────────────────────────────
    _add_heading(doc, "Functional Test Cases", level=1)
    functional_text = ctx.get("functional_tests", "")
    if functional_text:
        _render_functional_table(doc, functional_text)
    else:
        doc.add_paragraph("No functional test cases generated.")

    # ── Save ──────────────────────────────────────────────────────────────────
    tests_folder = os.getenv("TESTS_FOLDER", "./generated_tests")
    os.makedirs(tests_folder, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_repo = repo.replace("/", "_").replace(" ", "_")
    filename  = f"test_cases_{safe_repo}_{timestamp}.docx"
    filepath  = os.path.join(tests_folder, filename)
    doc.save(filepath)
    return filepath


# =============================================================================
# RENDERING HELPERS
# =============================================================================

def _render_gherkin(doc: Document, text: str) -> None:
    """Renders Gherkin text with colour-coded keywords in a monospace style."""
    # Strip ```gherkin fences if present
    text = re.sub(r"^```gherkin\s*", "", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"```\s*$", "", text.strip())

    KEYWORD_COLORS = {
        "Feature":          RGBColor(0x00, 0x5C, 0xB8),
        "Scenario":         RGBColor(0x00, 0x7A, 0x33),
        "Scenario Outline": RGBColor(0x00, 0x7A, 0x33),
        "Given":            RGBColor(0x7B, 0x36, 0x8A),
        "When":             RGBColor(0xC0, 0x6A, 0x00),
        "Then":             RGBColor(0x00, 0x6B, 0x6B),
        "And":              RGBColor(0x55, 0x55, 0x55),
        "But":              RGBColor(0x88, 0x00, 0x00),
        "Examples":         RGBColor(0x1F, 0x4E, 0x79),
    }

    for line in text.splitlines():
        stripped = line.strip()
        para = doc.add_paragraph()
        para.paragraph_format.space_after  = Pt(1)
        para.paragraph_format.space_before = Pt(1)

        # Indent based on content
        if stripped.startswith("|"):
            para.paragraph_format.left_indent = Inches(1.0)
        elif stripped.startswith(("#", "@")):
            para.paragraph_format.left_indent = Inches(0.2)
        elif any(stripped.startswith(kw) for kw in ("Feature", "Background")):
            para.paragraph_format.left_indent = Inches(0.0)
        elif stripped.startswith("Scenario"):
            para.paragraph_format.left_indent = Inches(0.3)
        elif stripped.startswith("Examples"):
            para.paragraph_format.left_indent = Inches(0.6)
        else:
            para.paragraph_format.left_indent = Inches(0.6)

        # Find matching keyword
        matched_kw = None
        for kw in sorted(KEYWORD_COLORS, key=len, reverse=True):
            if stripped.startswith(kw):
                matched_kw = kw
                break

        if matched_kw:
            kw_run = para.add_run(matched_kw)
            kw_run.bold = True
            kw_run.font.color.rgb = KEYWORD_COLORS[matched_kw]
            kw_run.font.name = "Courier New"
            kw_run.font.size = Pt(9.5)

            rest = stripped[len(matched_kw):]
            if rest:
                rest_run = para.add_run(rest)
                rest_run.font.name = "Courier New"
                rest_run.font.size = Pt(9.5)
        else:
            run = para.add_run(line)
            run.font.name = "Courier New"
            run.font.size = Pt(9.5)
            if stripped.startswith("#"):
                run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
                run.italic = True


def _render_functional_table(doc: Document, text: str) -> None:
    """
    Parses a markdown table from the LLM output and renders it as a styled docx table.
    Falls back to raw text if parsing fails.
    """
    rows = _parse_markdown_table(text)
    if not rows or len(rows) < 2:
        # Fallback: plain text
        para = doc.add_paragraph(text)
        para.runs[0].font.name = "Courier New"
        para.runs[0].font.size = Pt(9)
        return

    header = rows[0]
    data   = rows[1:]
    ncols  = len(header)

    tbl = doc.add_table(rows=1 + len(data), cols=ncols)
    tbl.style = "Table Grid"

    # Set column widths (distribute across page)
    total_width = 9360  # twips ≈ 6.5 inches
    col_widths  = _distribute_widths(header, total_width)
    for i, col in enumerate(tbl.columns):
        col.width = col_widths[i] if i < len(col_widths) else total_width // ncols

    # Header row
    hdr_row = tbl.rows[0]
    for j, cell_text in enumerate(header):
        if j >= ncols:
            break
        cell = hdr_row.cells[j]
        _shade_cell(cell, CLR_TBL_HDR)
        para = cell.paragraphs[0]
        run  = para.add_run(cell_text.strip())
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        run.font.name = "Arial"
        run.font.size = Pt(9)

    # Data rows
    for i, row_data in enumerate(data):
        tr = tbl.rows[i + 1]
        fill = CLR_TBL_ALT if i % 2 == 0 else CLR_WHITE
        for j, cell_text in enumerate(row_data):
            if j >= ncols:
                break
            cell = tr.cells[j]
            _shade_cell(cell, fill)
            para = cell.paragraphs[0]
            # Handle <br> line breaks
            parts = cell_text.strip().split("<br>")
            for k, part in enumerate(parts):
                run = para.add_run(part.strip())
                run.font.name = "Arial"
                run.font.size = Pt(8.5)
                if k < len(parts) - 1:
                    para.add_run("\n").font.size = Pt(8.5)


def _parse_markdown_table(text: str) -> list[list[str]]:
    """
    Extracts rows from a markdown pipe table.
    Skips the separator row (---|---).
    """
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        if re.match(r"^\|[\s\-|:]+\|$", line):
            continue   # separator row
        cells = [c for c in line.split("|") if c != ""]
        rows.append(cells)
    return rows


def _distribute_widths(headers: list[str], total: int) -> list[int]:
    """Simple proportional width based on header label length."""
    lengths = [max(len(h), 4) for h in headers]
    total_len = sum(lengths)
    return [int(total * l / total_len) for l in lengths]


# =============================================================================
# SHARED DOCX HELPERS
# =============================================================================

def _set_default_font(doc: Document) -> None:
    from docx.oxml.ns import qn as _qn
    styles = doc.styles["Normal"]
    font   = styles.font
    font.name = "Arial"
    font.size = Pt(10)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    para = doc.add_heading(text, level=level)
    for run in para.runs:
        run.font.color.rgb = CLR_DARK_BLUE if level == 1 else CLR_MID_BLUE
        run.font.name = "Arial"


def _make_table(doc: Document, rows: int, cols: int, col_widths: list[int]) -> object:
    tbl = doc.add_table(rows=rows, cols=cols)
    tbl.style = "Table Grid"
    for i, col in enumerate(tbl.columns):
        if i < len(col_widths):
            col.width = col_widths[i]
    return tbl


def _cell(
    tbl,
    row: int,
    col: int,
    text: str,
    bold: bool = False,
    fill: str = CLR_WHITE,
    font_color: RGBColor | None = None,
) -> None:
    cell = tbl.cell(row, col)
    _shade_cell(cell, fill)
    para = cell.paragraphs[0]
    run  = para.add_run(text)
    run.bold = bold
    run.font.name = "Arial"
    run.font.size = Pt(9)
    if font_color:
        run.font.color.rgb = font_color
    elif fill == CLR_TBL_HDR:
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def _shade_cell(cell, fill_hex: str) -> None:
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd  = OxmlElement("w:shd")
    shd.set(qn("w:val"),   "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"),  fill_hex)
    tcPr.append(shd)
