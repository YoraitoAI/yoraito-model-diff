"""Slice 2: Cell-Level Diff tests."""

import sys
from pathlib import Path

import pytest
import openpyxl

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file, Model, Sheet, Cell
from yoraito_model_diff.diff import diff_models, diff_files, DiffResult, CellChange


def _make_model(path, data):
    """Helper to create a model from a dict of sheet->cells."""
    wb = openpyxl.Workbook()
    # Remove default sheet
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def test_diff_identical_files(tmp_path):
    """Diff identical files should have 0 changes."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    result = diff_models(model_a, model_b)
    assert result.total_changes == 0
    assert result.cells_changed == 0
    assert result.cells_added == 0
    assert result.cells_removed == 0


def test_diff_value_changes(tmp_path):
    """Diff files with value changes."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert result.total_changes == 1
    assert result.cells_changed == 1
    change = result.cell_changes[0]
    assert change.sheet == "Sheet1"
    assert change.cell_ref == "B1"
    assert change.old_value == 1000
    assert change.new_value == 1200


def test_diff_formula_changes(tmp_path):
    """Diff files with formula changes."""
    data_a = {"Sheet1": {"A1": 100, "A2": 200, "A3": "=A1+A2"}}
    data_b = {"Sheet1": {"A1": 100, "A2": 200, "A3": "=A1*A2"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert result.total_changes == 1
    change = result.cell_changes[0]
    assert change.cell_ref == "A3"
    assert change.old_formula == "=A1+A2"
    assert change.new_formula == "=A1*A2"


def test_diff_added_cells(tmp_path):
    """Diff files with added cells."""
    data_a = {"Sheet1": {"A1": "Revenue"}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert result.total_changes == 1
    # column B is new: one structural event with a preview, not a change per cell
    assert result.cells_added == 0
    assert [(s.kind, s.index, s.count, s.affected_cells) for s in result.structure] == [("column_inserted", 2, 1, 1)]
    assert result.structure[0].preview == [("B1", 1000, None)]


def test_diff_removed_cells(tmp_path):
    """Diff files with removed cells."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    data_b = {"Sheet1": {"A1": "Revenue"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert result.total_changes == 1
    assert result.cells_removed == 0
    assert [(s.kind, s.index, s.count) for s in result.structure] == [("column_deleted", 2, 1)]
    assert result.structure[0].preview == [("B1", 1000, None)]


def test_diff_added_sheets(tmp_path):
    """Diff files with added sheets."""
    data_a = {"Sheet1": {"A1": "Data"}}
    data_b = {"Sheet1": {"A1": "Data"}, "Sheet2": {"A1": "New"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert "Sheet2" in result.sheets_added
    assert result.sheets_unchanged == ["Sheet1"]


def test_diff_removed_sheets(tmp_path):
    """Diff files with removed sheets."""
    data_a = {"Sheet1": {"A1": "Data"}, "Sheet2": {"A1": "Old"}}
    data_b = {"Sheet1": {"A1": "Data"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert "Sheet2" in result.sheets_removed


def test_diff_format_changes(tmp_path):
    """Diff files with format changes (value same, format different)."""
    import openpyxl
    wb_a = openpyxl.Workbook()
    ws_a = wb_a.active
    ws_a.title = "Sheet1"
    ws_a["A1"] = 1000
    ws_a["A1"].number_format = "General"
    path_a = tmp_path / "a.xlsx"
    wb_a.save(path_a)

    wb_b = openpyxl.Workbook()
    ws_b = wb_b.active
    ws_b.title = "Sheet1"
    ws_b["A1"] = 1000
    ws_b["A1"].number_format = "$#,##0.00"
    path_b = tmp_path / "b.xlsx"
    wb_b.save(path_b)

    from yoraito_model_diff.parser import parse_file
    from yoraito_model_diff.diff import diff_models
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    result = diff_models(model_a, model_b)
    assert result.cells_format_changed == 1
    assert result.cells_changed == 0


def test_diff_multiple_changes(tmp_path):
    """Diff files with multiple changes."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200, "A2": "Costs", "B2": 500, "A3": "Profit", "B3": 700}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    assert result.cells_changed == 2  # B1 value, A2 value
    # row 3 is new: one structural event instead of one change per cell
    assert result.cells_added == 0
    assert [(s.kind, s.index, s.count, s.affected_cells) for s in result.structure] == [("row_inserted", 3, 1, 2)]
    assert result.total_changes == 3


def test_diff_files_function(tmp_path):
    """Test the diff_files convenience function."""
    data_a = {"Sheet1": {"A1": "Hello"}}
    data_b = {"Sheet1": {"A1": "World"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    _make_model(path_a, data_a)
    _make_model(path_b, data_b)

    from yoraito_model_diff.diff import diff_files
    result = diff_files(str(path_a), str(path_b))
    assert result.total_changes == 1
    assert result.cell_changes[0].old_value == "Hello"
    assert result.cell_changes[0].new_value == "World"


def test_diff_summary(tmp_path):
    """Test the summary method."""
    data_a = {"Sheet1": {"A1": "X", "B1": 1}}
    data_b = {"Sheet1": {"A1": "Y", "B1": 2, "C1": 3}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    result = diff_models(model_a, model_b)
    summary = result.summary()
    assert "Cells changed: 2" in summary
    assert "Cells added: 0" in summary
    assert [(s.kind, s.index) for s in result.structure] == [("column_inserted", 3)]
