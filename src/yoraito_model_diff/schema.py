"""The ONE result schema (``schema_version`` "1.0").

Every surface (web API, CLI, MCP, HTML/Markdown/PDF/JSON reports) renders from a ``DiffReport``.
It is built in exactly one place (``result.build_diff_report``). The JSON Schema is published at
``docs/result.schema.json`` (regenerate with ``python scripts/export_schema.py``).

Conventions
* Cells are addressed ``sheet`` + A1 ``cell`` and also carry numeric ``row``/``col`` (1-based);
  every list of cells is sorted by sheet order, then row, then column (never as text).
* ``old_value`` / ``new_value`` are what the cell *shows*: the constant, or for a formula cell the value
  Excel last saved for it (``null`` if the file was never calculated; see ``files.*.saved_values`` and
  ``warnings``). The formula itself is in ``old_formula`` / ``new_formula``.
"""

from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"

Scalar = Union[str, int, float, bool, None]
ChangeType = Literal["added", "removed", "changed", "format_changed"]
Severity = Literal["high", "medium", "low"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileInfo(_Model):
    name: str = Field(description="File name only (never a path).")
    sha256: str = Field(description="SHA-256 of the file bytes (or of the content for Google Sheets).")
    kind: Literal["xlsx", "csv", "gsheets"]
    sheets: int = Field(description="Number of sheets read.")
    cells: int = Field(description="Number of non-empty cells read.")
    formula_cells: int = Field(default=0, description="Number of formula cells.")
    formula_cells_with_values: int = Field(default=0, description="Formula cells that carry a value saved by Excel.")
    saved_values: Literal["not_needed", "complete", "partial", "missing"] = Field(
        default="not_needed",
        description="'missing': has formulas but was never calculated in Excel, so values cannot be compared.")


class Files(_Model):
    a: FileInfo = Field(description="The 'before' / approved version.")
    b: FileInfo = Field(description="The 'after' / new version.")


class RenamedSheet(_Model):
    old: str
    new: str


class SheetsSection(_Model):
    added: list[str] = []
    removed: list[str] = []
    renamed: list[RenamedSheet] = []
    unchanged: list[str] = []


class NamedRangeChange(_Model):
    name: str
    old_ref: str
    new_ref: str


class NamedRangesSection(_Model):
    added: list[str] = []
    removed: list[str] = []
    changed: list[NamedRangeChange] = []


class Change(_Model):
    id: str = Field(description="Stable within one result: c1, c2, ... in sorted order.")
    sheet: str
    cell: str = Field(description="A1 address.")
    row: int
    col: int
    type: ChangeType
    old_value: Scalar = None
    new_value: Scalar = None
    old_formula: Optional[str] = None
    new_formula: Optional[str] = None
    old_format: Optional[str] = None
    new_format: Optional[str] = None
    old_cell: Optional[str] = Field(default=None, description="Address in A, when the cell moved (rows/columns inserted).")


class ValueEffect(_Model):
    """A formula cell whose formula did not change but whose saved value did: it moved because
    something upstream changed."""
    sheet: str
    cell: str
    row: int
    col: int
    formula: str
    old_value: Scalar = None
    new_value: Scalar = None


class PreviewCell(_Model):
    cell: str
    value: Scalar = None
    formula: Optional[str] = None


class StructuralChange(_Model):
    """Rows or columns inserted, deleted or moved: reported once, not as a change per cell."""
    kind: Literal["row_inserted", "row_deleted", "row_moved", "column_inserted", "column_deleted", "column_moved"]
    sheet: str
    index: str = Field(description="Row number / column letter: in B for inserted and moved, in A for deleted.")
    from_index: Optional[str] = Field(default=None, description="Moved only: where it was in A.")
    count: int = 1
    affected_cells: int = Field(default=0, description="Non-empty cells in the affected rows/columns.")
    blank: bool = Field(default=False, description="True when the rows/columns held no cells.")
    range: Optional[str] = Field(default=None, description="Bounding A1 range of the affected cells.")
    preview: list[PreviewCell] = Field(default=[], description="The first few cells, so a reviewer sees what it was.")


class Impact(_Model):
    sheet: str
    cell: str
    direct_dependents: list[str] = []
    all_dependents: list[str] = []
    impact_count: int = 0
    is_high_impact: bool = False
    impact_chain: list[list[str]] = []


class Check(_Model):
    code: str
    severity: Severity
    message: str
    sheet: Optional[str] = None
    cell: Optional[str] = None


class Summary(_Model):
    total_changes: int = 0
    cells_changed: int = 0
    cells_added: int = 0
    cells_removed: int = 0
    cells_format_changed: int = 0
    value_effects: int = Field(default=0, description="Formula cells whose value moved without their formula changing.")
    sheets_added: int = 0
    sheets_removed: int = 0
    sheets_renamed: int = 0


class DiffReport(_Model):
    schema_version: Literal["1.0"] = SCHEMA_VERSION  # type: ignore[assignment]
    engine_version: str
    files: Files
    summary: Summary
    sheets: SheetsSection
    named_ranges: NamedRangesSection
    changes: list[Change] = []
    structure: list[StructuralChange] = []
    value_effects: list[ValueEffect] = []
    impact: list[Impact] = []
    checks: list[Check] = []
    warnings: list[str] = Field(default=[], description="Plain-language notices about the data or the result.")
