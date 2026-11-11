"""Phase 3: values, not just formulas.

Each workbook is read twice in streaming (read-only) mode: formulas as written, and the values Excel last
saved. A change reports before/after values for formula cells; cells whose formula did not change but whose
value moved are reported separately; missing saved values are said out loud.
"""

import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, "src")

from xlsx_helpers import make_xlsx, with_saved_values

from yoraito_model_diff.cli import main as cli_main
from yoraito_model_diff.errors import ParseTimeout
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.report import generate_console, generate_markdown
from yoraito_model_diff.result import compare_paths
from yoraito_model_diff.version import compare_versions, save_version

MODEL = {"Model": {"A1": "Revenue", "B1": 1000, "B2": "=B1*1.05", "B3": 600, "B4": "=B2-B3", "B5": "=B4*0.25"}}


def model_v1(tmp_path, name="a.xlsx"):
    path = make_xlsx(tmp_path / name, MODEL)
    return with_saved_values(path, {"Model": {"B2": 1050.0, "B4": 450.0, "B5": 112.5}})


def model_v2(tmp_path, name="b.xlsx"):
    cells = dict(MODEL["Model"], B1=1200, B3=650)  # inputs changed, formulas untouched
    path = make_xlsx(tmp_path / name, {"Model": cells})
    return with_saved_values(path, {"Model": {"B2": 1260.0, "B4": 610.0, "B5": 152.5}})


# --------------------------------------------------------------- reading

def test_formula_cells_carry_the_value_excel_saved(tmp_path):
    model = parse_file(model_v1(tmp_path))
    cells = model.sheets["Model"].cells
    assert cells["B2"].formula == "=B1*1.05" and cells["B2"].cached_value == 1050.0
    assert cells["B4"].cached_value == 450.0
    assert cells["B1"].formula is None and cells["B1"].cached_value is None  # constants have no saved result
    assert model.formula_cells == 3 and model.formula_cells_with_values == 3
    assert model.saved_values_status == "complete"


def test_never_calculated_file_is_marked_missing(tmp_path):
    model = parse_file(make_xlsx(tmp_path / "a.xlsx", MODEL))
    assert model.formula_cells == 3 and model.formula_cells_with_values == 0
    assert model.saved_values_status == "missing"
    assert model.sheets["Model"].cells["B2"].cached_value is None


def test_partially_saved_file_is_marked_partial(tmp_path):
    path = with_saved_values(make_xlsx(tmp_path / "a.xlsx", MODEL), {"Model": {"B2": 1050.0}})
    model = parse_file(path)
    assert model.formula_cells_with_values == 1 and model.saved_values_status == "partial"


def test_workbook_without_formulas_needs_no_saved_values(tmp_path):
    model = parse_file(make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1, "A2": "x"}}))
    assert model.formula_cells == 0 and model.saved_values_status == "not_needed"


def test_text_that_starts_with_equals_is_not_a_formula(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "=just text"
    ws["A1"].data_type = "s"
    ws["A2"] = "=1+1"
    wb.save(tmp_path / "a.xlsx")
    cells = parse_file(tmp_path / "a.xlsx").sheets["Sheet"].cells
    assert cells["A1"].formula is None and cells["A1"].value == "=just text"
    assert cells["A2"].formula == "=1+1"


def test_array_formula_is_read_as_a_formula(tmp_path):
    from openpyxl.worksheet.formula import ArrayFormula
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["B1"], ws["B2"] = 1, 2
    ws["A1"] = ArrayFormula("A1", "=SUM(B1:B2)")
    wb.save(tmp_path / "a.xlsx")
    assert parse_file(tmp_path / "a.xlsx").sheets["Sheet"].cells["A1"].formula == "=SUM(B1:B2)"


def test_excel_error_values_are_kept_as_text(tmp_path):
    path = with_saved_values(make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "=1/0"}}), {"S": {"A1": "#DIV/0!"}})
    assert parse_file(path).sheets["S"].cells["A1"].cached_value == "#DIV/0!"


def test_reading_streams_and_second_pass_only_when_there_are_formulas(tmp_path, monkeypatch):
    with_formulas = model_v1(tmp_path)
    plain = make_xlsx(tmp_path / "plain.xlsx", {"S": {"A1": 1}})
    calls = []
    real = openpyxl.load_workbook

    def spy(path, *args, **kwargs):
        calls.append((kwargs.get("read_only"), kwargs.get("data_only")))
        return real(path, *args, **kwargs)
    monkeypatch.setattr(openpyxl, "load_workbook", spy)

    parse_file(with_formulas)
    assert calls == [(True, False), (True, True)]  # streaming both times: formulas, then saved values

    calls.clear()
    parse_file(plain)
    assert calls == [(True, False)]  # nothing to look up: no second pass


def test_deadline_is_enforced_while_streaming(tmp_path, monkeypatch):
    path = make_xlsx(tmp_path / "big.xlsx", {"S": {f"A{i}": i for i in range(1, 4001)}})
    monkeypatch.setenv("YORAITO_PARSE_TIMEOUT_S", "0.000000001")
    with pytest.raises(ParseTimeout):
        parse_file(path)


# --------------------------------------------------------------- diffing

def test_changed_formula_reports_before_and_after_values(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1000, "B1": "=A1*1.05"}})
    with_saved_values(a, {"S": {"B1": 1050.0}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 1000, "B1": "=A1*1.07"}})
    with_saved_values(b, {"S": {"B1": 1070.0}})
    report = compare_paths(a, b)
    change = next(c for c in report.changes if c.cell == "B1")
    assert (change.old_formula, change.new_formula) == ("=A1*1.05", "=A1*1.07")
    assert (change.old_value, change.new_value) == (1050.0, 1070.0)  # what the cell shows, not the formula text
    assert report.value_effects == []


def test_value_that_moved_because_of_an_upstream_change_is_reported(tmp_path):
    report = compare_paths(model_v1(tmp_path), model_v2(tmp_path))
    # the edits are the two inputs ...
    assert [(c.cell, c.old_value, c.new_value) for c in report.changes] == [("B1", 1000, 1200), ("B3", 600, 650)]
    assert report.summary.total_changes == 2
    # ... and everything that moved only because of them is listed separately
    moved = {e.cell: (e.old_value, e.new_value, e.formula) for e in report.value_effects}
    assert moved == {"B2": (1050.0, 1260.0, "=B1*1.05"), "B4": (450.0, 610.0, "=B2-B3"), "B5": (112.5, 152.5, "=B4*0.25")}
    assert report.summary.value_effects == 3
    assert [(e.row, e.col) for e in report.value_effects] == [(2, 2), (4, 2), (5, 2)]


def test_unchanged_values_are_not_effects_and_float_noise_is_ignored(tmp_path):
    a = with_saved_values(make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1, "B1": "=A1*0.1"}}), {"S": {"B1": 0.1}})
    b = with_saved_values(make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 1, "B1": "=A1*0.1"}}), {"S": {"B1": 0.1 + 1e-15}})
    assert compare_paths(a, b).value_effects == []


def test_missing_saved_values_are_stated_clearly(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", MODEL)  # never calculated
    b = model_v2(tmp_path)
    report = compare_paths(a, b)
    assert report.files.a.saved_values == "missing" and report.files.b.saved_values == "complete"
    assert any("a.xlsx" in w and "never calculated in Excel" in w for w in report.warnings)
    assert report.value_effects == []  # cannot be known, and we do not guess
    text = generate_console(report)
    assert "Note: File A (a.xlsx) has 3 formulas but no saved values" in text


def test_partial_saved_values_are_stated(tmp_path):
    a = with_saved_values(make_xlsx(tmp_path / "a.xlsx", MODEL), {"Model": {"B2": 1050.0}})
    report = compare_paths(a, a)
    assert any("only 1 of 3 formulas" in w for w in report.warnings)


def test_files_with_complete_values_have_no_warning(tmp_path):
    assert compare_paths(model_v1(tmp_path), model_v2(tmp_path)).warnings == []


def test_constant_to_formula_and_added_formula_show_saved_values(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 5, "B1": 7}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 5, "B1": "=A1*2", "C1": "=A1+1"}})
    with_saved_values(b, {"S": {"B1": 10, "C1": 6}})
    report = compare_paths(a, b)
    by_cell = {c.cell: c for c in report.changes}
    assert (by_cell["B1"].old_value, by_cell["B1"].new_value, by_cell["B1"].new_formula) == (7, 10, "=A1*2")
    # C1 is a new column: one structural event, and its preview shows the saved value
    assert [(s.kind, s.index, s.count) for s in report.structure] == [("column_inserted", "C", 1)]
    assert [(p.cell, p.value, p.formula) for p in report.structure[0].preview] == [("C1", 6, "=A1+1")]


# --------------------------------------------------------------- reports

def test_reports_list_values_that_moved(tmp_path, capsys):
    a, b = model_v1(tmp_path), model_v2(tmp_path)
    report = compare_paths(a, b)
    console = generate_console(report)
    assert "Values that moved without their formula changing (3)" in console
    assert "Model!B2: 1050.0 -> 1260.0" in console
    assert "## Values that moved without their formula changing (3)" in generate_markdown(report)
    cli_main([str(a), str(b)])
    assert "Model!B4: 450.0 -> 610.0" in capsys.readouterr().out


def test_formula_change_without_saved_values_still_shows_the_formula(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"B1": "=A1*1.05"}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"B1": "=A1*1.07"}})
    out = generate_console(compare_paths(a, b))
    assert "'=A1*1.05' -> '=A1*1.07'" in out


# --------------------------------------------------------------- history

def test_version_history_keeps_saved_values(tmp_path):
    a, b = model_v1(tmp_path, "m.xlsx"), None
    db = str(tmp_path / "v.duckdb")
    v1 = save_version(str(a), "v1", db_path=db)
    b = model_v2(tmp_path, "m2.xlsx")
    v2 = save_version(str(b), "v2", db_path=db)
    report = compare_versions(str(a), v1.version_id, v2.version_id, db_path=db)
    assert {e.cell for e in report.value_effects} == {"B2", "B4", "B5"}
    assert report.files.a.saved_values == "complete"


def test_wrong_declared_dimension_does_not_drop_cells(tmp_path):
    """Read-only mode trusts <dimension>; the reader must not."""
    import re
    import zipfile
    src = make_xlsx(tmp_path / "src.xlsx", {"S": {f"A{i}": i for i in range(1, 21)}})
    liar = tmp_path / "liar.xlsx"
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(liar, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:A3"', data)
            zout.writestr(item.filename, data)
    assert len(parse_file(liar).sheets["S"].cells) == 20
