"""Slice 4: Impact Calculation tests."""

import tempfile
import sys
from pathlib import Path

import pytest
import openpyxl

sys.path.insert(0, "src")

from yoraito_model_diff.parser import parse_file, Model, Sheet, Cell
from yoraito_model_diff.diff import diff_models, DiffResult
from yoraito_model_diff.impact import DependencyGraph, analyze_impact, analyze_impact_from_diff, ImpactResult


TMP = Path(tempfile.gettempdir())  # not "/tmp": the suite also runs on Windows

def _make_model(path, data):
    """Helper to create a model from a dict of sheet->cells."""
    wb = openpyxl.Workbook()
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    for sheet_name, cells in data.items():
        ws = wb.create_sheet(sheet_name)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return parse_file(path)


def test_simple_dependency():
    """Simple dependency: A1 -> B1."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2"}}
    path = TMP / "test_simple.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert "Sheet1!B1" in deps


def test_chain_dependency():
    """Chain dependency: A1 -> B1 -> C1."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=B1+10"}}
    path = TMP / "test_chain.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert "Sheet1!B1" in deps
    assert "Sheet1!C1" in deps


def test_multiple_dependents():
    """Multiple dependents: A1 -> B1, C1, D1."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=A1+10", "D1": "=A1-5"}}
    path = TMP / "test_multi.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert len(deps) == 3
    assert "Sheet1!B1" in deps
    assert "Sheet1!C1" in deps
    assert "Sheet1!D1" in deps


def test_no_dependents():
    """No dependents: isolated cell."""
    data = {"Sheet1": {"A1": 100, "B1": 200}}
    path = TMP / "test_none.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert deps == []


def test_get_dependencies():
    """Get dependencies of a cell."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2"}}
    path = TMP / "test_deps.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependencies("Sheet1", "B1")
    assert "Sheet1!A1" in deps


def test_analyze_impact():
    """Analyze impact of changed cells."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=B1+10"}}
    path = TMP / "test_impact.xlsx"
    model = _make_model(path, data)
    changed = [("Sheet1", "A1", "changed")]
    results = analyze_impact(model, changed)
    assert len(results) == 1
    assert results[0].impact_count == 2
    assert results[0].is_high_impact is False


def test_analyze_impact_from_diff(tmp_path):
    """Analyze impact from a DiffResult."""
    data_a = {"Sheet1": {"A1": 100, "B1": "=A1*2"}}
    data_b = {"Sheet1": {"A1": 200, "B1": "=A1*2"}}
    path_a = tmp_path / "a.xlsx"
    path_b = tmp_path / "b.xlsx"
    _make_model(path_a, data_a)
    _make_model(path_b, data_b)

    from yoraito_model_diff.parser import parse_file
    from yoraito_model_diff.diff import diff_models
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    result = diff_models(model_a, model_b)
    impacts = analyze_impact_from_diff(model_b, result)
    assert len(impacts) == 1
    assert impacts[0].cell_ref == "A1"
    assert "Sheet1!B1" in impacts[0].all_dependents


def test_cross_sheet_dependency():
    """Cross-sheet dependency: Sheet1!A1 -> Sheet2!B1."""
    data = {"Sheet1": {"A1": 100}, "Sheet2": {"B1": "=Sheet1!A1*2"}}
    path = TMP / "test_cross.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert "Sheet2!B1" in deps


def test_impact_chain():
    """Impact chain: A1 -> B1 -> C1."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=B1+10"}}
    path = TMP / "test_chain2.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    chains = graph.get_impact_chain("Sheet1", "A1")
    assert len(chains) >= 1
    assert any("Sheet1!B1" in chain for chain in chains)


def test_high_impact_flag():
    """High impact flag when >10 dependents."""
    # Create a model with 15 dependents
    data = {"Sheet1": {"A1": 100}}
    for i in range(2, 17):
        data["Sheet1"][f"B{i}"] = f"=A1*{i}"
    path = TMP / "test_high.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependents("Sheet1", "A1")
    assert len(deps) == 15
    impacts = analyze_impact(model, [("Sheet1", "A1", "changed")])
    assert impacts[0].is_high_impact is True


def test_direct_dependents():
    """Direct dependents only (not transitive)."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=B1+10"}}
    path = TMP / "test_direct.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    direct = graph.get_dependents("Sheet1", "A1", transitive=False)
    assert "Sheet1!B1" in direct
    assert "Sheet1!C1" not in direct


def test_dependencies_transitive():
    """Transitive dependencies."""
    data = {"Sheet1": {"A1": 100, "B1": "=A1*2", "C1": "=B1+10"}}
    path = TMP / "test_trans.xlsx"
    model = _make_model(path, data)
    graph = DependencyGraph(model)
    deps = graph.get_dependencies("Sheet1", "C1", transitive=True)
    assert "Sheet1!B1" in deps
    assert "Sheet1!A1" in deps
