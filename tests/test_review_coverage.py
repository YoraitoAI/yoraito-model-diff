"""Everything a reviewer must look at is something they must decide before signing.

Structural events (inserted/deleted/moved rows and columns) and sheet-level changes (added, removed,
renamed sheets) have no changed cells of their own. They used to be shown (events) or not shown at all
(sheets), and a review could be signed off without deciding them.
"""

import sys

import pytest

sys.path.insert(0, "src")

from xlsx_helpers import make_xlsx
from yoraito_model_diff.result import compare_paths
from yoraito_model_diff.review import ReviewError, ReviewStore


@pytest.fixture
def report(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {
        "Model": {"A1": "Revenue", "B1": 100, "A2": "Cost", "B2": 40},
        "Old name": {"A1": "Item", "B1": "Qty", "A2": "x", "B2": 1, "A3": "y", "B3": 2},
        "Gone": {"A1": "Note", "B1": "Text", "A2": "z", "B2": "bye"},
    })
    b = make_xlsx(tmp_path / "b.xlsx", {
        "Model": {"A1": "Revenue", "B1": 110, "A2": "Cost", "B2": 40, "A3": "Tax", "B3": 5},  # one edit, one row added
        "New name": {"A1": "Item", "B1": "Qty", "A2": "x", "B2": 1, "A3": "y", "B3": 2},
        "Brand new": {"A1": "Scenario", "B1": "Growth", "A2": "Base", "B2": 0.05, "A3": "Up", "B3": 0.09},
    })
    return compare_paths(a, b), tmp_path


def _groups(report, kind):
    return [g for g in report.groups if g.kind == kind]


def test_every_sheet_level_change_is_a_group_the_reviewer_can_see(report):
    rep, _ = report
    sheet_groups = {(g.sheet_change, g.sheet): g for g in _groups(rep, "sheet")}
    assert set(sheet_groups) == {("added", "Brand new"), ("removed", "Gone"), ("renamed", "New name")}
    added = sheet_groups[("added", "Brand new")]
    assert added.label == "Sheet 'Brand new' added"
    assert added.cells == 6
    assert [p.cell for p in added.preview][:2] == ["A1", "B1"]          # what is inside it, not just its name
    assert "'Old name' renamed to 'New name'" in sheet_groups[("renamed", "New name")].label
    assert sheet_groups[("removed", "Gone")].severity == "high"          # content disappeared
    assert all(not g.change_ids and g.event is None for g in sheet_groups.values())


def test_group_ids_are_unique_and_every_total_is_reachable_from_the_list(report):
    rep, _ = report
    ids = [g.id for g in rep.groups]
    assert len(ids) == len(set(ids))
    # total_changes = changed cells + structural events + sheet-level changes; each one is a visible item
    members = sum(len(g.change_ids) for g in rep.groups)
    assert members == len(rep.changes)
    assert rep.summary.total_changes == len(rep.changes) + len(rep.structure) + len(_groups(rep, "sheet"))


def test_cannot_sign_while_an_event_or_sheet_change_is_undecided(report):
    rep, tmp_path = report
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    for change in rep.changes:                       # decide every changed cell, nothing else
        store.decide(rid, change.id, "approved")
    _, status = store.get_review(rid)
    assert status == "open"                          # not "reviewed": events and sheets are still undecided
    with pytest.raises(ReviewError, match="undecided"):
        store.sign_off(rid)
    store.close()


def test_signing_works_once_every_group_is_decided(report):
    rep, tmp_path = report
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    for g in rep.groups:
        store.decide(rid, g.id, "approved")          # deciding a group covers its member cells
    _, status = store.get_review(rid)
    assert status == "reviewed"
    store.sign_off(rid, reviewer="amy")
    assert store.verify(rid)
    store.close()


def test_a_decision_on_each_member_cell_still_covers_a_row_group(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "x", "B1": 1, "C1": 2}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "x", "B1": 9, "C1": 8}})
    rep = compare_paths(a, b)
    assert [g.kind for g in rep.groups] == ["row"]
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    for c in rep.changes:
        store.decide(rid, c.id, "approved")
    store.sign_off(rid)                              # no event/sheet groups here, so cells are enough
    store.close()


# --------------------------------------------------------------- accept everything that is left in one step

def test_decide_remaining_covers_every_item_and_allows_signing(report):
    rep, tmp_path = report
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    n = store.decide_remaining(rid, "approved", "bulk")
    assert n == len(rep.groups)                       # nothing was decided before, so one decision per group
    _, status = store.get_review(rid)
    assert status == "reviewed"
    store.sign_off(rid, reviewer="amy")
    assert store.verify(rid)
    store.close()


def test_decide_remaining_never_overrides_an_existing_decision(report):
    rep, tmp_path = report
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    first, second = rep.groups[0], rep.groups[1]
    store.decide(rid, first.id, "rejected", "wrong sign")
    store.decide(rid, second.id, "needs_info", "ask the modeller")
    n = store.decide_remaining(rid, "approved", "bulk")
    assert n == len(rep.groups) - 2
    decisions = {d.target: d for d in store.get_review(rid)[0].review.decisions}
    assert decisions[first.id].choice == "rejected" and decisions[first.id].comment == "wrong sign"
    assert decisions[second.id].choice == "needs_info"
    assert {d.comment for t, d in decisions.items() if t not in (first.id, second.id)} == {"bulk"}   # audit trail
    store.close()


def test_decide_remaining_finishes_a_partly_decided_group_without_touching_the_decided_cell(tmp_path):
    a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": "x", "B1": 1, "C1": 2}})
    b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": "x", "B1": 9, "C1": 8}})
    rep = compare_paths(a, b)
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    store.decide(rid, rep.changes[0].id, "rejected")  # one cell of a two-cell row group
    assert store.decide_remaining(rid, "approved") == 1
    got = {d.target: d.choice for d in store.get_review(rid)[0].review.decisions}
    assert got == {rep.changes[0].id: "rejected", rep.changes[1].id: "approved"}
    store.sign_off(rid)
    store.close()


def test_decide_remaining_is_refused_after_sign_off_and_for_unknown_choices(report):
    rep, tmp_path = report
    store = ReviewStore(str(tmp_path / "r.db"))
    rid = store.start_review(rep)
    with pytest.raises(ReviewError, match="Unknown decision"):
        store.decide_remaining(rid, "maybe")
    store.decide_remaining(rid, "approved")
    store.sign_off(rid)
    with pytest.raises(ReviewError, match="signed off"):
        store.decide_remaining(rid, "approved")
    store.close()
