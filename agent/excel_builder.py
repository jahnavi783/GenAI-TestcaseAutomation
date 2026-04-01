"""
Excel builder for the Test Case Generator.
Produces a plain .xlsx workbook with:
  - Sheet 1: Functional Test Cases  (plain table, no decoration)
  - Sheet 2: BDD Scenarios          (Gherkin text with keyword highlighting)
  - Sheet 3: Summary                (metadata + TC counts)
"""

import os
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter


# Column headers
TC_HEADERS = [
    "Test Case ID",
    "Module/ Profile",
    "Test Case Title/Description",
    "Preconditions",
    "Test Steps",
    "Test Data",
    "Expected Result",
    "Actual Result",
    "Status",
]

# Column widths in characters
TC_COL_WIDTHS = [14, 22, 40, 30, 50, 22, 40, 22, 12]

# BDD keyword colours (hex, no #) — used only in BDD sheet
CLR_FEATURE  = "005CB8"
CLR_SCENARIO = "007A33"
CLR_GIVEN    = "7B368A"
CLR_WHEN     = "C06A00"
CLR_THEN     = "006B6B"
CLR_AND      = "555555"
CLR_COMMENT  = "808080"


# =============================================================================
# PUBLIC API
# =============================================================================

def build_test_xlsx(ctx: dict) -> str:
    """
    Builds a plain .xlsx test case workbook from the pipeline context.
    Returns the saved file path.
    """
    repo    = ctx.get("repo",   os.getenv("GITHUB_REPO", "Unknown"))
    owner   = ctx.get("owner",  os.getenv("GITHUB_OWNER", ""))
    branch  = ctx.get("branch", "main")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    wb = Workbook()
    wb.remove(wb.active)   # remove default empty sheet

    # ── Sheet 1: Functional Test Cases ───────────────────────────────────────
    ws_tc = wb.create_sheet("Test Cases")
    functional_text = ctx.get("functional_tests", "")
    tc_rows = _parse_markdown_table(functional_text)
    _build_tc_sheet(ws_tc, tc_rows, owner, repo, branch, now_str)

    # ── Sheet 2: BDD Scenarios ────────────────────────────────────────────────
    ws_bdd = wb.create_sheet("BDD Scenarios")
    bdd_text = ctx.get("bdd_scenarios", "")
    _build_bdd_sheet(ws_bdd, bdd_text, owner, repo, branch, now_str)

    # ── Sheet 3: Summary ──────────────────────────────────────────────────────
    ws_sum = wb.create_sheet("Summary")
    _build_summary_sheet(ws_sum, tc_rows, owner, repo, branch, now_str)

    # ── Save ──────────────────────────────────────────────────────────────────
    tests_folder = os.getenv("TESTS_FOLDER", "./generated_tests")
    os.makedirs(tests_folder, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_repo = repo.replace("/", "_").replace(" ", "_")
    filename  = f"test_cases_{safe_repo}_{timestamp}.xlsx"
    filepath  = os.path.join(tests_folder, filename)
    wb.save(filepath)
    return filepath


# =============================================================================
# SHEET BUILDERS
# =============================================================================

def _build_tc_sheet(ws, tc_rows, owner, repo, branch, now_str):
    """Builds the Functional Test Cases sheet — plain, no decoration."""

    # Metadata rows
    ws["A1"] = f"Test Case Document — {owner}/{repo}"
    ws["A1"].font = Font(name="Arial", size=11, bold=True)
    ws["A2"] = f"Branch: {branch}   |   Generated: {now_str}"
    ws["A2"].font = Font(name="Arial", size=9)

    # Column headers (row 4)
    hdr_row = 4
    for col_idx, (header, width) in enumerate(zip(TC_HEADERS, TC_COL_WIDTHS), start=1):
        cell = ws.cell(row=hdr_row, column=col_idx, value=header)
        cell.font      = Font(name="Arial", size=9, bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.row_dimensions[hdr_row].height = 20

    # Data rows
    data_rows = tc_rows[1:] if tc_rows else []

    # Map LLM columns to sheet columns
    LLM_TO_SHEET = {
        0: 0,   # TC ID       → col 0
        1: 1,   # Module      → col 1
        2: 2,   # Title       → col 2
        3: 3,   # Precond     → col 3
        4: 4,   # Steps       → col 4
        6: 6,   # Expected    → col 6
    }

    for row_offset, llm_row in enumerate(data_rows):
        excel_row = hdr_row + 1 + row_offset
        sheet_values = [""] * 9
        for llm_col, sheet_col in LLM_TO_SHEET.items():
            if llm_col < len(llm_row):
                raw = llm_row[llm_col].strip()
                sheet_values[sheet_col] = raw.replace("<br>", "\n").replace("<BR>", "\n")

        for col_idx, value in enumerate(sheet_values, start=1):
            cell = ws.cell(row=excel_row, column=col_idx, value=value)
            cell.font      = Font(name="Arial", size=8)
            cell.alignment = Alignment(vertical="top", wrap_text=True)

        ws.row_dimensions[excel_row].height = max(
            20, _estimate_row_height(sheet_values)
        )

    ws.freeze_panes = "A5"


def _build_bdd_sheet(ws, bdd_text, owner, repo, branch, now_str):
    """Builds the BDD Scenarios sheet with keyword colouring."""

    ws["A1"] = f"BDD Scenarios (Gherkin) — {owner}/{repo}"
    ws["A1"].font = Font(name="Arial", size=11, bold=True)
    ws["A2"] = f"Branch: {branch}   |   Generated: {now_str}"
    ws["A2"].font = Font(name="Arial", size=9)
    ws.row_dimensions[3].height = 6

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 90

    KEYWORD_MAP = {
        "Feature":          (CLR_FEATURE,  True),
        "Scenario Outline": (CLR_SCENARIO, True),
        "Scenario":         (CLR_SCENARIO, True),
        "Background":       (CLR_FEATURE,  True),
        "Examples":         (CLR_FEATURE,  True),
        "Given":            (CLR_GIVEN,    True),
        "When":             (CLR_WHEN,     True),
        "Then":             (CLR_THEN,     True),
        "And":              (CLR_AND,      False),
        "But":              (CLR_AND,      False),
    }

    clean = re.sub(r"^```gherkin\s*", "", bdd_text.strip(), flags=re.IGNORECASE)
    clean = re.sub(r"```\s*$", "", clean.strip())

    current_row = 4
    for line in clean.splitlines():
        stripped = line.strip()

        if not stripped:
            ws.row_dimensions[current_row].height = 6
            current_row += 1
            continue

        matched_kw = None
        for kw in sorted(KEYWORD_MAP, key=len, reverse=True):
            if stripped.startswith(kw):
                matched_kw = kw
                break

        if stripped.startswith(("Feature", "Background")):
            indent = ""
        elif stripped.startswith("Scenario"):
            indent = "  "
        elif stripped.startswith(("Given", "When", "Then", "And", "But", "Examples")):
            indent = "    "
        elif stripped.startswith("|"):
            indent = "      "
        else:
            indent = "    "

        ws.cell(row=current_row, column=1, value=indent)

        cell = ws.cell(row=current_row, column=2)
        cell.alignment = Alignment(vertical="top", wrap_text=False)

        if stripped.startswith("#"):
            cell.value = stripped
            cell.font  = Font(name="Courier New", size=9, italic=True, color=CLR_COMMENT)
        elif matched_kw:
            colour, bold = KEYWORD_MAP[matched_kw]
            rest = stripped[len(matched_kw):]
            cell.value = f"{matched_kw}{rest}"
            cell.font  = Font(name="Courier New", size=9, bold=bold, color=colour)
        else:
            cell.value = stripped
            cell.font  = Font(name="Courier New", size=9)

        ws.row_dimensions[current_row].height = 15
        current_row += 1

    ws.freeze_panes = "B4"


def _build_summary_sheet(ws, tc_rows, owner, repo, branch, now_str):
    """Builds a summary sheet with metadata and TC statistics."""

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 40

    def _write(row, label, value):
        lc = ws.cell(row=row, column=1, value=label)
        lc.font = Font(name="Arial", size=10, bold=True)
        lc.alignment = Alignment(vertical="center")
        vc = ws.cell(row=row, column=2, value=value)
        vc.font = Font(name="Arial", size=10)
        vc.alignment = Alignment(vertical="center")
        ws.row_dimensions[row].height = 18

    ws["A1"] = "Test Case Generation Summary"
    ws["A1"].font = Font(name="Arial", size=13, bold=True)
    ws.row_dimensions[1].height = 24

    _write(3, "Repository", f"{owner}/{repo}")
    _write(4, "Branch",     branch)
    _write(5, "Generated",  now_str)

    data_rows = tc_rows[1:] if tc_rows else []
    total = len(data_rows)

    priority_counts: dict[str, int] = {}
    type_counts: dict[str, int] = {}
    for row in data_rows:
        pri   = row[6].strip() if len(row) > 6 else "Unknown"
        ttype = row[7].strip() if len(row) > 7 else "Unknown"
        priority_counts[pri]   = priority_counts.get(pri, 0) + 1
        type_counts[ttype]     = type_counts.get(ttype, 0) + 1

    _write(7, "Total Test Cases", total)

    _write(9, "── By Priority ──", "")
    r = 10
    for pri, cnt in sorted(priority_counts.items()):
        _write(r, f"  {pri}", cnt)
        r += 1

    r += 1
    _write(r, "── By Test Type ──", "")
    r += 1
    for ttype, cnt in sorted(type_counts.items()):
        _write(r, f"  {ttype}", cnt)
        r += 1


# =============================================================================
# HELPERS
# =============================================================================

def _parse_markdown_table(text: str) -> list[list[str]]:
    """Extracts rows from a markdown pipe table. Skips separator rows."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        if re.match(r"^\|[\s\-|:]+\|$", line):
            continue
        cells = [c for c in line.split("|") if c != ""]
        rows.append(cells)
    return rows


def _estimate_row_height(values: list[str]) -> float:
    """Rough height estimate based on newline count in cell content."""
    max_lines = 1
    for v in values:
        lines = v.count("\n") + 1
        if lines > max_lines:
            max_lines = lines
    return max(20, min(max_lines * 14, 120))
