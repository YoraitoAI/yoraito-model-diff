"""AI summary: generate plain-English explanation of diff results."""

from __future__ import annotations

from typing import Callable

from yoraito_model_diff.schema import DiffReport
from yoraito_model_diff.formula import compare_formulas, summarize_formula_change
from yoraito_model_diff.log import get_logger

log = get_logger("ai")


SYSTEM_PROMPT = """You are a financial model reviewer. Given a diff between two versions of a financial model (Excel workbook), explain what changed in plain English.

Rules:
1. Focus on the most impactful changes (values, formulas, structure).
2. Group related changes together.
3. Highlight assumptions that changed (growth rates, margins, etc.).
4. Note any formula changes that could affect calculations.
5. Be concise — 3-5 bullet points maximum.
6. Do not invent numbers. Only use numbers from the diff.
7. If the diff is empty, say "No changes detected."
"""


def build_diff_summary(report: DiffReport) -> str:
    """Text summary of the result for LLM consumption."""
    lines = [
        f"File A: {report.files.a.name}",
        f"File B: {report.files.b.name}",
        f"Total changes: {report.summary.total_changes}",
        f"  Cells changed: {report.summary.cells_changed}",
        f"  Cells added: {report.summary.cells_added}",
        f"  Cells removed: {report.summary.cells_removed}",
    ]
    if report.summary.cells_format_changed:
        lines.append(f"  Format changed: {report.summary.cells_format_changed}")
    lines.append("")

    if report.sheets.added:
        lines.append(f"Sheets added: {', '.join(report.sheets.added)}")
    if report.sheets.removed:
        lines.append(f"Sheets removed: {', '.join(report.sheets.removed)}")
    if report.summary.high_impact:
        lines.append(f"High-impact changes (10+ downstream cells depend on them): {report.summary.high_impact}")
    lines.append("")

    if report.structure:
        lines.append("Structure:")
        lines += [f"  {x.sheet}: {x.kind}, at {x.index} x{getattr(x, 'count', 1)}" for x in report.structure]
        lines.append("")

    if report.checks:
        lines.append("Checks (review before trusting the result):")
        lines += [f"  [{c.severity}] {c.message}" for c in report.checks]
        lines.append("")

    by_sheet: dict[str, list] = {}
    for change in report.changes:
        by_sheet.setdefault(change.sheet, []).append(change)

    for sheet, changes in by_sheet.items():
        lines.append(f"Sheet: {sheet}")
        for change in changes[:20]:
            if change.type == "changed":
                old = change.old_value if change.old_value is not None else change.old_formula
                new = change.new_value if change.new_value is not None else change.new_formula
                line = f"  {change.cell}: {old!r} -> {new!r}"
                if change.old_formula or change.new_formula:
                    fc = compare_formulas(change.old_formula, change.new_formula)
                    if fc:
                        line += f"  (formula: {summarize_formula_change(fc)})"
                lines.append(line)
            elif change.type == "added":
                lines.append(f"  {change.cell}: + {(change.new_value if change.new_value is not None else change.new_formula)!r}")
            elif change.type == "removed":
                lines.append(f"  {change.cell}: - {(change.old_value if change.old_value is not None else change.old_formula)!r}")
        if len(changes) > 20:
            lines.append(f"  ... and {len(changes) - 20} more changes")
        lines.append("")
    return "\n".join(lines)


def generate_ai_summary(report: DiffReport, llm_call: Callable[[str, str], str] | None = None) -> str:
    """Generate an AI summary of the diff.

    Args:
        report: The result to summarize
        llm_call: A callable that takes (system_prompt, user_prompt) and returns a string.
                  If None, returns a basic summary without AI.

    Returns:
        A plain-English summary of the changes.
    """
    if report.summary.total_changes == 0:
        return "No changes detected between the two files."

    diff_text = build_diff_summary(report)

    if llm_call is None:
        # Try to get LLM from environment
        from yoraito_model_diff.llm import get_llm_call
        llm_call = get_llm_call()

    if llm_call is None:
        # Fallback: basic summary without AI
        return _basic_summary(report)

    try:
        return llm_call(SYSTEM_PROMPT, diff_text)
    except Exception as e:
        log.warning("ai_summary_failed", exc_info=True)  # full detail stays in the local log
        return f"AI summary failed: {_describe_llm_error(e)}\n\n{_basic_summary(report)}"


def _describe_llm_error(error: Exception) -> str:
    """A short, safe reason (no endpoints, keys or provider response bodies)."""
    name = type(error).__name__
    status = getattr(error, "status_code", None)
    if "timeout" in name.lower() or "timed out" in str(error).lower():
        return "the AI request timed out (raise YORAITO_AI_TIMEOUT or use a faster model)"
    if "connect" in name.lower():
        return "could not reach the AI endpoint"
    if isinstance(error, ImportError):
        return "the AI client package is not installed (pip install \"yoraito-model-diff[ai]\")"
    if status:
        return f"the AI provider returned HTTP {status}"
    return f"{name} (see the local log)"


def _basic_summary(report: DiffReport) -> str:
    """Generate a basic summary without AI."""
    parts = []
    parts.append(f"Total changes: {report.summary.total_changes}")
    parts.append(f"  - {report.summary.cells_changed} cells changed")
    parts.append(f"  - {report.summary.cells_added} cells added")
    parts.append(f"  - {report.summary.cells_removed} cells removed")
    if report.summary.cells_format_changed:
        parts.append(f"  - {report.summary.cells_format_changed} format changes")

    if report.sheets.added:
        parts.append(f"Sheets added: {', '.join(report.sheets.added)}")
    if report.sheets.removed:
        parts.append(f"Sheets removed: {', '.join(report.sheets.removed)}")

    # Find formula changes
    formula_changes = [c for c in report.changes if c.old_formula or c.new_formula]
    if formula_changes:
        parts.append(f"Formula changes: {len(formula_changes)}")

    # Find value changes (non-formula)
    value_changes = [c for c in report.changes if c.type == "changed" and not (c.old_formula or c.new_formula)]
    if value_changes:
        parts.append(f"Value changes: {len(value_changes)}")

    return "\n".join(parts)
