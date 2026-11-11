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
from yoraito_model_diff.diff import DiffResult, diff_models
from yoraito_model_diff.impact import analyze_impact_from_diff
from yoraito_model_diff.parser import Model, parse_file, ref_to_row_col
from yoraito_model_diff.schema import (
    Change,
    DiffReport,
    FileInfo,
    Files,
    Impact,
    NamedRangeChange,
    NamedRangesSection,
    RenamedSheet,
    SheetsSection,
    PreviewCell,
    StructuralChange,
    ValueEffect,
    Summary,
)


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


def build_diff_report(
    diff: DiffResult,
    model_a: Model,
    model_b: Model,
    *,
    name_a: str | None = None,
    name_b: str | None = None,
    with_impact: bool = True,
) -> DiffReport:
    changes = []
    for i, c in enumerate(diff.cell_changes, start=1):
        row, col = ref_to_row_col(c.cell_ref)
        changes.append(Change(
            id=f"c{i}",
            sheet=c.sheet,
            cell=c.cell_ref,
            row=row,
            col=col,
            type=c.change_type,
            old_value=_shown(c.old_formula, c.old_value, c.old_cached),
            new_value=_shown(c.new_formula, c.new_value, c.new_cached),
            old_formula=c.old_formula,
            new_formula=c.new_formula,
            old_format=c.old_format,
            new_format=c.new_format,
            old_cell=c.old_ref,
        ))

    structure = [
        StructuralChange(
            kind=e.kind, sheet=e.sheet, index=_line(e.kind, e.index),
            from_index=_line(e.kind, e.from_index) if e.from_index is not None else None,
            count=e.count, affected_cells=e.affected_cells, blank=e.blank, range=e.range,
            preview=[PreviewCell(cell=c, value=_scalar(v), formula=f) for c, v, f in e.preview])
        for e in diff.structure
    ]

    impact = []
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
            ))

    effects = []
    for e in diff.value_effects:
        row, col = ref_to_row_col(e.cell_ref)
        effects.append(ValueEffect(sheet=e.sheet, cell=e.cell_ref, row=row, col=col, formula=e.formula,
                                   old_value=_scalar(e.old_value), new_value=_scalar(e.new_value)))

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
        value_effects=effects,
        impact=impact,
        warnings=_value_warnings(file_a, file_b),
    )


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
