"""AI summary: generate plain-English explanation of diff results.

Phase 8 hardening: AI is off unless the user configures a provider (see ``llm.py``);
every sentence must cite the exact cells it talks about, and the reply is audited
against the diff before it is shown — citations that do not exist in the diff are
marked ``[unverified]``, and numbers that appear nowhere in the diff are flagged.
``summary_payload(report)`` returns the exact text that would be sent, so the UI
can show it before anything leaves the machine.
"""

from __future__ import annotations

import re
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
6. Do not invent numbers. Only use numbers copied verbatim from the diff.
7. If the diff is empty, say "No changes detected."
8. Every bullet point must end with a citation in square brackets listing the exact
   cells it describes, as written in the diff (e.g. [Sheet1!B2] or [Sheet1!B2, Sheet1!B3]).
   Never cite a cell that is not in the diff.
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


def summary_payload(report: DiffReport) -> str:
    """The exact user-prompt text an AI summary would send (for a preview before sending)."""
    return build_diff_summary(report)


_CITATION_RE = re.compile(r"\[([^\[\]]*)\]")
_NUMBER_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?")


def _known_refs(report: DiffReport) -> set[str]:
    """Every cell reference the diff actually talks about (as ``Sheet!CELL``)."""
    refs = {f"{c.sheet}!{c.cell}" for c in report.changes}
    for i in report.impact:
        refs.add(f"{i.sheet}!{i.cell}")
        for d in list(i.direct_dependents) + list(i.all_dependents):
            refs.add(d if "!" in d else f"{i.sheet}!{d}")
    return refs


def _ref_ok(ref: str, known: set[str]) -> bool:
    ref = ref.strip()
    if "!" in ref:
        return ref in known
    return any(k.endswith(f"!{ref}") for k in known)


def audit_summary(report: DiffReport, summary: str, payload: str | None = None) -> str:
    """Check an LLM reply against the diff and mark what does not hold up.

    Citations that name cells absent from the diff are dropped (a bullet whose
    citations are all invalid reads ``[unverified]``); numbers that appear nowhere
    in the diff text are called out. The verdicts stay visible — nothing is silently
    rewritten beyond the citation brackets.
    """
    text = payload if payload is not None else build_diff_summary(report)
    known = _known_refs(report)
    out: list[str] = []
    for line in summary.splitlines():
        stripped = line.lstrip()
        if not (stripped.startswith(("-", "*", "•")) or re.match(r"\d+[.)]\s", stripped)):
            out.append(line)
            continue

        def repl(m: re.Match) -> str:
            refs = [r.strip() for r in m.group(1).split(",") if r.strip()]
            valid = [r for r in refs if _ref_ok(r, known)]
            return "[" + ", ".join(valid) + "]" if valid else "[unverified]"

        line = _CITATION_RE.sub(repl, line)
        if not _CITATION_RE.search(line):
            line += " [unverified]"
        else:
            # Numbers must come from the diff: check them outside the citation brackets.
            bare = _CITATION_RE.sub(" ", line)
            missing = []
            for n in _NUMBER_RE.findall(bare):
                if _number_accounted_for(n, text):
                    continue
                missing.append(n)
            if missing:
                line += f" (not found in the diff: {', '.join(missing)})"
        out.append(line)
    return "\n".join(out)


def _number_accounted_for(number: str, text: str) -> bool:
    """True if the number (or an obvious re-formatting of it) appears in the diff text.

    Small integers 1–10 are treated as counts/ordinals; ``7%`` also matches a diff
    that stores ``0.07``; commas are ignored on both sides.
    """
    plain = number.replace(",", "")
    text_n = text.replace(",", "")
    if plain.endswith("%") is False and plain.lstrip("-").isdigit() and abs(int(plain)) <= 10:
        return True
    variants = [plain]
    if plain.endswith("%"):
        try:
            variants.append(repr(float(plain[:-1]) / 100))
        except ValueError:
            pass
    return any(v in text_n for v in variants)


def generate_ai_summary(report: DiffReport, llm_call: Callable[[str, str], str] | None = None) -> str:
    """Generate an AI summary of the diff.

    Args:
        report: The result to summarize
        llm_call: A callable that takes (system_prompt, user_prompt) and returns a string.
                  If None, the configured provider is used; with none configured the
                  result is the basic (non-AI) summary.

    Returns:
        A plain-English summary of the changes, audited against the diff.
    """
    if report.summary.total_changes == 0:
        return "No changes detected between the two files."

    diff_text = summary_payload(report)

    if llm_call is None:
        # Try to get LLM from environment
        from yoraito_model_diff.llm import get_llm_call
        llm_call = get_llm_call()

    if llm_call is None:
        # Fallback: basic summary without AI
        return _basic_summary(report)

    try:
        return audit_summary(report, llm_call(SYSTEM_PROMPT, diff_text), diff_text)
    except Exception as e:
        log.warning("ai_summary_failed", exc_info=True)  # full detail stays in the local log
        return f"AI summary failed: {_describe_llm_error(e)}\n\n{_basic_summary(report)}"


def _describe_llm_error(error: Exception) -> str:
    """A short, safe reason (no endpoints, keys or provider response bodies)."""
    name = type(error).__name__
    text = str(error).lower()
    status = getattr(error, "status_code", None)
    if "timeout" in name.lower() or "timed out" in text or "timeout" in text:
        return "the AI request timed out (raise YORAITO_AI_TIMEOUT or use a faster model)"
    if "connect" in name.lower() or "could not reach" in text:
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
