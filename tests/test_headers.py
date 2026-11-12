"""Header-row detection (headers.py) and what it does for alignment.

The detector is a port of the one in the sibling ``endgame`` project, adapted for models. These tests pin
(1) the label normalisation, (2) which rows are and are not accepted as a header, and (3) the diffs that
only come out right when a column is identified by its header rather than by position.
"""

import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest
from openpyxl.styles import Font

sys.path.insert(0, "src")

from yoraito_model_diff.headers import analyse_row, detect_header, normalize_label, score_row, sheet_header
from yoraito_model_diff.parser import Cell, Sheet, parse_file
from yoraito_model_diff.result import compare_paths


def grid_xlsx(path: Path, grid, bold_row: int | None = None) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "M"
    for r, row in enumerate(grid, 1):
        for c, value in enumerate(row, 1):
            if value is not None:
                ws.cell(r, c, value)
    if bold_row:
        for c in range(1, len(grid[bold_row - 1]) + 1):
            ws.cell(bold_row, c).font = Font(bold=True)
    wb.save(path)
    return path


def sheet_of(grid) -> Sheet:
    """A Sheet built straight from a grid (no file), for detection unit tests."""
    sheet = Sheet(name="S")
    for r, row in enumerate(grid, 1):
        for c, value in enumerate(row, 1):
            if value is not None:
                ref = f"{openpyxl.utils.get_column_letter(c)}{r}"
                sheet.cells[ref] = Cell(sheet="S", ref=ref, value=value, row=r, col=c)
    return sheet


def header_row(grid) -> int | None:
    info = detect_header(sheet_of(grid))
    return info.row if info else None


# ----------------------------------------------------------------------------- normalisation

@pytest.mark.parametrize("a, b", [
    ("Net Income", "net income:"),
    ("Net  Income ", "NET INCOME"),
    (2024, 2024.0),
    ("Revenue (USD)", "revenue usd"),
])
def test_labels_that_differ_only_in_form_normalise_equal(a, b):
    assert normalize_label(a) == normalize_label(b) is not None


@pytest.mark.parametrize("a, b", [("Revenue", "Revenues"), (2024, 2025), ("FY24", "FY25")])
def test_different_labels_stay_different(a, b):
    assert normalize_label(a) != normalize_label(b)


@pytest.mark.parametrize("value", [None, "", "   ", True, float("nan"), "---"])
def test_non_labels_have_no_key(value):
    assert normalize_label(value) is None


# ----------------------------------------------------------------------------- detection

def test_plain_header_in_first_row():
    assert header_row([["Account", "Amount", "Date"], ["Rent", 1000, "x"], ["Fuel", 50, "y"]]) == 1


def test_header_below_a_title_block():
    grid = [
        ["Acme Corp - budget model", None, None],
        ["All figures in USD", None, None],
        [None, None, None],
        ["Account", "Budget", "Actual"],
        ["Rent", 1000, 990],
        ["Fuel", 50, 55],
    ]
    assert header_row(grid) == 4


def test_year_headers_are_a_header_even_though_they_are_numbers():
    grid = [["Account", 2024, 2025, 2026], ["Revenue", 100, 110, 120], ["Cost", 40, 44, 48]]
    assert header_row(grid) == 1


def test_date_period_headers_are_a_header():
    grid = [["Line", datetime(2025, 1, 31), datetime(2025, 2, 28)], ["Revenue", 1, 2], ["Cost", 3, 4]]
    assert header_row(grid) == 1


def test_a_data_row_is_never_the_header():
    # A label plus a number is data. (On the committed sample files this scored just above the old cut-off.)
    assert header_row([["Revenue 2025", 1000], ["Cost 2025", 400]]) is None


def test_two_unrelated_dates_in_a_data_row_are_not_periods():
    assert analyse_row(["Invoice", datetime(2025, 5, 1), datetime(2024, 1, 1)]).periods is False


def test_a_formula_row_is_not_text():
    grid = [["Account", "Q1", "Q2"], ["Revenue", 1, 2]]
    sheet = sheet_of(grid)
    # a totals row made of formulas would read as text ("=SUM(...)") if formulas were taken at face value
    for col, ref in ((1, "A3"), (2, "B3"), (3, "C3")):
        sheet.cells[ref] = Cell(sheet="S", ref=ref, value="=SUM(B2:B2)", formula="=SUM(B2:B2)", row=3, col=col)
    sheet.cells["A3"].value, sheet.cells["A3"].formula = "Total", None
    sheet.cells["A4"] = Cell(sheet="S", ref="A4", value="x", row=4, col=1)
    sheet.cells["B4"] = Cell(sheet="S", ref="B4", value=1, row=4, col=2)
    info = detect_header(sheet)
    assert info is not None and info.row == 1


def test_header_needs_data_under_it():
    assert header_row([["Account", "Amount", "Date"]]) is None


def test_a_row_of_unrelated_words_with_nothing_marking_it_is_not_trusted():
    # no header vocabulary, no periods, not bold: could just as well be a row of product names
    assert header_row([["Widget", "Gadget", "Gizmo"], ["x", "y", "z"]]) is None


def test_bold_marks_an_otherwise_unmarked_row(tmp_path):
    path = grid_xlsx(tmp_path / "bold.xlsx", [["Widget", "Gadget", "Gizmo"], ["x", "y", "z"], ["p", "q", "r"]],
                     bold_row=1)
    sheet = parse_file(path).sheets["M"]
    assert sheet.row_style.get(1) == (True, False)
    assert sheet_header(sheet).row == 1


def test_no_header_is_reported_for_the_repo_sample_models():
    # These sheets start straight with data ("Revenue 2025 | 1000"); inventing a header would be wrong.
    for name in ("model_v1.xlsx", "model_v2.xlsx", "shift_v1.xlsx", "shift_v2.xlsx"):
        model = parse_file(Path("testing") / name)
        assert all(sheet_header(s) is None for s in model.sheets.values()), name


def test_detection_is_remembered_on_the_sheet():
    sheet = sheet_of([["Account", "Amount"], ["Rent", 1]])
    first = sheet_header(sheet)
    assert sheet_header(sheet) is first and sheet.header_done


def test_scorer_ranks_header_above_data_and_prose():
    header = score_row(["Account", "Amount", "Date"])
    assert header > score_row(["Rent", 1000, "2025-01-01"])
    assert header > score_row(["This report was prepared by the finance team for the board of directors, "
                               "covering the period shown below and including all adjustments", None])


# ----------------------------------------------------------------------------- alignment

def _compare(tmp_path, a, b):
    pa, pb = grid_xlsx(tmp_path / "a.xlsx", a), grid_xlsx(tmp_path / "b.xlsx", b)
    return compare_paths(pa, pb)


def _summary(report):
    return ([(s.kind, s.index) for s in report.structure],
            sorted((c.cell, c.type) for c in report.changes))


def test_column_inserted_while_the_header_drifts_and_numbers_change(tmp_path):
    # Before the header mapper: "Revenue" was reported as turning into "Notes" (and a column inserted after).
    report = _compare(
        tmp_path,
        [["Account", "Revenue", "Cost"], ["North", 100, 40], ["South", 200, 80], ["East", 300, 120]],
        [["Account", "Notes", "revenue ", "Cost"], ["North", "x", 110, 40], ["South", "y", 210, 80],
         ["East", "z", 310, 120]],
    )
    structure, changes = _summary(report)
    assert structure == [("column_inserted", "B")]
    # the header cell changed in form, and the three edited numbers: all in column C, none in B
    assert changes == [("C1", "changed"), ("C2", "changed"), ("C3", "changed"), ("C4", "changed")]


def test_row_label_drift_with_a_row_inserted_above(tmp_path):
    # Before: "Net Income" was reported as turning into "Gross profit".
    report = _compare(
        tmp_path,
        [["Line item", "Amount"], ["Net Income", 50], ["Tax", 10]],
        [["Line item", "Amount"], ["Gross profit", 90], ["net income:", 55], ["Tax", 10]],
    )
    structure, changes = _summary(report)
    assert structure == [("row_inserted", "2")]
    assert changes == [("A3", "changed"), ("B3", "changed")]


def test_title_block_height_may_differ_between_versions(tmp_path):
    report = _compare(
        tmp_path,
        [["Acme Corp model", None, None], ["Account", "Revenue", "Cost"], ["North", 100, 40], ["South", 200, 80]],
        [["Acme Corp model", None, None, None], ["All figures in USD", None, None, None], [None] * 4,
         ["Account", "Notes", "Revenue", "Cost"], ["North", "x", 110, 40], ["South", "y", 210, 80]],
    )
    changes = {c.cell for c in report.changes}
    assert ("column_inserted", "B") in [(s.kind, s.index) for s in report.structure]
    assert changes == {"C5", "C6"}  # only the two edited Revenue numbers


def test_rolled_forward_years_are_a_column_delete_and_insert_not_renames(tmp_path):
    report = _compare(
        tmp_path,
        [["Account", 2024, 2025, 2026], ["Revenue", 100, 110, 120], ["Cost", 40, 44, 48]],
        [["Account", 2025, 2026, 2027], ["Revenue", 111, 121, 130], ["Cost", 45, 49, 52]],
    )
    assert [(s.kind, s.index) for s in report.structure] == [("column_deleted", "B"), ("column_inserted", "D")]


def test_identical_files_with_a_header_report_nothing(tmp_path):
    grid = [["Account", "Amount"], ["Rent", 1], ["Fuel", 2]]
    assert _compare(tmp_path, grid, grid).summary.total_changes == 0


def test_report_lists_the_header_row_found_in_each_version(tmp_path):
    report = _compare(
        tmp_path,
        [["Acme", None, None], ["Account", "Revenue", "Cost"], ["North", 100, 40]],
        [["Acme", None, None, None], ["USD", None, None, None], ["Account", "Notes", "Revenue", "Cost"],
         ["North", "x", 100, 40]],
    )
    assert [(h.sheet, h.row_a, h.row_b) for h in report.headers] == [("M", 2, 3)]


def test_report_has_no_headers_entry_when_none_was_found(tmp_path):
    assert _compare(tmp_path, [["Revenue 2025", 1000]], [["Revenue 2025", 1100]]).headers == []


def test_sparse_sheets_with_gaps_parse_and_detect(tmp_path):
    # read-only mode yields row-less placeholder cells for gaps; the style pass must not trip on them
    path = grid_xlsx(tmp_path / "gaps.xlsx",
                     [[None, "Account", None, "Amount"], [None, None, None, None], [None, "Rent", None, 5]],
                     bold_row=1)
    sheet = parse_file(path).sheets["M"]
    assert sheet_header(sheet).row == 1
    assert sorted(sheet_header(sheet).labels.values()) == ["account", "amount"]


# ----------------------------------------------------------------------------- unicode and symmetry

@pytest.mark.parametrize("text", ["収益", "राजस्व", "Café", "Umsatz €", "Доход"])
def test_non_ascii_labels_are_kept_not_erased(text):
    # An ASCII-only normaliser turned these into nothing (or "caf"), losing label matching.
    key = normalize_label(text)
    assert key and key != "caf"


def test_non_ascii_labels_that_differ_stay_different_and_equal_ones_match():
    assert normalize_label("Café") != normalize_label("Caf")
    assert normalize_label("収益") != normalize_label("費用")
    assert normalize_label("Café ") == normalize_label("CAFÉ")
    assert normalize_label("Ｒｅｖｅｎｕｅ") == normalize_label("revenue")  # full-width letters


def test_row_label_in_another_script_survives_an_insert_and_an_edit(tmp_path):
    report = _compare(
        tmp_path,
        [["項目", "金額"], ["収益", 50], ["費用", 10]],
        [["項目", "金額"], ["新規", 90], ["収益", 55], ["費用", 10]],
    )
    assert [(s.kind, s.index) for s in report.structure] == [("row_inserted", "2")]
    assert sorted(c.cell for c in report.changes) == ["B3"]


def test_headers_label_columns_only_when_both_versions_have_one(tmp_path):
    # B has the same table but nothing marks its first row as a header (a lone data-looking row).
    a = grid_xlsx(tmp_path / "a.xlsx", [["Account", "Amount"], ["Rent", 1], ["Fuel", 2]])
    b = grid_xlsx(tmp_path / "b.xlsx", [["Rent", 1], ["Fuel", 2]])
    report = compare_paths(a, b)
    # The header row is simply deleted: no column is invented, renamed or shifted.
    assert [(s.kind, s.index) for s in report.structure] == [("row_deleted", "1")]
    assert report.changes == []


# ----------------------------------------------------------------------------- recall and robustness

def test_generic_headers_over_numeric_data_are_found_without_special_words():
    # "Region"/"Segment" are in no vocabulary and nothing is bold: the numbers underneath mark the header.
    grid = [["Region", "Segment", "Pipeline"], ["EMEA", "Large", 120], ["APAC", "Small", 80]]
    assert header_row(grid) == 1


def test_text_over_text_is_still_not_trusted():
    assert header_row([["Widget", "Gadget", "Gizmo"], ["red", "green", "blue"]]) is None


def test_junk_values_never_crash_detection():
    import math
    junk = [None, "", " ", "x" * 5000, "#N/A", float("nan"), float("inf"), True, 10**40, b"raw", "\x00",
            "‮", datetime(2025, 1, 1), 1 + 2j, ("t",), "Account", 2024]
    for i in range(len(junk)):
        grid = [junk[i:] + junk[:i], junk[:i] + junk[i:], ["Total", 1, 2, 3]]
        detect_header(sheet_of(grid))  # must not raise
        normalize_label(junk[i])       # must not raise
    assert math.isnan(float("nan"))


def test_detection_is_fast_on_a_large_sheet():
    import time
    grid = [[f"Col {c}" for c in range(20)]] + [[r * c for c in range(20)] for r in range(1, 5000)]
    sheet = sheet_of(grid)
    start = time.perf_counter()
    info = detect_header(sheet)
    assert info is not None and info.row == 1
    assert time.perf_counter() - start < 3.0  # was 0.27 s for 400k cells; generous for slow CI runners


# ----------------------------------------------------------------------------- several sheets

def _workbook(path: Path, sheets) -> Path:
    wb = openpyxl.Workbook()
    del wb[wb.active.title]
    for name, grid in sheets:
        ws = wb.create_sheet(name)
        for r, row in enumerate(grid, 1):
            for c, value in enumerate(row, 1):
                if value is not None:
                    ws.cell(r, c, value)
    wb.save(path)
    return path


def test_each_sheet_gets_its_own_header_row_and_edits_land_on_the_right_sheet(tmp_path):
    a = _workbook(tmp_path / "a.xlsx", [
        ("P&L", [["Acme"], ["USD"], ["Account", "FY24", "FY25"], ["Revenue", 100, 110], ["Cost", 40, 44]]),
        ("Assumptions", [["Driver", "Value", "Notes"], ["Growth", 0.05, "base"], ["Tax", 0.2, "flat"]]),
        ("Scratch", [["Revenue 2025", 1000], ["Cost 2025", 400]]),            # no header at all
        ("Old name", [["Region", "Segment", "Pipeline"], ["EMEA", "Large", 120], ["APAC", "Small", 80]]),
    ])
    b = _workbook(tmp_path / "b.xlsx", [
        ("P&L", [["Acme"], ["USD"], ["Note"], ["Account", "Owner", "FY24", "FY25"],
                 ["Revenue", "Ann", 100, 115], ["Cost", "Bob", 40, 44]]),
        ("Assumptions", [["Driver", "Value", "Notes"], ["Growth", 0.06, "base"], ["Tax", 0.2, "flat"]]),
        ("Scratch", [["Revenue 2025", 1100], ["Cost 2025", 400]]),
        ("New name", [["Region", "Segment", "Pipeline"], ["EMEA", "Large", 130], ["APAC", "Small", 80]]),
        ("Brand new", [["Item", "Qty"], ["x", 1]]),
    ])
    report = compare_paths(a, b)
    assert [(h.sheet, h.row_a, h.row_b) for h in report.headers] == [
        ("P&L", 3, 4), ("Assumptions", 1, 1), ("New name", 1, 1)]          # Scratch has none: not listed
    assert [(s.sheet, s.kind, s.index) for s in report.structure] == [
        ("P&L", "row_inserted", "3"), ("P&L", "column_inserted", "B")]
    assert sorted((c.sheet, c.cell) for c in report.changes) == [
        ("Assumptions", "B2"), ("New name", "C2"), ("P&L", "D5"), ("Scratch", "B1")]
    assert report.sheets.added == ["Brand new"]
    assert [(r.old, r.new) for r in report.sheets.renamed] == [("Old name", "New name")]


def test_renamed_sheet_is_recognised_even_when_rows_were_added_and_deleted_too(tmp_path):
    # Detection used to compare cell addresses only: deleting one row shifts everything below it, so the
    # similarity collapsed and "Headcount -> Staff" was reported as one sheet removed and another added.
    people = [[f"E{1000 + i}", f"Person {i}", "Eng", 50000 + i] for i in range(20)]
    a = _workbook(tmp_path / "a.xlsx", [("Headcount", [["Employee ID", "Name", "Dept", "Salary"]] + people)])
    changed = [p for i, p in enumerate(people) if i != 3] + [["E2001", "New Hire", "Eng", 90000]]
    changed[6] = changed[6][:3] + [99999]
    b = _workbook(tmp_path / "b.xlsx", [("Staff", [["Employee ID", "Name", "Dept", "Salary"]] + changed)])
    report = compare_paths(a, b)
    assert [(r.old, r.new) for r in report.sheets.renamed] == [("Headcount", "Staff")]
    assert report.sheets.added == [] and report.sheets.removed == []
    assert ("row_deleted", "5") in [(s.kind, s.index) for s in report.structure]


def test_unrelated_added_and_removed_sheets_are_not_called_a_rename(tmp_path):
    a = _workbook(tmp_path / "a.xlsx", [("Keep", [["A", "B"], [1, 2]]), ("Old", [["Item", "Qty"], ["x", 1], ["y", 2]])])
    b = _workbook(tmp_path / "b.xlsx", [("Keep", [["A", "B"], [1, 2]]), ("New", [["City", "Pop"], ["Paris", 9], ["Rome", 8]])])
    report = compare_paths(a, b)
    assert report.sheets.renamed == [] and report.sheets.added == ["New"] and report.sheets.removed == ["Old"]
