"""The highlighted Excel ("redline"): the new file with added / changed / removed cells coloured in."""

import sys

import openpyxl
import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

from yoraito_model_diff.redline import ADDED, CHANGED, FORMAT, MOVED, REMOVED, write_redline
from yoraito_model_diff.web import app as web_app

client = TestClient(web_app.app, base_url="http://testserver")


def _color(ws, ref):
    cell = ws[ref]
    return cell.fill.fgColor.rgb[-6:] if cell.fill and cell.fill.fill_type == "solid" else None


def _summary(path):
    wb = openpyxl.load_workbook(path)
    ws = wb["Diff summary"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=10, max_col=7)]
    return wb, [r for r in rows if r[0] is not None]


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out.xlsx"


def test_changed_added_and_removed_cells_are_coloured(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "Rev", "B1": 100, "A2": "Cost", "B2": 50, "A3": "Tax", "B3": 7}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "Rev", "B1": 120, "A2": "Cost", "B2": 50, "A3": "Tax",
                                              "A4": "Extra", "B4": 1}})
    stats = write_redline(a, b, out)
    wb, rows = _summary(out)
    ws = wb["S"]
    assert _color(ws, "B1") == CHANGED
    assert "Before: 100" in ws["B1"].comment.text and "After: 120" in ws["B1"].comment.text
    assert _color(ws, "A4") == ADDED and _color(ws, "B4") == ADDED
    assert _color(ws, "B3") == REMOVED                       # blank in the new file, painted where it was
    assert "7" in ws["B3"].comment.text
    assert _color(ws, "A1") is None and _color(ws, "B2") is None   # untouched cells stay plain
    assert wb.sheetnames[0] == "Diff summary" and wb.active.title == "Diff summary"
    assert stats.painted["changed"] == 1 and stats.painted["added"] == 2 and stats.painted["removed"] == 1
    assert {"Cell changed", "Cell removed", "Row 4 inserted"} <= {r[2] for r in rows}


def test_original_files_are_not_modified(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 2}})
    before = (a.read_bytes(), b.read_bytes())
    write_redline(a, b, out)
    assert (a.read_bytes(), b.read_bytes()) == before


def test_formulas_stay_live_in_the_copy(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1, "A2": 2, "A3": "=A1+A2"}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 1, "A2": 2, "A3": "=A1*A2"}})
    write_redline(a, b, out)
    ws = openpyxl.load_workbook(out)["S"]
    assert ws["A3"].value == "=A1*A2" and _color(ws, "A3") == CHANGED


def test_formula_stored_with_a_leading_equals_is_written_with_one(tmp_path, out):
    """Some files hold `<f>=A1*A2</f>`; copied as `==A1*A2` every such cell is #ERROR! in Google Sheets."""
    import zipfile

    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1, "A2": 2, "A3": "=A1+A2"}})
    plain = make_xlsx(tmp_path / "plain.xlsx", {"S": {"A1": 1, "A2": 2, "A3": "=A1*A2"}})
    b = tmp_path / "b.xlsx"
    with zipfile.ZipFile(plain) as zin, zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet"):
                assert b"<f>A1*A2</f>" in data
                data = data.replace(b"<f>A1*A2</f>", b"<f>=A1*A2</f>")
            zout.writestr(item, data)
    write_redline(a, b, out)
    assert openpyxl.load_workbook(out)["S"]["A3"].value == "=A1*A2"
    with zipfile.ZipFile(out) as z:
        sheets = [z.read(n).decode() for n in z.namelist() if n.startswith("xl/worksheets/sheet")]
    assert not any("<f>=" in s for s in sheets)


def test_inserted_row_is_green_deleted_row_is_drawn_in_red(tmp_path, out):
    base = {f"A{i}": f"item{i}" for i in range(1, 8)} | {f"B{i}": i * 10 for i in range(1, 8)}
    a = make_xlsx(tmp_path / "a.xlsx", {"S": base})
    inserted = {}
    for i in range(1, 8):          # a new row 4, everything below shifts down
        r = i if i < 4 else i + 1
        inserted[f"A{r}"], inserted[f"B{r}"] = f"item{i}", i * 10
    inserted["A4"], inserted["B4"] = "brand new", 999
    b = make_xlsx(tmp_path / "b.xlsx", {"S": inserted})
    write_redline(a, b, out)
    wb, rows = _summary(out)
    assert _color(wb["S"], "A4") == ADDED and _color(wb["S"], "B4") == ADDED
    assert _color(wb["S"], "A5") is None                      # shifted, but not changed
    assert any("inserted" in r[2] for r in rows)

    # reverse direction: the row that existed only before is drawn in red under the data (nothing above moves)
    write_redline(b, a, out)
    wb, rows = _summary(out)
    deleted = [r for r in rows if "deleted" in r[2]]
    assert len(deleted) == 1 and "brand new" in deleted[0][3]
    assert all(_color(wb["S"], f"A{i}") is None for i in range(1, 8))
    ws = wb["S"]
    assert "DELETED ROWS" in str(ws["A9"].value)                    # marker under the data (rows 1-7)
    assert ws["A10"].value == "brand new" and ws["B10"].value == 999
    assert _color(ws, "A10") == REMOVED and _color(ws, "B10") == REMOVED
    assert any("was row 4" in str(c.value) for c in ws[10])         # its old row number
    assert [ws[f"A{i}"].value for i in range(1, 8)] == [f"item{i}" for i in range(1, 8)]   # unchanged


def test_moved_rows_are_lavender(tmp_path, out):
    items = [f"item{i}" for i in range(1, 9)]
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {f"A{i + 1}": v for i, v in enumerate(items)}})
    moved = items[:2] + items[4:6] + items[2:4] + items[6:]
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {f"A{i + 1}": v for i, v in enumerate(moved)}})
    stats = write_redline(a, b, out)
    assert stats.painted["moved"] >= 2
    assert MOVED in {_color(openpyxl.load_workbook(out)["S"], f"A{r}") for r in range(1, 10)}


def test_format_only_change_is_blue(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 5}}, {"S": {"A1": "0"}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 5}}, {"S": {"A1": "0.00"}})
    write_redline(a, b, out)
    assert _color(openpyxl.load_workbook(out)["S"], "A1") == FORMAT


def test_added_sheet_is_green_and_removed_sheet_is_listed(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"Keep": {"A1": 1}, "Gone": {"A1": "old", "B1": 2}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Keep": {"A1": 1}, "Fresh": {"A1": "x", "B1": 9}})
    write_redline(a, b, out)
    wb, rows = _summary(out)
    assert _color(wb["Fresh"], "A1") == ADDED and wb["Fresh"].sheet_properties.tabColor.rgb[-6:] == ADDED
    whats = {r[2] for r in rows}
    assert "Sheet added" in whats and "Sheet removed" in whats
    assert "Gone" not in wb.sheetnames                         # the sheet itself is not put back...
    gone = wb["Removed - Gone"]                                # ...it is kept as a red tab
    assert gone["A1"].value == "old" and gone["B1"].value == 2
    assert _color(gone, "A1") == REMOVED and gone.sheet_properties.tabColor.rgb[-6:] == REMOVED


def test_texts_that_look_like_formulas_stay_text_on_the_summary(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "=1+1", "B1": 5}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "=2+2", "B1": 5}})
    write_redline(a, b, out)
    wb, rows = _summary(out)
    cell = wb["Diff summary"]["D10"]
    assert cell.data_type == "s" and cell.value.startswith("=1+1")
    assert any(r[4].startswith("=2+2") for r in rows)


def test_sheet_name_with_apostrophe_links_correctly(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"Bob's sheet": {"A1": 1}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Bob's sheet": {"A1": 2}})
    write_redline(a, b, out)
    wb, _ = _summary(out)
    link = wb["Diff summary"]["B10"].hyperlink
    assert link.location == "'Bob''s sheet'!A1"


def test_csv_new_file_is_supported(tmp_path, out):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("Revenue,100\nCost,50\n")
    b.write_text("Revenue,120\nCost,50\n")
    write_redline(a, b, out)
    wb = openpyxl.load_workbook(out)
    ws = wb[wb.sheetnames[1]]
    assert _color(ws, "B1") == CHANGED


def test_identical_files_give_a_summary_with_no_rows(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 1}})
    stats = write_redline(a, b, out)
    wb, rows = _summary(out)
    assert rows == [] and sum(stats.painted.values()) == 0 and _color(wb["S"], "A1") is None


def test_illegal_control_characters_do_not_break_the_export(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "fine"}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "fine"}})
    wb = openpyxl.load_workbook(b)
    wb["S"]["A1"] = "ok"
    wb.save(b)
    write_redline(a, b, out)          # must not raise
    assert out.exists()


# ------------------------------------------------------------------------------ review + web

@pytest.fixture
def review_env(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_REVIEW_FILES", str(tmp_path / "kept"))
    return tmp_path


def _start(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "Rev", "B1": 1000, "A2": "Cost", "B2": 500}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "Rev", "B1": 1200, "A2": "Cost", "B2": 600}})
    with open(a, "rb") as fa, open(b, "rb") as fb:
        res = client.post("/api/review/start", files={"file_a": ("a.xlsx", fa), "file_b": ("b.xlsx", fb)})
    assert res.status_code == 200
    return res.json()["review_id"]


def test_download_from_review_includes_decisions(review_env):
    rid = _start(review_env)
    assert client.post(f"/api/review/{rid}/decide", json={
        "target": "c1", "choice": "rejected", "comment": "why 20%?"}).status_code == 200
    res = client.get(f"/api/review/{rid}/redline")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/vnd.openxmlformats")
    path = review_env / "dl.xlsx"
    path.write_bytes(res.content)
    wb, rows = _summary(path)
    assert wb["Diff summary"]["F9"].value == "Decision"
    by_cell = {r[1]: r for r in rows}
    assert by_cell["B1"][5] == "Rejected" and by_cell["B1"][6] == "why 20%?"
    assert by_cell["B2"][5] == "Open"
    assert _color(wb["S"], "B1") == CHANGED and _color(wb["S"], "B2") == CHANGED


def test_no_decision_column_when_nobody_decided(review_env):
    rid = _start(review_env)
    path = review_env / "dl.xlsx"
    path.write_bytes(client.get(f"/api/review/{rid}/redline").content)
    wb, rows = _summary(path)
    assert [c.value for c in wb["Diff summary"][9]][:7] == ["Sheet", "Cell", "What changed", "Before", "After", None, None]
    assert len(rows) == 2


def test_bulk_accept_shows_as_accepted_in_the_excel(review_env):
    rid = _start(review_env)
    client.post(f"/api/review/{rid}/decide-remaining", json={})
    path = review_env / "dl.xlsx"
    path.write_bytes(client.get(f"/api/review/{rid}/redline").content)
    _, rows = _summary(path)
    assert {r[5] for r in rows} == {"Accepted"}
    assert all("Accepted in bulk" in r[6] for r in rows)


def test_open_in_excel_writes_the_file_and_calls_the_opener(review_env, monkeypatch):
    rid = _start(review_env)
    opened = []
    monkeypatch.setattr(web_app, "_open_in_default_app", lambda p: opened.append(p) or True)
    res = client.post(f"/api/review/{rid}/redline/open")
    assert res.status_code == 200 and res.json()["opened"] is True
    assert opened and opened[0].exists() and opened[0].parent == review_env / "kept" / rid
    # exporting again replaces the earlier copy instead of piling files up
    client.post(f"/api/review/{rid}/redline/open")
    assert len(list((review_env / "kept" / rid).glob("changes-*.xlsx"))) == 1


def test_open_reports_failure_without_error(review_env, monkeypatch):
    rid = _start(review_env)
    monkeypatch.setattr(web_app, "_open_in_default_app", lambda p: False)
    res = client.post(f"/api/review/{rid}/redline/open")
    assert res.status_code == 200 and res.json()["opened"] is False and res.json()["path"]


def test_review_without_kept_files_asks_for_them(review_env):
    rid = _start(review_env)
    import shutil
    shutil.rmtree(review_env / "kept")
    res = client.get(f"/api/review/{rid}/redline")
    assert res.status_code == 400 and res.json()["code"] == "files_not_kept"
    assert client.post(f"/api/review/{rid}/redline/open").json()["code"] == "files_not_kept"


def _attach(rid, a, b):
    with open(a, "rb") as fa, open(b, "rb") as fb:
        return client.post(f"/api/review/{rid}/files", files={"file_a": ("a.xlsx", fa), "file_b": ("b.xlsx", fb)})


def test_attaching_the_original_files_makes_an_old_review_work(review_env):
    rid = _start(review_env)
    import shutil
    shutil.rmtree(review_env / "kept")
    res = _attach(rid, review_env / "a.xlsx", review_env / "b.xlsx")
    assert res.status_code == 200 and res.json() == {"ok": True}
    assert client.get(f"/api/review/{rid}/redline").status_code == 200


def test_attaching_the_wrong_files_is_refused(review_env):
    rid = _start(review_env)
    import shutil
    shutil.rmtree(review_env / "kept")
    other = make_xlsx(review_env / "other.xlsx", {"S": {"A1": "something else"}})
    res = _attach(rid, other, review_env / "b.xlsx")
    assert res.status_code == 400 and "Before" in res.json()["detail"]
    res = _attach(rid, review_env / "a.xlsx", other)
    assert res.status_code == 400 and "After" in res.json()["detail"]
    assert client.get(f"/api/review/{rid}/redline").json()["code"] == "files_not_kept"   # nothing was stored
    assert _attach("r20000101-nope00", review_env / "a.xlsx", review_env / "b.xlsx").status_code == 400


def test_review_id_cannot_escape_the_files_folder(review_env):
    for bad in ("..%2F..%2Fetc", "..", "a%2Fb"):
        res = client.get(f"/api/review/{bad}/redline")
        assert res.status_code in (400, 404)


def test_cli_excel_format(tmp_path, capsys):
    from yoraito_model_diff.cli import main
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 2}})
    target = tmp_path / "changes.xlsx"
    main([str(a), str(b), "--format", "excel", "--out", str(target)])
    assert target.exists() and "1 cells coloured" in capsys.readouterr().out
    assert _color(openpyxl.load_workbook(target)["S"], "A1") == CHANGED
    with pytest.raises(SystemExit):
        main([str(a), str(b), "--format", "excel"])


def test_deleted_rows_and_columns_keep_their_formulas_as_text_and_move_nothing(tmp_path, out):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {
        "A1": "Item", "B1": "Q1", "C1": "Q2", "D1": "Old",
        "A2": "Rev", "B2": 10, "C2": "=B2*2", "D2": 7,
        "A3": "Cost", "B3": 4, "C3": "=B3*2", "D3": 8,
        "A4": "Gone row", "B4": 1, "C4": "=B4+B2", "D4": 9,
        "A5": "Tail", "B5": 5, "C5": "=B5*2", "D5": 6}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {
        "A1": "Item", "B1": "Q1", "C1": "Q2",
        "A2": "Rev", "B2": 10, "C2": "=B2*2",
        "A3": "Cost", "B3": 4, "C3": "=B3*2",
        "A4": "Tail", "B4": 5, "C4": "=B4*2"}})
    stats = write_redline(a, b, out)
    wb, rows = _summary(out)
    ws = wb["S"]
    # nothing that exists in the new file moved or changed
    assert [ws[f"A{i}"].value for i in range(1, 5)] == ["Item", "Rev", "Cost", "Tail"]
    assert ws["C4"].value == "=B4*2"
    # the deleted row: red, under the data, its formula kept as TEXT (never a live formula)
    marker = next(r for r in range(5, 12) if "DELETED ROWS" in str(ws.cell(row=r, column=1).value))
    drawn = marker + 1
    assert ws.cell(row=drawn, column=1).value == "Gone row" and _color(ws, f"A{drawn}") == REMOVED
    assert ws.cell(row=drawn, column=3).value == "=B4+B2" and ws.cell(row=drawn, column=3).data_type == "s"
    # the deleted column: red, to the right of the data
    assert "DELETED COLUMNS" in str(ws["D1"].value)
    assert ws["E2"].value == 7 and _color(ws, "E2") == REMOVED
    # the summary links to the red content
    row_entry = next(r for r in rows if "deleted" in r[2] and "Row" in r[2])
    assert row_entry[1] == f"A{drawn}" and "shown in red" in row_entry[4]
    assert stats.painted["removed"] >= 6 and stats.listed_only == 0


def test_a_huge_deletion_is_capped_and_still_listed(tmp_path, out, monkeypatch):
    import yoraito_model_diff.redline as redline
    monkeypatch.setattr(redline, "MAX_DELETED_CELLS", 3)
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {f"A{i}": f"r{i}" for i in range(1, 12)}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {f"A{i}": f"r{i}" for i in range(1, 4)}})
    stats = write_redline(a, b, out)
    wb, rows = _summary(out)
    assert any("deleted" in r[2] for r in rows)
    assert any("not drawn" in n for n in stats.notes)
