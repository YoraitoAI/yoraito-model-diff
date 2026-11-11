"""Slice 8: Review workflow tests (Phase 6).

The review store keeps the exact result object plus one decision per change id;
sign-off is an HMAC over report + decisions (tamper evidence); packages carry a
review to another store.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, "src")

from xlsx_helpers import make_xlsx
from yoraito_model_diff.result import compare_paths
from yoraito_model_diff.review import ReviewError, ReviewStore


@pytest.fixture
def pair(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "A2": "Cost", "B1": 1000, "B2": 500}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "A2": "Cost", "B1": 1200, "B2": 600}})
    return compare_paths(a, b), tmp_path


def test_start_review_and_status(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    got, status = store.get_review(review_id)
    assert status == "open"
    assert got.files.a.sha256 == report.files.a.sha256
    assert got.review.review_id == review_id
    assert got.review.decisions == []
    store.close()


def test_decide_all_changes_makes_reviewed(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    change_ids = [c.id for c in report.changes]
    assert change_ids
    store.decide(review_id, change_ids[0], "approved", comment="expected raise", reviewer="amy")
    _, status = store.get_review(review_id)
    assert status == "open"
    for cid in change_ids[1:]:
        store.decide(review_id, cid, "approved")
    got, status = store.get_review(review_id)
    assert status == "reviewed"
    assert got.review.decisions[0].comment == "expected raise"
    assert got.review.decisions[0].reviewer == "amy"
    store.close()


def test_group_decision_covers_its_changes(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    groups = [g for g in report.groups if g.kind == "row"]
    if not groups:
        pytest.skip("no row group in this fixture")
    store.decide(review_id, groups[0].id, "approved")
    _, status = store.get_review(review_id)
    assert status == "reviewed"
    store.close()


def test_decide_rejects_unknown_target_and_choice(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    with pytest.raises(ReviewError):
        store.decide(review_id, "c999", "approved")
    with pytest.raises(ReviewError):
        store.decide(review_id, report.changes[0].id, "maybe")
    store.close()


def test_sign_off_requires_decisions(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    with pytest.raises(ReviewError):
        store.sign_off(review_id)
    store.close()


def test_sign_off_and_verify(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    for c in report.changes:
        store.decide(review_id, c.id, "approved")
    signature = store.sign_off(review_id, reviewer="amy")
    assert len(signature) == 64
    got, status = store.get_review(review_id)
    assert status == "signed_off"
    assert got.review.signed_by == "amy"
    assert got.review.signature == signature
    assert store.verify(review_id) is True
    with pytest.raises(ReviewError):
        store.decide(review_id, report.changes[0].id, "rejected")  # frozen
    store.close()


def test_verify_fails_after_tampering(pair):
    report, tmp_path = pair
    db = tmp_path / "reviews.db"
    store = ReviewStore(str(db))
    review_id = store.start_review(report)
    for c in report.changes:
        store.decide(review_id, c.id, "approved")
    store.sign_off(review_id)
    store.close()
    # Rewrite the stored report behind the store's back
    import duckdb
    conn = duckdb.connect(str(db))
    row = conn.execute("SELECT report_json FROM reviews WHERE review_id = ?", [review_id]).fetchone()
    report_json = json.loads(row[0])
    report_json["summary"]["total_changes"] = 999
    conn.execute("UPDATE reviews SET report_json = ? WHERE review_id = ?",
                 [json.dumps(report_json), review_id])
    conn.close()
    store = ReviewStore(str(db))
    assert store.verify(review_id) is False
    store.close()


def test_export_import_round_trip(pair):
    report, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    review_id = store.start_review(report)
    for c in report.changes:
        store.decide(review_id, c.id, "approved")
    store.sign_off(review_id, reviewer="amy")
    package = tmp_path / "package.json"
    store.export_package(review_id, package)
    assert json.loads(package.read_text(encoding="utf-8"))["kind"] == "yoraito-review-package"

    other = ReviewStore(str(tmp_path / "other.db"))
    imported = other.import_package(package)
    assert imported == review_id
    got, status = other.get_review(review_id)
    assert status == "signed_off"
    assert got.review.signed_by == "amy"
    assert [d.choice for d in got.review.decisions] == ["approved"] * len(report.changes)
    assert other.verify(review_id) is True
    with pytest.raises(ReviewError):
        other.import_package(package)  # duplicate
    other.close()
    store.close()


def test_import_rejects_non_package(tmp_path):
    store = ReviewStore(str(tmp_path / "reviews.db"))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"kind": "something-else"}), encoding="utf-8")
    with pytest.raises(ReviewError):
        store.import_package(bad)
    store.close()


def test_unknown_review_id(pair):
    _, tmp_path = pair
    store = ReviewStore(str(tmp_path / "reviews.db"))
    with pytest.raises(ReviewError):
        store.get_review("r19700101-abcdef")
    store.close()


def test_review_cli(tmp_path, monkeypatch, capsys):
    """The full CLI loop: start, decide, sign, verify."""
    from yoraito_model_diff.cli import main
    a = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1000}})
    b = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1200}})
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.chdir(tmp_path)

    main(["review", "start", str(a), str(b)])
    review_id = capsys.readouterr().out.splitlines()[0].split(": ")[1]
    main(["review", "list"])
    assert review_id in capsys.readouterr().out
    main(["review", "decide", review_id, "c1", "approved", "--comment", "raise", "--reviewer", "amy"])
    main(["review", "sign", review_id, "--reviewer", "amy"])
    main(["review", "verify", review_id])
    assert "PASS" in capsys.readouterr().out
    main(["review", "show", review_id])
    out = capsys.readouterr().out
    assert "signed_off" in out and "c1: approved (amy) — raise" in out
