"""Excel/CSV parser: normalize workbook files into a comparable model."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl


@dataclass
class Cell:
    sheet: str
    ref: str
    value: Any
    formula: str | None = None
    number_format: str | None = None
    is_merged: bool = False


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


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_excel(path: Path) -> Model:
    """Parse an Excel file (.xlsx or .xls) into a Model."""
    wb = openpyxl.load_workbook(path, data_only=False)
    model = Model(file_path=str(path), file_hash=_file_hash(path))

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

    return model


def parse_csv(path: Path) -> Model:
    """Parse a CSV file into a Model (single sheet)."""
    model = Model(file_path=str(path), file_hash=_file_hash(path))
    sheet = Sheet(name="Sheet1")

    with open(path, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        row_num = 0
        max_col = 0
        for row in reader:
            row_num += 1
            for col_idx, value in enumerate(row, 1):
                if value == "":
                    continue
                from openpyxl.utils import get_column_letter
                ref = f"{get_column_letter(col_idx)}{row_num}"
                sheet.cells[ref] = Cell(
                    sheet="Sheet1",
                    ref=ref,
                    value=value,
                )
                max_col = max(max_col, col_idx)

        sheet.dimensions = (row_num, max_col)

    model.sheets["Sheet1"] = sheet
    return model


def parse_file(path: Path) -> Model:
    """Parse a file based on its extension."""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in (".xlsx", ".xls"):
        return parse_excel(path)
    elif suffix == ".csv":
        return parse_csv(path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}")


def parse_files(path_a: Path, path_b: Path) -> tuple[Model, Model]:
    """Parse two files and return their models."""
    return parse_file(path_a), parse_file(path_b)
