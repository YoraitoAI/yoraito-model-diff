"""Resource limits for reading workbooks (shared by web, CLI and MCP).

Defaults are sized so a 20 MB model is comfortably inside. Override with env vars.

Pre-flight (before openpyxl loads anything) rejects zip bombs and absurd sheet
dimensions; the cell count and wall-clock deadline are enforced *again* while
reading, because declared dimensions can be missing or wrong.
"""

from __future__ import annotations

import os
import re
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from openpyxl.utils.cell import range_boundaries

from yoraito_model_diff.errors import (
    CorruptWorkbook,
    FileTooLarge,
    ParseLimitExceeded,
    ParseTimeout,
)
from yoraito_model_diff.log import get_logger

log = get_logger("limits")

MB = 1024 * 1024
_DIMENSION_RE = re.compile(rb'<dimension\s+ref="([^"]+)"')
_SHEET_ENTRY_RE = re.compile(r"^xl/worksheets/[^/]+\.xml$")


def _env_number(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
        if value <= 0:
            raise ValueError
        return value
    except ValueError:
        log.warning("invalid_limit_env %s", name)
        return default


@dataclass(frozen=True)
class Limits:
    max_file_bytes: int = 200 * MB
    max_uncompressed_bytes: int = 1024 * MB
    max_zip_ratio: float = 200.0
    ratio_check_min_entry_bytes: int = 50 * MB
    max_cells: int = 5_000_000
    parse_timeout_s: float = 120.0

    @classmethod
    def from_env(cls) -> "Limits":
        d = cls()
        return cls(
            max_file_bytes=int(_env_number("YORAITO_MAX_FILE_MB", d.max_file_bytes / MB) * MB),
            max_uncompressed_bytes=int(_env_number("YORAITO_MAX_UNCOMPRESSED_MB", d.max_uncompressed_bytes / MB) * MB),
            max_zip_ratio=_env_number("YORAITO_MAX_ZIP_RATIO", d.max_zip_ratio),
            max_cells=int(_env_number("YORAITO_MAX_CELLS", d.max_cells)),
            parse_timeout_s=_env_number("YORAITO_PARSE_TIMEOUT_S", d.parse_timeout_s),
        )


class Deadline:
    """Cooperative wall-clock limit: call ``check()`` from loops."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self._end = time.perf_counter() + seconds  # perf_counter: monotonic() is only ~15 ms resolution on Windows before Python 3.13

    def check(self) -> None:
        if time.perf_counter() > self._end:
            raise ParseTimeout(
                f"Reading the workbook took longer than {self.seconds:g} seconds and was stopped. "
                "Try a smaller file, or raise YORAITO_PARSE_TIMEOUT_S."
            )


class CellCounter:
    """Counts cells while reading and enforces ``max_cells``."""

    def __init__(self, max_cells: int):
        self.max_cells = max_cells
        self.count = 0

    def add(self, n: int = 1) -> None:
        self.count += n
        if self.count > self.max_cells:
            raise too_many_cells(self.max_cells)


def too_many_cells(max_cells: int) -> ParseLimitExceeded:
    return ParseLimitExceeded(
        f"The workbook has more than {max_cells:,} cells, which is over the limit. "
        "Split it, or raise YORAITO_MAX_CELLS."
    )


def _declared_cells(dimension_ref: str) -> int:
    try:
        min_col, min_row, max_col, max_row = range_boundaries(dimension_ref)
    except (ValueError, TypeError):
        return 0
    if None in (min_col, min_row, max_col, max_row):
        return 0
    return (max_col - min_col + 1) * (max_row - min_row + 1)


def preflight_file(path: Path, limits: Limits) -> None:
    """Cheap checks that run before any workbook parsing. Raises a ModelDiffError."""
    path = Path(path)
    size = path.stat().st_size
    if size > limits.max_file_bytes:
        raise FileTooLarge(f"The file is larger than the {limits.max_file_bytes // MB} MB limit.")

    if path.suffix.lower() != ".xlsx":
        return  # CSV: size limit above, cell/time limits while reading

    if not zipfile.is_zipfile(path):
        raise CorruptWorkbook("The file is not a valid .xlsx workbook.")

    try:
        with zipfile.ZipFile(path) as zf:
            total = 0
            declared_cells = 0
            for info in zf.infolist():
                total += info.file_size
                if total > limits.max_uncompressed_bytes:
                    raise ParseLimitExceeded(
                        f"The workbook expands to more than {limits.max_uncompressed_bytes // MB} MB "
                        "when unpacked, which is over the limit."
                    )
                if (info.file_size > limits.ratio_check_min_entry_bytes and info.compress_size > 0
                        and info.file_size / info.compress_size > limits.max_zip_ratio):
                    log.warning("zip_ratio_exceeded")
                    raise ParseLimitExceeded("The workbook looks like a compression bomb and was refused.")
                if _SHEET_ENTRY_RE.match(info.filename):
                    with zf.open(info) as handle:
                        head = handle.read(16384)  # bounded read: never decompresses a whole bomb
                    m = _DIMENSION_RE.search(head)
                    if m:
                        declared_cells += _declared_cells(m.group(1).decode("ascii", "ignore"))
            if declared_cells > limits.max_cells:
                raise too_many_cells(limits.max_cells)
    except zipfile.BadZipFile:
        raise CorruptWorkbook("The file is not a valid .xlsx workbook.")
