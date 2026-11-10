"""Shifted reference detection: handle row/column insertions in diffs.

When a row or column is inserted in an Excel model, all subsequent cells shift.
A naive cell-by-cell diff would report hundreds of "changed" cells when in
reality only one row was inserted. This module detects such shifts and reports
them as structural changes instead of individual cell changes.

Approach: 2D diff using row/column alignment via Longest Common Subsequence (LCS).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from yoraito_model_diff.parser import Model, Sheet, Cell


@dataclass
class RowShift:
    """A detected row insertion or deletion."""
    sheet: str
    row_number: int  # 1-based row number where shift occurs
    shift_type: str  # "inserted" or "deleted"
    count: int = 1  # number of rows inserted/deleted
    affected_cells: int = 0  # number of cells affected


@dataclass
class ColShift:
    """A detected column insertion or deletion."""
    sheet: str
    col_letter: str  # column letter where shift occurs
    shift_type: str  # "inserted" or "deleted"
    count: int = 1
    affected_cells: int = 0


@dataclass
class ShiftResult:
    """Result of shift detection for a sheet."""
    row_shifts: list[RowShift] = field(default_factory=list)
    col_shifts: list[ColShift] = field(default_factory=list)
    row_mapping: dict[int, int] = field(default_factory=dict)  # old_row -> new_row
    col_mapping: dict[str, str] = field(default_factory=dict)  # old_col -> new_col


def _row_hash(sheet: Sheet, row_num: int) -> str:
    """Compute a hash for a row based on non-empty cell values."""
    import hashlib
    from openpyxl.utils import get_column_letter

    values = []
    for col in range(1, sheet.dimensions[1] + 1):
        ref = f"{get_column_letter(col)}{row_num}"
        cell = sheet.cells.get(ref)
        if cell and cell.value is not None:
            values.append(f"{col}:{cell.value}")
    return hashlib.md5("|".join(values).encode()).hexdigest() if values else ""


def _col_hash(sheet: Sheet, col_letter: str) -> str:
    """Compute a hash for a column based on non-empty cell values."""
    import hashlib

    values = []
    for row in range(1, sheet.dimensions[0] + 1):
        ref = f"{col_letter}{row}"
        cell = sheet.cells.get(ref)
        if cell and cell.value is not None:
            values.append(f"{row}:{cell.value}")
    return hashlib.md5("|".join(values).encode()).hexdigest() if values else ""


def detect_row_shifts(sheet_a: Sheet, sheet_b: Sheet) -> list[RowShift]:
    """Detect row insertions/deletions using LCS on row hashes."""
    max_rows = max(sheet_a.dimensions[0], sheet_b.dimensions[0])
    if max_rows == 0:
        return []

    # Compute row hashes for both sheets
    hashes_a = [_row_hash(sheet_a, r) for r in range(1, max_rows + 1)]
    hashes_b = [_row_hash(sheet_b, r) for r in range(1, max_rows + 1)]

    # Pad to same length
    while len(hashes_a) < max_rows:
        hashes_a.append("")
    while len(hashes_b) < max_rows:
        hashes_b.append("")

    # LCS to find aligned rows
    # dp[i][j] = length of LCS of hashes_a[:i] and hashes_b[:j]
    m, n = len(hashes_a), len(hashes_b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if hashes_a[i - 1] == hashes_b[j - 1] and hashes_a[i - 1] != "":
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    # Backtrack to find shifts
    shifts = []
    i, j = m, n
    # We'll collect inserted/deleted rows
    inserted_rows = []
    deleted_rows = []

    while i > 0 or j > 0:
        if i > 0 and j > 0 and hashes_a[i - 1] == hashes_b[j - 1] and hashes_a[i - 1] != "":
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or dp[i][j - 1] >= dp[i - 1][j]):
            # Row j-1 in B was inserted (not in A)
            inserted_rows.append(j)
            j -= 1
        else:
            # Row i-1 in A was deleted (not in B)
            deleted_rows.append(i)
            i -= 1

    # Group consecutive inserted/deleted rows
    def group_consecutive(rows, sheet, shift_type):
        if not rows:
            return []
        rows_sorted = sorted(rows)
        groups = []
        current = [rows_sorted[0]]
        for r in rows_sorted[1:]:
            if r == current[-1] + 1:
                current.append(r)
            else:
                groups.append(current)
                current = [r]
        groups.append(current)

        result = []
        for group in groups:
            # Count affected cells
            affected = 0
            for r in group:
                for col in range(1, sheet.dimensions[1] + 1):
                    from openpyxl.utils import get_column_letter
                    ref = f"{get_column_letter(col)}{r}"
                    if ref in sheet.cells:
                        affected += 1
            shift = RowShift(
                sheet=sheet.name,
                row_number=group[0],
                shift_type=shift_type,
                count=len(group),
                affected_cells=affected,
            )
            result.append(shift)
        return result

    shifts.extend(group_consecutive(inserted_rows, sheet_b, "inserted"))
    shifts.extend(group_consecutive(deleted_rows, sheet_a, "deleted"))

    return shifts


def detect_col_shifts(sheet_a: Sheet, sheet_b: Sheet) -> list[ColShift]:
    """Detect column insertions/deletions using LCS on column hashes."""
    from openpyxl.utils import get_column_letter, column_index_from_string

    max_cols = max(sheet_a.dimensions[1], sheet_b.dimensions[1])
    if max_cols == 0:
        return []

    col_letters_a = [get_column_letter(c) for c in range(1, max_cols + 1)]
    col_letters_b = [get_column_letter(c) for c in range(1, max_cols + 1)]

    hashes_a = [_col_hash(sheet_a, cl) for cl in col_letters_a]
    hashes_b = [_col_hash(sheet_b, cl) for cl in col_letters_b]

    # LCS
    m, n = len(hashes_a), len(hashes_b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if hashes_a[i - 1] == hashes_b[j - 1] and hashes_a[i - 1] != "":
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    inserted_cols = []
    deleted_cols = []
    i, j = m, n

    while i > 0 or j > 0:
        if i > 0 and j > 0 and hashes_a[i - 1] == hashes_b[j - 1] and hashes_a[i - 1] != "":
            i -= 1
            j -= 1
        elif j > 0 and (i == 0 or dp[i][j - 1] >= dp[i - 1][j]):
            inserted_cols.append(j)
            j -= 1
        else:
            deleted_cols.append(i)
            i -= 1

    def group_consecutive(cols, sheet, shift_type):
        if not cols:
            return []
        cols_sorted = sorted(cols)
        groups = []
        current = [cols_sorted[0]]
        for c in cols_sorted[1:]:
            if c == current[-1] + 1:
                current.append(c)
            else:
                groups.append(current)
                current = [c]
        groups.append(current)

        result = []
        for group in groups:
            affected = 0
            for c in group:
                cl = get_column_letter(c)
                for row in range(1, sheet.dimensions[0] + 1):
                    ref = f"{cl}{row}"
                    if ref in sheet.cells:
                        affected += 1
            shift = ColShift(
                sheet=sheet.name,
                col_letter=get_column_letter(group[0]),
                shift_type=shift_type,
                count=len(group),
                affected_cells=affected,
            )
            result.append(shift)
        return result

    shifts = []
    shifts.extend(group_consecutive(inserted_cols, sheet_b, "inserted"))
    shifts.extend(group_consecutive(deleted_cols, sheet_a, "deleted"))
    return shifts


def detect_shifts(sheet_a: Sheet, sheet_b: Sheet) -> ShiftResult:
    """Detect row and column shifts between two sheets."""
    result = ShiftResult()
    result.row_shifts = detect_row_shifts(sheet_a, sheet_b)
    result.col_shifts = detect_col_shifts(sheet_a, sheet_b)

    # Build row mapping (for non-shifted rows, identity mapping)
    max_rows = max(sheet_a.dimensions[0], sheet_b.dimensions[0])
    for r in range(1, max_rows + 1):
        result.row_mapping[r] = r

    # Adjust mapping for row shifts
    for shift in result.row_shifts:
        if shift.shift_type == "inserted":
            for r in range(shift.row_number, max_rows + 1):
                if r in result.row_mapping:
                    result.row_mapping[r] = result.row_mapping.get(r, r) + shift.count

    # Build col mapping
    max_cols = max(sheet_a.dimensions[1], sheet_b.dimensions[1])
    from openpyxl.utils import get_column_letter, column_index_from_string
    for c in range(1, max_cols + 1):
        cl = get_column_letter(c)
        result.col_mapping[cl] = cl

    for shift in result.col_shifts:
        if shift.shift_type == "inserted":
            shift_col_idx = column_index_from_string(shift.col_letter)
            for c in range(shift_col_idx, max_cols + 1):
                cl = get_column_letter(c)
                if cl in result.col_mapping:
                    new_idx = c + shift.count
                    if new_idx <= max_cols:
                        result.col_mapping[cl] = get_column_letter(new_idx)

    return result


def summarize_shifts(shift_result: ShiftResult) -> list[str]:
    """Generate human-readable summary of detected shifts."""
    summaries = []
    for rs in shift_result.row_shifts:
        summaries.append(f"Row {rs.shift_type}: {rs.count} row(s) at row {rs.row_number} ({rs.affected_cells} cells affected)")
    for cs in shift_result.col_shifts:
        summaries.append(f"Column {cs.shift_type}: {cs.count} column(s) at column {cs.col_letter} ({cs.affected_cells} cells affected)")
    if not summaries:
        summaries.append("No row or column shifts detected")
    return summaries
