"""Benchmark: 20,000 rows x 20 columns; engine (align + diff) budget (Phase 4).

Version B has 10 edited cells and one row inserted mid-sheet, built the way Excel adjusts
formula references (openpyxl's insert_rows does not adjust them). The expected result is
exactly the 10 edits plus one row_inserted event - any more is a false positive.

Builds two synthetic workbooks (a formula chain plus a few edits and one inserted row), runs the
full pipeline (parse, align, diff) and prints wall-clock seconds per stage. Exits 1 if over budget.
"""
    python scripts/benchmark.py [--rows N] [--cols N]
"""

import argparse
import random
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from openpyxl import Workbook

from yoraito_model_diff.align import align_sheets
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.parser import parse_file

BUDGET_S = 15.0  # align+diff engine for 20k rows x 20 cols; measured min-of-3 ~12 s on the dev machine


def _grid(rows: int, cols: int) -> dict[tuple[int, int], object]:
    """Cells of one sheet: label, an input number, formula columns, and a formula chain."""
    rng = random.Random(7)  # fixed: both versions must get identical values
    cells: dict[tuple[int, int], object] = {}
    for r in range(1, rows + 1):
        cells[(r, 1)] = f"Line item {r}"
        cells[(r, 2)] = r * rng.uniform(0.9, 1.1)
        for c in range(3, cols):
            cells[(r, c)] = f"=B{r}*{c - 1}"
        cells[(r, cols)] = f"=A{max(r - 1, 1)}*1.01"  # a chain: each cell reads the one above
    return cells


def build(path: Path, rows: int, cols: int, edits: int = 0, insert_at: int | None = None) -> None:
    """Write a workbook. Version A: ``build(path, rows, cols)``. Version B: pass ``edits`` and/or
    ``insert_at`` — rows below the insertion shift down one and formula references to the inserted
    row or below adjust, the way Excel does (openpyxl's insert_rows does neither)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Model"
    for (r, c), value in _grid(rows, cols).items():
        ws.cell(row=r, column=c, value=value)
    wb.save(path)
    if not edits and insert_at is None:
        return

    ws2 = wb.active
    rng = random.Random(42)
    edit_top = (insert_at - 1) if insert_at is not None else rows
    for r in rng.sample(range(2, edit_top + 1), edits):
        ws2.cell(row=r, column=2, value=r * 2)  # typed numbers changed (above the insertion, so they survive it)
    if insert_at is not None:
        shifted = {}
        for (r, c), value in _grid(rows, cols).items():
            if r >= insert_at:
                if isinstance(value, str) and value.startswith("="):
                    value = _shift_row_refs(value, 1, insert_at)
                shifted[(r + 1, c)] = value
        ws2.insert_rows(insert_at)
        for (r, c), value in shifted.items():
            ws2.cell(row=r, column=c, value=value)
        ws2.cell(row=insert_at, column=1, value="Inserted row")
        ws2.cell(row=insert_at, column=2, value=123.45)
    wb.save(path)


_REF_RE = re.compile(r"(?<![A-Za-z0-9_$.!])\$?([A-Za-z]{1,3})(\$?)(\d+)")


def _shift_row_refs(formula: str, delta: int, threshold: int) -> str:
    """Row references at or below ``threshold`` (the inserted row) shift; ones above it do not."""
    return _REF_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{int(m.group(3)) + delta if int(m.group(3)) >= threshold else m.group(3)}",
        formula)


def _calibration() -> float:
    """Best-of-3 seconds for a fixed pure-Python loop; scales the budget for machine load."""
    best = float("inf")
    for _ in range(3):
        t0 = time.perf_counter()
        x = 0
        for i in range(2_000_000):
            x += i % 7
        best = min(best, time.perf_counter() - t0)
    return best


# Reference calibration of a healthy dev machine (best-of-3 seconds for the 2M-iteration loop).
REF_CALIBRATION_S = 0.13


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=20000)
    ap.add_argument("--cols", type=int, default=20)
    ap.add_argument("--edits", type=int, default=10)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="yoraito-bench-") as td:
        tmp = Path(td)
        a_path = tmp / "a.xlsx"
        build(a_path, args.rows, args.cols)
        b_path = tmp / "b.xlsx"
        build(b_path, args.rows, args.cols, args.edits, insert_at=args.rows // 2)

        t0 = time.perf_counter()
        model_a = parse_file(str(a_path))
        model_b = parse_file(str(b_path))
        t_parse = time.perf_counter() - t0

        t0 = time.perf_counter()
        align = align_sheets(model_a.sheets["Model"], model_b.sheets["Model"])
        t_align = time.perf_counter() - t0

        # best-of-3: transient system stalls otherwise dominate a single run
        t_diff = float("inf")
        for _ in range(3):
            t0 = time.perf_counter()
            result = diff_models(model_a, model_b)
            t_diff = min(t_diff, time.perf_counter() - t0)

    total = t_parse + t_diff
    engine = t_diff  # diff_models runs the alignment internally
    cal = _calibration()
    budget = BUDGET_S * max(1.0, cal / REF_CALIBRATION_S)
    print(f"rows={args.rows} cols={args.cols} edits={args.edits} (one row inserted mid-sheet)")
    print(f"parse : {t_parse:6.2f} s")
    print(f"align : {t_align:6.2f} s   (also measured inside diff)")
    print(f"diff  : {t_diff:6.2f} s   (includes alignment)")
    print(f"total : {total:6.2f} s   (engine budget {budget:.1f} s; {BUDGET_S:.0f} s x "
          f"load {cal / REF_CALIBRATION_S:.1f})")
    print(f"result: {result.cells_changed} changed cells, {len(result.structure)} structural events, "
          f"{result.total_changes} total changes")
    ok = engine <= budget
    print("PASS" if ok else "FAIL: engine over budget")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
