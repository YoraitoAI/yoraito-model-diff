"""Phase 5: classify, group, rank, check.

Every change says why it changed (reason) and how much it matters (severity, from the impact
count). Changes on the same row are grouped for review; every structural event is a group; groups
are ranked high-first. Sanity checks flag #REF! formulas, formulas reading blank new lines, and
formula edits that did not move the value.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")
sys.path.insert(0, "tests")

from xlsx_helpers import make_xlsx, with_saved_values

from yoraito_model_diff.result import compare_paths
from yoraito_model_diff.schema import DiffReport


def model(tmp_path, name, cells, values=None):
    path = make_xlsx(tmp_path / name, {"Model": cells})
    return with_saved_values(path, values or {})


# ------------------------------------------------------------------ classification

def test_constant_edit_is_value_changed(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": "Revenue", "B1": 1000})
    b = model(tmp_path, "b.xlsx", {"A1": "Revenue", "B1": 1200})
    report = compare_paths(a, b)
    assert [(c.cell, c.reason) for c in report.changes] == [("B1", "value_changed")]


def test_formula_edit_with_moved_value_is_formula_and_value(tmp_path):
    cells = {"B1": 1000, "B2": "=B1*1.05"}
    a = model(tmp_path, "a.xlsx", cells, {"Model": {"B2": 105.0}})
    b = model(tmp_path, "b.xlsx", {"B1": 1000, "B2": "=B1*2"}, {"Model": {"B2": 200.0}})
    report = compare_paths(a, b)
    assert [(c.cell, c.reason) for c in report.changes] == [("B2", "formula_and_value")]


def test_formula_edit_without_saved_value_is_formula_changed(tmp_path):
    a = model(tmp_path, "a.xlsx", {"B1": 1000, "B2": "=B1*1.05"})
    b = model(tmp_path, "b.xlsx", {"B1": 1000, "B2": "=B1*1.07"})
    report = compare_paths(a, b)
    assert [(c.cell, c.reason) for c in report.changes] == [("B2", "formula_changed")]


def test_format_only_change(tmp_path):
    a = model(tmp_path, "a.xlsx", {"B1": 1000}, {"Model": {"B1": {"number_format": "0.00"}}}
              ) if False else make_xlsx(tmp_path / "a.xlsx", {"Model": {"B1": 1000}},
                                        number_formats={"Model": {"B1": "0.00"}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Model": {"B1": 1000}}, number_formats={"Model": {"B1": "#,##0.00"}})
    report = compare_paths(a, b)
    assert [(c.cell, c.reason, c.type) for c in report.changes] == [("B1", "format_only", "format_changed")]


# --------------------------------------------------------------------- ranking

def test_high_impact_change_is_ranked_high(tmp_path):
    cells = {"A1": 5}
    cells.update({f"B{r}": f"=A1*{r}" for r in range(2, 14)})  # 12 dependents
    a = model(tmp_path, "a.xlsx", cells)
    b = model(tmp_path, "b.xlsx", dict(cells, A1=7))
    report = compare_paths(a, b)
    a1 = next(c for c in report.changes if c.cell == "A1")
    assert a1.severity == "high" and a1.impact_count == 12 and a1.reason == "value_changed"
    assert report.summary.high_impact == 1


def test_unreferenced_change_is_low(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": 1, "B1": 2})
    b = model(tmp_path, "b.xlsx", {"A1": 1, "B1": 3})
    report = compare_paths(a, b)
    assert report.changes[0].severity == "low" and report.summary.high_impact == 0


# ---------------------------------------------------------------------- groups

def test_row_changes_are_one_group(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": "x", "B1": 1, "C1": 2, "B5": 9})
    b = model(tmp_path, "b.xlsx", {"A1": "x", "B1": 10, "C1": 20, "B5": 9})
    report = compare_paths(a, b)
    rows = [g for g in report.groups if g.kind == "row"]
    assert len(rows) == 1
    assert rows[0].label == "Row 1" and len(rows[0].change_ids) == 2 and rows[0].severity == "low"
    assert [g.kind for g in report.groups] == ["row"]  # B5 did not change: nothing else to group


def test_structural_event_is_a_group(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": "hdr", "A2": "item", "A3": "other"})
    b = model(tmp_path, "b.xlsx", {"A1": "hdr", "A2": "new", "A3": "item", "A4": "other"})
    report = compare_paths(a, b)
    events = [g for g in report.groups if g.kind == "event"]
    assert len(events) == 1 and events[0].label == "Row 2 inserted"
    assert events[0].event == 0 and report.structure[events[0].event].kind == "row_inserted"


def test_groups_ranked_high_first(tmp_path):
    cells = {"A1": 1, "A2": 2}
    cells.update({f"B{r}": f"=A2*{r}" for r in range(3, 16)})  # 13 dependents of A2 only
    a = model(tmp_path, "a.xlsx", cells)
    b = model(tmp_path, "b.xlsx", dict(cells, A1=10, A2=3))
    report = compare_paths(a, b)
    assert report.groups[0].kind == "single" and report.groups[0].label == "A2"  # high impact ranks first
    assert report.groups[0].severity == "high"
    assert report.groups[-1].label == "A1" and report.groups[-1].severity == "low"


# ---------------------------------------------------------------------- checks

def test_ref_lost_is_flagged(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": 1})
    b = model(tmp_path, "b.xlsx", {"A1": 1, "B1": "=#REF!+1"})
    report = compare_paths(a, b)
    codes = [c.code for c in report.checks]
    assert "ref_lost" in codes and report.summary.checks_failed == len(report.checks)
    check = next(c for c in report.checks if c.code == "ref_lost")
    assert check.severity == "high" and check.sheet == "Model" and check.cell == "B1"


def test_formula_reading_a_blank_inserted_line_is_flagged(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": "hdr", "A2": 5, "A3": "=A2*2"})
    b = model(tmp_path, "b.xlsx", {"A1": "hdr", "A4": "=A2*A3*2", "A3": 5})
    report = compare_paths(a, b)
    assert [(s.kind, s.index, s.count) for s in report.structure] == [("row_inserted", "2", 1)]
    check = next(c for c in report.checks if c.code == "ref_to_blank")
    assert check.severity == "medium" and check.cell == "A4"


def test_formula_changed_but_value_same_is_flagged(tmp_path):
    a = model(tmp_path, "a.xlsx", {"B1": 100, "B2": "=B1*1.05"}, {"Model": {"B2": 105.0}})
    b = model(tmp_path, "b.xlsx", {"B1": 100, "B2": "=B1*1.05+0"}, {"Model": {"B2": 105.0}})
    report = compare_paths(a, b)
    check = next(c for c in report.checks if c.code == "value_unmoved")
    assert check.severity == "low" and check.cell == "B2"
    assert next(c for c in report.changes if c.cell == "B2").reason == "formula_changed"


def test_clean_files_have_no_checks(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": 1})
    b = model(tmp_path, "b.xlsx", {"A1": 1})
    report = compare_paths(a, b)
    assert report.checks == [] and report.summary.checks_failed == 0


def test_checks_carry_one_entry_per_sheet_not_per_cell(tmp_path):
    cells = {"A1": 1, "B1": "=#REF!+1", "B2": "=#REF!*2"}
    a = model(tmp_path, "a.xlsx", {"A1": 1})
    b = model(tmp_path, "b.xlsx", cells)
    report = compare_paths(a, b)
    lost = [c for c in report.checks if c.code == "ref_lost"]
    assert len(lost) == 1 and "2 formulas" in lost[0].message


# --------------------------------------------------------------- report shape

def test_report_shape_is_unchanged_for_surfaces(tmp_path):
    a = model(tmp_path, "a.xlsx", {"A1": 1, "B1": "=A1*2"})
    b = model(tmp_path, "b.xlsx", {"A1": 2, "B1": "=A1*3"})
    report = compare_paths(a, b)
    assert isinstance(report, DiffReport)
    data = report.model_dump(mode="json")
    assert set(data["summary"]) >= {"high_impact", "checks_failed"}
    assert all(set(g) == {"id", "kind", "sheet", "label", "index", "change_ids", "event", "sheet_change", "cells",
                                  "preview", "severity"}
               for g in data["groups"])
