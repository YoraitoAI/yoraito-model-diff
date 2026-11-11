"""Sanity checks (Phase 5): things in the result a reviewer should look at before trusting it.

Three checks, each reported once per sheet with a plain-language message:
* ``ref_lost``      — a formula in B contains ``#REF!``: it pointed at a line that no longer exists.
* ``ref_to_blank``  — a formula reads a cell inside a newly inserted row/column that is still empty,
                      so the model will show 0 (or an error) until that input is filled.
* ``value_unmoved`` — the formula changed but Excel's saved value did not: maybe cosmetic, maybe a
                      stale cache; worth a look either way.

Nothing here guesses values: every check is grounded in the parsed files and the alignment.
"""

from __future__ import annotations

from math import isclose

from yoraito_model_diff.diff import DiffResult
from yoraito_model_diff.formula import extract_references
from yoraito_model_diff.impact import _parse_bounds, _split_sheet
from yoraito_model_diff.parser import Model
from yoraito_model_diff.schema import Check

MAX_BLANK_CELLS = 64  # per reference: never enumerate huge areas just to call them blank


def _same_number(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) \
            and not isinstance(b, bool):
        return isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12)
    return False


def _alignment_for_b_sheet(diff: DiffResult, sheet_b: str):
    """The sheet alignment for a sheet named as in file B (``diff.alignments`` is keyed by A's name)."""
    old = sheet_b
    for o, n in diff.sheets_renamed:
        if n == sheet_b:
            old = o
            break
    return diff.alignments.get(old)


def _ref_lost(model_b: Model) -> list[tuple[str, str]]:
    """(sheet, first cell) of formulas that Excel has already reduced to ``#REF!``."""
    hits: list[tuple[str, str]] = []
    for name, sheet in model_b.sheets.items():
        for ref, cell in sheet.cells.items():
            if cell.formula and "#REF!" in cell.formula.upper():
                hits.append((name, ref))
    return hits


def _inserted_lines(axis) -> set[int]:
    """All lines that are new in B, including blank ones (a blank input row is exactly what we look for)."""
    out = set(axis.inserted_set)
    for start, count in axis.blank_inserted:
        out.update(range(start, start + count))
    return out


def _ref_to_blank(model_b: Model, diff: DiffResult) -> list[tuple[str, str, str]]:
    """(sheet, first cell, detail) of formulas that read empty cells on freshly inserted lines."""
    hits: list[tuple[str, str, str]] = []
    for name, sheet in model_b.sheets.items():
        align = _alignment_for_b_sheet(diff, name)
        if align is None:
            continue
        row_ins, col_ins = _inserted_lines(align.rows), _inserted_lines(align.cols)
        if not row_ins and not col_ins:
            continue
        for ref, cell in sheet.cells.items():
            if not cell.formula:
                continue
            row, col = cell.rc
            for operand in extract_references(cell.formula):
                target_sheet, address = _split_sheet(operand)
                if target_sheet is not None and target_sheet != name:
                    continue  # same-sheet reads only: cross-sheet line tracking is not worth the guessing
                bounds = _parse_bounds(address)
                if bounds is None:
                    continue
                col_lo, col_hi, row_lo, row_hi = bounds
                if col_hi - col_lo + 1 > MAX_BLANK_CELLS or row_hi - row_lo + 1 > MAX_BLANK_CELLS:
                    continue
                if not (set(range(row_lo, row_hi + 1)) & row_ins
                        or set(range(col_lo, col_hi + 1)) & col_ins):
                    continue
                missing = [
                    f"{_addr(c, r)}"
                    for r in range(row_lo, row_hi + 1)
                    for c in range(col_lo, col_hi + 1)
                    if (r in row_ins or c in col_ins) and _addr(c, r) not in sheet.cells
                ]
                if missing:
                    detail = missing[0] if len(missing) == 1 else f"{len(missing)} cells, first {missing[0]}"
                    hits.append((name, ref, detail))
    return hits


def _addr(col: int, row: int) -> str:
    from openpyxl.utils import get_column_letter
    return f"{get_column_letter(col)}{row}"


def _value_unmoved(diff: DiffResult) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    for c in diff.cell_changes:
        if c.change_type != "changed" or not (c.old_formula and c.new_formula):
            continue
        if c.old_cached is None or c.new_cached is None:
            continue
        if _same_number(c.old_cached, c.new_cached) or c.old_cached == c.new_cached:
            hits.append((c.sheet, c.cell_ref))
    return hits


def _grouped(hits: list[tuple[str, ...]]) -> dict[str, list[tuple[str, ...]]]:
    out: dict[str, list[tuple[str, ...]]] = {}
    for hit in hits:
        out.setdefault(hit[0], []).append(hit)
    return out


def run_checks(model_a: Model, model_b: Model, diff: DiffResult) -> list[Check]:
    """Every check the engine can make, or an empty list when the files are clean of them."""
    checks: list[Check] = []

    for sheet, hits in _grouped(_ref_lost(model_b)).items():
        first = hits[0][1]
        n = len(hits)
        checks.append(Check(
            code="ref_lost", severity="high", sheet=sheet, cell=first,
            message=f"{n} formula{'s' if n > 1 else ''} on sheet '{sheet}' contain #REF! — "
                    f"they pointed at a row or column that no longer exists (first: {first})."))

    for sheet, hits in _grouped(_ref_to_blank(model_b, diff)).items():
        first_cell, detail = hits[0][1], hits[0][2]
        n = len(hits)
        checks.append(Check(
            code="ref_to_blank", severity="medium", sheet=sheet, cell=first_cell,
            message=f"{n} formula{'s' if n > 1 else ''} on sheet '{sheet}' read empty cell(s) on a newly "
                    f"inserted row or column ({detail}); fill the input or the model will show 0."))

    for sheet, hits in _grouped(_value_unmoved(diff)).items():
        first = hits[0][1]
        n = len(hits)
        checks.append(Check(
            code="value_unmoved", severity="low", sheet=sheet, cell=first,
            message=f"{n} formula{'s' if n > 1 else ''} on sheet '{sheet}' changed but their saved value "
                    f"did not ({first} among them) — cosmetic edit, or the file was not recalculated "
                    "before saving."))

    return checks
