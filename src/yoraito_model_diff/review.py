"""Review workflow (Phase 6): decide on changes, sign off, and carry the review in a file.

A review lives in a local DuckDB (`reviews.db`, or ``YORAITO_REVIEW_DB``). It stores the exact
result object plus one decision per change id or group. When everything has a decision (every changed
cell, and every inserted/deleted/moved line and added/removed/renamed sheet) the review is ``reviewed``; signing off computes an HMAC-SHA256 over the report and the decisions, so later
tampering with the store (or the file) is detectable — tamper evidence, not a PKI signature:
the signing key is held locally (``YORAITO_SIGNING_KEY`` or auto-generated and kept in the store).
A review can be exported to a JSON package and imported elsewhere.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import uuid
from datetime import datetime
from pathlib import Path

import duckdb

from yoraito_model_diff.errors import ModelDiffError
from yoraito_model_diff.schema import Decision, DiffReport, Review

PACKAGE_KIND = "yoraito-review-package"

CHOICES = ("approved", "rejected", "needs_info", "skipped")


class ReviewError(ModelDiffError):
    """A review problem the user caused (unknown id, unsigned sign-off, duplicate import...)."""


class FilesNotKept(ReviewError):
    """The review has no copy of its two files (made before they were kept, or deleted): the UI offers to attach them."""

    code = "files_not_kept"


def default_db_path() -> str:
    return os.environ.get("YORAITO_REVIEW_DB", "reviews.db")


# A review keeps a private copy of the two files it compared, next to the database, so the highlighted
# Excel can be produced again at any time (the review itself only stores the result). Local disk only.
_REVIEW_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def review_files_dir() -> Path:
    env = os.environ.get("YORAITO_REVIEW_FILES")
    return Path(env) if env else Path(default_db_path()).resolve().parent / "review_files"


def save_review_files(review_id: str, path_a: str | Path, path_b: str | Path) -> None:
    """Keep a copy of the two compared files (best effort: a failure must not lose the review)."""
    if not _REVIEW_ID.match(review_id):
        return
    try:
        dest = review_files_dir() / review_id
        dest.mkdir(parents=True, exist_ok=True)
        for stem, src in (("a", Path(path_a)), ("b", Path(path_b))):
            shutil.copyfile(src, dest / f"{stem}{src.suffix.lower()}")
    except OSError:
        pass


def find_review_files(review_id: str) -> tuple[Path, Path] | None:
    """The kept copies of a review's two files, or None (older review, imported package, files deleted)."""
    if not _REVIEW_ID.match(review_id):
        return None
    folder = review_files_dir() / review_id
    found = {stem: next(iter(sorted(folder.glob(f"{stem}.*"))), None) for stem in ("a", "b")}
    return (found["a"], found["b"]) if found["a"] and found["b"] else None


class ReviewStore:
    def __init__(self, db_path: str | None = None):
        self.db_path = str(db_path) if db_path is not None else default_db_path()
        self._conn = duckdb.connect(self.db_path)
        self._ensure_schema()

    def _ensure_schema(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                review_id VARCHAR PRIMARY KEY,
                created_at TIMESTAMP NOT NULL,
                status VARCHAR NOT NULL,
                file_a VARCHAR NOT NULL,
                hash_a VARCHAR NOT NULL,
                file_b VARCHAR NOT NULL,
                hash_b VARCHAR NOT NULL,
                report_json TEXT NOT NULL,
                signed_payload TEXT,
                signature VARCHAR,
                signed_by VARCHAR,
                signed_at VARCHAR
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                review_id VARCHAR NOT NULL,
                target VARCHAR NOT NULL,
                choice VARCHAR NOT NULL,
                comment VARCHAR,
                reviewer VARCHAR,
                decided_at VARCHAR NOT NULL,
                PRIMARY KEY (review_id, target)
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS signing_keys (
                review_id VARCHAR PRIMARY KEY,
                value VARCHAR NOT NULL
            )
        """)

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------ lifecycle

    def start_review(self, report: DiffReport) -> str:
        review_id = f"r{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
        self._conn.execute(
            "INSERT INTO reviews VALUES (?, ?, 'open', ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL)",
            [review_id, datetime.now(), report.files.a.name, report.files.a.sha256,
             report.files.b.name, report.files.b.sha256, report.model_dump_json()])
        return review_id

    def list_reviews(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT review_id, created_at, status, file_a, file_b FROM reviews ORDER BY created_at"
        ).fetchall()
        return [{"review_id": r[0], "created_at": str(r[1]), "status": r[2],
                 "file_a": r[3], "file_b": r[4]} for r in rows]

    def decide(self, review_id: str, target: str, choice: str, comment: str = "",
               reviewer: str = "user") -> None:
        if choice not in CHOICES:
            raise ReviewError(f"Unknown decision '{choice}'. Use one of: {', '.join(CHOICES)}.")
        row = self._conn.execute("SELECT status FROM reviews WHERE review_id = ?", [review_id]).fetchone()
        if row is None:
            raise ReviewError(f"Unknown review: {review_id}")
        if row[0] == "signed_off":
            raise ReviewError(f"Review {review_id} is signed off and can no longer be changed.")
        report, _ = self._load(review_id)
        known = {c.id for c in report.changes} | {g.id for g in report.groups}
        if target not in known:
            raise ReviewError(f"'{target}' is not a change or group of review {review_id}.")
        self._conn.execute("INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
                           [review_id, target, choice, comment, reviewer, datetime.now().isoformat()])
        self._refresh_status(review_id)

    def decide_remaining(self, review_id: str, choice: str = "approved", comment: str = "",
                         reviewer: str = "user") -> int:
        """Give every item that has no decision yet the same decision; returns how many items that was.

        Items that already have a decision (a Query or a Reject, say) are left exactly as they are. The
        decision is written on the whole group when none of its cells was decided individually, otherwise on
        the cells still missing one. Each decision carries the comment, so the signed report shows which
        items were accepted in bulk.
        """
        if choice not in CHOICES:
            raise ReviewError(f"Unknown decision '{choice}'. Use one of: {', '.join(CHOICES)}.")
        row = self._conn.execute("SELECT status FROM reviews WHERE review_id = ?", [review_id]).fetchone()
        if row is None:
            raise ReviewError(f"Unknown review: {review_id}")
        if row[0] == "signed_off":
            raise ReviewError(f"Review {review_id} is signed off and can no longer be changed.")
        report, _ = self._load(review_id)
        missing = set(self._undecided(review_id))
        in_group: set[str] = set()
        targets: list[str] = []
        for g in report.groups:
            in_group.update(g.change_ids)
            if not g.change_ids:
                if g.id in missing:
                    targets.append(g.id)
                continue
            left = [cid for cid in g.change_ids if cid in missing]
            if not left:
                continue
            targets.extend([g.id] if len(left) == len(g.change_ids) else left)
        targets.extend(sorted(cid for cid in missing if cid not in in_group and cid.startswith("c")))
        when = datetime.now().isoformat()
        for target in targets:
            self._conn.execute("INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
                               [review_id, target, choice, comment, reviewer, when])
        self._refresh_status(review_id)
        return len(targets)

    def _refresh_status(self, review_id: str) -> None:
        row = self._conn.execute("SELECT status FROM reviews WHERE review_id = ?", [review_id]).fetchone()
        if row and row[0] == "signed_off":
            return  # a signed review is frozen
        self._conn.execute("UPDATE reviews SET status = ? WHERE review_id = ?",
                           ["reviewed" if self._undecided(review_id) == [] else "open", review_id])

    def _undecided(self, review_id: str) -> list[str]:
        """What still needs a decision before the review counts as reviewed or can be signed.

        * a changed cell needs a decision, directly or through its group;
        * a group with no changed cells of its own (an inserted/deleted/moved row or column, an added,
          removed or renamed sheet) needs a decision of its own.
        Ids are returned: change ids ("c3") and group ids ("g7").
        """
        report, decisions = self._load(review_id)
        decided: set[str] = set()
        group_members: dict[str, list[str]] = {g.id: g.change_ids for g in report.groups}
        for d in decisions:
            decided.add(d.target)
            decided.update(group_members.get(d.target, []))
        missing = [c.id for c in report.changes if c.id not in decided]
        missing += [g.id for g in report.groups if not g.change_ids and g.id not in decided]
        return missing

    def get_review(self, review_id: str) -> tuple[DiffReport, str]:
        """The report with its decisions merged in, and the store's status string."""
        report, decisions = self._load(review_id)
        row = self._conn.execute(
            "SELECT status, signature, signed_by, signed_at FROM reviews WHERE review_id = ?",
            [review_id]).fetchone()
        review = Review(review_id=review_id, status=row[0], decisions=decisions,
                        signature=row[1], signed_by=row[2], signed_at=row[3])
        report.review = review
        return report, row[0]

    # ------------------------------------------------------------------ sign-off

    def sign_off(self, review_id: str, reviewer: str = "user") -> str:
        row = self._conn.execute("SELECT status FROM reviews WHERE review_id = ?", [review_id]).fetchone()
        if row is None:
            raise ReviewError(f"Unknown review: {review_id}")
        if row[0] == "signed_off":
            raise ReviewError(f"Review {review_id} is already signed off.")
        undecided = self._undecided(review_id)
        if undecided:
            raise ReviewError(f"Review {review_id} still has {len(undecided)} undecided item(s): "
                              f"{', '.join(undecided[:5])}{'...' if len(undecided) > 5 else ''}")
        key = self._signing_key(review_id)
        signed_at = datetime.now().isoformat()
        payload = self._payload(review_id, reviewer, signed_at)
        signature = hmac.new(key, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        self._conn.execute(
            "UPDATE reviews SET status = 'signed_off', signed_payload = ?, signature = ?, "
            "signed_by = ?, signed_at = ? WHERE review_id = ?",
            [payload, signature, reviewer, signed_at, review_id])
        return signature

    def _signing_key(self, review_id: str) -> bytes:
        env = os.environ.get("YORAITO_SIGNING_KEY")
        if env:
            return env.encode("utf-8")
        row = self._conn.execute("SELECT value FROM signing_keys WHERE review_id = ?", [review_id]).fetchone()
        if row:
            return row[0].encode("utf-8")
        value = secrets.token_hex(32)
        self._conn.execute("INSERT INTO signing_keys VALUES (?, ?)", [review_id, value])
        return value.encode("utf-8")

    def _payload(self, review_id: str, reviewer: str, signed_at: str) -> str:
        report, decisions = self._load(review_id)
        body = {
            "kind": PACKAGE_KIND,
            "review_id": review_id,
            "report": report.model_dump(mode="json"),
            "decisions": [d.model_dump(mode="json") for d in decisions],
            "signed_by": reviewer,
            "signed_at": signed_at,
        }
        return json.dumps(body, sort_keys=True, separators=(",", ":"))

    def verify(self, review_id: str) -> bool:
        """True if the stored report and decisions still match the stored signature."""
        row = self._conn.execute(
            "SELECT signed_payload, signature, report_json FROM reviews WHERE review_id = ?",
            [review_id]).fetchone()
        if row is None or row[0] is None:
            return False
        key = self._signing_key(review_id)
        expected = hmac.new(key, row[0].encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, row[1]):
            return False
        body = json.loads(row[0])
        return body["report"] == json.loads(row[2])

    # ------------------------------------------------------------------ packages

    def export_package(self, review_id: str, out_path: str | Path) -> Path:
        report, decisions = self._load(review_id)
        row = self._conn.execute(
            "SELECT status, signature, signed_by, signed_at, signed_payload FROM reviews "
            "WHERE review_id = ?", [review_id]).fetchone()
        key_row = self._conn.execute("SELECT value FROM signing_keys WHERE review_id = ?", [review_id]).fetchone()
        package = {
            "kind": PACKAGE_KIND,
            "schema_version": report.schema_version,
            "review_id": review_id,
            "status": row[0],
            "report": report.model_dump(mode="json"),
            "decisions": [d.model_dump(mode="json") for d in decisions],
            "signature": row[1],
            "signed_by": row[2],
            "signed_at": row[3],
            "signed_payload": row[4],
            "signing_key": key_row[0] if key_row else None,
        }
        path = Path(out_path)
        path.write_text(json.dumps(package, indent=2), encoding="utf-8")
        return path

    def import_package(self, package_path: str | Path) -> str:
        package = json.loads(Path(package_path).read_text(encoding="utf-8"))
        if package.get("kind") != PACKAGE_KIND:
            raise ReviewError("This file is not a yoraito-model-diff review package.")
        review_id = package["review_id"]
        if self._conn.execute("SELECT 1 FROM reviews WHERE review_id = ?", [review_id]).fetchone():
            raise ReviewError(f"Review {review_id} already exists in this store.")
        report = DiffReport.model_validate(package["report"])
        self._conn.execute(
            "INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [review_id, datetime.now(), package["status"], report.files.a.name, report.files.a.sha256,
             report.files.b.name, report.files.b.sha256, report.model_dump_json(),
             package.get("signed_payload"), package.get("signature"),
             package.get("signed_by"), package.get("signed_at")])
        for d in package.get("decisions", []):
            self._conn.execute(
                "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?, ?)",
                [review_id, d["target"], d["choice"], d.get("comment", ""),
                 d.get("reviewer", "user"), d["at"]])
        if package.get("signing_key"):
            self._conn.execute("INSERT OR REPLACE INTO signing_keys VALUES (?, ?)",
                               [review_id, package["signing_key"]])
        return review_id

    # ------------------------------------------------------------------- loading

    def _load(self, review_id: str) -> tuple[DiffReport, list[Decision]]:
        row = self._conn.execute("SELECT report_json FROM reviews WHERE review_id = ?", [review_id]).fetchone()
        if row is None:
            raise ReviewError(f"Unknown review: {review_id}")
        report = DiffReport.model_validate(json.loads(row[0]))
        rows = self._conn.execute(
            "SELECT target, choice, comment, reviewer, decided_at FROM decisions WHERE review_id = ? ORDER BY decided_at",
            [review_id]).fetchall()
        decisions = [Decision(target=r[0], choice=r[1], comment=r[2] or "",
                              reviewer=r[3] or "user", at=r[4]) for r in rows]
        return report, decisions
