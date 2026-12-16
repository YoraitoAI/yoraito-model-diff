"""Row and column labels for a cell, so a change reads "Revenue, Q2" and not only "P&L!C2".

A person, or an AI client reading the result, cannot tell what C2 means without the sheet open: in a budget it
may be a quarter, a year or a month. Each change therefore carries the text that labels its row (the first text
cell to its left) and its column (the sheet's detected header row, else the nearest text cell above it).

Labels are read, never guessed: a cell with no text to its left or above has no label. Formula cells never count
as labels, because their text is computed and can change with the data.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from yoraito_model_diff.headers import sheet_header
from yoraito_model_diff.parser import Sheet

MAX_LABEL = 60
_SPACE = re.compile(r"\s+")


def _grid(sheet: Sheet) -> dict[tuple[int, int], Any]:
    """{(row, col): value} for the constant cells of the sheet, built once per sheet."""
    cached = getattr(sheet, "_label_grid", None)
    if cached is None:
        cached = {cell.rc: cell.value for cell in sheet.cells.values() if not cell.formula}
        sheet._label_grid = cached  # noqa: SLF001 - a per-sheet cache, like ``Sheet.header``
    return cached


def _text(value: Any) -> str | None:
    if isinstance(value, str):
        text = _SPACE.sub(" ", value).strip().rstrip(":").strip()
        return text[:MAX_LABEL] if text else None
    return None


def _heading(value: Any) -> str | None:
    """A column heading may also be a period: a date, or a year such as 2026."""
    text = _text(value)
    if text:
        return text
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value).is_integer() \
            and 1900 <= value <= 2100:
        return str(int(value))
    return None


def row_label(sheet: Sheet, row: int, col: int) -> str | None:
    """The first text cell to the left of (row, col) on the same row."""
    grid = _grid(sheet)
    for c in range(1, col):
        text = _text(grid.get((row, c)))
        if text:
            return text
    return None


def col_label(sheet: Sheet, row: int, col: int) -> str | None:
    """The heading of the column: the detected header row when it is above the cell, else the nearest text above."""
    grid = _grid(sheet)
    header = sheet_header(sheet)
    if header is not None and header.row < row:
        heading = _heading(grid.get((header.row, col)))
        if heading:
            return heading
    for r in range(row - 1, 0, -1):
        text = _text(grid.get((r, col)))
        if text:
            return text
    # No text above: a period (date or year) in the top row still names the column. Numbers lower down are data.
    return _heading(grid.get((1, col))) if row > 1 else None


def labels(sheet: Sheet | None, row: int, col: int) -> tuple[str | None, str | None]:
    if sheet is None or row <= 0 or col <= 0:
        return None, None
    return row_label(sheet, row, col), col_label(sheet, row, col)


def address_labels(model, addresses) -> dict[str, str]:
    """{'P&L!C2': 'Revenue, Q2'} for 'Sheet!A1' addresses in ``model``; addresses with no label are left out."""
    from yoraito_model_diff.parser import ref_to_row_col

    out: dict[str, str] = {}
    for address in addresses:
        if address in out or "!" not in address:
            continue
        sheet_name, ref = address.rsplit("!", 1)
        row, col = ref_to_row_col(ref.replace("$", ""))
        found = [x for x in labels(model.sheets.get(sheet_name.strip("'")), row, col) if x]
        if found:
            out[address] = ", ".join(found)
    return out
