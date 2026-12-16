"""The only place a ``DiffReport`` is built.

Web, CLI, MCP and every report format call ``compare_paths`` / ``compare_models`` (or
``build_diff_report`` when they already hold a ``DiffResult``). Nothing else constructs the
result, so the same input always produces the same, identical-shaped output.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl.utils import get_column_letter

from yoraito_model_diff import __version__
from yoraito_model_diff.checks import run_checks
from yoraito_model_diff.diff import PREVIEW_CELLS, CellChange, DiffResult, diff_models
from yoraito_model_diff.diff import _shown as _cell_shown
from yoraito_model_diff.headers import sheet_header
from yoraito_model_diff.labels import address_labels, labels as cell_labels
from yoraito_model_diff.impact import analyze_impact_from_diff
from yoraito_model_diff.parser import Model, parse_file, ref_to_row_col
from yoraito_model_diff.schema import (
    SCALAR,
    Change,
    ChangeGroup,
    DiffReport,
    FileInfo,
    Files,
    Impact,
    NamedRangeChange,
    NamedRangesSection,
    RenamedSheet,
    SheetHeader,
    SheetsSection,
    PreviewCell,
    StructuralChange,
    ValueEffect,
    Summary,
)

HIGH_IMPACT_CELLS = 10  # more dependents than this and the change is flagged high

_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _scalar(value: Any) -> Any:
    """JSON-safe cell value."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _line(kind: str, index: int) -> str:
    """Rows are numbers; columns are letters."""
    return get_column_letter(index) if kind.startswith("column") else str(index)


def _file_info(model: Model, name: str | None) -> FileInfo:
    if model.file_path.startswith("gsheets:"):
        kind, default_name = "gsheets", model.file_path
    else:
        kind = "csv" if model.file_path.lower().endswith(".csv") else "xlsx"
        default_name = Path(model.file_path).name
    return FileInfo(
        name=name or default_name,
        sha256=model.file_hash,
        kind=kind,
        sheets=len(model.sheets),
        cells=sum(len(sheet.cells) for sheet in model.sheets.values()),
        formula_cells=model.formula_cells,
        formula_cells_with_values=model.formula_cells_with_values,
        saved_values=model.saved_values_status,
    )


def _value_warnings(a: FileInfo, b: FileInfo) -> list[str]:
    """Plain-language notices when saved values are missing, so nobody trusts a silent gap."""
    notes = []
    for label, info in (("A", a), ("B", b)):
        if info.saved_values == "missing":
            notes.append(
                f"File {label} ({info.name}) has {info.formula_cells} formulas but no saved values: it was never "
                "calculated in Excel, or it was saved by a tool that does not store results. Values, and cells whose "
                "value moved because of an upstream change, cannot be compared for it. Open it in Excel, save it, "
                "and compare again.")
        elif info.saved_values == "partial":
            notes.append(
                f"File {label} ({info.name}) has saved values for only {info.formula_cells_with_values} of "
                f"{info.formula_cells} formulas, so some value changes may be missing.")
    return notes


def _shown(formula, value, cached):
    """What the cell shows: the saved result for a formula cell, otherwise the constant."""
    return _scalar(cached if formula else value)


def _reason(c: CellChange) -> str:
    """One-word answer to 'why is this cell here?'."""
    if c.change_type == "added":
        return "cell_added"
    if c.change_type == "removed":
        return "cell_removed"
    if c.change_type == "format_changed":
        return "format_only"
    if c.old_formula and c.new_formula:
        value_moved = not (_scalar(c.old_cached) == _scalar(c.new_cached))
        return "formula_and_value" if value_moved else "formula_changed"
    return "value_changed"


def _severity(impact_count: int) -> str:
    return "high" if impact_count > HIGH_IMPACT_CELLS else ("medium" if impact_count else "low")


def _event_severity(affected: int, blank: bool) -> str:
    if blank:
        return "low"
    return "high" if affected > HIGH_IMPACT_CELLS else ("medium" if affected else "low")


def _event_label(e: StructuralChange) -> str:
    axis = "Row" if e.kind.startswith("row") else "Column"
    plural = "s" if e.count > 1 else ""
    action = e.kind.split("_", 1)[1]
    span = e.index if e.count == 1 else f"{e.index}-{_offset(e.kind, e.index, e.count - 1)}"
    label = f"{axis}{plural} {span} {action}"
    if action == "moved":
        frm = e.from_index if e.from_index is None or e.count == 1 \
            else f"{e.from_index}-{_offset(e.kind, e.from_index, e.count - 1)}"
        label += f" (from {frm})"
    return label


def _offset(kind: str, index: str, delta: int) -> str:
    """The last line of a span: rows count, columns move letters (AA follows Z)."""
    if kind.startswith("row"):
        return str(int(index) + delta)
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    n = index
    for _ in range(delta):
        carry = True
        out = []
        for ch in reversed(n):
            if carry:
                if ch == "Z":
                    out.append("A")
                else:
                    out.append(letters[(letters.index(ch) + 1) % 26])
                    carry = False
            else:
                out.append(ch)
        if carry:
            out.append("A")
        n = "".join(reversed(out))
    return n


def _sheet_groups(diff: DiffResult, model_a: Model, model_b: Model) -> list[ChangeGroup]:
    """One group per sheet that was added, removed or renamed: the reviewer must see and decide each."""
    def preview(sheet) -> list[PreviewCell]:
        cells = sorted(sheet.cells.values(), key=lambda c: c.rc)[:PREVIEW_CELLS]
        return [PreviewCell(cell=c.ref, value=_scalar(_cell_shown(c)), formula=c.formula) for c in cells]

    out: list[ChangeGroup] = []
    for name in diff.sheets_added:
        sheet = model_b.sheets[name]
        out.append(ChangeGroup(id="", kind="sheet", sheet=name, label=f"Sheet '{name}' added", sheet_change="added",
                               cells=len(sheet.cells), preview=preview(sheet), severity="medium"))
    for name in diff.sheets_removed:
        sheet = model_a.sheets[name]
        out.append(ChangeGroup(id="", kind="sheet", sheet=name, label=f"Sheet '{name}' removed", sheet_change="removed",
                               cells=len(sheet.cells), preview=preview(sheet), severity="high"))
    for old, new in diff.sheets_renamed:
        out.append(ChangeGroup(id="", kind="sheet", sheet=new, label=f"Sheet '{old}' renamed to '{new}'",
                               sheet_change="renamed", cells=len(model_b.sheets[new].cells), severity="low"))
    return out


def _groups(changes: list[Change], structure: list[StructuralChange],
            sheet_groups: list[ChangeGroup] | None = None) -> list[ChangeGroup]:
    """Rows with several edits are one group; single edits stand alone; every structural event and every
    sheet-level change is a group (so the list a reviewer works through accounts for the whole total)."""
    by_sheet_rows: dict[tuple[str, int], list[Change]] = {}
    singles: list[ChangeGroup] = []
    for c in changes:
        peers = by_sheet_rows.setdefault((c.sheet, c.row), [])
        peers.append(c)
    positions = {c.id: i for i, c in enumerate(changes)}
    groups: list[ChangeGroup] = []
    emitted: set[tuple[str, int]] = set()
    for c in changes:
        key = (c.sheet, c.row)
        if key in emitted:
            continue
        peers = by_sheet_rows[key]
        if len(peers) >= 2:
            emitted.add(key)
            groups.append(ChangeGroup(
                id=f"g{len(groups) + 1}", kind="row", sheet=c.sheet, label=f"Row {c.row}",
                index=str(c.row), change_ids=[p.id for p in peers],
                severity=max((p.severity for p in peers), key=lambda s: _SEVERITY_RANK[s])))
        else:
            groups.append(ChangeGroup(
                id=f"g{len(groups) + 1}", kind="single", sheet=c.sheet, label=c.cell,
                change_ids=[c.id], severity=c.severity))
            emitted.add(key)
    event_groups = []
    for i, e in enumerate(structure):
        event_groups.append(ChangeGroup(
            id=f"g{len(groups) + len(event_groups) + 1}", kind="event", sheet=e.sheet,
            label=_event_label(e), event=i, severity=e.severity))
    sheet_level = []
    for g in sheet_groups or []:
        g.id = f"g{len(groups) + len(event_groups) + len(sheet_level) + 1}"
        sheet_level.append(g)

    def _position(g: ChangeGroup) -> int:
        if g.change_ids:
            return positions[g.change_ids[0]]
        if g.kind == "sheet":
            return len(positions) + len(structure) + sheet_level.index(g)
        return len(positions) + (g.event or 0)

    return sorted(groups + event_groups + sheet_level, key=lambda g: (_SEVERITY_RANK[g.severity], _position(g)))


def build_diff_report(
    diff: DiffResult,
    model_a: Model,
    model_b: Model,
    *,
    name_a: str | None = None,
    name_b: str | None = None,
    with_impact: bool = True,
) -> DiffReport:
    old_name = {new: old for old, new in diff.sheets_renamed}

    def _sheet_for(sheet: str, removed: bool):
        """The sheet the address refers to: file A for a removed cell (under its old name), else file B."""
        if removed:
            return model_a.sheets.get(old_name.get(sheet, sheet))
        return model_b.sheets.get(sheet)

    changes = []
    for i, c in enumerate(diff.cell_changes, start=1):
        row, col = ref_to_row_col(c.cell_ref)
        row_label, col_label = cell_labels(_sheet_for(c.sheet, c.change_type == "removed"), row, col)
        changes.append(Change(
            id=f"c{i}",
            sheet=c.sheet,
            cell=c.cell_ref,
            row=row,
            col=col,
            type=c.change_type,
            reason=_reason(c),
            old_value=_shown(c.old_formula, c.old_value, c.old_cached),
            new_value=_shown(c.new_formula, c.new_value, c.new_cached),
            old_formula=c.old_formula,
            new_formula=c.new_formula,
            old_format=c.old_format,
            new_format=c.new_format,
            old_cell=c.old_ref,
            row_label=row_label,
            col_label=col_label,
        ))

    impact = []
    impact_of: dict[tuple[str, str], int] = {}
    if with_impact:
        for r in analyze_impact_from_diff(model_b, diff):
            impact.append(Impact(
                sheet=r.sheet,
                cell=r.cell_ref,
                direct_dependents=r.direct_dependents,
                all_dependents=r.all_dependents,
                impact_count=r.impact_count,
                is_high_impact=r.is_high_impact,
                impact_chain=r.impact_chain,
                labels=address_labels(model_b, [f"{r.sheet}!{r.cell_ref}", *r.all_dependents]),
            ))
            impact_of[(r.sheet, r.cell_ref)] = r.impact_count
    for c in changes:
        c.impact_count = impact_of.get((c.sheet, c.cell), 0)
        c.severity = _severity(c.impact_count)

    structure = [
        StructuralChange(
            kind=e.kind, sheet=e.sheet, index=_line(e.kind, e.index),
            from_index=_line(e.kind, e.from_index) if e.from_index is not None else None,
            count=e.count, affected_cells=e.affected_cells, blank=e.blank, range=e.range,
            severity=_event_severity(e.affected_cells, e.blank),
            preview=[PreviewCell(cell=c, value=_scalar(v), formula=f) for c, v, f in e.preview])
        for e in diff.structure
    ]

    effects = []
    for e in diff.value_effects:
        row, col = ref_to_row_col(e.cell_ref)
        row_label, col_label = cell_labels(_sheet_for(e.sheet, False), row, col)
        effects.append(ValueEffect(sheet=e.sheet, cell=e.cell_ref, row=row, col=col, formula=e.formula,
                                   old_value=_scalar(e.old_value), new_value=_scalar(e.new_value),
                                   row_label=row_label, col_label=col_label))

    checks = run_checks(model_a, model_b, diff)
    headers = _headers(model_a, model_b, diff)
    file_a, file_b = _file_info(model_a, name_a), _file_info(model_b, name_b)
    return DiffReport(
        engine_version=__version__,
        files=Files(a=file_a, b=file_b),
        summary=Summary(
            total_changes=diff.total_changes,
            cells_changed=diff.cells_changed,
            cells_added=diff.cells_added,
            cells_removed=diff.cells_removed,
            cells_format_changed=diff.cells_format_changed,
            value_effects=len(effects),
            high_impact=sum(1 for c in changes if c.severity == "high"),
            checks_failed=len(checks),
            sheets_added=len(diff.sheets_added),
            sheets_removed=len(diff.sheets_removed),
            sheets_renamed=len(diff.sheets_renamed),
        ),
        sheets=SheetsSection(
            added=diff.sheets_added,
            removed=diff.sheets_removed,
            renamed=[RenamedSheet(old=o, new=n) for o, n in diff.sheets_renamed],
            unchanged=diff.sheets_unchanged,
        ),
        named_ranges=NamedRangesSection(
            added=diff.named_ranges_added,
            removed=diff.named_ranges_removed,
            changed=[NamedRangeChange(name=n, old_ref=o, new_ref=r) for n, o, r in diff.named_ranges_changed],
        ),
        changes=changes,
        structure=structure,
        groups=_groups(changes, structure, _sheet_groups(diff, model_a, model_b)),
        value_effects=effects,
        impact=impact,
        checks=checks,
        headers=headers,
        warnings=_value_warnings(file_a, file_b),
    )


def _headers(model_a: Model, model_b: Model, diff: DiffResult) -> list[SheetHeader]:
    """The header row detected on each compared sheet (same-name sheets, then renamed ones)."""
    pairs = [(name, name) for name in diff.sheets_unchanged] + list(diff.sheets_renamed)
    out = []
    for old, new in pairs:
        ha, hb = sheet_header(model_a.sheets[old]), sheet_header(model_b.sheets[new])
        if ha is not None or hb is not None:
            out.append(SheetHeader(sheet=new, row_a=ha.row if ha else None, row_b=hb.row if hb else None))
    return out


def compare_models(
    model_a: Model,
    model_b: Model,
    *,
    name_a: str | None = None,
    name_b: str | None = None,
    with_impact: bool = True,
) -> DiffReport:
    return build_diff_report(
        diff_models(model_a, model_b), model_a, model_b,
        name_a=name_a, name_b=name_b, with_impact=with_impact,
    )


def compare_paths(
    path_a: str | Path,
    path_b: str | Path,
    *,
    name_a: str | None = None,
    name_b: str | None = None,
    with_impact: bool = True,
) -> DiffReport:
    """Parse two files (with the shared resource limits) and compare them."""
    return compare_models(parse_file(path_a), parse_file(path_b),
                          name_a=name_a, name_b=name_b, with_impact=with_impact)
