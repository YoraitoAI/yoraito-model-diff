"""Regression tests for bugs found in the code review.

Each test fails on the code as it was before the fix.
"""

import io
import sys
import tempfile

import openpyxl
import pytest
from openpyxl.workbook.defined_name import DefinedName

sys.path.insert(0, "src")

from fastapi.testclient import TestClient

from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.result import compare_models
from yoraito_model_diff.formula import parse_formula
from yoraito_model_diff.impact import DependencyGraph
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.report import generate_html
from yoraito_model_diff.version import VersionHistory, default_db_path
from yoraito_model_diff.web.app import app

client = TestClient(app)


def make_xlsx(path, sheets):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cells in sheets.items():
        ws = wb.create_sheet(title)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return path


def xlsx_bytes(sheets):
    buf = io.BytesIO()
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cells in sheets.items():
        ws = wb.create_sheet(title)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(buf)
    return buf.getvalue()


SAMPLE = {"Sheet1": {"A1": "Revenue", "B1": 1000}}
SAMPLE_2 = {"Sheet1": {"A1": "Revenue", "B1": 1200}}


# ---------------------------------------------------------------- web security

def test_upload_filename_cannot_escape_temp_dir(tmp_path, monkeypatch):
    """A client-supplied file name like '../x.xlsx' used to be written OUTSIDE the temp dir."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    r = client.post("/api/diff", files={
        "file_a": ("../PROOF.xlsx", xlsx_bytes(SAMPLE), "application/octet-stream"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE_2), "application/octet-stream"),
    })
    assert r.status_code == 200
    assert not (tmp_path / "PROOF.xlsx").exists()
    assert r.json()["files"]["a"]["name"] == "PROOF.xlsx"  # only the base name is echoed back


def test_upload_rejects_unsupported_extension():
    r = client.post("/api/diff", files={
        "file_a": ("evil.bat", b"echo hi", "application/octet-stream"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE), "application/octet-stream"),
    })
    assert r.status_code == 400


def test_xls_gives_clear_error():
    r = client.post("/api/diff", files={
        "file_a": ("old.xls", b"\xd0\xcf\x11\xe0" + b"\0" * 64, "application/octet-stream"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE), "application/octet-stream"),
    })
    assert r.status_code == 400
    assert "Save As" in r.json()["detail"]


def test_foreign_origin_post_is_rejected():
    """Other websites must not be able to drive the local server."""
    r = client.post("/api/diff", headers={"Origin": "https://evil.example"}, files={
        "file_a": ("a.xlsx", xlsx_bytes(SAMPLE), "x"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE_2), "x"),
    })
    assert r.status_code == 403


def test_cors_not_open_to_every_site():
    evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
    ok = client.get("/api/health", headers={"Origin": "http://localhost:17842"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:17842"


def test_dns_rebinding_host_is_rejected():
    r = client.get("/api/health", headers={"Host": "attacker.example"})
    assert r.status_code == 400


def test_same_origin_local_post_still_works():
    r = client.post("/api/diff", headers={"Origin": "http://localhost:17842"}, files={
        "file_a": ("a.xlsx", xlsx_bytes(SAMPLE), "x"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE_2), "x"),
    })
    assert r.status_code == 200


@pytest.mark.parametrize("fmt", ["markdown", "html", "json", "console"])
def test_export_does_not_leave_uploads_in_temp(fmt, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    r = client.post(f"/api/export/{fmt}", files={
        "file_a": ("a.xlsx", xlsx_bytes(SAMPLE), "x"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE_2), "x"),
    })
    assert r.status_code == 200
    assert list(tmp_path.glob("yoraito-*")) == []


def test_failed_request_also_cleans_temp(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    r = client.post("/api/diff", files={
        "file_a": ("a.xlsx", b"not a real workbook", "x"),
        "file_b": ("b.xlsx", xlsx_bytes(SAMPLE), "x"),
    })
    assert r.status_code == 422 and r.json()["code"] == "corrupt_workbook"
    assert list(tmp_path.glob("yoraito-*")) == []


def test_index_page_decodes_as_utf8():
    """The served page must decode cleanly (the legacy page used to render 'â€"' on Windows)."""
    r = client.get("/")
    assert "model-diff" in r.text  # the React build (or the legacy page, also fine)
    assert "â€" not in r.text


# ------------------------------------------------------------------- XSS / HTML

def test_html_report_escapes_sheet_names(tmp_path):
    evil = "<img src=x onerror=alert(1)>"
    a = parse_file(make_xlsx(tmp_path / "a.xlsx", {evil: {"A1": 1}}))
    b = parse_file(make_xlsx(tmp_path / "b.xlsx", {evil: {"A1": 2}}))
    html = generate_html(compare_models(a, b))
    assert evil not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_frontend_escapes_every_field():
    js = open("src/yoraito_model_diff/web/static/app.js", encoding="utf-8").read()
    assert "${c.sheet}" not in js and "${c.cell}" not in js and "${c.type}" not in js
    assert "escapeHtml(c.sheet)" in js and "escapeHtml(c.cell)" in js


# --------------------------------------------------------------- diff correctness

def test_renamed_sheet_is_not_reported_as_zero_changes(tmp_path):
    a = parse_file(make_xlsx(tmp_path / "a.xlsx", {"Model": {"A1": "Costs", "B1": 600, "A2": "Revenue", "B2": 1200}}))
    b = parse_file(make_xlsx(tmp_path / "b.xlsx", {"Model 2026": {"A1": "Costs", "B1": 999, "A2": "Revenue", "B2": 1998}}))
    result = diff_models(a, b)
    assert result.sheets_renamed == [("Model", "Model 2026")]
    assert result.sheets_added == [] and result.sheets_removed == []
    assert result.cells_changed == 2  # the numbers inside the renamed sheet are still compared
    assert result.total_changes == 3  # 2 cells + the rename itself
    assert {c.sheet for c in result.cell_changes} == {"Model 2026"}


def test_unrelated_added_sheet_counts_as_a_change(tmp_path):
    a = parse_file(make_xlsx(tmp_path / "a.xlsx", {"S1": {"A1": "x"}}))
    b = parse_file(make_xlsx(tmp_path / "b.xlsx", {"S1": {"A1": "x"}, "Brand New": {"Z9": "different"}}))
    result = diff_models(a, b)
    assert result.sheets_added == ["Brand New"]
    assert result.total_changes == 1


def test_sheet_scoped_named_ranges_are_parsed(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = 0.05
    wb.defined_names["GrowthRate"] = DefinedName("GrowthRate", attr_text="Inputs!$A$1")
    ws.defined_names["LocalRate"] = DefinedName("LocalRate", attr_text="Inputs!$A$1")
    path = tmp_path / "n.xlsx"
    wb.save(path)
    model = parse_file(path)
    assert "GrowthRate" in model.named_ranges
    assert model.named_ranges["Inputs!LocalRate"].scope == "Inputs"


# ------------------------------------------------------------ impact / formulas

def _graph(tmp_path, sheets):
    return DependencyGraph(parse_file(make_xlsx(tmp_path / "m.xlsx", sheets)))


def test_range_depends_on_every_cell_in_it(tmp_path):
    g = _graph(tmp_path, {"S": {"A1": 1, "A2": 2, "A3": 3, "A4": 4, "A5": 5, "B1": "=SUM(A1:A5)"}})
    for ref in ("A1", "A3", "A5"):
        assert g.get_dependents("S", ref) == ["S!B1"], ref


def test_cross_sheet_range(tmp_path):
    g = _graph(tmp_path, {"Calc": {"A1": "=SUM(Data!A1:A3)"}, "Data": {"A1": 1, "A2": 2, "A3": 3}})
    assert g.get_dependents("Data", "A2") == ["Calc!A1"]


def test_quoted_sheet_name_reference(tmp_path):
    g = _graph(tmp_path, {"Calc": {"A1": "='My Data'!A1*2"}, "My Data": {"A1": 5}})
    assert g.get_dependents("My Data", "A1") == ["Calc!A1"]


def test_whole_column_reference(tmp_path):
    g = _graph(tmp_path, {"S": {"A1": 1, "A50": 2, "B1": 9, "C1": "=SUM(A:A)"}})
    assert g.get_dependents("S", "A50") == ["S!C1"]
    assert g.get_dependents("S", "B1") == []  # column B is not in A:A


def test_defined_name_reference(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = 0.05
    ws["B1"] = "=100*GrowthRate"
    wb.defined_names["GrowthRate"] = DefinedName("GrowthRate", attr_text="Inputs!$A$1")
    path = tmp_path / "n.xlsx"
    wb.save(path)
    g = DependencyGraph(parse_file(path))
    assert g.get_dependents("Inputs", "A1") == ["Inputs!B1"]


def test_unqualified_reference_does_not_leak_to_other_sheets(tmp_path):
    """=A1 on 'Calc' means Calc!A1. It used to fall back to ANY sheet that had an A1."""
    g = _graph(tmp_path, {"Other": {"A1": 1}, "Calc": {"B1": "=A1"}})
    assert g.get_dependents("Other", "A1") == []


def test_function_names_and_strings_are_not_cell_references():
    assert parse_formula("=LOG10(A1)").cell_refs == ["A1"]
    assert parse_formula("=ATAN2(A1,B1)").cell_refs == ["A1", "B1"]
    assert parse_formula('="Q1 2024"&A1').cell_refs == ["A1"]


# ------------------------------------------------------------------- versioning

def test_each_file_gets_its_own_history(tmp_path):
    """Two unrelated workbooks in one folder used to share one history and one 'main' head."""
    p1 = make_xlsx(tmp_path / "deal_a.xlsx", SAMPLE)
    p2 = make_xlsx(tmp_path / "deal_b.xlsx", SAMPLE_2)
    assert default_db_path(str(p1)) != default_db_path(str(p2))

    vh1 = VersionHistory(str(p1), default_db_path(str(p1)))
    vh2 = VersionHistory(str(p2), default_db_path(str(p2)))
    v1 = vh1.save_version(str(p1), "a")
    v2 = vh2.save_version(str(p2), "b")
    assert v2.parent_version is None  # not chained onto deal_a's history
    assert [v.version_id for v in vh1.list_versions()] == [v1.version_id]
    assert [v.version_id for v in vh2.list_versions()] == [v2.version_id]
    vh1.close()
    vh2.close()
