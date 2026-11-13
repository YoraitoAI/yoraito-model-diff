"""Slice 1: Excel Parser tests."""

import io
import sys
from pathlib import Path

import pytest
import openpyxl

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file, parse_excel, parse_csv, parse_files, Model, Sheet, Cell


def test_parse_simple_workbook(tmp_path):
    """Parse a simple workbook with 1 sheet and 5 cells."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = "Revenue"
    ws["B1"] = 1000
    ws["A2"] = "Expenses"
    ws["B2"] = 500
    ws["A3"] = "Net Income"
    ws["B3"] = "=B1-B2"
    path = tmp_path / "simple.xlsx"
    wb.save(path)

    model = parse_file(path)
    assert isinstance(model, Model)
    assert len(model.sheets) == 1
    assert "Sheet1" in model.sheets
    sheet = model.sheets["Sheet1"]
    assert len(sheet.cells) == 6
    assert sheet.cells["A1"].value == "Revenue"
    assert sheet.cells["B1"].value == 1000
    assert sheet.cells["B3"].formula == "=B1-B2"
    assert sheet.dimensions == (3, 2)


def test_parse_multi_sheet_workbook(tmp_path):
    """Parse a workbook with multiple sheets."""
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Income"
    ws1["A1"] = "Revenue"
    ws1["B1"] = 1000

    ws2 = wb.create_sheet("Expenses")
    ws2["A1"] = "Rent"
    ws2["B1"] = 300

    path = tmp_path / "multi.xlsx"
    wb.save(path)

    model = parse_file(path)
    assert len(model.sheets) == 2
    assert "Income" in model.sheets
    assert "Expenses" in model.sheets
    assert model.sheets["Income"].cells["A1"].value == "Revenue"
    assert model.sheets["Expenses"].cells["A1"].value == "Rent"


def test_parse_workbook_with_formulas(tmp_path):
    """Parse a workbook with formulas."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = 100
    ws["A2"] = 200
    ws["A3"] = "=A1+A2"
    ws["A4"] = "=SUM(A1:A2)"
    ws["A5"] = "=IF(A3>250,\"High\",\"Low\")"
    path = tmp_path / "formulas.xlsx"
    wb.save(path)

    model = parse_file(path)
    sheet = model.sheets["Sheet"]
    assert sheet.cells["A3"].formula == "=A1+A2"
    assert sheet.cells["A4"].formula == "=SUM(A1:A2)"
    assert sheet.cells["A5"].formula == '=IF(A3>250,"High","Low")'


def test_parse_csv_file(tmp_path):
    """Parse a CSV file."""
    path = tmp_path / "data.csv"
    path.write_text("Revenue,1000\nExpenses,500\nNet Income,500\n")

    model = parse_file(path)
    assert len(model.sheets) == 1
    assert "Sheet1" in model.sheets
    sheet = model.sheets["Sheet1"]
    assert sheet.cells["A1"].value == "Revenue"
    assert sheet.cells["B1"].value == "1000"
    assert sheet.dimensions == (3, 2)


def test_parse_merged_cells(tmp_path):
    """Handle merged cells."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Header"
    ws.merge_cells("A1:B1")
    ws["A2"] = "Value"
    ws["B2"] = 100
    path = tmp_path / "merged.xlsx"
    wb.save(path)

    model = parse_file(path)
    sheet = model.sheets["Sheet"]
    # The merged-cell flag was dropped: streaming (read-only) mode does not expose it and nothing used it.
    assert sheet.cells["A1"].value is not None
    assert "B1" not in sheet.cells  # merged cell with no value is skipped


def test_parse_hidden_sheet(tmp_path):
    """Handle hidden sheets."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Visible"
    ws["A1"] = "Data"
    ws2 = wb.create_sheet("Hidden")
    ws2["A1"] = "Secret"
    ws2.sheet_state = "hidden"
    path = tmp_path / "hidden.xlsx"
    wb.save(path)

    model = parse_file(path)
    assert model.sheets["Visible"].hidden is False
    assert model.sheets["Hidden"].hidden is True


def test_parse_empty_cells_skipped(tmp_path):
    """Empty cells are skipped."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Revenue"
    ws["B1"] = 1000
    ws["A3"] = "Expenses"  # Skip row 2
    ws["B3"] = 500
    path = tmp_path / "sparse.xlsx"
    wb.save(path)

    model = parse_file(path)
    sheet = model.sheets["Sheet"]
    assert "A2" not in sheet.cells
    assert "B2" not in sheet.cells
    assert "A3" in sheet.cells


def test_parse_files(tmp_path):
    """Parse two files and return their models."""
    wb1 = openpyxl.Workbook()
    ws1 = wb1.active
    ws1["A1"] = "V1"
    path1 = tmp_path / "v1.xlsx"
    wb1.save(path1)

    wb2 = openpyxl.Workbook()
    ws2 = wb2.active
    ws2["A1"] = "V2"
    path2 = tmp_path / "v2.xlsx"
    wb2.save(path2)

    from yoraito_model_diff.parser import parse_files
    model_a, model_b = parse_files(path1, path2)
    assert model_a.sheets["Sheet"].cells["A1"].value == "V1"
    assert model_b.sheets["Sheet"].cells["A1"].value == "V2"


def test_file_hash(tmp_path):
    """File hash is computed."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Data"
    path = tmp_path / "hash.xlsx"
    wb.save(path)

    model = parse_file(path)
    assert len(model.file_hash) == 64  # SHA-256 hex


def test_unsupported_format(tmp_path):
    """Unsupported format raises ValueError."""
    path = tmp_path / "data.txt"
    path.write_text("hello")
    with pytest.raises(ValueError, match="Unsupported file format"):
        parse_file(path)


def test_number_format(tmp_path):
    """Number format is captured."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = 1000
    ws["A1"].number_format = "$#,##0.00"
    path = tmp_path / "format.xlsx"
    wb.save(path)

    model = parse_file(path)
    assert model.sheets["Sheet"].cells["A1"].number_format == "$#,##0.00"


def test_named_ranges(tmp_path):
    """Parse named ranges from workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws["A1"] = "Revenue"
    ws["B1"] = 1000
    # Add a named range
    from openpyxl.workbook.defined_name import DefinedName
    dn = DefinedName("RevenueCell", attr_text="Sheet1!$B$1")
    wb.defined_names.add(dn)
    path = tmp_path / "named.xlsx"
    wb.save(path)

    from yoraito_model_diff.parser import parse_file
    model = parse_file(path)
    assert "RevenueCell" in model.named_ranges
    assert model.named_ranges["RevenueCell"].ref == "Sheet1!B1"


def test_named_ranges_diff(tmp_path):
    """Diff detects named range changes."""
    wb_a = openpyxl.Workbook()
    ws_a = wb_a.active
    ws_a.title = "Sheet1"
    ws_a["A1"] = "Revenue"
    ws_a["B1"] = 1000
    from openpyxl.workbook.defined_name import DefinedName
    dn_a = DefinedName("RevenueCell", attr_text="Sheet1!$B$1")
    wb_a.defined_names.add(dn_a)
    path_a = tmp_path / "a.xlsx"
    wb_a.save(path_a)

    wb_b = openpyxl.Workbook()
    ws_b = wb_b.active
    ws_b.title = "Sheet1"
    ws_b["A1"] = "Revenue"
    ws_b["B1"] = 1200
    dn_b = DefinedName("RevenueCell", attr_text="Sheet1!$B$1")
    wb_b.defined_names.add(dn_b)
    dn_b2 = DefinedName("NewRange", attr_text="Sheet1!$A$1")
    wb_b.defined_names.add(dn_b2)
    path_b = tmp_path / "b.xlsx"
    wb_b.save(path_b)

    from yoraito_model_diff.parser import parse_file
    from yoraito_model_diff.diff import diff_models
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    result = diff_models(model_a, model_b)
    assert "NewRange" in result.named_ranges_added


def test_formula_with_a_stray_leading_equals_is_shown_with_one(tmp_path):
    # The file stores <f>=B1+B2</f> (Excel itself stores it without the "="); it read back as "==B1+B2"
    import zipfile
    import openpyxl
    from yoraito_model_diff.parser import parse_file
    path = tmp_path / "m.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"], wb.active["A2"], wb.active["A3"] = 1, 2, "=A1+A2"
    wb.save(path)
    fixed = tmp_path / "m2.xlsx"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(fixed, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = data.replace(b"<f>A1+A2</f>", b"<f>=A1+A2</f>")
            zout.writestr(item, data)
    assert parse_file(fixed).sheets["Sheet"].cells["A3"].formula == "=A1+A2"
