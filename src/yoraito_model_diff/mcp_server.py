"""MCP server for yoraito-model-diff.

Exposes diff operations as MCP tools for AI agents (Claude, Cursor, OpenCode).
Run with: python -m yoraito_model_diff.mcp_server

Every tool renders from the one result object (``schema.DiffReport``); nothing here builds its own JSON.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.errors import ModelDiffError, internal_error_message, new_reference
from yoraito_model_diff.gsheets import parse_google_sheet_from_env
from yoraito_model_diff.impact import impact_for_cell
from yoraito_model_diff.log import configure_logging, get_logger
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.report import generate_console, generate_html, generate_json, generate_markdown, write_report
from yoraito_model_diff.result import compare_models, compare_paths
from yoraito_model_diff.schema import DiffReport
from yoraito_model_diff.source import hosted, local_path, model_file
from yoraito_model_diff.version import VersionHistory, default_db_path, save_version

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


def _as_json(report: DiffReport, max_changes: int) -> str:
    """The result as JSON; very long change lists are cut (and the cut is stated in ``warnings``)."""
    if len(report.changes) > max_changes:
        report = report.model_copy(update={
            "changes": report.changes[:max_changes],
            "warnings": report.warnings + [f"Only the first {max_changes} of {len(report.changes)} changes are included."],
        })
    return report.model_dump_json(indent=2)


@_safe
def modeldiff_compare(file_a: str, file_b: str, max_changes: int = 200) -> str:
    """Diff two Excel/CSV financial models and return the result (schema in docs/result.schema.json).

    Args:
        file_a: Path to the first (before) model file (.xlsx, .csv)
        file_b: Path to the second (after) model file (.xlsx, .csv)
        max_changes: Include at most this many cell changes (the summary always covers all of them)

    Returns:
        JSON: summary, sheets, named ranges, changes, impact, checks, warnings.
    """
    with model_file(file_a) as path_a, model_file(file_b) as path_b:
        return _as_json(compare_paths(path_a, path_b), max_changes)


@_safe
def modeldiff_compare_folder(folder: str, max_changes: int = 200) -> str:
    """Compare the two model files in a folder: the older one is the before, the newer the after.

    This is the easiest form for a person: put the two versions in one folder and name the folder.

    Args:
        folder: Folder holding exactly two .xlsx or .csv files
        max_changes: Include at most this many cell changes

    Returns:
        JSON in the same schema as modeldiff_compare.
    """
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ModelDiffError("The folder was not found.")
    files = [path for path in root.iterdir()
             if path.is_file() and path.suffix.lower() in (".xlsx", ".csv") and not path.name.startswith("~$")]
    files.sort(key=lambda path: (path.stat().st_mtime, path.name))
    if len(files) != 2:
        names = ", ".join(path.name for path in files) or "none"
        raise ModelDiffError(f"Put exactly two .xlsx or .csv files in the folder; found {len(files)}: {names}.")
    with model_file(str(files[0])) as path_a, model_file(str(files[1])) as path_b:
        return _as_json(compare_paths(path_a, path_b), max_changes)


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
    with model_file(file_a) as path_a, model_file(file_b) as path_b:
        report = compare_paths(path_a, path_b)
    text = generate_console(report, show_formulas=True, show_shifts=True)
    if ai:
        text += "\n\n--- AI Summary ---\n" + generate_ai_summary(report)
    return text


@_safe
def modeldiff_impact(file_a: str, file_b: str, sheet: str, cell: str) -> str:
    """Get impact analysis for a changed cell: which downstream cells are affected (in file B).

    Args:
        file_a: Path to the first model file (kept for compatibility; the dependency graph is built from file B)
        file_b: Path to the second model file
        sheet: Sheet name containing the changed cell
        cell: Cell reference (e.g., "B12")

    Returns:
        JSON with the downstream dependents of the cell.
    """
    with model_file(file_b) as path_b:
        return impact_for_cell(parse_file(path_b), sheet, cell).model_dump_json(indent=2)


@_safe
def modeldiff_export(file_a: str, file_b: str, format: str = "markdown", output_path: str = "") -> str:
    """Export a diff report.

    Args:
        file_a: Path to the first model file
        file_b: Path to the second model file
        format: Output format: markdown, html, json, pdf, console
        output_path: Path to write the report. If empty, returns content directly.

    Returns:
        The report content (when output_path is empty and the format is text) or a confirmation message.
    """
    with model_file(file_a) as path_a, model_file(file_b) as path_b:
        report = compare_paths(path_a, path_b)
    generators = {"markdown": generate_markdown, "html": generate_html, "json": generate_json,
                  "console": generate_console}
    if not output_path:
        return generators.get(format, generate_markdown)(report)
    if hosted():
        raise ModelDiffError("A hosted server returns the report instead of writing a file; leave output_path empty.")
    write_report(report, output_path, format)
    return f"Report written to {output_path}"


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
    version = save_version(str(local_path(file_path)), message, author, branch=branch)
    return json.dumps({
        "version_id": version.version_id,
        "file_path": version.file_path,
        "file_hash": version.file_hash,
        "message": version.message,
        "author": version.author,
        "branch": version.branch,
        "created_at": str(version.created_at),
    }, indent=2)


@_safe
def modeldiff_rollback(file_path: str, version_id: str, branch: str = "main") -> str:
    """Rollback a model's version history to a previous version.

    Args:
        file_path: Path to the model file
        version_id: Version ID to rollback to
        branch: Branch name (default: main)

    Returns:
        New version ID after rollback.
    """
    path = local_path(file_path)
    vh = VersionHistory(file_path=str(path), db_path=default_db_path(path))
    try:
        version = vh.rollback(version_id, branch)
    finally:
        vh.close()
    return json.dumps({
        "rolled_back_to": version_id,
        "new_version_id": version.version_id,
        "message": version.message,
        "note": "History updated only; the file on disk was not changed.",
    }, indent=2)


@_safe
def modeldiff_compare_sheets(url_a: str, url_b: str, max_changes: int = 200) -> str:
    """Diff two Google Sheets and return the result.

    Authenticated access (private sheets) is configured on the server with the
    YORAITO_GOOGLE_CREDENTIALS environment variable, not per call.

    Args:
        url_a: URL or ID of the first Google Sheet
        url_b: URL or ID of the second Google Sheet
        max_changes: Include at most this many cell changes

    Returns:
        JSON in the same schema as modeldiff_compare.
    """
    report = compare_models(parse_google_sheet_from_env(url_a), parse_google_sheet_from_env(url_b))
    return _as_json(report, max_changes)


READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
READ_ONLY_WEB = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, openWorldHint=False)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)


def add_tools(server) -> None:
    """Add the modeldiff_* tools to an MCPServer or a yoraito-mcp pack server."""
    server.tool(name="modeldiff_compare", annotations=READ_ONLY)(modeldiff_compare)
    server.tool(name="modeldiff_compare_folder", annotations=READ_ONLY)(modeldiff_compare_folder)
    server.tool(name="modeldiff_summary", annotations=READ_ONLY)(modeldiff_summary)
    server.tool(name="modeldiff_impact", annotations=READ_ONLY)(modeldiff_impact)
    server.tool(name="modeldiff_export", annotations=WRITE)(modeldiff_export)
    server.tool(name="modeldiff_version", annotations=WRITE)(modeldiff_version)
    server.tool(name="modeldiff_rollback", annotations=DESTRUCTIVE)(modeldiff_rollback)
    server.tool(name="modeldiff_compare_sheets", annotations=READ_ONLY_WEB)(modeldiff_compare_sheets)


def _skill_path() -> Path:
    """The skill next to the module in a wheel, or in skills/ in a source checkout."""
    packaged = Path(__file__).with_name("skill.md")
    if packaged.is_file():
        return packaged
    return Path(__file__).resolve().parents[2] / "skills" / "yoraito-model-diff.md"


def build_server() -> MCPServer:
    """A standalone MCP server with the modeldiff_* tools."""
    server = MCPServer("yoraito-model-diff")
    add_tools(server)
    return server


def register(server, context) -> None:
    """yoraito-mcp pack (entry point ``yoraito.mcp_packs: modeldiff``)."""
    add_tools(server)
    server.skill(_skill_path())


mcp = MCPServer("yoraito-model-diff")
add_tools(mcp)


def main():
    """Run the MCP server over stdio."""
    configure_logging()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
