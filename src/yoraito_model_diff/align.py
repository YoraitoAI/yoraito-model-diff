"""Row and column alignment between two versions of a sheet.

Why: a naive diff compares ``B7`` with ``B7``. Insert one row near the top and every cell below
"changes". Alignment first works out which row in A is which row in B, so an inserted row is reported
once ("row inserted") and every other cell is compared with its true counterpart.

How (near-linear; difflib is built in):
1. Each non-empty row gets a *signature* (its cell contents in column order, formulas in relative form so a
   formula that only moved still matches) and a *label* (its first text constant).
2. ``difflib.SequenceMatcher`` aligns the signature sequences. Inside a block that did not match, a second
   pass aligns by label, so a row whose numbers were edited is still recognised as the same row.
3. Lines matched but out of order form moved blocks (longest order-preserving subsequence); leftover
   gaps pair their edited lines 1:1 in place and report the rest as inserted/deleted.
4. Rows decide first; columns are then aligned on the matched rows only (so an inserted row cannot make
   every column look different).

Blank rows/columns have no cells, so they are inferred from the offset between neighbouring matches.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from difflib import SequenceMatcher
from typing import Any, Callable, Iterable

from yoraito_model_diff.formula import to_r1c1
from yoraito_model_diff.headers import HeaderInfo, normalize_label, sheet_header
from yoraito_model_diff.parser import Cell, Sheet


def _value_sig(value: Any) -> tuple:
    if isinstance(value, bool):
        return ("b", value)
    if isinstance(value, (int, float)):
        return ("n", value)
    if isinstance(value, str):
        return ("s", value)
    return ("o", str(value))


def _cell_sig(cell: Cell, row: int, col: int) -> tuple:
    """Content of one cell for alignment: formulas in relative form, constants by value."""
    if cell.formula:
        return ("f", to_r1c1(cell.formula, row, col))
    return _value_sig(cell.value)


def _runs(positions: list[int]) -> list[list[int]]:
    """Group sorted positions into runs of consecutive numbers."""
    runs: list[list[int]] = []
    for p in positions:
        if runs and p == runs[-1][-1] + 1:
            runs[-1].append(p)
        else:
            runs.append([p])
    return runs


class AxisAlignment:
    """Mapping between the rows (or columns) of A and B, plus what was inserted, deleted or moved.

    Indices are 1-based sheet row numbers / column numbers.
    """

    def __init__(self, pairs=None, inserted=(), deleted=(), moved=(), blank_inserted=(), blank_deleted=(),
                 anchors=()):
        self._a_to_b: dict[int, int] | None = dict(pairs) if pairs is not None else None
        self.b_to_a: dict[int, int] = {b: a for a, b in pairs} if pairs is not None else {}
        self.inserted: list[int] = sorted(inserted)        # B lines with no counterpart in A
        self.deleted: list[int] = sorted(deleted)          # A lines with no counterpart in B
        self.moved: list[tuple[int, int, int]] = list(moved)  # (a_start, b_start, count)
        self.blank_inserted: list[tuple[int, int]] = list(blank_inserted)  # (b_start, count)
        self.blank_deleted: list[tuple[int, int]] = list(blank_deleted)    # (a_start, count)
        self.inserted_set = frozenset(self.inserted)
        self.deleted_set = frozenset(self.deleted)
        anchors = sorted(anchors)
        self._anchor_a = [a for a, _ in anchors]
        self._anchor_offset = [b - a for a, b in anchors]

    @cached_property
    def identity(self) -> bool:
        # Computed once: it is read for every cell (the column pass), so a scan here would be O(rows x cells).
        if self._a_to_b is None:
            return True
        if self.inserted or self.deleted or self.moved or self.blank_inserted or self.blank_deleted:
            return False
        return all(a == b for a, b in self._a_to_b.items())

    def to_b(self, index: int) -> int | None:
        """Counterpart of A's line ``index`` in B (None if it was deleted)."""
        if self._a_to_b is None:
            return index
        return self._a_to_b.get(index)

    def map_a(self, index: int) -> int:
        """Where A's line ``index`` (even an empty one) ends up in B; used to remap formula references."""
        if self._a_to_b is None:
            return index
        hit = self._a_to_b.get(index)
        if hit is not None:
            return hit
        k = bisect_right(self._anchor_a, index) - 1
        return index + (self._anchor_offset[k] if k >= 0 else 0)


IDENTITY = AxisAlignment()


def _longest_increasing_subsequence(pairs: list[tuple[int, int]]) -> set[tuple[int, int]]:
    """Members of the longest order-preserving subsequence of ``(a, b)`` pairs sorted by a.

    Matched pairs that the subsequence leaves out changed their order: a block that moved.
    """
    if not pairs:
        return set()
    tails: list[int] = []      # smallest tail b of an increasing subsequence of each length
    tails_idx: list[int] = []  # index into pairs of that tail
    prev: list[int] = [-1] * len(pairs)
    for k, (_, b) in enumerate(pairs):
        pos = bisect_left(tails, b)
        if pos == len(tails):
            tails.append(b)
            tails_idx.append(k)
        else:
            tails[pos] = b
            tails_idx[pos] = k
        prev[k] = tails_idx[pos - 1] if pos else -1
    out: set[tuple[int, int]] = set()
    k = tails_idx[-1]
    while k != -1:
        out.add(pairs[k])
        k = prev[k]
    return out


def align_axis(a_items: list[tuple[int, Any, Any]], b_items: list[tuple[int, Any, Any]]) -> AxisAlignment:
    """Align two sequences of non-empty lines.

    ``a_items`` / ``b_items`` are ``(index, signature, label)`` sorted by index.
    """
    n, m = len(a_items), len(b_items)
    if n == 0 and m == 0:
        return AxisAlignment(pairs=[])
    sa = [x[1] for x in a_items]
    sb = [x[1] for x in b_items]

    pairs: list[tuple[int, int]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, sa, sb, autojunk=False).get_opcodes():
        if tag == "equal":
            pairs.extend(zip(range(i1, i2), range(j1, j2)))
        elif tag == "replace":
            # Second chance inside a block that did not match: same label = same line, edited.
            la = [a_items[i][2] if a_items[i][2] is not None else ("\0a", i) for i in range(i1, i2)]
            lb = [b_items[j][2] if b_items[j][2] is not None else ("\0b", j) for j in range(j1, j2)]
            for t2, p1, p2, q1, q2 in SequenceMatcher(None, la, lb, autojunk=False).get_opcodes():
                if t2 == "equal":
                    pairs.extend(zip(range(i1 + p1, i1 + p2), range(j1 + q1, j1 + q2)))
    pairs.sort()

    matched_a = {p[0] for p in pairs}
    matched_b = {p[1] for p in pairs}
    un_a = [i for i in range(n) if i not in matched_a]
    un_b = [j for j in range(m) if j not in matched_b]

    # A block that difflib left unmatched on both sides, with identical content, did not appear or
    # disappear: it moved. difflib only ever emits order-preserving matches, so moves must be found here.
    runs_a, runs_b = _runs(un_a), _runs(un_b)
    by_content: dict[tuple, list[int]] = defaultdict(list)
    for ri, run in enumerate(runs_a):
        by_content[tuple(sa[i] for i in run)].append(ri)
    moved_seq: list[tuple[int, int]] = []
    for run_b in runs_b:
        candidates = by_content.get(tuple(sb[j] for j in run_b))
        if candidates:
            run_a = runs_a[candidates.pop(0)]
            moved_seq.extend(zip(run_a, run_b))
    # Rows still unmatched after that: a re-sorted list leaves no block in the same order on both sides, but each
    # row still exists on both sides with identical content. Pair them one by one: they moved, they are not
    # "inserted" and "deleted". (Equal rows are paired first-to-first.)
    taken_a = {i for i, _ in moved_seq}
    taken_b = {j for _, j in moved_seq}
    waiting: dict[Any, list[int]] = defaultdict(list)
    for i in un_a:
        if i not in taken_a:
            waiting[sa[i]].append(i)
    for j in un_b:
        if j not in taken_b and waiting.get(sb[j]):
            moved_seq.append((waiting[sb[j]].pop(0), j))
    if moved_seq:
        pairs = sorted(pairs + moved_seq)
        matched_a.update(i for i, _ in moved_seq)
        matched_b.update(j for _, j in moved_seq)
        un_a = [i for i in range(n) if i not in matched_a]
        un_b = [j for j in range(m) if j not in matched_b]

    # Matched lines whose counterpart is out of order form moved blocks; the longest order-preserving
    # subsequence stays anchored.
    spairs = [(a_items[i][0], b_items[j][0]) for i, j in pairs]
    lis = _longest_increasing_subsequence(spairs)
    moved_positions = [p for p in spairs if p not in lis]
    moved: list[tuple[int, int, int]] = []
    run: list[tuple[int, int]] = []
    for a, b in moved_positions:
        if run and a == run[-1][0] + 1 and b == run[-1][1] + 1:
            run.append((a, b))
        else:
            if run:
                moved.append((run[0][0], run[0][1], len(run)))
            run = [(a, b)]
    if run:
        moved.append((run[0][0], run[0][1], len(run)))

    # Lines without a counterpart: a gap may hold an edit *and* an insertion together. Pair what we
    # can 1:1 in order — content-matched lines already matched, so what is left are edited lines plus
    # genuine insertions, which for appended data sit at the end of the gap.
    residual: list[tuple[int, int]] = []
    prev_a_i = prev_b_i = -1
    for a_end, b_end in pairs + [(n, m)]:
        lo = bisect_right(un_a, prev_a_i)
        hi = bisect_left(un_a, a_end)
        ga = un_a[lo:hi]
        lo = bisect_right(un_b, prev_b_i)
        hi = bisect_left(un_b, b_end)
        gb = un_b[lo:hi]
        residual.extend(zip(ga[:len(gb)], gb[:len(ga)]))
        prev_a_i, prev_b_i = a_end, b_end
    residual_a = {i for i, _ in residual}
    residual_b = {j for _, j in residual}
    deleted = [a_items[i][0] for i in un_a if i not in residual_a]
    inserted = [b_items[j][0] for j in un_b if j not in residual_b]

    anchors = sorted(p for p in spairs if p in lis) + [(a_items[i][0], b_items[j][0]) for i, j in residual]
    all_pairs = anchors + moved_positions

    # Empty lines (no cells) inserted or deleted: visible only as a jump in the offset between matches.
    # Blank events are netted against the content events of the same span: a row whose contents were
    # deleted leaves the slot blank in B — that is the deletion, not a blank row appearing.
    matched_a_lines = sorted([a_items[i][0] for i, _ in pairs] + [a_items[i][0] for i, _ in residual])
    matched_b_lines = sorted([b_items[j][0] for _, j in pairs] + [b_items[j][0] for _, j in residual])
    moved_out_lines = sorted(a for a, _, c in moved for a in range(a, a + c))
    moved_in_lines = sorted(b for _, b, c in moved for b in range(b, b + c))
    last_a = a_items[-1][0] if a_items else 0
    last_b = b_items[-1][0] if b_items else 0
    blank_inserted, blank_deleted = [], []
    prev_a = prev_b = 0
    content_a = set(matched_a_lines) | set(deleted) | set(moved_out_lines)
    content_b = set(matched_b_lines) | set(inserted) | set(moved_in_lines)

    def between(lines: list[int], lo: int, hi: int) -> int:
        return bisect_left(lines, hi) - bisect_right(lines, lo)

    for a2, b2 in sorted(anchors) + [(last_a + 1, last_b + 1)]:
        a_blank = (a2 - prev_a - 1) - between(matched_a_lines, prev_a, a2) - between(deleted, prev_a, a2)
        b_blank = (b2 - prev_b - 1) - between(matched_b_lines, prev_b, b2) - between(inserted, prev_b, b2)
        extra_b = b_blank - a_blank - between(deleted, prev_a, a2) - between(moved_out_lines, prev_a, a2)
        extra_a = a_blank - b_blank - between(inserted, prev_b, b2) - between(moved_in_lines, prev_b, b2)
        # Report the blank lines where they are: the first lines of the gap that hold no cells, not the
        # first line of the gap (which may be a real inserted/deleted row, so the two events collided).
        if extra_b > 0:
            blank_inserted += _blank_lines(prev_b, b2, extra_b, content_b)
        elif extra_a > 0:
            blank_deleted += _blank_lines(prev_a, a2, extra_a, content_a)
        prev_a, prev_b = a2, b2

    return AxisAlignment(pairs=all_pairs, inserted=inserted, deleted=deleted, moved=moved,
                         blank_inserted=blank_inserted, blank_deleted=blank_deleted, anchors=anchors)


def _blank_lines(prev: int, nxt: int, count: int, content: set[int]) -> list[tuple[int, int]]:
    """The first ``count`` lines strictly between ``prev`` and ``nxt`` that hold no cells, as (start, length) runs."""
    runs: list[list[int]] = []
    for line in range(prev + 1, nxt):
        if len(runs) and sum(r[1] for r in runs) >= count:
            break
        if line in content:
            continue
        if runs and runs[-1][0] + runs[-1][1] == line:
            runs[-1][1] += 1
        else:
            runs.append([line, 1])
    out, left = [], count
    for start, length in runs:
        take = min(length, left)
        out.append((start, take))
        left -= take
        if left <= 0:
            break
    return out


@dataclass
class SheetAlignment:
    rows: AxisAlignment = field(default_factory=lambda: IDENTITY)
    cols: AxisAlignment = field(default_factory=lambda: IDENTITY)
    # Relative-form cell signatures computed during alignment; diff reuses them instead of
    # converting the same formulas a second time.
    sig_a: dict[str, tuple] = field(default_factory=dict)
    sig_b: dict[str, tuple] = field(default_factory=dict)

    @property
    def identity(self) -> bool:
        return self.rows.identity and self.cols.identity


def _same_content(sheet_a: Sheet, sheet_b: Sheet) -> bool:
    """Exact same cells (addresses, constants and formulas): nothing can have moved."""
    if sheet_a.cells.keys() != sheet_b.cells.keys():
        return False
    for ref, a in sheet_a.cells.items():
        b = sheet_b.cells[ref]
        if a.value != b.value or a.formula != b.formula:
            return False
    return True


def _row_items(sheet: Sheet, sigs: dict[str, tuple]) -> list[tuple[int, tuple, Any]]:
    by_row: dict[int, list[tuple[int, Cell]]] = defaultdict(list)
    for cell in sheet.cells.values():
        r, c = cell.rc
        by_row[r].append((c, cell))
    items = []
    for r in sorted(by_row):
        cells = sorted(by_row[r], key=lambda x: x[0])
        signature = tuple(sigs[cell.ref] for c, cell in cells)
        label = normalize_label(
            next((cell.value for _, cell in cells if not cell.formula and isinstance(cell.value, str)), None))
        items.append((r, signature, label))
    return items


def _col_items(sheet: Sheet, line_id: Callable[[int], int | None], sigs: dict[str, tuple],
               header: HeaderInfo | None = None) -> list[tuple[int, tuple, Any]]:
    """Column signatures over the *matched* rows only; ``line_id`` maps a row to a shared row id."""
    by_col: dict[int, list[tuple[int, int, Cell]]] = defaultdict(list)
    for cell in sheet.cells.values():
        r, c = cell.rc
        rid = line_id(r)
        if rid is not None:
            by_col[c].append((rid, r, cell))
    items = []
    for c in sorted(by_col):
        cells = sorted(by_col[c], key=lambda x: x[0])
        signature = tuple((rid, sigs[cell.ref]) for rid, r, cell in cells)
        if header is not None:
            # The detected header row names the column, wherever that row sits in this version.
            label = header.labels.get(c)
        else:
            first = cells[0][2]
            label = normalize_label(
                first.value if not first.formula and isinstance(first.value, (str, int, float)) else None)
        items.append((c, signature, label))
    return items


def _signatures(sheet: Sheet) -> dict[str, tuple]:
    """One relative-form signature per cell, shared by the row and the column pass."""
    return {ref: _cell_sig(cell, *cell.rc) for ref, cell in sheet.cells.items()}


def align_sheets(sheet_a: Sheet, sheet_b: Sheet) -> SheetAlignment:
    """Align the rows and columns of two versions of a sheet."""
    if _same_content(sheet_a, sheet_b):
        return SheetAlignment()
    sigs_a, sigs_b = _signatures(sheet_a), _signatures(sheet_b)
    rows = align_axis(_row_items(sheet_a, sigs_a), _row_items(sheet_b, sigs_b))
    a_rows = lambda r: r if rows.to_b(r) is not None else None          # noqa: E731
    b_rows = lambda r: rows.b_to_a.get(r) if not rows.identity else r   # noqa: E731
    # Columns are named by their header only if BOTH versions have a detected header; otherwise each side
    # would get its labels from a different source and the labels would not be comparable.
    head_a, head_b = sheet_header(sheet_a), sheet_header(sheet_b)
    both = head_a is not None and head_b is not None
    cols = align_axis(_col_items(sheet_a, a_rows, sigs_a, head_a if both else None),
                      _col_items(sheet_b, b_rows, sigs_b, head_b if both else None))
    return SheetAlignment(rows=rows, cols=cols, sig_a=sigs_a, sig_b=sigs_b)


class WorkbookMapper:
    """Maps a reference in A's coordinates (sheet, row, col) into B's, across all sheets.

    Used to compare formulas: a reference that points at the same line item before and after an
    insertion is the same reference.
    """

    def __init__(self, alignments: dict[str, SheetAlignment], renames: dict[str, str]):
        self.alignments = alignments   # keyed by the sheet name in A
        self.renames = renames         # sheet name in A -> name in B (renamed sheets only)

    @property
    def identity(self) -> bool:
        return not self.renames and all(al.identity for al in self.alignments.values())

    def map_sheet(self, name: str | None) -> str | None:
        return self.renames.get(name, name) if name is not None else None

    def map_cell(self, sheet: str | None, row: int, col: int) -> tuple[int, int]:
        al = self.alignments.get(sheet) if sheet is not None else None
        if al is None:
            return row, col
        return al.rows.map_a(row), al.cols.map_a(col)
