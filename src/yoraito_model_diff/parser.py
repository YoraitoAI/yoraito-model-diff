"""Excel/CSV parser: normalize workbook files into a comparable model."""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import openpyxl
from defusedxml.common import DefusedXmlException
from openpyxl.utils import get_column_letter

from yoraito_model_diff.errors import (
    CorruptWorkbook,
    InputFileNotFound,
    ModelDiffError,
    UnsupportedFile,
)
from yoraito_model_diff.headers import MAX_SCAN_ROWS
from yoraito_model_diff.limits import CellCounter, Deadline, Limits, preflight_file
from yoraito_model_diff.log import get_logger

log = get_logger("parser")

_REF_RE = re.compile(r"^([A-Za-z]{1,3})(\d+)$")


def col_to_index(letters: str) -> int:
    """'A' -> 1, 'AA' -> 27."""
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def ref_to_row_col(ref: str) -> tuple[int, int]:
    """'B12' -> (12, 2). Sort key for cells: row first, then column (never text order)."""
    m = _REF_RE.match(ref)
    if not m:
        return (0, 0)
    return (int(m.group(2)), col_to_index(m.group(1)))
CHECK_EVERY_CELLS = 2000  # how often the reading loops look at the clock


@dataclass
class Cell:
    sheet: str
    ref: str
    value: Any
    formula: str | None = None
    number_format: str | None = None
    cached_value: Any = None  # the value Excel last saved for a formula cell (None if never calculated)
    row: int = 0  # 1-based; 0 = not recorded (see ``rc``)
    col: int = 0

    @property
    def rc(self) -> tuple[int, int]:
        """(row, column), numeric. Falls back to parsing ``ref`` for cells built without them."""
        return (self.row, self.col) if self.row else ref_to_row_col(self.ref)


@dataclass
class NamedRange:
    name: str
    ref: str  # resolved cell reference (e.g., "Sheet1!A1" or "Sheet1!A1:B10")
    scope: str = "workbook"  # "workbook" or sheet name
    value: Any = None  # resolved value if single cell


@dataclass
class Sheet:
    name: str
    cells: dict[str, Cell] = field(default_factory=dict)
    dimensions: tuple[int, int] = (0, 0)
    hidden: bool = False
    formula_cells: int = 0
    formulas_with_values: int = 0  # formula cells that carry a saved value
    # Formatting of the first rows, for header detection: {row: (any cell bold, any cell filled)}.
    row_style: dict[int, tuple[bool, bool]] = field(default_factory=dict, repr=False, compare=False)
    header: Any = field(default=None, init=False, repr=False, compare=False)  # headers.HeaderInfo | None
    header_done: bool = field(default=False, init=False, repr=False, compare=False)


@dataclass
class Model:
    file_path: str
    file_hash: str
    sheets: dict[str, Sheet] = field(default_factory=dict)
    named_ranges: dict[str, NamedRange] = field(default_factory=dict)
    formula_cells: int = 0
    formula_cells_with_values: int = 0

    @property
    def saved_values_status(self) -> str:
        """'not_needed' (no formulas), 'complete', 'partial' or 'missing' (never calculated in Excel)."""
        if self.formula_cells == 0:
            return "not_needed"
        if self.formula_cells_with_values == 0:
            return "missing"
        return "complete" if self.formula_cells_with_values >= self.formula_cells else "partial"


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _caused_by_forbidden_xml(error: BaseException) -> bool:
    """True if defusedxml refused the file. openpyxl re-wraps it in a plain ValueError, so walk the chain."""
    seen = 0
    while error is not None and seen < 10:
        if isinstance(error, DefusedXmlException):
            return True
        error = error.__cause__ or error.__context__
        seen += 1
    return False


@lru_cache(maxsize=None)
def _col_letter(index: int) -> str:
    return get_column_letter(index)


def _formula_text(value: Any) -> str:
    """Formula text with a leading '=' (openpyxl returns objects for array / data-table formulas)."""
    text = value if isinstance(value, str) else (getattr(value, "text", None) or str(value))
    # Some generators write the "=" inside the formula element, which then reads back as "==B1+B2": show one.
    return "=" + text.lstrip("=")


def _read_names(wb, model: Model) -> None:
    """Defined names: workbook scope here, sheet scope per sheet in ``_read_sheet``."""
    for name, defined_name in wb.defined_names.items():
        try:
            ref = defined_name.attr_text.replace("$", "")
            scope = "workbook"
            local_id = getattr(defined_name, "localSheetId", None)
            if local_id is not None and local_id < len(wb.sheetnames):
                scope = wb.sheetnames[local_id]
            model.named_ranges[name] = NamedRange(name=name, ref=ref, scope=scope)
        except Exception:
            pass  # unresolvable names (e.g. #REF!) are skipped


def _note_row_style(sheet: Sheet, cell) -> None:
    """Remember whether any cell of one of the first rows is bold or filled (a header-detection signal)."""
    try:
        bold = bool(cell.font and cell.font.bold)
        color = cell.fill.fgColor.rgb if cell.fill and cell.fill.fgColor is not None else None
        filled = isinstance(color, str) and color not in ("00000000", "FFFFFFFF")
    except Exception:  # an empty/placeholder cell, or a theme colour: no signal
        return
    if bold or filled:
        old_bold, old_fill = sheet.row_style.get(cell.row, (False, False))
        sheet.row_style[cell.row] = (old_bold or bold, old_fill or filled)


def _read_sheet(ws, model: Model, counter: CellCounter, deadline: Deadline) -> Sheet:
    """Stream one worksheet (formulas as written) into a Sheet."""
    sheet = Sheet(name=ws.title, hidden=ws.sheet_state != "visible")
    max_row = max_col = 0
    # Read-only mode trusts the sheet's declared <dimension>; a wrong one (some tools write it badly)
    # would silently drop cells. Ask openpyxl to scan the real extent instead.
    ws.reset_dimensions()
    for row in ws.iter_rows():
        for cell in row:
            value = cell.value
            row_no = getattr(cell, "row", None)  # read-only mode yields row-less EmptyCell placeholders
            if row_no is not None and row_no <= MAX_SCAN_ROWS:
                _note_row_style(sheet, cell)
            if value is None or (value == "" and cell.data_type != "f"):
                # An empty-string constant shows as a blank cell, exactly like a missing cell. Some exporters
                # write "" into every blank cell; without this, "" vs nothing is reported as a change.
                continue
            counter.add()
            if counter.count % CHECK_EVERY_CELLS == 0:
                deadline.check()
            ref = f"{_col_letter(cell.column)}{cell.row}"
            formula = None
            if cell.data_type == "f":
                formula = _formula_text(value)
                value = formula
                sheet.formula_cells += 1
            sheet.cells[ref] = Cell(
                sheet=ws.title,
                ref=ref,
                value=value,
                formula=formula,
                number_format=cell.number_format if cell.number_format != "General" else None,
                row=cell.row,
                col=cell.column,
            )
            max_row = max(max_row, cell.row)
            max_col = max(max_col, cell.column)
    sheet.dimensions = (max_row, max_col)

    # Sheet-scoped defined names. Stored as "Sheet!Name" so they cannot collide with workbook names.
    for local_name, local_dn in ws.defined_names.items():
        try:
            model.named_ranges[f"{ws.title}!{local_name}"] = NamedRange(
                name=local_name, ref=local_dn.attr_text.replace("$", ""), scope=ws.title)
        except Exception:
            pass
    return sheet


def _read_saved_values(ws, sheet: Sheet, model: Model, deadline: Deadline) -> None:
    """Second pass (data_only=True): attach Excel's saved result to every formula cell."""
    seen = 0
    ws.reset_dimensions()
    for row in ws.iter_rows():
        for cell in row:
            value = cell.value
            if value is None:
                continue
            seen += 1
            if seen % CHECK_EVERY_CELLS == 0:
                deadline.check()
            target = sheet.cells.get(f"{_col_letter(cell.column)}{cell.row}")
            if target is not None and target.formula:
                target.cached_value = value
                sheet.formulas_with_values += 1
                model.formula_cells_with_values += 1


def parse_excel(path: Path, limits: Limits | None = None) -> Model:
    """Parse an Excel file (.xlsx) into a Model.

    Streams the workbook twice in read-only mode: once for what is written in each cell
    (constants and formulas) and, only if there are formulas, once for the values Excel last
    saved for them. Files that were never calculated in Excel have no saved values; the model
    records that (``saved_values_status``) instead of guessing.

    Enforces the shared resource limits (see ``limits.py``): zip/dimension pre-flight, a cell
    cap and a wall-clock deadline that is now checked while streaming. Raises ``ModelDiffError``
    subclasses with user-safe messages; technical detail goes to the log.
    """
    limits = limits or Limits.from_env()
    preflight_file(path, limits)
    deadline = Deadline(limits.parse_timeout_s)
    counter = CellCounter(limits.max_cells)
    model = Model(file_path=str(path), file_hash=_file_hash(path))

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
        try:
            _read_names(wb, model)
            for ws in wb.worksheets:
                model.sheets[ws.title] = _read_sheet(ws, model, counter, deadline)
                deadline.check()  # also bounds a workbook made of many tiny sheets
        finally:
            wb.close()
        model.formula_cells = sum(sheet.formula_cells for sheet in model.sheets.values())

        if model.formula_cells:
            wb_values = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                for ws in wb_values.worksheets:
                    sheet = model.sheets.get(ws.title)
                    if sheet is not None and sheet.formula_cells:
                        _read_saved_values(ws, sheet, model, deadline)
            finally:
                wb_values.close()
    except ModelDiffError:
        raise
    except Exception as e:
        if _caused_by_forbidden_xml(e):
            log.warning("workbook_forbidden_xml", exc_info=True)
            raise CorruptWorkbook("The workbook contains XML constructs that are not allowed and was refused.")
        log.warning("workbook_load_failed", exc_info=True)
        raise CorruptWorkbook("The workbook could not be read. The file may be damaged or not a real .xlsx.")
    return model


def parse_csv(path: Path, limits: Limits | None = None) -> Model:
    """Parse a CSV file into a Model (single sheet). Same limits as ``parse_excel``."""
    limits = limits or Limits.from_env()
    preflight_file(path, limits)
    deadline = Deadline(limits.parse_timeout_s)
    counter = CellCounter(limits.max_cells)
    model = Model(file_path=str(path), file_hash=_file_hash(path))
    sheet = Sheet(name="Sheet1")

    try:
        with open(path, "r", newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            row_num = 0
            max_col = 0
            for row in reader:
                row_num += 1
                for col_idx, value in enumerate(row, 1):
                    if value == "":
                        continue
                    counter.add()
                    if counter.count % CHECK_EVERY_CELLS == 0:
                        deadline.check()
                    from openpyxl.utils import get_column_letter
                    ref = f"{get_column_letter(col_idx)}{row_num}"
                    sheet.cells[ref] = Cell(
                        sheet="Sheet1",
                        ref=ref,
                        value=value,
                        row=row_num,
                        col=col_idx,
                    )
                    max_col = max(max_col, col_idx)

            sheet.dimensions = (row_num, max_col)
    except (UnicodeDecodeError, csv.Error):
        log.warning("csv_unreadable", exc_info=True)
        raise CorruptWorkbook("The CSV file could not be read. Save it as UTF-8 text and try again.")

    model.sheets["Sheet1"] = sheet
    return model


def parse_file(path: Path) -> Model:
    """Parse a file based on its extension."""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".xls":
        raise UnsupportedFile(
            "Legacy .xls files are not supported. Open the file in Excel and use "
            "Save As -> Excel Workbook (.xlsx), then compare the .xlsx."
        )
    if suffix not in (".xlsx", ".csv"):
        raise UnsupportedFile(f"Unsupported file format: {suffix or '(no extension)'}. Use .xlsx or .csv.")
    if not path.is_file():
        raise InputFileNotFound("The file was not found.")
    return parse_excel(path) if suffix == ".xlsx" else parse_csv(path)


def parse_files(path_a: Path, path_b: Path) -> tuple[Model, Model]:
    """Parse two files and return their models."""
    return parse_file(path_a), parse_file(path_b)
