"""Phase 4: inserted rows and columns.

Rows and columns are aligned before cells are compared (align.py), so an insertion is one structural
event and the cells below it are compared with their true counterpart instead of every cell "changing".
Formulas are compared in relative form (formula.to_r1c1), so a formula that only moved is not a change.
"""

import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.align import align_sheets
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.result import compare_paths


def make_xlsx(path: Path, cells: dict, sheet="Sheet1") -> Path:
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    ws = wb.create_sheet(sheet)
    for ref, value in cells.items():
        ws[ref] = value
    wb.save(path)
    return path


def structure(result):
    return [(s.kind, s.index, s.count, s.affected_cells) for s in result.structure]


# --------------------------------------------------------------- inserted rows

def _row_cells(n, start=1):
    cells = {}
    for i in range(start, start + n):
        cells[f"A{i}"] = f"Item {i}"
        cells[f"B{i}"] = i * 100
    return cells


@pytest.mark.parametrize("at", [2, 5, 9])  # top, middle, end
def test_row_insert_is_one_event_and_no_false_changes(tmp_path, at):
    a = make_xlsx(tmp_path / "a.xlsx", _row_cells(8))
    cells = {}
    for ref, value in _row_cells(8).items():
        row = int(ref[1:]) + (1 if int(ref[1:]) >= at else 0)
        cells[f"{ref[0]}{row}"] = value
    cells[f"A{at}"] = "New row"
    cells[f"B{at}"] = 999
    b = make_xlsx(tmp_path / "b.xlsx", cells)
    result = diff_models(parse_file(a), parse_file(b))
    assert structure(result) == [("row_inserted", at, 1, 2)]
    assert result.cells_changed == 0 and result.cells_added == 0 and result.cells_removed == 0
    assert result.total_changes == 1


@pytest.mark.parametrize("at", [2, 5, 9])
def test_row_delete_is_one_event_and_no_false_changes(tmp_path, at):
    a = make_xlsx(tmp_path / "a.xlsx", _row_cells(9))
    cells = {ref: value for ref, value in _row_cells(9).items() if int(ref[1:]) != at}
    b = make_xlsx(tmp_path / "b.xlsx", cells)
    result = diff_models(parse_file(a), parse_file(b))
    assert structure(result) == [("row_deleted", at, 1, 2)]
    assert result.cells_changed == 0 and result.cells_added == 0 and result.cells_removed == 0
    assert result.total_changes == 1


def test_row_insert_with_blank_line(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", _row_cells(4))
    # content appended after one blank row (row 5)
    b = make_xlsx(tmp_path / "b.xlsx", {**_row_cells(4), "A6": "Item 5", "B6": 500})
    result = diff_models(parse_file(a), parse_file(b))
    # rows 5 (blank) and 6 (content) are one event: 2 rows inserted
    assert structure(result) == [("row_inserted", 5, 2, 2)]
    assert result.cells_changed == 0
    assert result.total_changes == 1


def test_edited_row_next_to_inserted_row(tmp_path):
    """One row edited AND one row appended: an edit, not a delete+insert."""
    a = make_xlsx(tmp_path / "a.xlsx", _row_cells(3))
    b = make_xlsx(tmp_path / "b.xlsx", {**_row_cells(3), "B2": 250, "A4": "Item 4", "B4": 400})
    result = diff_models(parse_file(a), parse_file(b))
    assert result.cells_changed == 1
    assert structure(result) == [("row_inserted", 4, 1, 2)]
    assert result.total_changes == 2


def test_moved_block_is_detected(tmp_path):
    rows = _row_cells(6)
    a = make_xlsx(tmp_path / "a.xlsx", rows)
    # block rows 2-3 moved below row 6 (B rows: 1, 4, 5, 6, then 2-3 at rows 7-8)
    b_cells: dict = {}
    for r in (1, 4, 5, 6):
        b_cells[f"A{r}"], b_cells[f"B{r}"] = rows[f"A{r}"], rows[f"B{r}"]
    for new_row, old_row in ((7, 2), (8, 3)):
        b_cells[f"A{new_row}"], b_cells[f"B{new_row}"] = rows[f"A{old_row}"], rows[f"B{old_row}"]
    b = make_xlsx(tmp_path / "b.xlsx", b_cells)
    result = diff_models(parse_file(a), parse_file(b))
    assert result.cells_changed == 0
    moved = [s for s in result.structure if s.kind == "row_moved"]
    assert len(moved) == 1
    assert (moved[0].index, moved[0].count, moved[0].from_index) == (7, 2, 2)
    assert [(p[0], p[1]) for p in moved[0].preview] == [("A7", "Item 2"), ("B7", 200), ("A8", "Item 3"), ("B8", 300)]
    assert result.total_changes == 1


# --------------------------------------------------------------- columns

def test_column_insert_is_one_event(tmp_path):
    cells_a = {f"A{r}": r for r in range(1, 6)}
    cells_b = dict(cells_a)
    for r in range(1, 6):
        cells_b[f"B{r}"] = r * 2
    result = diff_models(parse_file(make_xlsx(tmp_path / "a.xlsx", cells_a)),
                         parse_file(make_xlsx(tmp_path / "b.xlsx", cells_b)))
    assert structure(result) == [("column_inserted", 2, 1, 5)]
    assert result.cells_changed == 0 and result.total_changes == 1


def test_column_delete_is_one_event(tmp_path):
    cells_a = {f"A{r}": r for r in range(1, 6)}
    cells_a.update({f"B{r}": r * 2 for r in range(1, 6)})
    result = diff_models(parse_file(make_xlsx(tmp_path / "a.xlsx", cells_a)),
                         parse_file(make_xlsx(tmp_path / "b.xlsx", {f"A{r}": r for r in range(1, 6)})))
    assert structure(result) == [("column_deleted", 2, 1, 5)]
    assert result.total_changes == 1


# --------------------------------------------------------------- formulas

def test_formula_that_only_moved_is_not_a_change(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": 10, "A2": 20, "A3": "=A1+A2", "A4": "=A3*2"})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Label", "A2": 10, "A3": 20, "A4": "=A2+A3", "A5": "=A4*2"})
    result = diff_models(parse_file(a), parse_file(b))
    # the label row was inserted above; the formulas moved down one row and Excel would adjust them
    assert result.cells_changed == 0
    assert structure(result) == [("row_inserted", 1, 1, 1)]
    assert result.total_changes == 1


def test_formula_row_insert_does_not_flag_the_formula(tmp_path):
    """=SUM over a range Excel stretched when a row was inserted inside it."""
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": 1, "A2": 2, "A3": 3, "B1": "=SUM(A1:A3)"})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": 1, "A2": 2, "A3": 99, "A4": 3, "B1": "=SUM(A1:A4)"})
    result = diff_models(parse_file(a), parse_file(b))
    assert result.cells_changed == 0
    assert structure(result) == [("row_inserted", 3, 1, 1)]
    assert result.total_changes == 1


def test_genuinely_changed_formula_is_still_reported(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": 10, "A2": "=A1*1.05"})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": 10, "A2": "=A1*1.07"})
    result = diff_models(parse_file(a), parse_file(b))
    assert result.cells_changed == 1
    change = result.cell_changes[0]
    assert change.old_formula == "=A1*1.05" and change.new_formula == "=A1*1.07"


# --------------------------------------------------------------- library level

def test_align_sheets_identity_for_identical_sheets(tmp_path):
    cells = _row_cells(5)
    a = parse_file(make_xlsx(tmp_path / "a.xlsx", cells))
    b = parse_file(make_xlsx(tmp_path / "b.xlsx", cells))
    align = align_sheets(a.sheets["Sheet1"], b.sheets["Sheet1"])
    assert align.identity


def test_result_schema_carries_the_events(tmp_path):
    # a header row inserted above four item rows shifts everything down by one
    b_cells = {"A1": "Header"}
    for i in range(1, 5):
        b_cells[f"A{i + 1}"] = f"Item {i}"
        b_cells[f"B{i + 1}"] = i * 100
    a = make_xlsx(tmp_path / "a.xlsx", _row_cells(4))
    b = make_xlsx(tmp_path / "b.xlsx", b_cells)
    report = compare_paths(a, b)
    assert [(s.kind, s.index, s.count) for s in report.structure] == [("row_inserted", "1", 1)]
    assert report.structure[0].preview[0].cell == "A1"
    assert report.summary.total_changes == 1


# ------------------------------------------- blank lines are reported where they are

def test_content_row_and_blank_row_inserted_together_are_one_event(tmp_path):
    # B has a new text row (2) and a new empty row (3) above the table. The blank row used to be reported
    # at the first line of the gap (row 2) instead of row 3, so the same insertion showed up twice.
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": "Title", "A2": "Account", "B2": "Amount", "A3": "Rent", "B3": 1})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Title", "A2": "Note", "A4": "Account", "B4": "Amount",
                                        "A5": "Rent", "B5": 1})
    report = compare_paths(a, b)
    assert [(s.kind, s.index, s.count) for s in report.structure] == [("row_inserted", "2", 2)]
    assert report.changes == []


def test_blank_row_deleted_next_to_a_content_row_is_one_event(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": "Title", "A2": "Note", "A4": "Account", "B4": "Amount",
                                        "A5": "Rent", "B5": 1})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Title", "A2": "Account", "B2": "Amount", "A3": "Rent", "B3": 1})
    report = compare_paths(a, b)
    assert [(s.kind, s.index, s.count) for s in report.structure] == [("row_deleted", "2", 2)]
    assert report.changes == []


# --------------------------------------------------------------- identical sheet with cross-sheet formulas
# Found with real files: a sheet that is identical in both versions skips alignment, and its formulas that
# point at ANOTHER sheet were all reported as "formula changed" with the same text on both sides.

def _two_sheet_book(path: Path, calc_rows: dict, summary_formula: str) -> Path:
    wb = openpyxl.Workbook()
    del wb["Sheet"]
    calc = wb.create_sheet("Calc")
    for r, (label, value) in calc_rows.items():
        calc[f"A{r}"], calc[f"B{r}"] = label, value
    summ = wb.create_sheet("Summary")
    summ["A1"], summ["B1"] = "Revenue", summary_formula
    summ["A2"], summ["B2"] = "Margin", "=Calc!B4/Calc!B3*100"
    wb.save(path)
    return path


def test_identical_sheet_with_cross_sheet_formulas_is_not_changed(tmp_path):
    rows = {3: ("Revenue", 100), 4: ("Profit", 20), 5: ("Cost", 80)}
    rows_b = {3: ("Revenue", 100), 4: ("Profit", 20), 5: ("Cost", 80), 6: ("Tax", 5)}   # Calc edited, below the refs
    a = _two_sheet_book(tmp_path / "a.xlsx", rows, "=Calc!B3")
    b = _two_sheet_book(tmp_path / "b.xlsx", rows_b, "=Calc!B3")
    result = diff_models(parse_file(a), parse_file(b))
    assert not [c for c in result.cell_changes if c.sheet == "Summary"]


def test_cross_sheet_formula_is_still_flagged_when_the_target_row_moved(tmp_path):
    # Summary is textually identical, but a row was inserted ABOVE the cell it points at: that is a real change
    rows = {3: ("Revenue", 100), 4: ("Profit", 20)}
    rows_b = {3: ("New line", 7), 4: ("Revenue", 100), 5: ("Profit", 20)}
    a = _two_sheet_book(tmp_path / "a.xlsx", rows, "=Calc!B3")
    b = _two_sheet_book(tmp_path / "b.xlsx", rows_b, "=Calc!B3")
    result = diff_models(parse_file(a), parse_file(b))
    assert [c for c in result.cell_changes if c.sheet == "Summary" and c.cell_ref == "B1"]


def test_empty_string_cell_is_the_same_as_a_missing_cell(tmp_path):
    # Real files from some exporters hold "" in blank cells; Excel shows them as blank, so "" vs nothing is no change
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": "Revenue", "B1": 100, "A2": "", "B2": "", "A3": "Cost", "B3": 40})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Revenue", "B1": 100, "A3": "Cost", "B3": 40})
    result = diff_models(parse_file(a), parse_file(b))
    assert result.cell_changes == [] and result.structure == []


# --------------------------------------------------------------- found by the stress battery

def test_resorted_rows_are_moves_not_insert_plus_delete(tmp_path):
    data = [["Item", "Val"]] + [[f"Line {i:02d}", i * 10] for i in range(1, 21)]
    resorted = [data[0]] + sorted(data[1:], key=lambda r: -r[1])
    a, b = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    for path, rows in ((a, data), (b, resorted)):
        wb = openpyxl.Workbook()
        for r in rows:
            wb.active.append(r)
        wb.save(path)
    result = diff_models(parse_file(a), parse_file(b))
    kinds = {s.kind for s in result.structure}
    assert kinds == {"row_moved"} and result.cell_changes == []


def test_floating_point_noise_in_a_constant_is_not_an_edit(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": "Rate", "B1": 40})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Rate", "B1": 40.00000000001})
    assert diff_models(parse_file(a), parse_file(b)).cell_changes == []
    c = make_xlsx(tmp_path / "c.xlsx", {"A1": "Rate", "B1": 40.01})
    assert len(diff_models(parse_file(a), parse_file(c)).cell_changes) == 1   # a real edit is still an edit


def test_axis_identity_is_computed_once():
    # It is read for every cell by the column pass; recomputing it made large sheets quadratic (30,000 rows: 410 s).
    from yoraito_model_diff.align import AxisAlignment
    al = AxisAlignment(pairs=[(i, i) for i in range(1, 50)])
    assert al.identity is True
    assert "identity" in vars(al)        # cached on the instance
