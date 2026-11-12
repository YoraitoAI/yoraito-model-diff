"""Phase 2: ONE versioned result schema, built in one place and used by every surface."""

import asyncio
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient

import yoraito_model_diff.web.app as web_app
from yoraito_model_diff.cli import main as cli_main
from yoraito_model_diff.result import compare_paths
from yoraito_model_diff.schema import SCHEMA_VERSION, DiffReport

client = TestClient(web_app.app)
ROOT = Path(__file__).resolve().parent.parent


def make_xlsx(path: Path, cells: dict, sheet="Model") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for ref, value in cells.items():
        ws[ref] = value
    wb.save(path)
    return path


@pytest.fixture
def pair(tmp_path):
    # files are named a.xlsx / b.xlsx on purpose: the web upload uses these names too
    a = make_xlsx(tmp_path / "a.xlsx", {"A1": "Revenue", "B1": 1000, "B2": "=B1*1.05", "B3": 600})
    b = make_xlsx(tmp_path / "b.xlsx", {"A1": "Revenue", "B1": 1000, "B2": "=B1*1.07", "B3": 650, "A6": "Marketing", "B6": 50})
    return a, b


# --------------------------------------------------------------- the schema

def test_report_has_the_documented_top_level_shape(pair):
    report = compare_paths(*pair)
    assert report.schema_version == "1.0" == SCHEMA_VERSION
    data = report.model_dump(mode="json")
    assert set(data) == {"schema_version", "engine_version", "files", "summary", "sheets", "named_ranges",
                         "changes", "structure", "groups", "value_effects", "impact", "checks", "headers",
                         "review", "warnings"}
    assert set(data["files"]) == {"a", "b"}
    assert set(data["files"]["a"]) == {"name", "sha256", "kind", "sheets", "cells", "formula_cells",
                                       "formula_cells_with_values", "saved_values"}
    assert set(data["sheets"]) == {"added", "removed", "renamed", "unchanged"}


def test_report_validates_against_its_own_schema_roundtrip(pair):
    data = compare_paths(*pair).model_dump(mode="json")
    again = DiffReport.model_validate(data)
    assert again.model_dump(mode="json") == data


def test_unknown_fields_are_rejected():
    with pytest.raises(Exception):
        DiffReport.model_validate({"schema_version": "1.0", "surprise": 1})


def test_files_carry_names_and_hashes_never_paths(pair):
    a, b = pair
    report = compare_paths(a, b)
    assert report.files.a.name == "a.xlsx" and report.files.b.name == "b.xlsx"
    assert report.files.a.sha256 == hashlib.sha256(a.read_bytes()).hexdigest()
    assert report.files.b.sha256 == hashlib.sha256(b.read_bytes()).hexdigest()
    assert "/" not in report.files.a.name and "\\" not in report.files.a.name
    assert report.files.a.kind == "xlsx" and report.files.a.sheets == 1


def test_published_json_schema_is_up_to_date():
    spec = importlib.util.spec_from_file_location("export_schema", ROOT / "scripts" / "export_schema.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.OUT.exists(), "run: python scripts/export_schema.py"
    assert module.OUT.read_text(encoding="utf-8") == module.render(), "stale: run python scripts/export_schema.py"
    published = json.loads(module.OUT.read_text(encoding="utf-8"))
    assert published["properties"]["schema_version"]["const"] == "1.0"


# ------------------------------------------------------------------ ordering

def test_cells_sorted_by_row_then_column_not_as_text(tmp_path):
    cells_a = {f"{col}{row}": 1 for row in (2, 10, 11, 100) for col in ("A", "B", "AA")}
    cells_b = {ref: 2 for ref in cells_a}
    a = make_xlsx(tmp_path / "a.xlsx", cells_a)
    b = make_xlsx(tmp_path / "b.xlsx", cells_b)
    got = [c.cell for c in compare_paths(a, b).changes]
    assert got == ["A2", "B2", "AA2", "A10", "B10", "AA10", "A11", "B11", "AA11", "A100", "B100", "AA100"]
    # numeric position is part of the contract
    changes = compare_paths(a, b).changes
    assert [(c.row, c.col) for c in changes] == sorted((c.row, c.col) for c in changes)


def test_output_is_deterministic(pair):
    one = compare_paths(*pair).model_dump(mode="json")
    two = compare_paths(*pair).model_dump(mode="json")
    assert one == two
    assert [c["id"] for c in one["changes"]] == [f"c{i}" for i in range(1, len(one["changes"]) + 1)]


def test_sheets_keep_workbook_order(tmp_path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in ("Zebra", "Alpha", "Middle"):
        wb.create_sheet(name)["A1"] = 1
    a = tmp_path / "a.xlsx"
    wb.save(a)
    assert compare_paths(a, a).sheets.unchanged == ["Zebra", "Alpha", "Middle"]


# ------------------------------------------- every surface returns the SAME object

def _web_result(a: Path, b: Path) -> dict:
    with open(a, "rb") as fa, open(b, "rb") as fb:
        r = client.post("/api/diff", files={"file_a": ("a.xlsx", fa, "x"), "file_b": ("b.xlsx", fb, "x")})
    assert r.status_code == 200
    return r.json()


def test_web_cli_mcp_and_library_return_identical_results(pair, tmp_path, capsys):
    a, b = pair
    library = compare_paths(a, b).model_dump(mode="json")

    web = _web_result(a, b)

    out = tmp_path / "cli.json"
    cli_main([str(a), str(b), "--format", "json", "--out", str(out)])
    cli = json.loads(out.read_text(encoding="utf-8"))

    pytest.importorskip("mcp")
    from yoraito_model_diff.mcp_server import mcp

    async def call():
        result = await mcp.call_tool("modeldiff_compare", {"file_a": str(a), "file_b": str(b)})
        return json.loads(result.content[0].text)
    mcp_result = asyncio.run(call())

    assert web == library
    assert cli == library
    assert mcp_result == library


def test_json_export_is_the_result_not_a_second_builder(pair):
    from yoraito_model_diff.report import generate_json
    report = compare_paths(*pair)
    assert json.loads(generate_json(report)) == report.model_dump(mode="json")


def test_duplicate_builders_are_gone():
    assert not hasattr(web_app, "_diff_payload")
    import yoraito_model_diff.mcp_server as mcp_server
    assert not hasattr(mcp_server, "_json_safe")
    source = (ROOT / "src" / "yoraito_model_diff" / "mcp_server.py").read_text(encoding="utf-8")
    assert '"cells_format_changed"' not in source  # no hand-built summary dicts


def test_mcp_cut_is_stated_in_warnings(tmp_path):
    # 30 rows edited in place (values are not a shifted sequence of each other, so the alignment
    # does not read this as a row insertion)
    cells_a = {f"A{i}": i * 10 + 1 for i in range(1, 31)}
    cells_b = {f"A{i}": i * 10 + 2 for i in range(1, 31)}
    a = make_xlsx(tmp_path / "a.xlsx", cells_a)
    b = make_xlsx(tmp_path / "b.xlsx", cells_b)
    pytest.importorskip("mcp")
    from yoraito_model_diff.mcp_server import mcp

    async def call():
        result = await mcp.call_tool("modeldiff_compare", {"file_a": str(a), "file_b": str(b), "max_changes": 5})
        return json.loads(result.content[0].text)
    data = asyncio.run(call())
    assert len(data["changes"]) == 5
    assert data["summary"]["total_changes"] == 30  # the summary always covers everything
    assert any("first 5 of 30" in w for w in data["warnings"])


def test_cli_text_report_comes_from_the_same_object(pair, capsys):
    a, b = pair
    cli_main([str(a), str(b), "--impact", "--formulas"])
    out = capsys.readouterr().out
    assert "File A: a.xlsx" in out and "Total changes: 3" in out
    assert "Impact analysis:" in out and "Formula changes:" in out
    assert str(a.parent) not in out  # names, not paths
