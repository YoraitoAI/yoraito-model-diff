"""Slice 3: Formula Analysis tests."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from yoraito_model_diff.formula import (
    parse_formula, compare_formulas, FormulaInfo, FormulaChange,
    formula_changed_but_value_same, value_changed_but_formula_same,
    extract_dependencies, summarize_formula_change
)


def test_parse_simple_formula():
    info = parse_formula("=A1+B2")
    assert info.raw == "=A1+B2"
    assert info.functions == []
    assert "A1" in info.cell_refs
    assert "B2" in info.cell_refs


def test_parse_function():
    info = parse_formula("=SUM(A1:A10)")
    assert "SUM" in info.functions
    assert info.has_aggregation is True
    assert "A1:A10" in info.range_refs


def test_parse_nested_functions():
    info = parse_formula("=IF(A1>100, SUM(B1:B10), AVERAGE(C1:C10))")
    assert "IF" in info.functions
    assert "SUM" in info.functions
    assert "AVERAGE" in info.functions
    assert info.has_conditional is True
    assert info.has_aggregation is True


def test_parse_vlookup():
    info = parse_formula("=VLOOKUP(A1, Sheet2!B1:D10, 3, FALSE)")
    assert "VLOOKUP" in info.functions
    assert info.has_lookup is True
    assert "Sheet2!B1:D10" in info.range_refs or "B1:D10" in info.range_refs


def test_parse_if_function():
    info = parse_formula("=IF(A1>100, \"High\", \"Low\")")
    assert "IF" in info.functions
    assert info.has_conditional is True


def test_compare_identical_formulas():
    change = compare_formulas("=A1+B2", "=A1+B2")
    assert change is None


def test_compare_function_change():
    change = compare_formulas("=SUM(A1:A10)", "=AVERAGE(A1:A10)")
    assert change is not None
    assert "SUM" in change.functions_removed
    assert "AVERAGE" in change.functions_added
    assert change.is_structural is True


def test_compare_reference_change():
    change = compare_formulas("=SUM(A1:A10)", "=SUM(A1:A12)")
    assert change is not None
    assert change.range_changed is True
    assert change.is_structural is True


def test_compare_simple_operator_change():
    change = compare_formulas("=A1+B2", "=A1*B2")
    assert change is not None
    assert change.is_structural is True


def test_compare_added_formula():
    change = compare_formulas(None, "=A1+B2")
    assert change is not None
    assert "A1" in change.refs_added or "B2" in change.refs_added
    assert change.is_structural is True


def test_compare_removed_formula():
    change = compare_formulas("=A1+B2", None)
    assert change is not None
    assert "A1" in change.refs_removed or "B2" in change.refs_removed
    assert change.is_structural is True


def test_formula_changed_but_value_same():
    assert formula_changed_but_value_same("=A1+B2", "=B2+A1", 100, 100) is True
    assert formula_changed_but_value_same("=A1+B2", "=A1*B2", 100, 200) is False
    assert formula_changed_but_value_same("=A1+B2", "=A1+B2", 100, 100) is False


def test_value_changed_but_formula_same():
    assert value_changed_but_formula_same("=A1+B2", "=A1+B2", 100, 200) is True
    assert value_changed_but_formula_same("=A1+B2", "=A1+B2", 100, 100) is False
    assert value_changed_but_formula_same("=A1+B2", "=A1*B2", 100, 200) is False


def test_extract_dependencies():
    deps = extract_dependencies("=SUM(A1:A10)+B5")
    assert "A1:A10" in deps or "A1" in deps
    assert "B5" in deps


def test_extract_dependencies_no_formula():
    deps = extract_dependencies("Hello")
    assert deps == []


def test_summarize_formula_change():
    change = compare_formulas("=SUM(A1:A10)", "=AVERAGE(A1:A12)")
    summary = summarize_formula_change(change)
    assert "SUM" in summary or "AVERAGE" in summary


def test_parse_cell_refs_with_sheet():
    info = parse_formula("=Sheet1!A1+Sheet2!B2")
    assert "Sheet1!A1" in info.cell_refs or "A1" in info.cell_refs
    assert "Sheet2!B2" in info.cell_refs or "B2" in info.cell_refs


def test_parse_range_refs():
    info = parse_formula("=SUM(A1:A10,B1:B10)")
    assert len(info.range_refs) >= 1


def test_normalized_formula():
    info = parse_formula("=$A$1+$B$2")
    assert info.normalized() == "=a1+b2"


def test_compare_empty_formulas():
    change = compare_formulas("", "")
    assert change is None


def test_compare_none_formulas():
    change = compare_formulas(None, None)
    assert change is None
