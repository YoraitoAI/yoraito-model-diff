"""MCP server for yoraito-model-diff.

Exposes diff operations as MCP tools for AI agents (Claude, Cursor, OpenCode).
Run with: python -m yoraito_model_diff.mcp_server
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.formula import summarize_formula_change
from yoraito_model_diff.impact import analyze_impact
from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.report import generate_markdown, generate_html, generate_json, write_report
from yoraito_model_diff.shifted import detect_shifts, summarize_shifts
from yoraito_model_diff.version import save_version, list_versions, diff_versions, VersionHistory, default_db_path
from yoraito_model_diff.gsheets import parse_google_sheet_from_env
from yoraito_model_diff.errors import ModelDiffError, internal_error_message, new_reference
from yoraito_model_diff.log import configure_logging, get_logger

mcp = MCPServer("yoraito-model-diff")
log = get_logger("mcp")


def _safe(fn):
    """Tool errors reach the agent as safe messages only (no paths, exception text or traces)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ModelDiffError as e:
            # ToolError is the one exception type whose message the SDK passes to the agent;
            # anything else is masked as "Error executing tool ...".
            raise ToolError(e.message) from None
        except ToolError:
            raise
        except Exception:
            ref = new_reference()
            log.error("internal_error ref=%s tool=%s", ref, fn.__name__, exc_info=True)
            raise ToolError(internal_error_message(ref)) from None
    return wrapper


@mcp.tool()
@_safe
def modeldiff_compare(file_a: str, file_b: str) -> str:
    """Diff two Excel/CSV financial models and return a summary of changes.

    Args:
        file_a: Path to the first model file (.xlsx, .csv)
        file_b: Path to the second model file (.xlsx, .csv)

    Returns:
        JSON string with diff summary: cells changed/added/removed, sheets, named ranges.
    """
    model_a = parse_file(file_a)
    model_b = parse_file(file_b)
    result = diff_models(model_a, model_b)

    data = {
        "file_a": file_a,
        "file_b": file_b,
        "summary": {
            "total_changes": result.total_changes,
            "cells_changed": result.cells_changed,
            "cells_added": result.cells_added,
            "cells_removed": result.cells_removed,
            "cells_format_changed": result.cells_format_changed,
        },
        "sheets": {
            "added": result.sheets_added,
            "removed": result.sheets_removed,
            "unchanged": result.sheets_unchanged,
        },
        "named_ranges": {
            "added": result.named_ranges_added,
            "removed": result.named_ranges_removed,
            "changed": [{"name": n, "old_ref": o, "new_ref": n2} for n, o, n2 in result.named_ranges_changed],
        },
        "changes": [
            {
                "sheet": c.sheet,
                "cell": c.cell_ref,
                "type": c.change_type,
                "old_value": _json_safe(c.old_value),
                "new_value": _json_safe(c.new_value),
                "old_formula": c.old_formula,
                "new_formula": c.new_formula,
            }
            for c in result.cell_changes[:200]
        ],
    }
    return json.dumps(data, indent=2, default=str)


@mcp.tool()
@_safe
def modeldiff_summary(file_a: str, file_b: str, ai: bool = False) -> str:
    """Get a summary of changes between two models, optionally with AI explanation.

    Args:
        file_a: Path to the first model file
        file_b: Path to the second model file
        ai: Whether to generate an AI-powered plain-English summary

    Returns:
        Text summary of changes. If ai=True, includes AI-generated explanation.
    """
    model_a = parse_file(file_a)
    model_b = parse_file(file_b)
    result = diff_models(model_a, model_b)

    lines = []
    lines.append(f"File A: {file_a}")
    lines.append(f"File B: {file_b}")
    lines.append(f"Total changes: {result.total_changes}")
    lines.append(f"  Cells changed: {result.cells_changed}")
    lines.append(f"  Cells added: {result.cells_added}")
    lines.append(f"  Cells removed: {result.cells_removed}")
    if result.cells_format_changed:
        lines.append(f"  Format changed: {result.cells_format_changed}")

    if result.sheets_added:
        lines.append(f"Sheets added: {', '.join(result.sheets_added)}")
    if result.sheets_removed:
        lines.append(f"Sheets removed: {', '.join(result.sheets_removed)}")

    # Formula changes
    formula_changes = []
    for change in result.cell_changes:
        if change.old_formula or change.new_formula:
            formula_changes.append(change)
    if formula_changes:
        lines.append(f"\nFormula changes: {len(formula_changes)}")
        for fc in formula_changes[:10]:
            lines.append(f"  {fc.sheet}!{fc.cell_ref}: {fc.change_type}")

    # Shifted references
    all_shifts = []
    for sheet_name in model_a.sheets:
        if sheet_name in model_b.sheets:
            shift_result = detect_shifts(model_a.sheets[sheet_name], model_b.sheets[sheet_name])
            all_shifts.extend(shift_result.row_shifts)
            all_shifts.extend(shift_result.col_shifts)
    if all_shifts:
        lines.append(f"\nShifted references: {len(all_shifts)}")
        for s in all_shifts[:5]:
            lines.append(f"  {s}")

    if ai:
        try:
            summary = generate_ai_summary(result)
            lines.append(f"\n--- AI Summary ---\n{summary}")
        except Exception as e:
            lines.append(f"\n(AI summary unavailable: {e})")

    return "\n".join(lines)


@mcp.tool()
@_safe
def modeldiff_impact(file_a: str, file_b: str, sheet: str, cell: str) -> str:
    """Get impact analysis for a changed cell — which downstream cells are affected.

    Args:
        file_a: Path to the first model file
        file_b: Path to the second model file
        sheet: Sheet name containing the changed cell
        cell: Cell reference (e.g., "B12")

    Returns:
        JSON with list of downstream dependents and their formulas.
    """
    model_a = parse_file(file_a)
    model_b = parse_file(file_b)
    result = diff_models(model_a, model_b)

    from yoraito_model_diff.impact import analyze_impact
    changed_cells = [(sheet, cell, "changed")]
    results = analyze_impact(model_b, changed_cells)
    if results:
        r = results[0]
        impact = {
            "sheet": r.sheet,
            "cell": r.cell_ref,
            "direct_dependents": r.direct_dependents,
            "all_dependents": r.all_dependents,
            "impact_count": r.impact_count,
            "is_high_impact": r.is_high_impact,
            "impact_chain": r.impact_chain,
        }
    else:
        impact = {"sheet": sheet, "cell": cell, "dependents": []}
    return json.dumps(impact, indent=2, default=str)


@mcp.tool()
@_safe
def modeldiff_export(file_a: str, file_b: str, format: str = "markdown", output_path: str = "") -> str:
    """Export a diff report to a file.

    Args:
        file_a: Path to the first model file
        file_b: Path to the second model file
        format: Output format: markdown, html, json, pdf, console
        output_path: Path to write the report. If empty, returns content directly.

    Returns:
        The report content (for console/markdown/json) or confirmation message.
    """
    model_a = parse_file(file_a)
    model_b = parse_file(file_b)
    result = diff_models(model_a, model_b)

    if format == "console":
        return generate_markdown(result)  # console as markdown for MCP

    if not output_path:
        if format == "markdown":
            return generate_markdown(result)
        elif format == "html":
            return generate_html(result)
        elif format == "json":
            return generate_json(result)
        else:
            return generate_markdown(result)

    write_report(result, output_path, format)
    return f"Report written to {output_path}"


@mcp.tool()
@_safe
def modeldiff_version(file_path: str, message: str = "", author: str = "mcp-agent", branch: str = "main") -> str:
    """Save a version of a model for version history tracking.

    Args:
        file_path: Path to the model file
        message: Version message/description
        author: Author name
        branch: Branch name (default: main)

    Returns:
        Version ID and metadata.
    """
    version = save_version(file_path, message, author, branch=branch)
    return json.dumps({
        "version_id": version.version_id,
        "file_path": version.file_path,
        "file_hash": version.file_hash,
        "message": version.message,
        "author": version.author,
        "branch": version.branch,
        "created_at": str(version.created_at),
    }, indent=2)


@mcp.tool()
@_safe
def modeldiff_rollback(file_path: str, version_id: str, branch: str = "main") -> str:
    """Rollback a model to a previous version.

    Args:
        file_path: Path to the model file
        version_id: Version ID to rollback to
        branch: Branch name (default: main)

    Returns:
        New version ID after rollback.
    """
    db_path = default_db_path(file_path)
    vh = VersionHistory(file_path=file_path, db_path=db_path)
    version = vh.rollback(version_id, branch)
    vh.close()
    return json.dumps({
        "rolled_back_to": version_id,
        "new_version_id": version.version_id,
        "message": version.message,
        "note": "History updated only; the file on disk was not changed.",
    }, indent=2)


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)



@mcp.tool()
@_safe
def modeldiff_compare_sheets(url_a: str, url_b: str) -> str:
    """Diff two Google Sheets and return a summary of changes.

    Authenticated access (private sheets) is configured on the server with the
    YORAITO_GOOGLE_CREDENTIALS environment variable, not per call.

    Args:
        url_a: URL or ID of the first Google Sheet
        url_b: URL or ID of the second Google Sheet

    Returns:
        JSON string with diff summary.
    """
    model_a = parse_google_sheet_from_env(url_a)
    model_b = parse_google_sheet_from_env(url_b)

    result = diff_models(model_a, model_b)

    data = {
        "url_a": url_a,
        "url_b": url_b,
        "summary": {
            "total_changes": result.total_changes,
            "cells_changed": result.cells_changed,
            "cells_added": result.cells_added,
            "cells_removed": result.cells_removed,
            "cells_format_changed": result.cells_format_changed,
        },
        "sheets": {
            "added": result.sheets_added,
            "removed": result.sheets_removed,
            "unchanged": result.sheets_unchanged,
        },
        "changes": [
            {
                "sheet": c.sheet,
                "cell": c.cell_ref,
                "type": c.change_type,
                "old_value": _json_safe(c.old_value),
                "new_value": _json_safe(c.new_value),
            }
            for c in result.cell_changes[:200]
        ],
    }
    return json.dumps(data, indent=2, default=str)



def main():
    """Run the MCP server over stdio."""
    configure_logging()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
