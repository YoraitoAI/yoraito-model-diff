"""Helpers to build test workbooks.

openpyxl writes formula cells with an empty value (`<v />`): such a file has "never been calculated in Excel".
`with_saved_values` fills in the values Excel would have saved, by editing the sheet XML.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import openpyxl


def make_xlsx(path: Path, sheets: dict[str, dict[str, Any]], number_formats: dict[str, dict[str, str]] | None = None) -> Path:
    """Write {sheet: {ref: value}}; a value starting with '=' becomes a formula cell."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cells in sheets.items():
        ws = wb.create_sheet(title)
        for ref, value in cells.items():
            ws[ref] = value
        for ref, fmt in (number_formats or {}).get(title, {}).items():
            ws[ref].number_format = fmt
    wb.save(path)
    return Path(path)


def _cell_xml(ref: str, attrs: str, formula_xml: str, value: Any) -> bytes:
    if isinstance(value, bool):
        t, text = ' t="b"', "1" if value else "0"
    elif isinstance(value, (int, float)):
        t, text = "", repr(value)
    elif isinstance(value, str) and value.startswith("#"):
        t, text = ' t="e"', value
    else:
        t, text = ' t="str"', str(value)
    return f'<c r="{ref}"{t}{attrs}><f>{formula_xml}</f><v>{text}</v></c>'.encode("utf-8")


def with_saved_values(path: Path, values: dict[str, dict[str, Any]]) -> Path:
    """Fill in saved values for formula cells, as Excel does when it saves a calculated workbook.

    ``values`` is {sheet: {ref: saved value}}. Edits the file in place and returns it.
    """
    path = Path(path)
    sheet_names = openpyxl.load_workbook(path, read_only=True).sheetnames
    tmp = Path(tempfile.mkdtemp()) / "edited.xlsx"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            m = re.match(r"^xl/worksheets/sheet(\d+)\.xml$", item.filename)
            if m:
                sheet = sheet_names[int(m.group(1)) - 1]
                for ref, value in values.get(sheet, {}).items():
                    pattern = re.compile(('<c r="%s"([^>]*)><f>(.*?)</f><v\\s*/></c>' % ref).encode("utf-8"), re.S)
                    found = pattern.search(data)
                    assert found, f"no empty formula cell {sheet}!{ref} to fill"
                    data = pattern.sub(lambda mo: _cell_xml(ref, mo.group(1).decode(), mo.group(2).decode(), value), data, count=1)
            zout.writestr(item.filename, data)
    shutil.move(str(tmp), str(path))
    return path
