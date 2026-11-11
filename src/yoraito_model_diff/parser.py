"""Excel/CSV parser: normalize workbook files into a comparable model."""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from defusedxml.common import DefusedXmlException

from yoraito_model_diff.errors import (
    CorruptWorkbook,
    InputFileNotFound,
    ModelDiffError,
    UnsupportedFile,
)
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
    is_merged: bool = False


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


@dataclass
class Model:
    file_path: str
    file_hash: str
    sheets: dict[str, Sheet] = field(default_factory=dict)
    named_ranges: dict[str, NamedRange] = field(default_factory=dict)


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


def parse_excel(path: Path, limits: Limits | None = None) -> Model:
    """Parse an Excel file (.xlsx) into a Model.

    Enforces the shared resource limits (see ``limits.py``): zip/dimension pre-flight,
    a cell-count cap and a cooperative wall-clock deadline. Raises ``ModelDiffError``
    subclasses with user-safe messages; technical detail goes to the log.
    """
    limits = limits or Limits.from_env()
    preflight_file(path, limits)
    deadline = Deadline(limits.parse_timeout_s)
    counter = CellCounter(limits.max_cells)

    try:
        wb = openpyxl.load_workbook(path, data_only=False)
    except ModelDiffError:
        raise
    except Exception as e:
        if _caused_by_forbidden_xml(e):
            log.warning("workbook_forbidden_xml", exc_info=True)
            raise CorruptWorkbook("The workbook contains XML constructs that are not allowed and was refused.")
        log.warning("workbook_load_failed", exc_info=True)
        raise CorruptWorkbook("The workbook could not be read. The file may be damaged or not a real .xlsx.")
    deadline.check()
    model = Model(file_path=str(path), file_hash=_file_hash(path))

    # Extract named ranges
    for name, defined_name in (wb.defined_names.items() if hasattr(wb.defined_names, 'items') else []):
        try:
            attr_text = defined_name.attr_text
            # Resolve to cell reference
            # attr_text is like "Sheet1!$A$1" or "Sheet1!$A$1:$B$10"
            ref = attr_text.replace("$", "")
            scope = "workbook"
            if hasattr(defined_name, 'localSheetId') and defined_name.localSheetId is not None:
                # Sheet-scoped named range
                if defined_name.localSheetId < len(wb.sheetnames):
                    scope = wb.sheetnames[defined_name.localSheetId]
            model.named_ranges[name] = NamedRange(name=name, ref=ref, scope=scope)
        except Exception:
            # Skip unresolvable named ranges (e.g., #REF!)
            pass

    for ws in wb.worksheets:
        sheet = Sheet(
            name=ws.title,
            dimensions=(ws.max_row or 0, ws.max_column or 0),
            hidden=ws.sheet_state != "visible",
        )

        merged_ranges = set()
        for merged_range in ws.merged_cells.ranges:
            for row in range(merged_range.min_row, merged_range.max_row + 1):
                for col in range(merged_range.min_col, merged_range.max_col + 1):
                    from openpyxl.utils import get_column_letter
                    merged_ranges.add(f"{get_column_letter(col)}{row}")

        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                counter.add()
                if counter.count % CHECK_EVERY_CELLS == 0:
                    deadline.check()
                from openpyxl.utils import get_column_letter
                ref = f"{get_column_letter(cell.column)}{cell.row}"
                sheet.cells[ref] = Cell(
                    sheet=ws.title,
                    ref=ref,
                    value=cell.value,
                    formula=cell.value if isinstance(cell.value, str) and cell.value.startswith("=") else None,
                    number_format=cell.number_format if cell.number_format != "General" else None,
                    is_merged=ref in merged_ranges,
                )

        model.sheets[ws.title] = sheet

        # Sheet-scoped defined names (workbook-scoped ones were read above).
        # Stored as "Sheet!Name" so they cannot collide with workbook-level names.
        for local_name, local_dn in ws.defined_names.items():
            try:
                model.named_ranges[f"{ws.title}!{local_name}"] = NamedRange(
                    name=local_name, ref=local_dn.attr_text.replace("$", ""), scope=ws.title)
            except Exception:
                pass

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
