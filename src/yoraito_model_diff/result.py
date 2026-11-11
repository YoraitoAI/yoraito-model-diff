"""The only place a ``DiffReport`` is built.

Web, CLI, MCP and every report format call ``compare_paths`` / ``compare_models`` (or
``build_diff_report`` when they already hold a ``DiffResult``). Nothing else constructs the
result, so the same input always produces the same, identical-shaped output.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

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
    StructuralChange,
    Summary,
)


def _scalar(value: Any) -> Any:
    """JSON-safe cell value."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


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
    )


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
            old_value=_scalar(c.old_value),
            new_value=_scalar(c.new_value),
            old_formula=c.old_formula,
            new_formula=c.new_formula,
            old_format=c.old_format,
            new_format=c.new_format,
        ))

    structure = []
    if diff.shifted:
        for rs in diff.shifted.row_shifts:
            structure.append(StructuralChange(kind=f"row_{rs.shift_type}", sheet=rs.sheet, index=str(rs.row_number),
                                              count=rs.count, affected_cells=rs.affected_cells))
        for cs in diff.shifted.col_shifts:
            structure.append(StructuralChange(kind=f"column_{cs.shift_type}", sheet=cs.sheet, index=cs.col_letter,
                                              count=cs.count, affected_cells=cs.affected_cells))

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

    return DiffReport(
        engine_version=__version__,
        files=Files(a=_file_info(model_a, name_a), b=_file_info(model_b, name_b)),
        summary=Summary(
            total_changes=diff.total_changes,
            cells_changed=diff.cells_changed,
            cells_added=diff.cells_added,
            cells_removed=diff.cells_removed,
            cells_format_changed=diff.cells_format_changed,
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
        impact=impact,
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
