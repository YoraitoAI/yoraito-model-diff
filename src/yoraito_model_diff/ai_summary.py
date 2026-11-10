"""AI summary: generate plain-English explanation of diff results."""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from yoraito_model_diff.diff import DiffResult
from yoraito_model_diff.formula import compare_formulas, summarize_formula_change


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


def build_diff_summary(diff_result: DiffResult) -> str:
    """Build a text summary of the diff for LLM consumption."""
    lines = []
    lines.append(f"File A: {diff_result.file_a}")
    lines.append(f"File B: {diff_result.file_b}")
    lines.append(f"Total changes: {diff_result.total_changes}")
    lines.append(f"  Cells changed: {diff_result.cells_changed}")
    lines.append(f"  Cells added: {diff_result.cells_added}")
    lines.append(f"  Cells removed: {diff_result.cells_removed}")
    if diff_result.cells_format_changed:
        lines.append(f"  Format changed: {diff_result.cells_format_changed}")
    lines.append("")

    if diff_result.sheets_added:
        lines.append(f"Sheets added: {', '.join(diff_result.sheets_added)}")
    if diff_result.sheets_removed:
        lines.append(f"Sheets removed: {', '.join(diff_result.sheets_removed)}")
    lines.append("")

    # Group changes by sheet
    by_sheet: dict[str, list] = {}
    for change in diff_result.cell_changes:
        by_sheet.setdefault(change.sheet, []).append(change)

    for sheet, changes in by_sheet.items():
        lines.append(f"Sheet: {sheet}")
        # Show up to 20 changes per sheet
        for change in changes[:20]:
            if change.change_type == "changed":
                line = f"  {change.cell_ref}: {change.old_value!r} -> {change.new_value!r}"
                if change.old_formula or change.new_formula:
                    fc = compare_formulas(change.old_formula, change.new_formula)
                    if fc:
                        line += f"  (formula: {summarize_formula_change(fc)})"
                lines.append(line)
            elif change.change_type == "added":
                lines.append(f"  {change.cell_ref}: + {change.new_value!r}")
            elif change.change_type == "removed":
                lines.append(f"  {change.cell_ref}: - {change.old_value!r}")
        if len(changes) > 20:
            lines.append(f"  ... and {len(changes) - 20} more changes")
        lines.append("")

    return "\n".join(lines)


def generate_ai_summary(diff_result: DiffResult, llm_call: Callable[[str, str], str] | None = None) -> str:
    """Generate an AI summary of the diff.

    Args:
        diff_result: The diff result to summarize
        llm_call: A callable that takes (system_prompt, user_prompt) and returns a string.
                  If None, returns a basic summary without AI.

    Returns:
        A plain-English summary of the changes.
    """
    if diff_result.total_changes == 0:
        return "No changes detected between the two files."

    diff_text = build_diff_summary(diff_result)

    if llm_call is None:
        # Try to get LLM from environment
        from yoraito_model_diff.llm import get_llm_call
        llm_call = get_llm_call()

    if llm_call is None:
        # Fallback: basic summary without AI
        return _basic_summary(diff_result)

    try:
        return llm_call(SYSTEM_PROMPT, diff_text)
    except Exception as e:
        return f"AI summary failed: {e}\n\n{_basic_summary(diff_result)}"


def _basic_summary(diff_result: DiffResult) -> str:
    """Generate a basic summary without AI."""
    parts = []
    parts.append(f"Total changes: {diff_result.total_changes}")
    parts.append(f"  - {diff_result.cells_changed} cells changed")
    parts.append(f"  - {diff_result.cells_added} cells added")
    parts.append(f"  - {diff_result.cells_removed} cells removed")
    if diff_result.cells_format_changed:
        parts.append(f"  - {diff_result.cells_format_changed} format changes")

    if diff_result.sheets_added:
        parts.append(f"Sheets added: {', '.join(diff_result.sheets_added)}")
    if diff_result.sheets_removed:
        parts.append(f"Sheets removed: {', '.join(diff_result.sheets_removed)}")

    # Find formula changes
    formula_changes = [c for c in diff_result.cell_changes if c.old_formula or c.new_formula]
    if formula_changes:
        parts.append(f"Formula changes: {len(formula_changes)}")

    # Find value changes (non-formula)
    value_changes = [c for c in diff_result.cell_changes if c.change_type == "changed" and not (c.old_formula or c.new_formula)]
    if value_changes:
        parts.append(f"Value changes: {len(value_changes)}")

    return "\n".join(parts)


def get_llm_call() -> Callable[[str, str], str] | None:
    """Try to get an LLM call function based on available configuration.

    Checks for:
    1. OpenAI API key (OPENAI_API_KEY env var)
    2. Anthropic API key (ANTHROPIC_API_KEY env var)
    3. Local Ollama (http://localhost:11434)
    4. Local LLM endpoint (LLM_BASE_URL env var)

    Returns None if no LLM is available.
    """
    import os

    # Try OpenAI
    openai_key = os.environ.get("OPENAI_API_KEY")
    if openai_key:
        def openai_call(system: str, user: str) -> str:
            import urllib.request
            import json
            data = {
                "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "max_tokens": 500,
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(data).encode(),
                headers={
                    "Authorization": f"Bearer {openai_key}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read())
            return result["choices"][0]["message"]["content"]
        return openai_call

    # Try Anthropic
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
    if anthropic_key:
        def anthropic_call(system: str, user: str) -> str:
            import urllib.request
            import json
            data = {
                "model": os.environ.get("ANTHROPIC_MODEL", "claude-3-haiku-20240307"),
                "max_tokens": 500,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            }
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=json.dumps(data).encode(),
                headers={
                    "x-api-key": anthropic_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read())
            return result["content"][0]["text"]
        return anthropic_call

    # Try local LLM (Ollama or OpenAI-compatible)
    base_url = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    try:
        import urllib.request
        req = urllib.request.Request(f"{base_url}/models", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            pass
        def local_call(system: str, user: str) -> str:
            import urllib.request
            import json
            data = {
                "model": os.environ.get("LLM_MODEL", "llama3"),
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "max_tokens": 500,
            }
            req = urllib.request.Request(
                f"{base_url}/chat/completions",
                data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read())
            return result["choices"][0]["message"]["content"]
        return local_call
    except Exception:
        pass

    return None
