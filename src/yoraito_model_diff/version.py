"""Version history: save, diff, rollback, and branch models using DuckDB."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import duckdb

from yoraito_model_diff.parser import parse_file, Model, Sheet, Cell
from yoraito_model_diff.diff import diff_models, DiffResult


@dataclass
class Version:
    """A saved version of a model."""
    version_id: str
    file_path: str
    file_hash: str
    message: str
    author: str
    created_at: str
    parent_version: str | None = None
    branch: str = "main"
    metadata: dict = field(default_factory=dict)


@dataclass
class VersionHistory:
    """Manage version history for a model file."""
    file_path: str
    db_path: str
    _conn: duckdb.DuckDBPyConnection | None = None

    def __post_init__(self):
        self._conn = duckdb.connect(self.db_path)
        self._ensure_schema()

    def _ensure_schema(self):
        """Create tables if they don't exist."""
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS versions (
                version_id VARCHAR PRIMARY KEY,
                file_path VARCHAR NOT NULL,
                file_hash VARCHAR NOT NULL,
                message VARCHAR,
                author VARCHAR,
                created_at TIMESTAMP NOT NULL,
                parent_version VARCHAR,
                branch VARCHAR DEFAULT 'main',
                metadata JSON
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS version_data (
                version_id VARCHAR NOT NULL,
                sheet_name VARCHAR NOT NULL,
                cell_ref VARCHAR NOT NULL,
                value VARCHAR,
                formula VARCHAR,
                number_format VARCHAR,
                PRIMARY KEY (version_id, sheet_name, cell_ref)
            )
        """)
        # Saved (calculated) values of formula cells; added after the first release of this table.
        self._conn.execute("ALTER TABLE version_data ADD COLUMN IF NOT EXISTS cached_value VARCHAR")
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS branches (
                branch_name VARCHAR PRIMARY KEY,
                head_version VARCHAR NOT NULL,
                created_at TIMESTAMP NOT NULL
            )
        """)

    def _generate_version_id(self, file_hash: str, message: str) -> str:
        """Generate a unique version ID."""
        import uuid
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        short_hash = file_hash[:8]
        unique = uuid.uuid4().hex[:6]
        return f"v{timestamp}-{short_hash}-{unique}"

    def save_version(self, file_path: str, message: str = "", author: str = "user",
                     branch: str = "main", parent_version: str | None = None) -> Version:
        """Save a new version of a model."""
        model = parse_file(file_path)
        version_id = self._generate_version_id(model.file_hash, message)

        # Check if this exact content already exists
        existing = self._conn.execute(
            "SELECT version_id FROM versions WHERE file_hash = ? AND branch = ?",
            [model.file_hash, branch]
        ).fetchone()
        if existing:
            return self.get_version(existing[0])

        # Get parent version if not specified
        if parent_version is None:
            parent = self.get_head(branch)
            parent_version = parent.version_id if parent else None

        version = Version(
            version_id=version_id,
            file_path=file_path,
            file_hash=model.file_hash,
            message=message or f"Version {version_id}",
            author=author,
            created_at=datetime.now().isoformat(),
            parent_version=parent_version,
            branch=branch,
        )

        cell_rows = [
            [version.version_id, sheet_name, ref, _serialize_value(cell.value), cell.formula, cell.number_format,
             _serialize_value(cell.cached_value)]
            for sheet_name, sheet in model.sheets.items()
            for ref, cell in sheet.cells.items()
        ]

        # One transaction: a crash half-way must not leave a version without its cells.
        self._conn.execute("BEGIN TRANSACTION")
        try:
            self._conn.execute("""
                INSERT INTO versions (version_id, file_path, file_hash, message, author, created_at, parent_version, branch, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [version.version_id, version.file_path, version.file_hash, version.message,
                  version.author, version.created_at, version.parent_version, version.branch,
                  json.dumps(version.metadata)])
            if cell_rows:
                self._conn.executemany("""
                    INSERT INTO version_data (version_id, sheet_name, cell_ref, value, formula, number_format, cached_value)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, cell_rows)
            self._conn.execute("""
                INSERT INTO branches (branch_name, head_version, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT (branch_name) DO UPDATE SET head_version = ?
            """, [branch, version_id, datetime.now().isoformat(), version_id])
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

        return version

    def get_version(self, version_id: str) -> Version | None:
        """Get a specific version."""
        row = self._conn.execute(
            "SELECT version_id, file_path, file_hash, message, author, created_at, parent_version, branch, metadata "
            "FROM versions WHERE version_id = ?", [version_id]
        ).fetchone()
        if not row:
            return None
        return Version(
            version_id=row[0], file_path=row[1], file_hash=row[2], message=row[3],
            author=row[4], created_at=row[5], parent_version=row[6], branch=row[7],
            metadata=json.loads(row[8]) if row[8] else {},
        )

    def get_head(self, branch: str = "main") -> Version | None:
        """Get the head version of a branch."""
        row = self._conn.execute(
            "SELECT head_version FROM branches WHERE branch_name = ?", [branch]
        ).fetchone()
        if not row:
            return None
        return self.get_version(row[0])

    def list_versions(self, branch: str | None = None, limit: int = 50) -> list[Version]:
        """List versions, optionally filtered by branch."""
        if branch:
            rows = self._conn.execute(
                "SELECT version_id, file_path, file_hash, message, author, created_at, parent_version, branch, metadata "
                "FROM versions WHERE branch = ? ORDER BY created_at DESC LIMIT ?",
                [branch, limit]
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT version_id, file_path, file_hash, message, author, created_at, parent_version, branch, metadata "
                "FROM versions ORDER BY created_at DESC LIMIT ?",
                [limit]
            ).fetchall()
        return [Version(
            version_id=r[0], file_path=r[1], file_hash=r[2], message=r[3],
            author=r[4], created_at=r[5], parent_version=r[6], branch=r[7],
            metadata=json.loads(r[8]) if r[8] else {},
        ) for r in rows]

    def list_branches(self) -> list[str]:
        """List all branches."""
        rows = self._conn.execute("SELECT branch_name FROM branches ORDER BY branch_name").fetchall()
        return [r[0] for r in rows]

    def create_branch(self, branch_name: str, from_version: str | None = None) -> str:
        """Create a new branch from a version."""
        if from_version is None:
            head = self.get_head("main")
            if head is None:
                raise ValueError("No versions exist. Save a version first.")
            from_version = head.version_id

        self._conn.execute("""
            INSERT INTO branches (branch_name, head_version, created_at)
            VALUES (?, ?, ?)
        """, [branch_name, from_version, datetime.now().isoformat()])
        return branch_name

    def diff_versions(self, version_a: str, version_b: str) -> DiffResult:
        """Diff two versions."""
        model_a = self._load_version_as_model(version_a)
        model_b = self._load_version_as_model(version_b)
        return diff_models(model_a, model_b)

    def rollback(self, version_id: str, branch: str = "main") -> Version:
        """Rollback to a previous version (creates a new version pointing to old content).

        This changes the HISTORY only. The model file on disk is not modified.
        """
        old_version = self.get_version(version_id)
        if old_version is None:
            raise ValueError(f"Version {version_id} not found")

        # Create a new version with the old content
        # Force creation even if content already exists
        model = self._load_version_as_model(version_id)
        version_id_new = self._generate_version_id(model.file_hash, f"Rollback to {version_id}")

        version = Version(
            version_id=version_id_new,
            file_path=old_version.file_path,
            file_hash=old_version.file_hash,
            message=f"Rollback to {version_id}",
            author="user",
            created_at=datetime.now().isoformat(),
            parent_version=version_id,
            branch=branch,
        )

        self._conn.execute("""
            INSERT INTO versions (version_id, file_path, file_hash, message, author, created_at, parent_version, branch, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [version.version_id, version.file_path, version.file_hash, version.message,
              version.author, version.created_at, version.parent_version, version.branch,
              json.dumps(version.metadata)])

        # Copy cell data from old version
        rows = self._conn.execute(
            "SELECT sheet_name, cell_ref, value, formula, number_format, cached_value FROM version_data WHERE version_id = ?",
            [version_id]
        ).fetchall()
        for sheet_name, cell_ref, value, formula, number_format, cached_value in rows:
            self._conn.execute("""
                INSERT INTO version_data (version_id, sheet_name, cell_ref, value, formula, number_format, cached_value)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, [version_id_new, sheet_name, cell_ref, value, formula, number_format, cached_value])

        # Update branch head
        self._conn.execute("""
            INSERT INTO branches (branch_name, head_version, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT (branch_name) DO UPDATE SET head_version = ?
        """, [branch, version_id_new, datetime.now().isoformat(), version_id_new])

        return version

    def _load_version_as_model(self, version_id: str) -> Model:
        """Load a version's data as a Model object."""
        version = self.get_version(version_id)
        if version is None:
            raise ValueError(f"Version {version_id} not found")

        model = Model(file_path=version.file_path, file_hash=version.file_hash)

        # Load cell data
        rows = self._conn.execute(
            "SELECT sheet_name, cell_ref, value, formula, number_format, cached_value FROM version_data WHERE version_id = ?",
            [version_id]
        ).fetchall()

        sheets: dict[str, Sheet] = {}
        for sheet_name, cell_ref, value, formula, number_format, cached_value in rows:
            if sheet_name not in sheets:
                sheets[sheet_name] = Sheet(name=sheet_name)
            sheet = sheets[sheet_name]
            cached = _deserialize_value(cached_value)
            sheet.cells[cell_ref] = Cell(
                sheet=sheet_name,
                ref=cell_ref,
                value=_deserialize_value(value),
                formula=formula,
                number_format=number_format,
                cached_value=cached,
            )
            if formula:
                sheet.formula_cells += 1
                if cached is not None:
                    sheet.formulas_with_values += 1

        model.sheets = sheets
        model.formula_cells = sum(s.formula_cells for s in sheets.values())
        model.formula_cells_with_values = sum(s.formulas_with_values for s in sheets.values())
        return model

    def close(self):
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None


def _serialize_value(value: Any) -> str | None:
    """Serialize a cell value to string for storage."""
    if value is None:
        return None
    if isinstance(value, bool):
        return f"__bool__{value}"
    if isinstance(value, (int, float)):
        return str(value)
    return str(value)


def _deserialize_value(value: str | None) -> Any:
    """Deserialize a cell value from string."""
    if value is None:
        return None
    if value.startswith("__bool__"):
        return value == "__bool__True"
    try:
        if "." in value:
            return float(value)
        return int(value)
    except (ValueError, TypeError):
        return value


def default_db_path(file_path: str) -> str:
    """History database for one model file, stored next to it.

    One database PER FILE: a shared per-folder database mixed the histories (and the
    'main' branch head) of unrelated workbooks that happen to live in the same folder.
    """
    p = Path(file_path)
    return str(p.parent / f".{p.stem}.model-diff-versions.duckdb")


def save_version(file_path: str, message: str = "", author: str = "user",
                db_path: str | None = None, branch: str = "main") -> Version:
    """Convenience function to save a version."""
    if db_path is None:
        db_path = default_db_path(file_path)
    vh = VersionHistory(file_path=file_path, db_path=db_path)
    version = vh.save_version(file_path, message, author, branch)
    vh.close()
    return version


def list_versions(file_path: str, db_path: str | None = None, branch: str | None = None) -> list[Version]:
    """Convenience function to list versions."""
    if db_path is None:
        db_path = default_db_path(file_path)
    vh = VersionHistory(file_path=file_path, db_path=db_path)
    versions = vh.list_versions(branch)
    vh.close()
    return versions


def diff_versions(file_path: str, version_a: str, version_b: str,
                 db_path: str | None = None) -> DiffResult:
    """Convenience function to diff two versions."""
    if db_path is None:
        db_path = default_db_path(file_path)
    vh = VersionHistory(file_path=file_path, db_path=db_path)
    result = vh.diff_versions(version_a, version_b)
    vh.close()
    return result


def compare_versions(file_path: str, version_a: str, version_b: str, db_path: str | None = None):
    """Compare two saved versions and return the single result object (schema.DiffReport)."""
    from yoraito_model_diff.result import compare_models
    if db_path is None:
        db_path = default_db_path(file_path)
    vh = VersionHistory(file_path=file_path, db_path=db_path)
    try:
        info_a, info_b = vh.get_version(version_a), vh.get_version(version_b)
        model_a, model_b = vh._load_version_as_model(version_a), vh._load_version_as_model(version_b)
    finally:
        vh.close()
    label = lambda v, vid: f"{Path(v.file_path).name} @ {vid}" if v else vid  # noqa: E731
    return compare_models(model_a, model_b, name_a=label(info_a, version_a), name_b=label(info_b, version_b))
