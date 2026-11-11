"""Cell-level diff engine: compare two parsed models and detect changes."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from yoraito_model_diff.parser import Model, Sheet, Cell, ref_to_row_col
from yoraito_model_diff.shifted import detect_shifts, ShiftResult, summarize_shifts


@dataclass
class CellChange:
    sheet: str
    cell_ref: str
    change_type: str  # "changed", "added", "removed", "format_changed"
    old_value: Any = None
    new_value: Any = None
    old_formula: str | None = None
    new_formula: str | None = None
    old_format: str | None = None
    new_format: str | None = None
    old_cached: Any = None  # value Excel last saved for the old formula cell (None: constant or never calculated)
    new_cached: Any = None


@dataclass
class ValueEffect:
    """A formula cell whose formula did not change but whose saved value did: it moved because
    something upstream changed."""
    sheet: str
    cell_ref: str
    formula: str
    old_value: Any = None
    new_value: Any = None


@dataclass
class DiffResult:
    file_a: str
    file_b: str
    hash_a: str
    hash_b: str
    sheets_added: list[str] = field(default_factory=list)
    sheets_removed: list[str] = field(default_factory=list)
    sheets_unchanged: list[str] = field(default_factory=list)
    sheets_renamed: list[tuple[str, str]] = field(default_factory=list)  # (old_name, new_name), matched heuristically by content
    cell_changes: list[CellChange] = field(default_factory=list)
    value_effects: list[ValueEffect] = field(default_factory=list)
    shifted: ShiftResult | None = None
    named_ranges_added: list[str] = field(default_factory=list)
    named_ranges_removed: list[str] = field(default_factory=list)
    named_ranges_changed: list[tuple[str, str, str]] = field(default_factory=list)  # (name, old_ref, new_ref)
    total_changes: int = 0
    cells_changed: int = 0
    cells_added: int = 0
    cells_removed: int = 0
    cells_format_changed: int = 0

    def summary(self) -> str:
        parts = []
        if self.sheets_added:
            parts.append(f"Sheets added: {', '.join(self.sheets_added)}")
        if self.sheets_removed:
            parts.append(f"Sheets removed: {', '.join(self.sheets_removed)}")
        if self.sheets_renamed:
            parts.append("Sheets renamed: " + ", ".join(f"{o} -> {n}" for o, n in self.sheets_renamed))
        parts.append(f"Cells changed: {self.cells_changed}")
        parts.append(f"Cells added: {self.cells_added}")
        parts.append(f"Cells removed: {self.cells_removed}")
        if self.cells_format_changed:
            parts.append(f"Format changed: {self.cells_format_changed}")
        return "\n".join(parts)


def _value_key(val: Any) -> tuple:
    """Comparable key for a value (1 == 1.0, but True != 1 and "1" != 1)."""
    if isinstance(val, str):
        return ("str", val)
    if isinstance(val, bool):
        return ("bool", val)
    if isinstance(val, (int, float)):
        return ("num", val)
    return ("other", str(val))


def _cell_value_key(cell: Cell | None) -> tuple:
    """Create a comparable key for a cell's value."""
    if cell is None:
        return (None,)
    return _value_key(cell.value)


def _saved_values_equal(a: Any, b: Any) -> bool:
    """Compare two saved results; tiny floating-point noise is not a change."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    return _value_key(a) == _value_key(b)


def _sheet_similarity(sheet_a: Sheet, sheet_b: Sheet) -> float:
    """Share of cells (relative to the larger sheet) with the same address and same content."""
    if not sheet_a.cells or not sheet_b.cells:
        return 0.0
    same = 0
    for ref, cell_a in sheet_a.cells.items():
        cell_b = sheet_b.cells.get(ref)
        if cell_b is not None and _cell_value_key(cell_a) == _cell_value_key(cell_b):
            same += 1
    return same / max(len(sheet_a.cells), len(sheet_b.cells))


def _match_renamed_sheets(model_a: Model, model_b: Model, removed: list[str], added: list[str],
                          threshold: float = 0.5) -> list[tuple[str, str]]:
    """Pair removed/added sheets whose contents are largely the same (a heuristic rename)."""
    candidates = []
    for name_a in removed:
        for name_b in added:
            score = _sheet_similarity(model_a.sheets[name_a], model_b.sheets[name_b])
            if score >= threshold:
                candidates.append((score, name_a, name_b))
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
    pairs, used_a, used_b = [], set(), set()
    for _, name_a, name_b in candidates:
        if name_a in used_a or name_b in used_b:
            continue
        pairs.append((name_a, name_b))
        used_a.add(name_a)
        used_b.add(name_b)
    return sorted(pairs)


def _diff_sheet(result: DiffResult, label: str, sheet_a: Sheet, sheet_b: Sheet) -> None:
    """Cell-level diff of one sheet pair; ``label`` is the sheet name reported on each change."""
    cells_a = set(sheet_a.cells.keys())
    cells_b = set(sheet_b.cells.keys())

    for ref in sorted(cells_a - cells_b):
        cell = sheet_a.cells[ref]
        result.cell_changes.append(CellChange(
            sheet=label,
            cell_ref=ref,
            change_type="removed",
            old_value=cell.value,
            old_formula=cell.formula,
            old_format=cell.number_format,
            old_cached=cell.cached_value,
        ))
        result.cells_removed += 1

    for ref in sorted(cells_b - cells_a):
        cell = sheet_b.cells[ref]
        result.cell_changes.append(CellChange(
            sheet=label,
            cell_ref=ref,
            change_type="added",
            new_value=cell.value,
            new_formula=cell.formula,
            new_format=cell.number_format,
            new_cached=cell.cached_value,
        ))
        result.cells_added += 1

    for ref in sorted(cells_a & cells_b):
        cell_a = sheet_a.cells[ref]
        cell_b = sheet_b.cells[ref]

        value_changed = _cell_value_key(cell_a) != _cell_value_key(cell_b)
        formula_changed = cell_a.formula != cell_b.formula
        format_changed = cell_a.number_format != cell_b.number_format

        if value_changed or formula_changed:
            result.cell_changes.append(CellChange(
                sheet=label,
                cell_ref=ref,
                change_type="changed",
                old_value=cell_a.value,
                new_value=cell_b.value,
                old_formula=cell_a.formula,
                new_formula=cell_b.formula,
                old_format=cell_a.number_format,
                new_format=cell_b.number_format,
                old_cached=cell_a.cached_value,
                new_cached=cell_b.cached_value,
            ))
            result.cells_changed += 1
        elif format_changed:
            result.cell_changes.append(CellChange(
                sheet=label,
                cell_ref=ref,
                change_type="format_changed",
                old_value=cell_a.value,
                new_value=cell_b.value,
                old_format=cell_a.number_format,
                new_format=cell_b.number_format,
                old_cached=cell_a.cached_value,
                new_cached=cell_b.cached_value,
            ))
            result.cells_format_changed += 1

        # Same formula, different saved value: it moved because something upstream changed.
        if (not value_changed and not formula_changed and cell_a.formula
                and cell_a.cached_value is not None and cell_b.cached_value is not None
                and not _saved_values_equal(cell_a.cached_value, cell_b.cached_value)):
            result.value_effects.append(ValueEffect(
                sheet=label, cell_ref=ref, formula=cell_b.formula,
                old_value=cell_a.cached_value, new_value=cell_b.cached_value))


def diff_models(model_a: Model, model_b: Model) -> DiffResult:
    """Compare two models and return a diff result."""
    result = DiffResult(
        file_a=model_a.file_path,
        file_b=model_b.file_path,
        hash_a=model_a.file_hash,
        hash_b=model_b.file_hash,
    )

    sheets_a = set(model_a.sheets.keys())
    sheets_b = set(model_b.sheets.keys())

    # Workbook order (not alphabetical): the order users see the tabs in.
    removed = [n for n in model_a.sheets if n not in sheets_b]
    added = [n for n in model_b.sheets if n not in sheets_a]
    result.sheets_unchanged = [n for n in model_b.sheets if n in sheets_a]
    result.sheets_renamed = _match_renamed_sheets(model_a, model_b, removed, added)
    renamed_old = {o for o, _ in result.sheets_renamed}
    renamed_new = {n for _, n in result.sheets_renamed}
    result.sheets_removed = [n for n in removed if n not in renamed_old]
    result.sheets_added = [n for n in added if n not in renamed_new]

    # Diff named ranges
    nr_a = set(model_a.named_ranges.keys())
    nr_b = set(model_b.named_ranges.keys())
    result.named_ranges_added = sorted(nr_b - nr_a)
    result.named_ranges_removed = sorted(nr_a - nr_b)
    for name in sorted(nr_a & nr_b):
        old_ref = model_a.named_ranges[name].ref
        new_ref = model_b.named_ranges[name].ref
        if old_ref != new_ref:
            result.named_ranges_changed.append((name, old_ref, new_ref))

    # Sheet pairs to compare cell by cell: same-name sheets, plus detected renames
    pairs = [(name, name, name) for name in result.sheets_unchanged]
    pairs += [(old, new, new) for old, new in result.sheets_renamed]

    # Detect shifted references (reported for information; cells are still compared by address)
    for old, new, _label in pairs:
        shift = detect_shifts(model_a.sheets[old], model_b.sheets[new])
        if shift.row_shifts or shift.col_shifts:
            result.shifted = shift  # first sheet with a shift wins
            break

    for old, new, label in pairs:
        _diff_sheet(result, label, model_a.sheets[old], model_b.sheets[new])

    # Deterministic order: sheet order, then row, then column (numeric, so B10 comes after B2).
    sheet_order = {name: i for i, name in enumerate(model_b.sheets)}
    result.value_effects.sort(key=lambda e: (sheet_order.get(e.sheet, len(sheet_order)), *ref_to_row_col(e.cell_ref)))
    result.cell_changes.sort(key=lambda c: (sheet_order.get(c.sheet, len(sheet_order)), *ref_to_row_col(c.cell_ref)))

    # A sheet that was added, removed or renamed is itself a change: never report "0 changes" for it.
    sheet_level_changes = len(result.sheets_added) + len(result.sheets_removed) + len(result.sheets_renamed)
    result.total_changes = (result.cells_changed + result.cells_added + result.cells_removed
                            + result.cells_format_changed + sheet_level_changes)
    return result


def diff_files(path_a: str, path_b: str) -> DiffResult:
    """Parse two files and return a diff result."""
    from yoraito_model_diff.parser import parse_file
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    return diff_models(model_a, model_b)
