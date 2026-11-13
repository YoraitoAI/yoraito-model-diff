"""Cell-level diff engine: compare two parsed models and detect changes.

Sheets are matched by name (plus a content heuristic for renames). Inside a sheet, rows and columns are
first *aligned* (see ``align.py``), so an inserted row is one event and every other cell is compared with
its true counterpart. Formulas are compared in relative form (see ``formula.to_r1c1``), so a formula that
only moved, or that Excel adjusted for an insertion, is not a change.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from openpyxl.utils import get_column_letter

from yoraito_model_diff.align import IDENTITY, SheetAlignment, WorkbookMapper, _runs, align_sheets
from yoraito_model_diff.formula import formulas_equivalent, to_r1c1
from yoraito_model_diff.parser import Cell, Model, Sheet, ref_to_row_col


@dataclass
class CellChange:
    sheet: str
    cell_ref: str  # address in file B (for a removed cell: its address in file A)
    change_type: str  # "changed", "added", "removed", "format_changed"
    old_value: Any = None
    new_value: Any = None
    old_formula: str | None = None
    new_formula: str | None = None
    old_format: str | None = None
    new_format: str | None = None
    old_cached: Any = None  # value Excel last saved for the old formula cell (None: constant or never calculated)
    new_cached: Any = None
    old_ref: str | None = None  # address in file A when the cell moved (None if it did not)


@dataclass
class ValueEffect:
    """A formula cell whose formula did not change but whose saved value did: it moved because
    something upstream changed."""
    sheet: str
    cell_ref: str
    formula: str
    old_value: Any = None
    new_value: Any = None


@dataclass
class StructuralEvent:
    """Rows or columns inserted, deleted or moved (reported once, not as a change per cell)."""
    sheet: str
    kind: str  # row_inserted | row_deleted | row_moved | column_inserted | column_deleted | column_moved
    index: int  # first row/column: in B for inserted/moved, in A for deleted
    count: int = 1
    from_index: int | None = None  # moved: first row/column in A
    affected_cells: int = 0  # non-empty cells in the affected lines (0 for blank lines)
    blank: bool = False  # the lines were empty (no cells)
    range: str | None = None  # bounding A1 range of the affected cells
    preview: list[tuple[str, Any, str | None]] = field(default_factory=list)  # (cell, shown value, formula)


@dataclass
class DiffResult:
    file_a: str
    file_b: str
    hash_a: str
    hash_b: str
    sheets_added: list[str] = field(default_factory=list)
    sheets_removed: list[str] = field(default_factory=list)
    sheets_unchanged: list[str] = field(default_factory=list)
    sheets_renamed: list[tuple[str, str]] = field(default_factory=list)  # (old_name, new_name), matched heuristically by content
    cell_changes: list[CellChange] = field(default_factory=list)
    value_effects: list[ValueEffect] = field(default_factory=list)
    structure: list[StructuralEvent] = field(default_factory=list)
    named_ranges_added: list[str] = field(default_factory=list)
    named_ranges_removed: list[str] = field(default_factory=list)
    named_ranges_changed: list[tuple[str, str, str]] = field(default_factory=list)  # (name, old_ref, new_ref)
    total_changes: int = 0
    cells_changed: int = 0
    cells_added: int = 0
    cells_removed: int = 0
    cells_format_changed: int = 0
    # Per old-sheet-name alignment (rows/cols in B, and the mapper); keyed as alignments below.
    alignments: dict[str, SheetAlignment] = field(default_factory=dict)

    def summary(self) -> str:
        parts = []
        if self.sheets_added:
            parts.append(f"Sheets added: {', '.join(self.sheets_added)}")
        if self.sheets_removed:
            parts.append(f"Sheets removed: {', '.join(self.sheets_removed)}")
        if self.sheets_renamed:
            parts.append("Sheets renamed: " + ", ".join(f"{o} -> {n}" for o, n in self.sheets_renamed))
        parts.append(f"Cells changed: {self.cells_changed}")
        parts.append(f"Cells added: {self.cells_added}")
        parts.append(f"Cells removed: {self.cells_removed}")
        if self.cells_format_changed:
            parts.append(f"Format changed: {self.cells_format_changed}")
        return "\n".join(parts)


def _value_key(val: Any) -> tuple:
    """Comparable key for a value (1 == 1.0, but True != 1 and "1" != 1)."""
    if isinstance(val, str):
        return ("str", val)
    if isinstance(val, bool):
        return ("bool", val)
    if isinstance(val, (int, float)):
        return ("num", val)
    return ("other", str(val))


def _cell_value_key(cell: Cell | None) -> tuple:
    """Create a comparable key for a cell's value."""
    if cell is None:
        return (None,)
    return _value_key(cell.value)


def _saved_values_equal(a: Any, b: Any) -> bool:
    """Compare two saved results; tiny floating-point noise is not a change."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    return _value_key(a) == _value_key(b)


def _row_bags(sheet: Sheet) -> Counter:
    """One entry per non-empty row: the bag of its cell values, independent of where the row or its cells sit."""
    rows: dict[int, list[tuple]] = {}
    for cell in sheet.cells.values():
        rows.setdefault(cell.rc[0], []).append(_cell_value_key(cell))
    return Counter(tuple(sorted(keys, key=repr)) for keys in rows.values())


def _sheet_similarity(sheet_a: Sheet, sheet_b: Sheet) -> float:
    """How alike two sheets are, 0..1: the better of two measures.

    * address: share of cells (relative to the larger sheet) with the same address and content;
    * rows: share of rows whose contents are identical wherever they sit. A rename that also inserted or
      deleted a row moves every cell below it, which collapses the address measure but not this one.
    """
    if not sheet_a.cells or not sheet_b.cells:
        return 0.0
    same = 0
    for ref, cell_a in sheet_a.cells.items():
        cell_b = sheet_b.cells.get(ref)
        if cell_b is not None and _cell_value_key(cell_a) == _cell_value_key(cell_b):
            same += 1
    by_address = same / max(len(sheet_a.cells), len(sheet_b.cells))
    bags_a, bags_b = _row_bags(sheet_a), _row_bags(sheet_b)
    by_rows = sum((bags_a & bags_b).values()) / max(sum(bags_a.values()), sum(bags_b.values()))
    return max(by_address, by_rows)


def _match_renamed_sheets(model_a: Model, model_b: Model, removed: list[str], added: list[str],
                          threshold: float = 0.5) -> list[tuple[str, str]]:
    """Pair removed/added sheets whose contents are largely the same (a heuristic rename)."""
    candidates = []
    for name_a in removed:
        for name_b in added:
            score = _sheet_similarity(model_a.sheets[name_a], model_b.sheets[name_b])
            if score >= threshold:
                candidates.append((score, name_a, name_b))
    candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
    pairs, used_a, used_b = [], set(), set()
    for _, name_a, name_b in candidates:
        if name_a in used_a or name_b in used_b:
            continue
        pairs.append((name_a, name_b))
        used_a.add(name_a)
        used_b.add(name_b)
    return sorted(pairs)


# --------------------------------------------------------------------------- cells

def _ref(row: int, col: int) -> str:
    return f"{get_column_letter(col)}{row}"


def _contents_differ(cell_a: Cell, cell_b: Cell, name_a: str, mapper: WorkbookMapper | None,
                     sheet_identity: bool, sig_b: dict[str, tuple] | None = None) -> bool:
    """Did the content change? Formulas are compared in relative form, through the alignment."""
    fa, fb = cell_a.formula, cell_b.formula
    if fa and fb:
        pos_a, pos_b = cell_a.rc, cell_b.rc
        if fa == fb and pos_a == pos_b and sheet_identity and "!" not in fa:
            return False  # nothing moved, nothing cross-sheet: identical text is identical meaning
        if sig_b and cell_b.ref in sig_b:
            # B's own relative form was already computed by the alignment pass; only A's needs mapping.
            # (A sheet that is identical in both versions skips the alignment pass, so it has no signatures:
            # fall through and compute both sides, rather than compare relative form with raw text.)
            return to_r1c1(fa, pos_b[0], pos_b[1], mapper, name_a) != sig_b[cell_b.ref][1]
        return not formulas_equivalent(fa, pos_a[0], pos_a[1], name_a, fb, pos_b[0], pos_b[1], mapper)
    if fa or fb:
        return True  # constant <-> formula
    va, vb = cell_a.value, cell_b.value
    if type(va) is type(vb) and va == vb:
        return False  # fast path: same type, same value (numeric 1 == 1.0 needs the key below)
    return not _saved_values_equal(va, vb)  # numbers: floating-point noise is not an edit (same rule as saved results)


def _diff_sheet(result: DiffResult, label: str, name_a: str, sheet_a: Sheet, sheet_b: Sheet,
                align: SheetAlignment, mapper: WorkbookMapper | None) -> None:
    """Cell-level diff of one sheet pair; ``label`` is the sheet name reported on each change."""
    rows, cols = align.rows, align.cols
    sheet_identity = align.identity
    paired_b: set[str] = set()

    for ref_a, cell_a in sheet_a.cells.items():
        r_a, c_a = cell_a.rc
        if r_a in rows.deleted_set or c_a in cols.deleted_set:
            continue  # lives in a deleted row/column: reported once as a structural event
        r_b, c_b = rows.to_b(r_a), cols.to_b(c_a)
        ref_b = ref_a if sheet_identity else (_ref(r_b, c_b) if r_b is not None and c_b is not None else None)
        cell_b = sheet_b.cells.get(ref_b) if ref_b else None
        if cell_b is None:
            result.cell_changes.append(CellChange(
                sheet=label, cell_ref=ref_a, change_type="removed",
                old_value=cell_a.value, old_formula=cell_a.formula, old_format=cell_a.number_format,
                old_cached=cell_a.cached_value))
            result.cells_removed += 1
            continue
        paired_b.add(ref_b)
        moved_from = ref_a if ref_a != ref_b else None

        if _contents_differ(cell_a, cell_b, name_a, mapper, sheet_identity, align.sig_b):
            result.cell_changes.append(CellChange(
                sheet=label, cell_ref=ref_b, change_type="changed",
                old_value=cell_a.value, new_value=cell_b.value,
                old_formula=cell_a.formula, new_formula=cell_b.formula,
                old_format=cell_a.number_format, new_format=cell_b.number_format,
                old_cached=cell_a.cached_value, new_cached=cell_b.cached_value, old_ref=moved_from))
            result.cells_changed += 1
            continue

        if cell_a.number_format != cell_b.number_format:
            result.cell_changes.append(CellChange(
                sheet=label, cell_ref=ref_b, change_type="format_changed",
                old_value=cell_a.value, new_value=cell_b.value,
                old_format=cell_a.number_format, new_format=cell_b.number_format,
                old_cached=cell_a.cached_value, new_cached=cell_b.cached_value, old_ref=moved_from))
            result.cells_format_changed += 1

        # Same formula, different saved value: it moved because something upstream changed.
        if (cell_a.formula and cell_a.cached_value is not None and cell_b.cached_value is not None
                and not _saved_values_equal(cell_a.cached_value, cell_b.cached_value)):
            result.value_effects.append(ValueEffect(
                sheet=label, cell_ref=ref_b, formula=cell_b.formula,
                old_value=cell_a.cached_value, new_value=cell_b.cached_value))

    for ref_b, cell_b in sheet_b.cells.items():
        if ref_b in paired_b:
            continue
        r_b, c_b = cell_b.rc
        if r_b in rows.inserted_set or c_b in cols.inserted_set:
            continue  # lives in an inserted row/column: reported once as a structural event
        result.cell_changes.append(CellChange(
            sheet=label, cell_ref=ref_b, change_type="added",
            new_value=cell_b.value, new_formula=cell_b.formula, new_format=cell_b.number_format,
            new_cached=cell_b.cached_value))
        result.cells_added += 1


# ------------------------------------------------------------------------ structure

PREVIEW_CELLS = 12


def _shown(cell: Cell) -> Any:
    return cell.cached_value if cell.formula else cell.value


def _structure_events(label: str, sheet_a: Sheet, sheet_b: Sheet, align: SheetAlignment) -> list[StructuralEvent]:
    if align.identity:
        return []
    events: list[StructuralEvent] = []
    for axis_name, axis, pos in (("row", align.rows, 0), ("column", align.cols, 1)):
        if axis.identity:
            continue
        lines_a: dict[int, list[Cell]] = {}
        lines_b: dict[int, list[Cell]] = {}
        wanted_a = set(axis.deleted) | {a for a, _, n in axis.moved for a in range(a, a + n)}
        wanted_b = set(axis.inserted) | {b for _, b, n in axis.moved for b in range(b, b + n)}
        for sheet, lines, wanted in ((sheet_a, lines_a, wanted_a), (sheet_b, lines_b, wanted_b)):
            for cell in sheet.cells.values():
                idx = cell.rc[pos]
                if idx in wanted:
                    lines.setdefault(idx, []).append(cell)

        def make(kind: str, index: int, count: int, lines: dict[int, list[Cell]], from_index: int | None = None):
            cells = [c for i in range(index, index + count) for c in lines.get(i, [])]
            cells.sort(key=lambda c: c.rc)
            rng = None
            if cells:
                rs, cs = [c.rc[0] for c in cells], [c.rc[1] for c in cells]
                rng = f"{_ref(min(rs), min(cs))}:{_ref(max(rs), max(cs))}"
            return StructuralEvent(
                sheet=label, kind=f"{axis_name}_{kind}", index=index, count=count, from_index=from_index,
                affected_cells=len(cells), blank=not cells, range=rng,
                preview=[(c.ref, _shown(c), c.formula) for c in cells[:PREVIEW_CELLS]])

        def merged_events(kind: str, segs: list[tuple[int, int]], lines: dict[int, list[Cell]]):
            # Adjacent segments (a content block and the blank lines next to it) are one event.
            out: list[list[int]] = []
            for start, count in sorted(segs):
                if out and start == out[-1][0] + out[-1][1]:
                    out[-1][1] += count
                else:
                    out.append([start, count])
            return [make(kind, start, count, lines) for start, count in out]

        events += merged_events("inserted", [(run[0], len(run)) for run in _runs(axis.inserted)]
                                + list(axis.blank_inserted), lines_b)
        events += merged_events("deleted", [(run[0], len(run)) for run in _runs(axis.deleted)]
                                + list(axis.blank_deleted), lines_a)
        for a_start, b_start, count in axis.moved:
            events.append(make("moved", b_start, count, lines_b, from_index=a_start))
    return events


# -------------------------------------------------------------------------- models

def diff_models(model_a: Model, model_b: Model, align: bool = True) -> DiffResult:
    """Compare two models and return a diff result.

    ``align=False`` compares cells strictly by address (no row/column alignment).
    """
    result = DiffResult(
        file_a=model_a.file_path,
        file_b=model_b.file_path,
        hash_a=model_a.file_hash,
        hash_b=model_b.file_hash,
    )

    sheets_a = set(model_a.sheets.keys())
    sheets_b = set(model_b.sheets.keys())

    # Workbook order (not alphabetical): the order users see the tabs in.
    removed = [n for n in model_a.sheets if n not in sheets_b]
    added = [n for n in model_b.sheets if n not in sheets_a]
    result.sheets_unchanged = [n for n in model_b.sheets if n in sheets_a]
    result.sheets_renamed = _match_renamed_sheets(model_a, model_b, removed, added)
    renamed_old = {o for o, _ in result.sheets_renamed}
    renamed_new = {n for _, n in result.sheets_renamed}
    result.sheets_removed = [n for n in removed if n not in renamed_old]
    result.sheets_added = [n for n in added if n not in renamed_new]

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

    # Sheet pairs to compare cell by cell: same-name sheets, plus detected renames
    pairs = [(name, name, name) for name in result.sheets_unchanged]
    pairs += [(old, new, new) for old, new in result.sheets_renamed]

    alignments = {old: (align_sheets(model_a.sheets[old], model_b.sheets[new]) if align else SheetAlignment())
                  for old, new, _ in pairs}
    result.alignments = alignments
    mapper = WorkbookMapper(alignments, dict(result.sheets_renamed))
    formula_mapper = None if mapper.identity else mapper

    for old, new, label in pairs:
        _diff_sheet(result, label, old, model_a.sheets[old], model_b.sheets[new], alignments[old], formula_mapper)
        result.structure.extend(_structure_events(label, model_a.sheets[old], model_b.sheets[new], alignments[old]))

    # Deterministic order: sheet order, then row, then column (numeric, so B10 comes after B2).
    sheet_order = {name: i for i, name in enumerate(model_b.sheets)}
    sort_key = lambda sheet, ref: (sheet_order.get(sheet, len(sheet_order)), *ref_to_row_col(ref))  # noqa: E731
    result.value_effects.sort(key=lambda e: sort_key(e.sheet, e.cell_ref))
    result.cell_changes.sort(key=lambda c: sort_key(c.sheet, c.cell_ref))
    result.structure.sort(key=lambda s: (sheet_order.get(s.sheet, len(sheet_order)), s.kind.split("_")[0] != "row", s.index))

    # A sheet that was added, removed or renamed, and a block of rows/columns that was inserted, deleted or
    # moved, is itself a change: never report "0 changes" for it.
    sheet_level_changes = len(result.sheets_added) + len(result.sheets_removed) + len(result.sheets_renamed)
    result.total_changes = (result.cells_changed + result.cells_added + result.cells_removed
                            + result.cells_format_changed + sheet_level_changes + len(result.structure))
    return result


def diff_files(path_a: str, path_b: str) -> DiffResult:
    """Parse two files and return a diff result."""
    from yoraito_model_diff.parser import parse_file
    model_a = parse_file(path_a)
    model_b = parse_file(path_b)
    return diff_models(model_a, model_b)
