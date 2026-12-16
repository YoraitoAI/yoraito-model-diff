"""Slice 6: Diff Report tests."""

import tempfile
import sys
import json
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models, DiffResult
from yoraito_model_diff.result import compare_models
from yoraito_model_diff.report import generate_console, generate_markdown, generate_json, generate_html, write_report


TMP = Path(tempfile.gettempdir())  # not "/tmp": the suite also runs on Windows

def _make_model(path, data):
    import openpyxl
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def _make_diff(tmp_path):
    data_a = {"Sheet1": {"A1": "Revenue", "B1": 1000, "A2": "Expenses", "B2": 500}}
    data_b = {"Sheet1": {"A1": "Revenue", "B1": 1200, "A2": "Costs", "B2": 500, "A3": "Profit", "B3": 700}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    model_a = _make_model(path_a, data_a)
    model_b = _make_model(path_b, data_b)
    return compare_models(model_a, model_b)


def test_generate_console():
    """Console output includes summary and changes."""
    result = _make_diff(TMP)
    output = generate_console(result)
    assert "Total changes:" in output
    assert "Cells changed:" in output
    assert "Cells added:" in output
    assert "Sheet1" in output


def test_generate_markdown():
    """Markdown report includes tables and changes."""
    result = _make_diff(TMP)
    md = generate_markdown(result)
    assert "# Model Diff Report" in md
    assert "## Summary" in md
    assert "## Changes" in md
    assert "| Cell | Change |" in md


def test_generate_json():
    """JSON export is valid and complete."""
    result = _make_diff(TMP)
    json_str = generate_json(result)
    data = json.loads(json_str)
    assert data["summary"]["total_changes"] == 3
    assert data["summary"]["cells_changed"] == 2
    assert data["summary"]["cells_added"] == 0
    assert len(data["changes"]) == 2
    assert data["changes"][0]["sheet"] == "Sheet1"


def test_generate_html():
    """HTML report includes proper structure."""
    result = _make_diff(TMP)
    html = generate_html(result)
    assert "<!DOCTYPE html>" in html
    assert "<h1>Model Diff Report</h1>" in html
    assert "<table>" in html
    assert "changed" in html or "added" in html


def test_write_report_console():
    """write_report with console format prints to stdout."""
    result = _make_diff(TMP)
    import io
    from contextlib import redirect_stdout
    f = io.StringIO()
    with redirect_stdout(f):
        write_report(result, None, "console")
    output = f.getvalue()
    assert "Total changes:" in output


def test_write_report_markdown(tmp_path):
    """write_report with markdown format writes to file."""
    result = _make_diff(tmp_path)
    out = tmp_path / "diff.md"
    write_report(result, str(out), "markdown")
    assert out.exists()
    content = out.read_text()
    assert "# Model Diff Report" in content


def test_write_report_json(tmp_path):
    """write_report with json format writes to file."""
    result = _make_diff(tmp_path)
    out = tmp_path / "diff.json"
    write_report(result, str(out), "json")
    assert out.exists()
    data = json.loads(out.read_text())
    assert data["summary"]["total_changes"] == 3


def test_write_report_html(tmp_path):
    """write_report with html format writes to file."""
    result = _make_diff(tmp_path)
    out = tmp_path / "diff.html"
    write_report(result, str(out), "html")
    assert out.exists()
    content = out.read_text()
    assert "<!DOCTYPE html>" in content


def test_no_changes_report():
    """Report for no changes."""
    data = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
    path_a = TMP / "test_nr_a.xlsx"
    path_b = TMP / "test_nr_b.xlsx"
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    result = compare_models(model_a, model_b)
    console = generate_console(result)
    assert "Total changes: 0" in console
    md = generate_markdown(result)
    assert "Total changes | 0" in md


def test_reports_name_changed_sheets_flag_typed_values_and_drop_float_noise(tmp_path):
    """A formula overwritten with a typed number is a check, the sheet it is on is not called unchanged,
    and binary float noise (1400000.0000000002) does not reach a person-facing report."""
    from openpyxl import Workbook

    from yoraito_model_diff.report import generate_console, generate_html, generate_markdown
    from yoraito_model_diff.result import compare_paths

    def book(path, rent_q4, growth):
        wb = Workbook()
        a = wb.active
        a.title = "Assumptions"
        a["A1"], a["B1"] = "Growth", growth
        a["A2"], a["B2"] = "Rent", 96000
        p = wb.create_sheet("P&L")
        p["A1"], p["B1"], p["C1"] = "Revenue", 1250000, "=B1*(1+Assumptions!B1)"
        p["A2"], p["B2"], p["C2"] = "Rent", "=Assumptions!$B$2", rent_q4
        n = wb.create_sheet("Notes")
        n["A1"] = "Made-up figures"
        wb.save(path)

    a, b = tmp_path / "v1.xlsx", tmp_path / "v2.xlsx"
    book(a, "=Assumptions!$B$2", 0.12)
    book(b, 120000, 0.15)
    report = compare_paths(str(a), str(b))
    typed = [c for c in report.checks if c.code == "formula_to_value"]
    assert len(typed) == 1 and typed[0].sheet == "P&L" and typed[0].cell == "C2" and typed[0].severity == "high"
    assert "=Assumptions!$B$2" in typed[0].message
    assert report.summary.checks_failed == len(report.checks)
    assert report.sheets.unchanged == ["Assumptions", "P&L", "Notes"]  # JSON meaning unchanged: in both files

    console = generate_console(report, show_formulas=True)
    markdown = generate_markdown(report)
    html = generate_html(report)
    for text, sheets in ((console, "Assumptions, P&L"), (markdown, "Assumptions, P&L"), (html, "Assumptions, P&amp;L")):
        assert "Sheets unchanged" not in text
        assert f"Sheets with changes:{'</strong>' if text is html else '**' if text is markdown else ''} {sheets}" in text
        assert "Notes" in text
        assert "replaced by a typed value" in text
    assert "Sheets with no changes: Notes" in console
    assert "-> (typed value)" in console and "-> None" not in console
    assert "(typed value)" in markdown and "`None`" not in markdown


def test_float_noise_is_display_only():
    from yoraito_model_diff.report import _rep, _shown

    assert _shown(1400000.0000000002) == "1400000.0"
    assert _shown(1901093.7499999995) == "1901093.75"
    assert _shown(0.15) == "0.15"
    assert _shown(1e-12) == "1e-12"
    assert _shown(1756160.0000000007) == "1756160.0"
    assert _shown(667340.8000000003) == "667340.8"
    assert _rep("Revenue") == "'Revenue'"
    assert _rep(466160.00000000023) == "466160.0"
    assert _shown(None) == "" and _shown(True) == "True"
