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

SCALAR = Union[str, int, float, bool, None]
ChangeType = Literal["added", "removed", "changed", "format_changed"]
Reason = Literal[
    "value_changed",     # same formula, different constant or saved value
    "formula_changed",   # different formula (saved value same or missing)
    "formula_and_value", # different formula and different saved value
    "format_only",       # only the number format changed
    "cell_added",
    "cell_removed",
]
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


class SheetHeader(_Model):
    sheet: str
    row_a: Optional[int] = Field(default=None, description="Header row detected in the 'before' sheet (1-based); "
                                 "null when none was found with confidence.")
    row_b: Optional[int] = Field(default=None, description="Header row detected in the 'after' sheet.")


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
    reason: Reason = Field(description="Why the cell is in the result, in one word.")
    severity: Severity = Field(default="low", description="high: 10+ cells depend on it; medium: some do; low: none.")
    impact_count: int = Field(default=0, description="Cells downstream that read this one (file B).")
    old_value: SCALAR = None
    new_value: SCALAR = None
    old_formula: Optional[str] = None
    new_formula: Optional[str] = None
    old_format: Optional[str] = None
    new_format: Optional[str] = None
    old_cell: Optional[str] = Field(default=None, description="Address in A, when the cell moved (rows/columns inserted).")
    row_label: Optional[str] = Field(default=None, description="Text labelling the cell's row: the first text cell to its left (e.g. 'Revenue').")
    col_label: Optional[str] = Field(default=None, description="Text labelling the cell's column: the header row, else the nearest text above (e.g. 'Q2').")


class ValueEffect(_Model):
    """A formula cell whose formula did not change but whose saved value did: it moved because
    something upstream changed."""
    sheet: str
    cell: str
    row: int
    col: int
    formula: str
    old_value: SCALAR = None
    new_value: SCALAR = None
    row_label: Optional[str] = Field(default=None, description="Text labelling the cell's row: the first text cell to its left (e.g. 'Revenue').")
    col_label: Optional[str] = Field(default=None, description="Text labelling the cell's column: the header row, else the nearest text above (e.g. 'Q2').")


class PreviewCell(_Model):
    cell: str
    value: SCALAR = None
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
    severity: Severity = Field(default="low", description="high: 10+ cells affected; medium: some; low: blank lines.")
    preview: list[PreviewCell] = Field(default=[], description="The first few cells, so a reviewer sees what it was.")


class ChangeGroup(_Model):
    """Changes that belong together for review: one row with several edits, or one structural event."""
    id: str = Field(description="Stable within one result: g1, g2, ...")
    kind: Literal["row", "single", "event", "sheet"]
    sheet: str
    label: str = Field(description="What the group is, in one line ('Row 5', 'B7', 'Rows 10-12 inserted', "
                                   "\"Sheet 'Scenarios' added\").")
    index: Optional[str] = Field(default=None, description="Row number / column letter when kind is row.")
    change_ids: list[str] = Field(default=[], description="Change ids in this group (empty for an event group).")
    event: Optional[int] = Field(default=None, description="0-based position in 'structure' for an event group.")
    sheet_change: Optional[Literal["added", "removed", "renamed"]] = Field(
        default=None, description="Set for a sheet group: what happened to the whole sheet.")
    cells: int = Field(default=0, description="Sheet group: non-empty cells in the sheet that was added or removed.")
    preview: list[PreviewCell] = Field(
        default=[], description="Sheet group: the first cells of an added or removed sheet, so the reviewer sees "
                                "what is in it and not only its name.")
    severity: Severity = "low"


class Impact(_Model):
    sheet: str
    cell: str
    direct_dependents: list[str] = []
    all_dependents: list[str] = []
    impact_count: int = 0
    is_high_impact: bool = False
    impact_chain: list[list[str]] = []
    labels: dict[str, str] = Field(default={}, description="Row and column labels of the cell and its dependents, "
                                   "by 'Sheet!A1' address (e.g. 'Revenue, Q2'); cells with no text label are left out.")


class Check(_Model):
    code: str
    severity: Severity
    message: str
    sheet: Optional[str] = None
    cell: Optional[str] = None


class Decision(_Model):
    """One reviewer call on one change or group (``target`` = its id)."""
    target: str
    choice: Literal["approved", "rejected", "needs_info", "skipped"]
    comment: str = ""
    reviewer: str = "user"
    at: str = Field(description="ISO-8601 local time of the decision.")


class Review(_Model):
    """Review state of this exact result; decisions live in the review store and are merged in."""
    review_id: str
    status: Literal["open", "reviewed", "signed_off"] = "open"
    decisions: list[Decision] = []
    signed_by: Optional[str] = None
    signature: Optional[str] = Field(default=None, description="HMAC-SHA256 over the signed payload (tamper evidence).")
    signed_at: Optional[str] = None


class Summary(_Model):
    total_changes: int = 0
    cells_changed: int = 0
    cells_added: int = 0
    cells_removed: int = 0
    cells_format_changed: int = 0
    value_effects: int = Field(default=0, description="Formula cells whose value moved without their formula changing.")
    high_impact: int = Field(default=0, description="Changes that 10+ downstream cells depend on.")
    checks_failed: int = Field(default=0, description="Sanity checks that raised something to review.")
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
    groups: list[ChangeGroup] = Field(default=[], description="Changes grouped for review, ranked by severity.")
    value_effects: list[ValueEffect] = []
    impact: list[Impact] = []
    checks: list[Check] = []
    headers: list[SheetHeader] = Field(
        default=[], description="Header row detected per compared sheet; columns are matched by these headers "
                                "(forgiving of case, spacing and punctuation). Only sheets with a detected header.")
    review: Optional[Review] = Field(default=None, description="Present when the result is under review or signed off.")
    warnings: list[str] = Field(default=[], description="Plain-language notices about the data or the result.")
