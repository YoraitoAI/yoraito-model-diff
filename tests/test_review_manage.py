"""Activity log actions: archive / unarchive, delete, and download a comparison's files."""

import io
import sys
import zipfile

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

from yoraito_model_diff.web import app as web_app

client = TestClient(web_app.app, base_url="http://testserver")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_REVIEW_FILES", str(tmp_path / "kept"))
    return tmp_path


def _start(tmp_path, name_a="before.xlsx", name_b="after.xlsx"):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "Rev", "B1": 1000}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "Rev", "B1": 1200}})
    with open(a, "rb") as fa, open(b, "rb") as fb:
        res = client.post("/api/review/start", files={"file_a": (name_a, fa), "file_b": (name_b, fb)})
    assert res.status_code == 200
    return res.json()["review_id"]


def _listed(rid=None):
    items = client.get("/api/review/list").json()["reviews"]
    return items if rid is None else next((i for i in items if i["review_id"] == rid), None)


def test_list_says_whether_a_comparison_is_archived(env):
    rid = _start(env)
    assert _listed(rid)["archived"] is False
    assert client.post(f"/api/review/{rid}/archive").status_code == 200
    assert _listed(rid)["archived"] is True
    assert client.post(f"/api/review/{rid}/unarchive").status_code == 200
    assert _listed(rid)["archived"] is False


def test_archiving_deletes_nothing(env):
    rid = _start(env)
    client.post(f"/api/review/{rid}/archive")
    assert client.get(f"/api/review/{rid}").status_code == 200
    assert (env / "kept" / rid / "a.xlsx").exists()


def test_delete_removes_the_comparison_and_its_kept_files(env):
    keep, drop = _start(env), _start(env)
    client.post(f"/api/review/{drop}/decide", json={"target": "c1", "choice": "approved"})
    res = client.post(f"/api/review/{drop}/delete", json={})
    assert res.status_code == 200
    assert _listed(drop) is None and _listed(keep) is not None
    assert not (env / "kept" / drop).exists() and (env / "kept" / keep / "a.xlsx").exists()
    assert client.get(f"/api/review/{drop}").status_code >= 400


def test_delete_works_without_a_body(env):
    rid = _start(env)
    assert client.post(f"/api/review/{rid}/delete").status_code == 200
    assert _listed(rid) is None


def test_deleting_or_archiving_an_unknown_comparison_is_a_clear_error(env):
    for action in ("archive", "unarchive", "delete"):
        res = client.post(f"/api/review/r20260101-nope00/{action}")
        assert res.status_code >= 400 and "Unknown review" in res.json()["detail"]


def test_a_signed_off_comparison_needs_confirmation_to_delete(env):
    rid = _start(env)
    client.post(f"/api/review/{rid}/decide-remaining", json={})
    assert client.post(f"/api/review/{rid}/sign", json={"reviewer": "me"}).status_code == 200
    refused = client.post(f"/api/review/{rid}/delete", json={})
    assert refused.status_code >= 400 and refused.json()["code"] == "signed_off"
    assert _listed(rid) is not None
    assert client.post(f"/api/review/{rid}/delete", json={"force": True}).status_code == 200
    assert _listed(rid) is None


def test_delete_cannot_reach_outside_the_kept_files_folder(env):
    (env / "kept").mkdir(exist_ok=True)
    (env / "precious").mkdir()
    (env / "precious" / "x.txt").write_text("keep me")
    res = client.post("/api/review/..%2Fprecious/delete")
    assert res.status_code >= 400
    assert (env / "precious" / "x.txt").exists()


def test_download_is_a_zip_of_both_files_and_the_highlighted_workbook(env):
    rid = _start(env, "My Model v1.xlsx", "My Model v2.xlsx")
    res = client.get(f"/api/review/{rid}/download")
    assert res.status_code == 200 and res.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(res.content))
    names = z.namelist()
    assert "before - My Model v1.xlsx" in names and "after - My Model v2.xlsx" in names
    assert "changes (differences highlighted).xlsx" in names
    assert z.read("changes (differences highlighted).xlsx")[:2] == b"PK"


def test_download_zip_names_are_safe_and_identical_names_do_not_clash(env):
    rid = _start(env, "../../evil.xlsx", "../../evil.xlsx")
    names = zipfile.ZipFile(io.BytesIO(client.get(f"/api/review/{rid}/download").content)).namelist()
    assert "before - evil.xlsx" in names and "after - evil.xlsx" in names
    assert not any(".." in n or "/" in n or "\\" in n for n in names)


def test_download_without_kept_files_says_so(env):
    rid = _start(env)
    import shutil
    shutil.rmtree(env / "kept" / rid)
    res = client.get(f"/api/review/{rid}/download")
    assert res.status_code >= 400 and res.json()["code"] == "files_not_kept"


def test_list_gives_each_comparisons_change_count(env):
    rid = _start(env)
    item = _listed(rid)
    assert item["total_changes"] == client.get(f"/api/review/{rid}").json()["report"]["summary"]["total_changes"] == 1


def test_the_count_is_filled_in_for_a_comparison_made_before_it_was_kept(env):
    rid = _start(env)
    import duckdb
    client.get("/api/review/list")                       # make sure the schema exists, then simulate an old row
    con = duckdb.connect(str(env / "reviews.db"))
    con.execute("DELETE FROM review_meta WHERE review_id = ?", [rid])
    con.close()
    assert _listed(rid)["total_changes"] == 1            # recovered from the stored report...
    con = duckdb.connect(str(env / "reviews.db"))
    assert con.execute("SELECT total_changes FROM review_meta WHERE review_id = ?", [rid]).fetchone()[0] == 1
    con.close()                                          # ...and remembered


def test_deleting_removes_the_count_row_too(env):
    rid = _start(env)
    client.post(f"/api/review/{rid}/delete")
    import duckdb
    con = duckdb.connect(str(env / "reviews.db"))
    assert con.execute("SELECT count(*) FROM review_meta WHERE review_id = ?", [rid]).fetchone()[0] == 0
    con.close()
