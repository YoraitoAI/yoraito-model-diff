"""Slice 6: Diff Report tests."""

import sys
import json
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models, DiffResult
from yoraito_model_diff.result import compare_models
from yoraito_model_diff.report import generate_console, generate_markdown, generate_json, generate_html, write_report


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
    result = _make_diff(Path("/tmp"))
    output = generate_console(result)
    assert "Total changes:" in output
    assert "Cells changed:" in output
    assert "Cells added:" in output
    assert "Sheet1" in output


def test_generate_markdown():
    """Markdown report includes tables and changes."""
    result = _make_diff(Path("/tmp"))
    md = generate_markdown(result)
    assert "# Model Diff Report" in md
    assert "## Summary" in md
    assert "## Changes" in md
    assert "| Cell | Change |" in md


def test_generate_json():
    """JSON export is valid and complete."""
    result = _make_diff(Path("/tmp"))
    json_str = generate_json(result)
    data = json.loads(json_str)
    assert data["summary"]["total_changes"] == 4
    assert data["summary"]["cells_changed"] == 2
    assert data["summary"]["cells_added"] == 2
    assert len(data["changes"]) == 4
    assert data["changes"][0]["sheet"] == "Sheet1"


def test_generate_html():
    """HTML report includes proper structure."""
    result = _make_diff(Path("/tmp"))
    html = generate_html(result)
    assert "<!DOCTYPE html>" in html
    assert "<h1>Model Diff Report</h1>" in html
    assert "<table>" in html
    assert "changed" in html or "added" in html


def test_write_report_console():
    """write_report with console format prints to stdout."""
    result = _make_diff(Path("/tmp"))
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
    assert data["summary"]["total_changes"] == 4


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
    path_a = Path("/tmp/test_nr_a.xlsx")
    path_b = Path("/tmp/test_nr_b.xlsx")
    model_a = _make_model(path_a, data)
    model_b = _make_model(path_b, data)
    result = compare_models(model_a, model_b)
    console = generate_console(result)
    assert "Total changes: 0" in console
    md = generate_markdown(result)
    assert "Total changes | 0" in md
