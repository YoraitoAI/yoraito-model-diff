"""Cell-level diff engine: compare two parsed models and detect changes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from yoraito_model_diff.parser import Model, Sheet, Cell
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


@dataclass
class DiffResult:
    file_a: str
    file_b: str
    hash_a: str
    hash_b: str
    sheets_added: list[str] = field(default_factory=list)
    sheets_removed: list[str] = field(default_factory=list)
    sheets_unchanged: list[str] = field(default_factory=list)
    cell_changes: list[CellChange] = field(default_factory=list)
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
        parts.append(f"Cells changed: {self.cells_changed}")
        parts.append(f"Cells added: {self.cells_added}")
        parts.append(f"Cells removed: {self.cells_removed}")
        if self.cells_format_changed:
            parts.append(f"Format changed: {self.cells_format_changed}")
        return "\n".join(parts)


def _cell_value_key(cell: Cell | None) -> tuple:
    """Create a comparable key for a cell's value."""
    if cell is None:
        return (None,)
    val = cell.value
    if isinstance(val, str):
        return ("str", val)
    if isinstance(val, bool):
        return ("bool", val)
    if isinstance(val, (int, float)):
        return ("num", val)
    return ("other", str(val))


def detect_shifted_references(sheet_a: Sheet, sheet_b: Sheet) -> dict[str, tuple[int, int]]:
    """Detect if cells shifted due to row/column insertion.

    Returns a dict mapping cell_ref in sheet_a -> (row_offset, col_offset) in sheet_b
    for cells that appear to have shifted.

    Uses a simple heuristic: if a cell value in sheet_a matches a cell value in
    sheet_b at a shifted position, and the original position is empty in sheet_b,
    it's likely a shift.
    """
    shifts: dict[str, tuple[int, int]] = {}
    from openpyxl.utils import get_column_letter, column_index_from_string

    # Try to detect row shifts (inserted rows)
    # Check if cells match at row+1, row+2, etc.
    for max_offset in range(1, 6):
        match_count = 0
        total = 0
        for ref_a, cell_a in sheet_a.cells.items():
            if cell_a.value is None:
                continue
            # Parse ref
            col_str = "".join(c for c in ref_a if c.isalpha())
            row_num = int("".join(c for c in ref_a if c.isdigit()))
            new_row = row_num + max_offset
            new_ref = f"{col_str}{new_row}"
            if new_ref in sheet_b.cells and sheet_b.cells[new_ref].value == cell_a.value:
                if ref_a not in sheet_b.cells or sheet_b.cells[ref_a].value != cell_a.value:
                    match_count += 1
            total += 1
        if total > 0 and match_count / total > 0.5:
            # Likely a row shift of max_offset
            for ref_a, cell_a in sheet_a.cells.items():
                if cell_a.value is None:
                    continue
                col_str = "".join(c for c in ref_a if c.isalpha())
                row_num = int("".join(c for c in ref_a if c.isdigit()))
                new_ref = f"{col_str}{row_num + max_offset}"
                if new_ref in sheet_b.cells and sheet_b.cells[new_ref].value == cell_a.value:
                    if ref_a not in sheet_b.cells or sheet_b.cells.get(ref_a, Cell("", "")).value != cell_a.value:
                        shifts[ref_a] = (max_offset, 0)
            break

    # Try to detect column shifts (inserted columns)
    for max_offset in range(1, 6):
        match_count = 0
        total = 0
        for ref_a, cell_a in sheet_a.cells.items():
            if cell_a.value is None:
                continue
            col_str = "".join(c for c in ref_a if c.isalpha())
            row_num = int("".join(c for c in ref_a if c.isdigit()))
            try:
                col_idx = column_index_from_string(col_str)
            except ValueError:
                continue
            new_col_idx = col_idx + max_offset
            new_col_str = get_column_letter(new_col_idx)
            new_ref = f"{new_col_str}{row_num}"
            if new_ref in sheet_b.cells and sheet_b.cells[new_ref].value == cell_a.value:
                if ref_a not in sheet_b.cells or sheet_b.cells.get(ref_a, Cell("", "")).value != cell_a.value:
                    match_count += 1
            total += 1
        if total > 0 and match_count / total > 0.5:
            for ref_a, cell_a in sheet_a.cells.items():
                if cell_a.value is None:
                    continue
                col_str = "".join(c for c in ref_a if c.isalpha())
                row_num = int("".join(c for c in ref_a if c.isdigit()))
                try:
                    col_idx = column_index_from_string(col_str)
                except ValueError:
                    continue
                new_col_str = get_column_letter(col_idx + max_offset)
                new_ref = f"{new_col_str}{row_num}"
                if new_ref in sheet_b.cells and sheet_b.cells[new_ref].value == cell_a.value:
                    if ref_a not in sheet_b.cells or sheet_b.cells.get(ref_a, Cell("", "")).value != cell_a.value:
                        shifts[ref_a] = (0, max_offset)
            break

    return shifts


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

    result.sheets_added = sorted(sheets_b - sheets_a)
    result.sheets_removed = sorted(sheets_a - sheets_b)
    result.sheets_unchanged = sorted(sheets_a & sheets_b)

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

    # Detect shifted references for common sheets
    shift_results = {}
    for sheet_name in result.sheets_unchanged:
        sheet_a = model_a.sheets[sheet_name]
        sheet_b = model_b.sheets[sheet_name]
        shift = detect_shifts(sheet_a, sheet_b)
        if shift.row_shifts or shift.col_shifts:
            shift_results[sheet_name] = shift

    if shift_results:
        # Use the first sheet's shift result (or combine)
        result.shifted = list(shift_results.values())[0]

    # Diff cells in common sheets
    for sheet_name in result.sheets_unchanged:
        sheet_a = model_a.sheets[sheet_name]
        sheet_b = model_b.sheets[sheet_name]

        cells_a = set(sheet_a.cells.keys())
        cells_b = set(sheet_b.cells.keys())

        # Removed cells
        for ref in sorted(cells_a - cells_b):
            cell = sheet_a.cells[ref]
            result.cell_changes.append(CellChange(
                sheet=sheet_name,
                cell_ref=ref,
                change_type="removed",
                old_value=cell.value,
                old_formula=cell.formula,
                old_format=cell.number_format,
            ))
            result.cells_removed += 1

        # Added cells
        for ref in sorted(cells_b - cells_a):
            cell = sheet_b.cells[ref]
            result.cell_changes.append(CellChange(
                sheet=sheet_name,
                cell_ref=ref,
                change_type="added",
                new_value=cell.value,
                new_formula=cell.formula,
                new_format=cell.number_format,
            ))
            result.cells_added += 1

        # Changed cells
        for ref in sorted(cells_a & cells_b):
            cell_a = sheet_a.cells[ref]
            cell_b = sheet_b.cells[ref]

            value_changed = _cell_value_key(cell_a) != _cell_value_key(cell_b)
            formula_changed = cell_a.formula != cell_b.formula
            format_changed = cell_a.number_format != cell_b.number_format

            if value_changed or formula_changed:
                result.cell_changes.append(CellChange(
                    sheet=sheet_name,
                    cell_ref=ref,
                    change_type="changed",
                    old_value=cell_a.value,
                    new_value=cell_b.value,
                    old_formula=cell_a.formula,
                    new_formula=cell_b.formula,
                    old_format=cell_a.number_format,
                    new_format=cell_b.number_format,
                ))
                result.cells_changed += 1
            elif format_changed:
                result.cell_changes.append(CellChange(
                    sheet=sheet_name,
                    cell_ref=ref,
                    change_type="format_changed",
                    old_value=cell_a.value,
                    new_value=cell_b.value,
                    old_format=cell_a.number_format,
                    new_format=cell_b.number_format,
                ))
                result.cells_format_changed += 1

    result.total_changes = result.cells_changed + result.cells_added + result.cells_removed + result.cells_format_changed
    return result


def diff_files(path_a: str, path_b: str) -> DiffResult:
    """Parse two files and return a diff result."""
    from yoraito_model_diff.parser import parse_file
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    return diff_models(model_a, model_b)
