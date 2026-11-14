"""Redline workbook: the new Excel file with the differences painted in, like a git diff.

The output is a copy of file B (the new version) in which

* green    = added (new cells, and cells in inserted rows/columns, and whole new sheets)
* amber    = changed (a cell comment shows what it was before)
* red      = removed (the cell is now empty; a comment shows what was there)
* blue     = only the number format changed
* lavender = rows/columns that moved

plus a first sheet, "Diff summary", that lists every change (with links to the cells) and, when the
file comes from a review, the reviewer's decision on each one.

Things that no longer exist in file B (deleted rows/columns, removed sheets) cannot be painted *in* the
sheet without shifting every formula, so they are listed in red on the summary sheet instead.

Your original files are never modified: this reads them and writes a new file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

from yoraito_model_diff.diff import DiffResult, diff_models
from yoraito_model_diff.parser import Model, parse_file, ref_to_row_col
from yoraito_model_diff.schema import Decision, DiffReport

ADDED, CHANGED, REMOVED, FORMAT, MOVED = "C6EFCE", "FFEB9C", "FFC7CE", "DDEBF7", "E4DFEC"
SUMMARY_TITLE = "Diff summary"
MAX_COMMENTS = 20_000       # a comment per changed cell is useful; 100k of them make a heavy file
MAX_TEXT = 400              # characters of a before/after value shown in the summary
HEADER_ROW = 9

_ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_DECISION_LABEL = {"approved": "Accepted", "rejected": "Rejected", "needs_info": "Query", "skipped": "Skipped"}
_fills: dict[str, PatternFill] = {}


@dataclass
class RedlineStats:
    """What was painted, for the caller to report."""
    painted: dict[str, int] = field(default_factory=lambda: {"added": 0, "changed": 0, "removed": 0,
                                                              "format": 0, "moved": 0})
    listed_only: int = 0         # entries that exist only on the summary sheet (deleted rows, removed sheets...)
    comments: int = 0
    summary_rows: int = 0
    notes: list[str] = field(default_factory=list)


# ----------------------------------------------------------------------------------------- helpers

def _fill(color: str) -> PatternFill:
    if color not in _fills:
        _fills[color] = PatternFill("solid", start_color=color, end_color=color)
    return _fills[color]


def _clean(text: Any, limit: int | None = None) -> str:
    s = _ILLEGAL_XML.sub("", "" if text is None else str(text))
    return s if limit is None or len(s) <= limit else s[:limit] + "…"


def _show(formula: str | None, value: Any, cached: Any = None) -> str:
    """A cell as a person reads it: its formula (and saved result), or its value."""
    if formula:
        return formula if cached is None else f"{formula}   (value: {cached})"
    return "" if value is None else str(value)


def _put_text(ws, row: int, col: int, text: Any, limit: int | None = MAX_TEXT) -> None:
    """Write text that must stay text: a value starting with '=' would otherwise become a live formula."""
    cell = ws.cell(row=row, column=col, value=_clean(text, limit))
    cell.data_type = "s"


def _range_text(kind: str, index: int, count: int) -> str:
    """'Rows 10-12' / 'Row 5' / 'Columns C-D' / 'Column B'."""
    axis = "Row" if kind.startswith("row") else "Column"
    first, last = ((index, index + count - 1) if axis == "Row"
                   else (get_column_letter(index), get_column_letter(index + count - 1)))
    return f"{axis}s {first}-{last}" if count > 1 else f"{axis} {first}"


def _preview_text(preview: list[tuple[str, Any, str | None]], total: int) -> str:
    bits = [f"{cell}: {formula or value}" for cell, value, formula in preview[:6]]
    if total > len(bits):
        bits.append(f"(+{total - len(bits)} more cells)")
    return "; ".join(bits)


def _single_equals(wb: Workbook) -> Workbook:
    """Some files store a formula as `<f>=B1+B2</f>`. openpyxl then reads `==B1+B2` and writes it back with the
    extra "=" kept. Excel tolerates that; Google Sheets shows #ERROR! for every such cell. Keep exactly one."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                value = cell.value
                if cell.data_type == "f" and isinstance(value, str) and value.startswith("=="):
                    cell.value = "=" + value.lstrip("=")
    return wb


def _base_workbook(path_b: Path, model_b: Model) -> Workbook:
    """File B opened for editing (keeps formulas, formats, widths); rebuilt from the parsed model for CSV
    or for a workbook openpyxl cannot reopen."""
    if path_b.suffix.lower() == ".xlsx":
        try:
            return _single_equals(load_workbook(path_b))
        except Exception:  # fall back to the parsed copy rather than fail the export
            pass
    wb = Workbook()
    wb.remove(wb.active)
    for name, sheet in model_b.sheets.items():
        ws = wb.create_sheet(name[:31])
        for cell in sheet.cells.values():
            row, col = cell.rc
            target = ws.cell(row=row, column=col, value=cell.formula or cell.value)
            if cell.number_format:
                target.number_format = cell.number_format
    if not wb.sheetnames:
        wb.create_sheet("Sheet1")
    return wb


class _Painter:
    """Fills cells and attaches before/after comments, within a comment budget."""

    def __init__(self, wb: Workbook, stats: RedlineStats):
        self.wb = wb
        self.stats = stats

    def paint(self, sheet: str, row: int, col: int, color: str, kind: str, note: str | None = None) -> bool:
        if sheet not in self.wb.sheetnames or row < 1 or col < 1:
            return False
        cell = self.wb[sheet].cell(row=row, column=col)
        try:
            cell.fill = _fill(color)
        except Exception:  # e.g. a cell inside a merged range: skip, it is still on the summary sheet
            return False
        self.stats.painted[kind] += 1
        if note and self.stats.comments < MAX_COMMENTS:
            text = _clean(note, 1500)
            if getattr(cell, "comment", None) is not None:
                text += "\n---\n" + _clean(cell.comment.text, 500)
            try:
                comment = Comment(text, "model-diff")
                comment.width, comment.height = 340, 120
                cell.comment = comment
                self.stats.comments += 1
            except Exception:
                pass
        return True


# ---------------------------------------------------------------------------------------- decisions

class _Decisions:
    """The reviewer's decision for each entry, when the stored review matches this comparison."""

    def __init__(self, review: DiffReport | None, diff: DiffResult, model_b: Model, stats: RedlineStats):
        self.by_target: dict[str, Decision] = {}
        self.change_group: dict[str, str] = {}
        self.event_group: dict[int, str] = {}
        self.sheet_group: dict[tuple[str, str], str] = {}
        self.review = None
        if review is None or review.review is None or not review.review.decisions:
            return  # no decisions yet (the normal case now): no Decision column to fill with "Open"
        same = (len(review.changes) == len(diff.cell_changes) and len(review.structure) == len(diff.structure)
                and review.files.b.sha256 == model_b.file_hash)
        if not same:
            stats.notes.append("The review does not match these files, so decisions are not shown.")
            return
        self.review = review
        self.by_target = {d.target: d for d in review.review.decisions}
        for g in review.groups:
            for cid in g.change_ids:
                self.change_group[cid] = g.id
            if g.kind == "event" and g.event is not None:
                self.event_group[g.event] = g.id
            if g.kind == "sheet" and g.sheet_change:
                self.sheet_group[(g.sheet_change, g.sheet)] = g.id

    def _of(self, *targets: str | None) -> Decision | None:
        for t in targets:
            if t and t in self.by_target:
                return self.by_target[t]
        return None

    def for_change(self, i: int) -> Decision | None:
        if not self.review:
            return None
        cid = self.review.changes[i].id
        return self._of(cid, self.change_group.get(cid))

    def for_event(self, i: int) -> Decision | None:
        return self._of(self.event_group.get(i)) if self.review else None

    def for_sheet(self, change: str, sheet: str) -> Decision | None:
        return self._of(self.sheet_group.get((change, sheet))) if self.review else None


# --------------------------------------------------------------------------------------------- main

def write_redline(path_a: str | Path, path_b: str | Path, out_path: str | Path, *,
                  review: DiffReport | None = None,
                  name_a: str | None = None, name_b: str | None = None) -> RedlineStats:
    """Write the highlighted workbook. ``review`` (the stored report with its decisions) adds a Decision column."""
    path_a, path_b = Path(path_a), Path(path_b)
    model_a, model_b = parse_file(path_a), parse_file(path_b)
    diff = diff_models(model_a, model_b)
    stats = RedlineStats()
    wb = _base_workbook(path_b, model_b)
    painter = _Painter(wb, stats)
    decisions = _Decisions(review, diff, model_b, stats)
    name_a, name_b = name_a or path_a.name, name_b or path_b.name

    entries: list[dict] = []   # rows of the summary sheet

    def add(sheet: str, ref: str | None, what: str, before: str, after: str, color: str,
            decision: Decision | None, label: str | None = None) -> None:
        """``ref`` is where the entry lives in file B (a link target); ``label`` is the address to show."""
        entries.append(dict(sheet=sheet, ref=ref, cell=label or ref, what=what, before=before, after=after,
                            color=color, decision=decision))

    renamed_new_to_old = {new: old for old, new in diff.sheets_renamed}

    # -- sheets added / renamed / removed
    for name in diff.sheets_added:
        if name in wb.sheetnames:
            wb[name].sheet_properties.tabColor = ADDED
            for cell in model_b.sheets[name].cells.values():
                painter.paint(name, *cell.rc, ADDED, "added")
        add(name, "A1", "Sheet added", "", f"{len(model_b.sheets[name].cells)} cells", ADDED,
            decisions.for_sheet("added", name))
    for old, new in diff.sheets_renamed:
        if new in wb.sheetnames:
            wb[new].sheet_properties.tabColor = CHANGED
        add(new, "A1", "Sheet renamed", old, new, CHANGED, decisions.for_sheet("renamed", new))
    for name in diff.sheets_removed:
        add(name, None, "Sheet removed", f"{len(model_a.sheets[name].cells)} cells", "(not in the new file)",
            REMOVED, decisions.for_sheet("removed", name))
        stats.listed_only += 1

    # -- rows / columns inserted or moved: tint the cells of file B that sit in them (one pass per sheet)
    row_tint: dict[str, dict[int, tuple[str, str]]] = {}
    col_tint: dict[str, dict[int, tuple[str, str]]] = {}
    for i, ev in enumerate(diff.structure):
        what = _range_text(ev.kind, ev.index, ev.count)
        if ev.kind.endswith("_inserted") or ev.kind.endswith("_moved"):
            inserted = ev.kind.endswith("_inserted")
            color, kind = (ADDED, "added") if inserted else (MOVED, "moved")
            table = row_tint if ev.kind.startswith("row") else col_tint
            for idx in range(ev.index, ev.index + ev.count):
                table.setdefault(ev.sheet, {})[idx] = (color, kind)
            after = _preview_text(ev.preview, ev.affected_cells) if ev.preview else "(blank)"
            if inserted:
                anchor = f"A{ev.index}" if ev.kind.startswith("row") else f"{get_column_letter(ev.index)}1"
                add(ev.sheet, anchor, f"{what} inserted", "", after, ADDED, decisions.for_event(i))
            else:
                src = _range_text(ev.kind, ev.from_index or ev.index, ev.count).split(" ", 1)[1]
                add(ev.sheet, None, f"{what} moved", f"from {src}", f"to {what.split(' ', 1)[1]}", MOVED,
                    decisions.for_event(i))
        else:  # deleted: not in file B, so listed only
            add(ev.sheet, None, f"{what} deleted",
                _preview_text(ev.preview, ev.affected_cells) if ev.preview else "(blank)", "", REMOVED,
                decisions.for_event(i))
            stats.listed_only += 1
    for sheet_name in set(row_tint) | set(col_tint):
        if sheet_name not in model_b.sheets:
            continue
        rows, cols = row_tint.get(sheet_name, {}), col_tint.get(sheet_name, {})
        for cell in model_b.sheets[sheet_name].cells.values():
            r, c = cell.rc
            tint = rows.get(r) or cols.get(c)
            if tint:
                painter.paint(sheet_name, r, c, tint[0], tint[1])

    # -- cell changes (painted last, so a specific change wins over the tint of its row)
    for i, ch in enumerate(diff.cell_changes):
        row, col = ref_to_row_col(ch.cell_ref)
        old_txt = _show(ch.old_formula, ch.old_value, ch.old_cached)
        new_txt = _show(ch.new_formula, ch.new_value, ch.new_cached)
        moved_note = f" (moved from {ch.old_ref})" if ch.old_ref else ""
        link: str | None = ch.cell_ref
        if ch.change_type == "added":
            painter.paint(ch.sheet, row, col, ADDED, "added", f"Added: {new_txt}")
            what, color = "Cell added", ADDED
        elif ch.change_type == "changed":
            painter.paint(ch.sheet, row, col, CHANGED, "changed", f"Before: {old_txt}\nAfter: {new_txt}")
            what, color = f"Cell changed{moved_note}", CHANGED
        elif ch.change_type == "format_changed":
            painter.paint(ch.sheet, row, col, FORMAT, "format",
                          f"Number format: {ch.old_format} -> {ch.new_format}")
            what, color = f"Format changed{moved_note}", FORMAT
            old_txt, new_txt = _clean(ch.old_format), _clean(ch.new_format)
        else:  # removed: show it at the place it had in file B (a blank cell now), if the row/column survived
            old_sheet = renamed_new_to_old.get(ch.sheet, ch.sheet)
            align = diff.alignments.get(old_sheet)
            r_b = align.rows.to_b(row) if align else row
            c_b = align.cols.to_b(col) if align else col
            if r_b is not None and c_b is not None:
                painter.paint(ch.sheet, r_b, c_b, REMOVED, "removed", f"Removed. It was: {old_txt}")
                link = f"{get_column_letter(c_b)}{r_b}"
            else:
                link = None
                stats.listed_only += 1
            what, color = "Cell removed", REMOVED
        add(ch.sheet, link, what, old_txt, new_txt, color, decisions.for_change(i), label=ch.cell_ref)

    _write_summary(wb, entries, stats, diff, name_a, name_b, with_decisions=decisions.review is not None)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return stats


# -------------------------------------------------------------------------------------- summary sheet

def _unique_title(wb: Workbook) -> str:
    title, n = SUMMARY_TITLE, 2
    while title in wb.sheetnames:
        title = f"{SUMMARY_TITLE} ({n})"
        n += 1
    return title


def _write_summary(wb: Workbook, entries: list[dict], stats: RedlineStats, diff: DiffResult,
                   name_a: str, name_b: str, with_decisions: bool) -> None:
    ws = wb.create_sheet(_unique_title(wb), 0)
    bold = Font(bold=True)
    ws["A1"] = "Model diff: changes painted into the new file"
    ws["A1"].font = Font(bold=True, size=14)
    _put_text(ws, 2, 1, f"Before (approved): {name_a}", None)
    _put_text(ws, 3, 1, f"After (new): {name_b}", None)
    ws["A4"] = (f"{diff.cells_added} added · {diff.cells_changed} changed · {diff.cells_removed} removed · "
                f"{diff.cells_format_changed} format · {len(diff.structure)} row/column changes · "
                f"{len(diff.sheets_added) + len(diff.sheets_removed) + len(diff.sheets_renamed)} sheet changes")
    ws["A5"] = ("This is a copy of the NEW file with the differences coloured in; your original files are untouched. "
                "Hover over a coloured cell to see what it was. Deleted rows/columns and removed sheets no longer "
                "exist in the new file, so they are listed here in red.")
    ws["A5"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A5:G5")
    ws.row_dimensions[5].height = 48
    legend = [("Added", ADDED), ("Changed", CHANGED), ("Removed", REMOVED), ("Format only", FORMAT), ("Moved", MOVED)]
    ws.cell(row=7, column=1, value="Colour key").font = bold
    for k, (label, color) in enumerate(legend):
        cell = ws.cell(row=7, column=2 + k, value=label)
        cell.fill = _fill(color)
        cell.alignment = Alignment(horizontal="center")

    headers = ["Sheet", "Cell", "What changed", "Before", "After"] + (["Decision", "Comment"] if with_decisions else [])
    for j, h in enumerate(headers, start=1):
        cell = ws.cell(row=HEADER_ROW, column=j, value=h)
        cell.font = bold
        cell.fill = _fill("D9D9D9")
    link_font = Font(color="0563C1", underline="single")
    wrap = Alignment(wrap_text=True, vertical="top")
    for n, e in enumerate(entries):
        r = HEADER_ROW + 1 + n
        _put_text(ws, r, 1, e["sheet"], 80)
        if e["cell"]:
            _put_text(ws, r, 2, e["cell"], 40)
        if e["ref"] and e["sheet"] in wb.sheetnames:
            c = ws.cell(row=r, column=2)
            c.hyperlink = Hyperlink(ref=c.coordinate, display=c.value,
                                    location="'" + e["sheet"].replace("'", "''") + "'!" + e["ref"])
            c.font = link_font
        _put_text(ws, r, 3, e["what"], 120)
        _put_text(ws, r, 4, e["before"])
        _put_text(ws, r, 5, e["after"])
        if with_decisions:
            d: Decision | None = e["decision"]
            _put_text(ws, r, 6, _DECISION_LABEL.get(d.choice, d.choice) if d else "Open", 40)
            _put_text(ws, r, 7, d.comment if d else "", 300)
        for j in range(1, len(headers) + 1):
            ws.cell(row=r, column=j).fill = _fill(e["color"])
            ws.cell(row=r, column=j).alignment = wrap
    stats.summary_rows = len(entries)
    for letter, width in zip("ABCDEFG", (22, 12, 26, 48, 48, 12, 40)):
        ws.column_dimensions[letter].width = width
    ws.freeze_panes = ws.cell(row=HEADER_ROW + 1, column=1)
    if entries:
        ws.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(headers))}{HEADER_ROW + len(entries)}"
    for sheet in wb.worksheets:
        sheet.sheet_view.tabSelected = False
    ws.sheet_view.tabSelected = True
    wb.active = 0
