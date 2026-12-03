"""Phase 7: review workflow over HTTP.

Same flows as tests/test_review.py, but through the FastAPI endpoints the React UI
uses. The review store is pointed at a temp DB through YORAITO_REVIEW_DB.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

from yoraito_model_diff.web.app import app

client = TestClient(app, base_url="http://testserver")


@pytest.fixture
def review_db(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    return tmp_path / "reviews.db"


@pytest.fixture
def pair(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "A2": "Cost", "B1": 1000, "B2": 500}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "A2": "Cost", "B1": 1200, "B2": 600}})
    return a, b


def _open_review(pair):
    a, b = pair
    with open(a, "rb") as fa, open(b, "rb") as fb:
        res = client.post("/api/review/start", files={
            "file_a": ("a.xlsx", fa, "application/octet-stream"),
            "file_b": ("b.xlsx", fb, "application/octet-stream"),
        })
    assert res.status_code == 200
    body = res.json()
    return body["review_id"], body["report"]


def test_review_start_returns_report_and_id(review_db, pair):
    review_id, report = _open_review(pair)
    assert review_id.startswith("r")
    assert report["summary"]["total_changes"] == 2
    assert report["review"] is None  # the fresh report is not yet under review


def test_decide_and_status_over_http(review_db, pair):
    review_id, report = _open_review(pair)
    for change in report["changes"]:
        res = client.post(f"/api/review/{review_id}/decide", json={
            "target": change["id"], "choice": "approved", "comment": "ok", "reviewer": "amy"})
        assert res.status_code == 200
    body = res.json()
    assert body["status"] == "reviewed"
    assert len(body["report"]["review"]["decisions"]) == len(report["changes"])


def test_unknown_review_and_bad_choice(review_db, pair):
    res = client.get("/api/review/r19700101-ffffff")
    assert res.status_code == 400
    res = client.post("/api/review/r19700101-ffffff/decide", json={"target": "c1", "choice": "approved"})
    assert res.status_code == 400
    review_id, report = _open_review(pair)
    res = client.post(f"/api/review/{review_id}/decide", json={"target": "c1", "choice": "maybe"})
    assert res.status_code == 422  # rejected by the request model before the store sees it


def test_sign_verify_export_over_http(review_db, pair):
    review_id, report = _open_review(pair)
    for change in report["changes"]:
        client.post(f"/api/review/{review_id}/decide", json={"target": change["id"], "choice": "approved"})
    res = client.post(f"/api/review/{review_id}/sign", json={"reviewer": "amy"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "signed_off"
    assert len(body["signature"]) == 64

    ok = client.get(f"/api/review/{review_id}/verify").json()
    assert ok["ok"] is True

    listing = client.get("/api/review/list").json()["reviews"]
    assert any(r["review_id"] == review_id for r in listing)

    pack = client.get(f"/api/review/{review_id}/export")
    assert pack.status_code == 200
    assert pack.headers["content-type"].startswith("application/json")
    assert pack.json()["kind"] == "yoraito-review-package"


def test_sign_requires_all_decisions(review_db, pair):
    review_id, report = _open_review(pair)
    res = client.post(f"/api/review/{review_id}/sign", json={"reviewer": "amy"})
    assert res.status_code == 400


def test_index_serves_react_build(review_db):
    res = client.get("/")
    assert res.status_code == 200
    assert "model-diff" in res.text  # built Vite index carries the app title


def test_decide_remaining_over_http_keeps_existing_decisions_and_enables_signing(review_db, pair):
    review_id, report = _open_review(pair)
    first = report["groups"][0]
    client.post(f"/api/review/{review_id}/decide", json={"target": first["id"], "choice": "needs_info", "comment": "check"})
    res = client.post(f"/api/review/{review_id}/decide-remaining", json={})
    assert res.status_code == 200
    body = res.json()
    assert body["decided"] == len(report["groups"]) - 1 and body["status"] == "reviewed"
    kept = {d["target"]: d for d in body["report"]["review"]["decisions"]}
    assert kept[first["id"]]["choice"] == "needs_info"
    assert {d["comment"] for t, d in kept.items() if t != first["id"]} == {"Accepted in bulk (all remaining items)"}
    assert client.post(f"/api/review/{review_id}/sign", json={"reviewer": "amy"}).status_code == 200
    again = client.post(f"/api/review/{review_id}/decide-remaining", json={})   # signed: refused, not silently ignored
    assert again.status_code >= 400
