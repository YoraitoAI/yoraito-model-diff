"""Shifted reference detection tests."""

import sys
from pathlib import Path

import pytest
import openpyxl

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.shifted import detect_shifts, detect_row_shifts, detect_col_shifts, ShiftResult, summarize_shifts


def _make_model(path, data):
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def test_no_shifts():
    """No shifts when files are identical."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    path_a = Path("/tmp/test_noshift_a.xlsx")
    path_b = Path("/tmp/test_noshift_b.xlsx")
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    assert len(shift.row_shifts) == 0
    assert len(shift.col_shifts) == 0


def test_row_insertion():
    """Detect row insertion."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500, "A3": "Net", "B3": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "NEW ROW", "B2": 999, "A3": "Expenses", "B3": 500, "A4": "Net", "B4": 500}}
    path_a = Path("/tmp/test_rowins_a.xlsx")
    path_b = Path("/tmp/test_rowins_b.xlsx")
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    assert len(shift.row_shifts) >= 1
    assert any(s.shift_type == "inserted" for s in shift.row_shifts)


def test_row_deletion():
    """Detect row deletion."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "DELETE ME", "B2": 999, "A3": "Expenses", "B3": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    path_a = Path("/tmp/test_rowdel_a.xlsx")
    path_b = Path("/tmp/test_rowdel_b.xlsx")
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    assert len(shift.row_shifts) >= 1
    assert any(s.shift_type == "deleted" for s in shift.row_shifts)


def test_col_insertion():
    """Detect column insertion."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": "NEW", "C1": 1000, "A2": "Expenses", "B2": "NEW2", "C2": 500}}
    path_a = Path("/tmp/test_colins_a.xlsx")
    path_b = Path("/tmp/test_colins_b.xlsx")
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    assert len(shift.col_shifts) >= 1
    assert any(s.shift_type == "inserted" for s in shift.col_shifts)


def test_summarize_shifts_no_shifts():
    """Summarize when no shifts."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path_a = Path("/tmp/test_noshift2_a.xlsx")
    path_b = Path("/tmp/test_noshift2_b.xlsx")
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    summaries = summarize_shifts(shift)
    assert "No row or column shifts detected" in summaries


def test_summarize_shifts_with_insertion():
    """Summarize with insertion."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "NEW ROW", "B2": 999, "A3": "Expenses", "B3": 500}}
    path_a = Path("/tmp/test_shiftsum_a.xlsx")
    path_b = Path("/tmp/test_shiftsum_b.xlsx")
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    shift = detect_shifts(model_a.sheets["Sheet1"], model_b.sheets["Sheet1"])
    summaries = summarize_shifts(shift)
    assert any("inserted" in s for s in summaries)


def test_diff_includes_shifted():
    """DiffResult includes shifted field."""
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "NEW", "B2": 999, "A3": "Expenses", "B3": 500}}
    path_a = Path("/tmp/test_diffshift_a.xlsx")
    path_b = Path("/tmp/test_diffshift_b.xlsx")
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    from yoraito_model_diff.diff import diff_models
    result = diff_models(model_a, model_b)
    assert result.shifted is not None
    assert len(result.shifted.row_shifts) >= 1
