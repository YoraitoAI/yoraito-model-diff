"""Row and column labels on changes, value effects and impact, so a change reads "Revenue, Q2"."""
from datetime import date

from xlsx_helpers import make_xlsx

from yoraito_model_diff.impact import impact_for_cell
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.report import generate_console, generate_markdown
from yoraito_model_diff.result import compare_paths


def _budget(path, rent_q2, growth=0.1):
    return make_xlsx(path, {
        "Inputs": {"A1": "Assumption", "B1": "Value", "A2": "Growth per quarter", "B2": growth},
        "P&L": {"A1": "Line", "B1": "Q1", "C1": "Q2", "D1": "Full year",
                "A2": "Revenue", "B2": 1000, "C2": "=B2*(1+Inputs!B2)", "D2": "=SUM(B2:C2)",
                "A3": "Rent", "B3": 50, "C3": rent_q2, "D3": "=SUM(B3:C3)"},
    })


def test_changes_carry_their_row_and_column_labels(tmp_path):
    a = _budget(tmp_path / "a.xlsx", 50)
    b = _budget(tmp_path / "b.xlsx", 70, growth=0.2)
    report = compare_paths(a, b)
    by_cell = {(c.sheet, c.cell): c for c in report.changes}
    rent = by_cell[("P&L", "C3")]
    assert (rent.row_label, rent.col_label) == ("Rent", "Q2")
    growth = by_cell[("Inputs", "B2")]
    assert (growth.row_label, growth.col_label) == ("Growth per quarter", "Value")
    # The JSON carries the labels for any client (Claude Desktop reads this).
    assert '"row_label":"Rent"' in report.model_dump_json().replace(" ", "")
    console = generate_console(report)
    assert "P&L!C3 (Rent, Q2): 50 -> 70" in console
    assert "| C3 (Rent, Q2) | Changed |" in generate_markdown(report)


def test_value_effects_and_impact_are_labelled(tmp_path):
    a = _budget(tmp_path / "a.xlsx", 50)
    b = _budget(tmp_path / "b.xlsx", 50, growth=0.2)
    report = compare_paths(a, b)
    # Without saved values (openpyxl does not calculate) there may be no value effects; impact always has labels.
    impact = impact_for_cell(parse_file(b), "Inputs", "B2")
    assert impact.labels["Inputs!B2"] == "Growth per quarter, Value"
    assert impact.labels["P&L!C2"] == "Revenue, Q2"
    assert impact.labels["P&L!D2"] == "Revenue, Full year"
    for e in report.value_effects:
        assert e.row_label and e.col_label


def test_no_label_is_invented(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"B2": 1, "C2": 2}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"B2": 1, "C2": 3}})
    change = compare_paths(a, b).changes[0]
    assert (change.row_label, change.col_label) == (None, None)
    assert "S!C2: 2 -> 3" in generate_console(compare_paths(a, b))


def test_formula_text_is_not_a_label_and_periods_are(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "Item", "B1": 2026, "C1": date(2027, 3, 31),
                                              "A2": '=UPPER("cash")', "B2": 5, "C2": 6}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "Item", "B1": 2026, "C1": date(2027, 3, 31),
                                              "A2": '=UPPER("cash")', "B2": 7, "C2": 8}})
    by_cell = {c.cell: c for c in compare_paths(a, b).changes}
    assert by_cell["B2"].row_label is None          # A2 is a formula: its text is computed, not a label
    assert by_cell["B2"].col_label == "2026"
    assert by_cell["C2"].col_label == "2027-03-31"


def test_a_removed_cell_is_labelled_from_the_old_file(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "Line", "B1": "Amount", "A2": "Fees", "B2": 9, "A3": "Tax", "B3": 4}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "Line", "B1": "Amount", "A2": "Fees", "B2": 9, "A3": "Tax"}})
    removed = [c for c in compare_paths(a, b).changes if c.type == "removed"]
    assert removed and (removed[0].row_label, removed[0].col_label) == ("Tax", "Amount")
